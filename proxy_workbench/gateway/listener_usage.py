"""One owner-confirmed grant per loopback listener. No client attribution."""
from __future__ import annotations

import hashlib
import math
from pathlib import Path
import secrets
import threading
import time

from proxy_workbench.vpn.sharing import (
    meter as device_meter, usage as device_usage, grant_hours, grants as vpn_grants,
)
from proxy_workbench.base import route_policy
from proxy_workbench.vpn import personal as vpn_personal
from proxy_workbench.proxies.own.desk import PersonalError
from proxy_workbench.vpn.exits import VpnError


REVOKE_CHECK_INTERVAL = 0.5
REVOKE_CHECK_TIMEOUT = 1.5


def _grant_snapshot(data, pinned, *, clock=None):
    """Verify the pin and policy together without exposing the verifier to the listener."""
    device, key = pinned
    grants = vpn_grants.GrantStore(data, clock=clock or time.time, read_only=True)
    expires_at, policy, hours = grants.listener_snapshot(device, key, include_hours=True)
    if policy is not None and type(policy) is not route_policy.Policy:
        raise VpnError('denied')
    return expires_at, policy.document() if policy is not None else None, hours


class GrantGuard:
    """One-way revocation latch and read-only off-loop verifier for a metered listener."""

    def __init__(self, data, pinned, *, session, meter, expires_at=None, destination_document=None,
                 interval=REVOKE_CHECK_INTERVAL, timeout=REVOKE_CHECK_TIMEOUT, clock=None, hours=(0, None)):
        self._data = Path(data)
        self._device, self._key = pinned
        self._session = session
        self._meter = meter
        self.interval = float(interval)
        self.timeout = float(timeout)
        self._clock = clock
        self._lock = threading.Lock()
        self._revoked = False
        self._expires_at = expires_at
        self._destination_document = destination_document
        self._hours = hours
        self._time_limit = None

    def time_remaining(self):
        """A pinned deadline independent of SQLite and immune to clock rollback."""
        with self._lock:
            limit = self._time_limit
        if limit is None:
            return None
        start, wall_end, mono_end = limit
        try:
            now = float((self._clock or time.time)())
            if not math.isfinite(now) or now < start:
                return 0.0
            return max(0.0, min(wall_end - now, mono_end - time.monotonic()))
        except Exception:
            return 0.0

    @property
    def destination_policy(self):
        # The gateway receives its own compiled policy. An empty rule set
        # denies every destination and must remain distinct from no policy.
        if self._destination_document is not None:
            return route_policy.Policy(self._destination_document)
        return None

    @property
    def revoked(self) -> bool:
        if self.time_remaining() == 0:
            self.revoke()
        with self._lock:
            return self._revoked

    def revoke(self) -> bool:
        """Irreversibly latch revocation; returns True only on the first transition."""
        with self._lock:
            if self._revoked:
                return False
            self._revoked = True
            return True

    def next_delay(self) -> float:
        with self._lock:
            if self._revoked:
                return 0.0
            expires_at = self._expires_at
        delay = self.interval
        if expires_at is not None:
            try:
                now = float((self._clock or time.time)())
            except Exception:
                return 0.0
            if not math.isfinite(now) or now >= expires_at:
                return 0.0
            delay = min(delay, max(0.05, expires_at - now))
        remaining = self.time_remaining()
        return delay if remaining is None else min(delay, remaining)

    def verify_sync(self, access=None, vault=None) -> bool:
        """Check live vault identity, grant, measured policy, and open session off-loop."""
        if self.revoked:
            return False
        try:
            if access is not None and vault is not None:
                if getattr(vault, 'locked', False) or getattr(vault, 'expired', False):
                    self.revoke()
                    return False
                identity = hashlib.sha256(
                    repr(access.as_row()).encode() + getattr(vault, 'unlock_id', b'')
                ).digest().hex()
                if access.id != self._key[0] or access.access_revision != self._key[1] or identity != self._key[3]:
                    self.revoke()
                    return False
            clock = self._clock or time.time
            expires_at, document, hours = _grant_snapshot(self._data, (self._device, self._key), clock=clock)
            if document != self._destination_document or hours != self._hours:
                self.revoke()
                return False
            usage = device_usage.DeviceUsageStore(self._data, clock=clock, read_only=True)
            with usage._transaction(write=False) as conn:
                mono = time.monotonic()
                now, rolled = usage._tick(conn, write=False)
                policy = conn.execute(
                    'SELECT state, limit_source, expires_at FROM device_policies WHERE device_id=?',
                    (self._device,),
                ).fetchone()
                if (rolled or policy is None or policy['state'] != 'active'
                        or policy['limit_source'] != 'measured'
                        or (policy['expires_at'] is not None and int(now) >= policy['expires_at'])):
                    self.revoke()
                    return False
                sess = conn.execute(
                    'SELECT device_id, source_kind, meter_id, state, started_at FROM sessions WHERE session_id=?',
                    (self._session,),
                ).fetchone()
                if (sess is None or sess['state'] != 'open' or sess['device_id'] != self._device
                        or sess['source_kind'] != 'local_gateway' or sess['meter_id'] != self._meter):
                    self.revoke()
                    return False
                if policy['expires_at'] is not None:
                    expires_at = min(expires_at, float(policy['expires_at']))
                if hours[1] is not None:
                    with self._lock:
                        limit = self._time_limit
                    if limit is None:
                        cutoff = grant_hours.deadline(conn, self._device, hours[1], now,
                                                       session=self._session, started=sess['started_at'])
                        limit = (sess['started_at'], cutoff, mono + (cutoff - now))
                    if limit[0] != sess['started_at'] or now >= limit[1] or time.monotonic() >= limit[2]:
                        self.revoke()
                        return False
                    with self._lock:
                        if self._time_limit is None:
                            self._time_limit = limit
            with self._lock:
                if self._revoked:
                    return False
                self._expires_at = expires_at
                return True
        except Exception:
            self.revoke()
            return False


def options(desk, body):
    """Offer active measured grants bound to one selected access. No token lookup."""
    if set(body) != {'id', 'revision', 'storage'}:
        raise PersonalError('invalid_request')
    try:
        key, = vpn_personal._selection([body])
    except VpnError:
        raise PersonalError('invalid_request') from None
    data = desk.path.parent
    try:
        with desk.lock:
            available = vpn_personal.PersonalPool(desk)._available({key})
            if key not in available:
                return []
            grant, _ = available[key]
            identity = (*key, grant.identity.hex())
        grants = vpn_grants.GrantStore(data, read_only=True)
        with grants._transaction(write=False) as conn:
            now, rolled = grants._tick(conn, write=False)
            if rolled:
                return []
            fields = 'id, selection, expires_at'
            if vpn_grants._schema(conn) == vpn_grants._HOURS_SCHEMA:
                fields += ', hours_policy, hours_revision, hours_digest'
            rows = conn.execute(f"SELECT {fields} FROM grants "
                                "WHERE state='active' AND expires_at>? ORDER BY expires_at, id LIMIT ?",
                                (now, vpn_grants.MAX_ACTIVE + 1)).fetchall()
            if len(rows) > vpn_grants.MAX_ACTIVE:
                raise VpnError('unavailable')
            matches = [(vpn_grants._grant_id(row['id']), row['expires_at'], grant_hours.read(row)[1]) for row in rows
                       if vpn_grants._keys(row['selection']) == [identity]]
        if not matches:
            return []
        usage = device_usage.DeviceUsageStore(data, read_only=True)
        with usage._transaction(write=False) as conn:
            now, rolled = usage._tick(conn, write=False)
            if rolled:
                return []
            result = []
            for device, expiry, hours in matches:
                policy = conn.execute(
                    "SELECT expires_at,period,limit_bytes FROM device_policies WHERE device_id=? AND state='active' "
                    "AND limit_source='measured' AND (expires_at IS NULL OR expires_at>?) "
                    "AND NOT EXISTS (SELECT 1 FROM sessions WHERE device_id=? AND state='open')",
                    (device, now, device)).fetchone()
                if policy is not None:
                    # Use the same measured period as admission. Neither an
                    # unfinished session nor a boundary overlap refunds bytes.
                    limit = policy['limit_bytes']
                    if limit is not None:
                        if type(limit) is not int or not 0 < limit <= device_usage.MAX_BYTES:
                            continue
                        start, end = device_usage.period_window(now, policy['period'])
                        measured, _ = usage._evaluate_buckets_for_budget(conn, device, start, end, 'measured')
                        charged = measured['total_bytes'] + measured['unfinished_bytes'] + measured['overlap_bytes']
                        if charged >= limit:
                            continue
                    until = expiry if policy['expires_at'] is None else min(expiry, policy['expires_at'])
                    if hours is not None:
                        try:
                            until = min(until, grant_hours.deadline(conn, device, hours, now))
                        except VpnError:
                            continue
                    if math.isfinite(until) and now < until < 253402300800:
                        result.append(dict(id=device, expires_at=until))
            return result
    except VpnError as exc:
        if exc.code == 'not_created':
            return []
        raise PersonalError('device_denied') from None
    except (OSError, ValueError, TypeError, KeyError, OverflowError):
        raise PersonalError('device_denied') from None


def binding(desk, body, item, store, access):
    """Pin the live identity before a new access hold makes it over-limit."""
    if body.keys() - {'ids', 'confirm', 'device_id', 'hard_limit', 'save_traffic', 'media_domains',
                      'blocklist_digest', 'asset_cache_origins'} or body.get('hard_limit', True) is not True:
        raise PersonalError('invalid_request')
    try:
        device = device_meter.validate_device_id(body['device_id'])
        if not device.startswith('grt_'):
            raise VpnError('invalid_device_id')
        key = (item['id'], item['revision'], item['storage'])
        # A vault prompt can outlive a reservation or credential change in
        # another desk. Revalidate under the private store's write lock.
        grant, current = vpn_personal.PersonalPool(desk)._available({key})[key]
        if current != item or grant != vpn_personal._Grant.capture(item, store, access):
            raise VpnError('denied')
        return device, (*key, grant.identity.hex())
    except Exception:
        raise PersonalError('device_denied') from None


def start(data, pinned):
    """Claim the meter from zero *before* opening the port, after vault prompts."""
    device, key = pinned
    try:
        # Public status omits the vault identity. Compare the exact single
        # grant binding without authorizing a token or reading its verifier.
        expires_at, document, hours = _grant_snapshot(data, pinned)
        usage = ListenerUsage(device_usage.DeviceUsageStore(data), device)
        if hours[1] is not None:
            # Do not claim a session for an out-of-hours request. Admission
            # rechecks inside the claimed session before binding the port.
            with usage.store._transaction(write=False) as conn:
                now, rolled = usage.store._tick(conn, write=False)
                if rolled:
                    raise VpnError('clock_rollback')
                grant_hours.deadline(conn, device, hours[1], now)
        result = usage.store.start_session(device, usage.session, source_kind='local_gateway',
                                           meter_id=usage.meter, require_access=True)
        # Only an explicit null permits an unlimited session. Never re-read
        # the policy outside the claim transaction to obtain a newer limit.
        remaining = result.get('remaining_bytes', False)
        if remaining is not None and (type(remaining) is not int or remaining <= 0):
            usage.finish()
            raise VpnError('denied')
        usage.limit = remaining
        usage.guard = GrantGuard(data, pinned, session=usage.session, meter=usage.meter, expires_at=expires_at,
                                 destination_document=document, hours=hours)
        if not usage.guard.verify_sync():
            usage.finish()
            raise VpnError('denied')
        return usage
    except VpnError as exc:
        code = {'budget_exhausted': 'budget_exhausted', 'session_already_open': 'busy'}.get(exc.code)
        raise PersonalError(code or 'device_denied') from None
    except Exception:
        raise PersonalError('device_denied') from None


class ListenerUsage:
    """Retain just the final counters for a retry if the usage store is busy."""

    def __init__(self, store, device):
        self.store = store
        self.device = device
        self.retrying = False
        self.session = 'ses_' + secrets.token_hex(16)
        self.meter = 'gw-' + secrets.token_hex(16)
        self.counts = None
        self.guard = None

    def controls_port(self, device, guard):
        """Only the currently open, finite, single-device session can be paused."""
        limit = getattr(self, 'limit', None)
        return (type(limit) is int and 0 < limit <= device_usage.MAX_BYTES
                and self.counts is None and not self.retrying
                and isinstance(guard, GrantGuard) and self.guard is guard
                and device == self.device == guard._device
                and self.session == guard._session and self.meter == guard._meter
                and not guard.revoked)

    def capture(self, counts, observed):
        if self.guard is not None:
            self.guard.revoke()
        self.counts = {key: counts[key] for key in ('bytes_up', 'bytes_down', 'failed_bytes', 'requests', 'errors')}
        self.counts['verified'] = counts['verified'] is True and counts['bytes_up'] + counts['bytes_down'] == observed

    def _settled(self):
        # A previous disconnect may have committed and then lost the
        # acknowledgement. Never accept another device's settlement.
        with self.store._transaction(write=False) as conn:
            row = conn.execute('''SELECT acc_up,acc_down,acc_failed,acc_requests,acc_errors,verified
                FROM sessions WHERE session_id=? AND device_id=? AND meter_id=?
                AND source_kind='local_gateway' AND state='settled' ''',
                               (self.session, self.device, self.meter)).fetchone()
            fields = ('bytes_up', 'bytes_down', 'failed_bytes', 'requests', 'errors', 'verified')
            return row is not None and tuple(row) == tuple(self.counts[key] for key in fields)

    def finish(self):
        if self.guard is not None:
            self.guard.revoke()
        try:
            if self.counts is None:  # Binding the port failed.
                self.store.mark_interrupted(self.session)
            elif not self.retrying or not self._settled():
                self.store.end_session(self.session, meter_id=self.meter, **self.counts)
        except Exception:
            self.retrying = True
            raise PersonalError('device_usage_unavailable') from None
