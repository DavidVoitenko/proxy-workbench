"""What the page says about the connection is measured, and "always hide my address" holds at every moment."""
from __future__ import annotations

import asyncio
import socket
import ssl
import struct
import threading
import time
from types import SimpleNamespace
import unittest
from unittest import mock

from proxy_workbench.unblock import (desync, runtime, service, service_auto, service_truth, stun)
from proxy_workbench.unblock.model import UnblockError
from tests import test_unblock_auto as auto
from tests import test_unblock_service as base
from tests.test_unblock_auto import stranger
from tests.test_unblock_service import link, until


class HideTests(auto.Case):
    """The ladder with the system proxy of an imaginary computer. `fields` is where its programs are led."""

    def setUp(self):
        super().setUp()
        self.exits = {None: '203.0.113.5', 'Public': '203.0.113.9', 'Mine': '203.0.113.8'}

    @property
    def led(self):
        return bool(self.adapter.fields)

    def closed(self):
        return self.view()['sites'] == 'closed' and self.led

    def test_nothing_opens_while_the_first_server_is_looked_for(self):
        self.slow = 1.0
        self.opens.add('Public')
        ident = self.ok('auto.start', allow_public=True, hide_address=True, system_proxy=True)['job']
        until(self.closed)
        self.assertEqual(self.view()['phase'], 'checking')
        self.assertTrue(self.ok('state')['truth']['sealed'])
        until(lambda: next(row for row in self.ok('state')['jobs'] if row['id'] == ident)['state'] != 'running')
        self.assertEqual((self.view()['phase'], self.view()['way'], self.view()['sites']), ('connected', 'public', 'connection'))
        self.assertTrue(self.view()['kill_switch'] and self.sessions[0].kill_switch)
        self.assertEqual((len(self.sessions), len(self.adapter.writes)), (1, 1), 'the settings were changed once')
        self.assertFalse(self.ok('state')['options']['kill_switch'], 'only the wish of the person is saved')
        self.ok('stop')
        self.phase('stopped')
        self.assertFalse(self.led)

    def test_after_a_search_in_vain_it_stays_closed_and_goes_on(self):
        with mock.patch.object(service_auto, 'PAUSE', (.3,)):
            row = self.start(allow_public=True, hide_address=True, system_proxy=True)
            self.assertEqual(row['code'], 'nothing_worked')
            self.assertTrue(self.closed())
            self.assertEqual(self.view()['phase'], 'blocked')
            self.opens.add('Public')
            until(lambda: self.view()['phase'] == 'connected')
        self.assertTrue(self.led)

    def test_the_person_can_always_open_the_internet_again(self):
        self.start(hide_address=True, system_proxy=True)
        self.assertTrue(self.closed())
        self.ok('stop')
        self.phase('stopped')
        self.assertFalse(self.led)

    def test_a_cancelled_search_gives_everything_back(self):
        self.slow = 5
        ident = self.ok('auto.start', allow_public=True, hide_address=True, system_proxy=True)['job']
        until(self.closed)
        self.ok('cancel', job=ident)
        until(lambda: self.view()['phase'] == 'stopped' and not self.led)

    def test_the_page_of_a_network_can_be_opened(self):
        self.active, self.portal = None, True
        report = service_auto.Auto._silence

        async def look(found, fresh=60.0):
            return await report(found, SimpleNamespace(dated=False))
        with mock.patch.object(service_auto.Auto, '_look', look):
            self.assertEqual(self.start(allow_public=True, hide_address=True, system_proxy=True)['code'], 'nothing_worked')
        self.assertEqual((self.view()['phase'], self.view()['reason'], self.led), ('stopped', 'sign_in_first', False))

    def test_a_tick_while_connected_without_a_server_closes_at_once(self):
        self.bypass.add(desync.DEFAULTS[0].name)
        self.start(allow_public=True, system_proxy=True)
        self.assertEqual((self.view()['way'], self.led), ('without_server', True))
        self.service.sites.clear()
        self.opens.add('Public')
        given, reload = [], base.Session.reload

        def noted(session, nodes, *args, **options):
            given.append([node.server for node in nodes])
            return reload(session, nodes, *args, **options)
        self.enterContext(mock.patch.object(base.Session, 'reload', noted))
        self.ok('save_options', hide_address=True)
        until(lambda: self.view()['way'] == 'public')
        self.assertTrue(self.view()['kill_switch'])
        self.assertEqual(given[0], ['127.0.0.1'], 'the first change closes the way past a server')

    def test_the_death_of_the_server_opens_nothing(self):
        self.opens.add('Public')
        self.start(allow_public=True, hide_address=True, system_proxy=True)
        self.bypass |= {None, desync.DEFAULTS[0].name}
        self.opens.clear()
        self.sessions[-1].phase = 'no_node'
        until(lambda: 'nothing_worked' in self.codes(), 20)
        self.assertTrue(self.closed())
        self.assertNotIn('address_open', self.codes())
        self.assertEqual(len(self.adapter.writes), 1)

    def test_a_country_alone_is_no_wish_to_stay_offline(self):
        self.start(country='DE', system_proxy=True)
        self.assertEqual((self.view()['phase'], self.led, self.adapter.writes), ('stopped', False, []))

    def test_an_own_server_that_is_silent_keeps_it_closed_and_comes_back(self):
        self.ok('add', text=link('Mine'))
        self.ok('start', hide_address=True, system_proxy=True)
        until(lambda: self.view()['phase'] == 'blocked' and self.view()['code'])
        self.assertEqual((self.view()['code'], self.closed()), ('auth', True))
        self.opens.add('Mine')
        self.sessions[-1].settle()              # The session goes on asking it.
        self.assertEqual(self.phase('connected')['current']['name'], 'Mine')

    def test_an_own_server_at_home_shows_the_address_and_is_left(self):
        self.ok('add', text=link('Mine'))
        self.opens.add('Mine')
        self.exits['Mine'] = '203.0.113.5'
        self.ok('start', hide_address=True, system_proxy=True)
        until(lambda: self.view()['code'] == 'address_visible')
        until(self.closed)


class NightTests(auto.Case):
    """The default settings: the port stays as it is while another server is looked for."""

    def test_nothing_goes_past_the_connection_during_the_search(self):
        self.opens.add('Public')
        self.start(allow_public=True, system_proxy=True)
        self.assertFalse(self.view()['kill_switch'])
        self.slow, self.lists = 1.5, [stranger('Other', 446)]
        self.opens.clear()
        self.opens.add('Other')
        self.service.sites.clear()
        self.sessions[-1].phase = 'no_node'
        end = time.monotonic() + 1.2
        while time.monotonic() < end:
            self.assertTrue(self.adapter.fields, 'the settings were given back during the search')
            time.sleep(.05)
        until(lambda: (self.view()['current'] or {}).get('name') == 'Other', 20)
        self.assertEqual(len(self.adapter.writes), 1)
        self.assertNotIn('address_open', self.codes())

    def test_when_the_search_is_over_it_is_said(self):
        self.opens.add('Public')
        self.start(allow_public=True, system_proxy=True)
        self.opens.clear()
        self.sessions[-1].phase = 'no_node'
        until(lambda: 'address_open' in self.codes(), 20)
        until(lambda: not self.adapter.fields)
        self.assertEqual(self.view()['sites'], 'direct')


class MeasuredTests(base.Case):
    def truth(self):
        return self.ok('state')['truth']

    def test_games_and_calls(self):
        self.connect('One')
        until(lambda: self.truth()['calls'] == 'pass')
        self.assertEqual(self.truths.asked.count('datagrams'), 1)
        self.ok('start', mode='blocked', domains=['example.org'], system_proxy=False)
        until(lambda: self.truth()['calls'] is None)        # A question would go past the server.

    def test_silence_is_said_only_after_the_second_round(self):
        self.truths.passes = False
        with mock.patch.object(service_truth, 'ROUNDS', (0, .5)):
            self.connect('One')
            until(lambda: 'datagrams' in self.truths.asked)
            self.assertIsNone(self.truth()['calls'])
            until(lambda: self.truth()['calls'] == 'blocked')
        self.assertEqual(self.truths.asked.count('datagrams'), 2)

    def test_what_nobody_could_find_out_is_called_so(self):
        self.truths.passes = None
        with mock.patch.object(service_truth, 'ROUNDS', (0, 0)):
            self.connect('One')
            until(lambda: self.truth()['calls'] == 'unknown')

    def test_a_server_that_cannot_carry_them_is_not_asked(self):
        self.ok('add', text='http://user:pass@192.0.2.7:8080#One')
        self.ok('start', system_proxy=False)
        self.phase('connected')
        until(lambda: self.truth()['calls'] == 'blocked')
        self.assertNotIn('datagrams', self.truths.asked)

    def test_another_server_for_calls(self):
        Session = base.Session
        Session.alive = {'One', 'Two', 'Three'}
        self.truths.passes = lambda node: node.name == 'Three'
        with mock.patch.object(service_truth, 'ROUNDS', (0, 0)):
            self.connect('One', 'Two', 'Three')
            until(lambda: self.truth()['calls'] == 'blocked')
            self.assertEqual(self.job('calls.server')['state'], 'done')
            self.assertEqual(self.view()['current']['name'], 'Three')
            until(lambda: self.truth()['calls'] == 'pass')

    def test_no_server_for_calls_leaves_the_present_one(self):
        self.truths.passes = False
        self.connect('One', 'Two')
        name = self.view()['current']['name']
        self.assertEqual(self.job('calls.server')['code'], 'no_calls_server')
        self.assertEqual((self.view()['current']['name'], self.view()['selected']), (name, None))

    def test_the_address_of_an_ordinary_connection_is_looked_at(self):
        self.connect('One')
        self.assertIsNone(self.view()['address_hidden'])
        until(lambda: self.truth()['address'] == 'checking')

        async def seen(proxy=None):
            return service_auto.Address('203.0.113.9' if proxy else '203.0.113.5')
        with mock.patch.object(service_auto, 'exit_address', seen):
            self.ok('stop')
            self.phase('stopped')
            self.ok('start', system_proxy=False)
            until(lambda: self.view()['address_hidden'] is True)
        self.assertIsNone(self.truth()['address'])

    def test_another_vpn_is_named(self):
        self.truths.other_vpn = True
        self.connect('One')
        until(lambda: self.truth()['other_vpn'])

    def test_the_clock_is_named_when_no_server_answers(self):
        self.truths.clock = True
        base.Session.alive, base.Session.answer = set(), 'timeout'
        self.ok('add', text=link('One'))
        self.ok('start', system_proxy=False)
        view = until(lambda: (found := self.view())['code'] and found)
        self.assertEqual(view['reason'], 'clock_wrong')

    def test_a_call_is_not_cut_by_a_change_that_can_wait(self):
        flows = iter([{'a': (10, 10), 'b': (0, 0)}, {'a': (90000, 80000), 'b': (90000, 0)}, {'a': (1, 1)}, {'a': (1, 1)}])
        found = SimpleNamespace(connection=SimpleNamespace(session=SimpleNamespace(datagrams=lambda: next(flows))))

        async def twice():
            truth = service_truth.Truth(found)
            with mock.patch.object(asyncio, 'sleep', mock.AsyncMock()):
                return [await truth.talking(), await truth.talking()]
        self.assertEqual(asyncio.run(twice()), [True, False])


class ClockTests(auto.Case):
    def test_the_search_names_the_clock_and_goes_on_when_it_is_set(self):
        silence = service_auto.Auto._silence

        async def look(found, fresh=60.0):
            return await silence(found, SimpleNamespace(dated=True))
        self.truths.clock = self.resolves = True
        with mock.patch.object(service_auto.Auto, '_look', look):
            row = self.start(allow_public=True)
            self.assertEqual((row['code'], self.view()['reason']), ('nothing_worked', 'clock_wrong'))
        self.assertTrue(self.service.auto.hoping)
        self.opens.add('Public')
        self.truths.clock = False
        with mock.patch.object(service_auto, 'SIGNED_IN', .1), \
                mock.patch.object(service_auto.time, 'time', lambda now=time.time: now() + 90 * 86400):
            until(lambda: self.view()['phase'] == 'connected', 20)

    def test_the_settings_of_the_system_are_opened(self):
        with mock.patch.object(service_truth, 'open_clock') as opened:
            self.ok('clock.open')
        opened.assert_called_once_with()


class QuestionTests(unittest.TestCase):
    """The real code of the measurements against servers of this test on 127.0.0.1."""

    def relay(self, answers):
        """A SOCKS5 port that relays datagrams, and an echo behind it."""
        server = socket.create_server(('127.0.0.1', 0))
        line = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        line.bind(('127.0.0.1', 0))
        self.addCleanup(server.close)
        self.addCleanup(line.close)
        self.names = []

        def serve():
            stream, _ = server.accept()
            with stream:
                stream.recv(3)
                stream.sendall(b'\5\0')
                stream.recv(10)
                stream.sendall(b'\5\0\0\1\0\0\0\0' + struct.pack('!H', line.getsockname()[1]))
                line.settimeout(3)
                while True:
                    try:
                        packet, client = line.recvfrom(2048)
                    except OSError:
                        return
                    size = packet[4]
                    self.names.append(packet[5:5 + size].decode())
                    asked = stun.decode(packet[7 + size:])
                    if answers:
                        line.sendto(b'junk', client)
                        line.sendto(packet[:7 + size] + stun.encode(stun.BINDING, stun.SUCCESS, transaction=asked.transaction), client)
        threading.Thread(target=serve, daemon=True).start()
        return server.getsockname()[1]

    def test_datagrams(self):
        self.assertIs(service_truth.datagrams(self.relay(True), timeout=2), True)
        self.assertIs(service_truth.datagrams(self.relay(False), timeout=.6), False)
        self.assertEqual(set(self.names), {name for name, _ in service_truth.ECHOES})
        with socket.create_server(('127.0.0.1', 0)) as free:
            port = free.getsockname()[1]
        self.assertIsNone(service_truth.datagrams(port, timeout=.5))

    def test_several_sites_decide_about_the_clock(self):
        for rows, wrong in ((['dates', 'dates', None], True), ([90000, 90001, None], True), (['dates', None, None], False),
                            ([None, None, None], False), (['dates', 'dates', 2.0], False), ([400, 400, 400], False)):
            asked = iter(rows)

            async def told(host, timeout):
                return next(asked)
            with self.subTest(rows), mock.patch.object(service_truth, '_time', told):
                self.assertIs(asyncio.run(service_truth.clock_wrong()), wrong)

    def test_a_certificate_of_another_time(self):
        error = ssl.SSLCertVerificationError()
        for code, told in ((9, 'dates'), (10, 'dates'), (18, None), (62, None)):
            error.verify_code = code
            with mock.patch.object(asyncio, 'open_connection', side_effect=error):
                self.assertEqual(asyncio.run(service_truth._time('example.org', 1)), told)

    def test_only_a_page_of_the_system_is_opened(self):
        ran = []
        with mock.patch('shutil.which', return_value='/x'):
            for platform, start in (('darwin', '/usr/bin/open'), ('win32', 'explorer.exe'), ('linux', 'gnome-control-center')):
                with mock.patch.object(service_truth.sys, 'platform', platform):
                    service_truth.open_clock(ran.append)
                    self.assertEqual(ran.pop()[0], start)
        with mock.patch('shutil.which', return_value=None), mock.patch.object(service_truth.sys, 'platform', 'linux'):
            with self.assertRaises(UnblockError):
                service_truth.open_clock(ran.append)

    def test_a_session_keeps_the_port_while_another_way_is_looked_for(self):
        session = runtime.Session(None, kill_switch=False)
        session._state = 'no_node'
        self.assertFalse(session.serving())
        session.waits = lambda: True
        self.assertTrue(session.serving())
        session._state = 'off'
        self.assertFalse(session.serving())


if __name__ == '__main__':
    unittest.main()
