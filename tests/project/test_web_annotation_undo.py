"""Undo and concurrent writes to the local GUI's annotation sidecar."""
from concurrent.futures import ThreadPoolExecutor
import json
import shutil
import threading
import unittest
from unittest.mock import patch

from tests.support import web_support as ws


class AnnotationUndoTests(unittest.TestCase):
    def setUp(self):
        self.first = 'http://192.0.2.1:8080'
        self.second = 'http://192.0.2.2:8080'
        home = ws.build_data([ws.measurement(self.first), ws.measurement(self.second)])
        self.addCleanup(shutil.rmtree, home)
        server = ws.ServerFixture(home)
        self.addCleanup(server.close)
        self.client, self.app = server.client, server.app

    def change(self, op, proxy=None, **options):
        body = dict(scope='all_matching', op=op, query=dict(view='all', q=proxy or ''), **options)
        response = self.client.post('/api/results/bulk', json=body)
        self.assertEqual(response.status_code, 200, response.text[:200])
        history = response.json()['history']
        self.assertNotIn('undo', history)
        return history['id']

    def undo(self, identifier, status=200):
        response = self.client.post('/api/history/undo', json={'id': identifier})
        self.assertEqual(response.status_code, status, response.text[:200])
        return response.json()

    def entries(self):
        response = self.client.get('/api/annotations')
        self.assertEqual(response.status_code, 200)
        return response.json()['entries']

    def test_favorite_undo_leaves_new_tags_and_note_and_does_not_expose_history(self):
        favorite = self.change('favorite', self.first)
        self.change('tag', self.first, tag='blue')
        self.change('note', self.first, note='PRIVATE-OLD')
        note = self.change('note', self.first, note='PRIVATE-NEW')
        for history in (self.client.get('/api/history').json()['entries'],
                        self.client.get('/api/state').json()['history']):
            self.assertNotIn('PRIVATE-', json.dumps(history))
        self.undo(favorite)
        self.assertEqual(self.entries()[self.first], dict(tags=['blue'], note='PRIVATE-NEW'))
        self.undo(note)
        self.assertEqual(self.entries()[self.first], dict(tags=['blue'], note='PRIVATE-OLD'))
        self.undo(favorite, status=400)

    def test_tag_and_untag_undo_preserve_other_tags_and_unrelated_fields(self):
        self.app.annotations.write(dict(version=3, entries={self.first: dict(custom='unchanged')}))
        blue = self.change('tag', self.first, tag='blue')
        self.change('tag', self.first, tag='red')
        self.undo(blue)
        self.assertEqual(self.entries()[self.first], dict(custom='unchanged', tags=['red']))
        red = self.change('untag', self.first, tag='red')
        self.change('tag', self.first, tag='green')
        self.undo(red)
        self.assertEqual(self.entries()[self.first], dict(custom='unchanged', tags=['green', 'red']))
        self.assertEqual(self.app.annotations.read()['version'], 3)

    def test_bulk_conflict_is_all_or_nothing_and_can_be_retried(self):
        self.change('note', self.first, note='start')
        both = self.change('note', note='shared')
        newer = self.change('note', self.second, note='PRIVATE-LATER')
        paths = (self.app.annotations.path, self.app.history.path)
        before = [path.read_bytes() for path in paths]
        refusal = self.undo(both, status=400)
        self.assertNotIn('PRIVATE-LATER', refusal['error'])
        self.assertEqual([path.read_bytes() for path in paths], before)
        self.undo(newer)
        self.undo(both)
        self.assertEqual(self.entries(), {self.first: dict(note='start')})

    def test_conflicting_tag_and_flag_edits_are_not_silently_overwritten(self):
        tag = self.change('tag', tag='shared')
        self.change('untag', self.second, tag='shared')
        flag = self.change('favorite')
        self.change('unfavorite', self.second)
        before = self.entries()
        self.undo(tag, status=400)
        self.undo(flag, status=400)
        self.assertEqual(self.entries(), before)

    def test_legacy_flags_are_reversible_but_an_unknown_new_note_is_not(self):
        self.app.annotations.write(dict(entries={self.first: dict(favorite=True, note='later')}))
        old = dict(kind='annotations', before={self.first: {'note': 'original'}})
        self.app.history.write(dict(entries=[
            dict(id='flag', kind='annotations', summary='favorite: 1', undo=old, recoverable=True),
            dict(id='note', kind='annotations', summary='note: 1', undo=old, recoverable=True),
        ]))
        self.undo('flag')
        self.assertEqual(self.entries()[self.first], dict(note='later'))
        self.undo('note', status=400)
        self.assertEqual(self.entries()[self.first], dict(note='later'))

    def test_one_document_read_per_change_and_undo_and_no_write_on_corruption(self):
        with patch.object(self.app, '_annotations_document', wraps=self.app._annotations_document) as read:
            _, descriptor = self.app.set_annotation([self.first, self.second], 'exclude')
            read.assert_called_once()
            read.reset_mock()
            self.assertEqual(self.app.annotation_undo(descriptor), 2)
            read.assert_called_once()
        self.app.annotations.path.write_bytes(b'{broken')
        with self.assertRaises(ValueError):
            self.app.set_annotation([self.first], 'favorite')
        with self.assertRaises(ValueError):
            self.app.annotation_undo(descriptor)
        self.assertEqual(self.app.annotations.path.read_bytes(), b'{broken')

    def test_concurrent_tags_and_undos_preserve_unrelated_changes_and_history(self):
        start = threading.Barrier(4, timeout=5)

        def add(i):
            start.wait()
            return self.change('tag', self.first, tag=f'tag-{i}')

        with ThreadPoolExecutor(max_workers=4) as workers:
            identifiers = list(workers.map(add, range(4)))
            self.assertEqual(self.entries()[self.first]['tags'], [f'tag-{i}' for i in range(4)])
            changes = [workers.submit(self.undo, identifiers[i]) for i in (0, 1)]
            changes.append(workers.submit(self.change, 'favorite', self.first))
            changes.append(workers.submit(self.change, 'note', self.first, note='later'))
            for change in changes:
                change.result(timeout=10)
        self.assertEqual(self.entries()[self.first], dict(tags=['tag-2', 'tag-3'], favorite=True, note='later'))
        history = self.client.get('/api/history').json()['entries']
        self.assertEqual(len(history), 6)
        self.assertEqual({e['id'] for e in history if e.get('undone')}, set(identifiers[:2]))
