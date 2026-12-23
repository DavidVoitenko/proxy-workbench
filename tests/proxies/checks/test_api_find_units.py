"""API check and recheck jobs count the requested unit and pace ports of one host."""
import asyncio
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


PORTS = ('http://192.0.2.17:8080', 'http://192.0.2.17:8081')
INTERVAL = .02


class ApiFindUnits(unittest.TestCase):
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
        store_profile(wb.conn, 'two-ports', config)
        for proxy in PORTS:
            add_candidate(wb.conn, proxy)
        wb.conn.commit()
        self.api = apiv1.ApiV1(api.WorkbenchService(self.home), FakeKeys([ADMIN]))
        self.worker = jobrunner.JobRunner(self.home)
        self.enterContext(patch.object(p, 'proxy_client', self.client))

    def client(self, proxy, config):
        async def answer(request):
            self.starts.append((proxy, time.perf_counter()))
            # The reply itself takes longer than the required post-check pause.
            await asyncio.sleep(.03)
            self.ends.append(time.perf_counter())
            return httpx.Response(200, content=b'healthy')
        return httpx.AsyncClient(transport=httpx.MockTransport(answer), trust_env=False)

    def submit(self, operation, key, **options):
        body = dict(collection_id=db.PUBLIC_COLLECTION_ID, profile_id='two-ports', max_seconds=2, **options)
        return self.api.handle(apiv1.Request(
            'POST', '/v1/checks/' + operation, body=json.dumps(body).encode(),
            headers={'Host': '127.0.0.1', 'Content-Type': 'application/json',
                     'Idempotency-Key': key, 'Authorization': 'Bearer ' + ADMIN.key_id}))

    def details(self, job_id):
        response = get(self.api, '/v1/jobs/' + job_id, key=ADMIN.key_id)
        self.assertEqual(response.status_code, 200, response.json())
        self.assertNotIn('service.invalid', json.dumps(response.json()))
        return response.json()

    def exercise(self, operation, unit):
        self.starts, self.ends = [], []
        options = dict(want=2, count_what=unit, max_per_host=2, min_host_interval_s=INTERVAL)
        response = self.submit(operation, operation + '-' + unit, **options)
        self.assertEqual(response.status_code, 202, response.json())
        job_id = response.json()['job_id']
        job = self.store.job(job_id)
        self.assertEqual(job.kind, operation)
        self.assertEqual({key: job.scope.filters.get(key) for key in options}, options)

        with patch.object(p, 'scan', wraps=p.scan) as scan:
            report, = self.worker.run_pending()
        scan.assert_awaited_once()
        self.assertEqual({key: scan.await_args.kwargs.get(key) for key in options}, options)
        self.assertEqual(report['job_id'], job_id)
        self.assertEqual((report['state'], self.store.job(job_id).state), ('succeeded', 'succeeded'))
        self.assertCountEqual([proxy for proxy, _ in self.starts], PORTS)
        self.assertEqual(len(self.ends), 2)
        self.assertGreaterEqual(self.starts[1][1] - self.ends[0], INTERVAL - .001)
        self.assertEqual(self.store.progress(job_id).finished, 2)
        expected = (1, 'want_short_ip') if unit == 'ip' else (2, 'want_reached')
        for result in (report['result'], self.store.checkpoint(job_id, 'execution')['state']):
            self.assertEqual(result['state'], 'complete')
            self.assertEqual((result['checked'], result['passed'], result['pending']), (2, 2, 0))
            self.assertEqual((result['endpoints'], result['unique_ips'], result['requests']), (2, 1, 2))
            self.assertEqual(result['count_what'], unit)
            self.assertEqual((result['found'], result['stop_reason']), expected)
        details = self.details(job_id)
        self.assertEqual((details['found'], details['stop_reason']), expected)
        self.assertEqual((details['requested'], details['count_what'], details['goal_met']), (2, unit, unit == 'endpoint'))
        self.assertEqual((details['checked'], details['pending'], details['passed'], details['unique_ips']), (2, 0, 2, 1))

    def test_partial_job_reports_goal_separately_and_respects_collection_access(self):
        self.starts, self.ends = [], []
        response = self.submit('check', 'once', want=1)
        self.assertEqual(response.status_code, 202)
        job_id = response.json()['job_id']
        self.assertNotIn('goal_met', self.details(job_id))
        self.assertEqual(self.submit('check', 'once', want=1).json()['job_id'], job_id)
        self.assertEqual(self.submit('check', 'once', want=1, count_what='ip').status_code, 409)
        self.worker.run_pending()
        details = self.details(job_id)
        self.assertEqual((details['state'], details['count_what'], details['goal_met']), ('partial', 'endpoint', True))
        self.assertEqual((details['found'], details['checked'], details['pending'], details['requests']), (1, 1, 1, 1))
        principal = apiv1.Principal('other', permissions=ADMIN.permissions, collections=('other',))
        restricted = apiv1.ApiV1(api.WorkbenchService(self.home), FakeKeys([principal]))
        self.assertEqual(get(restricted, '/v1/jobs/' + job_id, key='other').status_code, 404)

    def test_worker_resumes_the_same_search_with_its_existing_match_and_cost(self):
        self.starts, self.ends = [], []
        add_candidate(self.conn, 'http://192.0.2.17:8082')
        self.conn.commit()
        job_id = self.submit('recheck', 'resumable', want=2, count_what='endpoint').json()['job_id']

        async def first_segment(conn, config, **options):
            options['max_requests'] = 1
            await p.scan(conn, config, **options)
            options['job_store'].pause(job_id)

        paused, = jobrunner.JobRunner(self.home, scan=first_segment).run_pending()
        self.assertEqual((paused['state'], paused['result']['found']), ('paused', 1))
        self.store.resume(job_id)
        self.worker.run_pending()
        details = self.details(job_id)
        self.assertEqual((details['found'], details['checked'], details['pending']), (2, 2, 1))
        self.assertEqual((details['goal_met'], details['requests'], details['bytes']), (True, 2, 14))
        self.assertEqual(len({proxy for proxy, _ in self.starts}), 2)

    def test_reject_unsupported_units_and_intervals_before_queuing(self):
        for i, (operation, fields) in enumerate((
                ('collect', {'want': 2, 'count_what': 'ip'}),
                ('quick-test', {'endpoint': PORTS[0], 'min_host_interval_s': 1}),
                ('check', {'count_what': 'ip'}),
                ('check', {'want': 2, 'count_what': 'exit'}),
                ('recheck', {'want': 2, 'count_what': 'other'}),
                ('recheck', {'min_host_interval_s': -1}),
                ('check', {'min_host_interval_s': True}),
                ('check', {'min_host_interval_s': 'NaN'}),
                ('check', {'min_host_interval_s': 86401}))):
            with self.subTest(operation=operation, fields=fields):
                reply = self.submit(operation, 'bad-' + str(i), **fields)
                self.assertEqual(reply.status_code, 400, reply.json())
        self.assertEqual(self.store.jobs(), [])

    def test_check_pacing_is_part_of_durable_idempotency_and_survives_retry(self):
        opts = dict(workers=2, rate=20, max_per_host=2, budget={'max_bytes': 32})
        submitted = self.submit('check', 'paced', **opts)
        self.assertEqual(submitted.status_code, 202)
        job_id = submitted.json()['job_id']
        self.assertEqual(self.submit('check', 'paced', **opts).json()['job_id'], job_id)
        for changed in ({'workers': 1}, {'rate': 25}):
            self.assertEqual(self.submit('check', 'paced', **dict(opts, **changed)).status_code, 409)
        self.assertEqual(self.store.job(job_id).scope.budgets,
                         dict(max_seconds=2, workers=2, rate=20, max_bytes=32))
        self.store.cancel(job_id)
        child, _ = self.store.retry_in_collection(job_id)
        self.assertEqual(child.scope, self.store.job(job_id).scope)
        self.starts, self.ends = [], []
        self.worker.run_pending()
        detail = self.details(child.id)
        self.assertEqual((detail['rate'], detail['workers'], detail['peak_requests']), (20, 2, 1))
        self.assertEqual((detail['requests'], detail['bytes'], detail['passed']), (2, 14, 2))
        self.assertEqual(detail['peak_inflight'], 2)

    def test_single_address_needs_only_one_worker_for_one_target(self):
        self.starts, self.ends = [], []
        reply = self.submit('quick-test', 'one', endpoint=PORTS[0])
        self.assertEqual(reply.status_code, 202)
        job_id = reply.json()['job_id']
        self.assertEqual(reply.json()['budget'], {'max_seconds': 2})
        self.assertNotIn('peak_requests', self.details(job_id))
        self.worker.run_pending()
        detail = self.details(job_id)
        self.assertEqual((detail['workers'], detail['rate'], detail['peak_requests']), (1, 100, 1))
        self.assertEqual((detail['checked'], detail['passed'], detail['requests']), (1, 1, 1))

    def test_terminal_state_is_never_visible_before_its_execution_counters(self):
        self.starts, self.ends = [], []
        job_id = self.submit('check', 'atomic', want=1).json()['job_id']
        original = jobs.JobStore.save_checkpoint
        seen = []

        def observe(store, ident, name, state, **kwargs):
            if name == 'execution':
                seen.append((kwargs.get('emit', True), self.details(ident)))
            return original(store, ident, name, state, **kwargs)

        with patch.object(jobs.JobStore, 'save_checkpoint', observe):
            self.worker.run_pending()
        # A silent recovery save accompanies the last batch. Only the
        # terminal transaction should emit the public checkpoint event.
        self.assertGreaterEqual(len(seen), 2)
        self.assertEqual([emit for emit, _ in seen], [False] * (len(seen) - 1) + [True])
        for _, row in seen:
            self.assertEqual(row['state'], 'running')
            self.assertNotIn('goal_met', row)
        checkpoints = self.store.events(job_id, types=('job.checkpoint',))
        self.assertEqual([event.data['name'] for event in checkpoints], ['execution'])
        final = self.details(job_id)
        self.assertEqual((final['state'], final['goal_met'], final['checked'], final['requests']),
                         ('partial', True, 1, 1))

    def test_invalid_worker_metadata_does_not_leave_a_running_job_or_expose_the_payload(self):
        job_id = self.submit('check', 'rejected-metadata').json()['job_id']

        async def invalid(conn, config, **options):
            options['run_state'].update(state='partial', requests=1, bytes=7, token='private-marker')

        with patch.object(p, 'export', return_value={}):
            report, = jobrunner.JobRunner(self.home, scan=invalid).run_pending()
        self.assertEqual((report['state'], self.store.job(job_id).state), ('failed', 'failed'))
        checkpoint = self.store.checkpoint(job_id, 'execution')['state']
        self.assertEqual((checkpoint['error'], checkpoint['requests'], checkpoint['bytes']),
                         ('E_VALIDATION_FIELD', 1, 7))
        events = [event.to_json() for event in self.store.events(job_id)]
        self.assertNotIn('private-marker', json.dumps([events, report, checkpoint]))
        terminal = [event['data']['to'] for event in events if event['type'] == 'job.state']
        self.assertEqual(terminal[-2:], ['running', 'failed'])

    def test_pacing_bounds_and_routes_are_validated_before_queue_creation(self):
        for index, (operation, options) in enumerate((
                ('collect', {'workers': 2}), ('collect', {'rate': 25}),
                ('check', {'workers': 0}), ('check', {'rate': 0}),
                ('recheck', {'workers': 129}), ('recheck', {'rate': 101}),
                ('quick-test', {'rate': True}), ('quick-test', {'workers': 1.5}),
                ('quick-test', {'rate': -1}), ('check', {'budget': {'workers': 1}}))):
            if operation == 'quick-test':
                options['endpoint'] = PORTS[0]
            with self.subTest(operation=operation, options=options):
                reply = self.submit(operation, 'bad-pace-' + str(index), **options)
                self.assertEqual(reply.status_code, 400, reply.json())
        self.assertEqual(self.store.jobs(), [])
        self.assertEqual(self.submit('check', 'bounded', workers=128, rate=100).status_code, 202)

    def test_two_ports_do_not_satisfy_a_goal_of_two_ips(self):
        for operation in ('check', 'recheck'):
            with self.subTest(operation=operation):
                self.exercise(operation, 'ip')

    def test_the_same_ports_satisfy_a_goal_of_two_endpoints(self):
        for operation in ('check', 'recheck'):
            with self.subTest(operation=operation):
                self.exercise(operation, 'endpoint')
