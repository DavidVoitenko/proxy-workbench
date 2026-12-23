"""Orphan report on a synthetic, closed database only."""
from contextlib import closing, redirect_stderr, redirect_stdout
import io
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench.base.storage import db
from proxy_workbench.base import maintenance
from proxy_workbench.proxies.history import orphans

NOW = 2_000_000_000
OLD = NOW - 31 * orphans.DAY


class OrphanReportTests(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.path = self.home / db.DB_FILENAME
        db.migrate(self.path, now=NOW)

    def cli(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            try:
                status = orphans.main(list(args))
            except SystemExit as exc:
                status = exc.code
        return status, out.getvalue(), err.getvalue()

    def snapshot(self):
        return {file.name: (file.stat().st_mtime_ns, file.read_bytes()) for file in self.home.iterdir()}

    def test_explicit_folder_required_and_apply_always_refused_before_reading(self):
        with patch.object(orphans, 'report', side_effect=AssertionError('unexpected database access')):
            for options in ((), ('--data', ''), ('--data', str(self.home), '--apply')):
                self.assertEqual(self.cli(*options)[0], 2)
        missing = self.home / 'absent'
        self.assertEqual(self.cli('--data', str(missing))[0], 2)
        self.assertFalse(missing.exists())

    def test_unlinked_age_is_not_proof_of_failure_or_public_ownership(self):
        with closing(db.connect(self.path)) as conn:
            for index, seen in enumerate((OLD, None, 0, NOW + 1, NOW, NOW - 30 * orphans.DAY)):
                db.upsert_endpoint(conn, f'http://item-{index}.invalid:8080', last_seen_at=seen)
        before = self.snapshot()
        result = orphans.report(self.home, now=NOW)
        self.assertEqual(result['groups'], {'unlinked_last_seen_over_30d': 1,
                                             'unlinked_last_seen_within_30d': 2, 'unlinked_age_unknown': 3})
        self.assertEqual((result['total'], result['eligible'], result['deleted']), (6, 0, 0))
        self.assertIn('no_recorded_check_in_last_30_days', result['blockers'])
        self.assertEqual(self.snapshot(), before)

    def test_reference_groups_and_annotations_never_disclose_endpoints_or_notes(self):
        def address(group):
            return f'http://{group}.invalid:8080'

        names = ('collection', 'annotation', 'access', 'pool', 'job', 'measurement', 'source', 'exclusion',
                 'legacy', 'import_history')
        with closing(db.connect(self.path)) as conn:
            ids = {name: db.upsert_endpoint(conn, address(name), last_seen_at=OLD) for name in names}
            private = db.create_collection(conn, 'Private fixture')
            db.add_member(conn, private, ids['collection'])
            conn.execute("INSERT INTO accesses(id, endpoint_id, mode, access_revision) VALUES ('a',?,'none',1)",
                         (ids['access'],))
            conn.execute("INSERT INTO pool_member(pool_id, endpoint_id) VALUES ('p',?)", (ids['pool'],))
            conn.execute("INSERT INTO job(id, state) VALUES ('j','complete')")
            conn.execute("INSERT INTO job_item(job_id, item_id, endpoint_id) VALUES ('j','i',?)", (ids['job'],))
            conn.execute("INSERT INTO results(profile, proxy, payload, endpoint_id, checked_at)"
                         " VALUES ('fixture', ?, '{}', ?, ?)", (address('measurement'), ids['measurement'], NOW))
            conn.execute("INSERT INTO membership_source(collection_id, endpoint_id, source_id, origin, added_at)"
                         " VALUES ('c',?,'s','public',?)", (address('source'), OLD))
            conn.execute("INSERT INTO candidate_scope_exclusion(proxy, created_at) VALUES (?,?)",
                         (address('exclusion'), OLD))
            conn.execute("INSERT INTO candidate_meta(proxy) VALUES (?)", (address('legacy'),))
            conn.execute("INSERT INTO import_batch(id, report_json) VALUES ('old',?)",
                         (json.dumps({'removed': [address('import_history')]}),))
            db.upsert_endpoint(conn, address('historical'), last_seen_at=OLD)
            conn.execute("INSERT INTO source_generation(id, source_id, state, created_at) VALUES (1,'s','old',?)",
                         (OLD,))
            conn.execute("INSERT INTO source_generation_entry(generation_id, endpoint_id) VALUES (1,?)",
                         (db.endpoint_id(address('historical')),))
        (self.home / 'gui-annotations.json').write_text(json.dumps({
            'entries': {address('annotation'): {'note': 'private note'}}}), encoding='utf-8')
        before = self.snapshot()
        with patch.object(orphans.time, 'time', return_value=NOW):
            status, out, err = self.cli('--data', str(self.home), '--dry-run')
        self.assertEqual((status, err), (0, ''))
        self.assertNotIn('.invalid', out)
        self.assertNotIn('private note', out)
        result = json.loads(out)
        self.assertEqual(result['groups'], dict(dict.fromkeys(names, 1), source=2))
        self.assertEqual(result['outside_collections'], 10)
        self.assertNotIn('no_recorded_check_in_last_30_days', result['blockers'])
        self.assertEqual(result['deleted'], 0)
        self.assertEqual(self.snapshot(), before)

    def test_held_locks_or_sqlite_writer_refuse_the_report(self):
        for lock in ('workbench.lock', 'gui-instance.lock'):
            with maintenance.exclusive_lock(self.home / lock):
                self.assertEqual(self.cli('--data', str(self.home))[0], 2)
        with closing(db.connect(self.path)) as conn:
            conn.execute('BEGIN IMMEDIATE')
            self.assertEqual(self.cli('--data', str(self.home))[0], 2)
            conn.rollback()
        self.assertEqual(self.cli('--data', str(self.home))[0], 0)

    def test_foreign_or_newer_schema_is_not_migrated(self):
        for pragma in (f'user_version={db.SCHEMA_VERSION + 1}', 'application_id=0'):
            with closing(sqlite3.connect(self.path)) as conn:
                conn.execute(f'PRAGMA user_version={db.SCHEMA_VERSION}')
                conn.execute('PRAGMA ' + pragma)
            before = self.snapshot()
            self.assertEqual(self.cli('--data', str(self.home))[0], 2)
            self.assertEqual(self.snapshot(), before)

    def test_unreadable_annotations_cannot_be_interpreted_as_unmarked(self):
        (self.home / 'gui-annotations.json').write_text('{', encoding='utf-8')
        before = self.snapshot()
        self.assertEqual(self.cli('--data', str(self.home))[0], 2)
        self.assertEqual(self.snapshot(), before)
