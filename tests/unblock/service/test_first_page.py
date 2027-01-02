"""The time from the press to the first page on a slow phone line, in parts.

The whole way is real: the search, the test of the servers, the session and its first question. Only the network is a
`slow_phone.Line`. A test of seconds would fail on a busy computer, so the limits count what the line had to carry and
how many servers were asked, and the seconds have a wide margin.
"""
from __future__ import annotations

import asyncio
from contextlib import suppress
import json
import os
from pathlib import Path
import sys
import tempfile
import time
import unittest
from unittest import mock

from proxy_workbench.network import pace, system_proxy
from proxy_workbench.unblock.connection import controller, runtime
from proxy_workbench.unblock.diagnosis import diagnose
from proxy_workbench.unblock.nodes import public_nodes, reliable, seed
from proxy_workbench.unblock.service import (
    auto, guard as service_guard, service, sites, steps, truth as service_truth,
)
from tests.support import slow_phone
from tests.unblock.nodes.test_reliable import node, stamp
from tests.unblock.service.test_unblock_service import Adapter, until

OWN = '203.0.113.5'


def host(number):
    return node(number).server


class Case(unittest.TestCase):
    """One computer behind a slow line. `self.line` has the servers, `self.lists` what the lists bring."""

    trip, width = .25, 250_000

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.data = Path(folder.name).resolve()
        self.line = line = slow_phone.Line(self.trip, self.width)
        self.lists, self.list_bytes = [], 450_000       # Twice: the first lists, and all of them. Compressed, as measured.
        core = type('Core', (slow_phone.Core,), dict(line=line, started_cold=0))
        self.core = core
        through = type('Through', (slow_phone.Through,), dict(line=line))

        async def address(proxy=None, *, allow_warp=False):
            if proxy is None:
                line.note('own address asked')
                await line.trips(4)
                await line.carry(slow_phone.GREETING, 'own address')
                return auto.Address(OWN)
            login, _, place = proxy.removeprefix('http://').rpartition('@')
            user = login.partition(':')[0]
            network = through(int(place.rpartition(':')[2]), (user, '') if user else None)
            visit = await network.visit('www.cloudflare.com', 443, 'www.cloudflare.com', ask=True)
            if visit.tcp != 'ok':
                return None
            found = auto.Address(network.server().ip)
            found.country = network.server().country
            return found

        async def whitelist(network=None):
            line.note('network asked')
            await line.trips(3)
            await line.carry(10 * slow_phone.GREETING, 'look at the network')
            line.note('network known')
            return diagnose.WhitelistReport(False, 'high', opened=('www.wikipedia.org',), udp='open')

        async def collect(fetch, *, consent, limit=0, exclude=(), sources=None, early=None):
            line.note('lists asked')
            await line.trips(5)
            await line.carry(self.list_bytes, 'lists')
            line.note('first list is here')
            if early is not None and self.lists:
                await early(list(self.lists))
            await line.carry(self.list_bytes, 'lists')
            line.note('all lists are here')
            return public_nodes.Collected(tuple(self.lists), ())

        async def probe(owner, strategy, wanted):
            return dict.fromkeys(wanted, 'site_unreachable')

        async def clock(*_, **__):
            return False
        for patch in (mock.patch.object(controller, 'Core', core), mock.patch.object(runtime, 'Core', core),
                      mock.patch.object(controller, 'Cores', slow_phone.no_copy), mock.patch.object(runtime, 'Cores', slow_phone.no_copy),
                      mock.patch.object(sites.Sites, 'network', through), mock.patch.object(auto, 'exit_address', address),
                      mock.patch.object(auto.Auto, 'probe', probe),
                      mock.patch.object(diagnose, 'whitelist', whitelist), mock.patch.object(public_nodes, 'collect', collect),
                      mock.patch.object(service_truth, 'clock_wrong', clock),
                      mock.patch.object(service_truth, '_other_vpn', lambda: False),
                      mock.patch.object(public_nodes, 'public_host', lambda name: True),
                      mock.patch.object(runtime.pins, 'look', lambda nodes, *_, **__: list(nodes)),
                      mock.patch.object(service_guard, 'FIRST', 1000.0)):
            patch.start()
            self.addCleanup(patch.stop)
        self.service = self.make()
        self.addCleanup(lambda: self.service.close())

    def make(self):
        found = service.Service(self.data, manager=runtime._Manager(
            None, self.data / 'system-proxy', system_proxy.MacOS, Adapter()))
        found.core = lambda: dict(installed=True, version='v1', download_bytes=5)
        found.warm._custom = True               # No component lies on the disk here.
        found.guard.known = ()
        found.network, build = lambda: 'home', found.session    # A test run may have no network, and then nothing connects.

        def session(settings):
            made = build(settings)
            made._route = lambda: ('192.0.2.7',)
            return made
        found.session = session
        return found

    def again(self):
        """The next morning: the program starts anew and knows what is in its files."""
        self.service.close()
        self.service = self.make()

    def fresh(self):
        """Another computer, where the program has never run."""
        self.service.close()
        for item in self.data.rglob('*'):
            if item.is_file():
                item.unlink()
        for server in self.line.servers.values():
            server.dead = server.born_dead
        self.service = self.make()

    def act(self, action, **fields):
        reply = self.service.act({'action': action, **fields})
        self.assertTrue(reply['ok'], reply)
        return reply

    def warm(self):
        """The page is open for a moment before somebody presses."""
        self.service.warm.ensure()
        until(self.service.warm.ready)

    def press(self, **fields):
        """Press the button and open one page. Returns the seconds by parts."""
        line = self.line
        line.press()
        ident = self.act('auto.start', **{'system_proxy': False, 'allow_public': True, **fields})['job']
        done = until(lambda: next((row for row in self.act('state')['jobs']
                                   if row['id'] == ident and row['state'] != 'running'), None))
        connected = time.monotonic() - line.pressed
        self.assertEqual(done.get('result'), dict(way=mock.ANY), done)
        state = self.act('state')
        asked, carried = dict(line.asked), dict(line.bytes)
        page = asyncio.run(self.service.sites.network(self.service.connection.session.port).visit(
            'example.com', 443, 'example.com'))
        self.assertEqual(page.tcp, 'ok')
        return dict(connected=round(connected, 2), page=round(time.monotonic() - line.pressed, 2),
                    parts=state['auto']['timings_ms'], phases=state['auto']['phases_ms'],
                    servers=sum(1 for name in asked if name), questions=sum(asked.values()),
                    kilobytes={name: size // 1000 for name, size in carried.items()}, times=list(line.times),
                    way=done['result']['way'], current=state['session']['current'])


def tell(name, row):
    if os.environ.get('FIRST_PAGE_TABLE'):
        print(name, json.dumps(row, default=str, ensure_ascii=False), flush=True)


class Scene(Case):
    """Two of five servers of the lists answer. The package has an older selection, of which every second one does."""

    def setUp(self):
        super().setUp()
        for number in range(200):
            alive = number % 5 in (1, 3)
            self.line.servers[host(number)] = slow_phone.Server(host(number), dead=not alive, far=number % 7 * .02)
        for number in range(300, 340):
            self.line.servers[host(number)] = slow_phone.Server(host(number), dead=number % 2 == 0, far=number % 7 * .02)
        self.lists, self.packed, self.short = [node(i) for i in range(200)], [node(i) for i in range(300, 340)], True
        for name, stand_in in dict(
                nodes=lambda limited=False: list(self.packed), general=lambda: list(self.packed),
                shortlist=lambda: reliable.Snapshot(stamp(), tuple(self.packed)) if self.short else None).items():
            self.enterContext(mock.patch.object(seed, name, stand_in))

    def last(self):
        ident = self.service.auto._memory().get('node')
        return next(item.server for item in (*self.lists, *self.packed) if item.key[:16] == ident)

    def use(self):
        """Half a minute with the connection: the lists come, and with them the spare servers."""
        keeper = getattr(self.service.reserve, '_afterwards', None)
        if keeper is not None:                  # The program before this change has nothing of the kind.
            with mock.patch.object(sys.modules[type(keeper).__module__], 'SETTLED', 0.0):
                self.assertTrue(self.service.loop.run(keeper.tick(), 60))
            until(lambda: len(self.service.connection.health()) > 1)

    def days(self, *, used, dead=False, **wish):
        """The first day, and the press of the next morning."""
        self.warm()
        self.press()
        if used:
            self.use()
        self.act('stop')
        self.line.servers[self.last()].dead = dead
        self.again()
        self.warm()
        return self.press(**wish)


class FirstPage(Scene):
    def test_the_server_of_yesterday_needs_no_list(self):
        # However slow the computer of this test is: nobody asks for a list while a saved server works.
        with mock.patch.object(steps, 'LISTS_LATER', 300.0):
            row = self.days(used=False)
        tell('the next day, one server was saved', row)
        self.assertNotIn('lists', row['kilobytes'], 'the lists took the line from the only server that was asked')
        self.assertLess(row['servers'], 2 * steps.LONELY)      # The saved ones, fewer than that, and their company.

    @unittest.skipUnless(os.environ.get('FIRST_PAGE_TABLE'), 'only for the table')
    def test_the_first_time(self):
        for short in (True, False):
            self.short = short
            with self.subTest(short=short):
                self.warm()
                tell(f'the first time, a fresh selection in the package: {short}', self.press())
                self.act('stop')
                self.fresh()

    @unittest.skipUnless(os.environ.get('FIRST_PAGE_TABLE'), 'only for the table')
    def test_the_next_days(self):
        for name, wish in (('the next day', {}), ('the next day, the last one is dead', dict(dead=True)),
                           ('the next day, hidden', dict(hide_address=True))):
            tell(name, self.days(used=True, **wish))
            self.act('stop')
            self.fresh()
        tell('the next day, one server was saved and is dead', self.days(used=False, dead=True))


if __name__ == '__main__':
    unittest.main()
