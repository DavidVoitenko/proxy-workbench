"""Fresh numeric indexes shared across scopes must never select or count for a key."""
from dataclasses import replace
import unittest
from unittest.mock import patch

from proxy_workbench.web.api import server as api
from tests.web.api import test_fast_result_api as fast, test_filtered_page_cost as pages


class ScopedAgeResults(unittest.TestCase):
    setUp = fast.FastResultApi.setUp
    publish = fast.FastResultApi.publish
    get = fast.FastResultApi.get

    def compare(self, key, query, *, max_reads=None):
        headers = {'Authorization': 'Bearer ' + key}
        pages.TOUCHED.clear()
        actual = self.client.get('/v1/results', params=query, headers=headers)
        self.assertEqual(actual.status_code, 200, actual.text[:300])
        if max_reads is not None:
            self.assertLessEqual(len(pages.TOUCHED), max_reads)
        with patch.object(api.WorkbenchService, '_latency_bound', return_value=None):
            reference = self.client.get('/v1/results', params=query, headers=headers)
        self.assertEqual(actual.content, reference.content)
        self.assertEqual(actual.headers['etag'], reference.headers['etag'])
        return actual.json()

    def test_numeric_survivors_are_guarded_before_totals_and_cursor_slicing(self):
        rows = [fast.record(i, country='DE', checked_at=self.now - i % 40,
                            collection_id='mine' if i % 2 else 'other',
                            latency_ms=20 if i % 5 else 80, speed={'mbps': 5},
                            profile_id='active' if i % 7 else 'backup',
                            anonymity={'level': 'anonymous'}) for i in range(600)]
        rows[1]['valid_until'] = self.now + 1
        self.publish(rows)
        query = dict(sort='quality', limit=7, country='DE,NL', max_age_seconds=9,
                     max_latency_ms=25, min_mbps=4, profile_id='active', profile_revision=1,
                     anonymity='anonymous')
        candidates = [r for r in rows if self.now - r['checked_at'] <= 9 and r['latency_ms'] <= 25]
        first = self.compare('mine', query)
        self.assertTrue(first['next_cursor'])
        view = self.server.exports._view()
        self.assertIsNotNone(view._checked_at)
        self.assertIsNotNone(view._measurements)
        keys = self.server.control_api.keys.principals
        keys['other'] = replace(keys['other'], kind='subscription')
        for key in ('other', 'mine'):
            expected = [r for r in candidates if r['collection_id'] == key and r['profile_id'] == 'active']
            result = self.compare(key, dict(query, cursor=first['next_cursor']), max_reads=len(candidates))
            self.assertEqual(result['total'], len(expected))
            self.assertEqual({r['collection_id'] for r in result['items']}, {key})
        for key in ('other', 'mine'):
            self.compare(key, dict(query, collection_id=key, sort='speed'))
        self.compare('both', query)
        self.now += 0.25
        changed = self.compare('mine', query)
        self.assertLess(changed['total'], first['total'])
        self.now += 0.75
        expired = self.compare('mine', query)
        self.assertEqual(expired['total'], changed['total'] - 1)
        self.assertIsNot(self.server.exports._view(), view)
        self.publish([fast.record(99, collection_id='other')], collection='other')
        stale = self.get(key='mine', cursor=first['next_cursor'], status=409, **query)
        self.assertEqual(stale['error']['code'], 'E_CONFLICT_REVISION')

    def test_age_includes_all_or_none_and_oversized_fallback_rechecks_access(self):
        self.publish([fast.record(i, collection_id='mine' if i % 2 else 'other',
                                  checked_at=self.now - (1 if i % 2 else 4)) for i in range(60)])
        for age, expected in ((0, 0), (1, 30), (10, 30)):
            query = dict(sort='speed', max_age_seconds=age, limit=3)
            self.assertEqual(self.compare('mine', query)['total'], expected)
            self.assertEqual(self.compare('other', query)['total'], 30 if age >= 4 else 0)
        with patch.object(api, '_MAX_CHECKED_AT_ROWS', 10):
            page = self.compare('other', dict(sort='quality', max_age_seconds=4, limit=3))
            self.assertEqual(page['total'], 30)
            self.assertEqual({r['collection_id'] for r in page['items']}, {'other'})
