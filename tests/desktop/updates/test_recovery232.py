"""Interrupted Desktop approvals. OS launches are inert, all files disposable."""
from contextlib import closing
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from proxy_workbench.base import local_files as corporate_bundle
from proxy_workbench.base.storage import db
from proxy_workbench.desktop import host as desktop
from proxy_workbench.desktop.updates import desktop_database as database
from proxy_workbench.desktop.updates import desktop_receipt as receipt
from proxy_workbench.delivery import update_preflight_recovery as recovery
from tests.desktop.updates import test_installer171 as windows, test_restore231 as large
from tests.support.web_support import ServerFixture


class ApprovedRetry(unittest.TestCase):
    def setUp(self):
        case = self.case = windows.Installer()
        self.addCleanup(lambda: self.assertTrue(case.doCleanups()))
        case.setUp()
        self.finish = case.shutdown()
        self.db = large.populate(case.home)
        self.enterContext(patch.object(database.records, 'MAX_MANIFEST_BYTES', 10240))
        self.folder = case.home / receipt.DIRECTORY
        self.record = self.folder / receipt.FILE
        entry = json.loads(case.path.read_bytes())['entries'][case.package.name]
        receipt.save(case.home, receipt.prepare(case.home), entry, windows.native.CERT.lower(),
                     '11' * 32, lambda: None)
        self.original = self.record.read_bytes()

    def restart(self):
        # Obtain new package checks and a new single-use install token through
        # the ordinary loopback API. Never replay the old finish closure.
        case = self.case
        case.server = ServerFixture(case.home)
        self.addCleanup(lambda server=case.server: server.close())
        case.service = case.server.app.version_notice
        case.service.catalog._clock = lambda: case.now
        case.machine = SimpleNamespace(quit=Mock(return_value=True), app=case.server.app)
        case.service.catalog.bind_installer(case.machine)
        case.prompt.reset_mock()
        finish = case.shutdown()
        # The fixture probes the existing WAL database after stopping Desktop.
        # Close the last SQLite writer normally before requesting handoff.
        with closing(db.connect(self.db)):
            pass
        return finish()

    def interrupted(self):
        with patch.object(receipt, 'save', side_effect=OSError) as save:
            self.assertEqual(self.finish(), 1)
        # A refusal before the simulated write failure is not an interrupted approval.
        self.assertEqual(save.call_count, 1, self.case.prompt.call_args_list)
        self.case.launch.assert_not_called()
        self.assertEqual(self.record.read_bytes(), self.original)
        self.point = self.case.point()
        self.digest = desktop.sha256_file(self.point)
        self.file = self.folder / ('contents-' + self.digest)
        self.gui = self.point.with_suffix('') / 'proxy-workbench-gui.exe'
        self.assertEqual(self.file.stat().st_size, 1003 * 32)
        marker, = self.folder.glob('.retry-*')
        self.assertEqual(marker.stat().st_size, 144)
        self.assertNotIn(self.case.password.encode(), marker.read_bytes())
        self.assertEqual(self.finish(), 1)

    def test_new_confirmation_reuses_verified_point_and_evidence(self):
        self.interrupted()
        original = [path.stat() for path in (self.point, self.gui, self.file)]
        self.case.prompt.return_value = False
        with patch.object(recovery, '_seal', side_effect=AssertionError):
            self.assertEqual(self.restart(), 0, self.case.prompt.call_args_list)
            self.case.launch.assert_not_called()
            self.assertEqual(self.record.read_bytes(), self.original)
            self.case.prompt.return_value = True
            self.assertEqual(self.restart(), 0, self.case.prompt.call_args_list)
        self.case.prompt.assert_called_once()
        self.assertTrue(self.case.prompt.call_args.kwargs['confirm'])
        self.assertIn(self.digest, self.case.prompt.call_args.args[0])
        self.case.launch.assert_called_once_with(self.case.package)
        for path, before in zip((self.case.point(), self.gui, self.file), original):
            self.assertTrue(os.path.samestat(before, path.stat()))
            self.assertEqual(path.stat().st_mtime_ns, before.st_mtime_ns)
        saved = json.loads(self.record.read_bytes())
        self.assertEqual(saved['recovery_sha256'], self.digest)
        self.assertEqual(saved['database_v1']['sha256'], desktop.sha256_file(self.file))
        self.assertEqual(database.inspect(self.case.home, saved), 'ready')

    def test_reject_wrong_password_and_same_size_damage(self):
        self.interrupted()
        with patch.object(self.case, 'password', 'some other password'):
            self.assertEqual(self.restart(), 1)
        for path in (self.file, self.gui, self.point):
            original = path.read_bytes()
            damaged = original[:-1] + bytes([original[-1] ^ 1])
            path.write_bytes(damaged)
            self.assertEqual(self.restart(), 1)
            self.assertEqual(path.read_bytes(), damaged)
            self.assertEqual(self.record.read_bytes(), self.original)
            self.case.launch.assert_not_called()
            path.write_bytes(original)

    def test_directory_sync_failure_then_retry(self):
        if os.name == 'nt':
            self.skipTest('directory fsync on POSIX')
        sync = os.fsync
        failures = []

        def fail_once(fd):
            if (not failures and os.path.samestat(self.folder.stat(), os.fstat(fd))
                    and list(self.folder.glob('contents-*'))):
                failures.append(True)
                raise OSError
            sync(fd)

        with patch.object(os, 'fsync', side_effect=fail_once):
            self.assertEqual(self.finish(), 1)
        self.assertTrue(failures)
        self.case.launch.assert_not_called()
        self.assertEqual(self.record.read_bytes(), self.original)
        point = self.case.point()
        self.assertEqual(self.restart(), 0, self.case.prompt.call_args_list)
        self.assertEqual(self.case.point(), point)
        self.case.launch.assert_called_once()

    def test_changed_snapshot_creates_a_distinct_point_after_approval(self):
        self.interrupted()
        with closing(db.connect(self.db)) as conn:
            conn.execute("UPDATE profiles SET config='{}'")
        before = self.file.read_bytes()
        self.assertEqual(self.restart(), 0, self.case.prompt.call_args_list)
        self.assertEqual(self.file.read_bytes(), before)
        saved = json.loads(self.record.read_bytes())
        self.assertNotEqual(saved['recovery_sha256'], self.digest)
        self.assertEqual(len(list(self.case.root.glob('pre-update-*.pwr'))), 2)
        self.assertEqual(database.inspect(self.case.home, saved), 'ready')

    def test_foreign_record_is_preserved(self):
        self.record.write_bytes(b'unrelated')
        self.assertEqual(self.finish(), 1)
        self.case.launch.assert_not_called()
        self.assertEqual(self.record.read_bytes(), b'unrelated')

    def test_newer_receipt_wins(self):
        self.interrupted()

        def change(text, *, confirm=False):
            if confirm:
                self.record.write_bytes(b'new data')
            return True

        self.case.prompt.side_effect = change
        self.assertEqual(self.restart(), 1)
        self.case.launch.assert_not_called()
        self.assertEqual(self.record.read_bytes(), b'new data')


class FileRecovery(unittest.TestCase):
    def setUp(self):
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.directory = self.folder.lstat()
        self.digest = '09' * 32
        self.path = self.folder / ('contents-' + self.digest)

    def publish(self):
        return database._write_file(self.folder, self.directory, self.digest, 1, iter([b'x' * 32] * 1000))

    def test_partial_write_killed_process(self):
        code = """
import os, sys
from pathlib import Path
from proxy_workbench.desktop.updates import desktop_database as db
folder = Path(sys.argv[1])
def interrupted():
    for i in range(500):
        yield b'x' * 32
    os._exit(63)
db._write_file(folder, folder.lstat(), sys.argv[2], 1, interrupted())
"""
        result = subprocess.run([sys.executable, '-B', '-c', code, self.folder, self.digest],
                                capture_output=True, timeout=30)
        self.assertEqual(result.returncode, 63, result.stderr)
        self.assertFalse(self.path.exists())
        partial, = self.folder.glob('.contents-*')
        before = partial.read_bytes()
        self.assertEqual(self.publish()['sha256'], hashlib.sha256(b'x' * 32000).hexdigest())
        self.assertEqual(before, partial.read_bytes())

    def test_no_overwrite_even_if_target_appears_at_rename(self):
        publish = corporate_bundle._publish

        def interpose(*args):
            self.path.write_bytes(b'foreign')
            publish(*args)

        with patch.object(corporate_bundle, '_publish', side_effect=interpose), self.assertRaises(OSError):
            self.publish()
        self.assertEqual(self.path.read_bytes(), b'foreign')

    def test_parent_replacement_and_link_refused(self):
        self.publish()
        other = self.folder / 'another'
        os.link(self.path, other)
        with self.assertRaises(ValueError):
            self.publish()
        self.assertEqual(self.path.read_bytes(), b'x' * 32000)
        self.folder = self.folder / 'replaced'
        self.folder.mkdir(mode=0o700)
        with self.assertRaises(database.check.Refusal):
            self.publish()
        self.assertEqual(list(self.folder.iterdir()), [])
