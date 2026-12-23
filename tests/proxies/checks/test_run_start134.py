"""Large first lists enter a durable search queue before the first probe."""
import asyncio
import unittest
from unittest.mock import patch

from proxy_workbench.base.storage import db
from proxy_workbench.proxies.jobs import store as jobs
from proxy_workbench.proxies.checks import engine as p
from tests.proxies.checks import test_api_run_overlap as fixture
from tests.support.workbench_support import add_candidate


class FirstQueue(unittest.TestCase):
    def setUp(self):
        case = self.case = fixture.ApiRunOverlapTests()
        self.addCleanup(case.doCleanups)
        case.setUp()
        add_candidate(case.conn, 'http://outside.invalid:80')
        case.conn.commit()
        self.addresses = [f'http://item{i:04}.invalid:8080' for i in range(2100)]
        case.rows[fixture.FAST] = [*reversed(self.addresses), *self.addresses[:32]]
        case.stall = True
        case.submit(want=1, budget={'max_requests': 10}, collect_budget={'max_requests': 3})

    def test_short_search_keeps_the_complete_ordered_queue_and_avoids_per_item_allocations(self):
        case = self.case
        with patch.object(jobs, 'QueueItem', side_effect=AssertionError('unexpected queue materialization')):
            final = case.execute('partial')
        self.assertTrue(case.slow_cancelled)
        self.assertEqual(len(case.checks), 1)
        self.assertEqual((final['found'], final['checked'], final['pending']), (1, 1, len(self.addresses) - 1))
        self.assertEqual((final['collect']['added'], final['collect']['requests']), (len(self.addresses), 2))
        self.assertEqual([item.item_id for item in case.store.items(case.job)],
                         [item.item_id for item in p.collection_queue(case.conn, case.group)])
        self.assertEqual(case.store.item(case.job, db.endpoint_id(case.checks[0])).state, 'done')

    def test_lost_admission_reuses_the_committed_list_on_resume(self):
        case = self.case
        case.conn.execute("""CREATE TRIGGER lose_seed BEFORE INSERT ON job_item
            WHEN EXISTS(SELECT 1 FROM job_item)
            BEGIN SELECT RAISE(ROLLBACK, 'lost queue'); END""")
        paused = case.execute('paused')
        self.assertEqual((paused['progress']['total'], case.checks), (0, []))
        self.assertEqual(paused['collect']['added'], len(self.addresses))
        case.conn.execute('DROP TRIGGER lose_seed')
        case.first_check, case.slow_open = asyncio.Event(), asyncio.Event()
        case.post(case.path + '/resume')
        final = case.execute('partial')
        self.assertEqual(case.reads.count(fixture.FAST), 1)
        self.assertEqual((final['found'], final['progress']['total']), (1, len(self.addresses)))
        self.assertEqual(len(case.checks), 1)
