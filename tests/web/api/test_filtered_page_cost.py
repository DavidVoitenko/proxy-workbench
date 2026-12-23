"""Cursor walks of a filtered ``/v1/results`` listing: same pages, bounded work per page.

A caller that pages through ``protocol=http&max_latency_ms=400`` used to make
the service test every published row on every page.  These tests walk the
listing the way a client does -- following ``next_cursor`` over loopback -- and
check two things: the pages, totals and cursors equal those of the unfiltered
listing filtered by hand, and a page after the first touches only its own rows.
"""
from pathlib import Path
import json
import tempfile
import threading
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.web.api import server as api, v1 as apiv1
from proxy_workbench.base import admission as core
from proxy_workbench.proxies.export import service as exportsvc
from tests.support import web_support as ws
from tests.web.api.test_apiv1_service import FakeKeys


NOW = 1_800_000_000
SCHEMES = ('http', 'https', 'socks5', 'socks4')
TOUCHED = set()


class Touch(dict):
    """A published row that records each read of one of its fields."""

    def get(self, *args):
        TOUCHED.add(id(self))
        return super().get(*args)

    def __getitem__(self, key):
        TOUCHED.add(id(self))
        return super().__getitem__(key)


def counted_public_row(row, now=None, **kwargs):
    return Touch(PUBLIC_ROW(row, now, **kwargs))


PUBLIC_ROW = api.public_row


def record(index, *, valid_for=3600, collection='mine'):
    latency = None if index % 11 == 0 else 20 + (index * 37) % 700
    body = ws.measurement(f'{SCHEMES[index % 4]}://item{index:04}.invalid:{1000 + index}',
                          now=NOW, age=10, valid_for=valid_for, latency=latency, samples=[])
    body.update(collection_id=collection, score=float(index % 97), speed={'mbps': float(index % 13)})
    if latency is None:
        body['latency_ms'] = None
    return body


class FilteredPageCostTests(unittest.TestCase):
    def setUp(self):
        self.now = NOW
        TOUCHED.clear()
        self.enterContext(patch.object(api.time, 'time', lambda: self.now))
        self.enterContext(patch.object(api, 'public_row', counted_public_row))
        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.exports = home / 'exports'
        common = dict(permissions=frozenset({'read.results'}), rate_limit=(100_000, 60))
        keys = FakeKeys([apiv1.Principal('reader', **common),
                         apiv1.Principal('mine', collections=('mine',), **common),
                         apiv1.Principal('both', collections=('mine', 'other'), **common),
                         apiv1.Principal('other', collections=('other',), **common)])
        with patch.object(api, 'LegacyKeyStore', return_value=keys):
            self.server = api.make_api_server(home, host='127.0.0.1', port=0)
        thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(thread.join, 5)
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.client = self.enterContext(httpx.Client(
            base_url=f'http://127.0.0.1:{self.server.server_port}', trust_env=False, timeout=10))

    def publish(self, rows, collection='mine'):
        scope = exportsvc.ExportScope(identity=core.Scope(collection, ws.profile_id(), 1))
        artifact = exportsvc.write_snapshot(self.exports, rows, scope=scope, now=self.now)
        return exportsvc.publish(artifact, self.exports, confirm=True).generation

    def get(self, *, key='reader', status=200, **params):
        response = self.client.get('/v1/results', params=params,
                                   headers={'Authorization': 'Bearer ' + key})
        self.assertEqual(response.status_code, status, response.text[:300])
        return response.json()

    def walk(self, key='reader', limit=25, **query):
        """Every page of one listing, following ``next_cursor``; rows touched per page."""
        pages, touched, cursor = [], [], None
        while True:
            TOUCHED.clear()
            params = dict(query, limit=limit, **({'cursor': cursor} if cursor else {}))
            body = self.get(key=key, **params)
            touched.append(len(TOUCHED))
            pages.append(body)
            cursor = body['next_cursor']
            if cursor is None:
                return pages, touched

    def expected(self, sort=None, protocol=None, bound=None, key='reader'):
        pages, _ = self.walk(key=key, limit=1000, **({'sort': sort} if sort else {}))
        return [row['proxy'] for page in pages for row in page['items']
                if (protocol in (None, 'all') or row['protocol'] == protocol)
                and (bound is None or (row['latency_ms'] is not None and row['latency_ms'] <= bound))]

    def assert_pages(self, pages, expected, limit):
        flat = [row['proxy'] for page in pages for row in page['items']]
        self.assertEqual(flat, expected)
        self.assertEqual(len(pages), max(1, -(-len(expected) // limit)))
        for number, page in enumerate(pages):
            self.assertEqual(page['total'], len(expected))
            self.assertEqual(len(page['items']), min(limit, len(expected) - number * limit))
            last = number == len(pages) - 1
            self.assertEqual(page['next_cursor'] is None, last)
            self.assertEqual(page['next_seq'], None if last else (number + 1) * limit + 1)

    def test_pages_totals_and_cursors_equal_the_hand_filtered_listing(self):
        self.publish([record(i) for i in range(400)])
        for sort in (None, 'speed', 'stability', 'bandwidth'):
            for protocol in (None, 'all', 'http', 'socks5'):
                for bound in (None, 0, 20, 251, 600000):
                    query = {key: value for key, value in
                             (('sort', sort), ('protocol', protocol), ('max_latency_ms', bound))
                             if value is not None}
                    with self.subTest(**query):
                        pages, _ = self.walk(limit=40, **query)
                        self.assert_pages(pages, self.expected(sort, protocol, bound), 40)

    def test_scopes_still_hide_rows_of_other_collections(self):
        self.publish([record(i) for i in range(120)])
        expected = self.expected('speed', 'http', 400)
        self.assertTrue(expected)
        for key in ('mine', 'both'):
            with self.subTest(key=key):
                pages, _ = self.walk(key=key, sort='speed', protocol='http', max_latency_ms=400)
                self.assert_pages(pages, expected, 25)
        empty = self.get(key='other', sort='speed', protocol='http', max_latency_ms=400)
        self.assertEqual((empty['items'], empty['total'], empty['next_cursor']), ([], 0, None))

    def test_malformed_legacy_collection_never_blocks_or_joins_scoped_results(self):
        self.exports.mkdir(parents=True, exist_ok=True)
        allowed = record(4)
        legacy = [record(1, valid_for=5, collection=[]), allowed,
                  record(8, collection={'name':'mine'}), record(12, collection='other')]
        (self.exports / 'ranked.json').write_text(json.dumps(legacy))
        for query in ({'protocol':'http', 'max_latency_ms':500},
                      {'protocol':'http'}, {'include_stale':'true'}, {}):
            with self.subTest(query=query):
                answer = self.get(key='mine', **query)
                self.assertEqual([r['proxy'] for r in answer['items']], [allowed['proxy']])
                self.assertEqual(answer['total'], 1)
                self.assertIsNone(answer['next_cursor'])

    def test_mixed_collection_generation_is_guarded_row_by_row(self):
        rows = [record(i, collection='mine' if i % 3 else 'other') for i in range(90)]
        fresh = tuple(PUBLIC_ROW(row, NOW) for row in rows)
        view = api._ExportView(fresh, fresh, {'generation': 'g1'}, float('-inf'), float('inf'))
        service = api.WorkbenchService(Path(tempfile.gettempdir()) / 'unused-pwb-filtered-page')
        service.exports = type('Fixed', (), {'_timed_view': lambda self: (view, NOW)})()
        query = {'protocol': 'http', 'max_latency_ms': 500, 'sort': 'speed', 'limit': 1000}
        for collections in ((), ('mine',), ('other',), ('mine', 'other'), ('absent',)):
            principal = apiv1.Principal('k', permissions=frozenset({'read.results'}), collections=collections)
            with self.subTest(collections=collections):
                body = service.invoke('results.list', apiv1.Call('results.list', principal, query=query))
                wanted = [row['proxy'] for row in api.sort_rows(fresh, 'speed')
                          if row['protocol'] == 'http' and row['latency_ms'] is not None
                          and row['latency_ms'] <= 500
                          and (not collections or row['collection_id'] in collections)]
                self.assertEqual([row['proxy'] for row in body['items']], wanted)
                self.assertEqual(body['total'], len(wanted))

    def test_a_cursor_walk_touches_only_the_rows_of_each_page(self):
        total = 2000
        self.publish([record(i) for i in range(total)])
        self.get(limit=1)
        query = dict(protocol='http', max_latency_ms=400, sort='speed')
        expected = self.expected(**{'sort': 'speed', 'protocol': 'http', 'bound': 400})
        pages, touched = self.walk(**query)
        self.assert_pages(pages, expected, 25)
        self.assertGreater(len(pages), 5)
        # The first page builds the window's protocol index and latency
        # column once (a pass over the generation).  Every later page, and another bound on the same index, reads only
        # the rows it returns -- not the 500 http rows, not the 2000 rows.
        self.assertTrue(all(count <= 25 for count in touched[1:]), touched)
        _, other_bound = self.walk(protocol='http', max_latency_ms=200, sort='speed')
        self.assertTrue(all(count <= 25 for count in other_bound), other_bound)
        # A scoped key reads the generation's collection set once, then pages
        # as cheaply as an unrestricted one.
        _, scoped = self.walk(key='mine', **query)
        self.assertTrue(all(count <= 25 for count in scoped[1:]), scoped)
        _, scoped = self.walk(key='both', **query)
        self.assertTrue(all(count <= 25 for count in scoped), scoped)
        # The throughput column is reusable. An age filter still has to
        # check the current time on every page, even when it excludes none.
        pages, bandwidth = self.walk(min_mbps=5, **query)
        self.assertTrue(all(count <= 25 for count in bandwidth[1:]), bandwidth)
        by_age, timestamps = self.walk(min_mbps=5, max_age_seconds=300, **query)
        self.assertTrue(all(count <= 25 for count in timestamps[1:]), timestamps)
        # Compare the same query to the general filter, including its cursor
        # and total, and check that our counter still detects full scans.
        with patch.object(api.WorkbenchService, '_latency_bound', return_value=None):
            control, general = self.walk(min_mbps=5, max_age_seconds=300, **query)
        self.assertEqual(by_age, control)
        self.assertTrue(all(count >= total // 4 for count in general), general)
        self.assertEqual([[r['proxy'] for r in page['items']] for page in pages],
                         [[r['proxy'] for r in page['items']] for page in control])
        everything, _ = self.walk(limit=1000, sort='speed')
        wanted = [r['proxy'] for p in everything for r in p['items']
                  if r['protocol'] == 'http' and r['latency_ms'] is not None
                  and r['latency_ms'] <= 400 and r['mbps'] is not None and r['mbps'] >= 5]
        self.assertGreater(len(wanted), 25)
        self.assertEqual([r['proxy'] for p in pages for r in p['items']], wanted)

    def test_expiry_and_a_new_publication_rebuild_the_answer(self):
        rows = [record(i, valid_for=20 if i % 8 == 4 else 3600) for i in range(400)]
        first = self.publish(rows)
        query = dict(protocol='http', max_latency_ms=400, sort='speed')
        before, _ = self.walk(**query)
        self.assert_pages(before, self.expected('speed', 'http', 400), 25)
        self.assertEqual(before[0]['generation'], first)
        stale_cursor = before[0]['next_cursor']
        self.assertIsNotNone(stale_cursor)

        self.now = NOW + 15  # Every other http row is now past its lifetime.
        after, touched = self.walk(**query)
        survivors = self.expected('speed', 'http', 400)
        self.assert_pages(after, survivors, 25)
        self.assertLess(after[0]['total'], before[0]['total'])
        self.assertTrue(all(index % 8 != 4 for index in
                            (int(r['proxy'].split('item')[1][:4]) for p in after for r in p['items'])))
        self.assertTrue(all(count <= 25 for count in touched[1:]), touched)

        replacement = [record(i + 5000) for i in range(60)]
        latest = self.publish(replacement)
        fresh, _ = self.walk(**query)
        self.assertEqual(fresh[0]['generation'], latest)
        self.assert_pages(fresh, self.expected('speed', 'http', 400), 25)
        self.assertTrue(all('item5' in r['proxy'] for p in fresh for r in p['items']))
        # A cursor of the previous generation still names another stream.
        refused = self.get(status=409, cursor=stale_cursor, limit=25, **query)
        self.assertEqual(refused['error']['code'], 'E_CONFLICT_REVISION')


if __name__ == '__main__':
    unittest.main()
