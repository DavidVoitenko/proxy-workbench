"""Many own proxies: an address that changes by the clock, a check by the clock, and a fixed port for each profile."""
from __future__ import annotations

import base64
import contextlib
import json
import os
from pathlib import Path
import shutil
import socket
import socketserver
import threading
import time
from types import SimpleNamespace
import unittest
from unittest import mock

from proxy_workbench.gateway.rotation import native_alerts
from proxy_workbench.unblock.service import many as service_many, ports as service_ports, proxies as service_proxies
from proxy_workbench.unblock.nodes.model import Node, UnblockError
from proxy_workbench.unblock.nodes.proxy_check import Report
from tests.unblock.service import test_unblock_service as base
from tests.unblock.service.test_unblock_service import LIVE, link, until


def proxy(number, kind='http', **more):
    return Node.build(dict(type=kind, server='192.0.2.7', port=8000 + number, **more), f'Own {number}', 'personal')


class TurnTests(base.Case):
    def setUp(self):
        super().setUp()
        self.turn, self.now = self.service.many.turn, 0.0
        self.turn._clock = lambda: self.now
        base.Session.alive = {'One', 'Two', 'Three'}

    def wait(self):
        """Some looks at the clock."""
        looked = self.turn.tick
        seen = []

        async def tick():
            await looked()
            seen.append(1)
        self.turn.tick = tick
        until(lambda: len(seen) > 3)
        self.turn.tick = looked

    def current(self):
        return self.view()['current']['name']

    def test_the_address_goes_through_all_own_servers_that_work(self):
        self.connect('One', 'Two', 'Dead', 'Three')
        self.service.remember([dict(id=self.ident(name), delay=None if name == 'Dead' else 9, code='timeout' if name == 'Dead' else None)
                               for name in ('One', 'Two', 'Dead', 'Three')])
        self.ok('address.every', minutes=10)
        self.wait()
        seen = [self.current()]
        for _ in range(3):
            self.now += 599
            self.wait()
            self.assertEqual(self.current(), seen[-1])          # Not a second earlier than promised.
            self.now += 2
            seen.append(until(lambda: (name := self.current()) != seen[-1] and name))
            self.wait()
        self.assertEqual(seen, ['One', 'Two', 'Three', 'One'])
        view = self.ok('state')['many']['turn']
        self.assertEqual((view['minutes'], view['among'], view['why']), (10, 3, None))
        self.assertAlmostEqual(view['at'], time.time() + 600, delta=5)
        self.ok('address.every', minutes=0)
        self.now += 5000
        self.wait()
        self.assertEqual(self.current(), 'One')
        self.assertEqual(self.act('address.every', minutes=-1)['code'], 'invalid_minutes')

    def test_a_server_that_the_connection_refuses_does_not_stop_the_clock(self):
        """It answers the check, so nothing in the list says no, but a site that the person needs stays closed there."""
        self.connect('One', 'Two', 'Three')
        self.service.remember([dict(id=self.ident(name), delay=9, code=None) for name in ('One', 'Two', 'Three')])
        self.turn.soon, asked, select = 5, [], self.service.connection.select
        refused = self.ident('Two')
        self.enterContext(mock.patch.object(self.service.connection, 'select', lambda ident: (
            asked.append(ident), ident == refused or select(ident))))
        self.ok('address.every', minutes=10)
        self.wait()
        for _ in range(3):
            self.now += 601
            self.wait()
        self.assertEqual([asked.count(self.ident(name)) for name in ('Two', 'Three')], [1, 1])
        self.assertIn(self.current(), ('Three', 'One'))

    def test_strangers_do_not_help_out_and_the_reason_is_named(self):
        stranger = Node.build(dict(type='socks5', server='198.51.100.4', port=1080), 'Two', 'public')
        self.connect('One')
        self.service.store.save_group('found', [stranger])
        self.ok('save_options', allow_public=True)
        self.ok('address.every', minutes=1)
        self.wait()
        self.assertEqual(self.ok('state')['many']['turn'] | dict(at=0), dict(minutes=1, among=1, why='one_server', at=0))
        self.now += 1000
        self.wait()
        self.assertEqual(self.current(), 'One')
        self.ok('save_options', strategy='manual')
        self.ok('stop')
        self.phase('stopped')
        self.assertEqual(self.ok('state')['many']['turn']['why'], 'constant')


class WatchTests(base.Case):
    def setUp(self):
        super().setUp()
        self.service.application, self.told, self.dead, self.net = SimpleNamespace(), [], set(), True
        self.watch = self.service.many.watch
        self.watch.step = self.watch.again = .02
        self.nodes = [proxy(number, username='me', password='pw') for number in range(5)]
        for patch in (mock.patch.object(service_proxies, '_desk', side_effect=UnblockError('own_proxies_unavailable')),
                      mock.patch('proxy_workbench.unblock.nodes.proxy_check.examine', self.examine),
                      mock.patch.object(service_many, '_online', lambda: self.net),
                      mock.patch.object(native_alerts, 'executable', lambda: 'program'),
                      mock.patch.object(native_alerts, 'show', lambda program, title, text: self.told.append(text))):
            self.enterContext(patch)

    def examine(self, node):
        return Report('proxy_silent') if node.port - 8000 in self.dead else Report(None, 30, None)

    def last(self):
        return (self.ok('state')['many']['watch']['last'] or {}).get('working')

    def again(self):
        self.service.private.merge('watched', at=1)

    def test_one_button_checks_now_and_tells_only_what_has_changed(self):
        self.service.store.save_group('own', self.nodes)
        self.ok('watch.every', minutes=60, least=3)
        until(lambda: self.last() == 5)
        self.assertEqual(self.told, [])
        self.dead = {0, 1, 2}
        self.again()
        until(lambda: self.told)
        self.assertRegex(self.told[0], r'2\D+5')
        self.again()
        until(lambda: self.ok('state')['many']['watch']['last']['at'] > 1)
        self.assertEqual(len(self.told), 1)
        self.dead = set(range(5))
        self.again()
        until(lambda: len(self.told) == 2)
        self.dead = set()
        self.again()
        until(lambda: len(self.told) == 3)
        view = self.ok('state')['many']['watch']
        self.assertEqual((view['last']['working'], view['last']['total'], view['last']['low']), (5, 5, False))
        self.assertAlmostEqual(view['next'], time.time() + 3600, delta=10)
        self.assertNotIn('192.0.2.7', ''.join(self.told))
        self.assertTrue(all(row['last']['ok'] for row in self.ok('state')['nodes']))
        self.ok('watch.every', minutes=0)
        self.assertFalse(self.service.many.wanted())

    def test_switching_it_off_ends_the_check_without_a_message(self):
        self.service.store.save_group('own', self.nodes)
        going, go_on = threading.Event(), threading.Event()

        def examine(node):
            going.set()
            go_on.wait(10)
            return Report('proxy_silent')
        with mock.patch('proxy_workbench.unblock.nodes.proxy_check.examine', examine):
            self.ok('watch.every', minutes=60, least=5)
            self.assertTrue(going.wait(10))
            self.ok('watch.every', minutes=0)
            go_on.set()
            until(lambda: not self.watch.running)
        time.sleep(.1)
        self.assertEqual((self.told, self.last()), ([], None))
        self.ok('watch.every', minutes=60, least=5)         # The same button again.
        until(lambda: self.last() == 5)

    def test_no_internet_is_not_blamed_on_the_proxies(self):
        self.service.store.save_group('own', self.nodes)
        self.dead, self.net = set(range(5)), False
        self.ok('watch.every', minutes=60, least=1)
        until(lambda: self.ok('state')['many']['watch']['offline'])
        self.assertEqual((self.told, self.last()), ([], None))
        self.assertTrue(all(row['last'] is None for row in self.ok('state')['nodes']))

    def test_it_goes_on_after_a_restart_and_only_in_the_application(self):
        self.service.store.save_group('own', self.nodes)
        self.ok('watch.every', minutes=60, least=1)
        until(lambda: self.last() == 5)
        self.service.close()
        self.service = self.make()
        self.addCleanup(self.service.close)
        self.assertTrue(self.service.waiting())
        self.ok('state')
        self.assertFalse(self.service.many.watch._going)        # A terminal has no page and ends with its command.
        for minutes, least in ((5, 1), (1441, 1), (60, 0)):
            self.assertEqual(self.act('watch.every', minutes=minutes, least=least)['code'], 'invalid_minutes')


class RowsTests(base.Case):
    def test_both_places_are_asked_once(self):
        mine = proxy(1, username='me', password='pw')
        self.service.store.save_group('own', [mine, proxy(2)])
        rows = [dict(id=str(number), status=status) for number, status in enumerate(('auth_failed', 'passed', 'expired', 'passed'))]

        def point(port, scheme='http'):
            return SimpleNamespace(scheme=scheme, host='192.0.2.7', port=port)

        def resolve(desk, items):
            self.assertEqual([item['status'] for item in items], ['unchecked', 'passed', 'passed'])
            return [SimpleNamespace(endpoint=point(8001), username='me', password='pw'),
                    SimpleNamespace(endpoint=point(8001), username='other', password='pw'),
                    SimpleNamespace(endpoint=point(9, 'socks4'), username='', password='')], [items[0]]
        with (mock.patch.object(service_proxies, '_desk'), mock.patch('proxy_workbench.proxies.own.own_exits.listing', return_value=rows),
              mock.patch('proxy_workbench.proxies.own.own_exits.resolve', resolve)):
            nodes, skipped = service_many.own_proxies(self.service)
        self.assertEqual(([(node.port, node.options.get('username')) for node in nodes], skipped),
                         ([(8001, 'me'), (8002, None), (8001, 'other')], 2))


class WholeListTests(base.Case):
    def test_all_five_hundred_rows_reach_the_check_and_the_list(self):
        """The real store of "My proxies". Only the check itself, which needs the core, is replaced."""
        from proxy_workbench.proxies.own.desk import PersonalDesk
        from proxy_workbench.unblock.connection.controller import Result
        desk = PersonalDesk(self.data)
        desk._factory = lambda: None                            # Never the password store of this computer.
        self.addCleanup(desk.close)
        text = '\n'.join(f'http://me:pw@192.0.2.{number % 5 + 1}:{20000 + number}' for number in range(500))
        ticket = desk.handle('preview', dict(text=text))['ticket']
        desk.handle('import', dict(ticket=ticket, storage='session', provider=''))
        self.service.application = SimpleNamespace(personal=desk)
        rows = self.ok('proxies.own')['rows']
        self.assertEqual(len(rows), 500)
        asked = []

        async def check(service, nodes, job):
            asked.extend(nodes)
            return [Result(node, 20) for node in nodes]
        with mock.patch.object(service_proxies, '_test', check):
            done = self.job('proxies.use', source='own', consent=True, ids=[row['id'] for row in rows])
        self.assertEqual((done['code'], done['result']['tested'], done['result']['working'], len(asked)), (None, 500, 500, 500))
        nodes, skipped = service_many.own_proxies(self.service)
        self.assertEqual((len(nodes), skipped), (500, 0))       # The same proxy in both places is one proxy.


class SlowStartTests(base.Case):
    def test_a_port_whose_first_start_failed_comes_by_itself(self):
        ports, tries = self.service.many.ports, []
        ports.look = ports._pause = .02
        self.service.store.save_group('own', [proxy(1)])

        def serve():
            tries.append(1)
            if len(tries) < 4:
                raise UnblockError('listener_unverified')
            ports._core, ports._states, ports._loaded = SimpleNamespace(alive=lambda: True, close=lambda: None), {ports.saved()[0]['port']: 'on'}, ports._wanted()
        with mock.patch.object(ports, '_serve', serve), mock.patch.object(ports, '_measure'):
            self.assertFalse(self.act('port.add', id=self.ident('Own 1'))['ok'])        # Twice in vain.
            self.assertEqual(len(self.ok('state')['many']['ports']['rows']), 1)
            until(lambda: self.ok('state')['many']['ports']['rows'][0]['state'] == 'on')


class DocumentTests(unittest.TestCase):
    def test_a_port_has_one_way_out_or_none(self):
        found = service_ports.document([(19101, proxy(1)), (19102, None), (19103, proxy(3, 'socks5'))])
        self.assertEqual(found['rules'], ['IN-NAME,p19101,p19101', 'IN-NAME,p19103,p19103', 'MATCH,REJECT'])
        self.assertNotIn('proxy-groups', found)
        self.assertEqual({row['listen'] for row in found['listeners']}, {'127.0.0.1'})
        self.assertNotIn('DIRECT', json.dumps(found))

    def test_the_browser_gets_its_own_folder_and_no_way_past_the_port(self):
        argv = service_ports.command('/browser', Path('/data/one'), 19101)
        self.assertIn('--proxy-server=http://127.0.0.1:19101', argv)
        self.assertIn('--proxy-bypass-list=<-loopback>', argv)
        self.assertTrue(any(item.startswith('--user-data-dir=') for item in argv))
        self.assertTrue(any('disable_non_proxied_udp' in item for item in argv))


class PortTests(base.Case):
    def test_only_an_own_server_gets_a_port_and_keeps_it(self):
        ports = self.service.many.ports
        self.service.store.save_group('found', [Node.build(dict(type='socks5', server='198.51.100.4', port=1), 'X', 'public')])
        self.service.store.save_group('own', [proxy(1), proxy(2)])
        first, second, stranger = self.ident('Own 1'), self.ident('Own 2'), self.ident('X')
        with mock.patch.object(ports, '_serve'), mock.patch.object(ports, 'begin'):
            self.assertEqual(self.act('port.add', id=stranger)['code'], 'unknown_node')
            one, two = self.ok('port.add', id=first), self.ok('port.add', id=second)
            self.assertNotEqual(one['port'], two['port'])
            self.assertEqual(self.ok('port.add', id=first)['port'], one['port'])
            ports._states = {one['port']: 'on'}
            with mock.patch.object(service_ports, '_browser', return_value='/browser'), mock.patch.object(service_ports.subprocess, 'Popen') as opened:
                self.ok('port.browser', id=first)
                self.assertEqual(self.act('port.browser', id=second)['code'], 'port_unavailable')
            self.assertIn(f'--proxy-server=http://127.0.0.1:{one["port"]}', opened.call_args.args[0])
            self.assertEqual(opened.call_count, 1)
            self.ok('port.remove', id=first)
            self.assertEqual([row['port'] for row in self.ok('state')['many']['ports']['rows']], [two['port']])
            self.ok('remove', ids=[second])                     # Its port refuses from now on and is still in the list.
            row, = self.ok('state')['many']['ports']['rows']
            self.assertEqual((row['state'], row['name'], row['port']), ('gone', None, two['port']))
            self.assertTrue(self.service.waiting())
            with mock.patch.object(service_ports, 'MOST', 1):
                self.service.store.save_group('own', [proxy(5)])
                self.assertEqual(self.act('port.add', id=self.ident('Own 5'))['code'], 'too_many_ports')


    def test_a_number_never_moves_to_the_account_of_another_server(self):
        ports = self.service.many.ports
        self.service.store.save_group('own', [proxy(1), proxy(2), proxy(3)])
        one, two = self.ident('Own 1'), self.ident('Own 2')
        with mock.patch.object(ports, '_serve'), mock.patch.object(ports, 'begin'):
            first = self.ok('port.add', id=one)['port']
            self.ok('port.remove', id=one)
            self.assertNotEqual(self.ok('port.add', id=two)['port'], first)     # Firefox may still have the first one.
            self.assertEqual(self.ok('port.add', id=one)['port'], first)        # The same server gets it back.
            with mock.patch.object(service_ports, 'NUMBERS', range(first, first + 2)):
                self.ok('port.remove', id=one)
                self.assertEqual(self.ok('port.add', id=self.ident('Own 3'))['port'], first)    # There is no other left.

    def test_a_lent_port_ends_with_its_borrower_even_when_that_one_was_killed(self):
        ports = self.service.many.ports
        self.service.store.save_group('own', [proxy(1), proxy(2)])
        one, two = self.ident('Own 1'), self.ident('Own 2')
        with mock.patch.object(ports, '_serve'), mock.patch.object(ports, 'begin'):
            self.ok('port.add', id=two)
            ports.lend(one)
            self.assertEqual([row['id'] for row in ports.saved()], [two, one])
            ports.give_back()
            self.assertEqual([row['id'] for row in ports.saved()], [two])
            ports.lend(two)                                     # The person had this one before.
            ports.give_back()
            self.assertEqual([row['id'] for row in ports.saved()], [two])
            ports.lend(one)
            self.ok('port.add', id=one)                         # And asks for this one while it is lent.
            ports.give_back()
            self.assertEqual([row['id'] for row in ports.saved()], [two, one])
            self.ok('port.remove', id=one)
            ports.lend(one)                                     # Now the application is killed.
            self.service.application = object()
            with mock.patch.object(self.service.many.watch, 'begin'):
                self.service.many.opened()
            self.assertEqual([row['id'] for row in ports.saved()], [two])
            self.service.application = None
            ports.lend(one)
            ports.follow({one: 'f' * 16})                       # The line of this server was corrected meanwhile.
            ports.give_back()
            self.assertEqual([row['id'] for row in ports.saved()], [two])

    def test_a_new_server_behind_the_same_port_keeps_the_profile(self):
        ports = self.service.many.ports
        self.service.store.save_group('own', [proxy(1), proxy(2), proxy(3)])
        one, two, three = (self.ident(f'Own {number}') for number in (1, 2, 3))
        with (mock.patch.object(ports, '_serve'), mock.patch.object(ports, 'begin'),
              mock.patch.object(service_ports, '_browser', return_value='/browser'),
              mock.patch.object(service_ports.subprocess, 'Popen') as opened):
            port, other = self.ok('port.add', id=one)['port'], self.ok('port.add', id=two)['port']
            ports._states = {port: 'on', other: 'on'}
            self.ok('port.browser', id=one)
            self.ok('port.move', port=port, id=three)
            self.ok('port.browser', id=three)
            self.assertEqual([row['id'] for row in self.ok('state')['many']['ports']['rows']], [three, two])
            folders = [next(item for item in call.args[0] if item.startswith('--user-data-dir=')) for call in opened.call_args_list]
            self.assertEqual(folders[0], folders[1])
            for wrong in (dict(port=port, id=two), dict(port=1, id=one)):       # Two accounts never share an address.
                self.assertEqual(self.act('port.move', **wrong)['code'], 'invalid_selection')
            self.assertEqual(self.act('port.move', port=port, id='gone')['code'], 'unknown_node')

            # One proxy of "My proxies" is used alone now. What belongs to an account stays.
            self.service.store.save_group('own', [proxy(9)])
            self.assertNotIn('gone', [row['state'] for row in self.ok('state')['many']['ports']['rows']])

    def test_a_corrected_line_keeps_the_port(self):
        ports = self.service.many.ports
        wrong, right = proxy(1, username='me', password='wrogn'), proxy(1, username='me', password='wrong')
        service_proxies.save(self.service, [wrong])
        with mock.patch.object(ports, '_serve'), mock.patch.object(ports, 'begin'):
            port = self.ok('port.add', id=wrong.key[:16])['port']
            self.service.remember([dict(id=wrong.key[:16], delay=None, code='auth')])
            service_proxies.save(self.service, [right])
            row, = self.ok('state')['many']['ports']['rows']
        self.assertEqual((row['id'], row['port']), (right.key[:16], port))
        self.assertNotEqual(row['state'], 'gone')

    def test_without_internet_no_server_is_called_dead(self):
        ports, one = self.service.many.ports, proxy(1)
        self.service.store.save_group('own', [one])

        def delay(name, url, seconds, expected):
            raise UnblockError('timeout')
        core = SimpleNamespace(controller=SimpleNamespace(delay=delay))
        for net, seen in ((False, None), (True, False)):
            with mock.patch.object(service_ports, '_online', return_value=net):
                ports._measure(core, [(19101, one)])
            entry, = (entry for entry, _ in self.service.entries())
            self.assertEqual((entry.check and entry.check['ok'], ports._silent), (seen, {19101}))


class Exit(socketserver.ThreadingTCPServer):
    """An HTTP proxy that is also every site behind it, and remembers who has come."""
    daemon_threads = True

    def __init__(self):
        self.logins = []
        super().__init__(('127.0.0.1', 0), self.Reply)

    class Reply(socketserver.StreamRequestHandler):
        def head(self):
            lines = []
            while (line := self.rfile.readline()) not in (b'\r\n', b''):
                lines.append(line)
            return lines

        def handle(self):
            self.connection.settimeout(3)
            with contextlib.suppress(OSError):
                for line in self.head():
                    if line.lower().startswith(b'proxy-authorization: basic '):
                        self.server.logins.append(base64.b64decode(line.split()[2]).decode())
                self.wfile.write(b'HTTP/1.1 200 Connected\r\n\r\n')
                if self.head():
                    self.wfile.write(b'HTTP/1.1 200 X\r\nContent-Length: 2\r\nConnection: close\r\n\r\nok')


@unittest.skipUnless(LIVE, 'PROXY_WORKBENCH_TEST_CORE_DATA')
class LivePortTests(base.Case):
    """The pinned core between two HTTP proxies on this computer that say their names."""

    def setUp(self):
        super().setUp()
        shutil.copytree(Path(LIVE) / 'vpn-core', self.data / 'vpn-core')
        self.exits = {}
        for name in ('A', 'B'):
            server = Exit()
            threading.Thread(target=server.serve_forever, args=(.02,), daemon=True).start()
            self.addCleanup(server.server_close)
            self.addCleanup(server.shutdown)
            self.exits[name] = server
        self.service.extra['test_url'] = 'http://check.test/'
        self.enterContext(mock.patch.object(service_ports, '_online', return_value=True))
        self.service.store.save_group('own', [
            Node.build(dict(type='http', server='127.0.0.1', port=server.server_address[1], username=name, password='pw'),
                       name, 'personal') for name, server in self.exits.items()])

    def add(self, name):
        """On a busy computer the core can miss the deadline of its start."""
        return until(lambda: (reply := self.act('port.add', id=self.ident(name)))['ok'] and reply, 60)['port']

    @staticmethod
    def get(port):
        with socket.create_connection(('127.0.0.1', port), timeout=20) as sock:
            sock.sendall(b'GET http://shop.example/ HTTP/1.1\r\nHost: shop.example\r\nConnection: close\r\n\r\n')
            data = b''
            while chunk := sock.recv(4096):
                data += chunk
        return data

    def test_each_port_keeps_its_own_way_and_refuses_after_it(self):
        ports = {name: self.add(name) for name in self.exits}
        self.assertEqual([row['state'] for row in self.ok('state')['many']['ports']['rows']], ['on', 'on'])
        for name, port in ports.items():
            before = {key: len(server.logins) for key, server in self.exits.items()}
            self.assertIn(b' 200 ', self.get(port).splitlines()[0])
            after = {key: len(server.logins) - before[key] for key, server in self.exits.items()}
            self.assertGreaterEqual(after[name], 1)
            self.assertIn(f'{name}:pw', self.exits[name].logins)
            self.assertNotIn(f'{name}:pw', self.exits['B' if name == 'A' else 'A'].logins)
        gone = self.exits['A']
        gone.shutdown()
        gone.server_close()
        before = len(self.exits['B'].logins)
        self.assertNotIn(b' 200 ', (self.get(ports['A']).splitlines() or [b''])[0])
        self.ok('remove', ids=[self.ident('A')])
        self.service.many.ports._look()
        self.assertNotIn(b' 200 ', (self.get(ports['A']).splitlines() or [b''])[0])
        self.assertEqual(len([login for login in self.exits['B'].logins[before:] if login == 'B:pw']),
                         len(self.exits['B'].logins[before:]))
        self.assertIn(b' 200 ', self.get(ports['B']).splitlines()[0])

        # The core dies, and the same ports come back. Then the application ends, and they close.
        keeper = self.service.many.ports
        keeper.look, dead = .2, keeper._core
        os.kill(dead._child.pid, 9)
        until(lambda: keeper._core not in (None, dead) and self.ok('state')['many']['ports']['rows'][-1]['state'] == 'on', 90)
        self.assertIn(b' 200 ', self.get(ports['B']).splitlines()[0])
        self.service.close()
        with self.assertRaises(OSError):
            socket.create_connection(('127.0.0.1', ports['B']), timeout=1)

    def test_another_server_behind_the_same_port(self):
        port, before = self.add('A'), len(self.exits['B'].logins)
        self.assertIn(b' 200 ', self.get(port).splitlines()[0])
        self.assertEqual(len(self.exits['B'].logins), before)
        until(lambda: self.act('port.move', port=port, id=self.ident('B'))['ok'], 60)
        until(lambda: self.service.many.ports._loaded and self.ok('state')['many']['ports']['rows'][0]['state'] == 'on', 60)
        self.exits['A'].logins.clear()
        self.assertIn(b' 200 ', self.get(port).splitlines()[0])
        self.assertEqual((self.exits['A'].logins, set(self.exits['B'].logins)), ([], {'B:pw'}))

    def test_a_taken_port_waits_and_is_never_replaced(self):
        port = self.add('A')
        self.service.close()
        with socket.create_server(('127.0.0.1', port)):
            self.service = self.make()
            self.addCleanup(self.service.close)
            self.service.application, self.service.many.ports.retry = SimpleNamespace(), 0
            self.ok('state')
            row = until(lambda: (row := self.ok('state')['many']['ports']['rows'][0])['state'] == 'busy' and row, 60)
            self.assertEqual(row['port'], port)
        until(lambda: (self.service.many.ports._look(), self.ok('state'))[1]['many']['ports']['rows'][0]['state'] == 'on', 60)


if __name__ == '__main__':
    unittest.main()
