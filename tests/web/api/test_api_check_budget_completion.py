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

from proxy_workbench.web.api import server as api, v1 as apiv1
from proxy_workbench.base.storage import db
from proxy_workbench.proxies.jobs import runner as jobrunner
from proxy_workbench.proxies.checks import engine as p
from tests.web.api.test_apiv1_service import ADMIN, FakeKeys, get
from tests.support.workbench_support import add_candidate, store_profile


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
                                    SimpleNamespace(attempts=ATTEMPTS, timeout=3, max_bytes=1024))
        store_profile(self.conn, 'three-rounds', config)
        for proxy in PROXIES:
            add_candidate(self.conn, proxy)
        self.conn.commit()
        self.api = apiv1.ApiV1(api.WorkbenchService(self.home), FakeKeys([ADMIN]))
        self.addCleanup(self.api.service._progress_version.close)
        self.worker = jobrunner.JobRunner(self.home)
        self.enterContext(patch.object(p, 'proxy_client', self.client))
        self.calls = []
        self.received = Counter()
        self.first_delay = .075

    def client(self, proxy, config):
        async def answer(request):
            self.calls.append(proxy)
            body = b'healthy' + b'.' * len(self.calls)
            # Delay one address across several start intervals. If every
            # worker takes just one request, none can finish all three.
            await asyncio.sleep(self.first_delay if proxy == self.calls[0] else .015)
            self.received[proxy] += len(body)
            return httpx.Response(200, content=body)
        return httpx.AsyncClient(transport=httpx.MockTransport(answer), trust_env=False)

    def submit(self, operation, **options):
        body = dict(profile_id='three-rounds', collection_id=db.PUBLIC_COLLECTION_ID, **options)
        reply = self.api.handle(apiv1.Request(
            'POST', '/v1/checks/' + operation, body=json.dumps(body).encode(),
            headers={'Host': '127.0.0.1', 'Content-Type': 'application/json',
                     'Idempotency-Key': operation, 'Authorization': 'Bearer ' + ADMIN.key_id}))
        self.assertEqual(reply.status_code, 202, reply.json())
        return reply.json()['job_id']

    def details(self, job_id, query='progress=true'):
        response = get(self.api, '/v1/jobs/' + job_id, key=ADMIN.key_id, query=query)
        self.assertEqual(response.status_code, 200, response.json())
        return response.json()

    def exercise(self, operation, *, want=None):
        options = dict(workers=6, rate=100, max_seconds=3, budget={'max_requests': BUDGET})
        if want:
            options['want'] = want
        job_id = self.submit(operation, **options)
        report, = self.worker.run_pending()
        self.assertEqual((report['job_id'], report['state']), (job_id, 'partial'), report)
        detail = self.details(job_id)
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
        self.assertEqual(detail.get('stop_reason'), reason)
        if want:
            self.assertEqual((detail['requested'], detail['found'], detail['goal_met']), (want, done, True))
        else:
            self.assertNotIn('goal_met', detail)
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

    def test_recheck_without_search_reports_budget_but_not_private_checkpoint_data(self):
        job_id = self.submit('recheck', workers=1, max_seconds=3, budget={'max_requests': 1})
        report, = self.worker.run_pending()
        self.assertEqual(report['result']['stop_reason'], 'E_LIMIT_BUDGET')
        for query in ('', 'progress=true'):
            detail = self.details(job_id, query)
            self.assertEqual((detail['state'], detail.get('stop_reason')), ('partial', 'E_LIMIT_BUDGET'))
            self.assertNotIn('goal_met', detail)
            self.assertEqual('progress' in detail, bool(query))
        for reason in ('private-marker', {'internal': 'private-marker'}):
            self.store.save_checkpoint(job_id, 'execution', dict(stop_reason=reason, notes='private-marker'))
            detail = self.details(job_id)
            self.assertNotIn('stop_reason', detail)
            self.assertNotIn('private-marker', json.dumps(detail))

    def test_quick_test_deadline_is_visible_without_a_search_goal(self):
        self.first_delay = 2
        job_id = self.submit('quick-test', endpoint=PROXIES[0], max_seconds=1)
        report, = self.worker.run_pending()
        self.assertEqual(report['result']['stop_reason'], 'DEADLINE_EXCEEDED')
        detail = self.details(job_id)
        self.assertEqual((detail['state'], detail.get('stop_reason')), ('partial', 'DEADLINE_EXCEEDED'))
        self.assertEqual(detail['progress']['unfinished'], 1)

    def test_complete_quick_test_does_not_gain_a_partial_stop_reason(self):
        job_id = self.submit('quick-test', endpoint=PROXIES[0], max_seconds=3)
        report, = self.worker.run_pending()
        self.assertEqual(report['state'], 'succeeded')
        detail = self.details(job_id)
        self.assertEqual(detail['passed'], 1)
        self.assertNotIn('stop_reason', detail)
