"""Simultaneous GUI requests must see a single complete database startup."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch

from proxy_workbench.base.storage import db
from tests.support.workbench_support import legacy_database


class StartupRaceTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "fixture" / db.DB_FILENAME

    def _open_together(self):
        start = threading.Barrier(8, timeout=10)

        def request(index):
            start.wait()
            connection, report = db.open_db(self.path)
            with closing(connection):
                db.assert_current(connection)
                versions = [row[0] for row in connection.execute(
                    "SELECT version FROM schema_migrations ORDER BY version")]
                self.assertEqual(versions, list(range(db.SCHEMA_VERSION + 1)))
                return report.status

        with ThreadPoolExecutor(max_workers=start.parties) as workers:
            return list(workers.map(request, range(start.parties)))

    def test_simultaneous_first_open_creates_once_without_backing_up_half_built_schema(self):
        self.assertCountEqual(self._open_together(), ["created"] + ["current"] * 7)
        self.assertFalse((self.path.parent / db.BACKUP_DIRNAME).exists())

    def test_simultaneous_upgrade_takes_one_verified_snapshot(self):
        with closing(legacy_database(self.path)) as conn:
            conn.execute("INSERT INTO candidates VALUES ('http://192.0.2.1:8080')")
            conn.commit()
        self.assertCountEqual(self._open_together(), ["migrated"] + ["current"] * 7)
        (manifest,) = db.list_backups(self.path.parent / db.BACKUP_DIRNAME)
        self.assertTrue(db.verify_backup(manifest))
        self.assertEqual(manifest.schema_version, 0)
        with closing(db.connect(self.path, read_only=True)) as conn:
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM candidates").fetchone()[0], 1)

    def test_an_external_schema_change_during_backup_is_still_refused(self):
        legacy_database(self.path).close()
        create_backup = db.create_backup

        def replace_version(*args, **kwargs):
            manifest = create_backup(*args, **kwargs)
            with closing(db.connect(self.path)) as writer:
                writer.execute(f"PRAGMA user_version={db.SCHEMA_VERSION + 1}")
            return manifest

        with patch.object(db, "create_backup", side_effect=replace_version):
            with self.assertRaises(db.DbError) as caught:
                db.open_db(self.path)
        self.assertEqual(caught.exception.code, db.E_MIGRATION_FAILED)
        self.assertEqual(db.current_version(self.path), db.SCHEMA_VERSION + 1)
