"""Recover selected members of a past replace through the authenticated loopback API."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
import json
from pathlib import Path
import sqlite3
import tempfile
import threading
import unittest

from proxy_workbench.base.storage import db
from proxy_workbench.proxies.sources import importer
from proxy_workbench.proxies.checks import engine as proxytool
from tests.support import web_support as ws


PREVIEW = '/api/import/history/recovery-preview'
RECOVER = '/api/import/history/recover'
RETURNED = 'http://192.0.2.1:8080'
MISSING = ('socks5://[2001:db8::1]:1080', 'https://office.invalid:443')
UNAVAILABLE = 'http://192.0.2.4:8080'
KEPT = 'http://192.0.2.5:8080'
NEW = 'http://192.0.2.6:8080'


def commit(conn, group, addresses, mode):
    source = importer.ImportSource.from_text('\n'.join(addresses), name='PRIVATE-source.txt')
    plan = importer.preview(conn, source, collection_id=group, mode=mode, fmt='txt',
                            policy=importer.EndpointPolicy(public_only=False))
    return importer.commit(conn, plan)


class ImportRecoveryTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name)
        path = self.home / 'proxies.sqlite3'
        with closing(proxytool.open_db(path)) as conn:
            self.group = db.create_collection(conn, 'Original')
            other = db.create_collection(conn, 'Straße')
            archive = db.create_collection(conn, 'Архів')
            db.archive_collection(conn, archive)
            self.initial = commit(conn, self.group, [RETURNED, *MISSING, UNAVAILABLE, KEPT], 'merge')
            self.report = commit(conn, self.group, [KEPT, NEW], 'replace')
            self.assertCountEqual(self.report.removed, (RETURNED, *MISSING, UNAVAILABLE))
            db.add_member(conn, self.group, db.endpoint_id(RETURNED))
            # Membership elsewhere must not make an address "returned".
            db.add_member(conn, other, db.endpoint_id(MISSING[0]))
            conn.execute('DELETE FROM endpoints WHERE id=?', (db.endpoint_id(UNAVAILABLE),))
            db.upsert_endpoint(conn, MISSING[0], country='NL', provider='PRIVATE-provider')
            conn.execute('INSERT INTO accesses(id, endpoint_id, mode, secret_ref, access_revision) '
                         'VALUES (?, ?, ?, ?, ?)', ('PRIVATE-access', db.endpoint_id(MISSING[0]),
                                                    'manual', 'PRIVATE-reference', 1))
            conn.commit()
        self.conn = sqlite3.connect(path)
        self.conn.row_factory = sqlite3.Row
        self.addCleanup(self.conn.close)
        server = ws.ServerFixture(self.home)
        self.addCleanup(server.close)
        self.client = server.client
        server.app.annotations.write(dict(entries={MISSING[0]: dict(note='PRIVATE-note')}))
        server.app.record_history('job', 'PRIVATE-history')
        server.app.save(server.app.settings())
        self.query = dict(batch=self.report.batch_id, name='  Відновлено  ', scope='missing')

    def snapshot(self, except_group=None):
        # Exclude only the newly created collection and its own memberships.
        tables = {}
        for table in ('collections', 'membership', 'endpoints', 'accesses', 'membership_source', 'import_batch',
                      'candidate_meta', 'candidates', 'observations', 'results'):
            key = {'collections': 'id', 'membership': 'collection_id'}.get(table)
            sql = f'SELECT * FROM {table}'
            params = ()
            if except_group and key:
                sql += f' WHERE {key} <> ?'
                params = (except_group,)
            tables[table] = [tuple(row) for row in self.conn.execute(sql, params)]
        files = {path.name: (path.stat().st_mtime_ns, path.read_bytes()) for path in self.home.iterdir()
                 if path.is_file() and not path.name.startswith('proxies.sqlite3') and not path.name.endswith('.lock')}
        return tables, files

    def check(self, response, status):
        self.assertEqual(response.status_code, status, response.text[:200])
        for private in ('PRIVATE-', '192.0.2.', '2001:db8', 'office.invalid', self.report.source_digest,
                        'Traceback', 'sqlite3.', 'malformed JSON', 'IntegrityError'):
            self.assertNotIn(private, response.text)
        if status != 200:
            self.assertIn('error', response.json())
        return response.json()

    def post(self, path, body, status=200):
        return self.check(self.client.post(path, json=body), status)

    def preview(self, query, **changes):
        before = self.snapshot()
        version = self.conn.execute('PRAGMA data_version').fetchone()[0]
        data = self.post(PREVIEW, query)
        self.assertEqual(self.conn.execute('PRAGMA data_version').fetchone()[0], version)
        self.assertEqual(self.snapshot(), before)
        counts = dict(removed=4, returned=1, unavailable=1, missing=2,
                      selected=2 if query['scope'] == 'missing' else 3)
        counts.update(changes)
        token = data['preview_token']
        if counts['selected']:
            self.assertTrue(isinstance(token, str) and token)
        else:
            self.assertIsNone(token)
        self.assertEqual(data, dict(query, name=query['name'].strip(), counts=counts, preview_token=token))
        return dict(query, preview_token=token, confirm_count=counts['selected'])

    def assert_recovery(self, result, name, addresses):
        group = result['collection']
        self.assertEqual(result, dict(collection=group, name=name.strip(), members=len(addresses), kind='private'))
        record = db.get_collection(self.conn, group)
        self.assertEqual((record['kind'], record['name'], record['archived_at']), ('private', name.strip(), None))
        members = db.collection_members(self.conn, group)
        self.assertCountEqual([row['canonical'] for row in members], addresses)
        self.assertTrue(all(row['origin'] == 'import' and row['id'] == db.endpoint_id(row['canonical'])
                            for row in members))

    def test_scopes_create_only_new_private_memberships_and_replay_is_refused(self):
        for scope, addresses in [('missing', MISSING), ('all', (*MISSING, RETURNED))]:
            with self.subTest(scope=scope):
                query = dict(self.query, scope=scope, name=f'  Відновлено {scope}  ')
                ticket = self.preview(query)
                before = self.snapshot()
                result = self.post(RECOVER, ticket)
                self.assert_recovery(result, query['name'], addresses)
                self.assertEqual(self.snapshot(except_group=result['collection']), before)
                restored = self.snapshot()
                self.post(RECOVER, ticket, 409)
                self.assertEqual(self.snapshot(), restored)

    def test_replay_after_rename_requires_a_fresh_preview(self):
        first = self.preview(self.query)
        created = self.post(RECOVER, first)
        with self.conn:
            db.rename_collection(self.conn, created['collection'], 'Recovered and renamed')
        before = self.snapshot()
        self.assertEqual(self.post(RECOVER, first, 409)['code'], 'preview_changed')
        self.assertEqual(self.snapshot(), before)
        second = self.preview(self.query)
        self.assertNotEqual(second['preview_token'], first['preview_token'])
        result = self.post(RECOVER, second)
        self.assertNotEqual(created['collection'], result['collection'])
        self.assert_recovery(result, self.query['name'], MISSING)

    def test_membership_swap_invalidates_both_scopes_even_when_counts_match(self):
        queries = [dict(self.query, scope=scope) for scope in ('missing', 'all')]
        stale = [self.preview(query) for query in queries]
        # An independent connection swaps one returned address with one missing
        # address. Even the full set of available endpoints stays identical.
        with self.conn:
            db.remove_member(self.conn, self.group, db.endpoint_id(RETURNED))
            db.add_member(self.conn, self.group, db.endpoint_id(MISSING[0]))
        before = self.snapshot()
        for ticket in stale:
            self.post(RECOVER, ticket, 409)
        self.assertEqual(self.snapshot(), before)
        fresh = self.preview(queries[0])
        self.assert_recovery(self.post(RECOVER, fresh), fresh['name'], (RETURNED, MISSING[1]))

    def test_confirmation_binds_input_full_report_and_name_availability(self):
        # A second valid replacement has exactly the same two missing members.
        with self.conn:
            other = db.create_collection(self.conn, 'Second replacement')
            for address in MISSING:
                db.add_member(self.conn, other, db.endpoint_id(address))
        second = commit(self.conn, other, [NEW], 'replace')
        self.assertCountEqual(second.removed, MISSING)
        ticket = self.preview(self.query)
        before = self.snapshot()
        for changes in (dict(name='Different'), dict(scope='all', confirm_count=3),
                        dict(batch=second.batch_id), dict(preview_token='PRIVATE-unrelated')):
            self.post(RECOVER, dict(ticket, **changes), 409)
        for name in ('  STRASSE  ', 'архІВ', 'Original'):
            self.post(PREVIEW, dict(self.query, name=name), 409)
        self.assertEqual(self.snapshot(), before)
        self.replace_report(dict(self.report.to_dict(), note='PRIVATE-changed'))
        before = self.snapshot()
        self.post(RECOVER, ticket, 409)
        self.assertEqual(self.snapshot(), before)
        fresh = self.preview(self.query)
        with self.conn:
            db.create_collection(self.conn, 'ВІДНОВЛЕНО')
        before = self.snapshot()
        self.post(RECOVER, fresh, 409)
        self.assertEqual(self.snapshot(), before)

    def replace_report(self, report):
        raw = json.dumps(report) if isinstance(report, dict) else report
        with self.conn:
            self.conn.execute('UPDATE import_batch SET report_json=? WHERE id=?', (raw, self.report.batch_id))

    def test_zero_selected_never_creates_an_empty_collection(self):
        original = self.preview(self.query)
        with self.conn:
            db.add_member(self.conn, self.group, db.endpoint_id(MISSING[0]))
        single = self.preview(self.query, returned=2, missing=1, selected=1)
        self.post(RECOVER, dict(single, confirm_count=True), 400)
        with self.conn:
            db.add_member(self.conn, self.group, db.endpoint_id(MISSING[1]))
        ticket = self.preview(self.query, returned=3, missing=0, selected=0)
        before = self.snapshot()
        self.post(RECOVER, ticket, 400)
        self.post(RECOVER, original, 409)
        self.assertEqual(self.snapshot(), before)
        self.preview(dict(self.query, scope='all'), returned=3, missing=0, selected=3)

    def test_session_validation_and_exact_confirmation_counts(self):
        ticket = self.preview(self.query)
        before = self.snapshot()
        for headers in ({'X-Workbench-Token': ''}, {'Origin': 'https://other.invalid'}):
            for path, body in ((PREVIEW, self.query), (RECOVER, ticket)):
                self.check(self.client.post(path, json=body, headers=headers), 403)
        for change in (dict(name='   '), dict(name='я' * 161), dict(name=1), dict(scope='unknown'),
                       dict(batch='PRIVATE-unknown'), dict(batch=self.initial.batch_id)):
            self.post(PREVIEW, dict(self.query, **change), 400)
        for field in ('batch', 'name', 'scope'):
            self.post(PREVIEW, {k: v for k, v in self.query.items() if k != field}, 400)
        for count in (True, 1, 3, 2.0, '2', None):
            self.post(RECOVER, dict(ticket, confirm_count=count), 400)
        for field in ('preview_token', 'confirm_count'):
            self.post(RECOVER, {k: v for k, v in ticket.items() if k != field}, 400)
        self.assertEqual(self.snapshot(), before)
        self.preview(dict(self.query, name='я' * 160))

    def test_invalid_or_inconsistent_saved_reports_are_rejected_without_writes(self):
        valid = self.report.to_dict()
        removed = valid['removed']
        bad = [None, '{PRIVATE-broken', {}, dict(valid, batch_id='other'), dict(valid, collection_id='other'),
               dict(valid, state='failed'), dict(valid, mode='merge'), dict(valid, revision_after=999),
               dict(valid, counts=dict(valid['counts'], removed=3)), dict(valid, removed=[], counts=dict(valid['counts'], removed=0))]
        for value in (removed[1], 'http://user:PRIVATE-value@host.invalid:8080', 'PRIVATE-invalid', None):
            bad.append(dict(valid, removed=[value, *removed[1:]]))
        ticket = self.preview(self.query)
        for i, report in enumerate(bad):
            with self.subTest(case=i):
                self.replace_report(report)
                before = self.snapshot()
                self.post(PREVIEW, self.query, 400)
                self.post(RECOVER, ticket, 400)
                self.assertEqual(self.snapshot(), before)

    def test_abort_during_second_membership_rolls_back_collection_and_first_insert(self):
        ticket = self.preview(self.query)
        self.conn.execute("""
            CREATE TRIGGER reject_second_member BEFORE INSERT ON membership
            WHEN EXISTS (SELECT 1 FROM membership WHERE collection_id=NEW.collection_id)
            BEGIN
                SELECT RAISE(ABORT, 'PRIVATE-failed-membership');
            END
        """)
        before = self.snapshot()
        self.post(RECOVER, ticket, 400)
        self.assertEqual(self.snapshot(), before)
        self.conn.execute('DROP TRIGGER reject_second_member')
        self.assert_recovery(self.post(RECOVER, ticket), ticket['name'], MISSING)

    def test_simultaneous_confirmation_cannot_create_two_collections(self):
        ticket = self.preview(self.query)
        barrier = threading.Barrier(2, timeout=5)

        def recover():
            barrier.wait()
            return self.client.post(RECOVER, json=ticket)

        before = self.snapshot()
        with ThreadPoolExecutor(max_workers=2) as workers:
            calls = [workers.submit(recover) for _ in range(2)]
            first, second = sorted((call.result(timeout=10) for call in calls), key=lambda r: r.status_code)
        result = self.check(first, 200)
        self.check(second, 409)
        self.assert_recovery(result, ticket['name'], MISSING)
        self.assertEqual(self.snapshot(except_group=result['collection']), before)
