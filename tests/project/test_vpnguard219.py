"""Address changes during a single activation in the CLI-generated Linux service."""
import json
import os
import subprocess
import unittest

from tests.vpn.linux import test_linuxresume202 as base
from tests.project import test_vpsroute211 as portal


@unittest.skipUnless(os.name == 'posix', 'Private POSIX output directories')
class AddressRecovery(unittest.TestCase):
    def fixture(self, *, managed=True):
        case = portal.PortalRecovery()
        self.addCleanup(case.doCleanups)
        case.setUp()
        if not managed:
            case.write = base.Resume.write.__get__(case)
        case.fixture()
        self.case = case
        self.reads = {}

        def query(command, *args, **kwargs):
            raw = case.query(command, *args, **kwargs)
            if command != '/usr/sbin/ip':
                return raw
            tick, kind = case.tick, args[1]
            key = tick, kind
            self.reads[key] = self.reads.get(key, 0) + 1
            row, = json.loads(raw)
            rows = self.change(tick, kind, row)
            return json.dumps([row] if rows is None else rows)

        case.env['query'] = query
        return case

    def test_loss_of_prefsrc_then_v4_and_v6_replacements(self):
        def change(tick, kind, row):
            if kind == '-4' and tick < 2:
                row['prefsrc'] = '192.0.2.10'
            if kind == 'addr':
                v4, v6 = row['addr_info']
                if tick >= 3:
                    v4['local'] = '192.0.2.11'
                if tick >= 6:
                    v6['local'] = '2001:db8::11'

        self.change = change
        case = self.fixture()
        case.simulate()
        self.assertEqual(case.events, [('start', 0), ('stop', 3), ('start', 4), ('stop', 6), ('start', 7)])
        self.assertEqual(case.ready, 2)
        self.assertEqual(case.out.getvalue(), 'TUN recovered after uplink change\n' * 2)

    def test_temporary_sources_order_lease_timers_and_link_local_do_not_churn(self):
        def change(tick, kind, row):
            temp = f'2001:db8::{tick + 100}'
            if kind == '-6' and tick % 2:
                row['prefsrc'] = temp
            if kind == 'addr':
                v4, v6 = row['addr_info']
                v6.update(mngtmpaddr=True, preferred_life_time=200 - tick)
                row['addr_info'].extend([
                    dict(v6, local=temp, temporary=True),
                    dict(v6, local=f'fe80::{tick + 1}', scope='link'),
                    dict(v6, local=f'2001:db8::{tick + 200}', deprecated=True),
                    dict(v6, local=f'2001:db8::{tick + 300}', tentative=True),
                    dict(v4, local='192.0.2.12', secondary=True),
                ])
                if tick % 2:
                    row['addr_info'].reverse()

        self.change = change
        case = self.fixture()
        case.simulate()
        self.assertEqual(case.events, [('start', 0)])

    def test_conflicts_rename_and_missing_sources_reset_stability(self):
        def change(tick, kind, row):
            if kind == '-6':
                if tick == 2:
                    row['dev'] = 'eth1'
                if tick == 4:
                    return [row, dict(row, dev='eth1')]
            if kind == 'addr':
                if tick == 6:
                    row['ifindex'] = 2
                if tick == 7:
                    row['ifname'] = 'eth1'
                if tick == 8:
                    row['addr_info'][1]['dadfailed'] = True
                if tick == 9:
                    del row['addr_info'][0]

        self.change = change
        case = self.fixture()
        case.changes = {10: dict(Default6=False)}
        case.simulate()
        self.assertEqual(case.events, [('start', 0), ('stop', 2), ('start', 12)])
        self.assertEqual(case.ready, 1)

    def test_stale_route_or_renamed_tap_cannot_authorize_start(self):
        def change(tick, kind, row):
            if kind == '-4':
                row['prefsrc'] = '192.0.2.99'

        self.change = change
        case = self.fixture()
        case.simulate(SystemExit)
        self.change = lambda *_: None
        (case.home / 'eth0' / 'tun_flags').touch()
        case.simulate(SystemExit)
        self.assertEqual(case.events, [])

    def test_address_change_during_last_observation_restarts_stability(self):
        def change(tick, kind, row):
            if kind == 'addr' and (tick, self.reads[tick, kind]) >= (4, 4):
                row['addr_info'][1]['local'] = '2001:db8::12'

        self.change = change
        case = self.fixture()
        case.changes = {2: dict(Connectivity=2)}
        case.simulate()
        self.assertEqual(case.events, [('start', 0), ('stop', 2), ('start', 6)])
        self.assertEqual(case.ready, 1)

    def test_plain_recovery_holds_through_address_and_route_errors(self):
        def change(tick, kind, row):
            if kind == '-6' and tick == 2:
                raise subprocess.TimeoutExpired('ip', 3)
            if kind == 'addr':
                if tick == 4:
                    raise subprocess.CalledProcessError(1, 'ip')
                if tick == 6:
                    return []
                if tick == 7:
                    row['addr_info'] = [None]
                if tick >= 8:
                    row['addr_info'][0]['local'] = '192.0.2.20'

        self.change = change
        case = self.fixture(managed=False)
        case.simulate()
        self.assertEqual(case.events, [('start', 0), ('stop', 2), ('start', 9)])
        self.assertEqual(case.ready, 1)
