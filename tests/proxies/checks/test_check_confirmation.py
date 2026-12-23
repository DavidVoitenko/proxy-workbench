"""Offline tests of the opt-in HTTP timing and confirmation rules."""
import asyncio
from contextlib import closing, redirect_stderr, redirect_stdout
import io
import json
import os
from pathlib import Path
import socket
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.base.storage import db
from proxy_workbench.proxies.checks import engine as p
from tests.support.workbench_support import add_candidate


PROXY = 'http://192.0.2.1:8080'
BODY = b'{"ok":true}'


def profile(count=1, attempts=1, **options):
    targets = [dict(url=f'https://fixture.invalid/{i}', statuses=[200],
                    json_assertions=[dict(path='ok', op='equals', value=True)]) for i in range(count)]
    args = SimpleNamespace(attempts=attempts, timeout=8, connect_timeout=3, max_bytes=1024)
    return dict(p.validate_targets(targets, args), **options)


class HttpChecks(unittest.TestCase):
    def setUp(self):
        for owner, name in ((socket.socket, 'connect'), (socket.socket, 'connect_ex'), (socket, 'getaddrinfo')):
            guard = self.enterContext(patch.object(owner, name, side_effect=AssertionError('unexpected network')))
            self.addCleanup(guard.assert_not_called)
        self.enterContext(patch.object(p, 'proxy_client', self.client))
        self.calls = []
        self.replies = {}
        self.elapsed = 0.0
        self.delay = .1

    def client(self, proxy, config):
        async def handler(request):
            self.calls.append((request.url.path, config['timeout'], config.get('connect_timeout')))
            self.elapsed += self.delay
            reply = self.replies.get(len(self.calls))
            if isinstance(reply, Exception):
                raise reply
            if reply == 'hang':
                await asyncio.Future()
            return reply or httpx.Response(200, content=BODY)
        return httpx.AsyncClient(transport=httpx.MockTransport(handler), trust_env=False)

    def scan(self, config, **options):
        if not hasattr(self, 'conn'):
            home = Path(self.enterContext(tempfile.TemporaryDirectory()))
            self.conn = self.enterContext(closing(p.open_db(home / db.DB_FILENAME)))
            add_candidate(self.conn, PROXY)
        self.calls.clear()
        state = {}
        asyncio.run(p.scan(self.conn, config, workers=2, max_per_host=2, rate=0,
                           progress=False, recheck=True, run_state=state, **options))
        self.assertEqual(len(self.calls), state['requests'])
        return state

    def row(self):
        raw, = self.conn.execute('SELECT payload FROM results WHERE proxy=? ORDER BY checked_at DESC LIMIT 1',
                                 (PROXY,)).fetchone()
        return json.loads(raw)

    def test_cli_flags_enable_extra_attempt_and_publish_confirmation_and_timing(self):
        self.addCleanup(os.umask, os.umask(0o077))
        with tempfile.TemporaryDirectory() as home:
            output = io.StringIO()
            options = ['test', PROXY, '--allow-private-endpoints', '--url', 'https://fixture.invalid/0',
                       '--attempts', '1', '--rate', '0', '--want', '1', '--data', home,
                       '--adaptive-timeout', '--confirm-passed', '--json']
            with redirect_stdout(output), redirect_stderr(io.StringIO()):
                code = p.main(options)
            report = json.loads(output.getvalue())
            self.assertEqual((code, report['requests'], report['passed']), (0, 2, 1))
            self.assertIs(report['items'][0]['confirmed'], True)
            self.assertLessEqual(report['time_to_first_pass_s'], report['time_to_n_s'])
            self.calls.clear()
            self.replies[2] = httpx.Response(502)
            output = io.StringIO()
            with redirect_stdout(output), redirect_stderr(io.StringIO()):
                code = p.main(options)
            report = json.loads(output.getvalue())
            self.assertEqual((code, report['requests'], report['passed']), (1, 2, 0))
            self.assertIs(report['items'][0]['confirmed'], False)
            self.assertIn('E_CONFIRMATION_FAILED', report['items'][0]['errors'])

    def test_confirm_each_url_after_all_initial_rounds_and_keep_the_original_failure(self):
        self.replies[1] = httpx.Response(502)
        state = self.scan(profile(2, 3, confirm_passed=True))
        row = self.row()
        self.assertEqual((state['passed'], state['requests'], state['bytes']), (1, 8, 7 * len(BODY)))
        self.assertTrue(row['confirmed'])
        self.assertEqual((row['requests'], row['successes']), (8, 7))
        self.assertEqual(row['min_target_reliability'], .75)
        self.assertEqual([s['attempt'] for s in row['samples']], [1, 1, 2, 2, 3, 3, 4, 4])
        self.assertEqual([s['target'] for s in row['samples'] if s.get('confirmation')], [0, 1])
        self.assertEqual(row['samples'][0]['error'], 'HTTP_502')

    def test_no_retry_to_rescue_a_rejected_url_or_a_slow_baseline(self):
        self.replies[1] = httpx.Response(503)
        state = self.scan(profile(1, 2, confirm_passed=True))
        self.assertEqual((state['passed'], state['requests']), (0, 2))
        row = self.row()
        self.assertEqual(row['code'], 'HTTP_503')
        self.assertFalse(row['confirmed'])
        self.assertFalse(p.result_allowed(row, 0))
        state = self.scan(profile(2, 3, confirm_passed=True, fail_fast={'min_success': 1.0}))
        self.assertEqual((state['passed'], state['requests']), (0, 1))
        row = self.row()
        self.assertTrue(row['aborted'])
        self.assertEqual(row['error'], 'HTTP_503')
        self.replies.clear()
        config = profile(confirm_passed=True)
        rate = p._CheckRun(0, config)
        rate.max_latency = 80
        with patch.object(p, 'time', wraps=p.time) as timer:
            timer.monotonic.side_effect = lambda: self.elapsed
            row = asyncio.run(p.check_proxy(PROXY, config, rate))
        self.assertEqual((row['error'], row['latency_ms'], row['requests']), ('E_STATE_LATENCY', 100, 1))
        self.assertFalse(row['is_working'])

    def test_failed_confirmation_is_decisive_even_above_the_success_threshold(self):
        self.replies[7] = httpx.Response(200, json={'ok': False})
        state = self.scan(profile(2, 3, confirm_passed=True))
        row = self.row()
        self.assertEqual((state['passed'], state['requests']), (0, 7))
        self.assertEqual(row['error'], 'E_CONFIRMATION_FAILED')
        self.assertEqual((row['code'], row['stage']), ('JSON_ASSERT', 'assertion'))
        self.assertEqual(row['min_target_reliability'], .75)
        self.assertEqual([t['attempts'] for t in row['probe_targets']], [4, 3])
        self.assertFalse(row['probe_targets'][0]['ok'])
        self.assertFalse(row['confirmed'])
        self.assertFalse(row['is_working'])
        self.assertFalse(p.result_allowed(row, 0))
        self.assertEqual(row['history']['passes'], 0)

    def test_incomplete_confirmation_never_replaces_the_last_complete_result(self):
        config = profile(confirm_passed=True, adaptive_timeout=True)
        self.assertEqual(self.scan(config)['passed'], 1)
        saved = self.row()
        size = len(BODY)
        for limits, reply, requests, spent in (
                (dict(max_requests=1), None, 1, size),
                (dict(max_bytes=size+2), None, 2, size+2),
                (dict(deadline_s=.25), 'hang', 2, size),
                ({}, httpx.Response(429, headers={'Retry-After': '60'}), 2, size)):
            with self.subTest(limits=limits):
                self.replies[2] = reply
                state = self.scan(config, **limits)
                self.assertEqual((state['requests'], state['bytes']), (requests, spent))
                self.assertEqual((state['checked'], state['pending'], state['passed']), (0, 1, 0))
                self.assertEqual(self.row(), saved)

    def test_adaptive_window_is_local_to_target_and_run_and_resets_after_error(self):
        config = profile(2, adaptive_timeout=True)
        original = json.dumps(config)
        rate = p._CheckRun(0, config)

        def measure(index=0, run=rate):
            return asyncio.run(p.request_once(PROXY, config['targets'][index], config, run))

        with patch.object(p, 'time', wraps=p.time) as timer:
            timer.monotonic.side_effect = lambda: self.elapsed
            self.assertEqual([measure()['timeout_s'] for _ in range(6)], [8]*5 + [4])
            self.assertEqual(self.calls[-1], ('/0', 4, 3))
            self.assertEqual(measure(1)['timeout_s'], 8)
            self.assertEqual(measure(run=p._CheckRun(0, config))['timeout_s'], 8)
            self.delay = 1.5
            self.assertEqual(measure()['ms'], 1500)
            self.assertEqual(measure()['timeout_s'], 6)
            self.delay = 2.5
            self.assertEqual(measure()['ms'], 2500)
            self.delay = .1
            self.assertEqual([measure()['timeout_s'] for _ in range(9)], [8]*8 + [4])
            for error in (httpx.ReadTimeout('fixture'), httpx.Response(200, json={'ok': False})):
                self.replies[len(self.calls)+1] = error
                failed = measure()
                self.assertFalse(failed['ok'])
                self.assertEqual(failed['timeout_s'], 4)
                self.assertEqual([measure()['timeout_s'] for _ in range(6)], [8]*5 + [4])
        self.assertEqual(json.dumps(config), original)

    def test_defaults_keep_previous_payload_and_invalid_options_fail_before_io(self):
        config = profile()
        self.assertEqual(self.scan(config)['requests'], 1)
        row = self.row()
        self.assertNotIn('confirmed', row)
        self.assertNotIn('timeout_s', row['samples'][0])
        for flags in (dict(confirm_passed='false'), dict(adaptive_timeout=1),
                      dict(confirm_passed=True, mode='tcp')):
            with self.subTest(flags=flags), self.assertRaises(p.WorkbenchError):
                p._CheckRun(0, dict(config, **flags))
        rule = SimpleNamespace(kind='required', min_success=.5, max_latency_ms=50)
        with self.assertRaises(p.WorkbenchError):
            p._CheckRun(0, dict(config, confirm_passed=True), service_limits=((rule,), 0))
