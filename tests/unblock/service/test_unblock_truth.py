"""What the page says about the connection is measured, and "always hide my address" holds at every moment."""
from __future__ import annotations

import asyncio
from email.utils import formatdate
import os
import socket
import ssl
import struct
import threading
import time
from types import SimpleNamespace
import unittest
from unittest import mock

from proxy_workbench.network import system_proxy
from proxy_workbench.unblock.ways import desync, stun
from proxy_workbench.unblock.connection import runtime
from proxy_workbench.unblock.service import (
    service, auto as service_auto, connection as service_connection, sites as service_sites, truth as service_truth,
)
from proxy_workbench.unblock.nodes.model import UnblockError
from tests.unblock.service import test_unblock_auto as auto
from tests.unblock.service import test_unblock_service as base
from tests.unblock.service.test_unblock_auto import stranger
from tests.unblock.service.test_unblock_service import link, until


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
        self.assertTrue(self.view()['kill_switch'] and self.sessions[0].held)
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
        # The page of the network opens only when the person has disconnected, and the page of the application says that.
        self.assertEqual((self.view()['phase'], self.view()['reason'], self.led), ('blocked', 'sign_in_first', True))
        self.ok('stop')
        self.phase('stopped')
        self.assertFalse(self.led)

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


class NeverOpenTests(auto.Case):
    """What a person does while the internet is closed for him must not open it, not even for a moment."""

    def setUp(self):
        super().setUp()
        self.exits = {None: '203.0.113.5', 'Public': '203.0.113.9', 'Mine': '203.0.113.8'}
        self.opened, exchange = [], self.adapter.compare_exchange

        def noted(expected, replacement):
            done = exchange(expected, replacement)
            if done and not self.adapter.fields:
                self.opened.append(self.view()['phase'])
            return done
        self.adapter.compare_exchange = noted

    @property
    def led(self):
        return bool(self.adapter.fields)

    def closed(self):
        return self.view()['sites'] == 'closed' and self.led

    def search(self, **fields):
        self.slow = 1.0
        self.ok('auto.start', **{**dict(allow_public=True, hide_address=True, system_proxy=True), **fields})
        until(lambda: self.closed() if fields.get('hide_address', True) else self.ok('state')['auto']['running'])

    def mine(self, **fields):
        self.ok('add', text=link('Mine'))
        self.ok('start', **{**dict(hide_address=True, system_proxy=True), **fields})

    def refused(self):
        return until(lambda: (found := self.view())['phase'] == 'blocked' and found['code'] and found)

    def test_another_wish_during_the_search(self):
        told, look = threading.Event(), service_sites.Sites._look

        def held(found, nodes, sites, options, stopped, *rest, **more):
            until(lambda: told.is_set() or stopped())       # No server is tested before the wish, however slow the machine is.
            return look(found, nodes, sites, options, stopped, *rest, **more)
        self.enterContext(mock.patch.object(service_sites.Sites, '_look', held))
        self.addCleanup(told.set)
        for name, fields in dict(start=dict(allow_public=True, hide_address=True, system_proxy=True, country=''),
                                 save_options=dict(kill_switch=True)).items():
            with self.subTest(name):
                told.clear()
                self.opens.clear()
                self.service.sites.clear()
                self.search()
                self.opens.add('Public')
                self.ok(name, **fields)
                told.set()
                self.phase('connected', 20)
                self.assertEqual(self.opened, [])
                self.ok('stop')
                self.phase('stopped')
                self.opened.clear()

    def test_a_second_press_while_it_is_closed(self):
        for _ in range(2):
            self.start(allow_public=True, hide_address=True, system_proxy=True)
            self.assertTrue(self.closed() and self.ok('state')['truth']['goes_on'])
        self.assertEqual(self.opened, [])

    def test_the_tick_works_in_both_directions_during_the_search(self):
        self.search(hide_address=False)
        self.ok('save_options', hide_address=True)
        until(self.closed, 5)
        self.ok('save_options', hide_address=False)
        until(lambda: not self.led, 5)
        until(lambda: 'nothing_worked' in self.codes(), 20)
        self.assertEqual(self.phase('stopped')['sites'], 'direct')

    def test_without_the_tick_nothing_stays_closed(self):
        self.start(allow_public=True, hide_address=True, system_proxy=True)
        self.assertTrue(self.closed())
        self.ok('save_options', hide_address=False)
        until(lambda: self.view()['phase'] == 'stopped' and not self.led, 20)
        self.opens.add('Public')
        self.service.sites.clear()
        self.start(allow_public=True, hide_address=True, system_proxy=True)
        self.ok('save_options', hide_address=False)
        until(lambda: not self.view()['kill_switch'])
        self.assertFalse(self.ok('state')['truth']['sealed'])
        self.opens.clear()
        self.sessions[-1].phase = 'no_node'
        until(lambda: not self.led, 20)

    def test_the_own_server_is_turned_off_and_on_again(self):
        self.opens.add('Mine')
        self.mine()
        self.phase('connected')
        ident = self.ident('Mine')
        self.ok('enable', ids=[ident], enabled=False)
        self.assertEqual(self.refused()['code'], 'no_nodes')
        time.sleep(.3)
        self.assertEqual((self.opened, self.closed()), ([], True))
        self.ok('enable', ids=[ident], enabled=True)
        self.phase('connected')

    def test_a_deleted_server_is_replaced_by_the_search(self):
        self.ok('add', text=link('Mine'))
        self.opens |= {'Mine', 'Public'}
        self.start(allow_public=True, hide_address=True, system_proxy=True)
        self.assertEqual(self.view()['way'], 'key')
        self.ok('remove', ids=[self.ident('Mine')])
        until(lambda: self.view()['way'] == 'public', 20)
        self.assertEqual(self.opened, [])

    def test_the_own_server_is_asked_again_without_a_press(self):
        with mock.patch.object(service_connection, 'AGAIN', .2):
            self.mine(must_open=['needed.test'])
            self.assertEqual(self.refused()['code'], 'sites_not_open')
            time.sleep(.8)
            self.assertEqual(self.codes().count('sites_not_open'), 1, 'the same answer is told once')
            self.assertTrue(self.closed() and self.ok('state')['truth']['goes_on'])
            self.opens.add('Mine')
            self.service.sites.clear()
            self.assertEqual(self.phase('connected')['current']['name'], 'Mine')
        self.assertEqual(self.opened, [])

    def test_nobody_is_asked_for_a_password_only_to_close(self):
        with mock.patch.object(service_connection, 'AGAIN', .1):
            self.mine(device=True, must_open=['needed.test'])
            self.refused()
            time.sleep(.4)
        self.assertTrue(self.closed())
        self.assertFalse(self.sessions[-1].options.tun)
        self.assertFalse(self.ok('state')['truth']['goes_on'], 'the next question of the system needs a press')

    def test_the_card_is_gone_and_the_browser_stays_closed(self):
        self.opens.add('Mine')
        self.mine(device=True)
        until(lambda: self.view()['device'])
        self.sessions[-1].code, self.sessions[-1].phase = 'device_lost', 'off'
        self.assertEqual(self.refused()['code'], 'device_lost')
        until(self.closed)
        self.ok('stop')
        self.phase('stopped')
        self.assertFalse(self.led)

    def test_after_a_restart_the_wish_is_still_there(self):
        self.service.application = SimpleNamespace(language=lambda: 'en')
        self.start(allow_public=True, hide_address=True, system_proxy=True)
        self.assertEqual(self.service.private.get('resume'), dict(action='auto.start'))
        self.ok('stop')
        self.phase('stopped')
        self.assertIsNone(self.service.private.get('resume'))

    def test_who_uses_the_settings_of_the_computer_is_not_told_that_it_is_closed(self):
        self.adapter.compare_exchange = lambda expected, replacement: False
        self.start(allow_public=True, hide_address=True, system_proxy=True)
        self.assertEqual((self.view()['phase'], self.view()['sites']), ('blocked', 'direct'))
        self.assertIn('system_proxy_failed', self.codes())

    def test_a_cancel_at_the_first_moment(self):
        base.Session.gate = threading.Event()
        ident = self.ok('auto.start', allow_public=True, hide_address=True, system_proxy=True)['job']
        until(lambda: self.sessions and self.service.auto.running)      # Before that nothing would end the gate of this test.
        self.ok('cancel', job=ident)
        self.phase('stopped')
        until(lambda: self.service.connection.session is None and not self.led)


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
        until(lambda: not self.adapter.fields and self.view()['sites'] == 'direct')

    def test_the_page_of_a_network_opens_during_the_search(self):
        self.opens.add('Public')
        self.start(allow_public=True, system_proxy=True)
        self.opens.clear()
        self.slow, self.active, self.portal = 2, None, True
        silence = service_auto.Auto._silence

        async def look(found, fresh=60.0):
            return await silence(found, SimpleNamespace(dated=False))
        with mock.patch.object(service_auto.Auto, '_look', look):
            self.service.sites.clear()
            self.sessions[-1].phase = 'no_node'
            until(lambda: not self.adapter.fields)
            self.assertTrue(self.ok('state')['auto']['running'], 'nobody waits for the end of the search')

    def test_a_call_holds_up_nothing_but_the_better_server(self):
        self.opens |= {'Public', 'Mine'}
        self.start(allow_public=True, system_proxy=True)

        async def talking():
            self.asked.append('talking')
            return True
        self.service.truth.talking = talking
        self.ok('add', text=link('Mine'))
        until(lambda: 'talking' in self.asked)
        until(lambda: not self.service.auto._gate.locked())
        time.sleep(.2)
        self.assertEqual((self.asked.count('talking'), self.view()['way']), (1, 'public'))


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

    def test_the_quickest_server_for_games(self):
        base.Session.alive = {'One', 'Two', 'Three'}
        self.truths.passes = lambda node: node.name != 'One'
        delays, asked = dict(Two=80, Three=30), []

        def probe(_port, **_more):
            asked.append(self.sessions[-1].state()['current']['name'])
            return dict(ok=True, delay_ms=delays[asked[-1]], loss_pct=0, spread_ms=1, level='good', sent=10, got=10)
        with mock.patch.object(service_truth.service_loss, 'probe_loss', probe), mock.patch.object(service_truth, 'ROUNDS', (60, 60)):
            self.connect('One', 'Two', 'Three')
            self.assertEqual(self.job('calls.server', quickest=True)['state'], 'done')
            self.assertEqual((sorted(asked), self.view()['current']['name']), (['Three', 'Two'], 'Three'))
            delays.update(Two=20)
            self.assertEqual(self.job('calls.server', quickest=True)['state'], 'done')     # The present one is asked again too.
            self.assertEqual(self.view()['current']['name'], 'Two')

            async def talking():
                return True
            with mock.patch.object(self.service.truth, 'talking', talking):
                self.assertEqual(self.job('calls.server', quickest=True)['code'], 'busy')
        self.assertEqual(len(asked), 4)

    def test_no_server_for_calls_leaves_the_present_one(self):
        self.truths.passes = False
        self.connect('One', 'Two')
        name = self.view()['current']['name']
        self.assertEqual(self.job('calls.server')['code'], 'no_calls_server')
        self.assertEqual((self.view()['current']['name'], self.view()['selected']), (name, None))

    def test_the_person_has_the_last_word_during_the_search_for_calls(self):
        base.Session.alive = {'One', 'Two', 'Three'}

        def passes(node):
            seen.append(node.name)
            time.sleep(.2)
            return False
        for name in ('stop', 'cancel', 'select'):
            with self.subTest(name), mock.patch.object(service_truth, 'ROUNDS', (60, 60)):
                seen, self.truths.passes = [], passes
                self.service.truth._passes.clear()
                self.connect('One', 'Two', 'Three')
                job = self.ok('calls.server')['job']
                until(lambda: seen)
                chosen = self.ident('Three') if name == 'select' else None
                self.ok(name, **dict(stop={}, cancel=dict(job=job), select=dict(id=chosen))[name])
                until(lambda: not self.service.jobs.running)
                time.sleep(.2)
                self.assertEqual(self.service.private.get('selected'), chosen)
                self.assertEqual(self.view()['phase'], 'stopped' if name == 'stop' else 'connected')
                self.ok('stop')
                self.phase('stopped')
                self.ok('remove', ids=[row['id'] for row in self.ok('state')['nodes']])

    def test_an_answer_about_calls_gets_old(self):
        self.truths.passes = False
        with mock.patch.object(service_truth, 'ROUNDS', (0, 0)), mock.patch.object(service_truth, '_KNOWN', 0):
            self.connect('One')
            until(lambda: self.truth()['calls'] == 'blocked')
            self.ok('stop')
            self.phase('stopped')
            self.truths.passes = True
            self.ok('start', system_proxy=False)
            until(lambda: self.truth()['calls'] == 'pass')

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

    def test_a_failed_look_at_the_clock_does_not_hold_the_answer_back(self):
        base.Session.alive, base.Session.answer = set(), 'timeout'
        self.ok('add', text=link('One'))
        with mock.patch.object(service_truth, 'clock_wrong', mock.AsyncMock(side_effect=RuntimeError('unexpected'))):
            self.ok('start', system_proxy=False)
            view = until(lambda: (found := self.view())['code'] and found)
        self.assertEqual((view['code'], view['reason'], view['running']), ('no_working_node', 'timeout', False))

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


@unittest.skipUnless(base.LIVE, 'needs the folder of an installed core')
class ClosedLiveTests(unittest.TestCase):
    """The real core on both ends, 127.0.0.1 only, and the settings of an imaginary computer."""
    setUpClass = classmethod(base.LiveTests.setUpClass.__func__)
    setUp, mihomo, request = base.LiveTests.setUp, base.LiveTests.mihomo, base.LiveTests.request
    children, processes = base.LiveTests.children, staticmethod(base.LiveTests.processes)

    def test_from_a_dead_server_to_the_next_one_nothing_opens(self):
        async def address(proxy=None):
            return service_auto.Address('203.0.113.9' if proxy else '203.0.113.5')

        async def clock(*args, **options):
            return False
        for name, value in dict(clock_wrong=clock, _other_vpn=lambda: False, _notice=lambda *args: None,
                                datagrams=lambda *args: None).items():
            self.enterContext(mock.patch.object(service_truth, name, value))
        self.enterContext(mock.patch.object(service_auto, 'exit_address', address))
        first, second = self.mihomo('First'), self.mihomo('Second')
        adapter, before = base.Adapter(), set(self.children(os.getpid()))
        found = service.Service(self.data, extra=self.extra, timing=runtime.Timing(probe=.5, retry=.1, timeout=2),
                                manager=runtime._Manager(None, self.data / 'system-proxy', system_proxy.MacOS, adapter))
        self.addCleanup(found.close)

        def act(action, **fields):
            reply = found.act({'action': action, **fields})
            self.assertTrue(reply['ok'], reply)
            return reply

        def view():
            return act('state')['session']

        def closed():
            self.assertTrue(adapter.fields)
            with self.assertRaises((OSError, AssertionError)):
                self.request(view()['port'])
        act('add', text=first[1])
        act('start', hide_address=True, system_proxy=True)
        until(lambda: view()['phase'] == 'connected', 30)
        self.assertEqual(self.request(view()['port']), b'the target')
        first[0].kill()
        until(lambda: view()['phase'] == 'blocked', 30)
        closed()
        ident = act('state')['nodes'][0]['id']
        act('enable', ids=[ident], enabled=False)
        until(lambda: view()['code'] == 'no_nodes', 20)
        closed()
        act('add', text=second[1])
        until(lambda: view()['phase'] == 'connected', 30)
        self.assertEqual(self.request(view()['port']), b'the target')
        self.assertEqual(len(adapter.writes), 1, 'the settings of the computer were touched once')
        act('stop')
        until(lambda: view()['phase'] == 'stopped')
        self.assertEqual(adapter.fields, {})
        found.close()
        until(lambda: not set(self.children(os.getpid())) - before)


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

    def test_a_page_from_a_store_has_an_old_date(self):
        then = service_truth.time.time() - 36000
        for age, ahead in ((b'age: 36000\r\n', 0), (b'', 36000)):
            head = b'HTTP/1.1 200 OK\r\nDate: ' + formatdate(then, usegmt=True).encode() + b'\r\n' + age + b'\r\n'

            async def opened(*args, **options):
                reader = asyncio.StreamReader()
                reader.feed_data(head)
                return reader, mock.Mock()
            with mock.patch.object(asyncio, 'open_connection', opened):
                self.assertAlmostEqual(asyncio.run(service_truth._time('example.org', 1)), ahead, delta=5)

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
