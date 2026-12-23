"""One growing run should not decode the same frozen scope on every queue operation."""
from dataclasses import replace
import unittest
from unittest.mock import patch

from proxy_workbench.proxies.jobs import store as jobs
from tests.proxies.checks import test_run_stream_resilience as fixture


class RunQueueCost(unittest.TestCase):
    def setUp(self):
        self.case = fixture.StreamResilience()
        self.addCleanup(self.case.doCleanups)
        self.case.setUp()

    def test_committed_batches_share_the_unchanged_scope(self):
        case = self.case
        # Each list includes the first endpoint again. The next list is
        # released while the previous check is still returning its reply.
        count = 18
        case.submit([200] * count)
        with patch.object(jobs.Scope, 'from_json', wraps=jobs.Scope.from_json) as decode:
            final = case.execute('succeeded')
        saved = case.store.checkpoint(case.job, 'execution')['state']
        self.assertEqual((saved['check_batches'], final['collect']['raw_rows']), (count, count * 2))
        self.assertEqual((final['checked'], final['passed'], final['requests']), (count, count, count))
        self.assertEqual(case.calls, list(range(count)))
        self.assertLess(decode.call_count, count)

    def test_current_transaction_controls_admission_even_after_rollback(self):
        case = self.case
        case.submit([200])
        store, key = case.store, case.job
        original = store.start(key)
        self.assertEqual(store.job(key), original)
        case.conn.execute('BEGIN')
        try:
            changed = replace(original.scope, filters={'check_as_collected': False})
            case.conn.execute('UPDATE job SET scope_json=? WHERE id=?', (changed.to_json(), key))
            with self.assertRaises(jobs.StateConflict):
                store.append_run_batch(key, [])
        finally:
            case.conn.rollback()
        self.assertEqual(store.append_run_batch(key, []), [])
        case.post(case.path + '/pause')
        with self.assertRaises(jobs.StateConflict):
            store.append_run_batch(key, [])
