"""Incremental API runs admit batches only within their pinned public scope."""
from dataclasses import replace
import sqlite3

from proxy_workbench.base.storage import db
from proxy_workbench.proxies.jobs import store as jobs
from tests.proxies.jobs.test_jobs_support import JobFixture
from tests.support.workbench_support import store_profile


class RunQueue(JobFixture):
    def setUp(self):
        super().setUp()
        self.group = db.create_collection(self.conn, 'Selected')
        store_profile(self.conn, 'legacy', {})
        self.scope_id = jobs.Scope(self.group, 'legacy', 1, filters={'check_as_collected': True})
        self.a, self.b, self.c, self.d = [self.member(i) for i in range(4)]

    def member(self, index, group=None):
        endpoint = db.upsert_endpoint(self.conn, f'http://item-{index}.invalid:8080')
        db.add_member(self.conn, group or self.group, endpoint)
        return jobs.QueueItem(endpoint, access_id=db.PUBLIC_ACCESS_ID, access_revision=1)

    def running(self, *, kind='run', **scope):
        job = self.store.submit(kind, replace(self.scope_id, **scope))
        return self.store.start(job.id).id

    def ids(self, job):
        return [item.item_id for item in self.store.items(job)]

    def test_duplicates_finished_observations_and_cursors_survive_resume_and_seal(self):
        job = self.running()
        saved = dict(added=3, requests=4, seconds=.3, completed_feeds=['a' * 64],
                     budget_remaining=dict(requests=1))
        self.store.save_checkpoint(job, 'collection', saved)
        digest = self.store.job(job).input_digest
        a, b, c = self.a, self.b, self.c
        self.assertEqual(self.store.append_run_batch(job, iter([b, a, b])), [b, a])
        self.assertEqual(self.store.checkpoint(job, 'collection')['state'], saved)
        self.work(job, {b.item_id: 'done'})
        self.store.pause(job)
        with self.assertRaises(jobs.StateConflict):
            self.store.append_run_batch(job, [c])
        self.store.resume(job)
        self.store.start(job)
        store = jobs.JobStore(self.conn)
        self.assertEqual(store.append_run_batch(job, [a, b, c, c], seal=True), [c])
        self.assertEqual(self.ids(job), [b.item_id, a.item_id, c.item_id])
        self.assertEqual(store.item(job, b.item_id).observation_id, 'obs-' + b.item_id)
        self.assertEqual(store.checkpoint(job, 'collection')['state'], dict(saved, queue_ready=True))
        before = store.last_seq(job)
        self.assertEqual(store.append_run_batch(job, [a, c], seal=True), [])
        with self.assertRaises(jobs.StateConflict):
            store.append_run_batch(job, [self.d])
        self.assertEqual(store.last_seq(job), before)
        self.assertEqual(store.job(job).input_digest, digest)
        self.assertEqual(len(store.jobs()), 1)

    def test_only_running_opted_in_api_runs_have_a_worker_append_path(self):
        for kind, flags in [('run', {}), ('run', {'check_as_collected': 1}),
                            ('run', {'check_as_collected': True, 'cli_run': ''}),
                            ('check', {'check_as_collected': True})]:
            with self.subTest(kind=kind, filters=flags):
                job = self.running(kind=kind, filters=flags)
                with self.assertRaises(jobs.StateConflict):
                    self.store.append_run_batch(job, [self.a], seal=True)
                self.assertEqual(self.ids(job), [])
                self.store.cancel(job)
        job = self.store.submit('run', self.scope_id).id
        with self.assertRaises(jobs.StateConflict):
            self.store.append_run_batch(job, [self.a])
        self.store.start(job)
        with self.assertRaises(jobs.StateConflict):
            self.store.enqueue(job, [self.a])
        self.assertEqual(self.store.append_run_batch(job, [], seal=True), [])
        self.assertTrue(self.store.checkpoint(job, 'collection')['state']['queue_ready'])
        with self.assertRaises(jobs.StateConflict):
            self.store.append_run_batch(job, [self.a])
        self.store.cancel(job)
        with self.assertRaises(jobs.StateConflict):
            self.store.append_run_batch(job, [])

    def test_rejects_foreign_members_private_access_aliases_and_removed_members(self):
        job = self.running()
        foreign = self.member(5, db.PUBLIC_COLLECTION_ID)
        db.remove_member(self.conn, self.group, self.b.endpoint_id)
        for invalid in [foreign, self.b, replace(self.a, access_id='private'),
                        replace(self.a, access_revision=2), replace(self.a, item_id='alias'), object()]:
            with self.subTest(item=invalid), self.assertRaises(jobs.Validation):
                self.store.append_run_batch(job, [self.a, invalid], seal=True)
        self.assertEqual(self.ids(job), [])
        self.assertIsNone(self.store.checkpoint(job, 'collection'))

    def test_checks_active_named_revision_without_falling_back_to_another_profile(self):
        store_profile(self.conn, 'legacy@1', {}, revision=1)
        store_profile(self.conn, 'legacy@2', {}, revision=2)
        job = self.running()
        self.assertEqual(self.store.append_run_batch(job, [self.a]), [self.a])
        self.conn.execute("UPDATE profiles SET archived_at=1 WHERE id='legacy@1'")
        with self.assertRaises(jobs.Validation):
            self.store.append_run_batch(job, [self.b])
        self.conn.execute("UPDATE profiles SET archived_at=NULL, revision=2 WHERE id='legacy@1'")
        with self.assertRaises(jobs.Validation):
            self.store.append_run_batch(job, [self.b])
        self.conn.execute("UPDATE profiles SET revision=1 WHERE id='legacy@1'")
        self.conn.execute("UPDATE collections SET archived_at=1 WHERE id=?", (self.group,))
        with self.assertRaises(jobs.Validation):
            self.store.append_run_batch(job, [], seal=True)
        self.assertEqual(self.ids(job), [self.a.item_id])

    def test_item_cap_truncates_after_deduplication_and_store_limit_is_cumulative(self):
        job = self.running(budgets={'max_items': 3})
        self.store.append_run_batch(job, [self.b])
        store = jobs.JobStore(self.conn, max_queue_items=2)
        with self.assertRaises(jobs.QueueLimit):
            store.append_run_batch(job, [self.b, self.a, self.c], seal=True)
        self.assertEqual(self.ids(job), [self.b.item_id])
        self.assertIsNone(self.store.checkpoint(job, 'collection'))
        items = [self.a, self.a, self.b, self.c, self.d]
        self.assertEqual(self.store.append_run_batch(job, items), [self.a, self.c])
        self.assertEqual(self.store.append_run_batch(job, [self.d], seal=True), [])
        self.assertEqual(self.store.progress(job).total, 3)
        with self.assertRaises(jobs.StateConflict):
            self.store.append_run_batch(job, [self.d])

    def test_failed_seal_rolls_back_items_and_events_inside_the_callers_transaction(self):
        job = self.running()
        self.conn.execute('BEGIN')
        self.store.append_run_batch(job, [self.a])
        seq = self.store.last_seq(job)
        self.conn.execute("""
            CREATE TEMP TRIGGER fail_seal BEFORE INSERT ON checkpoint WHEN NEW.name='collection'
            BEGIN SELECT RAISE(ABORT, 'lost checkpoint'); END
        """)
        with self.assertRaisesRegex(sqlite3.IntegrityError, 'lost checkpoint'):
            self.store.append_run_batch(job, [self.b], seal=True)
        self.assertTrue(self.conn.in_transaction)
        self.assertEqual(self.ids(job), [self.a.item_id])
        self.assertEqual(self.store.last_seq(job), seq)
        self.assertIsNone(self.store.checkpoint(job, 'collection'))
        self.conn.rollback()
        self.assertEqual(self.ids(job), [])

    def test_silently_skipped_item_cannot_be_reported_or_sealed(self):
        job = self.running()
        self.conn.execute("""
            CREATE TEMP TRIGGER skip_item BEFORE INSERT ON job_item
            WHEN EXISTS(SELECT 1 FROM job_item)
            BEGIN SELECT RAISE(IGNORE); END
        """)
        with self.assertRaises(jobs.StateConflict):
            self.store.append_run_batch(job, [self.a, self.b], seal=True)
        self.assertEqual(self.ids(job), [])
        self.assertIsNone(self.store.checkpoint(job, 'collection'))

    def test_large_queue_uses_bounded_indexed_reads_and_keeps_input_order(self):
        job = self.running(budgets={'max_items': 3001})
        self.conn.execute('BEGIN')
        items = [self.member(i) for i in reversed(range(4, 3004))]
        self.conn.commit()
        self.conn.setlimit(sqlite3.SQLITE_LIMIT_VARIABLE_NUMBER, 100)
        self.conn.execute('PRAGMA reverse_unordered_selects=ON')
        reads = []
        self.conn.set_trace_callback(lambda q: reads.append(q) if q.startswith('SELECT') and 'job_item' in q else None)
        try:
            self.assertEqual(self.store.append_run_batch(job, iter(items + items[:200])), items)
            self.assertLess(len(reads), 40)
            reads.clear()
            self.assertEqual(self.store.append_run_batch(job, items[::500]), [])
            self.assertLessEqual(len(reads), 2)
            reads.clear()
            self.assertEqual(self.store.append_run_batch(job, [*items, self.a, self.b]), [self.a])
            self.assertLess(len(reads), 40)
        finally:
            self.conn.set_trace_callback(None)
        self.assertEqual(self.ids(job), [item.item_id for item in [*items, self.a]])
