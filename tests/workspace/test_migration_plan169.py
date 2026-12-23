"""Users can see and exercise a real SQLite upgrade before starting the application."""
from contextlib import closing, redirect_stderr, redirect_stdout
import io
import json
import os
from pathlib import Path, PureWindowsPath
import sqlite3
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from proxy_workbench import __main__
from proxy_workbench.base.storage import db
from proxy_workbench.desktop import artifacts as desktop_artifacts
from proxy_workbench.reports import doctor
from proxy_workbench.workspace import migration_plan
from proxy_workbench.desktop.updates import portable_profile
from tests.support.offline_guard import offline_network
from tests.base.storage.test_area_ddl_migration import migrate_upto


class StoppedProfile(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.data = self.home / 'not-a-public-profile'
        self.data.mkdir(mode=0o700)
        self.scratch = self.home / 'private'
        if os.name == 'nt':
            from proxy_workbench.base.storage.private_windows import _Windows
            _Windows(self.scratch)._mkdir(self.scratch)
        else:
            self.scratch.mkdir(mode=0o700)
        self.path = self.data / db.DB_FILENAME
        self.enterContext(patch.dict(os.environ, HOME=str(self.home), PROXY_WORKBENCH_DATA=str(self.data)))
        self.attempts = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, self.attempts, [])

    def snapshot(self):
        return {p.relative_to(self.data): (p.lstat().st_mtime_ns, p.read_bytes() if p.is_file() else None)
                for p in (self.data, *self.data.rglob('*'))}

    def command(self, *args, status=0):
        before = self.snapshot()
        out, err = io.StringIO(), io.StringIO()
        with (redirect_stdout(out), redirect_stderr(err), patch.object(doctor, 'inspect', side_effect=AssertionError)):
            code = __main__.main(['doctor', '--data', str(self.data), '--migration-plan', '--json', *args])
        self.assertEqual(err.getvalue(), '')
        report = json.loads(out.getvalue())
        self.assertEqual(status, code, report)
        self.assertEqual(report['ok'], code == 0)
        self.assertFalse(report['internet_checked'])
        for marker in ('not-a-public-profile', 'not-a-public-label', str(self.home)):
            self.assertNotIn(marker, out.getvalue())
        self.assertEqual(before, self.snapshot())
        self.assertEqual([], list(self.scratch.iterdir()))
        return report

    def old(self, version=18):
        migrate_upto(self.path, version)
        with closing(db.connect(self.path)) as conn:
            db.create_collection(conn, 'not-a-public-label', collection_id='stored-collection')
            key = db.upsert_endpoint(conn, '192.0.2.1:8080')
            db.add_member(conn, 'stored-collection', key)

    def test_trial_three_versions_and_no_live_sidecars(self):
        for version in (18, 19, 20):
            with self.subTest(version=version):
                self.old(version)
                try:
                    preview = self.command()
                    self.assertEqual(preview['schema'], version)
                    self.assertTrue(preview['backup_required'])
                    self.assertIsNone(preview['trial'])
                    self.assertEqual([s['version'] for s in preview['steps']], list(range(version, db.SCHEMA_VERSION+1)))
                    self.assertTrue(preview['steps'][0]['boundary'])
                    self.assertTrue(preview['space']['same_volume'])
                    self.assertEqual(preview['space']['data']['required_bytes'],
                                     preview['space']['workspace_bytes'] + preview['space']['backup_bytes'])
                    trial = self.command('--rehearse-in', str(self.scratch))['trial']
                    self.assertEqual(trial['schema'], db.SCHEMA_VERSION)
                    self.assertTrue(trial['backup_verified'])
                    with closing(sqlite3.connect(self.path.as_uri() + '?mode=ro&immutable=1', uri=True)) as reader:
                        self.assertEqual(trial['content_tables'], len(db.tables(reader)) - 1)
                    self.assertIsNone(trial['identity_tables'])
                finally:
                    self.path.unlink(missing_ok=True)

    def test_trial_rebuild_preserves_earlier_keys(self):
        self.old(12)
        plan = self.command('--rehearse-in', str(self.scratch))
        self.assertEqual(plan['space']['workspace_bytes'], self.path.stat().st_size + 1024**2)
        self.assertIn('membership', plan['trial']['identity_tables'])
        self.assertIsNone(plan['trial']['content_tables'])

    def test_no_database_is_created_or_replaced(self):
        self.assertEqual(self.command(status=1)['code'], 'database_missing')
        self.path.touch()
        self.assertEqual(self.command(status=1)['code'], 'invalid_database')
        self.path.write_bytes(b'not-a-public-label')
        self.assertEqual(self.command(status=1)['code'], 'invalid_database')

    def test_incomplete_or_foreign_schema_never_rehearsed(self):
        self.old()
        with closing(sqlite3.connect(self.path)) as conn:
            conn.execute('DROP TABLE profiles')
        self.assertEqual(self.command(status=1)['code'], 'incomplete_schema')
        with closing(sqlite3.connect(self.path)) as conn:
            conn.execute('PRAGMA application_id=1234')
        self.assertEqual(self.command(status=1)['code'], 'foreign_database')

    def test_current_or_newer_schema_and_good_backup_are_distinct(self):
        self.old()
        db.migrate(self.path)
        bad = self.data / 'backups' / 'not-a-public-label.bak'
        bad.write_bytes(b'broken')
        current = self.command('--rehearse-in', str(self.scratch))
        self.assertEqual(current['status'], 'current')
        self.assertFalse(current['backup_required'])
        self.assertIsNone(current['trial'])
        self.assertEqual(current['skipped_backups'], 1)
        with closing(sqlite3.connect(self.path)) as conn:
            conn.execute('PRAGMA user_version=999')
        ahead = self.command(status=1)
        self.assertEqual(ahead['code'], 'newer_database')
        self.assertEqual(ahead['last_good']['schema'], 18)
        self.assertEqual(current['last_good'], ahead['last_good'])

    def test_stop_if_journal_or_an_update_is_pending(self):
        self.old()
        for file in ('desktop-instance.lock', 'update-state.json.pending', db.DB_FILENAME+'-journal',
                     db.DB_FILENAME+'-wal', db.DB_FILENAME+'-shm', 'personal.sqlite3-wal', 'gui-settings.json.tmp'):
            marker = self.data / file
            marker.write_bytes(b'1')
            self.assertIn(self.command(status=1)['code'],
                          ('instance_running', 'pending_changes', 'pending_update', 'pending_wal_changes'))
            marker.unlink()
        (self.data / desktop_artifacts.INSTALL_DIRECTORY).mkdir()
        (self.data / desktop_artifacts.INSTALL_DIRECTORY / desktop_artifacts.FIRST_LAUNCH).touch()
        self.assertEqual(self.command(status=1)['code'], 'pending_update')

    def test_reject_unsafe_trial_paths_and_links(self):
        self.old()
        self.assertEqual(self.command('--rehearse-in', str(self.data), status=1)['code'], 'separate_folder_required')
        scratch = self.data / 'scratch'
        scratch.mkdir(mode=0o700)
        self.assertEqual(self.command('--rehearse-in', str(scratch), status=1)['code'], 'separate_folder_required')
        if os.name == 'posix':
            self.scratch.chmod(0o755)
            self.assertEqual(self.command('--rehearse-in', str(self.scratch), status=1)['code'], 'private_folder_required')
            (self.data / 'backups').symlink_to(self.scratch)
            self.assertEqual(self.command(status=1)['code'], 'unsafe_path')
            (self.data / 'backups').unlink()
        os.link(self.path, self.home / 'second')
        self.assertEqual(self.command(status=1)['code'], 'unsafe_path')

    def test_low_space_and_private_rows_block_before_copy(self):
        self.old()
        with (patch.object(migration_plan.shutil, 'disk_usage', return_value=SimpleNamespace(free=1048576)),
              patch.object(migration_plan, '_rehearse', side_effect=AssertionError)):
            report = self.command('--rehearse-in', str(self.scratch), status=1)
            self.assertEqual(report['code'], 'insufficient_space')
        with closing(db.connect(self.path)) as conn:
            conn.execute("INSERT INTO profiles(id,config) VALUES('private',?)",
                         (json.dumps(dict(password='not-a-public-label')),))
        self.assertEqual(self.command('--rehearse-in', str(self.scratch), status=1)['code'], 'backup_refused')

    def test_rehearsal_detects_loss_and_discards_the_copy(self):
        self.old()
        original = db.migrate

        def broken(path, **kw):
            result = original(path, **kw)
            with closing(db.connect(path)) as conn:
                conn.execute("UPDATE collections SET name='changed' WHERE id='stored-collection'")
            return result
        with patch.object(db, 'migrate', side_effect=broken):
            self.assertEqual(self.command('--rehearse-in', str(self.scratch), status=1)['code'], 'trial_data_changed')

    def test_detect_new_write_after_preview(self):
        self.old()
        original = migration_plan._inspect

        def raced(*args):
            original(*args)
            (self.data / 'gui-settings.json').write_text('{}')
        with patch.object(migration_plan, '_inspect', side_effect=raced):
            report = migration_plan.inspect(self.data, rehearse_in=self.scratch)
        self.assertEqual(report['code'], 'source_changed')
        self.assertIsNone(report['trial'])

    def test_portable_routes_the_preview_before_creating_the_profile(self):
        self.old()
        root = self.home / 'portable'
        root.mkdir()
        self.data.rename(root / 'data')
        self.data = root / 'data'
        before = self.snapshot()
        with redirect_stdout(io.StringIO()):
            self.assertEqual(portable_profile.transfer(root, ['doctor', '--data', str(self.data),
                                                               '--migration-plan', '--json'], linux=True), 0)
        self.assertEqual(before, self.snapshot())
        self.assertEqual([self.data], list(root.iterdir()))
        with self.assertRaises(ValueError):
            portable_profile.transfer(root, ['doctor', '--data', str(self.home), '--migration-plan'])

    def test_separate_cli_never_imports_the_gui_or_checks_ports(self):
        self.old()
        before = self.snapshot()
        program = """import runpy, sys
sys.modules['httpx'] = None
sys.modules['keyring'] = None
sys.modules['proxy_workbench.web.app'] = None
runpy.run_module('proxy_workbench', run_name='__main__')
"""
        result = subprocess.run([sys.executable, '-B', '-c', program, 'doctor', '--migration-plan',
                                 '--data', str(self.data), '--json'],
                                text=True, capture_output=True, timeout=30)
        self.attempts.collect_children()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(json.loads(result.stdout)['ok'])
        self.assertEqual(before, self.snapshot())

    def test_windows_path_check_never_imports_private_storage_or_network_stack(self):
        self.assertTrue(migration_plan.workspace_move.windows_local_path(PureWindowsPath(r'D:\a\proxy-workbench\data')))
        for bad in (r'\\server\share\data', r'D:\a\CON\data', r'D:\a\bad \data', r'D:\a\bad.\data', r'D:\a\a:b\data'):
            self.assertFalse(migration_plan.workspace_move.windows_local_path(PureWindowsPath(bad)), bad)
        nt_os = SimpleNamespace(name='nt', fspath=os.fspath)
        with (patch.dict(sys.modules, {'proxy_workbench.base.storage.private_windows': None, 'httpx': None, 'keyring': None}),
              patch.object(migration_plan.workspace_move, 'os', nt_os),
              patch.object(migration_plan.workspace_move, 'windows_local_path', return_value=True) as local):
            self.assertEqual(migration_plan._folder(self.data), self.data.resolve())
            local.assert_called_once()
        with (patch.dict(sys.modules, {'proxy_workbench.base.storage.private_windows': None}),
              patch.object(migration_plan.workspace_move, 'os', nt_os),
              patch.object(migration_plan.workspace_move, 'windows_local_path', return_value=False)):
            with self.assertRaisesRegex(migration_plan._Refusal, '^unsafe_path$'):
                migration_plan._folder(self.data)

    def test_requires_an_explicit_profile_and_no_additional_actions(self):
        for extra in ([], ['--data', 'a', '--data', 'b'], ['--data', 'a', '--check-internet'],
                      ['--data', 'a', '--port-details'], ['--data', 'a', '--recovery']):
            with self.assertRaises(SystemExit) as exc, redirect_stderr(io.StringIO()):
                doctor.main(['--migration-plan', *extra])
            self.assertEqual(exc.exception.code, 2)
        self.assertEqual(list(self.data.iterdir()), [])
