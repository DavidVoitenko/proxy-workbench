"""Personal result filters through the loopback GUI and a synthetic database."""
from contextlib import closing
import json
import os
import shutil
import threading
import unittest
from unittest.mock import patch

from proxy_workbench.base.storage import db
from proxy_workbench.web import app as gui
from proxy_workbench.proxies.checks import engine as proxytool
from tests.support import web_support as ws


def proxy(i):
    return f'http://192.0.2.{i}:8080'


def addresses(rows):
    return [row['proxy'] for row in rows]


class PersonalFilterTests(unittest.TestCase):
    now = 1_800_000_000

    def start(self, size, entries, *, restricted=False):
        rows = [ws.measurement(proxy(i), now=self.now, latency=i, country='DE' if i % 4 < 2 else 'FR')
                for i in range(1, size + 1)]
        if restricted:
            rows[-5]['valid_until'] = self.now - 1
            rows[-4]['error'] = 'UNREACHABLE'
            rows[-3]['published'] = False
        home = ws.build_data(rows, now=self.now)
        self.addCleanup(shutil.rmtree, home)
        if restricted:
            with closing(proxytool.open_db(home / 'proxies.sqlite3')) as conn, conn:
                self.collection = db.create_collection(conn, 'Personal test')
                for row in rows[:-1]:
                    db.add_member(conn, self.collection, db.endpoint_id(row['proxy']))
                db.add_scope_exclusion(conn, rows[-2]['proxy'])
        server = ws.ServerFixture(home)
        self.addCleanup(server.close)
        self.client = server.client
        server.app.annotations.write({'entries': {proxy(i): entry for i, entry in entries.items()}})
        clock = patch.object(gui.time, 'time', return_value=self.now)
        clock.start()
        self.addCleanup(clock.stop)

    def get(self, **query):
        response = self.client.get('/api/results', params=query)
        self.assertEqual(response.status_code, 200, response.text[:200])
        return response.json()

    def post(self, path, body, status=200):
        response = self.client.post(path, json=body)
        self.assertEqual(response.status_code, status, response.text[:200])
        return response

    def test_marks_unicode_exact_tag_and_note_substring(self):
        self.start(7, {
            1: dict(favorite=True), 2: dict(note='Второй ОФИС'),
            3: dict(tags=['Офисный']), 4: dict(tags=['other', 'Офис'], favorite=True, note='Северный офис'),
            5: dict(favorite=False, tags=[], note='  \t '),
            7: dict(tags=['ОФИС', 'Straße'], note='Для гостей'),
        })
        cases = [
            ({}, [1, 2, 3, 4, 5, 6, 7]),
            (dict(mark='favorite'), [1, 4]),
            (dict(mark='noted'), [2, 4, 7]),
            (dict(mark='tagged'), [3, 4, 7]),
            (dict(mark='unmarked'), [5, 6]),
            (dict(tag='  оФиС  '), [4, 7]),
            (dict(tag='STRASSE'), [7]),
            (dict(note_q='ОфИс'), [2, 4]),
            (dict(mark='favorite', tag='офис', note_q='ЕРНЫЙ'), [4]),
            (dict(mark='unmarked', tag='Офис'), []),
            (dict(note_q='офис', country='FR'), [2]),
        ]
        for filters, expected in cases:
            with self.subTest(filters=filters):
                query = dict(sort='speed', **filters)
                table = self.get(**query)
                self.assertEqual(addresses(table['rows']), list(map(proxy, expected)))
                self.assertEqual(table['total'], len(expected))
                self.assertEqual(self.post('/api/results/query', {'query': query}).json(), table)

    def test_combined_scope_before_paging_matrix_regions_bulk_and_download(self):
        tagged = dict(favorite=True, tags=['PRIVATE-TAG'], note='LOCAL-ONLY office')
        # Interleave nonmatches on every page, then rows failing one condition each.
        entries = {i: tagged for i in range(2, 221, 2)}
        entries[221] = dict(tagged, favorite=False)
        entries[222] = dict(tagged, tags=['PRIVATE-TAG-extra'])
        entries[223] = dict(tagged, note='other')
        # Stale, failed, unpublished, excluded and outside the collection.
        entries.update(dict.fromkeys(range(224, 229), tagged))
        self.start(228, entries, restricted=True)
        filters = dict(view='fresh', sort='speed', collection=self.collection,
                       mark='favorite', tag='private-tag', note_q='only OFF', limit=50)
        expected = [proxy(i) for i in range(2, 221, 2)]
        digests = set()
        for offset in (0, 50, 100, 150):
            with self.subTest(offset=offset):
                query = dict(filters, offset=offset, matrix=1, regions=1, fresh_file=1, explain=1)
                page = self.post('/api/results/query', {'query': query}).json()
                self.assertEqual(self.get(**query), page)
                self.assertEqual(page['total'], len(expected))
                self.assertEqual(page['fresh_file']['rows'], len(expected))
                self.assertEqual(page['counts'], dict(all=112, fresh=110, stale=1, failed=1, unknown=0, rejected=0))
                stats = page['filter_stats']
                self.assertEqual(stats['in_scope'], 225)
                self.assertEqual(sum(stats['hidden'].values()) + page['counts']['all'], stats['in_scope'])
                self.assertEqual(addresses(page['rows']), expected[offset:offset + 50])
                self.assertEqual(addresses(page['matrix']), expected[offset:offset + 50])
                matrix = self.client.get('/api/results/matrix', params=query).json()
                self.assertEqual(matrix['rows'], page['matrix'])
                self.assertEqual([(r['country'], r['total'], r['fresh']) for r in page['regions']],
                                 [('DE', 55, 55), ('FR', 55, 55)])
                digests.add(page['scope_digest'])
        self.assertEqual(len(digests), 1)
        self.assertEqual(addresses(self.get(**dict(filters, view='stale'))['rows']), [proxy(224)])
        self.assertEqual(addresses(self.get(**dict(filters, view='failed'))['rows']), [proxy(225)])
        body = dict(query=dict(filters, offset=50), scope_digest=digests.pop())
        copied = self.post('/api/results/bulk', dict(body, op='copy', scope='all_matching')).json()
        self.assertEqual(copied['text'].splitlines(), expected)
        for fmt in ('txt', 'csv', 'json'):
            with self.subTest(fmt=fmt):
                file = self.post('/api/results/fresh-download', dict(body, format=fmt))
                self.assertEqual(int(file.headers['x-result-count']), len(expected))
                self.assertNotIn('PRIVATE-TAG', file.text)
                self.assertNotIn('LOCAL-ONLY', file.text)
                if fmt == 'json':
                    self.assertEqual(addresses(file.json()), expected)
                    self.assertTrue(all(not {'tags', 'note', 'favorite'}.intersection(row) for row in file.json()))
                if fmt == 'txt':
                    self.assertEqual(file.text.splitlines(), expected)

    def test_digest_binds_filters_and_membership_even_when_the_count_is_unchanged(self):
        self.start(3, {1: dict(favorite=True, tags=['desk'], note='office')})
        # Distinct controls giving exactly the same current set must not alias.
        filters = [dict(mark='favorite'), dict(mark='tagged'), dict(tag='desk'),
                   dict(note_q='office'), dict(note_q='off')]
        digests = {self.get(**query)['scope_digest'] for query in filters}
        self.assertEqual(len(digests), len(filters))
        query = dict(view='fresh', mark='favorite')
        previous = self.get(**query)
        self.assertEqual(addresses(previous['rows']), [proxy(1)])
        for address, op in ((proxy(1), 'unfavorite'), (proxy(2), 'favorite')):
            change = dict(op=op, scope='all_matching', query=dict(q=address, view='fresh'))
            self.assertEqual(self.post('/api/results/bulk', change).json()['count'], 1)
        current = self.get(**query)
        self.assertEqual(addresses(current['rows']), [proxy(2)])
        self.assertNotEqual(previous['scope_digest'], current['scope_digest'])
        stale = dict(query=query, scope_digest=previous['scope_digest'])
        self.post('/api/results/bulk', dict(stale, scope='all_matching', op='copy'), 400)
        refused = self.post('/api/results/fresh-download', dict(stale, format='txt'), 409)
        self.assertNotIn('content-disposition', refused.headers)
        fresh = dict(query=query, scope_digest=current['scope_digest'], format='txt')
        self.assertEqual(self.post('/api/results/fresh-download', fresh).text.splitlines(), [proxy(2)])

    def test_only_reusable_filters_can_be_saved(self):
        self.start(3, {1: dict(favorite=True, tags=['Київ']), 2: dict(favorite=True)})
        query = dict(mark='favorite', tag='Київ')
        saved = self.post('/api/views', dict(name='Desk', query=query)).json()
        self.assertEqual(saved['query'], query)
        for needle in ('SESSION-ONLY', ['', 'SESSION-ONLY']):
            self.post('/api/views', dict(name='Desk', query=dict(query, note_q=needle)), 400)
        views = self.client.get('/api/views').json()['views']
        self.assertEqual(views, [saved])
        self.assertEqual(addresses(self.get(**views[0]['query'])['rows']), [proxy(1)])
        document = self.post('/api/views/export', {}).json()
        portable, = document['views']
        self.assertEqual(portable['query'], query)
        self.post('/api/views/import-preview', dict(document=document))
        for private in (dict(note_q='SESSION-ONLY'), dict(tag='user:private@example.invalid')):
            portable['query'] = private
            response = self.post('/api/views/import-preview', dict(document=document), 400)
            self.assertNotIn(next(iter(private.values())), response.text)

    def test_invalid_filters_are_never_silently_removed_or_truncated(self):
        self.start(1, {1: dict(tags=['Я' * 40], note='Ї' * 200)})
        limits = dict(tag='я' * 40, note_q='ї' * 200)
        self.assertEqual(self.get(**limits)['total'], 1)
        self.assertEqual(self.post('/api/results/query', dict(query=limits)).json()['total'], 1)
        for query in (dict(mark='invalid'), dict(tag='Я' * 41), dict(note_q='Ї' * 201)):
            with self.subTest(query=query):
                self.assertEqual(self.client.get('/api/results', params=query).status_code, 400)
                self.post('/api/results/query', dict(query=query), 400)
                self.post('/api/views', dict(name='Invalid', query=query), 400)
        self.assertEqual(self.client.get('/api/views').json()['views'], [])

    def test_selected_private_addresses_are_allowed_for_local_marks_and_stale_edits_are_rejected(self):
        self.start(2, {1: dict(favorite=True), 2: dict(tags=['c'])})
        query = dict(mark='favorite')
        digest = self.get(**query)['scope_digest']
        action = dict(scope='selected', query=query, scope_digest=digest, proxies=[proxy(1)])
        self.post('/api/results/bulk', dict(action, op='note', note='Desk 7'))
        self.post('/api/results/bulk', dict(action, op='unfavorite'), 400)
        item = self.get(note_q='desk 7')['rows'][0]
        self.assertTrue(item['favorite'])
        self.assertEqual(item['note'], 'Desk 7')
        self.post('/api/results/bulk', dict(op='favorite', scope='selected',
                                          proxies=['http://name:pw@192.0.2.1:8080']), 400)

    def test_export_job_receives_only_filtered_addresses_and_no_note_text(self):
        # A synthetic public-shaped address satisfies the existing export
        # validation. The process is mocked, no worker or socket is started.
        rows = [ws.measurement(f'http://11.0.0.{i}:8080', now=self.now, age=10, latency=i)
                for i in range(1, 5)]
        home = ws.build_data(rows, now=self.now)
        self.addCleanup(shutil.rmtree, home)
        app = gui.App(home)
        self.addCleanup(app.close)
        app.annotations.write(dict(entries={row['proxy']: dict(note='LOCAL-NEEDLE') for row in rows[1:3]}))
        query = dict(view='fresh', note_q='LOCAL-NEEDLE', sort='speed', offset=50, limit=1)
        with patch.object(gui.time, 'time', return_value=self.now):
            scope = app.results(app.query_of(query))['scope_digest']
            payload = dict(action='export', result_query=query, settings=dict(gui.defaults(),top=1))
            release = threading.Event()
            with patch.object(gui.subprocess, 'Popen') as popen:
                popen.return_value.poll.side_effect = lambda: 0 if release.is_set() else None
                popen.return_value.wait.side_effect = lambda timeout=None: release.wait(5) and 0
                for stale in (None, 'stale'):
                    with self.assertRaises(ValueError):
                        app.start(dict(payload, scope_digest=stale))
                popen.assert_not_called()
                try:
                    info = app.start(dict(payload, scope_digest=scope))
                    self.assertEqual(info['selection_requested'],1)
                    self.assertEqual(json.loads((home/'gui-selection.json').read_text()),[rows[1]['proxy']])
                    self.assertNotIn('LOCAL-NEEDLE', str(popen.call_args.args[0]))
                    self.assertNotIn('LOCAL-NEEDLE', (home/'gui-job.json').read_text())
                finally:
                    release.set()

    def test_cache_invalidates_for_replaced_or_deformed_documents(self):
        home = ws.build_data([ws.measurement(proxy(i)) for i in (1, 2)])
        self.addCleanup(shutil.rmtree, home)
        app = gui.App(home)
        self.addCleanup(app.close)
        path = app.annotations.path
        app.annotations.write({'entries': {proxy(1): {'tags': ['abc']}}})
        with patch.object(app, '_annotations_document', wraps=app._annotations_document) as read:
            self.assertEqual(app.tags_in_use(), ['abc'])
            self.assertEqual(app.state()['tags'], ['abc'])
            self.assertEqual(app.results({'tag':['abc']})['total'],1)
            self.assertEqual(app.detail(proxy(1))['tags'], ['abc'])
            self.assertEqual(read.call_count,1)
        original = path.stat()
        tmp = path.with_suffix('.next')
        tmp.write_bytes(path.read_bytes().replace(b'abc', b'xyz'))
        os.utime(tmp, ns=(original.st_atime_ns,original.st_mtime_ns))
        tmp.replace(path)
        self.assertEqual(app.tags_in_use(), ['xyz'])
        self.assertEqual(app.results({'tag':['abc']})['total'],0)
        broken = json.dumps({'entries':{proxy(1):{'tags':'not an array'}}})
        path.write_text(broken)
        self.assertEqual(app.state()['tags'], [])
        with self.assertRaises(ValueError):
            app.results({'mark':['unmarked']})
        with self.assertRaises(ValueError):
            app.set_annotation([proxy(2)],'favorite')
        self.assertEqual(path.read_text(),broken)
