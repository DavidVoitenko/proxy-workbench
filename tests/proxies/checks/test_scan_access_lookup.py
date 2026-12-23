"""Access lookup work must not grow with unrelated historical measurements."""
import unittest

from proxy_workbench.base.storage import db
from proxy_workbench.proxies.checks import engine as proxytool
from tests.proxies.checks.test_scan_reuse_performance import database, resume, tracked_job
from tests.support.workbench_support import add_candidate


class ScanAccessLookupTests(unittest.TestCase):
    def test_existing_database_reuses_first_anonymous_identity_without_scanning_others(self):
        with database(3) as (conn, proxies):
            original = db.read_header(conn)
            target = db.endpoint_id(proxies[0])
            with conn:
                conn.execute('BEGIN')
                unrelated = add_candidate(conn, 'http://unrelated.invalid:8080')
                insert = ('INSERT INTO accesses(id, endpoint_id, mode, access_revision, created_at) '
                          'VALUES (?,?,?,?,?)')
                conn.executemany(insert, ((f'fixture-{i}', unrelated, 'none', 1, i) for i in range(3000)))
                conn.executemany(insert, [
                    ('other-mode', target, 'http_basic', 1, 0),
                    ('later', target, 'none', 1, 3),
                    ('first', target, 'none', 2, 1),
                ])
            job = tracked_job(conn, proxies)
            measured, state = resume(conn, recheck=True, **job)
            self.assertCountEqual(measured, proxies)
            self.assertEqual((state['passed'], state['pending']), (3, 0))
            self.assertEqual(db.read_header(conn), original)
            saved = conn.execute('SELECT access_id, access_revision FROM observations WHERE endpoint_id=?',
                                 (target,)).fetchone()
            self.assertEqual(tuple(saved), ('first', 2))
            self.assertEqual(conn.execute('SELECT COUNT(*) FROM accesses').fetchone()[0], 3005)
            self.assertEqual(list(conn.execute('PRAGMA foreign_key_check')), [])

            # A table scan requires thousands of VM operations even on a hit.
            store = proxytool._observation_access_store(conn)
            steps = []
            conn.set_progress_handler(lambda: steps.append(1) or 0, 1000)
            try:
                self.assertEqual(proxytool.anonymous_access(conn, target, 'http', store=store).id, 'first')
            finally:
                conn.set_progress_handler(None, 0)
            self.assertFalse(steps)

    def test_no_index_build_for_reuse_and_no_implicit_commit(self):
        with database(2) as (conn, proxies):
            # Submitting a job is a write that can install only the three
            # job-list indexes. Reusing the measurements must create none.
            before = set(db.indexes(conn))
            job = tracked_job(conn, proxies)
            original = db.indexes(conn)
            self.assertEqual(set(original), before | {
                'job_created', 'job_collection_created', 'job_state_created'})
            self.assertNotIn('accesses_by_endpoint', original)
            calls, _ = resume(conn, **job)
            self.assertEqual(calls, [])
            self.assertEqual(db.indexes(conn), original)
            conn.execute('BEGIN')
            db.ensure_observation_lookup(conn)
            db.ensure_observation_lookup(conn)
            self.assertTrue(conn.in_transaction)
            self.assertIn('accesses_by_endpoint', db.indexes(conn))
            conn.rollback()
            self.assertEqual(db.indexes(conn), original)

    def test_newer_file_is_refused_before_any_ddl(self):
        with database(1) as (conn, _):
            original = db.indexes(conn)
            conn.execute(f'PRAGMA user_version={db.SCHEMA_VERSION + 1}')
            with self.assertRaises(db.DbVersionError):
                db.ensure_observation_lookup(conn)
            self.assertEqual(db.indexes(conn), original)

    def test_unversioned_connection_keeps_its_schema_and_all_measurements(self):
        with database(2) as (conn, proxies):
            job = tracked_job(conn, proxies)
            conn.execute('PRAGMA user_version=0')
            original = db.indexes(conn)
            _, state = resume(conn, recheck=True, **job)
            self.assertEqual((state['checked'], state['pending']), (2, 0))
            self.assertEqual(conn.execute('SELECT COUNT(*) FROM observations').fetchone()[0], 2)
            self.assertEqual(db.indexes(conn), original)
