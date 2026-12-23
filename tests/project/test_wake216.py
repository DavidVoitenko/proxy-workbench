"""Portal recovery must also survive a failed first main-route sample."""
import os
import subprocess
import unittest

from tests.project import test_vpsroute211 as portal


@unittest.skipUnless(os.name == 'posix', 'Private POSIX output directories')
class RouteDetection(unittest.TestCase):
    def setUp(self):
        case = portal.PortalRecovery()
        self.addCleanup(case.doCleanups)
        case.setUp()
        case.fixture()
        self.case = case

    def test_interrupted_route_read_fences_core_and_resets_stability(self):
        case = self.case
        calls = {}

        def query(command, *args, **kwargs):
            if command == '/usr/sbin/ip' and args[1] == '-4':
                calls[case.tick] = calls.get(case.tick, 0) + 1
                if case.tick == 2:
                    raise FileNotFoundError(command)
                if case.tick == 4:
                    raise subprocess.TimeoutExpired(command, 1)
                if case.tick == 6 and calls[case.tick] == 3:
                    # First route read of the final pre-launch sample.
                    raise subprocess.CalledProcessError(1, command)
                if case.tick == 7:
                    return '['
            return case.query(command, *args, **kwargs)

        case.env['query'] = query
        case.changes = {8: dict(Connectivity=2)}
        case.simulate()
        self.assertEqual(case.events, [('start', 0), ('stop', 2), ('start', 10)])
        self.assertEqual(case.ready, 1)
        self.assertEqual(case.out.getvalue().count('TUN paused'), 1)
        self.assertNotIn('/usr/sbin/ip', case.out.getvalue())

    def test_unavailable_route_reader_cannot_start_or_extend_window(self):
        case = self.case
        available = False

        def query(command, *args, **kwargs):
            if command == '/usr/sbin/ip' and (not available or case.tick):
                raise FileNotFoundError(command)
            return case.query(command, *args, **kwargs)

        case.env['query'] = query
        with self.assertRaisesRegex(SystemExit, 'start blocked'):
            case.env['supervise']()
        self.assertEqual(case.events, [])
        available = True
        case.env['now'] = lambda: case.tick + (121 if case.tick >= 3 else 0)
        case.simulate(SystemExit)
        self.assertEqual(case.events, [('start', 0), ('stop', 1)])
        self.assertEqual(case.ready, 0)
