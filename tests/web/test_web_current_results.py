"""Download fresh table results through the authenticated local GUI only."""
from contextlib import closing
import csv
import io
import shutil
import unittest
from unittest.mock import patch

from proxy_workbench.base.storage import db
from proxy_workbench.web import app as gui
from proxy_workbench.proxies.checks import engine as proxytool
from tests.support import web_support as ws


ROUTE = '/api/results/fresh-download'
FIELDS = ('proxy', 'country', 'checked_at', 'valid_until', 'latency_ms', 'min_target_reliability')


class CurrentResultsDownloadTests(unittest.TestCase):
    now = 1_800_000_000

    def row(self, i, **changes):
        row = ws.measurement(f'http://192.0.2.{i}:8080', now=self.now, age=20,
                             country='DE', reliability=0.9, latency=7 + (17 * i) % 90)
        row.update(score=(37 * i) % 97, speed={'mbps': 1}, note='LOCAL-ONLY',
                   history={'checks': 10, 'passes': i % 10},
                   samples=[{'ok': True, 'target': 0, 'attempt': 1, 'detail': 'LOCAL-ONLY'}])
        row.update(changes)
        return row

    def start(self, rows, *, published=None, group=None, exclude=None):
        self.home = ws.build_data(rows, now=self.now, publish=False)
        self.addCleanup(shutil.rmtree, self.home)
        if published is None:
            published = rows
        ws.publish_generation(self.home, published, ws.profile_id(), now=self.now)
        if group is not None:
            with closing(proxytool.open_db(self.home / 'proxies.sqlite3')) as conn, conn:
                self.collection = db.create_collection(conn, 'Group')
                for row in group:
                    db.add_member(conn, self.collection, db.endpoint_id(row['proxy']))
                if exclude:
                    db.add_scope_exclusion(conn, exclude['proxy'])
        server = ws.ServerFixture(self.home)
        self.addCleanup(server.close)
        self.client = server.client
        clock = patch.object(gui.time, 'time', return_value=self.now)
        self.clock = clock.start()
        self.addCleanup(clock.stop)

    def table(self, query):
        response = self.client.get('/api/results', params=query)
        self.assertEqual(response.status_code, 200, response.text[:200])
        return response.json()

    def download(self, query, digest, fmt='txt', *, status=200):
        body = dict(format=fmt, query=query)
        if digest is not None:
            body['scope_digest'] = digest
        response = self.client.post(ROUTE, json=body)
        self.assertEqual(response.status_code, status, response.text[:200])
        if status != 200:
            self.assertNotIn('content-disposition', response.headers)
            return response
        self.assertTrue(response.headers['content-disposition'].lower().startswith('attachment'))
        self.assertIn('no-store', response.headers['cache-control'].lower())
        self.assertNotIn(b'LOCAL-ONLY', response.content)
        return response

    def files(self):
        # The request must not publish a new export, rewrite the database or
        # leave a job, report or standalone output behind in the data folder.
        return {p.relative_to(self.home): ws.file_snapshot(p, digest=False)
                for p in self.home.rglob('*') if p.is_file() and not p.name.endswith(('-wal', '-shm'))}

    def test_all_formats_include_every_matching_page_in_table_order_without_writes(self):
        expected = [self.row(i) for i in range(1, 68)]
        excluded = self.row(68)
        outside = self.row(69)
        hidden = self.row(70)
        rows = expected + [
            excluded, outside, hidden,
            self.row(71, country='FR'),
            self.row(72, proxy='http://192.0.2.72:8100'),
            self.row(73, proxy='socks5://192.0.2.73:8080'),
            self.row(74, min_target_reliability=0.75),
            self.row(75, latency_ms=300),
            self.row(76, speed={'mbps': 0}),
            self.row(77, hosting=True),
            self.row(78, valid_until=self.now - 1),
            self.row(79, error='UNREACHABLE'),
        ]
        self.start(rows, published=[r for r in rows if r is not hidden],
                   group=[r for r in rows if r is not outside], exclude=excluded)
        query = dict(view='fresh', sort='quality', offset=50, limit=7, min_success='0.85',
                     min_anonymity='any', protocol='http', quick='speed', max_latency=100,
                     country='DE', hosting='hide', q=':8080', collection=self.collection)
        table = self.table(query)
        expected.sort(key=lambda r: (-r['score'], r['latency_ms'], r['proxy']))
        addresses = [r['proxy'] for r in expected]
        self.assertEqual(table['total'], 67)
        self.assertEqual([r['proxy'] for r in table['rows']], addresses[50:57])
        before = self.files()
        for fmt in ('txt', 'json', 'csv'):
            with self.subTest(fmt=fmt):
                response = self.download(query, table['scope_digest'], fmt)
                self.assertEqual(response.headers['x-result-count'], '67')
                if fmt == 'txt':
                    self.assertEqual(response.text.splitlines(), addresses)
                elif fmt == 'json':
                    self.assertEqual(response.json(), [{k: row[k] for k in FIELDS} for row in expected])
                else:
                    reader = csv.DictReader(io.StringIO(response.content.decode('utf-8-sig')))
                    self.assertEqual(reader.fieldnames, list(FIELDS))
                    records = list(reader)
                    self.assertEqual([r['proxy'] for r in records], addresses)
                    for record, row in zip(records, expected):
                        self.assertEqual(set(record), set(FIELDS))
                        self.assertEqual(record['country'], row['country'])
                        for field in FIELDS[2:]:
                            self.assertEqual(float(record[field]), row[field])
        self.assertEqual(self.files(), before)

    def test_recommendations_and_speed_order_ignore_offset_even_beyond_last_page(self):
        self.start([self.row(i) for i in range(1, 63)])
        for sort in ('recommended', 'speed'):
            with self.subTest(sort=sort):
                query = dict(view='fresh', sort=sort, limit=3, offset=500)
                page = self.table(query)
                self.assertEqual(page['rows'], [])
                full = self.table(dict(query, limit=200, offset=0))
                response = self.download(query, page['scope_digest'])
                self.assertEqual(response.text.splitlines(), [row['proxy'] for row in full['rows']])
                self.assertEqual(response.headers['x-result-count'], '62')

    def test_publication_and_database_must_both_still_admit_the_address(self):
        keep = self.row(1, valid_until=self.now + 8)
        newer_in_db = self.row(2)
        stale_in_db = self.row(3, valid_until=self.now - 1)
        failed_in_export = self.row(4)
        weak_in_export = self.row(5)
        published = [keep,
                     dict(newer_in_db, valid_until=self.now + 1),
                     dict(stale_in_db, valid_until=self.now + 6),
                     dict(failed_in_export, error='UNREACHABLE', valid_until=self.now + 7),
                     dict(weak_in_export, min_target_reliability=0.1, valid_until=self.now + 7)]
        self.start([keep, newer_in_db, stale_in_db, failed_in_export, weak_in_export], published=published)
        query = dict(view='fresh', sort='quality')
        digest = self.table(query)['scope_digest']
        self.clock.return_value = self.now + 1
        response = self.download(query, digest)
        self.assertEqual(response.headers['x-result-count'], '1')
        self.assertEqual(response.text.splitlines(), [keep['proxy']])
        self.clock.return_value = self.now + 8
        self.download(query, digest, status=409)

    def test_generation_and_filter_changes_require_the_new_digest(self):
        a, b = self.row(1), self.row(2)
        self.start([a, b], published=[a])
        query = dict(view='fresh', sort='quality')
        old = self.table(query)['scope_digest']
        self.assertEqual(self.download(query, old).text.splitlines(), [a['proxy']])
        self.download(dict(query, sort='speed'), old, status=409)
        ws.publish_generation(self.home, [b], ws.profile_id(), now=self.now, name='.generation-new')
        self.download(query, old, status=409)
        new = self.table(query)['scope_digest']
        self.assertNotEqual(old, new)
        self.assertEqual(self.download(query, new).text.splitlines(), [b['proxy']])

    def test_invalid_requests_and_empty_slice_do_not_offer_an_attachment(self):
        self.start([self.row(1)])
        query = dict(view='fresh', sort='quality')
        digest = self.table(query)['scope_digest']
        for missing in (None, '', '  '):
            with self.subTest(digest=missing):
                self.download(query, missing, status=400)
        for view in ('all', 'stale', 'failed', 'unknown'):
            with self.subTest(view=view):
                other = dict(query, view=view)
                self.download(other, self.table(other)['scope_digest'], status=400)
        self.download(query, digest, 'html', status=400)
        empty = dict(query, q='does-not-match')
        self.download(empty, self.table(empty)['scope_digest'], status=409)

    def test_file_count_uses_both_sets_and_the_limit_never_truncates(self):
        rows = [self.row(i) for i in range(1, 5)]
        published = [dict(rows[0], valid_until=self.now - 1), *rows[1:]]
        self.start(rows, published=published)
        query = dict(view='fresh', sort='quality', limit=1, offset=3)
        table = self.table(query)
        self.assertNotIn('fresh_file', table)
        with patch.object(gui, 'MAX_BULK_COPY', 2):
            counted = self.table(dict(query, fresh_file=1))
            self.assertEqual(counted['fresh_file'], dict(rows=3, limit=2))
            self.assertEqual(counted['total'], 4)
            self.assertEqual(counted['scope_digest'], table['scope_digest'])
            self.download(query, table['scope_digest'], status=400)
        self.assertNotIn('fresh_file', self.table(dict(query, view='all', fresh_file=1)))
        content = self.download(query, table['scope_digest'])
        self.assertEqual(len(content.text.splitlines()), 3)
        self.assertNotIn(rows[0]['proxy'], content.text)

    def test_expiry_during_rendering_aborts_the_whole_file(self):
        self.start([self.row(1, valid_until=self.now + 1), self.row(2)])
        query = dict(view='fresh', sort='speed')
        digest = self.table(query)['scope_digest']
        render = gui.exportsvc.render_current_results

        def complete_after_boundary(rows, fmt):
            content = render(rows, fmt)
            self.clock.return_value += 1
            return content

        with patch.object(gui.exportsvc, 'render_current_results', side_effect=complete_after_boundary):
            self.download(query, digest, status=409)
        self.assertEqual(self.download(query, digest).text.strip(), self.row(2)['proxy'])

    def test_scope_identity_includes_fractional_thresholds_and_country_controls(self):
        self.start([self.row(1)])
        query = dict(view='fresh', sort='quality', max_latency='100.12', min_success='0.5000001')
        digest = self.table(query)['scope_digest']
        for field in [dict(max_latency='100.13'), dict(min_success='0.5000002'), dict(country_basis='exit')]:
            with self.subTest(field=field):
                self.download(dict(query, **field), digest, status=409)
