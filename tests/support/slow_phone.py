"""A slow phone line in one process: servers, sites and lists with a distance, a shared width and a count of bytes.

Nothing here leaves the computer and no core runs. The program under test is the real one: its choice, its tests, its
session. Only what would reach the network asks a `Line`, which makes the caller wait as long as such a line would.

`Line.asked` tells which servers were asked and how often, so a shorter way that asks more strangers shows here too.
"""
from __future__ import annotations

import asyncio
from collections import Counter
from contextlib import contextmanager
import itertools
import json
import threading
import time
from types import SimpleNamespace

from proxy_workbench.unblock.connection import controller
from proxy_workbench.unblock.diagnosis import diagnose_net
from proxy_workbench.unblock.nodes.model import UnblockError

#: Bytes: a greeting with a certificate, and a page as the check wants it, see `diagnose_net.SAMPLE`.
GREETING, PAGE, SMALL = 5_000, 42_000, 400
CORE_START = .35        # Seconds of a core that nobody has started before the press.


class Line:
    """`trip` seconds to a server and back, `width` bytes a second for everybody together."""

    def __init__(self, trip=.25, width=250_000):
        self.trip, self.width = trip, width
        self._lock, self._free = threading.Lock(), 0.0
        self.servers = {}                       # host -> Server
        self.asked, self.sites, self.bytes = Counter(), Counter(), Counter()
        self.ports = {}                         # port -> Core
        self.times = []                         # (seconds since the press, what, who)
        self.pressed = time.monotonic()

    def note(self, what, who=''):
        self.times.append((round(time.monotonic() - self.pressed, 2), what, who))

    def press(self):
        self.pressed, self.times = time.monotonic(), []
        for counts in (self.asked, self.sites, self.bytes):
            counts.clear()

    def _turn(self, size):
        """When these bytes have come. Everybody gets a small piece in turn, as on a real line."""
        with self._lock:
            self._free = max(self._free, time.monotonic()) + size / self.width
            return self._free

    async def carry(self, size, who):
        self.bytes[who] += size
        for start in range(0, size, 4_000):
            end = self._turn(min(4_000, size - start))
            await asyncio.sleep(max(0.0, end - time.monotonic()))

    async def trips(self, number, more=0.0):
        await asyncio.sleep(number * (self.trip + more))


class Server:
    """A stranger's server. `dead` never answers, `far` is added to every trip, `shut` are sites that it does not open."""

    def __init__(self, host, *, dead=False, far=0.0, shut=(), ip='203.0.113.77', country='NL'):
        self.host, self.dead, self.far, self.shut, self.ip, self.country = host, dead, far, shut, ip, country
        self.born_dead = dead


class _Controller:
    """What the program asks of the controller of a core."""

    def __init__(self, line, core):
        self.line, self.core, self.port = line, core, next(_PORTS)
        self.config, self.chosen, self.delays = {'proxies': []}, {}, {}

    def version(self):
        return 'slow line'

    def close(self):
        pass

    def load(self, payload, timeout=60.0):
        self.config = json.loads(payload)
        self.hosts = {row['name']: row.get('server') for row in self.config['proxies']}
        self.listened(self.config.get('mixed-port'))

    def listened(self, port):
        if port:
            self.line.ports[port] = self.core

    def settings(self):
        return {'mixed-port': self.config.get('mixed-port'), 'tun': {'enable': False}}

    def groups(self):
        return {row['name']: controller.Group(row['name'], {'url-test': 'url-test', 'fallback': 'fallback'}.get(
            row['type'], 'select'), tuple(row['proxies']), self.leaf(row['name'])) for row in self.config.get('proxy-groups', ())}

    def leaf(self, name):
        groups = {row['name']: row for row in self.config.get('proxy-groups', ())}
        while name in groups:
            row = groups[name]
            if row['type'] == 'select':
                name = self.chosen.get(name, row['proxies'][0])
                continue
            alive = [item for item in row['proxies'] if self.delays.get(item)]
            name = (alive[0] if row['type'] == 'fallback' else min(alive, key=self.delays.get)) if alive else row['proxies'][0]
        return name

    def current(self, group):
        return self.leaf(group)

    def select(self, group, name):
        self.chosen[group] = name

    def release(self, group):
        self.chosen.pop(group, None)

    def proxy(self, name):
        return {'now': self.leaf(name), 'alive': bool(self.delays.get(name))}

    def delay(self, name, url, timeout=5.0, expected=None):
        name = self.leaf(name)
        line, server = self.line, self.line.servers.get(self.hosts.get(name))
        line.asked[self.hosts.get(name)] += 1
        began = time.monotonic()

        async def ask():
            if server is None or server.dead:
                await asyncio.sleep(3600)
            await line.trips(4, server.far)     # The server, its own greeting, the greeting of the site, the answer.
            await line.carry(GREETING + SMALL, 'small check')
        try:
            asyncio.run(asyncio.wait_for(ask(), timeout))
        except TimeoutError:
            self.delays.pop(name, None)
            raise UnblockError('timeout') from None
        self.delays[name] = max(1, round((time.monotonic() - began) * 1000))
        return self.delays[name]

    def _nothing(self, *_, **__):
        return ()

    close_all = flush_dns = close_connections = close_direct = close_rows = close_rule = close_sites = close_past = _nothing
    others = visits = pages = routes = connections = _nothing

    def datagrams(self):
        return 0, 0

    def traffic(self, stop=None):
        return iter(())

    warnings = arrivals = traffic


_PORTS = itertools.count(50_001)


class Core:
    """`controller.Core` without a process."""

    line = None
    started_cold = 0

    def __init__(self, cores):
        time.sleep(CORE_START)
        type(self).started_cold += 1
        self.secret, self.started, self.open = 'secret', time.monotonic(), True
        self.controller = _Controller(self.line, self)
        self.directory = None

    def alive(self):
        return self.open

    def close(self):
        self.open = False
        return True

    def listen(self, port):
        self.controller.config['mixed-port'] = port
        self.controller.listened(port)

    pid = guard_pid = keepalive_fd = None
    core_started, transferable = '', False


@contextmanager
def no_copy(*_, **__):
    yield SimpleNamespace(data=None, version='slow line')


class Through:
    """`service_sites.Through`: a site through the server behind a login of a core."""

    line = None

    def __init__(self, port, login=None):
        self.port, self.login = port, login

    async def _handshake(self, stream, name, trust, timeout):
        """The seam of the real one: who waits here has greeted the site and has not asked for the page."""
        return 'ok'

    def server(self):
        core = self.line.ports[self.port].controller
        return self.line.servers.get(core.hosts.get(core.leaf(self.login[0] if self.login and self.login[0] in core.hosts else 'Open')))

    async def visit(self, ip, port, name, **options):
        """Whoever closes the core ends everything that goes through it."""
        core = self.line.ports[self.port]
        work = asyncio.ensure_future(self._visit(ip, port, name, **options))
        while not work.done() and core.open:
            await asyncio.wait({work}, timeout=.02)
        if not work.done():
            work.cancel()
            return diagnose_net.Visit('reset')
        return work.result()

    async def _visit(self, ip, port, name, *, secure=True, fetch=True, trust='public', timeout=5.0, ask=None):
        line, server = self.line, self.server()
        line.asked[server and server.host] += 1
        line.sites[name] += 1
        try:
            async with asyncio.timeout(timeout):
                if server is None or server.dead:
                    await asyncio.sleep(3600)
                await line.trips(2, server.far)
                await line.carry(SMALL, 'greetings')
                if name in server.shut:
                    await asyncio.sleep(3600)
        except TimeoutError:
            return diagnose_net.Visit('timeout')
        await line.trips(1, server.far)
        await line.carry(GREETING, 'greetings')
        await self._handshake(None, name, trust, timeout)
        page = diagnose_net.HTTP(200, PAGE, 'complete')
        if fetch:
            await line.trips(1, server.far)
            await line.carry(SMALL if ask is not None else PAGE, 'pages')
        return diagnose_net.Visit('ok', 'ok', page)


class Direct(Through):
    """The ordinary network. `closed` are sites that do not open in it."""

    closed = frozenset()

    def __init__(self):
        pass

    async def visit(self, ip, port, name, *, secure=True, fetch=True, trust='public', timeout=5.0, ask=None):
        line = self.line
        if name in self.closed:
            await asyncio.sleep(timeout)
            return diagnose_net.Visit('ok', 'timeout')
        await line.trips(3)
        await line.carry(GREETING, 'look at the network')
        return diagnose_net.Visit('ok', 'ok', diagnose_net.HTTP(200, SMALL, 'complete'))
