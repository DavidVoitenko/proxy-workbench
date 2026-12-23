"""Loopback parity for broad result pages over the numeric index limit."""
from dataclasses import replace
import unittest
from unittest.mock import patch

from proxy_workbench.web.api import server as api
from tests.web.api import test_fast_result_api as fast


class BroadResultPages(unittest.TestCase):
    publish = fast.FastResultApi.publish
    get = fast.FastResultApi.get

    def setUp(self):
        fast.FastResultApi.setUp(self)
        self.enterContext(patch.object(api, '_MAX_CHECKED_AT_ROWS', 64))
        self.enterContext(patch.object(api, '_MAX_MEASUREMENT_ROWS', 64))
        self.enterContext(patch.object(api, '_MAX_BROAD_ROWS', 960))
        rows = [fast.record(i, latency_ms=None if i % 13 == 0 else i % 11,
                            reliability=None if i % 17 == 0 else (i % 3) / 3,
                            score=i % 7, speed={'mbps': None if i % 23 == 0 else i % 12},
                            checked_at=self.now - i % 20) for i in range(960)]
        rows[1]['valid_until'] = self.now + 2
        self.publish(rows)
        self.query = dict(min_mbps=1, max_age_seconds=18, limit=47)

    def test_complete_walk_and_reuse_with_new_filters(self):
        for sort, partition in [('quality', {}), ('speed', dict(protocol='http', country='DE'))]:
            with self.subTest(sort=sort):
                query = dict(self.query, sort=sort, **partition)
                headers = {'Authorization': 'Bearer mine'}
                with patch.object(api, '_sort_order', wraps=api._sort_order) as ordering:
                    responses = []
                    while True:
                        page = self.client.get('/v1/results', params=query, headers=headers)
                        self.assertEqual(page.status_code, 200)
                        responses.append((query, page))
                        cursor = page.json()['next_cursor']
                        if not cursor:
                            break
                        query = dict(query, cursor=cursor)
                    self.assertGreater(len(responses), 1)
                    changed = dict(responses[0][0], min_mbps=3, max_latency_ms=9, exclude_hosting=True)
                    responses.append((changed, self.client.get('/v1/results', params=changed, headers=headers)))
                    self.assertEqual(ordering.call_count, 1)
                view = self.server.exports._view()
                key, candidates, positions = view._broad_order
                self.assertEqual(len(positions), len(candidates))
                self.assertEqual(positions.itemsize, 4)
                self.assertEqual(list(view._orders[key]), sorted(candidates, key=api._DEFAULT_SORT_KEYS[sort]))
                # Rebuild the reference independently, including its order.
                reference = api._ExportView(view.rows, view.fresh, view.status, view.since, view.until)
                with patch.object(self.server.exports, '_view', return_value=reference), \
                        patch.object(reference, 'large_candidates', return_value=None):
                    for params, actual in responses:
                        control = self.client.get('/v1/results', params=params, headers=headers)
                        self.assertEqual(actual.content, control.content)
                        self.assertEqual(actual.headers['etag'], control.headers['etag'])

    def test_permissions_time_and_new_generation_are_rechecked(self):
        query = dict(self.query, sort='speed')
        first = self.get(key='mine', **query)
        cursor = first['next_cursor']
        keys = self.server.control_api.keys.principals
        original = keys['mine']
        keys['mine'] = replace(original, collections=('other',))
        denied = self.get(key='mine', cursor=cursor, **query)
        self.assertEqual((denied['total'], denied['items']), (0, []))
        keys['mine'] = replace(original, revoked_at=self.now)
        self.get(key='mine', status=401, cursor=cursor, **query)
        keys['mine'] = original
        self.get(key='mine', status=409, cursor=cursor, **dict(query, min_mbps=3))
        self.now += .5
        fewer = self.get(key='mine', cursor=cursor, **query)
        self.assertLess(fewer['total'], first['total'])
        self.now += 1.5
        expired = self.get(key='mine', **query)
        self.assertLess(expired['total'], fewer['total'])
        self.assertIsNone(self.server.exports._view()._broad_order)
        self.publish([fast.record(1234)])
        self.get(key='mine', status=409, cursor=cursor, **query)

    def test_oversize_and_unordered_keys_keep_full_sort_fallback(self):
        self.get(limit=1)
        seed = self.server.exports._view()
        for value, cap in [(float('nan'), 960), (0, 959)]:
            rows = list(seed.fresh)
            rows[5] = dict(rows[5], score=value, mbps=None)
            view = api._ExportView(tuple(rows), tuple(rows), seed.status, seed.since, seed.until)
            with patch.object(self.server.exports, '_view', return_value=view), \
                    patch.object(api, '_MAX_BROAD_ROWS', cap):
                self.get(sort='quality', **self.query)
                self.assertIsNone(view._broad_order)
                self.assertEqual(list(view._orders['quality']), sorted(rows, key=api._SORT_KEYS['quality']))
