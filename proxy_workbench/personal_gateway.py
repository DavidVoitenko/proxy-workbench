"""An explicitly enabled loopback listener for one checked private access."""
import asyncio
from datetime import date

from . import gateway, personal_check, proxytool as engine, secrets as vaults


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


class _PrivateGateway(gateway.Gateway):
    def __init__(self, data, bind, endpoint, access, vault, expires, traffic_budget=None):
        super().__init__(_PrivatePool(data, endpoint), bind=bind, attempts=1, max_clients=24, private=True,
                         drain_timeout=0, idle_timeout=90, traffic_budget=traffic_budget)
        self.endpoint, self.access, self.vault = endpoint, access, vault
        self.expires = date.fromisoformat(expires) if expires else None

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
    def __init__(self, data, endpoint, access, vault, expires, *, traffic_budget=None):
        self.access_id = access.id
        super().__init__(data, host='127.0.0.1', port=0, lan=False, endpoint=endpoint,
                         access=access, vault=vault, expires=expires, traffic_budget=traffic_budget)

    async def _listen(self, data, *, bind, token, **options):
        server_gateway = _PrivateGateway(data, bind, **options)
        server = await asyncio.start_server(server_gateway.handle, '127.0.0.1', 0, limit=gateway.MAX_HEAD)
        server.gateway = server_gateway
        return server

    def info(self):
        result = dict(id=self.access_id, url=f'http://127.0.0.1:{self.port}')
        if self.gateway.traffic_budget:
            result['budget'] = self.gateway.traffic_budget.snapshot()
        return result

    def total_bytes(self):
        counters = self.gateway.traffic_snapshot()['total']
        return counters['bytes_up'] + counters['bytes_down']
