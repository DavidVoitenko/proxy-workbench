"""A target asking for a pause must not turn a recheck into a failed proxy verdict."""
from email.utils import formatdate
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
from proxy_workbench.proxies.jobs import runner as jobrunner, store as jobs
from proxy_workbench.proxies.checks import engine as p
from tests.web.api.test_apiv1_service import ADMIN, FakeKeys, get
from tests.support.workbench_support import add_candidate, store_profile


PROXIES = [f'http://192.0.2.{i}:8080' for i in range(1, 4)]
TARGETS = ['https://first.invalid/private-route', 'https://second.invalid/private-route']
PROFILE = 'target-pause'


class TargetBackoffWorker(unittest.TestCase):
    def setUp(self):
        for obj, name in ((socket.socket, 'connect'), (socket.socket, 'connect_ex'), (socket, 'getaddrinfo')):
            guard = self.enterContext(patch.object(obj, name, side_effect=AssertionError('unexpected network')))
            self.addCleanup(guard.assert_not_called)
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.workbench = self.enterContext(p.Workbench(self.home))
        self.conn = self.workbench.conn
        self.store = self.workbench.jobs()
        self.scope = jobs.Scope(db.PUBLIC_COLLECTION_ID, PROFILE, 1, budgets={'workers': 1})
        config = p.validate_targets([dict(url=url, statuses=[200], contains='healthy') for url in TARGETS],
                                    SimpleNamespace(attempts=1, timeout=2, max_bytes=1024))
        store_profile(self.conn, PROFILE, config)
        for proxy in PROXIES:
            add_candidate(self.conn, proxy)
        self.conn.commit()
        self.worker = jobrunner.JobRunner(self.home, scan=self.scan)
        self.api = apiv1.ApiV1(api.WorkbenchService(self.home), FakeKeys([ADMIN]))
        self.calls = []
        self.backoff = None
        self.enterContext(patch.object(p, 'proxy_client', self.client))

    @staticmethod
    async def scan(conn, config, **kwargs):
        return await p.scan(conn, config, rate=0, **kwargs)

    def client(self, proxy, config):
        def answer(request):
            index = TARGETS.index(str(request.url))
            self.calls.append((proxy, index))
            # The first address finishes. The second encounters the target limit.
            # Discover these addresses at runtime rather than assuming a queue order.
            if self.backoff and proxy != self.calls[0][0] and index == self.backoff[0]:
                _, status, retry_after = self.backoff
                headers = {'X-Fixture-Response': 'header-marker'}
                if retry_after is not None:
                    headers['Retry-After'] = retry_after
                return httpx.Response(status, content=b'body-marker', headers=headers)
            return httpx.Response(200, content=b'healthy')
        return httpx.AsyncClient(transport=httpx.MockTransport(answer), trust_env=False)

    def run_job(self, kind):
        items = jobrunner.queue_items(self.workbench, db.PUBLIC_COLLECTION_ID)
        job = self.store.submit(kind, self.scope, items)
        report, = self.worker.run_pending()
        self.assertEqual(report['job_id'], job.id)
        return report

    def results(self):
        return {proxy: (job, observation, raw) for proxy, job, observation, raw in self.conn.execute(
            'SELECT proxy, job_id, observation_id, payload FROM results')}

    def observations(self):
        return dict(self.conn.execute('SELECT id, verdict FROM observations'))

    def check_pause(self, status, target_index, retry_after, reason):
        original = self.run_job('check')
        self.assertEqual(original['state'], 'succeeded', original)
        previous, history = self.results(), self.observations()
        self.assertEqual((len(previous), len(history)), (3, 3))
        pointer = self.home / 'exports' / 'current.json'
        publication = pointer.read_bytes()
        self.calls.clear()
        self.backoff = target_index, status, retry_after
        start = time.time()
        report = self.run_job('recheck')
        end = time.time()
        self.assertEqual(report['state'], 'partial', report)
        job_id = report['job_id']
        result = report['result']
        checkpoint = self.store.checkpoint(job_id, 'execution')['state']
        for state in (result, checkpoint):
            self.assertEqual((state['state'], state['stop_reason']), ('partial', reason))
            self.assertEqual((state['target_status'], state['target_index']), (status, target_index))
            self.assertEqual((state['checked'], state['passed'], state['pending']), (1, 1, 2))
            self.assertEqual(state['requests'], 3 + target_index)
        self.assertEqual(result.get('next_attempt_at'), checkpoint.get('next_attempt_at'))
        done, interrupted = self.calls[0][0], self.calls[2][0]
        self.assertNotEqual(done, interrupted)
        self.assertEqual(self.calls, [(done, 0), (done, 1)] +
                         [(interrupted, i) for i in range(target_index + 1)])

        current, observations = self.results(), self.observations()
        self.assertEqual(len(observations), len(history) + 1)
        self.assertEqual({key: observations[key] for key in history}, history)
        for proxy in PROXIES:
            item = self.store.item(job_id, db.endpoint_id(proxy))
            if proxy == done:
                self.assertEqual(item.state, 'done')
                self.assertEqual(current[proxy][:2], (job_id, item.observation_id))
                self.assertNotIn(item.observation_id, history)
                self.assertEqual(observations[item.observation_id], current[proxy][2])
                self.assertEqual(json.loads(current[proxy][2])['history']['passes'], 2)
            else:
                self.assertEqual(item.state, 'pending')
                self.assertIsNone(item.observation_id)
                self.assertEqual(current[proxy], previous[proxy])
        self.assertEqual(pointer.read_bytes(), publication)
        rows, _ = api.Exports(self.home / 'exports').load()
        self.assertCountEqual([row['proxy'] for row in rows], PROXIES)

        response = get(self.api, '/v1/jobs/' + job_id, key=ADMIN.key_id)
        self.assertEqual(response.status_code, 200, response.json())
        self.assertEqual(response.json()['state'], 'partial')
        for field in ('stop_reason', 'target_status', 'target_index', 'next_attempt_at'):
            self.assertEqual(response.json()[field], result[field])
        events = [event.to_json() for event in self.store.events(job_id)]
        terminal = [event for event in events if event['type'] == 'job.state'][-1]
        self.assertEqual((terminal['data']['to'], terminal['code']), ('partial', reason))
        metadata = json.dumps([report, checkpoint, events, response.json(), self.store.progress(job_id).to_json()])
        for marker in ('body-marker', 'header-marker', 'x-fixture-response', 'first.invalid', 'second.invalid',
                       'private-route'):
            self.assertNotIn(marker, metadata.lower())
        if retry_after and not retry_after.isdigit():
            self.assertNotIn(retry_after, metadata)
        return result.get('next_attempt_at'), start, end

    def test_unexpected_429_honors_delay_seconds(self):
        retry_at, start, end = self.check_pause(429, 0, '120', 'RATE_LIMITED')
        self.assertGreaterEqual(retry_at, start + 120 - 1)
        self.assertLessEqual(retry_at, end + 120 + 1)

    def test_unexpected_429_without_header_does_not_invent_a_timestamp(self):
        retry_at, _, _ = self.check_pause(429, 1, None, 'RATE_LIMITED')
        self.assertIsNone(retry_at)

    def test_unexpected_503_honors_future_http_date(self):
        expected = int(time.time()) + 600
        retry_at, _, _ = self.check_pause(503, 1, formatdate(expected, usegmt=True), 'TARGET_UNAVAILABLE')
        self.assertEqual(retry_at, expected)
