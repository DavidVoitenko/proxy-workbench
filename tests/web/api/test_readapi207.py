"""Loopback parity of wide throughput and age queries over the column limit."""
from dataclasses import replace
import unittest
from unittest.mock import patch

from proxy_workbench.web.api import server as api
from tests.web.api import test_fast_result_api as fast, test_results177 as results


class WideThroughputPages(unittest.TestCase):
    publish = fast.FastResultApi.publish
    request = results.RankedResults.request

    def setUp(self):
        fast.FastResultApi.setUp(self)
        self.enterContext(patch.object(api, '_MAX_CHECKED_AT_ROWS', 64))
        self.enterContext(patch.object(api, '_MAX_MEASUREMENT_ROWS', 64))
        self.rows = [fast.record(i, country='NL', latency_ms=None if i % 13 == 0 else i % 7,
                                 score=i % 5, reliability=None if i % 17 == 0 else (i % 3) / 3,
                                 speed={'mbps': None if i % 19 == 0 else i % 17},
                                 checked_at=self.now - i % 23) for i in range(512)]
        self.rows[1]['valid_until'] = self.now + 1
        self.publish(self.rows)
        self.query = dict(max_age_seconds=21, min_mbps=1, limit=43, include_age=False)

    def test_expanded_limits_reuse_complete_order_and_match_every_page_and_etag(self):
        for sort, partition in [('speed', {}), ('quality', dict(country='NL', protocol='http'))]:
            with self.subTest(sort=sort):
                view = self.server.exports._view()
                reference = api._ExportView(view.rows, view.fresh, view.status, view.since, view.until)
                query = dict(self.query, sort=sort, **partition)
                with patch.object(api, '_sort_order', wraps=api._sort_order) as ordering:
                    first = self.request(dict(query, min_mbps=7, max_age_seconds=14))
                    self.assertEqual(ordering.call_count, 1)
                    self.assertIsNotNone(ordering.call_args.args[2])
                    _, candidates, positions = view._broad_order
                    self.assertEqual(len(candidates), len(positions))
                    self.assertLess(first.json()['total'], len(candidates))
                seen = []
                while True:
                    with patch.object(api, '_sort_order', side_effect=AssertionError('repeated sort')):
                        actual = self.request(query)
                    with patch.object(self.server.exports, '_view', return_value=reference), \
                            patch.object(reference, 'large_candidates', return_value=None):
                        full = self.request(query)
                    self.assertEqual(actual.content, full.content)
                    self.assertEqual(actual.headers['etag'], full.headers['etag'])
                    seen.extend(row['proxy'] for row in actual.json()['items'])
                    cursor = actual.json()['next_cursor']
                    if cursor is None:
                        break
                    query = dict(query, cursor=cursor)
                self.assertEqual(len(set(seen)), actual.json()['total'])
                self.assertGreater(len(seen), first.json()['total'])

    def test_expiry_moving_cutoff_permissions_and_replacement(self):
        query = dict(self.query, sort='speed')
        first = self.request(query)
        cursor = dict(query, cursor=first.json()['next_cursor'])
        self.assertEqual(self.request(query, tag=first.headers['etag'], status=304).content, b'')
        self.now += .5
        fewer = self.request(query, tag=first.headers['etag'])
        self.assertLess(fewer.json()['total'], first.json()['total'])
        keys = self.server.control_api.keys.principals
        original = keys['mine']
        keys['mine'] = replace(original, collections=('other',))
        self.assertEqual(self.request(query, tag=fewer.headers['etag']).json()['total'], 0)
        self.assertEqual(self.request(cursor).json()['items'], [])
        keys['mine'] = original
        self.now += .5
        expired = self.request(cursor)
        self.assertEqual(expired.json()['total'], fewer.json()['total'] - 1)
        self.publish([self.rows[2]])
        self.request(cursor, status=409)
        changed = self.request(query, tag=fewer.headers['etag'])
        self.assertEqual([row['proxy'] for row in changed.json()['items']], [self.rows[2]['proxy']])

    def test_narrow_scope_and_additional_filters_keep_general_path(self):
        query = dict(self.query, sort='quality')
        with patch.object(api._ExportView, 'throughput_matches', side_effect=AssertionError):
            for filters in (dict(profile_id='other'), dict(collection_id='other'),
                            dict(profile_revision=2), dict(anonymity='elite')):
                self.assertEqual(self.request(dict(query, **filters)).json()['total'], 0)
            narrow = self.request(dict(query, max_age_seconds=0))
            self.assertLess(narrow.json()['total'], len(self.rows) // 8)
            self.assertNotIn('quality', self.server.exports._view()._orders)
            partial = self.request(dict(query, max_latency_ms=1, exclude_hosting=True))
            self.assertTrue(partial.json()['items'])
            for row in partial.json()['items']:
                self.assertLessEqual(row['latency_ms'], 1)
                self.assertFalse(row['hosting'])
