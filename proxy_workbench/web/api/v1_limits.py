"""Bounded rate, concurrency, per-key quota and idempotency state for the control API."""
from __future__ import annotations

import math
import threading
from collections import OrderedDict, deque
from contextlib import contextmanager

from .v1_errors import ApiError
from proxy_workbench.base.i18n import tr


class RateLimiter:
    """Sliding window per identity and path.  Excess gives 429 and a Retry-After."""

    def __init__(self, clock):
        self._clock = clock
        self._hits = {}
        self._lock = threading.Lock()

    def check(self, bucket, limit, window):
        now = self._clock()
        with self._lock:
            hits = deque(self._hits.get(bucket, ()))
            while hits and hits[0] <= now - window:
                hits.popleft()
            if len(hits) >= limit:
                retry = max(1, int(math.ceil(hits[0] + window - now)))
                self._hits[bucket] = hits
                raise ApiError('E_AUTH_RATE_LIMITED', status=429, retry_after=retry,
                               details={'limit': limit, 'window_seconds': window},
                               action=tr('повторите позже', 'retry later'))
            hits.append(now)
            self._hits[bucket] = hits
            if len(self._hits) > 4096:
                self._hits.pop(next(iter(self._hits)))


class ConcurrencyLimiter:
    """Bounded number of in-flight operations; a slot is always released."""

    def __init__(self, maximum):
        self.maximum = maximum
        self._used = 0
        self._lock = threading.Lock()

    def acquire(self):
        with self._lock:
            if self._used >= self.maximum:
                raise ApiError('E_LIMIT_CONCURRENCY', status=429, retry_after=1,
                               details={'maximum': self.maximum},
                               action=tr('повторите после освобождения слота',
                                         'retry once a slot is free'))
            self._used += 1

    def release(self):
        with self._lock:
            self._used = max(0, self._used - 1)


class KeyQuota:
    """How many operations *one key* may hold at once, from that key's quota.

    :class:`ConcurrencyLimiter` bounds the whole server and has nothing to do
    with a key's own ``concurrency``: before this class existed the field was
    filled by the key store and read by nothing, so a key minted with
    ``{"max_active": 1}`` was answered with HTTP 200 as often as the client
    asked.  The limit is per key id, taken for the whole operation and given
    back when the answer -- body, redirect or event stream -- is finished.

    A key without a quota is never refused here: an empty quota is the
    documented meaning of "whatever its rights allow", and the server-wide
    limiter still bounds the process.
    """

    def __init__(self, clock):
        self._clock = clock
        self._held = {}
        self._lock = threading.Lock()

    def acquire(self, principal):
        limit = getattr(principal, 'concurrency', None) if principal is not None else None
        if principal is None or not limit:
            return None
        limit = int(limit)
        key_id = principal.key_id
        with self._lock:
            held = self._held.get(key_id, 0)
            if held >= limit:
                raise ApiError('E_LIMIT_CONCURRENCY', status=429, retry_after=1,
                               details={'max_active': limit, 'active': held},
                               action=tr('дождитесь окончания текущей операции',
                                         'wait for the running operation to finish'))
            self._held[key_id] = held + 1
        return key_id

    def release(self, key_id):
        if key_id is None:
            return
        with self._lock:
            if self._held.get(key_id):
                self._held[key_id] -= 1

    def active(self, key_id):
        with self._lock:
            return self._held.get(key_id, 0)


class IdempotencyStore:
    """Bounded, expiring record of answered mutations.  One key, one answer."""

    def __init__(self, ttl_s, maximum, clock):
        self.ttl_s = ttl_s
        self.maximum = maximum
        self._clock = clock
        self._records = OrderedDict()
        self._lock = threading.Lock()
        # Only identical mutations share a lock. Hash-striped locks also held
        # unrelated requests, changing their concurrency-limit result.
        self._flight_guard = threading.Lock()
        self._flights = {}

    @contextmanager
    def serialized(self, bucket, key):
        identity = (bucket, key)
        with self._flight_guard:
            entry = self._flights.get(identity)
            if entry is None:
                entry = {'lock': threading.RLock(), 'users': 0}
                self._flights[identity] = entry
            entry['users'] += 1
        try:
            with entry['lock']:
                yield
        finally:
            with self._flight_guard:
                entry['users'] -= 1
                if not entry['users']:
                    self._flights.pop(identity, None)

    def get(self, bucket, key, digest):
        with self._lock:
            record = self._records.get((bucket, key))
            if record is None:
                return None
            # An expired key is forgotten before it is compared: once its TTL
            # is over it may carry a new request, so a different body is a new
            # mutation and not a conflict with an answer nobody keeps anymore.
            if self._clock() - record['at'] > self.ttl_s:
                self._records.pop((bucket, key), None)
                return None
            if record['digest'] != digest:
                raise ApiError('E_CONFLICT_IDEMPOTENCY', status=409,
                               details={'idempotency_key': key},
                               action=tr('используйте новый ключ или тот же запрос',
                                         'use a new key or repeat the same request'))
            return record['response']

    def put(self, bucket, key, digest, response):
        with self._lock:
            self._records[(bucket, key)] = {'digest': digest, 'response': response,
                                            'at': self._clock()}
            self._records.move_to_end((bucket, key))
            while len(self._records) > self.maximum:
                self._records.popitem(last=False)
