"""A stopped-copy byte limit must hold for the actual restorable output."""
from contextlib import closing
import json
import shutil
import subprocess
import sys
import unittest
from unittest.mock import patch

from proxy_workbench.base.storage import db
from proxy_workbench.proxies.history import archive as history_archive, partition as history_partition, orphans
from tests.proxies.history import test_history_job_partition as jobs, test_history_partition as observations
from tests.proxies.history import test_retention_128 as active


class RetentionLimit(unittest.TestCase):
    def setUp(self):
        self.harness = active.SupersededChecks()
        self.addCleanup(self.harness.doCleanups)
        self.harness.setUp()  # Synthetic workspace and a network guard, including child CLI processes.
        self.case = self.harness.case
        self.cli = self.harness.cli
        self.output = ('--offline-copy', '--partition-into', self.case.part)
        self.flags = (*active.FLAGS, '--compress-cold')

    def seed(self):
        with closing(db.connect(self.case.path)) as conn:
            for age in range(120, 100, -1):
                self.case._check(conn, age, (jobs.LIVE,))
            self.case._check(conn, 1, (jobs.LIVE,))
            conn.commit()
        return self.case.path.stat().st_size - 1

    def test_exact_limit_real_cli_verified_archive_and_standard_restore(self):
        case = self.case
        self.seed()
        before = jobs._snapshot(case.home)
        args = (*self.output, *self.flags, '--max-active-bytes')
        small = case._cli(case.home, *args, 1)
        size = small['compact_database_bytes']
        self.assertEqual(small['status'], 'limit_unreachable')
        self.assertEqual(small['over_limit_bytes'], size - 1)
        self.assertIsNone(small['limit_preview'])
        self.assertTrue(small['retained_reasons']['latest_for_key'])
        self.assertLess(size, small['database_bytes_before'])
        ready = case._cli(case.home, *args, size)
        self.assertEqual(ready['status'], 'ready')
        self.assertTrue(ready['recovery_verified'])
        self.assertFalse(ready['published'])
        self.assertEqual(set(case.root.iterdir()), {case.home})
        result = case._cli(case.home, *args, size, '--confirm', ready['limit_preview'])
        self.assertEqual(result['status'], 'applied')
        self.assertTrue(result['published'] and result['recovery_verified'])
        self.assertEqual(result['moved_jobs'], ready['eligible_jobs'])
        self.assertEqual(result['moved'], ready['eligible_observations'])
        self.assertEqual(result['deleted'], 0)
        self.assertEqual((case.part / db.DB_FILENAME).stat().st_size, size)
        cold = case.part / history_partition.COMPRESSED_COLD
        self.assertEqual(cold.stat().st_size, ready['cold_database_bytes'])
        verified = subprocess.run(
            [sys.executable, '-m', 'proxy_workbench', 'history-archive', '--partition', str(case.part),
             '--verify', '--source-sha256', result['source_snapshot_sha256']],
            text=True, capture_output=True, timeout=30,
        )
        self.assertEqual(verified.returncode, 0, verified.stderr + verified.stdout)
        self.assertTrue(json.loads(verified.stdout)['verified'])
        case._restore(case.part)  # Compares full logical snapshot, row IDs and foreign keys.
        self.assertEqual(jobs._snapshot(case.home), before)
        print('Measured working bytes, limited bytes, cold bytes and moved jobs/observations:',
              result['database_bytes_before'], size, cold.stat().st_size, result['moved_jobs'], result['moved'])

    def test_token_binds_budget_selection_compression_destination_and_workspace(self):
        limit = self.seed()
        args = (*self.output, *self.flags, '--max-active-bytes', limit)
        before = jobs._snapshot(self.case.home)
        ticket = self.cli(*args)['limit_preview']
        ordinary = self.cli(*self.flags)['partition_preview']
        self.assertTrue(ticket and ordinary and ticket != ordinary)
        self.cli(*args, '--confirm', ordinary, expected=2)
        self.cli(*self.output, *self.flags, '--confirm', ticket, expected=2)
        for changed in (
            (*self.output, *self.flags, '--max-active-bytes', limit - 1),
            (*self.output, *self.flags, '--max-active-bytes', 1),
            (*self.output, *active.FLAGS, '--max-active-bytes', limit),
            (*self.output, jobs.INCLUDE, '--compress-cold', '--max-active-bytes', limit),
            ('--offline-copy', '--partition-into', self.case.root / 'other', *self.flags, '--max-active-bytes', limit),
        ):
            self.cli(*changed, '--confirm', ticket, expected=2)
        self.assertEqual(jobs._snapshot(self.case.home), before)
        (self.case.home / orphans.ANNOTATIONS).write_text('{"entries":{}}')
        self.cli(*args, '--confirm', ticket, expected=2)
        self.assertEqual(set(self.case.root.iterdir()), {self.case.home})

    def test_trial_failure_or_stale_copy_prevents_publication(self):
        args = (*self.output, *self.flags, '--max-active-bytes', self.seed())
        ticket = self.cli(*args)['limit_preview']
        with patch.object(history_archive, '_trial', side_effect=orphans.ReportError('trial failed')):
            self.cli(*args, '--confirm', ticket, expected=2)
        trial = history_archive._trial

        def changed(*params):
            result = trial(*params)
            (self.case.home / orphans.ANNOTATIONS).write_text('{"entries":{}}')
            return result

        with patch.object(history_archive, '_trial', changed):
            self.cli(*args, '--confirm', ticket, expected=2)
        self.assertEqual(set(self.case.root.iterdir()), {self.case.home})

    def test_blocked_unnecessary_and_invalid_operations_create_nothing(self):
        args = (*self.output, '--max-active-bytes')
        under = self.cli(*args, self.case.path.stat().st_size)
        self.assertEqual(under['status'], 'already_within_limit')
        self.assertIsNone(under['limit_preview'])
        blocked = self.cli(*args, 1)
        self.assertEqual(blocked['status'], 'partition_blocked')
        self.assertIn('no_eligible_history', blocked['partition_blockers'])
        self.assertIsNone(blocked['limit_preview'])
        for bad in (
            (*args, 0), (*args, -1), (*args, 1, '--confirm', 'invalid'),
            ('--max-active-bytes', 1, '--dry-run'),
            ('--max-active-bytes', 1, '--partition-into', self.case.part),
            ('--max-active-bytes', 1, '--offline-copy', '--partition-into', self.case.home / 'bad'),
        ):
            self.cli(*bad, expected=2)
        self.case.part.mkdir()
        self.cli(*args, 1, expected=2)
        self.assertEqual(list(self.case.part.iterdir()), [])


class ObservationLimit(unittest.TestCase):
    def test_v1_plain_partition_preserves_latest_and_restores_all(self):
        case = observations.HistoryPartitionTests()
        self.addCleanup(case.doCleanups)
        case.setUp()
        old, recent, latest = case._seed_standard_history()
        before = case._snapshot_dir()
        args = ('--offline-copy', '--partition-into', str(case.part_dir),
                '--max-active-bytes', str(case.path.stat().st_size - 1))
        preview = case._cli(*args)
        self.assertEqual(preview['status'], 'ready')
        result = case._cli(*args, '--confirm', preview['limit_preview'])
        self.assertEqual(result['moved'], len(old))
        with jobs._reader(case.part_dir / db.DB_FILENAME) as compact:
            self.assertEqual({row[0] for row in compact.execute('SELECT id FROM observations')}, {recent, latest})
        case._cli('--offline-copy', '--restore-partition-into', str(case.restored_db), data_dir=case.part_dir)
        with jobs._reader(case.path) as source, jobs._reader(case.restored_db) as restored:
            self.assertEqual(history_partition._full_snapshot_digest(source),
                             history_partition._full_snapshot_digest(restored))
        self.assertEqual(case._snapshot_dir(), before)

    def test_same_limit_on_three_recovery_points_over_52_synthetic_weeks(self):
        case = observations.HistoryPartitionTests()
        self.addCleanup(case.doCleanups)
        case.setUp()
        start = observations.NOW
        with closing(db.connect(case.path)) as conn:
            case._add_archived_public(conn, observations.PROXY)
        moved = 0
        sizes = []
        for quarter in range(1, 5):
            with closing(db.connect(case.path)) as conn:
                for week in range(13 * (quarter - 1) + 1, 13 * quarter + 1):
                    stamp = start + week * 7 * observations.DAY
                    case._insert_obs(conn, observations.PROXY, stamp, pad_bytes=16384)
            if quarter == 1:
                # A quarter of recent records plus two extra weeks of headroom.
                limit = case.path.stat().st_size + 2 * 16384
                continue
            folder = case.root / f'point-{week}'
            args = ('--offline-copy', '--partition-into', str(folder), '--max-active-bytes', str(limit))
            with patch.object(orphans.time, 'time', return_value=stamp):
                plan = case._cli(*args)
                self.assertEqual(plan['status'], 'ready', plan)
                result = case._cli(*args, '--confirm', plan['limit_preview'])
            compact = folder / db.DB_FILENAME
            sizes.append(compact.stat().st_size)
            self.assertLessEqual(sizes[-1], limit)
            moved += result['moved']
            self.assertEqual(result['kept_observations'] + moved, week)
            restored = case.root / f'recovered-{week}.sqlite3'
            case._cli('--offline-copy', '--restore-partition-into', str(restored), data_dir=folder)
            with jobs._reader(case.path) as source, jobs._reader(restored) as recovered:
                self.assertEqual(history_partition._full_snapshot_digest(source),
                                 history_partition._full_snapshot_digest(recovered))
            if quarter < 4:
                # Continue only on a complete independent copy, preserving every recovery point.
                case.home = shutil.copytree(case.home, case.root / f'continued-{week}',
                                            ignore=shutil.ignore_patterns(db.DB_FILENAME))
                case.path = case.home / db.DB_FILENAME
                shutil.copy2(compact, case.path)
        print('52 weeks, byte limit, working files at 26/39/52 weeks, archived observations:', limit, sizes, moved)
