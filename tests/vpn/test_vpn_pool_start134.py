"""Start the watcher against a private provider file and a loopback controller."""
from dataclasses import replace
import os
import unittest
from unittest.mock import Mock, patch

from proxy_workbench.vpn import controller as ctl
from proxy_workbench.vpn.pool_update import PoolStopRequired, PoolSupervisor
from tests.vpn import test_vpn_controller as wire, test_vpn_pool_update as fixture


@unittest.skipUnless(os.name == 'posix' and hasattr(os, 'O_NOFOLLOW'), 'requires POSIX private modes')
class StartingProvider(unittest.TestCase):
    record = fixture.RefreshTests.record
    approve = fixture.RefreshTests.approve

    def setUp(self):
        fixture.RefreshTests.setUp(self)
        self.case = wire.ControllerTests()
        self.addCleanup(lambda: self.assertTrue(self.case.doCleanups()))
        self.case.setUp()
        self.approve(self.first, self.second)
        self.exits = self.pool.resolve()
        self.rotated = [replace(e, entry=replace(e.entry, password='PRIVATE-replaced')) for e in self.exits]
        self.assertEqual(self.case.names(self.exits), self.case.names(self.rotated))
        self.case.write_file(self.exits)
        self.case.core.loaded = self.case.names(self.exits)
        self.path = self.case.dir / ctl.PROVIDER_FILE
        self.stop = Mock()

    def watch(self, controller):
        watcher = PoolSupervisor(self.pool, controller, stop_session=self.stop)
        self.addCleanup(watcher.close)
        return watcher

    def refused(self, controller):
        watcher = self.watch(controller)
        with self.assertRaisesRegex(PoolStopRequired, '^pool_stop_required$') as error:
            watcher.start()
        self.assertIsNone(error.exception.__context__)
        self.stop.assert_called_once_with()
        self.assertEqual(watcher.status(), dict(state='stopped', reason='pool_stop_required', members=0, updates=0))
        self.assertEqual(self.case.core.puts, 0)
        self.assertFalse(self.pool._approved)

    def test_password_mismatch_at_construction_is_not_fixed_by_overwrite(self):
        self.case.write_file(self.rotated)
        previous = self.path.read_bytes()
        self.refused(self.case.controller())
        self.assertTrue(self.path.read_bytes() == previous)
        self.assertEqual(self.case.core.requests, [])

    def test_file_replaced_after_pin_even_with_same_credentials(self):
        controller = self.case.controller()
        self.path.rename(self.path.with_name('before'))
        self.case.write_file(self.exits)
        self.refused(controller)
        self.assertEqual(self.case.core.requests, [])

    def test_substitution_during_readback_aborts_start(self):
        loaded = ctl.Controller._loaded

        def swap(client):
            ids = loaded(client)
            self.case.write_file(self.rotated)
            return ids

        with patch.object(ctl.Controller, '_loaded', swap):
            self.refused(self.case.controller())
        self.assertEqual(len(self.case.core.requests), 3)

    def test_loaded_ids_must_also_match(self):
        self.case.core.loaded = self.case.names(self.exits[:1])
        self.refused(self.case.controller())

    def test_start_is_read_only_and_uses_one_provider_get(self):
        before = self.path.stat()
        watch = self.watch(self.case.controller())
        watch.start()
        self.assertEqual(watch.status(), dict(state='running', reason='', members=2, updates=0))
        self.stop.assert_not_called()
        self.assertEqual([r[:2] for r in self.case.core.requests],
                         [('GET', '/version'), ('GET', '/version'), ('GET', '/providers/proxies/Approved')])
        self.assertEqual(ctl._revision(self.path.stat()), ctl._revision(before))
        self.assertTrue(all(not r[-1] for r in self.case.core.requests))
