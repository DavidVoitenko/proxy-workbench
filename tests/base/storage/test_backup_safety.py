"""Offline regression cases for the public SQLite backup and upgrade paths."""
from contextlib import closing
import json
import os
from pathlib import Path
import sqlite3
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from proxy_workbench.base.storage import db
from tests.support.workbench_support import legacy_database


CANARY = "fixture-only-NOROUTE-12345"


class BackupSafetyTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        home = Path(temp.name)
        self.path = home / db.DB_FILENAME
        self.backups = home / db.BACKUP_DIRNAME

    def test_legacy_userinfo_blocks_migration_before_any_disk_copy(self):
        with closing(legacy_database(self.path)) as conn:
            conn.execute("INSERT INTO candidates VALUES (?)", (f"http://u:{CANARY}@192.0.2.1:8080",))
            conn.commit()
        before = self.path.read_bytes()
        with patch.object(db, "_copy_consistently") as copy:
            with self.assertRaises(db.BackupError) as caught:
                db.open_db(self.path)
            copy.assert_not_called()
        self.assertNotIn(CANARY, str(caught.exception))
        self.assertEqual(self.path.read_bytes(), before)
        self.assertEqual(list(self.backups.iterdir()), [])

    def test_unprotected_values_in_profiles_sources_and_notifications_block_manual_copy(self):
        db.migrate(self.path)
        with closing(db.connect(self.path)) as conn:
            for field, value in (
                    ("config", {"provider_token": CANARY}),
                    ("config", {"provider": {"key": CANARY}}),
                    ("config", {"apiKey": CANARY}),
                    ("config", {"headers": {"X-Api-Key": CANARY}}),
                    ("config", {"proxy": {"password": CANARY}}),
                    ("config", {"mixed": [{"url": f"http://u:{CANARY}@192.0.2.2:3128"}]}),
                    ("config", {"note": "pwk_000000000000_" + CANARY}),
                    ("final_url", f"https://example.invalid/list?provider_token={CANARY}"),
                    ("final_url", f"https://example.invalid/list?api%5Fkey={CANARY}"),
                    ("final_url", f"https://hooks.example.invalid/services/{CANARY}"),
                    ("notifications_json", {"webhook": {"label": f"https://example.invalid/{CANARY}"}})):
                with self.subTest(field=field, shape=str(value)[:20]):
                    if field == "config":
                        conn.execute("INSERT INTO profiles(id,config) VALUES ('p',?)", (json.dumps(value),))
                    elif field == "final_url":
                        conn.execute("INSERT INTO source_state(source_id,endpoint_id,final_url) "
                                     "VALUES ('s','e',?)", (value,))
                    else:
                        conn.execute("INSERT INTO schedules(id,notifications_json) VALUES ('s',?)",
                                     (json.dumps(value),))
                    with self.assertRaises(db.BackupError) as caught:
                        db.create_backup(conn, self.backups, reason="manual", verify=True)
                    self.assertNotIn(CANARY, str(caught.exception))
                    self.assertEqual(list(self.backups.iterdir()), [])
                    for table in ("profiles", "source_state", "schedules"):
                        conn.execute(f"DELETE FROM {table}")

    def test_a_folder_with_an_at_sign_behind_a_drive_letter_is_no_login_and_password(self):
        # A kit for Windows in `D:\@Programs`, or a person whose folder is `C:\Users\name@company`.
        home = self.path.parent / ("@Programs" if os.name == "nt" else "D:\\@Programs")
        home.mkdir()
        path = home / db.DB_FILENAME
        db.migrate(path)
        manifest = db.create_backup(path, home / db.BACKUP_DIRNAME, reason="manual", verify=True)
        self.assertTrue(db.restore(manifest.path, home / "back", apply=True).verified)
        for value in (f"http://u:{CANARY}@192.0.2.1:8080", f"/data/u:{CANARY}@192.0.2.1"):
            self.assertTrue(db.path_contains_credential(value))

    def test_verified_copy_keeps_references_hashes_labels_and_excludes_deleted_data(self):
        db.migrate(self.path)
        with closing(db.connect(self.path)) as conn:
            conn.execute("PRAGMA secure_delete=OFF")
            conn.execute("INSERT INTO profiles(id,config) VALUES ('gone',?)", (CANARY * 1000,))
            conn.execute("DELETE FROM profiles")
            settings = {"token_ref": "sec_" + 32 * "a", "secret_hash": 64 * "c",
                        "webhook": {"label": "work", "enabled": True}, "password": "***",
                        "headers": {"Authorization": "href-" + 16 * "b"}, "pass": True,
                        "note": "password token webhook", "secret": "vault://workbench/example"}
            conn.execute("INSERT INTO profiles(id,config) VALUES ('safe',?)", (json.dumps(settings),))
            manifest = db.create_backup(conn, self.backups, reason="manual", verify=True)
        for file in self.backups.iterdir():
            self.assertNotIn(CANARY.encode(), file.read_bytes())
        with closing(db.connect(manifest.path, read_only=True)) as copy:
            self.assertEqual(json.loads(copy.execute("SELECT config FROM profiles").fetchone()[0]), settings)

    def test_old_sqlite_fallback_does_not_restore_deleted_secrets(self):
        db.migrate(self.path)
        with closing(db.connect(self.path)) as conn:
            conn.execute("PRAGMA secure_delete=OFF")
            conn.execute("INSERT INTO profiles(id,config) VALUES ('gone',?)", (CANARY * 1000,))
            conn.execute("DELETE FROM profiles")
            with patch.object(sqlite3, "sqlite_version_info", (3, 26, 0)):
                manifest = db.create_backup(conn, self.backups, verify=True)
        self.assertEqual(manifest.tool, "backup API")
        self.assertNotIn(CANARY.encode(), Path(manifest.path).read_bytes())

    def test_repeated_auto_names_do_not_collide_or_replace_a_backup(self):
        db.migrate(self.path)
        first = db.create_backup(self.path, self.backups, now=1234)
        second = db.create_backup(self.path, self.backups, now=1234)
        self.assertNotEqual(first.path, second.path)
        self.assertTrue(db.verify_backup(first))
        self.assertTrue(db.verify_backup(second))

    def test_preview_and_rebind_errors_do_not_quote_legacy_values(self):
        db.migrate(self.path)
        old = f"https://example.invalid/list?token={CANARY}"
        with closing(db.connect(self.path)) as conn:
            endpoint = db.upsert_endpoint(conn, "http://192.0.2.1:8080")
            conn.execute("INSERT INTO accesses(id,endpoint_id,mode,secret_ref,access_revision) "
                         "VALUES ('one',?,'private',?,1)", (endpoint, old))
        preview = db.restore_preview(self.path, self.path.parent / "restored")
        self.assertNotIn(CANARY, repr(preview.to_dict()))
        with self.assertRaises(db.DbError) as caught:
            db.rebind_secrets(self.path, {old: ""})
        self.assertNotIn(CANARY, str(caught.exception))

    def test_concurrent_commit_before_sqlite_snapshot_is_checked(self):
        db.migrate(self.path)
        copy = db._copy_consistently

        def write_then_copy(conn, target):
            with closing(db.connect(self.path)) as other:
                other.execute("INSERT INTO profiles(id,config) VALUES ('p',?)",
                              (json.dumps({"password": CANARY}),))
            return copy(conn, target)

        with patch.object(db, "_copy_consistently", side_effect=write_then_copy):
            with self.assertRaises(db.BackupError):
                db.create_backup(self.path, self.backups, reason="manual")
        self.assertEqual(list(self.backups.iterdir()), [])

    def test_newer_delete_journal_database_is_refused_before_wal_switch(self):
        with closing(sqlite3.connect(self.path)) as conn:
            conn.execute(f"PRAGMA user_version={db.SCHEMA_VERSION + 1}")
        before = self.path.read_bytes()
        with self.assertRaises(db.DbVersionError) as caught:
            db.open_db(self.path)
        self.assertEqual(caught.exception.code, db.E_VERSION_AHEAD)
        self.assertIn("backup", str(caught.exception))
        self.assertEqual(self.path.read_bytes(), before)
        self.assertFalse(self.backups.exists())

    def test_full_or_unavailable_disk_does_not_start_an_upgrade(self):
        with closing(legacy_database(self.path)) as conn:
            conn.commit()
        before = self.path.read_bytes()
        for failure in (SimpleNamespace(free=0), OSError("unavailable")):
            with self.subTest(failure=failure), patch.object(db.shutil, "disk_usage", side_effect=[failure]):
                with self.assertRaises(db.DbError) as caught:
                    db.open_db(self.path)
                self.assertEqual(caught.exception.code, db.E_MIGRATION_FAILED)
                self.assertFalse(self.backups.exists())
                self.assertEqual(self.path.read_bytes(), before)

    def test_space_consumed_by_backup_is_rechecked_before_writing(self):
        legacy_database(self.path).close()
        before = self.path.read_bytes()
        ample = SimpleNamespace(free=1 << 30)
        with patch.object(db.shutil, "disk_usage", side_effect=[ample, ample, SimpleNamespace(free=0)]):
            with self.assertRaises(db.DbError):
                db.open_db(self.path)
        self.assertEqual(self.path.read_bytes(), before)
        self.assertTrue(db.verify_backup(db.list_backups(self.backups)[0]))

    def test_unwritable_or_unverified_backup_prevents_migration(self):
        legacy_database(self.path).close()
        before = self.path.read_bytes()
        occupied = self.path.parent / "occupied"
        occupied.write_bytes(b"fixture")
        with self.assertRaises(db.BackupError):
            db.open_db(self.path, backup_dir=occupied)
        self.assertEqual(occupied.read_bytes(), b"fixture")
        with patch.object(db, "verify_backup", return_value=False):
            with self.assertRaises(db.BackupError):
                db.open_db(self.path)
        self.assertEqual(list(self.backups.iterdir()), [])
        self.assertEqual(self.path.read_bytes(), before)

    def test_sqlite_auto_rollback_does_not_hide_disk_error(self):
        legacy_database(self.path).close()

        def run_out(conn, context):
            conn.execute("CREATE TABLE interrupted (id INTEGER)")
            conn.rollback()
            raise sqlite3.OperationalError("database or disk is full")

        with patch.object(db, "MIGRATIONS", (db.Migration(0, "test", run_out),)):
            with self.assertRaises(db.DbError) as caught:
                db.open_db(self.path)
        self.assertIn("disk is full", str(caught.exception))
        with closing(db.connect(self.path, read_only=True)) as reader:
            self.assertNotIn("interrupted", db.tables(reader))
            self.assertEqual(db.read_header(reader)[0], 0)
