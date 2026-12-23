"""A resume reports all unfinished entries without rewriting pending rows."""
from proxy_workbench.proxies.jobs import store as jobs
from tests.proxies.jobs.test_jobs_support import JobFixture


class ResumeQueue(JobFixture):
    def setUp(self):
        super().setUp()
        self.conn.execute("""CREATE TEMP TRIGGER no_redundant_state_update
            BEFORE UPDATE OF state ON job_item WHEN old.state='pending' AND new.state='pending'
            BEGIN SELECT RAISE(ABORT,'rewrote a pending row'); END""")

    def summaries(self, job):
        return [event.data['requeued'] for event in self.store.events(job) if 'requeued' in event.data]

    def test_large_pause_and_recovery_do_not_change_claim_order_or_observations(self):
        ids = [f'ep-{i}' for i in reversed(range(2600))]
        job = self.submit(*ids).id
        other = self.submit('ep-1').id
        self.store.start(job)
        self.work(job, {ids[0]: 'done'})
        self.store.mark_prefiltered(job, ids[1])
        self.store.claim(job, item_id=ids[2])
        self.store.record_observation(job, ids[2], 'partial-observation')
        self.clock.advance(600)
        recovery = self.store.recover(heartbeat_timeout_s=60)
        self.assertEqual(recovery.requeued_items, len(ids))  # includes the other job's one item
        self.assertEqual(recovery.observations_kept, 2)
        self.assertEqual(self.store.item(job, ids[2]).observation_id, 'partial-observation')
        self.assertEqual(self.store.item(job, ids[2]).state, 'pending')
        self.assertEqual(self.store.item(job, ids[1]).state, 'pending')
        self.assertEqual(self.summaries(other), [jobs._summarize_ids(['ep-1'])])
        self.store.resume(job)
        self.store.pause(job)
        self.store.resume(job)
        self.assertEqual(self.summaries(job), [jobs._summarize_ids(ids[1:])] * 4)
        self.store.start(job)
        self.assertEqual(self.store.claim(job).item_id, ids[1])
        self.assertEqual(self.store.item(job, ids[0]).state, 'done')

    def test_summary_boundaries_on_database_without_state_index(self):
        self.conn.execute('DROP INDEX IF EXISTS job_item_state')
        for length in (0, 1, 50, 51, 1023, 1024):
            with self.subTest(length=length):
                ids = [f'ep-{i}' for i in reversed(range(length))]
                job = self.submit(*ids).id
                self.store.pause(job)
                self.store.resume(job)
                self.assertEqual(self.summaries(job), [jobs._summarize_ids(ids)] * 2)
