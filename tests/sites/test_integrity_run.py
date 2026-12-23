"""Direct mass checks on synthetic, non-forwarding loopback listeners."""
from contextlib import redirect_stderr, redirect_stdout
from http.server import BaseHTTPRequestHandler
import io
import json
from pathlib import Path
import statistics
import tempfile
import threading
import time
import unittest
from unittest.mock import patch
import zipfile

from proxy_workbench import __main__ as entry
from proxy_workbench.base import http_outcomes, i18n
from proxy_workbench.sites import integrity
from proxy_workbench.base.local_network import LocalHTTPServer
from tests.support.offline_guard import offline_network


ORIGIN = 'http://owned.invalid'
CONTROL = '/.well-known/proxy-workbench/v1/check.js'
APPEND = b'// inserted by synthetic listener\n'


class _Control(BaseHTTPRequestHandler):
    def do_GET(self):
        self.server.calls.append(self.path)
        # Both routes return the exact same bytes. Only the canonical URL
        # enables the built-in reference in the client.
        if self.path not in (ORIGIN + CONTROL, ORIGIN + CONTROL + '?baseline'):
            return self.send_error(404)
        self.send_response(self.server.code)
        self.send_header('Content-Type', 'application/javascript')
        self.send_header('Content-Length', str(len(self.server.body)))
        if self.server.partial:
            self.send_header('Content-Range', 'bytes 0-48/50')
        self.end_headers()
        self.wfile.write(self.server.body)

    def log_message(self, *args):
        pass


class IntegrityRun(unittest.TestCase):
    def setUp(self):
        attempts = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, attempts, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        with zipfile.ZipFile(io.BytesIO(integrity.site_files(ORIGIN))) as kit:
            self.control = self.home / 'check.js'
            self.control.write_bytes(kit.read('public' + CONTROL))
        self.servers = []
        for _ in range(2):
            listener = self.enterContext(LocalHTTPServer(('127.0.0.1', 0), _Control))
            listener.calls, listener.body, listener.code = [], self.control.read_bytes(), 200
            listener.partial = False
            self.servers.append(listener)
            worker = threading.Thread(target=listener.serve_forever, args=(.02,), daemon=True)
            worker.start()
            self.addCleanup(worker.join, 2)
            self.addCleanup(listener.shutdown)

    def batch(self, *, baseline=False, text=False, expected=0, options=()):
        url = ORIGIN + CONTROL + ('?baseline' if baseline else '')
        addresses = [f'http://127.0.0.1:{s.server_port}' for s in self.servers]
        argv = ['test', *addresses, '--url', url, '--allow-private-endpoints',
                '--workers', '2', '--rate', '0', '--data', str(self.home / 'unused'), *options]
        if not text:
            argv.append('--json')
        for s in self.servers:
            s.calls.clear()
        with redirect_stdout(io.StringIO()) as out, redirect_stderr(io.StringIO()) as err:
            start = time.perf_counter_ns()
            code = entry.main(argv)
            elapsed_ms = (time.perf_counter_ns() - start) / 1e6
        self.assertEqual(code, expected, err.getvalue())
        self.assertFalse((self.home / 'unused').exists())
        self.assertNotIn(APPEND.decode().strip(), out.getvalue())
        self.assertNotIn(ORIGIN, out.getvalue())
        for s in self.servers:
            self.assertEqual(s.calls, [url] * len(s.calls))
        if text:
            return out.getvalue()
        report = json.loads(out.getvalue())
        self.assertEqual(report['requests'], sum(len(s.calls) for s in self.servers))
        self.assertEqual(report['checked'], len(self.servers))
        return report, elapsed_ms

    def test_selected_owner_file_matches_or_detects_an_inserted_line_by_default(self):
        self.servers[1].body += APPEND
        report, _ = self.batch(expected=1)
        good, changed = report['items']
        self.assertEqual((good['ok'], changed['ok']), (True, False))
        self.assertEqual((good['requests'], changed['requests']), (3, 2))
        for row, state in ((good, 'matched'), (changed, 'changed')):
            self.assertTrue(http_outcomes.matches(row, 'reference_' + state))
            self.assertEqual(row['reference_state'], state)
            self.assertEqual(row['targets'][0]['reference_state'], state)
        self.assertEqual(changed['reference_checks'], {'mismatch': 2})
        self.assertEqual(good['reference_checks'], {'matched': 3})
        with patch.object(i18n, 'LANG', 'en'):
            output = self.batch(text=True, expected=1)
            self.assertIn('matches reference', output)
            self.assertIn('differs from reference', output)

    def test_unavailable_file_is_inconclusive_and_ordinary_urls_stay_unchanged(self):
        self.servers[1].code = 404
        report, _ = self.batch(expected=1, options=('--attempts', '1'))
        failed = report['items'][1]
        self.assertEqual(failed['reference_state'], 'unverified')
        self.assertFalse(http_outcomes.matches(failed, 'reference_changed'))
        self.assertEqual(failed['errors'], ['HTTP_404'])
        self.servers[1].code = 200
        self.servers[1].partial = True
        with patch.object(i18n, 'LANG', 'en'):
            output = self.batch(text=True, options=('--attempts', '1'))
            self.assertIn('reference unverified', output)
        self.servers[1].partial = False
        baseline, _ = self.batch(baseline=True)
        for row in baseline['items']:
            self.assertNotIn('reference_state', row)
            self.assertNotIn('reference_checks', row)


def benchmark(repeats=20):
    """Report warm, alternating pairs, without imposing machine-specific test thresholds."""
    fixture = IntegrityRun()
    try:
        fixture.setUp()
        samples = {True: [], False: []}
        for index in range(repeats + 1):
            for baseline in (index % 2 == 0, index % 2 != 0):
                result, elapsed = fixture.batch(baseline=baseline)
                fixture.assertEqual(result['requests'], 6)
                fixture.assertEqual(result['bytes'], 6 * len(fixture.servers[0].body))
                for row in result['items']:
                    fixture.assertEqual(row.get('reference_state'), None if baseline else 'matched')
                if index:
                    samples[baseline].append(elapsed)
        plain, checked = (statistics.median(samples[k]) for k in (True, False))
        return dict(pairs=repeats, requests_per_batch=6, bytes_per_batch=result['bytes'],
                    plain_ms=round(plain, 3), checked_ms=round(checked, 3),
                    delta_ms=round(checked - plain, 3),
                    paired_delta_ms=round(statistics.median(b - a for a, b in zip(samples[True], samples[False])), 3))
    finally:
        if not fixture.doCleanups():
            raise AssertionError('Fixture cleanup or offline guard failed')


if __name__ == '__main__':
    print(json.dumps(benchmark()))
