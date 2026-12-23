"""Measure destructive retention only in isolated disposable databases."""
from contextlib import closing
import json
import sqlite3
import unittest

from proxy_workbench.base.storage import db
from proxy_workbench.proxies.history import orphans
from tests.proxies.history import test_history_job_partition as fixture
from tests.proxies.history.test_retention_year import bench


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


class ProtectedRetention(unittest.TestCase):
    def setUp(self):
        self.case = fixture.HistoryJobPartitionTests()
        self.addCleanup(self.case.doCleanups)
        self.case.setUp()
        self.policy = db.RetentionPolicy(expired_only=False, keep_newest=1, protect_history=True)

    def test_only_standalone_archive_observation_is_eligible(self):
        case = self.case
        with closing(db.connect(case.path)) as conn:
            ids = [case._measure(conn, case.now - day * fixture.DAY, fixture.A, None)[1]
                   for day in (195, 190, 185, 180)]
            public = case._measure(conn, case.now - 180 * fixture.DAY, fixture.LIVE, None)[1]
            conn.execute("INSERT INTO audit_log(at,operation,object_kind,object_id) VALUES (?,'read','observation',?)",
                         (case.now, ids[0]))
            conn.execute('INSERT INTO checkpoint(job_id,name,at,state_json) VALUES(?,?,?,?)',
                         (case.latest, 'held', case.now, json.dumps({'observation_id': ids[1]})))
            conn.execute('INSERT INTO export_artifact(id,kind,collection_id,manifest_json) VALUES(?,?,?,?)',
                         ('held', 'csv', fixture.BASE, json.dumps({'nested': {'observations': [ids[2]]}})))
            conn.commit()
            original = {row[0] for row in conn.execute('SELECT id FROM observations')}
            preview = db.retention_preview(conn, self.policy, now=case.now)
            self.assertEqual(preview.rows_for('observations'), 1)
            self.assertEqual(preview.rows_for('results'), 0)
            report = db.apply_retention(conn, self.policy, now=case.now, expected_counts={'observations': 1})
            self.assertEqual(dict(report.deleted), {'observations': 1})
            remaining = {row[0] for row in conn.execute('SELECT id FROM observations')}
            self.assertEqual(original - remaining, {ids[3]})
            self.assertIn(public, remaining)
            self.assertEqual(db.retention_preview(conn, self.policy, now=case.now).total_rows, 0)

    def test_changed_marks_and_ambiguous_evidence_refuse_without_deleting(self):
        case = self.case
        with closing(db.connect(case.path)) as conn:
            held = case._measure(conn, case.now - 180 * fixture.DAY, fixture.A, None)[1]
            conn.commit()
            self.assertEqual(db.retention_preview(conn, self.policy, now=case.now).total_rows, 1)
            marks = case.home / orphans.ANNOTATIONS
            marks.write_text(json.dumps({'entries': {fixture.A: {}}}))
            self.assertEqual(db.retention_preview(conn, self.policy, now=case.now).total_rows, 0)
            with self.assertRaises(db.RetentionError):
                db.apply_retention(conn, self.policy, now=case.now, expected_counts={'observations': 1})
            trial = bench._retention_probe(case.path, 1, case.now, 1, {held}, protect_history=True)
            self.assertEqual(trial['protected_observations_lost'], 0)
            marks.write_text('{')
            for operation in (db.retention_preview, db.apply_retention):
                with self.assertRaises(db.RetentionError):
                    operation(conn, self.policy, now=case.now)
            self.assertTrue(conn.execute('SELECT id FROM observations WHERE id=?', (held,)).fetchone())
            self.assertFalse(conn.in_transaction)

    def test_other_membership_and_unverified_personal_store_keep_the_record(self):
        case = self.case
        with closing(db.connect(case.path)) as conn:
            held = case._measure(conn, case.now - 180 * fixture.DAY, fixture.A, None)[1]
            collection = db.create_collection(conn, 'Private', kind='private')
            db.add_member(conn, collection, db.endpoint_id(fixture.A), origin='manual')
            conn.commit()
            self.assertEqual(db.retention_preview(conn, self.policy, now=case.now).total_rows, 0)
            self.assertFalse(db.apply_retention(conn, self.policy, now=case.now).deleted)
            (case.home / 'personal.pwv').touch()
            for operation in (db.retention_preview, db.apply_retention):
                with self.assertRaises(db.RetentionError):
                    operation(conn, self.policy, now=case.now)
            self.assertTrue(conn.execute('SELECT 1 FROM observations WHERE id=?', (held,)).fetchone())
            self.assertFalse(conn.in_transaction)

    def test_protected_mode_refuses_incomplete_schema(self):
        with closing(sqlite3.connect(':memory:', isolation_level=None)) as conn:
            conn.execute('CREATE TABLE observations(id TEXT, finished_at REAL)')
            conn.executemany('INSERT INTO observations VALUES(?, ?)', [('a', 1), ('b', 2)])
            for operation in (db.retention_preview, db.apply_retention):
                with self.assertRaises(db.RetentionError):
                    operation(conn, self.policy, now=3)
            self.assertEqual(conn.execute('SELECT count(*) FROM observations').fetchone()[0], 2)
