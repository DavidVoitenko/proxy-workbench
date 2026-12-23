"""Overlapping private pool updates with a delayed synthetic controller."""
from concurrent.futures import ThreadPoolExecutor
import threading
import unittest
from unittest.mock import Mock

from proxy_workbench.vpn.controller import Controller, UpdateStatus
from proxy_workbench.vpn.exits import VpnError
from proxy_workbench.vpn.personal import MAX_AGE, PersonalPool
from proxy_workbench.vpn.pool_update import PoolStopRequired, refresh
from tests.vpn import test_vpn_pool_update as fixture


class OverlapTests(unittest.TestCase):
    setUp = fixture.RefreshTests.setUp
    record = fixture.RefreshTests.record
    approve = fixture.RefreshTests.approve

    def test_expiry_during_delayed_replace_never_commits_a_newer_subset_first(self):
        self.approve(self.first, self.second)
        started, release = threading.Event(), threading.Event()
        writes = []

        def replace(exits):
            if len(exits) == 2:
                started.set()
                if not release.wait(5):
                    raise AssertionError('controller timed out')
            writes.append(len(exits))
            return UpdateStatus.APPLIED

        self.controller.replace.side_effect = replace
        with ThreadPoolExecutor(max_workers=2) as workers:
            delayed = workers.submit(refresh, self.pool, self.controller)
            try:
                self.assertTrue(started.wait(2))
                self.now += MAX_AGE - 90  # Only the first admission expires.
                newer = workers.submit(refresh, self.pool, self.controller)
                with self.assertRaises(PoolStopRequired):
                    newer.result(timeout=2)
                with self.assertRaisesRegex(VpnError, '^approval_required$'):
                    self.pool.resolve()
            finally:
                release.set()
            with self.assertRaises(PoolStopRequired):
                delayed.result(timeout=2)
        self.assertEqual(writes, [2])
        self.assertEqual(self.controller.replace.call_count, 1)
        self.record(self.first)
        self.record(self.second)
        with self.assertRaises(PoolStopRequired):
            refresh(self.pool, self.controller)
        self.assertEqual(self.controller.replace.call_count, 1)
        self.approve(self.second)
        self.assertIs(refresh(self.pool, self.controller), UpdateStatus.APPLIED)
        self.assertEqual(writes, [2, 1])

    def test_interruption_then_new_session_is_isolated_from_late_reply(self):
        self.approve(self.first)
        started, release = threading.Event(), threading.Event()

        def delayed_replace(exits):
            started.set()
            if not release.wait(5):
                raise AssertionError('controller timed out')
            return UpdateStatus.APPLIED

        self.controller.replace.side_effect = delayed_replace
        with ThreadPoolExecutor(max_workers=1) as workers:
            delayed = workers.submit(refresh, self.pool, self.controller)
            try:
                self.assertTrue(started.wait(2))
                self.pool.revoke()  # Supervisor interrupts the old session.
                self.approve(self.second)
                with self.assertRaises(PoolStopRequired):
                    refresh(self.pool, self.controller)
                self.assertEqual(self.controller.replace.call_count, 1)

                fresh = PersonalPool(self.desk, clock=lambda: self.now)
                row = {k: self.second[k] for k in ('id', 'revision', 'storage')}
                fresh.approve([row], confirm=True)
                controller = Mock(spec=Controller)
                controller.replace.return_value = UpdateStatus.APPLIED
                self.assertIs(refresh(fresh, controller), UpdateStatus.APPLIED)
            finally:
                release.set()
            with self.assertRaises(PoolStopRequired):
                delayed.result(timeout=2)
        with self.assertRaisesRegex(VpnError, '^approval_required$'):
            self.pool.resolve()
        self.assertEqual(fresh.resolve(), controller.replace.call_args.args[0])
