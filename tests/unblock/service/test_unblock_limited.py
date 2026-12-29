"""Limits that come and go several times a day: the ladder, its memory, the own entry and the way back.

The network is imitated by `Case` of the ladder tests: `active` says whether only approved sites open now.
"""
from __future__ import annotations

import asyncio
from contextlib import suppress
from http.server import BaseHTTPRequestHandler
import json
from pathlib import Path
import shutil
import socket
import socketserver
import ssl
import subprocess
import tempfile
import threading
import time
import unittest
from unittest import mock

from proxy_workbench.network import system_proxy
from proxy_workbench.unblock.ways import desync, whitelist, whitelist_relay
from proxy_workbench.unblock.diagnosis import diagnose
from proxy_workbench.unblock.servers import entry_wizard, server
from proxy_workbench.unblock.connection import runtime
from proxy_workbench.unblock.service import (
    service, auto as service_auto, programs as service_programs, reserve as service_reserve, sites as service_sites,
    ways as service_ways,
)
from proxy_workbench.unblock.diagnosis.diagnose_net import DNS
from proxy_workbench.unblock.nodes.model import Node, UnblockError
from proxy_workbench.unblock.nodes.links import parse_link
from proxy_workbench.unblock.nodes.profile import Options
from proxy_workbench.unblock.service.tools import Tool
from tests.unblock.service import test_unblock_auto as ladder, test_unblock_service as base
from tests.unblock.service.test_unblock_auto import stranger
from tests.unblock.service.test_unblock_service import link, until
from tests.unblock.ways.test_unblock_whitelist import free_port


async def quiet(wizard):
    """The watch over the entry, which would look at the real network."""
    return
    yield


def ready(data, plan):
    """The file of a wizard that is done: the entry was seen from a limited network and leads to the exit."""
    wizard = entry_wizard.Wizard(data)
    wizard._commit(
        network=dict(limited=True, code=None), identified=1, identity=dict(path='key', public='key'),
        exit=dict(options=plan.exit.options, name=plan.exit.name, source=plan.exit.source), address='87.228.101.7',
        relay=plan.to_dict(), verdict=dict(passed=True, code='passed', at=1, vantage='computer', names=[]),
        installed=dict(at=1, outside=[], warnings=[]), seen=dict(at=1, vantage='computer'),
        chain=dict(delay=50, at=1, limited_at=1), ready=1)
    assert wizard.state == 'ready', wizard.state


class Case(ladder.Case):
    def setUp(self):
        super().setUp()
        self.service.tick = .01
        for name, value in dict(LOOK_AGAIN=.04, TWICE=.02).items():
            if hasattr(service_auto, name):
                patch = mock.patch.object(service_auto, name, value)
                patch.start()
                self.addCleanup(patch.stop)

    def settle(self, seconds=0.05):
        until(lambda: self.service.auto._last is None and not self.service.auto.running
              and (self.service.auto._task is None or self.service.auto._task.done()), 20)
        if seconds:
            time.sleep(seconds)

    def reserve(self, *names):
        self.service.reserve.save([stranger(name, 1000 + index) for index, name in enumerate(names)], 1000)

    def stop(self):
        self.ok('stop')
        self.phase('stopped')

    def own_entry(self, delay=80):
        """Two servers of the person, ready in the wizard. `delay` is the answer through both."""
        near, far = (Node(name, parse_link(link(name, port, host=host)).options, 'personal')
                     for name, port, host in (('Entry', 443, '87.228.101.7'), ('Exit', 443, '198.51.100.9')))
        options = Options(mode='except', chain=(near.key, far.key), direct_domains=('vk.com',))
        test = self

        class Wizard:
            relay = 'relay'

            def connection(self):
                return (near, far), options

            async def watch(self):
                return
                yield

        def chain_delay(data, relay, **options):
            test.asked.append('entry')
            return test.delay
        self.delay = delay
        self.service.folder.mkdir(parents=True, exist_ok=True)
        (self.service.folder / 'entry.json').write_text('{}')
        self.service.wizard = Wizard()
        patch = mock.patch.object(entry_wizard, 'chain_delay', chain_delay)
        patch.start()
        self.addCleanup(patch.stop)

        class Alive:
            def __contains__(self, name):               # The exit answers only behind the entry.
                return name in test.opens or name == 'Exit' and bool(test.sessions[-1].options.chain)

        async def visits(network, sites, timeout, found=None):
            for site in sites:
                found and found(site, None)
            return dict.fromkeys(sites)
        for patch in (mock.patch.object(base.Session, 'alive', Alive()),
                      mock.patch.object(service_sites, 'visits', visits)):
            patch.start()
            self.addCleanup(patch.stop)
        self.addCleanup(self.service.close)
        return near, far


class Flapping(Case):
    def test_the_second_press_in_the_same_limited_network_uses_the_reserve_again(self):
        self.active = True
        self.reserve('Kept')
        self.opens.add('Kept')
        for _ in range(2):
            self.service.finding = None                         # An hour later, or after a restart.
            self.assertEqual(self.start(allow_public=True)['result'], dict(way='reserve'), self.steps())
            self.stop()

    def test_limits_that_begin_during_a_connection_are_seen_at_once(self):
        self.reserve('Kept')
        self.opens.add('Public')
        self.assertEqual(self.start(allow_public=True)['result'], dict(way='public'))
        self.active = True                                      # The look of the start said `open` a moment ago.
        self.opens.clear()
        self.opens.add('Kept')
        self.sessions[0].phase = 'no_node'
        until(lambda: (self.view()['current'] or {}).get('name') == 'Kept', 20)
        self.assertEqual(self.ok('state')['auto']['network'], 'limited')
        self.assertEqual(len(self.sessions), 1, 'the port and the settings of the computer stay')

    def test_what_works_is_remembered_for_each_state_of_one_network(self):
        self.reserve('Kept')
        self.bypass.add(desync.DEFAULTS[0].name)
        self.opens.add('Kept')
        self.assertEqual(self.start(allow_public=True)['result'], dict(way='without_server'))
        self.stop()
        self.active, self.service.finding = True, None
        self.assertEqual(self.start(allow_public=True)['result'], dict(way='reserve'))
        self.stop()
        self.active, self.service.finding = False, None
        self.asked.clear()
        self.assertEqual(self.start(allow_public=True)['result'], dict(way='without_server'))
        self.assertNotIn(['Kept'], self.asked)

    def test_a_step_that_cannot_work_under_limits_ends_when_they_are_seen(self):
        self.reserve('Kept')
        self.bypass.add(desync.DEFAULTS[0].name)
        self.start(allow_public=True)
        self.stop()
        self.active, self.service.finding = True, None
        self.opens.add('Kept')

        async def silent(auto, strategy, sites):
            await service_auto.asyncio.sleep(5)
            return dict.fromkeys(sites, 'site_unreachable')
        with mock.patch.object(service_auto.Auto, 'probe', silent):
            begun = time.monotonic()
            self.assertEqual(self.start(allow_public=True)['result'], dict(way='reserve'))
        self.assertLess(time.monotonic() - begun, 3)

    def test_without_an_ordinary_way_nothing_changes(self):
        self.active = True
        self.reserve('Kept')
        self.opens.add('Kept')
        self.ok('add', text=link('Mine'))
        self.assertEqual(self.start(allow_public=True)['result'], dict(way='reserve'))
        before, shown = self.view(), set()
        self.asked.clear()
        self.active = False

        def tried():
            shown.update((row['ok'], row['code']) for row in self.view()['checks'])
            return ['Mine'] in self.asked and ['Public'] in self.asked
        until(tried)
        self.assertNotIn(desync.DEFAULTS[0].name, self.asked, 'the way without a server shows who asks')
        self.settle(.06)
        tried()
        self.assertIn(['Mine'], self.asked)
        self.assertEqual({name: self.view()[name] for name in ('phase', 'current', 'code', 'checks')},
                         {name: before[name] for name in ('phase', 'current', 'code', 'checks')})
        self.assertEqual(shown, {(True, None)}, 'the page shows the present way and not the one being tried')
        self.assertNotIn('nothing_worked', self.codes())

    def test_one_open_look_is_not_enough(self):
        self.active = True
        self.reserve('Kept')
        self.opens.add('Kept')
        self.bypass.add(desync.DEFAULTS[0].name)
        self.start(allow_public=True)
        answers = iter([False])
        looks = 0

        async def flaps(network=None):
            nonlocal looks
            looks += 1
            return diagnose.WhitelistReport(next(answers, True), 'high', names=('vk.com',))
        with mock.patch.object(diagnose, 'whitelist', flaps):
            until(lambda: looks >= 3)
            self.settle(.04)
            until(lambda: self.view()['way'])       # A search that is still under way has none yet.
            self.assertEqual((self.view()['way'], self.ok('state')['auto']['network']), ('public', 'limited'))

    def test_a_key_that_works_under_limits_is_left_alone(self):
        self.ok('add', text=link('Mine'))
        self.opens.add('Mine')
        self.active = True
        self.assertEqual(self.start()['result'], dict(way='own'))
        self.active = False
        until(lambda: self.ok('state')['auto']['network'] == 'open')
        self.settle(.05)
        self.assertEqual(self.sessions[0].log, ['start'], 'every change can cut a download')

    def test_a_network_that_cannot_be_told_uses_the_reserve_every_time(self):
        async def unclear(network=None):
            return diagnose.WhitelistReport(None, 'low', names=('vk.com',))
        self.reserve('Kept')
        self.opens.add('Kept')
        with mock.patch.object(diagnose, 'whitelist', unclear):
            for _ in range(2):
                self.assertEqual(self.start(allow_public=True)['result'], dict(way='reserve'), self.steps())
                self.stop()

    def test_a_step_that_is_left_early_does_not_go_on_beside_the_next_one(self):
        self.reserve('Kept')
        self.opens.add('Public')
        self.assertEqual(self.start(allow_public=True)['result'], dict(way='public'))
        self.stop()
        self.opens.add('Kept')
        self.service.finding, ended = None, []
        public_started = threading.Event()
        public_ended = threading.Event()

        async def slow(network=None):
            await asyncio.to_thread(public_started.wait, 2)
            return diagnose.WhitelistReport(True, 'high', names=('vk.com',))

        def look(found, nodes, sites, options, stopped, want, in_order=False):
            if nodes[0].name == 'Kept':
                public_ended.wait(2)
                found.keep(nodes[0], dict.fromkeys(sites))
                ended.append('reserve')
                return nodes
            public_started.set()
            end = time.monotonic() + 5
            while not stopped() and time.monotonic() < end:
                time.sleep(.005)
            ended.append('public')
            public_ended.set()
            return []
        with mock.patch.object(diagnose, 'whitelist', slow), mock.patch.object(service_sites.Sites, '_look', look):
            self.assertEqual(self.start(allow_public=True)['result'], dict(way='reserve'))
            until(lambda: len(ended) == 2)
        self.assertEqual(ended, ['public', 'reserve'])

    def test_a_way_that_dies_during_the_look_for_a_better_one_is_replaced_at_once(self):
        self.active = True
        self.reserve('Kept', 'Spare')
        self.opens.add('Kept')
        self.ok('add', text=link('Mine'))
        self.start(allow_public=True)
        trying, real = threading.Event(), service_sites.Sites._look

        def look(found, nodes, sites, options, stopped, want, in_order=False):
            if nodes[0].name == 'Mine' and not self.active and not trying.is_set():
                trying.set()
                end = time.monotonic() + 6
                while not stopped() and time.monotonic() < end:
                    time.sleep(.01)
                return []
            return real(found, nodes, sites, options, stopped, want, in_order)
        with mock.patch.object(service_sites.Sites, '_look', look):
            self.active = False
            self.assertTrue(trying.wait(5))
            self.active = True
            self.opens.clear()
            self.opens.add('Spare')
            self.sessions[0].phase, begun = 'no_node', time.monotonic()
            until(lambda: (self.view()['current'] or {}).get('name') == 'Spare', 20)
        self.assertLess(time.monotonic() - begun, 3)

    def test_tor_with_bridges_keeps_its_time_under_limits(self):
        self.active, waited = True, []

        def tor_start(found, **options):
            begun = time.monotonic()

            async def close():
                waited.append(time.monotonic() - begun)
            found.loop.run(found.hold('tor', Tool(lambda: dict(progress=5), close)))
        with mock.patch.object(self.service, 'tor_available', return_value=True), \
                mock.patch.object(service_programs, 'tor_start', tor_start), \
                mock.patch.object(service_ways, 'LIMITED', .05), mock.patch.dict(service_auto.BUDGET, tor=1.5):
            for bridges in (None, ['bridge']):
                self.service.private.set(bridges=bridges)
                self.assertEqual(self.start()['code'], 'entry_needed')
        # A tenth of a second against one and a half: a busy machine that stops for a whole second changes nothing.
        self.assertLess(waited[0], 1.2)
        # The clock of Windows goes on in steps of 16 ms, and a timer may ring up to one step early.
        self.assertGreaterEqual(waited[1], 1.45)


class Hiding(Case):
    """While connected, a way that hides the address gives way by itself only to another one that hides it."""

    def test_a_connection_stays_when_the_reserve_cannot_be_saved(self):
        with mock.patch.object(type(self.service.reserve), 'mark', side_effect=UnblockError('storage_failed')) as mark:
            self.limited()
        self.assertTrue(mark.called)
        self.assertEqual(self.view()['phase'], 'connected')
        self.assertNotIn('stop', self.sessions[0].log)

    def limited(self, consent=True, **options):
        """Connected through the reserve, or without a consent through a Tor with bridges, in a network with limits."""
        self.active, self.service.finding = True, None
        self.service.sites.clear()
        self.bypass |= {None, desync.DEFAULTS[0].name}          # The way without a server would work all the time.
        if consent:
            self.reserve('Kept')
            self.opens.add('Kept')
            way = 'reserve'
        else:
            self.own_entry()
            way = 'own'
        self.assertEqual(self.start(allow_public=consent, **options)['result'], dict(way=way))
        self.settle(.04)
        self.asked.clear()

    def after(self, expect_off=False):
        """The limits end. What carries the traffic some time later, and whether the connection was ever cut."""
        before_off = self.codes().count('whitelist_off')
        self.active = False
        until(lambda: self.asked.count('network') >= 2)
        if expect_off:
            until(lambda: self.codes().count('whitelist_off') > before_off, 20)
        else:
            self.settle(.08)
        view = self.view()
        self.assertEqual(self.sessions[0].log.count('stop'), 0, 'there was no gap')
        self.assertNotIn('address_open', self.codes())
        self.assertNotEqual(view['way'], 'without_server')
        self.assertIsNot(view['address_hidden'], False)
        return view['current']['name']

    def test_the_limits_end_with_an_own_server(self):
        for options in ({}, dict(hide_address=True)):
            with self.subTest(**options):
                self.limited(**options)
                self.ok('add', text=link('Mine'))
                self.service.auto._own = frozenset(node.key for node in self.service.usable(False))     # Known already.
                self.opens.add('Mine')
                self.assertEqual(self.after(expect_off=True), 'Mine')
                until(lambda: 'whitelist_off' in self.codes())      # The word about it follows the change.
                self.assertIn('whitelist_off', self.codes())
                self.stop()
                self.ok('remove', ids=[self.ident('Mine')])
                self.sessions.clear()

    def test_the_limits_end_and_fresh_public_servers_take_over(self):
        for options in ({}, dict(hide_address=True)):
            with self.subTest(**options):
                self.limited(**options)
                self.opens.add('Public')
                self.assertEqual(self.after(expect_off=True), 'Public')
                self.assertEqual(self.steps()['public'], ('chosen', None))
                self.stop()
                self.opens.discard('Public')
                self.sessions.clear()

    def test_the_limits_end_and_nothing_better_hides(self):
        for options in ({}, dict(hide_address=True)):
            with self.subTest(**options):
                self.limited(**options)
                self.assertEqual(self.after(), 'Kept', 'the way without a server works, and it would show who asks')
                self.stop()
                self.sessions.clear()

    def test_the_limits_end_without_a_consent(self):
        self.limited(consent=False)
        self.opens.add('Public')
        self.after()
        self.assertEqual(self.view()['way'], 'chain')
        self.assertFalse([item for item in self.asked if item[:1] == ('collect',)], 'nobody has agreed to strangers')
        self.assertNotIn('whitelist_off', self.codes())

    def test_an_own_server_at_home_does_not_take_over(self):
        self.limited()
        self.ok('add', text=link('Near', host='192.168.1.5'))
        self.opens.add('Near')
        self.assertEqual(self.after(), 'Kept')

    def dies(self):
        self.opens.clear()
        self.sessions[-1].phase = 'no_node'

    def test_the_last_hiding_way_dies(self):
        self.opens.add('Public')
        self.bypass.add(desync.DEFAULTS[0].name)
        self.assertEqual(self.start(allow_public=True)['result'], dict(way='public'))
        self.assertFalse(self.ok('state')['auto']['address_open'])
        self.dies()
        until(lambda: self.view()['way'] == 'without_server', 20)
        until(lambda: not self.ok('state')['auto']['running'])
        steps = self.steps()
        self.assertEqual(list(steps)[-1], 'without_server')     # After every way that hides, and not before Tor.
        self.assertEqual({name: steps[name][0] for name in ('public', 'proxies', 'without_server')},
                         dict(public='failed', proxies='failed', without_server='chosen'))
        self.assertIn('address_open', self.codes())
        self.assertEqual((self.ok('state')['auto']['address_open'], self.view()['address_hidden']), (True, False))
        self.stop()
        self.assertFalse(self.ok('state')['auto']['address_open'])
        self.start(allow_public=True)                           # The same way after a press is the wish of the person.
        self.assertEqual((self.view()['way'], self.ok('state')['auto']['address_open']), ('without_server', False))

    def test_the_last_hiding_way_dies_and_the_address_has_to_stay_hidden(self):
        self.opens.add('Public')
        self.bypass |= {None, desync.DEFAULTS[0].name}
        self.assertEqual(self.start(allow_public=True, hide_address=True)['result'], dict(way='public'))
        self.dies()
        until(lambda: 'nothing_worked' in self.codes(), 20)
        self.settle(.05)
        self.assertNotEqual(self.view()['way'], 'without_server')
        self.assertNotIn('address_open', self.codes())

    def protected(self, **options):
        """Connected through `Good`, with everything ticked, and `Leaky` shows the address of the person."""
        self.exits |= {None: 'my own', 'Good': 'of Good', 'Leaky': 'my own', 'Home': 'my own'}
        self.lists = [stranger('Good', 441), stranger('Leaky', 442)]
        self.bypass |= {None, desync.DEFAULTS[0].name}
        self.opens.add('Good')
        self.assertEqual(self.start(allow_public=True, hide_address=True, kill_switch=True, system_proxy=True)['result'],
                         dict(way='public'))
        until(lambda: self.adapter.writes)
        self.adapter.writes.clear()

    def still_protected(self):
        self.assertEqual([len(self.sessions), self.sessions[0].log.count('stop')], [1, 0], 'the connection has not ended')
        self.assertEqual([write for write in self.adapter.writes if not write], [], 'the system proxy was given back')
        self.assertTrue(self.sessions[0].serving() and self.sessions[0].closes)
        self.assertNotIn('Leaky', [node.name for node in self.sessions[0].nodes])
        self.assertNotIn('Home', [node.name for node in self.sessions[0].nodes])

    def test_a_server_that_shows_the_address_does_not_end_the_protection(self):
        """The server dies, and the next one that opens the sites stands at the home of the person."""
        self.protected()
        self.opens.clear()
        self.opens.add('Leaky')
        self.service.sites.clear()
        self.sessions[-1].phase = 'no_node'
        until(lambda: 'nothing_worked' in self.codes(), 20)
        self.assertIn('Leaky', self.proved)
        self.still_protected()
        self.assertEqual(self.sessions[0].phase, 'no_node', 'nobody carries the traffic now')
        self.opens.add('Good')                                  # And the search goes on by itself.
        self.service.sites.clear()
        self.service.auto._again = time.monotonic()
        until(lambda: (self.view()['current'] or {}).get('name') == 'Good' and self.view()['phase'] == 'connected', 20)
        self.still_protected()

    def test_a_new_own_server_that_shows_the_address_does_not_take_over(self):
        self.protected()
        self.opens.add('Home')
        self.ok('add', text=link('Home', host='home.example.net'))
        until(lambda: 'Home' in self.proved, 20)
        self.settle(.06)
        self.assertEqual((self.view()['current']['name'], self.view()['address_hidden']), ('Good', True))
        self.still_protected()

    def test_the_first_lost_answer_looks_at_the_network_at_once(self):
        """The limits begin: three lost answers and the usual patience would take half a minute."""
        self.opens.add('Public')
        self.reserve('Kept')
        self.assertEqual(self.start(allow_public=True)['result'], dict(way='public'))
        lost = dict(event='probe_failed', name='Public', node=None)
        self.asked.clear()
        self.sessions[-1].on_event(lost)
        until(lambda: 'network' in self.asked)
        self.settle(.05)
        self.assertEqual((self.view()['way'], self.codes().count('looking_for_another_way')), ('public', 0))
        self.assertNotIn('probe_failed', self.codes())
        self.active = True
        self.opens.clear()
        self.opens.add('Kept')
        with mock.patch.object(service_auto, 'PATIENCE', 60):       # Only what the look says counts here.
            self.sessions[-1].on_event(lost)
            until(lambda: self.steps()['reserve'][0] == 'chosen', 10)
        self.assertEqual(self.view()['current']['name'], 'Kept')

    def unknown_country(self, limits=True):
        """Only approved sites open, and the app does not know which: every site that it asks stays silent."""
        async def whitelist(network=None):
            self.asked.append('network')
            return diagnose.WhitelistReport(None if limits else False, 'low', names=())
        patch = mock.patch.object(diagnose, 'whitelist', whitelist)
        patch.start()
        self.addCleanup(patch.stop)
        return patch

    def test_the_reserve_is_tried_where_the_approved_sites_are_not_known(self):
        patch = self.unknown_country()
        self.reserve('Kept')
        self.opens.add('Kept')
        self.assertEqual(self.start(allow_public=True)['result'], dict(way='reserve'))
        names = [item for item in self.asked if type(item) is list]
        self.assertEqual(names, [['Kept']], 'before the ways that need an open network')
        patch.stop()
        self.active = False                                     # The limits end, and the way back is the same.
        self.opens.add('Public')
        until(lambda: (self.view()['current'] or {}).get('name') == 'Public', 30)
        until(lambda: 'whitelist_off' in self.codes(), 30)     # a busy Windows machine needs its time

    def test_a_dead_network_still_says_so(self):
        self.unknown_country()
        self.reserve('Kept')
        row = self.start(allow_public=True)
        self.assertEqual((row['code'], row['reason']), ('nothing_worked', 'offline'))
        self.assertEqual(self.steps()['reserve'][0], 'failed')
        self.stop()
        self.service.reserve.path.unlink()
        row = self.start(allow_public=True)
        self.assertEqual((row['reason'], self.steps()['reserve']), ('offline', ('failed', 'reserve_empty')))

    def test_the_check_does_not_call_an_unknown_country_offline(self):
        self.unknown_country()
        for country, code in ((None, 'whitelist_unclear'), ('TM', 'whitelist_unclear'), ('RU', 'offline')):
            with mock.patch.object(diagnose, 'whitelist', mock.AsyncMock(
                    return_value=diagnose.WhitelistReport(None, 'low', names=()))):
                self.assertEqual(self.job('whitelist.check', **({} if country is None else dict(country=country)))['code'],
                                 code, country)

    def test_a_dead_way_without_a_server_is_replaced_in_the_ordinary_order(self):
        self.bypass.add(desync.DEFAULTS[0].name)
        self.start()
        self.service.auto.lost()
        until(lambda: 'looking_for_another_way' in self.codes())
        until(lambda: not self.ok('state')['auto']['running'])
        self.assertEqual((self.view()['way'], list(self.steps())), ('without_server', list(service_auto.WAYS)))
        self.assertNotIn('address_open', self.codes())          # The sites have seen the address before, too.


class Bypass(Case):
    def test_programs_that_get_nothing_through_the_bypass_cause_a_look_at_once(self):
        self.bypass.add(desync.DEFAULTS[0].name)
        self.reserve('Kept')
        self.assertEqual(self.start(allow_public=True)['result'], dict(way='without_server'))
        count = dict(self.service.connection._helper[0].state(), total=4, bytes_down=900)
        opened = [True]

        async def visits(network, sites, timeout, found=None):
            row = dict.fromkeys(sites, None if opened[0] else 'site_unreachable')
            for site, code in row.items():
                found and found(site, code)
            return row
        with mock.patch.object(service_sites, 'visits', visits), mock.patch.object(service_auto, 'SILENCE', .06), \
                mock.patch.object(desync.Proxy, 'state', lambda proxy: dict(count)):
            time.sleep(.15)
            count.update(total=5)                               # One request without an answer proves nothing.
            time.sleep(.15)
            self.assertNotIn('looking_for_another_way', self.codes())
            self.active, opened[0] = True, False
            self.bypass.clear()
            self.opens.add('Kept')
            count.update(total=9)
            until(lambda: self.view()['way'] == 'public', 20)
        self.assertEqual(self.ok('state')['auto']['network'], 'limited')


class ReserveOrder(Case):
    def likely(self, *rows):
        lists = whitelist.Lists([
            whitelist.Source('phone', 'subnets', 'sim', '2026-12-01', ('5.8.0.0/24',)),
            whitelist.Source('people', 'subnets', 'community', '2026-12-01', ('5.9.0.0/24', '5.9.1.0/24')),
            whitelist.Source('names', 'names', 'sim', '2026-12-01', ('vk.com',))])
        nodes = [Node.build(dict(type='vless', server=server, port=port, uuid='u', tls=True, servername=name), label)
                 for label, server, port, name in rows]
        with mock.patch.object(whitelist, 'Lists', return_value=lists):
            found, approved = service_reserve._likely(nodes)
        return [node.name for node in found], len(approved)

    def test_evidence_first_then_one_of_each_subnet(self):
        self.assertEqual(self.likely(
            ('unknown', '1.1.1.1', 443, 'vk.com'), ('people', '5.9.0.1', 443, 'vk.com'),
            ('people again', '5.9.0.2', 443, 'vk.com'), ('phone', '5.8.0.1', 443, 'a.com'),
            ('phone again', '5.8.0.2', 443, 'a.com'), ('best', '5.8.0.3', 443, 'vk.com'),
            ('neighbour', '5.9.1.1', 8443, 'a.com')),
            (['best', 'people', 'neighbour', 'phone', 'people again', 'phone again', 'unknown'], 6))

    def test_a_server_name_becomes_an_address_while_the_network_is_open(self):
        class Resolver:
            async def resolve(self, name):
                if name != 'known.example.org':
                    raise UnblockError('dns_not_found')
                return ('2001:4860:4860::8888', '8.8.8.8')

            async def close(self):
                pass
        rows = [Node.build(dict(type='vless', server=server, port=443, uuid='u', tls=True, network='ws'), server)
                for server in ('known.example.org', 'lost.example.org', '8.8.4.4')]
        found = asyncio.run(service_reserve._pinned(rows, Resolver()))
        self.assertEqual([node.server for node in found], ['8.8.8.8', 'lost.example.org', '8.8.4.4'])
        self.assertEqual((found[0].sni, found[0].options['ws-opts']['headers'], found[0].source),
                         ('known.example.org', {'Host': 'known.example.org'}, rows[0].source))


class ReserveFile(Case):
    def test_a_moment_in_which_the_file_cannot_be_read_does_not_empty_the_reserve(self):
        """Windows refuses to open a file while it is being replaced. The page asks for the state in that very moment."""
        self.reserve('Kept', 'Spare')
        reserve, ident = self.service.reserve, stranger('Kept', 1000).key[:16]
        self.assertEqual(len(reserve.nodes()), 2)
        reserve.save(reserve.nodes(), 2000)
        with mock.patch.object(Path, 'read_bytes', side_effect=PermissionError):
            self.assertEqual(len(reserve.nodes()), 2, 'the last ones that were read')
        self.assertEqual((len(reserve.nodes()), reserve.view()['checked_at']), (2, 2000), 'read anew as soon as it can be')
        reserve.mark(ident)
        self.assertEqual(len(json.loads(reserve.path.read_text('utf-8'))['nodes']), 2, 'and nothing of it is lost')

    def test_a_reserve_that_cannot_be_read_is_not_written_over(self):
        self.reserve('Kept', 'Spare')
        saved = self.service.reserve.path.read_bytes()
        fresh = type(self.service.reserve)(self.service)        # A new process, and its first look is refused.
        with mock.patch.object(Path, 'read_bytes', side_effect=PermissionError):
            self.assertEqual(fresh.nodes(), [])
            for change in (lambda: fresh.mark(stranger('Kept', 1000).key[:16]), lambda: fresh.merge([stranger('New', 1001)], 3000),
                           lambda: fresh.save([], 3000)):
                with self.assertRaises(UnblockError):
                    change()
        self.assertEqual(self.service.reserve.path.read_bytes(), saved)
        self.assertEqual(len(fresh.nodes()), 2)


class OwnEntry(Case):
    def test_one_button_uses_the_two_servers_of_the_person(self):
        near, far = self.own_entry()
        self.active = True
        self.assertEqual(self.start()['result'], dict(way='own'), self.steps())
        view = self.view()
        self.assertEqual((view['way'], view['phase']), ('chain', 'connected'))
        self.assertEqual(list(self.sessions[0].options.chain), [near.key[:16], far.key[:16]])
        self.assertEqual((self.sessions[0].options.mode, list(self.sessions[0].options.direct_domains)),
                         ('except', ['vk.com']))

    def test_in_an_open_network_one_server_is_enough(self):
        self.own_entry()
        self.ok('add', text=link('Mine'))
        self.opens.add('Mine')
        self.assertEqual(self.start()['result'], dict(way='own'))
        self.assertEqual(self.view()['way'], 'key')

    def test_a_dead_entry_leads_to_the_reserve(self):
        self.own_entry(delay=None)
        self.active = True
        self.reserve('Kept')
        self.opens.add('Kept')
        self.assertEqual(self.start(allow_public=True)['result'], dict(way='reserve'))

    def test_to_hide_the_address_no_site_goes_around_the_entry(self):
        self.own_entry()
        self.active = True
        self.assertEqual(self.start(hide_address=True)['result'], dict(way='own'))
        self.assertEqual((self.sessions[0].options.mode, list(self.sessions[0].options.direct_domains)), ('all', []))

    def test_a_pair_that_is_not_needed_stays_out_of_the_list(self):
        self.own_entry()
        self.ok('add', text=link('Mine'))
        self.opens.add('Mine')
        real = service_sites.Sites._look

        def look(*args, **options):
            time.sleep(.15)                                     # The pair answers first.
            return real(*args, **options)
        with mock.patch.object(service_sites.Sites, '_look', look):
            self.assertEqual(self.start()['result'], dict(way='own'))
        self.settle(.05)
        self.assertIn('entry', self.asked)
        self.assertEqual([node['name'] for node in self.ok('state')['nodes']], ['Mine'])
        self.assertEqual(self.sessions[0].log, ['start'])

    def test_a_key_follows_a_pair_behind_which_the_sites_stay_closed(self):
        self.own_entry()
        self.ok('add', text=link('Mine'))
        self.opens.add('Mine')
        self.active = True

        async def visits(network, sites, timeout, found=None):
            return dict.fromkeys(sites, 'site_refused' if self.sessions[-1].options.chain else None)
        with mock.patch.object(service_sites, 'visits', visits):
            self.assertEqual(self.start()['result'], dict(way='own'), self.steps())
            self.assertEqual(self.view()['way'], 'key')

    def test_a_new_pair_takes_over_from_the_reserve(self):
        self.active = True
        self.reserve('Kept')
        self.opens.add('Kept')
        self.assertEqual(self.start(allow_public=True)['result'], dict(way='reserve'))
        self.service.save_nodes(self.own_entry())               # What the last button of the wizard does.
        until(lambda: self.view()['way'] == 'chain')

    def test_in_an_open_network_a_dead_new_key_does_not_bring_the_pair(self):
        self.own_entry(delay=None)
        self.opens.add('Public')
        self.assertEqual(self.start(allow_public=True)['result'], dict(way='public'))
        self.delay = 80
        self.asked.clear()
        self.ok('add', text=link('Dead'))
        until(lambda: any('Dead' in item for item in self.asked if type(item) is list))
        self.settle(.06)
        self.assertEqual(self.view()['way'], 'public')

    def test_the_saved_state_of_the_wizard_is_enough(self):
        """The real wizard and its file, as a new process of the application finds them."""
        self.own_entry()
        self.service.wizard = None
        plan = whitelist_relay.relay_plan('87.228.101.7', parse_link(link('Exit', 443, host='45.76.10.20')),
                                          port=443, sni='max.ru')
        (self.service.folder / 'entry.json').unlink()
        ready(self.data, plan)
        self.active = True
        with mock.patch.object(entry_wizard.Wizard, 'watch', quiet):
            self.assertEqual(self.start()['result'], dict(way='own'), self.steps())
        self.assertEqual(self.view()['way'], 'chain')
        self.assertEqual([node.server for node in self.sessions[0].nodes], ['87.228.101.7', '45.76.10.20'])

    def test_it_returns_to_the_key_and_comes_back(self):
        self.own_entry()
        self.ok('add', text=link('Mine'))
        self.active = True
        self.assertEqual(self.start()['result'], dict(way='own'))
        self.assertEqual(self.view()['way'], 'chain')
        self.assertIn('entry', self.service.tools)
        self.opens.add('Mine')
        self.active = False
        until(lambda: self.view()['way'] == 'key', 20)
        until(lambda: 'entry' not in self.service.tools)        # Nobody looks after an entry that is not in use.
        self.active = True
        self.opens.clear()
        self.sessions[0].phase = 'no_node'
        until(lambda: self.view()['way'] == 'chain', 20)
        self.assertEqual(self.sessions[0].log.count('stop'), 0)


class Operator:
    """A mobile network on loopback: a resolver, and a door for every address that reads the first bytes.

    Under limits a closed door takes the connection and stays silent, also for one that was open before. `names`
    adds the second filter: an approved address then answers to approved TLS names only.
    """
    NAMES = ('ya.ru', 'vk.com', 'max.ru')

    def __init__(self, test):
        self.limited = self.names = False
        self.first = []                                 # What the filter has read: (approved address, bytes).
        self._test = test

    def passes(self, approved, first):
        return not self.limited or approved and (not self.names or any(name.encode() in first for name in self.NAMES))

    def door(self, target, approved):
        operator = self

        class Handler(socketserver.BaseRequestHandler):
            def handle(self):
                with suppress(OSError), socket.create_connection(('127.0.0.1', target), 5) as far:
                    self.request.settimeout(30)
                    first = self.request.recv(65536)
                    operator.first.append((approved, first))
                    back = threading.Thread(target=self.copy, args=(far, self.request, first), daemon=True)
                    back.start()
                    self.copy(self.request, far, first, first)
                    back.join(1)

            def copy(self, source, sink, first, data=b''):
                with suppress(OSError):
                    while data or (data := source.recv(65536)):
                        while not operator.passes(approved, first):
                            time.sleep(.05)             # Lost in the network: neither an answer nor an end.
                        sink.sendall(data)
                        data = b''
                    sink.shutdown(socket.SHUT_WR)
        return self._test.serve(Handler)


@unittest.skipUnless(base.LIVE, 'PROXY_WORKBENCH_TEST_CORE_DATA is not set')
class LiveTests(unittest.TestCase):
    """The real service, core and look at the network behind an imitated operator with an approved list.

    Real here: both servers of the pair, Reality, the entry that dials only the exit, the greetings and what the
    filter reads of them. Not real: which addresses and names an operator approves today. Only a phone there knows.
    """

    def serve(self, handler, context=None):
        class Server(socketserver.ThreadingTCPServer):
            daemon_threads, request_queue_size = True, 64
        found = Server(('127.0.0.1', 0), handler)
        if context:
            found.socket = context.wrap_socket(found.socket, server_side=True, do_handshake_on_connect=False)
        threading.Thread(target=found.serve_forever, args=(.02,), daemon=True).start()
        self.addCleanup(found.server_close)
        self.addCleanup(found.shutdown)
        return found.server_address[1]

    def setUp(self):
        from proxy_workbench.vpn.distribution import resolve_pinned
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory(ignore_cleanup_errors=True))).resolve()
        self.binary = str(resolve_pinned(Path(base.LIVE))[0])
        self.data = self.folder / 'data'
        shutil.copytree(Path(base.LIVE) / 'vpn-core', self.data / 'vpn-core')
        roots, contexts = [], {}
        for name in (*Operator.NAMES, *diagnose.CONTROL[:3], 'target.test'):
            text, key = server._certificate(name, time.time())
            (self.folder / name).write_text(text + key)
            contexts[name] = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            contexts[name].load_cert_chain(self.folder / name)
            contexts[name].set_alpn_protocols(['h2', 'http/1.1'])
            roots.append(text)

        def chosen(connection, name, _):
            connection.context = contexts.get(name, contexts['target.test'])
        contexts['target.test'].sni_callback = chosen
        self.roots = '\n'.join(roots)

        class Page(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_GET(self):
                body = b'' if self.path == '/generate_204' else b'x' * 90000
                self.send_response(200 if body else 204)
                self.send_header('Content-Length', str(len(body)))
                self.end_headers()
                if self.command == 'GET':
                    self.wfile.write(body)
            do_HEAD = do_GET
        plain, self.web = self.serve(Page), self.serve(Page, contexts['target.test'])
        self.operator = operator = Operator(self)
        doors = {True: operator.door(self.web, True), False: operator.door(self.web, False)}
        trust, web = ssl.create_default_context(cadata=self.roots), self.web

        class Air(service_sites.Witness):
            def _route(self, ip):
                return True

            def _context(self, kind):
                return trust

            def _address(self, ip, port):
                return '127.0.0.1', doors[ip.startswith('5.255.')]

            async def system_dns(self, host, *, timeout=5.0):
                near = host in Operator.NAMES
                if operator.limited and not near:
                    return DNS('timeout')               # The resolver of the operator knows approved names only.
                return DNS('ok', (f'{"5.255.255" if near else "93.184.216"}.{1 + sum(host.encode()) % 200}',))

        class Through(service_sites.Through):
            def _context(self, kind):
                return trust

            async def _open(self, ip, port, timeout):
                return await super()._open(ip, web, timeout)

        async def nobody(*args, **options):
            return None

        async def closed(auto, strategy, sites):
            return dict.fromkeys(sites, 'site_unreachable')
        for patch in (mock.patch.object(service_sites, 'Witness', Air), mock.patch.object(service_auto, 'TWICE', .5),
                      mock.patch.object(service_sites.Sites, 'network', Through),
                      mock.patch.object(service_auto, 'LOOK_AGAIN', 1.0), mock.patch.object(service_auto, 'PATIENCE', 1.0),
                      mock.patch.object(service_auto, 'exit_address', nobody),
                      mock.patch.object(service_auto.Auto, 'probe', closed)):
            patch.start()
            self.addCleanup(patch.stop)
        self.pair()
        self.service = service.Service(
            self.data, extra=dict(test_url=f'http://target.test:{plain}/generate_204'),
            timing=runtime.Timing(probe=.5, retry=.1, timeout=2),
            manager=runtime._Manager(None, self.data / 'system-proxy', system_proxy.MacOS, base.Adapter()))
        self.addCleanup(self.service.close)
        for patch in (mock.patch.object(whitelist_relay, '_check'),     # It refuses the addresses of this test.
                      mock.patch.object(entry_wizard.Wizard, 'watch', quiet)):
            patch.start()
            self.addCleanup(patch.stop)
        ready(self.data, self.relay)            # The service reads the pair from the file of the real wizard.

    def core(self, name, config, port):
        config['listeners'] = config['listeners'][:1]
        config['listeners'][0].update(listen='127.0.0.1', port=port)
        config['listeners'][0]['reality-config']['dest'] = f'127.0.0.1:{self.web}'
        folder = self.folder / name
        folder.mkdir()
        (folder / 'config.yaml').write_text(json.dumps(config))
        process = subprocess.Popen([self.binary, '-d', str(folder)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.addCleanup(process.wait, 10)
        self.addCleanup(process.kill)

        def ready():
            with socket.socket() as probe:
                return probe.connect_ex(('127.0.0.1', port)) == 0
        until(ready)

    def pair(self):
        """The exit abroad, the entry at an approved address, and a key that leads to the exit without the entry."""
        far, near = free_port(), free_port()
        exit_ = server.create_plan('127.0.0.1', port=far, cover='github.com', hysteria=False)
        config = json.loads(server.render_server(exit_)['config.yaml'])
        self.core('exit', dict(config, rules=['MATCH,DIRECT'], hosts={'target.test': '127.0.0.1'}), far)
        last = server.client_nodes(exit_)[0]
        door = self.operator.door(near, True)
        entry = server.create_plan('127.0.0.1', port=door, cover='max.ru', hysteria=False)
        # Only the entry knows where the exit is: from the phone it is closed under limits.
        self.relay = whitelist_relay.RelayPlan('reality', '127.0.0.1', door, last.replace(server='exit.test'), entry)
        config = next(item.data for item in whitelist_relay.render(self.relay) if item.path == whitelist_relay.CONFIG)
        self.core('entry', dict(json.loads(config), hosts={'exit.test': '127.0.0.1'}), near)
        self.key = last.replace(port=self.operator.door(far, False))

    def act(self, action, **fields):
        reply = self.service.act({'action': action, **fields})
        self.assertTrue(reply['ok'], reply)
        return reply

    def view(self):
        return self.act('state')['session']

    def connect(self):
        ident = self.act('auto.start', must_open=['target.test'], system_proxy=False)['job']
        ident = ident['id'] if type(ident) is dict else ident
        rows = []

        def done():
            rows[:] = [row for row in self.act('state')['jobs'] if row['id'] == ident]
            return rows and rows[0]['state'] != 'running'
        until(done, 60)
        return rows[0]

    def page(self, timeout=3):
        """A page as a browser asks for it, through the local port."""
        try:
            with socket.create_connection(('127.0.0.1', self.view()['port']), timeout) as raw:
                raw.sendall(f'CONNECT target.test:{self.web} HTTP/1.1\r\nHost: target.test\r\n\r\n'.encode())
                if b' 200 ' not in raw.recv(4096):
                    return 0
                with ssl.create_default_context(cadata=self.roots).wrap_socket(raw, server_hostname='target.test') as page:
                    page.sendall(b'GET / HTTP/1.0\r\nHost: target.test\r\n\r\n')
                    size = 0
                    while part := page.recv(65536):
                        size += len(part)
                    return size
        except OSError:
            return 0

    def test_the_look_tells_the_states_apart_by_real_greetings(self):
        def look():
            return asyncio.run(diagnose.whitelist(service_sites.Witness()))
        self.assertIs(look().active, False)
        self.operator.limited = True
        found = look()
        self.assertEqual((found.active, found.confidence, found.name_passes, found.address_passes),
                         (True, 'high', False, True))
        self.operator.names = True
        self.assertEqual((look().active, look().address_passes), (True, False))

    def test_the_limits_begin_and_end_during_a_connection(self):
        self.service.save_nodes([self.key])
        self.assertEqual(self.connect()['result'], dict(way='own'))
        self.assertEqual(self.view()['way'], 'key', 'in an open network one server is enough')
        self.assertGreater(self.page(), 90000)
        self.operator.limited = self.operator.names = True
        begun = time.monotonic()
        self.assertEqual(self.page(), 0, 'the filter closes what was open')
        until(lambda: self.view()['way'] == 'chain' and self.page() > 90000, 60)
        lost = time.monotonic() - begun
        port = self.view()['port']
        self.assertTrue(any(approved and b'max.ru' in first for approved, first in self.operator.first))
        self.assertFalse(any(b'target.test' in first for _, first in self.operator.first), 'the operator reads no site')
        self.operator.limited = False
        opened, cut, left, end = [time.monotonic()], 0, 5, time.monotonic() + 40
        while left and time.monotonic() < end:
            left -= self.view()['way'] == 'key'                 # A few more after the change.
            if self.page() > 90000:
                opened.append(time.monotonic())
            else:
                cut += 1
        self.assertEqual((self.view()['way'], self.view()['port']), ('key', port))
        pause = max(after - before for before, after in zip(opened, opened[1:], strict=False))
        print(f'\nlimits began: a page again after {lost:.1f} s; limits ended: {len(opened)} pages, cut: {cut}, '
              f'longest pause: {pause:.2f} s')
        # The core ends what is open at the moment of the change, and for some milliseconds new connections too.
        # So the time without a page counts here: how many fail in it depends on how fast they are asked for.
        # It is well under a second on a free computer, and a busy one has needed almost three.
        self.assertLess(pause, 6)

    def test_a_dead_entry_says_what_is_missing(self):
        self.operator.limited = self.operator.names = True
        self.operator.NAMES = ('ya.ru', 'vk.com')               # The name of the entry has left the list.
        with mock.patch.dict(service_auto.BUDGET, own=5.0):
            self.assertEqual(self.connect()['code'], 'entry_needed')
        self.assertFalse(self.view()['running'])


if __name__ == '__main__':
    unittest.main()
