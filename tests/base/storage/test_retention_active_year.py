"""Small checks for the annual whole-job comparison on disposable snapshots."""
from contextlib import closing
from pathlib import Path
import tempfile
import unittest

from proxy_workbench.base.storage import db
from tests.support.offline_guard import offline_network
from tests.proxies.history.test_retention_year import bench


class ActiveYear(unittest.TestCase):
    def setUp(self):
        requests = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, requests, [])
        self.addCleanup(requests.collect_children)
        self.options = dict(seed_epoch=1_700_000_000, churn_per_week=1, active_pool=3,
                            unreferenced_obs_per_endpoint=3, payload_pad_bytes=64, include_unreferenced=True,
                            split_cohorts=True, separate_active=True)

    def test_explicit_comparison_required(self):
        with self.assertRaisesRegex(ValueError, 'compare-completed-jobs'):
            bench.benchmark(include_superseded_checks=True)

    def test_one_mixed_job_and_one_unlisted_active_job_each_week(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        fixture = bench._SyntheticWorkload(root, **self.options)
        home = root / 'copy'
        fixture.init_dir(home)
        for week in range(1, 4):
            fixture.advance_week(home, week, missed_scan=(week == 2))
        self.assertEqual((len(fixture.active_jobs), len(fixture.mixed_jobs)), (2, 2))
        active = [db.endpoint_id(p) for p in fixture.active_proxies]
        listed = fixture.protected['recent_public']['endpoint_id']
        with closing(db.connect(home / db.DB_FILENAME)) as conn:
            feed = {row[0] for row in conn.execute(
                'SELECT endpoint_id FROM source_generation_entry e JOIN source_generation g '
                'ON g.id=e.generation_id WHERE g.active=1')}
            self.assertIn(listed, feed)
            self.assertFalse(feed.intersection(active))
            for job in fixture.active_jobs | fixture.mixed_jobs:
                targets = {row[0] for row in conn.execute('SELECT endpoint_id FROM job_item WHERE job_id=?', (job,))}
                self.assertEqual(targets, set(active[1:]) if job in fixture.active_jobs else {active[0], listed})

    def test_short_real_comparison_counts_originals_and_verifies_history(self):
        # Exercise the 90-day boundary without repeating the 52-week measurement.
        config = dict(self.options, weeks=17, missed_scan_start=20, missed_scan_weeks=5,
                      partition_every_weeks=9, include_completed_jobs=True)
        base = bench._run_scenario('active_v2', **config)
        extra = bench._run_scenario('active_extended', include_superseded_checks=True, **config)
        self.assertEqual(base['active_jobs_moved'], 0)
        self.assertEqual(extra['active_jobs_moved'], 4)
        self.assertEqual(extra['superseded_public_observations'], 8)
        comparison = bench._compare_cohorts(base, extra)
        self.assertTrue(comparison['same_accounted_rows'], comparison['different_tables'])
        self.assertTrue(comparison['same_membership_counts_by_week'])
        for arm in (base, extra):
            self.assertEqual(arm['mixed_jobs_kept'], 17)
            self.assertEqual(arm['partition_restores_verified'], arm['partition_runs'])
            self.assertGreater(arm['partition_runs'], 0)
            self.assertEqual(arm['total_seeded_observations'], arm['total_accounted_observations'])
            self.assertEqual(arm['total_seeded_jobs'], arm['total_accounted_jobs'])
            first, final = arm['weekly'][0], arm['weekly'][-1]
            settings = first['total_with_originals_bytes'] - first['database_bytes']
            self.assertGreater(settings, 0)
            self.assertGreater(final['cumulative_original_bytes'], 0)
            self.assertEqual(final['total_with_originals_bytes'], final['total_restorable_footprint_bytes']
                             + settings + final['cumulative_original_bytes'])
