"""An explicitly enabled loopback listener for one checked private access."""
import asyncio
from collections import deque
import contextlib
from contextvars import ContextVar
from dataclasses import dataclass
from datetime import date
import secrets
import sys
import threading
import time
from urllib.parse import unquote_to_bytes

from proxy_workbench.gateway import server as gateway
from . import check as personal_check
from proxy_workbench.base import private_dial as personal_dial, route_policy, secrets as vaults
from ..checks import engine


QUEUE_TIMEOUT = 15


def asset_cache_from_request(body, endpoint, access, country):
    """Build a fresh cache for one explicitly approved listener, never from client-supplied credentials."""
    if 'asset_cache_origins' not in body:
        return None
    origins = body['asset_cache_origins']
    if (not hasattr(gateway.Gateway, '_asset_cache_admit')
            or type(origins) is not list or not 1 <= len(origins) <= 8
            or any(type(value) is not str or value != value.strip() for value in origins)):
        raise ValueError('invalid_request')
    from proxy_workbench.gateway.http_asset_cache import HttpAssetCache, HttpAssetCacheConfig
    config = HttpAssetCacheConfig(enabled=True, allowed_origins=tuple(origins),
                                  pinned_upstream=endpoint.canonical, owner_id=access.id,
                                  owner_session=secrets.token_hex(16), exit_country=country or '')
    if config.pinned_upstream != endpoint.canonical:
        raise ValueError('invalid_request')
    return HttpAssetCache(config)


_MEDIA_SUFFIXES = (
    b'.jpg', b'.jpeg', b'.jfif', b'.png', b'.apng', b'.gif', b'.webp', b'.avif', b'.bmp', b'.ico',
    b'.svg', b'.svgz', b'.tif', b'.tiff', b'.heic', b'.heif', b'.jxl',
    b'.mp4', b'.m4v', b'.mov', b'.webm', b'.mkv', b'.avi', b'.mpg', b'.mpeg', b'.ogv', b'.flv',
    b'.3gp', b'.m3u8', b'.m4s', b'.mpd', b'.mp3', b'.m4a', b'.ogg', b'.oga', b'.wav', b'.flac',
    b'.aac', b'.opus', b'.weba', b'.woff', b'.woff2', b'.otf', b'.ttf', b'.ttc', b'.eot',
)


class MediaFilter:
    """One explicitly enabled listener. Only a count leaves the filter."""

    def __init__(self, names):
        domains = set()
        for value in names:
            host = route_policy._host(value)
            if not isinstance(host, str) or '.' not in host or host in domains:
                raise ValueError('invalid_request')
            domains.add(host)
        self.domains = frozenset(domains)
        self.blocked = 0

    @classmethod
    def from_request(cls, body):
        enabled, names = body.get('save_traffic', False), body.get('media_domains', [])
        if type(enabled) is not bool or type(names) is not list or len(names) > 100 or (names and not enabled):
            raise ValueError('invalid_request')
        return cls(names) if enabled else None

    def blocks(self, host, url=None):
        # SOCKS5 decoded IDNA. Compare its original ASCII name, never
        # resolving it or trying to infer a domain from an IP address.
        name = host if host.isascii() else host.encode('idna').decode('ascii')
        blocked = name.lower().removesuffix('.') in self.domains
        if url is not None:
            # The gateway already required absolute HTTP form. Strip the
            # query before finding the path, including a slash in a query.
            authority, _, path = url[7:].partition('?')[0].partition('#')[0].partition('/')
            if '?' in host or '#' in host:
                # Absolute URL with a query and no slash after the authority.
                name, _ = gateway.split_target(authority, 80)
                blocked = name.lower().removesuffix('.') in self.domains
            blocked = blocked or unquote_to_bytes(path).lower().endswith(_MEDIA_SUFFIXES)
        if blocked:
            self.blocked += 1
        return blocked


class _ClientReader(asyncio.StreamReader):
    # at_eof() stays false until a buffered request body has been consumed.
    peer_eof = False

    def feed_eof(self):
        self.peer_eof = True
        super().feed_eof()


@dataclass(eq=False, repr=False)
class _Client:
    reader: _ClientReader
    writer: asyncio.StreamWriter
    admitted: bool = False
    setup_failure: str | None = None
    quality_started: float | None = None


class _ProviderSlots:
    """One listener, shared with checks of the same provider on a separate loop."""

    def __init__(self, key, limit):
        self.key = key
        self._lock = threading.Lock()
        self._limit = limit
        self._clients = self._checks = self._timeouts = 0
        self._waiting = deque()
        self._closed = False

    def set_limit(self, limit):
        with self._lock:
            self._limit = limit

    def close(self):
        with self._lock:
            self._closed = True

    def permits_cache(self):
        with self._lock:
            return not self._closed and self._limit != 0

    def _full(self):
        return self._limit is not None and self._clients + self._checks >= self._limit

    def snapshot(self):
        with self._lock:
            return dict(limit=self._limit, active=self._clients, checks=self._checks,
                        queued=len(self._waiting), limited=self._full(), timed_out=self._timeouts)

    def take_check(self):
        with self._lock:
            # A finishing check must not immediately take a slot owed to a
            # waiting client. Other free slots remain available to checks.
            # Once the listener drains, the check queue enforces its own
            # validated limits without depending on this old gate.
            if ((not self._closed or self._clients) and self._limit is not None
                    and self._clients + self._checks + len(self._waiting) >= self._limit):
                return False
            self._checks += 1
            return True

    def release_check(self):
        with self._lock:
            self._checks -= 1

    async def admit(self, client, maximum):
        loop = asyncio.get_running_loop()
        deadline = loop.time() + QUEUE_TIMEOUT
        with self._lock:
            # Disconnect closes admission from another thread before the
            # listener loop cancels handlers. Never reply with a proxy failure
            # if a new or waiting client observes that cancellation first.
            if self._closed:
                raise asyncio.CancelledError
            if self._limit == 0 or len(self._waiting) >= maximum:
                raise gateway.UpstreamError('NO_PROXIES')
            if not self._waiting and not self._full():
                self._clients += 1
                client.admitted = True
                return
            self._waiting.append(client)
        try:
            while True:
                with self._lock:
                    if self._closed:
                        raise asyncio.CancelledError
                    # A queued half-close cancels admission. Paused reads can
                    # hide a FIN behind a large body, so decline those too.
                    if (self._limit == 0 or client.reader.peer_eof
                            or client.reader.exception() or client.writer.is_closing()
                            or not client.writer.transport.is_reading()):
                        raise gateway.UpstreamError('NO_PROXIES')
                    remaining = deadline - loop.time()
                    if remaining <= 0:
                        self._timeouts += 1
                        raise gateway.UpstreamError('NO_PROXIES')
                    if self._waiting[0] is client and not self._full():
                        self._clients += 1
                        client.admitted = True
                        return
                # Check peer closure without consuming any request body.
                await asyncio.sleep(min(.05, remaining))
        finally:
            with self._lock:
                self._waiting.remove(client)

    def release(self, client):
        with self._lock:
            if client.admitted:
                client.admitted = False
                self._clients -= 1


class _PrivatePool(gateway.Pool):
    """A fixed selection. Even /status must never read a public export."""

    def __init__(self, data, endpoint, access=None, asset_cache=None):
        super().__init__(data, max_per_proxy=16, max_failures=3, cooldown=30)
        row = dict(proxy=endpoint.canonical)
        if asset_cache is not None:
            row.update(access_id=access.id, access_revision=access.access_revision,
                       country=asset_cache.config.exit_country)
        self.source_rows = [row]
        self.set_denylist(engine.load_local_denylist(data))

    def refresh(self):
        return self.matching()

    def _resting_fallback(self, request, now, binding, exclude):
        # The only approved access must complete its cooldown before reuse.
        return []

    async def asnapshot(self, top=20):
        return self.snapshot(0)


class _PrivateGateway(gateway.Gateway):
    _client = ContextVar('personal_gateway_client')

    def __init__(self, data, bind, endpoint, access, vault, expires, slots, traffic_budget=None, media_filter=None,
                 domain_blocklist=None, asset_cache=None, grant_guard=None, upstream_dns=None, client_token=None, via=None):
        cache_options = {'asset_cache': asset_cache} if asset_cache is not None else {}
        super().__init__(_PrivatePool(data, endpoint, access, asset_cache), bind=bind, attempts=1, max_clients=24,
                         private=True, token=client_token, token_origin='generated' if client_token else None,
                         drain_timeout=0, idle_timeout=90, traffic_budget=traffic_budget, **cache_options)
        self.endpoint, self.access, self.vault = endpoint, access, vault
        self.expires = date.fromisoformat(expires) if expires else None
        self.slots = slots
        self.via = via
        self._upstream_dns = upstream_dns
        self._media_filter = media_filter
        self._domain_blocklist = domain_blocklist
        self._grant_guard = grant_guard
        if grant_guard is not None:
            self.pool.route_policy = grant_guard.destination_policy
        self._grant_enforced = False
        self._grant_watcher = None
        self._hours_timer = None
        self._grant_check_future = None
        self._grant_check_started = 0.0
        self._grant_server = None
        self._phone_paused = False
        self.network_limit = None

    def start_grant_monitor(self, server):
        if self._grant_guard is None:
            return
        self._grant_server = server
        loop = asyncio.get_running_loop()
        remaining = self._grant_guard.time_remaining()
        if remaining is not None:
            # A database verification may be pending at the cutoff. The
            # local monotonic timer can cancel tunnels without waiting for it.
            self._hours_timer = loop.call_later(remaining, self._revoke_now)
        self._grant_watcher = loop.create_task(self._grant_monitor_loop())

    def _cancel_hours_timer(self):
        if self._hours_timer is not None:
            self._hours_timer.cancel()
            self._hours_timer = None

    def _revoke_now(self):
        guard = self._grant_guard
        if guard is None:
            return
        self._cancel_hours_timer()
        guard.revoke()
        self.slots.close()
        if self._asset_cache is not None:
            self._asset_cache.invalidate()
            self._asset_cache.clear()
        if self._grant_server is not None:
            self._grant_server.close()
        if self._grant_enforced:
            return
        self._grant_enforced = True
        current = asyncio.current_task()
        for task in list(self.tasks):
            if task is current or task.done():
                continue
            task.cancel()

    async def _run_grant_check_once(self):
        guard = self._grant_guard
        if guard is None:
            return True
        if self.shutting_down or guard.revoked:
            self._revoke_now()
            return False
        loop = asyncio.get_running_loop()
        fut = self._grant_check_future
        if fut is None or fut.done():
            self._grant_check_started = loop.time()
            fut = loop.run_in_executor(None, guard.verify_sync, self.access, self.vault)
            self._grant_check_future = fut

            def _cleanup(done):
                if self._grant_check_future is done:
                    self._grant_check_future = None
                # A cancelled handshake can leave a shielded verification
                # running. Its negative result still applies to every relay.
                if self.shutting_down:
                    return
                try:
                    valid = not done.cancelled() and done.result()
                except Exception:
                    valid = False
                if not valid or guard.revoked:
                    self._revoke_now()

            fut.add_done_callback(_cleanup)
        remaining = max(0.0, self._grant_check_started + guard.timeout - loop.time())
        try:
            ok = await asyncio.wait_for(asyncio.shield(fut), timeout=remaining)
        except Exception:
            self._revoke_now()
            return False
        if not ok or self.shutting_down or guard.revoked:
            self._revoke_now()
            return False
        return True

    async def _check_grant(self, *, fresh=False):
        guard = self._grant_guard
        if guard is None:
            return True
        if self.shutting_down or guard.revoked:
            self._revoke_now()
            return False
        requested_at = asyncio.get_running_loop().time()
        in_flight = self._grant_check_future is not None and not self._grant_check_future.done()
        started_before = self._grant_check_started < requested_at
        if not await self._run_grant_check_once():
            return False
        if fresh and in_flight and started_before:
            return await self._run_grant_check_once()
        return True

    async def _grant_monitor_loop(self):
        guard = self._grant_guard
        while not self.shutting_down:
            delay = guard.next_delay()
            if delay > 0:
                await asyncio.sleep(delay)
            if self.shutting_down:
                return
            limit = self.network_limit
            resume = limit.resume_observation() if limit and not limit.permits() and not self._phone_paused else None
            if not await self._check_grant(fresh=bool(resume)):
                return
            if (resume and self._idle_device() and await asyncio.to_thread(limit.allowed)
                    and self._idle_device() and not self._phone_paused and limit is self.network_limit):
                limit.permits(resume=resume)

    def can_admit_device(self):
        guard = self._grant_guard
        return (guard is not None and not self.shutting_down and self._grant_server.is_serving()
                and not guard.revoked and guard.next_delay() > 0 and self.slots.permits_cache()
                and self.traffic_budget is not None and not self.traffic_budget.exhausted
                and (not self.expires or self.expires >= date.today()))

    def _idle_device(self):
        return not (self.tasks or self.streams or self._live) and self.can_admit_device()

    def interrupt_clients(self):
        pending = [task for task in self.tasks if not task.done()]
        for task in pending:
            writer = self.connections.get(task)
            if writer is not None:
                with contextlib.suppress(OSError, RuntimeError):
                    gateway._abort_writer(writer)
            if not task.cancelling():
                task.cancel()
        return pending

    def _admission_paused(self):
        return (self._phone_paused or self._broker_quality is not None and self._broker_quality.stopped is not None
                or self.network_limit is not None and not self.network_limit.permits())

    async def set_phone_pause(self, paused, authorized):
        """Change admission on this same listener loop. Never reset a budget or a guard."""
        guard = self._grant_guard
        if (type(paused) is not bool or self._phone_paused == paused or guard is None
                or guard.revoked or self.shutting_down or not authorized()):
            return False
        if paused:
            # Keep the socket bound so a different process cannot take the port.
            # Admission closes before any await, including queued handshakes.
            self._phone_paused = True
            pending = self.interrupt_clients()
            if pending:
                await asyncio.wait(pending)
            return not self.tasks and not self.streams

        # A pause does not stop the grant monitor or the hours timer.
        if not await self._check_grant(fresh=True):
            return False
        if (not self._idle_device() or self._grant_guard is not guard
                or not self._phone_paused or not authorized()):
            return False
        self._phone_paused = False
        return True

    async def handle(self, reader, writer):
        if self._admission_paused() or self._grant_guard is not None and self._grant_guard.revoked:
            gateway._abort_writer(writer)
            return
        # The handshake may run in a wait_for child task. Hold the same slot
        # through relay, including a failed or cancelled client acknowledgement.
        client = _Client(reader, writer)
        token = self._client.set(client)
        try:
            await super().handle(reader, writer)
        finally:
            self._client.reset(token)
            self.slots.release(client)

    async def connect(self, *args, **kwargs):
        client = self._client.get(None)
        if client is None or client.admitted or self.shutting_down or self._admission_paused():
            raise gateway.UpstreamError('NO_PROXIES')
        if self._grant_guard is not None and not await self._check_grant(fresh=True):
            raise gateway.UpstreamError('NO_PROXIES')
        await self.slots.admit(client, self.max_clients)
        if self.shutting_down or self._admission_paused() or (self._grant_guard is not None and not await self._check_grant(fresh=True)):
            raise gateway.UpstreamError('NO_PROXIES')
        if self._broker_quality is not None:
            client.quality_started = time.monotonic()
        return await super().connect(*args, **kwargs)

    def _record_quality(self, ok):
        if self._broker_quality is not None:
            client = self._client.get(None)
            if client is not None and client.quality_started is not None:
                self._broker_quality.record(ok, time.monotonic() - client.quality_started)
                client.quality_started = None

    def _handshake_failed(self, proxy, error):
        # A single private access has one attempt per client. Keep its verdict
        # on that client, never on a listener shared by overlapping handshakes.
        client = self._client.get()
        if isinstance(error, gateway.ProxyRejected):
            client.setup_failure = 'connection'
            super()._handshake_failed(proxy, error)
        elif isinstance(error, gateway.TargetRefused):
            client.setup_failure = 'destination'
            self.pool.outcome(proxy, 'upstream_unavailable')
        elif not (isinstance(error, gateway.UpstreamError) and str(error) == 'NO_PROXIES'):
            client.setup_failure = 'unknown'

    def _finish_setup_error(self, exchange, exc):
        client = self._client.get(None)
        cause = client.setup_failure if client else None
        if cause is None or isinstance(exc, asyncio.CancelledError):
            # Admission, local policy, shutdown or a client leaving the queue.
            exchange.finish('stopped')
        else:
            self._record_quality(False)
            exchange.failure_cause = cause
            exchange.finish('error')

    def _relay_health(self, exchange, proxy, kind, status):
        if self._broker_quality is not None:
            # TLS payloads stay opaque. For HTTP only the final code counts.
            good = kind == 'tunnel_bytes' if status is None else (
                self._broker_quality.accepts(status) if self._broker_quality.limits.http_allowed_codes
                else status < 400)
            self._record_quality(good)
        if kind in ('closed_empty', 'no_response') or (kind == 'upstream_refused' and status is None):
            # A silent tunnel or interrupted response cannot identify the peer
            # that closed first. Preserve the byte charge and the prior streak.
            exchange.failure_cause = 'unknown'
            return
        if status is not None and status >= 400:
            # Through SOCKS the login already succeeded. Even a 407 then
            # belongs to the site, just as in an explicit access check.
            if status == 407 and self.endpoint.scheme in ('http', 'https'):
                exchange.failure_cause = 'connection'
            else:
                exchange.failure_cause = 'destination'
                kind = 'upstream_unavailable'
        super()._relay_health(exchange, proxy, kind, status)

    def _current_payload(self):
        # Keep SQLite on the GUI side. Edits to this access require stopping
        # the listener. Every new connection also rechecks the vault revision.
        access = self.access
        if not access.secret_ref or self.vault.state(access.secret_ref) != vaults.STATE_READY:
            raise gateway.UpstreamError('NO_PROXIES')
        payload = self.vault.get(access.secret_ref)
        if payload.revision != access.access_revision:
            raise gateway.UpstreamError('NO_PROXIES')
        return payload

    def _read_access(self):
        access = self.access
        payload = self._current_payload()
        with vaults.ResolvedAccess(access, access.mode, payload.username, payload.password) as resolved:
            return vaults.transport_credentials(access, resolved, scheme=self.endpoint.scheme)

    def _cache_policy(self):
        # Both the file and the OS vault can block. No credential crosses back to the loop.
        self._current_payload()
        return engine.load_local_denylist(self.pool.data)

    async def _asset_cache_admit(self):
        """Check rights on a direct hit and again after waiting for another response."""
        if self._admission_paused():
            return False
        if self._grant_guard is not None and not await self._check_grant(fresh=True):
            self.asset_cache.invalidate()
            return False
        try:
            rules = await asyncio.to_thread(self._cache_policy)
        except (vaults.SecretError, gateway.UpstreamError, OSError, ValueError):
            self.asset_cache.invalidate()
            return False
        # Vault reads may have waited for a prompt. Recheck the grant and
        # its destination document before releasing even a cached response.
        if self._grant_guard is not None and not await self._check_grant(fresh=True):
            self.asset_cache.invalidate()
            return False
        if (self._admission_paused() or rules.error or rules.invalid or rules.match(self.endpoint.canonical)
                or self.access.id != self.asset_cache.config.owner_id
                or not self.slots.permits_cache() or self.shutting_down
                or (self._grant_guard is not None and self._grant_guard.revoked)
                or (self.expires and self.expires < date.today())):
            self.asset_cache.invalidate()
            return False
        if rules.digest != self.pool.denylist.digest:
            # A new rule may name the upstream's resolved IP. Never reuse
            # cached bytes until the normal tunnel path rechecks that address.
            self.asset_cache.invalidate()
            self.pool.set_denylist(rules)
        return True

    def _asset_cache_context(self, request, session, binding, writer):
        if self._admission_paused() or self._grant_guard is not None and self._grant_guard.revoked:
            if self._asset_cache is not None:
                self._asset_cache.invalidate()
            return None
        return super()._asset_cache_context(request, session, binding, writer)

    def enter_asset_replay(self):
        if self._admission_paused() or self._grant_guard is not None and self._grant_guard.revoked:
            return False
        return super().enter_asset_replay()

    async def _tunnel(self, proxy, host, port, forward):
        if proxy != self.endpoint.canonical or (self.expires and self.expires < date.today()):
            raise gateway.UpstreamError('NO_PROXIES')
        # Never pass local or metadata destinations to an upstream.
        # Apply the same terminal-dot normalization as the destination rules.
        ip = engine._source_ip_literal(host.removesuffix('.'))
        if (engine._is_blocked_source_hostname(host) or (ip and engine._is_blocked_source_ip(ip))
                or not 1 <= port <= 65535 or any(ord(char) < 33 or char in '/@?#%' for char in host)):
            raise gateway.UpstreamError('NO_PROXIES')
        rules = await asyncio.to_thread(engine.load_local_denylist, self.pool.data)
        if rules.error or rules.match(proxy):
            raise gateway.UpstreamError('NO_PROXIES')
        if self.via is not None and not self.via.allowed(host, port, forward, rules):
            raise gateway.DestinationDenied('NO_PROXIES')
        if self._grant_guard is not None:
            from proxy_workbench.network.corporate.pac_gateway import PACGrant, direct_address
            guard = self._grant_guard
            if isinstance(guard, PACGrant):
                if (self.pool.route_policy is not guard or not guard.active or forward
                        or port != 443 or host not in guard.hosts):
                    raise gateway.UpstreamError('NO_PROXIES')
                if host in guard.direct:
                    # No upstream resolution, proxy handshake or credential read.
                    # Keep the same slot, budget, cancellation and relay monitor.
                    address = await direct_address(host, rules)
                    if not await self._check_grant(fresh=True) or self._admission_paused():
                        raise gateway.UpstreamError('NO_PROXIES')
                    stream = await asyncio.open_connection(address, 443, limit=gateway.MAX_HEAD)
                    try:
                        if not await self._check_grant(fresh=True) or self._admission_paused():
                            raise gateway.UpstreamError('NO_PROXIES')
                        return stream, None
                    except BaseException:
                        stream[1].close()
                        raise
        if self._upstream_dns is not None:
            address = await self._upstream_dns(self.endpoint)
        elif self._grant_guard is not None:
            # Device grants, network assignments and PAC keep their own pin.
            address = await personal_check.resolve_address(self.endpoint)
        else:
            address = await personal_check.resolve_address(self.endpoint, dual=True)

        def recheck():
            if (self.shutting_down or self._admission_paused() or self._grant_guard is not None
                    or self.expires and self.expires < date.today()
                    or self.traffic_budget is not None and self.traffic_budget.exhausted):
                raise gateway.UpstreamError('NO_PROXIES')

        address = personal_dial.select(self.endpoint, address, rules, recheck)
        if address is None:
            raise gateway.UpstreamError('NO_PROXIES')
        try:
            auth = await asyncio.to_thread(self._read_access)
        except vaults.SecretError:
            raise gateway.UpstreamError('NO_PROXIES') from None
        if self._grant_guard is not None and not await self._check_grant(fresh=True):
            raise gateway.UpstreamError('NO_PROXIES')
        if self._admission_paused():
            raise gateway.UpstreamError('NO_PROXIES')
        if self._broker_quality is not None:
            # One selected account, one DNS snapshot, one successful TCP
            # connection at most. Only an unrouteable pre-TLS dial can repeat.
            tries = self._broker_quality.limits.max_tries
            if isinstance(address, personal_dial.Route):
                address.dial_limit = tries
            elif tries > 1:
                address = personal_dial.Route(personal_dial.Pair(address, address), recheck, dial_limit=tries)
        if self.via is not None:
            return await self.via.connect(proxy, address, auth)
        stream = await gateway.open_tunnel(proxy, host, port, forward, credentials=auth, connect_address=address)
        return stream, auth

    async def shutdown(self, grace=None):
        self.shutting_down = True
        self._cancel_hours_timer()
        watcher, self._grant_watcher = self._grant_watcher, None
        if watcher is not None and not watcher.done():
            watcher.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await watcher
        check_fut, self._grant_check_future = self._grant_check_future, None
        check_finished = True
        if check_fut is not None and not check_fut.done():
            try:
                await asyncio.wait_for(asyncio.shield(check_fut), timeout=0.25)
            except (asyncio.CancelledError, Exception):
                check_finished = False
                check_fut.cancel()
        report = await super().shutdown(grace=grace)
        if self._grant_guard is not None and check_finished:
            with contextlib.suppress(RuntimeError, OSError):
                await asyncio.get_running_loop().shutdown_default_executor()
        return report


class PersonalListener(gateway.Background):
    def __init__(self, data, endpoint, access, vault, expires, *, port=0, traffic_budget=None, provider_budget=None,
                 provider_key='', provider_limit=None, media_filter=None, domain_blocklist=None, asset_cache=None,
                 device_limit=None, grant_guard=None, upstream_dns=None, network_handoff=None, udp_associate=None,
                 protected=False, client_timeout=None, client_limit=None, backlog=100, prefer_connect=False,
                 broker_limits=None, via=None):
        if via is not None and (not protected or endpoint.scheme != 'https' or port != 0
                                or any(option is not None for option in (grant_guard, upstream_dns, udp_associate,
                                       network_handoff, asset_cache, media_filter, domain_blocklist))):
            raise ValueError('incompatible_private_port')
        self.via = via
        if (type(backlog) is not int or not 1 <= backlog <= 100 or type(prefer_connect) is not bool
                or prefer_connect and endpoint.scheme not in ('http', 'https')
                or (backlog != 100 or prefer_connect or broker_limits is not None) and (protected or network_handoff is not None
                    or udp_associate is not None or grant_guard is not None or asset_cache is not None)):
            raise ValueError('invalid_listener_options')
        self.broker_limits = broker_limits
        self.backlog = backlog
        self._prefer_connect = prefer_connect
        if client_timeout is not None or client_limit is not None:
            if (udp_associate is not None or network_handoff is not None or protected
                    or client_timeout is not None and (type(client_timeout) is not int or not 1 <= client_timeout <= 8)
                    or client_limit is not None and (type(client_limit) is not int or not 1 <= client_limit <= 24)):
                raise ValueError('invalid_client_limits')
        self._client_timeout = client_timeout
        self._client_limit = client_limit
        # VPN requests still choose an ephemeral port. A reviewed local
        # import can reserve a non-privileged port with a fresh password.
        if type(protected) is not bool or protected and (
                type(port) is not int or (port != 0 and not 1024 <= port <= 65535)
                or network_handoff is not None or udp_associate is not None or grant_guard is not None):
            raise ValueError('incompatible_private_port')
        self.protected_binding = secrets.token_hex(16) if protected else None
        # Bind explicit VPN replacement consent to this ordinary listener,
        # never to a reusable TCP port. Custom modes must be stopped at source.
        ordinary = not protected and port == 0 and not prefer_connect and backlog == 100 and broker_limits is None
        self.replace_binding = secrets.token_hex(16) if ordinary and all(
            option is None for option in (network_handoff, udp_associate, grant_guard, device_limit,
                                          upstream_dns, asset_cache, media_filter, domain_blocklist)
        ) else None
        if udp_associate is not None and any(option is not None for option in
                (grant_guard, device_limit, upstream_dns, network_handoff, asset_cache, media_filter, domain_blocklist)):
            raise ValueError('incompatible_udp_mode')
        self._udp_associate = udp_associate
        if network_handoff is not None:
            # The replacement is born paused. It can only claim the reviewed
            # grant, the reserved socket and the unused part of the old ceiling.
            prior = network_handoff.listener.gateway
            target = network_handoff.target
            if (grant_guard is None or type(device_limit) is not int or device_limit <= 0
                    or not target.matches(grant_guard) or asset_cache is not None
                    or network_handoff.sock.getsockname() != ('127.0.0.1', port)):
                raise ValueError('invalid_handoff')
            device_limit = min(device_limit, prior.traffic_budget.remaining_bytes)
            if device_limit <= 0:
                raise ValueError('budget_exhausted')
            media_filter, domain_blocklist = prior._media_filter, prior._domain_blocklist
        self.replay_binding = secrets.token_hex(16) if asset_cache is not None else None
        # A replacement listener for the same grant never inherits phone rights.
        self.phone_binding = (secrets.token_hex(16) if grant_guard is not None
                              and type(device_limit) is int and device_limit > 0 else None)
        self.access_id = access.id
        self.provider_budget = provider_budget
        if provider_budget is not None:
            traffic_budget = provider_budget.budget
        self._device_only = device_limit is not None and traffic_budget is None
        if self._device_only:
            from proxy_workbench.base.traffic_budget import TrafficBudget
            traffic_budget = TrafficBudget(device_limit)
        elif device_limit is not None:
            traffic_budget.pin_session_limit(device_limit)
        self.slots = _ProviderSlots(provider_key, provider_limit)
        super().__init__(data, host='127.0.0.1', port=port, lan=False, endpoint=endpoint,
                         token=gateway.new_gateway_token() if protected else None,
                         access=access, vault=vault, expires=expires, traffic_budget=traffic_budget,
                         slots=self.slots, media_filter=media_filter, domain_blocklist=domain_blocklist,
                         asset_cache=asset_cache, grant_guard=grant_guard, upstream_dns=upstream_dns,
                         network_handoff=network_handoff, **({'via': via} if via is not None else {}))

    def _new_loop(self):
        if sys.platform == 'win32' and self.phone_binding is not None:
            # Windows cannot move a dup()ed listening socket between IOCPs on
            # handoff. This metered mode is capped at 24 clients, well within
            # SelectorEventLoop limits, keeping ownership continuous without
            # SO_REUSEADDR or a free-port window.
            return asyncio.SelectorEventLoop()
        return super()._new_loop()

    def close(self):
        self.slots.close()
        super().close()

    def _make_gateway(self, data, bind, **options):
        return _PrivateGateway(data, bind, **options)

    async def _listen(self, data, *, bind, token, network_handoff=None, **options):
        if self._udp_associate is None:
            if self.protected_binding is not None and not token:
                raise ValueError('missing_local_password')
            server_gateway = await asyncio.to_thread(self._make_gateway, data, bind, client_token=token, **options)
            # Configure the new service before binding even a predictable
            # fixed port. No already-running listener is ever modified.
            server_gateway._prefer_connect = self._prefer_connect
            if self.broker_limits is not None:
                from proxy_workbench.gateway.rotation.broker_limits import Quality
                server_gateway._broker_quality = Quality(self.broker_limits)
            if self._client_limit is not None:
                server_gateway.max_clients = self._client_limit
            if self._client_timeout is not None:
                server_gateway.handshake_timeout = self._client_timeout
                server_gateway.connect_timeout = self._client_timeout
                server_gateway.response_timeout = self._client_timeout
                server_gateway.idle_timeout = self._client_timeout
        else:
            from .udp import UdpGateway
            server_gateway = await asyncio.to_thread(UdpGateway, data, bind, approval=self._udp_associate, **options)

        def protocol():
            return asyncio.StreamReaderProtocol(_ClientReader(limit=gateway.MAX_HEAD), server_gateway.handle)

        loop = asyncio.get_running_loop()
        if network_handoff is None:
            # POSIX can reuse a closed fixed port while old connections
            # drain in TIME_WAIT. Never share a listening socket.
            # Linux requires reuse on both sides of a stop/reservation
            # handoff, even for an originally ephemeral metered port.
            reuse = ((self.protected_binding is not None and bind.port != 0 and sys.platform != 'win32')
                     or (self.phone_binding is not None and sys.platform == 'linux'))
            server = await loop.create_server(protocol, '127.0.0.1', bind.port, reuse_address=reuse,
                                              backlog=self.backlog)
        else:
            server_gateway.network_limit = network_handoff.limit
            server = await loop.create_server(protocol, sock=network_handoff.sock.dup())
        server.gateway = server_gateway
        server_gateway.start_grant_monitor(server)
        return server

    @property
    def revoked(self) -> bool:
        guard = self.gateway._grant_guard
        return guard is not None and guard.revoked

    @property
    def phone_paused(self):
        return self.gateway._phone_paused

    def set_phone_pause(self, paused, authorized):
        """Bridge a bounded request to the listener loop, never to a replacement."""
        if (self.phone_binding is None or self._closed or self.loop.is_closed()
                or threading.current_thread() is self.thread):
            return False
        end = time.monotonic() + gateway.LIVE_CONTROL_TIMEOUT

        def live():
            return authorized() and not self._closed and time.monotonic() < end

        operation = self.gateway.set_phone_pause(paused, live)
        try:
            future = asyncio.run_coroutine_threadsafe(operation, self.loop)
        except RuntimeError:
            operation.close()
            return False
        try:
            return future.result(max(0.0, end - time.monotonic()))
        except TimeoutError:
            future.cancel()
            return False

    def enter_replay(self):
        guard = self.gateway._grant_guard
        if guard is None:
            return self._live_control(replay=True)
        if self._closed or self.loop.is_closed() or guard.revoked:
            return False
        if threading.current_thread() is self.thread:
            raise RuntimeError('use Gateway methods on the listener loop')
        deadline = time.monotonic() + gateway.LIVE_CONTROL_TIMEOUT

        async def run():
            if time.monotonic() >= deadline:
                raise TimeoutError
            if self.gateway.shutting_down or not await self.gateway._check_grant(fresh=True):
                return False
            if time.monotonic() >= deadline:
                raise TimeoutError
            if self.gateway.shutting_down:
                return False
            return self.gateway.enter_asset_replay()

        operation = run()
        try:
            pending = asyncio.run_coroutine_threadsafe(operation, self.loop)
        except RuntimeError:
            operation.close()
            return False
        try:
            return pending.result(max(0, deadline - time.monotonic()))
        except TimeoutError:
            pending.cancel()
            raise

    def info(self):
        result = dict(id=self.access_id, url=f'http://127.0.0.1:{self.port}',
                      provider_queue=self.slots.snapshot())
        if self.broker_limits is not None:
            result['broker_quality'] = self.gateway._broker_quality.snapshot()
            if result['broker_quality']['stopped']:
                result['url'] = None
        if getattr(self, 'via', None) is not None:
            result['via_exit_id'] = self.via.exit_id
        if getattr(self, 'protected_binding', None):
            result['password_required'] = True
        cache = getattr(self.gateway, 'asset_cache', None)
        if cache is not None:
            counts = cache.snapshot()
            result['asset_cache'] = {key: counts[key] for key in ('hits', 'entries', 'bytes', 'misses')}
            result['asset_replay'] = dict(binding=self.replay_binding, active=counts['replay_only'],
                                          misses=counts['offline_misses'])
        media = self.gateway._media_filter
        if media is not None:
            result.update(save_traffic=True, media_domain_count=len(media.domains), media_blocked=media.blocked)
        blocklist = self.gateway._domain_blocklist
        if blocklist is not None:
            result.update(blocklist_active=True, blocklist_blocked=blocklist.blocked)
        if self.provider_budget is not None:
            shared = self.provider_budget.snapshot()
            if shared is not None:
                result['provider_budget'] = shared
            login = getattr(self.provider_budget, 'login', None)
            if login is not None:
                result['account_budget'] = login.snapshot()
            account = self.gateway.traffic_budget.total_snapshot()
            if account is not None:
                result['budget'] = account
        elif self.gateway.traffic_budget and not self._device_only:
            result['budget'] = self.gateway.traffic_budget.snapshot(period_only=True)
        if self.gateway.traffic_budget:
            budget = self.gateway.traffic_budget
            device = budget.snapshot() if self._device_only else budget.session_snapshot()
            if device is not None:
                result['device_budget'] = {key: device[key] for key in
                                           ('limit_bytes', 'used_bytes', 'remaining_bytes', 'exhausted')}
        guard = self.gateway._grant_guard
        if guard is not None:
            from proxy_workbench.network.corporate.pac_gateway import PACGrant
            if isinstance(guard, PACGrant):
                if not guard.active or guard.revoked or guard.stop.is_set() or not guard.time_remaining():
                    result['url'] = None
                result['pac_connect'] = True
            else:
                result['device_metered'] = True
                if self.revoked:
                    result['device_revoked'] = True
        return result

    def total_bytes(self):
        counters = self.gateway.traffic_snapshot()['total']
        return counters['bytes_up'] + counters['bytes_down']

    def final_usage(self):
        counts = self.gateway._traffic.billing_counts()
        if self.thread.is_alive():
            counts['verified'] = False
        return counts
