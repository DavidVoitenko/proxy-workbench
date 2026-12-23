"""Exact queue counts with and without other jobs sharing the item table."""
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


class ProgressCounts(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.conn, _ = db.open_db(self.home / db.DB_FILENAME)
        self.enterContext(closing(self.conn))
        self.store = jobs.JobStore(self.conn)
        self.scope = jobs.Scope(db.PUBLIC_COLLECTION_ID, 'fixture', 1)

    def start(self, size):
        job = self.store.create_job('check', self.scope, (jobs.QueueItem(f'item-{i}') for i in range(size)),
                                    job_id='job-middle')
        self.store.queue(job.id)
        return self.store.start(job.id)

    def assert_counts(self, job):
        view = self.store.queue_progress(job)
        expected = dict.fromkeys(jobs.ITEM_STATES, 0)
        expected.update(self.conn.execute('SELECT state, count(*) FROM job_item WHERE job_id=? GROUP BY state',
                                          (job.id,)))
        self.assertEqual(view['by_state'], expected)
        self.assertEqual(view['total'], sum(expected.values()))
        self.assertEqual(view['finished'], sum(expected[state] for state in jobs.TERMINAL_ITEM_STATES))
        self.assertEqual(view['unfinished'], view['total'] - view['finished'])
        return view

    def test_single_queue_counts_skip_the_common_range_without_timing_thresholds(self):
        job = self.start(12000)
        for state in ('pending', 'done'):
            if state == 'done':
                self.conn.execute("UPDATE job_item SET state='done'")
                job = self.store.finish(job.id)
            ticks = []
            self.conn.set_progress_handler(lambda: ticks.append(1), 100)
            try:
                view = self.store.queue_progress(job)
            finally:
                self.conn.set_progress_handler(None, 0)
            self.assertEqual((view['total'], view['by_state'][state]), (12000, 12000))
            # Even just one VM step per item would require 120 callbacks.
            self.assertLess(len(ticks), 50)
            self.assert_counts(job)

    def test_legacy_and_null_states_count_once_on_both_sides_of_a_rollback(self):
        job = self.start(40)
        self.conn.execute('BEGIN')
        states = ['done', 'legacy', None, '', 'pending', 'failed', 'legacy', 'unreachable', 'probing']
        self.conn.executemany('UPDATE job_item SET state=? WHERE job_id=? AND item_id=?',
                              [(value, job.id, f'item-{i}') for i, value in enumerate(states)])
        current = self.assert_counts(job)
        self.assertEqual(current['finished'], 3)
        self.conn.rollback()
        restored = self.assert_counts(job)
        self.assertEqual(restored['finished'], 0)
        self.assertEqual(restored['last_seq'], current['last_seq'])

    def test_either_neighbour_disables_the_whole_table_count(self):
        job = self.start(40)
        self.store.claim(job.id, item_id='item-0')
        expected = self.assert_counts(job)
        for neighbour in ('job-a', 'job-z'):
            self.conn.execute('BEGIN')
            other = self.store.create_job('check', jobs.Scope('unrelated', 'fixture', 1),
                                          [jobs.QueueItem('other')], job_id=neighbour)
            self.assertEqual(self.assert_counts(job), expected)
            self.assertEqual(self.assert_counts(other)['total'], 1)
            self.conn.rollback()

    def test_commit_during_count_preserves_the_api_snapshot_until_next_poll(self):
        job = self.start(2000)
        service = api.WorkbenchService(self.home)
        client = apiv1.ApiV1(service, FakeKeys([ADMIN]))
        original = service.connection
        self.store.save_checkpoint(job.id, 'execution', dict(queue_seq=self.store.last_seq(job.id), requests=1),
                                   emit=False)
        self.conn.execute('BEGIN IMMEDIATE')
        self.store.finish_scan_batch(job.id, [('item-0', 'done', 'observation', None)])
        self.store.pause(job.id)
        self.store.save_checkpoint(job.id, 'execution', dict(requests=2), emit=False)
        self.store.submit('check', self.scope, [jobs.QueueItem('another')])

        def reader():
            conn = original()
            counting = False

            def trace(statement):
                nonlocal counting
                counting = 'FROM job_item' in statement

            def commit():
                if counting and self.conn.in_transaction:
                    self.conn.commit()

            conn.set_trace_callback(trace)
            conn.set_progress_handler(commit, 10)
            return conn

        def poll():
            reply = get(client, '/v1/jobs/' + job.id, key=ADMIN.key_id, query='progress=true')
            self.assertEqual(reply.status_code, 200)
            state = reply.json()
            self.assertEqual(state['progress']['total'], 2000)
            return state['state'], state['progress']['finished'], state['requests']

        with patch.object(service, 'connection', reader):
            self.assertEqual(poll(), ('running', 0, 1))
        self.assertFalse(self.conn.in_transaction)
        self.assertEqual(poll(), ('paused', 1, 2))
