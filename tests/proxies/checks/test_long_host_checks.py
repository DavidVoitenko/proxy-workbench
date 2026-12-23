"""The scan's internal collection stream must fit every valid imported hostname."""
from contextlib import redirect_stderr, redirect_stdout
import io
import json
import os
from pathlib import Path
import socket
import tempfile
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench import __main__
from proxy_workbench.base.storage import db
from proxy_workbench.proxies.checks import engine as p


# Four 60-character labels and the reserved suffix make each host 251 characters.
SUFFIX = '.'.join([letter * 60 for letter in 'xyz'] + ['invalid'])
PROXIES = [f'http://{letter * 60}.{SUFFIX}:8080' for letter in 'abcdefghijklmnop']


class LongHostChecks(unittest.TestCase):
    def setUp(self):
        self.addCleanup(os.umask, os.umask(0o077))
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.calls = []
        self.enterContext(patch.object(p, 'proxy_client', self.client))
        for owner, name in ((socket.socket, 'connect'), (socket.socket, 'connect_ex'), (socket, 'getaddrinfo')):
            guard = self.enterContext(patch.object(owner, name, side_effect=AssertionError('unexpected network')))
            self.addCleanup(guard.assert_not_called)

    def client(self, proxy, config):
        def respond(request):
            self.calls.append(proxy)
            return httpx.Response(200, content=b'ok')

        return httpx.AsyncClient(transport=httpx.MockTransport(respond), trust_env=False)

    def check_run(self, expected, reason, *options):
        listing = self.home / 'hosts.txt'
        listing.write_text('\n'.join(PROXIES) + '\n', encoding='ascii')
        progress = self.home / 'progress.json'
        output = io.StringIO()
        with redirect_stdout(output), redirect_stderr(output):
            code = __main__.main([
                'run', '--data', str(self.home), '--input', str(listing), '--no-sources',
                '--allow-private-endpoints', '--url', 'https://service.invalid/health',
                '--attempts', '1', '--workers', '1', '--rate', '0', '--prefilter', '0',
                '--progress-file', str(progress), *options])
        self.assertEqual(code, 0, output.getvalue())
        report = json.loads(progress.read_bytes())
        total = len(PROXIES)
        self.assertEqual(report['scope_candidates'], total)
        self.assertEqual(report['stop_reason'], reason)
        self.assertEqual((report['checked'], report['passed'], report['pending']),
                         (expected, expected, total - expected))
        self.assertEqual((report['requests'], report['bytes']), (expected, expected * 2))
        self.assertEqual(len(self.calls), expected)
        self.assertEqual(len(set(self.calls)), expected)
        self.assertTrue(set(self.calls) <= set(PROXIES))
        with p.Workbench(self.home) as wb:
            members = p.collection_candidates(wb.conn, db.PUBLIC_COLLECTION_ID)
            self.assertCountEqual([row[0] for row in members], PROXIES)
            store = wb.jobs()
            job, = store.jobs()
            self.assertEqual(job.state, 'succeeded' if expected == total else 'partial')
            self.assertCountEqual([(item.endpoint_id, item.state) for item in store.items(job.id)],
                                  [(db.endpoint_id(proxy), 'done' if proxy in self.calls else 'pending')
                                   for proxy in PROXIES])
            stored = wb.conn.execute('SELECT proxy FROM results WHERE job_id=?', (job.id,))
            self.assertCountEqual([row[0] for row in stored], self.calls)
        return report

    def test_full_pass_checks_each_long_address_once(self):
        self.check_run(len(PROXIES), 'complete')
        self.assertCountEqual(self.calls, PROXIES)

    def test_find_stops_exactly_on_the_requested_number_of_successes(self):
        report = self.check_run(11, 'want_reached', '--want', '11')
        self.assertEqual(report['found'], 11)

    def test_goal_equal_to_the_collection_finishes_the_whole_job(self):
        report = self.check_run(len(PROXIES), 'want_reached', '--want', str(len(PROXIES)))
        self.assertEqual(report['found'], len(PROXIES))

    def test_real_request_budget_still_limits_the_scan(self):
        self.check_run(7, 'E_LIMIT_BUDGET', '--max-requests', '7')
