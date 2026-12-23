"""Restart a signed mirror download at the final rename. Only synthetic packages and local data."""
from contextlib import closing
import errno
import io
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench.base import local_files as corporate_bundle
from proxy_workbench.base.storage import db
from proxy_workbench.delivery import update_preflight as check
from proxy_workbench.vpn import distribution as dist
from tests.desktop.updates import test_mirror_desktop187 as desktop
from tests.delivery import test_update_mirrors170 as cli


def _interrupt(home):
    # This process does not unwind its ExitStack. The parent owns all scratch files.
    tempfile.tempdir = home
    fx = cli.UpdateMirrors()
    fx.setUp()
    fx.cache = Path(home) / '.proxy-workbench-desktop-updates'
    fx.prepare()
    with patch.object(Path, 'home', return_value=Path(home)), \
            patch.object(corporate_bundle, '_publish', side_effect=lambda *args: os._exit(73)):
        raise AssertionError(fx.fetch())


@unittest.skipIf(os.name == 'nt' and sys.version_info < (3, 13), 'private Windows mkdir required')
class Restart(unittest.TestCase):
    def interrupted(self):
        home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        result = subprocess.run([sys.executable, '-B', '-c', 'from tests.delivery.test_updates247 import _interrupt; '
                                 'import sys; _interrupt(sys.argv[1])', home],
                                cwd=Path(__file__).resolve().parents[2], capture_output=True, timeout=30)
        self.assertEqual(result.returncode, 73, result.stderr)
        self.app = app = desktop.MirrorDesktop()
        self.addCleanup(lambda: self.assertTrue(app.doCleanups()))
        app.setUp()
        self.fx = fx = app.fx
        (home / fx.cache.name).rename(fx.cache)
        self.assertFalse(fx.target.exists())
        self.scratch, = fx.cache.glob('.pwb-kit-*')
        self.assertEqual((self.scratch / fx.name).read_bytes(), fx.assets[fx.name])
        self.assertEqual((self.scratch / 'updates.json').read_bytes(), fx.catalog)
        self.assertTrue((self.scratch / 'updates.json.sha256').is_file())
        return fx

    def test_restart_authenticates_again_then_rechecks_stopped_settings(self):
        fx = self.interrupted()
        # Even a complete unpublished directory is never a release or a source.
        (self.scratch / 'updates.json').write_bytes(b'untrusted')
        (self.scratch / fx.name).write_bytes(b'untrusted')
        fx.transport.side_effect = [cli.Reply(fx.catalog)]
        self.assertEqual(fx.fetch()['code'], 'update_fetched')
        self.assertEqual(fx.transport.call_count, 1)
        self.assertFalse(list(fx.cache.glob('*.part')))
        self.assertEqual((fx.target / fx.name).read_bytes(), fx.assets[fx.name])
        self.assertEqual((self.scratch / fx.name).read_bytes(), b'untrusted')
        fx.transport.reset_mock()
        fx.transport.side_effect = AssertionError('offline stage')
        app = self.app
        app.start()
        finish = app.quit()
        settings = app.case.data / 'gui-settings.json'
        settings.write_bytes(b'{"language":')
        with closing(db.connect(app.case.database)) as conn:
            conn.execute('CREATE TABLE local_notes (id INTEGER PRIMARY KEY, label TEXT)')
            conn.execute("INSERT INTO local_notes VALUES (41, 'saved during restart')")
        database = app.case.database.read_bytes()
        self.assertEqual(finish(), 1)
        self.assertIn('invalid_settings', app.mac.call_args.args[0])
        self.assertFalse(app.case.folder.exists())
        self.assertEqual(settings.read_bytes(), b'{"language":')
        settings.write_bytes(b'{"language":"ru"}')
        report = app.case.stage()
        self.assertEqual(report['code'], 'update_staged')
        self.assertEqual(report['next_action'], 'verify_local_package')
        app.case.verify_desktop()
        point, restored = fx.home / 'before.pwr', fx.home / 'restored'
        password = 'synthetic local password'
        with patch.object(sys, 'stdin', io.StringIO(password + '\n')):
            backup = fx.cli('--catalog', app.case.catalog, '--release-dir', app.case.folder,
                            '--data', app.case.data, '--publisher-key', fx.public,
                            '--create-recovery', point, '--passphrase-stdin')
        self.assertEqual(backup['code'], 'recovery_created')
        with patch.object(sys, 'stdin', io.StringIO(password + '\n')):
            result = fx.cli('--restore-recovery', point, '--restore-to', restored,
                            '--confirm-sha256', backup['recovery_sha256'], '--publisher-key', fx.public,
                            '--passphrase-stdin')
        self.assertEqual(result['code'], 'recovery_restored')
        with closing(db.connect(restored / db.DB_FILENAME, read_only=True)) as conn:
            self.assertEqual(tuple(conn.execute('SELECT * FROM local_notes').fetchone()), (41, 'saved during restart'))
        self.assertEqual((restored / settings.name).read_bytes(), settings.read_bytes())
        self.assertEqual(settings.read_bytes(), b'{"language":"ru"}')
        self.assertEqual(app.case.database.read_bytes(), database)
        fx.transport.assert_not_called()

    def interrupted_copy(self, module, name, failure):
        fx = cli.UpdateMirrors()
        self.addCleanup(fx.doCleanups)
        fx.setUp()
        with patch.object(module, name, side_effect=failure):
            self.assertEqual(fx.fetch()['code'], 'storage_error')
        self.assertFalse(fx.target.exists())
        part, = fx.cache.glob('*.part')
        self.assertEqual(part.read_bytes(), fx.assets[fx.name])
        fx.transport.side_effect = [cli.Reply(fx.catalog)]
        self.assertEqual(fx.fetch()['code'], 'update_fetched')
        self.assertFalse(part.exists())

    def test_disk_full_writing_private_copy_retries_without_second_transfer(self):
        self.interrupted_copy(dist, '_verify', OSError(errno.ENOSPC, 'PRIVATE'))

    def test_failed_rename_retains_complete_copy_until_success(self):
        self.interrupted_copy(corporate_bundle, '_publish', OSError('PRIVATE'))

    def test_tampered_complete_file_or_wrong_signer_never_publishes(self):
        fx = self.interrupted()
        self.assertEqual(fx.fetch(public='ab' * 32)['code'], 'publisher_key_mismatch')
        self.assertFalse(fx.target.exists())
        part, = fx.cache.glob('*.part')
        self.assertEqual(part.read_bytes(), fx.assets[fx.name])
        part.write_bytes(bytes(part.stat().st_size))
        self.assertEqual(fx.fetch()['code'], 'artifact_mismatch')
        self.assertEqual(fx.transport.call_count, 1)
        self.assertFalse(fx.target.exists())
        self.assertFalse(part.exists())

    def test_unexpected_scratch_entries_and_linked_installer_still_block(self):
        fx = self.interrupted()
        extra = self.scratch / 'other'
        extra.write_bytes(b'keep')
        self.assertEqual(fx.fetch()['code'], 'invalid_cache')
        fx.transport.assert_not_called()
        extra.rename(fx.home / 'elsewhere')
        os.link(self.scratch / fx.name, fx.home / 'alias')
        self.assertEqual(fx.fetch()['code'], 'unsafe_path')
        fx.transport.assert_not_called()
        self.assertFalse(fx.target.exists())

    def test_stopped_workspace_validation_runs_again_with_existing_package(self):
        app = desktop.MirrorDesktop()
        self.addCleanup(lambda: self.assertTrue(app.doCleanups()))
        app.setUp()
        app.case.fetch()
        self.assertTrue(app.case.stage()['ok'])
        package = check._stamp(app.case.package)
        views = app.case.data / 'gui-views.json'
        views.write_bytes(b'{"view":"first","view":"second"}')
        self.assertEqual(app.case.stage()['code'], 'invalid_settings')
        self.assertEqual(check._stamp(app.case.package), package)
        views.write_bytes(b'{"password":"PRIVATE"}')
        self.assertEqual(app.case.stage()['code'], 'credentials_detected')
        views.write_bytes(b'{}')
        self.assertTrue(app.case.stage()['ok'])
        self.assertEqual(check._stamp(app.case.package), package)
