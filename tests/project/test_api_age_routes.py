"""Loopback reads of an age-filtered order shared by different collection scopes."""
import json
import unittest

from tests.web.api import test_fast_result_api as fast


class AgeRoutes(unittest.TestCase):
    setUp = fast.FastResultApi.setUp
    get = fast.FastResultApi.get
    publish = fast.FastResultApi.publish

    def request_items(self, route, key, count=10):
        reply = self.client.get('/v1/results/' + route, headers={'Authorization': 'Bearer ' + key},
                                params=dict(sort='speed', max_age_seconds=10, count=count))
        self.assertEqual(reply.status_code, 200, reply.text[:300])
        return [row['proxy'] for row in reply.json()['items']]

    def test_scoped_top_random_and_resumed_page_when_one_match_ages_out(self):
        # Legacy ranked files allow mixed collections in a single published order.
        old = fast.record(1, checked_at=self.now - 20, latency_ms=1)
        mine = fast.record(2, checked_at=self.now - 5, latency_ms=3)
        other = fast.record(3, checked_at=self.now - 10, latency_ms=2, collection_id='other')
        self.exports.mkdir(parents=True, exist_ok=True)
        (self.exports / 'ranked.json').write_text(json.dumps([old, mine, other]), encoding='utf-8')
        query = dict(sort='speed', max_age_seconds=10, limit=1)
        first = self.get(key='both', **query)
        self.assertEqual(first['total'], 2)
        self.assertIsNotNone(first['next_cursor'])
        self.assertEqual(self.request_items('top', 'both', 1), [other['proxy']])
        for route in ('top', 'random'):
            self.assertCountEqual(self.request_items(route, 'both'), [other['proxy'], mine['proxy']])
            self.assertEqual(self.request_items(route, 'mine'), [mine['proxy']])
            self.assertEqual(self.request_items(route, 'other'), [other['proxy']])

        self.now += 0.25
        for route in ('top', 'random'):
            for key in ('both', 'mine', 'other'):
                with self.subTest(route=route, key=key):
                    self.assertEqual(self.request_items(route, key), [] if key == 'other' else [mine['proxy']])
        for key, total in (('both', 1), ('mine', 1), ('other', 0)):
            last = self.get(key=key, cursor=first['next_cursor'], **query)
            self.assertEqual((last['items'], last['total'], last['next_cursor']), ([], total, None))
        # The speed prefix contains only the old row, so no position survives.
        empty = self.get(key='both', max_latency_ms=1, **query)
        self.assertEqual((empty['items'], empty['total'], empty['next_cursor']), ([], 0, None))

    def test_random_single_pick_from_a_large_sparse_order(self):
        rows = [fast.record(i, checked_at=self.now - (5 if i % 3 == 0 else 20)) for i in range(90)]
        self.publish(rows)
        picked = self.request_items('random', 'mine', 1)
        self.assertEqual(len(picked), 1)
        self.assertIn(picked[0], {row['proxy'] for row in rows[::3]})
        self.assertEqual(self.request_items('random', 'other', 1), [])
