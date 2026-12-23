"""The dashboard, job details, streams and controls apply the same allowed pools."""
from __future__ import annotations

import tempfile
import unittest
from contextlib import closing
from dataclasses import replace
from pathlib import Path

from proxy_workbench.web.api import server as api, v1 as apiv1
from proxy_workbench.base.storage import db
from proxy_workbench.proxies.jobs import store as jobs
from tests.support.offline_guard import offline_network
from tests.web.api.test_apiv1_service import ADMIN, FakeKeys, get


class JobScope(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        data = Path(self.enterContext(tempfile.TemporaryDirectory()))
        conn, _ = db.open_db(data / db.DB_FILENAME)
        self.enterContext(closing(conn))
        self.now = 1_700_000_000.0
        self.store = jobs.JobStore(conn, clock=lambda: self.now)
        self.user = replace(ADMIN, collections=('alpha', 'beta'), pools=('first',))
        self.keys = FakeKeys([self.user])
        self.service = api.WorkbenchService(data)
        self.addCleanup(self.service._progress_version.close)
        self.client = apiv1.ApiV1(self.service, self.keys)

    def submit(self, collection, pool=None, kind='check'):
        self.now += 1.0
        filters = {} if pool is None else {'pool_id': pool}
        return self.store.submit(kind, jobs.Scope(collection, 'fixture', 1, filters=filters)).id

    def post(self, identifier, action, key):
        return self.client.handle(apiv1.Request(
            'POST', f'/v1/jobs/{identifier}/{action}', body=b'{}',
            headers={'Host': '127.0.0.1:8766', 'Content-Type': 'application/json',
                     'Authorization': 'Bearer ' + self.user.key_id, 'Idempotency-Key': key}))

    def test_collection_and_pool_scopes_filter_before_pagination(self):
        ids = [self.submit('alpha', 'first'), self.submit('alpha', 'second'),
               self.submit('beta'), self.submit('beta', 'second'), self.submit('alpha', kind='pool_recheck'),
               self.submit('hidden', 'first'), self.submit('beta', 'first', 'pool_recheck')]
        visible = {ids[0], ids[2], ids[6]}
        expected = [job.id for job in self.store.jobs() if job.id in visible]
        for mode in ('true', 'false'):
            rows = []
            cursor = ''
            for _ in range(3):
                response = get(self.client, '/v1/jobs', key=self.user.key_id,
                               query=f'compact={mode}&limit=2' + ('&cursor=' + cursor if cursor else ''))
                self.assertEqual(response.status_code, 200)
                page = response.json()
                self.assertEqual(page['total'], 3)
                rows.extend(row['id'] for row in page['items'])
                cursor = page.get('next_cursor')
                if not cursor:
                    break
            self.assertEqual(rows, expected)
        progress = get(self.client, '/v1/jobs/progress', query='ids=' + ','.join(ids), key=self.user.key_id).json()
        self.assertEqual([row['id'] for row in progress['items'] if row['status'] == 200], expected)
        for job in ids:
            response = get(self.client, '/v1/jobs/' + job, key=self.user.key_id, query='progress=true')
            self.assertEqual(response.status_code, 200 if job in visible else 404)

    def test_read_and_control_without_a_collection_filter_still_honor_the_pool(self):
        self.keys.principals[self.user.key_id] = replace(self.user, collections=())
        visible = self.submit('other', 'first')
        outside = self.submit('other', 'second')
        self.assertEqual(self.post(visible, 'pause', 'ok').status_code, 200)
        for suffix in ('', '/results', '/events'):
            response = get(self.client, '/v1/jobs/' + outside + suffix, key=self.user.key_id)
            self.assertEqual(response.status_code, 404, suffix)
        for action in ('cancel', 'pause', 'resume', 'retry'):
            self.assertEqual(self.post(outside, action, action).status_code, 404, action)
        self.assertEqual(self.store.job(outside).state, 'queued')

    def test_changed_scope_is_applied_to_the_cached_receipt(self):
        job = self.submit('alpha', 'first')
        self.assertEqual(self.post(job, 'pause', 'receipt').status_code, 200)
        self.keys.principals[self.user.key_id] = replace(self.user, pools=('second',))
        response = self.post(job, 'pause', 'receipt')
        self.assertEqual(response.status_code, 404)
        self.assertEqual(self.store.job(job).state, 'paused')
        self.keys.principals[self.user.key_id] = self.user
        self.assertEqual(self.post(job, 'pause', 'receipt').status_code, 200)
        self.assertEqual(self.post(job, 'resume', 'reopen').status_code, 200)

    def test_system_stream_contains_only_events_from_visible_jobs(self):
        first = self.submit('alpha', 'first')
        self.submit('alpha', 'second')
        self.submit('hidden', 'first')
        self.submit('beta', kind='pool_recheck')
        last = self.submit('beta')
        response = get(self.client, '/v1/events', key=self.user.key_id)
        self.assertEqual(response.status_code, 200)
        frames = ''.join(response.stream)
        self.assertIn(first, frames)
        self.assertIn(last, frames)
        for job in self.store.jobs():
            if job.id not in (first, last):
                self.assertNotIn(job.id, frames)

    def test_legacy_or_invalid_bindings_are_consistent(self):
        for pool in (None, 42, False, ['first']):
            identifier = self.submit('alpha', pool, 'pool_recheck')
            with self.subTest(pool=pool):
                self.assertEqual(self.post(identifier, 'cancel', 'approval').status_code, 404)
        self.assertEqual(self.store.count_jobs(pool_ids=['first']), 0)
        self.assertEqual(self.store.job_summaries(pool_ids=['first']), [])
        self.assertEqual(len(self.store.jobs()), 4)

    def test_equal_timestamps_order_by_id(self):
        def submit_same(collection, pool=None, kind='check'):
            filters = {} if pool is None else {'pool_id': pool}
            return self.store.submit(kind, jobs.Scope(collection, 'fixture', 1, filters=filters)).id

        ids = [submit_same('alpha', 'first'), submit_same('alpha', 'second'),
               submit_same('beta'), submit_same('beta', 'first', 'pool_recheck'),
               submit_same('hidden', 'first')]
        self.assertEqual(len({job.created_at for job in self.store.jobs()}), 1)
        visible = {ids[0], ids[2], ids[3]}
        expected = sorted(visible)
        self.assertEqual([job.id for job in self.store.jobs(collection_ids=('alpha', 'beta'), pool_ids=('first',))],
                         expected)
        self.assertEqual([job.id for job in self.store.jobs(collection_ids=('alpha', 'beta'), pool_ids=('first',),
                                                            newest_first=True)],
                         list(reversed(expected)))
        for mode in ('true', 'false'):
            rows = []
            cursor = ''
            for _ in range(3):
                response = get(self.client, '/v1/jobs', key=self.user.key_id,
                               query=f'compact={mode}&limit=2' + ('&cursor=' + cursor if cursor else ''))
                self.assertEqual(response.status_code, 200)
                page = response.json()
                self.assertEqual(page['total'], 3)
                rows.extend(row['id'] for row in page['items'])
                cursor = page.get('next_cursor')
                if not cursor:
                    break
            self.assertEqual(rows, expected)
