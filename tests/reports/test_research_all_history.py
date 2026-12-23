"""Private history from closed, synthetic, never-contacted observations."""
from contextlib import closing, redirect_stderr, redirect_stdout
from datetime import datetime, timezone
import hashlib
import io
import json
import os
import sqlite3
import subprocess
import sys
import unittest
from unittest.mock import patch

from proxy_workbench.base.storage import db
from proxy_workbench.reports import research_report as rr
from tests.reports import test_research_report as fixtures


HEADER = 'sequence,month_utc,protocol,result,latency_ms,requests,reason\n'


class AllHistory(unittest.TestCase):
    setUp = fixtures.ResearchReportTests.setUp
    save = fixtures.ResearchReportTests.save
    private = fixtures.ResearchReportTests.private

    def cli(self, *extra, output=None, expected=0, module=False):
        args = ['--all-history', '--db', str(self.path), '--output', str(output or self.out), *extra]
        if module:
            done = subprocess.run([sys.executable, '-B', '-m', 'proxy_workbench', 'research-report', *args],
                                  capture_output=True, text=True, timeout=15)
            code, text = done.returncode, done.stdout + done.stderr
        else:
            log = io.StringIO()
            with redirect_stdout(log), redirect_stderr(log):
                code = rr.main(args)
            text = log.getvalue()
        self.private(text)
        self.assertEqual(code, expected, text)
        return text

    def bundle(self, target=None):
        target = target or self.out
        files = {path.name: path.read_bytes() for path in target.iterdir()}
        self.assertEqual(set(files), {'history.csv', 'methodology.md', 'SHA256SUMS'})
        for data in files.values():
            self.private(data.decode())
        checksums = ''.join(f'{hashlib.sha256(files[name]).hexdigest()}  {name}\n'
                            for name in ('history.csv', 'methodology.md'))
        self.assertEqual(files['SHA256SUMS'], checksums.encode())
        if os.name == 'posix':
            self.assertEqual(target.stat().st_mode & 0o077, 0)
            for name in files:
                self.assertEqual((target / name).stat().st_mode & 0o777, 0o600)
        return files

    def test_module_current_month_repeats_storage_order_and_private_output(self):
        now = datetime.now(timezone.utc)
        with closing(db.connect(self.path)) as conn:
            self.save(conn, 1, at=now.timestamp(), protocol='socks5h', fields={'latency_ms': 102.6, 'requests': 3})
            self.save(conn, 2, False, error='UNREACHABLE', fields={'requests': 0})
            self.save(conn, 2, fields={'requests': '1', 'latency_ms': True})
            self.save(conn, 3, at=fixtures.FEB, transform=lambda raw: json.dumps(
                {k: v for k, v in json.loads(raw).items() if k != 'check_passed'}))
            conn.execute('UPDATE observations SET rowid=rowid+200 WHERE id=?', ('2',))
        original = self.path.read_bytes()
        self.assertIn('Observations: 4', self.cli(module=True))
        first = self.bundle()
        self.assertEqual(first['history.csv'].decode(), HEADER +
                         f'1,{now:%Y-%m},socks5,passed,103,3,\n'
                         '2,2024-01,http,passed,,,\n'
                         '3,2024-02,http,passed,,,\n'
                         '4,2024-01,http,failed,,0,\n')
        self.assertIn('Verified', self.cli('--verify', module=True))
        other = self.root / 'repeat'
        self.cli(output=other)
        self.assertEqual(first, self.bundle(other))
        self.assertEqual(self.path.read_bytes(), original)
        public = self.root / 'public'
        rr.export(self.path, public, '2024-02-01', measurements=True)
        self.assertNotIn('history.csv', os.listdir(public))
        self.assertEqual(len((public / 'measurements.csv').read_text().splitlines()), 3)
        self.assertNotIn('--all-history', (public / 'methodology.md').read_text())

    def test_nonconclusive_or_unfinished_never_becomes_a_failure(self):
        with closing(db.connect(self.path)) as conn:
            for code in ('TARGET_UNAVAILABLE', 'E_JOB_CANCELLED', 'E_LIMIT_BUDGET', 'RATE_LIMITED', 'LOCAL_DENIED'):
                self.save(conn, 1, False, error=code, fields={'requests': 3})
            self.save(conn, 1, False, fields={'requests': 0, 'samples': [], 'reputation': {'local_rule': 'deny'}})
            self.save(conn, 1, fields={'check_passed': 'true'})
            self.save(conn, 1, fields={'error': fixtures.PRIVATE})
            self.save(conn, 1, fields={'state': 'pending'})
            self.save(conn, 1, finished=fixtures.JAN - 1)
            self.save(conn, 1, at=1e100)
            self.save(conn, 1)
            conn.execute('UPDATE observations SET finished_at=NULL WHERE id=?', ('12',))
        self.cli()
        self.assertEqual(self.bundle()['history.csv'].decode(), HEADER +
                         ''.join(f'{i},,,unknown,,,inconclusive\n' for i in range(1, 10)) +
                         ''.join(f'{i},,,unknown,,,incomplete\n' for i in range(10, 13)))

    def test_orphans_malformed_private_and_oversized_rows_keep_their_positions(self):
        with closing(db.connect(self.path)) as conn:
            self.save(conn, 1, mode='manual')
            self.save(conn, 2, address='http://10.2.3.4:80')
            self.save(conn, 3, address='http://user:PRIVATE-marker@11.0.0.3:80')
            for fields in ({'collection_id': fixtures.PRIVATE}, {'access_ref': fixtures.PRIVATE},
                           {'credentials_state': 'reference'}, {'checked_at': 1}, {'access_revision': 2},
                           {'endpoint_id': 'other'}, {'profile_revision': True}):
                self.save(conn, 4, fields=fields)
            for transform in (lambda _: b'\xff', lambda _: '{', lambda raw: '{"check_passed":true,' + raw[1:],
                              lambda raw: ' ' * (5 * rr.quality.VERDICT_LIMIT) + raw):
                self.save(conn, 4, transform=transform)
            self.save(conn, 5)
            self.save(conn, 6)
            self.save(conn, 7)
            orphan = self.sequence - 2
            conn.execute('UPDATE observations SET error_code=CAST(? AS TEXT) WHERE id=?',
                         (b'\xff', str(orphan + 1)))
        with closing(sqlite3.connect(self.path)) as conn:
            conn.execute('PRAGMA foreign_keys=OFF')
            conn.execute('DELETE FROM accesses WHERE id=(SELECT access_id FROM observations WHERE id=?)',
                         (str(orphan),))
            conn.commit()
        self.cli()
        self.assertEqual(self.bundle()['history.csv'].decode(), HEADER +
                         ''.join(f'{i},,,unknown,,,withheld\n' for i in range(1, self.sequence)) +
                         f'{self.sequence},2024-01,http,passed,,,\n')
        self.cli('--verify')

    def test_empty_snapshot_no_overwrite_no_sidecars_or_mixed_modes(self):
        for extra in (['--before', '2024-03-01'], ['--measurements'], ['--sqlite'], ['--reproduce']):
            self.cli(*extra, expected=2, module=True)
        self.assertFalse(self.out.exists())
        self.assertIn('Observations: 0', self.cli())
        first = self.bundle()
        self.assertEqual(first['history.csv'], HEADER.encode())
        self.cli(expected=2)
        self.cli('--verify')
        self.path.with_name(self.path.name + '-wal').touch()
        self.cli('--verify', expected=2)
        self.assertEqual(first, self.bundle())

    def test_verify_recomputes_all_bytes_and_rejects_replaced_outputs(self):
        with closing(db.connect(self.path)) as conn:
            self.save(conn, 1)
        self.cli()
        files = self.bundle()
        for name, original in files.items():
            path = self.out / name
            path.write_bytes(original + b'changed')
            self.cli('--verify', expected=1)
            self.assertEqual(path.read_bytes(), original + b'changed')
            path.write_bytes(original)
        extra = self.out / fixtures.PRIVATE
        extra.write_text('private')
        self.cli('--verify', expected=1)
        extra.unlink()
        with closing(db.connect(self.path)) as conn:
            self.save(conn, 1)
        self.cli('--verify', expected=1)
        self.assertEqual(self.bundle(), files)

    def test_unstable_or_inconsistent_source_and_failed_copy_leave_no_report(self):
        with patch.object(rr, '_stamp', side_effect=[1, 2]):
            self.cli(expected=2)
        self.assertFalse(self.out.exists())
        with closing(db.connect(self.path)) as conn:
            self.save(conn, 1)
        with patch.object(rr.shutil, 'copyfileobj', side_effect=OSError(fixtures.PRIVATE)):
            self.cli(expected=2)
        self.assertFalse(self.out.exists())
        with patch.object(rr, '_HISTORY_QUERY', rr._HISTORY_QUERY + ' LIMIT 0'):
            self.cli(expected=2)
        self.assertFalse(self.out.exists())
