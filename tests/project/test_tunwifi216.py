"""Wi-Fi roaming in the CLI-generated, NetworkManager-aware Linux supervisor."""
import os
import unittest

from tests.project import test_vpsroute211 as portal


AP = portal.ROOT + '/AccessPoint/'


@unittest.skipUnless(os.name == 'posix', 'Private POSIX output directories')
class WifiRecovery(unittest.TestCase):
    def setUp(self):
        case = portal.PortalRecovery()
        self.addCleanup(case.doCleanups)
        case.setUp()
        case.fixture()
        self.case = case

    def test_roaming_without_a_new_activation_waits_for_stable_association(self):
        case = self.case
        case.changes = {tick: dict(ActiveAccessPoint=AP + str(min(tick, 4))) for tick in range(2, 14)}
        case.simulate()
        self.assertEqual(case.events, [('start', 0), ('stop', 2), ('start', 5)])
        self.assertEqual(case.ready, 1)
        self.assertIn('TUN recovered after uplink change', case.out.getvalue())
        self.assertNotIn(AP, case.out.getvalue())

    def test_unassociated_wifi_blocks_start_and_resets_recovery(self):
        case = self.case
        case.changes = {0: dict(ActiveAccessPoint='/')}
        case.simulate(SystemExit)
        self.assertEqual(case.events, [])
        case.changes = {2: dict(ActiveAccessPoint='/'),
                        4: dict(ActiveAccessPoint=portal.ROOT + '/Devices/2')}
        case.simulate()
        self.assertEqual(case.events, [('start', 0), ('stop', 2), ('start', 6)])

    def test_roam_during_final_connectivity_read_invalidates_sample(self):
        case = self.case
        case.changes = {2: dict(Connectivity=2)}

        def query(command, *args, **kwargs):
            if case.tick == 4 and args[-1] == 'ActiveAccessPoint' and case.samples.get(4) == 2:
                case.changes[4] = dict(ActiveAccessPoint=AP + '3')
            return case.query(command, *args, **kwargs)

        case.env['query'] = query
        case.simulate()
        self.assertEqual(case.events, [('start', 0), ('stop', 2), ('start', 6)])
        self.assertEqual(case.ready, 1)

    def test_ethernet_does_not_require_an_access_point(self):
        case = self.case
        case.changes = {tick: dict(Type='802-3-ethernet', ActiveAccessPoint='/') for tick in range(14)}
        case.simulate()
        self.assertEqual(case.events, [('start', 0)])
