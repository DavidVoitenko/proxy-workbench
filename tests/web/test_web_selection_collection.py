"""Save signed Results rows as a private collection through the loopback API."""
from contextlib import closing, contextmanager
import json
import shutil
import sqlite3
import unittest
from unittest.mock import patch

from proxy_workbench.base.storage import db
from proxy_workbench.web import app as gui
from tests.support import web_support as ws
from tests.support import workbench_support as support


PREVIEW = '/api/collections/from-selection-preview'
APPLY = '/api/collections/from-selection'
NAME = 'Private-Straße'
PROFILE = ws.profile_id()


class SelectionCollectionTests(unittest.TestCase):
    def start(self, count=3):
        self.rows = [ws.measurement(f'http://item{i:04}.invalid:8080', error='TIMEOUT' if i == 0 else None)
                     for i in range(count)]
        self.home = ws.build_data(self.rows)
        self.addCleanup(shutil.rmtree, self.home)
        self.path = self.home / 'proxies.sqlite3'
        self.server = ws.ServerFixture(self.home)
        self.addCleanup(self.server.close)
        self.app, self.client = self.server.app, self.server.client
        self.private = ['.invalid', 'PRIVATE-', NAME, PROFILE, str(self.home), 'Traceback', 'sqlite3.']

    @contextmanager
    def database(self):
        with closing(sqlite3.connect(self.path)) as conn, conn:
            yield conn

    def snapshot(self):
        with self.database() as conn:
            return {table: conn.execute(f'SELECT * FROM {table} ORDER BY 1,2').fetchall()
                    for table in ('collections', 'membership', 'endpoints', 'results')}

    def page(self, offset=0, limit=gui.PAGE_SIZE_MAX):
        response = self.client.get('/api/results', params=dict(
            view='all', sort='quality', offset=offset, limit=limit, detail_tokens=1))
        self.assertEqual(response.status_code, 200)
        rows = response.json()['rows']
        self.private.extend(row['detail_token'] for row in rows)
        return [dict(proxy=row['proxy'], detail_token=row['detail_token']) for row in rows]

    def error(self, path, body, status=409, code='selection_changed', **options):
        response = self.client.post(path, json=body, **options)
        self.assertEqual(response.status_code, status)
        self.assertTrue(response.json()['error'])
        if status == 409:
            self.assertEqual(response.json()['code'], code)
        for text in self.private:
            self.assertNotIn(text, response.text)

    def preview(self, body):
        response = self.client.post(PREVIEW, json=body)
        self.assertEqual(response.status_code, 200)
        info = response.json()
        self.assertEqual(set(info), {'name', 'members', 'preview_token'})
        self.assertEqual(info['name'], body['name'].strip())
        self.assertIs(type(info['members']), int)
        self.assertEqual(info['members'], len(body['items']))
        self.assertIsInstance(info['preview_token'], str)
        self.assertTrue(info['preview_token'].strip())
        self.assertNotIn('.invalid', response.text)
        self.private.append(info['preview_token'])
        return dict(body, preview_token=info['preview_token'], confirm_count=info['members'])

    def apply(self, body):
        response = self.client.post(APPLY, json=body)
        self.assertEqual(response.status_code, 200)
        data = response.json()
        identifier = data['collection']
        self.assertIsInstance(identifier, str)
        self.assertTrue(identifier)
        self.assertIs(type(data['members']), int)
        self.assertEqual(data, dict(collection=identifier, name=body['name'].strip(),
                                    kind='private', members=len(body['items'])))
        return identifier

    def private_collection(self, *members):
        with self.database() as conn:
            target = db.create_collection(conn, NAME)
            for item in members:
                db.add_member(conn, target, db.endpoint_id(item['proxy']), origin='import', now=123)
        self.private.append(target)
        return target

    def preview_add(self, target, items, already=()):
        body = dict(collection=target, items=items)
        response = self.client.post(PREVIEW, json=body)
        self.assertEqual(response.status_code, 200)
        data = response.json()
        token = data.pop('preview_token')
        added = len(items) - len(already)
        self.assertIs(type(data['added']), int)
        self.assertEqual(data, dict(collection=target, name=NAME, kind='private', members=len(items),
                                    added=added, already=[item['proxy'] for item in already]))
        if added:
            self.assertIsInstance(token, str)
            self.assertTrue(token.strip())
            self.private.append(token)
        else:
            self.assertEqual(token, '')
        return dict(body, preview_token=token, confirm_count=added)

    def test_add_only_missing_members_and_preserve_existing_memberships(self):
        self.start(5)
        a, b, c, d, outside = self.page()
        target = self.private_collection(a, c, outside)
        with self.database() as conn:
            other = db.create_collection(conn, 'Other')
            db.add_member(conn, other, db.endpoint_id(b['proxy']), origin='gateway', now=456)
        items = [c, b, a, d]
        before = self.snapshot()
        body = self.preview_add(target, items, already=[c, a])
        self.assertEqual(self.snapshot(), before)
        self.error(APPLY, dict(body, confirm_count=len(items)), 400)
        response = self.client.post(APPLY, json=body)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), dict(collection=target, name=NAME, kind='private', members=4,
                                               added=2, already=[c['proxy'], a['proxy']]))
        after = self.snapshot()
        new = [row for row in after['membership'] if row not in before['membership']]
        self.assertCountEqual([(row[0], row[1], row[3]) for row in new],
                              [(target, db.endpoint_id(item['proxy']), 'manual') for item in (b, d)])
        self.assertEqual([row for row in after['membership'] if row not in new], before['membership'])
        for table in ('results', 'endpoints'):
            self.assertEqual(after[table], before[table])
        self.assertEqual([r for r in after['collections'] if r[0] != target],
                         [r for r in before['collections'] if r[0] != target])
        self.error(APPLY, body, code='collection_changed')
        nothing = self.preview_add(target, items, already=items)
        self.error(APPLY, nothing, 400)
        self.assertEqual(self.snapshot(), after)

    def test_add_confirmation_stays_consumed_after_manual_removal(self):
        self.start()
        a, b, _ = self.page()
        target = self.private_collection(a)
        body = self.preview_add(target, [a, b], already=[a])
        self.assertEqual(self.client.post(APPLY, json=body).status_code, 200)
        with self.database() as conn:
            db.remove_member(conn, target, db.endpoint_id(b['proxy']))
        before = self.snapshot()
        self.error(APPLY, body, code='collection_changed')
        self.assertEqual(self.snapshot(), before)
        fresh = self.preview_add(target, [a, b], already=[a])
        self.assertEqual(self.client.post(APPLY, json=fresh).status_code, 200)

    def test_add_rechecks_exact_overlap_even_if_count_is_unchanged(self):
        self.start()
        a, b, c = self.page()
        target = self.private_collection(a)
        body = self.preview_add(target, [a, b, c], already=[a])
        with self.database() as conn:
            db.remove_member(conn, target, db.endpoint_id(a['proxy']))
            db.add_member(conn, target, db.endpoint_id(b['proxy']), origin='import', now=123)
        before = self.snapshot()
        self.error(APPLY, body, code='collection_changed')
        self.preview_add(target, [a, b, c], already=[b])
        self.assertEqual(self.snapshot(), before)

    def test_add_requires_an_active_private_target_and_separate_confirmation(self):
        self.start()
        items = self.page()
        target = self.private_collection()
        with self.database() as conn:
            other = db.create_collection(conn, 'Other')
        body = self.preview_add(target, items)
        create = self.preview(dict(name=target, items=items))
        before = self.snapshot()
        for invalid in (None, '', '  ', 1, []):
            self.error(PREVIEW, dict(collection=invalid, items=items), 400)
        self.error(PREVIEW, dict(collection=target, name=NAME, items=items), 400)
        self.error(APPLY, dict(body, name=NAME), 400)
        self.error(APPLY, dict(body, confirm_count=0), 400)
        self.error(APPLY, dict(body, preview_token=create['preview_token']), code='collection_changed')
        self.error(APPLY, dict(create, preview_token=body['preview_token']))
        for identifier in (other, db.PUBLIC_COLLECTION_ID, 'PRIVATE-missing'):
            self.error(APPLY, dict(body, collection=identifier), code='collection_changed')
        for identifier in (db.PUBLIC_COLLECTION_ID, 'PRIVATE-missing'):
            self.error(PREVIEW, dict(collection=identifier, items=items), code='collection_changed')
        self.assertEqual(self.snapshot(), before)

    def test_add_refuses_renamed_or_archived_target(self):
        self.start()
        items = self.page()
        target = self.private_collection()
        body = self.preview_add(target, items)
        with self.database() as conn:
            db.rename_collection(conn, target, 'PRIVATE-renamed')
        self.error(APPLY, body, code='collection_changed')
        with self.database() as conn:
            db.rename_collection(conn, target, NAME)
        body = self.preview_add(target, items)
        with self.database() as conn:
            db.archive_collection(conn, target)
        self.error(APPLY, body, code='collection_changed')
        self.error(PREVIEW, dict(collection=target, items=items), code='collection_changed')

    def test_add_verifies_measurements_even_for_existing_members(self):
        self.start()
        items = self.page()
        target = self.private_collection(items[0])
        body = self.preview_add(target, items, already=items[:1])
        with self.database() as conn:
            conn.execute('DELETE FROM results WHERE proxy=?', (items[0]['proxy'],))
        before = self.snapshot()
        self.error(APPLY, body)
        self.error(PREVIEW, dict(collection=target, items=items))
        self.assertEqual(self.snapshot(), before)

    def test_multiple_pages_including_failed_only_link_existing_endpoints(self):
        self.start()
        first = self.rows[0]['proxy']
        self.app.annotations.write(dict(entries={first: dict(note='PRIVATE-note', favorite=True)}))
        settings = self.home / 'gui-settings.json'
        settings.write_text(json.dumps(gui.defaults()), encoding='utf-8')
        with self.database() as conn:
            existing = db.create_collection(conn, 'Existing')
            db.add_member(conn, existing, db.upsert_endpoint(conn, first, country='DE', last_seen_at=123))
        items = self.page(limit=1) + self.page(offset=2, limit=1)
        self.assertIn(first, [item['proxy'] for item in items])
        before = self.snapshot()
        files = {path: path.read_bytes() for path in (settings, self.home / gui.ANNOTATIONS_FILE)}
        with self.database() as observer, patch.object(self.app, 'start') as start, \
                patch.object(self.app, 'test_proxy') as probe:
            version = observer.execute('PRAGMA data_version').fetchone()
            with patch.object(self.app, 'collection_write', side_effect=AssertionError('preview wrote')):
                body = self.preview(dict(name=f'  {NAME} ', items=items))
            self.assertEqual(version, observer.execute('PRAGMA data_version').fetchone())
            self.assertEqual(self.snapshot(), before)
            identifier = self.apply(body)
            start.assert_not_called()
            probe.assert_not_called()
        after = self.snapshot()
        created, = [r for r in after['collections'] if r[0] == identifier]
        self.assertEqual(created[1:4], (NAME, 'private', None))
        with self.database() as conn:
            members = conn.execute('SELECT endpoint_id,origin FROM membership WHERE collection_id=?',
                                   (identifier,)).fetchall()
        self.assertCountEqual(members, [(db.endpoint_id(item['proxy']), 'manual') for item in items])
        for table in ('collections', 'membership'):
            after[table] = [row for row in after[table] if row[0] != identifier]
        self.assertEqual(after, before)
        self.assertEqual(files, {path: path.read_bytes() for path in files})

    def test_authentication_and_strict_inputs(self):
        self.start()
        item, other, _ = self.page()
        body = dict(name=NAME, items=[item])
        before = self.snapshot()
        for path in (PREVIEW, APPLY):
            for headers in ({'X-Workbench-Token': ''}, {'Origin': 'https://other.invalid'}):
                self.error(path, body, 403, headers=headers)
        duplicate = dict(item, detail_token=other['detail_token'])
        for invalid in ([], {}, dict(body, unknown=1), dict(body, name=' '), dict(body, name=None),
                        dict(body, name='x'*161), dict(body, items=[]), dict(body, items='PRIVATE-bad'),
                        dict(body, items=[item, item]), dict(body, items=[item, duplicate])):
            self.error(PREVIEW, invalid, 400)
        for bad in (None, {}, dict(item, extra=True), dict(item, detail_token=True), dict(item, detail_token='  '),
                    dict(item, proxy='item0000.invalid:8080'), dict(item, proxy=item['proxy'] + '/PRIVATE-path'),
                    dict(item, proxy='http://PRIVATE-user:PRIVATE-value@item0000.invalid:8080')):
            self.error(PREVIEW, dict(body, items=[bad]), 400)
        confirmed = self.preview(body)
        for path, payload in ((PREVIEW, body), (APPLY, confirmed)):
            raw = '{"name":"PRIVATE-duplicate",' + json.dumps(payload)[1:]
            self.error(path, None, 400, content=raw, headers={'Content-Type': 'application/json'})
        for bad in (body, dict(confirmed, extra=1), dict(confirmed, preview_token=''),
                    *(dict(confirmed, confirm_count=count) for count in (0, 2, True, 1.0, '1'))):
            self.error(APPLY, bad, 400)
        self.error(PREVIEW, dict(body, items=[duplicate]))
        self.assertEqual(self.snapshot(), before)

    def test_confirmation_binds_items_and_name_and_cannot_replay_after_rename(self):
        self.start()
        a, b, c = self.page()
        body = self.preview(dict(name=NAME, items=[a, b]))
        before = self.snapshot()
        for change in (dict(items=[a, c]), dict(name='PRIVATE-other'), dict(preview_token='PRIVATE-made-up')):
            self.error(APPLY, dict(body, **change))
        self.assertEqual(self.snapshot(), before)
        identifier = self.apply(body)
        with self.database() as conn:
            db.rename_collection(conn, identifier, 'Moved')
        renamed = self.snapshot()
        self.error(APPLY, body)
        self.assertEqual(self.snapshot(), renamed)
        fresh = self.preview(dict(name=NAME, items=[a, b]))
        self.assertNotEqual(body['preview_token'], fresh['preview_token'])
        self.apply(fresh)

    def test_conflict_after_preview_and_archived_casefolded_name(self):
        self.start()
        body = dict(name=NAME, items=self.page())
        confirmed = self.preview(body)
        with self.database() as conn:
            other = db.create_collection(conn, NAME.upper())
            conn.execute("UPDATE collections SET name='  '||name||'  ' WHERE id=?", (other,))
        before = self.snapshot()
        self.error(APPLY, confirmed, code='name_conflict')
        self.assertEqual(self.snapshot(), before)
        with self.database() as conn:
            db.archive_collection(conn, other)
        self.error(PREVIEW, body, code='name_conflict')

    def test_changed_sample_of_one_revision_aborts_whole_selection(self):
        self.start()
        proxy = self.rows[1]['proxy']
        with self.database() as conn:
            support.store_result(conn, (PROFILE, proxy, self.rows[1]), access_revision=2)
        items = self.page()
        versions = [item for item in items if item['proxy'] == proxy]
        self.assertEqual(len(versions), 2)
        other = next(item for item in items if item['proxy'] != proxy)
        body = dict(name=NAME, items=[other, versions[1]])
        confirmed = self.preview(body)
        with self.database() as conn:
            conn.execute("UPDATE results SET payload=json_set(payload,'$.samples[0].status',429) "
                         "WHERE proxy=? AND access_revision=2", (proxy,))
        before = self.snapshot()
        self.error(APPLY, confirmed)
        self.error(PREVIEW, body)
        self.preview(dict(name=NAME, items=[other, versions[0]]))
        self.assertEqual(self.snapshot(), before)

    def test_exclusion_endpoint_identity_profile_and_publication_are_rechecked(self):
        self.start()
        items = self.page()
        body = dict(name=NAME, items=items)
        proxy = items[-1]['proxy']
        confirmed = self.preview(body)
        with self.database() as conn:
            db.add_scope_exclusion(conn, proxy)
        self.error(APPLY, confirmed)
        self.error(PREVIEW, body)
        with self.database() as conn:
            db.clear_scope_exclusions(conn)
            conn.execute('UPDATE endpoints SET canonical=? WHERE id=?',
                         ('http://different.invalid:8888', db.endpoint_id(proxy)))
        self.error(PREVIEW, body)
        with self.database() as conn:
            conn.execute('UPDATE endpoints SET canonical=? WHERE id=?', (proxy, db.endpoint_id(proxy)))
            conn.execute('UPDATE profiles SET config=? WHERE id=?',
                         (json.dumps(dict(ws.PROFILE_CONFIG, attempts=1)), PROFILE))
        self.error(PREVIEW, body)
        latest = self.preview(dict(name=NAME, items=self.page()))
        ws.publish_generation(self.home, self.rows, PROFILE, name='.generation-replaced')
        self.error(APPLY, latest)

    def test_loss_of_visibility_in_same_generation_does_not_invalidate_other_rows(self):
        self.start()
        items = self.page()
        body = self.preview(dict(name=NAME, items=items))
        generation = self.home / 'exports' / 'generations' / self.app.snapshot().generation
        visible = [r for r in self.rows if r['proxy'] != items[-1]['proxy']]
        (generation / 'ranked.json').write_text(json.dumps(visible), encoding='utf-8')
        self.error(APPLY, body)
        self.preview(dict(name=NAME, items=items[:-1]))

    def check_write_failure(self, body):
        with self.database() as conn:
            conn.execute("""
                CREATE TRIGGER reject_second BEFORE INSERT ON membership
                WHEN EXISTS (SELECT 1 FROM membership WHERE collection_id=NEW.collection_id AND origin='manual')
                BEGIN SELECT RAISE(ABORT, 'PRIVATE-trigger-failure'); END
            """)
        before = self.snapshot()
        self.error(APPLY, body, 500)
        self.assertEqual(self.snapshot(), before)

    def test_database_failure_after_first_member_rolls_back_without_sql_details(self):
        self.start()
        self.check_write_failure(self.preview(dict(name=NAME, items=self.page())))

    def test_add_rolls_back_both_new_members_on_second_insert_failure(self):
        self.start()
        items = self.page()
        target = self.private_collection(items[0])
        self.check_write_failure(self.preview_add(target, items, already=items[:1]))

    def test_full_selection_uses_bounded_reads_and_rechecks_in_write_transaction(self):
        self.start(gui.MAX_SELECTION + 1)
        items = []
        for offset in range(0, len(self.rows), gui.PAGE_SIZE_MAX):
            items.extend(self.page(offset=offset))
        self.assertEqual(len(items), gui.MAX_SELECTION + 1)
        self.error(PREVIEW, dict(name=NAME, items=items), 400)
        statements = []
        read = self.app.read_connection
        write = self.app.collection_write

        def traced_read():
            conn = read()
            conn.set_trace_callback(statements.append)
            return conn

        @contextmanager
        def traced_write():
            with write() as conn:
                conn.set_trace_callback(statements.append)
                yield conn

        with patch.object(self.app, 'read_connection', traced_read), \
                patch.object(self.app, 'collection_write', traced_write):
            body = self.preview(dict(name='x'*160, items=items[:-1]))
            self.assertLess(len(statements), 100)
            statements.clear()
            identifier = self.apply(body)
        sql = [' '.join(statement.upper().split()) for statement in statements]
        self.assertLess(sum(s.startswith(('SELECT ', 'WITH ')) for s in sql), 100)
        begin = next(i for i, s in enumerate(sql) if s.startswith('BEGIN IMMEDIATE'))
        insert = next(i for i, s in enumerate(sql) if 'INTO MEMBERSHIP' in s)
        self.assertTrue(any('RESULTS' in s and 'SELECT' in s for s in sql[begin+1:insert]))
        with self.database() as conn:
            self.assertEqual(conn.execute('SELECT COUNT(*) FROM membership WHERE collection_id=?',
                                          (identifier,)).fetchone()[0], gui.MAX_SELECTION)
