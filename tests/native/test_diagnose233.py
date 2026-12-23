"""A service-specific verdict across native queues with all transports offline."""
import unittest
from unittest.mock import patch

import httpx

from tests.proxies.health import test_ssl230 as native
from tests.support.workbench_support import add_candidate


class ServiceReview(unittest.TestCase):
    setUp = native.SelectedControl.setUp
    job = native.SelectedControl.job
    batch = native.SelectedControl.batch
    cli = native.SelectedControl.cli
    args = native.SelectedControl.args

    def second(self, status=500, direct=500):
        at = self.at
        key = self.job([200] * 3, None, sibling=status)
        self.get.return_value = httpx.Response(direct)
        with patch('time.time', return_value=at + 4):
            self.cli(*self.args(key))
        return key

    def review(self, key, index=1):
        return self.batch(key)['https_comparisons'][index]['review']

    def test_service_two_then_a_pass_without_its_own_direct_check(self):
        key = self.second()
        result = self.review(key)
        self.assertEqual((result['finding'], result['http_status']), ('shared', 500))
        self.assertIn('gateway', result['recommendation'])
        self.assertFalse(result['latest_window_fresh'])
        second = self.job([200] * 3, 200)
        with patch('time.time', return_value=self.at - 80):
            result = self.review(second)
        self.assertEqual((result['finding'], result['event'], result['previous_status'], result['elapsed_s']),
                         ('paths_passed', 'paths_recovered', 500, 90))
        self.assertTrue(result['latest_window_fresh'])
        self.assertIn('unconfirmed', result['summary'])
        self.assertNotIn('event', self.review(second, 0))
        self.assertEqual(self.review(key)['finding'], 'shared')
        self.get.assert_awaited_once()

    def test_confirm_recovery_requires_exact_service_and_separate_approval(self):
        self.second()
        at = self.at
        key = self.job([200] * 3, None)
        self.get.reset_mock()
        self.dns.reset_mock()
        self.get.return_value = httpx.Response(200)
        with patch('time.time', return_value=at + 4):
            args = self.args(key)
            self.cli(*args, error='control_first')
            self.cli(*args[:-1], '--confirm-recovery', error='invalid_arguments')
            self.cli(*args, '--confirm-recovery', '--confirm-recovery', error='invalid_arguments')
            self.cli(*self.args(key, 1, 'one'), '--confirm-recovery', error='control_recovery')
            self.cli(*self.args(key, 2, 'one'), '--confirm-recovery', error='control_target')
            self.dns.assert_not_called()
            self.assertEqual(self.review(key)['event'], 'paths_recovered')
            self.assertEqual(self.cli(*args, '--confirm-recovery'), dict(saved=True, service=2, http_status=200))
            self.assertEqual(self.review(key)['event'], 'recovery')
            self.cli(*args, '--confirm-recovery', error='control_exists')
        self.get.assert_awaited_once()

    def test_direct_failure_after_path_recovery_is_not_a_recovery(self):
        self.second()
        at = self.at
        key = self.job([200] * 3, None)
        self.get.return_value = httpx.Response(500)
        with patch('time.time', return_value=at + 4):
            self.cli(*self.args(key), '--confirm-recovery')
            result = self.review(key)
            self.assertEqual(result['finding'], 'direct_only')
            self.assertNotIn('event', result)

    def test_clean_jobs_cannot_authorize_recovery_or_direct_body(self):
        at = self.at
        key = self.job([200] * 3, None)
        with patch('time.time', return_value=at + 4):
            args = self.args(key)
            self.cli(*args, '--confirm-recovery', error='control_recovery')
            self.cli(*args[:6], '--direct-body', args[9], *args[10:], '--confirm-recovery',
                     error='invalid_arguments')
        self.dns.assert_not_called()
        self.get.assert_not_called()

    def test_older_or_expired_job_cannot_be_used_for_recovery(self):
        self.second()
        at = self.at
        key = self.job([200] * 3, None)
        self.at -= 80
        self.job([200] * 3, None)
        self.dns.reset_mock()
        self.get.reset_mock()
        with patch('time.time', return_value=at + 15):
            self.cli(*self.args(key), '--confirm-recovery', error='control_recovery')
        with patch('time.time', return_value=at + 60):
            self.cli(*self.args(key), '--confirm-recovery', error='control_expired')
        self.dns.assert_not_called()
        self.get.assert_not_called()

    def test_previous_control_changed_before_get_revokes_recovery(self):
        first = self.second()
        at = self.at
        key = self.job([200] * 3, None)
        self.get.reset_mock()

        def invalidate(*_):
            self.conn.execute("DELETE FROM checkpoint WHERE job_id=? AND name='direct_http_v1'", (first,))
            self.conn.commit()
            return {'ok': True}

        self.tcp.side_effect = invalidate
        with patch('time.time', return_value=at + 4):
            self.cli(*self.args(key), '--confirm-recovery', error='control_recovery')
        self.get.assert_not_called()

    def test_confirmed_recovery_and_one_broken_path(self):
        self.job([500] * 3, 500)
        result = self.review(self.job([200] * 3, 200), 0)
        self.assertEqual((result['event'], result['previous_status']), ('recovery', 500))
        self.assertIn('500', result['summary'])
        service = self.batch(self.job([200, 'cert', 200], 200))['https_comparisons'][0]
        result = service['review']
        self.assertEqual((result['finding'], result['failed_item']), ('path', service['failed_item']))
        self.assertIn(str(service['failed_item']), result['summary'])
        self.assertIn('verification enabled', result['recommendation'])

    def test_same_window_conflicts_and_ambiguous_recovery(self):
        self.second()
        self.at -= 70
        key = self.job([200] * 3, None)
        result = self.review(key)
        self.assertEqual((result['finding'], result['reason']), ('unknown', 'inconsistent_observations'))
        self.assertNotIn('event', self.review(self.job([200] * 3, None)))
        self.second()
        self.at -= 70
        result = self.review(self.second(501, 501))
        self.assertEqual((result['finding'], result['reason']), ('unknown', 'inconsistent_observations'))

    def test_mismatched_control_or_intervening_gap_never_confirms_recovery(self):
        self.second()
        result = self.review(self.second(500, 502))
        self.assertEqual((result['finding'], result['reason']), ('unknown', 'control_conflict'))
        self.assertNotIn('event', self.review(self.job([200] * 3, None)))
        self.second()
        self.job([200] * 3, None, sibling=500)
        self.assertNotIn('event', self.review(self.job([200] * 3, None)))

    def test_control_completion_extends_window_and_missing_times_prevent_recovery(self):
        self.second()
        self.at -= 32
        key = self.second()
        self.assertEqual(self.review(key)['reason'], 'extended_window')
        self.second()
        key = self.job([200] * 3, None)
        self.assertEqual(self.review(key)['event'], 'paths_recovered')
        self.conn.execute('UPDATE job_item SET observation_id=NULL WHERE job_id=?', (key,))
        self.conn.commit()
        result = self.review(key)
        self.assertEqual(result['finding'], 'unknown')
        self.assertNotIn('event', result)

    def test_two_failed_items_in_one_window_cannot_blame_one_path(self):
        self.job([500, 200, 200], 200)
        self.at -= 70
        result = self.review(self.job([200, 500, 200], 200), 0)
        self.assertEqual((result['finding'], result['reason']), ('unknown', 'inconsistent_observations'))
        self.assertNotIn('failed_item', result)

    def test_changed_paths_do_not_confirm_recovery(self):
        self.second()
        add_candidate(self.conn, 'http://192.0.2.4:8080')
        self.conn.commit()
        result = self.review(self.job([200] * 4, None))
        self.assertEqual((result['event'], result['reason']), ('unconfirmed', 'paths_not_comparable'))

    def test_shared_tls_and_client_errors_cannot_establish_a_temporary_server_error(self):
        for value in ('cert', 403):
            with self.subTest(value=value):
                self.job([value] * 3, value)
                self.assertNotIn('event', self.review(self.job([200] * 3, 200), 0))

    def test_late_control_and_damaged_target_binding_do_not_corroborate_a_shared_failure(self):
        at = self.at
        key = self.second()
        self.conn.execute('UPDATE observations SET finished_at=? WHERE job_id=?', (at + 5, key))
        self.conn.commit()
        self.assertEqual(self.review(key)['finding'], 'unknown')
        self.conn.execute('UPDATE observations SET finished_at=? WHERE job_id=?', (at, key))
        self.conn.execute("UPDATE checkpoint SET state_json=json_set(state_json, '$.facts.target', 0) "
                          "WHERE job_id=? AND name='direct_http_v1'", (key,))
        self.conn.commit()
        self.assertEqual(self.review(key)['finding'], 'unknown')
        self.assertNotIn('event', self.review(self.job([200] * 3, None)))

    def test_control_exactly_on_boundary_counts_once_per_job(self):
        self.second()
        self.at -= 34
        result = self.review(self.second())
        self.assertEqual((result['finding'], result['jobs']), ('shared', 2))
        self.at -= 85
        result = self.review(self.job([200] * 3, None))
        self.assertEqual((result['event'], result['elapsed_s']), ('paths_recovered', 61))

    def test_disagreeing_direct_replies_leave_one_window_unresolved(self):
        self.second(direct=200)
        self.at -= 70
        result = self.review(self.second(direct=204))
        self.assertEqual((result['finding'], result['reason']), ('unknown', 'inconsistent_observations'))
