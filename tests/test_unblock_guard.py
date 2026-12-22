"""Protection from strangers' servers: the gate for unencrypted traffic, forged certificates, and a silent own server.

`BadServerTests` runs the real service with the pinned Mihomo against a proxy on this computer that writes down what it
sees, changes a page and forges certificates. It needs PROXY_WORKBENCH_TEST_CORE_DATA. Nothing leaves this computer.
"""
from __future__ import annotations

import asyncio
from pathlib import Path
import shutil
import socket
import socketserver
import ssl
import struct
import tempfile
import threading
import time
import unittest
from unittest import mock

from proxy_workbench import system_proxy
from proxy_workbench.unblock import (diagnose_net, plain_gate, profile, runtime, server, service, service_auto,
                                     service_guard, service_sites)
from proxy_workbench.unblock.links import parse_link
from proxy_workbench.unblock.model import Node
from proxy_workbench.unblock.plain_gate import Gate
from tests import test_unblock_auto as auto, test_unblock_service as base
from tests.test_unblock_service import link, until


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
        time.sleep(.3)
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
        time.sleep(.4)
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
        time.sleep(.3)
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
        time.sleep(.2)
        self.assertEqual(self.guard()['silent'], silent, 'the question went away without an answer')
        self.assertEqual((self.view()['phase'], self.view()['current']['name']), ('connected', 'Mine'))
        self.assertNotIn('own_silent', self.codes(), 'it does answer')

    def test_a_needed_site_that_closes_is_asked_about(self):
        self.opens.add('Public')
        self.start(allow_public=True)
        self.closing()
        self.ok('guard.answer', connect=False)
        time.sleep(.2)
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
        self.exits = {'Mine': '198.51.100.9'}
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
        adapter = base.Adapter()                # Never the settings of this computer.
        self.service = service.Service(self.data, timing=runtime.Timing(probe=.5, retry=.1, timeout=2), extra=dict(
            test_url='http://target.test:9999/generate_204'), manager=runtime._Manager(
                None, self.data / 'system-proxy', system_proxy.MacOS, adapter))
        self.addCleanup(self.service.close)
        self.service.sites.network, self.service.sites.direct = Through, Direct
        self.service.guard.known = ('one.test',) * 4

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
        time.sleep(1.5)
        self.assertEqual(len(bad.seen), count, 'the server is still asked')
        self.assertTrue(good.seen)


if __name__ == '__main__':
    unittest.main()
