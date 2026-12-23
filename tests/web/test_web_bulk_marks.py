"""Authenticated previews, guarded writes and group undo for table marks."""
from concurrent.futures import ThreadPoolExecutor
import json
import shutil
import sqlite3
import threading
import unittest
from unittest.mock import patch

from proxy_workbench.base.storage import db
from proxy_workbench.web import app as gui
from tests.support import web_support as ws
from tests.support import workbench_support as fixture


PREVIEW = '/api/results/marks-preview'
APPLY = '/api/results/marks-apply'
NOW = 1_800_000_000
A, B, C, D = (f'http://item{i:03}.invalid:8080' for i in range(4))
TAG = 'PRIVATE-tag'
NOTE = 'PRIVATE-note\nДругая строка'


def counts(rows, changed, *, addresses=None, created=0, overwritten=0, cleared=0, protected=0):
    addresses = rows if addresses is None else addresses
    return dict(rows=rows, addresses=addresses, changed=changed, unchanged=addresses - changed,
                created_notes=created, overwritten_notes=overwritten, cleared_notes=cleared,
                protected_notes=protected)


class BulkMarksTests(unittest.TestCase):
    def start(self, size=4):
        self.rows = [ws.measurement(f'http://item{i:03}.invalid:8080', now=NOW, latency=i + 1)
                     for i in range(size)]
        self.home = ws.build_data(self.rows, now=NOW)
        self.addCleanup(shutil.rmtree, self.home)
        self.conn = sqlite3.connect(self.home / 'proxies.sqlite3')
        self.addCleanup(self.conn.close)
        server = ws.ServerFixture(self.home)
        self.addCleanup(server.close)
        self.client, self.app = server.client, server.app
        self.enterContext(patch.object(gui.time, 'time', return_value=NOW))

    def files(self):
        return {p.relative_to(self.home): ws.file_snapshot(p)
                for p in self.home.rglob('*') if p.is_file() and not p.name.endswith('-shm')}

    def table(self, query):
        response = self.client.post('/api/results/query', json=dict(query=query))
        self.assertEqual(response.status_code, 200, response.text[:200])
        return response.json()

    def request(self, op, scope='all_matching', *, query=None, **options):
        query = dict(view='all', sort='speed') if query is None else query
        return dict(op=op, scope=scope, scope_digest=self.table(query)['scope_digest'], query=query, **options)

    def post(self, path, body, status=200, **options):
        response = self.client.post(path, json=body, **options)
        self.assertEqual(response.status_code, status, response.text[:200])
        self.assertEqual(response.headers['cache-control'], 'no-store')
        for marker in ('PRIVATE-', '.invalid', 'item000', ws.profile_id(), str(self.home),
                       'Traceback', 'sqlite3.', '"undo"'):
            self.assertNotIn(marker, response.text)
        data = response.json()
        if status != 200:
            self.assertIn('error', data)
            self.assertNotIn('counts', data)
            self.assertNotIn('preview_token', data)
            if status == 409:
                self.assertEqual(data['code'], 'marks_changed')
        return data

    def preview(self, body, expected):
        before = self.files()
        result = self.post(PREVIEW, body)
        self.assertEqual(self.files(), before)
        self.assertEqual(set(result), {'preview_token', 'counts'})
        self.assertEqual(result['counts'], expected)
        self.assertTrue(all(type(v) is int for v in result['counts'].values()))
        self.assertIsInstance(result['preview_token'], str)
        self.assertTrue(result['preview_token'])
        return dict(body, preview_token=result['preview_token'])

    def apply(self, confirmed, expected):
        before = self.files()
        result = self.post(APPLY, confirmed)
        self.assertEqual(set(result), {'counts', 'history'})
        self.assertEqual(result['counts'], expected)
        history = result['history']
        if not expected['changed']:
            self.assertIsNone(history)
            self.assertEqual(self.files(), before)
            return
        self.assertTrue(history['recoverable'])
        self.assertEqual((history['kind'], history['count']), ('annotations', expected['changed']))
        self.assertEqual(self.history()[0], history)
        return history['id']

    def save(self, body, expected):
        return self.apply(self.preview(body, expected), expected)

    def entries(self):
        return self.client.get('/api/annotations').raise_for_status().json()['entries']

    def history(self):
        data = self.client.get('/api/history').raise_for_status().json()['entries']
        for marker in ('PRIVATE-', '.invalid', '"undo"'):
            self.assertNotIn(marker, json.dumps(data))
        return data

    def legacy(self, proxy, op, **options):
        response = self.client.post('/api/results/bulk', json=dict(
            op=op, scope='selected', proxies=[proxy], **options))
        self.assertEqual(response.status_code, 200, response.text[:200])
        return response.json()['history']['id']

    def undo(self, identifier):
        body = dict(id=identifier)
        preview = self.post('/api/history/undo-preview', body)
        self.assertTrue(preview['allowed'])
        result = self.post('/api/history/undo', dict(body, preview_token=preview['preview_token']))
        self.assertEqual(result['undone'], identifier)

    def test_fill_overwrite_and_clear_notes_and_undo_only_actual_changes(self):
        self.start()
        initial = {A: dict(note='PRIVATE-old', custom=3), B: dict(note=NOTE),
                   C: dict(favorite=True), D: dict(tags=[TAG])}
        self.app.annotations.write(dict(version=3, entries=initial))
        fill = self.request('note', note=NOTE, note_mode='empty')
        edit = self.save(fill, counts(4, 2, created=2, protected=1))
        self.assertEqual(self.entries(), {A: initial[A], B: initial[B], C: dict(initial[C], note=NOTE),
                                          D: dict(initial[D], note=NOTE)})
        self.save(fill, counts(4, 0, protected=1))
        self.assertEqual(len(self.history()), 1)
        self.legacy(A, 'note', note='PRIVATE-untouched')
        self.undo(edit)
        initial[A]['note'] = 'PRIVATE-untouched'
        self.assertEqual(self.entries(), initial)

        replace = dict(fill, note_mode='replace')
        changed = self.save(replace, counts(4, 3, created=2, overwritten=1))
        cleared = self.save(dict(replace, note=''), counts(4, 4, cleared=4))
        self.assertTrue(all(not entry.get('note') for entry in self.entries().values()))
        self.undo(cleared)
        self.assertEqual([entry['note'] for entry in self.entries().values()], [NOTE] * 4)
        self.undo(changed)
        self.assertEqual(self.entries(), initial)
        self.assertEqual(self.app.annotations.read()['version'], 3)

    def test_page_and_all_matching_count_revisions_before_deduplication(self):
        self.start(115)
        with self.conn:
            for index in (0, 60, 110):
                row = self.rows[index]
                fixture.store_result(self.conn, (ws.profile_id(), row['proxy'], row), access_revision=2)
            db.add_scope_exclusion(self.conn, D)
        query = dict(view='all', sort='speed', offset=50, limit=50, min_success='0', max_latency=0)
        table = self.table(query)
        page = {row['proxy'] for row in table['rows']}
        self.assertEqual((table['total'], len(page)), (117, 49))
        body = self.request('favorite', 'page', query=query)
        self.save(body, counts(50, 49, addresses=49))
        self.assertEqual({key for key, item in self.entries().items() if item['favorite']}, page)
        self.save(dict(body, scope='all_matching'), counts(117, 65, addresses=114))
        self.assertEqual(set(self.entries()), {row['proxy'] for row in self.rows} - {D})
        removed = self.save(dict(body, op='unfavorite'), counts(50, 49, addresses=49))
        self.assertFalse(any(self.entries().get(key, {}).get('favorite') for key in page))
        self.undo(removed)
        self.assertEqual(sum(bool(v.get('favorite')) for v in self.entries().values()), 114)

    def test_selected_addresses_and_unrelated_legacy_edits_survive_apply_and_group_undo(self):
        self.start()
        body = self.request('tag', 'selected', proxies=[B, A, 'ITEM001.invalid:8080'], tag=TAG)
        expected = counts(3, 2, addresses=2)
        confirmed = self.preview(body, expected)
        self.legacy(A, 'note', note='PRIVATE-independent')
        self.legacy(B, 'tag', tag='PRIVATE-other')
        saved = self.apply(confirmed, expected)
        self.assertEqual(self.entries(), {A: dict(note='PRIVATE-independent', tags=[TAG]),
                                          B: dict(tags=['PRIVATE-other', TAG])})
        self.legacy(A, 'favorite')
        conflicting = self.save(dict(body, op='untag', proxies=[B]), counts(1, 1))
        before = self.files()
        self.post('/api/history/undo', dict(id=saved), 400)
        self.assertEqual(self.files(), before)
        self.undo(conflicting)
        self.undo(saved)
        self.assertEqual(self.entries(), {A: dict(note='PRIVATE-independent', favorite=True),
                                          B: dict(tags=['PRIVATE-other'])})

    def test_stale_digest_token_parameters_and_same_field_cannot_replace_unseen_values(self):
        self.start()
        self.legacy(B, 'note', note='PRIVATE-original')
        body = self.request('note', 'selected', proxies=[A, B], note=NOTE, note_mode='replace')
        expected = counts(2, 2, created=1, overwritten=1)
        confirmed = self.preview(body, expected)
        before = self.files()
        self.post(PREVIEW, dict(body, scope_digest='PRIVATE-stale'), 409)
        for override in (dict(note='PRIVATE-other'), dict(note_mode='empty'), dict(proxies=[C, B]),
                         dict(scope_digest='PRIVATE-stale'), dict(preview_token='PRIVATE-forged')):
            self.post(APPLY, dict(confirmed, **override), 409)
        self.assertEqual(self.files(), before)
        self.legacy(B, 'note', note='PRIVATE-later')
        before = self.files()
        self.post(APPLY, confirmed, 409)
        self.assertEqual(self.files(), before)
        self.assertEqual(self.entries(), {B: dict(note='PRIVATE-later')})
        current = self.preview(body, expected)
        self.apply(current, expected)
        before = self.files()
        self.post(APPLY, current, 409)
        self.assertEqual(self.files(), before)

    def test_equal_size_collection_swap_and_publication_change_invalidate_confirmation(self):
        self.start()
        with self.conn:
            group = db.create_collection(self.conn, 'PRIVATE-list')
            for proxy in (A, B):
                db.add_member(self.conn, group, db.endpoint_id(proxy))
        body = self.request('favorite', query=dict(view='all', collection=group))
        confirmed = self.preview(body, counts(2, 2))
        with self.conn:
            db.remove_member(self.conn, group, db.endpoint_id(A))
            db.add_member(self.conn, group, db.endpoint_id(C))
        self.assertEqual(self.table(body['query'])['scope_digest'], body['scope_digest'])
        before = self.files()
        self.post(APPLY, confirmed, 409)
        self.assertEqual(self.files(), before)
        current = self.preview(body, counts(2, 2))
        ws.publish_generation(self.home, self.rows, ws.profile_id(), name='.generation-new', now=NOW)
        self.post(APPLY, current, 409)
        self.post(PREVIEW, body, 409)
        self.assertEqual((self.entries(), self.history()), ({}, []))

    def test_access_and_strict_payload_validation_never_write_or_echo_private_input(self):
        self.start()
        body = self.request('favorite')
        self.save(dict(body, op='unfavorite'), counts(4, 0))
        self.save(self.request('favorite', query=dict(view='all', q='PRIVATE-no-match')), counts(0, 0))
        self.assertFalse(self.app.annotations.path.exists())
        self.assertFalse(self.app.history.path.exists())
        confirmed = self.preview(body, counts(4, 4))
        before = self.files()
        for path, valid in ((PREVIEW, body), (APPLY, confirmed)):
            for headers in ({'X-Workbench-Token': ''}, {'Origin': 'https://other.invalid'}):
                self.post(path, valid, 403, headers=headers)
            for raw in ('{"PRIVATE-key":', '{"scope":"selected",' + json.dumps(valid)[1:]):
                response = self.client.post(path, content=raw)
                self.assertEqual(response.status_code, 400)
                self.assertNotIn('PRIVATE-', response.text)
            for key in valid:
                self.post(path, {k: v for k, v in valid.items() if k != key}, 400)
            for fields in (dict(extra='PRIVATE-extra'), dict(op='exclude'), dict(scope='other'),
                           dict(proxies=[A]), dict(scope='selected'), dict(scope='selected', proxies=[]),
                           dict(scope='selected', proxies=[A, 'http://user:PRIVATE-value@host.invalid:80']),
                           dict(tag=TAG), dict(note=NOTE), dict(note_mode='empty'), dict(op='tag'),
                           dict(op='untag', tag='   '), dict(op='tag', tag='x' * 41), dict(op='tag', tag='a\nb'),
                           dict(op='note', note=NOTE), dict(op='note', note_mode='replace'),
                           dict(op='note', note=NOTE, note_mode='other'), dict(op='note', note='', note_mode='empty'),
                           dict(op='note', note='x' * 2001, note_mode='replace'), dict(scope_digest=True),
                           dict(query=[]), dict(query={'extra': 'PRIVATE-field'}), dict(query=dict(offset=True)),
                           dict(query=dict(limit='1')), dict(query=dict(offset=-1))):
                with self.subTest(path=path, fields=fields):
                    self.post(path, dict(valid, **fields), 400)
        self.post(PREVIEW, confirmed, 400)
        self.post(APPLY, dict(confirmed, preview_token=True), 400)
        self.assertEqual(self.files(), before)

    def test_concurrent_confirmations_cannot_both_replace_the_same_notes(self):
        self.start()
        expected = counts(4, 4, created=4)
        requests = [self.preview(self.request('note', note=text, note_mode='replace'), expected)
                    for text in ('PRIVATE-left', 'PRIVATE-right')]
        ready = threading.Barrier(2, timeout=5)

        def writer(payload):
            ready.wait()
            return self.client.post(APPLY, json=payload)

        with ThreadPoolExecutor(max_workers=2) as workers:
            responses = list(workers.map(writer, requests))
        self.assertEqual(sorted(r.status_code for r in responses), [200, 409])
        for response in responses:
            self.assertNotIn('PRIVATE-', response.text)
        winner = next(i for i, response in enumerate(responses) if response.status_code == 200)
        self.assertEqual(responses[1 - winner].json()['code'], 'marks_changed')
        self.assertEqual(self.entries(), {proxy: dict(note=requests[winner]['note']) for proxy in (A, B, C, D)})
        self.assertEqual(len(self.history()), 1)

    def test_write_failures_and_corrupt_files_preserve_both_documents(self):
        self.start()
        self.legacy(A, 'note', note='PRIVATE-original')
        expected = counts(4, 4, created=3, overwritten=1)
        confirmed = self.preview(self.request('note', note=NOTE, note_mode='replace'), expected)
        paths = (self.app.annotations.path, self.app.history.path)
        original = [path.read_bytes() for path in paths]
        for sidecar in (self.app.annotations, self.app.history):
            with patch.object(sidecar, 'write', side_effect=OSError('PRIVATE-disk-error')):
                self.post(APPLY, confirmed, 500)
            self.assertEqual([path.read_bytes() for path in paths], original)
        for path, raw in zip(paths, original):
            path.write_bytes(b'{PRIVATE-broken')
            before = self.files()
            self.post(APPLY, confirmed, 400)
            self.assertEqual(self.files(), before)
            path.write_bytes(raw)
        self.apply(confirmed, expected)
