"""DHCP lease replacement on one link in the generated Linux supervisor."""
import json
import os
import unittest

from tests.project import test_vpsroute211 as portal


@unittest.skipUnless(os.name == 'posix', 'Private POSIX output directories')
class LeaseRecovery(unittest.TestCase):
    def setUp(self):
        case = portal.PortalRecovery()
        self.addCleanup(case.doCleanups)
        case.setUp()
        case.fixture()
        self.case = case

    def routes(self, source):
        case = self.case
        counts = {}

        def query(command, *args, **kwargs):
            raw = case.query(command, *args, **kwargs)
            if command != '/usr/sbin/ip':
                return raw
            if args[1] == 'addr':
                device, = json.loads(raw)
                # Keep the address set constant to isolate the route's selection.
                device['addr_info'].extend(dict(device['addr_info'][0], local='192.0.2.' + last)
                                           for last in ('11', '12'))
                return json.dumps([device])
            if args[1] != '-4':
                return raw
            tick = case.tick
            counts[tick] = counts.get(tick, 0) + 1
            route, = json.loads(raw)
            route.update(protocol='dhcp', prefsrc=source(tick, counts[tick]), metric=600 + tick)
            return json.dumps([route])

        case.env['query'] = query

    def test_new_source_with_same_gateway_and_ap_requires_a_stable_lease(self):
        self.routes(lambda tick, _: '192.0.2.10' if tick < 2 else
                    '192.0.2.11' if tick < 3 else '192.0.2.12')
        case = self.case
        case.simulate()
        self.assertEqual(case.events, [('start', 0), ('stop', 2), ('start', 4)])
        self.assertEqual(case.ready, 1)
        self.assertNotIn('192.0.2.', case.out.getvalue())

    def test_lease_changes_during_prelaunch_check_after_portal(self):
        case = self.case
        case.changes = {2: dict(Ip4Connectivity=2)}
        self.routes(lambda tick, read: '192.0.2.10' if (tick, read) < (4, 4) else '192.0.2.11')
        case.simulate()
        self.assertEqual(case.events, [('start', 0), ('stop', 2), ('start', 6)])
        self.assertEqual(case.ready, 1)

    def test_renewal_and_metric_changes_alone_do_not_consume_attempts(self):
        self.routes(lambda tick, _: '192.0.2.10')
        self.case.simulate()
        self.assertEqual(self.case.events, [('start', 0)])
