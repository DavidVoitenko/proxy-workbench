"""Transfer one live owner subscription to a fresh, one-time HTTPS invitation."""
from __future__ import annotations

from contextlib import suppress
from dataclasses import dataclass
import hashlib
import hmac
import json
import math
import re
import secrets
import time

from . import usage as device_usage, grant_hours, grants as vpn_grants, server as vpn_subscription
from ..exits import VpnError


_TTL = 120
_CODES = frozenset({
    'disabled', 'invalid_request', 'confirmation_required', 'busy', 'preview_expired',
    'plan_changed', 'not_active', 'expires_soon', 'invalid_share_settings', 'share_unavailable',
    'credentials_exposed', 'unclaimed', 'access_changed', 'unsupported_meter', 'session_open',
    'budget_exhausted', 'time_exhausted', 'invalid_hours', 'invalid_policy', 'clock_rollback',
    'too_many_devices', 'replacement_revoked',
})


@dataclass(frozen=True, repr=False)
class _Review:
    key: str
    revision: str | None
    wall: float
    mono: float
    proof: bytes
    snapshot: bytes


def _guard(preview, revision, review=None):
    if (preview.closed or preview.desk.closed or preview.subscriptions._closed
            or not preview.delivery.matches_revision(revision)):
        raise VpnError('preview_expired')
    if review is not None and not (
            0 <= time.monotonic() - review.mono < _TTL and 0 <= preview._now() - review.wall < _TTL):
        raise VpnError('preview_expired')
    if preview.desk.running or preview.desk.sync.busy:
        raise VpnError('busy')
    if preview.share.ready != 'ready' or preview.share.settings is None:
        raise VpnError('invalid_share_settings')


def _meter(owner, writing):
    # A missing ledger is normal before the first measured policy. A
    # half-present ledger cannot prove that the grant had no ceiling.
    root = owner._data / device_usage._DIR
    try:
        root.lstat()
    except FileNotFoundError:
        if not writing:
            return None
    else:
        device_usage._check_dir(root, private=True)
        device_usage._check_file(root / device_usage._FILE)
    return device_usage.DeviceUsageStore(owner._data, read_only=not writing, clock=owner._clock)


def _budget(conn, meter, key, now, hours):
    """Keep earlier session charges on the retired grant. Carry only the balance."""
    if meter is None:
        return None, None, hours, None
    high = conn.execute("SELECT value FROM meter.meta WHERE key='clock_high'").fetchone()[0]
    if not math.isfinite(high) or high > now + device_usage.CLOCK_SKEW:
        raise VpnError('clock_rollback')
    now = max(now, high)
    policy = conn.execute('SELECT * FROM meter.device_policies WHERE device_id=?', (key,)).fetchone()
    sessions = conn.execute(
        'SELECT session_id,source_kind,state,started_at,ended_at,acc_up,acc_down,verified,counter_resets '
        'FROM meter.sessions WHERE device_id=? ORDER BY session_id', (key,)).fetchall()
    if any(row['state'] == 'open' for row in sessions):
        raise VpnError('session_open')
    if policy is None:
        if sessions:
            raise VpnError('unsupported_meter')
        return None, None, hours, None
    if (policy['state'] != 'active' or policy['limit_source'] != 'measured'
            or policy['period'] not in device_usage.PERIODS
            or policy['expires_at'] is not None and not now < policy['expires_at'] <= 253399622400):
        raise VpnError('unsupported_meter')
    if conn.execute('SELECT COUNT(*) FROM meter.device_policies').fetchone()[0] >= device_usage.MAX_DEVICES:
        raise VpnError('too_many_devices')
    for row in sessions:
        if (row['state'] != 'settled' or row['source_kind'] != 'local_gateway'
                or row['verified'] != 1 or row['counter_resets']
                or not 0 < row['started_at'] <= row['ended_at'] <= now
                or not 0 <= row['acc_up'] <= device_usage.MAX_BYTES
                or not 0 <= row['acc_down'] <= device_usage.MAX_BYTES):
            raise VpnError('unsupported_meter')
    start, end = device_usage.period_window(now, policy['period'])
    measured, _ = meter._evaluate_buckets_for_budget(conn, key, start, end, 'measured')
    if measured['state'] not in ('complete', 'no_data') or measured['counter_resets']:
        raise VpnError('unsupported_meter')
    charged = measured['total_bytes']
    if charged != sum(row['acc_up'] + row['acc_down'] for row in sessions
                      if start is None or start <= row['started_at'] < end):
        raise VpnError('unsupported_meter')
    remaining = policy['limit_bytes']
    if remaining is not None:
        if type(remaining) is not int or not 0 <= remaining <= device_usage.MAX_BYTES:
            raise VpnError('unsupported_meter')
        remaining -= charged
        if remaining <= 0:
            raise VpnError('budget_exhausted')
    opening = None
    if hours is not None:
        opening, closing = grant_hours.window(hours, now)
        used = sum(row['ended_at'] - row['started_at'] + 1 for row in sessions
                   if opening <= row['started_at'] < closing)
        # A new grant has no sessions. Round its cap down, never up, and
        # retain this tighter cap in future windows rather than minting time.
        minutes = (hours['minutes'] * 60 - used) // 60
        if minutes < 1:
            raise VpnError('time_exhausted')
        hours = dict(hours, minutes=minutes)
    proof = (list(policy), start, opening, [list(row) for row in sessions])
    return policy, remaining, hours, proof


def _available(owner, served, selection, document, *, render):
    pool = owner._pool
    try:
        available = pool.candidates()
        if any(available.identities.get(k) != v for k, v in served.identities.items()):
            raise VpnError('access_changed')
        if served.country_plan is not None:
            served.country_plan.check(pool)
        if render:
            pool.approve(selection, confirm=True)
            if served.country_plan is None:
                owner._render(pool.resolve(), served.kind, False, document)
            else:
                served.country_plan.render(pool, served.kind, document, False, False)
        return available
    except Exception:
        raise VpnError('access_changed') from None
    finally:
        pool.revoke()


def _snapshot(conn, meter, owner, served, now):
    key = served.grant_id
    row = conn.execute('SELECT * FROM grants WHERE id=?', (key,)).fetchone()
    if row is None or row['state'] != 'active' or not now < row['expires_at'] <= 253402300799:
        raise VpnError('not_active')
    binding = {tuple(item[:3]): item[3] for item in vpn_grants._keys(row['selection']) if len(item) == 4}
    grant = owner._store._public(row, now)
    if len(binding) != len(grant['selection']) or binding != served.identities:
        raise VpnError('access_changed')
    document = served.checked_policy(vpn_grants._checked_policy(row))
    _, hours = grant_hours.read(row)
    policy, balance, hours, accounts = _budget(conn, meter, key, now, hours)
    expiry = grant['expires_at']
    if policy is not None:
        if len(binding) != 1:
            raise VpnError('unsupported_meter')
        expiry = min(expiry, policy['expires_at'] or expiry)
    if expiry - now < vpn_grants.MIN_TTL:
        raise VpnError('expires_soon')
    report = dict(id=key, kind=served.kind, accesses=len(binding), expires_at=expiry,
                  restricted=document is not None, country_routed=served.country_plan is not None,
                  metered=policy is not None, remaining_bytes=balance,
                  minutes_per_window=hours['minutes'] if hours is not None else None)
    proof = hashlib.sha256(json.dumps([report, accounts], sort_keys=True).encode('ascii'))
    for value in row:
        binary = value if type(value) is bytes else json.dumps(value).encode('ascii')
        proof.update(hashlib.sha256(binary).digest())
    if served.country_plan is not None:
        proof.update(served.country_plan.proof_bytes())
    return report, proof.digest(), row, document, hours, policy


def _move(conn, owner, old, report, document, hours, policy, meter, now):
    """Revoke and insert under a single attached-database write transaction."""
    grants = owner._store
    key = 'grt_' + secrets.token_hex(12)
    token = vpn_grants._PREFIX + secrets.token_urlsafe(vpn_grants.TOKEN_BYTES)
    verifier = vpn_grants._verifier(token)
    if document is not None:
        verifier = vpn_grants._RESTRICTED + verifier
    grants._end(conn, old, now, 'revoked')
    grants._log(conn, now, old['id'], 'replaced')
    conn.execute("INSERT INTO grants(id,verifier,selection,state,created_at,expires_at) "
                 "VALUES (?,?,?,'active',?,?)", (key, verifier, old['selection'], now, report['expires_at']))
    if document is not None:
        text = vpn_grants._policy_text(document)
        conn.execute('UPDATE grants SET destination_policy=?, destination_digest=? WHERE id=?',
                     (text, vpn_grants._policy_digest(key, text), key))
    if hours is not None:
        grant_hours.store(conn, key, 0, hours)
    if policy is not None:
        stamp = int(now)
        conn.execute("UPDATE meter.meta SET value=max(value,?) WHERE key='clock_high'", (now,))
        conn.execute("UPDATE meter.device_policies SET state='revoked',updated_at=? WHERE device_id=?",
                     (stamp, old['id']))
        conn.execute("INSERT INTO meter.device_policies "
                     "(device_id,period,limit_bytes,limit_source,expires_at,state,created_at,updated_at,renewals) "
                     "VALUES (?,'total',?,'measured',?,'active',?,?,0)",
                     (key, report['remaining_bytes'], policy['expires_at'], stamp, stamp))
        meter._log(conn, now, old['id'], 'revoked')
        meter._log(conn, now, key, 'policy_set')
    grants._log(conn, now, key, 'issued')
    grant = grants._public(conn.execute('SELECT * FROM grants WHERE id=?', (key,)).fetchone(), now)
    return dict(grant=grant, url=f'http://127.0.0.1:{owner._server.server_port}/sub/{token}')


def _replace(preview, key, review, revision):
    owner = preview.subscriptions
    applying = review is not None
    if preview.share.describe(key) == 'pending':
        raise VpnError('unclaimed')
    served = next((entry for entry in owner._served.values() if entry.grant_id == key), None)
    if served is None or owner._server is None or owner._store is None or served.kind not in vpn_subscription.KINDS:
        raise VpnError('not_active')
    if served.credentials:
        raise VpnError('credentials_exposed')
    if getattr(preview.desk._listener_usage, 'device', None) == key:
        raise VpnError('session_open')
    # Resolve before taking the writer locks. An approval or vault prompt
    # can fail or outlast the review, so compare again before committing.
    if applying:
        original = owner._store._active_grant(key)
        document = served.checked_policy(vpn_grants._checked_policy(original))
        selection = owner._store._public(original, preview._now())['selection']
        _available(owner, served, selection, document, render=True)
        _guard(preview, revision, review)
    meter = _meter(owner, applying)
    store = owner._store if applying else vpn_grants.GrantStore(owner._data, clock=owner._clock, read_only=True)
    issued = None
    try:
        with store._transaction(write=applying, usage=meter) as conn:
            now, rolled = store._tick(conn, write=applying)
            if rolled:
                raise VpnError('clock_rollback')
            report, fingerprint, old, document, hours, policy = _snapshot(conn, meter, owner, served, now)
            available = _available(owner, served, store._public(old, now)['selection'], document, render=False)
            _guard(preview, revision, review)
            if not applying:
                handle = secrets.token_hex(32)
                owner._replacement_review = _Review(key, revision, now, time.monotonic(),
                                                     hashlib.sha256(handle.encode('ascii')).digest(), fingerprint)
                return dict(report, ok=True, review=handle, valid_seconds=_TTL)
            if not hmac.compare_digest(review.snapshot, fingerprint):
                raise VpnError('plan_changed')
            issued = _move(conn, owner, old, report, document, hours, policy, meter, now)
            new = issued['grant']
            pending = vpn_subscription._Served(new, served.kind, False, available, document, served.country_plan)
            token_hash = vpn_subscription._digest(issued['url'].rsplit('/', 1)[-1])
            # The subscription lock also protects HTTPS claims. The invitation
            # cannot be consumed before both records have committed.
            offer = preview.share.offer(issued, kind=served.kind, minutes=10)
            _guard(preview, revision, review)
            if preview._now() >= report['expires_at']:
                raise VpnError('expires_soon')
    except BaseException:
        if issued is not None:
            preview.share.revoke(issued['grant']['id'])
        raise

    # No rollback to the old token after commit, even if delivery is interrupted.
    try:
        for digest, item in tuple(owner._served.items()):
            if item.grant_id == key:
                item.sealed = None
                del owner._served[digest]
        preview.restore.forget_active(key)
        preview.share.revoke(key)
        _guard(preview, revision, review)
        owner._served[token_hash] = pending
        return dict(ok=True, replaced=key, id=new['id'], kind=served.kind, expires_at=new['expires_at'],
                    invitation=offer['invitation'], minutes=offer['minutes'])
    except Exception:
        with suppress(VpnError):
            owner.revoke(new['id'])
        preview.share.revoke(new['id'])
        raise VpnError('replacement_revoked') from None


def _action(preview, payload):
    owner = preview.subscriptions
    revision = preview.delivery.state()['revision']
    if payload == {'action': 'status'}:
        status = owner.status()
        if status['store'] == 'unavailable':
            raise VpnError('unavailable')
        rows = [dict(id=vpn_grants._grant_id(item['grant']['id']), kind=item['kind'],
                     pending=preview.share.describe(item['grant']['id']) == 'pending',
                     expires_at=item['grant']['expires_at']) for item in status['served']]
        return dict(ok=True, ready=preview.share.ready == 'ready', rows=rows)
    _guard(preview, revision)
    key = vpn_grants._grant_id(payload.get('id'))
    if payload.get('action') == 'preview' and set(payload) == {'action', 'id'}:
        owner._replacement_review = None
        return _replace(preview, key, None, revision)
    if (payload.get('action') != 'apply' or set(payload) != {'action', 'id', 'review', 'confirm', 'confirm_share'}
            or payload['confirm'] is not True or payload['confirm_share'] is not True
            or type(payload['review']) is not str or not re.fullmatch('[a-f0-9]{64}', payload['review'])):
        raise VpnError('confirmation_required')
    review = getattr(owner, '_replacement_review', None)
    if (review is None or review.key != key or review.revision != revision or not hmac.compare_digest(
            review.proof, hashlib.sha256(payload['review'].encode('ascii')).digest())):
        raise VpnError('preview_expired')
    owner._replacement_review = None
    _guard(preview, revision, review)
    return _replace(preview, key, review, revision)


def handler(app, payload):
    """Desktop-only entry point. Never echo exceptions or grant contents."""
    preview = getattr(app, 'vpn_preview', None)
    if preview is None:
        return dict(ok=False, code='disabled')
    if type(payload) is not dict:
        return dict(ok=False, code='invalid_request')
    acquired = []
    try:
        if not preview.lock.acquire(blocking=False):
            raise VpnError('busy')
        acquired.append(preview.lock)
        for lock in (preview.subscriptions._lock, preview.desk.lock):
            if not lock.acquire(blocking=False):
                raise VpnError('busy')
            acquired.append(lock)
        if preview.closed or preview.desk.closed or not preview.delivery.permits_delivery():
            raise VpnError('preview_expired')
        return _action(preview, payload)
    except VpnError as exc:
        return dict(ok=False, code=exc.code if exc.code in _CODES else 'unavailable')
    except Exception:
        return dict(ok=False, code='unavailable')
    finally:
        for lock in reversed(acquired):
            lock.release()
