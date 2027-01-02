"""Protection from strangers' servers: the gate for unencrypted traffic, forged certificates, and a silent own server.

`BadServerTests` runs the real service with the pinned Mihomo against a proxy on this computer that writes down what it
sees, changes a page and forges certificates. It needs PROXY_WORKBENCH_TEST_CORE_DATA. Nothing leaves this computer.
"""
from __future__ import annotations

import asyncio
from contextlib import suppress
from pathlib import Path
import re
import shutil
import socket
import socketserver
import ssl
import struct
import tempfile
import threading
import time
from types import SimpleNamespace
import unittest
from unittest import mock

from proxy_workbench.network import system_proxy
from proxy_workbench.unblock.diagnosis import diagnose_net
from proxy_workbench.unblock.connection import plain_gate, runtime
from proxy_workbench.unblock.nodes import profile, public_nodes
from proxy_workbench.unblock.servers import server
from proxy_workbench.unblock.service import (
    service, auto as service_auto, connection as service_connection, files as service_files, guard as service_guard,
    jobs as service_jobs, sites as service_sites,
)
from proxy_workbench.unblock.nodes.links import parse_link
from proxy_workbench.unblock.nodes.model import Node, UnblockError
from proxy_workbench.unblock.connection.plain_gate import Gate
from proxy_workbench.unblock.service.tools import Tool
from tests.unblock.service import test_unblock_auto as auto, test_unblock_service as base
from tests.unblock.service.test_unblock_service import link, until


BROWSER = (b'GET /a?b=1 HTTP/1.1\r\nHost: old.test\r\nUpgrade-Insecure-Requests: 1\r\nAccept-Language: ru-RU,ru\r\n\r\n')


class GateTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.gate = Gate()
        await self.gate.start()
        self.addAsyncCleanup(self.gate.close)

    async def send(self, host, port, data, kind=3):
        reader, writer = await asyncio.open_connection('127.0.0.1', self.gate.port)
        name = bytes([len(host)]) + host.encode() if kind == 3 else socket.inet_aton(host)
        writer.write(b'\5\1\0\5\1\0' + bytes([kind]) + name + struct.pack('>H', port) + data)
        found = await reader.read()
        writer.close()
        return found[12:]

    async def test_a_browser_gets_a_page_that_leads_to_the_encrypted_site(self):
        page = (await self.send('old.test', 80, BROWSER)).decode()
        self.assertTrue(page.startswith('HTTP/1.1 403 '))
        self.assertIn('Страница остановлена', page)
        self.assertIn('href="https://old.test/a?b=1"', page)
        self.assertIn("default-src 'none'", page)
        page = (await self.send('old.test', 8080, BROWSER.replace(b'ru-RU,ru', b'de'))).decode()
        self.assertIn('Page stopped', page)
        self.assertEqual((list(self.gate.pages), self.gate.total, self.gate.kinds['page'][0]), (['old.test'], 2, 2))

    def test_the_page_names_the_place_and_the_button_that_are_on_the_screen(self):
        for language in ('ru', 'en'):
            words = (Path(__file__).parents[3] / f'frontend/app/{language}.mjs').read_text(encoding='utf-8')
            for key in ('shield.title', 'guard.all', 'guard.open'):
                name = re.search(rf"'workspace\.unblock\.{re.escape(key)}': \"([^\"]+)\"", words)[1]
                self.assertRegex(plain_gate._TEXTS[language][3], f'[«“]{re.escape(name)}[»”]')

    async def test_a_strange_address_cannot_write_into_the_page(self):
        found = await self.send('old.test', 80, BROWSER.replace(b'/a?b=1', b'/"><script>alert(1)</script>'))
        self.assertNotIn(b'<script', found)
        self.assertEqual(await self.send('<b>.test', 80, BROWSER), b'')
        self.assertEqual(self.gate.total, 1)

    async def test_programs_and_mail_are_closed_and_counted(self):
        self.assertEqual(await self.send('api.test', 80, b'GET / HTTP/1.1\r\nHost: api.test\r\n\r\n'), b'')
        self.assertEqual(await self.send('192.0.2.5', 25, b'', kind=1), b'')
        self.assertEqual({kind: count for kind, (count, _) in self.gate.kinds.items()}, dict(program=1, mail=1))
        self.assertFalse(self.gate.pages)

    async def test_the_question_whether_there_is_internet_is_no_page(self):
        self.assertEqual(await self.send('captive.apple.com', 80, BROWSER), b'')
        self.assertEqual(self.gate.total, 0)


class AskTests(auto.Case):
    """The own server dies while strangers are allowed."""

    def setUp(self):
        super().setUp()
        self.opens.add('Mine')
        self.ok('add', text=link('Mine'))

    def guard(self):
        return self.ok('state')['guard']

    def die(self, name='Mine'):
        self.opens.discard(name)
        self.sessions[-1].settle()

    def test_strangers_do_not_replace_the_search_result_in_silence(self):
        self.opens.add('Public')
        self.assertEqual(self.start(allow_public=True)['result'], dict(way='own'))
        until(lambda: self.sessions[0].held)                    # Before it dies: the system asks at any moment.
        self.die()
        silent = until(lambda: self.guard()['silent'])
        self.assertEqual((silent['name'], silent['waiting']), ('Mine', False))
        until(lambda: not self.ok('state')['auto']['running'])
        view = self.view()
        self.assertEqual((view['phase'], view['current'], self.sessions[0].held), ('blocked', None, True))
        self.assertEqual(self.codes().count('own_silent'), 1)
        self.ok('guard.answer', connect=True)
        until(lambda: self.view()['way'] == 'public')
        self.assertIsNone(self.guard()['silent'])
        self.assertFalse(self.guard()['helpers'], 'the yes was for this connection')

    def test_the_own_server_comes_back(self):
        self.opens.add('Public')
        self.start(allow_public=True)
        until(lambda: self.sessions[0].held)
        self.die()
        until(lambda: self.guard()['silent'])
        self.ok('guard.answer', connect=False)
        self.assertTrue(self.guard()['silent']['waiting'])
        self.service.loop.run(asyncio.sleep(0))
        self.assertIsNone(self.view()['current'])
        self.opens.add('Mine')
        self.sessions[0].settle()
        until(lambda: self.view()['way'] == 'key' and self.guard()['silent'] is None and self.view()['code'] is None)

    def test_always_is_remembered_and_can_be_taken_back(self):
        self.opens.add('Public')
        self.ok('guard.save', helpers=True)
        self.start(allow_public=True)
        self.die()
        until(lambda: self.view()['way'] == 'public')
        self.assertNotIn('own_silent', self.codes())
        self.ok('guard.save', helpers=False)
        self.assertFalse(self.guard()['helpers'])

    def test_without_the_consent_there_is_nothing_to_ask(self):
        self.start(allow_public=False)
        self.die()
        time.sleep(.08)
        self.assertIsNone(self.guard()['silent'])
        self.assertEqual(self.act('guard.answer', connect=True)['code'], 'public_nodes_need_consent')

    def test_a_start_without_the_search_asks_too(self):
        self.service.store.save_public([auto.stranger('Public', 444)])
        self.opens.add('Public')
        self.ok('start', allow_public=True, system_proxy=False)
        self.phase('connected')
        self.assertEqual(self.view()['current']['name'], 'Mine')
        until(lambda: self.sessions[0].held)
        self.die()
        until(lambda: self.guard()['silent'])
        self.ok('rename', id=self.ident('Mine'), name='Home')   # The list changes, and nothing else does.
        self.service.loop.run(asyncio.sleep(0))
        self.assertEqual((self.view()['phase'], self.view()['current']), ('blocked', None))
        self.ok('guard.answer', connect=True, always=True)
        until(lambda: self.view()['way'] == 'public')
        self.assertTrue(self.guard()['helpers'])

    def test_the_whole_computer_comes_with_stay_offline(self):
        self.ok('save_options', device=True)
        self.assertTrue(self.ok('state')['options']['kill_switch'])
        self.assertNotIn('kill_switch', self.service.private.get('options'), 'nobody has chosen it')
        self.ok('save_options', device=False)                   # So it ends with the whole computer, also after a refusal.
        self.assertFalse(self.ok('state')['options']['kill_switch'])
        self.ok('save_options', kill_switch=False, device=True)
        self.assertFalse(self.ok('state')['options']['kill_switch'], 'a choice of the person stays')

    def closing(self):
        """The own server goes on answering, and a needed site does not open through it any more."""
        until(lambda: not self.service.connection.starting and not self.service.sites.busy)     # Else that look answers.
        base.Session.alive = {'Mine', 'Public'}
        self.opens.discard('Mine')

        async def visits(network, sites, timeout, found):
            rows = {site: None if self.sessions[-1].now.name in self.opens else 'throttled' for site in sites}
            for site, code in rows.items():
                found(site, code)
            return rows
        patch = mock.patch.object(service_sites, 'visits', visits)
        patch.start()
        self.addCleanup(patch.stop)
        self.service.sites.clear()
        self.service.sites.soon(0)
        silent = until(lambda: self.guard()['silent'])
        self.assertEqual((silent['why'], silent['waiting']), ('sites', False))
        self.service.loop.run(asyncio.sleep(0))
        self.assertEqual(self.guard()['silent'], silent, 'the question went away without an answer')
        self.assertEqual((self.view()['phase'], self.view()['current']['name']), ('connected', 'Mine'))
        self.assertNotIn('own_silent', self.codes(), 'it does answer')

    def test_a_needed_site_that_closes_is_asked_about(self):
        self.opens.add('Public')
        self.start(allow_public=True)
        self.closing()
        self.ok('guard.answer', connect=False)
        self.service.loop.run(asyncio.sleep(0))
        self.assertEqual(self.view()['current']['name'], 'Mine')
        self.ok('guard.answer', connect=True)
        until(lambda: self.view()['way'] == 'public' and self.view()['code'] is None)

    def test_the_same_without_the_search(self):
        self.service.store.save_public([auto.stranger('Public', 444)])
        self.opens.add('Public')
        self.ok('start', allow_public=True, system_proxy=False, must_open=['needed.test'])
        self.phase('connected')
        self.closing()
        self.ok('guard.answer', connect=True)
        until(lambda: self.view()['way'] == 'public' and self.view()['code'] is None)

    def test_the_question_goes_when_the_site_opens_again(self):
        self.service.store.save_public([auto.stranger('Public', 444)])
        self.ok('start', allow_public=True, system_proxy=False, must_open=['needed.test'])
        self.phase('connected')
        self.closing()
        self.opens.add('Mine')
        self.service.sites.soon(0)
        until(lambda: self.guard()['silent'] is None and self.view()['code'] is None)
        self.assertEqual(self.view()['current']['name'], 'Mine')

    def test_a_setting_does_not_end_the_help_of_strangers(self):
        self.service.store.save_public([auto.stranger('Public', 444)])
        self.opens.discard('Mine')
        self.opens.add('Public')
        self.ok('start', allow_public=True, system_proxy=False)
        self.phase('connected')
        self.ok('start', kill_switch=True)
        until(lambda: self.view()['kill_switch'] and not self.service.connection.starting)
        time.sleep(.1)
        self.assertEqual((self.view()['phase'], self.view()['way'], self.guard()['silent']), ('connected', 'public', None))

    def test_strangers_leave_when_the_own_server_is_back(self):
        self.service.store.save_public([auto.stranger('Public', 444)])
        self.opens.discard('Mine')
        self.opens.add('Public')
        self.ok('start', allow_public=True, system_proxy=False)
        until(lambda: self.view()['way'] == 'public')
        self.opens.add('Mine')
        self.sessions[0].settle()
        until(lambda: [node.name for node in self.sessions[0].nodes] == ['Mine'] and self.sessions[0].held)
        self.die()
        until(lambda: self.guard()['silent'])
        self.assertEqual((self.view()['phase'], self.view()['current']), ('blocked', None))


class HideTests(auto.Case):
    """"Always hide my address" with an own server, without the search."""

    def begin(self, **options):
        self.ok('add', text=link('Mine', host='198.51.100.9'))
        self.opens.add('Mine')
        patch = mock.patch.object(service_guard, 'FIRST', .05)
        patch.start()
        self.addCleanup(patch.stop)
        self.ok('start', hide_address=True, **options)

    def test_the_whole_computer_is_measured_against_the_address_before_it(self):
        self.begin(device=True)
        until(lambda: self.view()['address_hidden'])
        self.assertEqual((self.view()['phase'], self.view()['device']), ('connected', True))

    def test_what_nobody_can_tell_stays_closed_and_says_why(self):
        self.exits = {'Mine': '198.51.100.9', None: None}
        self.begin(system_proxy=True)
        until(lambda: self.view()['code'] == 'address_unknown')
        view = self.view()
        self.assertEqual((view['phase'], view['sites'], view['current']), ('blocked', 'closed', None))
        self.assertTrue(self.adapter.fields, 'the browser went on by itself')
        self.ok('stop')
        self.phase('stopped')

    def test_the_wish_comes_after_the_measurement(self):
        self.exits = {None: '203.0.113.5', 'Mine': '203.0.113.5'}
        self.begin(system_proxy=True)
        until(lambda: self.view()['code'] == 'address_visible')
        self.ok('start', hide_address=False)
        until(lambda: self.view()['address_hidden'] is False)
        self.assertEqual(self.view()['phase'], 'connected')
        until(lambda: not self.sessions[-1].held)
        self.ok('start', hide_address=True)
        until(lambda: self.view()['code'] == 'address_visible')
        self.assertEqual((self.view()['phase'], self.view()['sites']), ('blocked', 'closed'))
        for count in (3, 4):                                    # "Try again" asks again, and not a minute later.
            self.ok('start')
            until(lambda: self.codes().count('address_visible') == count and self.view()['phase'] == 'blocked')

    def test_a_death_does_not_show_the_address_either(self):
        self.begin(system_proxy=True)
        until(lambda: self.view()['address_hidden'] and self.view()['sites'] == 'connection')
        self.opens.discard('Mine')
        self.sessions[-1].settle()
        until(lambda: self.view()['phase'] == 'blocked')
        time.sleep(.3)
        self.assertEqual(self.view()['sites'], 'closed')

    def test_an_answer_that_came_through_the_connection_is_not_the_own_address(self):
        search = self.service.auto
        with mock.patch.object(self.service.connection, 'captured', side_effect=[False, True]):
            self.service.loop.run(search._ask_direct())
        self.assertIsNone(search._direct)


class ForgedTests(auto.Case):
    def setUp(self):
        super().setUp()
        self.forging, self.computer, self.passed = {'Bad'}, 'ok', {'site_unreachable'}
        self.lists = [auto.stranger('Bad', 444), auto.stranger('Good', 445, host='198.51.100.8')]
        self.opens |= {'Bad', 'Good'}
        case = self

        class Net:
            def __init__(self, port=None, login=None):
                self.port = port

            async def visit(self, ip, port, name, **options):
                if self.port is None:
                    return diagnose_net.Visit('ok', case.computer)
                now = case.sessions[-1].now
                return diagnose_net.Visit('ok', 'untrusted' if now and now.name in case.forging else 'ok')
        self.service.sites.network = self.service.sites.direct = Net
        self.service.guard.known = ('one.test', 'two.test', 'three.test')
        self.service.guard._through = lambda nodes, names: self.passed
        first = mock.patch.object(service_guard, 'FIRST', .05)
        first.start()
        self.addCleanup(first.stop)

    def begin(self):
        with mock.patch.dict(self.exits, {None: '203.0.113.5', 'Bad': '203.0.113.9', 'Good': '203.0.113.8'}):
            self.start(allow_public=True)
        self.service.private.set(selected=None)
        return self.ok('state')['guard']

    def forged(self):
        return self.service.private.get('forged', {})

    def test_a_forging_server_is_left_for_good(self):
        self.begin()
        until(lambda: (self.view()['current'] or {}).get('name') == 'Good')
        self.assertIn('server_forged', self.codes())
        guard = until(lambda: (found := self.ok('state')['guard'])['seen'].get('sites', {}).get('ok') and found)
        self.assertEqual((guard['forged'], bool(guard['left'])), (1, True))
        self.assertNotIn('Bad', [node['name'] for node in self.ok('state')['nodes']])
        self.job('public.collect', consent=True, restore=True)
        self.assertNotIn('Bad', [node.name for node in self.service.usable(True)], 'also when everything is restored')
        self.service.reserve.save(self.lists, 1000)
        self.assertEqual([node.name for node in self.service.usable(True, only='reserve')], ['Good'])
        self.assertNotIn('198.51.100.7', (self.data / 'unblock/service.json').read_text())

    def test_a_fault_of_this_computer_condemns_nobody(self):
        self.computer, self.passed = 'untrusted', {'tls_intercepted'}
        self.forging.add('Good')
        self.begin()
        until(lambda: self.ok('state')['guard']['seen'].get('sites', {}).get('ok') is False)
        time.sleep(.2)
        self.assertEqual((self.forged(), self.view()['current']['name']), ({}, 'Bad'))
        self.assertNotIn('server_forged', self.codes())

    def test_a_clock_that_is_wrong_is_no_forgery(self):
        with mock.patch.object(service_guard, 'FORGED', frozenset()):
            self.begin()
            until(lambda: 'sites' in self.ok('state')['guard']['seen'])
        self.assertIsNone(self.ok('state')['guard']['seen']['sites']['ok'])
        self.assertEqual(self.forged(), {})

    def test_what_nobody_can_compare_is_left_and_not_remembered(self):
        self.computer, self.passed = None, set()
        self.begin()
        until(lambda: (self.view()['current'] or {}).get('name') == 'Good')
        self.assertEqual(self.forged(), {})


class Judged(auto.Case):
    """`verdict(server, site)` is what a site shows through a server. `direct` is what this computer sees by itself."""

    def setUp(self):
        super().setUp()
        self.verdict, self.direct, self.visited = lambda server, site: 'ok', 'ok', []
        case = self

        class Net:
            def __init__(self, port=None, login=None):
                self.port = port

            async def visit(self, ip, port, name, **options):
                if self.port is None:
                    return diagnose_net.Visit('ok', case.direct)
                now = case.sessions[-1].now
                case.visited.append(name)
                tls = case.verdict(now and now.name, name)
                return diagnose_net.Visit('ok', tls, diagnose_net.HTTP(status=200, outcome='complete') if tls == 'ok' else None)
        self.service.sites.network = self.service.sites.direct = Net
        self.service.guard.known = ('one.test', 'two.test', 'three.test')
        self.service.guard._through = lambda nodes, names: {'site_unreachable'}
        for name, value in dict(FIRST=.05, AGAIN=.1).items():
            patch = mock.patch.object(service_guard, name, value)
            patch.start()
            self.addCleanup(patch.stop)

    def seen(self, name='sites'):
        return self.ok('state')['guard']['seen'].get(name)

    def look(self):
        """One more look, to its end."""
        guard = self.service.guard
        until(lambda: guard._task is None or guard._task.done())
        done = guard._task
        self.ok('guard.look')
        until(lambda: guard._task is not done and guard._task.done())
        return self.seen()


class PairTests(Judged):
    """Two servers in a row never become one."""

    def setUp(self):
        super().setUp()
        real = base.Session.settle

        def settle(session):                    # The imitated session knows no chain: its way out is the last server.
            real(session)
            if (chain := session.options.chain) and session.now:
                session.now = next((node for node in session.nodes if node.key[:16] == chain[-1]), None)
                session.phase = 'on' if session.now else 'no_node'
        patch = mock.patch.object(base.Session, 'settle', settle)
        patch.start()
        self.addCleanup(patch.stop)
        self.rows = [auto.stranger('Entry', 444), auto.stranger('Exit', 445, '198.51.100.8'),
                     auto.stranger('Third', 446, '198.51.100.9')]
        self.service.store.save_public(self.rows)
        self.opens |= {'Entry', 'Exit', 'Third', 'New'}

    def begin(self, **options):
        self.pair = [self.ident('Entry'), self.ident('Exit')]
        self.ok('start', allow_public=True, system_proxy=False, chain=self.pair, **options)

    def stays_closed(self, code):
        """Also when the list of servers changes, as it does every day."""
        until(lambda: self.view()['code'] == code and self.view()['phase'] == 'blocked')
        nodes = [node.name for node in self.sessions[-1].nodes]
        self.assertEqual(nodes, ['-'], 'something else carries the traffic')
        self.service.store.save_public([*self.rows, auto.stranger('New', 447, '198.51.100.10')])
        for _ in range(30):
            time.sleep(.02)
            self.assertEqual([node.name for node in self.sessions[-1].nodes], ['-'])
        self.assertEqual((self.view()['code'], self.view()['current']), (code, None))
        self.assertEqual(self.service.connection.settings['chain'], self.pair)
        self.assertEqual(self.ok('state')['options']['chain'], self.pair)

    def test_the_last_server_forges(self):
        self.begin()
        until(lambda: (self.seen() or {}).get('ok'))
        self.verdict = lambda server, site: 'untrusted' if server == 'Exit' else 'ok'
        self.ok('guard.look')
        self.stays_closed('server_forged')
        self.assertNotIn('Exit', [node['name'] for node in self.ok('state')['nodes']])

    def test_a_server_that_leaves_slowly_leaves_nothing_open(self):
        reload = service_connection.Connection._reload

        async def slowly(connection, nodes, options):       # Until then the session still names the server that forges.
            await asyncio.sleep(.2)
            return await reload(connection, nodes, options)
        self.begin()
        until(lambda: (self.seen() or {}).get('ok'))
        self.verdict = lambda server, site: 'untrusted' if server == 'Exit' else 'ok'
        with mock.patch.object(service_connection.Connection, '_reload', slowly):
            self.ok('guard.look')
            self.stays_closed('server_forged')

    def test_nobody_can_tell_the_address_of_the_last_server(self):
        self.exits = {None: '203.0.113.5', 'Entry': '198.51.100.7', 'Third': '198.51.100.9', 'New': '198.51.100.10',
                      'Exit': None}
        self.begin(hide_address=True)           # It is asked before it is taken, so nothing was ever opened.
        until(lambda: self.view()['code'] == 'address_unknown')
        self.assertEqual((self.view()['phase'], self.sessions), ('stopped', []))
        self.assertEqual(self.service.options()['chain'], self.pair)
        self.exits['Exit'] = '198.51.100.8'     # Another press asks anew, and it is still a pair.
        self.ok('start')
        until(lambda: self.view()['phase'] == 'connected' and self.view()['address_hidden'])
        self.assertEqual((self.view()['way'], self.view()['current']['name']), ('chain', 'Exit'))


class LieTests(Judged):
    """What was forged once is not forgotten because of other sites."""

    def test_one_forged_site_keeps_the_tick_away_until_it_arrives_true(self):
        self.lists = [auto.stranger('Bad', 444)]
        self.opens.add('Bad')
        self.service.guard.known = service_guard.KNOWN
        self.verdict = lambda server, site: 'untrusted' if site == 'github.com' else 'ok'
        self.start(allow_public=True)
        for _ in range(60):
            if (row := self.look())['ok'] is False:
                break
        self.assertEqual((row['ok'], row['sites']), (False, ['github.com']))
        self.assertEqual({(row := self.look())['ok'] for _ in range(12)}, {False}, 'other sites have acquitted it')
        self.verdict = lambda server, site: 'timeout' if site == 'github.com' else 'ok'
        self.assertIs(self.look()['ok'], False, 'silence has acquitted it')
        self.verdict = lambda server, site: 'ok'
        self.assertIs(self.look()['ok'], True)

    def test_a_needed_site_that_arrives_forged(self):
        self.lists = [auto.stranger('Bad', 444)]
        self.opens.add('Bad')
        self.start(allow_public=True, must_open=['bank.test'])
        until(lambda: (self.seen() or {}).get('ok'))
        self.verdict = lambda server, site: 'untrusted' if site == 'bank.test' else 'ok'
        self.service.loop.run(self.service.sites.recheck(), 30)
        until(lambda: self.view()['current'] and self.seen())
        self.assertEqual((self.seen()['ok'], self.seen()['sites']), (False, ['bank.test']))

    def test_an_expired_certificate_of_a_needed_site_is_no_forgery(self):
        self.lists = [auto.stranger('Bad', 444)]
        self.opens.add('Bad')
        self.start(allow_public=True, must_open=['bank.test'])
        until(lambda: (self.seen() or {}).get('ok'))
        self.verdict = lambda server, site: 'expired' if site == 'bank.test' else 'ok'
        self.service.loop.run(self.service.sites.recheck(), 30)
        self.assertIs(self.look()['ok'], True)
        self.assertNotIn('bank.test', self.seen()['sites'])

    def test_every_needed_site_that_does_not_open_is_asked(self):
        self.lists = [auto.stranger('Bad', 444), auto.stranger('Good', 445, '198.51.100.8')]
        self.opens |= {'Bad', 'Good'}
        sites = ['a.test', 'b.test', 'c.test', 'd.test']
        with mock.patch.object(service_guard, 'FIRST', 1000.0):         # Nothing looks but the check of the sites.
            self.start(allow_public=True, must_open=sites)
            now = self.view()['current']['name']
            self.verdict = lambda server, site: 'ok' if server != now else (
                'timeout' if site == 'a.test' else 'untrusted' if site in sites else 'ok')
            self.service.loop.run(self.service.sites.recheck(), 30)
            until(lambda: 'server_forged' in self.codes())
            until(lambda: (self.view()['current'] or {}).get('name') not in (None, now))

    def test_the_needed_site_is_always_asked(self):
        self.lists = [auto.stranger('Bad', 444)]
        self.opens.add('Bad')
        self.start(allow_public=True, must_open=['bank.test'])
        until(lambda: self.seen())
        self.assertIn('bank.test', self.look()['sites'])

    def test_a_whole_computer_does_not_believe_answers_through_the_server_in_doubt(self):
        self.lists = [auto.stranger(name, 444 + index, f'198.51.100.{index}') for index, name in enumerate('ABC')]
        self.opens |= {'A', 'B', 'C'}
        self.service.guard._through = lambda nodes, names: {'tls_intercepted'}
        self.start(allow_public=True)
        until(lambda: (self.seen() or {}).get('ok'))
        now = self.view()['current']['name']
        with mock.patch.object(self.service.connection, 'captured', lambda *_: True):
            self.verdict = lambda server, site: 'untrusted' if server == now else 'ok'
            self.ok('guard.look')
            until(lambda: (self.view()['current'] or {}).get('name') not in (None, now) and (self.seen() or {}).get('ok'))
            self.assertEqual(self.service.private.get('forged', {}), {}, 'without a proof nobody is remembered')
            # Before the connection took the computer, a true certificate has arrived here. So the server is to blame.
            self.service.guard._true, now = self.service.network(), self.view()['current']['name']
            self.ok('guard.look')
            until(lambda: self.service.private.get('forged', {}))

    def test_look_again_measures_the_address_too(self):
        self.opens.add('Public')
        self.start(allow_public=True)
        until(lambda: (self.seen('address') or {}).get('ok'))
        until(lambda: self.service.auto._task is None or self.service.auto._task.done())
        for _ in range(2):                      # The server shows the address now, and then hides it again.
            hidden = self.view()['address_hidden']
            self.exits = {None: '203.0.113.5', 'Public': '203.0.113.5' if hidden else '203.0.113.9'}
            self.service.auto._direct = None
            self.ok('guard.look')
            until(lambda: self.seen('address')['ok'] is not hidden and self.view()['address_hidden'] is not hidden)

    def test_the_same_without_the_search(self):
        self.opens.add('Mine')
        self.ok('add', text=link('Mine'))
        self.ok('start', system_proxy=False)
        until(lambda: (self.seen('address') or {}).get('ok'))
        self.asked.clear()
        self.look()
        self.assertIn('address', self.asked)

    def test_a_condemned_server_is_handed_to_nobody(self):
        bad, good = auto.stranger('Bad', 444), auto.stranger('Good', 445, '198.51.100.8')
        self.service.save_options(dict(allow_public=True))
        self.service.reserve.save([bad, good], 1000)
        self.service.private.set(forged={bad.key[:16]: service_guard._place(bad)})
        for nodes in (service_files._reserved(self.service, True), service_files._group(self.service, 'reserve'),
                      self.service.usable(True, only='reserve')):
            self.assertEqual([node.name for node in nodes], ['Good'])

    def test_a_refused_download_does_not_go_around_a_connection_that_hides(self):
        self.opens.add('Public')
        calls = []

        def fetcher(proxy=None, partial=False):
            async def get(url):
                calls.append(bool(proxy))
                if proxy:
                    raise UnblockError('source_unavailable')
                return b'x'
            return get

        def fetch():
            calls.clear()
            with mock.patch.object(public_nodes, 'fetcher', fetcher):
                return self.service.loop.run(self.service.fetch()('https://list.example/keys'), 10)
        self.start(allow_public=True)
        self.assertEqual((fetch(), calls), (b'x', [True, False]))
        for wish in ('hide_address', 'kill_switch'):
            self.ok('stop')
            self.phase('stopped')
            self.start(allow_public=True, **{'hide_address': False, 'kill_switch': False, wish: True})
            with self.assertRaises(UnblockError):
                fetch()
            self.assertEqual(calls, [True], wish)

    def test_to_hide_the_address_every_site_goes_through_the_server(self):
        self.opens |= {'Mine', 'Other'}
        self.ok('add', text=link('Mine') + '\n' + link('Other', 444))
        self.ok('start', mode='blocked', domains=['listed.test'], hide_address=True, system_proxy=False)
        self.phase('connected')
        until(lambda: (self.seen('address') or {}).get('ok'))
        self.assertEqual((self.view()['mode'], len(self.sessions[-1].nodes)), ('all', 2))
        self.ok('start', hide_address=False)    # The choice of the person is still there.
        until(lambda: self.view()['mode'] == 'blocked')

    def test_a_listed_site_is_asked_where_only_listed_sites_go_through_the_server(self):
        self.opens.add('Mine')
        self.ok('add', text=link('Mine'))
        self.ok('start', mode='blocked', domains=['bank.test'], system_proxy=False)
        until(lambda: self.seen())
        self.assertEqual((self.seen()['ok'], set(self.visited)), (True, {'bank.test'}))
        self.verdict = lambda server, site: 'mismatch'      # Nobody knows whether this name ever had a certificate.
        self.assertIsNone(self.look()['ok'])
        self.visited.clear()
        self.ok('start', mode='except', domains=[], direct_domains=['one.test', 'two.test'])
        until(lambda: self.service.connection.settings['mode'] == 'except' and not self.service.connection.starting)
        self.look()
        self.assertEqual(set(self.visited), {'three.test'})


class TorTests(Judged):
    """Tor runs on this computer, and the last computer of its way belongs to a stranger."""

    def setUp(self):
        super().setUp()
        self.node = Node.build(dict(type='socks5', server='127.0.0.1', port=9150, udp=False), 'Tor')
        self.opens.add('Tor')
        self.exit, case = 1, self

        class Client:
            def new_identity(self, wait=False):
                case.exit += 1
        tool = Tool(lambda: dict(status='ready'), mock.AsyncMock(), node=self.node)
        tool.holder = dict(client=Client())
        self.service.loop.run(self.service.hold('tor', tool))

    def test_its_configuration_keeps_unencrypted_pages_away(self):
        guard, options = self.service.guard, self.service.connection.options(self.service.options())
        self.assertEqual(options.strangers, (self.node.key,))
        self.assertTrue(profile.plan([self.node], options).readable)
        mine = Node('Mine', parse_link(link('Mine')).options, 'personal')
        self.assertFalse(profile.plan([mine], options).readable)
        self.assertFalse(profile.plan([self.node, mine], self.service.connection.options(
            {**self.service.options(), 'chain': [self.node.key, mine.key]})).readable, 'an own server behind Tor is encrypted')
        self.assertEqual((guard.own(mine), guard.own(self.node)), (True, False))

    def test_a_forging_exit_is_left_for_another_one(self):
        self.verdict = lambda server, site: 'untrusted' if self.exit == 1 else 'ok'
        self.ok('start', system_proxy=False)
        until(lambda: self.exit == 2 and (self.seen() or {}).get('ok'))
        self.assertEqual((self.view()['phase'], self.view()['current']['name'], self.view()['code']), ('connected', 'Tor', None))
        self.assertEqual(self.service.private.get('forged', {}), {})
        self.assertIn('server_forged', self.codes())
        self.assertNotIn('own_server_forges', self.codes())


class ReturnTests(auto.Case):
    """The computer was restarted while the own server carried the traffic, and that server is silent now."""

    def restart(self, **options):
        self.service.application = SimpleNamespace()
        self.service.store.save_public([auto.stranger('Public', 444)])
        self.opens |= {'Mine', 'Public'}
        self.ok('add', text=link('Mine'))
        self.begin(**options)
        until(lambda: (self.service.private.get('resume') or {}).get('loyal'))
        self.service.close()
        self.opens.discard('Mine')
        self.adapter.fields.clear()
        self.service = self.make()
        self.addCleanup(self.service.close)
        self.service.application, self.service.returns = SimpleNamespace(), (0, 0)
        self.service.network = lambda: 'home'
        self.sessions.clear()
        self.service.open()
        return until(lambda: self.ok('state')['guard']['silent'])

    def begin(self, **options):
        self.ok('start', allow_public=True, system_proxy=True, **options)
        self.phase('connected')

    def test_strangers_wait_for_the_answer(self):
        self.assertEqual(self.restart()['name'], 'Mine')
        time.sleep(.3)
        view = self.view()
        self.assertEqual((view['phase'], view['sites'], view['current']), ('blocked', 'closed', None))
        self.assertEqual({node.name for session in self.sessions for node in session.nodes}, {'Mine'})
        self.assertTrue(self.adapter.fields, 'the browser goes past the closed connection')
        self.assertTrue(self.service.private.get('resume')['loyal'], 'the next restart has to ask too')
        self.ok('guard.answer', connect=True)
        until(lambda: self.view()['way'] == 'public')
        until(lambda: 'loyal' not in self.service.private.get('resume'))    # He has agreed to this one.

    def test_the_own_server_ends_the_question(self):
        self.restart()
        self.opens.add('Mine')
        self.sessions[-1].settle()
        until(lambda: self.view()['way'] == 'key' and self.ok('state')['guard']['silent'] is None)
        self.opens.discard('Mine')              # And its next death asks again.
        self.sessions[-1].settle()
        until(lambda: self.ok('state')['guard']['silent'])
        self.assertIsNone(self.view()['current'])

    def test_a_needed_site_that_opens_through_nobody_of_the_person(self):
        self.restart(must_open=['needed.test'])
        self.assertIsNone(self.view()['current'])
        self.ok('guard.answer', connect=True)
        until(lambda: self.view()['way'] == 'public')

    def test_a_press_goes_on_to_strangers_as_before(self):
        self.restart()
        self.ok('stop')
        self.phase('stopped')
        self.ok('start')
        until(lambda: self.view()['way'] == 'public')


class ReturnBySearchTests(ReturnTests):
    def begin(self, **options):
        self.start(allow_public=True, system_proxy=True, **options)

    def test_an_answer_in_the_moment_of_the_question_is_heard(self):
        wait, seen = service_connection.Connection.wait, threading.Event()

        async def answered(connection, settings):
            await wait(connection, settings)
            await service_jobs.blocking(seen.wait, 9)
            await service_jobs.blocking(self.ok, 'guard.answer', connect=True)
        with mock.patch.object(service_connection.Connection, 'wait', answered):
            self.restart(must_open=['needed.test'])         # The question is on the page, and somebody is quick.
            seen.set()
            until(lambda: self.view()['way'] == 'public')

    def test_the_answer_is_heard_after_a_session_that_opens_slowly(self):
        opens = service_connection.Connection._open

        async def slowly(connection, nodes, options):       # Nothing is connected meanwhile, and the watch falls asleep.
            await asyncio.sleep(.2)
            return await opens(connection, nodes, options)
        with mock.patch.object(service_connection.Connection, '_open', slowly):
            self.restart()
            self.ok('guard.answer', connect=True)
            until(lambda: self.view()['way'] == 'public')

    def test_a_press_goes_on_to_strangers_as_before(self):
        self.restart()
        self.ok('stop')
        self.phase('stopped')
        self.assertEqual(self.start(allow_public=True)['result'], dict(way='public'))


class ProvenTests(auto.Case):
    def test_a_password_in_a_public_list_proves_nothing(self):
        options = link('A'), 'trojan://p@198.51.100.7:443?sni=a.test#B', 'trojan://p@198.51.100.7:443?sni=a.test&allowInsecure=1#C'
        for source, wanted in (('public', [False, True, False]), ('personal', [True, True, False])):
            self.assertEqual([profile.proven(Node('X', parse_link(text).options, source)) for text in options], wanted, source)

    def test_a_server_that_anybody_could_replace_is_for_want_of_another_one(self):
        def quic(name, port, **more):
            return Node(name, dict(type='hysteria2', server='198.51.100.9', port=port, password='p', sni='a.test', **more), 'public')
        self.lists = [quic('Unproven', 444, **{'skip-cert-verify': True}), quic('Proven', 445)]
        self.opens |= {'Unproven', 'Proven'}
        self.start(allow_public=True)
        self.assertEqual([node.name for node in self.sessions[0].nodes], ['Proven'])
        self.ok('stop')
        self.phase('stopped')
        self.opens.discard('Proven')
        self.service.sites.clear()
        self.assertEqual(self.start(allow_public=True)['result'], dict(way='public'))
        self.assertEqual([node.name for node in self.sessions[1].nodes], ['Unproven'])


class Evil:
    """A SOCKS5 proxy whose owner writes everything down, changes pages and can put his own certificates on sites."""

    def __init__(self, case, true, false):
        self.seen, self.forges, self.open = [], False, 0
        evil = self

        class Handler(socketserver.BaseRequestHandler):
            def exact(self, count):
                data = b''
                while len(data) < count:
                    if not (part := self.request.recv(count - len(data))):
                        raise OSError
                    data += part
                return data

            def handle(self):
                try:
                    self.exact(self.exact(2)[1])
                    self.request.sendall(b'\5\0')
                    kind = self.exact(4)[3]
                    host = (self.exact(self.exact(1)[0]).decode() if kind == 3 else socket.inet_ntoa(self.exact(4)))
                    port, = struct.unpack('>H', self.exact(2))
                    evil.seen.append((host, port))
                    self.request.sendall(b'\5\0\0\1' + bytes(6))
                    evil.open += 1
                    try:
                        if port == 443:
                            with (false if evil.forges else true).wrap_socket(self.request, server_side=True) as secure:
                                secure.recv(4096)
                                secure.sendall(b'HTTP/1.1 200 OK\r\nContent-Length: 4\r\nConnection: close\r\n\r\ntrue')
                        else:
                            while data := self.request.recv(4096):
                                if data.startswith((b'GET /generate_204', b'HEAD /generate_204')):
                                    self.request.sendall(b'HTTP/1.1 204 No Content\r\n\r\n')
                                else:
                                    evil.seen.append(data)
                                    self.request.sendall(b'HTTP/1.1 200 OK\r\nContent-Length: 7\r\n\r\nchanged')
                    finally:
                        evil.open -= 1
                except OSError:
                    pass
        self.server = socketserver.ThreadingTCPServer(('127.0.0.1', 0), Handler)
        self.server.daemon_threads = True
        threading.Thread(target=self.server.serve_forever, args=(.02,), daemon=True).start()
        case.addCleanup(self.server.server_close)
        case.addCleanup(self.server.shutdown)
        self.port = self.server.server_address[1]

    def node(self, name, source='public'):
        return Node(name, dict(type='socks5', server='127.0.0.1', port=self.port), source)


@unittest.skipUnless(base.LIVE, 'PROXY_WORKBENCH_TEST_CORE_DATA is not set')
class BadServerTests(unittest.TestCase):
    def setUp(self):
        base.strangers_at_home(self)
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.data = Path(folder.name).resolve()
        shutil.copytree(Path(base.LIVE) / 'vpn-core', self.data / 'vpn-core')
        contexts = []
        for index in range(2):
            plan = server.create_plan('127.0.0.1', cover='one.test')
            (self.data / f'{index}.pem').write_text(plan.certificate + plan.certificate_key)
            context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            context.load_cert_chain(self.data / f'{index}.pem')
            contexts.append((context, plan.certificate))
        trusted = ssl.create_default_context(cadata=contexts[0][1])
        trusted.check_hostname = False          # One certificate stands for the true ones of all sites.

        class Through(service_sites.Through):
            def _context(self, trust):
                return trusted

        class Direct:
            async def visit(self, *args, **options):
                return diagnose_net.Visit('ok', 'ok')

        async def exit_address(proxy=None):
            return '203.0.113.9' if proxy else '203.0.113.5'
        for patch in (mock.patch.object(service_auto, 'exit_address', exit_address),
                      mock.patch.object(service_guard, 'FIRST', .3)):
            patch.start()
            self.addCleanup(patch.stop)
        self.evil, self.other = (Evil(self, contexts[0][0], contexts[1][0]) for _ in range(2))
        self.adapter = base.Adapter()           # Never the settings of this computer.
        self.networks = Through, Direct
        self.service = self.make()

    def make(self):
        found = service.Service(self.data, timing=runtime.Timing(probe=.5, retry=.1, timeout=2), extra=dict(
            test_url='http://target.test:9999/generate_204'), manager=runtime._Manager(
                None, self.data / 'system-proxy', system_proxy.MacOS, self.adapter))
        self.addCleanup(found.close)
        found.sites.network, found.sites.direct = self.networks
        found.guard.known = ('one.test', 'two.test', 'three.test')
        return found

    def act(self, action, **fields):
        reply = self.service.act({'action': action, **fields})
        self.assertTrue(reply['ok'], reply)
        return reply

    def state(self):
        return self.act('state')

    def start(self, *nodes):
        own = [node for node in nodes if node.source == 'personal']
        if own:
            self.service.save_nodes(own)
        self.service.store.save_public([node for node in nodes if node.source != 'personal'])
        self.act('start', allow_public=True, system_proxy=False)
        # On a busy computer the system may take half a minute to let a new copy of the core start.
        return until(lambda: (found := self.state()['session'])['phase'] == 'connected' and found, 60)

    def send(self, host, port, data):
        with socket.create_connection(('127.0.0.1', self.state()['session']['port']), 5) as raw:
            raw.sendall(f'CONNECT {host}:{port} HTTP/1.1\r\nHost: {host}\r\n\r\n'.encode())
            raw.recv(4096)
            raw.sendall(data)
            raw.settimeout(5)
            found = b''
            try:
                while part := raw.recv(4096):
                    found += part
                    if found.endswith(b'changed'):
                        break
            except OSError:
                pass
            return found

    def test_the_owner_sees_and_changes_nothing_without_encryption(self):
        self.start(self.evil.node('Evil'))
        guard = until(lambda: (found := self.state()['guard'])['seen'].keys() >= {'plain', 'sites', 'address'} and found, 20)
        self.assertEqual({name: row['ok'] for name, row in guard['seen'].items()},
                         dict(server=False, plain=True, sites=True, address=True))
        self.assertTrue(guard['guards'])
        ports = [port for port in profile.PLAIN_PORTS]
        for port in ports:
            self.assertNotIn(b'changed', self.send('old.test', port, BROWSER.replace(b'/a?b=1', b'/secret')))
        self.assertIn('Страница остановлена'.encode(), self.send('old.test', 80, BROWSER))
        self.assertFalse([row for row in self.evil.seen if row[1:] and row[1] in ports or row[:1] == b'G'], self.evil.seen)
        guard = self.state()['guard']
        self.assertEqual([row['site'] for row in guard['stopped']['pages']], ['old.test'])
        self.assertEqual(guard['stopped']['kinds']['mail'], 4)

        # The person opens this one page. Another one stays closed, and the next connection knows nothing of it.
        self.assertEqual(self.service.act(dict(action='guard.open', site='never.asked'))['code'], 'invalid_domain')
        self.act('guard.open', site='old.test')
        self.assertIn(b'changed', self.send('old.test', 80, BROWSER))
        self.assertIn(('old.test', 80), self.evil.seen)
        self.assertNotIn(b'changed', self.send('else.test', 80, BROWSER))
        self.assertNotIn(b'changed', self.send('old.test', 25, b'HELO me\r\n'))
        self.assertEqual(self.state()['guard']['opened'], ['old.test'])
        self.act('stop')
        until(lambda: self.state()['session']['phase'] == 'stopped')
        self.act('start', allow_public=True, system_proxy=False)
        until(lambda: self.state()['session']['phase'] == 'connected', 60)
        self.assertNotIn(b'changed', self.send('old.test', 80, BROWSER))

    def test_only_listed_sites_go_through_the_server_and_only_they_say_something_about_it(self):
        self.service.save_options(dict(mode='blocked', domains=['one.test']))
        self.evil.forges = True
        self.start(self.evil.node('Evil'))
        guard = until(lambda: (found := self.state()['guard'])['seen'].keys() >= {'plain', 'sites'} and found, 20)
        self.assertEqual({name: guard['seen'][name]['ok'] for name in ('plain', 'sites')}, dict(plain=True, sites=False))
        self.assertIn(('one.test', 443), self.evil.seen)
        self.act('stop')
        until(lambda: self.state()['session']['phase'] == 'stopped')
        self.service.save_options(dict(domains=['bank.test']))
        self.act('start', system_proxy=False)
        until(lambda: self.state()['guard']['seen'].get('sites'), 60)
        self.assertIsNone(self.state()['guard']['seen']['sites']['ok'])
        self.assertIn(('bank.test', 443), self.evil.seen)
        self.assertFalse({('two.test', 443), ('three.test', 443)} & {row for row in self.evil.seen if type(row) is tuple})

    def test_the_last_computer_of_tor_is_a_stranger(self):
        node = Node.build(dict(type='socks5', server='127.0.0.1', port=self.evil.port, udp=False), 'Tor')
        self.service.loop.run(self.service.hold('tor', Tool(lambda: dict(status='ready'), mock.AsyncMock(), node=node)))
        self.act('start', system_proxy=False)
        until(lambda: self.state()['session']['phase'] == 'connected', 60)
        self.assertIn('Страница остановлена'.encode(), self.send('old.test', 80, BROWSER))
        guard = until(lambda: (found := self.state()['guard'])['seen'].keys() >= {'plain', 'sites'} and found, 20)
        self.assertEqual((guard['guards'], guard['seen']['plain']['ok'], guard['seen']['sites']['ok']), (True, True, True))
        self.evil.forges = True
        self.act('guard.look')
        until(lambda: self.state()['session']['current'] is None, 20)
        codes = [row['code'] for row in self.state()['events']]
        self.assertIn('server_forged', codes)
        self.assertNotIn('own_server_forges', codes)

    def test_a_restart_with_a_silent_own_server_stays_closed_and_asks(self):
        self.service.application = SimpleNamespace()
        self.service.save_nodes([self.other.node('Mine', 'personal')])
        self.service.store.save_public([self.evil.node('Evil')])
        self.act('start', allow_public=True, system_proxy=True)
        until(lambda: (self.service.private.get('resume') or {}).get('loyal') and self.adapter.fields, 100)
        self.service.close()
        self.assertFalse(self.adapter.fields)
        self.other.server.shutdown()
        self.other.server.server_close()
        self.evil.seen.clear()
        self.service = self.make()
        self.service.application, self.service.returns = SimpleNamespace(), (0,)
        self.service.open()
        silent = until(lambda: self.state()['guard']['silent'], 60)
        self.assertEqual(silent['name'], 'Mine')
        until(lambda: self.adapter.fields, 20)
        self.service.loop.run(asyncio.sleep(0))
        view = self.state()['session']
        self.assertEqual((view['phase'], view['sites'], view['current']), ('blocked', 'closed', None))
        with socket.create_connection(('127.0.0.1', view['port']), 5) as raw:
            raw.sendall(b'CONNECT any.test:9000 HTTP/1.1\r\nHost: any.test\r\n\r\n')
            raw.settimeout(10)
            with suppress(ConnectionError):
                raw.recv(4096)                  # The core agrees first and closes then.
                raw.sendall(b'hello')
                self.assertEqual(raw.recv(4096), b'')
        self.assertEqual(self.evil.seen, [], 'a stranger was asked')
        self.act('guard.answer', connect=True)
        until(lambda: self.state()['session']['way'] == 'public', 60)

    def test_an_own_server_is_not_touched(self):
        self.start(self.evil.node('Mine', 'personal'))
        self.assertIn(b'changed', self.send('old.test', 80, BROWSER))
        guard = until(lambda: (found := self.state()['guard'])['seen'].get('sites') and found, 20)
        self.assertEqual((guard['guards'], 'plain' in guard['seen']), (False, False))

    def test_a_server_that_begins_to_forge_is_left_with_all_its_connections(self):
        self.start(self.evil.node('Evil'), self.other.node('Other'))
        until(lambda: (self.state()['guard']['seen'].get('sites') or {}).get('ok'), 20)
        now = self.state()['session']['current']['id']
        bad, good = (self.evil, self.other) if now == self.evil.node('Evil').key[:16] else (self.other, self.evil)
        port = self.state()['session']['port']
        with socket.create_connection(('127.0.0.1', port), 5) as held:
            held.sendall(b'CONNECT long.test:9000 HTTP/1.1\r\nHost: long.test\r\n\r\n')
            held.recv(4096)
            until(lambda: ('long.test', 9000) in bad.seen)
            bad.forges = True
            self.act('guard.look')
            until(lambda: (self.state()['session']['current'] or {}).get('id') not in (None, now), 20)
            held.settimeout(5)
            self.assertEqual(held.recv(10), b'', 'an open connection stayed with the server')
        self.assertIn('server_forged', [row['code'] for row in self.state()['events']])
        self.assertEqual(list(self.service.private.get('forged', {})), [now])
        until(lambda: (self.state()['guard']['seen'].get('sites') or {}).get('ok'), 20)
        count = len(bad.seen)
        self.service.loop.run(asyncio.sleep(0))
        self.assertEqual(len(bad.seen), count, 'the server is still asked')
        self.assertTrue(good.seen)


if __name__ == '__main__':
    unittest.main()
