"""Reconcile a lost restore response against independent records, before first launch."""
from contextlib import redirect_stderr
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch

from proxy_workbench.base.storage import db
from proxy_workbench.desktop import host as desktop
from proxy_workbench.desktop.updates import portable_profile
from tests.desktop.updates import test_portableupgrade208 as linux, test_upgrade226 as windows
from tests.desktop.updates.test_portable_acceptance150 import ROOT, kit, snapshot
from tests.desktop.updates.test_winportable209 import upgrade


def untouched(root):
    # Include directory and inode changes to catch temporary writes and replacements.
    entries = snapshot(root)
    metadata = {}
    for rel in ('.', *entries):
        info = (root / rel).lstat()
        metadata[rel] = (info.st_ino, info.st_mode, info.st_mtime_ns, info.st_ctime_ns)
    return entries, metadata


@unittest.skipUnless(os.name == 'posix' and os.geteuid() != 0, 'Requires ordinary POSIX permissions')
class PublishedImage(unittest.TestCase):
    def setUp(self):
        linux.AppImageUpgrade.setUp(self)
        self.vault = self.root / 'Vault'
        self.saved = self.run_cli('--backup-appimage', self.current, '--into', self.vault, apply=True)
        self.trust = ['--backup-id', self.saved['backup_id']]
        self.run_cli('--restore-appimage', self.vault / self.current.name, '--into', self.dest,
                     *self.trust, apply=True)
        self.pair = self.dest / self.current.name
        self.restored = self.dest / self.base.name / 'data'

    def run_cli(self, *args, error=None, apply=False):
        command = [sys.executable, '-B', ROOT / 'packaging/verify_portable_linux.py',
                   '--current-sha256', self.old_hash, *args]
        result = subprocess.run(command, cwd=self.root, capture_output=True, text=True, timeout=40)
        self.assertNotIn('private-canary', result.stdout + result.stderr)
        self.assertEqual(result.returncode, 2 if error else 0, result.stderr)
        if error:
            self.assertEqual(result.stdout, '')
            self.assertIn(error, result.stderr)
            return
        report = json.loads(result.stdout)
        if apply:
            return self.run_cli(*args, '--confirm', report['plan_id'])
        return report

    def verify(self, *extra, error=None):
        before = untouched(self.root)
        report = self.run_cli('--verify-restored-appimage', self.pair, *self.trust, *extra, error=error)
        self.assertEqual(untouched(self.root), before)
        return report

    def test_without_original_or_backup_no_launch_or_writes(self):
        self.vault.rename(self.root / 'Offline')
        self.current.rename(self.root / 'Unavailable')
        self.base.rename(self.root / 'Unavailable.profile')
        for _ in range(2):
            report = self.verify()
            self.assertEqual(report['status'], 'verified')
            self.assertEqual(report['action'], 'verify-restored')
            self.assertEqual(report['data'], str(self.restored))
            self.assertEqual(report['image'], str(self.pair))
            for field in ('schema', 'profile_bytes', 'sha256', 'arch', 'backup_id'):
                self.assertEqual(report[field], self.saved[field])
            self.assertNotIn('plan_id', report)
        self.verify('--confirm', '0' * 64, error='verification requires')
        self.verify('--into', self.vault, error='verification requires')
        self.trust = []
        self.verify(error='verification requires')

    def test_not_a_backup_or_staging_folder_or_mixed_profile(self):
        self.pair = self.vault / self.current.name
        self.verify(error='executable_restored_image_required')
        stage = self.root / '.pwb-recovery-test'
        stage.mkdir(mode=0o700)
        moved = self.dest.rename(stage / 'copy')
        self.pair = moved / self.current.name
        self.verify(error='incomplete_installation')
        moved.rename(self.dest)
        self.pair = self.dest / self.current.name
        (self.dest / 'extra').touch()
        self.verify(error='unexpected_restore_contents')
        (self.dest / 'extra').unlink()
        (self.restored / 'cache').chmod(0o755)
        self.verify(error='data_not_private')
        (self.restored / 'cache').chmod(0o700)
        (self.restored / 'core').chmod(0o744)
        self.verify(error='data_not_private')
        (self.restored / 'core').chmod(0o700)
        (self.restored / 'core').write_bytes(b'changed')
        self.verify(error='backup_id_mismatch')
        (self.restored / desktop.PORTABLE_PROFILE_ID).write_bytes(b'bad')
        self.verify(error='invalid_profile')
        self.pair.write_bytes(b'bad')
        self.verify(error='sha256_mismatch')

    def test_saved_records_busy_link_and_pending_database(self):
        import fcntl

        with (self.restored / self.lock.name).open('rb') as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            self.verify(error='instance_running')
        wal = self.restored / (db.DB_FILENAME + '-wal')
        wal.touch()
        self.verify(error='pending_wal_changes')
        wal.unlink()
        (self.restored / 'link').symlink_to(self.core)
        self.verify(error='unsafe_path')
        (self.restored / 'link').unlink()
        self.trust[-1] = '0' * 64
        self.verify(error='backup_id_mismatch')
        self.old_hash = '0' * 64
        self.verify(error='sha256_mismatch')


@unittest.skipUnless(os.name == 'posix', 'Offline Windows simulation')
class PublishedKit(unittest.TestCase):
    args = windows.WindowsRecovery.args
    cli = windows.WindowsRecovery.cli
    confirm = windows.WindowsRecovery.confirm

    def setUp(self):
        windows.WindowsRecovery.setUp(self)
        self.saved = self.confirm()
        windows.WindowsRecovery.restore(self, self.saved)
        self.confirm()
        self.options = ['verify-restored', str(self.vault / self.old.name),
                        '--current', str(self.destination), '--backup-id', self.saved['backup_id'], *self.trust]
        self.kernel = self.enterContext(patch.object(upgrade.ctypes, 'WinDLL', create=True)).return_value
        self.kernel.CreateFileW.return_value = 123
        self.publisher.reset_mock()
        self.sdk.reset_mock()
        self.restored = self.destination / 'data'
        for module, name in ((upgrade, '_copy'), (kit, 'install_kit'), (portable_profile, '_storage_probe'),
                             (upgrade.store, '_publish_dir_noreplace')):
            self.enterContext(patch.object(module, name, side_effect=AssertionError('unexpected write')))

    def verify(self, error=None):
        before = untouched(self.root)
        report = self.cli(error=error)
        self.assertEqual(untouched(self.root), before)
        return report

    def test_uses_only_zip_and_trusted_records_and_checks_both_executables(self):
        self.source.rename(self.root / 'Unavailable')
        (self.vault / 'data').rename(self.root / 'Offline')
        report = self.verify()
        self.assertEqual(report['status'], 'verified')
        self.assertEqual(report['action'], 'verify-restored')
        self.assertEqual(report['current'], str(self.destination))
        self.assertEqual(report['data'], str(self.restored))
        self.assertNotIn('plan_id', report)
        for key in ('schema', 'profile_bytes', 'version', 'sha256', 'publisher', 'backup_id'):
            self.assertEqual(report[key], self.saved[key])
        self.assertEqual(self.sdk.call_count, 2)
        self.assertEqual({call.args[0] for call in self.publisher.call_args_list},
                         {self.destination / name for name in kit.SUBSYSTEMS})
        for call in self.publisher.call_args_list:
            self.assertEqual(call.args[1], 'F' * 40)
            self.assertTrue(call.kwargs['timestamp'])
        for call in self.kernel.CreateFileW.call_args_list:
            self.assertEqual(call.args[4], 3)  # OPEN_EXISTING
        self.assertEqual(self.kernel.CloseHandle.call_count, self.kernel.CreateFileW.call_count)
        for extra in (['--confirm', '0' * 64], ['--into', str(self.root / 'Other')]):
            with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as exc:
                kit.main(self.options + extra)
            self.assertEqual(exc.exception.code, 2)

    def test_untrusted_or_unavailable_proof(self):
        self.publisher.side_effect = upgrade.signing.SigningError('unsigned')
        self.verify('windows_signature_failed')
        self.publisher.side_effect = None
        self.sdk.return_value = subprocess.CompletedProcess([], 1)
        self.verify('windows_signature_failed')
        self.sdk.return_value = subprocess.CompletedProcess([], 0)
        for index, wrong in ((5, '0' * 64), (-1, 'A' * 40), (7, '0' * 64)):
            saved = self.options[index]
            self.options[index] = wrong
            self.verify('kit_verification_failed' if index == 7 else 'backup_id_mismatch')
            self.options[index] = saved
        Path(self.options[1]).write_bytes(b'wrong')
        self.verify('kit_verification_failed')

    def test_non_windows_process_and_changed_tree(self):
        result = subprocess.run([sys.executable, '-B', ROOT / 'packaging/build_portable.py', *self.options],
                                cwd=self.root, capture_output=True, text=True, timeout=40)
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertEqual(json.loads(result.stderr)['error'], 'windows_python_313_x64_required')
        original = upgrade.check._database

        def race(data):
            schema = original(data)
            (data / 'personal').write_bytes(b'changed')
            return schema

        with patch.object(upgrade.check, '_database', side_effect=race):
            self.cli(error='source_changed')

    def test_marker_receipt_executables_and_incomplete_tree(self):
        flag = self.destination / portable_profile.INCOMPLETE_PROFILE
        flag.touch()
        self.verify('incomplete_installation')
        flag.unlink()
        receipt = self.destination / kit.INSTALL_RECEIPT
        raw = receipt.read_bytes()
        receipt.write_bytes(raw.replace(self.old_sha.encode(), b'0' * 64))
        self.verify('install_receipt_mismatch')
        receipt.unlink()
        self.verify('install_receipt_mismatch')
        receipt.write_bytes(raw)
        for name in kit.MEMBERS:
            path = self.destination / name
            raw = path.read_bytes()
            path.write_bytes(raw + b' ')
            self.verify('installed_kit_mismatch')
            path.write_bytes(raw)
        (self.restored / desktop.PORTABLE_PROFILE_ID).write_bytes(b'wrong')
        self.verify('invalid_profile')

    def test_private_and_closed_with_supported_database(self):
        self.denied = self.restored / 'personal'
        self.verify('restore_verification_failed')
        self.denied = None
        self.kernel.CreateFileW.side_effect = lambda path, *_: -1 if path.endswith(db.DB_FILENAME) else 123
        self.verify('required_access_denied')
        self.kernel.CreateFileW.side_effect = None
        with patch.object(db, 'SCHEMA_VERSION', 0):
            self.verify('database_not_verified')
        lock = self.restored / 'workbench.lock'
        lock.touch()
        self.verify('unexpected_runtime_lock')
        lock.unlink()
        wal = self.restored / (db.DB_FILENAME + '-wal')
        wal.touch()
        self.verify('pending_wal_changes')
        wal.unlink()
        (self.destination / 'cache/empty').rmdir()
        self.verify('backup_id_mismatch')
        (self.destination / 'cache/empty').mkdir(mode=0o700)
        (self.destination / 'logs/run.log').write_bytes(b'changed')
        self.verify('backup_id_mismatch')
