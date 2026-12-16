"""Desktop owner review for restrictions on this VPN preview's live subscriptions."""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import hmac
import re
import secrets
import time

from . import vpn_grants
from .vpn_exits import VpnError


_TTL = 120
_TICKET = re.compile(r'[0-9a-f]{64}')


@dataclass(frozen=True, repr=False)
class _Review:
    digest: bytes
    revision: str | None
    wall: float
    mono: float
    operation: str
    ids: tuple[str, ...]
    reason: str
    until: int | None
    fingerprint: str
    rows: tuple[dict, ...]


def _live(preview, revision):
    if (preview.closed or preview.desk.closed or preview.subscriptions._closed
            or not preview.delivery.matches_revision(revision)):
        raise VpnError('preview_expired')


def _rows(preview):
    # Restrict the panel to the intersection of live in-memory subscriptions
    # and active grant records. Never serialize the raw store or served data.
    state = preview.subscriptions.status()
    if state['store'] == 'unavailable':
        raise VpnError('store_unavailable')
    result = {}
    for item in state['served']:
        grant = item['grant']
        key = vpn_grants._grant_id(grant['id'])
        if (key in result or type(grant['expires_at']) is not int or grant['state'] != 'active'
                or not 0 < grant['expires_at'] <= 253402300799 or type(grant['uses']) is not int
                or grant['uses'] < 0 or item['kind'] not in ('sing-box', 'clash', 'links', 'base64')):
            raise VpnError('store_unavailable')
        result[key] = dict(id=key, kind=item['kind'], expires_at=grant['expires_at'], uses=grant['uses'],
                           restricted=grant.get('destination_restricted') is True,
                           invitation=preview.share.describe(key))
    return result


def _selected(rows, ids):
    if not all(key in rows for key in ids):
        raise VpnError('plan_changed')
    return tuple(rows[key] for key in ids)


def _preview(preview, payload, revision):
    owner = preview.subscriptions
    owner._grant_review = None
    operation = payload.get('operation')
    fields = {'action', 'operation', 'ids', 'reason'}
    if operation == 'shorten':
        fields.add('until')
        if type(payload.get('until')) is not int or not 0 < payload['until'] <= 253402300799:
            raise VpnError('invalid_lifetime')
    if (set(payload) != fields or operation not in ('shorten', 'revoke-batch')
            or payload['reason'] not in vpn_grants._REASONS or type(payload['ids']) is not list
            or not 1 <= len(payload['ids']) <= vpn_grants.MAX_ACTIVE):
        raise VpnError('invalid_request')
    ids = tuple(sorted(vpn_grants._grant_id(key) for key in payload['ids']))
    if len(set(ids)) != len(ids):
        raise VpnError('invalid_selection')
    rows = _selected(_rows(preview), ids)
    reason, until = payload['reason'], payload.get('until')
    plan = owner._store.batch(operation, ids=ids, reason=reason, until=until)
    for shown, saved in zip(rows, plan['grants'], strict=True):
        if (shown['id'] != saved['id'] or shown['expires_at'] != saved['expires_at']
                or shown['uses'] != saved['uses'] or shown['restricted'] != saved['destination_restricted']):
            raise VpnError('plan_changed')
    _live(preview, revision)
    ticket = secrets.token_hex(32)
    wall = preview._now()
    owner._grant_review = _Review(hashlib.sha256(ticket.encode('ascii')).digest(), revision, wall,
                                  time.monotonic(), operation, ids, reason, until,
                                  plan['confirmation'], rows)
    return dict(ok=True, operation=operation, reason=reason, until=until, rows=[dict(row) for row in rows],
                ticket=ticket, expires_at=int(wall + _TTL), valid_seconds=_TTL)


def _apply(preview, payload):
    if (set(payload) != {'action', 'ticket', 'confirm'} or payload['confirm'] is not True
            or type(payload['ticket']) is not str or not _TICKET.fullmatch(payload['ticket'])):
        raise VpnError('confirmation_required')
    owner = preview.subscriptions
    review = getattr(owner, '_grant_review', None)
    if review is None or not hmac.compare_digest(
            review.digest, hashlib.sha256(payload['ticket'].encode('ascii')).digest()):
        raise VpnError('preview_expired')
    owner._grant_review = None

    def current():
        _live(preview, review.revision)
        now = preview._now()
        if not (0 <= now - review.wall < _TTL and 0 <= time.monotonic() - review.mono < _TTL):
            raise VpnError('preview_expired')
        if (any(row['expires_at'] <= now for row in review.rows)
                or review.until is not None and review.until <= now):
            raise VpnError('plan_changed')

    current()
    if _selected(_rows(preview), review.ids) != review.rows:
        raise VpnError('plan_changed')
    plan = owner._store._batch(review.operation, ids=review.ids, reason=review.reason,
                              until=review.until, confirm=review.fingerprint, before_commit=current)
    revoked = review.operation == 'revoke-batch'
    # The store already committed all restrictions. Detach just the selected
    # in-memory handles under the same lock used at final profile delivery.
    for digest, served in tuple(owner._served.items()):
        if served.grant_id in review.ids:
            served.sealed = None
            if revoked:
                del owner._served[digest]
    results = []
    for grant in plan['grants']:
        key = grant['id']
        if revoked:
            preview.restore.forget_active(key)
            preview.share.revoke(key)
        else:
            minutes = max(1, int((review.until - preview._now()) // 60))
            preview.restore.track_renewed(key, minutes=minutes, expires_at=review.until)
        results.append(dict(id=key, before=grant['expires_at'], after=review.until,
                            state='revoked' if revoked else 'shortened'))
    if revoked:
        owner.stop_idle_listener()
    return dict(ok=True, applied=True, results=results)


def handler(app, payload):
    """Only serve authenticated desktop requests with the VPN preview enabled."""
    preview = getattr(app, 'vpn_preview', None)
    if preview is None:
        raise VpnError('disabled')
    if type(payload) is not dict:
        raise VpnError('invalid_request')
    if not preview.lock.acquire(blocking=False):
        raise VpnError('busy')
    try:
        owner = preview.subscriptions
        if not owner._lock.acquire(blocking=False):
            raise VpnError('busy')
        try:
            revision = preview.delivery.state()['revision']
            _live(preview, revision)
            if payload == {'action': 'status'}:
                rows = sorted(_rows(preview).values(), key=lambda row: (row['expires_at'], row['id']))
                return dict(ok=True, rows=rows, now=int(preview._now()))
            if payload.get('action') == 'preview':
                return _preview(preview, payload, revision)
            if payload.get('action') == 'apply':
                return _apply(preview, payload)
            raise VpnError('invalid_request')
        finally:
            owner._lock.release()
    finally:
        preview.lock.release()
