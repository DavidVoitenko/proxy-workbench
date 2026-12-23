"""One queue cap covers the initial sweep, late membership and a recovered batch."""
import unittest
from unittest.mock import patch

from proxy_workbench.base.storage import db
from proxy_workbench.proxies.jobs import store as jobs
from tests.proxies.checks import test_api_run_overlap as fixture


class RunBatchLimit(unittest.TestCase):
    def setUp(self):
        case = self.case = fixture.ApiRunOverlapTests()
        self.addCleanup(case.doCleanups)
        case.setUp()
        case.rows[fixture.SLOW] = [fixture.C, fixture.A, 'https://192.0.2.4:443', fixture.B, fixture.B]
        self.submitted = []
        append = jobs.JobStore.append_run_batch

        def record(store, job, items, **kwargs):
            batch = list(items)
            self.submitted.extend(item.item_id for item in batch)
            return append(store, job, batch, **kwargs)

        self.enterContext(patch.object(jobs.JobStore, 'append_run_batch', record))

    def test_full_queue_keeps_collecting_without_building_more_check_items(self):
        case = self.case
        case.submit(protocol='http', budget={'max_items': 1})
        final = case.execute()
        case.assert_checked(final, fixture.A)
        self.assertEqual(self.submitted, [db.endpoint_id(fixture.A)])
        self.assertEqual((final['collect']['added'], final['collect']['requests']), (4, 2))

    def test_late_batch_admits_only_the_remaining_canonical_prefix(self):
        case = self.case
        case.submit(protocol='http', budget={'max_items': 2})
        final = case.execute()
        case.assert_checked(final, fixture.A, fixture.B)
        self.assertEqual(self.submitted, [db.endpoint_id(url) for url in (fixture.A, fixture.B)])

    def test_failed_late_append_recounts_committed_queue_without_reopening_either_feed(self):
        case = self.case
        case.submit(protocol='http', budget={'max_items': 2})
        case.conn.execute("""CREATE TRIGGER lose_append BEFORE INSERT ON job_item
            WHEN (SELECT count(*) FROM job_item)=1
            BEGIN SELECT RAISE(ROLLBACK, 'interrupted admission'); END""")
        paused = case.execute('paused')
        self.assertEqual((paused['progress']['finished'], paused['progress']['total']), (1, 1))
        self.assertEqual((paused['collect']['added'], paused['collect']['requests']), (4, 2))
        case.conn.execute('DROP TRIGGER lose_append')
        self.submitted.clear()
        case.post(case.path + '/resume')
        final = case.execute()
        case.assert_checked(final, fixture.A, fixture.B)
        self.assertEqual(self.submitted, [db.endpoint_id(fixture.B)])
        self.assertCountEqual(case.reads, [fixture.FAST, fixture.SLOW])
        self.assertEqual((final['sources_reused'], final['pending']), (2, 0))
