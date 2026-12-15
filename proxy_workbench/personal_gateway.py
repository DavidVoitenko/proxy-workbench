"""An explicitly enabled loopback listener for one checked private access."""
import asyncio
from collections import deque
from contextvars import ContextVar
from dataclasses import dataclass
from datetime import date
import threading

from . import gateway, gateway_stats, personal_check, proxytool as engine, secrets as vaults


QUEUE_TIMEOUT = 15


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

    def __init__(self, data, endpoint):
        super().__init__(data, max_per_proxy=16, max_failures=3, cooldown=30)
        self.source_rows = [dict(proxy=endpoint.canonical)]
        self.set_denylist(engine.load_local_denylist(data))

    def refresh(self):
        return self.matching()

    def _resting_fallback(self, request, now, binding, exclude):
        # The only approved access must complete its cooldown before reuse.
        return []

    async def asnapshot(self, top=20):
        return self.snapshot(0)


class _MeteredExchange(gateway_stats.Exchange):
    def finish(self, outcome):
        super().finish(outcome)
        # Only the listener loop writes these totals. The desk reads them
        # after shutdown, when the bounded recent-activity ring is gone.
        self.stats.finished += 1
        if outcome == 'error':
            self.stats.failures += 1
            self.stats.failed_bytes += sum(self.bytes.values())


class _PrivateStats(gateway_stats.GatewayStats):
    def __init__(self):
        super().__init__(private=True)
        self.finished = self.failures = self.failed_bytes = 0

    def begin(self, kind, proxy=None):
        exchange = super().begin(kind, proxy)
        return _MeteredExchange(self, exchange.kind, exchange.row, reached=exchange.reached)


class _PrivateGateway(gateway.Gateway):
    _client = ContextVar('personal_gateway_client')

    def __init__(self, data, bind, endpoint, access, vault, expires, slots, traffic_budget=None):
        super().__init__(_PrivatePool(data, endpoint), bind=bind, attempts=1, max_clients=24, private=True,
                         drain_timeout=0, idle_timeout=90, traffic_budget=traffic_budget)
        self._traffic = _PrivateStats()
        self.endpoint, self.access, self.vault = endpoint, access, vault
        self.expires = date.fromisoformat(expires) if expires else None
        self.slots = slots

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

    def _read_access(self):
        # Keep SQLite on the GUI side. Edits to this access require stopping
        # the listener. Every new connection also rechecks the vault revision.
        access = self.access
        if not access.secret_ref or self.vault.state(access.secret_ref) != vaults.STATE_READY:
            raise gateway.UpstreamError('NO_PROXIES')
        payload = self.vault.get(access.secret_ref)
        if payload.revision != access.access_revision:
            raise gateway.UpstreamError('NO_PROXIES')
        with vaults.ResolvedAccess(access, access.mode, payload.username, payload.password) as resolved:
            return vaults.transport_credentials(access, resolved, scheme=self.endpoint.scheme)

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
    def __init__(self, data, endpoint, access, vault, expires, *, traffic_budget=None,
                 provider_key='', provider_limit=None):
        self.access_id = access.id
        self.slots = _ProviderSlots(provider_key, provider_limit)
        super().__init__(data, host='127.0.0.1', port=0, lan=False, endpoint=endpoint,
                         access=access, vault=vault, expires=expires, traffic_budget=traffic_budget,
                         slots=self.slots)

    def close(self):
        self.slots.close()
        super().close()

    async def _listen(self, data, *, bind, token, **options):
        server_gateway = _PrivateGateway(data, bind, **options)

        def protocol():
            return asyncio.StreamReaderProtocol(_ClientReader(limit=gateway.MAX_HEAD), server_gateway.handle)

        server = await asyncio.get_running_loop().create_server(protocol, '127.0.0.1', 0)
        server.gateway = server_gateway
        return server

    def info(self):
        result = dict(id=self.access_id, url=f'http://127.0.0.1:{self.port}',
                      provider_queue=self.slots.snapshot())
        if self.gateway.traffic_budget:
            result['budget'] = self.gateway.traffic_budget.snapshot()
        return result

    def total_bytes(self):
        counters = self.gateway.traffic_snapshot()['total']
        return counters['bytes_up'] + counters['bytes_down']

    def final_usage(self):
        snapshot = self.gateway.traffic_snapshot()
        counts = snapshot['total']
        stats = self.gateway._traffic
        verified = (not self.thread.is_alive() and not snapshot['quality']['clock_resets']
                    and stats.finished == counts['requests'] and stats.failures == counts['errors'])
        return dict(**counts, failed_bytes=stats.failed_bytes, verified=verified)
