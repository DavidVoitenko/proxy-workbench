"""Run generated Linux services with local route, suspend and unit transitions."""
import json
import os
import subprocess
import unittest

from proxy_workbench.vpn.linux import recovery as vpn_linux_recovery
from tests.vpn.linux import test_linuxresume202 as base
from tests.project import test_vpsroute211 as portal


@unittest.skipUnless(os.name == 'posix', 'Private POSIX output directories')
class TunnelRouteLoss(unittest.TestCase):
    def fixture(self, *, managed=True):
        case = portal.PortalRecovery()
        self.addCleanup(case.doCleanups)
        case.setUp()
        if not managed:
            case.write = base.Resume.write.__get__(case)
        case.fixture()
        self.counter = case.home / 'success'
        self.counter.write_text('0')
        case.env['SUSPEND_COUNT'] = self.counter
        self.case = case

        def query(command, *args, **kwargs):
            result = case.query(command, *args, **kwargs)
            if command == '/usr/sbin/ip' and 'get' in args:
                return self.route(case.tick, args[1], result)
            return result

        case.env['query'] = query
        return case

    def timeline(self):
        token = self.case.env['os'].environ['INVOCATION_ID']
        payload = 'PWB1 ' + token + ' ' + ','.join(self.case.env['history'])
        return vpn_linux_recovery._supervisor(payload, token)

    def test_loss_of_one_family_then_roam_and_portal(self):
        case = self.fixture()

        def route(tick, family, result):
            if tick == 2 and family == '-6':
                return json.dumps([dict(dst='2001:db8::1', dev='eth0')])
            return result

        self.route = route
        case.changes = {3: dict(Ip4Connectivity=2), 4: dict(id='8')}
        case.simulate()
        self.assertEqual(case.events, [('start', 0), ('stop', 2), ('start', 6)])
        gap, = self.timeline()
        self.assertEqual((gap['cause'], gap['outcome']), ('route_loss', 'recovered'))
        self.assertFalse(gap['uplink_changed'])

    def test_plain_tunnel_rechecks_both_families_even_without_a_wifi_observer(self):
        case = self.fixture(managed=False)

        def route(tick, family, result):
            if tick == 2 and family == '-4':
                raise subprocess.TimeoutExpired('ip', 1)
            if tick == 6 and family == '-6':
                return '[null]'
            if tick == 10 and family == '-4':
                return '[{"dst":"192.0.2.1","dev":"pwbtun0","flags":["linkdown"]}]'
            return result

        self.route = route
        case.simulate()
        self.assertEqual(case.events, [('start', 0), ('stop', 2), ('start', 3), ('stop', 6),
                                       ('start', 7), ('stop', 10), ('start', 11)])
        self.assertEqual([gap['cause'] for gap in self.timeline()], ['route_loss'] * 3)

    def test_loss_during_last_portal_read_never_announces_a_bad_replacement(self):
        case = self.fixture()
        case.changes = {2: dict(Connectivity=2)}

        def route(tick, family, result):
            if tick == 4 and case.samples.get(tick) == 3 and family == '-6':
                return '[]'
            return result

        self.route = route
        case.simulate()
        self.assertEqual(case.events, [('start', 0), ('stop', 2), ('start', 4), ('stop', 4), ('start', 6)])
        self.assertEqual(case.ready, 2)
        gap, = self.timeline()
        self.assertEqual((gap['cause'], gap['duration_ms']), ('portal', 4000))

    def test_sleep_during_final_route_check_discards_the_candidate(self):
        case = self.fixture()
        case.changes = {2: dict(Connectivity=2)}

        def route(tick, family, result):
            if family == '-6' and tick in (4, 6):
                self.counter.write_text(str(tick))
            return result

        self.route = route
        case.simulate()
        self.assertEqual(case.ready, 3)
        self.assertEqual(case.events[-1], ('start', 8))
        self.assertTrue(all(child.poll() is not None for child in case.children[:-1]))
        gap, = self.timeline()
        self.assertEqual(gap['duration_ms'], 6000)

    def test_unit_stop_during_final_route_check_fences_replacement(self):
        case = self.fixture(managed=False)

        def route(tick, family, result):
            if tick == 2:
                return '[]'
            if tick == 3:
                case.block = 'stop'
            return result

        self.route = route
        case.simulate(ValueError)
        self.assertEqual(case.events, [('start', 0), ('stop', 2), ('start', 3), ('stop', 3)])
        self.assertNotIn('TUN recovered', case.out.getvalue())

    def test_slow_initial_ready_is_not_treated_as_an_outage(self):
        case = self.fixture()
        query = case.env['query']

        def starting(command, *args, **kwargs):
            raw = query(command, *args, **kwargs)
            if command == '/usr/bin/systemctl' and args[-1] == case.env['CORE'] and case.tick < 3:
                raw = raw.replace('ActiveState=active', 'ActiveState=activating')
            return raw

        case.env['query'] = starting
        self.route = lambda tick, family, result: '[]' if tick < 3 else result
        case.simulate()
        self.assertEqual(case.events, [('start', 0)])
