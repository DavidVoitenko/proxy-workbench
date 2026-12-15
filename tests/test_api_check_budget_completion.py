"""A small HTTP request budget should buy whole measurements for the API queue."""
import asyncio
from collections import Counter
import json
from pathlib import Path
import socket
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench import api, apiv1, db, jobrunner, proxytool as p
from tests.test_apiv1_service import ADMIN, FakeKeys, get
from tests.workbench_support import add_candidate, store_profile


PROXIES = [f'http://192.0.2.{i}:8080' for i in range(1, 9)]
ATTEMPTS = 3
BUDGET = 6


class ApiCheckBudgetCompletion(unittest.TestCase):
    def setUp(self):
        for obj, name in ((socket.socket, 'connect'), (socket.socket, 'connect_ex'), (socket, 'getaddrinfo')):
            guard = self.enterContext(patch.object(obj, name, side_effect=AssertionError('unexpected network')))
            self.addCleanup(guard.assert_not_called)
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        wb = self.enterContext(p.Workbench(self.home))
        self.conn = wb.conn
        self.store = wb.jobs()
        config = p.validate_targets([dict(url='https://service.invalid/check', contains='healthy')],
                                    SimpleNamespace(attempts=ATTEMPTS, timeout=1, max_bytes=1024))
        store_profile(self.conn, 'three-rounds', config)
        for proxy in PROXIES:
            add_candidate(self.conn, proxy)
        self.conn.commit()
        self.api = apiv1.ApiV1(api.WorkbenchService(self.home), FakeKeys([ADMIN]))
        self.worker = jobrunner.JobRunner(self.home)
        self.enterContext(patch.object(p, 'proxy_client', self.client))
        self.calls = []
        self.received = Counter()

    def client(self, proxy, config):
        async def answer(request):
            self.calls.append(proxy)
            body = b'healthy' + b'.' * len(self.calls)
            # Delay one address across several start intervals. If every
            # worker takes just one request, none can finish all three.
            await asyncio.sleep(.075 if proxy == self.calls[0] else .015)
            self.received[proxy] += len(body)
            return httpx.Response(200, content=body)
        return httpx.AsyncClient(transport=httpx.MockTransport(answer), trust_env=False)

    def exercise(self, operation, *, want=None):
        body = dict(profile_id='three-rounds', collection_id=db.PUBLIC_COLLECTION_ID,
                    workers=6, rate=100, max_seconds=3, budget={'max_requests': BUDGET})
        if want:
            body['want'] = want
        reply = self.api.handle(apiv1.Request(
            'POST', '/v1/checks/' + operation, body=json.dumps(body).encode(),
            headers={'Host': '127.0.0.1', 'Content-Type': 'application/json',
                     'Idempotency-Key': operation, 'Authorization': 'Bearer ' + ADMIN.key_id}))
        self.assertEqual(reply.status_code, 202, reply.json())
        job_id = reply.json()['job_id']
        report, = self.worker.run_pending()
        self.assertEqual((report['job_id'], report['state']), (job_id, 'partial'), report)
        response = get(self.api, '/v1/jobs/' + job_id, key=ADMIN.key_id, query='progress=true')
        self.assertEqual(response.status_code, 200, response.json())
        detail = response.json()
        self.assertLessEqual(len(self.calls), BUDGET)
        attempts = Counter(self.calls)
        completed = {proxy for proxy, count in attempts.items() if count == ATTEMPTS}
        if want == 1:
            # A second response may already be in flight when the first
            # endpoint reaches the goal. Only complete checks get a verdict.
            self.assertIn(len(completed), (1, 2), attempts)
        else:
            self.assertEqual(len(self.calls), BUDGET)
            self.assertEqual(sorted(attempts.values()), [3, 3])
        done = len(completed)
        pending = len(PROXIES) - done
        checkpoint = self.store.checkpoint(job_id, 'execution')['state']
        for state in (report['result'], checkpoint, detail):
            self.assertEqual((state['checked'], state['passed'], state['pending']), (done, done, pending))
            self.assertEqual((state['requests'], state['bytes']), (len(self.calls), sum(self.received.values())))
        # A match completed by the last allowed request still counts, even
        # though the exhausted budget takes precedence as the stop reason.
        reason = 'E_LIMIT_BUDGET' if len(self.calls) == BUDGET else 'want_reached'
        self.assertEqual(report['result']['stop_reason'], reason)
        if want:
            self.assertEqual((detail['requested'], detail['found'], detail['goal_met']), (want, done, True))
            self.assertEqual(detail['stop_reason'], reason)
        progress = detail['progress']
        self.assertEqual((progress['total'], progress['finished'], progress['unfinished']),
                         (len(PROXIES), done, pending))
        self.assertEqual((progress['by_state']['done'], progress['by_state']['pending']), (done, pending))

        stored = list(self.conn.execute(
            'SELECT r.proxy,r.payload,o.verdict FROM results r JOIN observations o '
            'ON o.id=r.observation_id AND o.job_id=r.job_id AND o.endpoint_id=r.endpoint_id WHERE r.job_id=?',
            (job_id,)))
        self.assertCountEqual([row[0] for row in stored], completed)
        self.assertEqual(self.conn.execute('SELECT count(*) FROM observations').fetchone()[0], done)
        self.assertEqual(self.conn.execute('SELECT count(*) FROM results').fetchone()[0], done)
        for proxy, payload, verdict in stored:
            row = json.loads(payload)
            self.assertEqual(row, json.loads(verdict))
            self.assertEqual((row['requests'], row['successes']), (ATTEMPTS, ATTEMPTS))
            self.assertEqual([sample['attempt'] for sample in row['samples']], [1, 2, 3])
            self.assertEqual(sum(sample['bytes'] for sample in row['samples']), self.received[proxy])
            self.assertEqual((row['history']['checks'], row['history']['passes']), (1, 1))
        for proxy in set(PROXIES) - completed:
            item = self.store.item(job_id, db.endpoint_id(proxy))
            self.assertEqual((item.state, item.observation_id, item.error_code), ('pending', None, None))

    def test_six_requests_complete_two_three_attempt_checks(self):
        self.exercise('check')

    def test_two_match_search_does_not_spend_its_last_attempts_on_new_addresses(self):
        self.exercise('recheck', want=2)

    def test_first_match_stops_new_work_without_a_false_failure(self):
        self.exercise('check', want=1)
