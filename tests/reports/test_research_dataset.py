"""Optional SQLite research dataset from synthetic, never-contacted observations."""
from contextlib import closing, redirect_stderr, redirect_stdout
import gc
import hashlib
import io
import json
from pathlib import Path
import re
import sqlite3
import subprocess
import sys
import tempfile
import tracemalloc
import unittest
from unittest.mock import patch

from proxy_workbench.base.storage import db
from proxy_workbench.reports import research_report as rr
from tests.support.offline_guard import offline_network


JAN = 1704067200
FEB = 1706745600
PRIVATE = 'PRIVATE-marker'
TEXT = re.compile(r'\A(?:\d{4}-\d{2}|https?|socks[45])\Z')
FILES = {'report.html', 'methodology.md', 'observations.csv'}


class ResearchDatasetTests(unittest.TestCase):
    def setUp(self):
        problems = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, problems, [])
        self.addCleanup(problems.collect_children)
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.path = self.root / (PRIVATE + ' #.sqlite3')
        self.out = self.root / (PRIVATE + '-report')
        db.migrate(self.path)
        self.sequence = 0

    def rows(self, conn, hosts, *, passed=True, at=JAN, protocol='http', latency=None, repeat=1):
        # Numeric identifiers for an offline fixture only. No transport is installed.
        batch = []
        for i in hosts:
            proxy = f'{protocol}://11.0.{i // 250}.{i % 250 + 1}:8080'
            endpoint = db.upsert_endpoint(conn, proxy)
            access = PRIVATE + endpoint
            conn.execute("INSERT OR IGNORE INTO accesses(id,endpoint_id,mode,secret_ref,access_revision) "
                         "VALUES(?,?,'none',NULL,1)", (access, endpoint))
            verdict = dict(proxy=proxy, checked_at=at, endpoint_id=endpoint, check_passed=passed,
                           profile_id=PRIVATE, profile_revision=1, access_id=db.PUBLIC_ACCESS_ID,
                           access_revision=1, collection_id=db.PUBLIC_COLLECTION_ID, network_id=PRIVATE,
                           note='</td><script>' + PRIVATE, observed_asn=64496,
                           samples=[{'site': 'https://private.invalid/', 'login': PRIVATE}])
            if latency is not None:
                verdict['latency_ms'] = latency
            raw = json.dumps(verdict)
            for _ in range(repeat):
                self.sequence += 1
                batch.append((str(self.sequence), PRIVATE, endpoint, access, PRIVATE, at, at, raw))
        conn.executemany('''INSERT INTO observations(id, job_id, endpoint_id, access_id, access_revision,
                            profile_id, profile_revision, started_at, finished_at, verdict, error_code)
                            VALUES (?,?,?,?,1,?,1,?,?,CAST(? AS TEXT),NULL)''', batch)

    def cli(self, *extra, out=None, expected=0):
        stream = io.StringIO()
        with redirect_stdout(stream), redirect_stderr(stream):
            code = rr.main(['--db', str(self.path), '--output', str(out or self.out),
                            '--before', '2024-03-01', *extra])
        text = stream.getvalue()
        self.assertEqual(code, expected, text)
        self.private(text.encode())
        return text

    def private(self, data):
        for marker in (PRIVATE, str(self.root), '11.0.', 'private.invalid', '64496', '<script>', 'Traceback'):
            self.assertNotIn(marker.encode(), data)

    def files(self, directory, names=FILES | {rr.DATASET}):
        result = {path.name: path.read_bytes() for path in directory.iterdir()}
        self.assertEqual(set(result), names)
        for value in result.values():
            self.private(value)
        return result

    def tables(self, directory):
        uri = (directory / rr.DATASET).as_uri() + '?mode=ro'
        with closing(sqlite3.connect(uri, uri=True)) as conn:
            names = [row[0] for row in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")]
            self.assertEqual(names, ['checks_by_month', 'meta', 'passed_latency'])
            for name in names:
                for row in conn.execute(f'SELECT * FROM {name}'):
                    for value in row:
                        if isinstance(value, str) and name != 'meta':
                            self.assertRegex(value, TEXT)
                        self.assertNotIsInstance(value, bytes)
            return (conn.execute('SELECT * FROM checks_by_month ORDER BY 1, 2').fetchall(),
                    conn.execute('SELECT * FROM passed_latency ORDER BY 1, 2, lower_ms IS NULL, lower_ms').fetchall(),
                    dict(conn.execute('SELECT * FROM meta')),
                    conn.execute('''SELECT c.month_utc, c.protocol, c.passed, sum(l.checks)
                                      FROM checks_by_month c JOIN passed_latency l USING (month_utc, protocol)
                                     GROUP BY 1, 2''').fetchall())

    def test_dataset_repeats_released_rows_and_adds_safe_latency_histograms(self):
        with closing(db.connect(self.path)) as conn:
            self.rows(conn, range(10), latency=50)
            self.rows(conn, range(10), latency=99.9, repeat=2)
            self.rows(conn, range(10), latency=700)
            self.rows(conn, range(10, 20))  # passes without saved latency
            self.rows(conn, range(10), passed=False, latency=5)  # failures never enter histograms
            self.rows(conn, range(10), at=FEB, protocol='socks5h', latency=10**9)
            self.rows(conn, range(10), at=FEB, protocol='socks5', latency=True)
            self.rows(conn, range(10), at=FEB, protocol='socks5', passed=False)
        self.assertEqual(self.cli('--sqlite').splitlines(), ['Released groups: 2'])
        files = self.files(self.out)
        groups, latency, meta, sums = self.tables(self.out)
        csv = [tuple(int(v) if v.isdigit() else v for v in line.split(','))
               for line in files['observations.csv'].decode().splitlines()[1:]]
        self.assertEqual(groups, csv)
        self.assertEqual(groups, [('2024-01', 'http', 60, 50, 10), ('2024-02', 'socks5', 30, 20, 10)])
        self.assertEqual(latency, [('2024-01', 'http', 0, 100, 30), ('2024-01', 'http', 500, 1000, 10),
                                   ('2024-01', 'http', None, None, 10), ('2024-02', 'socks5', 5000, None, 10),
                                   ('2024-02', 'socks5', None, None, 10)])
        self.assertEqual(sums, [(m, p, n, n) for m, p, _, n, _ in groups])
        for month, protocol, checks, passed, failed in groups:
            self.assertEqual(checks, passed + failed)
        self.assertEqual(meta, {'schema': rr.DATASET_SCHEMA, 'report_schema': rr.SCHEMA,
                                'product_version': rr.PRODUCT_VERSION, 'workbench_schema': str(db.SCHEMA_VERSION),
                                'before_utc': '2024-03-01', 'min_hosts': '10'})
        method = files['methodology.md'].decode()
        self.assertIn('--output NEW_DIRECTORY --sqlite', method)
        self.assertIn('## SQLite dataset', method)

    def test_one_rare_bucket_withholds_the_whole_histogram_but_not_the_row(self):
        with closing(db.connect(self.path)) as conn:
            self.rows(conn, range(10), latency=50)
            self.rows(conn, [10], latency=3000, repeat=40)  # many checks of one IP stay rare
            self.rows(conn, range(10), passed=False)
            self.rows(conn, range(10), protocol='https', latency=200)
            self.rows(conn, range(9), protocol='https', passed=False)  # whole row suppressed
        self.cli('--sqlite')
        groups, latency, _, _ = self.tables(self.out)
        self.assertEqual(groups, [('2024-01', 'http', 60, 50, 10)])
        self.assertEqual(latency, [])

    def test_bytes_are_reproducible_and_flag_only_adds_the_dataset(self):
        with closing(db.connect(self.path)) as conn:
            self.rows(conn, range(12), latency=1500)
            self.rows(conn, range(10), passed=False)
        stamp = hashlib.sha256(self.path.read_bytes()).digest()
        self.cli('--sqlite')
        first = self.files(self.out)
        again = self.root / 'again'
        self.cli('--sqlite', out=again)
        self.assertEqual(first, self.files(again))
        plain = self.root / 'plain'
        self.assertEqual(self.cli(out=plain).splitlines(), ['Released groups: 1'])
        legacy = self.files(plain, FILES)
        self.assertEqual(legacy['observations.csv'], first['observations.csv'])
        self.assertEqual(legacy['report.html'], first['report.html'])
        self.assertEqual(legacy['methodology.md'], rr._method('2024-03-01').encode())
        self.assertNotIn(b'sqlite', legacy['methodology.md'].lower().replace(b'sqlite snapshot', b''))
        self.assertTrue(first['methodology.md'].startswith(legacy['methodology.md'].replace(
            b'NEW_DIRECTORY\n', b'NEW_DIRECTORY --sqlite\n')))
        self.assertEqual(hashlib.sha256(self.path.read_bytes()).digest(), stamp)
        self.assertEqual(set(self.root.iterdir()), {self.path, self.out, again, plain})

    def test_an_empty_release_still_produces_a_valid_dataset(self):
        self.cli('--sqlite')
        groups, latency, meta, sums = self.tables(self.out)
        self.assertEqual((groups, latency, sums), ([], [], []))
        self.assertEqual(meta['min_hosts'], '10')

    def test_failures_leave_no_directory_or_partial_files(self):
        with closing(db.connect(self.path)) as conn:
            self.rows(conn, range(10), latency=50)
        rows, histograms = rr._scan(self.path, FEB)
        broken = [(*histograms[0][:-1], histograms[0][-1] + 1)]
        with patch.object(rr, '_scan', return_value=(rows, broken)):
            self.cli('--sqlite', expected=2)
        self.assertFalse(self.out.exists())
        orphan = [('2024-02', *histograms[0][1:])]
        for bad in (histograms + [histograms[0]], histograms + orphan):
            with patch.object(rr, '_scan', return_value=(rows, bad)):
                self.cli('--sqlite', expected=2)
            self.assertFalse(self.out.exists())

        original = Path.open

        def flaky(path, mode='r', *args, **kwargs):
            if 'x' in mode and path.name == rr.DATASET:
                raise OSError(PRIVATE)
            return original(path, mode, *args, **kwargs)

        with patch.object(Path, 'open', flaky):
            self.cli('--sqlite', expected=2)
        self.assertFalse(self.out.exists())
        self.assertEqual(set(self.root.iterdir()), {self.path})
        self.cli('--sqlite')
        self.files(self.out)

    def test_flag_is_strict_and_reachable_from_both_entry_points(self):
        with closing(db.connect(self.path)) as conn:
            self.rows(conn, range(10), latency=50)
        base = ['--db', str(self.path), '--before', '2024-03-01']
        runs = ((['-m', 'proxy_workbench.research_report', *base, '--output', str(self.out), '--sqlite=' + PRIVATE], 2),
                (['-m', 'proxy_workbench.research_report', *base, '--output', str(self.out), '--sqlit'], 2),
                (['-m', 'proxy_workbench', 'research-report', *base, '--output', str(self.out), '--sqlite'], 0))
        for args, expected in runs:
            done = subprocess.run([sys.executable, *args], capture_output=True, text=True, timeout=30)
            self.private((done.stdout + done.stderr).encode())
            self.assertEqual(done.returncode, expected, done.stderr)
        self.assertEqual(self.tables(self.out)[1], [('2024-01', 'http', 0, 100, 10)])

    def test_scan_memory_does_not_grow_with_repeated_measurements(self):
        def peak():
            gc.collect()
            tracemalloc.start()
            try:
                result = rr._scan(self.path, FEB)
                return tracemalloc.get_traced_memory()[1], result
            finally:
                tracemalloc.stop()

        latencies = (5, 150, 300, 700, 1500, 3000, 9000, None)
        with closing(db.connect(self.path)) as conn:
            for k, latency in enumerate(latencies):
                self.rows(conn, range(40), latency=latency, repeat=5, at=JAN + k)
        peak()  # Warm imports and caches outside the comparison.
        small, (rows, histograms) = peak()
        self.assertEqual(rows, [('2024-01', 'http', 1600, 1600, 0)])
        self.assertEqual(len(histograms), len(latencies))
        with closing(db.connect(self.path)) as conn:
            for k, latency in enumerate(latencies):
                self.rows(conn, range(40, 400), latency=latency, repeat=6, at=JAN + 100 + k)
        large, (rows, histograms) = peak()
        self.assertEqual(rows, [('2024-01', 'http', 18880, 18880, 0)])
        self.assertEqual(sum(row[-1] for row in histograms), 18880)
        # Twelve times more checks and nine times more hosts. Retained state
        # is capped per cell, so only a small fixed overhead is allowed.
        self.assertLess(large - small, 256 * 1024, (small, large))


if __name__ == '__main__':
    unittest.main()
