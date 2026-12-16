"""Review of stopped recovery sets and real rotation in the disposable benchmark."""
from dataclasses import replace
import json
import shutil
import sqlite3
import subprocess
import sys
import unittest
from unittest.mock import patch

from proxy_workbench import db, history_partition as history, history_snapshots as snapshots, orphans
from tests import test_history_job_partition as fixture
from tests import test_retention_128 as active
from tests.test_retention_year import bench


class SnapshotReview(unittest.TestCase):
    def setUp(self):
        harness = active.SupersededChecks()
        self.addCleanup(harness.doCleanups)
        harness.setUp()  # Synthetic closed database plus offline_network.
        self.cli, self.case = harness.cli, harness.case

    def point(self, index, at):
        source = shutil.copytree(self.case.home, self.case.root / f'work-w{index}')
        part = self.case.root / f'part-{index}'
        flags = (fixture.INCLUDE, '--compress-cold')
        with patch.object(orphans.time, 'time', return_value=self.case.now + at):
            token = self.cli('--dry-run', *flags, home=source)['partition_preview']
            result = self.cli(*flags, '--offline-copy', '--partition-into', part, '--confirm', token, home=source)
        return snapshots.RecoveryPoint(source, part, source_digest=result['source_snapshot_sha256'])

    def test_out_of_order_ties_and_pins_preserve_the_complete_recovery_sets(self):
        old = self.point(1, 0)
        points = [self.point(2, 1), old, self.point(3, 1)]
        before = [fixture._snapshot(folder) for p in points for folder in (p.original_dir, p.partition_dir)]
        self.assertEqual(snapshots.review(points), (old.original_dir / db.DB_FILENAME,))
        self.assertEqual(snapshots.review([points[0], replace(old, pinned=True)]), ())
        self.assertEqual(snapshots.review(points, keep_latest=3), ())
        self.assertEqual(before, [fixture._snapshot(folder) for p in points
                                  for folder in (p.original_dir, p.partition_dir)])
        with self.assertRaises(ValueError):
            snapshots.review(points, keep_latest=0)
        with self.assertRaises(orphans.ReportError):
            snapshots.review([old, old])

    def test_failed_or_changed_dependency_never_approves_a_removal(self):
        old, fresh = self.point(1, 0), self.point(2, 1)
        with self.assertRaises(orphans.ReportError):
            snapshots.review([replace(old, source_digest='0' * 64), fresh])
        with self.assertRaises(orphans.ReportError):
            snapshots.review([replace(old, original_dir=fresh.partition_dir), fresh])
        with (fresh.partition_dir / history.COMPRESSED_COLD).open('ab') as stream:
            stream.write(b'broken')
        with self.assertRaises(orphans.ReportError):
            snapshots.review([old, fresh])
        self.assertTrue((old.original_dir / db.DB_FILENAME).exists())

    def test_accumulation_and_recovery_after_retiring_a_duplicate(self):
        old, fresh = self.point(1, 0), self.point(2, 1)
        notes = old.original_dir / orphans.ANNOTATIONS
        notes.write_text('{"entries": {}}')
        points = [old, fresh]
        result = bench._rotate_synthetic_originals(self.case.root, points, 1, 2)
        self.assertEqual((result['retired_now'], result['kept_originals']), (1, 1))
        self.assertEqual(notes.read_text(), '{"entries": {}}')
        self.assertFalse((old.original_dir / db.DB_FILENAME).exists())
        self.assertTrue((fresh.original_dir / db.DB_FILENAME).exists())
        self.assertEqual(snapshots.review(points), ())
        report = self.run_cli(points, '--retired', '1', old.source_digest)
        self.assertEqual(report['points'][0]['status'], 'retired')
        self.assertIn('retired_point_depends_on_archive', report['risks'])
        (old.partition_dir / history.MANIFEST_FILENAME).rename(old.partition_dir / 'missing')
        with self.assertRaises(orphans.ReportError):
            snapshots.review([*points, self.point(3, 2)])
        self.assertTrue((fresh.original_dir / db.DB_FILENAME).exists())

    def test_benchmark_requires_a_separate_paired_archive_trial(self):
        with self.assertRaisesRegex(ValueError, 'keep-originals'):
            bench.benchmark(keep_originals=1)
        with self.assertRaisesRegex(ValueError, 'keep-originals'):
            bench.benchmark(keep_originals=0, compress_cold=True)

    def run_cli(self, points, *flags, expected=0):
        args = [sys.executable, '-m', 'proxy_workbench.history_snapshots']
        for point in points:
            args.extend(('--point', str(point.original_dir), str(point.partition_dir)))
        reply = subprocess.run([*args, *flags], text=True, capture_output=True, timeout=40)
        self.assertEqual(reply.returncode, expected, reply.stdout + reply.stderr)
        self.assertEqual(reply.stderr, '')
        for marker in (*self.case.markers, *[p.source_digest for p in points], 'private-option'):
            self.assertNotIn(marker, reply.stdout)
        return json.loads(reply.stdout)

    def test_module_cli_reports_only_numbers_risks_and_verified_savings(self):
        old, fresh = self.point(1, 0), self.point(2, 1)
        points = [fresh, old]
        before = [fixture._snapshot(folder) for p in points for folder in (p.original_dir, p.partition_dir)]
        report = self.run_cli(points)
        self.assertTrue(report['verified'])
        self.assertEqual(report['deleted'], 0)
        self.assertEqual([(p['number'], p['status']) for p in report['points']], [(1, 'keep'), (2, 'redundant')])
        self.assertEqual(report['potential_savings_bytes'], (old.original_dir / db.DB_FILENAME).stat().st_size)
        self.assertIn('discarding_original_reduces_redundancy', report['risks'])
        pinned = self.run_cli(points, '--pin', '2')
        self.assertEqual(pinned['potential_savings_bytes'], 0)
        self.assertEqual(pinned['points'][1]['status'], 'pinned')
        self.assertEqual(before, [fixture._snapshot(folder) for p in points
                                  for folder in (p.original_dir, p.partition_dir)])

    def test_cli_rejects_changed_original_and_unsafe_options_without_a_partial_plan(self):
        point = self.point(1, 0)
        with sqlite3.connect(point.original_dir / db.DB_FILENAME) as conn:
            conn.execute('UPDATE job SET finished_at=finished_at+1')
        conn.close()
        for flags in ((), ('--apply', 'private-option'), ('--pin', '2'), ('--retired', '1', 'private-option')):
            reply = self.run_cli([point], *flags, expected=2)
            self.assertFalse(reply['verified'])
            self.assertNotIn('points', reply)
            self.assertNotIn('potential_savings_bytes', reply)
        self.assertTrue((point.original_dir / db.DB_FILENAME).exists())
