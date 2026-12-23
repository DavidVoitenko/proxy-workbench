"""Retry a saved queue through /v1 without reading each job item separately."""
from pathlib import Path
import socket
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench.web.api import server as api, v1 as apiv1
from proxy_workbench.base.storage import db
from proxy_workbench.proxies.jobs import store as jobs
from proxy_workbench.proxies.checks import engine as proxytool
from tests.web.api.test_apiv1_service import ADMIN, FakeKeys
from tests.support.workbench_support import add_candidate, store_profile


class ApiRetryBatchTests(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        for obj, name in ((socket.socket, 'connect'), (socket, 'getaddrinfo')):
            guard = self.enterContext(patch.object(obj, name, side_effect=AssertionError('unexpected network')))
            self.addCleanup(guard.assert_not_called)
        wb = self.enterContext(proxytool.Workbench(self.home))
        self.conn = wb.conn
        self.store = wb.jobs()
        group = db.create_collection(self.conn, 'Retry fixture')
        self.scope = jobs.Scope(group, 'fixture', 1)
        self.queue = []
        with self.conn:
            self.conn.execute('BEGIN')
            store_profile(self.conn, 'fixture', {'targets': [{'url': 'https://service.invalid/'}]})
            for i in reversed(range(1200)):
                endpoint = add_candidate(self.conn, f'http://192.0.2.1:{10000+i}', collection_id=group)
                self.queue.append(jobs.QueueItem(endpoint, item_id=f'item-{i:04}',
                                                access_id=f'fixture-{i % 7}', access_revision=i % 5 + 1))
        # A second item may refer to the same endpoint through a different access.
        self.queue.append(jobs.QueueItem(self.queue[5].endpoint_id, item_id='alternate'))

    def original(self, blocked):
        job = self.store.submit('check', self.scope, self.queue)
        self.store.start(job.id)
        done = self.store.claim(job.id)
        self.store.finish_item(job.id, done.item_id, 'done', observation_id='original-observation')
        if blocked:
            with self.conn:
                self.conn.execute('BEGIN')
                for endpoint in blocked:
                    db.remove_member(self.conn, self.scope.collection_id, endpoint)
            self.store.sync_membership(job.id, (item.endpoint_id for item in self.queue
                                               if item.endpoint_id not in blocked))
        return job.id

    def post_retry(self, job_id, *, expected=202):
        # A fresh API also exercises durable idempotency beyond the HTTP cache.
        service = api.WorkbenchService(self.home)
        client = apiv1.ApiV1(service, FakeKeys([ADMIN]))
        open_workbench = service.workbench
        reads = []

        def trace(sql):
            statement = sql.lstrip().upper()
            if statement.startswith(('SELECT', 'WITH')) and 'JOB_ITEM' in statement:
                reads.append(statement[:100])

        def observed():
            wb = open_workbench()
            wb.conn.execute('PRAGMA reverse_unordered_selects=ON')
            wb.conn.set_trace_callback(trace)
            return wb

        request = apiv1.Request('POST', f'/v1/jobs/{job_id}/retry', body=b'{}', headers={
            'Host': '127.0.0.1', 'Authorization': 'Bearer ' + ADMIN.key_id,
            'Content-Type': 'application/json', 'Idempotency-Key': 'fixture-retry'})
        with patch.object(service, 'workbench', observed), \
                patch.object(jobs.JobStore, '_item_from_row', wraps=jobs.JobStore._item_from_row) as materialize:
            response = client.handle(request)
        self.assertEqual(response.status_code, expected, response.json())
        self.assertLess(len(reads), 32, reads[:3])
        self.assertLess(materialize.call_count, 32)
        return response.json()

    def check_retry(self, blocked):
        parent = self.original(blocked)
        failed = self.store.claim(parent)
        self.store.finish_item(parent, failed.item_id, 'failed', error_code='FIXTURE_FAILURE')
        original = self.store.finish(parent, state='partial')
        before = self.store.items(parent)
        events = self.store.events(parent)
        answer = self.post_retry(parent)
        child = answer['job_id']
        self.assertNotEqual(child, parent)
        self.assertEqual(answer.get('excluded_blocked', 0), len(blocked))
        self.assertEqual(self.store.job(child).state, 'queued')
        self.assertEqual(self.store.job(child).scope, self.scope)
        expected = [jobs.JobItem(child, item.item_id, 'pending', item.endpoint_id,
                                 item.access_id, item.access_revision)
                    for item in before if item.state not in ('done', 'blocked')]
        self.assertEqual(self.store.items(child), expected)
        replay = self.post_retry(parent)
        self.assertEqual(replay['job_id'], child)
        self.assertEqual(replay.get('excluded_blocked', 0), len(blocked))
        self.assertEqual(len(self.store.jobs()), 2)
        self.assertEqual(self.store.items(child), expected)
        self.assertEqual(self.store.job(parent), original)
        self.assertEqual(self.store.items(parent), before)
        self.assertEqual(self.store.events(parent), events)

    def test_retry_excludes_done_and_blocked_in_original_order(self):
        self.check_retry({self.queue[i].endpoint_id for i in (2, 501, 1199)})

    def test_retry_without_blocked_items_also_uses_bounded_reads(self):
        self.check_retry(set())

    def test_removed_after_finish_is_excluded_before_the_next_worker_starts(self):
        parent = self.original(set())
        self.store.finish(parent, state='partial')
        # Both bindings of this endpoint are still pending in the old queue.
        removed = self.queue[5].endpoint_id
        db.remove_member(self.conn, self.scope.collection_id, removed)
        added = add_candidate(self.conn, 'http://192.0.2.2:8080', collection_id=self.scope.collection_id)
        self.conn.commit()
        answer = self.post_retry(parent)
        self.assertEqual(answer['excluded_blocked'], 2)
        expected = [i for i in self.queue[1:] if i.endpoint_id != removed]
        self.assertEqual(answer['input_digest'], jobs._input_digest('check', self.scope, expected))
        child = answer['job_id']
        self.assertEqual([i.item_id for i in self.store.items(child)], [i.item_id for i in expected])
        self.assertNotIn(added, [i.endpoint_id for i in self.store.items(child)])
        self.assertEqual(self.store.item(parent, self.queue[5].item_id).state, 'pending')
        db.add_member(self.conn, self.scope.collection_id, removed, origin='import')
        self.conn.commit()
        # Replaying a committed request reports the original selection.
        replay = self.post_retry(parent)
        self.assertEqual((replay['job_id'], replay['excluded_blocked']), (child, 2))
        self.assertEqual(len(self.store.jobs()), 2)

    def test_control_respects_the_collection_that_owns_the_queue(self):
        parent = self.original(set())
        principal = apiv1.Principal('scoped', permissions=ADMIN.permissions, collections=(db.PUBLIC_COLLECTION_ID,))
        client = apiv1.ApiV1(api.WorkbenchService(self.home), FakeKeys([principal]))
        for action in ('pause', 'resume', 'cancel', 'retry'):
            with self.subTest(action=action):
                reply = client.handle(apiv1.Request(
                    'POST', f'/v1/jobs/{parent}/{action}', body=b'{}',
                    headers={'Host': '127.0.0.1', 'Authorization': 'Bearer scoped',
                             'Content-Type': 'application/json', 'Idempotency-Key': 'fixture-' + action}))
                self.assertEqual(reply.status_code, 404, reply.json())
                self.assertEqual(self.store.job(parent).state, 'running')
                self.assertEqual(len(self.store.jobs()), 1)

    def test_archived_collection_cannot_start_a_new_retry(self):
        parent = self.original(set())
        self.store.finish(parent, state='partial')
        db.archive_collection(self.conn, self.scope.collection_id)
        self.conn.commit()
        answer = self.post_retry(parent, expected=409)
        self.assertEqual(answer['error']['code'], 'E_CONFLICT_REVISION')
        self.assertEqual(len(self.store.jobs()), 1)

    def test_blocked_only_reports_the_full_count_without_loading_the_queue(self):
        parent = self.original({item.endpoint_id for item in self.queue[1:]})
        self.store.finish(parent, state='partial')
        error = self.post_retry(parent, expected=409)['error']
        self.assertEqual(error['code'], 'E_CONFLICT_REVISION')
        self.assertTrue(error['details']['blocked_only'])
        self.assertEqual(error['details']['blocked'], len(self.queue) - 1)
        self.assertEqual(len(self.store.jobs()), 1)
