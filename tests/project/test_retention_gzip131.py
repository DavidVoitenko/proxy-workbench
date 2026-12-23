"""Small controlled-clock check of the paired gzip retention benchmark."""
import unittest

from tests.support.offline_guard import offline_network
from tests.proxies.history.test_retention_year import bench


class GzipYear(unittest.TestCase):
    def setUp(self):
        requests = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, requests, [])
        self.addCleanup(requests.collect_children)

    def test_compression_requires_the_extended_whole_job_comparison(self):
        with self.assertRaisesRegex(ValueError, 'include-superseded-checks'):
            bench.benchmark(compress_cold=True, compare_completed_jobs=True)
        with self.assertRaisesRegex(ValueError, 'compare-completed-jobs'):
            bench.benchmark(compress_cold=True, include_superseded_checks=True)

    def test_partitions_are_reopened_and_corruption_is_rejected(self):
        scenario = bench._run_scenario(
            'active_extended', weeks=18, seed_epoch=1_700_000_000, churn_per_week=1, active_pool=3,
            unreferenced_obs_per_endpoint=3, payload_pad_bytes=64, include_unreferenced=True,
            split_cohorts=True, separate_active=True, include_completed_jobs=True,
            include_superseded_checks=True, compress_cold=True,
            missed_scan_start=20, missed_scan_weeks=5, partition_every_weeks=16,
        )
        self.assertEqual(scenario['mixed_jobs_kept'], 18)
        self.assertEqual(scenario['active_jobs_moved'], 5)
        self.assertEqual(scenario['total_seeded_jobs'], scenario['total_accounted_jobs'])
        self.assertEqual(scenario['total_seeded_observations'], scenario['total_accounted_observations'])
        comparison = scenario['gzip_comparison']
        self.assertEqual([row['week'] for row in comparison['checkpoints']], [16, 18])
        for key in ('initial_restores', 'year_end_restores', 'damaged_archives_rejected'):
            self.assertEqual(comparison[key], 2)
        for row in comparison['checkpoints']:
            measured = scenario['weekly'][row['week']]
            self.assertEqual(row['working_bytes'], measured['database_bytes'])
            self.assertEqual(row['plain_total_bytes'], measured['total_with_originals_bytes'])
            self.assertGreater(row['saved_bytes'], 0)
            self.assertEqual(row['saved_bytes'], row['plain_total_bytes'] - row['gzip_total_bytes'])
            self.assertEqual(row['saved_bytes'], row['plain_cold_bytes'] + row['plain_manifest_bytes']
                             - row['gzip_cold_bytes'] - row['gzip_manifest_bytes'])
            self.assertGreater(row['original_bytes'], 0)
            self.assertGreater(row['compact_snapshot_bytes'], 0)
