"""Corrections refer to rejected preview rows, never raw file offsets."""

import hashlib
import json
import unittest

from proxy_workbench.proxies.sources import importer as imp
from tests.proxies.sources.test_importer_fixtures import Schema, dump, members, source, texts_of


A = 'http://192.0.2.1:8080'
B = 'http://192.0.2.2:8080'
C = 'socks5://[2001:db8::1]:1080'
PRIVATE = imp.EndpointPolicy(public_only=False)


def edit(line, replacement=A):
    return {'line': line, 'replacement': replacement}


class ImportCorrectionTests(unittest.TestCase):
    def setUp(self):
        schema = Schema()
        self.addCleanup(schema.close)
        self.db = schema.conn
        self.first = imp.create_collection(self.db, 'First')
        self.second = imp.create_collection(self.db, 'Second')

    def plan(self, src, **options):
        options.setdefault('collection_id', self.first)
        options.setdefault('policy', PRIVATE)
        options.setdefault('now', 1700000000)
        return imp.preview(self.db, src, **options)

    def rejected(self, src, corrections, **options):
        with self.assertRaises(imp.ImportProblem) as error:
            self.plan(src, corrections=corrections, **options)
        message = str(error.exception) + repr(error.exception.detail)
        for marker in ('CANARY', '192.0.2', 'example.invalid'):
            self.assertNotIn(marker, message)
        return error.exception

    def test_txt_reclassifies_earlier_and_later_occurrences_without_touching_source(self):
        text = f'# comment\nbad\n\n{A}\n{A}\ninvalid\nwrong\n'
        src = source(text, channel='drop')
        before, changes = dump(self.db), self.db.total_changes
        plan = self.plan(src, fmt='txt', corrections=[edit(6), edit(2, '192.0.2.1:8080')])
        self.assertEqual([row.line for row in plan.rows], [2, 4, 5, 6, 7])
        self.assertEqual([row.line for row in plan.valid], [2])
        self.assertEqual([(r.line, r.duplicate_of) for r in plan.duplicates], [(4, 2), (5, 2), (6, 2)])
        self.assertEqual([row.line for row in plan.rejected], [7])
        self.assertEqual(plan.counts, dict(total=5, valid=1, duplicates=3, duplicate_in_source=3,
                                           already_member=0, rejected=1, skipped=2, added=1, unchanged=0, removed=0))
        self.assertEqual(plan.added, (A,))
        self.assertEqual((src.text, plan.source_digest, plan.channel), (text, src.digest, 'drop'))
        self.assertEqual(plan.source_digest, hashlib.sha256(text.encode()).hexdigest())
        self.assertNotIn('corrections', plan.to_dict())
        self.assertEqual((dump(self.db), self.db.total_changes), (before, changes))
        self.assertFalse(self.db.in_transaction)
        with self.assertRaises(imp.ImportPartialBlocked):
            imp.commit(self.db, plan)

    def test_csv_and_json_replace_only_the_record_and_keep_original_mapping(self):
        csv = 'where,number,geo\n"broken\nrecord",,XX\n192.0.2.1,8080,NL\n192.0.2.1,8080,DE\n'
        objects = json.dumps({'items': [{'where': 'bad'}, {'where': '192.0.2.1', 'number': 8080, 'geo': 'NL'},
                                        {'where': '192.0.2.1', 'number': 8080, 'geo': 'DE'}]})
        mapping = imp.ColumnMapping(host='where', port='number', country='geo')
        for src, lines in [(source(csv, name='file.csv'), [2, 4, 5]),
                           (source(objects, name='file.json'), [1, 2, 3])]:
            with self.subTest(name=src.name):
                original = self.plan(src, mapping=mapping)
                plan = self.plan(src, mapping=mapping, corrections=[edit(lines[0], '192.0.2.1:8080')])
                self.assertEqual(plan.mapping, mapping)
                for key in ('header', 'format', 'mapping_suggestion', 'source_digest', 'collection_id', 'mode'):
                    self.assertEqual(getattr(plan, key), getattr(original, key))
                self.assertEqual([row.line for row in plan.rows], lines)
                self.assertEqual(plan.added, (A,))
                self.assertEqual([row.country for row in plan.rows], [None, 'NL', 'DE'])
                self.assertEqual([row.duplicate_of for row in plan.duplicates], [lines[0], lines[0]])
        self.rejected(source(csv, name='file.csv'), [edit(3)], mapping=mapping)

    def test_uri_requires_scheme_and_existing_policy_is_preserved(self):
        src = source('not-a-uri')
        self.rejected(src, [edit(1, '192.0.2.1:8080')], fmt='uri')
        self.rejected(src, [edit(1)], fmt='uri', policy=imp.DEFAULT_POLICY)
        self.rejected(src, [edit(1, 'node.example.invalid:80')], fmt='txt', policy=imp.DEFAULT_POLICY)
        plan = self.plan(src, fmt='uri', corrections=[edit(1, C)])
        self.assertEqual(plan.added, (C,))
        self.assertEqual(plan.valid[0].ip_version, 6)
        self.assertIs(plan.policy, PRIVATE)
        strings = source(json.dumps(['bad', C]), name='list.json')
        self.assertEqual(self.plan(strings, corrections=[edit(1, '192.0.2.1:8080')]).added, (A, C))

    def test_only_exact_edits_of_original_rejections_are_accepted(self):
        src = source(f'bad\n{A}\n{A}\n# skip\n')
        before = dump(self.db)
        for invalid in ({}, (), '', False, [None], [1], [{}], [dict(line=1)], [dict(replacement=A)],
                        [dict(edit(1), CANARY='CANARY')], [edit(1), edit(1, B)], [edit(1), edit(2, B)]):
            self.rejected(src, invalid, fmt='txt')
        for line in (None, True, 1.0, '1', 0, -1, 2, 3, 4, 5, [], {}):
            self.rejected(src, [edit(line)], fmt='txt')
        for bad in (None, False, [], {}, '', ' ', 'CANARY', 'not-an-address', '# comment', '192.0.2.1:0',
                    A + '\n', '\r' + A, A + '\r\n' + B, A + '\u2028', '\0' + A, A + ' ' + B,
                    'http://name:CANARY@node.example.invalid:80', 'name@node.example.invalid:80',
                    'node.example.invalid:80:CANARY', 'http://[fe80::1%CANARY]:80'):
            self.assertEqual(self.rejected(src, [edit(1, bad)], fmt='txt').detail, {'line': 1})
        self.assertEqual(self.rejected(src, [edit(1), edit(1)]).detail, {'line': 1})
        self.assertEqual(self.rejected(src, [edit(2)]).detail, {'line': 2})
        self.rejected(src, [edit(1)], idempotency_key='CANARY')
        self.assertEqual(dump(self.db), before)

    def test_credentials_cannot_be_injected_or_silently_displaced(self):
        src = source('http://name:CANARY@node.example.invalid:80')
        self.assertEqual(self.plan(src).rejected[0].reason, imp.ROW_CREDENTIALS)
        plan = self.plan(src, corrections=[edit(1)])
        self.assertIsNone(plan.valid[0].credentials)
        self.assertNotIn('CANARY', json.dumps(plan.to_dict()))
        report = imp.commit(self.db, plan)
        self.assertNotIn('CANARY', report.to_json())
        self.assertNotIn('CANARY', texts_of(self.db))
        store = imp.EndpointPolicy(public_only=False, credentials=imp.CREDENTIALS_STORE)
        self.rejected(source('bad\nhttp://name:CANARY@192.0.2.1:8080'), [edit(1)], policy=store)

    def test_unresolved_mapping_cannot_be_bypassed(self):
        src = source('host,ip,port,CANARY\nbad,bad,0,x\n', name='file.csv')
        self.assertTrue(self.plan(src).needs_mapping)
        self.rejected(src, [edit(2)])
        self.rejected(src, [edit(2)], mapping=imp.ColumnMapping(host='host'))
        self.rejected(source('[{"host":"CANARY"}]', name='file.json'), [edit(1)])

    def test_batch_identity_is_stable_scoped_and_preserves_legacy_keys(self):
        src = source('bad\nwrong')
        base = self.plan(src, fmt='txt')
        payload = json.dumps([self.first, src.digest, 'txt', 'merge', None])
        self.assertEqual(base.batch_id, hashlib.sha256(payload.encode()).hexdigest()[:16])
        self.assertEqual(base, self.plan(src, fmt='txt', corrections=[]))
        self.assertEqual(base, self.plan(src, fmt='txt', corrections=None))
        manual = self.plan(src, idempotency_key='test', corrections=[])
        self.assertEqual(manual.batch_id, hashlib.sha256(b'test').hexdigest()[:16])
        fixes = [edit(2, B), edit(1)]
        plan = self.plan(src, fmt='txt', corrections=fixes)
        reordered = self.plan(src, fmt='txt', corrections=list(reversed(fixes)))
        self.assertEqual(plan, reordered)
        equivalent = self.plan(src, fmt='txt', corrections=[edit(1, '192.0.2.1:8080'), edit(2, B)])
        self.assertEqual(plan.batch_id, equivalent.batch_id)
        self.assertEqual(fixes, [edit(2, B), edit(1)])
        self.assertEqual(plan.source_digest, base.source_digest)
        for other in (base, self.plan(src, corrections=[edit(1, B), edit(2)]),
                      self.plan(src, corrections=fixes, mode='replace'),
                      self.plan(src, corrections=fixes, collection_id=self.second),
                      self.plan(source('wrong\nbad'), corrections=fixes)):
            self.assertNotEqual(plan.batch_id, other.batch_id)

    def test_replace_commit_replay_keeps_existing_members_and_other_collection(self):
        for collection in (self.first, self.second):
            imp.commit(self.db, self.plan(source(f'{A}\n{C}'), collection_id=collection))
        src = source(f'bad\n{A}\n{A}\nwrong')
        options = dict(mode='replace', corrections=[edit(1), edit(4, B)])
        plan = self.plan(src, **options)
        self.assertEqual((plan.added, plan.unchanged, plan.removed), ((B,), (A,), (C,)))
        self.assertTrue(plan.rows[0].present)
        self.assertEqual(plan.reasons, {imp.ROW_ALREADY_MEMBER: 1, imp.ROW_DUPLICATE_IN_SOURCE: 2})
        self.assertEqual([row.duplicate_of for row in plan.rows[1:3]], [1, 1])
        first = imp.commit(self.db, plan)
        self.assertFalse(first.replayed)
        self.assertEqual(first.source_digest, src.digest)
        self.assertEqual(members(self.db, self.first), [A, B])
        self.assertEqual(members(self.db, self.second), [A, C])
        after = dump(self.db)
        replay = imp.commit(self.db, self.plan(src, **options))
        self.assertTrue(replay.replayed)
        self.assertEqual((replay.batch_id, replay.counts), (first.batch_id, first.counts))
        self.assertEqual(dump(self.db), after)
