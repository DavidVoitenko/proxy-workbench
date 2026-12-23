"""Reproduce suspend and process changes inside the generated Linux supervisor's checks."""
import os
import unittest

from proxy_workbench.vpn.linux import recovery as vpn_linux_recovery
from tests.vpn.linux import test_linuxresume202 as base
from tests.project import test_linuxresume207 as home, test_vpsroute211 as portal


@unittest.skipUnless(os.name == 'posix', 'Private POSIX output directories')
class WakeDuringRecovery(unittest.TestCase):
    def fixture(self, *, plain=False, gateway=False):
        case = home.HomeRecovery() if gateway else portal.PortalRecovery()
        self.addCleanup(case.doCleanups)
        case.setUp()
        if plain:
            case.write = base.Resume.write.__get__(case)
            case.query = base.Resume.query.__get__(case)
        case.fixture()
        self.counter = case.home / 'success'
        self.counter.write_text('0')
        case.env['SUSPEND_COUNT'] = self.counter
        return case

    def timeline(self, case):
        token = case.env['os'].environ['INVOCATION_ID']
        payload = 'PWB1 ' + token + ' ' + ','.join(case.env['history'])
        return vpn_linux_recovery._supervisor(payload, token)

    def test_suspend_across_initial_connectivity_check_blocks_first_launch(self):
        case = self.fixture()

        def query(command, *args, **kwargs):
            if not case.tick and args[-1] == 'Connectivity':
                self.counter.write_text('1')
            return case.query(command, *args, **kwargs)

        case.env['query'] = query
        case.simulate(SystemExit)
        self.assertEqual(case.events, [])

    def test_sample_spanning_wake_cannot_count_as_first_full_observation(self):
        case = self.fixture()

        def query(command, *args, **kwargs):
            if case.tick == 2 and args[-1] == 'Connectivity':
                self.counter.write_text('1')
            return case.query(command, *args, **kwargs)

        case.env['query'] = query
        case.simulate()
        self.assertEqual(case.events, [('start', 0), ('stop', 2), ('start', 4)])

    def test_known_wake_fences_old_core_before_reading_portal_state(self):
        case = self.fixture()
        case.env['now'] = lambda: case.tick + (6 if case.tick >= 2 else 0)
        case.changes = {2: dict(Connectivity=2)}

        def query(command, *args, **kwargs):
            if case.tick == 2 and command in ('/usr/sbin/ip', '/usr/bin/busctl'):
                self.assertEqual(case.children[0].poll(), -15)
            return case.query(command, *args, **kwargs)

        case.env['query'] = query
        case.simulate()
        self.assertEqual(case.events, [('start', 0), ('stop', 2), ('start', 4)])

    def test_suspend_during_last_check_after_roaming_discards_both_observations(self):
        case = self.fixture()
        case.changes = {2: dict(Connectivity=2), 3: dict(id='8'), 4: dict(id='9'),
                        5: dict(id='9'), 6: dict(Ip4Connectivity=2)}

        def query(command, *args, **kwargs):
            result = case.query(command, *args, **kwargs)
            if command == '/usr/sbin/nft' and case.tick == 5 and case.samples.get(5) == 2:
                self.counter.write_text('1')
            return result

        case.env['query'] = query
        case.simulate()
        self.assertEqual(case.events, [('start', 0), ('stop', 2), ('start', 8)])
        self.assertEqual(case.ready, 1)
        self.assertEqual([gap['outcome'] for gap in self.timeline(case)], ['recovered'])

    def test_long_suspend_in_readiness_cannot_renew_window_without_sysfs(self):
        case = self.fixture(plain=True)
        case.env['SUSPEND_COUNT'] = case.home / 'missing'
        case.env['now'] = lambda: case.tick + (121 if case.ready else 0)
        case.simulate(SystemExit)
        self.assertEqual(case.events, [('start', 0), ('stop', 2), ('start', 5), ('stop', 5)])
        self.assertEqual(case.ready, 1)
        self.assertNotIn('recovered', case.out.getvalue())
        gap, = self.timeline(case)
        self.assertEqual((gap['outcome'], gap['reason']), ('blocked', 'expired'))

    def test_repeated_sleep_in_readiness_uses_original_attempt_budget(self):
        case = self.fixture()
        case.changes = {2: dict(Connectivity=2)}

        def query(command, *args, **kwargs):
            result = case.query(command, *args, **kwargs)
            if command == '/usr/bin/python3':
                self.counter.write_text(str(case.ready))
            return result

        case.env['query'] = query
        case.simulate(SystemExit)
        self.assertEqual(case.ready, 3)
        self.assertTrue(all(child.poll() is not None for child in case.children))
        gap, = self.timeline(case)
        self.assertEqual((gap['outcome'], gap['reason']), ('blocked', 'exhausted'))

    def test_local_stop_during_final_observation_cancels_recovery(self):
        case = self.fixture()
        case.changes = {2: dict(Connectivity=2), 4: dict(stop_at=3)}
        case.simulate(ValueError)
        self.assertEqual(case.events, [('start', 0), ('stop', 2), ('start', 4), ('stop', 4)])
        self.assertNotIn('recovered', case.out.getvalue())

    def test_changed_guard_during_final_observation_stops_replacement(self):
        case = self.fixture()
        case.changes = {2: dict(Connectivity=2)}

        def query(command, *args, **kwargs):
            result = case.query(command, *args, **kwargs)
            if case.tick == 4 and args[-1] == 'Connectivity' and case.samples[4] == 3:
                case.block = 'table'
            return result

        case.env['query'] = query
        case.simulate(ValueError)
        self.assertEqual(case.events[-1], ('stop', 4))
        gap, = self.timeline(case)
        self.assertEqual((gap['outcome'], gap['reason']), ('blocked', 'guard_mismatch'))

    def test_sleep_during_last_portal_read_never_reports_success(self):
        self.interrupt_final_read('sleep')

    def test_child_exit_during_last_portal_read_never_reports_success(self):
        self.interrupt_final_read('exit')

    def interrupt_final_read(self, change):
        case = self.fixture()
        case.changes = {2: dict(Connectivity=2), 5: dict(Connectivity=2)}

        def query(command, *args, **kwargs):
            result = case.query(command, *args, **kwargs)
            if case.tick == 4 and args[-1] == 'Connectivity' and case.samples[4] == 3:
                if change == 'sleep':
                    self.counter.write_text('1')
                else:
                    case.children[-1].code = 1
            return result

        case.env['query'] = query
        case.simulate()
        self.assertEqual(case.ready, 2)
        self.assertIsNotNone(case.children[1].poll())
        self.assertEqual(case.events[-1], ('start', 7))
        self.assertEqual(case.out.getvalue().count('TUN recovered'), 1)
        gap, = self.timeline(case)
        self.assertEqual((gap['cause'], gap['duration_ms']), ('portal', 5000))

    def test_sleep_during_home_client_checks_keeps_both_gates_closed(self):
        case = self.fixture(gateway=True)

        def query(command, *args, **kwargs):
            result = case.query(command, *args, **kwargs)
            if case.tick == 5 and args[-1] == '192.168.65.11':
                self.counter.write_text('1')
            return result

        case.env['query'] = query
        with self.assertRaises(base.EndOfTrace):
            case.simulate('')
        self.assertEqual(case.events.count('restart'), 2)
        self.assertEqual(case.events.count('lan1'), 1)
        self.assertEqual(case.events.count('tun1'), 1)
        self.assertEqual(case.events[-2:], ['tun1', 'lan1'])
        self.assertEqual(case.out.getvalue().count('Home forwarding recovered'), 1)

    def test_sleep_between_forwarding_writes_rolls_back_before_lan_opens(self):
        case = self.fixture(gateway=True)
        write = case.env['set_flag']

        def suspend(path, value):
            write(path, value)
            if case.tick == 5 and path == case.env['TUN_FLAG'] and value == '1':
                self.counter.write_text('1')

        case.env['set_flag'] = suspend
        with self.assertRaises(base.EndOfTrace):
            case.simulate('')
        start = case.events.index('tun1')
        self.assertEqual(case.events[start:start + 4], ['tun1', 'lan0', 'tun0', 'stop'])
        self.assertEqual(case.events.count('lan1'), 1)
        self.assertEqual(case.events[-2:], ['tun1', 'lan1'])
