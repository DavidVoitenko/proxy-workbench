"""Read-only, privacy-preserving import history on a synthetic loopback server."""
from collections import Counter
from contextlib import closing
import csv
import hashlib
import io
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest

from proxy_workbench.base.storage import db
from proxy_workbench.proxies.sources import importer
from proxy_workbench.proxies.checks import engine as proxytool
from tests.support import web_support as ws


HISTORY = '/api/import/history'
REPORT = HISTORY + '/report'
CSV = HISTORY + '/rejections.csv'
FIRST, SECOND = 'list-main', 'list-other'
NAME = 'Straße Київ'


def plan(conn, group, text, mode='merge'):
    source = importer.ImportSource.from_text(text, name='PRIVATE-source.txt')
    return importer.preview(conn, source, collection_id=group, mode=mode, fmt='txt',
                            policy=importer.EndpointPolicy(public_only=False))


def seed(conn):
    db.create_collection(conn, 'Previous name', collection_id=FIRST)
    db.create_collection(conn, 'Other', collection_id=SECOND)
    # Multiple completions can have the same timestamp.
    stamp = 1_800_000_000
    for i in range(101):
        batch = plan(conn, SECOND if i % 2 else FIRST, f'192.0.2.1:{8000 + i}')
        importer.commit(conn, batch, now=stamp + i // 3)

    records = ['# ignored', '192.0.2.1:8000', '192.0.2.2:9090', '192.0.2.2:9090']
    for i in range(153):
        records.append('PRIVATE-invalid' if i % 4 else 'http://user:PRIVATE-value@host.invalid:8080')
    batch = plan(conn, FIRST, '\n'.join(records), 'replace')
    report = importer.commit(conn, batch, allow_partial=True, now=stamp + 100)

    # Real rolled-back batches retain planned counts but no rejected samples.
    def failure(*args):
        raise RuntimeError('PRIVATE-worker-error')

    for i, error in enumerate((RuntimeError, importer.ImportCancelled)):
        batch = plan(conn, FIRST, f'192.0.2.3:{7000 + i}\nPRIVATE-invalid', 'replace')
        try:
            importer.commit(conn, batch, allow_partial=True, now=stamp + 101, on_progress=failure,
                            should_cancel=lambda: error is importer.ImportCancelled)
        except error:
            pass
        else:
            raise AssertionError('The fixture must exercise the rollback path')
    db.rename_collection(conn, FIRST, NAME)
    return report


def damaged_reports(conn, original):
    # The invalid item is beyond the first page. It must not be hidden by
    # a limit or by selecting only records with another reason.
    invalid = [None, '{PRIVATE-broken', {}, dict(original, mode='PRIVATE-mode')]
    invalid.extend(dict(original, counts=counts) for counts in (
        {'total': 4}, dict(original['counts'], rejected=1), dict(original['counts'], added=True),
        dict(original['counts'], rejected=99999), dict(original['counts'], removed=2**53)))
    for change in (dict(line=2**53), dict(line=0), dict(line=-1), dict(line=True), dict(line='5'), dict(line=1.5),
                   dict(reason='=PRIVATE-formula'), dict(reason=importer.ROW_DUPLICATE_IN_SOURCE),
                   dict(reason=importer.ROW_ALREADY_MEMBER)):
        rejected = list(original['rejected'])
        rejected[-1] = dict(rejected[-1], **change)
        invalid.append(dict(original, rejected=rejected))
    ids = []
    for i, data in enumerate(invalid):
        identifier = hashlib.sha256(f'broken-{i}'.encode()).hexdigest()[:16]
        if isinstance(data, dict):
            data = json.dumps(dict(data, batch_id=identifier))
        conn.execute('INSERT INTO import_batch(id, collection_id, created_at, state, report_json, revision) '
                     'VALUES (?, ?, ?, ?, ?, ?)', (identifier, FIRST, 100 + i, 'committed', data, 1))
        ids.append(identifier)
    return ids


class ImportHistoryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        cls.home = Path(temp.name)
        cls.path = cls.home / 'proxies.sqlite3'
        with closing(proxytool.open_db(cls.path)) as conn:
            cls.report = seed(conn)
            cls.broken = damaged_reports(conn, cls.report.to_dict())
            conn.commit()
            cls.batches = [dict(row) for row in conn.execute(
                'SELECT id, collection_id, state, revision, created_at FROM import_batch')]
        for row in cls.batches:
            row['collection_name'] = NAME if row['collection_id'] == FIRST else 'Other'
        cls.batches.sort(key=lambda row: (row['created_at'], row['id']), reverse=True)
        cls.server = ws.ServerFixture(cls.home)
        cls.addClassCleanup(cls.server.close)
        cls.client = cls.server.client

    def get(self, route, status=200, **params):
        response = self.client.get(route, params=params)
        self.assertEqual(response.status_code, status, response.text[:200])
        for private in ('PRIVATE-', '192.0.2.', 'host.invalid', self.report.source_digest,
                        '"sample"', '"source"', '"digest"', '"note"', 'Traceback', 'malformed JSON', 'sqlite3.'):
            self.assertNotIn(private, response.text)
        if status != 200:
            self.assertNotIn('content-disposition', response.headers)
            self.assertIn('error', response.json())
        return response

    def test_batch_list_is_paginated_deterministic_and_does_not_require_reports(self):
        rows = self.batches
        self.assertGreater(len(rows), 100)
        self.assertEqual(self.get(HISTORY).json(),
                         dict(rows=rows[:25], matched=len(rows), offset=0, limit=25))
        for start in range(0, len(rows), 25):
            page = self.get(HISTORY, offset=start, limit=25, q='', state='all', collection='').json()
            self.assertEqual(page, dict(rows=rows[start:start + 25], matched=len(rows), offset=start, limit=25))
        self.assertEqual(self.get(HISTORY, offset=10**30).json(), page)
        self.assertEqual(self.get(HISTORY, offset=7, limit=100).json()['rows'], rows[7:107])

    def test_literal_search_uses_current_name_collection_and_id_before_paging(self):
        main = [row for row in self.batches if row['collection_id'] == FIRST]
        for needle in ('STRASSE', 'київ', 'LIST-MAIN'):
            self.assertEqual(self.get(HISTORY, q=needle, limit=100).json()['rows'], main)
        for word in ('Previous name', '%', '_', "' OR 1=1 --", 'PRIVATE-source'):
            self.assertEqual(self.get(HISTORY, q=word, offset=90).json(),
                             dict(rows=[], matched=0, offset=0, limit=25))
        fragment = self.report.batch_id[3:12].upper()
        self.assertEqual([r['id'] for r in self.get(HISTORY, q=fragment).json()['rows']], [self.report.batch_id])
        for state in ('committed', 'failed', 'cancelled'):
            expected = [r for r in main if r['state'] == state]
            self.assertTrue(expected)
            page = self.get(HISTORY, q='LIST', state=state, collection=FIRST, limit=100).json()
            self.assertEqual(page, dict(rows=expected, matched=len(expected), offset=0, limit=100))

    def test_detail_and_csv_count_only_recorded_rejections_and_never_serialize_samples(self):
        batch = self.report.batch_id
        summary = next(row for row in self.batches if row['id'] == batch)
        rows = [dict(line=r['line'], reason=r['reason']) for r in self.report.rejected]
        self.assertEqual(len(rows), 153)
        self.assertEqual(self.report.counts['duplicates'], 2)
        reasons = dict(Counter(r['reason'] for r in rows))
        common = dict(batch=summary, mode='replace', format='txt', counts=self.report.counts,
                      reasons=reasons, available=len(rows))
        self.assertEqual(self.get(REPORT, batch=batch).json(),
                         dict(common, matched=len(rows), offset=0, limit=25, rows=rows[:25]))
        for reason in ('', importer.CODE_FORMAT, importer.ROW_CREDENTIALS, importer.ROW_HOSTNAME,
                       importer.ROW_MISSING_FIELD, importer.ROW_PRIVATE):
            with self.subTest(reason=reason):
                selected = [r for r in rows if not reason or r['reason'] == reason]
                for start in (0, 5, 10**30):
                    offset = start if start < len(selected) else max(0, len(selected) - 1) // 17 * 17
                    page = self.get(REPORT, batch=batch, reason=reason, offset=start, limit=17).json()
                    self.assertEqual(page, dict(common, matched=len(selected), offset=offset, limit=17,
                                                rows=selected[offset:offset + 17]))
                file = self.get(CSV, batch=batch, reason=reason)
                self.assertTrue(file.headers['content-disposition'].startswith('attachment'))
                self.assertTrue(file.headers['content-type'].startswith('text/csv'))
                self.assertTrue(file.content.startswith(b'line,reason'))
                actual = list(csv.reader(io.StringIO(file.content.decode('utf-8'))))
                self.assertEqual(actual, [['line', 'reason']] + [[str(r['line']), r['reason']] for r in selected])

    def test_rollback_counts_do_not_claim_changes_or_fabricate_line_numbers(self):
        for state in ('failed', 'cancelled'):
            batch = next(r for r in self.batches if r['state'] == state)
            page = self.get(REPORT, batch=batch['id'], offset=100).json()
            self.assertEqual(page['batch'], batch)
            self.assertEqual(page['counts']['rejected'], 1)
            self.assertEqual((page['counts']['added'], page['counts']['removed']), (0, 0))
            self.assertEqual((page['available'], page['matched'], page['offset']), (0, 0, 0))
            self.assertEqual((page['rows'], page['reasons']), ([], {}))
            self.assertEqual(self.get(CSV, batch=batch['id']).text.splitlines(), ['line,reason'])

    def test_invalid_queries_and_corrupt_rows_are_safely_refused(self):
        for route, query in ((HISTORY, {}), (REPORT, dict(batch=self.report.batch_id))):
            for invalid in (dict(offset=-1), dict(offset='1.5'), dict(limit=0), dict(limit=101),
                            dict(limit='x'), dict(limit=[1, 2])):
                with self.subTest(route=route, invalid=invalid):
                    self.get(route, 400, **query, **invalid)
        self.get(HISTORY, 400, state='PRIVATE-invalid')
        for route in (REPORT, CSV):
            self.get(route, 400)
            self.get(route, 400, batch=[self.report.batch_id, self.report.batch_id])
            for batch in ('', 'PRIVATE-missing', *self.broken):
                with self.subTest(route=route, batch=batch):
                    self.get(route, 400, batch=batch, reason=importer.ROW_CREDENTIALS)
            for invalid in ('PRIVATE-unknown', importer.ROW_ALREADY_MEMBER, importer.ROW_DUPLICATE_IN_SOURCE):
                self.get(route, 400, batch=self.report.batch_id, reason=invalid)
        self.get(CSV, 400, batch=self.report.batch_id, offset=1)

    def test_authentication_read_only_storage_and_legacy_compatibility(self):
        def files():
            return {p.relative_to(self.home): ws.file_snapshot(p)
                    for p in self.home.rglob('*') if p.is_file() and not p.name.endswith('-shm')}

        batch = self.report.batch_id
        with closing(sqlite3.connect(self.path.as_uri() + '?mode=ro', uri=True)) as observer:
            version = observer.execute('PRAGMA data_version').fetchone()[0]
            before = files()
            for route in (HISTORY, REPORT, CSV):
                params = {} if route == HISTORY else dict(batch=batch)
                for headers in ({'X-Workbench-Token': ''}, {'Origin': 'https://other.invalid'}):
                    self.assertEqual(self.client.get(route, params=params, headers=headers).status_code, 403)
                self.get(route, **params)
            self.assertEqual(observer.execute('PRAGMA data_version').fetchone()[0], version)
            self.assertEqual(files(), before)
        legacy = self.client.get('/api/import/batches').json()
        self.assertEqual(len(legacy['batches']), 20)
        self.assertIsNone(legacy['report'])
        detail = self.client.get('/api/import/batches', params=dict(batch=batch)).json()['report']
        self.assertEqual(detail['batch_id'], batch)
        self.assertEqual(detail['counts'], self.report.counts)
        self.assertEqual(len(detail['rejected']), len(self.report.rejected))
