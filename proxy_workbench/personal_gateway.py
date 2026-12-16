"""An explicitly enabled loopback listener for one checked private access."""
import asyncio
from collections import deque
from contextvars import ContextVar
from dataclasses import dataclass
from datetime import date
import secrets
import threading
from urllib.parse import unquote_to_bytes

from . import gateway, personal_check, proxytool as engine, route_policy, secrets as vaults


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
    from .http_asset_cache import HttpAssetCache, HttpAssetCacheConfig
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
            if self._closed or self._limit == 0 or len(self._waiting) >= maximum:
                raise gateway.UpstreamError('NO_PROXIES')
            if not self._waiting and not self._full():
                self._clients += 1
                client.admitted = True
                return
            self._waiting.append(client)
        try:
            while True:
                with self._lock:
                    # A queued half-close cancels admission. Paused reads can
                    # hide a FIN behind a large body, so decline those too.
                    if (self._closed or self._limit == 0 or client.reader.peer_eof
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
                 domain_blocklist=None, asset_cache=None):
        cache_options = {'asset_cache': asset_cache} if asset_cache is not None else {}
        super().__init__(_PrivatePool(data, endpoint, access, asset_cache), bind=bind, attempts=1, max_clients=24,
                         private=True, drain_timeout=0, idle_timeout=90, traffic_budget=traffic_budget, **cache_options)
        self.endpoint, self.access, self.vault = endpoint, access, vault
        self.expires = date.fromisoformat(expires) if expires else None
        self.slots = slots
        self._media_filter = media_filter
        self._domain_blocklist = domain_blocklist

    async def handle(self, reader, writer):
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
        if client is None or client.admitted or self.shutting_down:
            raise gateway.UpstreamError('NO_PROXIES')
        await self.slots.admit(client, self.max_clients)
        if self.shutting_down:
            raise gateway.UpstreamError('NO_PROXIES')
        return await super().connect(*args, **kwargs)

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
        try:
            rules = await asyncio.to_thread(self._cache_policy)
        except (vaults.SecretError, gateway.UpstreamError, OSError, ValueError):
            self.asset_cache.invalidate()
            return False
        if (rules.error or rules.invalid or rules.match(self.endpoint.canonical)
                or self.access.id != self.asset_cache.config.owner_id
                or not self.slots.permits_cache() or self.shutting_down
                or (self.expires and self.expires < date.today())):
            self.asset_cache.invalidate()
            return False
        if rules.digest != self.pool.denylist.digest:
            # A new rule may name the upstream's resolved IP. Never reuse
            # cached bytes until the normal tunnel path rechecks that address.
            self.asset_cache.invalidate()
            self.pool.set_denylist(rules)
        return True

    async def _tunnel(self, proxy, host, port, forward):
        if proxy != self.endpoint.canonical or (self.expires and self.expires < date.today()):
            raise gateway.UpstreamError('NO_PROXIES')
        # Never pass local or metadata destinations to an upstream.
        ip = engine._source_ip_literal(host)
        if (engine._is_blocked_source_hostname(host) or (ip and engine._is_blocked_source_ip(ip))
                or not 1 <= port <= 65535 or any(ord(char) < 33 or char in '/@?#%' for char in host)):
            raise gateway.UpstreamError('NO_PROXIES')
        rules = await asyncio.to_thread(engine.load_local_denylist, self.pool.data)
        if rules.error or rules.match(proxy):
            raise gateway.UpstreamError('NO_PROXIES')
        address = await personal_check.resolve_address(self.endpoint)
        numeric = f'[{address}]' if ':' in address else address
        if rules.match(f'{self.endpoint.scheme}://{numeric}:{self.endpoint.port}'):
            raise gateway.UpstreamError('NO_PROXIES')
        try:
            auth = await asyncio.to_thread(self._read_access)
        except vaults.SecretError:
            raise gateway.UpstreamError('NO_PROXIES') from None
        stream = await gateway.open_tunnel(proxy, host, port, forward, credentials=auth, connect_address=address)
        return stream, auth


class PersonalListener(gateway.Background):
    def __init__(self, data, endpoint, access, vault, expires, *, traffic_budget=None, provider_budget=None,
                 provider_key='', provider_limit=None, media_filter=None, domain_blocklist=None, asset_cache=None,
                 device_limit=None):
        self.replay_binding = secrets.token_hex(16) if asset_cache is not None else None
        self.access_id = access.id
        self.provider_budget = provider_budget
        if provider_budget is not None:
            traffic_budget = provider_budget.budget
        self._device_only = device_limit is not None and traffic_budget is None
        if self._device_only:
            from .traffic_budget import TrafficBudget
            traffic_budget = TrafficBudget(device_limit)
        elif device_limit is not None:
            traffic_budget.pin_session_limit(device_limit)
        self.slots = _ProviderSlots(provider_key, provider_limit)
        super().__init__(data, host='127.0.0.1', port=0, lan=False, endpoint=endpoint,
                         access=access, vault=vault, expires=expires, traffic_budget=traffic_budget,
                         slots=self.slots, media_filter=media_filter, domain_blocklist=domain_blocklist,
                         asset_cache=asset_cache)

    def close(self):
        self.slots.close()
        super().close()

    async def _listen(self, data, *, bind, token, **options):
        server_gateway = await asyncio.to_thread(_PrivateGateway, data, bind, **options)

        def protocol():
            return asyncio.StreamReaderProtocol(_ClientReader(limit=gateway.MAX_HEAD), server_gateway.handle)

        server = await asyncio.get_running_loop().create_server(protocol, '127.0.0.1', 0)
        server.gateway = server_gateway
        return server

    def enter_replay(self):
        return self._live_control(replay=True)

    def info(self):
        result = dict(id=self.access_id, url=f'http://127.0.0.1:{self.port}',
                      provider_queue=self.slots.snapshot())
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
            result['provider_budget'] = self.provider_budget.snapshot()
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
        return result

    def total_bytes(self):
        counters = self.gateway.traffic_snapshot()['total']
        return counters['bytes_up'] + counters['bytes_down']

    def final_usage(self):
        counts = self.gateway._traffic.billing_counts()
        if self.thread.is_alive():
            counts['verified'] = False
        return counts
