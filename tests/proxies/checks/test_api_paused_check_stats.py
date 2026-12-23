"""A paused or cancelled check exposes its saved counters, never a previous run's live totals."""
import asyncio
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import socket
import tempfile
import threading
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


MARKER = 'internal-fixture-marker'
PRIVATE_REASON = 'private-fixture-reason'
COST = dict(requests=1, bytes=7, checked=1, passed=1, pending=2)


class PausedCheckStats(unittest.TestCase):
    def setUp(self):
        for obj, name in ((socket.socket, 'connect'), (socket.socket, 'connect_ex'), (socket, 'getaddrinfo')):
            guard = self.enterContext(patch.object(obj, name, side_effect=AssertionError('unexpected network')))
            self.addCleanup(guard.assert_not_called)
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        wb = self.enterContext(p.Workbench(self.home))
        self.conn = wb.conn
        self.store = wb.jobs()
        config = p.validate_targets([dict(url='https://service.invalid/health', contains='healthy')],
                                    SimpleNamespace(attempts=1, timeout=1, max_bytes=1024))
        store_profile(wb.conn, 'fixture', config)
        for i in range(1, 4):
            add_candidate(wb.conn, f'http://192.0.2.{i}:8080')
        wb.conn.commit()
        other = apiv1.Principal('other', collections=('elsewhere',), permissions=ADMIN.permissions)
        self.api = apiv1.ApiV1(api.WorkbenchService(self.home), FakeKeys([ADMIN, other]))
        self.addCleanup(self.api.service._progress_version.close)
        self.calls = []
        self.enterContext(patch.object(p, 'proxy_client', self.client))

    def client(self, proxy, config):
        def answer(request):
            self.calls.append(proxy)
            return httpx.Response(200, content=b'healthy')
        return httpx.AsyncClient(transport=httpx.MockTransport(answer), trust_env=False)

    def interrupted(self, operation, action, **filters):
        body = dict(profile_id='fixture', collection_id=db.PUBLIC_COLLECTION_ID, workers=1, max_seconds=3, **filters)
        response = self.api.handle(apiv1.Request(
            'POST', '/v1/checks/' + operation, body=json.dumps(body).encode(),
            headers={'Host': '127.0.0.1', 'Content-Type': 'application/json',
                     'Idempotency-Key': operation, 'Authorization': 'Bearer ' + ADMIN.key_id}))
        self.assertEqual(response.status_code, 202, response.json())
        job_id = response.json()['job_id']

        async def first_segment(conn, config, **options):
            # Have the real scan commit one observation, then let the control
            # action win before the worker records the execution checkpoint.
            options['max_requests'] = 1
            await p.scan(conn, config, **options)
            options['run_state'].update(notes=MARKER, stop_reason=PRIVATE_REASON)
            getattr(options['job_store'], action)(job_id)

        report, = jobrunner.JobRunner(self.home, scan=first_segment).run_pending()
        self.assertEqual(len(self.calls), 1)
        self.assertEqual(report['job_id'], job_id)
        checkpoint = self.store.checkpoint(job_id, 'execution')['state']
        self.assertEqual({key: checkpoint[key] for key in COST}, COST)
        self.assertEqual((checkpoint['notes'], checkpoint['stop_reason']), (MARKER, PRIVATE_REASON))
        return '/v1/jobs/' + job_id

    def details(self, path, state, *, progress=True):
        query = 'progress=true' if progress else ''
        self.assertEqual(get(self.api, path, key='other', query=query).status_code, 404)
        response = get(self.api, path, key=ADMIN.key_id, query=query)
        self.assertEqual(response.status_code, 200, response.json())
        detail = response.json()
        self.assertEqual(detail['state'], state)
        for private in (MARKER, PRIVATE_REASON, 'service.invalid'):
            self.assertNotIn(private, json.dumps(detail))
        self.assertEqual('progress' in detail, progress)
        if progress:
            queue = detail['progress']
            self.assertEqual((queue['total'], queue['finished'], queue['unfinished']), (3, 1, 2))
        return detail

    def test_paused_recheck_exposes_cost_and_unmet_ip_goal(self):
        path = self.interrupted('recheck', 'pause', want=2, count_what='ip')
        expected = dict(COST, found=1, requested=2, count_what='ip', goal_met=False)
        for progress in (False, True):
            with self.subTest(progress=progress):
                detail = self.details(path, 'paused', progress=progress)
                self.assertEqual({key: detail.get(key) for key in expected}, expected)

    def test_cancellation_keeps_completed_match_without_changing_job_state(self):
        path = self.interrupted('check', 'cancel', want=1)
        detail = self.details(path, 'cancelled')
        expected = dict(COST, found=1, requested=1, count_what='endpoint', goal_met=True)
        self.assertEqual({key: detail.get(key) for key in expected}, expected)

    def test_cancellation_without_search_shows_only_measurement_counters(self):
        detail = self.details(self.interrupted('check', 'cancel'), 'cancelled')
        self.assertEqual({key: detail.get(key) for key in COST}, COST)
        self.assertTrue({'found', 'requested', 'count_what', 'goal_met'}.isdisjoint(detail))

    def test_control_can_interrupt_a_stalled_reply_after_a_successful_measurement(self):
        def post(path, key, body):
            return self.api.handle(apiv1.Request(
                'POST', path, body=json.dumps(body).encode(),
                headers={'Host': '127.0.0.1', 'Content-Type': 'application/json',
                         'Idempotency-Key': key, 'Authorization': 'Bearer ' + ADMIN.key_id}))

        config = p.validate_targets([dict(url='https://service.invalid/slow', contains='healthy')],
                                    SimpleNamespace(attempts=1, timeout=4, max_bytes=1024))
        store_profile(self.conn, 'slow', config)
        self.conn.commit()
        for action, expected in (('pause', 'paused'), ('cancel', 'cancelled')):
            with self.subTest(action=action):
                self.calls.clear()
                waiting = threading.Event()
                interrupted = threading.Event()

                def stalled(proxy, config):
                    async def reply(request):
                        self.calls.append(proxy)
                        if len(self.calls) == 2:
                            waiting.set()
                            try:
                                await asyncio.Future()
                            except asyncio.CancelledError:
                                interrupted.set()
                                raise
                        return httpx.Response(200, content=b'healthy')
                    return httpx.AsyncClient(transport=httpx.MockTransport(reply), trust_env=False)

                request = dict(profile_id='slow', collection_id=db.PUBLIC_COLLECTION_ID,
                               workers=1, max_seconds=5, budget=dict(max_requests=5))
                job = post('/v1/checks/check', 'start-' + action, request)
                self.assertEqual(job.status_code, 202)
                path = '/v1/jobs/' + job.json()['job_id']
                worker = jobrunner.JobRunner(self.home)
                with patch.object(p, 'proxy_client', stalled), ThreadPoolExecutor(max_workers=1) as pool:
                    work = pool.submit(worker.run_pending)
                    self.assertTrue(waiting.wait(3))
                    control = post(path + '/' + action, action, {})
                    report, = work.result(timeout=6)
                self.assertEqual(control.status_code, 200, control.json())
                self.assertTrue(interrupted.is_set())
                self.assertEqual((len(self.calls), report['state']), (2, expected))
                saved = self.details(path, expected)
                self.assertEqual((saved['requests'], saved['bytes'], saved['checked']), (2, 7, 1))
                self.assertEqual(saved['budget_remaining']['requests'], 3)
                if action == 'pause':
                    self.assertEqual(post(path + '/resume', 'resume', {}).status_code, 200)
                    resumed, = worker.run_pending()
                    self.assertEqual(resumed['state'], 'succeeded')
                    self.assertEqual((len(self.calls), self.calls.count(self.calls[0])), (4, 1))
                    self.assertEqual((resumed['result']['requests'], resumed['result']['passed']), (4, 3))

    def test_resume_without_a_goal_keeps_prior_matches_and_counts_each_ip_once(self):
        db.remove_member(self.conn, db.PUBLIC_COLLECTION_ID, db.endpoint_id('http://192.0.2.3:8080'))
        add_candidate(self.conn, 'http://192.0.2.1:8081')
        self.conn.commit()
        path = self.interrupted('check', 'pause', budget={'max_requests': 5, 'max_bytes': 100})
        detail = self.details(path, 'paused')
        budget = detail['budget_remaining']
        self.assertEqual((budget['requests'], budget['bytes']), (4, 93))
        self.assertTrue(0 < budget['seconds'] <= 3)
        # A later edit to the current results cannot rewrite this job's history.
        self.conn.execute('DELETE FROM results WHERE proxy=?', (self.calls[0],))
        self.conn.commit()
        self.store.resume(path.rsplit('/', 1)[1])
        report, = jobrunner.JobRunner(self.home).run_pending()
        self.assertEqual(report['state'], 'succeeded')
        data = get(self.api, path, key=ADMIN.key_id, query='progress=true').json()
        self.assertEqual((len(self.calls), len(set(self.calls))), (3, 3))
        self.assertEqual((data['checked'], data['passed'], data['unique_ips'], data['pending']), (3, 3, 2, 0))
        self.assertEqual((data['requests'], data['bytes']), (3, 21))
        self.assertEqual((data['budget_remaining']['requests'], data['budget_remaining']['bytes']), (2, 79))
        self.assertLessEqual(data['budget_remaining']['seconds'], budget['seconds'])
        self.assertEqual(data['progress']['finished'], 3)

    def test_only_public_numeric_balances_survive_a_control_action(self):
        path = self.interrupted('check', 'cancel')
        job_id = path.rsplit('/', 1)[1]
        self.store.save_checkpoint(job_id, 'execution', dict(
            stop_reason='RATE_LIMITED', target_status=MARKER, target_index=MARKER,
            budget_remaining={'requests': True, 'bytes': -9, 'seconds': 1.25, 'extra': MARKER}))
        detail = self.details(path, 'cancelled')
        self.assertEqual(detail['budget_remaining'], {'seconds': 1.25})
        self.assertNotIn('stop_reason', detail)

    def test_resume_keeps_queue_progress_but_does_not_report_old_execution_as_current(self):
        path = self.interrupted('recheck', 'pause', want=2, count_what='ip')
        job_id = path.rsplit('/', 1)[1]
        previous = set(COST) | {'found', 'requested', 'count_what', 'goal_met', 'stop_reason', 'budget_remaining'}
        for transition, state in ((self.store.resume, 'queued'), (self.store.start, 'running')):
            transition(job_id)
            detail = self.details(path, state)
            self.assertTrue(previous.isdisjoint(detail), detail)
