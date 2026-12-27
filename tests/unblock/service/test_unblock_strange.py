"""The VPN that turns itself on in a network which the person has not marked as his own: when it does, when it does not, and
that nothing he has asked for is lost on the way.

The routers are imaginary. Nothing here reads the network of this computer or turns anything on in it.
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from contextlib import suppress
import json
import os
from pathlib import Path
import struct
import tempfile
import threading
from types import SimpleNamespace
import time
import unittest
from unittest import mock

from proxy_workbench.network.trusted import networks as trusted, router
from proxy_workbench.unblock.nodes.model import UnblockError
from proxy_workbench.unblock.service import connection, service, strange as service_strange
from tests.unblock.connection import test_unblock_together as together
from tests.unblock.service import test_unblock_auto as auto
from tests.unblock.service.test_unblock_service import link, until

HOME, CAFE, HOTEL = '3c:52:a1:00:00:01', '3c:52:a1:00:00:02', '3c:52:a1:00:00:03'


def seen(mac):
    return trusted.parse_event(dict(type='snapshot', seq=0, observed_at=time.time(), medium='ethernet', name=mac,
                                    anchors=[mac], captive='no', online=True))


class Case(together.Watched, auto.Case):
    """`self.at` is the router of the network, None where it tells nothing, and '' without any network."""

    def setUp(self):
        super().setUp()
        self.at = HOME
        self.service.close()
        for patch in (mock.patch.object(router, 'snapshot', lambda seq=0: seen(self.at) if self.at else None),
                      mock.patch.object(service_strange.Strange, 'look', .01),
                      mock.patch.object(service_strange, 'AGAIN', .02), mock.patch.object(service_strange, 'SIGN_IN', .02)):
            patch.start()
            self.addCleanup(patch.stop)
        self.service = self.again()
        self.addCleanup(lambda: self.service.close())       # Before the patches end.
        self.watch()

    def again(self):
        """The application with its page, as after a start of the computer."""
        found = self.make(control=True)
        found.application, found.returns = SimpleNamespace(language=lambda: 'en'), (0,)
        found._listen = lambda: None
        found.network = lambda: '' if self.at == '' else 'one address for all routers' if self.at else 'mobile data'
        found.open()
        return found

    def own(self, *names, **options):
        self.ok('add', text='\n'.join(link(name, 443 + place) for place, name in enumerate(names or ('Mine',))))
        self.opens |= {*(names or ('Mine',))}
        self.ok('save_options', system_proxy=True, **options)

    def on(self, **options):
        """Turn it on at home, and mark the home."""
        self.ok('networks.mine')
        self.ok('save_options', strange_on=True, **options)
        self.settled('mine')

    def settled(self, wanted):
        return until(lambda: (found := self.ok('state')['networks'])['here'] == wanted and found, 10)

    def go(self, at, wanted='strange'):
        self.at = at
        self.settled(wanted)

    def rounds(self, count=6):
        """Some more looks have passed."""
        strange, looks = self.service.strange, []
        real = strange.step

        async def step():
            await real()
            looks.append(1)
        with mock.patch.object(strange, 'step', step):
            until(lambda: len(looks) >= count, 10)

    def told(self, kind):
        return self.truths.asked.count(kind)

    def off(self):
        return self.view()['phase'] == 'stopped' and not self.adapter.fields and not self.sessions


class DecisionTests(Case):
    def test_it_is_off_until_the_person_wants_it(self):
        self.own()
        self.assertEqual((self.service.options()['strange_on'], self.service.options()['home_off']), (False, False))
        self.at = CAFE
        time.sleep(.2)
        self.assertFalse(self.service.strange._running)
        self.assertTrue(self.off())

    def test_at_home_nothing_happens_and_in_a_cafe_the_vpn_turns_itself_on(self):
        self.own()
        self.on()
        self.rounds()
        self.assertTrue(self.off())
        self.go(CAFE)
        self.phase('connected')
        until(lambda: self.view()['sites'] == 'connection')
        until(lambda: self.told('noticeStrange') == 1)
        self.assertIn('network_turned_on', self.codes())
        # Back at home it stays, because nobody has asked for more.
        self.go(HOME, 'mine')
        self.rounds()
        self.assertEqual((self.view()['phase'], self.told('noticeHome')), ('connected', 0))

    def test_by_a_second_wish_it_ends_at_home(self):
        self.own()
        self.on(home_off=True)
        self.go(CAFE)
        self.phase('connected')
        until(lambda: self.told('noticeStrange') == 1)
        self.go(HOME, 'mine')
        self.phase('stopped')
        until(lambda: not self.adapter.fields)
        until(lambda: self.told('noticeHome') == 1)
        self.assertIn('network_turned_off', self.codes())
        self.assertFalse(self.service.private.get('resume'))

    def test_what_the_person_has_turned_on_himself_does_not_end_at_home(self):
        self.own()
        self.on(home_off=True)
        self.ok('start')
        self.phase('connected')
        self.go(CAFE)
        self.rounds()
        self.go(HOME, 'mine')
        self.rounds()
        self.assertEqual((self.view()['phase'], self.told('noticeHome')), ('connected', 0))

    def test_a_press_of_the_person_in_the_cafe_makes_it_his(self):
        self.own()
        self.on(home_off=True)
        self.go(CAFE)
        self.phase('connected')
        until(lambda: self.told('noticeStrange') == 1)
        self.ok('start')
        self.phase('connected')
        self.go(HOME, 'mine')
        self.rounds()
        self.assertEqual(self.view()['phase'], 'connected')

    def test_who_disconnects_is_left_in_peace_in_this_network_only(self):
        self.own()
        self.on()
        self.go(CAFE)
        self.phase('connected')
        until(lambda: self.told('noticeStrange') == 1)
        self.ok('stop')
        self.phase('stopped')
        self.rounds()
        self.assertEqual(len(self.sessions), 1)
        self.assertTrue(self.ok('state')['networks']['waits'])
        # Not after a restart of the application either.
        self.service.close()
        self.service = self.again()
        self.settled('strange')
        self.rounds()
        self.assertEqual(len(self.sessions), 1)
        self.go(HOTEL)
        self.phase('connected')

    def test_never_beside_another_vpn(self):
        self.own()
        self.on()
        self.truths.other_vpn = True
        self.go(CAFE)
        self.rounds()
        self.assertTrue(self.off())
        self.assertEqual(self.told('noticeStrange'), 0)
        self.truths.other_vpn = False               # It has ended, and nothing protects any more.
        self.phase('connected')

    def test_the_sign_in_page_of_a_hotel_comes_first(self):
        self.own(kill_switch=True)
        self.on()
        self.portal = True
        self.go(HOTEL)
        self.rounds()
        self.assertTrue(self.off(), 'the page would not open behind a closed internet')
        self.portal = False
        self.phase('connected')

    def test_the_network_in_which_it_is_turned_on_is_the_business_of_the_person(self):
        self.own()
        self.ok('save_options', strange_on=True)
        until(lambda: self.ok('state')['networks'] | dict(marked=0) == dict(here='strange', waits=True, marked=0))
        self.rounds()
        self.assertTrue(self.off())
        self.go(CAFE)
        self.phase('connected')

    def test_the_page_looks_at_the_network_before_the_watch_does(self):
        """What the page does after the tick. Its look must not make the network one that the person has come to."""
        self.own()
        self.ok('save_options', strange_on=True)
        self.assertTrue(self.ok('networks.look')['waits'])
        self.rounds()
        self.assertTrue(self.off())

    def test_the_mark_is_taken_away_and_the_vpn_does_not_jump_on(self):
        self.own()
        self.on()
        row, = self.ok('networks.look')['marked']
        left = self.ok('networks.forget', id=row['id'])
        self.assertEqual((left['here'], left['waits'], left['marked']), ('strange', True, []))
        self.rounds()
        self.assertTrue(self.off())

    def test_a_network_that_is_not_ready_yet_is_no_failure(self):
        self.own()
        self.on()
        code = ['offline']

        async def reason(connection, state, constant=False):
            return UnblockError(code[0])
        self.opens.clear()
        with mock.patch.object(connection.Connection, '_reason', reason):
            self.go(CAFE)
            until(lambda: self.sessions)
            self.rounds()
        self.assertEqual(self.told('noticeStrangeFailed'), 0)
        self.opens.add('Mine')
        self.phase('connected')
        until(lambda: self.told('noticeStrange') == 1)

    def test_a_network_without_a_router_is_nobodys_own(self):
        self.own()
        self.on()
        self.go(None, 'unclear')
        self.phase('connected')
        self.assertEqual(self.act('networks.mine')['code'], 'network_unclear')

    def test_a_router_that_is_forgotten_for_a_moment_does_not_make_a_home_unfamiliar(self):
        self.own()
        self.on()
        with mock.patch.object(router, 'snapshot', lambda seq=0: None):
            self.rounds(20)
        self.assertEqual(self.ok('state')['networks']['here'], 'mine')
        self.assertTrue(self.off())

    def test_who_disconnects_before_the_first_look_has_said_it_all(self):
        self.own()
        self.on()
        self.at = ''
        until(lambda: self.ok('state')['networks']['here'] is None)
        self.ok('stop')
        self.go(CAFE)
        self.rounds()
        self.assertTrue(self.off())

    def test_the_same_network_after_a_sleep_brings_no_second_notice(self):
        self.on()
        self.go(CAFE)
        until(lambda: self.told('noticeStrangeAsk') == 1)
        self.service.strange._looked -= 3600
        until(lambda: time.time() - self.service.strange._looked < 60)
        self.settled('strange')
        self.service.strange._after = 0.0
        self.rounds()
        self.assertEqual(self.told('noticeStrangeAsk'), 1)

    def test_a_network_without_a_router_is_watched_as_long_as_any_other(self):
        """The sign-in of the hotel, or the other VPN, may take longer than the time between two looks at the router."""
        for wait in ('portal', 'other_vpn'):
            with self.subTest(wait):
                self.own()
                self.on()
                self.portal, self.truths.other_vpn = wait == 'portal', wait == 'other_vpn'
                self.go(None, 'unclear')
                time.sleep(.05)                         # Longer than `AGAIN`.
                self.rounds(12)
                self.assertEqual(self.view()['phase'], 'stopped')
                self.portal = self.truths.other_vpn = False
                self.phase('connected')
                self.ok('save_options', strange_on=False)
                until(lambda: not self.service.strange._running)
                self.ok('stop')
                self.phase('stopped')
                self.at = HOME

    def blank(self, *answers):
        """The system does not know the router for the next looks, and then it does again."""
        left, real = list(answers), router.snapshot
        return mock.patch.object(router, 'snapshot', lambda seq=0: left.pop(0) if left else real(seq))

    def test_a_look_of_the_page_that_sees_no_router_turns_nothing_on_at_home(self):
        self.own()
        self.on()
        for blanks in (1, service_strange.BLANK, 2 * service_strange.BLANK):
            with self.subTest(blanks), self.blank(*[None] * blanks):
                self.assertEqual(self.ok('networks.look')['here'], 'mine')
                self.rounds()
                self.assertTrue(self.off())

    def test_a_look_of_the_page_that_sees_no_router_keeps_the_word_of_the_person(self):
        self.own()
        for blanks in (1, 30):                          # A moment, and until the network counts as one without a router.
            with self.subTest(blanks), self.blank(*[None] * blanks):
                self.at = CAFE
                self.ok('save_options', strange_on=True)
                self.ok('networks.look')                # As the page does right after the tick.
                self.settled('strange')
                self.rounds()
                self.assertTrue(self.off())
                self.assertTrue(self.ok('state')['networks']['waits'])
                self.ok('save_options', strange_on=False)
                until(lambda: not self.service.strange._running)

    def test_a_network_is_not_marked_while_its_router_is_not_seen(self):
        self.own()
        self.on()
        self.go(CAFE)
        self.phase('connected')
        with mock.patch.object(router, 'snapshot', lambda seq=0: None):
            self.assertEqual(self.act('networks.mine')['code'], 'network_unclear')
        self.assertEqual(len(self.ok('state')['networks']['marked']), 1)

    def test_a_mark_that_is_taken_away_counts_at_once_also_without_a_look_at_the_router(self):
        self.own()
        self.on()
        row, = self.ok('networks.look')['marked']
        with mock.patch.object(router, 'snapshot', lambda seq=0: None):
            left = self.ok('networks.forget', id=row['id'])
        self.assertEqual((left['here'], left['waits'], left['marked']), ('strange', True, []))
        self.rounds()
        self.assertTrue(self.off())

    def test_without_a_network_nothing_happens(self):
        self.own()
        self.on()
        self.at = ''
        until(lambda: self.ok('state')['networks']['here'] is None)
        self.rounds()
        self.assertTrue(self.off())


class ConsentTests(Case):
    """What nobody has agreed to does not happen because of another network."""

    def test_without_a_server_and_without_a_yes_it_only_says_so(self):
        self.on()
        self.go(CAFE)
        until(lambda: self.told('noticeStrangeAsk') == 1)
        self.rounds()
        self.assertTrue(self.off())
        self.assertFalse([row for row in self.asked if type(row) is tuple], 'no list was downloaded')
        self.assertEqual(self.told('noticeStrangeAsk'), 1)

    def test_a_missing_component_is_not_downloaded(self):
        self.own()
        self.on()
        self.service.core = lambda: dict(installed=False, version=None, download_bytes=5)
        self.go(CAFE)
        until(lambda: self.told('noticeStrangeAsk') == 1)
        self.assertTrue(self.off())

    def test_only_these_programs_waits_for_the_person(self):
        """That needs a card and a password. The browser alone would be another promise than his."""
        self.own()
        self.on()
        self.service.private.set(options={**self.service.private.get('options'), 'apps_mode': 'only', 'apps_once': []})
        with mock.patch.object(service.Service, 'options', lambda found, changes=None, real=service.Service.options: {
                **real(found, changes), 'apps_mode': 'only'}):
            self.go(CAFE)
            until(lambda: self.told('noticeStrangeAsk') == 1)
            self.rounds()
            self.assertTrue(self.off())

    def test_the_whole_computer_begins_with_the_browser_and_says_so(self):
        self.own(device=True)
        self.on()
        self.go(CAFE)
        self.phase('connected')
        until(lambda: self.told('noticeStrangePartly') == 1)
        self.assertFalse(self.sessions[-1].options.tun)
        self.assertTrue(self.adapter.fields)
        self.assertTrue(self.service.options()['device'], 'the choice itself stays')
        self.assertEqual(self.told('noticePartly'), 0, 'one notice is enough')
        until(lambda: self.ok('state')['truth']['partly'])


class PromiseTests(Case):
    """"Stay offline" and "always hide my address" hold from the first moment of the automatic start on."""

    def test_nothing_goes_past_when_no_server_works(self):
        for wish in (dict(kill_switch=True), dict(hide_address=True)):
            with self.subTest(wish):
                self.own(**wish)
                self.on()
                self.opens.clear()
                self.opened.clear()                 # The end of the last round.
                self.go(CAFE)
                until(self.closed)
                until(lambda: self.told('noticeStrangeFailed') == 1)
                self.rounds()
                self.assertTrue(self.closed())
                self.assertEqual(self.opened, [])
                self.assertNotIn('noticeStrange', self.truths.asked)
                self.ok('stop')                     # Only the person opens it.
                self.phase('stopped')
                self.free()
                self.rounds()
                self.assertEqual(self.view()['phase'], 'stopped')
                self.truths.asked.clear()
                self.ok('save_options', strange_on=False, **dict.fromkeys(wish, False))
                until(lambda: not self.service.strange._running)
                self.at = HOME

    def test_a_server_that_shows_the_address_does_not_count(self):
        self.exits = {None: '203.0.113.5', 'Mine': '203.0.113.5'}
        self.own(hide_address=True)
        self.on()
        self.go(CAFE)
        until(self.closed)
        self.assertEqual((self.opened, self.view()['current']), ([], None))

    def test_without_a_promise_a_vain_attempt_leaves_everything_as_it_was(self):
        self.own()
        self.on()
        self.opens.clear()
        self.go(CAFE)
        until(lambda: self.told('noticeStrangeFailed') == 1)
        self.phase('stopped')
        until(lambda: not self.adapter.fields)
        self.assertTrue(self.service.promise.disconnected)
        self.assertFalse(self.service.auto.hoping, 'or it would connect at home by itself')

    def test_strangers_do_not_replace_the_own_server_without_a_question(self):
        self.own(allow_public=True, auto=True)
        self.on()
        self.opens.clear()
        self.opens.add('Public')
        self.go(CAFE)
        until(lambda: self.ok('state')['guard']['silent'], 20)
        self.assertNotEqual(self.view()['way'], 'public')
        self.assertEqual(self.view()['sites'], 'closed')

    def test_the_way_without_a_server_is_no_vpn(self):
        self.ok('save_options', auto=True, allow_public=True, system_proxy=True)
        self.bypass |= {None}                       # Every site opens as it is, as in most cafés.
        self.lists = []
        self.on()
        self.go(CAFE)
        until(lambda: self.told('noticeStrangeFailed') == 1)
        self.phase('stopped')
        self.assertEqual(self.told('noticeStrange'), 0)


class ListTests(Case):
    def test_a_network_is_marked_once_and_forgotten(self):
        first = self.ok('networks.mine')
        self.assertEqual(first['here'], 'mine')
        row, = first['marked']
        self.assertEqual((row['number'], row['here']), (1, True))
        self.assertIn(row['day'], {time.strftime('%Y-%m-%d', time.localtime(time.time() - past)) for past in (0, 60)})
        self.assertEqual(self.ok('networks.mine')['marked'], first['marked'])
        self.at = CAFE
        self.assertEqual(self.ok('networks.look')['here'], 'strange')
        self.assertEqual([row['number'] for row in self.ok('networks.mine')['marked']], [1, 2])
        left = self.ok('networks.forget', id=row['id'])
        self.assertEqual([(row['number'], row['here']) for row in left['marked']], [(2, True)])
        self.at = HOME
        self.assertEqual(self.ok('networks.look')['here'], 'strange')

    def test_a_sign_in_page_is_not_marked(self):
        self.portal = True
        self.assertEqual(self.act('networks.mine')['code'], 'sign_in_first')

    def test_nothing_on_the_disk_or_on_the_page_names_a_network(self):
        self.own()
        self.on()
        self.go(CAFE)
        self.phase('connected')
        self.ok('stop')
        until(lambda: self.service.private.get('strange_off'))
        text = json.dumps(self.ok('state')['networks']) + ''.join(
            path.read_text('utf-8') for path in (self.data / 'unblock').glob('*.json'))
        for mac in (HOME, CAFE):
            self.assertNotIn(mac, text)
            self.assertNotIn(mac.replace(':', ''), text)
        if os.name == 'posix':
            self.assertEqual((self.data / 'unblock' / 'networks.json').stat().st_mode & 0o77, 0)

    def test_two_first_looks_at_once_name_the_network_the_same_way(self):
        """The page looks in the moment in which the watch begins, and there is no list yet."""
        real, gate = trusted.TrustPolicy.new, threading.Barrier(2, timeout=.3)

        def new():
            with suppress(threading.BrokenBarrierError):
                gate.wait()                             # Without a lock both are here at the same time.
            return real()
        with mock.patch.object(trusted.TrustPolicy, 'new', new), ThreadPoolExecutor(2) as pool:
            signs = {found.sign for found in pool.map(lambda _: self.service.strange.read('one'), range(2))}
        self.assertEqual(len(signs), 1)

    def test_a_damaged_list_knows_no_network(self):
        self.ok('networks.mine')
        path = self.data / 'unblock' / 'networks.json'
        self.service.close()
        path.write_text('{"networks": 3}')
        self.service = self.again()
        self.assertEqual(self.ok('networks.look')['here'], 'strange')
        self.assertEqual(self.ok('networks.mine')['here'], 'mine')


class RouterTests(unittest.TestCase):
    """The tables of three systems, as text and bytes."""

    def test_linux(self):
        with tempfile.TemporaryDirectory() as folder:
            table = Path(folder) / 'arp'
            table.write_text('IP address       HW type     Flags       HW address            Mask     Device\n'
                             f'192.168.1.1      0x1         0x2         {HOME.upper()}     *        wlan0\n'
                             '192.168.1.7      0x1         0x0         00:00:00:00:00:00     *        wlan0\n', encoding='ascii')
            self.assertEqual(router._linux('192.168.1.1', table), HOME)
            self.assertIsNone(router._linux('192.168.1.7', table))
            self.assertIsNone(router._linux('192.168.1.9', table))

    def test_windows(self):
        def row(address, mac, kind):
            raw = bytes.fromhex(mac.replace(':', ''))
            return struct.pack('<II8s4sI', 7, len(raw), raw, bytes(map(int, address.split('.'))), kind)
        table = struct.pack('<I', 3) + row('192.168.1.7', CAFE, 3) + row('192.168.1.9', CAFE, 2) + row('192.168.1.1', HOME, 3)
        self.assertEqual(router._rows(table + b'\0' * 40, '192.168.1.1'), HOME)
        self.assertIsNone(router._rows(table, '192.168.1.9'), 'an entry that is no longer valid')
        self.assertIsNone(router._rows(table, '192.168.1.2'))
        self.assertIsNone(router._rows(struct.pack('<I', 0), '192.168.1.1'))

    def test_what_our_own_card_gives_out_is_no_network(self):
        for known, wanted in ((('192.168.1.1', HOME), True), (('198.18.0.2', HOME), False), (('192.168.1.1', None), False),
                              (None, False), (('192.168.1.1', 'ff:ff:ff:ff:ff:ff'), False)):
            with self.subTest(known), mock.patch.object(router, '_known', lambda: known):
                self.assertEqual(router.snapshot() is not None, wanted)

    def test_an_address_that_a_protocol_prescribes_is_no_sign_of_a_network(self):
        """The office, the hotel and the airport can all have a pair of routers with exactly this address."""
        for mac in ('00:00:5e:00:01:01', '00:00:5E:00:01:FF', '00:00:0c:07:ac:01', '00:00:0c:9f:f0:01', '00:07:b4:00:01:01',
                    '52:54:00:12:35:02', '52:55:0a:00:02:02'):
            with self.subTest(mac), mock.patch.object(router, '_known', lambda: ('10.1.0.1', mac)):
                self.assertIsNone(router.snapshot())
                with self.assertRaises(trusted.VpnError):       # The rules of the gateway take it for no sign either.
                    trusted.parse_event(dict(type='snapshot', seq=0, observed_at=time.time(), medium='ethernet', anchors=[mac]))
        with mock.patch.object(router, '_known', lambda: ('10.1.0.1', '00:00:5e:12:01:01')):
            self.assertIsNotNone(router.snapshot())     # An ordinary address of the same maker.

    def test_the_system_of_this_computer_is_asked_without_a_failure(self):
        with mock.patch('proxy_workbench.unblock.servers.portmap.default_gateways', lambda: {4: '192.0.2.1'}):
            found = router._known()
        self.assertTrue(found is None or len(found) == 2)


if __name__ == '__main__':
    unittest.main()
