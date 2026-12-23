"""When a target asks for a break, a scan must keep its last completed measurements."""
import asyncio
from contextlib import closing, redirect_stderr, redirect_stdout
from email.utils import formatdate
import io
import json
from pathlib import Path
import socket
import tempfile
import time
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench import __main__
from proxy_workbench.base.storage import db
from proxy_workbench.proxies.export import service as exportsvc
from proxy_workbench.proxies.jobs import store as jobs
from proxy_workbench.proxies.checks import engine as p
from tests.support.workbench_support import add_candidate


class CheckerBackoffTests(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.addrs = [f'http://192.0.2.{i}:8080' for i in range(1, 25)]
        self.enterContext(patch.object(socket.socket, 'connect', side_effect=AssertionError('unexpected network')))
        self.enterContext(patch.object(socket, 'getaddrinfo', side_effect=AssertionError('unexpected DNS')))
        self.enterContext(patch.object(p, 'proxy_client', self.client))
        self.now = 1800000000
        self.enterContext(patch.object(p.time, 'time', lambda: self.now))
        self.status = 429
        self.delay = '75'
        self.calls = []
        self.url = 'http://service.invalid/hidden-test-path'
        self.cfg = self.home / 'target.json'
        self.configure()

    def configure(self, statuses=(200,)):
        self.cfg.write_text(json.dumps({'targets': [dict(url=self.url, statuses=list(statuses))]}))

    async def reply(self, proxy, request):
        await asyncio.sleep(.005)
        return httpx.Response(self.status, content=b'private-response',
                              headers={} if self.delay is None else {'Retry-After':self.delay})

    def client(self, proxy, config):
        async def handler(request):
            self.calls.append(proxy)
            return await self.reply(proxy, request)
        return httpx.AsyncClient(transport=httpx.MockTransport(handler), trust_env=False)

    def cli(self, *args):
        output, error = io.StringIO(), io.StringIO()
        with redirect_stdout(output), redirect_stderr(error):
            code = __main__.main([*args, '--data', str(self.home), '--config', str(self.cfg),
                                  '--attempts', '1', '--prefilter', '0'])
        self.assertNotIn('private-response', output.getvalue() + error.getvalue())
        self.assertNotIn('hidden-test-path', output.getvalue() + error.getvalue())
        return code, output.getvalue(), error.getvalue()

    def direct(self, *options):
        code, output, _ = self.cli('test', *self.addrs, '--allow-private-endpoints', '--json', *options)
        return code, json.loads(output)

    def test_waiters_for_rate_and_byte_budget_cannot_send_after_backoff(self):
        for rate, budget in (('1', '0'), ('0', '8')):
            with self.subTest(rate=rate, budget=budget):
                self.calls.clear()
                code, report = self.direct('--workers', '8', '--rate', rate, '--run-max-bytes', budget,
                                           '--deadline', '2')
                self.assertEqual((code, len(self.calls), report['requests']), (1, 1, 1))
                self.assertEqual((report['state'], report['stop_reason']), ('partial', 'RATE_LIMITED'))
                self.assertEqual((report['failed'], report['pending'], report['bytes']), (0, 24, 0))
                self.assertEqual(report['next_attempt_at'], self.now + 75)
                self.assertTrue(all(i['state'] == 'pending' and i['ok'] is None for i in report['items']))

    def test_503_without_a_valid_delay_is_a_normal_failed_check(self):
        self.status = 503
        self.addrs = self.addrs[:2]
        for header in (None, '0', '-1', 'not a date', '9' * 4800, formatdate(self.now-60, usegmt=True)):
            with self.subTest(header_length=len(header or '')):
                self.delay = header
                code, report = self.direct('--workers', '1', '--rate', '0')
                self.assertEqual((code, report['failed'], report['checked'], report['requests']), (1, 2, 2, 2))
                self.assertNotIn('target_status', report)
                self.assertEqual(report['items'][0]['errors'], ['HTTP_503'])

    def test_expected_status_does_not_override_an_explicit_profile_rule(self):
        self.status = 503
        self.configure([503])
        self.addrs = self.addrs[:4]
        code, report = self.direct('--workers', '1', '--rate', '0')
        self.assertEqual((code, report['passed'], report['pending']), (0, 4, 0))

    def test_consistent_503_without_delay_defers_every_affected_check(self):
        self.status = 503
        self.delay = None
        self.addrs = self.addrs[:6]
        code, report = self.direct('--workers', '1', '--rate', '0')
        self.assertEqual((code, report['state'], report['stop_reason']), (1, 'partial', 'TARGET_UNAVAILABLE'))
        self.assertEqual((report['requests'], report['failed'], report['pending']), (3, 0, 6))
        self.assertEqual((report['target_index'], report['target_status'], report['next_attempt_at']), (0, 503, None))
        self.assertTrue(all(i['state'] == 'pending' and i['errors'] == ['TARGET_UNAVAILABLE']
                            for i in report['items']))

    def test_several_ports_or_schemes_on_one_host_are_one_signal(self):
        self.status, self.delay = 503, None
        self.addrs = [f'{scheme}://192.0.2.1:{port}' for scheme in ('http', 'socks5')
                      for port in (8080, 8081, 8082)]
        _, report = self.direct('--workers', '3', '--rate', '0')
        self.assertEqual((report['requests'], report['failed'], report['pending']), (6, 6, 0))
        self.assertNotIn('target_status', report)

    def test_intervening_success_resolves_earlier_failures(self):
        self.addrs = self.addrs[:5]

        async def reply(proxy, request):
            return httpx.Response(200 if proxy == self.addrs[2] else 503)

        self.reply = reply
        _, report = self.direct('--workers', '1', '--rate', '0')
        self.assertEqual((report['requests'], report['passed'], report['failed']), (5, 1, 4))
        self.assertNotIn('target_status', report)

    def test_stale_responses_cannot_accumulate_an_outage(self):
        self.status, self.delay = 503, None
        self.addrs = self.addrs[:4]
        # Each reply falls outside the real window. A zero-length window
        # and a coarse OS clock can put several replies on the same tick.
        with patch.object(p, 'time', wraps=time) as clock:
            clock.monotonic.side_effect = lambda: self.now + len(self.calls) * (p.TARGET_OUTAGE_WINDOW_S + 1)
            _, report = self.direct('--workers', '1', '--rate', '0')
        self.assertEqual((report['requests'], report['failed'], report['pending']), (4, 4, 0))

    def test_different_targets_do_not_share_503_evidence(self):
        self.addrs = self.addrs[:4]
        self.cfg.write_text(json.dumps({'targets': [{'url': self.url}, {'url': self.url + '/second'}]}))

        async def reply(proxy, request):
            first = str(request.url) == self.url
            return httpx.Response(503 if first == (proxy in self.addrs[:2]) else 200)

        self.reply = reply
        _, report = self.direct('--workers', '1', '--rate', '0')
        self.assertEqual((report['failed'], report['pending']), (4, 0))
        self.assertNotIn('target_status', report)

    def test_parallel_replies_keep_longest_delay_and_finish_already_started_successes(self):
        async def respond(proxy, request):
            if proxy == self.addrs[0]:
                await asyncio.sleep(.005)
                return httpx.Response(429, headers={'Retry-After': '5'})
            await asyncio.sleep(.02)
            if proxy == self.addrs[1]:
                return httpx.Response(503, headers={'Retry-After': '90'})
            return httpx.Response(200, content=b'ok')

        self.reply = respond
        code, report = self.direct('--workers', '4', '--rate', '0')
        self.assertEqual((code, report['requests'], len(self.calls)), (1, 4, 4))
        self.assertEqual((report['target_status'], report['next_attempt_at']), (503, self.now+90))
        self.assertEqual((report['passed'], report['failed'], report['pending']), (2, 0, 22))

    def test_cli_partial_result_preserves_active_publication_and_job_items(self):
        with closing(p.open_db(self.home / db.DB_FILENAME)) as conn:
            for proxy in self.addrs[:3]:
                add_candidate(conn, proxy)
            conn.commit()
        self.status = 200
        args = ('scan', '--workers', '1', '--rate', '0', '--recheck',
                '--progress-file', str(self.home / 'progress.json'))
        self.assertEqual(self.cli(*args)[0], 0)
        exports = self.home / 'exports'
        pointer = (exports / 'current.json').read_bytes()
        self.status = 429
        code, _, error = self.cli(*args)
        self.assertEqual(code, 1)
        self.assertIn('HTTP 429', error)
        self.assertIn('75', error)
        self.assertEqual((exports / 'current.json').read_bytes(), pointer)
        self.assertTrue((exports / exportsvc.DIAGNOSTIC_POINTER_NAME).exists())
        progress = json.loads((self.home / 'progress.json').read_text())
        self.assertEqual((progress['phase'], progress['stop_reason'], progress['pending']),
                         ('partial', 'RATE_LIMITED', 3))
        with closing(p.open_db(self.home / db.DB_FILENAME)) as conn:
            store = jobs.JobStore(conn)
            job, = store.jobs(state='partial')
            self.assertEqual(store.progress(job.id).unfinished, 3)
            self.assertEqual(store.checkpoint(job.id, 'execution')['state']['next_attempt_at'], self.now+75)
            self.assertEqual(conn.execute('SELECT COUNT(*) FROM observations').fetchone()[0], 3)

    def test_watch_does_not_retry_until_the_later_of_the_two_deadlines(self):
        with closing(p.open_db(self.home / db.DB_FILENAME)) as conn:
            add_candidate(conn, self.addrs[0])
            conn.commit()
        waits = []
        original_sleep = asyncio.sleep

        async def advance(seconds):
            if seconds < 60:  # request fixture and the progress reporter
                return await original_sleep(seconds)
            waits.append(seconds)
            if len(waits) == 1:
                self.now += seconds
                self.status = 200
                return
            raise asyncio.CancelledError

        with patch.object(asyncio, 'sleep', advance):
            code, _, _ = self.cli('scan', '--watch', '1', '--workers', '1', '--rate', '0')
        self.assertEqual((code, waits), (130, [75, 60]))
        self.assertEqual(self.calls, self.addrs[:1] * 2)
        self.assertEqual((self.home / 'exports' / 'proxies.txt').read_text().splitlines(), self.addrs[:1])
