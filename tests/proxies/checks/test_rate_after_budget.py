"""Rate limits apply to transport starts even when a shared body reservation delays requests."""
import asyncio
from contextlib import redirect_stderr, redirect_stdout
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
from proxy_workbench.proxies.checks import engine as p


PROXIES = [f'http://192.0.2.{i}:8080' for i in range(1, 5)]


class RateAfterBudgetTests(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        for owner, name in ((socket.socket, 'connect'), (socket.socket, 'connect_ex'), (socket, 'getaddrinfo')):
            guard = self.enterContext(patch.object(owner, name, side_effect=AssertionError('unexpected network')))
            self.addCleanup(guard.assert_not_called)
        self.enterContext(patch.object(p, 'proxy_client', self.client))
        self.starts = []

    def client(self, proxy, config):
        async def handler(request):
            self.starts.append(time.perf_counter())
            number = len(self.starts)
            if number == 1:
                # The first response holds the entire 32-byte allowance for
                # longer than three rate intervals, then consumes only 2 bytes.
                await asyncio.sleep(self.delay)
            if number == self.limited_at:
                return httpx.Response(429, headers={'Retry-After': '60'})
            return httpx.Response(200, content=b'ok')
        return httpx.AsyncClient(transport=httpx.MockTransport(handler), trust_env=False)

    def check_cli(self, *options, rate=25, delay=.18, limited_at=None, expected=0):
        self.delay = delay
        self.limited_at = limited_at
        args = ['test', *PROXIES, '--allow-private-endpoints', '--json', '--data', str(self.home),
                '--url', 'https://service.invalid/check', '--workers', '4', '--attempts', '1',
                '--rate', str(rate), '--run-max-bytes', '32', '--max-bytes', '1024', *options]
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = __main__.main(args)
        self.assertEqual(code, expected, err.getvalue())
        report = json.loads(out.getvalue())
        self.assertEqual(report['requests'], len(self.starts))
        self.assertEqual(report['failed'], 0)
        self.assertEqual(report['passed'], report['checked'])
        self.assertEqual(report['pending'], len(PROXIES) - report['checked'])
        self.assertEqual(report['bytes'], 2 * report['checked'])
        gaps = [b - a for a, b in zip(self.starts, self.starts[1:])]
        for gap in gaps:
            # Allow for timer granularity and client construction. There is
            # no upper bound on the time a busy test machine may take.
            self.assertGreaterEqual(gap, .75 / rate, gaps)
        return report

    def test_waiters_do_not_burst_when_the_first_body_releases_its_reservation(self):
        result = self.check_cli()
        self.assertEqual((result['requests'], result['checked'], result['bytes']), (4, 4, 8))
        self.assertEqual(result['peak_requests'], 1)
        self.assertGreater(result['peak_inflight'], result['peak_requests'])

    def test_goal_stops_the_remaining_waiter_after_the_queue_starts_moving(self):
        result = self.check_cli('--want', '3')
        self.assertEqual((result['stop_reason'], result['requests'], result['checked']), ('want_reached', 3, 3))

    def test_rate_limited_reply_counts_as_a_request_without_a_verdict(self):
        result = self.check_cli(limited_at=3, expected=1)
        self.assertEqual((result['stop_reason'], result['requests'], result['checked']), ('RATE_LIMITED', 3, 2))
        self.assertEqual(result['target_status'], 429)

    def test_deadline_during_pacing_charges_only_the_completed_first_request(self):
        result = self.check_cli('--deadline', '.25', rate=1, delay=0, expected=1)
        self.assertEqual((result['stop_reason'], result['requests'], result['checked']), ('deadline_exceeded', 1, 1))


class EarlyWakeupTests(unittest.IsolatedAsyncioTestCase):
    async def test_short_timer_does_not_authorize_an_early_request(self):
        clock = [0.0]
        waits = []

        async def wake_early(delay):
            waits.append(delay)
            clock[0] += .016 if len(waits) == 1 else delay

        limiter = p.Rate(50)
        with patch.object(p.time, 'perf_counter', side_effect=lambda: clock[0]), \
                patch.object(p.asyncio, 'sleep', side_effect=wake_early):
            await limiter.wait()
            await limiter.wait()
        self.assertEqual(len(waits), 2)
        self.assertAlmostEqual(waits[0], .020)
        self.assertAlmostEqual(waits[1], .004)
        self.assertAlmostEqual(clock[0], .020)
        self.assertAlmostEqual(limiter.next, .040)
