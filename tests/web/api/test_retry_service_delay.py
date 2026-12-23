"""A saved service delay outlives the original worker and the API's response cache."""
from pathlib import Path
import tempfile
import unittest

from proxy_workbench.web.api import server as api, v1 as apiv1
from proxy_workbench.base.storage import db
from proxy_workbench.proxies.jobs import store as jobs
from proxy_workbench.proxies.checks import engine as proxytool
from tests.support.offline_guard import offline_network
from tests.web.api.test_apiv1_service import FakeKeys, READER
from tests.support.workbench_support import add_candidate


class RetryServiceDelay(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        workbench = self.enterContext(proxytool.Workbench(self.home))
        self.now = 1_800_000_000
        self.store = jobs.JobStore(workbench.conn, clock=self.clock)
        self.group = db.create_collection(workbench.conn, 'Selected')
        self.scope = jobs.Scope(self.group, 'fixture', 1)
        self.endpoints = [add_candidate(workbench.conn, f'http://192.0.2.{i}:8080', collection_id=self.group)
                          for i in range(1, 5)]
        workbench.conn.commit()
        permissions = frozenset({'jobs.control'})
        self.keys = FakeKeys([READER,
                              apiv1.Principal('operator', permissions=permissions, collections=(self.group,)),
                              apiv1.Principal('outside', permissions=permissions, collections=('elsewhere',))])
        self.api = self.server()

    def clock(self):
        return self.now

    def server(self):
        service = api.WorkbenchService(self.home, clock=self.clock)
        return apiv1.ApiV1(service, self.keys, clock=self.clock)

    def stopped(self, status, until):
        job = self.store.submit('check', self.scope, [jobs.QueueItem(key) for key in self.endpoints])
        self.store.start(job.id)
        self.store.finish_scan_batch(job.id, [(self.endpoints[0], 'done', 'fixture-observation', None)])
        # One completed item followed by a response carrying a delay or by
        # three matching replies from distinct hosts without a delay.
        self.store.record_execution(job.id, dict(
            state='partial', checked=1, passed=1, pending=3, requests=2 if until is not None else 4, bytes=42,
            stop_reason='RATE_LIMITED' if status == 429 else 'TARGET_UNAVAILABLE',
            target_index=0, target_status=status, next_attempt_at=until))
        return job.id

    @staticmethod
    def request(job, principal='operator'):
        return apiv1.Request('POST', f'/v1/jobs/{job}/retry', body=b'{}', headers={
            'Host': '127.0.0.1', 'Content-Type': 'application/json',
            'Authorization': 'Bearer ' + principal, 'Idempotency-Key': 'retry-' + job})

    def original(self, job):
        return (self.store.job(job), self.store.items(job), self.store.events(job),
                self.store.checkpoint(job, 'execution'))

    def assert_retried_once(self, job, request):
        before = {item.id for item in self.store.jobs()}
        reply = self.api.handle(request)
        self.assertEqual(reply.status_code, 202, reply.json())
        child = reply.json()['job_id']
        self.assertNotIn(child, before)
        self.assertEqual(self.store.job(child).state, 'queued')
        self.assertEqual(self.store.job(child).scope, self.scope)
        self.assertCountEqual([item.endpoint_id for item in self.store.items(child)], self.endpoints[1:])
        # Replay first through the live API, then without its in-memory cache.
        for server in (self.api, self.server()):
            replay = server.handle(request)
            self.assertEqual(replay.status_code, 202, replay.json())
            self.assertEqual(replay.json()['job_id'], child)
        self.assertEqual({item.id for item in self.store.jobs()}, before | {child})

    def test_active_delay_rejects_retry_without_consuming_the_key(self):
        for status in (429, 502, 503, 504):
            with self.subTest(status=status):
                until = self.now + 120
                job = self.stopped(status, until)
                request = self.request(job)
                before, original = self.store.jobs(), self.original(job)
                for remaining, seconds in ((120, '120'), (1.25, '2'), (0.25, '1')):
                    self.now = until - remaining
                    reply = self.api.handle(request)
                    self.assertEqual(reply.status_code, 409, reply.json())
                    error = reply.json()['error']
                    self.assertEqual(error['code'], 'E_CONFLICT_REVISION')
                    self.assertEqual(error['details']['next_attempt_at'], until)
                    self.assertEqual(dict(reply.headers)['Retry-After'], seconds)
                    self.assertNotIn('192.0.2.', reply.text)
                    self.assertEqual(self.store.jobs(), before)
                    self.assertEqual(self.original(job), original)
                self.now = until
                self.assert_retried_once(job, request)
                self.assertEqual(self.original(job), original)

    def test_unauthorized_keys_do_not_learn_the_delay_or_create_jobs(self):
        until = self.now + 120
        job = self.stopped(504, until)
        before = self.store.jobs()
        for principal, expected in ((READER.key_id, 403), ('outside', 404)):
            reply = self.api.handle(self.request(job, principal))
            self.assertEqual(reply.status_code, expected, reply.json())
            self.assertNotIn('Retry-After', dict(reply.headers))
            self.assertNotIn('next_attempt_at', reply.text)
            self.assertNotIn(str(until), reply.text)
        self.assertEqual(self.store.jobs(), before)

    def test_store_refuses_both_retry_paths_atomically_until_the_deadline(self):
        for retry in (self.store.retry, self.store.retry_in_collection):
            with self.subTest(path=retry.__name__):
                until = self.now + 12.5
                job = self.stopped(504, until)
                key = 'store-retry-' + job
                before, original = self.store.jobs(), self.original(job)
                with self.assertRaises(jobs.Conflict) as refusal:
                    retry(job, idempotency_key=key)
                error = refusal.exception
                self.assertIsInstance(error, jobs.RetryDeferred)
                self.assertEqual((error.next_attempt_at, error.retry_after, error.target_status),
                                 (until, 13, 504))
                self.assertEqual(self.store.jobs(), before)
                self.assertEqual(self.original(job), original)
                self.now = until
                first = retry(job, idempotency_key=key)
                self.assertEqual(retry(job, idempotency_key=key), first)
                self.assertEqual(len(self.store.jobs()), len(before) + 1)
                self.assertEqual(self.original(job), original)

    def test_no_explicit_delay_preserves_immediate_retry(self):
        job = self.stopped(503, None)
        self.assert_retried_once(job, self.request(job))

    def test_expired_delay_does_not_block_an_ordinary_retry(self):
        job = self.stopped(502, self.now + 60)
        self.now += 61
        self.assert_retried_once(job, self.request(job))
