"""Verify a choice through the same isolated, authenticated core used for the ordinary server checks."""
from __future__ import annotations

import asyncio
from contextlib import ExitStack, nullcontext
import secrets

from ..connection import controller, local_ports, pins
from ..nodes import profile
from ..nodes.model import UnblockError
from ..service.tools import agreed
from ..ways import desync, stealth
from .blocked_sites import SITES
from .diagnose import _literal
from .diagnose_net import Ask, Visit


async def _finish(call, *args):
    """Do not close the core while its start or reload is still running in a thread."""
    from ..service.steps import _surely
    work = asyncio.create_task(asyncio.to_thread(call, *args))
    try:
        return await asyncio.shield(work)
    except asyncio.CancelledError:
        await _surely(work)
        raise


class _Probe(controller._Scan):
    def __init__(self, cores, network, guard):
        super().__init__(cores, url=None, timeout=stealth.SECONDS, want=1, parallel=1,
                         dns=None, cancelled=None, on_result=None)
        self.network, self.guard = network, guard
        self.bridge = self.core = self.deadline = None
        self.lookups = set()
        self.addresses = {}

    def _proxies(self, users, nodes):
        proxies = super()._proxies(users, nodes)
        if self.bridge is not None:
            proxies[0]['dialer-proxy'] = 'trial'
            proxies.append(dict(name='trial', type='socks5', server=controller.LOOPBACK, port=self.bridge.port,
                                username='probe', password=self.password, udp=False))
        return proxies

    def _load_one(self, node):
        self.guard()
        named, payload = self._config([node], self.password)
        # A reload alone lets a pending retry use the next trial's dialer.
        self.core = controller.Core(self.cores)
        self.guard()
        self.core.controller.load(payload, timeout=self.timeout)
        port = local_ports.free_port()
        self.core.listen(port)
        return self.network(port, (next(iter(named)), self.password))

    async def resolve(self, name):
        """Only the fixed server of this trial. Never resolve a site outside the tunnel."""
        name = name.rstrip('.').lower()
        self.guard()
        if name != self.server or self.deadline is None:
            raise UnblockError('not_allowed')
        # Mihomo retries a reset up to ten times. Stop at the next dial, before sending it.
        if not self.dials:
            if not self.deadline.expired():
                self.deadline.reschedule(asyncio.get_running_loop().time())
            raise UnblockError('not_allowed')
        self.dials -= 1
        return self.addresses.get(name, (name,))

    async def __call__(self, choice):
        self.sample_by = asyncio.get_running_loop().time() + self.timeout * .9
        node = choice.node
        self.server = node.server.rstrip('.').lower()
        if _literal(self.server):
            if not pins.look([node]):
                return Visit('dns')
        elif self.server not in self.addresses:
            # One encrypted lookup per name. No system fallback or stale result from a different network.
            if self.server in self.lookups:
                return Visit('dns')
            self.lookups.add(self.server)
            try:
                # Leave time to report a DNS failure before the whole trial times out.
                async with asyncio.timeout(self.timeout / 2):
                    addresses = await self.resolver.resolve(self.server)
            except (UnblockError, OSError):
                return Visit('dns')
            if not addresses:
                return Visit('dns')
            self.addresses[self.server] = list(addresses)
        if node.source == 'public' and not all(map(pins.public, self.addresses.get(self.server, ()))):
            return Visit('dns')
        # TCP names are resolved by the bridge. Do not rewrite the HTTPS destination via a global hosts entry.
        self._hosts = {}
        if profile.needs_udp(node) and self.server in self.addresses:
            self._hosts[self.server] = self.addresses[self.server]
        self.password = secrets.token_urlsafe(24)
        bridge = nullcontext()
        if not profile.needs_udp(node):
            self.dials = 4 if node.transport == 'xhttp' else 1  # XHTTP can use separate uploads.
            strategy = desync.Strategy('records', tls_records=True) if choice.fragment else None
            bridge = desync.Proxy(strategy, resolver=self, limit=4, password=self.password,
                                  connect_timeout=self.timeout)
        async with bridge as self.bridge:
            try:
                network = await _finish(self._load_one, node)
                self.guard()
                self.spoken[node.key] = node
                return await self._visit(network, choice)
            except UnblockError as exc:
                if exc.code in ('invalid_node', 'invalid_core_config'):
                    return Visit('invalid')
                raise
            finally:
                if self.core is not None:
                    closed = await _finish(self.core.close)
                    self.core = None
                    if closed is False:
                        raise UnblockError('cleanup_unconfirmed')

    async def _visit(self, network, choice):
        # One GET, no redirects or filler requests. The target is never supplied by a caller.
        try:
            async with asyncio.timeout(None) as self.deadline:
                visit = await network.visit(SITES[0], 443, SITES[0], timeout=self.timeout / 2,
                                            ask=Ask(deadline=self.sample_by))
        except TimeoutError:
            visit = Visit('reset')
        finally:
            self.deadline = None
        if self.bridge is not None:
            state = self.bridge.state()
            # A silent port can still be dialing when the inner TLS handshake times out.
            if visit.tls != 'ok' and state['total'] and not state['bytes_up']:
                return Visit('unreachable')
            if choice.fragment and visit.tls == 'ok' and not state['changed']:
                return Visit('unsupported')
        return visit


def resolver(data):
    from ..nodes.dns_guard import scan_dns
    dns = scan_dns(data, None)
    if dns:
        return pins._resolver(dns.resolvers)
    return desync.Resolver(desync.DNS_SERVERS[:2], mixed=False, timeout=stealth.SECONDS)


class Bridge(desync.Proxy):
    """The same TLS record split and encrypted bootstrap as the successful trial."""

    def __init__(self, data, node):
        super().__init__(desync.Strategy('records', tls_records=True), resolver=resolver(data))
        self.target = node.server.lower().rstrip('.'), node.port

    async def _open(self, request, writer):
        # The local port is exclusively for this server, never a direct route for arbitrary sites.
        if (request.host.lower().rstrip('.'), request.port) != self.target:
            raise desync._Refused(request.reply('not_allowed'))
        return await super()._open(request, writer)

    async def close(self):
        try:
            await super().close()
        finally:
            await self._resolver.close()


async def check(service, job, agree, ident, *, offer=False):
    from .choices import direct
    agreed(agree)
    settings = direct(service, job)
    service.confirm.discard('stealth')

    def guard():
        if direct(service, job) != settings:
            raise UnblockError('busy')

    place = service.place()
    stamp = service.store._stamp()

    def unchanged():
        guard()
        if service.place() != place or service.store._stamp() != stamp:
            raise UnblockError('busy')

    nodes = service.connection.candidates(settings)
    remembered = service.passing.stealth()
    if ident is not None:
        selected = next((node for node in nodes if node.key[:16] == ident), None)
        if selected is None or not stealth._usable(selected):
            raise UnblockError('unknown_node')
        nodes = [selected, *nodes]
        if remembered and remembered[0] != ident:
            remembered = None
    if not any(map(stealth._usable, nodes)):
        raise UnblockError('no_working_node')
    stack = ExitStack()

    try:
        cores = await _finish(stack.enter_context, controller.Cores(service.data))
        probe = _Probe(cores, service.sites.network, unchanged)
        probe.resolver = resolver(service.data)
        try:
            with service.sites._noted(probe.spoken):
                result = await stealth.find(nodes, probe, report=service.recent(), remembered=remembered,
                                            selected=ident is not None, guard=unchanged)
        finally:
            await probe.resolver.close()
    finally:
        await _finish(stack.close)
    unchanged()
    if result.choice and result.choice.method != 'original':
        service.passing.passed(result.choice.original, result.choice.method)
    elif remembered and result.trials and result.trials[0]['method'] == remembered[1]:
        service.passing.note(stealth=None)
    if offer and result.choice:
        job.answer = dict(confirm=service.confirm.issue('stealth', (place, settings, result.choice.key)))
    return dict(result.public(), direct=dict(servers=bool(probe.spoken), encrypted_dns=bool(probe.lookups)),
                applied=False)
