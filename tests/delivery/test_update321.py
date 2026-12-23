"""Offline inspection after an uncertain Desktop restart, using disposable workspaces."""
from contextlib import closing, redirect_stderr
import io
import os
import sqlite3
import unittest
from unittest.mock import patch

from proxy_workbench import __main__
from proxy_workbench.base.storage import db
from proxy_workbench.desktop import host as desktop
from proxy_workbench.delivery import update_preflight as check, update_preflight_recovery as recovery
from tests.desktop.updates import test_installer171 as windows
from tests.desktop import test_macos_install177 as mac
from tests.delivery import test_update_preflight_recovery as fixture


class CompareRecovery(unittest.TestCase):
    cli = fixture.Recovery.cli
    restore = fixture.Recovery.restore

    def compare(self, digest=None, **options):
        with patch.object(db, 'open_db', side_effect=AssertionError('unexpected migration')), \
                patch.object(desktop, 'apply_update', side_effect=AssertionError('unexpected update')):
            report = self.cli('--compare-recovery', self.point, '--data', self.data,
                              '--confirm-sha256', digest or self.digest, **options)
        self.assertFalse(report['backup_created'] or report.get('package_verified'))
        return report

    def create(self):
        fx = fixture.Recovery()
        self.addCleanup(lambda: self.assertTrue(fx.doCleanups()))
        fx.setUp()
        self.home, self.key, self.password = fx.home, fx.key, fx.password
        self.point, self.data, self.database = fx.point, fx.data, fx.database
        self.digest = fx.create()['recovery_sha256']
        return fx

    def use_desktop_point(self, app):
        self.home, self.key, self.password = app.root, app.public, app.password
        self.data, self.point = app.home, app.point()
        self.digest = desktop.sha256_file(self.point)
        self.assertIn(self.digest, app.prompt.call_args_list[0].args[0])
        app.run.reset_mock()

    @unittest.skipIf(os.name == 'nt', 'POSIX disk image staging')
    def test_interrupted_mac_handoff_never_mounts_again_or_recreates_missing_database(self):
        app = mac.MacHandoff()
        self.addCleanup(lambda: self.assertTrue(app.doCleanups()))
        app.setUp()
        finish = app.shutdown()
        probe = app.run.side_effect

        def interrupt(argv, **kwargs):
            if argv[0] == '/usr/bin/open':
                raise OSError('lost reply')
            return probe(argv, **kwargs)

        app.run.side_effect = interrupt
        self.assertEqual(finish(), 1)
        self.use_desktop_point(app)
        self.assertEqual(self.compare()['code'], 'workspace_matches_recovery')
        path = self.data / db.DB_FILENAME
        path.rename(self.home / 'preserved')
        self.assertEqual(self.compare()['code'], 'database_required')
        self.assertFalse(path.exists())
        app.run.assert_not_called()

    def test_lost_windows_launch_reply_compares_twice_then_recovers_separately(self):
        app = windows.Installer()
        self.addCleanup(lambda: self.assertTrue(app.doCleanups()))
        app.setUp()
        app.launch.side_effect = OSError('lost reply')
        self.assertEqual(app.shutdown()(), 1)
        self.use_desktop_point(app)
        app.package.rename(app.root / 'moved-setup')
        app.host.write_bytes(b'incomplete replacement')

        def snapshot():
            return {p: check._stamp(p) for p in app.root.rglob('*') if p.is_file() and p.stat().st_size}

        before = snapshot()
        for _ in range(2):
            report = self.compare()
            self.assertEqual(report['code'], 'workspace_matches_recovery', report)
            self.assertEqual(report['next_action'], 'verify_installed_version_and_publisher')
            self.assertEqual(report['changed_files'], [])
        self.assertEqual(snapshot(), before)
        settings = self.data / 'gui-settings.json'
        settings.write_bytes(b'{"language":"ru"}')
        before = snapshot()
        report = self.compare()
        self.assertFalse(report['ok'])
        self.assertEqual(report['changed_files'], [settings.name])
        self.assertEqual(report['next_action'], 'preserve_data_and_restore_separately')
        self.assertEqual(snapshot(), before)
        self.target = app.root / 'separate'
        self.assertEqual(self.restore(self.digest)['code'], 'recovery_restored')
        self.assertEqual((self.target / settings.name).read_bytes(), b'{"language":"en"}')
        self.assertEqual(settings.read_bytes(), b'{"language":"ru"}')
        app.launch.assert_called_once_with(app.package)
        app.run.assert_not_called()

    def test_edited_values_added_and_missing_settings_and_newer_schema(self):
        fx = self.create()
        fx.settings.rename(self.home / 'elsewhere')
        (self.data / 'denylist.txt').write_bytes(b'local marker')
        with closing(db.connect(self.database)) as conn:
            conn.execute("UPDATE collections SET name='local marker'")
        before = self.database.read_bytes()
        report = self.compare()
        self.assertEqual(report['code'], 'workspace_changed', report)
        self.assertEqual(report['workspace_schema'], report['data_schema'])
        self.assertEqual(report['changed_files'], ['denylist.txt', fx.settings.name, db.DB_FILENAME])
        self.assertEqual(self.database.read_bytes(), before)
        with closing(sqlite3.connect(self.database)) as conn:
            conn.execute(f'PRAGMA user_version={db.SCHEMA_VERSION + 1}')
        with patch.object(db, '_matching_snapshot', side_effect=AssertionError('newer schema scan')):
            report = self.compare()
        self.assertEqual(report['code'], 'workspace_changed')
        self.assertEqual(report['workspace_schema'], db.SCHEMA_VERSION + 1)
        self.assertIn(db.DB_FILENAME, report['changed_files'])

    def test_authenticate_before_comparison_and_refuse_busy_or_linked_sources(self):
        self.create()
        with patch.object(recovery, '_compare', side_effect=AssertionError('unauthenticated')):
            self.assertEqual(self.compare('00' * 32)['code'], 'pin_mismatch')
            self.assertEqual(self.compare(key='00' * 32)['code'], 'publisher_key_mismatch')
            self.assertEqual(self.compare(password='wrong passphrase')['code'], 'wrong_passphrase_or_damaged')
        for name, code in ((desktop.INSTANCE_LOCK_NAME, 'instance_running'),
                           (db.DB_FILENAME + '-wal', 'pending_wal_changes'),
                           (desktop.UPDATE_STATE_NAME + '.pending', 'pending_update')):
            file = self.data / name
            file.write_bytes(b'pending')
            report = self.compare()
            self.assertEqual(report['code'], code, report)
            self.assertEqual(report['next_action'], 'keep_apps_closed_and_review')
            file.rename(self.home / name)
        os.link(self.database, self.home / 'other')
        self.assertEqual(self.compare()['code'], 'hardlink_refused')

    def test_concurrent_edits_never_report_a_match(self):
        fx = self.create()
        compare = db._matching_snapshot

        def race(*args):
            fx.settings.write_bytes(b'{}')
            return compare(*args)

        with patch.object(db, '_matching_snapshot', side_effect=race):
            self.assertEqual(self.compare()['code'], 'source_changed')
        def replace_point(*args):
            self.point.write_bytes(b'changed')
            return {}

        with patch.object(recovery, '_compare', side_effect=replace_point):
            self.assertEqual(self.compare()['code'], 'recovery_changed')

    def test_requires_workspace_and_digest_and_excludes_restore_options(self):
        for extra in (['--data', 'd'], ['--confirm-sha256', 'x'],
                      ['--data', 'd', '--confirm-sha256', 'x', '--restore-to', 'out'],
                      ['--data', 'd', '--confirm-sha256', 'x', '--resume-restore']):
            with redirect_stderr(io.StringIO()) as err, self.assertRaises(SystemExit) as exc:
                __main__.main(['update-preflight', '--compare-recovery', 'private-path', *extra])
            self.assertEqual(exc.exception.code, 2)
            self.assertNotIn('private-path', err.getvalue())
