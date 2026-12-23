"""A progress poll reads the queue counts and the event position in one statement."""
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


class ProgressReadCost(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.conn, _ = db.open_db(home / db.DB_FILENAME)
        self.enterContext(closing(self.conn))
        self.store = jobs.JobStore(self.conn, clock=lambda: 12345.)
        self.scope = jobs.Scope(db.PUBLIC_COLLECTION_ID, 'fixture', 1)
        self.service = api.WorkbenchService(home)
        self.addCleanup(self.service._progress_version.close)
        self.api = apiv1.ApiV1(self.service, FakeKeys([ADMIN]))
        self.sql = []
        original = self.service.connection

        def reader():
            conn = original()
            conn.set_trace_callback(lambda sql: self.sql.append(' '.join(sql.upper().split())))
            return conn

        self.enterContext(patch.object(self.service, 'connection', reader))

    def job(self, size, done, *, finish=False):
        job = self.store.submit('recheck', self.scope, [jobs.QueueItem(f'item-{i}') for i in range(size)])
        self.store.start(job.id)
        if done:
            self.store.finish_scan_batch(job.id, [(f'item-{i}', 'done' if i % 3 else 'unreachable',
                                                   f'observation-{i}', None) for i in range(done)])
        self.store.save_checkpoint(job.id, 'execution', dict(requests=done, checked=done,
                                                             queue_seq=self.store.last_seq(job.id)), emit=False)
        if finish:
            self.store.finish(job.id)
        return self.store.job(job.id)

    def direct(self, job_id):
        counts = {state: 0 for state in jobs.ITEM_STATES}
        for state, count in self.conn.execute(
                'SELECT state, count(*) FROM job_item WHERE job_id=? GROUP BY state', (job_id,)):
            counts[state] = count
        total = sum(counts.values())
        finished = sum(counts[state] for state in jobs.TERMINAL_ITEM_STATES)
        return dict(total=total, finished=finished, unfinished=total - finished, by_state=counts,
                    last_seq=self.store.last_seq(job_id))

    def test_poll_reads_event_position_with_the_counts(self):
        for size in (5, 0):
            self.job(size, 3 if size else 0, finish=True)
        job = self.job(40, 7)
        self.sql.clear()
        reply = get(self.api, '/v1/jobs/' + job.id, key=ADMIN.key_id, query='progress=true')
        self.assertEqual(reply.status_code, 200)
        view = reply.json()
        self.assertEqual(view['progress'], self.direct(job.id))
        self.assertEqual(view['sampled_at'], 12345.)
        queue = [sql for sql in self.sql if ('JOB_EVENT' in sql or 'JOB_ITEM' in sql)
                 and not sql.startswith('PRAGMA')]
        self.assertEqual(len(queue), 1, queue)
        self.assertIn('JOB_EVENT', queue[0])
        self.assertIn('JOB_ITEM', queue[0])
        # BEGIN, table probe, job row, index probe, counts with last_seq, checkpoint.
        self.assertEqual(len(self.sql), 6, self.sql)

    def test_counts_and_position_match_direct_reads_on_every_path(self):
        alone = self.job(9, 4, finish=True)
        cases = [alone]
        # Only one job exists: the indexed statement derives the common state
        # from the whole-table count.
        self.assertEqual(self.store.queue_progress(alone), self.direct(alone.id))
        cases += [self.job(12, 12, finish=True), self.job(0, 0, finish=True)]
        silent = self.job(6, 2, finish=True)
        with self.conn:
            self.conn.execute('DELETE FROM job_event WHERE job_id=?', (silent.id,))
        cases += [silent, self.job(30, 11)]
        self.assertEqual(self.store.last_seq(silent.id), 0)
        expected = [self.direct(job.id) for job in cases]
        self.assertEqual([self.store.queue_progress(job) for job in cases], expected)
        with self.conn:
            self.conn.execute('DROP INDEX job_item_state')
        # A legacy store without the covering index keeps its separate seek.
        self.assertEqual([self.store.queue_progress(job) for job in cases], expected)
        progress = self.store.progress(cases[-1].id)
        self.assertEqual((progress.total, progress.finished, progress.last_seq),
                         (expected[-1]['total'], expected[-1]['finished'], expected[-1]['last_seq']))


if __name__ == '__main__':
    unittest.main()
