"""Public progress and operator summaries use the committed SQLite snapshot."""
from contextlib import closing
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench.web.api import server as api, v1 as apiv1
from proxy_workbench.base.storage import db
from proxy_workbench.proxies.jobs import store as jobs
from tests.support.offline_guard import offline_network
from tests.web.api.test_apiv1_service import ADMIN, FakeKeys, get


SUMMARY_KEYS = {'id', 'kind', 'state', 'stream', 'profile_id', 'profile_revision',
                'collection_id', 'created_at', 'started_at', 'finished_at'}


class ProgressCost(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.conn, _ = db.open_db(home / db.DB_FILENAME)
        self.enterContext(closing(self.conn))
        self.store = jobs.JobStore(self.conn, clock=lambda: 12345.)
        self.service = api.WorkbenchService(home)
        self.addCleanup(self.service._progress_version.close)
        other = apiv1.Principal('other', collections=('elsewhere',), permissions=ADMIN.permissions)
        self.api = apiv1.ApiV1(self.service, FakeKeys([ADMIN, other]))
        self.scope = jobs.Scope(db.PUBLIC_COLLECTION_ID, 'fixture', 1, filters={'check_as_collected': True})
        self.sql = []
        self.before_checkpoint = None
        original = self.service.connection

        def trace(sql):
            sql = ' '.join(sql.upper().split())
            self.sql.append(sql)
            if self.before_checkpoint and 'CHECKPOINT' in sql:
                callback, self.before_checkpoint = self.before_checkpoint, None
                callback()

        def reader():
            conn = original()
            conn.set_trace_callback(trace)
            return conn

        self.enterContext(patch.object(self.service, 'connection', reader))

    def running(self, size):
        job = self.store.submit('run', self.scope)
        self.job = job.id
        self.store.start(job.id)
        self.store.freeze_run_queue(job.id, dict(added=size, requests=2, completed_feeds=['private-marker']),
                                    lambda: (jobs.QueueItem(f'item-{i}') for i in range(size)))
        self.save_cost(0)

    def save_cost(self, finished):
        self.store.save_checkpoint(self.job, 'execution', dict(
            requests=finished + 1, checked=finished, queue_seq=self.store.last_seq(self.job)), emit=False)

    def poll(self):
        reply = get(self.api, '/v1/jobs/' + self.job, key=ADMIN.key_id, query='progress=true')
        self.assertEqual(reply.status_code, 200)
        self.assertNotIn('private-marker', str(reply.json()))
        return reply.json()

    def test_large_running_queue_decodes_the_authorized_job_once(self):
        self.running(20000)
        with patch.object(jobs.Scope, 'from_json', wraps=jobs.Scope.from_json) as decode:
            view = self.poll()
        self.assertEqual(view['progress']['total'], 20000)
        self.assertEqual((view['collect']['added'], view['requests']), (20000, 1))
        self.assertEqual(decode.call_count, 1)
        self.assertEqual(sum('SCOPE_JSON' in query for query in self.sql), 1)
        self.assertEqual(sum('CHECKPOINT' in query for query in self.sql), 2)
        self.sql.clear()
        denied = get(self.api, '/v1/jobs/' + self.job, key='other', query='progress=true')
        self.assertEqual(denied.status_code, 404)
        self.assertFalse(any('JOB_ITEM' in s or 'CHECKPOINT' in s for s in self.sql))

    def test_pause_committed_between_progress_and_checkpoint_appears_only_on_next_poll(self):
        self.running(64)
        self.conn.execute('BEGIN IMMEDIATE')
        self.store.finish_scan_batch(self.job, [('item-0', 'done', 'fixture-observation', None)])
        self.store.pause(self.job)
        self.save_cost(1)
        self.before_checkpoint = self.conn.commit
        running = self.poll()
        self.assertFalse(self.conn.in_transaction)
        self.assertEqual((running['state'], running['progress']['finished'], running['requests']), ('running', 0, 1))
        paused = self.poll()
        self.assertEqual((paused['state'], paused['progress']['finished'], paused['requests']), ('paused', 1, 2))
        self.assertGreater(paused['progress']['last_seq'], running['progress']['last_seq'])
        self.store.resume(self.job)
        self.store.start(self.job)
        self.assertNotIn('requests', self.poll())
        self.save_cost(1)
        self.assertEqual(self.poll()['requests'], 2)

    def test_absent_checkpoint_is_distinct_from_unknown_job_even_for_orphan_rows(self):
        job = self.store.submit('check', self.scope)
        self.assertIsNone(self.store.checkpoint(job.id, 'execution'))
        self.conn.execute("INSERT INTO checkpoint(job_id,name,state_json) VALUES ('missing','execution','{}')")
        for identifier in ('missing', 'other'):
            with self.assertRaises(jobs.JobNotFound):
                self.store.checkpoint(identifier, 'execution')
        with self.assertRaises(jobs.Validation):
            self.store.checkpoint('', 'execution')

    def test_summaries_match_scoped_pages_without_loading_private_columns(self):
        with self.conn:
            self.conn.execute('BEGIN')
            for i in range(55):
                group = 'a' if i % 2 else 'b'
                scope = jobs.Scope(group, 'fixture', 2, filters={'note': 'private-marker'})
                job = self.store.create_job('run', scope, job_id=f'job-{54-i:02d}', idempotency_key=f'private-{i}')
                self.store.queue(job.id)
                if i == 0:
                    self.store.start(job.id)
                    self.store.cancel(job.id)
        self.assertEqual(len(self.store.job_summaries()), 50)
        for groups, limit, offset in ((None, 3, 1), ([], 5, 0), (['b'], 6, 2), (['b', 'a'], None, 50),
                                      (['missing'], 10, 0), (['a'], 3, -1), (['a'], 0, 0)):
            options = dict(collection_ids=groups, limit=limit, offset=offset)
            expected = [{k: v for k, v in job.to_json().items() if k in SUMMARY_KEYS}
                        for job in self.store.jobs(**options)]
            statements = []
            self.conn.set_trace_callback(statements.append)
            try:
                rows = self.store.job_summaries(**options)
            finally:
                self.conn.set_trace_callback(None)
            self.assertEqual(rows, expected)
            self.assertEqual(len(statements), 0 if groups == [] else 1)
            for column in ('scope_json', 'idempotency_key', 'input_digest', '*'):
                self.assertNotIn(column, ' '.join(statements).lower())
            self.assertNotIn('private-', str(rows))
