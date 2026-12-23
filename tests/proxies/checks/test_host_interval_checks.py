"""The CLI spaces checks of one host without holding up other addresses."""
import asyncio
from contextlib import redirect_stderr, redirect_stdout
import io
import json
import os
from pathlib import Path
import socket
import tempfile
import time
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.proxies.checks import engine as p


PORTS = [f'http://192.0.2.1:{port}' for port in range(8080, 8083)]
OTHER = 'http://192.0.2.2:8080'
INTERVAL = .02


class HostIntervalChecks(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.addCleanup(os.umask, os.umask(0o077))
        for obj, name in ((socket.socket, 'connect'), (socket.socket, 'connect_ex'), (socket, 'getaddrinfo')):
            guard = self.enterContext(patch.object(obj, name, side_effect=AssertionError('unexpected network')))
            self.addCleanup(guard.assert_not_called)
        self.enterContext(patch.object(p, 'proxy_client', self.client))
        self.starts = {}
        self.ends = {}

    def client(self, proxy, config):
        async def handler(request):
            self.starts[proxy] = time.perf_counter()
            status = await self.reply(proxy)
            self.ends[proxy] = time.perf_counter()
            return httpx.Response(status, content=b'ok')
        return httpx.AsyncClient(transport=httpx.MockTransport(handler), trust_env=False)

    async def reply(self, proxy):
        # A pause measured from request start would be over before this reply.
        await asyncio.sleep(.03)
        return 200

    def check_cli(self, addresses, *, workers, per_host=1, interval=INTERVAL, want=0):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = p.main(['test', *addresses, '--data', str(self.home), '--allow-private-endpoints',
                           '--url', 'https://service.invalid/health', '--json', '--rate', '0',
                           '--attempts', '1', '--deadline', '1.5', '--workers', str(workers),
                           '--max-per-host', str(per_host), '--min-host-interval', str(interval),
                           '--want', str(want)])
        self.assertEqual(code, 0, out.getvalue() + err.getvalue())
        report = json.loads(out.getvalue())
        self.assertEqual(report['requests'], len(self.starts))
        return report

    def check_spacing(self, workers, per_host):
        report = self.check_cli(PORTS, workers=workers, per_host=per_host)
        self.assertEqual((report['passed'], report['pending']), (len(PORTS), 0))
        self.assertCountEqual(self.ends, PORTS)
        ordered = list(self.starts)
        for previous, following in zip(ordered, ordered[1:]):
            gap = self.starts[following] - self.ends[previous]
            self.assertGreaterEqual(gap, INTERVAL - .001, (previous, following, gap))

    def test_one_worker_resumes_after_interval_without_another_host_waking_it(self):
        self.check_spacing(workers=1, per_host=1)

    def test_positive_interval_spaces_completed_checks_even_with_four_host_slots(self):
        self.check_spacing(workers=4, per_host=4)

    def test_other_host_can_start_while_first_host_is_in_flight(self):
        together = asyncio.Event()

        async def overlap(proxy):
            if OTHER in self.starts and len(self.starts) > 1:
                together.set()
            await together.wait()
            return 200

        self.reply = overlap
        report = self.check_cli([*PORTS[:2], OTHER], workers=2)
        self.assertTrue(together.is_set())
        self.assertEqual(report['passed'], 3)
        first = next(proxy for proxy in self.starts if proxy != OTHER)
        self.assertLess(self.starts[OTHER], self.ends[first])
        self.assertLess(self.starts[first], self.ends[OTHER])

    def test_goal_reached_elsewhere_releases_host_waiter_before_deadline(self):
        first_finished = asyncio.Event()

        async def find(proxy):
            if proxy == OTHER:
                await first_finished.wait()
                await asyncio.sleep(.03)  # let the first worker enter its long interval
                return 200
            first_finished.set()
            return 403

        self.reply = find
        report = self.check_cli([PORTS[0], OTHER, PORTS[1]], workers=2, interval=10, want=1)
        self.assertCountEqual(self.starts, [PORTS[0], OTHER])
        self.assertEqual((report['stop_reason'], report['found'], report['pending']), ('want_reached', 1, 1))
        # The stop reason alone cannot distinguish immediate wakeup from a
        # waiter that only exits when the 1.5 s job deadline expires.
        self.assertLess(time.perf_counter() - self.ends[OTHER], .75)
