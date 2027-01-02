"""A pause of some minutes, the end after an hour, the server from before and the last countries.

The computer is the imitated one of `test_unblock_service`: a real switch of the system proxy over an adapter in a
folder, and a session that asks the real rule. The clock of the computer is a number of the test. What the core does with
a paused document is in `ProfileTests`, and `packaging/native_checks` looks at it on real systems.
"""
from __future__ import annotations

import asyncio
from dataclasses import replace
import json
import threading
import time
from types import SimpleNamespace
from unittest import mock

from proxy_workbench.unblock.connection import controller
from proxy_workbench.unblock.nodes import profile
from proxy_workbench.unblock.nodes.links import parse_link
from proxy_workbench.unblock.nodes.model import CLOSED, UnblockError
from proxy_workbench.unblock.service import countries as service_countries
from proxy_workbench.unblock.service.controls import pause as service_pause, previous as service_previous
from proxy_workbench.unblock.service.strange import Place
from tests.unblock.service.test_unblock_service import Case, Session, link, until


class Desk(Case):
    def setUp(self):
        self.now = 1_800_000_000.0
        super().setUp()

    def make(self, **options):
        found = super().make(**options)
        found.application, found.returns = SimpleNamespace(language=lambda: 'en'), (0, .1)
        found.language, found.network = lambda: 'en', lambda: 'home'     # A machine that only tests may have no network.
        found.pause._wall = lambda: self.now
        return found

    def state(self):
        return self.ok('state')

    def paused(self):
        return self.state()['session']['phase'] == 'paused'

    def direct(self):
        """Whether the document of the core sends everything directly."""
        return self.sessions[-1].loaded.paused

    def rest(self, minutes=15, **fields):
        self.ok('pause.start', minutes=minutes, **fields)
        return self.phase('paused')


class PauseTests(Desk):
    def test_sites_go_directly_inside_the_same_session_and_the_same_server_takes_over(self):
        before = self.connect('One', 'Two', system_proxy=True)
        settings = dict(until(lambda: self.adapter.fields))
        self.assertEqual(self.state()['pause'], dict(kind=None, until=None, can=True, asks=False, shared=False))
        view = self.rest()
        self.assertEqual((view['running'], view['sites'], view['way'], view['address_hidden']), (True, 'direct', None, None))
        self.assertEqual(self.state()['pause'], dict(kind='pause', until=int(self.now) + 900, can=True, asks=False, shared=False))
        self.assertTrue(self.direct())
        self.assertEqual(self.adapter.fields, settings, 'the browser keeps its port, and the port sends it directly')
        self.assertTrue(self.sessions[-1].serving())
        self.now += 899
        time.sleep(.1)
        self.assertTrue(self.paused())
        self.now += 2
        view = self.phase('connected')
        self.assertFalse(self.direct())
        self.assertEqual((len(self.sessions), view['current']['id'], view['sites']), (1, before['current']['id'], 'connection'))
        self.assertNotIn('stop', self.sessions[-1].log)
        self.assertEqual(self.state()['pause']['kind'], None)
        until(lambda: self.service.private.get('pause') is None)
        self.assertEqual([code for code in self.codes() if code in ('paused', 'pause_over')], ['paused', 'pause_over'])

    def test_the_end_comes_by_the_clock_even_when_nobody_ticks(self):
        self.connect('One')
        self.rest(5)
        with mock.patch.object(type(self.service.pause), 'tick', mock.AsyncMock(return_value=True)):
            self.now += 301
            self.assertFalse(self.direct())
            self.assertFalse(self.service.promise.paused)

    def test_only_the_three_lengths_and_only_a_connection(self):
        self.assertEqual(self.act('pause.start', minutes=15)['code'], 'not_running')
        self.assertFalse(self.state()['pause']['can'])
        self.connect('One')
        for minutes in (0, -5, 1, 61, 100000):
            self.assertEqual(self.act('pause.start', minutes=minutes)['code'], 'invalid_minutes')
        self.assertEqual(self.act('pause.start', minutes='15')['code'], 'invalid_request')
        self.assertFalse(self.paused())
        self.service.connection.settings = {**self.service.connection.settings, 'listen': dict(port=1, password='x')}
        self.assertEqual(self.act('pause.start', minutes=15)['code'], 'not_running', 'other devices use this one')
        self.assertTrue(self.state()['pause']['shared'], 'the page says why')
        self.service.connection.settings = {**self.service.connection.settings, 'listen': None}
        self.assertTrue(self.state()['pause']['can'])
        with mock.patch.dict(self.service.tools, winhot=SimpleNamespace(view=dict, refresh=None, node=None, way=None)):
            self.assertEqual((self.service.pause.possible(), self.service.pause.shared()), (False, True), 'a pause would end the hotspot')

    def test_back_at_once_and_another_length(self):
        self.connect('One')
        self.rest(5)
        self.ok('pause.start', minutes=60)
        self.assertEqual(self.state()['pause']['until'], int(self.now) + 3600)
        self.ok('pause.resume')
        self.phase('connected')
        self.assertFalse(self.direct())
        self.ok('pause.resume')                 # Nothing is on any more.

    def test_whoever_wants_to_stay_hidden_is_asked_first(self):
        for wish in (dict(hide_address=True), dict(kill_switch=True)):
            with self.subTest(wish=wish):
                self.connect('One', **wish)
                self.assertTrue(self.state()['pause']['asks'])
                self.assertEqual(self.act('pause.start', minutes=15)['code'], 'shows_address')
                self.assertFalse(self.paused())
                self.assertFalse(self.direct())
                self.rest(agree=True)
                self.assertTrue(self.direct())
                self.now += 901
                self.phase('connected')
                self.assertFalse(self.direct())
                self.assertEqual(self.sessions[-1].loaded.mode, 'all')
                self.ok('stop')
                self.phase('stopped')
                self.ok('save_options', hide_address=False, kill_switch=False)

    def test_the_whole_computer_alone_is_no_promise(self):
        """The lock of the card belongs to the card, see `Promise.options`. It opens for the pause and closes again."""
        self.connect('One', device=True)
        self.assertFalse(self.state()['pause']['asks'])
        self.assertTrue(self.sessions[-1].closes)
        self.rest()
        self.assertFalse(self.sessions[-1].closes)
        self.assertEqual((len(self.sessions), self.view()['sites']), (1, 'direct'))
        self.ok('pause.resume')
        self.phase('connected')
        self.assertTrue(self.sessions[-1].closes)
        self.assertEqual(len(self.sessions), 1, 'no second password')

    def test_a_protection_that_is_chosen_during_the_pause_counts_at_once(self):
        self.connect('One')
        self.rest()
        self.ok('save_options', tell_lost=False)
        self.assertTrue(self.paused())
        self.ok('save_options', hide_address=True)
        self.phase('connected')
        self.assertFalse(self.direct())
        self.rest(agree=True)
        self.ok('save_options', country='')     # The same wish as before.
        self.assertTrue(self.paused())
        self.ok('save_options', kill_switch=True)
        until(lambda: not self.direct())

    def test_a_server_that_is_dead_after_the_pause_does_not_open_the_internet(self):
        self.connect('One', system_proxy=True, hide_address=True)
        self.rest(agree=True)
        Session.alive = set()
        self.sessions[-1].look()
        time.sleep(.1)
        self.assertTrue(self.paused())
        self.now += 901
        self.assertEqual(self.phase('blocked')['sites'], 'closed')
        self.assertFalse(self.direct())

    def test_disconnect_and_connect_end_it(self):
        self.connect('One')
        self.rest()
        self.ok('stop')
        self.phase('stopped')
        self.now += 901
        time.sleep(.1)
        self.assertEqual(self.phase('stopped')['running'], False)
        self.ok('start')
        self.phase('connected')
        self.rest()
        self.ok('start')
        self.phase('connected')
        self.assertFalse(self.direct())

    def test_another_server_ends_it(self):
        self.connect('One', 'Two')
        self.rest()
        self.ok('select', id=self.ident('Two'))
        until(lambda: self.view()['current'] and self.view()['current']['name'] == 'Two')
        self.assertEqual(self.phase('connected')['current']['name'], 'Two')

    def test_nothing_is_measured_meanwhile(self):
        self.connect('One')
        self.rest()
        asked = []
        for part in ('truth', 'auto', 'exits', 'guard', 'sites', 'pins', 'first_way', 'proxies', 'many'):
            self.enterContext(mock.patch.object(type(getattr(self.service, part)), 'tick', lambda *_, part=part: asked.append(part)))
        time.sleep(.3)                          # A round that began before the pause may still be at its end.
        asked.clear()
        time.sleep(.2)
        self.assertTrue(self.paused())
        self.assertEqual(asked, [])

    def test_lists_are_not_downloaded_past_a_hidden_address(self):
        self.connect('One', hide_address=True)
        self.rest(agree=True)
        fetch = self.service.fetch()
        with self.assertRaises(UnblockError) as caught:
            self.service.loop.run(fetch('https://lists.example/one'), 5)
        self.assertEqual(caught.exception.code, 'download_failed')

    def test_a_clock_that_was_turned_back_ends_the_pause(self):
        self.connect('One')
        self.rest()
        self.now -= 25 * 3600
        self.phase('connected')
        self.assertFalse(self.direct())

    def test_five_minutes_do_not_become_hours_when_the_clock_is_set_right(self):
        self.connect('One')
        self.rest(5)
        self.now -= 45                          # Some seconds are usual and change nothing.
        time.sleep(.1)
        self.assertTrue(self.paused())
        self.now -= 3 * 3600
        self.phase('connected')
        self.assertFalse(self.direct())

    def test_a_longer_pause_still_knows_the_way_back(self):
        self.connect('One')
        self.service.private.set(resume=dict(action='start', only='own', loyal=True))
        self.rest(5)
        self.sessions[-1].phase = 'off'
        until(lambda: self.service.connection.session is None)
        self.ok('pause.start', minutes=60)
        self.assertEqual(self.service.pause._record['way'], dict(action='start', only='own', loyal=True))

    def test_a_press_and_the_clock_end_it_once(self):
        self.connect('One')
        self.rest()
        pause, keep, came = self.service.pause, self.service.pause._keep, []

        def slow(record):                       # The second one comes while the first is still at its work.
            time.sleep(.05)
            keep(record)
        with mock.patch.object(pause, '_keep', slow), mock.patch.object(pause, 'tick', mock.AsyncMock(return_value=True)), \
                mock.patch.object(self.service, 'event', lambda code, *_, **more: came.append(code)):
            threads = [threading.Thread(target=pause._over) for _ in range(2)]
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join()
        self.assertEqual(came.count('pause_over'), 1)

    def test_the_core_ends_during_the_pause_and_the_connection_comes_back(self):
        self.connect('One', system_proxy=True)
        self.rest()
        self.sessions[-1].phase = 'off'         # The process of the administrator is gone, for example.
        until(lambda: self.service.connection.session is None)
        self.assertTrue(self.paused())
        self.assertFalse(self.adapter.fields, 'the computer has its own settings again')
        self.now += 901
        self.phase('connected')
        self.assertEqual(len(self.sessions), 2)

    def test_a_notice_tells_that_the_vpn_is_back_or_not(self):
        self.connect('One')
        self.service.notices._page = None
        self.rest()
        self.service.notices._page = None
        self.now += 901
        until(lambda: 'noticePauseOver' in self.truths.asked)
        with mock.patch.object(service_pause, 'SOON', 0.0):
            self.rest()
            self.service.notices._page = None
            Session.alive = set()
            self.sessions[-1].look()
            self.now += 901
            until(lambda: 'noticePauseFailed' in self.truths.asked)


class RestartTests(Desk):
    def again(self):
        self.service.close()
        self.service = self.make()
        self.service.open()

    def test_the_pause_goes_on_after_a_restart_and_the_connection_comes_back_at_its_end(self):
        for wish in ({}, dict(hide_address=True)):
            with self.subTest(wish=wish):
                self.connect('One', system_proxy=True, **wish)
                self.rest(60, agree=True)
                self.again()
                self.assertTrue(self.service.waiting())
                self.assertEqual(self.phase('paused')['sites'], 'direct')
                state = self.state()
                self.assertEqual((state['restoring'], state['returning'], state['pause']['until']), (False, False, int(self.now) + 3600))
                self.assertFalse(self.adapter.fields)
                count = len(self.sessions)
                self.now += 3601
                self.phase('connected')
                self.assertEqual(len(self.sessions), count + 1)
                until(lambda: self.adapter.fields)
                self.ok('stop')
                self.phase('stopped')

    def test_a_pause_that_ended_while_the_computer_was_off(self):
        self.connect('One', system_proxy=True)
        self.rest(5)
        self.service.close()
        self.now += 3600
        self.service = self.make()
        self.service.open()
        self.phase('connected')

    def test_the_core_has_ended_before_the_restart(self):
        self.connect('One')
        self.rest(60)
        self.sessions[-1].phase = 'off'
        until(lambda: self.service.connection.session is None)
        self.assertIsNone(self.service.private.get('resume'))
        self.again()
        self.phase('paused')
        self.now += 3601
        self.phase('connected')

    def test_a_press_after_the_restart_wins(self):
        self.connect('One')
        self.rest(60)
        self.again()
        self.phase('paused')
        self.ok('pause.resume')
        self.phase('connected')
        self.ok('pause.start', minutes=60)
        self.again()
        self.phase('paused')
        self.ok('stop')
        self.phase('stopped')
        time.sleep(.2)
        self.assertFalse(self.view()['running'])
        self.assertFalse(self.service._left_connected())

    def test_the_hour_ends_the_connection_also_when_the_application_was_closed(self):
        self.connect('One')
        self.ok('pause.later')
        self.assertEqual(self.state()['pause']['kind'], 'off')
        self.again()
        self.phase('connected')
        self.assertEqual(self.state()['pause']['kind'], 'off', 'the hour goes on')
        self.service.close()
        self.now += 3601
        self.service = self.make()
        self.service.open()
        until(lambda: 'turned_off' in self.codes())
        self.assertFalse(self.view()['running'])
        self.assertFalse(self.service._left_connected())


class OtherProcessTests(Desk):
    def test_a_command_from_another_process_does_not_end_it_there(self):
        """The terminal hands its command to the application. By itself it has no connection, and must not begin one."""
        self.service.close()
        self.service = self.make(control=True)
        self.connect('One', 'Two')
        self.rest()
        other, began = self.make(), []
        self.addCleanup(other.close)
        with mock.patch.object(other.loop, 'submit', lambda work: (began.append(work), work.close())):
            self.assertTrue(other.act(dict(action='select', id=self.ident('Two')))['ok'])
        self.assertEqual(began, [])
        until(lambda: (self.view()['current'] or {}).get('name') == 'Two')
        self.assertEqual(self.phase('connected')['current']['name'], 'Two', 'the application itself has ended the pause')


class LaterTests(Desk):
    def test_the_connection_ends_after_an_hour(self):
        self.connect('One', system_proxy=True)
        reply = self.ok('pause.later')
        self.assertEqual(reply['pause'], dict(kind='off', until=int(self.now) + 3600, can=True, asks=False, shared=False))
        self.phase('connected')
        until(lambda: self.view()['sites'] == 'connection')     # The system takes the proxy a moment later.
        self.assertFalse(self.direct())
        self.ok('start')                        # Another choice does not take the hour back.
        self.phase('connected')
        self.service.notices._page = None
        self.now += 3601
        until(lambda: 'noticeTurnedOff' in self.truths.asked)   # Before the next question for the state: a page that is open tells it itself.
        self.phase('stopped')
        self.assertFalse(self.adapter.fields)
        until(lambda: 'noticeTurnedOff' in self.truths.asked)

    def test_an_hour_of_a_connection_that_has_ended_does_not_end_the_next_one(self):
        self.connect('One')
        self.ok('pause.later')
        self.sessions[-1].phase = 'off'         # The process of the administrator is gone, for example.
        until(lambda: self.service.connection.session is None)
        self.service.close()
        self.service = self.make()
        self.service.open()
        self.now += 90000
        self.ok('start')
        self.phase('connected')
        time.sleep(.2)
        self.assertEqual(self.view()['phase'], 'connected')
        self.assertNotIn('turned_off', self.codes())

    def test_nobody_hears_that_it_was_turned_off_when_it_was_off_already(self):
        self.connect('One')
        self.ok('pause.later')
        self.sessions[-1].phase = 'off'
        until(lambda: self.service.connection.session is None)
        self.service.notices._page = None
        self.now += 3601
        until(lambda: self.service.pause.kind is None)
        time.sleep(.1)
        self.assertNotIn('noticeTurnedOff', self.truths.asked)
        self.assertNotIn('turned_off', self.codes())

    def test_a_pause_in_the_hour_does_not_take_it_back(self):
        self.connect('One')
        self.ok('pause.later')
        self.rest(5)
        self.now += 301
        self.phase('connected')
        until(lambda: self.state()['pause']['kind'] == 'off')
        self.assertEqual(self.state()['pause']['until'], 1_800_003_600)
        self.rest(5)
        self.ok('start')
        self.phase('connected')
        self.assertEqual(self.state()['pause']['kind'], 'off')
        self.ok('pause.start', minutes=60)      # Its end is behind that hour, and the page has just said that the VPN comes back then.
        self.now += 3601
        self.phase('connected')
        time.sleep(.1)
        self.assertEqual((self.view()['phase'], self.state()['pause']['kind']), ('connected', None))

    def test_both_have_ended_while_the_application_was_closed(self):
        self.connect('One')
        self.ok('pause.later')
        self.rest(5)
        self.service.close()
        self.now += 7200
        self.service = self.make()
        self.service.open()
        until(lambda: 'turned_off' in self.codes())
        self.assertFalse(self.view()['running'])

    def test_an_unfamiliar_network_does_not_turn_it_on_again(self):
        self.connect('One')
        self.enterContext(mock.patch.object(type(self.service.strange), 'step', mock.AsyncMock()))     # It would look at the real network.
        self.ok('save_options', strange_on=True)
        self.service.strange.place = Place('cafe')
        self.ok('pause.later')
        self.now += 3601
        self.phase('stopped')
        self.assertEqual(self.service.private.get('strange_off'), 'cafe')

    def test_it_can_be_taken_back(self):
        self.connect('One')
        self.ok('pause.later')
        self.ok('pause.cancel')
        self.now += 3601
        time.sleep(.1)
        self.phase('connected')
        self.ok('pause.later')
        self.ok('stop')
        self.phase('stopped')
        self.assertIsNone(self.state()['pause']['kind'])

    def test_a_clock_that_was_turned_back_does_not_disconnect(self):
        self.connect('One')
        self.ok('pause.later')
        self.now -= 48 * 3600
        time.sleep(.1)
        self.phase('connected')
        self.assertIsNone(self.state()['pause']['kind'])


class PreviousTests(Desk):
    def current(self, name):
        until(lambda: (self.view()['current'] or {}).get('name') == name)

    def test_the_server_from_before_for_two_minutes_after_a_change_by_hand(self):
        self.connect('One', 'Two')
        self.assertIsNone(self.state()['previous'])
        clock = [0.0]
        self.service.previous._clock = lambda: clock[0]
        self.ok('countries.other')
        self.current('Two')
        offer = until(lambda: self.state()['previous'])
        self.assertEqual((offer['name'], offer['id'], offer['left']), ('One', self.ident('One'), 120))       # Its clock stands still.
        clock[0] = 119
        self.assertIsNotNone(self.state()['previous'])
        self.ok('countries.back')
        self.current('One')
        self.assertIsNone(self.state()['previous'], 'one step back and no endless game')
        self.ok('countries.other')
        until(lambda: self.state()['previous'])
        clock[0] = 240
        self.assertIsNone(self.state()['previous'])
        self.assertEqual(self.act('countries.back')['code'], 'no_other_server')

    def test_not_after_a_change_that_nobody_has_asked_for(self):
        self.connect('One', 'Two')
        Session.alive = {'Two'}
        self.sessions[-1].look()
        self.current('Two')
        time.sleep(.1)
        self.assertIsNone(self.state()['previous'])
        Session.alive = {'One', 'Two', 'Three'}
        self.ok('add', text=link('Three', 500))
        until(lambda: 'Three' in {node.name for node in self.sessions[-1].nodes})
        self.ok('select', id=self.ident('Three'))
        self.current('Three')
        until(lambda: self.state()['previous'])
        Session.alive = {'One', 'Two'}          # The new one dies, and another one takes over.
        self.sessions[-1].look()
        until(lambda: self.view()['current']['name'] != 'Three')
        until(lambda: self.state()['previous'] is None)

    def test_a_dead_one_and_one_that_no_longer_fits_stay_away(self):
        self.connect('One', 'Two')
        self.ok('countries.other')
        self.current('Two')
        until(lambda: self.state()['previous'])
        Session.alive = {'Two'}
        self.assertEqual(self.act('countries.back')['code'], 'node_unavailable')
        self.assertEqual(self.view()['current']['name'], 'Two')
        self.assertIsNone(self.state()['previous'])
        Session.alive = {'One', 'Two'}
        self.ok('countries.other')
        self.current('One')
        until(lambda: self.state()['previous'])
        self.exits[None] = self.exits['Two'] = '192.0.2.50'
        self.service.exits.forget()
        with mock.patch.object(self.sessions[-1], 'permitted', lambda node, options: node.name != 'Two'):
            self.assertEqual(self.act('countries.back')['code'], 'node_unavailable')
        self.assertEqual(self.view()['current']['name'], 'One')

    def test_another_country_can_be_taken_back_too(self):
        Session.alive = {'Germany', 'Netherlands'}
        self.connect('Germany', 'Netherlands')
        self.ok('select', id=self.ident('Germany'))
        self.current('Germany')
        self.service.previous.forget()
        for answers in (False, True):
            with self.subTest(answers=answers):
                self.ok('save_options', country='NL')
                self.ok('start')
                self.current('Netherlands')
                offer = until(lambda: self.state()['previous'])
                self.assertEqual((offer['name'], offer['country'], offer['left'] > 100), ('Germany', 'DE', True))
                self.assertEqual([node.name for node in self.sessions[-1].nodes], ['Netherlands'], 'it is no longer part of the connection')
                with mock.patch.object(controller, 'check', lambda data, nodes, **more: [
                        controller.Result(node, 20 if answers else None, None if answers else 'timeout') for node in nodes]):
                    reply = self.act('countries.back')
                self.assertEqual((reply['ok'], reply.get('code')), (answers, None if answers else 'node_unavailable'))
                self.assertEqual(self.view()['current']['name'], 'Germany' if answers else 'Netherlands')
                self.assertEqual(self.state()['options']['country'], '' if answers else 'NL', 'the choice from before, not the country of that server')
                if not answers:
                    self.ok('start', country='')
                    self.ok('select', id=self.ident('Germany'))
                    self.current('Germany')
                    self.service.previous.forget()
        self.ok('save_options', tell_lost=False, country='')
        self.assertIsNone(self.service.previous._row, 'the same country is no change')

    def test_a_choice_in_the_last_moment_of_a_start_counts(self):
        self.connect('One', 'Two')
        connection, two, pressed = self.service.connection, self.ident('Two'), []
        switch = connection._switch

        async def late():                       # The chosen server is set already, and the start is not over yet.
            if not pressed:
                pressed.append(await asyncio.to_thread(self.act, 'select', id=two))
            return await switch()
        with mock.patch.object(connection, '_switch', late):
            self.ok('start')
            until(lambda: pressed and not connection.starting)
        end = time.monotonic() + 5
        while (self.view()['current'] or {}).get('name') != 'Two' and time.monotonic() < end:
            time.sleep(.01)
        self.assertEqual(self.view()['current']['name'], 'Two')

    def test_an_offer_never_outlives_a_stronger_level_or_the_connection(self):
        self.connect('One', 'Two')
        self.ok('countries.other')
        self.current('Two')
        until(lambda: self.state()['previous'])
        with mock.patch.object(self.service, 'options', lambda changes=None, was=self.service.options: {**was(changes), 'shield': 'two'}):
            self.assertIsNone(self.service.previous.offer())
        self.ok('stop')
        self.phase('stopped')
        self.assertIsNone(self.service.previous.offer())
        self.assertGreater(service_previous.LASTS, 0)


class VisitedTests(Desk):
    def reach(self, name, country):
        ident = self.ident(name)
        service_countries.seen(self.service, {ident: country})
        self.ok('select', id=ident)
        until(lambda: (self.view()['current'] or {}).get('id') == ident)
        until(lambda: self.service.visited.rows()[:1] == [country])

    def test_the_last_countries_stay_here_and_can_be_erased(self):
        Session.alive = {'One', 'Two', 'Three', 'Four', 'Five'}
        self.connect('One', 'Two', 'Three', 'Four', 'Five')
        for name, country in (('One', 'DE'), ('Two', 'NL'), ('Three', 'FI'), ('Four', 'DE'), ('Five', 'SE')):
            self.reach(name, country)
        self.assertEqual(self.state()['recent'], ['SE', 'DE', 'FI', 'NL'])
        self.assertEqual(self.service.visited.menu('SE')[0], ['DE', 'FI', 'NL'])
        self.assertEqual(json.loads(self.service.private.path.read_text('utf-8'))['recent'], ['SE', 'DE', 'FI', 'NL'])
        self.ok('countries.forget')
        time.sleep(.1)
        self.assertEqual(self.state()['recent'], [], 'the present one does not come back a second later')
        self.assertNotIn('recent', json.loads(self.service.private.path.read_text('utf-8')))
        self.reach('Two', 'NL')
        self.ok('countries.forget', keep=False)
        self.ok('select', id=self.ident('One'))
        until(lambda: self.view()['current']['name'] == 'One')
        time.sleep(.1)
        self.assertEqual(self.state()['recent'], [])

    def test_a_country_that_nobody_has_checked_is_not_written_down(self):
        self.connect('One')
        time.sleep(.1)
        self.assertEqual(self.state()['recent'], [])

    def test_the_menu_counts_beside_and_never_waits(self):
        self.connect('One')
        rows = [dict(country='DE', working=2, own=0), dict(country='JP', working=0, own=0), dict(country='NL', working=0, own=1)]
        slow = mock.patch.object(service_countries, '_rows', lambda service: time.sleep(1) or rows)
        with slow:
            start = time.monotonic()
            self.assertEqual(self.service.visited.menu(None), ([], []))
            self.assertLess(time.monotonic() - start, .8)
            until(lambda: self.service.visited.menu(None) == ([], ['DE', 'NL']))


class ProfileTests(Case):
    """The document of a pause: everything goes directly, and the servers are still there."""

    def nodes(self):
        return [parse_link(link(name, 443 + number)) for number, name in enumerate(('One', 'Two'))]

    def built(self, **options):
        return profile.sealed(profile.build(self.nodes(), profile.Options(**options), mixed_port=1, control_port=2, secret='-'))

    def test_every_rule_leads_directly(self):
        for options in (dict(), dict(mode='blocked', domains=('blocked.test',)), dict(mode='except', direct_domains=('bank.test',)),
                        dict(tun=True, platform='linux'), dict(tun=True, platform='windows', near_dns=('192.168.1.1',)),
                        dict(refused_domains=('ads.test',)), dict(chain=tuple(node.key for node in self.nodes()))):
            with self.subTest(options=options):
                config, usual = self.built(paused=True, **options), self.built(**options)
                self.assertEqual(config['rules'][-1], 'MATCH,DIRECT')
                self.assertTrue(all(',DIRECT' in rule for rule in config['rules']), config['rules'])
                self.assertEqual(config['proxies'], usual['proxies'])
                self.assertEqual(config['proxy-groups'], usual['proxy-groups'], 'the servers are asked as before')
                self.assertEqual(config['tun'], usual['tun'], 'the card stays, or the system would ask for a password again')
                self.assertNotIn('#', ''.join(config['dns']['nameserver']).replace('#h3=true', ''), 'names go the same way as the sites')

    def test_not_for_other_devices_and_not_while_a_pair_is_proved(self):
        for options in (dict(lan=True), dict(gateway=True), dict(proving='proof-123456789')):
            with self.subTest(options=options), self.assertRaises(UnblockError):
                profile.Options(paused=True, **options)

    def test_the_rule_adds_the_pause_and_takes_it_away(self):
        rule = SimpleNamespace(paused=True, past=lambda: False, back=lambda: True, options=lambda: dict(shield='two'))
        session = Session(True, lambda row: None)
        session.rule = rule
        options = profile.Options(mode='blocked', domains=('one.test',))
        self.assertEqual(session.strict(options), replace(options, paused=True))
        self.assertFalse(session.closes)
        rule.paused = False
        self.assertEqual(session.strict(options).mode, 'all')
        self.assertTrue(session.closes)
        self.assertTrue(CLOSED)
