"""Synthetic, offline checks of the job rows in a v2 history archive."""
from __future__ import annotations

import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from proxy_workbench.base.storage import db
from proxy_workbench.proxies.history import job_rows as rows
from tests.support.offline_guard import offline_network


class HistoryJobRowsTests(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.addCleanup(guard.collect_children)
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.source = self._connection()
        db._m4(self.source, None)
        db._m6(self.source, None)
        self.source.executescript("""
            INSERT INTO job(_rowid_,id,scope_json,profile_revision,created_at)
                VALUES(-8,'moved',X'00FF',9223372036854775807,0.125),(17,'kept',NULL,2,1.75);
            INSERT INTO job_item(_rowid_,job_id,item_id,access_revision,error_code)
                VALUES(0,'moved','x',1,NULL),(8,'moved','y',2,X'00'),(16,'kept','x',3,'ok');
            INSERT INTO job_event(_rowid_,job_id,seq,at,data_json)
                VALUES(21,'moved',1,1.125,'a'),(24,'moved',2,3,X'61'),(29,'kept',1,NULL,'b');
            INSERT INTO checkpoint(_rowid_,job_id,name,state_json)
                VALUES(33,'moved','first',''),(46,'kept','first',NULL);
        """)
        self.selected = {'job': (-8,), 'job_item': (0, 8), 'job_event': (21, 24), 'checkpoint': (33,)}
        self.work = self._connection()
        self.cold = self._connection()

    def _connection(self, path=':memory:'):
        conn = self.enterContext(closing(sqlite3.connect(path, isolation_level=None)))
        conn.execute('PRAGMA foreign_keys=ON')
        conn.row_factory = sqlite3.Row
        return conn

    def _split(self):
        self.source.backup(self.work)
        self.source.execute('PRAGMA query_only=ON')
        self.cold.execute('BEGIN')
        self.work.execute('BEGIN')
        rows.write(self.source, self.cold, self.selected)
        rows.prune(self.work, self.selected)
        self.assertTrue(self.work.in_transaction)
        self.assertTrue(self.cold.in_transaction)

    def test_round_trip_after_vacuum_with_exact_types_keys_and_rowids(self):
        self._split()
        self.cold.commit()
        self.work.commit()
        self.cold.execute('VACUUM')
        self.work.execute('VACUUM')
        rows.verify(self.source, self.work, self.cold, self.selected)
        self.assertEqual(rows.digest(self.source, self.selected), rows.digest(self.cold, cold=True))
        self.work.execute('BEGIN')
        rows.restore(self.work, self.cold)
        self.assertTrue(self.work.in_transaction)
        self.assertEqual(rows.digest(self.source), rows.digest(self.work))
        self.assertEqual(self.work.execute('PRAGMA foreign_key_check').fetchall(), [])
        self.work.rollback()
        rows.verify(self.source, self.work, self.cold, self.selected)

    def test_actual_migrated_schema_and_empty_selection(self):
        path = self.root / db.DB_FILENAME
        db.migrate(path, now=1700000000)
        source = self.enterContext(closing(db.connect(path, read_only=True)))
        selected = dict.fromkeys(rows.TABLES, ())
        rows.write(source, self.cold, selected)
        rows.verify(source, source, self.cold, selected)
        self.assertEqual(rows.digest(source, selected), rows.digest(self.cold, cold=True))

    def test_multiple_batches_and_empty_checkpoint(self):
        self.source.execute('DELETE FROM checkpoint')
        self.selected['checkpoint'] = ()
        ids = tuple(range(100, 2300, 2))
        self.source.executemany("INSERT INTO job_event(_rowid_,job_id,seq) VALUES(?,'moved',?)",
                                ((rid, rid) for rid in ids))
        self.selected['job_event'] += ids
        self._split()
        rows.verify(self.source, self.work, self.cold, self.selected)
        rows.restore(self.work, self.cold)
        self.assertEqual(rows.digest(self.source), rows.digest(self.work))

    def test_selection_must_be_explicit_sorted_unique_existing_sqlite_integers(self):
        for ids in ((8, 0), (0, 0), (False,), (8.0,), (1 << 63,), (99,), [0, 8]):
            with self.subTest(ids=ids), self.assertRaises(ValueError):
                rows.digest(self.source, dict(self.selected, job_item=ids))
        with self.assertRaises(ValueError):
            rows.digest(self.source, {})
        with self.assertRaises(ValueError):
            rows.prune(self.source, dict(self.selected, checkpoint=(71,)))

    def test_equal_counts_cannot_hide_wrong_selection_or_mutations(self):
        self._split()
        with self.assertRaises(ValueError):
            rows.verify(self.source, self.work, self.cold, dict(self.selected, job_event=(21, 29)))
        old = rows.digest(self.cold, cold=True)
        for conn, sql in (
            (self.cold, "UPDATE cold_job_event SET data_json='a' WHERE source_rowid=24"),
            (self.cold, 'UPDATE cold_job_event SET seq=1.0 WHERE source_rowid=21'),
            (self.cold, 'UPDATE cold_job SET source_rowid=-7'),
            (self.work, "UPDATE job_item SET error_code='changed'"),
            (self.work, "INSERT INTO job_event(_rowid_,job_id,seq) VALUES(21,'moved',1)"),
            (self.cold, "INSERT INTO cold_checkpoint(source_rowid) VALUES(88)"),
            (self.work, 'DELETE FROM checkpoint'),
        ):
            with self.subTest(sql=sql):
                conn.execute('SAVEPOINT before_mutation')
                conn.execute(sql)
                if conn is self.cold:
                    self.assertNotEqual(old, rows.digest(conn, cold=True))
                with self.assertRaises(ValueError):
                    rows.verify(self.source, self.work, self.cold, self.selected)
                conn.execute('ROLLBACK TO before_mutation')
                conn.execute('RELEASE before_mutation')

    def test_restore_refuses_rowid_primary_key_conflicts_and_type_coercion(self):
        self._split()
        before = rows.digest(self.work)
        for sql in ("UPDATE cold_job SET source_rowid=17", "UPDATE cold_job SET id='kept'"):
            with self.subTest(sql=sql):
                self.cold.execute('SAVEPOINT bad')
                self.cold.execute(sql)
                with self.assertRaises(sqlite3.IntegrityError):
                    rows.restore(self.work, self.cold)
                self.assertEqual(before, rows.digest(self.work))
                self.cold.execute('ROLLBACK TO bad')
                self.cold.execute('RELEASE bad')
        self.cold.execute("UPDATE cold_job SET profile_revision='42'")
        with self.assertRaises(ValueError):
            rows.restore(self.work, self.cold)

    def test_extra_columns_changed_key_foreign_keys_and_hidden_fields(self):
        changes = [
            'ALTER TABLE observations ADD COLUMN extra TEXT',
            'DROP TABLE job_item; CREATE TABLE job_item(job_id TEXT NOT NULL REFERENCES job(id), '
            'item_id TEXT NOT NULL, endpoint_id TEXT, access_id TEXT, access_revision INTEGER, '
            'state TEXT, observation_id TEXT, error_code TEXT, PRIMARY KEY(job_id, item_id)) WITHOUT ROWID',
            'CREATE TABLE ref(j TEXT REFERENCES job(id) ON DELETE CASCADE)',
            'DROP TABLE checkpoint; CREATE TABLE checkpoint(job_id TEXT, name TEXT, at REAL, '
            'state_json TEXT, PRIMARY KEY(name, job_id))',
            'DROP TABLE job_item; CREATE TABLE job_item(job_id TEXT NOT NULL, item_id TEXT NOT NULL, '
            'endpoint_id TEXT, access_id TEXT, access_revision INTEGER, state TEXT, observation_id TEXT, '
            'error_code TEXT, PRIMARY KEY(job_id, item_id))',
        ]
        if sqlite3.sqlite_version_info >= (3, 31):
            changes.append('ALTER TABLE job_event ADD COLUMN extra TEXT AS (job_id)')
        for sql in changes:
            with self.subTest(sql=sql):
                conn = self._connection()
                self.source.backup(conn)
                conn.executescript(sql)
                with self.assertRaises((ValueError, sqlite3.Error)):
                    rows.validate_source(conn)

    def test_reject_cold_schema_change_before_restore(self):
        self._split()
        self.cold.execute('ALTER TABLE cold_checkpoint ADD COLUMN hidden_data')
        with self.assertRaises(ValueError):
            rows.digest(self.cold, cold=True)
        with self.assertRaises(ValueError):
            rows.restore(self.work, self.cold)
        self.assertIsNone(self.work.execute("SELECT id FROM job WHERE id='moved'").fetchone())
