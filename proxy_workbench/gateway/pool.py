"""Gateway pool bindings, rotation, reservations and upstream health."""
from __future__ import annotations

import asyncio
import dataclasses
import random
import threading
import time
from collections import Counter, OrderedDict
from pathlib import Path

from . import exit_screen, quarantine as gateway_quarantine
from proxy_workbench.proxies.checks.geography import geoip
from proxy_workbench.proxies.checks import reputation
from proxy_workbench.base import secrets as secretstore
from proxy_workbench.web.api.server import Exports, select
from proxy_workbench.unblock.nodes.model import UnblockError

#: Every upstream transport the gateway can speak.  ``socks5h`` resolves the
#: name at the proxy, ``socks4a`` carries a hostname to a SOCKS4 proxy and
#: ``https`` wraps the connection to the proxy itself in TLS.
SUPPORTED = ('http', 'https', 'socks4', 'socks4a', 'socks5', 'socks5h')
#: Transports whose DNS mode is "the proxy resolves the name".
REMOTE_DNS = ('socks5h', 'socks4a')
STRATEGIES = ('round-robin', 'random', 'health-aware')
STICKY_MODES = ('failover', 'strict')
#: What happens to streams that are already open when a proxy is denied.
REVOKE_POLICIES = ('keep', 'close')

# Health outcomes.  Only the ones in HEALTH_FAULT are a fault of the proxy
# itself; a target that refused must never rest a working upstream.
HEALTH_GOOD = frozenset({'response', 'tunnel_bytes'})
HEALTH_TARGET = frozenset({'upstream_unavailable', 'no_response'})
HEALTH_FAULT = frozenset({'handshake_failed', 'slow_connect', 'upstream_refused', 'closed_empty'})
HEALTH_OUTCOMES = HEALTH_GOOD | HEALTH_TARGET | HEALTH_FAULT
#: Half-life of a gateway health observation, seconds.
HEALTH_DECAY = 300.0
#: A proxy whose last exchange failed waits this long behind the others.
SUSPECT_S = 60
#: Laplace prior, so a proxy nobody tried yet is neither praised nor punished.
HEALTH_PRIOR = 1.0
CACHE_LIMIT = 256
SESSIONS_LIMIT = 10_000
#: Addresses outside of the published list whose counters are still remembered.
DEPARTED_LIMIT = 4_096

SCOPING_KEYS = ('protocol', 'countries', 'anonymity', 'max_latency')


@dataclasses.dataclass(frozen=True)
class Binding:
    """Which pool, generation, profile and policy one listener or client serves.

    A binding pins the generation and profile so publishing another run does
    not silently move an already connected client.  ``policy`` holds
    per-binding knobs: ``max_per_proxy``, ``sticky``, ``strategy`` and the
    scoping filters ``protocol``/``countries``/``anonymity``/``max_latency``,
    which narrow the rows a client may ever be offered.
    """

    pool_id: str = 'default'
    generation: str | None = None
    profile_id: str | None = None
    profile_revision: int | None = None
    policy: dict = dataclasses.field(default_factory=dict)

    def as_dict(self):
        data = dataclasses.asdict(self)
        data['policy'] = {key: (list(value) if isinstance(value, tuple) else value)
                          for key, value in self.policy.items()}
        return data

    def option(self, name, fallback=None):
        value = self.policy.get(name, fallback)
        return fallback if value is None else value

    def scope(self):
        """The filters this binding applies, whatever a client asks for."""
        scope = {}
        for key in SCOPING_KEYS:
            value = self.policy.get(key)
            if value is None:
                continue
            scope[key] = tuple(value) if key == 'countries' and not isinstance(value, str) else value
        return scope


class Lease:
    """A held concurrency slot for one proxy.

    Released exactly once, whether the connection succeeded, failed or was
    cancelled.  ``with lease:`` is the safe form.  ``credentials``
    rides along only until the request that needs it has been written.
    """

    __slots__ = ('pool', 'proxy', 'taken_at', 'credentials', 'exchange', 'attempt', 'session', '_released')

    def __init__(self, pool, proxy, now=None):
        self.pool = pool
        self.proxy = proxy
        self.taken_at = time.monotonic() if now is None else now
        self.credentials = None
        self.exchange = None
        #: Set by :mod:`proxy_workbench.gateway.rotation.automatic` while this exit may still change.
        self.attempt = None
        self.session = None
        self._released = False

    @property
    def released(self):
        return self._released

    def release(self):
        self.credentials = None
        if self._released:
            return
        self._released = True
        self.pool.release(self.proxy)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.release()
        return False


class Pool:
    """Working proxies from one export with rotation, sessions, reservations and health.

    The pool is the gateway's only view of an upstream.  It decides *which*
    proxy, never whether a request succeeded: the gateway reports outcomes and
    the pool turns them into rotation, cool-down and health-aware order.
    """

    def __init__(self, data, filters=None, strategy='round-robin', max_failures=2, cooldown=300,
                 max_per_proxy=0, session_ttl=600, *, sticky='failover', denylist=None,
                 denylist_path=None, denylist_normalizer=None, on_deny='keep',
                 cache_limit=CACHE_LIMIT, bindings=None, default_binding=None,
                 healthy_latency_ms=0):
        if strategy not in STRATEGIES:
            raise ValueError('strategy')
        if sticky not in STICKY_MODES:
            raise ValueError('sticky')
        if on_deny not in REVOKE_POLICIES:
            raise ValueError('on_deny')
        if int(cache_limit) < 1:
            raise ValueError('cache_limit')
        self.data = Path(data)
        self.exports = Exports(self.data / 'exports')
        self.filters = {'protocol': 'all', 'countries': (), 'anonymity': 'any', 'max_latency': 0, **(filters or {})}
        self.strategy = strategy
        self.max_failures = max_failures
        self.cooldown = cooldown
        self.max_per_proxy = max_per_proxy
        self.session_ttl = session_ttl
        self.sticky = sticky
        self.on_deny = on_deny
        self.cache_limit = int(cache_limit)
        self.healthy_latency_ms = healthy_latency_ms
        self.denylist_path = Path(denylist_path) if denylist_path else self.data / 'denylist.txt'
        self.denylist_normalizer = denylist_normalizer
        self.denylist = denylist if denylist is not None else reputation.Denylist.empty()
        self.bindings = dict(bindings or {})
        self.default_binding = default_binding or Binding()
        self.lock = threading.RLock()
        self._refresh_lock = threading.Lock()
        self._quarantine_cache = gateway_quarantine.for_folder(self.data)
        self._screen = exit_screen.for_folder(self.data)
        self._screened = frozenset()
        self._screen_seen = self._screen.blocked
        self._deferred = frozenset()
        self._quarantine_state = 'not_applicable'
        self._quarantine_checked_at = None
        self.quarantined = 0
        self.failures = {}
        self.resting = {}
        self.active = {}
        self.usage = {}
        self.health = {}
        #: The last fault note per proxy; local diagnostics, never published.
        self.reasons = {}
        self.sessions = {}
        self.position = 0
        self.key = None
        self.revision = None
        self.generation = None
        self.status = {}
        #: What the export yielded after transport and filter selection.
        self.source_rows = []
        #: Source rows minus the denylist and public history pauses.
        self.rows = []
        #: ``proxy`` -> row, for everything in :attr:`rows`.
        self.index = {}
        #: (export key, export revision, denylist digest) the rows were built from.
        self.rows_stamp = None
        self.cache = OrderedDict()
        self.denied = set()
        self.revoked = 0
        self.stats = dict(connections=0, failed=0, retries=0, rejected=0, upstream_5xx=0,
                          closed_idle=0, closed_deadline=0, capped=0, denied=0, replay_refused=0)

    # --- export and denylist -------------------------------------------------

    def load_denylist(self):
        """Re-read data/denylist.txt.  Called off the event loop (see ``Gateway``)."""
        path = self.denylist_path
        try:
            stat = path.stat()
            stamp = (stat.st_mtime_ns, stat.st_size)
        except OSError:
            stamp = None
        if stamp == getattr(self, '_denylist_stamp', object()):
            return self.denylist
        try:
            denylist = reputation.Denylist.from_file(path, normalizer=self.denylist_normalizer)
        except OSError:
            denylist = reputation.Denylist.empty()
        known = type(getattr(self, '_denylist_stamp', None)) is tuple
        if denylist.error == 'READ_ERROR' and stamp is not None and known:
            self._denylist_held = getattr(self, '_denylist_held', None) or time.monotonic()
            if time.monotonic() - self._denylist_held < 10:
                return self.denylist            # Replaced at this moment. The rules that were read last go on, and the next look reads.
        self._denylist_held = None
        self._denylist_stamp = object() if denylist.error == 'READ_ERROR' else stamp   # Read again until it can be read.
        return self.set_denylist(denylist)

    def set_denylist(self, denylist):
        """Install a denylist and revoke admissions for everything it now names.

        Revoking an admission is immediate and complete: the proxy leaves the
        servable row list and the filter cache, so no later request can pick it,
        and it is never dialled.  Removing a rule puts the proxy back, because
        the servable list is always *derived* from the export instead of being
        edited in place - a one-way ratchet that only a new publication could
        undo would silently shrink the pool for good.
        Streams that are already open are a separate decision - see
        ``on_deny`` and :meth:`revoke_streams`.
        """
        denylist = denylist if denylist is not None else reputation.Denylist.empty()
        with self.lock:
            self.denylist = denylist
            self._apply_denylist()
        return self.denylist

    def _apply_denylist(self):
        """Recompute the servable rows from the export and the current denylist.

        Caller holds the lock.  The deny decision is taken from the denylist
        alone, so the same call both revokes a new rule and restores a removed
        one, and the ``denied`` set always means "named right now" rather than
        "named at some point".  The stamp makes the common case - a refresh
        tick where neither the export nor the rules moved - a single comparison
        instead of a rebuild.
        """
        blocked = self._screen.blocked
        stamp = (self.exports.key, self.exports.revision, self.denylist.digest, self._deferred, blocked)
        if stamp == self.rows_stamp:
            self._screen_seen = blocked
            return self.denied
        denied = {row['proxy'] for row in self.source_rows
                  if self._rule(row['proxy']) is not None}
        added = denied - self.denied
        if added:
            self.revoked += len(added)
            self.stats['denied'] += len(added)
        self._screened = self._screen.exclusions(self.source_rows, blocked)
        self._screen_seen = blocked
        self.rows_stamp = stamp
        self.denied = denied
        self.rows = [row for row in self.source_rows
                     if row['proxy'] not in denied and row['proxy'] not in self._deferred
                     and row['proxy'] not in self._screened]
        self.quarantined = sum(row['proxy'] not in denied and row['proxy'] in self._deferred
                               for row in self.source_rows) if self._deferred else 0
        # Selection hands out addresses; a credential needs the row.  The index
        # is rebuilt with the rows, so it can never name a proxy the listener
        # would not serve, and looking one up stays O(1) on every connect.
        self.index = {row['proxy']: row for row in self.rows}
        self.cache.clear()
        # Session bindings are left in place on purpose.  A denied address is
        # no longer available, so a failover session re-binds to a working one
        # and a strict session is refused - both of which the sticky mode
        # decides, not the denylist.
        return denied

    def denied_proxies(self):
        with self.lock:
            return sorted(self.denied)

    def allowed(self, proxy):
        """Check the local exclusions in memory, before any network call."""
        if self._screen_seen is not self._screen.blocked:
            with self.lock:
                self._apply_denylist()
        return (proxy not in self._deferred and proxy not in self.denied and proxy not in self._screened
                and self._rule(proxy) is None)

    def _rule(self, proxy):
        return self.denylist.match(proxy)

    def revoke_streams(self, force=None):
        """The proxies whose open streams the caller should close, or an empty list.

        ``keep`` is the default and it is a real decision, not an omission: an
        open stream already has bytes on the wire and cutting it is the user's
        call, not a side effect of adding a rule.  ``close`` is the explicit
        request to drop them.  ``force`` overrides the configured policy for a
        single call, which is what :meth:`Gateway.set_denylist` needs.
        """
        policy = self.on_deny if force is None else ('close' if force else 'keep')
        with self.lock:
            return sorted(self.denied) if policy == 'close' else []

    def refresh(self):
        """Re-read the export and the denylist.  Performs file I/O: not for the event loop."""
        with self._refresh_lock:
            return self._refresh()

    def _refresh(self):
        self._screen.snapshot()
        self.load_denylist()
        rows, status = self.exports.load()
        snapshot = self._quarantine_cache.snapshot(status)
        with self.lock:
            self.status = status
            self._deferred, self._quarantine_state, self._quarantine_checked_at = snapshot
            if self.exports.key != self.key or self.exports.revision != self.revision:
                self.key = self.exports.key
                self.revision = self.exports.revision
                self.generation = (status or {}).get('generation')
                self._forget_departed(rows)
                # The URL scheme is the transport, so https://, socks4a and
                # socks5h are first-class rows now, not filtered away.
                self.source_rows = [row for row in select(rows, self.filters)
                                    if str(row['proxy']).partition('://')[0] in SUPPORTED]
            # Always re-derived, so a rule that was removed lets its proxy back.
            self._apply_denylist()
            # What this listener would serve right now: the denylist and the
            # binding of the default pool.  A named binding narrows from here.
            return self.matching(binding=self.default_binding)

    def _forget_departed(self, rows):
        """Bound what is remembered about addresses that are no longer in the published list. Caller holds the lock.

        Free lists bring new addresses every hour, and each of them left counters behind until the program ended. The
        ones heard from last stay, because a list can lose an address and bring it back.
        """
        listed = {row['proxy'] for row in rows}
        gone = [proxy for proxy in self.usage.keys() | self.health.keys() if proxy not in listed and proxy not in self.active]
        if len(gone) > DEPARTED_LIMIT:
            gone.sort(key=lambda proxy: self.health.get(proxy, {}).get('at', 0.0))
            for proxy in gone[:len(gone) - DEPARTED_LIMIT // 2]:
                for memory in (self.usage, self.health, self.reasons, self.failures, self.resting):
                    memory.pop(proxy, None)

    async def arefresh(self):
        """Refresh off the event loop, so the listener never blocks on a file read."""
        return await asyncio.to_thread(self.refresh)

    # --- selection -----------------------------------------------------------

    def binding_for(self, name=None):
        """The binding a listener or a client serves.  ``default`` is always addressable."""
        if name is None or name == 'default':
            return self.default_binding
        binding = self.bindings.get(name)
        if binding is None:
            raise KeyError(name)
        return binding

    def _bound_rows(self, binding):
        rows = self.rows
        if binding is None:
            return rows
        if binding.generation and binding.generation != self.generation:
            return []
        if binding.profile_id:
            # A pinned profile is served only from an export that declares it;
            # an export without a profile cannot prove the scope, so it fails closed.
            if (self.status or {}).get('profile') != binding.profile_id:
                return []
        if binding.profile_revision:
            if (self.status or {}).get('profile_revision') not in (None, binding.profile_revision):
                return []
        scope = binding.scope()
        if not scope:
            return rows
        return select(rows, {'protocol': 'all', 'countries': (), 'anonymity': 'any',
                             'max_latency': 0, **scope})

    def matching(self, request=None, binding=None):
        """Proxies allowed by the binding, the gateway filters and the denylist.

        Pure in-memory: the export is read by :meth:`refresh` (or
        :meth:`arefresh` off the event loop), never here.
        """
        with self.lock:
            if self._screen_seen is not self._screen.blocked:
                self._apply_denylist()
            source = self._bound_rows(binding)
            if not request:
                return [row['proxy'] for row in source]
            key = (binding.pool_id if binding else '', *sorted(request.items()))
            cached = self.cache.get(key)
            if cached is not None:
                self.cache.move_to_end(key)
                return cached
            query = {'protocol': 'all', 'countries': (), 'anonymity': 'any', 'max_latency': 0, **request}
            value = [row['proxy'] for row in select(source, query)]
            self.cache[key] = value
            while len(self.cache) > self.cache_limit:
                self.cache.popitem(last=False)
            return value

    def available(self, request=None, now=None, binding=None):
        now = time.monotonic() if now is None else now
        limit = self._limit(binding)
        with self.lock:
            return [proxy for proxy in self.matching(request, binding)
                    if self.resting.get(proxy, 0) <= now and self.allowed(proxy)
                    and (not limit or self.active.get(proxy, 0) < limit)]

    def row_for(self, proxy):
        """The published row behind one chosen proxy, or None.

        Selection deals in addresses, but a credential belongs to the *access
        identity* a row was measured with, so the relay looks the row up here.
       Pure in-memory and O(1); a row that is not servable is not
        served, so a denied proxy resolves to nothing.
        """
        with self.lock:
            if self._screen_seen is not self._screen.blocked:
                self._apply_denylist()
            return self.index.get(proxy)

    def _limit(self, binding):
        if binding is not None and binding.policy.get('max_per_proxy'):
            return int(binding.policy['max_per_proxy'])
        return self.max_per_proxy

    def _strategy(self, binding):
        if binding is not None and binding.policy.get('strategy') in STRATEGIES:
            return binding.policy['strategy']
        return self.strategy

    def _sticky(self, binding, sticky):
        if sticky:
            return sticky
        if binding is not None and binding.policy.get('sticky') in STICKY_MODES:
            return binding.policy['sticky']
        return self.sticky

    def health_score(self, proxy, now=None):
        """Decayed success ratio with a Laplace prior, in ``(0, 1)``.

        A proxy nobody tried yet scores ``0.5`` - neither praised for a
        measurement the gateway never made nor punished for one.  Observations
        lose half their weight every ``HEALTH_DECAY`` seconds, so an address
        that stopped working falls out of the ranking on its own.  Only genuine
        upstream faults count against a proxy; a target that refused does not.
        """
        now = time.monotonic() if now is None else now
        record = self.health.get(proxy)
        if not record:
            return 0.5
        weight = 0.5 ** (max(0.0, now - record['at']) / HEALTH_DECAY)
        good = record['ok'] * weight + HEALTH_PRIOR
        bad = record['failed'] * weight + HEALTH_PRIOR
        score = good / (good + bad)
        if self.healthy_latency_ms and record.get('connect_ms'):
            penalty = min(0.25, record['connect_ms'] / (4 * self.healthy_latency_ms))
            score *= 1 - penalty
        return score

    def _choose(self, candidates, strategy, now):
        if strategy == 'random':
            return random.choice(candidates)
        self.position = (self.position + 1) % len(candidates)
        if strategy == 'health-aware':
            # Best observed health wins.  Equal scores - which is every proxy the
            # gateway has not measured yet, and every proxy whose target happened
            # to be down - fall back to the round-robin cursor, so one address
            # cannot starve the rest before any evidence exists.
            start = self.position
            return min(candidates, key=lambda proxy: (-round(self.health_score(proxy, now), 6),
                                                      (candidates.index(proxy) - start) % len(candidates)))
        return candidates[self.position]

    def _session(self, session, now):
        proxy, expires = self.sessions.get(session, (None, 0))
        return proxy if expires > now else None

    def _prune_sessions(self, now):
        if len(self.sessions) <= SESSIONS_LIMIT:
            return
        # Expired bindings go first; if that is not enough the ones that expire
        # soonest go next, so the table is bounded by a number, not by uptime.
        self.sessions = {key: value for key, value in self.sessions.items() if value[1] > now}
        if len(self.sessions) > SESSIONS_LIMIT:
            keep = sorted(self.sessions.items(), key=lambda item: -item[1][1])[:SESSIONS_LIMIT]
            self.sessions = dict(keep)

    def pick(self, exclude=(), request=None, session=None, sticky=None, binding=None):
        """Choose a proxy without taking a slot.  Prefer :meth:`reserve` in a gateway."""
        return self._pick(exclude, request, session, sticky, binding, reserve=False)

    def reserve(self, request=None, exclude=(), session=None, sticky=None, binding=None,
                commit_session=True):
        """Pick a proxy and take its concurrency slot in one indivisible step.

        Doing both together is what keeps parallel connects under
        ``max_per_proxy``: there is no await between the check and the
        reservation, so two clients can never observe the same free slot.
       The caller owns the returned :class:`Lease`.
        """
        return self._pick(exclude, request, session, sticky, binding, reserve=True,
                          commit_session=commit_session)

    def _pick(self, exclude, request, session, sticky, binding, reserve, commit_session=True):
        now = time.monotonic()
        sticky = self._sticky(binding, sticky)
        with self.lock:
            self._prune_sessions(now)
            candidates = [proxy for proxy in self.available(request, now, binding) if proxy not in exclude]
            if session:
                pinned = self._session(session, now)
                if pinned and pinned in candidates:
                    if reserve:
                        self._take(pinned)
                        if commit_session:
                            self.sessions[session] = (pinned, now + self.session_ttl)
                        return Lease(self, pinned)
                    return pinned
                if pinned and sticky == 'strict':
                    # A strict session never silently changes its address: no
                    # free slot for the proxy it is bound to means a refusal.
                    return None
            if not candidates:
                # Every matching proxy is resting.  Refusing outright turned a
                # small pool of flaky public proxies into a gateway that answered
                # 502 instantly for five minutes; the one whose rest ends first
                # is still a better answer than none.
                candidates = self._resting_fallback(request, now, binding, exclude)
                if not candidates:
                    return None
                choice = candidates[0]
            else:
                # One that has just failed waits a minute behind the others. Free
                # lists lose half their proxies within minutes, and clients
                # would otherwise meet each dead one twice in a row.
                candidates = [proxy for proxy in candidates if proxy not in self.failures
                              or now - self.health[proxy]['at'] >= SUSPECT_S] or candidates
                choice = self._choose(candidates, self._strategy(binding), now)
            if session and commit_session:
                self.sessions[session] = (choice, now + self.session_ttl)
            if not reserve:
                return choice
            self._take(choice)
            return Lease(self, choice)

    def bind_session(self, session, proxy, seconds=0):
        """Pin a session only after its upstream tunnel has won the race."""
        with self.lock:
            self.sessions[session] = (proxy, time.monotonic() + max(self.session_ttl, seconds))

    def unbind_session(self, session):
        """Forget the address of a session. Returns it, or None when nothing was pinned."""
        with self.lock:
            proxy, expires = self.sessions.pop(session, (None, 0))
            return proxy if expires > time.monotonic() else None

    def _resting_fallback(self, request, now, binding, exclude):
        """Resting proxies that could serve this request, soonest back first."""
        limit = self._limit(binding)
        resting = [proxy for proxy in self.matching(request, binding)
                   if proxy not in exclude and self.resting.get(proxy, 0) > now and self.allowed(proxy)
                   and (not limit or self.active.get(proxy, 0) < limit)]
        return sorted(resting, key=lambda proxy: self.resting[proxy])

    def _take(self, proxy):
        self.active[proxy] = self.active.get(proxy, 0) + 1

    def acquire(self, proxy):
        """Kept for callers that reserve by hand; :meth:`reserve` is safer."""
        with self.lock:
            self._take(proxy)

    def release(self, proxy):
        with self.lock:
            if self.active.get(proxy, 0) > 1:
                self.active[proxy] -= 1
            else:
                self.active.pop(proxy, None)

    def active_for(self, proxy):
        return self.active.get(proxy, 0)

    # --- health --------------------------------------------------------------

    def connected(self, proxy, connect_ms=0.0):
        """The upstream accepted a connection and finished its handshake.

        This is deliberately *not* a success and it does not clear a failure
        streak: nothing of the target has been proved yet.  Only an
        outcome that carried traffic does that.
        """
        with self.lock:
            record = self.health.setdefault(proxy, {'ok': 0.0, 'failed': 0.0, 'target': 0, 'at': 0.0, 'connect_ms': 0.0})
            record['connect_ms'] = float(connect_ms)
            usage = self.usage.setdefault(proxy, {'ok': 0, 'failed': 0, 'target_failed': 0})
            usage.setdefault('target_failed', 0)

    def outcome(self, proxy, kind, detail=None):
        """Record what the exchange with one upstream actually proved."""
        if kind not in HEALTH_OUTCOMES:
            raise ValueError(kind)
        with self.lock:
            usage = self.usage.setdefault(proxy, {'ok': 0, 'failed': 0, 'target_failed': 0})
            record = self.health.setdefault(proxy, {'ok': 0.0, 'failed': 0.0, 'target': 0, 'at': 0.0, 'connect_ms': 0.0})
            if kind in HEALTH_GOOD:
                usage['ok'] += 1
                record['ok'] += 1
                record['at'] = time.monotonic()
                self.failures.pop(proxy, None)
                self.resting.pop(proxy, None)   # It carries traffic again, so it need not wait behind dead ones.
            elif kind in HEALTH_TARGET:
                # The upstream answered: the target refused.  Not the proxy's fault.
                usage['target_failed'] += 1
                record['target'] += 1
            else:
                usage['failed'] += 1
                record['failed'] += 1
                record['at'] = time.monotonic()
                self.failures[proxy] = self.failures.get(proxy, 0) + 1
                if self.failures[proxy] >= self.max_failures:
                    self.resting[proxy] = time.monotonic() + self.cooldown
                    self.failures.pop(proxy)
            if detail:
                # Kept beside the counters, deliberately *not* in the usage
                # record that ``report()`` and the status page publish: a
                # fault recorded while dialling and a fault recorded after the
                # tunnel was up would otherwise be told apart by the mere
                # presence of a word, which is the same leak as a different
                # counter (see ``UNUSABLE``).
                self.reasons[proxy] = detail

    def reason(self, proxy):
        """The local note on the last fault of one proxy, or None.

        For an operator reading a log.  Never published: ``report()`` and
        ``snapshot()`` stay identical for every unusable upstream.
        """
        with self.lock:
            return self.reasons.get(proxy)

    def ok(self, proxy):
        """A target answered: the only evidence that counts as working."""
        self.outcome(proxy, 'response')

    def failed(self, proxy):
        """A fault of the upstream itself."""
        self.outcome(proxy, 'handshake_failed')

    def report(self, proxy):
        with self.lock:
            return dict(self.usage.get(proxy, {'ok': 0, 'failed': 0, 'target_failed': 0}))

    # --- visibility ----------------------------------------------------------

    def snapshot(self, top=20):
        """Counters only: no file access, so it is safe from any thread.

        The event loop must use :meth:`asnapshot` when it wants a fresh export;
        a blocking read on the loop is what made the old status page stall
        every client (F16, "safe snapshot from the event loop").
        """
        now = time.monotonic()
        with self.lock:
            busiest = sorted(self.usage.items(), key=lambda item: (-item[1]['ok'], item[1]['failed']))[:top]
            return dict(self.stats,
                        proxies=len(self.rows), available=len(self.available(now=now)),
                        resting=sum(until > now for until in self.resting.values()),
                        sessions=sum(expires > now for _, expires in self.sessions.values()),
                        active=sum(self.active.values()),
                        denied=len(self.denied), revoked=self.revoked,
                        quarantined=self.quarantined, quarantine_state=self._quarantine_state,
                        quarantine_checked_at=self._quarantine_checked_at,
                        generation=self.generation,
                        binding=self.default_binding.as_dict(),
                        strategy=self.strategy, sticky=self.sticky, on_deny=self.on_deny,
                        denylist_rules=self.denylist.rules, denylist_digest=self.denylist.digest,
                        top=[dict(proxy=proxy, active=self.active.get(proxy, 0),
                                  health=round(self.health_score(proxy, now), 3), **counts)
                             for proxy, counts in busiest])

    async def asnapshot(self, top=20):
        await self.arefresh()
        return self.snapshot(top)

    def state(self):
        """Everything a GUI or an API needs to show the binding and the policy."""
        with self.lock:
            return dict(self.snapshot(), filters=dict(self.filters),
                        bindings={name: value.as_dict() for name, value in self.bindings.items()},
                        profile=self.status.get('profile') if self.status else None,
                        export_state=(self.status or {}).get('state'),
                        export_valid_until=(self.status or {}).get('valid_until'))


class FixedPool(Pool):
    """Exits the owner already has: personal servers, their local ports, paid proxies.

    `exits` holds `scheme://[user:password@]host:port` strings, or objects with
    `proxy` and an optional two-letter `country`. Nothing reads the public export.

    Paid providers often sell one address with many logins, and each login is another
    exit. The second and later logins of an address are named `scheme://host:port#2`.
    """

    def __init__(self, data, exits, **options):
        from proxy_workbench.proxies.checks.engine import normalize_custom
        # Local rules may name these exits by hostname or by a private address.
        super().__init__(data, **{'max_failures': 3, 'cooldown': 30, 'denylist_normalizer': normalize_custom,
                                  **options})
        self._logins = {}
        rows, names, count = {}, {}, Counter()
        for item in exits:
            item = item if type(item) is dict else dict(proxy=item)
            try:
                bare, user, password = secretstore.split_userinfo(item.get('proxy')) or (None, None, None)
                endpoint = secretstore.parse_endpoint(bare)
                mode = secretstore.auth_mode_for(endpoint.scheme, username=user, password=password)
                countries = geoip.parse_countries(item.get('country') or '')
            except (secretstore.SecretError, ValueError, TypeError, AttributeError):
                raise UnblockError('rotation_exit') from None
            if endpoint.scheme not in SUPPORTED or len(countries) > 1:
                raise UnblockError('rotation_exit')
            login = mode, user, password
            proxy = names.get((endpoint.canonical, login))
            if proxy is None:
                count[endpoint.canonical] += 1
                number = count[endpoint.canonical]
                proxy = endpoint.canonical if number == 1 else f'{endpoint.canonical}#{number}'
                names[endpoint.canonical, login] = proxy
            rows[proxy] = dict(proxy=proxy, protocol=endpoint.scheme, host=endpoint.host, port=endpoint.port,
                               country=countries[0] if countries else None)
            if mode != secretstore.MODE_NONE:
                self._logins[proxy] = login
        if not rows:
            raise UnblockError('rotation_exit')
        self.source_rows = list(rows.values())
        self.load_denylist()

    def _rule(self, proxy):
        return self.denylist.match(proxy.partition('#')[0])

    def refresh(self):
        with self._refresh_lock:
            self.load_denylist()
            return self.matching()

    def matching(self, request=None, binding=None):
        request = request or {}
        if request.get('max_latency') or request.get('anonymity', 'any') != 'any':
            return []  # These exits were never measured, so they cannot promise either.
        protocol, countries = request.get('protocol', 'all'), request.get('countries') or ()
        with self.lock:
            return [row['proxy'] for row in self.rows if protocol in ('all', row['protocol'])
                    and (not countries or row['country'] in countries)]

    def credentials_for(self, row, scheme):
        login = self._logins.get(row['proxy'])
        if login is None:
            return None
        mode, user, password = login
        access = secretstore.Access('rotation', '', mode, None, 1, 0.0)
        with secretstore.ResolvedAccess(access, mode, user, password) as resolved:
            return secretstore.transport_credentials(access, resolved, scheme=scheme)
