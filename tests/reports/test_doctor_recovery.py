"""Offline leftovers report for interrupted writes and restores, on throwaway folders only."""
from contextlib import redirect_stderr, redirect_stdout
import io
import json
import os
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch

from proxy_workbench import __main__ as entry
from proxy_workbench.base.storage import db
from proxy_workbench.reports import doctor
from proxy_workbench.base.maintenance import exclusive_lock
from tests.support.offline_guard import offline_network


MARKER = 'fixture-private-marker'
SECRET = 'do-not-echo-this'
OLD = time.time() - 3 * 86400


class DoctorRecoveryTests(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.data = self.home / MARKER
        self.data.mkdir()
        self.enterContext(patch.dict(os.environ, HOME=str(self.home), PROXY_WORKBENCH_DATA=str(self.home / 'default'),
                                     PROXY_WORKBENCH_API_TOKEN=SECRET))
        self.attempts = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, self.attempts, [])

    def put(self, relative, content=SECRET, *, age=OLD):
        path = self.data / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding='utf-8')
        os.utime(path, (age, age))
        return path

    def tree(self):
        return sorted((str(p.relative_to(self.home)), p.lstat().st_mtime_ns, p.lstat().st_size)
                      for p in self.home.rglob('*'))

    def cli(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            try:
                code = entry.main(['doctor', '--api-port', '0', '--gateway-port', '0', *args])
            except SystemExit as exc:
                code = exc.code
        text = out.getvalue() + err.getvalue()
        for private in (MARKER, SECRET, 'proxies.sqlite3', '.tmp', 'update-state'):
            self.assertNotIn(private, text)
        return code, out.getvalue(), err.getvalue()

    def types(self, report):
        return {group['type']: group for group in report['types']}

    def test_clean_folder_passes_and_reports_nothing_removed(self):
        self.put('gui-settings.json')
        self.put(f'{db.BACKUP_DIRNAME}/{db.DB_FILENAME}.v20.pre-migration.20260101T000000.bak')
        self.put(f'{db.BACKUP_DIRNAME}/{db.DB_FILENAME}.v20.pre-migration.20260101T000000.bak{db.MANIFEST_SUFFIX}')
        self.put('update-state.json.pending')
        self.put('update-state.json')  # A finished update keeps its rollback record.
        report = doctor.recovery(self.data)
        self.assertEqual((report['outcome'], report['ok'], report['total'], report['removed']), ('clean', True, 0, 0))

    def test_stale_leftovers_are_counted_by_type_without_names_or_contents(self):
        self.put('proxies.sqlite3-journal', 'x' * 100)
        self.put('gui-targets.json.tmp')
        self.put('exports/generations/g1/report.csv.tmp')
        self.put('.pwb-transfer-abc')
        self.put('gui-sources.json.restore-tmp')
        self.put('backups/.pwb-snapshot-zz/raw.sqlite', 'y' * 50)
        self.put(f'backups/{db.DB_FILENAME}.v20.pre-migration.20260101T000000.bak')
        self.put('update-state.json.pending')
        self.put('profile/system-proxy-recovery.json')
        os.utime(self.data / 'backups/.pwb-snapshot-zz', (OLD, OLD))
        before = self.tree()
        self.assertEqual(doctor.recovery(self.data)['outcome'], 'interrupted')
        self.assertEqual(self.tree(), before)
        files = [(name, size) for name, _, size in before if (self.home / name).is_file()]
        code, out, err = self.cli('--data', str(self.data), '--recovery', '--json')
        # The ordinary data check writes only an anonymous probe; no artifact changes.
        self.assertEqual([(name, size) for name, _, size in self.tree() if (self.home / name).is_file()], files)
        self.assertEqual((code, err), (1, ''))
        result = json.loads(out)
        self.assertFalse(result['ok'])
        report = result['recovery']
        self.assertEqual((report['outcome'], report['stale'], report['recent'], report['removed']),
                         ('interrupted', 9, 0, 0))
        counts = {kind: group['count'] for kind, group in self.types(report).items()}
        self.assertEqual(counts, dict(sqlite_journal=1, temporary_file=3, restore_temp=1, backup_snapshot=1,
                                      backup_unverified=1, interrupted_update=1, system_proxy_journal=1))
        self.assertEqual(self.types(report)['sqlite_journal']['bytes'], 100)
        self.assertEqual(self.types(report)['backup_snapshot']['bytes'], 50)
        for group in report['types']:
            self.assertTrue(group['action'] and group['label'])
        code, text, _ = self.cli('--data', str(self.data), '--recovery')
        self.assertEqual(code, 1)
        rows = [line for line in text.splitlines() if line.startswith('  ') and not line.startswith('    ')]
        self.assertEqual(len(rows), 7)

    def test_recent_leftover_is_in_progress_not_failure(self):
        self.put('gui-job.json.tmp', age=time.time() - 30)
        self.put('future.tmp', age=time.time() + 3600)
        report = doctor.recovery(self.data)
        self.assertEqual((report['outcome'], report['ok'], report['recent'], report['stale']),
                         ('in_progress', True, 2, 0))

    def test_held_lock_marks_sqlite_sidecars_active_but_old_temp_stays_stale(self):
        self.put('proxies.sqlite3-wal')
        self.put('proxies.sqlite3-shm')
        self.put('workbench.lock', '')
        with exclusive_lock(self.data / 'workbench.lock'):
            report = doctor.recovery(self.data)
            self.assertTrue(report['active'])
            self.assertEqual((report['outcome'], report['ok']), ('in_progress', True))
            self.assertEqual(self.types(report)['sqlite_journal']['active'], 2)
            self.put('old.json.tmp')
            report = doctor.recovery(self.data)
            self.assertEqual((report['outcome'], report['stale']), ('interrupted', 1))
        report = doctor.recovery(self.data)
        self.assertFalse(report['active'])
        self.assertEqual(report['stale'], 3)

    def test_symbolic_links_are_never_followed(self):
        outside = self.home / 'outside'
        outside.mkdir()
        (outside / 'foreign.tmp').write_text(SECRET, encoding='utf-8')
        os.utime(outside / 'foreign.tmp', (OLD, OLD))
        (self.data / 'linked').symlink_to(outside, target_is_directory=True)
        (self.data / 'pointer.tmp').symlink_to(outside / 'foreign.tmp')
        (self.data / 'held.lock').symlink_to(outside / 'foreign.tmp')
        report = doctor.recovery(self.data)
        self.assertEqual((report['outcome'], report['total'], report['skipped']), ('clean', 0, 3))
        alias = self.home / 'alias'
        alias.symlink_to(self.data, target_is_directory=True)
        self.put('x.tmp')
        report = doctor.recovery(alias)
        self.assertEqual((report['outcome'], report['ok'], report['reason']),
                         ('unavailable', False, 'data_directory_required'))

    def test_missing_folder_and_secret_store_are_not_scanned(self):
        self.put('vault/inner.tmp')
        self.assertEqual(doctor.recovery(self.data)['outcome'], 'clean')
        self.assertEqual(doctor.recovery(self.home / 'missing')['reason'], 'data_directory_required')
        self.assertFalse((self.home / 'missing').exists())

    def test_scan_limit_reports_incomplete_instead_of_clean(self):
        for index in range(5):
            self.put(f'file-{index}.json')
        with patch.object(doctor, 'MAX_ENTRIES', 3):
            report = doctor.recovery(self.data)
        self.assertEqual((report['outcome'], report['ok'], report['truncated']), ('incomplete', False, True))

    def test_recovery_requires_an_explicit_folder_and_stays_opt_in(self):
        self.put('left.tmp')
        code, out, err = self.cli('--recovery', '--json')
        self.assertEqual((code, out), (2, ''))
        self.assertIn('--data', err)
        code, out, _ = self.cli('--data', str(self.data), '--json')
        self.assertNotIn('recovery', json.loads(out))
        self.assertEqual(doctor.recovery(None)['reason'], 'explicit_data_required')


if __name__ == '__main__':
    unittest.main()
