"""Exercise the API and database startup in independent Python interpreters."""
from contextlib import closing
import multiprocessing
import os
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench.base.storage import db, db_startup
from tests.support.offline_guard import offline_network


def _worker(path, entry, owner, pipe):
    with pipe, offline_network() as attempts:
        if owner:
            # Expose the exact window in which a second API saw version 16.
            step = db.MIGRATIONS[17]

            def pause(conn, context):
                pipe.send(db.read_header(conn))
                if pipe.recv() == "crash":
                    os._exit(17)  # No finally, COMMIT or explicit unlock.
                step.apply(conn, context)

            db.MIGRATIONS = (*db.MIGRATIONS[:17], db.Migration(17, step.name, pause), *db.MIGRATIONS[18:])

        open_db = db.open_db
        statuses = []

        def observe(*args, **kwargs):
            pipe.send("opening")
            conn, report = open_db(*args, **kwargs)
            statuses.append(report.status)
            return conn, report

        if entry == "api":
            from proxy_workbench.web.api import server as api
            with patch.object(db, "open_db", observe):
                server = api.make_api_server(path.parent, host="127.0.0.1", port=0, execute_jobs=False)
                server.server_close()
        elif entry == "open":
            observe(path)[0].close()
        else:
            pipe.send("opening")
            statuses.append(db.migrate(path.parent).status)
        if attempts:
            raise AssertionError(attempts)
        with closing(db.connect(path, read_only=True)) as conn:
            db.assert_current(conn)
            versions = [row[0] for row in conn.execute("SELECT version FROM schema_migrations ORDER BY version")]
            if versions != list(range(db.SCHEMA_VERSION + 1)):
                raise AssertionError(versions)
        pipe.send(statuses)


class ProcessStartup(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.folder = self.home / "profile"
        self.folder.mkdir()
        self.path = self.folder / db.DB_FILENAME
        self.backups = self.folder / db.BACKUP_DIRNAME
        home = str(self.home)
        self.enterContext(patch.dict(os.environ, HOME=home, TMPDIR=home, TMP=home, TEMP=home,
                                     PROXY_WORKBENCH_DATA=str(self.folder)))

    def receive(self, pipe):
        self.assertTrue(pipe.poll(20), "startup worker stalled")
        return pipe.recv()

    def start(self, entry, *, owner=False):
        ctx = multiprocessing.get_context("spawn")
        main, worker = ctx.Pipe()
        process = ctx.Process(target=_worker, args=(self.path, entry, owner, worker))
        process.start()
        worker.close()
        self.addCleanup(main.close)
        self.addCleanup(process.close)
        self.addCleanup(process.join, 5)
        self.addCleanup(lambda: process.terminate() if process.is_alive() else None)
        self.assertEqual(self.receive(main), "opening")
        if owner:
            self.assertEqual(self.receive(main), (16, db.APPLICATION_ID))
        return main, process

    def finish(self, worker, status):
        pipe, process = worker
        self.assertEqual(self.receive(pipe), [status])
        process.join(10)
        self.assertEqual(process.exitcode, 0)

    def concurrent(self, entry, expected):
        first = self.start(entry, owner=True)
        second = self.start(entry)
        third = self.start("migrate")
        first[0].send("continue")
        self.finish(first, expected)
        self.finish(second, "current")
        self.finish(third, "current")

    def snapshot(self, version):
        manifest, = db.list_backups(self.backups)
        self.assertTrue(db.verify_backup(manifest))
        self.assertEqual(manifest.schema_version, version)
        self.assertEqual(set(self.backups.iterdir()), {Path(manifest.path), db.manifest_path(manifest.path)})
        return manifest

    def test_api_processes_and_migrator_do_not_copy_a_partial_install(self):
        self.concurrent("api", "created")
        self.assertFalse(self.backups.exists())

    def test_one_verified_legacy_backup_for_all_processes(self):
        from tests.support.workbench_support import legacy_database

        with closing(legacy_database(self.path)) as conn:
            conn.execute("INSERT INTO candidates VALUES ('http://192.0.2.1:8080')")
            conn.commit()
        self.concurrent("open", "migrated")
        manifest = self.snapshot(0)
        for path in (self.path, manifest.path):
            with closing(db.connect(path, read_only=True)) as conn:
                self.assertEqual(conn.execute("SELECT proxy FROM candidates").fetchone()[0], "http://192.0.2.1:8080")

    def test_timeout_and_abrupt_exit_keep_the_last_commit_recoverable(self):
        pipe, owner = self.start("open", owner=True)
        with patch.object(db_startup, "WAIT_SECONDS", 0.1):
            with self.assertRaises(db.DbError) as caught:
                db.migrate(self.path)
        self.assertEqual(caught.exception.code, db.E_MIGRATION_FAILED)
        self.assertIn("timed out", caught.exception.message)
        self.assertFalse(self.backups.exists())
        follower = self.start("open")
        pipe.send("crash")
        owner.join(10)
        self.assertEqual(owner.exitcode, 17)
        self.finish(follower, "migrated")
        self.snapshot(16)

    def test_current_or_refused_database_leaves_no_files_in_a_closed_profile(self):
        db.migrate(self.path)
        for pragma, error in ((None, None), ("user_version=500", db.DbVersionError),
                              ("application_id=1234", db.DbForeignError)):
            with self.subTest(pragma=pragma):
                if pragma:
                    with closing(sqlite3.connect(self.path)) as conn:
                        conn.execute("PRAGMA " + pragma)
                before = self.path.read_bytes()
                if error:
                    with self.assertRaises(error):
                        db.open_db(self.path)
                else:
                    self.assertEqual(db.migrate(self.path, create=False).status, "current")
                self.assertEqual(list(self.folder.iterdir()), [self.path])
                self.assertEqual(self.path.read_bytes(), before)
        missing = self.folder / "absent" / db.DB_FILENAME
        with self.assertRaises(db.DbError) as caught:
            db.open_db(missing, create=False)
        self.assertEqual(caught.exception.code, db.E_PATH_CONFLICT)
        self.assertFalse(missing.parent.exists())

    @unittest.skipUnless(os.name == "posix", "POSIX permissions")
    def test_current_schema_is_readable_without_profile_write_access(self):
        db.migrate(self.path)
        self.folder.chmod(0o500)
        self.addCleanup(self.folder.chmod, 0o700)
        self.path.chmod(0o400)
        self.assertEqual(db.migrate(self.path, create=False).status, "current")
        self.assertEqual(list(self.folder.iterdir()), [self.path])

    def test_uncheckpointed_newer_header_takes_priority_over_the_main_file(self):
        db.migrate(self.path)
        with closing(db.connect(self.path)) as writer:
            writer.execute("PRAGMA wal_autocheckpoint=0")
            writer.execute(f"PRAGMA user_version={db.SCHEMA_VERSION + 1}")
            with self.assertRaises(db.DbVersionError):
                db.migrate(self.path)
        self.assertFalse(self.backups.exists())

    def test_same_version_replacement_during_backup_is_not_migrated(self):
        from tests.support.workbench_support import legacy_database

        legacy_database(self.path).close()
        replacement = self.home / "replacement"
        legacy_database(replacement).close()
        before = replacement.read_bytes()
        backup = db.create_backup

        def swap(*args, **kwargs):
            manifest = backup(*args, **kwargs)
            replacement.replace(self.path)
            return manifest

        with patch.object(db, "create_backup", swap):
            with self.assertRaises(db.DbError) as caught:
                db.open_db(self.path)
        self.assertEqual(caught.exception.code, db.E_MIGRATION_FAILED)
        self.assertEqual(self.path.read_bytes(), before)
        self.snapshot(0)
