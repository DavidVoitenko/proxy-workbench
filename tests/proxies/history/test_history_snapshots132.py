"""Review of stopped recovery sets and real rotation in the disposable benchmark."""
from dataclasses import replace
import json
import shutil
import sqlite3
import subprocess
import sys
import unittest
from unittest.mock import patch

from proxy_workbench.base.storage import db
from proxy_workbench.proxies.history import partition as history, snapshots, orphans
from tests.proxies.history import test_history_job_partition as fixture
from tests.proxies.history import test_retention_128 as active
from tests.proxies.history.test_retention_year import bench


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
        args = [sys.executable, '-m', 'proxy_workbench', 'history-snapshots']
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

    def test_budget_counts_nested_settings_and_uses_oldest_unpinned_points_first(self):
        points = [self.point(1, 2), self.point(2, 0), self.point(3, 1)]
        settings = points[1].original_dir / 'settings'
        settings.mkdir()
        (settings / 'private-option').write_bytes(b'x' * 213)
        current = sum(f.stat().st_size for point in points for folder in (point.original_dir, point.partition_dir)
                      for f in folder.rglob('*') if f.is_file())
        one = (points[1].original_dir / db.DB_FILENAME).stat().st_size
        same = self.run_cli(points, '--budget-bytes', str(current))['budget']
        self.assertEqual((same['current_bytes'], same['within_budget'], same['candidate_points']), (current, True, []))
        step = self.run_cli(points, '--budget-bytes', str(current - one))['budget']
        self.assertEqual(step['candidate_points'], [2])
        self.assertEqual(step['planned_retained_bytes'], current - one)
        self.assertTrue(step['achievable'])
        impossible = self.run_cli(points, '--pin', '2', '--budget-bytes', str(current - one - 1))
        self.assertIn('budget_below_required_bytes', impossible['risks'])
        self.assertFalse(impossible['budget']['achievable'])
        self.assertEqual(impossible['budget']['unavoidable_excess_bytes'], 1)
        self.assertEqual(impossible['budget']['candidate_points'], [3])
        self.assertEqual(impossible['budget']['planned_retained_bytes'], impossible['budget']['minimum_bytes'])
        self.assertEqual(impossible['deleted'], 0)
        self.run_cli(points, '--budget-bytes', '0', expected=2)
        (settings / 'linked').hardlink_to(settings / 'private-option')
        self.run_cli(points, '--budget-bytes', '1', expected=2)

    def test_four_annual_points_on_one_continuing_database(self):
        # Annual boundary snapshots, not four separate copies of the initial fixture.
        points = []
        root = self.case.root
        flags = ['--pin', '1', '--budget-bytes', '1']
        for year in range(1, 5):
            if points:
                self.case.home = root / f'next-{year}'
                self.case.home.mkdir()
                self.case.path = self.case.home / db.DB_FILENAME
                shutil.copyfile(points[-1].partition_dir / db.DB_FILENAME, self.case.path)
                self.case.now += 52 * 7 * fixture.DAY
                with fixture.closing(db.connect(self.case.path)) as conn:
                    self.case._check(conn, 2, (fixture.A, fixture.B))
            point = self.point(year, 0)
            points.append(replace(point, pinned=year == 1))
            (point.original_dir / orphans.ANNOTATIONS).write_text('{"entries": {}}')
            expected = [] if year <= 2 else [year - 1]
            planned = self.run_cli(points, *flags)
            self.assertEqual(planned['budget']['candidate_points'], expected)
            before = {f: f.read_bytes() for p in points for folder in (p.original_dir, p.partition_dir)
                      for f in folder.iterdir()}
            retired = bench._rotate_synthetic_originals(root, points, 1, year)
            self.assertEqual(retired['retired_now'], len(expected))
            for number in expected:
                retired_point = points[number - 1]
                before.pop(retired_point.original_dir / db.DB_FILENAME)
                flags.extend(['--retired', str(number), retired_point.source_digest])
            after = self.run_cli(points, *flags)
            self.assertEqual(after['budget']['candidate_points'], [])
            self.assertEqual(after['budget']['current_bytes'], planned['budget']['minimum_bytes'])
            self.assertEqual(after['budget']['current_bytes'], sum(map(len, before.values())))
            self.assertEqual(before, {f: f.read_bytes() for p in points for folder in (p.original_dir, p.partition_dir)
                                      for f in folder.iterdir()})
            print('Annual snapshot', year, 'before/after bytes', planned['budget']['current_bytes'],
                  after['budget']['current_bytes'], 'retired', expected)
        self.assertEqual(len({p.source_digest for p in points}), 4)
        self.assertEqual([p['status'] for p in after['points']], ['pinned', 'retired', 'retired', 'keep'])
        bad = [points[0].source_digest if arg == points[1].source_digest else arg for arg in flags]
        self.assertFalse(self.run_cli(points, *bad, expected=2)['verified'])
