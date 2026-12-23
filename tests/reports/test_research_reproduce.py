"""Run the built-in reference set through the real HTTP checker, offline."""
from contextlib import closing, redirect_stderr, redirect_stdout
import csv
import io
import json
from pathlib import Path
import socket
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench.proxies.checks import engine as proxytool
from proxy_workbench.reports import research_report as report, research_reproduce as reference
from tests.support.offline_guard import offline_network


MARKER = 'PRIVATE-marker'
FILES = {'measurements.csv', 'dataset.sqlite', 'protocol.json', 'methodology.md'}


class OfflineReference(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.addCleanup(guard.collect_children)
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.out = self.root / MARKER

    def cli(self, *args, output=None, code=0, module=False):
        entry = ['proxy_workbench.reports.research_report'] if module else ['proxy_workbench', 'research-report']
        done = subprocess.run([sys.executable, '-B', '-m', *entry, '--reproduce', '--output',
                               str(output or self.out), *args], capture_output=True, timeout=30, text=True)
        for marker in (MARKER, str(self.root), 'Traceback', 'fixture.invalid'):
            self.assertNotIn(marker, done.stdout + done.stderr)
        self.assertEqual(done.returncode, code, done.stderr)
        if code:
            self.assertFalse(done.stdout)
            self.assertTrue(done.stderr)
        return done.stdout

    @staticmethod
    def files(path):
        return {p.name: p.read_bytes() for p in path.iterdir()}

    def test_both_cli_routes_and_verification_agree_on_exact_artifacts(self):
        self.cli()
        saved = self.files(self.out)
        self.assertEqual(set(saved), FILES)
        other = self.root / 'second'
        self.cli(module=True, output=other)
        self.assertEqual(self.files(other), saved)
        self.assertIn('Verified', self.cli('--verify'))
        self.assertEqual(self.files(self.out), saved)
        for marker in (MARKER, str(self.root), 'fixture.invalid', 'http://', 'https://', '127.0.0.1'):
            for data in saved.values():
                self.assertNotIn(marker.encode(), data)
        protocol = json.loads(saved['protocol.json'])
        self.assertEqual(protocol['schema'], 'research-fixtures/1')
        self.assertEqual((protocol['runs'], protocol['workers'], protocol['attempts']), (2, 1, 1))
        self.assertEqual(protocol['workbench'], report.PRODUCT_VERSION)
        self.assertEqual(protocol['sqlite'], sqlite3.sqlite_version)
        self.assertEqual([case['sequence'] for case in protocol['fixtures']], list(range(1, 9)))
        rows = list(csv.DictReader(io.StringIO(saved['measurements.csv'].decode())))
        self.assertEqual([r['passed'] for r in rows], list('10000001'))
        self.assertEqual([r['outcome'] for r in rows], [
            'passed', 'hash_mismatch', 'assertion', 'response_limit',
            'forbidden', 'http_5xx', 'transport_error', 'passed'])
        self.assertEqual([r['length_change'] for r in rows[2:4]], ['shorter', 'longer'])
        self.assertEqual([r['reference_state'] for r in rows[4:7]], ['unverified'] * 3)
        with closing(sqlite3.connect(':memory:')) as check:
            check.deserialize(saved['dataset.sqlite'])
            cursor = check.execute('SELECT * FROM measurements ORDER BY sequence')
            self.assertEqual([field[0] for field in cursor.description], list(rows[0]))
            self.assertEqual([['' if v is None else str(v) for v in row] for row in cursor],
                             [list(item.values()) for item in rows])

    def test_real_request_path_runs_twice_and_does_not_read_network_or_user_settings(self):
        with patch.object(socket.socket, 'connect', side_effect=AssertionError) as connect, \
                patch.object(socket, 'getaddrinfo', side_effect=AssertionError) as resolve, \
                patch.object(proxytool, 'proxy_client', side_effect=AssertionError) as network, \
                patch.object(proxytool, 'target_config', side_effect=AssertionError) as settings, \
                patch.object(proxytool, 'request_once', wraps=proxytool.request_once) as attempt:
            report.reproduce(self.out)
            self.assertEqual(attempt.await_count, 2 * len(reference.FIXTURES))
            for mock in (network, connect, resolve, settings):
                mock.assert_not_called()

    def test_disagreement_and_internal_failure_create_no_output_or_raw_errors(self):
        original = reference._run
        calls = 0

        async def changed(config):
            nonlocal calls
            calls += 1
            rows = await original(config)
            if calls == 2:
                rows[1], rows[2] = rows[2], rows[1]
            return rows

        for failure in (changed, RuntimeError(MARKER)):
            with patch.object(reference, '_run', side_effect=failure):
                stream = io.StringIO()
                with redirect_stderr(stream), redirect_stdout(stream):
                    code = report.main(['--reproduce', '--output', str(self.out)])
                self.assertEqual(code, 2)
                self.assertNotIn(MARKER, stream.getvalue())
                self.assertFalse(self.out.exists())

    def test_modified_reports_are_compared_as_bytes_and_never_executed(self):
        report.reproduce(self.out)
        for name in FILES:
            path = self.out / name
            original = path.read_bytes()
            path.write_bytes(MARKER.encode())
            before = self.files(self.out)
            with self.assertRaises(report.ReportMismatch):
                report.reproduce(self.out, verify=True)
            self.assertEqual(self.files(self.out), before)
            path.write_bytes(original)
        (self.out / 'protocol.json').write_text('{"url":"PRIVATE-marker"}')
        self.cli('--verify', code=1)
        self.cli(code=2)
        (self.out / 'dataset.sqlite').unlink()
        (self.out / 'dataset.sqlite').mkdir()
        self.cli('--verify', code=2)

    def test_incompatible_inputs_refused_without_touching_source(self):
        source = self.root / 'PRIVATE-marker.db'
        source.write_bytes(b'unchanged')
        for args in (('--db', str(source)), ('--before', '2020-01-01'), ('--sqlite',), ('--measurements',)):
            self.cli(*args, code=2)
            self.assertFalse(self.out.exists())
            self.assertEqual(source.read_bytes(), b'unchanged')
