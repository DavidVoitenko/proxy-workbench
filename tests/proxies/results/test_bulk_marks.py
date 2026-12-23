"""Bulk annotation previews and undo plans using in-memory documents."""
from copy import deepcopy
import json
import unittest

from proxy_workbench.proxies.results import bulk_marks
from proxy_workbench.web import app as gui


A = 'http://192.0.2.1:8080'
B = 'https://proxy.example.invalid:443'
C = 'socks5://[2001:db8::1]:1080'
D = 'socks4://192.0.2.2:1080'


def request(op, **fields):
    return dict(op=op, scope='page', scope_digest='generation',
                query=dict(offset=20, limit=20), **fields)


class BulkMarksTests(unittest.TestCase):
    def setUp(self):
        # Use the GUI's field and undo methods without opening its stores.
        self.app = gui.App.__new__(gui.App)
        self.app._annotation_key = b'synthetic session'

    def edit(self, payload, proxies, entries):
        original = deepcopy((payload, proxies, entries))
        preview = bulk_marks.plan(self.app, payload, proxies, entries)
        self.assertEqual(preview[2:], (None, None))
        self.assertRegex(preview[1], r'^[0-9a-f]{64}$')
        result = bulk_marks.plan(self.app, dict(payload, preview_token=preview[1]),
                                 proxies, entries, apply=True)
        self.assertEqual(result[:2], preview[:2])
        self.assertEqual((payload, proxies, entries), original)
        self.assertIsNot(result[2], entries)
        if result[3]:
            restored, affected = self.app._restored_annotations(dict(entries=result[2]), result[3], '')
            self.assertEqual(restored, entries)
            self.assertEqual(len(affected), result[0]['changed'])
        return result

    def test_fill_only_empty_notes_counts_unique_addresses_and_keeps_private_data_out(self):
        entries = {A: dict(note='private old'), B: dict(note='private new'),
                   C: dict(note='', favorite=True)}
        payload = request('note', note='  private new\n', note_mode='empty')
        counts, token, updated, undo = self.edit(payload, [A, A, B, C, C, D], entries)
        self.assertEqual(counts, dict(rows=6, addresses=4, changed=2, unchanged=2, created_notes=2,
                                      overwritten_notes=0, cleared_notes=0, protected_notes=1))
        self.assertEqual(updated, {**entries, C: dict(note='private new', favorite=True),
                                   D: dict(note='private new')})
        self.assertEqual(undo, dict(kind='annotations', op='note', value='private new', before={C: '', D: None}))
        for marker in ('private', 'generation', A, B, C, D):
            self.assertNotIn(marker, json.dumps([counts, token]))

    def test_replacement_and_clear_preserve_exact_previous_values(self):
        entries = {A: dict(note=' old\n', tags=['local']), B: dict(note='new'), C: dict(note='')}
        for text, expected, before, totals in (
                (' new ', 'new', {A: ' old\n', C: '', D: None}, (2, 1, 0)),
                (' \n', '', {A: ' old\n', B: 'new'}, (0, 0, 2))):
            with self.subTest(text=text):
                counts, _, updated, undo = self.edit(request('note', note=text, note_mode='replace'),
                                                     [A, B, C, D], entries)
                self.assertEqual((counts['created_notes'], counts['overwritten_notes'], counts['cleared_notes']),
                                 totals)
                self.assertEqual(counts['protected_notes'], 0)
                self.assertEqual(undo['before'], before)
                self.assertEqual(updated[A], dict(note=expected, tags=['local']))

    def test_flags_and_individual_tag_membership_use_gui_undo_format(self):
        entries = {A: dict(favorite=True, tags=['old', 'tag']), B: dict(favorite=False, tags=['other'])}
        for op, value, before in (('favorite', True, {B: False, C: None}), ('unfavorite', False, {A: True}),
                                  ('tag', 'tag', {B: False, C: False}), ('untag', 'tag', {A: True})):
            with self.subTest(op=op):
                payload = request(op, tag=' tag ') if op in ('tag', 'untag') else request(op)
                counts, _, updated, undo = self.edit(payload, [A, B, B, C], entries)
                self.assertEqual(undo, dict(kind='annotations', op=op, value=value, before=before))
                self.assertEqual(counts, dict(rows=4, addresses=3, changed=len(before), unchanged=3 - len(before),
                                              created_notes=0, overwritten_notes=0,
                                              cleared_notes=0, protected_notes=0))
                self.assertIn('other', updated[B]['tags'])

    def test_no_changes_or_no_matches_produce_no_undo(self):
        entries = {A: dict(note='protected')}
        for proxies in ([], [A, A]):
            counts, _, updated, undo = self.edit(request('note', note='new', note_mode='empty'), proxies, entries)
            self.assertEqual(updated, entries)
            self.assertEqual(counts['changed'], 0)
            self.assertIsNone(undo)

    def test_preview_reads_only_selected_addresses_without_copying_document(self):
        class Entries:
            def get(self, proxy, default):
                if proxy != A:
                    raise AssertionError('unexpected address')
                return dict(note='private')

        payload = request('favorite')
        counts, _, updated, undo = bulk_marks.plan(self.app, payload, [A, A], Entries())
        self.assertEqual(counts['changed'], 1)
        self.assertIsNone(updated)
        self.assertIsNone(undo)

    def test_token_binds_session_scope_query_operation_and_address_multiplicities(self):
        payload = request('tag', tag='mark')

        def token(proxies, **edits):
            return bulk_marks.plan(self.app, dict(payload, **edits), proxies, {})[1]

        rows = [A, B, A]
        original = token(rows)
        self.assertEqual(token([B, A, A], query=dict(limit=20, offset=20), preview_token='ignored'), original)
        for fields in (dict(scope='all_matching'), dict(scope_digest='other'), dict(op='untag'),
                       dict(tag='different'), dict(query=dict(offset=0, limit=20))):
            self.assertNotEqual(token(rows, **fields), original)
        for changed in ([A, B, B], [A, A, C], [A, B]):
            self.assertNotEqual(token(changed), original)
        self.app._annotation_key = b'another session'
        self.assertNotEqual(token(rows), original)

    def test_token_covers_protected_and_unchanged_fields_but_allows_independent_edits(self):
        payload = request('note', note='new', note_mode='empty')
        entries = {A: dict(note='different'), B: dict(note='new')}

        def token(data, **options):
            return bulk_marks.plan(self.app, dict(payload, **options), [A, B], data)[1]

        original = token(entries)
        self.assertNotEqual(token(entries, note_mode='replace'), original)
        self.assertNotEqual(token(entries, note='different'), original)
        for proxy in (A, B):
            self.assertNotEqual(token({**entries, proxy: dict(note='another')}), original)
        self.assertEqual(token({**entries, A: dict(entries[A], favorite=True), C: dict(note='outside')}), original)
        payload = request('tag', tag='new')
        original = token(entries)
        changed = {**entries, B: dict(tags=['other'], note='edited')}
        _, actual, updated, _ = self.edit(payload, [A, B], changed)
        self.assertEqual(original, actual)
        self.assertEqual(updated[B], dict(tags=['new', 'other'], note='edited'))
        self.assertNotEqual(token(updated), original)

    def test_rejects_bad_values_without_echoing_input_or_truncating(self):
        for bad in (None, False, [], '', '  ', 'a\nb', 'private\r', 'a\u2028b', '\ud800', 'я' * 41):
            with self.subTest(tag=bad), self.assertRaises(ValueError) as error:
                bulk_marks.plan(self.app, request('tag', tag=bad), [A], {})
            self.assertNotIn('private', str(error.exception))
        for bad, mode in ((None, 'replace'), (False, 'empty'), ('\udfff', 'replace'), ('я' * 2001, 'replace'),
                          ('  ', 'empty'), ('private', 'other'), ('private', None)):
            with self.subTest(mode=mode), self.assertRaises(ValueError) as error:
                bulk_marks.plan(self.app, request('note', note=bad, note_mode=mode), [A], {})
            self.assertNotIn('private', str(error.exception))
        self.edit(request('tag', tag='я' * 40), [A], {})
        self.edit(request('note', note='я' * 2000, note_mode='empty'), [A], {})
