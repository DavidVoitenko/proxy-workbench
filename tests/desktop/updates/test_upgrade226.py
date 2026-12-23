"""Offline Windows kit recovery through build_portable.main, with synthetic PEs."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import unittest
from unittest.mock import patch

from proxy_workbench.base.storage import db
from proxy_workbench.desktop.updates import portable_profile
from tests.desktop.updates import test_winportable209 as fixture
from tests.desktop.updates.test_portable_acceptance150 import ROOT, kit, sha, snapshot


@unittest.skipUnless(os.name == 'posix', 'Uses simulated Windows ACLs and signing tools on POSIX')
class WindowsRecovery(unittest.TestCase):
    # The same offline guard, lock fixtures, CLI output checks and simulated
    # frozen Python launcher as the original signed upgrade tests.
    launch = fixture.WindowsUpgrade.launch
    cli = fixture.WindowsUpgrade.cli

    def setUp(self):
        fixture.WindowsUpgrade.setUp(self)
        db.migrate(self.data)
        self.vault = self.root / 'Before'
        self.destination = self.root / 'Recovered'
        self.trust = ['--sha256', self.old_sha, '--publisher', 'F' * 40]
        self.backup = ['backup', str(self.old), '--current', str(self.source),
                       '--into', str(self.vault), *self.trust]
        self.options = self.backup

    def args(self):
        return self.options

    def restore(self, receipt):
        self.options = ['restore', str(self.vault / self.old.name), '--backup-id', receipt['backup_id'],
                        '--into', str(self.destination), *self.trust]

    def confirm(self):
        before = snapshot(self.root)
        preview = self.cli()
        self.assertEqual(snapshot(self.root), before)
        self.assertEqual(preview['status'], 'preview')
        ready = self.cli(preview['plan_id'])
        self.assertEqual(ready, dict(preview, status='ready'))
        return ready

    def test_backup_upgrade_loss_and_recovery_on_another_disk(self):
        gallery = ROOT / 'examples/gallery/service-basic.json'
        saved = self.launch(self.source, 'profile-gallery', 'install', gallery, '--db', self.data,
                            '--confirm-sha256', sha(gallery.read_bytes()), '--json')['result']
        original = snapshot(self.source)
        receipt = self.confirm()
        self.assertEqual(receipt['action'], 'backup')
        self.assertEqual(receipt['schema'], db.SCHEMA_VERSION)
        self.assertNotIn('launch', receipt)
        self.assertEqual(Path(receipt['backup_archive']).read_bytes(), self.old.read_bytes())
        self.assertEqual({p.name for p in self.vault.iterdir()}, {self.old.name, *kit.DATA_DIRS})
        self.assertFalse((self.vault / 'data/workbench.lock').exists())
        self.assertEqual(snapshot(self.source), original)
        self.options = fixture.WindowsUpgrade.args(self)
        self.confirm()
        (self.target / 'data/personal').write_bytes(b'later')
        newer = snapshot(self.target)
        self.source.rename(self.root / 'unavailable')
        self.old.rename(self.root / 'unavailable.zip')
        self.vault = shutil.copytree(self.vault, self.root / 'Moved backup')
        before = snapshot(self.vault)
        self.restore(receipt)
        recovered = self.confirm()
        self.assertEqual(recovered['action'], 'restore')
        self.assertEqual(recovered['backup_id'], receipt['backup_id'])
        self.assertEqual(Path(recovered['launch']).read_bytes(), (self.root / 'unavailable' / kit.GUI_EXE).read_bytes())
        self.assertTrue((self.destination / 'cache/empty').is_dir())
        self.assertEqual((self.destination / 'logs/run.log').read_bytes(), b'log')
        self.assertEqual((self.destination / 'data/personal').read_bytes(), b'private-canary')
        row, = self.launch(self.destination, 'profile', 'list', '--json')
        self.assertEqual({key: row[key] for key in saved}, saved)
        self.assertEqual(snapshot(self.target), newer)
        self.assertEqual(snapshot(self.vault), before)
        self.assertEqual(snapshot(self.root / 'unavailable'), original)
        self.cli(recovered['plan_id'], 'target_conflict')

    def test_reject_substitution_and_cross_action_confirmation(self):
        plan = self.cli()['plan_id']
        self.private.write_bytes(b'updated')
        self.cli(plan, 'stale_plan')
        receipt = self.confirm()
        self.restore(receipt)
        self.cli(receipt['plan_id'], 'stale_plan')
        self.options[-1] = 'A' * 40
        self.cli(error='backup_id_mismatch')
        self.restore(receipt)
        self.options[3] = '0' * 64
        self.cli(error='backup_id_mismatch')
        self.restore(receipt)
        plan = self.cli()['plan_id']
        extra = self.vault / 'unexpected.exe'
        extra.touch()
        self.cli(plan, 'unexpected_backup_contents')
        extra.unlink()
        (self.vault / 'cache/empty').rmdir()
        self.cli(plan, 'backup_id_mismatch')
        (self.vault / 'cache/empty').mkdir(mode=0o700)
        (self.vault / 'logs/run.log').write_bytes(b'bad')
        self.cli(plan, 'backup_id_mismatch')
        (self.vault / self.old.name).write_bytes(b'changed')
        self.cli(error='kit_verification_failed')
        self.assertFalse(self.destination.exists())

    def test_refuse_busy_incomplete_or_linked_data(self):
        lock = self.data / 'desktop-instance.lock'
        lock.write_bytes(b'busy')
        self.cli(error='instance_running')
        lock.unlink()
        link = self.source / 'logs/link'
        link.symlink_to(self.old)
        self.cli(error='unsafe_path')
        link.unlink()
        (self.data / db.DB_FILENAME).rename(self.root / 'missing')
        self.cli(error='profile_database_required')
        self.assertFalse(self.vault.exists())

    def test_signature_tools_required_before_data_copy(self):
        self.sdk.return_value = subprocess.CompletedProcess([], 1)
        self.cli(error='windows_signature_failed')
        self.sdk.return_value = subprocess.CompletedProcess([], 0)
        receipt = self.confirm()
        self.restore(receipt)
        plan = self.cli()['plan_id']
        self.publisher.reset_mock()
        self.publisher.side_effect = [None, fixture.upgrade.signing.SigningError('timestamp missing')]
        with patch.object(fixture.upgrade, '_copy') as copy:
            self.cli(plan, 'windows_signature_failed')
            copy.assert_not_called()
        self.assertEqual({call.args[0].name for call in self.publisher.call_args_list}, set(kit.SUBSYSTEMS))
        for call in self.publisher.call_args_list:
            self.assertEqual(call.args[1], 'F' * 40)
            self.assertTrue(call.kwargs['timestamp'])
        self.assertFalse(self.destination.exists())

    def test_disk_full_tampered_stage_and_atomic_conflict(self):
        original = snapshot(self.root)
        plan = self.cli()['plan_id']
        with patch.object(portable_profile, '_storage_probe', side_effect=OSError('disk full')):
            self.cli(plan, 'portable_upgrade_failed')
        self.assertEqual(snapshot(self.root), original)
        with patch.object(portable_profile, '_storage_probe',
                          side_effect=lambda data: (data / 'personal').write_bytes(b'corrupt')):
            self.cli(plan, 'verification_failed')
        self.assertEqual(snapshot(self.root), original)
        self.restore(self.confirm())
        plan = self.cli()['plan_id']
        before = snapshot(self.root)
        with patch.object(portable_profile, '_storage_probe', side_effect=OSError('disk full')):
            self.cli(plan, 'portable_upgrade_failed')
        self.assertEqual(snapshot(self.root), before)
        publish = fixture.upgrade.store._publish_dir_noreplace

        def race(*args):
            self.destination.mkdir()
            (self.destination / 'keep').write_bytes(b'existing')
            publish(*args)

        with patch.object(fixture.upgrade.store, '_publish_dir_noreplace', side_effect=race):
            self.cli(plan, 'target_conflict')
        self.assertEqual((self.destination / 'keep').read_bytes(), b'existing')
        self.destination.rename(self.root / 'occupied')
        self.confirm()

    def test_real_process_rejects_non_windows_host(self):
        for options in (self.backup, ['restore', str(self.old), '--backup-id', '0' * 64,
                                     '--into', str(self.destination), *self.trust]):
            result = subprocess.run([sys.executable, '-B', ROOT / 'packaging/build_portable.py', *options],
                                    cwd=self.root, capture_output=True, text=True, timeout=40)
            self.assertEqual(result.returncode, 2, result.stderr)
            self.assertEqual(json.loads(result.stderr)['error'], 'windows_python_313_x64_required')
