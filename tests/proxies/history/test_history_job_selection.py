"""Whole-check retention against real JobStore writes on a synthetic, offline database."""
import json
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from proxy_workbench.base.storage import db
from proxy_workbench.proxies.history import job_selection as history_job_selection, partition as history_partition
from proxy_workbench.proxies.jobs import store as jobs
from proxy_workbench.proxies.checks import engine as proxytool
from tests.support import web_support
from tests.support.offline_guard import offline_network

NOW = 1_800_000_000
CUTOFF = NOW - 90 * history_partition.DAY
OLD = CUTOFF - 1000
PROFILE = web_support.profile_id()
TABLES = ('job', 'job_item', 'job_event', 'checkpoint', 'observations')
EMPTY = {table: () for table in TABLES}


class HistoryJobSelectionTests(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.addCleanup(guard.collect_children)
        path = Path(self.enterContext(tempfile.TemporaryDirectory())) / db.DB_FILENAME
        db.migrate(path, now=OLD)
        self.conn = self.enterContext(closing(db.connect(path)))
        self.safe = {db.upsert_endpoint(self.conn, proxy): proxy for proxy in
                     ('http://192.0.2.1:8080', 'http://192.0.2.2:8080')}
        self.old = self.scan(OLD)
        self.new = self.scan(CUTOFF - 100, batch=True)
        self.oid = self.conn.execute(
            'SELECT observation_id FROM job_item WHERE job_id=? LIMIT 1', (self.old,)
        ).fetchone()[0]

    def scan(self, at, *, batch=False, execute=False, filters=None):
        store = jobs.JobStore(self.conn, clock=lambda: at)
        scope = jobs.Scope(db.PUBLIC_COLLECTION_ID, PROFILE, 1, filters=filters or {})
        queue = [jobs.QueueItem(ep, access_id=db.PUBLIC_ACCESS_ID, access_revision=1) for ep in self.safe]
        jid = store.submit('check', scope, queue).id
        store.start(jid)
        records = []
        for ep, proxy in self.safe.items():
            at += 1
            row = web_support.measurement(proxy, checked_at=at)
            row.update(job_id=jid, endpoint_id=ep)
            with patch.object(proxytool.time, 'time', return_value=at + .5):
                oid = proxytool.record_observation(
                    self.conn, row, job_id=jid, endpoint_id=ep, access=proxytool.PUBLIC_ACCESS,
                    profile=PROFILE, profile_revision=1)
            self.conn.execute(proxytool.UPSERT_RESULT, (
                PROFILE, proxy, json.dumps(row), ep, db.PUBLIC_ACCESS_ID, 1, PROFILE, 1,
                at, at + 900, None, None, jid, oid))
            if batch:
                records.append((ep, 'done', oid, None))
            else:
                self.assertTrue(proxytool.finish_job_item(store, jid, ep, row, oid))
        at += 1
        if batch:
            store.finish_scan_batch(jid, records)
        if execute:
            store.record_execution(jid, {'state': 'complete', 'checked': len(records), 'pending': 0})
        else:
            store.finish(jid)
        self.conn.commit()
        return jid

    def select(self, safe=None, *, protected=None):
        self.conn.execute('PRAGMA query_only=ON')
        try:
            return history_job_selection.select(
                self.conn, self.safe if safe is None else safe, CUTOFF, NOW, protected=protected)
        finally:
            self.conn.execute('PRAGMA query_only=OFF')

    def expected(self, *job_ids):
        selected = {}
        for table in TABLES:
            column = 'id' if table == 'job' else 'job_id'
            selected[table] = tuple(rid for rid, jid in self.conn.execute(
                f'SELECT _rowid_, {column} FROM {table} ORDER BY _rowid_') if jid in job_ids)
        return selected

    def test_select_whole_checks_including_batch_and_worker_execution(self):
        self.assertEqual(self.select(), self.expected(self.old))
        execution = self.scan(CUTOFF - 50, batch=True, execute=True)
        self.scan(NOW - 10)
        self.assertEqual(self.select(), self.expected(self.old, self.new, execution))
        self.assertEqual(self.select(dict(list(self.safe.items())[:1])), EMPTY)
        self.assertEqual(list(self.conn.execute('SELECT name FROM sqlite_temp_master')), [])

    def assertHeld(self, sql, *params):
        with self.subTest(sql=sql, params=params):
            self.conn.execute('SAVEPOINT mutation')
            try:
                self.conn.execute(sql, params)
                self.assertEqual(self.select(), EMPTY)
            finally:
                self.conn.execute('ROLLBACK TO mutation')
                self.conn.execute('RELEASE mutation')

    def test_unsafe_age_windows_and_numeric_overflow_abort(self):
        for cutoff, now in ((CUTOFF + 1, NOW), (CUTOFF, 10**400), (CUTOFF, float('inf')), (False, NOW)):
            with self.subTest(cutoff=cutoff, now=now), self.assertRaises(ValueError):
                history_job_selection.select(self.conn, self.safe, cutoff, now)

    def test_partial_or_mismatched_history_never_moves(self):
        for clause in ("state='partial'", "idempotency_key='key'", "kind='recheck'",
                       "collection_id='private'", 'profile_revision=2', f'finished_at={CUTOFF}'):
            self.assertHeld(f'UPDATE job SET {clause} WHERE id=?', self.old)
        for clause in ("state='partial'", "access_id='private'", 'access_revision=2', 'observation_id=NULL'):
            self.assertHeld(f'UPDATE job_item SET {clause} WHERE observation_id=?', self.oid)
        for clause in ("verdict='{}'", "profile_id='other'", 'started_at=NULL', 'finished_at=0', 'job_id=NULL'):
            self.assertHeld(f'UPDATE observations SET {clause} WHERE id=?', self.oid)
        self.assertHeld("UPDATE accesses SET mode='other'")
        self.assertHeld('DELETE FROM job_item WHERE observation_id=?', self.oid)
        self.assertHeld('DELETE FROM observations WHERE id=?', self.oid)
        self.assertHeld('DELETE FROM job_event WHERE seq=4 AND job_id=?', self.old)
        self.assertHeld('DELETE FROM checkpoint WHERE job_id=?', self.old)
        self.assertHeld("UPDATE checkpoint SET name='cli_resume' WHERE job_id=?", self.old)
        self.assertHeld('UPDATE job_event SET at=? WHERE seq=5 AND job_id=?', CUTOFF, self.old)
        self.assertHeld("UPDATE job_event SET data_json=json_set(data_json,'$.idempotency_key','control') "
                        "WHERE job_id=? AND seq=3", self.old)
        self.assertHeld('UPDATE job_event SET _rowid_=10000 WHERE job_id=? AND seq=3', self.old)

    def test_external_and_reused_references_protect_both_owners(self):
        self.assertHeld('UPDATE results SET job_id=?', self.old)
        self.assertHeld('UPDATE results SET observation_id=?', self.oid)
        self.assertHeld('UPDATE job_item SET observation_id=? WHERE job_id=?', self.oid, self.new)
        self.assertHeld("INSERT INTO audit_log(at,operation,object_id) VALUES(1,'read',?)", self.old)
        self.assertHeld("INSERT INTO schedules(id,counters_json) VALUES('s',?)", json.dumps({'job_id': self.old}))
        for key in (self.old, self.oid):
            raw = json.dumps({'nested': [{key: True}]})
            self.assertHeld("INSERT INTO schedule_run(id,counters_json) VALUES('r',?)", raw)
            self.assertHeld("INSERT INTO import_batch(id,report_json) VALUES('i',?)", raw)
            self.assertHeld("INSERT INTO export_artifact(id,kind,manifest_json) VALUES('e','data',?)", raw)
            self.assertHeld("INSERT INTO audit_log(at,operation,scope_json) VALUES(1,'read',?)", raw)
            self.assertHeld('UPDATE results SET payload=?', raw)
            for table, field in (('observations', 'verdict'), ('checkpoint', 'state_json'),
                                 ('job_event', 'data_json'), ('job', 'scope_json')):
                column = 'id' if table == 'job' else 'job_id'
                self.assertHeld(f'UPDATE {table} SET {field}=? WHERE {column}=?', raw, self.new)
        self.scan(CUTOFF - 50)
        self.assertHeld("UPDATE observations SET verdict=json_set(verdict, '$.other', ?) WHERE job_id=?",
                        self.new, self.old)

    def test_latest_by_either_clock_including_ties(self):
        self.assertHeld('UPDATE observations SET started_at=? WHERE job_id=?', OLD + 1, self.new)
        self.assertHeld('UPDATE observations SET started_at=?, finished_at=? WHERE job_id=?',
                        OLD, OLD + 2.5, self.new)
        self.assertHeld('UPDATE observations SET started_at=NULL WHERE job_id=?', self.new)

    def test_independent_observations_and_links_are_protected_by_id(self):
        ep = next(iter(self.safe))
        for oid, start, finish in (
            ('free', 1, 1), ('scheduled', 2, 2), ('referenced', 3, 3),
            ('last-finish', 4, 10), ('same-finish', 5, 10), ('last-start', 7, 8), ('same-start', 7, 9),
        ):
            row = web_support.measurement(self.safe[ep], checked_at=OLD + start)
            row.update(endpoint_id=ep, profile_revision=2)
            self.conn.execute(
                'INSERT INTO observations(id, endpoint_id, access_id, access_revision, profile_id, '
                'profile_revision, started_at, finished_at, verdict) '
                'SELECT ?, endpoint_id, access_id, access_revision, profile_id, 2, ?, ?, ? '
                'FROM observations WHERE endpoint_id=? AND job_id=?',
                (oid, OLD + start, OLD + finish, json.dumps(row), ep, self.old))
        self.conn.execute("INSERT INTO schedule_run(id,counters_json) VALUES('r',?)",
                          (json.dumps({'nested': [{'scheduled': True}]}),))
        self.conn.execute("UPDATE observations SET verdict=json_set(verdict, '$.other', 'referenced') "
                          "WHERE job_id=?", (self.new,))
        held = set()
        self.assertEqual(self.select(protected=held), self.expected(self.old))
        self.assertEqual(held, {'scheduled', 'referenced', 'last-start', 'same-start', 'last-finish', 'same-finish'})
        self.conn.execute("UPDATE observations SET finished_at=NULL WHERE id='same-finish'")
        self.select(protected=held)
        self.assertIn('free', held)

    def test_linked_scopes_even_with_genuine_input_digest(self):
        for key in ('batch_of', 'retry_of', 'schedule_run_id', 'schedule_id', 'cli_run'):
            self.scan(CUTOFF - 50, filters={key: 'linked'})
        self.scan(CUTOFF + 1)
        self.assertEqual(self.select(), self.expected(self.old, self.new))

    def test_ambiguous_documents_abort_even_outside_selected_jobs(self):
        self.conn.execute("BEGIN")
        for raw in ('{', '[]', '{"x":1,"x":2}', '{"x":NaN}', '{"x":1e999}', '{"x":9223372036854775808}'):
            with self.subTest(raw=raw):
                self.conn.execute('UPDATE job_event SET data_json=? WHERE job_id=?', (raw, self.new))
                with self.assertRaises(ValueError):
                    self.select()
        self.conn.rollback()
        for raw in ('{"added":{}}', '{"removed":[1]}'):
            self.conn.execute("BEGIN")
            self.conn.execute("INSERT INTO import_batch(id,report_json) VALUES('i',?)", (raw,))
            with self.assertRaises(ValueError):
                self.select()
            self.conn.rollback()
