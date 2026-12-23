"""Portable annotation documents and field-level import plans, entirely in memory."""

from copy import deepcopy
import json
import unittest

from proxy_workbench.proxies.results.annotation_transfer import export_document, plan_import


A = 'http://192.0.2.1:8080'
B = 'https://node.example.invalid:443'
C = 'socks5h://[2001:db8::1]:1080'
D = 'socks4://198.51.100.2:1080'
FIELDS = ['favorite', 'tags', 'note']


def document(*rows):
    return {'kind': 'proxy-workbench-annotations', 'version': 1, 'entries': list(rows)}


class AnnotationTransferTests(unittest.TestCase):
    def test_only_portable_nonempty_fields_and_explicit_notes(self):
        source = {
            C: dict(note='  CANARY\n  текст  '),
            B: dict(favorite=False, tags=[' a ', '', ' b', 'a', '  ', 'A'], excluded=True),
            D: dict(tags=[], note='', favorite=False, excluded=True),
            A: dict(favorite=True, metadata={'note': 'CANARY'}, excluded=True, token='CANARY'),
        }
        original = deepcopy(source)
        expected = document(dict(proxy=A, favorite=True), dict(proxy=B, tags=['A', 'a', 'b']))
        self.assertEqual(export_document(source), expected)
        for option in (1, 'true', 'false', None, False, [], {}):
            self.assertEqual(export_document(source, include_notes=option), expected)
        expected['entries'].append(dict(proxy=C, note=source[C]['note']))
        self.assertEqual(export_document(source, include_notes=True), expected)
        self.assertEqual(source, original)
        self.assertEqual(export_document({D: source[D]}), document())

    def test_empty_document_and_empty_local_profile(self):
        self.assertEqual(export_document({}), document())
        base = {A: dict(excluded=True)}
        updated, counts, edits = plan_import(base, document(), fields=FIELDS, note_mode='keep')
        self.assertEqual((updated, edits), (base, []))
        self.assertTrue(all(value == 0 for value in counts.values()))
        entries = {C: dict(tags=['Exact', 'exact'], favorite=True, note=' \n '),
                   B: dict(note='я' * 2000, tags=['д' * 40])}
        data = json.loads(json.dumps(export_document(entries, include_notes=True)))
        updated, counts, edits = plan_import({}, data, fields=FIELDS, note_mode='keep')
        self.assertEqual(updated, entries)
        self.assertEqual(counts, dict(total=2, added=2, updated=0, changed=2, unchanged=0,
                                      tags_added=3, favorites_added=1, notes_added=2, notes_kept=0,
                                      notes_replaced=0))
        for edit in edits:
            self.assertEqual(edit['before'], dict.fromkeys(edit['after']))
            self.assertEqual(edit['after'], entries[edit['proxy']])

    def test_merge_preserves_local_metadata_and_undo_only_covers_touched_fields(self):
        local = {
            A: dict(favorite=False, tags=['local', 'same'], note='CANARY local', excluded=True,
                    unknown={'local': True}),
            B: dict(favorite=True, note='same'),
            D: dict(excluded=True)
        }
        data = document(dict(proxy=A, favorite=True, tags=['same', ' new '], note='CANARY incoming'),
                        dict(proxy=B, favorite=True, note='same'),
                        dict(proxy=C, tags=['second', 'first'], note='added'),
                        dict(proxy=D, favorite=True))
        before = deepcopy((local, data))
        updated, counts, edits = plan_import(local, data, fields=FIELDS, note_mode='keep')
        self.assertEqual((local, data), before)
        self.assertEqual(counts, dict(total=4, added=1, updated=2, changed=3, unchanged=1,
                                      favorites_added=2, tags_added=3, notes_added=1, notes_kept=1,
                                      notes_replaced=0))
        self.assertEqual(updated[A], dict(local[A], favorite=True, tags=['local', 'new', 'same']))
        self.assertEqual(updated[B], local[B])
        self.assertEqual(updated[C], dict(tags=['first', 'second'], note='added'))
        self.assertEqual(updated[D], dict(excluded=True, favorite=True))
        self.assertEqual(edits, [
            dict(proxy=A, before=dict(favorite=False, tags=['local', 'same']),
                 after=dict(favorite=True, tags=['local', 'new', 'same'])),
            dict(proxy=C, before=dict(tags=None, note=None), after=dict(tags=['first', 'second'], note='added')),
            dict(proxy=D, before=dict(favorite=None), after=dict(favorite=True))
        ])
        self.assertNotIn('CANARY', json.dumps([counts, edits]))
        repeated, counts, edits = plan_import(updated, data, fields=FIELDS, note_mode='keep')
        self.assertEqual((repeated, edits), (updated, []))
        self.assertEqual((counts['unchanged'], counts['notes_kept']), (4, 1))

    def test_replace_only_selected_fields_and_keep_empty_local_value_for_undo(self):
        local = {A: dict(note='old', tags=['local']), B: dict(note='')}
        data = document(dict(proxy=A, note=' new ', favorite=True, tags=['new']),
                        dict(proxy=B, note='added'), dict(proxy=C, favorite=True))
        updated, counts, edits = plan_import(local, data, fields=['note'], note_mode='replace')
        self.assertEqual(updated, {A: dict(note=' new ', tags=['local']), B: dict(note='added')})
        self.assertEqual(counts, dict(total=3, changed=2, added=0, updated=2, unchanged=1,
                                      favorites_added=0, tags_added=0, notes_added=1, notes_kept=0,
                                      notes_replaced=1))
        self.assertEqual(edits, [dict(proxy=A, before=dict(note='old'), after=dict(note=' new ')),
                                 dict(proxy=B, before=dict(note=''), after=dict(note='added'))])
        self.assertEqual(plan_import(updated, data, fields=['note'], note_mode='replace')[2], [])

    def assert_rejected(self, data, *, fields=FIELDS, mode='keep'):
        source = {C: dict(tags=['CANARY'], note='private local')}
        previous = deepcopy((source, data))
        with self.assertRaises(ValueError) as error:
            plan_import(source, data, fields=fields, note_mode=mode)
        self.assertEqual((source, data), previous)
        for token in ('CANARY', A, B, C, 'private local'):
            self.assertNotIn(token, str(error.exception))

    def test_version_envelope_duplicates_and_import_options(self):
        row = dict(proxy=A, favorite=True)
        base = document(row)
        for data in (None, [], {}, dict(base, kind='CANARY'), dict(base, version=True),
                     dict(base, version=1.0), dict(base, version=2), dict(base, version='1'),
                     dict(base, metadata='CANARY'), dict(base, entries={}), dict(base, entries=None),
                     document(row, dict(proxy=A, note='CANARY')), document(None), document([]),
                     document(dict(proxy=A)), document(dict(tags=['CANARY'])),
                     document(dict(row, excluded=True)), document(dict(row, CANARY='CANARY'))):
            self.assert_rejected(data)
        for fields in ([], 'favorite', ('tags',), ['tags', 'tags'], ['excluded'], [[]], [None], ['CANARY']):
            self.assert_rejected(base, fields=fields)
        for mode in ('CANARY', '', None, [], False):
            self.assert_rejected(base, mode=mode)

    def test_invalid_unselected_fields_reject_entire_document(self):
        first = dict(proxy=A, favorite=True)
        for invalid in (False, 1, 0, 'true', None, 'CANARY'):
            self.assert_rejected(document(first, dict(proxy=B, favorite=invalid)), fields=['tags'])
        for tags in ([], [''], ['  '], ['a', 'a '], ['a', ' a'], ['x' * 41], ['\nCANARY'], ['CANARY\r'],
                     ['line\u2028break'], ['\udfff'], ['tag', None], [False], [1], None, {}, 'CANARY'):
            self.assert_rejected(document(first, dict(proxy=B, tags=tags)), fields=['favorite'])
        for note in ('', None, 'x' * 2001, '\ud800', 0, True, ['CANARY']):
            self.assert_rejected(document(first, dict(proxy=B, note=note)), fields=['favorite'])

    def test_invalid_addresses_are_rejected_on_both_paths_without_echoing_input(self):
        for proxy in ('', None, 1, '192.0.2.1:8080', 'http://CANARY@node.example.invalid:80',
                      'https://name:CANARY@node.example.invalid:443', 'http://[fe80::1%CANARY]:80',
                      A + '/', B + '?CANARY', A + '\n', 'http://NODE.example.invalid:80',
                      'https://node.example.invalid:0443', 'http://[2001:db8::1:80'):
            self.assert_rejected(document(dict(proxy=proxy, note='CANARY')))
            with self.assertRaises(ValueError) as error:
                export_document({proxy: dict(favorite=True)})
            self.assertNotIn('CANARY', str(error.exception))
            self.assertNotIn('example.invalid', str(error.exception))

    def test_export_rejects_bad_portable_data(self):
        for entry in (None, dict(favorite=1), dict(tags=['x' * 41]), dict(tags=['a\nb']),
                      dict(note='x' * 2001), dict(note='CANARY\udfff')):
            with self.assertRaises(ValueError) as error:
                export_document({A: entry}, include_notes=True)
            self.assertNotIn('CANARY', str(error.exception))
        self.assertEqual(export_document({A: dict(note='x' * 2001)}), document())
