"""Portable annotations, preview binding and grouped undo over loopback HTTP."""
import hashlib
import json
import shutil
import unittest
from unittest.mock import patch

from tests import web_support as ws


EXPORT = '/api/annotations/export'
PREVIEW = '/api/annotations/import-preview'
APPLY = '/api/annotations/import'
KIND = 'proxy-workbench-annotations'
A = 'http://192.0.2.1:8080'
B = 'socks5://[2001:db8::2]:1080'
C = 'http://office.example.invalid:8080'
D = 'https://192.0.2.4:443'


def request_for(*entries, fields=('favorite', 'tags', 'note'), mode='keep'):
    return dict(document=dict(kind=KIND, version=1, entries=list(entries)),
                fields=list(fields), note_mode=mode)


class AnnotationTransferTests(unittest.TestCase):
    def setUp(self):
        self.home = ws.build_data([ws.measurement(proxy) for proxy in (A, B, C)])
        self.addCleanup(shutil.rmtree, self.home)
        server = ws.ServerFixture(self.home)
        self.addCleanup(server.close)
        self.client, self.app = server.client, server.app

    def files(self, *, skip=()):
        excluded = {p.resolve() for p in skip}
        return {p.relative_to(self.home): (p.stat().st_mtime_ns, hashlib.sha256(p.read_bytes()).digest())
                for p in self.home.rglob('*') if p.is_file() and p.resolve() not in excluded
                and not p.name.endswith(('-wal', '-shm'))}

    def public(self, value):
        text = json.dumps(value, ensure_ascii=False)
        for private in (A, B, C, D, 'PRIVATE-'):
            self.assertNotIn(private, text)

    def post(self, path, body, status=200):
        response = self.client.post(path, json=body)
        self.assertEqual(response.status_code, status, response.text[:200])
        data = response.json()
        if path != EXPORT or status != 200:
            self.public(data)
        return data

    def entries(self):
        return self.client.get('/api/annotations').json()['entries']

    def history(self):
        entries = self.client.get('/api/history').json()['entries']
        self.public(entries)
        return entries

    def preview(self, body):
        before = self.files()
        result = self.post(PREVIEW, body)
        self.assertEqual(self.files(), before)
        self.assertTrue(result['preview_token'])
        return result

    def apply(self, body):
        preview = self.preview(body)
        result = self.post(APPLY, dict(body, preview_token=preview['preview_token']))
        self.assertEqual(result['counts'], preview['counts'])
        return result

    def undo(self, history, status=200):
        return self.post('/api/history/undo', dict(id=history['id']), status)

    def bulk(self, proxy, op, **extra):
        return self.post('/api/results/bulk', dict(scope='all_matching', op=op, query=dict(view='all', q=proxy),
                                                    **extra))['history']

    def test_export_is_opt_in_for_notes_and_round_trips_without_local_properties(self):
        note = '  PRIVATE-Личная заметка\nВторая строка  '
        self.app.annotations.write(dict(version=3, entries={
            A: dict(favorite=True, tags=['PRIVATE-blue'], note=note, excluded=True, custom='local'),
            B: dict(favorite=False, tags=[], note='PRIVATE-note-only'),
            C: dict(favorite=False, tags=[], note='', excluded=True),
            D: dict(tags=['Київ'], favorite=False),
        }))
        before = self.files()
        public = self.post(EXPORT, {})
        self.assertEqual(public, self.post(EXPORT, dict(include_notes=False)))
        self.post(EXPORT, dict(include_notes='false'), 400)
        self.assertEqual(set(public), {'kind', 'version', 'entries'})
        self.assertEqual((public['kind'], public['version']), (KIND, 1))
        self.assertCountEqual(public['entries'], [dict(proxy=A, favorite=True, tags=['PRIVATE-blue']),
                                                 dict(proxy=D, tags=['Київ'])])
        document = self.post(EXPORT, dict(include_notes=True))
        self.assertCountEqual(document['entries'], [dict(proxy=A, favorite=True, tags=['PRIVATE-blue'], note=note),
                                                   dict(proxy=B, note='PRIVATE-note-only'), dict(proxy=D, tags=['Київ'])])
        self.assertEqual(self.files(), before)
        # Import into an empty annotation store. D has no local measurement.
        self.app.annotations.write(dict(entries={}))
        skip = (self.app.annotations.path, self.app.history.path)
        before = self.files(skip=skip)
        imported = self.apply(dict(request_for(), document=document))
        self.assertEqual(imported['counts']['added'], 3)
        self.assertEqual(self.post(EXPORT, dict(include_notes=True)), document)
        self.assertEqual(self.files(skip=skip), before)

    def test_merge_counts_keep_replace_and_noop(self):
        original = dict(favorite=False, tags=['PRIVATE-common', 'PRIVATE-local'], note='PRIVATE-before',
                        excluded=True, other={'local': True})
        self.app.annotations.write(dict(version=7, entries={A: original, C: dict(favorite=True)}))
        body = request_for(dict(proxy=A, favorite=True, tags=['PRIVATE-common', 'PRIVATE-new'], note='PRIVATE-after'),
                           dict(proxy=B, tags=['PRIVATE-a', 'PRIVATE-b'], note='PRIVATE-added'),
                           dict(proxy=C, favorite=True))
        result = self.apply(body)
        self.assertEqual(result['counts'], dict(total=3, changed=2, added=1, updated=1, unchanged=1,
                                                favorites_added=1, tags_added=3, notes_added=1, notes_kept=1,
                                                notes_replaced=0))
        history = result['history']
        self.assertEqual((history['kind'], history['summary']), ('annotations', 'import: 2'))
        self.assertTrue(history['recoverable'])
        self.assertNotIn('undo', history)
        self.assertEqual(self.history(), [history])
        self.public(self.client.get('/api/state').json()['history'])
        merged = dict(original, favorite=True, tags=['PRIVATE-common', 'PRIVATE-local', 'PRIVATE-new'])
        self.assertEqual(self.entries(), {A: merged, B: dict(tags=['PRIVATE-a', 'PRIVATE-b'], note='PRIVATE-added'),
                                          C: dict(favorite=True)})
        self.assertEqual(self.app.annotations.read()['version'], 7)
        replace = dict(body, note_mode='replace')
        replaced = self.apply(replace)
        self.assertEqual(replaced['counts']['notes_replaced'], 1)
        self.assertEqual(replaced['counts']['changed'], 1)
        self.assertEqual(self.entries()[A], dict(merged, note='PRIVATE-after'))
        before = self.files()
        same = self.apply(replace)
        self.assertEqual((same['counts']['changed'], same['counts']['unchanged']), (0, 3))
        self.assertIsNone(same['history'])
        self.assertEqual(self.files(), before)
        self.undo(replaced['history'])
        self.assertEqual(self.entries()[A], merged)

    def test_selected_fields_never_clear_unselected_values(self):
        self.app.annotations.write(dict(entries={A: dict(favorite=True, tags=['PRIVATE-old'], note='PRIVATE-local')}))
        first = dict(proxy=A, favorite=True, tags=['PRIVATE-new'], note='PRIVATE-incoming')
        second = dict(proxy=B, favorite=True, tags=['PRIVATE-extra'], note='PRIVATE-added')
        for field in ('tags', 'favorite', 'note'):
            with self.subTest(field=field):
                change = self.apply(request_for(first, second, fields=[field], mode='replace'))
                self.assertEqual(self.entries()[B], {field: second[field]})
                current = self.entries()[A]
                self.assertTrue(current['favorite'])
                self.assertCountEqual(current['tags'], ['PRIVATE-old', 'PRIVATE-new'] if field == 'tags'
                                      else ['PRIVATE-old'])
                self.assertEqual(current['note'], first['note'] if field == 'note' else 'PRIVATE-local')
                self.undo(change['history'])

    def test_confirmation_is_bound_to_all_input_and_local_annotations(self):
        incoming = dict(proxy=A, favorite=True, note='PRIVATE-unselected')
        body = request_for(incoming, fields=['favorite'])
        self.post(APPLY, body, 409)
        token = self.preview(body)['preview_token']
        confirmed = dict(body, preview_token=token)
        before = self.files()
        changed = dict(body['document'], entries=[dict(incoming, note='PRIVATE-different')])
        for overrides in (dict(document=changed), dict(fields=['favorite', 'tags']),
                          dict(note_mode='replace'), dict(preview_token='wrong')):
            with self.subTest(key=next(iter(overrides))):
                self.post(APPLY, dict(confirmed, **overrides), 409)
        self.assertEqual(self.files(), before)
        self.bulk(B, 'note', note='PRIVATE-unrelated')
        before = self.files()
        self.post(APPLY, confirmed, 409)
        self.assertEqual(self.files(), before)
        self.apply(body)
        self.assertEqual(self.entries(), {A: dict(favorite=True), B: dict(note='PRIVATE-unrelated')})

    def test_group_undo_is_atomic_on_conflict_and_keeps_other_tags_and_fields(self):
        self.app.annotations.write(dict(entries={A: dict(tags=['PRIVATE-old'], excluded=True),
                                                 B: dict(note='PRIVATE-original')}))
        saved = self.apply(request_for(dict(proxy=A, favorite=True, tags=['PRIVATE-old', 'PRIVATE-added']),
                                       dict(proxy=B, note='PRIVATE-replaced'), mode='replace'))
        history = saved['history']
        self.bulk(A, 'tag', tag='PRIVATE-later')
        self.bulk(A, 'note', note='PRIVATE-independent')
        self.bulk(B, 'favorite')
        for proxy, op, options in ((B, 'note', dict(note='PRIVATE-conflict')),
                                   (A, 'untag', dict(tag='PRIVATE-added')), (A, 'unfavorite', {})):
            with self.subTest(op=op):
                conflicting = self.bulk(proxy, op, **options)
                before = self.files()
                self.undo(history, 400)
                self.assertEqual(self.files(), before)
                self.undo(conflicting)
        self.undo(history)
        self.assertEqual(self.entries(), {
            A: dict(tags=['PRIVATE-later', 'PRIVATE-old'], excluded=True, note='PRIVATE-independent'),
            B: dict(note='PRIVATE-original', favorite=True),
        })
        self.undo(history, 400)

    def test_invalid_second_row_and_invalid_options_never_write_or_echo_values(self):
        first = dict(proxy=A, note='PRIVATE-valid')
        body = request_for(first)
        invalid = [dict(body, document=doc) for doc in (None, {}, dict(body['document'], version=True),
                                                       dict(body['document'], version=2),
                                                       dict(body['document'], kind='PRIVATE-other'))]
        for entry in (first, dict(proxy=B, excluded=True), dict(proxy=B, favorite=1),
                      dict(proxy=B, tags=['bad\nline']), dict(proxy=B, tags=['x' * 41]),
                      dict(proxy=B, note='N' * 2001), dict(proxy=B, note=False),
                      dict(proxy='http://user:PRIVATE-value@example.invalid:8080', favorite=True)):
            invalid.append(request_for(first, entry))
        invalid.extend((dict(body, fields=[]), dict(body, fields=['excluded']), dict(body, note_mode='other')))
        before = self.files()
        for index, payload in enumerate(invalid):
            for path in (PREVIEW, APPLY):
                with self.subTest(index=index, path=path):
                    self.post(path, payload, 400)
        self.assertEqual(self.files(), before)

    def test_history_write_failure_restores_every_original_entry(self):
        self.app.annotations.write(dict(entries={A: dict(note='PRIVATE-before')}))
        body = request_for(dict(proxy=A, favorite=True), dict(proxy=B, tags=['PRIVATE-new']))
        confirmed = dict(body, preview_token=self.preview(body)['preview_token'])
        before = self.entries(), self.history()
        with patch.object(self.app.history, 'write', side_effect=OSError('PRIVATE-error')):
            self.post(APPLY, confirmed, 500)
        self.assertEqual((self.entries(), self.history()), before)

    def test_history_is_cached_without_private_payloads_and_invalidates_after_undo(self):
        result = self.apply(request_for(dict(proxy=A, tags=['PRIVATE-A']), dict(proxy=B, favorite=True)))
        with patch.object(self.app, '_history_document', wraps=self.app._history_document) as read:
            self.history()
            self.client.get('/api/state').raise_for_status()
            self.history()
            self.assertEqual(read.call_count, 1)
            self.public(self.app._history_cache)
        self.undo(result['history'])
        self.assertTrue(self.history()[0]['undone'])
        self.assertEqual(self.entries(), {})

    def test_undo_history_failure_restores_import_and_can_be_retried(self):
        result = self.apply(request_for(dict(proxy=A, tags=['PRIVATE-B']), dict(proxy=C, note='PRIVATE-note')))
        before = self.entries(), self.history()
        with patch.object(self.app.history, 'write', side_effect=OSError('PRIVATE-error')):
            self.undo(result['history'], status=500)
        self.assertEqual((self.entries(), self.history()), before)
        self.undo(result['history'])
        self.assertEqual(self.entries(), {})
