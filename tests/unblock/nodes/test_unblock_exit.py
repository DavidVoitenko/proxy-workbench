"""With "hide my address" on, no server gets a byte before sites have seen its exit."""
from contextlib import suppress
import os
from pathlib import Path
import shutil
import socket
import tempfile
import threading
import time
from types import SimpleNamespace
import unittest
from unittest import mock

import httpx

from proxy_workbench.network import system_proxy
from proxy_workbench.unblock.connection import elevated_host, runtime
from proxy_workbench.unblock.nodes import profile
from proxy_workbench.unblock.service import (
    service, auto as service_auto, connection as service_connection, exit as service_exit, sites as service_sites,
)
from proxy_workbench.unblock.nodes.links import parse_link
from proxy_workbench.unblock.nodes.model import Node, UnblockError
from tests.unblock.service import test_unblock_limited as limited, test_unblock_service as base
from tests.unblock.service.test_unblock_auto import stranger
from tests.unblock.service.test_unblock_service import link, until


CORE = os.environ.get('PROXY_WORKBENCH_TEST_CORE_DATA')


def address(text, country=None):
    found = service_auto.Address(text)
    found.country = country
    return found


class JudgeTests(unittest.TestCase):
    def test_not_to_know_is_no_proof(self):
        own, public = parse_link(link('Own', host='203.0.113.9')), stranger('Public', 443)
        mine, other, six = address('198.51.100.1', 'DE'), address('203.0.113.9', 'NL'), address('2001:db8::1', 'DE')
        for node, seen, known, only, wanted in (
                (own, other, mine, False, None), (own, mine, mine, False, 'address_visible'),
                (public, mine, mine, True, 'address_visible'), (own, None, mine, False, 'address_unknown'),
                (own, other, None, False, 'address_unknown'),       # Nobody knows what must not be shown.
                (own, six, mine, False, 'address_unknown'),         # Both can belong to one line.
                (own, other, None, True, None), (own, address('203.0.113.9'), None, True, 'address_unknown'),
                (own, None, None, True, 'address_unknown'),
                (public, address(public.server), None, False, None)):       # Sites see the stranger's server itself.
            with self.subTest(node.name, seen=seen, own=known, only=only):
                self.assertEqual(service_exit.judge(node, seen, known, country_only=only), wanted)

    def test_a_server_that_lets_nothing_through_needs_no_proof(self):
        self.assertTrue(service_exit.closed(service_connection.CLOSED))
        for node in (parse_link(link('A')), Node.build(dict(type='trojan', server='192.0.2.1', port=443, password='a key')),
                     Node.build(dict(type='trojan', server='127.0.0.1', port=9050, password='-'))):
            self.assertFalse(service_exit.closed(node), node)


class GuestTests(unittest.TestCase):
    """A candidate in the document of a running session. Only the login of the question leads to it."""

    def setUp(self):
        self.live, self.guest, self.entry = (parse_link(link(name, port)) for name, port in (('Live', 1), ('Guest', 2), ('Entry', 3)))
        self.login = 'guest-0123456789'

    def build(self, *rows, nodes=None, password=None, **options):
        return profile.build(nodes or [self.live, self.guest, self.entry], profile.Options(guests=rows, **options),
                             mixed_port=7001, password=password)

    def test_no_group_and_no_other_rule_knows_it(self):
        row = f'{self.login}>!{self.guest.key}'
        for options in ({}, dict(strategy='fallback'), dict(mode='blocked', domains=('example.org',)), dict(tun=True, platform='linux')):
            with self.subTest(**options):
                made = self.build(row, nodes=[self.live, self.guest], **options)
                plain = profile.build([self.live], profile.Options(**options), mixed_port=7001)
                self.assertEqual(made['proxy-groups'], plain['proxy-groups'])
                self.assertEqual(made['rules'], [f'IN-USER,{self.login},Guest-0-0', *plain['rules']])
                self.assertEqual([proxy['name'] for proxy in made['proxies']], [*(proxy['name'] for proxy in plain['proxies']), 'Guest-0-0'])
                self.assertNotIn('authentication', made)

    def test_two_in_a_row_and_one_that_is_in_use(self):
        made = self.build(f'{self.login}>{self.live.key}>!{self.guest.key}', nodes=[self.live, self.guest])
        self.assertEqual([proxy.get('dialer-proxy') for proxy in made['proxies']], [None, None, 'Guest-0-0'])
        self.assertIn('Live', made['proxy-groups'][0]['proxies'])
        self.assertEqual(made['rules'][0], f'IN-USER,{self.login},Guest-0-1')

    def test_a_port_with_a_password_takes_the_login(self):
        made = self.build(f'{self.login}>!{self.guest.key}', nodes=[self.live, self.guest], password='secret')
        self.assertEqual(made['authentication'], ['workbench:secret', f'{self.login}:{self.login}'])

    def test_datagrams_are_known_by_the_port_they_come_from(self):
        # The core gives a datagram no login: without the port it would go the way of every program.
        login = self.login + '-u50123'
        for options in ({}, dict(tun=True, platform='linux')):
            with self.subTest(**options):
                made = self.build(f'{login}>!{self.guest.key}', nodes=[self.live, self.guest], **options)
                same = 'AND,((NETWORK,UDP),(SRC-IP-CIDR,127.0.0.1/32),(SRC-PORT,50123))'
                self.assertEqual(made['rules'][:3], [f'IN-USER,{login},Guest-0-0', f'{same},Guest-0-0', f'{same},REJECT'])
                self.assertFalse([rule for rule in made['rules'][3:] if '50123' in rule])

    def test_a_guest_without_a_server_is_the_question_for_the_own_address(self):
        made = self.build(self.login, nodes=[self.live])
        self.assertEqual(made['rules'][0], f'IN-USER,{self.login},DIRECT')
        self.assertEqual([proxy['name'] for proxy in made['proxies']], ['Live'], 'nobody else gets out directly')

    def test_a_route_that_is_still_being_proved_lets_only_the_question_in(self):
        for password, accounts in ((None, None), ('secret', ['workbench:secret', 'proof-0123456789:proof-0123456789'])):
            made = self.build(nodes=[self.live], proving='proof-0123456789', password=password)
            self.assertEqual(made['rules'][:2], ['IN-USER,proof-0123456789,Open', 'MATCH,REJECT'])
            self.assertEqual(made.get('authentication'), accounts)
        for wrong in ('short', 'proof,MATCH,DIRECT'):
            with self.subTest(wrong), self.assertRaises(UnblockError):
                self.build(nodes=[self.live], proving=wrong)

    def test_what_is_no_login_or_no_node_is_refused(self):
        for row in (f'x,MATCH>!{self.guest.key}', f'{self.login}>', f'{self.login}>!nobody', f'short>!{self.guest.key}'):
            with self.subTest(row), self.assertRaises(UnblockError):
                self.build(row)

    def test_the_process_of_the_administrator_builds_the_same(self):
        options = profile.Options(tun=True, platform=elevated_host.PLATFORM, guests=(f'{self.login}>!{self.guest.key}',))
        made, _ = elevated_host.configuration(dict(
            nodes=[dict(name=node.name, options=node.options, source=node.source) for node in (self.live, self.guest)],
            options={name: getattr(options, name) for name in options.__dataclass_fields__}, port=7001, listen=7001))
        self.assertEqual(made['rules'][0], f'IN-USER,{self.login},Guest-0-0')
        self.assertNotIn('Guest', str(made['proxy-groups']))


class GateTests(limited.Case):
    """Every way to a server, with candidates whose sites all open. None of them ever comes into a session."""

    def setUp(self):
        super().setUp()
        self.ever = []
        for name in ('start', 'reload'):
            real = getattr(base.Session, name)

            def noted(session, nodes, *args, real=real, **options):
                self.ever += [node.name for node in nodes]
                return real(session, nodes, *args, **options)
            self.enterContext(mock.patch.object(base.Session, name, noted))
        self.exits |= {None: 'my own', 'Leaky': 'my own', 'Mute': None, 'Kept leaky': 'my own'}
        self.lists = [stranger('Leaky', 441), stranger('Mute', 442), stranger('Good', 443)]
        self.opens |= {'Leaky', 'Mute', 'Good', 'Home', 'Kept leaky', 'Kept'}
        base.Session.alive = {'Leaky', 'Mute', 'Good', 'Home', 'Kept leaky', 'Kept', 'One'}

    def never(self, *names):
        for name in (*names, 'Leaky', 'Mute'):
            self.assertNotIn(name, self.ever, 'it was in a session')

    def hidden(self, **options):
        return self.start(allow_public=True, hide_address=True, **options)

    def test_a_press(self):
        for _ in range(2):
            self.assertEqual(self.hidden()['result'], dict(way='public'))
            self.assertEqual(self.view()['current']['name'], 'Good')
            self.stop()
        self.never()

    def test_a_press_that_finds_no_other(self):
        for port, name, code in ((440, 'Mute', 'address_unknown'), (441, 'Leaky', 'address_visible')):
            with self.subTest(name):
                self.lists = [stranger(name, port)]
                self.service.sites.clear()
                self.service.lists.nodes, self.service.lists.at = (), None      # They are read anew.
                self.assertEqual(self.hidden()['code'], 'nothing_worked')
                self.assertEqual(self.steps()['public'], ('failed', code))
        self.assertEqual(self.ever, [])

    def test_an_automatic_change(self):
        self.lists = [stranger('First', 444), *self.lists]
        self.opens.clear()
        self.opens.add('First')
        base.Session.alive |= {'First'}
        self.assertEqual(self.hidden(kill_switch=True)['result'], dict(way='public'))
        self.opens |= {'Leaky', 'Mute', 'Good'}
        self.opens.discard('First')
        base.Session.alive.discard('First')
        until(lambda: (self.view()['current'] or {}).get('name') == 'Good', 20)
        self.assertEqual(self.sessions[0].log.count('stop'), 0)
        self.never()

    def test_an_own_server_at_home(self):
        self.exits['Home'] = 'my own'
        self.ok('add', text=link('Home', host='home.example.net'))
        self.assertEqual(self.hidden()['result'], dict(way='public'))
        self.never('Home')

    def test_the_reserve(self):
        self.active, self.service.finding = True, None
        self.lists = []
        self.reserve('Kept leaky', 'Kept')
        self.assertEqual(self.hidden()['result'], dict(way='reserve'))
        self.assertEqual(self.view()['current']['name'], 'Kept')
        self.never('Kept leaky')

    def test_the_way_back_after_a_restart(self):
        """A power cut: the application comes back and connects as before. What was measured then counts no more."""
        self.assertEqual(self.hidden()['result'], dict(way='public'))
        self.never()
        self.exits['Good'] = 'my own'                           # The computer came home meanwhile, to this very server.
        self.lists.append(stranger('Better', 445))
        self.opens.add('Better')
        base.Session.alive |= {'Better'}
        self.service.close()
        self.ever.clear()
        self.service = self.make()
        self.service.returns, self.service.application = (0,), SimpleNamespace()
        self.service.network = lambda: 'home'           # It waits for a network first, and a test machine may have none.
        self.addCleanup(self.service.close)
        self.service.private.set(resume=dict(action='auto.start'))
        self.service.open()
        until(lambda: (self.view()['current'] or {}).get('name') == 'Better', 20)
        self.never('Good')

    def test_a_connection_that_a_person_starts_with_own_keys(self):
        self.exits['Home'] = 'my own'
        self.ok('save_options', hide_address=True)
        self.ok('add', text='\n'.join((link('Home', 451, host='home.example.net'), link('One', 452))))
        self.ok('start', system_proxy=False)
        self.assertEqual(self.phase('connected')['current']['name'], 'One')
        self.ok('select', id=self.ident('Home'))                # By hand, and still not without the proof.
        until(lambda: 'node_unavailable' in self.codes())
        self.assertEqual(self.view()['current']['name'], 'One')
        self.never('Home')
        self.ok('stop')
        self.phase('stopped')
        self.ok('remove', ids=[self.ident('One')])
        self.ok('start', system_proxy=False)
        self.assertEqual(until(lambda: self.view()['code']), 'address_visible')
        self.never('Home')

    def test_without_the_wish_nobody_is_asked(self):
        self.lists = [stranger('Leaky', 441)]
        self.assertEqual(self.start(allow_public=True)['result'], dict(way='public'))
        self.assertEqual((self.proved, self.view()['current']['name']), ([], 'Leaky'))
        self.ok('save_options', hide_address=True)              # The wish comes while it carries the traffic.
        until(lambda: self.sessions[-1].now is None, 20)

    def test_two_servers_in_a_row_are_measured_as_one(self):
        self.ok('add', text='\n'.join((link('Entry', 451), link('Home', 452, host='home.example.net'))))
        base.Session.alive |= {'Entry', 'Home'}
        chain = [self.ident('Entry'), self.ident('Home')]
        self.ok('save_options', hide_address=True)
        for seen, wanted in (('my own', 'address_visible'), ('elsewhere', None)):
            self.exits['Home'] = seen
            self.service.exits.forget()
            self.ever.clear()
            self.ok('start', chain=chain, system_proxy=False)
            if wanted:
                self.assertEqual(until(lambda: self.view()['code']), wanted)
                self.assertEqual(self.ever, [])
            else:
                self.phase('connected')

    def test_a_long_list_is_asked_in_portions_and_goes_on_when_they_have_died(self):
        names = [f'N{number}' for number in range(60)]
        self.ok('save_options', hide_address=True)
        self.ok('add', text='\n'.join(link(name, 1000 + index) for index, name in enumerate(names)))
        base.Session.alive = set(names)
        self.exits |= dict.fromkeys(names[::2], 'my own')
        self.ok('start', system_proxy=False)
        self.phase('connected')
        first = {*self.ever}
        self.assertFalse(first & {*names[::2]})
        self.assertGreaterEqual(len(first), service_exit.ENOUGH)
        self.assertLess(len(self.proved), 60)
        base.Session.alive = set(names) - first
        self.sessions[-1].settle()
        until(lambda: self.view()['phase'] == 'connected', 20)
        self.assertFalse({*self.ever} & {*names[::2]})

    def test_at_home_again(self):
        """A laptop comes from a cafe into the network of the very server that it has used there."""
        self.exits |= {'Home': '203.0.113.7', None: '198.51.100.1'}
        self.lists, place = [], ['cafe']
        self.service.network = lambda: place[0]
        self.ok('add', text=link('Home', host='home.example.net'))
        self.assertEqual(self.hidden()['result'], dict(way='own'))
        self.assertEqual(self.view()['current']['name'], 'Home')
        self.exits[None], place[0] = '203.0.113.7', 'home'
        until(lambda: self.sessions[-1].now is None, 20)        # At once, and it stays so.
        until(lambda: not self.service.auto.running and 'address_visible' in [code for _, code in self.steps().values()], 20)
        self.assertIsNone(self.sessions[-1].now)

    def test_a_pair_that_proves_itself_is_not_asked_from_here(self):
        """The second server of such a pair must never hear from this computer, see `service_shield`."""
        for settings in (dict(hide_address=True, only='double'), dict(hide_address=True, pairs=['a:b']),
                         dict(hide_address=True, without_server=True), dict(hide_address=False)):
            self.assertFalse(self.service.exits.needed(settings), settings)
        self.assertTrue(self.service.exits.needed(dict(hide_address=True, only='public')))


class Exit(threading.Thread):
    """A server of the internet on this computer: an HTTP proxy that notes every host that somebody asks through it."""

    def __init__(self, name, shows):
        super().__init__(daemon=True)
        self.label, self.shows, self.asked, self.alive = name, shows, [], True
        self.listener = socket.create_server(('127.0.0.1', 0))
        self.port = self.listener.getsockname()[1]
        self.start()

    @property
    def link(self):
        return f'http://127.0.0.1:{self.port}#{self.label}'

    def run(self):
        while True:
            try:
                sock, _ = self.listener.accept()
            except OSError:
                return
            threading.Thread(target=self.serve, args=(sock,), daemon=True).start()

    def serve(self, sock):
        with sock, suppress(OSError):
            sock.settimeout(5)
            head = sock.recv(4096)
            if not self.alive:
                return
            host = ''
            if head.startswith(b'CONNECT'):
                host = head.split()[1].decode().rpartition(':')[0]
                sock.sendall(b'HTTP/1.1 200 OK\r\n\r\n')
                head = sock.recv(4096)
            else:
                host = head.split()[1].decode().split('/')[2].partition(':')[0]
            self.asked.append(host)
            if host == 'check.test':
                sock.sendall(b'HTTP/1.1 204 No Content\r\nContent-Length: 0\r\nConnection: close\r\n\r\n')
            else:
                body = self.shows.encode() if host == 'trace.test' else self.label.encode()
                sock.sendall(b'HTTP/1.1 200 OK\r\nConnection: close\r\nContent-Length: %d\r\n\r\n%s' % (len(body), body))


@unittest.skipUnless(CORE, 'no data folder with a verified core')
class LiveTests(unittest.TestCase):
    """The real core, with programs that never stop to send. A candidate hears the one question and nothing else."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.data = Path(folder.name).resolve()
        shutil.copytree(Path(CORE) / 'vpn-core', self.data / 'vpn-core')

        async def exit_address(proxy=None):
            if proxy is None:
                return address('198.51.100.1')
            with suppress(httpx.HTTPError):
                async with httpx.AsyncClient(proxy=proxy, trust_env=False, timeout=4) as client:
                    reply = await client.get('http://trace.test/')
                return address(reply.text) if reply.status_code == 200 else None
        self.enterContext(mock.patch.object(service_auto, 'exit_address', exit_address))
        self.service = service.Service(self.data, manager=runtime._Manager(
            None, self.data / 'system-proxy', system_proxy.MacOS, base.Adapter()))
        self.service.extra.update(test_url='http://check.test/generate_204')
        self.addCleanup(self.service.close)
        self.over, self.answers = threading.Event(), []
        self.addCleanup(self.over.set)

    def act(self, action, **fields):
        reply = self.service.act({'action': action, **fields})
        self.assertTrue(reply['ok'], reply)
        return reply

    def view(self):
        return self.act('state')['session']

    def exit(self, name, shows):
        found = Exit(name, shows)
        self.addCleanup(found.listener.close)
        return found

    def program(self):
        """Something on this computer that asks for a page twenty times a second."""
        while not self.over.wait(.05):
            port = (self.service.connection.session and self.service.connection.session.port) or 0
            try:
                with httpx.Client(proxy=f'http://127.0.0.1:{port}', trust_env=False, timeout=3) as client:
                    reply = client.get('http://visited.test/')
                self.answers.append(reply.text if reply.status_code == 200 else reply.status_code)
            except (httpx.HTTPError, ValueError) as exc:
                self.answers.append(type(exc).__name__)

    def connect(self, good):
        self.act('add', text=good.link)
        self.act('start', system_proxy=False, hide_address=True, kill_switch=True)
        until(lambda: self.view()['phase'] == 'connected', 30)
        threading.Thread(target=self.program, daemon=True).start()
        until(lambda: 'Good' in self.answers, 10)

    def only_moments(self):
        """A new document for the core takes some milliseconds, and a request in just that moment is refused."""
        bad = [answer for answer in self.answers if answer != 'Good']
        self.assertLessEqual(len(bad), 2, self.answers)
        self.assertNotIn('Leaky', bad)

    def only_the_question(self, server):
        self.assertTrue(server.asked, 'nobody has asked it')
        self.assertEqual({*server.asked}, {'trace.test'}, 'it got more than the question')

    def test_beside_the_connection(self):
        good, leaky = self.exit('Good', '203.0.113.9'), self.exit('Leaky', '198.51.100.1')
        self.connect(good)
        self.act('add', text=leaky.link)
        until(lambda: leaky.asked, 30)
        time.sleep(3)
        self.assertEqual(self.view()['current']['name'], 'Good')
        self.only_the_question(leaky)
        self.only_moments()

    def test_an_answer_of_another_server_is_not_taken_for_its_own(self):
        """The connection gets a new document in the middle of the question. It knows no guest, so the question goes out
        through the server in use, and what sites see behind that one says nothing about the new one."""
        self.enterContext(mock.patch.object(runtime.Session, 'whole', True))
        good, leaky = self.exit('Good', '203.0.113.9'), self.exit('Leaky', '198.51.100.1')
        self.connect(good)
        session, ask, kept, turns = self.service.connection.session, service_auto.exit_address, [], []
        self.enterContext(mock.patch.object(type(self.service.exits), 'keep', autospec=True, side_effect=(
            lambda exits, way, seen, asked=None, real=type(self.service.exits).keep: (
                kept.append((way[-1].name, str(seen))), real(exits, way, seen, asked))[1])))

        async def disturbed(proxy=None):
            if proxy is not None and '//guest-' in proxy and not turns:
                turns.append(proxy)
                with session._op:
                    session._load(session._core, session._live, session._options, port=session.port)
            return await ask(proxy)
        self.enterContext(mock.patch.object(service_auto, 'exit_address', disturbed))
        self.act('add', text=leaky.link)
        until(lambda: [row for row in kept if row[0] == 'Leaky'], 30)
        time.sleep(2)
        self.assertEqual(len(turns), 1)
        self.assertEqual({row for row in kept if row[0] == 'Leaky'}, {('Leaky', '198.51.100.1')})
        self.only_the_question(leaky)
        self.assertNotIn('Leaky', self.answers)

    def test_as_a_guest_of_a_closed_connection(self):
        """As with a card for the whole computer, where only the running core gets out: the server has died."""
        self.enterContext(mock.patch.object(runtime.Session, 'whole', True))
        good, leaky, fresh = (self.exit(*row) for row in (
            ('Good', '203.0.113.9'), ('Leaky', '198.51.100.1'), ('Fresh', '203.0.113.10')))
        self.connect(good)
        self.act('add', text=leaky.link)                        # Beside a server that works.
        until(lambda: leaky.asked, 30)
        time.sleep(2)
        self.only_the_question(leaky)
        self.only_moments()
        good.alive = False
        until(lambda: self.view()['phase'] == 'blocked', 60)
        self.answers.clear()
        leaky.asked.clear()
        self.service.exits.forget()
        self.act('add', text=fresh.link)                        # Beside a server that has died.
        until(lambda: 'Fresh' in self.answers, 60)
        self.only_the_question(leaky)
        self.assertNotIn('Leaky', self.answers)

    def test_beside_the_sites_only_what_was_accepted_is_remembered(self):
        """The search has enough, and the questions that still run are cut off. That says nothing about those servers."""
        nodes = [parse_link(self.exit(f'N{index}', f'203.0.113.{index + 1}').link) for index in range(4)]
        sites, exits = self.service.sites, self.service.exits
        settings = {**self.service.options(), 'hide_address': True, 'ladder': True, 'needed': ('visited.test',), 'must_open': []}

        async def visits(network, names, timeout, found=None):
            return {name: found and found(name, None) for name in names}
        first = threading.Event()

        def ask(node, port, login, password, real=exits.beside_the_sites(settings)):
            if first.is_set():
                time.sleep(1.5)                     # Until the core of the test has gone.
            first.set()
            return real(node, port, login, password)
        with mock.patch.object(service_sites, 'visits', visits), mock.patch.object(exits, 'beside_the_sites', lambda _: ask), \
                mock.patch.object(service_auto.Auto, 'known_address', lambda _: address('198.51.100.1')):
            good = sites.choose(nodes, settings, self.service.connection.options(settings), lambda: False, want=1)
            self.assertEqual(len(good), 1)
            time.sleep(3)
        self.assertEqual([bool(exits._known((node,))[1]) for node in nodes].count(True), 1)
        self.assertEqual([exits._known((node,))[0] for node in nodes].count(True), 1, 'one that was cut off counts as mute')

    def test_the_first_start(self):
        leaky = self.exit('Leaky', '198.51.100.1')
        self.act('add', text=leaky.link)
        self.act('start', system_proxy=False, hide_address=True)
        self.assertEqual(until(lambda: self.view()['code'], 30), 'address_visible')
        self.only_the_question(leaky)


if __name__ == '__main__':
    unittest.main()
