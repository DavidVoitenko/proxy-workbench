"""Read a running job while each synthetic HTTP request is still in flight."""
import asyncio
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import socket
import tempfile
import threading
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
from tests.support.workbench_support import add_candidate, store_profile


PROXIES = ('http://192.0.2.10:8080', 'http://192.0.2.11:8080')
BODY = b'healthy-body-marker'
COST_FIELDS = {'checked', 'pending', 'passed', 'requests', 'bytes', 'active_requests', 'sampled_at',
               'budget_remaining'}
SEARCH_FIELDS = {'found', 'requested', 'count_what', 'goal_met'}


class LiveCheckCost(unittest.TestCase):
    def setUp(self):
        for obj, name in ((socket.socket, 'connect'), (socket.socket, 'connect_ex'), (socket, 'getaddrinfo')):
            guard = self.enterContext(patch.object(obj, name, side_effect=AssertionError('unexpected network')))
            self.addCleanup(guard.assert_not_called)
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        with p.Workbench(self.home) as wb:
            config = p.validate_targets([dict(url='https://service.invalid/private-route', contains='healthy')],
                                        SimpleNamespace(attempts=1, timeout=15, max_bytes=64))
            store_profile(wb.conn, 'fixture', config)
            for proxy in PROXIES:
                add_candidate(wb.conn, proxy)
            wb.conn.commit()
        other = apiv1.Principal('other', collections=('elsewhere',), permissions=ADMIN.permissions)
        self.api = apiv1.ApiV1(api.WorkbenchService(self.home), FakeKeys([ADMIN, other]))
        self.addCleanup(self.api.service._progress_version.close)
        self.enterContext(patch.object(p, 'proxy_client', self.client))
        self.enterContext(patch.object(p, 'export', return_value={}))
        self.started = [threading.Event() for _ in PROXIES]
        self.release = [threading.Event() for _ in PROXIES]
        self.calls = []

    def client(self, proxy, config):
        async def answer(request):
            index = len(self.calls)
            self.calls.append(proxy)
            self.started[index].set()
            if not await asyncio.to_thread(self.release[index].wait, 12):
                raise TimeoutError('fixture reply was never released')
            return httpx.Response(200, content=BODY)
        return httpx.AsyncClient(transport=httpx.MockTransport(answer), trust_env=False)

    def poll(self, path, requests, active=1):
        deadline = time.monotonic() + 8
        while True:
            response = get(self.api, path, key=ADMIN.key_id, query='progress=true')
            self.assertEqual(response.status_code, 200, response.json())
            detail = response.json()
            self.assertEqual(detail['state'], 'running')
            if detail.get('requests') == requests and detail.get('active_requests') == active:
                return detail
            if time.monotonic() >= deadline:
                self.fail(f'No snapshot for in-flight request {requests}: {detail}')
            time.sleep(.1)

    def exercise(self, operation, *, search=False):
        total = 1 if operation == 'quick-test' else 2
        body = dict(profile_id='fixture', collection_id=db.PUBLIC_COLLECTION_ID, workers=1, max_seconds=40)
        if search:
            body.update(want=2, count_what='ip')
        if operation == 'quick-test':
            body['endpoint'] = PROXIES[0]
        else:
            body['budget'] = dict(max_requests=5, max_bytes=100)
        reply = self.api.handle(apiv1.Request(
            'POST', '/v1/checks/' + operation, body=json.dumps(body).encode(),
            headers={'Host': '127.0.0.1', 'Content-Type': 'application/json',
                     'Idempotency-Key': operation, 'Authorization': 'Bearer ' + ADMIN.key_id}))
        self.assertEqual(reply.status_code, 202, reply.json())
        path = '/v1/jobs/' + reply.json()['job_id']
        earliest = time.time() - 1
        with ThreadPoolExecutor(max_workers=1) as pool:
            future = pool.submit(jobrunner.JobRunner(self.home).run_pending)
            try:
                for done in range(total):
                    self.assertTrue(self.started[done].wait(5))
                    detail = self.poll(path, done + 1)
                    self.assertEqual(len(self.calls), done + 1)
                    for field in ('checked', 'pending', 'passed', 'requests', 'bytes', 'active_requests'):
                        self.assertIs(type(detail[field]), int, field)
                    self.assertEqual((detail['checked'], detail['passed'], detail['pending']), (done, done, total - done))
                    self.assertEqual(detail['bytes'], done * len(BODY))
                    self.assertTrue(earliest <= detail['sampled_at'] <= time.time() + 1)
                    earliest = detail['sampled_at']
                    progress = detail['progress']
                    self.assertEqual((progress['finished'], progress['unfinished']), (done, total - done))
                    balance = detail['budget_remaining']
                    self.assertTrue(0 < balance['seconds'] <= 40)
                    if operation != 'quick-test':
                        self.assertEqual((balance['requests'], balance['bytes']), (4 - done, 100 - done * len(BODY)))
                    if search:
                        self.assertEqual((detail['found'], detail['requested'], detail['count_what'], detail['goal_met']),
                                         (done, 2, 'ip', False))
                    else:
                        self.assertTrue(SEARCH_FIELDS.isdisjoint(detail))
                    self.assertTrue({'execution', 'chain_state', 'chain_stop', 'concurrency', 'stop_reason',
                                     'last_checkpoint', 'samples', 'queue_seq', 'peak_fds'}.isdisjoint(detail))
                    for marker in ('192.0.2.', 'service.invalid', 'private-route', 'body-marker'):
                        self.assertNotIn(marker, json.dumps(detail))
                    plain = get(self.api, path, key=ADMIN.key_id)
                    self.assertEqual(plain.status_code, 200)
                    self.assertTrue((COST_FIELDS | SEARCH_FIELDS | {'progress'}).isdisjoint(plain.json()))
                    self.assertEqual(get(self.api, path, key='other', query='progress=true').status_code, 404)
                    self.release[done].set()
            finally:
                for gate in self.release:
                    gate.set()
            report, = future.result(timeout=5)
        self.assertEqual(report['state'], 'succeeded', report)
        self.assertEqual((report['result']['requests'], report['result']['bytes']), (total, total * len(BODY)))

    def test_check_publishes_admissions_and_then_completed_bytes(self):
        self.exercise('check')

    def test_recheck_shows_matches_while_waiting_for_the_second_reply(self):
        self.exercise('recheck', search=True)

    def test_quick_test_shows_cost_before_its_only_reply(self):
        self.exercise('quick-test')

    def test_inflight_count_can_fall_while_the_peak_stays_at_two(self):
        body = dict(profile_id='fixture', collection_id=db.PUBLIC_COLLECTION_ID, workers=2,
                    rate=100, max_seconds=40, budget={'max_requests': 3, 'max_bytes': 200})
        reply = self.api.handle(apiv1.Request(
            'POST', '/v1/checks/check', body=json.dumps(body).encode(),
            headers={'Host': '127.0.0.1', 'Content-Type': 'application/json',
                     'Idempotency-Key': 'overlap', 'Authorization': 'Bearer ' + ADMIN.key_id}))
        self.assertEqual(reply.status_code, 202, reply.json())
        path = '/v1/jobs/' + reply.json()['job_id']
        with ThreadPoolExecutor(max_workers=1) as pool:
            future = pool.submit(jobrunner.JobRunner(self.home).run_pending)
            try:
                self.assertTrue(self.started[1].wait(5))
                both = self.poll(path, 2, active=2)
                self.assertEqual((both['checked'], both['peak_requests'], both['bytes']), (0, 2, 0))
                self.release[1].set()
                one = self.poll(path, 2)
                self.assertEqual((one['checked'], one['peak_requests'], one['bytes']), (1, 2, len(BODY)))
                self.assertEqual(one['budget_remaining']['requests'], 1)
                self.assertGreaterEqual(one['sampled_at'], both['sampled_at'])
            finally:
                for gate in self.release:
                    gate.set()
            report, = future.result(timeout=5)
        self.assertEqual(report['state'], 'succeeded')
        self.assertEqual(report['result']['requests'], 2)
