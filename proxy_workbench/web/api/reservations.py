"""Per-key pool leases, candidate selection and reservation feedback."""
from __future__ import annotations

import json
import secrets as random_source
import sqlite3
import threading

from . import v1 as apiv1
from proxy_workbench.proxies.export import service as exportsvc
from .collections import _close
from .service import _api_code, _error_status
from proxy_workbench.base.i18n import tr
from proxy_workbench.proxies.checks.engine import PUBLIC_ACCESS


#: How long a lease lives when the caller did not say.  The route declares
#: ``ttl_s`` as required, so this only covers a body that reached the service
#: without one (a direct internal call); the API layer answers such a body with
#: its own validation error before it gets here.
DEFAULT_LEASE_TTL_S = 300

#: What the caller may report about a lease it gives back.
LEASE_STATES = ('returned', 'lost', 'consumed')


class Reservations:
    """Live leases over the members of a pool: a promise about capacity.

    A lease takes its addresses *out* of the pool for the life of the lease.
    Before this registry the three reservation routes answered from the
    published snapshot and read nothing they were given: ``lease_id``,
    ``ttl_s`` and ``state`` were dropped, so two acquires of one pool handed out
    the same addresses and a made-up ``lease_id`` renewed and released a lease
    that never existed (F29, acceptance 5).

    Ownership is per key: a lease belongs to the key that took it, and renewing
    or releasing someone else's answers like a lease that does not exist, so a
    key cannot learn that another key is holding anything.  An expired lease is
    free again on the next call -- the TTL is the whole expiry policy, checked
    lazily rather than by a sweeper, so a lease can never be stranded by a
    process that stopped.

    The registry lives in the service, which is the process that hands the
    addresses out.  A restart forgets it, so two servers on one database would
    still both lease.
    """

    def __init__(self, clock=None):
        from .server import time
        self._clock = clock or time.time
        self._lock = threading.RLock()
        self._leases = {}
        self._by_pool = {}

    def now(self):
        return float(self._clock())

    def acquire(self, pool_id, key_id, candidates, count, ttl_s):
        """Free the addresses nobody holds.  Returns (lease, retry_after_s)."""
        now = self.now()
        limit = max(1, int(count or 1))
        with self._lock:
            self._expire(now)
            held = self._by_pool.get(pool_id) or {}
            taken = {proxy for record in held.values() for proxy in record['proxies']}
            free = [row for row in candidates if row.get('proxy') not in taken][:limit]
            if not free:
                soonest = min((record['expires_at'] for record in held.values()), default=None)
                return None, (max(0.0, soonest - now) if soonest is not None else None)
            lease_id = 'lease-' + random_source.token_hex(8)
            record = {
                'lease_id': lease_id, 'pool_id': pool_id, 'key_id': key_id,
                'proxies': [row.get('proxy') for row in free], 'rows': free,
                'acquired_at': now, 'expires_at': now + max(1, int(ttl_s or 0)),
                'state': 'active', 'renewed_at': None, 'released_at': None,
            }
            self._leases[lease_id] = record
            self._by_pool.setdefault(pool_id, {})[lease_id] = record
            return record, None

    def renew(self, lease_id, pool_id, key_id, ttl_s):
        record = self._owned(lease_id, pool_id, key_id)
        now = self.now()
        with self._lock:
            self._expire(now)
            if record['lease_id'] not in self._leases:
                raise _no_lease(lease_id, pool_id)
            record['expires_at'] = now + max(1, int(ttl_s or 0))
            record['renewed_at'] = now
        return dict(record)

    def release(self, lease_id, pool_id, key_id, state='returned'):
        if state not in LEASE_STATES:
            raise apiv1.field_error('state', ', '.join(LEASE_STATES))
        record = self._owned(lease_id, pool_id, key_id)
        with self._lock:
            self._expire(self.now())
            if record['lease_id'] not in self._leases:
                raise _no_lease(lease_id, pool_id)
            self._drop(lease_id)
        record = dict(record)
        record['state'] = state
        record['released_at'] = self.now()
        return record

    def held(self, pool_id=None):
        """The live leases, for a status answer and for tests."""
        with self._lock:
            self._expire(self.now())
            records = list(self._leases.values()) if pool_id is None else \
                list((self._by_pool.get(pool_id) or {}).values())
            return [dict(record) for record in records]

    def forget(self, key_id=None):
        """Drop the leases of one key (or of every key)."""
        with self._lock:
            for lease_id in [lease_id for lease_id, record in self._leases.items()
                             if key_id is None or record['key_id'] == key_id]:
                self._drop(lease_id)

    def _owned(self, lease_id, pool_id, key_id):
        with self._lock:
            self._expire(self.now())
            record = self._leases.get(lease_id)
        # A foreign lease and a lease that never existed answer alike.
        if record is None or record['pool_id'] != pool_id or record['key_id'] != key_id:
            raise _no_lease(lease_id, pool_id)
        return record

    def _expire(self, now):
        for lease_id in [lease_id for lease_id, record in self._leases.items()
                         if record['expires_at'] <= now]:
            record = self._leases[lease_id]
            record['state'] = 'expired'
            self._drop(lease_id)

    def _drop(self, lease_id):
        record = self._leases.pop(lease_id, None)
        if record is None:
            return None
        holders = self._by_pool.get(record['pool_id'])
        if holders is not None:
            holders.pop(lease_id, None)
            if not holders:
                self._by_pool.pop(record['pool_id'], None)
        return record


def _no_lease(lease_id, pool_id):
    return apiv1.ApiError('E_STATE_NOT_FOUND', status=404,
                          details={'lease_id': lease_id, 'pool_id': pool_id},
                          action=tr('аренды нет, она истекла или принадлежит другому ключу',
                                     'the lease is gone: it expired or belongs to another key'))


def _lease_body(lease, action, available=None):
    """One lease, as the three reservation routes answer it."""
    from .server import time
    now = time.time()
    body = {'action': action, 'lease_id': lease['lease_id'], 'pool_id': lease['pool_id'],
            'key_id': lease['key_id'], 'state': lease['state'],
            'granted': len(lease['proxies']),
            'acquired_at': lease['acquired_at'], 'expires_at': lease['expires_at'],
            'ttl_s': round(max(0.0, lease['expires_at'] - now), 3),
            'items': [dict(row) for row in lease['rows']]}
    if lease.get('renewed_at') is not None:
        body['renewed_at'] = lease['renewed_at']
    if lease.get('released_at') is not None:
        body['released_at'] = lease['released_at']
    if available is not None:
        body['available'] = available
    return body


def _caller_key_id(call):
    principal = getattr(call, 'principal', None)
    return getattr(principal, 'key_id', None) or 'anonymous'


class ReservationOperationsMixin:
    """Apply lease operations to the registry owned by this service."""

    def _op_reservations_acquire(self, call):
        """Take the addresses out of the pool for the life of a lease.

        The three reservation routes used to answer from the published snapshot
        and to ignore everything the body said: ``lease_id``, ``ttl_s`` and
        ``state`` were read and dropped, nothing was reserved, and two acquires
        of one pool handed out the same addresses -- a made-up ``lease_id``
        renewed and released a lease that never existed (F29, acceptance 5).
        """
        pool_id = str((call.body or {}).get('pool_id') or '')
        body = call.body or {}
        count = int(body.get('count') or 1)
        ttl_s = int(body.get('ttl_s') or 0) or DEFAULT_LEASE_TTL_S
        candidates = self._pool_candidates(call, pool_id)
        lease, retry_in = self.reservations.acquire(pool_id, _caller_key_id(call),
                                                    candidates, count, ttl_s)
        if lease is None:
            raise apiv1.ApiError('E_LIMIT_QUEUE', status=429,
                                 retry_after=max(1, int(retry_in or 0)),
                                 details={'pool_id': pool_id, 'available': 0,
                                          'count': count, 'retry_after_s': max(1, int(retry_in or 0))},
                                 action=tr('пул полностью арендован: повторите после освобождения '
                                           'или истечения TTL',
                                           'the pool is fully leased: retry after a lease is '
                                           'released or expires'))
        return _lease_body(lease, 'acquire', len(candidates))

    def _op_reservations_lease(self, call):
        """Renew a lease this key holds.  Someone else's lease is not found."""
        body = call.body or {}
        pool_id = str(body.get('pool_id') or '')
        lease_id = str(body.get('lease_id') or '')
        ttl_s = int(body.get('ttl_s') or 0) or DEFAULT_LEASE_TTL_S
        lease = self.reservations.renew(lease_id, pool_id, _caller_key_id(call), ttl_s)
        return _lease_body(lease, 'lease', None)

    def _op_reservations_release(self, call):
        """Give the addresses back, and say what became of the lease."""
        body = call.body or {}
        pool_id = str(body.get('pool_id') or '')
        lease_id = str(body.get('lease_id') or '')
        state = str(body.get('state') or 'returned')
        lease = self.reservations.release(lease_id, pool_id, _caller_key_id(call), state)
        return _lease_body(lease, 'release', None)

    def _op_reservations_feedback(self, call):
        """Bounded target-aware feedback on one pool member.

        What the pool can store is the member's own phase: a positive report
        puts it back in service, a negative one parks it in cooldown.  The
        per-target detail the route accepts has nowhere to live -- there is no
        feedback table -- so it is echoed back as ``stored: false`` with the
        reason instead of being dropped in silence.
        """
        from proxy_workbench.gateway.rotation import pools as pools_module
        body = call.body or {}
        pool_id = str(body.get('pool_id') or '')
        endpoint_id = str(body.get('endpoint_id') or '')
        ok = bool(body.get('ok'))
        conn = self.writable_connection()
        try:
            store = pools_module.PoolStore(conn)
            store.require(pool_id)
            if store.member(pool_id, endpoint_id) is None:
                raise apiv1.ApiError('E_STATE_NOT_FOUND', status=404,
                                     details={'pool_id': pool_id, 'endpoint_id': endpoint_id})
            if ok:
                state = pools_module.MEMBER_ACTIVE
                store.set_member_state(pool_id, endpoint_id, state)
            else:
                # The rest starts now. Without its start the next refill ended it at once.
                state = pools_module.MEMBER_COOLDOWN
                store.set_member_state(pool_id, endpoint_id, state, released_at=self.clock())
            conn.commit()
        except apiv1.ApiError:
            raise
        except Exception as exc:
            code = getattr(exc, 'code', None) or 'E_STATE_NOT_FOUND'
            raise apiv1.ApiError(_api_code(code), status=_error_status(code),
                                 details={'pool_id': pool_id, 'endpoint_id': endpoint_id},
                                 message=str(exc)) from None
        finally:
            _close(conn)
        unstored = {name: body[name] for name in ('latency_ms', 'target_id', 'error_code')
                    if body.get(name) is not None}
        return {'pool_id': pool_id, 'endpoint_id': endpoint_id, 'ok': ok,
                'member_state': state, 'recorded': True, 'reputation_changed': False,
                'note': tr('отзыв применён к пулу, глобальная репутация не меняется',
                           'the feedback was applied to the pool; global reputation is unchanged'),
                'not_stored': ({'fields': sorted(unstored),
                                'reason': 'no feedback table in the schema'} if unstored else {})}

    def _pool_candidates(self, call, pool_id):
        """The addresses *this* pool can serve right now, best first.

        A reservation is about one pool.  The old implementation answered from
        the published snapshot and used ``pool_id`` for nothing but the scope
        check, so a lease over a pool of collection B handed out addresses of
        collection A.  The rows are the pool's own members and the admission is
        the shared contract's, never a second calculation here.
        """
        from proxy_workbench.base import admission as core
        from proxy_workbench.gateway.rotation import pools as pools_module
        body = call.body or {}
        store, conn = self._pool_store()
        try:
            if store is None:
                raise apiv1.ApiError('E_STATE_NOT_FOUND', status=409,
                                     details={'reason': 'no readable database'},
                                     action=tr('откройте папку данных программы',
                                               'open the program data folder first'))
            spec = store.require(pool_id)
            serving = [member.endpoint_id for member in store.members(pool_id)
                       if member.state in (pools_module.MEMBER_ACTIVE,
                                           pools_module.MEMBER_RESERVE)]
        except apiv1.ApiError:
            raise
        except Exception as exc:
            code = getattr(exc, 'code', None) or 'E_STATE_NOT_FOUND'
            raise apiv1.ApiError(_api_code(code), status=_error_status(code),
                                 details={'pool_id': pool_id}, message=str(exc)) from None
        finally:
            _close(conn)
        if not serving:
            return []
        profile = str(body.get('profile_id') or spec.profile_id)
        max_age = int(body.get('max_age_seconds') or 0) or core.DEFAULT_MAX_AGE_SECONDS
        policy = core.Policy(max_age_seconds=max_age,
                             exclude_hosting=bool(body.get('exclude_hosting')),
                             allow_missing_identity=True)
        # The measurement network is the one the engine pins for a profile
        # (``snapshot_network``), not a guess: a row measured on another network
        # is not comparable with this pool and must not be leased as if it were.
        scope = core.Scope(spec.collection_id, profile, int(spec.profile_revision or 1),
                           self._profile_network(profile))
        conn = self.connection()
        try:
            marks = ','.join('?' * len(serving))
            found = conn.execute(
                'SELECT e.id AS endpoint_id, e.canonical AS proxy, r.payload AS payload '
                'FROM endpoints e LEFT JOIN results r ON r.endpoint_id = e.id '
                f'AND r.profile_id = ? WHERE e.id IN ({marks}) ORDER BY e.canonical',
                (profile, *serving)).fetchall() if conn is not None else []
        except sqlite3.Error:
            found = []
        finally:
            _close(conn)
        rows = []
        for record in found:
            if not record['payload']:
                continue
            try:
                row = json.loads(record['payload'])
            except (TypeError, ValueError):
                continue
            row['proxy'] = row.get('proxy') or record['proxy']
            row['endpoint_id'] = row.get('endpoint_id') or record['endpoint_id']
            rows.append(row)
        selection = core.select(rows, scope, PUBLIC_ACCESS, policy, self.clock())
        # The same presentation a published row carries, so a leased address and
        # a downloaded one cannot disagree about its age or its verdict.
        return [{'proxy': str(row.get('proxy')),
                 'endpoint_id': row.get('endpoint_id'),
                 'age_seconds': row.get('age_seconds'),
                 'admission_reason': row.get('admission_reason'),
                 'score': row.get('score'),
                 'country': row.get('country'),
                 'latency_ms': row.get('latency_ms')}
                for row in exportsvc.attach_admission(selection.admitted, selection)]

    def _profile_network(self, profile_id):
        """The measurement network of a profile, from its own stored config."""
        conn = self.connection()
        try:
            row = conn.execute('SELECT config FROM profiles WHERE id=?',
                               (profile_id,)).fetchone() if conn is not None else None
        except sqlite3.Error:
            row = None
        finally:
            _close(conn)
        if row is None:
            return None
        try:
            config = json.loads(row[0] or '{}')
        except (TypeError, ValueError):
            config = {}
        from proxy_workbench.proxies.checks.engine import snapshot_network
        return snapshot_network(config)
