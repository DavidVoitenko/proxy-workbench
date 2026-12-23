"""Desktop owner review for restrictions on this VPN preview's live subscriptions."""
from __future__ import annotations

from contextlib import ExitStack, contextmanager
from dataclasses import dataclass, replace
import hashlib
import hmac
import os
import platform
import re
import secrets
import stat
import sys
import time

from ..devices import bundle_check as device_bundle_check
from . import grant_hours, grants as vpn_grants, server as vpn_subscription
from .. import distribution as vpn_distribution
from ..clients.sing_box_pins import SING, SING_VERSION, VALIDATOR_TARGETS
from ..exits import VpnError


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


@dataclass(frozen=True, repr=False)
class _HoursReview:
    key: str
    revision: int
    delivery: str | None
    mono: float
    fingerprint: str
    document: dict | None


def _meter_snapshot(desk):
    """Keep live counters tied to the exact open session. No endpoint metadata."""
    if not desk.lock.acquire(blocking=False):
        # A vault update must not turn a periodic read into a failed action.
        # With no matching snapshot, overview marks any open meter unavailable
        # and still reports the other devices. It never grants extra allowance.
        return None
    try:
        usage, listener = desk._listener_usage, desk.listener
        if usage is None or listener is None or usage.guard is None or listener.gateway._grant_guard is not usage.guard:
            return None
        remaining = None
        if usage.limit is not None:
            budget = listener.gateway.traffic_budget
            if budget is None:
                return None
            current = budget.snapshot() if listener._device_only else budget.session_snapshot()
            if not current or type(current.get('remaining_bytes')) is not int:
                return None
            remaining = current['remaining_bytes']
        return dict(id=usage.device, meter=usage.meter, session=usage.session, bytes=remaining,
                    seconds=usage.guard.time_remaining(), revision=usage.guard._hours[0])
    finally:
        desk.lock.release()


def _hours(preview, payload, delivery):
    data = preview.desk.path.parent
    if payload == {'action': 'hours-status'}:
        rows = grant_hours.overview(data, clock=preview._now, live=_meter_snapshot(preview.desk))
        _live(preview, delivery)
        return dict(ok=True, rows=rows)
    owner = preview.subscriptions
    key = vpn_grants._grant_id(payload.get('id'))
    if payload.get('action') == 'hours-preview':
        owner._hours_review = None
        fields = {'action', 'id', 'revision'}
        revision = payload.get('revision')
        if type(revision) is not int or revision < 0:
            raise VpnError('invalid_request')
        if set(payload) == fields | {'hours'}:
            document = grant_hours.normalize(payload['hours'])
        elif set(payload) == fields | {'clear'} and payload['clear'] is True:
            document = None
        else:
            raise VpnError('invalid_request')
        store = vpn_grants.GrantStore(data, read_only=True, clock=preview._now)
        plan = grant_hours.revise(store, key, document, expected_revision=revision)
        _live(preview, delivery)
        owner._hours_review = _HoursReview(key, revision, delivery, time.monotonic(),
                                           plan['confirmation'], document)
        return plan
    if (set(payload) != {'action', 'id', 'confirmation', 'confirm'} or payload['confirm'] is not True
            or type(payload['confirmation']) is not str
            or not re.fullmatch(r'[0-9]{1,12}\.[0-9a-f]{64}', payload['confirmation'])):
        raise VpnError('confirmation_required')
    review = getattr(owner, '_hours_review', None)
    if (review is None or review.key != key
            or not hmac.compare_digest(review.fingerprint, payload['confirmation'])):
        raise VpnError('preview_expired')
    owner._hours_review = None

    def current():
        _live(preview, review.delivery)
        if not 0 <= time.monotonic() - review.mono < grant_hours._REVIEW_SECONDS:
            raise VpnError('preview_expired')

    current()
    store = vpn_grants.GrantStore(data, existing_only=True, clock=preview._now)
    return grant_hours.revise(store, key, review.document, expected_revision=review.revision,
                              confirm=review.fingerprint, before_commit=current)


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


def _pin_supported():
    return sys.platform in ('darwin', 'linux') and os.getuid() == os.geteuid() != 0


def _sing_target():
    try:
        target = vpn_distribution._target()
    except VpnError:
        return None
    # Both Darwin executables declare macOS 26 in LC_BUILD_VERSION.
    if target.startswith('darwin-'):
        major = platform.mac_ver()[0].partition('.')[0]
        if not major.isdecimal() or int(major) < 26:
            return None
    return target if target in VALIDATOR_TARGETS and target in SING else None


def _pin_installation(data, kind):
    if kind == 'clash':
        return vpn_distribution.resolve_pinned(data)
    if kind != 'sing-box':
        raise VpnError('invalid_kind')
    target = _sing_target()
    if not target:
        raise VpnError('check_unavailable')
    pin = SING[target]
    # The standalone validator shares the private directory, never Mihomo's
    # active.json. Do not create a directory, download or search PATH.
    with vpn_distribution._errors():
        binary = vpn_distribution._root(data) / 'sing-box'
        with vpn_distribution._read(binary) as (stream, info):
            if info.st_size != pin.size or stat.S_IMODE(info.st_mode) != 0o500:
                raise VpnError('binary_mismatch')
            vpn_distribution._verify(stream, pin.size, pin.sha256, 'binary_mismatch')
    return binary, pin.sha256, 'v' + SING_VERSION


def _refresh_row(served, expiry, report):
    settings = served.refresh
    result, stamp = served.last_result or (None, None)
    target = _sing_target() if served.kind == 'sing-box' else None
    can_pin = ((served.kind == 'clash' or target is not None) and _pin_supported()
               and not served.direct_options() and not served.region_updates)
    return dict(id=served.grant_id, kind=served.kind, expires_at=int(expiry),
                credentials=served.credentials, restricted=served.policy_digest is not None,
                country_routed=served.country_plan is not None, pinned=served.binding is not None,
                can_pin=can_pin,
                sing_release=dict(version=SING_VERSION, target=target, sha256=SING[target].sha256)
                if target and can_pin else None,
                members=[key[0][-10:] for key in served.identities], last_members=list(served.last_members),
                positions=list(settings.positions), limit=settings.limit,
                hours=settings.hours, revision=settings.revision, client=served.client_summary(),
                attempt=report.snapshot(), result=result, at=stamp, checked_at=served.last_checked_at,
                sent_at=served.last_sent_at, pending=served.last_revision != settings.revision)


@dataclass(frozen=True, repr=False)
class _PinReview:
    ticket: str
    key: str
    revision: int
    delivery: str | None
    wall: float
    mono: float
    confirmation: str
    minimum: str
    installation: tuple


@contextmanager
def _pin_locks(*locks):
    """Wait briefly for a finishing delivery without holding any other lock."""
    deadline = time.monotonic() + 0.1
    while True:
        with ExitStack() as stack:
            for lock in locks:
                if not lock.acquire(blocking=False):
                    break
                stack.callback(lock.release)
            else:
                yield
                return
        # A client can receive the final bytes just before the delivery
        # journal is updated. Only retry acquisition, never a pin operation.
        remaining = deadline - time.monotonic()
        if remaining <= 0 or not lock.acquire(timeout=remaining):
            raise VpnError('busy')
        lock.release()


def _pin(preview, payload):
    """The browser selects only a live grant. The installation belongs to Desktop."""
    applying = payload['action'] == 'pin-apply'
    fields = {'action', 'id', 'revision'}
    if applying:
        fields.update(('ticket', 'confirm'))
        if (payload.get('confirm') is not True or type(payload.get('ticket')) is not str
                or not _TICKET.fullmatch(payload['ticket'])):
            raise VpnError('confirmation_required')
    if set(payload) != fields or type(payload['revision']) is not int:
        raise VpnError('invalid_request')
    key = vpn_grants._grant_id(payload['id'])
    if not _pin_supported():
        raise VpnError('check_unavailable')
    owner, desk = preview.subscriptions, preview.desk
    delivery = preview.delivery.state()['revision']
    review = None

    @contextmanager
    def scope():
        # Never retain any of the three locks across a validator subprocess.
        with _pin_locks(preview.lock, owner._lock, desk.lock):
            _live(preview, delivery)
            if owner is not preview.subscriptions or not preview.delivery.permits_delivery():
                raise VpnError('preview_expired')
            if desk.running or desk.sync.busy:
                raise VpnError('busy')
            share = preview.share
            if (share.ready != 'ready' or share.settings is None or not share.accepts(key)
                    or key not in owner._https_only):
                raise VpnError('not_active')
            served = next((item for item in owner._served.values() if item.grant_id == key), None)
            if (not served or served.kind not in device_bundle_check.PROGRAMS
                    or served.direct_options() or served.region_updates):
                raise VpnError('invalid_kind')
            if served.refresh.revision != payload['revision']:
                raise VpnError('plan_changed')
            share.settings.context()
            if review is not None:
                if _pin_installation(desk.path.parent, served.kind) != review.installation:
                    raise VpnError('plan_changed')
                if (review.delivery != delivery or not 0 <= preview._now() - review.wall < _TTL
                        or not 0 <= time.monotonic() - review.mono < _TTL):
                    raise VpnError('preview_expired')
            _live(preview, delivery)
            yield served

    with scope() as served:
        if applying:
            review = owner._pin_review
            if (review is None or review.key != key or review.revision != payload['revision']
                    or not hmac.compare_digest(review.ticket, payload['ticket'])):
                raise VpnError('preview_expired')
            owner._pin_review = None
            installation, minimum = review.installation, review.minimum
        else:
            owner._pin_review = None
            installation = _pin_installation(desk.path.parent, served.kind)
            minimum = served.client_summary()['minimum']
        binary, digest, tag = installation
        pin = device_bundle_check.Pin(str(binary), digest)
        if not applying:
            plan = owner.rollover_client(key, pin=pin, version=tag[1:], minimum=minimum)
            _live(preview, delivery)
            ticket = secrets.token_hex(32)
            owner._pin_review = _PinReview(ticket, key, plan['revision'], delivery, preview._now(),
                                           time.monotonic(), plan.pop('confirmation'), minimum, installation)
            return dict(ok=True, plan=plan, ticket=ticket, valid_seconds=_TTL,
                        declared=served.client_summary()['version'])

    result = owner.rollover_client(key, pin=pin, version=tag[1:], minimum=minimum,
                                   confirm=review.confirmation, _scope=scope)
    return dict(ok=True, **result)


def _refresh_status(preview):
    # The listener lock protects reports, claims and owner shutdown. A separate
    # VPN review can hold preview.lock for much longer than this local read.
    owner = preview.subscriptions
    revision = preview.delivery.state()['revision']

    def current():
        if preview.subscriptions is not owner or preview.share.owner is not owner:
            raise VpnError('preview_expired')
        _live(preview, revision)

    if not owner._lock.acquire(blocking=False):
        raise VpnError('busy')
    try:
        current()
        rows, history = [], []
        if owner._refresh_reports:
            claimed = {item.grant_id: item for item in owner._served.values()
                       if item.kind in vpn_subscription.REFRESH_KINDS}
            grants = {r['id']: r for r in owner._store.status()['grants']}
            for key, report in owner._refresh_reports.items():
                grant = grants.get(key)
                active = bool(grant and grant['state'] == 'active' and preview.share.accepts(key)
                              and key in owner._https_only)
                if active and key in claimed:
                    rows.append(_refresh_row(claimed[key], grant['expires_at'], report))
                else:
                    # Inactive links and plain URI lists can never acquire an editor.
                    state = 'active' if active else vpn_subscription.ended_reason(grant)
                    history.append(dict(id=key, kind=report.kind, state=state, attempt=report.snapshot()))
        result = dict(ok=True, rows=rows, history=history, now=int(preview._now()), rate_limited=owner._limited())
        current()
        return result
    finally:
        owner._lock.release()


def _refresh(preview, payload, revision):
    """Only the desktop owner can change what an activated URL advertises."""
    owner = preview.subscriptions
    claimed = {item.grant_id: item for item in owner._served.values()
               if item.kind in vpn_subscription.REFRESH_KINDS and item.grant_id in owner._https_only
               and preview.share.accepts(item.grant_id)}
    fields = {'action', 'id', 'revision', 'confirm'}
    client_edit = payload.get('action') == 'client-save'
    fields.update({'client'} if client_edit else {'positions', 'limit', 'hours'})
    if (set(payload) != fields or payload['action'] not in ('refresh-save', 'client-save')
            or payload['confirm'] is not True):
        raise VpnError('invalid_request')
    key = vpn_grants._grant_id(payload['id'])
    served = claimed.get(key)
    if served is None:
        raise VpnError('not_active')
    current = served.refresh
    if type(payload['revision']) is not int or payload['revision'] != current.revision:
        raise VpnError('plan_changed')
    if client_edit:
        client = vpn_subscription.ClientVersion.parse(served.kind, payload['client'])
        proposed = replace(current, revision=current.revision + 1)
        changed = served.client != client
    else:
        client = served.client
        positions, limit, hours = payload['positions'], payload['limit'], payload['hours']
        if (type(positions) is not list or not 1 <= len(positions) <= len(served.identities)
                or any(type(n) is not int or not 1 <= n <= len(served.identities) for n in positions)
                or positions != sorted(set(positions)) or type(limit) is not int or not 1 <= limit <= len(positions)
                or type(hours) is not int or not 1 <= hours <= 24):
            raise VpnError('invalid_selection')
        if served.country_plan is not None and (len(positions) != len(served.identities) or limit != len(positions)):
            raise VpnError('invalid_policy')
        proposed = vpn_subscription.Refresh(tuple(positions), limit, hours, current.revision + 1)
        changed = (current.positions, current.limit, current.hours) != (proposed.positions, limit, hours)
    if not preview.desk.lock.acquire(blocking=False):
        raise VpnError('busy')
    try:
        if preview.desk.running or preview.desk.sync.busy:
            raise VpnError('busy')
        preview.share.settings.context()
        grant = owner._check_shared(served)
        if not client_edit:
            selection = owner._store._public(grant, preview._now())['selection']
            proposed.select(owner._pool, selection)
            # A concurrent CLI can withdraw or shorten this grant while reading rankings.
            grant = owner._check_shared(served)
        _live(preview, revision)
        if changed:
            served.client = client
            served.refresh = proposed
            served.sealed = None
        return dict(ok=True, row=_refresh_row(served, grant['expires_at'], owner._refresh_reports[key]))
    finally:
        preview.desk.lock.release()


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
    if payload.get('action') in ('pin-preview', 'pin-apply'):
        return _pin(preview, payload)
    if payload == {'action': 'refresh-status'}:
        return _refresh_status(preview)
    if payload == {'action': 'hours-status'}:
        # A periodic read must not hold up issue, revoke, or a sleep/vault
        # interruption while the independent usage database is being read.
        revision = preview.delivery.state()['revision']
        _live(preview, revision)
        return _hours(preview, payload, revision)
    if not preview.lock.acquire(blocking=False):
        raise VpnError('busy')
    try:
        owner = preview.subscriptions
        if payload.get('action') in ('hours-preview', 'hours-apply'):
            revision = preview.delivery.state()['revision']
            _live(preview, revision)
            return _hours(preview, payload, revision)
        # The client can finish reading before the delivery worker records
        # its receipt. Give an explicit update one short window to acquire
        # that lock. Never replay a mutation or wait on a status poll.
        grace = 0.1 if payload.get('action') in ('refresh-save', 'client-save') else 0
        if not owner._lock.acquire(timeout=grace):
            raise VpnError('busy')
        try:
            revision = preview.delivery.state()['revision']
            _live(preview, revision)
            if payload == {'action': 'status'}:
                rows = sorted(_rows(preview).values(), key=lambda row: (row['expires_at'], row['id']))
                return dict(ok=True, rows=rows, now=int(preview._now()))
            if payload.get('action') in ('refresh-save', 'client-save'):
                return _refresh(preview, payload, revision)
            if payload.get('action') == 'preview':
                return _preview(preview, payload, revision)
            if payload.get('action') == 'apply':
                return _apply(preview, payload)
            raise VpnError('invalid_request')
        finally:
            owner._lock.release()
    finally:
        preview.lock.release()
