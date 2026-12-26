"""Verify a choice through the same isolated, authenticated core used for the ordinary server checks."""
from __future__ import annotations

import asyncio
from contextlib import ExitStack, closing, nullcontext
import secrets

from ..connection import controller, local_ports, pins
from ..nodes.model import UnblockError
from ..service.tools import agreed
from ..ways import desync, stealth
from .blocked_sites import SITES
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
        self.bridge = None

    def _proxies(self, users, nodes):
        proxies = super()._proxies(users, nodes)
        if self.bridge is not None:
            proxies[0]['dialer-proxy'] = 'records'
            proxies.append(dict(name='records', type='socks5', server=controller.LOOPBACK, port=self.bridge.port,
                                username='probe', password=self.password, udp=False))
        return proxies

    def _load_one(self, node):
        self.guard()
        named, payload = self._config([node], self.password)
        self.core.controller.load(payload, timeout=self.timeout)
        port = local_ports.free_port()
        self.core.listen(port)
        return self.network(port, (next(iter(named)), self.password))

    async def resolve(self, name):
        """Only the fixed server of this trial. Never resolve a site outside the tunnel."""
        name = name.rstrip('.').lower()
        if name != self.server:
            raise UnblockError('not_allowed')
        return self._hosts.get(name, (name,))

    async def __call__(self, choice):
        node = choice.node
        self.server = node.server.rstrip('.').lower()
        if not await _finish(self._pinned, [node]):
            return Visit('dns')
        if node.source == 'personal' and not stealth._literal(node.server) and self.server not in self._hosts:
            try:
                self._hosts[self.server] = list(await self.resolver.resolve(self.server))
            except UnblockError:
                return Visit('dns')
        self.password = secrets.token_urlsafe(24)
        bridge = nullcontext()
        if choice.fragment:
            bridge = desync.Proxy(desync.Strategy('records', tls_records=True), resolver=self, limit=2,
                                  password=self.password, connect_timeout=self.timeout)
        async with bridge as self.bridge:
            try:
                network = await _finish(self._load_one, node)
            except UnblockError as exc:
                if exc.code in ('invalid_node', 'invalid_core_config'):
                    return Visit('invalid')
                raise
            self.guard()
            self.spoken[node.key] = node
            # One GET, no redirects or filler requests. The target is never supplied by a caller.
            visit = await network.visit(SITES[0], 443, SITES[0], timeout=self.timeout, ask=Ask())
            if self.bridge and not self.bridge.state()['changed']:
                return Visit('unsupported')
            return visit


async def check(service, job, agree, ident):
    agreed(agree)
    settings = service.options()

    def guard():
        if job.stopped():
            raise UnblockError('cancelled')
        if (service.promise.closed_wish() or service.guard.holds or service.game.holds
                or settings['shield'] != 'one' or settings['chain'] or settings['kill_switch']
                or settings['hide_address']):
            raise UnblockError('address_visible')
        if (not service.promise.disconnected or service.connection.view()['phase'] != 'stopped'
                or service.auto.running or service.restoring or service.coming or service.returning
                or service.dns_recovery or service.marks.get('system_proxy') or service.options() != settings):
            raise UnblockError('busy')

    guard()
    place = service.place()

    def unchanged():
        guard()
        if service.place() != place:
            raise UnblockError('busy')

    nodes = service.connection.candidates(settings)
    if ident:
        selected = next((node for node in nodes if node.key[:16] == ident), None)
        if selected is None or not stealth._usable(selected):
            raise UnblockError('unknown_node')
        nodes = [selected, *nodes]
    if not any(map(stealth._usable, nodes)):
        raise UnblockError('no_working_node')
    stack = ExitStack()

    def start():
        cores = stack.enter_context(controller.Cores(service.data))
        probe = _Probe(cores, service.sites.network, unchanged)
        probe.core = stack.enter_context(closing(controller.Core(cores)))
        return probe

    try:
        probe = await _finish(start)
        probe.resolver = desync.Resolver(mixed=False, timeout=stealth.SECONDS)
        try:
            with service.sites._noted(probe.spoken):
                result = await stealth.find(nodes, probe, report=service.recent(), remembered=service.passing.stealth(),
                                            guard=unchanged)
        finally:
            await probe.resolver.close()
    finally:
        await _finish(stack.close)
    unchanged()
    if result.choice and result.choice.method != 'original':
        service.passing.passed(result.choice.original, result.choice.method)
    return result.public()
