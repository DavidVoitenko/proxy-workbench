"""Measure destructive retention only in isolated disposable databases."""
from contextlib import closing
import sqlite3
import unittest

from proxy_workbench import db
from tests import test_history_job_partition as fixture
from tests.test_retention_year import bench


class JobLinks(unittest.TestCase):
    def test_retention_can_expire_old_results_without_breaking_a_finished_job(self):
        case = fixture.HistoryJobPartitionTests()
        self.addCleanup(case.doCleanups)
        case.setUp()
        with closing(db.connect(case.path)) as conn:
            standalone = case._measure(conn, case.now - 180 * fixture.DAY, fixture.A, None)[1]
            conn.commit()
            attached = {row[0] for row in conn.execute(
                'SELECT observation_id FROM job_item WHERE observation_id IS NOT NULL')}
            self.assertTrue(attached)
            policy = db.RetentionPolicy(expired_only=False, keep_newest=1)
            preview = db.retention_preview(conn, policy, now=case.now)
            result = db.apply_retention(conn, policy, now=case.now)
            remaining = {row[0] for row in conn.execute('SELECT id FROM observations')}
            self.assertEqual(len(attached - remaining), 0)
            self.assertNotIn(standalone, remaining)
            self.assertEqual(preview.rows_for('observations'), 1)
            self.assertEqual(dict(result.deleted)['observations'], 1)
            self.assertEqual(conn.execute('SELECT count(*) FROM results').fetchone()[0], 1)

    def test_old_schema_without_links_still_expires_unattached_observations(self):
        with closing(sqlite3.connect(':memory:', isolation_level=None)) as conn:
            conn.execute('CREATE TABLE observations(id TEXT, finished_at REAL)')
            conn.execute('CREATE TABLE job_item(job_id TEXT)')
            conn.executemany('INSERT INTO observations VALUES(?, ?)', [('a', 1), ('b', 2)])
            result = db.apply_retention(conn, db.RetentionPolicy(keep_newest=1), now=3)
            self.assertEqual(dict(result.deleted), {'observations': 1})


class RetentionBounds(unittest.TestCase):
    def test_limit_flags_must_be_combined_and_positive(self):
        for options in (dict(retention_keep=1), dict(retention_keep=1, retention_budget_bytes=2),
                        dict(retention_keep=0, retention_budget_bytes=2, compress_cold=True)):
            with self.assertRaisesRegex(ValueError, 'retention-budget-bytes'):
                bench.benchmark(**options)

    def test_loss_and_overrun_are_visible_and_original_is_unchanged(self):
        case = fixture.HistoryJobPartitionTests()
        self.addCleanup(case.doCleanups)
        case.setUp()
        with closing(db.connect(case.path)) as conn:
            standalone = case._measure(conn, case.now - 180 * fixture.DAY, fixture.A, None)[1]
            conn.commit()
        before = fixture._snapshot(case.home)
        trial = bench._retention_probe(case.path, 1, case.now, 1, {standalone})
        self.assertEqual(fixture._snapshot(case.home), before)
        self.assertEqual(trial['protected_observations_lost'], 1)
        self.assertEqual(trial['results'], 1)
        self.assertEqual(trial['observations'], trial['job_linked_observations'])
        self.assertFalse(trial['within_row_limit'])
        row = dict(database_bytes=100, cumulative_original_bytes=40, cumulative_partition_dirs_bytes=30,
                   cumulative_cold_bytes=12, cumulative_manifest_bytes=3, total_with_originals_bytes=175)
        limit = trial['working_bytes'] + 166
        result = bench._retention_bounds([trial], [None, row], [dict(week=1, saved_bytes=8)], 1, limit)
        self.assertEqual((result['first_over_bytes'], result['first_over_rows']), (1, 1))
        self.assertFalse(result['within_limits'])
        self.assertFalse(result['lossless'])
        self.assertEqual(result['peak_bytes'], limit + 1)
        self.assertEqual(trial['retained_copies_bytes'], 155)
        self.assertEqual(trial['gzip_history_bytes'], 7)
