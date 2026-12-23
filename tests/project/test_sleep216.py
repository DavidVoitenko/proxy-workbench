"""Exercise the generated supervisor when s2idle advances both clocks."""
import os
import unittest

from tests.project import test_vpsroute211 as portal


@unittest.skipUnless(os.name == 'posix', 'Private POSIX output directories')
class GuestSuspend(unittest.TestCase):
    def setUp(self):
        case = portal.PortalRecovery()
        self.addCleanup(case.doCleanups)
        case.setUp()
        case.fixture()
        self.case = case
        self.counter = case.home / 'success'
        case.env['SUSPEND_COUNT'] = self.counter

    def trace(self, samples):
        def advance(seconds):
            self.case.advance(seconds)
            if self.case.tick in samples:
                self.counter.write_text(samples[self.case.tick], encoding='ascii')

        self.case.env['time'].sleep = advance

    def test_repeated_idle_sleep_resets_stability_on_same_activation(self):
        self.counter.write_text('0\n')
        self.trace({2: '1\n', 3: '2\n'})
        self.case.simulate()
        # A second sleep during stabilization invalidates the first sample.
        self.assertEqual(self.case.events, [('start', 0), ('stop', 2), ('start', 4)])
        self.assertEqual(self.case.ready, 1)
        self.assertEqual(self.case.out.getvalue(), 'TUN recovered\n')

    def test_read_error_does_not_discard_last_successful_sample(self):
        self.counter.write_text('12\n')
        self.trace({1: '', 2: '13\n'})
        self.case.changes = {3: dict(Connectivity=2)}
        self.case.simulate()
        self.assertEqual(self.case.events, [('start', 0), ('stop', 2), ('start', 5)])

    def test_counter_change_cannot_authorize_replacement_under_changed_guard(self):
        self.counter.write_text('9\n')
        self.trace({3: '10\n'})
        self.case.block = 'table'
        self.case.simulate(ValueError)
        self.assertEqual(self.case.events, [('start', 0), ('stop', 3)])
        self.assertEqual(self.case.ready, 0)

    def test_kernel_without_counter_still_detects_clock_gap(self):
        self.case.env['now'] = lambda: self.case.tick + (6 if self.case.tick >= 2 else 0)
        self.case.simulate()
        self.assertEqual(self.case.events, [('start', 0), ('stop', 2), ('start', 3)])
