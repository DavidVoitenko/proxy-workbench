"""Opt-in goal cancellation keeps the cost of unfinished checks, without a verdict."""
import asyncio
from collections import Counter
import json
from pathlib import Path
import socket
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.web.api import server as api, v1 as apiv1
from proxy_workbench.base.storage import db
from proxy_workbench.proxies.jobs import runner as jobrunner
from proxy_workbench.proxies.checks import engine as p
from tests.web.api.test_apiv1_service import ADMIN, FakeKeys, get
from tests.proxies.checks.test_scan_reuse_performance import saved
from tests.support.workbench_support import add_candidate, store_profile, store_result


PROXIES = [f'http://192.0.2.{i}:8080' for i in range(1, 4)]
BODY = b'healthy'


class ApiCancelOnGoalTests(unittest.TestCase):
    def setUp(self):
        for owner, name in ((socket.socket, 'connect'), (socket.socket, 'connect_ex'), (socket, 'getaddrinfo')):
            guard = self.enterContext(patch.object(owner, name, side_effect=AssertionError('unexpected network')))
            self.addCleanup(guard.assert_not_called)
        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        wb = self.enterContext(p.Workbench(home))
        self.conn, self.store = wb.conn, wb.jobs()
        config = p.validate_targets([dict(url='https://service.invalid/check', contains='healthy')],
                                    SimpleNamespace(attempts=2, timeout=3, max_bytes=1024))
        store_profile(self.conn, 'fixture', config)
        for proxy in PROXIES:
            add_candidate(self.conn, proxy)
        self.conn.commit()
        self.api = apiv1.ApiV1(api.WorkbenchService(home), FakeKeys([ADMIN]))
        self.addCleanup(self.api.service._progress_version.close)
        self.worker = jobrunner.JobRunner(home)
        self.enterContext(patch.object(p, 'proxy_client', self.client))
        self.enterContext(patch.object(p, 'export', return_value={}))
        self.calls = Counter()
        self.second_round = []
        self.cancelled = []
        self.ready = asyncio.Event()

    def client(self, proxy, config):
        async def answer(request):
            self.calls[proxy] += 1
            # Every address delivers a body before the second round. Even
            # cancelled checks have already consumed one full response.
            if self.calls[proxy] == 2:
                self.second_round.append(proxy)
                if len(self.second_round) == len(PROXIES):
                    self.ready.set()
                if proxy in self.second_round[:self.want]:
                    await self.ready.wait()
                else:
                    try:
                        await asyncio.Future()
                    except asyncio.CancelledError:
                        self.cancelled.append(proxy)
                        raise
            return httpx.Response(200, content=BODY)

        return httpx.AsyncClient(transport=httpx.MockTransport(answer), trust_env=False)

    def post(self, operation, key, **options):
        payload = dict(profile_id='fixture', collection_id=db.PUBLIC_COLLECTION_ID,
                       workers=len(PROXIES), rate=100, **options)
        return self.api.handle(apiv1.Request(
            'POST', '/v1/checks/' + operation, body=json.dumps(payload).encode(),
            headers={'Host': '127.0.0.1', 'Content-Type': 'application/json',
                     'Idempotency-Key': key, 'Authorization': 'Bearer ' + ADMIN.key_id}))

    def exercise(self, operation, want):
        self.want = want
        before = dict(self.conn.execute('SELECT proxy,payload FROM results'))
        response = self.post(operation, operation, want=want, cancel_on_goal=True)
        self.assertEqual(response.status_code, 202, response.json())
        job_id = response.json()['job_id']
        report, = self.worker.run_pending()
        self.assertEqual((report['job_id'], report['state']), (job_id, 'partial'), report)
        self.assertEqual(self.calls, Counter({proxy: 2 for proxy in PROXIES}))
        done = self.second_round[:want]
        pending = self.second_round[want:]
        self.assertCountEqual(self.cancelled, pending)
        response = get(self.api, '/v1/jobs/' + job_id, key=ADMIN.key_id, query='progress=true')
        self.assertEqual(response.status_code, 200, response.json())
        detail = response.json()
        self.assertEqual((detail['requested'], detail['found'], detail['goal_met']), (want, want, True))
        progress = detail['progress']
        self.assertEqual((progress['total'], progress['finished'], progress['unfinished']),
                         (len(PROXIES), want, len(pending)))
        for state in (report['result'], self.store.checkpoint(job_id, 'execution')['state'], detail):
            self.assertEqual(state['stop_reason'], 'want_reached')
            self.assertEqual((state['checked'], state['passed'], state['pending']), (want, want, len(pending)))
            self.assertEqual((state['requests'], state['bytes']),
                             (sum(self.calls.values()), (len(PROXIES) + want) * len(BODY)))
        current = dict(self.conn.execute('SELECT proxy,payload FROM results'))
        self.assertEqual(set(current), set(before) | set(done))
        for proxy in done:
            self.assertEqual(self.store.item(job_id, db.endpoint_id(proxy)).state, 'done')
            self.assertEqual(json.loads(current[proxy])['job_id'], job_id)
        for proxy in pending:
            item = self.store.item(job_id, db.endpoint_id(proxy))
            self.assertEqual((item.state, item.observation_id, item.error_code), ('pending', None, None))
            self.assertEqual(current.get(proxy), before.get(proxy))
        observed = self.conn.execute('SELECT endpoint_id FROM observations WHERE job_id=?', (job_id,))
        self.assertCountEqual([row[0] for row in observed], [db.endpoint_id(proxy) for proxy in done])

    def test_check_cancels_stalled_requests_after_first_match(self):
        self.exercise('check', 1)

    def test_recheck_waits_for_two_matches_and_keeps_interrupted_measurement(self):
        for proxy in PROXIES:
            store_result(self.conn, ('fixture', proxy, saved(proxy, time.time())))
        self.conn.commit()
        self.exercise('recheck', 2)

    def test_cancellation_requires_a_goal_and_a_valid_boolean(self):
        invalid = [dict(cancel_on_goal=True), dict(want=1, cancel_on_goal='sometimes'),
                   dict(want=1, cancel_on_goal=1)]
        for operation in ('check', 'recheck'):
            for index, options in enumerate(invalid):
                with self.subTest(operation=operation, options=options):
                    response = self.post(operation, f'{operation}-{index}', **options)
                    self.assertEqual(response.status_code, 400, response.json())
        self.assertFalse(self.store.jobs())
