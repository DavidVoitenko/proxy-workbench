"""Check API pacing on the durable worker at the point HTTP requests start."""
import asyncio
import json
from pathlib import Path
import socket
import tempfile
from types import SimpleNamespace
import time
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.web.api import server as api, v1 as apiv1
from proxy_workbench.base.storage import db
from proxy_workbench.proxies.jobs import runner as jobrunner
from proxy_workbench.proxies.checks import engine as p
from tests.web.api.test_apiv1_service import ADMIN, FakeKeys, get
from tests.support.workbench_support import add_candidate, store_profile


PROXIES = [f'http://192.0.2.{i}:8080' for i in range(1, 5)]
TARGETS = [f'https://service{i}.invalid/check' for i in range(4)]


class ApiCheckPacingTests(unittest.TestCase):
    def setUp(self):
        for owner, name in ((socket.socket, 'connect'), (socket.socket, 'connect_ex'), (socket, 'getaddrinfo')):
            guard = self.enterContext(patch.object(owner, name, side_effect=AssertionError('unexpected network')))
            self.addCleanup(guard.assert_not_called)
        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        with p.Workbench(home) as wb:
            for proxy in PROXIES:
                add_candidate(wb.conn, proxy)
            for name, targets in [('single', TARGETS[:1]), ('multiple', TARGETS)]:
                cfg = p.validate_targets([{'url': url} for url in targets],
                                         SimpleNamespace(attempts=1, timeout=2, max_bytes=1024))
                store_profile(wb.conn, name, cfg)
            wb.conn.commit()
        self.api = apiv1.ApiV1(api.WorkbenchService(home), FakeKeys([ADMIN]))
        self.worker = jobrunner.JobRunner(home)
        self.enterContext(patch.object(p, 'proxy_client', self.client))

    def client(self, proxy, config):
        async def handler(request):
            self.starts.append(time.perf_counter())
            self.calls.append((proxy, str(request.url)))
            self.active += 1
            self.peak = max(self.peak, self.active)
            try:
                # Require the allowed overlap, then leave time for an extra
                # request to enter if the worker has ignored its ceiling.
                if self.active == self.workers:
                    self.full.set()
                await self.full.wait()
                await asyncio.sleep(2 / self.rate)
                return httpx.Response(200, content=b'ok')
            finally:
                self.active -= 1

        return httpx.AsyncClient(transport=httpx.MockTransport(handler), trust_env=False)

    def run_check(self, operation, *, workers, rate, profile_id='single', **options):
        self.starts, self.calls = [], []
        self.active = self.peak = 0
        self.full = asyncio.Event()
        self.workers, self.rate = workers, rate
        limits = dict(workers=workers, rate=rate)
        body = dict(collection_id=db.PUBLIC_COLLECTION_ID, profile_id=profile_id, **limits, **options)
        response = self.api.handle(apiv1.Request(
            'POST', '/v1/checks/' + operation, body=json.dumps(body).encode(),
            headers={'Host': '127.0.0.1', 'Authorization': 'Bearer ' + ADMIN.key_id,
                     'Content-Type': 'application/json', 'Idempotency-Key': 'fixture-' + operation}))
        self.assertEqual(response.status_code, 202, response.json())
        submitted = response.json()
        job_id = submitted['job_id']
        saved = get(self.api, '/v1/jobs/' + job_id, key=ADMIN.key_id)
        self.assertEqual(saved.status_code, 200, saved.json())
        for budget in (submitted['budget'], saved.json()['scope']['budgets']):
            self.assertEqual({name: budget[name] for name in limits}, limits)

        report, = self.worker.run_pending()
        self.assertEqual((report['job_id'], report['state']), (job_id, 'succeeded'), report)
        self.assertEqual(report['result']['passed'], submitted['items'])
        self.assertEqual((self.peak, self.active), (workers, 0))
        final = get(self.api, '/v1/jobs/' + job_id, key=ADMIN.key_id).json()
        for result in (report['result'], final):
            self.assertEqual((result['workers'], result['rate']), (workers, rate))
            self.assertEqual((result['peak_requests'], result['requests']), (self.peak, len(self.calls)))
            self.assertLessEqual(result['peak_requests'], result['peak_inflight'])
        self.assertNotIn('goal_met', final)
        gaps = [b - a for a, b in zip(self.starts, self.starts[1:])]
        for gap in gaps:
            self.assertGreaterEqual(gap, .75 / rate, gaps)

    def test_check_and_recheck_use_their_own_worker_and_rate_limits(self):
        for operation, workers, rate in [('check', 2, 25), ('recheck', 3, 20)]:
            with self.subTest(operation=operation):
                self.run_check(operation, workers=workers, rate=rate)
                self.assertCountEqual(self.calls, [(proxy, TARGETS[0]) for proxy in PROXIES])

    def test_quick_test_shares_worker_budget_across_targets_even_with_a_higher_host_limit(self):
        self.run_check('quick-test', profile_id='multiple', endpoint=PROXIES[2],
                       max_per_host=4, workers=2, rate=25)
        self.assertCountEqual(self.calls, [(PROXIES[2], target) for target in TARGETS])
