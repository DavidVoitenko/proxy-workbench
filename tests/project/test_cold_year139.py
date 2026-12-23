"""Small two-point exercise only. The 52-week measurement is an explicit CLI run."""
import json
import sys
import unittest

from tests.support.offline_guard import offline_network
from tests.proxies.history.test_retention_year import bench


class ColdYearTests(unittest.TestCase):
    def test_requires_existing_gzip_and_rotation_checks(self):
        for options in ({}, {'compress_cold': True}, {'keep_originals': 1}):
            with self.assertRaisesRegex(ValueError, 'migrate-archives'):
                bench.benchmark(migrate_archives=True, **options)

    @unittest.skipUnless(sys.platform == 'darwin' or sys.platform.startswith('linux'), 'POSIX archive migration')
    def test_move_two_points_after_rotation_and_restore_archives(self):
        with offline_network() as guard:
            result = bench._run_scenario(
                'active_extended', weeks=18, seed_epoch=1_700_000_000, churn_per_week=1, active_pool=3,
                unreferenced_obs_per_endpoint=3, payload_pad_bytes=64, include_unreferenced=True,
                split_cohorts=True, separate_active=True, include_completed_jobs=True,
                include_superseded_checks=True, compress_cold=True, keep_originals=1,
                migrate_archives=True, missed_scan_start=20, missed_scan_weeks=5, partition_every_weeks=16,
            )
            guard.collect_children()
            self.assertEqual(guard, [])
        report = result['archive_migration']
        self.assertEqual([row['week'] for row in report['transfers']], [16, 18])
        self.assertEqual(report['verified_recovery_points'], 2)
        self.assertEqual(result['gzip_comparison']['damaged_archives_rejected'], 2)
        self.assertEqual(result['gzip_comparison']['year_end_restores'], 2)
        self.assertEqual(result['total_seeded_observations'], result['total_accounted_observations'])
        self.assertEqual(result['mixed_jobs_kept'], 18)
        self.assertEqual(result['protected_classes_verified'], list(bench.PROTECTED_CLASSES))
        before, copied, moved = (report[key] for key in ('local_only', 'both_copies', 'migrated'))
        self.assertEqual(before['active_profile'], moved['active_profile'])
        self.assertEqual(before['working_folder'], result['weekly'][-1]['retained_working_folder'])
        self.assertEqual(before['working_folder'], copied['working_folder'])
        self.assertEqual(before['archive']['bytes'], 0)
        self.assertEqual(moved['archive']['files'], 6)
        self.assertEqual(before['combined']['bytes'], moved['combined']['bytes'])
        self.assertEqual(copied['combined']['bytes'] - moved['combined']['bytes'], moved['archive']['bytes'])
        self.assertEqual(moved['combined']['bytes'], result['snapshot_rotation']['checkpoints'][-1]['total_bytes'])
        self.assertGreater(report['local_bytes_released'], 0)
        self.assertEqual(report['combined_bytes_saved_vs_local_only'], 0)
        self.assertGreaterEqual(report['planned_free_bytes_for_transfer'],
                                moved['archive']['bytes'] + max(
                                    row['migration_required_free_bytes'] for row in report['transfers']))
        self.assertEqual(before['working_folder']['allocated_bytes'] - moved['working_folder']['allocated_bytes'],
                         sum(row['allocated_bytes'] for row in report['transfers']))
        for marker in (bench.NOTE_MARKER, bench.SECRET_REF, 'http://', 'migration_preview', 'archive_preview'):
            self.assertNotIn(marker, json.dumps(report))
