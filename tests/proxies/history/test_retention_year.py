"""Tests for the 52+ week offline retention & growth benchmark and manual cleanup invariants."""
from __future__ import annotations

from contextlib import closing
import importlib.util
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

from proxy_workbench.base.storage import db
from proxy_workbench.proxies.history import partition as history_partition, orphan_evidence, orphans
from tests.support.offline_guard import offline_network

ROOT = Path(__file__).resolve().parents[3]
SPEC = importlib.util.spec_from_file_location('benchmark_retention', ROOT / 'packaging' / 'benchmark_retention.py')
bench = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(bench)


class RetentionYearTests(unittest.TestCase):
    def setUp(self):
        attempts = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, attempts, [])
        self.addCleanup(attempts.collect_children)

    def test_year_experiment_refutes_bounded_db_and_proves_bottlenecks(self):
        report = bench.benchmark(
            weeks=54,
            churn_per_week=2,
            active_pool=4,
            unreferenced_obs_per_endpoint=4,
            payload_pad_bytes=512,
            partition_every_weeks=6,
        )
        self.assertTrue(report['ok'], report)
        self.assertEqual(report['external_attempts'], 0)
        self.assertEqual(report['verdict'], 'refuted')
        self.assertFalse(report['working_db_bounded_over_year'])
        self.assertFalse(report['total_disk_footprint_bounded_over_year'])
        self.assertTrue(report['active_public_collection_bounded'])

        tracked = report['scenarios']['tracked_only']
        self.assertGreaterEqual(tracked['archive_runs'], 5)
        self.assertEqual(tracked['partition_runs'], 0)
        self.assertEqual(tracked['partition_moved_total'], 0)
        self.assertTrue(tracked['missed_scan_blocker_observed'])
        self.assertTrue(tracked['archive_restore_verified'])
        self.assertGreater(tracked['q2_to_end_deltas']['working_db_bytes_delta'], 0)
        self.assertGreater(tracked['q2_to_end_deltas']['occupied_pages_delta'], 0)
        self.assertGreater(tracked['q2_to_end_deltas']['observations_rows_delta'], 0)

        mixed = report['scenarios']['with_unreferenced_history']
        self.assertGreaterEqual(mixed['archive_runs'], 5)
        self.assertGreaterEqual(mixed['partition_runs'], 3)
        self.assertEqual(mixed['partition_restores_verified'], mixed['partition_runs'])
        self.assertGreater(mixed['partition_moved_total'], 0)
        self.assertGreater(mixed['reclaimed_main_bytes_total'], 0)
        self.assertTrue(mixed['missed_scan_blocker_observed'])
        self.assertTrue(mixed['archive_restore_verified'])
        self.assertEqual(mixed['total_accounted_observations'], mixed['total_seeded_observations'])
        self.assertEqual(
            mixed['reference_protected_verified'],
            ['referenced_by_audit_log', 'referenced_by_checkpoint', 'referenced_by_export_artifact'],
        )
        self.assertGreater(mixed['q2_to_end_deltas']['working_db_bytes_delta'], 0)
        self.assertGreater(mixed['q2_to_end_deltas']['occupied_pages_delta'], 0)
        self.assertGreater(mixed['q2_to_end_deltas']['total_footprint_bytes_delta'], 0)
        self.assertGreater(mixed['q2_to_end_deltas']['total_restorable_footprint_bytes_delta'], 0)

        bottlenecks = {b['group']: b for b in mixed['bottlenecks_q2_to_end']}
        for grp in ('measurement', 'job', 'source', 'catalog_and_archive_state'):
            self.assertGreater(bottlenecks[grp]['rows_delta'], 0, grp)
            if bottlenecks[grp]['bytes_delta'] is not None:
                self.assertGreater(bottlenecks[grp]['bytes_delta'], 0, grp)

        serialized = json.dumps(report)
        for leak in (bench.NOTE_MARKER, bench.SECRET_REF, '11.0.', '/tmp', 'TemporaryDirectory'):
            self.assertNotIn(leak, serialized)

    def test_missed_scans_and_stale_sources_block_archiving_without_mutation(self):
        with tempfile.TemporaryDirectory() as tmp:
            data_dir = Path(tmp) / 'data'
            workload = bench._SyntheticWorkload(
                Path(tmp),
                seed_epoch=1_700_000_000,
                churn_per_week=2,
                active_pool=4,
                unreferenced_obs_per_endpoint=2,
                payload_pad_bytes=256,
                include_unreferenced=False,
            )
            workload.init_dir(data_dir)
            for week in range(1, 8):
                now_w = workload.advance_week(data_dir, week, missed_scan=False)
            ready = bench._run_orphans_cli(data_dir, now_w, '--dry-run')
            self.assertGreater(ready['eligible'], 0)
            self.assertIsNotNone(ready['archive_preview'])

            # Advance 5 weeks with missed scans (>30d since last scan) and fresh source check.
            for week in range(8, 13):
                now_w = workload.advance_week(data_dir, week, missed_scan=True)
            blocked = bench._run_orphans_cli(data_dir, now_w, '--dry-run')
            self.assertIn('no_verified_scan_in_last_30_days', blocked['blockers'])
            self.assertIn('no_recorded_check_in_last_30_days', blocked['blockers'])
            self.assertIsNone(blocked['archive_preview'])
            before_bytes = (data_dir / db.DB_FILENAME).read_bytes()
            bench._run_orphans_cli(
                data_dir, now_w, '--offline-copy', '--archive', '--confirm', ready['archive_preview'], expected=2
            )
            self.assertEqual((data_dir / db.DB_FILENAME).read_bytes(), before_bytes)

            # Advancing time without a source refresh triggers source_paused_or_stale.
            stale_now = now_w + 31 * bench.DAY
            stale_rep = bench._run_orphans_cli(data_dir, stale_now, '--dry-run')
            self.assertIn('source_paused_or_stale', stale_rep['blockers'])
            self.assertIsNone(stale_rep['archive_preview'])

            # A fresh scan clears the global blocker, but a five-week gap
            # invalidates old failures. Require over 14 days of new evidence.
            for week in range(13, 17):
                resumed_now = workload.advance_week(data_dir, week, missed_scan=False)
                unblocked = bench._run_orphans_cli(data_dir, resumed_now, '--dry-run')
                self.assertEqual(unblocked['blockers'], [])
                if week < 16:
                    self.assertEqual(unblocked['eligible'], 0)
                    self.assertIsNone(unblocked['archive_preview'])
                else:
                    self.assertGreater(unblocked['eligible'], 0)
                    self.assertIsNotNone(unblocked['archive_preview'])

    def test_protections_and_referenced_observations_survive_archive_and_partition(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            data_dir = root / 'data'
            part_dir = root / 'part'
            workload = bench._SyntheticWorkload(
                root,
                seed_epoch=1_700_000_000,
                churn_per_week=2,
                active_pool=4,
                unreferenced_obs_per_endpoint=5,
                payload_pad_bytes=512,
                include_unreferenced=True,
            )
            workload.init_dir(data_dir)
            for week in range(1, 20):
                now_w = workload.advance_week(data_dir, week, missed_scan=False, attach_ref_protections=(week == 2))
                rep = bench._run_orphans_cli(data_dir, now_w, '--dry-run')
                if rep['archive_preview'] is not None:
                    bench._run_orphans_cli(
                        data_dir, now_w, '--offline-copy', '--archive', '--confirm', rep['archive_preview']
                    )

            pre_part = bench._run_orphans_cli(data_dir, now_w, '--dry-run')
            self.assertEqual(pre_part['partition_blockers'], [])
            self.assertGreater(pre_part['partition']['eligible_observations'], 0)
            reasons = pre_part['partition']['retained_reasons']
            for expected_reason in (
                'referenced_by_job_item',
                'referenced_by_checkpoint',
                'referenced_by_audit_log',
                'referenced_by_export_artifact',
                'latest_for_key',
                'within_retention_window',
            ):
                self.assertGreater(reasons.get(expected_reason, 0), 0, expected_reason)

            part_res = bench._run_orphans_cli(
                data_dir, now_w, '--offline-copy', '--partition-into', str(part_dir), '--confirm', pre_part['partition_preview']
            )
            self.assertTrue(part_res['verified'])
            self.assertGreater(part_res['moved'], 0)

            with closing(sqlite3.connect((part_dir / db.DB_FILENAME).as_uri() + '?mode=ro&immutable=1', uri=True)) as conn:
                for cls_name, info in workload.protected.items():
                    ep_id = info['endpoint_id']
                    in_arch = conn.execute(
                        'SELECT 1 FROM membership WHERE collection_id=? AND endpoint_id=?',
                        (orphan_evidence.ARCHIVE, ep_id),
                    ).fetchone()
                    self.assertIsNone(in_arch, cls_name)
                    if cls_name != 'private_collection':
                        in_base = conn.execute(
                            'SELECT 1 FROM membership WHERE collection_id=? AND endpoint_id=?',
                            (db.PUBLIC_COLLECTION_ID, ep_id),
                        ).fetchone()
                        self.assertIsNotNone(in_base, cls_name)
                for ref_reason, obs_id in workload.ref_protected_obs.items():
                    self.assertIsNotNone(
                        conn.execute('SELECT 1 FROM observations WHERE id=?', (obs_id,)).fetchone(),
                        ref_reason,
                    )
                # Every results.observation_id and job_item.observation_id must still resolve in main DB.
                self.assertEqual(
                    conn.execute(
                        'SELECT count(*) FROM results r WHERE r.observation_id IS NOT NULL '
                        'AND NOT EXISTS (SELECT 1 FROM observations o WHERE o.id=r.observation_id)'
                    ).fetchone()[0],
                    0,
                )
                self.assertEqual(
                    conn.execute(
                        'SELECT count(*) FROM job_item j WHERE j.observation_id IS NOT NULL '
                        'AND NOT EXISTS (SELECT 1 FROM observations o WHERE o.id=j.observation_id)'
                    ).fetchone()[0],
                    0,
                )

    def test_real_subprocess_cli_archive_partition_and_lossless_restore(self):
        # Anchor synthetic history relative to real wall-clock time so subprocess CLI runs unpatched.
        now_real = int(time.time())
        seed_epoch = now_real - 20 * bench.WEEK
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            data_dir = root / 'data'
            part_dir = root / 'part'
            restored_db = root / 'restored.sqlite3'
            workload = bench._SyntheticWorkload(
                root,
                seed_epoch=seed_epoch,
                churn_per_week=2,
                active_pool=4,
                unreferenced_obs_per_endpoint=4,
                payload_pad_bytes=512,
                include_unreferenced=True,
            )
            workload.init_dir(data_dir)
            for week in range(1, 20):
                workload.advance_week(data_dir, week, missed_scan=False)

            def run_sub(target_dir: Path, *args: str) -> dict:
                child = subprocess.run(
                    [sys.executable, '-m', 'proxy_workbench', 'orphans', '--data', str(target_dir), *args],
                    timeout=30,
                    capture_output=True,
                    text=True,
                )
                self.assertEqual(child.returncode, 0, child.stdout + child.stderr)
                return json.loads(child.stdout)

            rep = run_sub(data_dir, '--dry-run')
            self.assertGreater(rep['eligible'], 0)
            arch = run_sub(data_dir, '--offline-copy', '--archive', '--confirm', rep['archive_preview'])
            self.assertEqual(arch['mode'], 'archive')
            self.assertEqual(arch['deleted'], 0)

            rep2 = run_sub(data_dir, '--dry-run')
            self.assertIsNotNone(rep2['partition_preview'])
            part = run_sub(data_dir, '--offline-copy', '--partition-into', str(part_dir), '--confirm', rep2['partition_preview'])
            self.assertTrue(part['verified'])
            self.assertGreater(part['moved'], 0)

            restored = run_sub(part_dir, '--offline-copy', '--restore-partition-into', str(restored_db))
            self.assertTrue(restored['verified'])
            self.assertEqual(restored['source_snapshot_sha256'], part['source_snapshot_sha256'])
            with (
                closing(sqlite3.connect((data_dir / db.DB_FILENAME).as_uri() + '?mode=ro&immutable=1', uri=True)) as orig_conn,
                closing(sqlite3.connect(restored_db.as_uri() + '?mode=ro&immutable=1', uri=True)) as res_conn,
            ):
                self.assertEqual(res_conn.execute('PRAGMA freelist_count').fetchone()[0], 0)
                self.assertTrue(db._matching_snapshot(orig_conn, res_conn))

    def test_argument_validation_rejects_invalid_bounds(self):
        with patch.object(bench, '_run_scenario', side_effect=AssertionError('should not run')):
            for bad in (
                {'weeks': 51},
                {'weeks': 105},
                {'weeks': True},
                {'churn_per_week': 0},
                {'active_pool': 1},
                {'unreferenced_obs_per_endpoint': 0},
                {'payload_pad_bytes': -1},
                {'missed_scan_weeks': 4},
                {'missed_scan_start': 5},
                {'missed_scan_start': 48, 'weeks': 56},
                {'partition_every_weeks': 0},
            ):
                with self.subTest(bad=bad), self.assertRaises(ValueError):
                    bench.benchmark(**bad)

    def test_deterministic_structural_counters(self):
        kwargs = dict(
            weeks=52,
            churn_per_week=2,
            active_pool=4,
            unreferenced_obs_per_endpoint=3,
            payload_pad_bytes=256,
            partition_every_weeks=13,
        )
        first = bench.benchmark(**kwargs)
        second = bench.benchmark(**kwargs)
        self.assertEqual(first['verdict'], second['verdict'])
        for key in ('tracked_only', 'with_unreferenced_history'):
            a, b = first['scenarios'][key], second['scenarios'][key]
            self.assertEqual(a['total_archived_moved'], b['total_archived_moved'])
            self.assertEqual(a['partition_moved_total'], b['partition_moved_total'])
            self.assertEqual(a['total_seeded_observations'], b['total_seeded_observations'])
            self.assertEqual(a['milestones'][52]['table_rows'], b['milestones'][52]['table_rows'])
            self.assertEqual(a['retained_reasons_at_partitions'], b['retained_reasons_at_partitions'])


if __name__ == '__main__':
    unittest.main()
