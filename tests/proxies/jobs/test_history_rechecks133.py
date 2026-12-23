"""Old independent rechecks move as one unit. No live endpoint is contacted."""
from unittest.mock import patch
import unittest

from proxy_workbench.proxies.history import job_selection as history_job_selection
from proxy_workbench.proxies.jobs import store as jobs
from tests.proxies.history import test_history_job_selection as fixture
from tests.support.offline_guard import offline_network
from tests.proxies.history.test_retention_year import bench


class WholeRechecks(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.addCleanup(guard.collect_children)

    def test_digest_event_kind_queue_and_references_must_agree(self):
        case = fixture.HistoryJobSelectionTests()
        self.addCleanup(case.doCleanups)
        case.setUp()
        submit = jobs.JobStore.submit

        def recheck(store, kind, *args, **kwargs):
            return submit(store, 'recheck', *args, **kwargs)

        with patch.object(jobs.JobStore, 'submit', recheck):
            job = case.scan(fixture.CUTOFF - 12, batch=True, execute=True)
            case.scan(fixture.CUTOFF - 5, filters={'interactive_recheck': True})
            case.scan(fixture.NOW - 12)
        retained = case.expected(case.old, case.new)
        with patch.object(history_job_selection, 'PUBLIC_CHECK_KINDS', ('check',)):
            self.assertEqual(case.select(), retained)
        self.assertEqual(case.select(), case.expected(case.old, case.new, job))
        for sql in (
            "UPDATE job SET kind='check' WHERE id=?",
            "UPDATE job_event SET data_json=json_set(data_json,'$.kind','check') WHERE seq=1 AND job_id=?",
            "UPDATE job SET idempotency_key='held' WHERE id=?",
            "INSERT INTO audit_log(at,operation,object_id) VALUES(1,'read',?)",
            "UPDATE job_event SET rowid=rowid+10000 WHERE job_id=?",
            "UPDATE checkpoint SET state_json=json_set(state_json,'$.pending',1) "
            "WHERE name='execution' AND job_id=?",
        ):
            with self.subTest(sql=sql):
                case.conn.execute('SAVEPOINT hold')
                case.conn.execute(sql, (job,))
                self.assertEqual(case.select(), retained)
                case.conn.execute('ROLLBACK TO hold')
                case.conn.execute('RELEASE hold')

    def test_repeated_public_checks_restore_all_rows_after_two_transfers(self):
        config = dict(weeks=18, seed_epoch=1_700_000_000, churn_per_week=1, active_pool=3,
                      unreferenced_obs_per_endpoint=3, payload_pad_bytes=128, include_unreferenced=True,
                      split_cohorts=True, separate_active=True, include_completed_jobs=True,
                      include_superseded_checks=True, repeat_checks=True, missed_scan_start=20,
                      missed_scan_weeks=5, partition_every_weeks=16)
        with patch.object(history_job_selection, 'PUBLIC_CHECK_KINDS', ('check',)):
            baseline = bench._run_scenario('checks_only', **config)
        extended = bench._run_scenario('checks_and_rechecks', **config)
        comparison = bench._compare_cohorts(baseline, extended)
        self.assertTrue(comparison['same_accounted_rows'], comparison)
        self.assertTrue(comparison['same_membership_counts_by_week'])
        self.assertEqual(baseline['rechecks_moved'], 0)
        self.assertGreater(extended['rechecks_moved'], 0)
        self.assertTrue(comparison['smaller_working_database'], comparison)
        for arm in (baseline, extended):
            self.assertEqual(arm['event_cursors_verified'], 2)
            self.assertEqual(arm['partition_restores_verified'], 2)
            self.assertEqual(arm['mixed_jobs_kept'], 18)
            self.assertEqual(arm['total_seeded_observations'], arm['total_accounted_observations'])
