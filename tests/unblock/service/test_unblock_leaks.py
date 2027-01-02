"""What a leak review has found: ways past a promise that nobody saw. Each class is one finding with its sisters."""
import asyncio
from dataclasses import replace
from pathlib import Path
import os
import socket
import struct
import threading
import time
from types import SimpleNamespace
import unittest
from unittest import mock

from proxy_workbench.unblock.connection import controller, elevated_host, pins, runtime
from proxy_workbench.unblock.ways import desync
from proxy_workbench.unblock.diagnosis import diagnose
from proxy_workbench.unblock.nodes import profile
from proxy_workbench.unblock.service import (
    auto as service_auto, check as service_check, connection as service_connection, guard as service_guard,
    ports as service_ports, promise as service_promise, shield as service_shield, sites as service_sites,
)
from proxy_workbench.unblock.nodes.model import Node, UnblockError
from tests.unblock.service import test_unblock_auto as auto, test_unblock_service as base
from tests.unblock.connection import test_unblock_together as together
from tests.unblock.connection.test_unblock_runtime import Options, SessionCase, node, refusal, request
from tests.unblock.service.test_unblock_service import link, until

CORE = os.environ.get('PROXY_WORKBENCH_TEST_CORE_DATA')
WISHES = 'hide_address', 'kill_switch'


class Bare(together.Watched, base.Case):
    """Sites are open without a server, and then comes a wish that needs one."""

    def setUp(self):
        super().setUp()
        self.watch()

    def bare(self, **changes):
        self.ok('start', mode='blocked', use_desync=True, domains=['blocked.test'], remember=False, system_proxy=True, **changes)
        self.phase('connected')
        until(lambda: (self.view()['way'], self.view()['sites']) == ('without_server', 'connection'))

    def refused(self, code, **changes):
        self.assertEqual(self.act('start', **changes), {'ok': False, 'code': code})


class WithoutServerTests(Bare):
    def test_a_wish_closes_what_is_open_without_a_server(self):
        for wish, code in zip(WISHES, ('address_visible', 'kill_switch_needs_server')):
            with self.subTest(wish):
                self.bare()
                self.ok('save_options', system_proxy=True, **{wish: True})
                until(self.closed)
                self.assertEqual(self.sessions[-1].nodes[0].key, service_connection.CLOSED.key)
                # What the page sends after the saving. It must not open again what has just been closed.
                self.refused(code, mode='blocked', use_desync=True, domains=['blocked.test'], remember=False, **{wish: True})
                self.refused(code, without_server=True, domains=['blocked.test'])
                self.assertTrue(self.closed())
                self.assertEqual(self.opened, [])
                self.ok('stop')
                self.phase('stopped')
                self.opened.clear()
                self.ok('save_options', **{wish: False})

    def test_a_refused_start_changes_nothing_that_runs(self):
        self.connect('One', hide_address=True, system_proxy=True)
        sessions = len(self.sessions)
        self.refused('address_visible', without_server=True, domains=['blocked.test'])
        self.assertEqual((self.view()['phase'], self.view()['way'], len(self.sessions)), ('connected', 'key', sessions))

    def test_a_wish_in_the_seconds_after_the_settings_went_back(self):
        self.connect('One', system_proxy=True)
        until(lambda: self.adapter.fields)
        self.sessions[0].phase = 'no_node'                  # The server has died, and nothing is promised: sites open directly.
        until(lambda: not self.adapter.fields)
        self.ok('save_options', hide_address=True)
        until(lambda: self.adapter.fields, 2)               # The pause between two attempts is no reason to stay open.

    def test_a_card_and_a_level_need_a_server_too(self):
        for wish, code in ((dict(device=True, kill_switch=False), 'device_needs_server'), (dict(shield='two'), 'shield_on')):
            with self.subTest(code):
                self.refused(code, without_server=True, domains=['blocked.test'], **wish)

    def test_a_server_of_the_person_takes_over_from_the_closed_internet(self):
        self.bare()
        self.ok('save_options', hide_address=True)
        until(self.closed)
        self.ok('add', text=link('One'))
        until(lambda: self.view()['way'] == 'key' and self.view()['sites'] == 'connection')
        self.assertEqual((self.opened, self.sessions[-1].options.mode), ([], 'all'))

    def test_a_stronger_level_closes_it_as_well(self):
        self.bare()
        self.ok('save_options', shield='two')
        until(self.closed)
        self.assertEqual(self.opened, [])


class QuickChangeTests(SessionCase):
    """A spare server takes over in a moment. Until then and after it nothing gets past what was promised."""

    REFUSED = ('[TCP] dial Open (match Match/) 127.0.0.1:5000 --> visited.example:443 error: '
               'a.test:443 connect error: dial tcp 192.0.2.1:443: connect: connection refused')

    def change(self, options, good, table):
        """Break the server in use, and return what the core was told from that moment on."""
        self.health(a=1, b=30, c=60)
        session = self.session(kill_switch=False, timing=runtime.Timing(
            tick=.02, probe=3600, retry=.02, timeout=2, rescan=(.05,), restart=(.15,), hesitate=1.0))
        session.rule = SimpleNamespace(back=lambda: False, past=lambda: options.mode != 'all',
                                       server=lambda row, route=(), pairs=False: row.name in good)
        session.start([node('a'), node('b'), node('c')], options)
        self.wait(lambda: self.current(session) == 'a' and session._heard
                  and all(row['code'] != 'not_checked' for row in session.state()['nodes']))
        before = len(self.calls())
        self.health(logs=self.REFUSED, **table)
        return session, lambda: [line for line in self.calls()[before:] if not line.startswith('DELETE connections')]

    def test_the_programs_and_the_rules_stay_as_they_are(self):
        """Only the way out changes. With "only these programs" the same ones go through the new server, and no other."""
        for options in (Options(mode='all'), Options(mode='blocked', apps=('browser',)), Options(mode='except', direct_apps=('game',))):
            with self.subTest(options.mode):
                session, told = self.change(options, {'a', 'b', 'c'}, dict(a='error', b=30, c=60))
                self.wait(lambda: self.current(session) == 'b')
                self.assertEqual(request(session.port), 'b')
                self.assertFalse([line for line in told() if 'configs' in line], 'the document of the core is the same')
                self.assertLessEqual({line for line in told() if line.startswith('PUT')}, {'PUT proxies/Open b', 'PUT proxies/Open Auto'})
                session.stop()

    def test_nothing_opens_between_two_servers_or_without_one(self):
        for good, table in (({'a', 'b', 'c'}, dict(a='error', b='error', c='error')),      # Everybody has gone.
                            ({'a'}, dict(a='error', b=30, c=60)),                          # The others show the address.
                            ({'a'}, dict(a='slow', b=30, c=60, traffic='asked'))):
            with self.subTest(good=good, table=table):
                session, told = self.change(Options(mode='all'), good, table)
                # The usual requests of an hour, in a second.
                session.timing, session._next = replace(session.timing, probe=.05, timeout=.2), 0.0
                self.wait(lambda: session.state()['state'] == 'no_node', 20)
                self.assertEqual(request(session.port), '')
                self.assertTrue(session.serving(), 'the settings of the system stay on this port')
                self.assertFalse([line for line in told() if line.endswith(('Open DIRECT', 'Open b', 'Open c')) and good == {'a'}
                                  or line.endswith('Open DIRECT')])
                session.stop()


class NightTests(together.Watched, auto.Case):
    """A closed internet and a fault of this computer, while nobody looks."""

    def setUp(self):
        super().setUp()
        self.watch()

    def closed_first(self, **wish):
        self.assertEqual(self.start(allow_public=True, system_proxy=True, **(wish or dict(hide_address=True)))['state'], 'failed')
        until(self.closed)

    def retry(self, step='_test', fault=None):
        async def broken(*_, **__):
            raise fault
        began = len(self.codes())
        with mock.patch.object(service_auto.Auto, step, broken):
            until(lambda: self.service.auto._last is None)
            self.service.auto._again = time.monotonic()
            until(lambda: len(self.codes()) > began + 1 and not self.service.auto.running, 20)
            self.service.loop.run(asyncio.sleep(0))

    def test_no_fault_opens_it_in_a_try_that_nobody_has_asked_for(self):
        for fault in (UnblockError('core_crashed'), UnblockError('core_missing'), UnblockError('port_unavailable'), RuntimeError('x')):
            with self.subTest(repr(fault)):
                self.closed_first()
                self.retry(fault=fault)
                self.assertTrue(self.closed(), self.codes())
                self.assertEqual(self.opened, [])
                self.assertTrue(self.service.auto._again, 'and it goes on')
                self.ok('stop')
                self.phase('stopped')
                self.opened.clear()

    def test_the_answer_to_a_press_may_be_a_fault_and_opens_nothing(self):
        async def broken(*_, **__):
            raise UnblockError('core_crashed')
        with mock.patch.object(service_auto.Auto, '_test', broken):
            row = self.start(allow_public=True, hide_address=True, system_proxy=True)
        self.assertEqual(row['code'], 'core_crashed')
        until(self.closed)
        self.ok('stop')                                     # Only this opens it.
        self.phase('stopped')
        self.free()

    def test_a_level_stays_closed_too(self):
        self.closed_first(shield='two')
        self.retry('_step_double', UnblockError('core_crashed'))
        self.assertTrue(self.closed())
        self.assertEqual(self.opened, [])

    def test_a_window_for_the_password_that_nobody_answers(self):
        self.closed_first(hide_address=True, device=True)
        self.opens.add('Public')
        self.service.sites.clear()
        real, asked = base.Session.reload, []

        def reload(session, nodes, options, finish=False):
            if options.tun:
                asked.append(1)
                raise UnblockError('device_refused')
            return real(session, nodes, options, finish)
        with mock.patch.object(base.Session, 'reload', reload):
            until(lambda: self.service.auto._last is None)
            self.service.auto._again = time.monotonic()
            until(lambda: 'device_refused' in self.codes() and not self.service.auto.running, 20)
            time.sleep(.1)
        self.assertTrue(self.closed())
        self.assertEqual((self.opened, len(asked)), ([], 1), 'the next window is the answer to a press')

    def test_a_restart_is_no_press(self):
        """The application comes back by itself, and the component is gone."""
        self.service.application, self.service.returns = SimpleNamespace(language=lambda: 'en'), (0,)
        self.service.network = lambda: 'home'
        self.ok('save_options', hide_address=True, allow_public=True, system_proxy=True)
        self.service.private.set(resume=dict(action='auto.start'))

        async def broken(*_, **__):
            raise UnblockError('core_crashed')
        with mock.patch.object(service_auto.Auto, '_test', broken):
            self.service.loop.submit(self.service._come_back())
            until(lambda: 'core_crashed' in self.codes() and self.service.returning is None, 20)
        self.assertTrue(self.closed())


class ByHandTests(together.Watched, base.Case):
    """The same without the search: a server of the person, and the look once a minute."""

    def test_the_look_of_the_minute_meets_a_fault(self):
        self.watch()
        base.Session.alive = set()
        self.ok('add', text=link('Mine'))
        self.ok('start', hide_address=True, system_proxy=True)
        until(lambda: self.view()['code'] and not self.service.connection.starting)
        until(self.closed)

        def boom(*_, **__):
            raise UnblockError('core_crashed')
        for holding in (False, True):
            with self.subTest(holding=holding), mock.patch.object(base.Session, 'reload', boom):
                self.service.connection.holding = holding
                self.service.connection._asked = dict(self.service.connection.settings) if holding else {}
                began = self.codes().count('core_crashed')
                self.assertTrue(self.service.connection.renew())
                until(lambda: self.codes().count('core_crashed') > began or self.view()['code'] == 'core_crashed')
                until(lambda: not self.service.connection.starting)
                self.assertTrue(self.closed())
                self.assertEqual(self.opened, [])

    def test_stay_offline_outlives_a_list_without_servers_and_the_end_of_the_card(self):
        self.watch()
        self.connect('One', kill_switch=True, system_proxy=True)
        self.service.store.remove(self.ident('One'))        # What a subscription does that comes back empty.
        self.service.connection.renew()
        until(self.closed)
        self.ok('add', text=link('Two'))
        until(lambda: self.view()['sites'] == 'connection')
        self.sessions[-1].phase = 'off'                     # The process of the card has ended.
        until(lambda: len(self.sessions) > 1 and self.closed())


class WishTests(together.Watched, auto.Case):
    """A wish during a connection counts at once, and no old choice comes back over it."""

    def setUp(self):
        super().setUp()
        self.service.tick = .01
        self.lists = [auto.stranger('🇳🇱 One', 444), auto.stranger('🇳🇱 Two', 445), auto.stranger('🇫🇮 Far', 446)]
        self.opens |= {'🇳🇱 One', '🇳🇱 Two'}
        self.watch()

    def begin(self):
        self.assertEqual(self.start(allow_public=True, country='NL', system_proxy=True)['result'], dict(way='public'))

    def dies(self):
        self.opens.clear()
        self.service.sites.clear()
        base.Session.alive = set()
        self.sessions[-1].settle()
        self.service.auto._dead = time.monotonic() - service_auto.PATIENCE
        until(lambda: self.service.auto.running or self.view()['phase'] != 'connected', 20)
        until(lambda: not self.service.auto.running and self.view()['phase'] != 'connected', 60)
        self.service.loop.run(asyncio.sleep(0))
        until(lambda: not self.service.auto.running, 60)

    def test_stay_offline_reaches_the_running_session_although_nothing_better_is_found(self):
        for wish in WISHES:
            with self.subTest(wish):
                self.opens |= {'🇳🇱 One', '🇳🇱 Two'}
                base.Session.alive = {'🇳🇱 One', '🇳🇱 Two'}
                self.begin()
                self.opens.clear()                          # No test of the sites passes now, and the server lives.
                self.service.sites.clear()
                self.ok('save_options', **{wish: True})
                until(lambda: self.sessions[-1].closes)
                self.ok('start', country='NL', allow_public=True, system_proxy=True, **{wish: True})
                until(lambda: not self.service.auto._gate.locked() and not self.service.auto.running, 40)
                self.assertTrue(self.sessions[-1].closes)
                self.dies()
                self.assertTrue(self.closed())
                self.assertEqual(self.opened, [])
                self.ok('stop')
                self.phase('stopped')
                self.ok('save_options', **{wish: False})
                self.opened.clear()

    def test_it_can_be_taken_back(self):
        self.begin()
        for wish in WISHES:
            self.ok('save_options', **{wish: True})
            until(lambda: self.sessions[-1].closes)
            self.ok('save_options', **{wish: False})
            until(lambda: not (self.sessions[-1].closes))

    def test_a_wish_during_a_search_stays_when_the_old_connection_goes_on(self):
        for wish in WISHES:
            for cancel in (False, True):
                with self.subTest(wish, cancel=cancel):
                    self.opens |= {'🇳🇱 One', '🇳🇱 Two'}
                    base.Session.alive = {'🇳🇱 One', '🇳🇱 Two'}
                    self.begin()
                    self.slow, self.service.lists.at = .1, 0
                    job = self.ok('auto.start', system_proxy=True, allow_public=True, country='FI')['job']
                    until(lambda: self.ok('state')['auto']['keeps'])
                    self.ok('save_options', **{wish: True})
                    if cancel:
                        self.ok('cancel', job=job)
                    until(lambda: not self.service.auto._gate.locked(), 30)
                    self.slow = 0
                    self.assertEqual((self.view()['phase'], self.view()['way']), ('connected', 'public'))
                    self.assertTrue(self.service.options()[wish])
                    self.assertTrue(self.sessions[-1].closes)
                    self.dies()
                    self.assertTrue(self.closed())
                    self.assertEqual(self.opened, [])
                    self.ok('stop')
                    self.phase('stopped')
                    self.ok('save_options', country='', **{wish: False})
                    self.opened.clear()


class NamesTests(unittest.TestCase):
    """A listed name can lead to a device at home. The writing does not show it."""

    def setUp(self):
        self.enterContext(mock.patch.dict(pins._known, clear=True))
        self.where, self.asked = {'printer.example': ('192.168.1.7',), 'mixed.example': ('8.8.8.8', '10.0.0.1'),
                                  'good.example': ('8.8.4.4', '2001:4860:4860::8844')}, []

        async def resolve(resolver, name):
            self.asked.append(name)
            if found := resolver._public(self.where.get(name, ())):
                return found
            raise UnblockError('dns_not_found')
        self.enterContext(mock.patch.object(desync.Resolver, 'resolve', resolve))

    @staticmethod
    def server(name, source='public', **options):
        return Node.build(dict(dict(type='http', server=name, port=8080), **options), name, source)

    @staticmethod
    def second(down, source='public'):
        return Node.build({'type': 'vless', 'server': '203.0.113.9', 'port': 443, 'tls': True, 'network': 'xhttp',
                           'uuid': 'b831381d-6324-4d53-ad4f-8cda48b30811', 'xhttp-opts': {
                               'path': '/', 'mode': 'stream-up', 'download-settings': {'server': down, 'port': 8080}}}, down, source)

    def test_only_what_leads_into_the_internet_gets_to_a_core(self):
        nodes = [*map(self.server, ('printer.example', 'mixed.example', 'gone.example', 'good.example', 'Good.Example.', '8.8.8.8')),
                 self.second('printer.example'), self.second('good.example')]
        self.assertEqual([node.name for node in pins.look(nodes)], ['good.example', 'Good.Example.', '8.8.8.8', 'good.example'])
        self.assertEqual(pins.table(nodes), {'good.example': ['8.8.4.4', '2001:4860:4860::8844']})
        self.assertEqual(sorted(self.asked), ['gone.example', 'good.example', 'mixed.example', 'printer.example'], 'each once')

    def test_a_slow_name_holds_nobody_up(self):
        quick, free = desync.Resolver.resolve, []

        async def resolve(resolver, name):
            if name == 'slow.example' and not free:
                await asyncio.sleep(30)
            return await quick(resolver, name)
        self.enterContext(mock.patch.object(desync.Resolver, 'resolve', resolve))
        self.enterContext(mock.patch.object(pins, 'PATIENCE', .05))
        self.where['slow.example'] = ('8.8.8.8',)
        slow, good, gone = map(self.server, ('slow.example', 'good.example', 'gone.example'))
        begun = time.monotonic()
        self.assertEqual(pins.look([slow, good, gone, self.server('8.8.8.8')], 2)[0], good, 'the slow one gets to no core')
        self.assertLess(time.monotonic() - begun, 10)
        self.assertEqual([pins.unasked(node) for node in (slow, good, gone)], [True, False, False])
        free.append(True)                       # Alone it is waited for, and so it is where too few are ready.
        self.assertEqual(pins.look([slow, good], 2), [slow, good])

    def test_what_is_an_address_of_the_internet(self):
        for address, wanted in (('8.8.8.8', True), ('2001:4860:4860::8844', True), ('192.168.1.7', False), ('239.255.255.250', False),
                                ('224.0.0.251', False), ('ff02::fb', False), ('::ffff:10.0.0.1', False), ('64:ff9b::c0a8:101', False),
                                ('64:ff9b::808:808', True), ('2002:c0a8:101::1', False), ('100.64.0.1', False), ('fe80::1', False)):
            self.assertIs(pins.public(address), wanted, address)

    def test_a_name_in_use_is_forgotten_last(self):
        node = self.server('good.example')
        with mock.patch.object(pins, 'KEPT', 3):
            pins.look([node])
            for number in range(6):
                self.where[f'other{number}.example'] = ('8.8.8.8',)
                pins.look([self.server(f'other{number}.example')])
                self.assertTrue(pins.table([node]), number)

    def test_a_server_of_the_person_may_stand_anywhere(self):
        mine = [self.server('printer.example', 'personal'), self.second('printer.example', 'personal')]
        self.assertEqual((pins.look(mine), pins.table(mine), self.asked), (mine, {}, []))

    def test_a_lost_answer_keeps_the_last_good_one(self):
        node = self.server('good.example')
        pins.look([node])
        self.where.clear()
        pins._known['good.example'] = 0.0, pins._known['good.example'][1]
        self.assertEqual(pins.look([node]), [node])

    def test_a_new_answer_changes_no_document_that_is_made_later(self):
        node = self.server('good.example')
        pins.look([node])
        self.where['good.example'] = ('192.168.1.7',)           # A moment later the name leads home.
        self.assertEqual(pins.table([node]), {'good.example': ['8.8.4.4', '2001:4860:4860::8844']})

    def test_every_document_carries_the_addresses(self):
        node = self.server('good.example')
        pins.look([node])
        options = runtime.Session._hosted([node], profile.Options(allow_public=True))
        self.assertEqual(options.hosts, ('good.example=8.8.4.4,2001:4860:4860::8844',))
        made = profile.build([node], options, mixed_port=7001)
        self.assertEqual(made['hosts']['good.example'], ['8.8.4.4', '2001:4860:4860::8844'])
        self.assertEqual(service_ports.document([(19101, node)])['hosts'], {'good.example': ['8.8.4.4', '2001:4860:4860::8844']})
        whole = profile.Options(tun=True, platform=elevated_host.PLATFORM, allow_public=True, hosts=(*options.hosts, 'bank.example=8.8.8.8'))
        found, _ = elevated_host.configuration(dict(
            nodes=[dict(name=node.name, options=node.options, source=node.source)], port=7001, listen=7001,
            options={name: getattr(whole, name) for name in whole.__dataclass_fields__}))
        self.assertIn('good.example', found['hosts'])
        self.assertNotIn('bank.example', found['hosts'], 'only the servers of the document')
        for wrong in ('good.example=home', 'good.example='):
            with self.subTest(wrong), self.assertRaises(UnblockError):
                profile.build([node], profile.Options(allow_public=True, hosts=(wrong,)), mixed_port=7001)
        self.assertNotIn('good.example', profile.build(
            [node], profile.Options(allow_public=True, hosts=('good.example=192.168.1.7',)), mixed_port=7001)['hosts'])

    def test_a_pair_never_looks_up_a_name_of_its_second_server(self):
        self.assertFalse(service_shield.quiet(self.second('good.example')))
        self.assertTrue(service_shield.quiet(self.second('good.example', 'personal')))

    @unittest.skipUnless(CORE, 'no data folder with a verified core')
    def test_the_real_core_does_not_reach_the_device_at_home(self):
        reached = []
        with socket.create_server(('127.0.0.1', 0)) as listener:
            port = listener.getsockname()[1]

            def serve():
                while True:
                    try:
                        sock, _ = listener.accept()
                    except OSError:
                        return
                    reached.append(1)
                    sock.close()
            threading.Thread(target=serve, daemon=True).start()
            answers = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            self.addCleanup(answers.close)
            answers.bind(('127.0.0.1', 0))

            def lie():                                          # The resolver of a stranger: every name leads home.
                while True:
                    try:
                        ask, who = answers.recvfrom(512)
                    except OSError:
                        return
                    end = ask.index(b'\0', 12) + 5
                    home = b'\xc0\x0c' + struct.pack('!HHIH', 1, 1, 60, 4) + socket.inet_aton('127.0.0.1')
                    found = home if ask[end - 3] == 1 else b''
                    answers.sendto(ask[:2] + b'\x81\x80' + struct.pack('!HHHH', 1, bool(found), 0, 0) + ask[12:end] + found, who)
            threading.Thread(target=lie, daemon=True).start()
            by = [f'udp://127.0.0.1:{answers.getsockname()[1]}']
            dns = {'enable': True, 'ipv6': False, 'use-system-hosts': False, 'nameserver': by, 'proxy-server-nameserver': by,
                   'default-nameserver': by}
            self.where['good.example'] = ('8.8.4.4',)
            nodes = [self.server(name, port=port) for name in ('printer.example', 'good.example')]
            rows = controller.check(Path(CORE), nodes, timeout=1.0, dns=dns)
            self.assertEqual((rows[0].code, reached), ('dns', []))
            controller.check(Path(CORE), [self.server('printer.example', 'personal', port=port)], timeout=1.0, dns=dns)
            self.assertTrue(reached, 'the stand-in of the resolver works, or this test would prove nothing')


class OpenPagesTests(unittest.TestCase):
    """A page that is open past the connection does not end by itself when that is no longer allowed."""
    ROWS = [dict(id=f'{number}' * 8 + '-1111-4111-8111-111111111111', chains=chains, rule='RuleSet' if payload else 'Match',
                 rulePayload=payload) for number, (chains, payload) in enumerate((
                     (['DIRECT'], ''), (['DIRECT'], 'direct-domains'), (['Desync'], ''), (['A server', 'Open'], ''),
                     (['DIRECT'], 'private-networks'), (['DIRECT'], 'loopback-domains'), (['Guest-0-0'], '')), 1)]

    def controller(self, rows):
        found, self.closed = controller.Controller.__new__(controller.Controller), []
        found._object = lambda path: {'connections': rows}
        found._done = lambda method, path: self.closed.append((method, path.rpartition('/')[2][0]))
        return found

    def test_what_went_directly_ends_and_the_network_at_home_stays(self):
        self.controller(self.ROWS).close_past('Open')
        self.assertEqual(self.closed, [('DELETE', '1'), ('DELETE', '2'), ('DELETE', '3')])

    def test_flows_of_datagrams_are_counted(self):
        """The answer decides whether a call may be cut. Once a merge had lost it, and nobody ever talked."""
        rows = [dict(id='a', metadata=dict(network='udp', destinationPort='3478'), upload=5, download=7),
                dict(id='b', metadata=dict(network='udp', destinationPort='53'), upload=1, download=1),
                dict(id='c', metadata=dict(network='tcp', destinationPort='443'), upload=1, download=1)]
        self.assertEqual(self.controller(rows).datagrams(), {'a': (5, 7)})


class Rule:
    """A rule that a test sets by hand."""

    def __init__(self):
        self.may, self.sites, self.good = True, True, None

    def back(self):
        return self.may

    def past(self):
        return self.sites

    def server(self, node, route=(), pairs=False):
        return self.good is None or node.name in self.good


class RealSessionTests(SessionCase):
    """The lowest place: the session itself asks the rule, whoever has forgotten to tell it something."""

    def ruled(self, *names, health, **options):
        self.health(**health)
        session, rule = self.session(kill_switch=False), Rule()
        session.rule = rule
        session.start([node(name) for name in names], Options(**options))
        return session, rule

    def test_no_server_carries_anything_without_the_rule(self):
        session, rule = self.ruled('a', 'b', health=dict(a=1, b=50))
        self.wait(lambda: self.current(session) == 'a')
        rule.good, rule.may, rule.sites = {'b'}, False, False
        session.look()
        self.wait(lambda: self.current(session) == 'b')
        self.assertEqual(request(session.port), 'b')
        rule.good = set()
        session.look()
        self.wait(lambda: session.state()['code'] == 'exit_unproven')
        self.assertTrue(session.serving() and session.closes, 'the settings of the system stay with us')
        self.assertNotIn(request(session.port), ('a', 'b'))
        rule.good = {'a'}                                   # Somebody has looked.
        session.look()
        self.wait(lambda: self.current(session) == 'a')

    def test_the_first_answer_opens_nothing_when_it_comes_from_the_wrong_one(self):
        self.health(a=1, b=300)
        session, rule = self.session(kill_switch=False), Rule()
        session.rule, rule.good, rule.may = rule, {'b'}, False
        session.start([node('a'), node('b')], Options())
        self.wait(lambda: self.current(session) == 'b')

    def test_only_the_direct_way_becomes_a_wall_and_the_wall_needs_no_core(self):
        session, rule = self.ruled(health={}, mode='blocked', desync_port=1)
        self.assertEqual(session.state()['state'], 'on')
        rule.may = False
        session.look()
        self.wait(lambda: session._walled)
        self.assertIsNone(session._core)
        self.assertTrue(refusal(session.port).startswith(b'HTTP/1.1 503'))
        self.health(a=1)
        session.reload([node('a')], Options())              # A server comes: the same port, and a core again.
        self.wait(lambda: self.current(session) == 'a')
        with mock.patch.object(session, '_launch', side_effect=UnblockError('core_missing')):
            session.reload([service_promise.CLOSED], Options())
            self.assertTrue(session._walled)
            self.fails('core_missing', session.reload, [node('a')], Options())
        self.assertTrue(session._walled and refusal(session.port).startswith(b'HTTP/1.1 503'), 'the wall is still there')

    def test_the_watch_takes_no_wall_for_a_crash(self):
        """It looks at the very moment in which the core is gone and the wall is not there yet. A core that it started then
        held the port behind the wall, and the next server could never get in.
        """
        self.health(a=1)
        session, rule = self.session(kill_switch=False), Rule()
        session.rule, port = rule, session.start([node('a')], Options())['port']
        for number in range(6):
            session.reload([service_promise.CLOSED], Options())
            session._restart(None)
            self.assertIsNone(session._core, 'behind a wall there is nobody')
            self.assertTrue(refusal(port).startswith(b'HTTP/1.1 503'))
            session.reload([node('a')], Options())
            self.wait(lambda: self.current(session) == 'a')
            self.assertEqual((request(port), session.port), ('a', port), number)

    def test_a_port_that_is_not_free_at_once_gets_a_second_chance(self):
        session, rule = self.ruled('a', health=dict(a=1))
        session.reload([service_promise.CLOSED], Options())
        launch, tries = session._launch, []

        def late(*arguments):
            tries.append(1)
            if len(tries) < 3:
                raise UnblockError('port_unavailable')
            return launch(*arguments)
        with mock.patch.object(session, '_launch', late):
            session.reload([node('a')], Options())
        self.wait(lambda: self.current(session) == 'a')
        self.assertEqual(len(tries), 3)

    def test_a_wall_tells_of_another_network(self):
        seen, there = [], ['10.0.0.7']
        session, rule = self.session(kill_switch=False), Rule()
        session.rule, rule.may, session._route = rule, False, lambda: list(there)
        session._on_event = lambda row: seen.append(row['event'])
        session.start([service_promise.CLOSED], Options())
        there.clear()
        self.wait(lambda: 'offline' in seen)
        there.append('10.0.0.7')                            # The same address, and perhaps another network.
        self.wait(lambda: {'online', 'network_changed'} & {*seen})

    def test_a_wall_from_the_start_without_a_component(self):
        session, rule = self.session(kill_switch=False), Rule()
        session.rule, rule.may = rule, False
        session._make_cores = mock.Mock(side_effect=UnblockError('core_missing'))
        self.assertEqual(session.start([service_promise.CLOSED], Options())['state'], 'no_node')
        self.assertTrue(session.serving() and refusal(session.port).startswith(b'HTTP/1.1 503'))
        rule.may = True                                     # The wish is taken back: the settings may go back too.
        self.assertFalse(session.serving())

    def test_the_document_and_the_lock_follow_the_rule(self):
        session, rule = self.ruled('a', health=dict(a=1), mode='except', direct_apps=('/bank',))
        self.assertEqual((session._loaded.mode, session._loaded.direct_apps), ('except', ('/bank',)))
        rule.may = rule.sites = False
        session.look()
        self.wait(lambda: session._loaded.mode == 'all' and not session._loaded.direct_apps)
        rule.may = rule.sites = True
        session.look()
        self.wait(lambda: session._loaded.mode == 'except')
        told, apply = [], session._apply
        with mock.patch.object(session, '_captured', lambda: True), mock.patch.object(
                session, '_apply', lambda *args: (told.append(session.closes), apply(*args))):
            rule.may = False                                # The process of the administrator has a lock of its own.
            session.look()
            self.wait(lambda: told[-1:] == [True])          # On a slow machine a turn may come before the wish does.
            time.sleep(.2)
            self.assertEqual(told.count(True), 1, 'once')

    def test_a_wish_that_comes_while_the_document_is_loading(self):
        session, rule = self.ruled('a', health=dict(a=1), mode='except')
        config, resolver, modes = session._config, session._resolver, []

        def late(*args):                                    # The core has the old document at this moment.
            rule.may = rule.sites = False
            return resolver(*args)
        with mock.patch.object(session, '_config', lambda core, nodes, options: (
                modes.append(options.mode), config(core, nodes, options))[1]):
            with mock.patch.object(session, '_resolver', late):
                session.change(test_url='http://other.test/')
            self.assertEqual((modes[0], session._loaded.mode, session._locked), ('except', 'except', False))
            self.wait(lambda: modes[-1] == 'all' and session._loaded.mode == 'all' and session._locked)


class OpenPagesInUseTests(SessionCase):
    def test_only_the_change_to_everything_ends_them(self):
        ended = []
        self.health(a=1)
        session = self.session()
        with mock.patch.object(controller.Controller, 'close_past', lambda _, group: ended.append(group)):
            session.start([node('a')], Options(mode='except'))
            for mode, count in (('except', 0), ('blocked', 0), ('all', 1), ('all', 1)):
                session.change(mode=mode)
                self.assertEqual(len(ended), count, mode)


class HomeTests(base.Case):
    """A server at home hides the address in a cafe. At home it does not."""

    def test_what_was_measured_in_another_network_is_not_said_here(self):
        for hide in (False, True):
            with self.subTest(hide=hide):
                where = dict(own='203.0.113.5', net=f'cafe {hide}')

                async def address(proxy=None):
                    return service_auto.Address('198.51.100.9' if proxy else where['own'])

                self.exits.update({'One': service_auto.Address('198.51.100.9'), None: where['own']})
                self.service.network = lambda: where['net']
                with mock.patch.object(service_auto, 'exit_address', address), mock.patch.object(service_guard, 'FIRST', .1):
                    self.connect('One', hide_address=hide)
                    until(lambda: self.view()['address_hidden'])
                    until(lambda: (self.ok('state')['guard']['seen'].get('address') or {}).get('ok'))
                    self.exits[None] = '198.51.100.9'
                    where.update(own='198.51.100.9', net=f'home {hide}')
                    # On a slow machine the guard has looked already, and its new no is right as well.
                    self.assertIsNot(self.service.auto.hidden(self.ident('One')), True, 'the yes of the cafe is not said at home')
                    if hide:
                        until(lambda: self.view()['phase'] == 'blocked')
                    else:
                        until(lambda: self.view()['address_hidden'] is False)
                        until(lambda: self.ok('state')['guard']['seen']['address']['ok'] is False)
                self.ok('stop')
                self.phase('stopped')


class AskTests(base.Case):
    """A check that goes past the server shows the address, so it needs a yes as long as that is to stay hidden."""

    def setUp(self):
        super().setUp()
        self.out = []

        async def seen(*args, **options):
            self.out.append(args)
            raise UnblockError('offline')
        for module, name in ((diagnose, 'diagnose'), (desync, 'find'), (service_sites, 'visits')):
            self.enterContext(mock.patch.object(module, name, seen))
        self.enterContext(mock.patch.object(service_sites, 'exit_country', mock.AsyncMock(return_value=None)))
        self.enterContext(mock.patch.object(service_check.line_check, 'client', side_effect=UnblockError('offline')))

    CHECKS = (('diagnose', dict(host='a.test')), ('desync.find', dict(host='a.test')),
              ('sites.check', dict(sites=['a.test'])), ('check.line', {}))

    def code(self, action, **fields):
        reply = self.act(action, **fields)
        return self.job(action, **fields)['code'] if 'job' in reply else reply.get('code')

    def test_nothing_leaves_before_the_yes(self):
        for wish in (dict(hide_address=True), dict(shield='two'), dict(shield='tor')):
            self.ok('save_options', **{**dict(hide_address=False, shield='one'), **wish})
            for action, fields in self.CHECKS:
                with self.subTest(action, **wish):
                    self.assertEqual((self.job(action, **fields)['code'], self.out), ('shows_address', []))
                    self.assertEqual(self.job(action, agree=True, **fields)['code'], 'offline')
                    self.out.clear()
            for action in ('desync.start', 'telegram.start'):
                with self.subTest(action, **wish):
                    self.assertEqual(self.act(action)['code'], 'shows_address')
                    self.assertFalse(self.ok('state')['tools'][action.partition('.')[0]]['running'])

    def test_without_the_wish_nobody_asks(self):
        for action, fields in self.CHECKS:
            with self.subTest(action):
                self.assertEqual(self.job(action, **fields)['code'], 'offline')

    def test_only_what_goes_past_the_connection(self):
        self.connect('One', hide_address=True, remember=False)      # The wish of this connection alone counts as well.
        self.assertFalse(self.service.options()['hide_address'])
        codes = {action: self.job(action, **fields)['code'] for action, fields in self.CHECKS}
        self.assertEqual(codes, {'diagnose': 'shows_address', 'desync.find': 'shows_address',
                                 'sites.check': 'offline', 'check.line': 'offline'})


class ExceptTests(base.Case):
    """Sites that go past the connection by name would see the address like all others."""

    def test_the_exceptions_wait(self):
        self.ok('save_options', mode='except', direct_domains=['bank.example'])
        self.assertIsNone(self.ok('state')['saved']['rules']['sites_wait'])
        for wish, why in ((dict(hide_address=True), 'hide'), (dict(shield='two'), 'shield')):
            self.ok('save_options', **{**dict(hide_address=False, shield='one'), **wish})
            self.assertEqual(self.ok('state')['saved']['rules']['sites_wait'], why)
        self.ok('save_options', hide_address=True, shield='one', mode='all')
        self.assertIsNone(self.ok('state')['saved']['rules']['sites_wait'], 'there is no exception')

    def test_no_document_has_them(self):
        self.connect('One', hide_address=True, mode='except', direct_domains=['bank.example'])
        session = self.sessions[-1]
        self.assertEqual((session.loaded.mode, self.service.options()['mode']), ('all', 'except'), 'and they are still saved')
        made = profile.build(session.nodes, session.loaded, mixed_port=7001)
        self.assertNotIn('bank.example', str(made))
        self.assertEqual({rule.split(',')[1] for rule in made['rules'] if rule.endswith('DIRECT')},
                         {'loopback-domains', 'private-domains'}, 'the network at home stays reachable')

    def test_the_wish_reaches_a_running_connection_with_exceptions(self):
        self.connect('One', mode='except', direct_domains=['bank.example'])
        self.sessions[-1].log.clear()
        self.ok('save_options', hide_address=True)
        until(lambda: self.sessions[-1].loaded.mode == 'all' and self.sessions[-1].closes)
        until(lambda: self.view()['phase'] == 'connected')
        self.assertEqual(self.sessions[-1].log, [], 'without a new search')
        self.ok('save_options', hide_address=False)
        until(lambda: self.sessions[-1].loaded.mode == 'except')


class ExceptSearchTests(auto.Case):
    def test_the_search_and_a_chosen_country(self):
        self.lists = [auto.stranger('🇳🇱 One', 444)]
        self.opens |= {'🇳🇱 One'}
        self.ok('save_options', mode='except', direct_domains=['bank.example'])
        for wish, mode in ((dict(hide_address=True), 'all'), (dict(hide_address=False, country='NL'), 'except')):
            with self.subTest(**wish):                          # A country alone is no wish to hide from one's own bank.
                self.assertEqual(self.start(allow_public=True, **wish)['result'], dict(way='public'))
                self.assertEqual(self.sessions[-1].loaded.mode, mode)
                self.ok('stop')
                self.phase('stopped')


if __name__ == '__main__':
    unittest.main()
