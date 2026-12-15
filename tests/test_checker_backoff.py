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

from proxy_workbench import __main__, db, exportsvc, jobs, proxytool as p
from tests.workbench_support import add_candidate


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
        self.addrs = self.addrs[:1]
        code, report = self.direct()
        self.assertEqual((code, report['passed'], report['pending']), (0, 1, 0))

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
