"""Authenticated undo previews and confirmation on the synthetic loopback GUI."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
import json
import shutil
import threading
import unittest
from unittest.mock import patch

from tests.support import web_support as ws


HISTORY = '/api/history'
PREVIEW = HISTORY + '/undo-preview'
UNDO = HISTORY + '/undo'
A = 'http://192.0.2.1:8080'
B = 'http://192.0.2.2:8080'
ZERO = dict(addresses=0, favorites_added=0, favorites_removed=0, tags_added=0, tags_removed=0,
            notes_restored=0, notes_cleared=0, exclusions_added=0, exclusions_removed=0, denylist_removed=0)


class HistoryPreviewTests(unittest.TestCase):
    def setUp(self):
        self.home = ws.build_data([ws.measurement(proxy) for proxy in (A, B)])
        self.addCleanup(shutil.rmtree, self.home)
        server = ws.ServerFixture(self.home)
        self.addCleanup(server.close)
        self.app, self.client = server.app, server.client

    def files(self):
        return {p.name: ws.file_snapshot(p, digest=False)
                for p in self.home.iterdir() if p.is_file() and not p.name.startswith('proxies.sqlite3')}

    def public(self, data):
        text = json.dumps(data, ensure_ascii=False)
        for private in (A, B, 'PRIVATE-', '"undo"'):
            self.assertNotIn(private, text)

    def post(self, path, body, status=200):
        response = self.client.post(path, json=body)
        self.assertEqual(response.status_code, status, response.text[:200])
        if path in (PREVIEW, UNDO):
            self.public(response.json())
        return response.json()

    def bulk(self, op, proxy='', **kwargs):
        body = dict(scope='all_matching', op=op, query=dict(view='all', q=proxy), **kwargs)
        return self.post('/api/results/bulk', body)['history']['id']

    def entries(self):
        return self.client.get('/api/annotations').json()['entries']

    def preview(self, identifier, reason='ready', **counts):
        before = self.files()
        data = self.post(PREVIEW, dict(id=identifier))
        self.assertEqual(self.files(), before)
        self.assertEqual(set(data), {'id', 'allowed', 'reason', 'counts', 'preview_token'})
        self.assertEqual((data['id'], data['reason']), (identifier, reason))
        self.assertIs(data['allowed'], reason == 'ready')
        self.assertEqual(data['counts'], dict(ZERO, **counts))
        self.assertTrue(all(type(value) is int for value in data['counts'].values()))
        token = data['preview_token']
        if reason == 'ready':
            self.assertTrue(isinstance(token, str) and token)
        else:
            self.assertIsNone(token)
        return dict(id=identifier, preview_token=token)

    def reject(self, confirmation):
        before = self.files()
        self.post(UNDO, confirmation, 409)
        self.assertEqual(self.files(), before)

    def test_authentication_identifiers_and_limit_bounds(self):
        identifier = self.bulk('note', A, note='PRIVATE-note')
        confirm = self.preview(identifier, addresses=1, notes_cleared=1)
        before = self.files()
        for headers in ({'X-Workbench-Token': ''}, {'Origin': 'https://other.invalid'}):
            self.assertEqual(self.client.get(HISTORY, headers=headers).status_code, 403)
            for path, body in ((PREVIEW, dict(id=identifier)), (UNDO, confirm)):
                response = self.client.post(path, json=body, headers=headers)
                self.assertEqual(response.status_code, 403)
                self.public(response.json())
        for body in ({}, {'id': ''}, {'id': '  '}, {'id': None}, {'id': 42}, []):
            self.post(PREVIEW, body, 400)
        for limit in (0, -1, 51, '2.5', 'many', '', [1, 50]):
            self.assertEqual(self.client.get(HISTORY, params={'limit': limit}).status_code, 400)
        self.reject(dict(preview_token=confirm['preview_token']))
        for invalid in ('', None, False, 'not-a-token'):
            self.reject(dict(confirm, preview_token=invalid))
        self.assertEqual(self.files(), before)

    def test_full_cached_history_and_undo_beyond_the_default_window(self):
        ids = [self.bulk('tag', A, tag='PRIVATE-tag-00')]
        expired = self.preview(ids[0], addresses=1, tags_removed=1)
        ids.extend(self.bulk('tag', A, tag=f'PRIVATE-tag-{i:02}') for i in range(1, 51))
        with patch.object(self.app, '_history_document', wraps=self.app._history_document) as read:
            state = self.client.get('/api/state').json()['history']
            regular = self.client.get(HISTORY).json()['entries']
            one = self.client.get(HISTORY, params={'limit': 1}).json()
            full = self.client.get(HISTORY, params={'limit': 50}).json()
            self.assertEqual(read.call_count, 1)
        self.assertEqual((len(state), len(regular), len(full['entries'])), (10, 20, 50))
        self.assertEqual((one['limit'], full['limit']), (1, 50))
        self.assertEqual([entry['id'] for entry in full['entries']], ids[:0:-1])
        for page in (state, regular, one['entries']):
            self.assertEqual(page, full['entries'][:len(page)])
        self.public(full)
        self.public(self.app._history_cache)
        self.preview(ids[0], 'unavailable')
        self.reject(expired)
        confirm = self.preview(ids[1], addresses=1, tags_removed=1)
        self.assertEqual(self.post(UNDO, confirm)['undone'], ids[1])
        self.assertEqual(self.entries()[A]['tags'], [f'PRIVATE-tag-{i:02}' for i in range(51) if i != 1])
        refreshed = self.client.get(HISTORY, params={'limit': 50}).json()['entries']
        self.assertEqual([row['id'] for row in refreshed if row.get('undone')], [ids[1]])
        self.preview(ids[1], 'undone')
        self.reject(confirm)

    def test_simultaneous_confirmations_apply_exactly_once(self):
        identifier = self.bulk('note', note='PRIVATE-note')
        confirm = self.preview(identifier, addresses=2, notes_cleared=2)
        ready = threading.Barrier(2, timeout=5)

        def undo():
            ready.wait()
            return self.client.post(UNDO, json=confirm)

        with ThreadPoolExecutor(max_workers=2) as workers:
            requests = [workers.submit(undo) for _ in range(2)]
            responses = [request.result(timeout=10) for request in requests]
        self.assertEqual(sorted(r.status_code for r in responses), [200, 409])
        for response in responses:
            self.public(response.json())
        self.assertEqual(self.entries(), {})
        self.preview(identifier, 'undone')

    def test_bulk_deltas_are_in_the_direction_of_the_undo(self):
        original = {A: dict(favorite=True, tags=['PRIVATE-old'], note='PRIVATE-old', excluded=True)}
        self.app.annotations.write(dict(entries=original))
        cases = [
            ('unfavorite', A, {}, dict(addresses=1, favorites_added=1)),
            ('favorite', B, {}, dict(addresses=1, favorites_removed=1)),
            ('untag', A, dict(tag='PRIVATE-old'), dict(addresses=1, tags_added=1)),
            ('tag', '', dict(tag='PRIVATE-group'), dict(addresses=2, tags_removed=2)),
            ('note', '', dict(note='PRIVATE-group'), dict(addresses=2, notes_restored=1, notes_cleared=1)),
            ('exclude', B, {}, dict(addresses=1, exclusions_removed=1)),
            ('include', A, {}, dict(addresses=1, exclusions_added=1)),
        ]
        for op, proxy, options, changes in cases:
            with self.subTest(op=op):
                identifier = self.bulk(op, proxy, **options)
                self.post(UNDO, self.preview(identifier, **changes))
                self.assertEqual(self.entries(), original)
        noop = self.bulk('favorite', A)
        self.preview(noop, 'unavailable')

    def test_removing_an_absent_favorite_or_note_has_no_recoverable_change(self):
        for op, options in (('unfavorite', {}), ('note', dict(note=''))):
            with self.subTest(op=op):
                identifier = self.bulk(op, B, **options)
                self.preview(identifier, 'unavailable')
                self.assertEqual(self.entries(), {})

    def test_editor_counts_changed_tag_memberships_and_preserves_a_later_tag(self):
        self.app.annotations.write(dict(entries={A: dict(tags=['PRIVATE-old', 'stay'], note='PRIVATE-before')}))
        row = self.client.get('/api/result-detail', params={'proxy': A}).json()
        saved = self.post('/api/annotations/edit', dict(
            proxy=A, annotation_versions=row['annotation_versions'],
            changes=dict(tags=['PRIVATE-new', 'stay', 'extra'], favorite=True, note='')))
        self.bulk('tag', A, tag='PRIVATE-later')
        confirm = self.preview(saved['history']['id'], addresses=1, tags_removed=2, tags_added=1,
                               favorites_removed=1, notes_restored=1)
        self.post(UNDO, confirm)
        self.assertEqual(self.entries(), {A: dict(tags=['PRIVATE-later', 'PRIVATE-old', 'stay'], note='PRIVATE-before')})

    def test_group_import_conflict_cancels_the_whole_undo_then_can_be_retried(self):
        original = {A: dict(note='PRIVATE-local', tags=['shared'])}
        self.app.annotations.write(dict(entries=original))
        records = [dict(proxy=A, tags=['shared', 'PRIVATE-new'], note='PRIVATE-first'),
                   dict(proxy=B, tags=['PRIVATE-a', 'PRIVATE-b'], favorite=True, note='PRIVATE-second')]
        payload = dict(fields=['favorite', 'tags', 'note'], note_mode='replace',
                       document=dict(kind='proxy-workbench-annotations', version=1, entries=records))
        plan = self.post('/api/annotations/import-preview', payload)
        imported = self.post('/api/annotations/import', dict(payload, preview_token=plan['preview_token']))
        identifier = imported['history']['id']
        counts = dict(addresses=2, favorites_removed=1, tags_removed=3, notes_restored=1, notes_cleared=1)
        old = self.preview(identifier, **counts)
        newer = self.bulk('untag', B, tag='PRIVATE-a')
        self.preview(identifier, 'conflict')
        self.reject(old)
        # Existing callers without a preview may still request a specific undo.
        self.post(UNDO, dict(id=newer))
        self.post(UNDO, self.preview(identifier, **counts))
        self.assertEqual(self.entries(), original)

    def test_token_binds_selected_id_session_and_original_history_contents(self):
        first = self.bulk('note', A, note='PRIVATE-active')
        second = self.bulk('note', B, note='PRIVATE-active')
        confirm = self.preview(first, addresses=1, notes_cleared=1)
        self.reject(dict(confirm, id=second))
        # Same identifiers, history and marks under a different server session.
        home = ws.build_data([ws.measurement(proxy) for proxy in (A, B)])
        self.addCleanup(shutil.rmtree, home)
        with closing(ws.ServerFixture(home)) as other:
            other.app.annotations.write(self.app.annotations.read())
            other.app.history.write(self.app.history.read())
            token = other.client.post(PREVIEW, json=dict(id=first)).json()['preview_token']
            self.reject(dict(confirm, preview_token=token))
        # A local edit can leave all counters unchanged while altering the
        # source being confirmed. No new history entry is needed to detect it.
        self.app.set_annotation([B], 'favorite')
        self.reject(confirm)
        confirm = self.preview(first, addresses=1, notes_cleared=1)
        # Keep the id and current note intact, but change the old value that
        # would be restored. Confirmation of the previous operation must expire.
        history = self.app.history.read()
        history['entries'][0]['undo']['before'][A] = 'PRIVATE-different'
        self.app.history.write(history)
        self.reject(confirm)
        current = self.preview(first, addresses=1, notes_restored=1)
        self.post(UNDO, current)
        self.assertEqual(self.entries()[A]['note'], 'PRIVATE-different')
        self.assertEqual(self.entries()[B]['note'], 'PRIVATE-active')

    def test_legacy_descriptors_and_nonrecoverable_entries(self):
        self.app.annotations.write(dict(entries={A: dict(favorite=True, note='PRIVATE-new')}))
        old = dict(kind='annotations', before={A: dict(note='PRIVATE-old')})
        entries = [dict(id=op, kind='annotations', summary=f'{op}: 1', undo=old, recoverable=True)
                   for op in ('favorite', 'note', 'tag')]
        entries.append(dict(id='job', kind='job', job_id='PRIVATE-job', recoverable=False))
        self.app.history.write(dict(entries=entries))
        self.preview('missing', 'unavailable')
        self.preview('job', 'unavailable')
        self.preview('note', 'legacy')
        self.preview('tag', 'legacy')
        self.post(UNDO, self.preview('favorite', addresses=1, favorites_removed=1))
        self.assertEqual(self.entries(), {A: dict(note='PRIVATE-new')})

    def test_denylist_counts_only_surviving_rules_and_rechecks_before_undo(self):
        path = self.home / 'denylist.txt'
        unrelated = '203.0.113.0/24'
        path.write_text(f'{A}\n{B}\n{unrelated}', encoding='utf-8')
        history = self.app.record_history('denylist', 'denylist: 2', dict(kind='denylist', removed=[A, B]), count=2)
        identifier = history['id']
        both = self.preview(identifier, addresses=2, denylist_removed=2)
        path.write_text(f'{B}\n{unrelated}', encoding='utf-8')
        self.reject(both)
        one = self.preview(identifier, addresses=1, denylist_removed=1)
        path.write_text(unrelated, encoding='utf-8')
        self.preview(identifier, 'conflict')
        self.reject(one)
        path.write_text(f'{B}\n{unrelated}', encoding='utf-8')
        self.post(UNDO, self.preview(identifier, addresses=1, denylist_removed=1))
        self.assertEqual(path.read_text(encoding='utf-8').splitlines(), [unrelated])

    def test_external_denylist_change_cannot_be_overwritten_by_stale_settings(self):
        self.app.save(dict(self.app.settings(), denylist=f'{A}\n{B}'))
        history = self.app.record_history('denylist', 'denylist: 2', dict(kind='denylist', removed=[A, B]), count=2)
        identifier = history['id']
        confirm = self.preview(identifier, addresses=2, denylist_removed=2)
        # A separate edit removes one original rule and adds an unrelated one.
        (self.home / 'denylist.txt').write_text(f'{B}\n203.0.113.0/24', encoding='utf-8')
        before = self.files()
        self.preview(identifier, 'conflict')
        self.reject(confirm)
        self.post(UNDO, dict(id=identifier), 400)
        self.assertEqual(self.files(), before)

    def test_write_failures_leave_rules_and_undo_state_recoverable(self):
        self.app.save(dict(self.app.settings(), denylist=f'{A}\n{B}'))
        entry = self.app.record_history('denylist', 'denylist: 1', dict(kind='denylist', removed=[B]), count=1)
        confirmation = self.preview(entry['id'], addresses=1, denylist_removed=1)
        paths = [self.home / name for name in ('gui-settings.json', 'denylist.txt', 'gui-history.json')]
        before = [p.read_bytes() for p in paths]
        for failure in (patch.object(self.app.history, 'write', side_effect=OSError('PRIVATE-log')),
                        patch('proxy_workbench.web.app._write_settings', side_effect=OSError('PRIVATE-settings'))):
            with failure:
                self.post(UNDO, confirmation, 500)
            self.assertEqual([p.read_bytes() for p in paths], before)
        self.post(UNDO, confirmation)
        self.assertEqual(paths[1].read_text(encoding='utf-8'), A)
