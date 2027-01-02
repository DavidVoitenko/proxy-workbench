"""The administrator's half of the home gateway. No right, no firewall and no setting of this computer is used here.

packaging/native_checks/home_gateway.py repeats it with a second device on disposable machines.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest import mock

from proxy_workbench.gateway.lan import Interface
from proxy_workbench.unblock.connection import elevated, elevated_home as home, elevated_host as host
from proxy_workbench.unblock.nodes.model import UnblockError
from proxy_workbench.unblock.nodes.profile import Options
from tests.unblock.connection import test_unblock_elevated as card_tests

OWN, TV, BOX = '192.168.1.10', '192.168.1.60', '192.168.1.61'
CARD, OTHER = Interface('en0', '192.168.1.0/24', (4,)), Interface('en5', '10.5.0.0/24', (5,))
INVENTORY = {OWN: CARD, '10.5.0.2': OTHER}


class Case(unittest.TestCase):
    def setUp(self):
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory()))

    def refuses(self, code, call, *args):
        with self.assertRaises(UnblockError) as caught:
            call(*args)
        self.assertEqual(caught.exception.code, code)


class Requests(Case):
    def test_only_a_home_network_of_this_computer_and_devices_in_it(self):
        card, devices = home.checked(OWN, [TV, BOX], INVENTORY)
        self.assertEqual((card, devices), (CARD, (TV, BOX)))
        for own in (None, 5, '192.168.1.11', '8.8.8.8', '', [OWN]):
            with self.subTest(own=own):
                self.refuses('not_a_home_address', home.checked, own, [TV], INVENTORY)
        for network in ('203.0.113.0/24', '192.168.0.0/15', '10.0.0.0/8', '192.168.1.8/31'):
            with self.subTest(network=network):
                self.refuses('not_a_home_address', home.checked, OWN, [TV], {OWN: Interface('en0', network, (4,))})
        for devices in (None, TV, [], [TV, TV], [OWN], ['192.168.1.0'], ['192.168.1.255'], ['192.168.2.5'], ['8.8.8.8'], [5],
                        ['192.168.1.60 } pass all'], ['192.168.1.60/32'], ['192.168.001.60'], ['::1'], [None],
                        [f'192.168.1.{item}' for item in range(20, 29)]):
            with self.subTest(devices=devices):
                self.refuses('invalid_device', home.checked, OWN, devices, INVENTORY)

    def test_the_part_is_registered_with_its_own_three_words(self):
        self.assertIn('elevated_home', host.PARTS)
        self.assertEqual(set(home.Part.operations), {'home.open', 'home.look', 'home.close'})


class System:
    """macOS as far as `Mac` sees it."""

    def __init__(self, folder):
        self.folder, self.calls, self.passing, self.session, self.fails = folder, [], '0', 'this-start', ()
        self.cards, self.tunnels = [(1, 'lo0'), (4, 'en0'), (9, 'utun7')], {'utun7': '198.18.0.1', 'utun4': '10.8.0.2'}
        self.hook = 'scrub-anchor "com.apple/*" all\nanchor "com.apple/*" all fragment reassemble\n'

    def shown(self):
        """`ifconfig -a inet`, which also names the cards without such an address."""
        rows = ['lo0: flags=8049<UP,LOOPBACK,RUNNING,MULTICAST> mtu 16384', '\tinet 127.0.0.1 netmask 0xff000000',
                'gif0: flags=8010<POINTOPOINT,MULTICAST> mtu 1280', 'en0: flags=8863<UP,BROADCAST,RUNNING> mtu 1500',
                '\tinet 192.168.1.10 netmask 0xffffff00 broadcast 192.168.1.255']
        for name, address in self.tunnels.items():
            rows += [f'{name}: flags=8051<UP,POINTOPOINT,RUNNING,MULTICAST> mtu 1380',
                     f'\tinet {address} --> {address} netmask 0xffff0000']
        return '\n'.join(rows) + '\n'

    def run(self, argv, text=None, **_):
        words = ' '.join(argv[1:])
        if any(words.startswith(item) for item in self.fails):
            return 1, ''
        journal = (self.folder / home.JOURNAL).exists()
        if words == '-n net.inet.ip.forwarding':
            return 0, self.passing + '\n'
        if words == '-n kern.bootsessionuuid':
            return 0, self.session + '\n'
        if words.startswith('-w net.inet.ip.forwarding='):
            self.passing = words[-1]
            self.calls.append(('pass on', self.passing, journal))
        elif words == '-s rules':
            return 0, self.hook
        elif words.endswith('-f -'):
            self.calls.append(('rules', 'pass in quick' in text, journal))
        elif words == '-E':
            self.calls.append(('enable',))
            return 0, 'pf enabled\nToken : 1234567890\n'
        elif words.startswith('-X'):
            self.calls.append(('release', words[3:]))
        elif words.endswith('-F all'):
            self.calls.append(('flush',))
        elif argv[0].endswith('ifconfig'):
            return 0, self.shown()
        return 0, ''


class MacTests(Case):
    def setUp(self):
        super().setUp()
        self.system = System(self.folder)
        self.enterContext(mock.patch.object(host, '_run', self.system.run))
        self.enterContext(mock.patch.object(home.socket, 'if_nameindex', lambda: self.system.cards, create=True))
        self.road = home.Mac(self.folder, CARD, (TV, BOX), INVENTORY)

    def test_the_rules_open_one_way_and_touch_nothing_else(self):
        own = '10.5.0.2/32, 10.8.0.2/32, 192.168.1.10/32, 198.18.0.1/32, 224.0.0.0/4, 255.255.255.255/32'
        rows = self.road.rules('utun7').splitlines()
        self.assertEqual(rows, [
            'table <here0> const { 192.168.1.0/24, ' + own + ' }', 'table <here1> const { 10.5.0.0/24, ' + own + ' }',
            'table <here2> const { ' + own + ' }',
            'pass in quick on en0 inet from { 192.168.1.60, 192.168.1.61 } to ! <here0> no state',
            'block drop in quick on en0 inet from any to ! <here0>',
            'block drop in quick on en5 inet from any to ! <here1>',
            # The VPN of somebody else: without this its other end would reach the home through this computer.
            'block drop in quick on utun4 inet from any to ! <here2>',
            'block drop out quick on ! utun7 inet from { 192.168.1.60, 192.168.1.61 } to any'])
        text = '\n'.join(rows)
        # A kept state would let the calls of this moment go on past a closed way, and IPv6 of the computer is not ours.
        self.assertNotIn('keep state', text)
        self.assertNotIn('inet6', text)
        closed = self.road.rules(None)
        self.assertNotIn('pass', closed)
        self.assertIn('block drop out quick on ! lo0 inet from { 192.168.1.60, 192.168.1.61 } to any', closed)

    def test_the_kill_switch_does_not_let_out_what_the_gateway_refuses(self):
        """PF takes the anchors below the hook of Apple by the alphabet, and the first `quick` rule that fits is the last one."""
        wall = host.MacWall()
        wall._link = 'utun7'
        self.assertIn('pass out quick inet to { 10.0.0.0/8,', wall.rules((), True, 'utun7'))
        self.assertLess(home.Mac._ANCHOR, host.MacWall._ANCHOR)
        self.assertEqual(home.Mac._ANCHOR.partition('/')[0], 'com.apple')

    def test_only_one_adapter_can_be_ours(self):
        self.assertEqual(self.road.tunnel(), 'utun7')
        self.system.tunnels['utun9'] = '198.18.0.1'         # Another program of this kind uses the same addresses.
        self.assertIsNone(self.road.tunnel())
        self.system.tunnels = {'utun4': '10.8.0.2'}
        self.assertIsNone(self.road.tunnel())

    def test_the_old_value_is_written_down_first_and_the_way_opens_last(self):
        self.road.open('utun7')
        self.assertEqual(self.system.calls, [('rules', False, True), ('enable',), ('pass on', '1', True), ('rules', True, True)])
        self.assertEqual(json.loads((self.folder / home.JOURNAL).read_text()),
                         dict(system='darwin', session='this-start', bridges=[], token='1234567890'))
        self.system.calls.clear()
        self.road.close()
        self.assertEqual(self.system.calls, [('pass on', '0', True), ('flush',), ('release', '1234567890')])

    def test_another_program_that_needs_it_now_keeps_the_permission(self):
        self.road.open('utun7')
        self.system.cards.append((12, 'bridge100'))         # A virtual machine or the sharing of Apple has begun meanwhile.
        self.road.close()
        self.assertEqual(self.system.passing, '1')
        self.assertIn(('flush',), self.system.calls)

    def test_a_virtual_machine_without_the_permission_gets_none_from_us(self):
        self.system.cards.append((12, 'bridge100'))         # It was there before, and nothing was passed on.
        self.road.open('utun7')
        self.road.close()
        self.assertEqual(self.system.passing, '0')
        with mock.patch.object(home.sys, 'platform', 'darwin'):
            self.road.open('utun7')
            home.Part.recover(self.folder)
        self.assertEqual(self.system.passing, '0')

    def test_a_killed_process_is_repaired_only_in_the_same_start_of_the_system(self):
        with mock.patch.object(home.sys, 'platform', 'darwin'):
            self.road.open('utun7')
            self.system.calls.clear()
            home.Part.recover(self.folder)
            self.assertEqual(self.system.passing, '0')
            self.assertIn(('release', '1234567890'), self.system.calls)
            self.assertFalse((self.folder / home.JOURNAL).exists())
            self.road.open('utun7')
            self.system.session = 'the-next-start'          # A person may have turned the sharing on since then.
            self.system.calls.clear()
            home.Part.recover(self.folder)
            self.assertEqual((self.system.calls, self.system.passing), ([], '1'))
            for text in ('', '[]', '{"system": "win32", "index": 5}', '{"system": "darwin", "session": "x", "token": "1; rm"}'):
                (self.folder / home.JOURNAL).write_text(text)
                home.Part.recover(self.folder)
            self.assertEqual(self.system.calls, [])

    def test_a_firewall_that_would_not_read_the_rules_is_no_firewall(self):
        with mock.patch.object(host, '_run', lambda argv, text=None: (0, 'anchor "other/*" all')):
            self.refuses('kill_switch_unavailable', self.road.open, 'utun7')
        self.assertFalse((self.folder / home.JOURNAL).exists())

    def test_a_part_that_is_gone_is_noticed(self):
        self.road.open('utun7')
        shown = {'-s info': 'Status: Enabled for 0 days', f'-a {home.Mac._ANCHOR} -s rules': self.road.rules('utun7')}
        real = host._run
        with mock.patch.object(host, '_run', lambda argv, text=None: (0, shown[key]) if (key := ' '.join(argv[1:])) in shown else real(argv, text)):
            self.assertTrue(self.road.stands())
            self.system.passing = '0'
            self.assertFalse(self.road.stands())
            self.system.passing = '1'
            for key, text in (('-s info', 'Status: Disabled'), (f'-a {home.Mac._ANCHOR} -s rules', '')):
                with mock.patch.dict(shown, {key: text}):
                    self.assertFalse(self.road.stands())
            self.system.hook = 'anchor "another.firewall" all\n'    # Its main rules do not lead to ours any more.
            self.assertFalse(self.road.stands())

    def test_a_new_card_gets_its_rule_at_the_next_look(self):
        self.assertFalse(self.road.places(INVENTORY))
        self.assertTrue(self.road.places({**INVENTORY, '172.20.0.9': Interface('en7', '172.20.0.0/24', (7,))}))
        self.assertIn('block drop in quick on en7 inet', self.road.rules('utun7'))
        inventory = {**INVENTORY, '172.20.0.9': Interface('en7', '172.20.0.0/24', (7,))}
        self.assertFalse(self.road.places(inventory))
        self.system.tunnels['utun5'] = '10.9.0.2'           # The VPN of a company, connected meanwhile, and with a new address.
        self.assertTrue(self.road.places(inventory))
        self.assertIn('block drop in quick on utun5 inet', self.road.rules('utun7'))
        self.system.tunnels['utun5'] = '10.9.0.3'
        self.assertTrue(self.road.places(inventory))
        self.assertIn('10.9.0.3/32', self.road.rules('utun7'))

    def test_underscore_card_is_allowed_and_invalid_link_is_refused(self):
        inventory = {**INVENTORY, '10.7.0.2': Interface('pdp_ip0', '10.7.0.0/24', (8,))}
        road = home.Mac(self.folder, CARD, (TV,), inventory)
        self.assertIn('block drop in quick on pdp_ip0 inet', road.rules('utun7'))
        for bad_link in ('utun7 } pass all', 'en 0', '../lo0', ''):
            if bad_link:
                with self.subTest(bad_link=bad_link):
                    self.refuses('kill_switch_unavailable', road.rules, bad_link)


class WindowsTests(Case):
    """The order of the calls. The calls themselves are tried on real machines only."""

    def setUp(self):
        super().setUp()
        self.calls, self.shut, self.fails = [], False, ''
        system = mock.Mock()

        def note(name, *args):
            self.calls.append((name, *args))
            if name == self.fails:
                raise UnblockError('kill_switch_unavailable', name)

        def shut(index):
            note('shut', index, (self.folder / home.JOURNAL).exists())
            self.shut = True

        def unshut():
            note('unshut')
            self.shut = False

        def way(index, link, devices):
            note('way', index, link, devices)
            return mock.Mock(close=lambda: note('way ends', link))

        system.shut, system.unshut, system.way = shut, unshut, way
        system.is_shut = lambda: self.shut
        system.forward = lambda index, on: note('forward', index, on)
        system.forwards = lambda index: index not in self.still
        self.still = ()
        self.enterContext(mock.patch.object(home, '_windows', lambda: system))
        self.road = home.Windows(self.folder, CARD, (TV,), INVENTORY)

    def test_closed_before_anything_is_passed_on_and_until_nothing_is(self):
        self.road.open(22)
        self.assertEqual(self.calls, [('shut', 4, True), ('forward', 4, True), ('forward', 22, True), ('way', 4, 22, (TV,))])
        self.calls.clear()
        self.road.load(None)
        self.assertEqual(self.calls, [('way ends', 22), ('forward', 22, False)])
        self.road.load(23)
        self.calls.clear()
        self.road.close()
        self.assertEqual(self.calls, [('way ends', 23), ('forward', 23, False), ('forward', 4, False), ('unshut',)])

    def test_a_new_adapter_with_the_old_number_passes_nothing_on(self):
        self.road.open(22)
        self.assertTrue(self.road.stands())
        self.still = (22,)
        self.assertFalse(self.road.stands())
        self.still, self.shut = (), False
        self.assertFalse(self.road.stands())

    def test_a_killed_process_is_repaired_when_its_filter_still_stands(self):
        self.road.open(22)
        self.calls.clear()
        with mock.patch.object(home.sys, 'platform', 'win32'):
            home.Part.recover(self.folder)
            self.assertEqual(self.calls, [('forward', 4, False), ('unshut',)])
            home._write(self.folder, system='win32', index=4)       # Windows has started anew, and the filter is gone.
            self.calls.clear()
            home.Part.recover(self.folder)
        self.assertEqual(self.calls, [])


class Road:
    link, adapter, closed, busy, whole = None, 'utun7', False, False, True

    def __init__(self, *_):
        self.steps, self.fails = [], False

    def tunnel(self):
        return self.adapter

    def passing(self):
        return self.busy

    def places(self, _):
        return False

    def stands(self):
        return self.whole

    def open(self, link):
        self.load(link)

    def load(self, link):
        if self.fails:
            raise UnblockError('kill_switch_unavailable')
        self.steps.append(link)
        self.link = link

    def close(self):
        self.closed, self.link = True, None


class PartTests(Case):
    def setUp(self):
        super().setUp()
        self.runs, self.inventory, self.road = True, dict(INVENTORY), Road()
        self.enterContext(mock.patch.object(home.lan, 'interfaces', lambda: self.inventory))
        self.enterContext(mock.patch.object(home, '_system', lambda: lambda *args: self.road))
        self.part = home.Part(self.folder, lambda: self.runs)
        self.message = dict(host=OWN, devices=[TV])

    def test_the_way_follows_the_core_and_never_outlives_it(self):
        self.assertEqual(self.part.look({}), dict(open=False, known=False))
        self.assertEqual(self.part.open(self.message), dict(open=True))
        self.part.core_ended()
        self.assertEqual(self.road.steps, ['utun7', None])
        self.runs = False
        self.assertEqual(self.part.look({}), dict(open=False, known=True))
        self.runs, self.road.adapter = True, 'utun9'
        self.assertEqual(self.part.look({}), dict(open=True, known=True))
        self.assertEqual(self.road.steps, ['utun7', None, 'utun9'])
        self.part.close()
        self.assertTrue(self.road.closed)

    def test_no_vpn_no_start_and_nothing_is_left(self):
        self.runs = False
        self.refuses('controller_unavailable', self.part.open, self.message)
        self.assertTrue(self.road.closed)
        self.runs, self.road = True, Road()
        self.road.busy = True
        self.refuses('blocked_by_protection', self.part.open, self.message)
        self.assertEqual((self.road.steps, self.road.closed), ([], False))      # Somebody else's permission is not touched.
        self.assertEqual(self.part.look({}), dict(open=False, known=False))

    def test_what_another_program_took_away_is_built_anew(self):
        self.part.open(self.message)
        self.assertEqual(self.part.look({}), dict(open=True, known=True))
        self.road.whole = False
        self.assertEqual(self.part.look({}), dict(open=False, known=False))
        self.assertTrue(self.road.closed)

    def test_another_network_ends_it(self):
        self.part.open(self.message)
        self.inventory[OWN] = Interface('en0', '192.168.0.0/23', (4,))
        self.assertEqual(self.part.look({}), dict(open=False, known=False))
        self.assertTrue(self.road.closed)

    def test_a_filter_that_cannot_be_changed_ends_it(self):
        for step in ('core_ended', 'look'):
            with self.subTest(step=step):
                self.road = Road()
                self.part.open(self.message)
                self.road.fails, self.road.adapter = True, 'utun9'
                with self.assertRaises(UnblockError):
                    getattr(self.part, step)(*([{}] if step == 'look' else []))
                self.assertTrue(self.road.closed)

    def test_the_same_wish_again_changes_nothing_and_another_one_begins_anew(self):
        self.part.open(self.message)
        first = self.road
        self.part.open(self.message)
        self.assertEqual(first.steps, ['utun7'])
        self.road = Road()
        self.part.open(dict(self.message, devices=[TV, BOX]))
        self.assertTrue(first.closed)
        self.assertEqual(self.road.steps, ['utun7'])


@unittest.skipUnless(os.name == 'posix', 'the stand-in for the administrator speaks over a Unix socket')
class DirectTests(card_tests.DeviceCase):
    """While the core sends everything past the servers, the way of other devices is closed before that, not after it."""

    def setUp(self):
        super().setUp()
        self.asked, real = [], elevated.Device.request

        def request(device, op, **fields):
            self.asked.append((op, fields.get('options', {}).get('paused')) if op == 'load' else op)
            return real(device, op, **fields)
        self.enterContext(mock.patch.object(elevated.Device, 'request', request))

    def begin(self, **options):
        self.health(tun='up', a=1)
        session = self.session(kill_switch=False)
        session.rule = SimpleNamespace(back=lambda: True, past=lambda: True, server=lambda *_: True, paused=False)
        session.start([card_tests.node('a')], Options(**dict(card_tests.OPTIONS, **options)))
        self.assertEqual(session.state()['state'], 'on')
        return session

    def closed_before(self, paused):
        loads = [place for place, item in enumerate(self.asked) if item == ('load', paused)]
        self.assertTrue(loads)
        self.assertEqual(self.asked[loads[0] - 1], 'home.close')

    def test_a_connection_that_lost_every_server_closes_it(self):
        session = self.begin()
        self.assertNotIn('home.close', self.asked)
        self.health(tun='up')
        self.wait(lambda: session.state()['direct'])
        self.closed_before(True)

    def test_a_pause_closes_it(self):
        session = self.begin()
        session.rule.paused = True
        session.look()
        self.wait(lambda: session.state()['direct'])
        self.closed_before(True)

    def test_a_vpn_for_chosen_programs_only_closes_it(self):
        self.begin(mode='blocked', apps=('/usr/bin/true',))
        self.closed_before(False)

    def test_works_with_ordinary_prompt_without_lasting_helper(self):
        with mock.patch.object(elevated, 'elevated_helper', None):
            self.assertEqual(elevated._reason(['device']), elevated._reason([]))
            with self.assertRaises(UnblockError) as caught:
                elevated.errand('stay')
            self.assertEqual(caught.exception.code, 'device_unavailable')
            session = self.begin()
            device = session._device
            self.assertFalse(device._helped(None))
            # The subprocess runs elevated_host.Server with PARTS=('elevated_home',), without elevated_helper.
            self.assertEqual(device.request('home.look'), dict(id=mock.ANY, open=False, known=False))
            self.assertEqual(device.request('home.close'), dict(id=mock.ANY))
            with self.assertRaises(UnblockError) as bad:
                device.request('home.open', host='8.8.8.8', devices=[TV])
            self.assertEqual(bad.exception.code, 'not_a_home_address')
        # Also verify home.open -> home.look -> home.close succeed through elevated_host.Server itself.
        import socket
        import threading
        road = Road()
        server_sock, client_sock = socket.socketpair()
        server_ch, client_ch = host.unix_channel(server_sock, host.MAX_REQUEST), host.unix_channel(client_sock, host.MAX_ANSWER)
        fake_host = SimpleNamespace(folder=self.folder, wall=mock.Mock(), guarded=lambda: True,
                                    stopped=lambda pid: None, interrupt=lambda: None)
        with mock.patch.object(home.lan, 'interfaces', lambda: dict(INVENTORY)), mock.patch.object(
                home, '_system', lambda: lambda *args: road):
            srv = host.Server(fake_host, server_ch)
            srv._core, srv._port = SimpleNamespace(child=SimpleNamespace(poll=lambda: None), stop=lambda: None), 19000
            thread = threading.Thread(target=srv._read, daemon=True)
            thread.start()
            try:
                client_ch.send(dict(id=1, op='home.open', host=OWN, devices=[TV]))
                self.assertEqual(client_ch.receive(5), dict(id=1, open=True))
                client_ch.send(dict(id=2, op='home.look'))
                self.assertEqual(client_ch.receive(5), dict(id=2, open=True, known=True))
                client_ch.send(dict(id=3, op='home.close'))
                self.assertEqual(client_ch.receive(5), dict(id=3))
                self.assertTrue(road.closed)
            finally:
                srv.close()
                srv._pool.shutdown(wait=True)
                client_ch.close()
                server_ch.close()
                thread.join(3)


class SystemTests(unittest.TestCase):
    def test_systems_without_a_trial_do_not_have_it(self):
        self.assertTrue(home.supported('darwin') and home.supported('win32'))
        self.assertFalse(home.supported('linux'))
        with mock.patch.object(home.sys, 'platform', 'linux'), self.assertRaises(UnblockError):
            home._system()

    def test_native_check_matches_anchor_and_manager_homes_contract(self):
        import re
        import sys
        native_dir = str(Path(__file__).resolve().parents[3] / 'packaging' / 'native_checks')
        with mock.patch.object(sys, 'path', [native_dir, *sys.path]):
            import home_gateway as check
        with mock.patch.object(check.whole, 'output', return_value='') as out:
            check._anchor()
        self.assertEqual(out.call_args.args, ('/sbin/pfctl', '-a', home.Mac._ANCHOR, '-s', 'rules'))
        source = Path(check.__file__).read_text(encoding='utf-8')
        self.assertRegex(source, r"mock\.patch\.object\(\s*manager,\s*'homes'")
        self.assertNotIn("manager, 'home',", source)


if __name__ == '__main__':
    unittest.main()
