"""API recovery of partially queued, already committed stream batches."""
import unittest

from tests.proxies.checks import test_run_stream_recovery as recovery, test_run_stream_resilience as streams


class ResumeStreamTests(unittest.TestCase):
    def fixture(self, case):
        self.addCleanup(case.doCleanups)
        case.setUp()  # Includes the offline guard and both mock transports.
        return case

    def test_last_attempt_service_delay_seals_members_committed_during_pause(self):
        case = self.fixture(streams.StreamResilience())
        case.submit([200, 503, 200], max_requests=2)
        case.pause_on = 1
        case.retry_after = True
        paused = case.execute('paused')
        self.assertEqual((paused['collect']['added'], paused['checked'], paused['pending']), (3, 1, 1))
        saved = case.store.checkpoint(case.job, 'execution')['state']
        before = list(case.reads), list(case.calls)
        case.resume()
        final = case.execute('partial')
        self.assertEqual((case.reads, case.calls), before)
        self.assertEqual((final['stop_reason'], final['target_status'], final['next_attempt_at']),
                         ('TARGET_UNAVAILABLE', 503, saved['next_attempt_at']))
        self.assertEqual((final['requests'], final['bytes'], final['budget_remaining']['requests']),
                         (2, saved['bytes'], 0))
        self.assertEqual((final['checked'], final['passed'], final['pending']), (1, 1, 2))
        self.assertEqual((final['phase'], final['progress']['total']), ('check', 3))

    def test_reordered_duplicate_feeds_resume_only_the_interrupted_read(self):
        case = self.fixture(recovery.RunStreamRecovery())
        case.pause_after_three_feeds(budget={'max_requests': 6}, collect_budget={'max_requests': 7})
        case.urls = [recovery.URLS[i] for i in (3, 2, 0, 3, 1, 2)]
        case.outage.add(3)
        case.resume()
        final = case.execute('succeeded')
        case.assert_measured_once(final)
        self.assertEqual(case.reads, [0, 1, 2, 3, 3, 3])
        self.assertEqual(final['sources_reused'], 3)
