"""Research exports from synthetic, never-contacted observations."""
from contextlib import closing, redirect_stderr, redirect_stdout
import hashlib
import io
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench.base.storage import db
from proxy_workbench.reports import research_report as rr
from tests.support.offline_guard import offline_network


JAN = 1704067200
FEB = 1706745600
MAR = 1709251200
PRIVATE = 'PRIVATE-marker'


class ResearchReportTests(unittest.TestCase):
    def setUp(self):
        problems = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, problems, [])
        self.addCleanup(problems.collect_children)
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.path = self.root / (PRIVATE + ' #.sqlite3')
        self.out = self.root / (PRIVATE + '-report')
        db.migrate(self.path)
        self.sequence = 0

    def save(self, conn, i, passed=True, *, at=JAN, protocol='http', address=None,
             mode='none', fields=None, error=None, finished=None, transform=None):
        # Numeric identifiers for an offline fixture only. No transport is installed.
        proxy = address or f'{protocol}://11.0.0.{i}:8080'
        endpoint = db.upsert_endpoint(conn, proxy)
        access = PRIVATE + endpoint + mode
        conn.execute('INSERT OR IGNORE INTO accesses(id,endpoint_id,mode,secret_ref,access_revision) '
                     'VALUES(?,?,?,?,1)', (access, endpoint, mode, None if mode == 'none' else PRIVATE))
        row = dict(proxy=proxy, checked_at=at, endpoint_id=endpoint, check_passed=passed,
                   profile_id=PRIVATE, profile_revision=1, access_id=db.PUBLIC_ACCESS_ID,
                   access_revision=1, collection_id=db.PUBLIC_COLLECTION_ID, network_id=PRIVATE,
                   history={'last_ok': at if passed else None}, note='</td><script>' + PRIVATE,
                   samples=[{'site': 'https://private.invalid/', 'login': PRIVATE}], observed_asn=64496)
        row.update(fields or {})
        raw = json.dumps(row)
        self.sequence += 1
        conn.execute('''INSERT INTO observations(id, job_id, endpoint_id, access_id, access_revision,
                        profile_id, profile_revision, started_at, finished_at, verdict, error_code)
                        VALUES (?,?,?,?,1,?,1,?,?,CAST(? AS TEXT),?)''',
                     (str(self.sequence), PRIVATE, endpoint, access, PRIVATE, at, at if finished is None else finished,
                      transform(raw) if transform else raw, error))

    def cohort(self, conn, n=10, **kwargs):
        for i in range(1, n + 1):
            self.save(conn, i, **kwargs)

    def cli(self, *, source=None, out=None, before='2024-03-01', expected=0):
        stream = io.StringIO()
        with redirect_stdout(stream), redirect_stderr(stream):
            code = rr.main(['--db', str(source or self.path), '--output', str(out or self.out),
                            '--before', before])
        text = stream.getvalue()
        self.assertEqual(code, expected, text)
        self.private(text)
        return text

    def private(self, text):
        for marker in (PRIVATE, str(self.root), '11.0.', 'private.invalid', '64496', '<script>', 'Traceback'):
            self.assertNotIn(marker, text)

    def files(self, directory):
        result = {path.name: path.read_bytes() for path in directory.iterdir()}
        self.assertEqual(set(result), {'report.html', 'methodology.md', 'observations.csv'})
        for value in result.values():
            self.private(value.decode())
        return result

    def test_module_entry_point_and_parser_redact_argument_errors(self):
        with closing(db.connect(self.path)) as conn:
            self.cohort(conn)
        command = [sys.executable, '-m', 'proxy_workbench.research_report', '--db', str(self.path),
                   '--before', '2024-03-01', '--output', str(self.out)]
        for extra, expected in ((['--' + PRIVATE], 2), ([], 0), ([], 2)):
            done = subprocess.run(command + extra, capture_output=True, text=True, timeout=15)
            self.private(done.stdout + done.stderr)
            self.assertEqual(done.returncode, expected, done.stderr)
        self.assertIn(b'2024-01,http,10,10,0', self.files(self.out)['observations.csv'])

    def test_reproducible_pooled_rate_and_charts_cover_only_released_checks(self):
        with closing(db.connect(self.path)) as conn:
            self.cohort(conn, at=FEB, protocol='socks5h')
            self.cohort(conn)
            self.cohort(conn, passed=False)
            self.save(conn, 1, passed=False, at=JAN + 1)
            self.cohort(conn, n=9, protocol='https')
            self.cohort(conn, at=MAR)
            self.save(conn, 1, at=FEB, finished=MAR, protocol='socks5')
        stamp = hashlib.sha256(self.path.read_bytes()).digest()
        self.cli()
        first = self.files(self.out)
        self.assertEqual(first['observations.csv'].decode(),
                         'month_utc,protocol,checks,passed,failed\n2024-01,http,21,10,11\n2024-02,socks5,10,10,0\n')
        html = first['report.html'].decode()
        self.assertIn('20 of 31 released checks passed (64.5%)', html)
        self.assertEqual(html.count('<meter '), 2)
        self.assertIn("default-src 'none'", html)
        self.assertNotIn('https:', html)
        self.assertIn('2024-03-01', first['methodology.md'].decode())
        second = self.root / 'second'
        self.cli(out=second)
        self.assertEqual(first, self.files(second))
        self.assertEqual(hashlib.sha256(self.path.read_bytes()).digest(), stamp)
        self.assertEqual(set(self.root.iterdir()), {self.path, self.out, second})

    def test_repeated_ports_and_mapped_aliases_cannot_release_a_rare_outcome(self):
        with closing(db.connect(self.path)) as conn:
            self.cohort(conn, n=18)
            self.cohort(conn, n=9, passed=False)
            for i in range(50):
                self.save(conn, 1, False, address=f'http://[::ffff:11.0.0.1]:{8000+i}')
            self.cohort(conn, n=9, protocol='socks5')
            self.save(conn, 1, protocol='socks5h')
        self.cli()
        files = self.files(self.out)
        self.assertEqual(files['observations.csv'].count(b'\n'), 1)
        self.assertIn(b'No pass rate is available', files['report.html'])
        self.assertNotIn(b'2024-01', files['report.html'])

    def test_private_inconclusive_malformed_and_oversized_rows_never_change_denominators(self):
        with closing(db.connect(self.path)) as conn:
            self.cohort(conn)
            for address in ('http://private.invalid:80', 'http://user:PRIVATE-marker@11.0.0.1:8080',
                            'http://10.0.0.1:8080', 'http://[::ffff:10.0.0.1]:8080',
                            'http://127.0.0.1:8080', 'http://[fe80::1]:8080', 'http://224.0.0.1:80'):
                self.save(conn, 1, address=address)
            self.save(conn, 1, mode='manual')
            self.save(conn, 1, False, error='TARGET_UNAVAILABLE')
            self.save(conn, 1, False, fields={'error_code': 'E_LIMIT_BUDGET'})
            for fields in ({'collection_id': PRIVATE}, {'access_id': PRIVATE}, {'checked_at': JAN+1},
                           {'profile_revision': True}, {'profile_id': 'other'}, {'access_revision': 2},
                           {'endpoint_id': 'wrong'}, {'check_passed': 'true'}, {'error': 'UNREACHABLE'}):
                self.save(conn, 1, fields=fields)
            for transform in (lambda raw: '{', lambda raw: b'\xff', lambda raw: ' ' * rr.quality.VERDICT_LIMIT + raw,
                              lambda raw: '{"collection_id":"private",' + raw[1:]):
                self.save(conn, 1, transform=transform)
        self.cli()
        self.assertEqual(self.files(self.out)['observations.csv'].splitlines()[1:], [b'2024-01,http,10,10,0'])

    def test_legacy_history_needs_an_explicit_valid_last_success_marker(self):
        def legacy(raw):
            value = json.loads(raw)
            del value['check_passed']
            return json.dumps(value)

        with closing(db.connect(self.path)) as conn:
            self.cohort(conn, transform=legacy)
            self.cohort(conn, passed=False, transform=legacy, fields={'history': {'last_ok': JAN-1}})
            for history in ({}, {'last_ok': True}, {'last_ok': JAN+1}):
                self.save(conn, 1, transform=legacy, fields={'history': history})
        self.cli()
        self.assertEqual(self.files(self.out)['observations.csv'].splitlines()[1:], [b'2024-01,http,20,10,10'])

    def test_existing_paths_and_symlinks_are_refused_without_overwriting(self):
        self.out.mkdir()
        original = self.out / 'report.html'
        original.write_text('keep')
        self.cli(expected=2)
        self.cli(out=original, expected=2)
        self.assertEqual(original.read_text(), 'keep')
        alias = self.root / 'alias'
        try:
            alias.symlink_to(self.out, target_is_directory=True)
        except OSError:
            self.skipTest('Creating local directory links is unavailable')
        self.cli(out=alias / 'unwritten', expected=2)
        self.assertFalse((self.out / 'unwritten').exists())
        link = self.root / 'input'
        link.symlink_to(self.path)
        self.cli(source=link, out=self.root / 'unused', expected=2)
        broken = self.root / 'broken'
        broken.symlink_to(self.root / 'absent')
        self.cli(out=broken, expected=2)
        self.assertTrue(broken.is_symlink())

    def test_closed_current_snapshot_is_required_and_errors_hide_paths(self):
        self.cli(source=self.root / 'missing', expected=2)
        self.cli(source='https://private.invalid/' + PRIVATE, expected=2)
        self.cli(before=PRIVATE, expected=2)
        self.cli(before='2024-02-02', expected=2)
        other = self.root / 'other'
        other.write_text('not a database ' + PRIVATE)
        self.cli(source=other, expected=2)
        journal = Path(str(self.path) + '-wal')
        journal.touch()
        self.cli(expected=2)
        self.assertFalse(self.out.exists())

    def test_an_input_change_during_the_scan_refuses_the_whole_export(self):
        with closing(db.connect(self.path)) as conn:
            self.cohort(conn)
        stamp = rr._stamp(self.path)
        with patch.object(rr, '_stamp', side_effect=[stamp, (*stamp[:-1], stamp[-1] + 1)]):
            self.cli(expected=2)
        self.assertFalse(self.out.exists())

    def test_sqlite_reader_closes_on_success_and_interrupted_scan(self):
        connect = sqlite3.connect
        readers = []

        def observe(filename, **kwargs):
            self.assertIn('mode=ro', filename)
            self.assertTrue(kwargs['uri'])
            conn = connect(filename, **kwargs)
            readers.append(conn)
            return conn

        with closing(db.connect(self.path)) as conn:
            self.save(conn, 1)
        with patch.object(rr.sqlite3, 'connect', observe):
            self.cli()
            with patch.object(rr, '_measure', side_effect=sqlite3.DatabaseError(PRIVATE)):
                self.cli(out=self.root / 'failed', expected=2)
        self.assertFalse((self.root / 'failed').exists())
        self.assertEqual(len(readers), 2)
        for conn in readers:
            with self.assertRaises(sqlite3.ProgrammingError):
                conn.execute('SELECT 1')
