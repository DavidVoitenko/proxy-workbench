"""Large local check queues keep their order, canonical identity and transaction boundaries."""
import hashlib
import json
import sqlite3

from proxy_workbench import jobs
from tests.test_jobs_support import JobFixture


def queue(size):
    return [jobs.QueueItem(f'endpoint-{i:05}', access_id='public', access_revision=1)
            for i in reversed(range(size))]


class QueueBatchTests(JobFixture):
    def test_digest_matches_the_whole_canonical_document_across_blocks(self):
        scope = jobs.Scope('list', 'profile', 2, filters={'nested': [{'name': 'café', 'port': 8080}]})
        items = queue(25000)
        items[0] = jobs.QueueItem('endpoint-1', item_id='custom "id"\n☃', access_id=None)
        items[1024] = jobs.QueueItem('endpoint-2', item_id='other\\id', access_id='Узел', access_revision=3)
        for size in (0, 1, 1023, 1024, 1025, 12000, 25000):
            with self.subTest(size=size):
                current = items[:size]
                document = ['recheck', scope.canonical(),
                            [[i.item_id, i.endpoint_id, i.access_id, i.access_revision] for i in current]]
                encoded = json.dumps(document, sort_keys=True, separators=(',', ':'), allow_nan=False)
                self.assertEqual(jobs._input_digest('recheck', scope, current),
                                 hashlib.sha256(encoded.encode('utf-8')).hexdigest())

    def test_submit_orders_items_in_bounded_inserts_and_replay_preserves_events(self):
        self.conn.setlimit(sqlite3.SQLITE_LIMIT_VARIABLE_NUMBER, 999)
        self.conn.execute('PRAGMA reverse_unordered_selects=ON')
        items = queue(12000)
        items[1000] = jobs.QueueItem('имя-\0-"λ"', access_id='public', access_revision=1)
        scope = self.scope()
        inserts = []
        self.conn.set_trace_callback(lambda sql: inserts.append(1) if 'INSERT INTO job_item' in sql else None)
        try:
            job = self.store.submit('check', scope, iter(items), idempotency_key='same')
        finally:
            self.conn.set_trace_callback(None)
        self.assertGreater(len(inserts), 0)
        self.assertLess(len(inserts), 32)
        self.assertEqual(job.state, 'queued')
        self.assertEqual([item.item_id for item in self.store.items(job.id)], [i.item_id for i in items])
        events = self.store.events(job.id)
        self.assertEqual([event.data['to'] for event in events], ['created', 'queued'])
        self.assertEqual(events[0].data['queued'], len(items))
        self.assertEqual(events[0].data['input_digest'], job.input_digest)
        self.assertEqual(self.store.submit('check', scope, items, idempotency_key='same'), job)
        with self.assertRaises(jobs.IdempotencyConflict):
            self.store.submit('check', scope, reversed(items), idempotency_key='same')
        self.assertEqual(self.store.events(job.id), events)
        self.store.start(job.id)
        self.assertEqual(self.store.claim(job.id).item_id, items[0].item_id)
        self.store.cancel(job.id)
        self.assertEqual(self.store.submit('check', scope, items, idempotency_key='same').state, 'cancelled')

    def test_mixed_items_keep_their_own_ids_and_access_revisions(self):
        items = queue(2200)
        items[-1] = jobs.QueueItem(items[0].endpoint_id, item_id='alternate', access_id='other', access_revision=4)
        items[1500] = jobs.QueueItem('without-access')
        job = self.store.submit('recheck', self.scope(), items)
        saved = self.store.items(job.id)
        self.assertEqual([(i.item_id, i.endpoint_id, i.access_id, i.access_revision) for i in saved],
                         [(i.item_id, i.endpoint_id, i.access_id, i.access_revision) for i in items])

    def test_duplicate_limit_and_failed_late_insert_rollback_only_the_batch(self):
        items = queue(2200)
        self.conn.setlimit(sqlite3.SQLITE_LIMIT_VARIABLE_NUMBER, 999)
        with self.assertRaises(jobs.Validation):
            self.store.submit('check', self.scope(), [*items, items[0]])
        with self.assertRaises(jobs.QueueLimit):
            jobs.JobStore(self.conn, max_queue_items=2199).submit('check', self.scope(), items)
        self.assertFalse(self.store.jobs())
        self.conn.execute('BEGIN')
        job = self.store.create_job('check', self.scope(), [items[-1]])
        before = self.store.events(job.id)
        with self.assertRaises(jobs.Validation):
            self.store.enqueue(job.id, iter(items))
        self.assertTrue(self.conn.in_transaction)
        self.assertEqual([item.item_id for item in self.store.items(job.id)], [items[-1].item_id])
        self.assertEqual(self.store.events(job.id), before)
        self.assertEqual(self.store.enqueue(job.id, items[:-1]), len(items) - 1)
        self.assertEqual(self.store.events(job.id)[-1].data['queued'], len(items) - 1)
        self.conn.rollback()
        self.assertFalse(self.store.jobs())

    def test_impossible_variable_limit_never_reports_an_empty_write_as_successful(self):
        job = self.store.create_job('check', self.scope())
        before = self.store.events(job.id)
        self.conn.setlimit(sqlite3.SQLITE_LIMIT_VARIABLE_NUMBER, 3)
        with self.assertRaises(sqlite3.OperationalError):
            self.store.enqueue(job.id, queue(1200))
        self.assertEqual(self.store.items(job.id), [])
        self.assertEqual(self.store.events(job.id), before)
