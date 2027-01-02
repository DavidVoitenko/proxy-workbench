"""Offline upgrades via the project verifier with inert type-2 test images."""
import hashlib
import json
import os
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench.base.storage import db
from proxy_workbench.desktop import host as desktop
from proxy_workbench.desktop.updates import portable_appimage, portable_profile, portable_upgrade
from tests.support.offline_guard import offline_network
from tests.desktop.updates.test_portable_acceptance150 import ROOT, snapshot


def image(path, payload, machine=183):
    header = bytearray(128)
    header[:11] = b'\x7fELF\x02\x01\x01\x00AI\x02'
    struct.pack_into('<HH', header, 16, 3, machine)
    struct.pack_into('<Q', header, 40, 64)
    struct.pack_into('<HH', header, 58, 64, 1)
    raw = header + b'hsqs' + bytes(92) + payload
    path.write_bytes(raw)
    return hashlib.sha256(raw).hexdigest()


@unittest.skipUnless(os.name == 'posix' and os.geteuid() != 0, 'Requires ordinary POSIX permissions')
class AppImageUpgrade(unittest.TestCase):
    def setUp(self):
        attempts = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, attempts, [])
        self.addCleanup(attempts.collect_children)
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.current = self.root / 'Моя копия.AppImage'
        self.new = self.root / 'release.AppImage'
        self.old_hash = image(self.current, b'previous')
        self.new_hash = image(self.new, b'new')
        self.dest = self.root / 'New copy'
        self.base = self.root / (self.current.name + '.profile')
        self.base.mkdir(mode=0o700)
        self.data = self.base / 'data'
        self.data.mkdir(mode=0o700)
        self.marker = self.data / desktop.PORTABLE_PROFILE_ID
        self.marker.write_bytes(portable_profile.PROFILE_CONTENT)
        self.lock = self.data / 'desktop-instance.lock'
        self.lock.touch()
        self.core = self.data / 'core'
        self.core.write_bytes(b'private-canary')
        self.core.chmod(0o700)
        (self.data / 'cache').mkdir(mode=0o700)
        db.migrate(self.data / db.DB_FILENAME)

    def cli(self, *args, error=None):
        command = [sys.executable, '-B', ROOT / 'packaging/verify_portable_linux.py',
                   '--upgrade-appimage', self.current, '--current-sha256', self.old_hash,
                   '--image', self.new, '--sha256', self.new_hash, '--into', self.dest, *args]
        result = subprocess.run(command, cwd=self.root, capture_output=True, text=True, timeout=40)
        self.assertNotIn('private-canary', result.stdout + result.stderr)
        self.assertEqual(result.returncode, 2 if error else 0, result.stderr)
        if error:
            self.assertIn(error, result.stderr)
            self.assertEqual(result.stdout, '')
            return
        return json.loads(result.stdout)

    def test_preview_commit_and_return(self):
        before = snapshot(self.root)
        preview = self.cli()
        self.assertEqual(preview['status'], 'preview')
        self.assertEqual(before, snapshot(self.root))
        receipt = self.cli('--confirm', preview['plan_id'])
        self.assertEqual(receipt, dict(preview, status='ready'))
        exe = self.dest / self.current.name
        self.assertEqual(receipt['launch'], str(exe))
        self.assertEqual(exe.read_bytes(), self.new.read_bytes())
        self.assertTrue(os.access(exe, os.X_OK))
        copied = self.dest / self.base.name
        contents = lambda folder: {rel: row[:2] for rel, row in snapshot(folder).items()}
        self.assertEqual(contents(copied), contents(self.base))
        self.assertTrue(os.access(copied / 'data/core', os.X_OK))
        (copied / 'data/core').write_bytes(b'changed')
        self.assertEqual(self.core.read_bytes(), b'private-canary')
        self.assertEqual(before, {k: v for k, v in snapshot(self.root).items() if k in before})
        self.cli('--confirm', preview['plan_id'], error='target_conflict')

    def test_a_backup_made_with_the_usual_rights_can_be_restored(self):
        # The image itself sets a strict umask. A copy from pip has that of the person, mostly 022.
        self.addCleanup(os.umask, os.umask(0o022))
        vault = self.root / 'Vault'
        plan = portable_appimage.recover(self.current, vault, self.old_hash)
        saved = portable_appimage.recover(self.current, vault, self.old_hash, confirm=plan['plan_id'])
        again = vault / self.current.name, self.dest, self.old_hash, saved['backup_id']
        plan = portable_appimage.recover(*again)
        portable_appimage.recover(*again, confirm=plan['plan_id'])
        result = portable_appimage.verify_restored(self.dest / self.current.name, self.old_hash, saved['backup_id'])
        self.assertEqual(result['status'], 'verified')

    def test_refusals(self):
        plan = self.cli()['plan_id']
        self.core.write_bytes(b'different')
        self.cli('--confirm', plan, error='stale_plan')
        self.new.write_bytes(b'wrong')
        self.cli(error='sha256_mismatch')
        self.new_hash = image(self.new, b'wrong arch', 62)
        self.cli(error='incompatible_or_same_image')
        self.new_hash = image(self.new, b'new')
        self.lock.write_bytes(b'busy')
        self.cli(error='instance_running')
        self.lock.write_bytes(b'')
        wal = self.data / (db.DB_FILENAME + '-wal')
        wal.touch()
        self.cli(error='pending_wal_changes')
        wal.unlink()
        (self.data / 'link').symlink_to(self.new)
        self.cli(error='unsafe_path')
        (self.data / 'link').unlink()
        self.marker.write_bytes(b'bad')
        self.cli(error='invalid_profile')
        self.assertFalse(self.dest.exists())

    def test_changed_during_copy_and_failed_probe(self):
        args = (self.current, self.new, self.dest, self.old_hash, self.new_hash)
        for error in ('changed', 'full'):
            preview = portable_upgrade.upgrade(*args)
            def probe(_):
                if error == 'full':
                    raise OSError('disk full')
                self.core.write_bytes(b'changed')
            with patch.object(portable_profile, '_storage_probe', probe):
                with self.assertRaises(OSError if error == 'full' else portable_upgrade.Refusal):
                    portable_upgrade.upgrade(*args, confirm=preview['plan_id'])
            self.assertFalse(self.dest.exists())
            self.assertFalse(list(self.root.glob('.pwb-upgrade-*')))
