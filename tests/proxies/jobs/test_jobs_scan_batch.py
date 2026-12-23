"""Atomic scan results must have the same item and event history as individual calls."""
import sqlite3

from proxy_workbench.proxies.jobs import store as jobs
from tests.proxies.jobs.test_jobs_support import JobFixture


BATCH = [('c', 'done', 'obs-c', None),
         ('a', 'unreachable', 'obs-a', 'UNREACHABLE'),
         ('b', 'partial', None, None)]


class ScanBatchTests(JobFixture):
    def snapshot(self, job_id):
        return (self.store.items(job_id), self.store.progress(job_id).to_json(),
                [event.to_json() for event in self.store.events(job_id)])

    def test_batch_matches_individual_calls_in_input_order_after_resume(self):
        job = self.submit(items=[jobs.QueueItem('endpoint-a', item_id='a', access_id='acc', access_revision=3),
                                 *self.items('b', 'c', 'untouched')])
        self.store.start(job.id)
        self.store.claim(job.id, item_id='b')
        self.store.record_observation(job.id, 'b', 'obs-before-pause')
        self.store.pause(job.id)
        self.store.resume(job.id)
        self.store.start(job.id)
        self.store.mark_prefiltered(job.id, 'a')

        # Use the same job, sequence prefix and clock for both paths.
        self.conn.execute('SAVEPOINT reference')
        for item, state, observation, code in BATCH:
            self.store.claim(job.id, item_id=item)
            if observation is not None:
                self.store.record_observation(job.id, item, observation)
            self.store.finish_item(job.id, item, state, observation_id=observation, error_code=code,
                                   verdict={'reused': True} if state == 'partial' else {})
        expected = self.snapshot(job.id)
        self.conn.execute('ROLLBACK TO reference')
        self.conn.execute('RELEASE reference')

        self.assertIsNone(self.store.finish_scan_batch(job.id, BATCH))
        self.assertEqual(self.snapshot(job.id), expected)

    def test_refusals_leave_items_and_event_stream_untouched(self):
        job = self.submit('a', 'b', 'c')

        def reject(error, batch):
            before = self.snapshot(job.id)
            with self.assertRaises(error):
                self.store.finish_scan_batch(job.id, batch)
            self.assertEqual(self.snapshot(job.id), before)

        reject(jobs.StateConflict, BATCH)
        self.store.start(job.id)
        before = self.snapshot(job.id)
        self.assertIsNone(self.store.finish_scan_batch(job.id, []))
        self.assertEqual(self.snapshot(job.id), before)
        for invalid in (BATCH[0], ('a', 'done'), ('', 'partial', None, None), ('a', 'done', None, None),
                        ('a', 'unreachable', ' ', 'UNREACHABLE'), ('a', 'blocked', 'obs', None),
                        ('a', 'partial', 'obs', None), ('a', 'partial', None, 'UNREACHABLE'),
                        ('a', 'done', 'obs', 42), ('a', 'done', 'x' * 257, None),
                        ('a', 'unreachable', 'obs', 'x' * 65)):
            with self.subTest(invalid=invalid):
                reject(jobs.Validation, [BATCH[0], invalid])
        other = self.submit('other-job-only')
        reject(jobs.ItemNotFound, [BATCH[0], ('other-job-only', 'partial', None, None)])
        self.assertEqual(self.store.unfinished(other.id), 1)
        self.store.claim(job.id, item_id='a')
        reject(jobs.StateConflict, BATCH)
        self.store.pause(job.id)
        reject(jobs.StateConflict, BATCH)
        self.store.resume(job.id)
        self.store.start(job.id)
        self.store.finish_scan_batch(job.id, [BATCH[1]])
        reject(jobs.StateConflict, BATCH)
        reject(jobs.StateConflict, [BATCH[1]])

    def test_event_failure_rolls_back_only_the_batch_and_retry_has_no_sequence_gap(self):
        job = self.submit('a', 'b', 'c')
        self.store.start(job.id)
        self.store.mark_prefiltered(job.id, 'c')
        original = self.snapshot(job.id)
        self.conn.execute("""
            CREATE TEMP TRIGGER fail_second_verdict BEFORE INSERT ON job_event
            WHEN NEW.type='item.verdict' AND json_extract(NEW.data_json, '$.item_id')='a'
            BEGIN SELECT RAISE(ABORT, 'synthetic write failure'); END
        """)
        with self.assertRaisesRegex(sqlite3.Error, 'synthetic write failure'):
            self.store.finish_scan_batch(job.id, BATCH)
        self.assertFalse(self.conn.in_transaction)
        self.assertEqual(self.snapshot(job.id), original)

        self.conn.execute('SAVEPOINT scanner')
        self.store.emit(job.id, 'job.progress', data={'step': 1})
        before = self.snapshot(job.id)
        with self.assertRaisesRegex(sqlite3.Error, 'synthetic write failure'):
            self.store.finish_scan_batch(job.id, BATCH)
        self.assertTrue(self.conn.in_transaction)
        self.assertEqual(self.snapshot(job.id), before)
        self.conn.execute('DROP TRIGGER fail_second_verdict')
        self.store.finish_scan_batch(job.id, BATCH)
        self.assertEqual(self.store.unfinished(job.id), 0)
        self.conn.execute('ROLLBACK TO scanner')
        self.conn.execute('RELEASE scanner')
        self.assertEqual(self.snapshot(job.id), original)
        self.conn.execute('DROP TRIGGER fail_second_verdict')
        self.store.finish_scan_batch(job.id, BATCH)
        events = self.store.events(job.id)
        self.assertEqual([event.seq for event in events], list(range(1, len(events) + 1)))
        self.assertEqual(len(events), len(original[2]) + 5)

    def test_full_batch_uses_one_transaction_and_bounded_reads(self):
        batch = [(f'ep-{i}', 'done', f'obs-{i}', None) for i in range(129)]
        job = self.submit(*(item[0] for item in batch))
        self.store.start(job.id)
        before = self.snapshot(job.id)
        with self.assertRaises(jobs.Validation):
            self.store.finish_scan_batch(job.id, batch)
        self.assertEqual(self.snapshot(job.id), before)
        statements = []
        self.conn.set_trace_callback(lambda sql: statements.append(sql.strip().upper()))
        try:
            self.store.finish_scan_batch(job.id, batch[:128])
        finally:
            self.conn.set_trace_callback(None)
        self.assertEqual(sum(sql.startswith('BEGIN') for sql in statements), 1)
        self.assertEqual(statements.count('COMMIT'), 1)
        self.assertLess(sum(sql.startswith(('SELECT', 'WITH')) for sql in statements), 16)
        self.assertEqual(self.store.unfinished(job.id), 1)
        events = self.store.events(job.id, after_seq=before[1]['last_seq'])
        self.assertEqual([(event.item_id, event.type) for event in events],
                         [(item[0], kind) for item in batch[:128] for kind in ('item.observation', 'item.verdict')])
