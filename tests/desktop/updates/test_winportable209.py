"""Simulate Windows, ACL handles and SDK verification. Never run either PE fixture."""
from contextlib import contextmanager, redirect_stdout, redirect_stderr
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile

from proxy_workbench.base.storage import db
from proxy_workbench.desktop import host as desktop
from proxy_workbench.desktop.updates import portable_profile
from tests.support.offline_guard import offline_network
from tests.desktop.updates.test_portable_acceptance150 import BOOT, ROOT, kit, pe, sha, snapshot

with patch.object(sys, 'path', [str(ROOT / 'packaging'), *sys.path]):
    import portable_windows_upgrade as upgrade


def archive(root, version):
    name, top = kit.kit_names(version)
    path = root / name
    with zipfile.ZipFile(path, 'x') as out:
        for member, content in ((kit.GUI_EXE, pe(2, filler=version.encode())),
                                (kit.CLI_EXE, pe(3, filler=version.encode())),
                                (kit.PORTABLE_README, kit.KIT_README.encode()),
                                (kit.MARKER, kit._marker_bytes(1765000000))):
            out.writestr(kit._zip_info(f'{top}/{member}', kit.EXE_MODE), content)
    return path, sha(path.read_bytes())


@unittest.skipUnless(os.name == 'posix', 'Offline POSIX simulation of the Windows update command')
class WindowsUpgrade(unittest.TestCase):
    def setUp(self):
        attempts = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, attempts, [])
        self.addCleanup(attempts.collect_children)
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.old, self.old_sha = archive(self.root, '3.1.0')
        self.new, self.new_sha = archive(self.root, '3.2.0')
        self.source = self.root / 'Моя копия'
        self.target = self.root / 'New copy'
        kit.install_kit(self.old, self.source, sha256=self.old_sha)
        for folder in kit.DATA_DIRS:
            (self.source / folder).mkdir(mode=0o700)
        self.data = self.source / 'data'
        (self.data / desktop.PORTABLE_PROFILE_ID).write_bytes(portable_profile.PROFILE_CONTENT)
        self.private = self.data / 'personal'
        self.private.write_bytes(b'private-canary')
        (self.source / 'cache/empty').mkdir(mode=0o700)
        (self.source / 'logs/run.log').write_bytes(b'log')
        (self.data / 'workbench.lock').write_bytes(b'000')
        self.denied = None

        @contextmanager
        def pin(path, *, directory=True):
            if path == self.denied:
                raise ValueError('unsafe_storage')
            self.assertEqual(path.is_dir(), directory)
            self.assertFalse(path.is_symlink())
            yield 'private'

        self.enterContext(patch.object(upgrade.storage, '_pin', pin))
        self.enterContext(patch.object(upgrade, '_platform'))
        self.enterContext(patch.object(upgrade.signing, 'find_sdk', return_value='sdk'))
        self.sdk = self.enterContext(patch.object(upgrade.signing, 'sdk_runner',
                                                  return_value=subprocess.CompletedProcess([], 0)))
        self.publisher = self.enterContext(patch.object(upgrade.signing, 'check_publisher'))

    def args(self):
        return ['upgrade', str(self.new), '--sha256', self.new_sha, '--current', str(self.source),
                '--current-kit', str(self.old), '--current-sha256', self.old_sha,
                '--publisher', 'F' * 40, '--into', str(self.target)]

    def cli(self, plan=None, error=None):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = kit.main(self.args() + ([] if plan is None else ['--confirm', plan]))
        self.assertNotIn('private-canary', out.getvalue() + err.getvalue())
        self.assertEqual(code, 2 if error else 0, err.getvalue())
        self.assertFalse(list(self.root.glob('.pwb-upgrade-*')))
        if error:
            self.assertEqual(json.loads(err.getvalue()), dict(error=error))
            self.assertFalse(out.getvalue())
            return
        return json.loads(out.getvalue())

    def launch(self, folder, *args):
        env = dict(os.environ, PYTHONPATH=os.pathsep.join(filter(None, (os.environ.get('PYTHONPATH'), str(ROOT)))))
        result = subprocess.run([sys.executable, '-B', '-c', BOOT, ROOT / 'packaging/cli_launcher.py',
                                 folder / kit.CLI_EXE, *args], cwd=self.root, env=env, capture_output=True,
                                encoding='utf-8', timeout=40)
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout)

    def test_preview_copy_reopen_both_profiles(self):
        self.assertEqual(self.launch(self.source, 'profile', 'list', '--json'), [])
        gallery = ROOT / 'examples/gallery/service-basic.json'
        saved = self.launch(self.source, 'profile-gallery', 'install', gallery, '--db', self.data,
                            '--confirm-sha256', sha(gallery.read_bytes()), '--json')['result']
        before = snapshot(self.root)
        preview = self.cli()
        self.assertEqual(preview['status'], 'preview')
        self.assertEqual(preview['schema'], db.SCHEMA_VERSION)
        self.assertEqual(before, snapshot(self.root))
        original = snapshot(self.source)
        ready = self.cli(preview['plan_id'])
        self.assertEqual(ready, dict(preview, status='ready'))
        self.assertEqual(snapshot(self.source), original)
        self.assertEqual(self.sdk.call_count, 6)
        self.assertEqual(self.publisher.call_count, 6)
        for call in self.publisher.call_args_list:
            path, publisher, digest = call.args
            self.assertEqual(publisher, 'F' * 40)
            self.assertTrue(call.kwargs['timestamp'])
            self.assertEqual(len(digest), 64)
        self.assertEqual(Path(ready['launch']).read_bytes(), pe(2, filler=b'3.2.0'))
        self.assertEqual(Path(ready['rollback']).read_bytes(), pe(2, filler=b'3.1.0'))
        self.assertTrue((self.target / 'cache/empty').is_dir())
        self.assertEqual((self.target / 'logs/run.log').read_bytes(), b'log')
        self.assertFalse((self.target / 'data/workbench.lock').exists())
        (self.target / 'data/personal').write_bytes(b'changed')
        self.assertEqual(self.private.read_bytes(), b'private-canary')
        for folder in (self.target, self.source):
            row, = self.launch(folder, 'profile', 'list', '--json')
            self.assertEqual({key: row[key] for key in saved}, saved)
        self.cli(preview['plan_id'], 'target_conflict')

    def test_actual_non_windows_process_refused(self):
        result = subprocess.run([sys.executable, '-B', ROOT / 'packaging/build_portable.py', *self.args()],
                                cwd=self.root, capture_output=True, text=True, timeout=40)
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertEqual(json.loads(result.stderr)['error'], 'windows_python_313_x64_required')

    def test_refuse_tampering_links_stale_plan_and_active_profile(self):
        plan = self.cli()['plan_id']
        self.private.write_bytes(b'changed')
        self.cli(plan, 'stale_plan')
        self.denied = self.private
        self.cli(error='portable_upgrade_failed')
        self.denied = None
        lock = self.data / 'desktop-instance.lock'
        lock.write_bytes(b'busy')
        self.cli(error='instance_running')
        lock.unlink()
        wal = self.data / (db.DB_FILENAME + '-wal')
        wal.touch()
        self.cli(error='pending_wal_changes')
        wal.unlink()
        os.link(self.private, self.data / 'another')
        self.cli(error='hardlink_refused')
        (self.data / 'another').unlink()
        (self.source / 'logs/link').symlink_to(self.old)
        self.cli(error='unsafe_path')
        (self.source / 'logs/link').unlink()
        self.new_sha = '0' * 64
        self.cli(error='kit_verification_failed')
        self.new_sha = sha(self.new.read_bytes())
        self.old_sha = '0' * 64
        self.cli(error='kit_verification_failed')
        self.old_sha = sha(self.old.read_bytes())
        self.new, self.new_sha = self.old, self.old_sha
        self.cli(error='newer_marked_kit_required')
        self.new, self.new_sha = archive(self.root, '3.3.0')
        (self.source / kit.CLI_EXE).write_bytes(pe(3, filler=b'other'))
        self.cli(error='installed_kit_mismatch')
        self.assertFalse(self.target.exists())

    def test_failures_before_publication(self):
        original = snapshot(self.source)
        plan = self.cli()['plan_id']
        self.publisher.side_effect = [None, None, upgrade.signing.SigningError('unsigned')]
        self.cli(plan, 'windows_signature_failed')
        self.publisher.side_effect = None
        self.sdk.return_value = subprocess.CompletedProcess([], 1)
        self.cli(error='windows_signature_failed')
        self.sdk.return_value = subprocess.CompletedProcess([], 0)
        with patch.object(portable_profile, '_storage_probe', side_effect=OSError('full')):
            self.cli(plan, 'portable_upgrade_failed')
        self.assertEqual(original, snapshot(self.source))
        with patch.object(portable_profile, '_storage_probe',
                          side_effect=lambda _: self.private.write_bytes(b'concurrent')):
            self.cli(plan, 'source_changed')
        self.assertFalse(self.target.exists())
