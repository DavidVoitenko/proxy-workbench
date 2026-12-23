"""Gateway replies through ApiV1 and JobRunner, with a synthetic HTTP transport."""
from email.utils import formatdate
import json
from pathlib import Path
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
from tests.support.offline_guard import offline_network
from tests.web.api.test_api_target_outage import BUDGET, PROXIES
from tests.web.api.test_apiv1_service import ADMIN, FakeKeys, get
from tests.support.workbench_support import add_candidates, store_profile


class GatewayOutageJobs(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        wb = self.enterContext(p.Workbench(self.home))
        self.conn, self.store = wb.conn, wb.jobs()
        self.api = apiv1.ApiV1(api.WorkbenchService(self.home), FakeKeys([ADMIN]))
        self.addCleanup(self.api.service._progress_version.close)
        self.worker = jobrunner.JobRunner(self.home)
        self.enterContext(patch.object(p, 'proxy_client', self.client))
        self.enterContext(patch.object(p, 'resolve_collect_sources', return_value=[]))
        self.calls = []
        self.headers = {'X-Fixture': 'private-header'}
        self.connect = False

    def prepare(self, *statuses, accepted=(200,), proxies=PROXIES):
        config = p.validate_targets([dict(url='https://service.invalid/private-route', statuses=list(accepted))],
                                    SimpleNamespace(attempts=1, timeout=2, max_bytes=1024))
        store_profile(self.conn, 'fixture', config)
        add_candidates(self.conn, proxies)
        self.conn.commit()
        self.statuses = statuses

    def client(self, proxy, config):
        def answer(request):
            status = self.statuses[len(self.calls) % len(self.statuses)]
            self.calls.append(proxy)
            if self.connect:
                raise httpx.ProxyError(f'{status} private-connect')
            return httpx.Response(status, content=b'private-body', headers=self.headers)
        return httpx.AsyncClient(transport=httpx.MockTransport(answer), trust_env=False)

    def execute(self, operation='check', *, retry=None):
        self.calls.clear()
        path = '/v1/checks/' + operation
        body = dict(profile_id='fixture', collection_id=db.PUBLIC_COLLECTION_ID, workers=1,
                    rate=100, max_seconds=5, budget={'max_requests': BUDGET})
        if operation == 'run':
            body.update(check_as_collected=True, reuse_fresh=False)
        if retry:
            path, body = '/v1/jobs/' + retry + '/retry', {}
        request = apiv1.Request('POST', path, body=json.dumps(body).encode(), headers={
            'Host': '127.0.0.1', 'Content-Type': 'application/json',
            'Idempotency-Key': path.split('/')[-1], 'Authorization': 'Bearer ' + ADMIN.key_id})
        response = self.api.handle(request)
        self.assertEqual(response.status_code, 202, response.json())
        job = response.json()['job_id']
        if retry:
            self.assertNotEqual(job, retry)
            self.assertEqual(self.api.handle(request).json()['job_id'], job)
        report, = self.worker.run_pending()
        reply = get(self.api, '/v1/jobs/' + job, key=ADMIN.key_id, query='progress=true')
        self.assertEqual(reply.status_code, 200, reply.json())
        detail = reply.json()
        self.assertEqual((report['job_id'], report['state']), (job, detail['state']))
        saved = self.store.checkpoint(job, 'execution')['state']
        events = [event.to_json() for event in self.store.events(job)]
        metadata = json.dumps([report, detail, saved, events])
        for marker in ('service.invalid', 'private-', '192.0.2.'):
            self.assertNotIn(marker, metadata)
        for state in (report['result'], saved, detail):
            self.assertEqual(state['requests'], len(self.calls))
            self.assertEqual(state['budget_remaining']['requests'], BUDGET - len(self.calls))
        return detail, saved, report['result']

    def assert_deferred(self, states, status, *, until=None):
        detail = states[0]
        self.assertEqual(detail['state'], 'partial')
        expected = 1 if until is not None else 3
        self.assertEqual((len(self.calls), len(set(self.calls))), (expected, expected))
        for state in states:
            self.assertEqual((state['stop_reason'], state['target_status'], state['target_index']),
                             ('TARGET_UNAVAILABLE', status, 0))
            self.assertEqual(state.get('next_attempt_at'), until)
            self.assertEqual((state['checked'], state['passed'], state['pending']), (0, 0, len(PROXIES)))
        self.assertEqual(detail['progress']['by_state']['pending'], len(PROXIES))
        for proxy in PROXIES:
            item = self.store.item(detail['id'], db.endpoint_id(proxy))
            self.assertEqual((item.state, item.observation_id, item.error_code), ('pending', None, None))
        self.assertFalse(self.store.events(detail['id'], types=('item.verdict',)))
        return detail['id']

    def measurements(self):
        return (list(self.conn.execute('SELECT proxy,job_id,observation_id,payload FROM results ORDER BY proxy')),
                list(self.conn.execute('SELECT id,job_id,verdict FROM observations ORDER BY id')))

    def test_explicit_502_delay_defers_first_check(self):
        self.prepare(502)
        self.headers['Retry-After'] = '120'
        now = int(time.time())
        with patch.object(p.time, 'time', return_value=now):
            self.assert_deferred(self.execute(), 502, until=now + 120)
        self.assertEqual(self.measurements(), ([], []))

    def test_explicit_504_http_date_defers_streaming_run(self):
        self.prepare(504)
        until = int(time.time()) + 600
        self.headers['Retry-After'] = formatdate(until, usegmt=True)
        self.assert_deferred(self.execute('run'), 504, until=until)
        self.assertEqual(self.measurements(), ([], []))

    def check_recovery(self, status):
        self.prepare(200)
        self.assertEqual(self.execute()[0]['passed'], len(PROXIES))
        before = self.measurements()
        self.assertEqual(tuple(map(len, before)), (len(PROXIES), len(PROXIES)))
        pointer = self.home / 'exports' / 'current.json'
        publication = pointer.read_bytes()
        self.statuses = (status,)
        original = self.assert_deferred(self.execute('recheck'), status)
        self.assertEqual(self.measurements(), before)
        self.assertEqual(pointer.read_bytes(), publication)
        rows, _ = api.Exports(pointer.parent).load()
        self.assertCountEqual([row['proxy'] for row in rows], PROXIES)
        self.statuses = (200,)
        completed = self.execute(retry=original)[0]
        self.assertEqual((completed['state'], completed['passed'], completed['pending']),
                         ('succeeded', len(PROXIES), 0))
        self.assertCountEqual(self.calls, PROXIES)
        self.assertEqual(self.store.progress(original).unfinished, len(PROXIES))
        self.assertEqual(len(self.measurements()[1]), 2 * len(PROXIES))

    def test_three_502s_preserve_publication_until_healthy_retry(self):
        self.check_recovery(502)

    def test_three_504s_preserve_publication_until_healthy_retry(self):
        self.check_recovery(504)

    def assert_completed(self, passed=0):
        detail, saved, result = self.execute()
        self.assertEqual(detail['state'], 'succeeded')
        for state in (detail, saved, result):
            self.assertNotIn('target_status', state)
            self.assertEqual((state['checked'], state['passed'], state['pending']), (len(PROXIES), passed, 0))
        self.assertEqual(len(self.measurements()[1]), len(PROXIES))

    def test_different_gateway_codes_cannot_form_one_streak(self):
        self.prepare(502, 503, 504)
        self.assert_completed()

    def test_accepted_gateway_replies_ignore_retry_after(self):
        self.prepare(502, 504, accepted=(200, 502, 504))
        self.headers['Retry-After'] = '120'
        self.assert_completed(passed=len(PROXIES))

    def test_connect_rejections_are_never_target_replies(self):
        self.prepare(502, 502, 502, 504, 504, 504)
        self.connect = True
        self.assert_completed()
        for _, _, _, raw in self.measurements()[0]:
            sample, = json.loads(raw)['samples']
            self.assertIsNone(sample.get('status'))
            self.assertIn(sample['proxy_status'], (502, 504))

    def test_multiple_ports_at_one_host_are_one_signal(self):
        self.prepare(502, proxies=[f'http://192.0.2.1:{8080 + i}' for i in range(len(PROXIES))])
        self.assert_completed()

    def test_responses_over_a_minute_apart_do_not_accumulate(self):
        self.prepare(504)
        with patch.object(p, 'time', wraps=time) as clock:
            clock.monotonic.side_effect = lambda: 1000 + 61 * len(self.calls)
            self.assert_completed()
