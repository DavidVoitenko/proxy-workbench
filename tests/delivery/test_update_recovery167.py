"""Crash the offline restore CLI in a child, then retry from the ordinary entry point."""
import io
import os
import subprocess
import sys
from contextlib import redirect_stderr
from pathlib import Path
from unittest.mock import patch

from proxy_workbench import __main__
from proxy_workbench.base.storage import db
from proxy_workbench.desktop import host as desktop
from proxy_workbench.delivery import update_preflight as check
from proxy_workbench.delivery import update_preflight_recovery as recovery
from tests.delivery import test_update_preflight_recovery as fixture
from tests.delivery.test_update_preflight import SignedFixture


_CRASH = """
import os, sys
from proxy_workbench import __main__; from proxy_workbench.base.storage import db
from proxy_workbench.delivery import update_preflight as check
from proxy_workbench.delivery import update_preflight_recovery as recovery

phase, artifact = sys.argv[1:3]
check._target = lambda version: artifact
write = recovery.transfer._write_exclusive

def interrupt(fd, directory, name, content, created):
    if name == db.DB_FILENAME and phase == 'partial':
        write(fd, directory, name, content[:37], created)
        os._exit(73)
    write(fd, directory, name, content, created)
    if phase == 'settings':
        os._exit(73)

recovery.transfer._write_exclusive = interrupt
if phase == 'published':
    recovery.file_vault._sync_directory = lambda path: os._exit(73)
sys.exit(__main__.main(sys.argv[3:]))
"""


def _snapshot(directory):
    return {p.name: (p.stat().st_ino, p.stat().st_mtime_ns, p.read_bytes()) for p in directory.iterdir()}


class InterruptedRestore(SignedFixture):
    password = fixture.Recovery.password
    cli = fixture.Recovery.cli
    create = fixture.Recovery.create
    restore = fixture.Recovery.restore

    def setUp(self):
        super().setUp()
        self.enterContext(patch.object(check, '_target', return_value=self.artifact.name))
        self.point = self.home / 'before.pwr'
        self.target = self.home / 'new'
        self.settings = self.data / 'gui-settings.json'
        self.settings.write_bytes(b'{"custom":"local marker"}')
        (self.data / 'denylist.txt').write_bytes(b'example.invalid\n')
        self.original = _snapshot(self.data)
        self.digest = self.create()['recovery_sha256']
        self.addCleanup(lambda: self.assertEqual(self.original, _snapshot(self.data)))
        self.addCleanup(lambda: self.assertEqual(self.digest, desktop.sha256_file(self.point)))

    def interrupt(self, phase):
        command = [sys.executable, '-B', '-c', _CRASH, phase, self.artifact.name,
                   'update-preflight', '--restore-recovery', self.point, '--restore-to', self.target,
                   '--confirm-sha256', self.digest, '--publisher-key', self.key, '--passphrase-stdin']
        env = os.environ.copy()
        env['PYTHONPATH'] = os.pathsep.join((env['PYTHONPATH'], str(Path(__file__).resolve().parents[2])))
        result = subprocess.run(command, cwd=self.home, input=self.password + '\n',
                                text=True, capture_output=True, timeout=30, env=env)
        self.assertEqual(result.returncode, 73, result.stderr)
        self.assertEqual(result.stdout, '')
        stages = list(self.home.glob('.pwb-recovery-*'))
        self.assertEqual(len(stages), int(phase != 'published'))
        self.assertEqual(self.target.exists(), phase == 'published')
        return stages[0] if stages else self.target

    def resume(self, *, target=None, digest=None, **options):
        return self.cli('--restore-recovery', self.point, '--restore-to', target or self.target,
                        '--confirm-sha256', digest or self.digest, '--resume-restore', **options)

    def test_partial_database_resumes_only_after_authentication(self):
        stage = self.interrupt('partial')
        before = _snapshot(stage)
        self.assertEqual(len(before[db.DB_FILENAME][2]), 37)
        self.assertEqual(self.restore(self.digest)['code'], 'restore_interrupted')
        self.assertEqual(self.resume(target=self.home / 'elsewhere')['code'], 'restore_not_found')
        self.assertEqual(self.resume(digest='00' * 32)['code'], 'pin_mismatch')
        self.assertEqual(self.resume(password='wrong passphrase')['code'], 'wrong_passphrase_or_damaged')
        self.assertEqual(self.resume(key='00' * 32)['code'], 'publisher_key_mismatch')
        self.assertEqual(_snapshot(stage), before)
        result = self.resume()
        self.assertEqual(result['code'], 'recovery_restored', result)
        self.assertEqual(result['restore_status'], 'resumed')
        self.assertFalse(stage.exists())
        self.assertEqual(_snapshot(self.target)[self.settings.name], before[self.settings.name])
        self.assertEqual(db.current_version(self.target), db.SCHEMA_VERSION)
        self.assertEqual(self.resume()['restore_status'], 'target_verified')

    def test_corruption_links_extra_files_and_occupied_destination_leave_both_intact(self):
        stage = self.interrupt('settings')
        settings = stage / self.settings.name
        original = settings.read_bytes()
        settings.write_bytes(b'X' + original[1:])
        before = _snapshot(stage)
        self.assertEqual(self.resume()['code'], 'restore_conflict')
        self.assertEqual(_snapshot(stage), before)
        settings.write_bytes(original)
        extra = stage / 'unexpected.txt'
        extra.write_bytes(b'keep')
        self.assertEqual(self.resume()['code'], 'restore_conflict')
        self.assertEqual(extra.read_bytes(), b'keep')
        extra.unlink()
        alias = self.home / 'alias'
        os.link(settings, alias)
        self.assertEqual(self.resume()['code'], 'restore_conflict')
        alias.unlink()
        if os.name == 'posix':
            settings.unlink()
            settings.symlink_to(self.settings)
            self.assertEqual(self.resume()['code'], 'restore_conflict')
            settings.unlink()
            settings.write_bytes(original)
            settings.chmod(0o600)
        self.target.mkdir()
        (self.target / 'keep').write_bytes(b'newer data')
        self.assertEqual(self.resume()['code'], 'target_exists')
        self.assertEqual((self.target / 'keep').read_bytes(), b'newer data')
        self.assertEqual(list(stage.iterdir()), [settings])
        self.assertEqual(settings.read_bytes(), original)

    def test_another_failure_retains_the_stage_for_a_later_attempt(self):
        stage = self.interrupt('settings')
        with patch.object(recovery.transfer, '_write_exclusive', side_effect=OSError):
            self.assertEqual(self.resume()['code'], 'io_error')
        self.assertEqual((stage / self.settings.name).read_bytes(), self.settings.read_bytes())
        self.assertEqual(self.resume()['restore_status'], 'resumed')
        self.assertEqual((self.target / 'denylist.txt').read_bytes(), b'example.invalid\n')

    def test_crash_after_rename_only_verifies_and_never_completes_an_existing_target(self):
        self.interrupt('published')
        before = _snapshot(self.target)
        self.assertEqual(self.restore(self.digest)['code'], 'target_exists')
        self.assertEqual(self.resume()['restore_status'], 'target_verified')
        self.assertEqual(before, _snapshot(self.target))
        (self.target / db.DB_FILENAME).write_bytes(before[db.DB_FILENAME][2][:37])
        changed = _snapshot(self.target)
        self.assertEqual(self.resume()['code'], 'restore_conflict')
        self.assertEqual(changed, _snapshot(self.target))

    def test_destination_created_during_resume_is_never_replaced(self):
        stage = self.interrupt('settings')
        publish = recovery.corporate_bundle._publish

        def race(*args):
            self.target.mkdir()
            return publish(*args)

        with patch.object(recovery.corporate_bundle, '_publish', side_effect=race):
            self.assertEqual(self.resume()['code'], 'target_exists')
        self.assertEqual(list(self.target.iterdir()), [])
        self.assertEqual((stage / self.settings.name).read_bytes(), self.settings.read_bytes())
        self.assertEqual(self.resume()['code'], 'target_exists')

    def test_flag_requires_restore(self):
        with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as exc:
            __main__.main(['update-preflight', '--verify-recovery', str(self.point), '--resume-restore'])
        self.assertEqual(exc.exception.code, 2)
