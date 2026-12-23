"""Small offline checks for the optional annual v1/v2 comparison."""
from contextlib import closing
from pathlib import Path
import tempfile
import unittest

from proxy_workbench.base.storage import db
from tests.support.offline_guard import offline_network
from tests.proxies.history.test_retention_year import bench


class RetentionJobComparisonTests(unittest.TestCase):
    def setUp(self):
        attempts = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, attempts, [])
        self.addCleanup(attempts.collect_children)

    def test_grouping_keeps_protected_targets_out_of_retiring_jobs(self):
        for split in (False, True):
            with self.subTest(split=split), tempfile.TemporaryDirectory() as tmp:
                folder = Path(tmp) / 'data'
                workload = bench._SyntheticWorkload(
                    Path(tmp), seed_epoch=1_700_000_000, churn_per_week=2, active_pool=2,
                    unreferenced_obs_per_endpoint=1, payload_pad_bytes=0,
                    include_unreferenced=False, split_cohorts=split,
                )
                workload.init_dir(folder)
                for week in range(1, 6):
                    workload.advance_week(folder, week, missed_scan=False)
                with closing(db.connect(folder / db.DB_FILENAME)) as conn:
                    groups = {}
                    for job, endpoint, state in conn.execute(
                        'SELECT job.id, job_item.endpoint_id, job.state FROM job '
                        'JOIN job_item ON job.id = job_item.job_id WHERE job.started_at >= ?',
                        (workload.week_ts(5),),
                    ):
                        self.assertEqual(state, 'succeeded')
                        groups.setdefault(job, set()).add(endpoint)
                active = {db.endpoint_id(p) for p in workload.active_proxies}
                active.update(item['endpoint_id'] for key, item in workload.protected.items()
                              if key != 'private_collection')
                retiring = [{db.endpoint_id(p) for p in cohort['proxies']}
                            for cohort in workload.retiring_cohorts[:2]]
                expected = [active, *retiring] if split else [active.union(*retiring)]
                self.assertCountEqual(list(groups.values()), expected)

    def test_short_comparison_checks_contents_restore_and_archive_sizes(self):
        # Exercise the real retention window without running two full years in the unit suite.
        common = dict(
            weeks=20, seed_epoch=1_700_000_000, churn_per_week=2, active_pool=2,
            unreferenced_obs_per_endpoint=2, payload_pad_bytes=512, missed_scan_start=21,
            missed_scan_weeks=5, partition_every_weeks=10, split_cohorts=True, include_unreferenced=True,
        )
        v1 = bench._run_scenario('cohorts_v1', **common)
        v2 = bench._run_scenario('cohorts_v2', include_completed_jobs=True, **common)
        self.assertEqual(v1['partition_jobs_moved_total'], 0)
        self.assertGreater(v2['partition_jobs_moved_total'], 0)
        self.assertGreater(v2['partition_moved_total'], v1['partition_moved_total'])
        for arm in (v1, v2):
            self.assertEqual(arm['partition_restores_verified'], arm['partition_runs'])
            self.assertGreater(arm['partition_runs'], 0)
            self.assertEqual(arm['total_seeded_jobs'], arm['total_accounted_jobs'])
            self.assertEqual(arm['total_seeded_observations'], arm['total_accounted_observations'])
            final = arm['weekly'][-1]
            self.assertEqual(final['total_restorable_footprint_bytes'],
                             final['database_bytes'] + final['cumulative_partition_dirs_bytes'])
            self.assertGreater(final['total_restorable_footprint_bytes'], final['total_footprint_bytes'])

        comparison = bench._compare_cohorts(v1, v2)
        self.assertTrue(comparison['same_accounted_rows'], comparison['different_tables'])
        self.assertTrue(comparison['same_membership_counts_by_week'])
        self.assertTrue(comparison['smaller_working_database'], comparison)
        for key, savings in comparison['final_savings_v1_minus_v2'].items():
            self.assertEqual(savings, v1['weekly'][-1][key] - v2['weekly'][-1][key])

        # Matching counts must not conceal changed history.
        v2['accounted_tables']['job_event']['sha256'] = '0' * 64
        mismatch = bench._compare_cohorts(v1, v2)
        self.assertFalse(mismatch['same_accounted_rows'])
        self.assertEqual(mismatch['different_tables'], ['job_event'])
