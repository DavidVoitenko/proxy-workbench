"""Repeated unexpected 503s from one target must leave its checks pending."""
import asyncio
import json
from pathlib import Path
import socket
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.web.api import server as api, v1 as apiv1
from proxy_workbench.base.storage import db
from proxy_workbench.proxies.jobs import runner as jobrunner
from proxy_workbench.proxies.checks import engine as p
from tests.web.api.test_apiv1_service import ADMIN, FakeKeys, get
from tests.support.workbench_support import add_candidates, store_profile


PROXIES = [f'http://192.0.2.{i}:8080' for i in range(1, 7)]
BUDGET = 10


class ApiTargetOutage(unittest.TestCase):
    def setUp(self):
        for owner, name in ((socket.socket, 'connect'), (socket.socket, 'connect_ex'), (socket, 'getaddrinfo')):
            guard = self.enterContext(patch.object(owner, name, side_effect=AssertionError('unexpected network')))
            self.addCleanup(guard.assert_not_called)
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        wb = self.enterContext(p.Workbench(self.home))
        self.conn, self.store = wb.conn, wb.jobs()
        config = p.validate_targets([dict(url='https://service.invalid/private-route', statuses=[200])],
                                    SimpleNamespace(attempts=1, timeout=2, max_bytes=1024))
        store_profile(self.conn, 'fixture', config)
        add_candidates(self.conn, PROXIES)
        self.conn.commit()
        self.api = apiv1.ApiV1(api.WorkbenchService(self.home), FakeKeys([ADMIN]))
        self.addCleanup(self.api.service._progress_version.close)
        self.worker = jobrunner.JobRunner(self.home)
        self.enterContext(patch.object(p, 'proxy_client', self.client))

    def client(self, proxy, config):
        async def answer(request):
            self.calls.append(proxy)
            if self.healthy:
                return httpx.Response(200, content=b'healthy')
            # Release the first three parallel replies together, without
            # assuming how much more work the scheduler has already started.
            if self.barrier and len(self.calls) <= 3:
                await self.barrier.wait()
            return httpx.Response(503, content=b'private-body', headers={'X-Fixture': 'private-header'})
        return httpx.AsyncClient(transport=httpx.MockTransport(answer), trust_env=False)

    def run_job(self, operation, *, workers, healthy=False):
        self.calls, self.healthy = [], healthy
        self.barrier = asyncio.Barrier(3) if workers >= 3 else None
        body = dict(profile_id='fixture', collection_id=db.PUBLIC_COLLECTION_ID, workers=workers,
                    rate=100, max_seconds=5, budget={'max_requests': BUDGET})
        reply = self.api.handle(apiv1.Request(
            'POST', '/v1/checks/' + operation, body=json.dumps(body).encode(),
            headers={'Host': '127.0.0.1', 'Content-Type': 'application/json',
                     'Idempotency-Key': operation, 'Authorization': 'Bearer ' + ADMIN.key_id}))
        self.assertEqual(reply.status_code, 202, reply.json())
        report, = self.worker.run_pending()
        self.assertEqual(report['job_id'], reply.json()['job_id'])
        return report

    def measurements(self):
        results = list(self.conn.execute('SELECT proxy,job_id,observation_id,payload FROM results ORDER BY proxy'))
        history = list(self.conn.execute('SELECT id,job_id,verdict FROM observations ORDER BY id'))
        return results, history

    def assert_outage(self, report):
        job_id = report['job_id']
        reply = get(self.api, '/v1/jobs/' + job_id, key=ADMIN.key_id, query='progress=true')
        self.assertEqual(reply.status_code, 200, reply.json())
        detail = reply.json()
        self.assertEqual((report['state'], detail['state']), ('partial', 'partial'))
        self.assertGreaterEqual(len(set(self.calls)), 3)
        self.assertEqual(len(self.calls), len(set(self.calls)))
        checkpoint = self.store.checkpoint(job_id, 'execution')['state']
        for state in (report['result'], checkpoint, detail):
            self.assertEqual((state['stop_reason'], state['target_status']), ('TARGET_UNAVAILABLE', 503))
            self.assertIsNone(state.get('next_attempt_at'))
            self.assertEqual((state['checked'], state['passed'], state['pending']), (0, 0, len(PROXIES)))
            self.assertEqual(state['requests'], len(self.calls))
            self.assertEqual(state['budget_remaining']['requests'], BUDGET - len(self.calls))
        progress = detail['progress']
        self.assertEqual((progress['total'], progress['finished'], progress['by_state']['pending']), (6, 0, 6))
        for proxy in PROXIES:
            item = self.store.item(job_id, db.endpoint_id(proxy))
            self.assertEqual((item.state, item.observation_id, item.error_code), ('pending', None, None))
        events = [event.to_json() for event in self.store.events(job_id)]
        metadata = json.dumps([report, detail, checkpoint, events])
        for marker in ('service.invalid', 'private-route', 'private-body', 'private-header', '192.0.2.'):
            self.assertNotIn(marker, metadata)

    def test_serial_check_stops_at_three_distinct_hosts_without_recording_failures(self):
        self.assert_outage(self.run_job('check', workers=1))
        self.assertEqual(len(self.calls), 3)
        self.assertEqual(self.measurements(), ([], []))

    def test_parallel_recheck_preserves_results_history_and_publication(self):
        healthy = self.run_job('check', workers=1, healthy=True)
        self.assertEqual(healthy['state'], 'succeeded', healthy)
        before = self.measurements()
        self.assertEqual(tuple(map(len, before)), (6, 6))
        pointer = self.home / 'exports' / 'current.json'
        publication = pointer.read_bytes()
        self.assert_outage(self.run_job('recheck', workers=4))
        self.assertEqual(self.measurements(), before)
        self.assertEqual(pointer.read_bytes(), publication)
        rows, _ = api.Exports(pointer.parent).load()
        self.assertCountEqual([row['proxy'] for row in rows], PROXIES)

    def test_retry_after_recovery_processes_each_pending_item_once(self):
        outage = self.run_job('check', workers=1)
        self.assert_outage(outage)
        request = apiv1.Request(
            'POST', '/v1/jobs/' + outage['job_id'] + '/retry', body=b'{}',
            headers={'Host': '127.0.0.1', 'Content-Type': 'application/json',
                     'Idempotency-Key': 'after-recovery', 'Authorization': 'Bearer ' + ADMIN.key_id})
        response = self.api.handle(request)
        self.assertEqual(response.status_code, 202, response.json())
        retry = response.json()['job_id']
        self.assertNotEqual(retry, outage['job_id'])
        self.assertEqual(self.api.handle(request).json()['job_id'], retry)
        self.calls.clear()
        self.healthy = True
        completed, = self.worker.run_pending()
        self.assertEqual((completed['job_id'], completed['state']), (retry, 'succeeded'))
        self.assertCountEqual(self.calls, PROXIES)
        self.assertEqual(tuple(map(len, self.measurements())), (6, 6))
        self.assertEqual(self.store.progress(retry).unfinished, 0)
        self.assertEqual(self.store.progress(outage['job_id']).unfinished, 6)
