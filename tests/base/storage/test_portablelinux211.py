"""Exercise AppImage backup and recovery with a simulated mount and real CLI."""
import json
import os
from pathlib import Path
import subprocess
import sys
import unittest

from proxy_workbench.base.storage import db
from tests.desktop.updates import test_portable_acceptance150 as fixture
from tests.desktop.updates.test_portableupgrade208 import image


# Inject ENOSPC after the staged copy has been written, without filling a disk.
FULL = """
import errno, runpy, sys
from pathlib import Path
from proxy_workbench.desktop.updates import portable_profile
def fail(data):
    assert (data / 'private').is_file()
    raise OSError(errno.ENOSPC, 'full')
portable_profile._storage_probe = fail
sys.argv = sys.argv[1:]
sys.path.insert(0, str(Path(sys.argv[0]).parent))
runpy.run_path(sys.argv[0], run_name='__main__')
"""


@unittest.skipUnless(os.name == 'posix' and os.geteuid() != 0, 'Requires ordinary POSIX permissions')
class AppImageRecovery(unittest.TestCase):
    launch = fixture.PortableAcceptance.launch

    def setUp(self):
        fixture.PortableAcceptance.setUp(self)
        self.linux = True
        self.image = 'Моя копия.AppImage'
        self.mount = self.work / 'mount'
        (self.mount / 'usr/bin').mkdir(parents=True)
        (self.mount / 'usr/bin/proxy-workbench').touch()
        self.current = self.first / self.image
        self.digest = image(self.current, b'previous')
        self.relative = Path(self.image + '.profile') / 'data'
        self.data = self.first / self.relative
        self.launch(self.first, 'profile', 'list', '--json')
        (self.data / 'private').write_bytes(b'private-canary')
        self.vault = self.work / 'Vault'
        self.target = self.work / 'Recovered'
        self.backup = ['--backup-appimage', self.current, '--into', self.vault]
        self.restore = ['--restore-appimage', self.vault / self.image, '--into', self.target]

    def cli(self, *args, error=None, full=False):
        command = [sys.executable, '-B']
        if full:
            command.extend(['-c', FULL])
        command += [fixture.ROOT / 'packaging/verify_portable_linux.py', *args, '--current-sha256', self.digest]
        result = subprocess.run(command, cwd=self.cwd, env=self.env, capture_output=True, text=True, timeout=40)
        self.assertNotIn('private-canary', result.stdout + result.stderr)
        self.assertEqual(result.returncode, 2 if error else 0, result.stderr)
        if error:
            self.assertIn(error, result.stderr)
            self.assertEqual(result.stdout, '')
            return
        return json.loads(result.stdout)

    def apply(self, args):
        before = fixture.snapshot(self.work)
        preview = self.cli(*args)
        self.assertEqual(fixture.snapshot(self.work), before)
        self.assertEqual(preview['status'], 'preview')
        receipt = self.cli(*args, '--confirm', preview['plan_id'])
        self.assertEqual(receipt, dict(preview, status='ready'))
        return receipt

    def test_failed_upgrade_launch_and_missing_original(self):
        example = fixture.ROOT / 'examples/gallery/service-basic.json'
        saved = self.launch(self.first, 'profile-gallery', 'install', example, '--db', self.data,
                            '--confirm-sha256', fixture.sha(example.read_bytes()), '--json')['result']
        old = fixture.snapshot(self.first)
        receipt = self.apply(self.backup)
        self.assertFalse(os.access(receipt['destination'], os.X_OK))
        backup = fixture.snapshot(self.vault)
        newer = self.work / 'New.AppImage'
        failed = self.work / 'Next'
        self.apply(['--upgrade-appimage', self.current, '--image', newer,
                    '--sha256', image(newer, b'new'), '--into', failed])
        (failed / self.relative / db.DB_FILENAME).chmod(0o400)
        self.launch(failed, '--print-paths', expected=2)
        failed_state = fixture.snapshot(failed)
        self.assertEqual(fixture.snapshot(self.first), old)
        self.first.rename(self.work / 'offline')
        restored = self.apply([*self.restore, '--backup-id', receipt['backup_id']])
        self.assertEqual(restored['action'], 'restore')
        self.assertTrue(os.access(restored['destination'], os.X_OK))
        self.assertEqual((self.target / self.image).read_bytes(), (self.vault / self.image).read_bytes())
        row, = self.launch(self.target, 'profile', 'list', '--json')
        self.assertEqual({key: row[key] for key in saved}, saved)
        self.assertEqual((self.target / self.relative / 'private').read_bytes(), b'private-canary')
        self.assertFalse(self.first.exists())
        self.assertEqual(fixture.snapshot(self.work / 'offline'), old)
        self.assertEqual(fixture.snapshot(self.vault), backup)
        self.assertEqual(fixture.snapshot(failed), failed_state)

    def test_reject_substitution_and_plan_replay(self):
        plan = self.cli(*self.backup)['plan_id']
        (self.data / 'private').write_bytes(b'new')
        self.cli(*self.backup, '--confirm', plan, error='stale_plan')
        receipt = self.apply(self.backup)
        self.cli(*self.restore, error='--backup-id is required')
        self.cli(*self.restore, '--backup-id', '0' * 64, error='backup_id_mismatch')
        args = [*self.restore, '--backup-id', receipt['backup_id']]
        self.cli(*args, '--confirm', receipt['plan_id'], error='stale_plan')
        plan = self.cli(*args)['plan_id']
        (self.vault / self.relative / 'private').write_bytes(b'old')
        self.cli(*args, '--confirm', plan, error='backup_id_mismatch')
        (self.vault / self.image).write_bytes(b'wrong')
        self.cli(*args, error='sha256_mismatch')
        self.assertFalse(self.target.exists())

    def test_disk_full_then_retry_and_no_overwrite(self):
        receipt = self.apply(self.backup)
        args = [*self.restore, '--backup-id', receipt['backup_id']]
        plan = self.cli(*args)['plan_id']
        before = fixture.snapshot(self.work)
        self.cli(*args, '--confirm', plan, full=True, error='portable_recovery_failed')
        self.assertEqual(fixture.snapshot(self.work), before)
        self.apply(args)
        before = fixture.snapshot(self.work)
        self.cli(*args, '--confirm', plan, error='target_conflict')
        self.assertEqual(fixture.snapshot(self.work), before)

    def test_no_incomplete_or_busy_profile(self):
        lock = self.data / 'desktop-instance.lock'
        lock.write_bytes(b'busy')
        self.cli(*self.backup, error='instance_running')
        lock.write_bytes(b'')
        (self.data / db.DB_FILENAME).rename(self.work / 'missing')
        self.cli(*self.backup, error='writable_profile_database_required')
        self.assertFalse(self.vault.exists())
