"""Loopback /v1/results queries over orders too large for numeric indexes."""
from dataclasses import replace
import unittest
from unittest.mock import patch

from proxy_workbench.web.api import server as api
from tests.web.api import test_fast_result_api as fast


class DirectFilteredPages(unittest.TestCase):
    publish = fast.FastResultApi.publish
    get = fast.FastResultApi.get

    def setUp(self):
        fast.FastResultApi.setUp(self)
        # Exercise the production fallback with a small on-disk publication.
        self.enterContext(patch.object(api, '_MAX_CHECKED_AT_ROWS', 128))
        self.enterContext(patch.object(api, '_MAX_MEASUREMENT_ROWS', 128))
        rows = [fast.record(i, checked_at=self.now - i % 23,
                            speed={'mbps': None if i % 13 == 0 else i % 17},
                            score=i % 5, latency_ms=None if i % 19 == 0 else i % 7)
                for i in range(1600)]
        rows[8].update(valid_until=self.now + 1, checked_at=self.now, hosting=False,
                       speed={'mbps': 16}, latency_ms=1)
        self.publish(rows)
        self.query = dict(protocol='http', country='de', max_age_seconds=5,
                          max_latency_ms=4, min_mbps=7, exclude_hosting=True, limit=3)

    def test_only_survivors_sorted_on_all_pages_with_equal_bytes_and_etags(self):
        for sort in ('speed', 'quality', 'bandwidth', 'stability', 'uptime'):
            with self.subTest(sort=sort):
                params = dict(self.query, sort=sort)
                headers = {'Authorization': 'Bearer mine'}
                responses = []
                with patch.object(api, 'sort_rows', wraps=api.sort_rows) as ordering:
                    while True:
                        page = self.client.get('/v1/results', params=params, headers=headers)
                        self.assertEqual(page.status_code, 200)
                        body = page.json()
                        self.assertEqual(len(ordering.call_args.args[0]), body['total'])
                        responses.append((params, page))
                        if not body['next_cursor']:
                            break
                        params = dict(params, cursor=body['next_cursor'])
                self.assertGreater(len(responses), 1)
                view = self.server.exports._view()
                self.assertNotIn((sort, 'http', 'DE'), view._orders)
                with patch.object(view, 'large_candidates', return_value=None):
                    for query, response in responses:
                        control = self.client.get('/v1/results', params=query, headers=headers)
                        self.assertEqual(response.content, control.content)
                        self.assertEqual(response.headers['etag'], control.headers['etag'])

    def test_scope_revocation_expiry_and_publication_are_checked_again(self):
        query = dict(self.query, sort='speed')
        first = self.get(key='mine', **query)
        cursor = first['next_cursor']
        self.assertTrue(cursor)
        keys = self.server.control_api.keys.principals
        original = keys['mine']
        keys['mine'] = replace(original, collections=('other',))
        denied = self.get(key='mine', cursor=cursor, **query)
        self.assertEqual((denied['items'], denied['total'], denied['next_cursor']), ([], 0, None))
        keys['mine'] = replace(original, revoked_at=self.now)
        self.get(key='mine', status=401, cursor=cursor, **query)
        keys['mine'] = original
        self.get(status=409, cursor=cursor, **dict(query, min_mbps=8))
        self.assertEqual(self.get(profile_revision=2, **query)['total'], 0)
        self.now += .5
        before_expiry = self.get(key='mine', **query)
        self.assertLess(before_expiry['total'], first['total'])
        self.now += .5
        self.assertEqual(self.get(key='mine', **query)['total'], before_expiry['total'] - 1)
        self.publish([fast.record(4000)])
        self.get(key='mine', status=409, cursor=cursor, **query)

    def test_broad_queries_build_shared_order_and_nonfinite_keys_preserve_full_sort(self):
        query = dict(sort='quality', min_mbps=1, limit=5)
        first = self.get(**query)
        view = self.server.exports._view()
        self.assertEqual(len(view._orders['quality']), 1600)
        self.assertGreater(first['total'], 1000)
        with patch.object(api, 'sort_rows', side_effect=AssertionError('repeated global sort')):
            self.get(cursor=first['next_cursor'], **query)
        # Even a key outside the eventual numeric selection can change
        # the relative order of equal or unordered values in a legacy sort.
        rows = list(view.fresh)
        rows[6] = dict(rows[6], latency_ms=float('nan'), checked_at=self.now - 100)
        changed = api._ExportView(tuple(rows), tuple(rows), view.status, view.since, view.until)
        with patch.object(self.server.exports, '_view', return_value=changed):
            narrow = self.get(sort='speed', max_age_seconds=0, limit=5)
            self.assertLess(narrow['total'], len(rows) // 8)
            self.assertEqual(changed._orders['speed'], tuple(api.sort_rows(rows, 'speed')))
