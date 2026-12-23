"""Deleted credential bytes, logical identity and recovery from synthetic SQLite snapshots."""
from contextlib import closing
from pathlib import Path
import sqlite3
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from proxy_workbench.base.storage import db
from tests.support.offline_guard import offline_network


MARKER = 'pwg_' + 'DELETED_DEVICE_GRANT_'.ljust(43, 'X')


class BackupWalTests(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))

    def fixture(self, path, mode='WAL', secure='OFF'):
        db.migrate(path)
        conn = self.enterContext(closing(sqlite3.connect(path, isolation_level=None)))
        self.assertEqual(conn.execute(f'PRAGMA journal_mode={mode}').fetchone()[0], mode.lower())
        conn.execute('PRAGMA wal_autocheckpoint=0')
        conn.execute(f'PRAGMA secure_delete={secure}')
        conn.executescript('''
            CREATE TABLE legacy_event (code TEXT);
            CREATE TABLE event_seq (id INTEGER PRIMARY KEY AUTOINCREMENT, data TEXT);
            CREATE TABLE by_code (code TEXT PRIMARY KEY, detail BLOB) WITHOUT ROWID;
            INSERT INTO by_code VALUES ('ok', x'00FF');
            CREATE VIEW first_event AS SELECT rowid, code FROM legacy_event ORDER BY rowid LIMIT 1;
            INSERT INTO job_event(rowid, job_id, seq, code) VALUES (9, 'job', 2, 'start'),(25, 'job', 8, 'done');
            INSERT INTO legacy_event(rowid, code) VALUES (7, 'first'), (101, 'last');
            INSERT INTO event_seq(id, data) VALUES (14, 'kept'), (95, 'gone');
            DELETE FROM event_seq WHERE id=95;
        ''')
        # Include both an unused slot in a live page and released overflow pages.
        conn.execute('INSERT INTO legacy_event(rowid, code) VALUES (12, ?)', (MARKER * 3,))
        conn.execute("INSERT INTO profiles(id, config) VALUES ('old', ?)", (MARKER * 2800,))
        conn.execute('DELETE FROM legacy_event WHERE rowid=12')
        conn.execute("DELETE FROM profiles WHERE id='old'")
        self.assertGreater(conn.execute('PRAGMA freelist_count').fetchone()[0], 0)
        return conn

    def inspect(self, source, copy):
        self.assertTrue(db.verify_backup(copy))
        for file in Path(copy.path).parent.iterdir():
            self.assertTrue(file.is_file())
            self.assertFalse(MARKER.encode() in file.read_bytes())
        with closing(sqlite3.connect(Path(copy.path).as_uri() + '?mode=ro', uri=True)) as conn:
            for sql in ('SELECT type,name,tbl_name,sql FROM sqlite_master ORDER BY type,name',
                        'SELECT rowid,code FROM legacy_event ORDER BY rowid', 'SELECT * FROM first_event',
                        'SELECT rowid,* FROM job_event ORDER BY rowid', 'SELECT * FROM by_code',
                        'SELECT * FROM event_seq', 'SELECT * FROM sqlite_sequence ORDER BY name'):
                self.assertEqual(conn.execute(sql).fetchall(), source.execute(sql).fetchall())
            self.assertEqual(conn.execute('PRAGMA foreign_key_check').fetchall(), [])

    def test_backup_and_direct_restore_matrix(self):
        for mode in ('WAL', 'DELETE'):
            for secure in ('ON', 'OFF'):
                with self.subTest(mode=mode, secure=secure):
                    folder = self.home / (mode + secure)
                    path = folder / db.DB_FILENAME
                    conn = self.fixture(path, mode, secure)
                    snapshot = {p: db.sha256_file(p) for p in (path, Path(str(path) + '-wal')) if p.exists()}
                    if secure == 'OFF':
                        self.assertTrue(any(MARKER.encode() in p.read_bytes() for p in snapshot))
                    for key, source in [('connection', conn), ('path', path)]:
                        self.inspect(conn, db.create_backup(source, folder / key, reason='manual', verify=True))
                    result = db.restore(path, folder / 'restore', apply=True)
                    self.assertTrue(result.verified)
                    self.inspect(conn, result.manifest)
                    self.assertEqual(snapshot, {p: db.sha256_file(p) for p in snapshot})
                    self.assertEqual(conn.execute('PRAGMA secure_delete').fetchone()[0], int(secure == 'ON'))

    def test_legacy_backup_api_does_not_close_rowid_gaps(self):
        conn = self.fixture(self.home / db.DB_FILENAME)
        with patch.object(sqlite3, 'sqlite_version_info', (3, 26, 0)):
            backup = db.create_backup(conn, self.home / 'backup', verify=True)
        self.assertEqual(backup.tool, 'backup API')
        self.inspect(conn, backup)

    def test_refuse_before_raw_copy_if_space_only_covers_the_final_file(self):
        path = self.home / db.DB_FILENAME
        conn = self.fixture(path)
        size = conn.execute('PRAGMA page_size').fetchone()[0] * conn.execute('PRAGMA page_count').fetchone()[0]
        target = self.home / 'restore'
        with patch.object(db.shutil, 'disk_usage', return_value=SimpleNamespace(free=size)):
            with self.assertRaisesRegex(db.BackupError, 'not enough disk space'):
                db.restore(path, target, apply=True)
        self.assertFalse(target.exists() and list(target.iterdir()))

    def test_failed_identity_check_discards_rebuilt_and_raw_files(self):
        path = self.home / db.DB_FILENAME
        self.fixture(path)
        target = self.home / 'restore'
        compare = db._matching_snapshot

        def change_before_comparison(source, copy):
            staged = copy.execute('PRAGMA database_list').fetchone()[2]
            with closing(sqlite3.connect(staged, isolation_level=None)) as other:
                other.execute(change)
            return compare(source, copy)

        for change in ('UPDATE legacy_event SET rowid=9 WHERE rowid=7', 'DROP VIEW first_event',
                       'UPDATE event_seq SET data=NULL', 'DELETE FROM sqlite_sequence'):
            with self.subTest(change=change), patch.object(db, '_matching_snapshot', side_effect=change_before_comparison):
                with self.assertRaisesRegex(db.BackupError, 'differs from its source'):
                    db.restore(path, target, apply=True)
                self.assertFalse(target.exists() and list(target.iterdir()))
