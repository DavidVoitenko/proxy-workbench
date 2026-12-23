"""Loopback-only checks of provider revision, write failure and competing supervisors."""
from concurrent.futures import ThreadPoolExecutor
import json
import os
import stat
import threading
import unittest
from unittest.mock import patch

from proxy_workbench.vpn import controller as ctl, core as vpn_core
from proxy_workbench.vpn.exits import Source, parse_exit
from tests.vpn import test_vpn_controller as fixture


@unittest.skipUnless(os.name == 'posix' and hasattr(os, 'O_NOFOLLOW'), 'requires POSIX private modes')
class ProviderRevision(unittest.TestCase):
    def setUp(self):
        self.case = fixture.ControllerTests()
        self.addCleanup(self.case.doCleanups)
        self.case.setUp()  # The existing HTTP fake and offline_network.
        self.core = self.case.core
        self.path = self.case.dir / ctl.PROVIDER_FILE
        self.previous = self.path.read_bytes()
        self.client = self.case.controller()

    def rotated(self):
        return [parse_exit(f'http://PRIVATE-login:PRIVATE-rotated@{host}:8080', source=Source.OWNER_APPROVED)
                for host in ('old-a.invalid', 'old-b.invalid')]

    def test_password_change_needs_a_reload_but_equivalent_input_does_not(self):
        new = self.rotated()
        self.assertEqual(self.case.names(new), self.case.names(self.case.old))
        self.assertIs(self.client.replace(new), ctl.UpdateStatus.APPLIED)
        self.assertTrue(self.path.read_bytes() == vpn_core.render_provider(new).to_bytes())
        self.assertIs(self.client.replace(new[::-1]), ctl.UpdateStatus.APPLIED)
        self.assertEqual(self.core.puts, 1)
        self.core.loaded = self.case.names(fixture.exits('other.invalid'))
        self.case.assertCode('state_mismatch', self.client.replace, new)
        self.assertEqual(self.core.puts, 1)

    def test_same_id_out_of_band_password_change_is_not_confirmed(self):
        new = self.rotated()
        self.case.write_file(new)
        self.case.assertCode('state_mismatch', self.client.replace, new)
        self.assertEqual(self.core.puts, 0)

    def test_changed_file_during_final_get_prevents_a_false_noop(self):
        loaded = ctl.Controller._loaded

        def intervene(client):
            ids = loaded(client)
            doc = json.loads(self.previous)
            doc['proxies'].reverse()
            self.path.write_bytes(json.dumps(doc).encode())
            return ids

        with patch.object(ctl.Controller, '_loaded', intervene):
            self.case.assertCode('state_mismatch', self.client.replace, self.case.old)
        self.assertEqual(self.core.puts, 0)
        self.assertFalse(self.path.read_bytes() == self.previous)

    def test_conflict_after_put_preserves_the_competing_file_and_requires_stop(self):
        other = self.rotated()

        def overwrite(_):
            self.case.write_file(other)
            return []

        self.core.extra = overwrite
        self.case.assertCode('rollback_failed', self.client.replace, fixture.exits('new.invalid'))
        self.assertEqual(self.core.puts, 1)
        self.assertTrue(self.path.read_bytes() == vpn_core.render_provider(other).to_bytes())

    def test_post_rename_sync_failure_restores_file_and_verified_core(self):
        fsync = os.fsync
        failed = False

        def fail_once(fd):
            nonlocal failed
            if stat.S_ISDIR(os.fstat(fd).st_mode) and not failed:
                failed = True
                raise OSError('PRIVATE')
            fsync(fd)

        with patch.object(ctl.os, 'fsync', fail_once):
            self.assertIs(self.client.replace(fixture.exits('new.invalid')), ctl.UpdateStatus.ROLLED_BACK)
        self.assertTrue(failed)
        self.assertTrue(self.path.read_bytes() == self.previous)
        self.assertEqual(self.core.loaded, self.case.names(self.case.old))
        self.assertEqual(self.core.puts, 1)

    def test_second_controller_cannot_publish_while_first_is_waiting_on_put(self):
        other = self.case.controller()
        started, release = threading.Event(), threading.Event()

        def wait(n):
            if n == 1:
                started.set()
                release.wait(5)
            return 204

        self.core.put_status = wait
        with ThreadPoolExecutor(max_workers=1) as pool:
            delayed = pool.submit(self.client.replace, self.rotated())
            try:
                self.assertTrue(started.wait(3))
                self.case.assertCode('state_mismatch', other.replace, self.case.old)
            finally:
                release.set()
            self.assertIs(delayed.result(timeout=5), ctl.UpdateStatus.APPLIED)
        self.assertEqual(self.core.puts, 1)

    def test_identical_pool_is_rechecked_without_publishing_a_new_file(self):
        before = self.path.stat()
        self.assertIs(self.client.replace(self.case.old[::-1]), ctl.UpdateStatus.APPLIED)
        self.assertEqual(self.core.puts, 0)
        self.assertTrue(os.path.samestat(before, self.path.stat()))
        self.assertEqual([row[:2] for row in self.core.requests],
                         [('GET', '/version'), ('GET', '/version'), ('GET', '/providers/proxies/Approved')])

    def test_identical_bytes_in_replaced_directory_cannot_attest_the_session(self):
        import tempfile
        from pathlib import Path
        other = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.case.dir.rename(other / 'original')
        self.case.dir.mkdir(mode=0o700)
        self.case.write_file(self.case.old)
        self.case.assertCode('untrusted_directory', self.client.replace, self.case.old)
        self.assertEqual(self.core.requests, [])

    def test_write_failure_before_rename_needs_no_reload_or_rollback(self):
        with patch.object(ctl.os, 'fsync', side_effect=OSError('PRIVATE')):
            self.case.assertCode('provider_write_failed', self.client.replace, self.rotated())
        self.assertTrue(self.path.read_bytes() == self.previous)
        self.assertEqual([p.name for p in self.case.dir.iterdir()], [ctl.PROVIDER_FILE])
        self.assertIs(self.client.replace(self.case.old), ctl.UpdateStatus.APPLIED)
        self.assertEqual(self.core.puts, 0)

    def test_failed_rollback_cannot_become_a_success_on_the_next_call(self):
        self.core.put_status = lambda n: 500
        self.case.assertCode('rollback_failed', self.client.replace, self.rotated())
        self.assertTrue(self.path.read_bytes() == self.previous)
        self.core.put_status = lambda n: 204
        self.case.assertCode('state_mismatch', self.client.replace, self.case.old)
        self.assertEqual(self.core.puts, 2)
