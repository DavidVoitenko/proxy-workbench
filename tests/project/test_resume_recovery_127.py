"""A partial collection checkpoint must survive repeated streaming API resumes."""
import unittest

from tests.proxies.checks import test_run_stream_recovery as fixture


class ResumeCollectionCosts(unittest.TestCase):
    def setUp(self):
        self.case = fixture.RunStreamRecovery()
        self.addCleanup(self.case.doCleanups)
        self.case.setUp()  # Includes offline_network and the mock transports.

    def test_settled_sources_publish_recovered_costs_even_without_another_read(self):
        case = self.case
        case.pause_after_the_last_feed()
        saved = case.store.checkpoint(case.job, 'collection')['state']
        before = list(case.reads)
        del saved['added'], saved['requests']
        case.store.save_checkpoint(case.job, 'collection', saved, emit=False)

        case.resume()
        final = case.execute('succeeded')
        case.assert_measured_once(final)
        self.assertEqual(case.reads, before)
        self.assertEqual(final['collect']['budget_remaining'], {'items': 0, 'requests': 0})
        stored = case.store.checkpoint(case.job, 'collection')['state']
        self.assertTrue(stored['queue_ready'])
        self.assertEqual(stored['completed_feeds'], saved['completed_feeds'])

    def test_second_pause_cannot_reopen_an_unknown_item_allowance(self):
        case = self.case
        case.pause_after_three_feeds(budget={'max_requests': 8},
                                     collect_budget={'max_requests': 8, 'max_items': 4})
        saved = case.store.checkpoint(case.job, 'collection')['state']
        before = list(case.reads)
        del saved['added'], saved['budget_remaining']['items']
        case.store.save_checkpoint(case.job, 'collection', saved, emit=False)

        case.resume()
        case.stall_on = 2
        case.execute('paused')
        self.assertEqual(case.reads, before)
        case.resume()
        final = case.execute('succeeded')
        self.assertEqual(case.reads, before)
        self.assertEqual(final['collect']['stop_reason'], 'E_LIMIT_BUDGET')
        self.assertNotIn('added', final['collect'])
        self.assertEqual(final['collect']['sources_done'], 3)
        self.assertEqual(final['checked'], 3)
