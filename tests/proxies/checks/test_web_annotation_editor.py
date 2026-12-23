"""One-proxy edits, field-level conflicts and undo through the local HTTP API."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
import json
import shutil
import threading
import unittest
from unittest.mock import patch

from proxy_workbench.base.storage import db
from proxy_workbench.web import app as gui
from proxy_workbench.proxies.checks import engine as proxytool
from tests.support import web_support as ws
from tests.support import workbench_support as fixture


EDIT = '/api/annotations/edit'
PROXY = 'socks5://edge.example.invalid:1080'
SECOND = 'http://192.0.2.2:8080'
FIELDS = {'favorite', 'tags', 'note'}


class AnnotationEditorTests(unittest.TestCase):
    def setUp(self):
        self.rows = [ws.measurement(address) for address in (PROXY, SECOND)]
        self.home = ws.build_data(self.rows)
        self.addCleanup(shutil.rmtree, self.home)
        server = ws.ServerFixture(self.home)
        self.addCleanup(server.close)
        self.client = server.client
        self.app = server.app

    def get(self, route, **params):
        response = self.client.get(route, params=params)
        self.assertEqual(response.status_code, 200, response.text[:200])
        return response.json()

    def detail(self, proxy=PROXY):
        row = self.get('/api/result-detail', proxy=proxy)
        self.assertEqual(row['proxy'], proxy)
        versions = row['annotation_versions']
        self.assertEqual(set(versions), FIELDS)
        self.assertTrue(all(isinstance(v, str) and v for v in versions.values()))
        return row

    def post(self, path, body, status=200):
        response = self.client.post(path, json=body)
        self.assertEqual(response.status_code, status, response.text[:200])
        if status != 200:
            self.assertNotIn('PRIVATE-', response.text)
        return response.json()

    def edit(self, row, changes, status=200):
        body = dict(proxy=row['proxy'], changes=changes, annotation_versions=row['annotation_versions'])
        return self.post(EDIT, body, status)

    def undo(self, edit, status=200):
        return self.post('/api/history/undo', dict(id=edit['history']['id']), status)

    def state(self):
        return (self.get('/api/annotations')['entries'], self.get('/api/history')['entries'])

    def test_one_save_one_public_history_entry_and_noop_after_normalization(self):
        initial = self.detail()
        self.assertEqual(initial['annotation_versions'], self.detail()['annotation_versions'])
        changes = dict(favorite=True, tags=['  PRIVATE-Tag  ', 'PRIVATE-tag', 'PRIVATE-Tag'],
                       note='  PRIVATE-Заметка\nВторая строка  ')
        saved = self.edit(initial, changes)
        self.assertIs(saved['changed'], True)
        self.assertEqual(saved['proxy'], PROXY)
        self.assertIs(saved['favorite'], True)
        self.assertCountEqual(saved['tags'], ['PRIVATE-Tag', 'PRIVATE-tag'])
        self.assertEqual(saved['note'], changes['note'])
        reloaded = self.detail()
        for key in FIELDS | {'annotation_versions'}:
            self.assertEqual(saved[key], reloaded[key])
        self.assertNotIn('PRIVATE-', json.dumps(saved['annotation_versions']))
        history = saved['history']
        self.assertEqual((history['kind'], history['summary'], history['count']), ('annotations', 'edit: 1', 1))
        self.assertTrue(history['recoverable'])
        self.assertNotIn('undo', history)
        before = self.state()
        self.assertEqual(before[1], [history])
        for public in (before[1], self.get('/api/state')['history']):
            self.assertNotIn('PRIVATE-', json.dumps(public))
        same = self.edit(saved, changes)
        self.assertIs(same['changed'], False)
        self.assertIsNone(same['history'])
        self.assertEqual(same['annotation_versions'], saved['annotation_versions'])
        self.assertEqual(self.state(), before)
        self.undo(saved)
        self.assertEqual(self.state()[0], {})
        self.undo(saved, 400)

    def test_independent_tabs_merge_only_touched_fields_and_refuse_stale_bundle(self):
        a, b = self.detail(), self.detail()
        first = self.edit(a, dict(note='PRIVATE-first'))
        old = b['annotation_versions']
        self.assertNotEqual(first['annotation_versions']['note'], old['note'])
        for key in ('tags', 'favorite'):
            self.assertEqual(first['annotation_versions'][key], old[key])
        # The note token is stale but this tab edits tags only.
        second = self.edit(b, dict(tags=['PRIVATE-second']))
        self.assertEqual(second['note'], first['note'])
        self.assertEqual(second['annotation_versions']['note'], first['annotation_versions']['note'])
        self.assertNotEqual(second['annotation_versions']['tags'], old['tags'])
        before = self.state()
        for changes in (dict(favorite=True, note='PRIVATE-conflict'), dict(tags=[], favorite=True)):
            self.edit(b, changes, 409)
            self.assertEqual(self.state(), before)
        # No tokens required for fields omitted from changes.
        result = self.post(EDIT, dict(proxy=PROXY, changes=dict(favorite=True),
                                      annotation_versions=dict(favorite=old['favorite'])))
        self.assertIs(result['favorite'], True)
        self.assertEqual((result['tags'], result['note']), (second['tags'], first['note']))

    def test_simultaneous_writers_cannot_both_replace_the_same_note(self):
        initial = self.detail()
        ready = threading.Barrier(2, timeout=5)

        def writer(value):
            ready.wait()
            return self.client.post(EDIT, json=dict(proxy=PROXY, changes=dict(note=value),
                                                    annotation_versions=initial['annotation_versions']))

        with ThreadPoolExecutor(max_workers=2) as workers:
            responses = list(workers.map(writer, ['PRIVATE-left', 'PRIVATE-right']))
        saved, conflict = sorted(responses, key=lambda response: response.status_code)
        self.assertEqual((saved.status_code, conflict.status_code), (200, 409))
        self.assertNotIn('PRIVATE-', conflict.text)
        self.assertEqual(self.detail()['note'], saved.json()['note'])
        self.assertEqual(self.state()[1], [saved.json()['history']])

    def test_undo_reverses_only_actual_changes_and_preserves_later_tag_edits(self):
        initial = self.edit(self.detail(), dict(tags=['old', 'kept'], note='PRIVATE-original'))
        edit = self.edit(initial, dict(tags=['added', 'kept'], favorite=True, note=initial['note']))
        # Concurrent bulk tools may change any untouched tag, and a field sent
        # unchanged must not be part of the editor's undo operation.
        scope = dict(scope='all_matching', query=dict(q=PROXY, view='all'))
        for data in (dict(op='tag', tag='later'), dict(op='untag', tag='kept'),
                     dict(op='note', note='PRIVATE-later')):
            self.post('/api/results/bulk', dict(scope, **data))
        self.undo(edit)
        row = self.detail()
        self.assertIs(row['favorite'], False)
        self.assertEqual(row['note'], 'PRIVATE-later')
        self.assertCountEqual(row['tags'], ['old', 'later'])

    def test_conflicting_undo_is_atomic_and_retryable(self):
        original = self.edit(self.detail(), dict(tags=['PRIVATE-tag'], favorite=True, note='PRIVATE-original'))
        for changes in (dict(note='PRIVATE-new'), dict(tags=[]), dict(favorite=False)):
            with self.subTest(field=next(iter(changes))):
                newer = self.edit(self.detail(), changes)
                before = self.state()
                self.undo(original, 400)
                self.assertEqual(self.state(), before)
                self.undo(newer)
        self.undo(original)
        self.assertEqual(self.state()[0], {})

    def test_validation_is_atomic_and_exact_limits_and_deletion_work(self):
        initial = self.detail()
        versions = initial['annotation_versions']
        body = dict(proxy=PROXY, annotation_versions=versions, changes=dict(favorite=True, note='PRIVATE-text'))
        invalid = [dict(changes=changes) for changes in (
            {}, None, [], dict(favorite=1), dict(favorite='true'), dict(note=False),
            dict(note='x' * 2001), dict(note='PRIVATE-other', excluded=True), dict(tags='wrong'),
            dict(tags=['']), dict(tags=['   ']), dict(tags=['good', 1]), dict(tags=['a\nb']),
            dict(tags=['a\rb']), dict(tags=['Я' * 41], favorite=True),
        )]
        invalid.extend((dict(annotation_versions=None), dict(annotation_versions=dict(favorite=versions['favorite'])),
                        dict(annotation_versions=dict(versions, note=1)), dict(proxy='http://invalid:bad'),
                        dict(proxy='socks5://user:PRIVATE-credentials@edge.example.invalid:1080')))
        for index, fields in enumerate(invalid):
            with self.subTest(index=index):
                self.post(EDIT, dict(body, **fields), 400)
        self.assertEqual(self.state(), ({}, []))
        note = ' ' + 'Ї' * 1997 + '\n '
        saved = self.edit(initial, dict(note=note, tags=['Я' * 40]))
        self.assertEqual((saved['note'], saved['tags']), (note, ['Я' * 40]))
        cleared = self.edit(saved, dict(note='', tags=[]))
        self.assertEqual((cleared['note'], cleared['tags']), ('', []))
        self.assertNotIn('note', self.state()[0].get(PROXY, {}))
        self.undo(cleared)
        self.assertEqual(self.detail()['note'], note)

    def test_tokens_are_bound_to_address_session_and_current_publication(self):
        initial = self.detail()
        changes = dict(note='PRIVATE-new')
        self.edit(dict(initial, proxy=SECOND), changes, 409)
        tokens = initial['annotation_versions']
        self.edit(dict(initial, annotation_versions=dict(tokens, note=tokens['tags'])), changes, 409)
        other_home = ws.build_data(self.rows)
        self.addCleanup(shutil.rmtree, other_home)
        with closing(ws.ServerFixture(other_home)) as other:
            foreign = other.client.get('/api/result-detail', params={'proxy': PROXY}).json()
            self.edit(foreign, changes, 409)
        ws.publish_generation(self.home, self.rows, ws.profile_id(), name='.generation-replaced')
        self.edit(initial, changes, 409)
        current = self.detail()
        self.assertNotEqual(initial['annotation_versions'], current['annotation_versions'])
        # A published row can also disappear from SQLite without the generation
        # changing. The signed version alone is not evidence that it still exists.
        second = self.detail(SECOND)
        with closing(proxytool.open_db(self.home / 'proxies.sqlite3')) as conn, conn:
            conn.execute('DELETE FROM results WHERE proxy=?', (SECOND,))
        self.edit(second, changes, 409)
        ws.publish_generation(self.home, self.rows[1:], ws.profile_id(), name='.generation-hidden')
        self.edit(current, changes, 409)
        self.assertEqual(self.state(), ({}, []))

    def test_profile_change_with_identical_address_and_generation_name(self):
        previous = self.detail()
        alternate = dict(ws.PROFILE_CONFIG, attempts=1)
        profile = ws.profile_id(alternate)
        with closing(proxytool.open_db(self.home / 'proxies.sqlite3')) as conn, conn:
            fixture.store_profile(conn, profile, alternate)
            row = fixture.store_result(conn, (profile, PROXY, self.rows[0]))
        generation = self.home / 'exports' / 'generations' / previous['generation']
        path = generation / 'status.json'
        status = json.loads(path.read_text(encoding='utf-8'))
        status.update(profile=profile, checked=1, exported=1, scope_candidates=1)
        path.write_text(json.dumps(status), encoding='utf-8')
        (generation / 'ranked.json').write_text(json.dumps([row]), encoding='utf-8')
        current = self.detail()
        self.assertEqual(current['profile_id'], profile)
        self.assertEqual(previous['generation'], current['generation'])
        self.assertNotEqual(previous['annotation_versions'], current['annotation_versions'])
        self.edit(previous, dict(note='PRIVATE-stale'), 409)
        self.assertEqual(self.state(), ({}, []))

    def test_scope_exclusion_revokes_an_open_editor(self):
        previous = self.detail()
        with closing(proxytool.open_db(self.home / 'proxies.sqlite3')) as conn, conn:
            db.add_scope_exclusion(conn, PROXY)
        self.edit(previous, dict(note='PRIVATE-hidden'), 409)
        self.assertEqual(self.state(), ({}, []))

    def test_unpublished_local_results_remain_read_only(self):
        previous = self.detail()
        (self.home / 'exports').rename(self.home / 'archived')
        row = self.get('/api/result-detail', proxy=PROXY)
        self.assertEqual(row['proxy'], PROXY)
        self.assertIsNone(row['annotation_versions'])
        self.edit(previous, dict(note='PRIVATE-unpublished'), 409)
        self.assertEqual(self.state(), ({}, []))

    def test_existing_note_rolls_back_if_writing_the_history_fails(self):
        initial = self.edit(self.detail(), dict(note='PRIVATE-before'))
        before = self.state()
        with patch.object(self.app.history, 'write', side_effect=OSError('disk error')):
            self.edit(initial, dict(note='PRIVATE-new', favorite=True), 500)
        self.assertEqual(self.state(), before)
        self.assertEqual(self.detail()['note'], 'PRIVATE-before')

    def test_corrupt_history_or_annotations_cannot_be_overwritten(self):
        initial = self.edit(self.detail(), dict(note='PRIVATE-before'))
        for target in (self.app.history.path, self.app.annotations.path):
            original = target.read_bytes()
            target.write_bytes(b'{not json')
            try:
                before = [f.read_bytes() for f in (self.app.annotations.path, self.app.history.path)]
                self.edit(initial, dict(note='PRIVATE-new'), 400)
                self.assertEqual([f.read_bytes() for f in (self.app.annotations.path, self.app.history.path)], before)
                if target == self.app.annotations.path:
                    self.assertIsNone(self.get('/api/result-detail', proxy=PROXY)['annotation_versions'])
            finally:
                target.write_bytes(original)

    def test_detail_lookup_uses_the_endpoint_index_and_supports_the_legacy_key(self):
        with closing(self.app.read_connection()) as conn:
            traced = []
            conn.set_trace_callback(traced.append)
            current = gui.App._detail_record(conn, ws.profile_id(), PROXY)
            conn.set_trace_callback(None)
            query, = [s for s in traced if s.startswith('SELECT payload FROM results')]
            steps = [r[3] for r in conn.execute('EXPLAIN QUERY PLAN ' + query)]
            self.assertTrue(any('SEARCH results' in s and 'endpoint_id=?' in s for s in steps), steps)
        with closing(proxytool.open_db(self.home / 'proxies.sqlite3')) as conn, conn:
            conn.execute('ALTER TABLE results RENAME TO original_results')
            conn.execute('CREATE VIEW results AS SELECT profile, proxy, payload FROM original_results')
            self.assertEqual(gui.App._detail_record(conn, ws.profile_id(), PROXY), current)
