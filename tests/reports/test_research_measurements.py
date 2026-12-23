"""Private per-observation CSV from a synthetic closed public-history database."""
from contextlib import closing, redirect_stderr, redirect_stdout
import gc
import hashlib
import io
import json
from pathlib import Path
import subprocess
import sys
import tracemalloc
import unittest
from unittest.mock import patch

from proxy_workbench.base.storage import db
from proxy_workbench.reports import research_report as rr
from tests.reports import test_research_dataset as dataset
from tests.reports.test_research_report import JAN, FEB, MAR, PRIVATE
from tests.reports import test_research_report as fixtures


HEADER = 'sequence,month_utc,protocol,result,latency_ms,requests\n'


class Measurements(unittest.TestCase):
    # Reuse the guarded temporary database and private marker checks.
    setUp = fixtures.ResearchReportTests.setUp
    save = fixtures.ResearchReportTests.save
    cohort = fixtures.ResearchReportTests.cohort
    private = fixtures.ResearchReportTests.private

    def cli(self, *extra, output=None, expected=0):
        log = io.StringIO()
        with redirect_stdout(log), redirect_stderr(log):
            rc = rr.main(['--db', str(self.path), '--before', '2024-03-01',
                          '--output', str(output or self.out), *extra])
        self.private(log.getvalue())
        self.assertEqual(rc, expected, log.getvalue())
        return log.getvalue()

    def files(self, directory):
        contents = {p.name: p.read_bytes() for p in directory.iterdir()}
        for raw in contents.values():
            self.private(raw.decode('ascii', errors='ignore'))
        return contents

    def test_explicit_flag_releases_repeats_and_rare_rows_without_affecting_aggregates(self):
        with closing(db.connect(self.path)) as conn:
            self.save(conn, 1, at=FEB, protocol='socks5h', fields={'latency_ms': 102.5, 'requests': 3})
            self.save(conn, 1, at=FEB, protocol='socks5h', fields={'latency_ms': 103.5, 'requests': 2})
            self.save(conn, 2, False, error='UNREACHABLE', fields={'requests': 0})
            self.cohort(conn, protocol='https', fields={'latency_ms': 17.4, 'requests': 1})
        original = hashlib.sha256(self.path.read_bytes()).digest()
        self.cli('--sqlite')
        default = self.files(self.out)
        self.assertNotIn('measurements.csv', default)
        self.assertNotIn(b'--measurements', default['methodology.md'])
        self.assertEqual(default['observations.csv'].splitlines()[1:], [b'2024-01,https,10,10,0'])
        a, b = self.root / 'one', self.root / 'two'
        for target in (a, b):
            self.assertEqual(self.cli('--sqlite', '--measurements', output=target), 'Released groups: 1\n')
        rows = self.files(a)
        self.assertEqual(rows, self.files(b))
        for name in ('observations.csv', 'report.html', 'dataset.sqlite'):
            self.assertEqual(default[name], rows[name])
        method = rows['methodology.md']
        self.assertIn(b'--output NEW_DIRECTORY --sqlite --measurements', method)
        self.assertIn(b'before aggregate', method)
        self.assertEqual(rows['measurements.csv'].decode('ascii'), HEADER +
                         '1,2024-02,socks5,passed,102,3\n2,2024-02,socks5,passed,104,2\n'
                         '3,2024-01,http,failed,,0\n' +
                         ''.join(f'{i},2024-01,https,passed,17,1\n' for i in range(4, 14)))
        self.assertEqual(hashlib.sha256(self.path.read_bytes()).digest(), original)

    def test_invalid_identity_private_access_and_inconclusive_results_never_get_a_sequence(self):
        with closing(db.connect(self.path)) as conn:
            self.save(conn, 1, fields={'requests': 1})
            for address in ('http://10.2.3.4:80', 'https://private.invalid:443',
                            'http://user:PRIVATE-marker@11.0.0.1:8080', 'http://[::ffff:127.0.0.1]:80'):
                self.save(conn, 1, address=address)
            self.save(conn, 2, mode='manual')
            self.save(conn, 3, False, error='TARGET_UNAVAILABLE')
            self.save(conn, 4, finished=MAR)
            self.save(conn, 5, finished=JAN - 1)
            for fields in ({'collection_id': PRIVATE}, {'access_id': PRIVATE}, {'access_revision': 2},
                           {'profile_revision': True}, {'profile_id': 'other'}, {'endpoint_id': 'other'},
                           {'checked_at': JAN+2}, {'check_passed': 'true'}, {'error': 'E_LIMIT_BUDGET'}):
                self.save(conn, 6, fields=fields)
            for change in (lambda raw: b'\xff', lambda raw: '{', lambda raw: ' ' * rr.quality.VERDICT_LIMIT + raw,
                           lambda raw: '{"collection_id":"private",' + raw[1:]):
                self.save(conn, 7, transform=change)
            def legacy(raw):
                row = json.loads(raw)
                del row['check_passed']
                return json.dumps(row)
            self.save(conn, 8, False, transform=legacy)
        self.cli('--measurements')
        files = self.files(self.out)
        self.assertEqual(files['measurements.csv'].decode('ascii'), HEADER +
                         '1,2024-01,http,passed,,1\n2,2024-01,http,failed,,\n')
        self.assertEqual(len(files['observations.csv'].splitlines()), 1)
        self.assertNotIn(b'--sqlite', files['methodology.md'])

    def test_only_bounded_numeric_values_never_formats_or_untrusted_strings(self):
        with closing(db.connect(self.path)) as conn:
            values = [True, -3, 10**32, '=PRIVATE-marker', '@private.invalid', {}, ['secret']]
            for i, value in enumerate(values, 1):
                self.save(conn, i, fields=dict(requests=value, latency_ms=value, filename=PRIVATE,
                                                geo={'latitude': 55.55}, label='=PRIVATE-marker'))
        self.cli('--measurements')
        self.assertEqual(self.files(self.out)['measurements.csv'].decode('ascii'),
                         HEADER + ''.join(f'{i},2024-01,http,passed,,\n' for i in range(1, len(values)+1)))

    def test_guarded_cli_entry_and_header_only_snapshot(self):
        for command, output in [(['proxy_workbench', 'research-report'], self.out),
                                 (['proxy_workbench.reports.research_report'], self.root / 'module')]:
            args = [sys.executable, '-m', *command, '--db', str(self.path), '--before', '2024-03-01',
                    '--output', str(output)]
            for flag, code in [('--measure', 2), ('--measurements=' + PRIVATE, 2), ('--measurements', 0)]:
                result = subprocess.run([*args, flag], capture_output=True, timeout=30, text=True)
                self.private(result.stdout + result.stderr)
                self.assertEqual(result.returncode, code, result.stderr)
            self.assertEqual(self.files(output)['measurements.csv'], HEADER.encode())

    def test_changed_input_or_failed_copy_removes_all_staged_results(self):
        with closing(db.connect(self.path)) as conn:
            self.cohort(conn)
        stamp = rr._stamp(self.path)
        with patch.object(rr, '_stamp', side_effect=[stamp, (*stamp[:-1], stamp[-1]+1)]):
            self.cli('--measurements', expected=2)
        self.assertFalse(self.out.exists())

        def fail(source, target, length):
            target.write(source.read(8))
            raise OSError(PRIVATE)

        with patch.object(rr.shutil, 'copyfileobj', fail):
            self.cli('--measurements', '--sqlite', expected=2)
        self.assertEqual(list(self.root.iterdir()), [self.path])
        journal = Path(str(self.path) + '-wal')
        journal.touch()
        self.cli('--measurements', expected=2)
        self.assertFalse(self.out.exists())

    def test_streaming_heap_stays_bounded_as_history_grows(self):
        def peak(output):
            gc.collect()
            tracemalloc.start()
            try:
                self.cli('--measurements', output=output)
                return tracemalloc.get_traced_memory()[1]
            finally:
                tracemalloc.stop()

        with closing(db.connect(self.path)) as conn:
            dataset.ResearchDatasetTests.rows(self, conn, range(10), repeat=100, latency=123)
        peak(self.root / 'warm')
        small = peak(self.out)
        with closing(db.connect(self.path)) as conn:
            dataset.ResearchDatasetTests.rows(self, conn, range(10), repeat=1100, latency=123)
        target = self.root / 'large'
        large = peak(target)
        with (target / 'measurements.csv').open() as stream:
            self.assertEqual(sum(1 for _ in stream), 12001)
        self.assertLess(large - small, 256 * 1024, (small, large))
