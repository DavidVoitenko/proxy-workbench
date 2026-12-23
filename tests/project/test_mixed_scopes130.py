"""Loopback mixed profile queries with a scope that changes between pages."""
from dataclasses import replace
import unittest

from tests.web.api import test_fast_result_api as fast


class MixedScopes(unittest.TestCase):
    setUp = fast.FastResultApi.setUp
    publish = fast.FastResultApi.publish
    get = fast.FastResultApi.get

    def test_partial_and_full_scopes_match_hand_filtered_pages(self):
        rows = [fast.record(i, collection_id='other' if i % 3 == 0 else 'mine',
                            profile_id='backup' if i % 5 == 0 else 'primary',
                            profile_revision=2 if i % 7 == 0 else 1,
                            anonymity={'level': 'anonymous' if i % 4 else 'transparent'},
                            checked_at=self.now - i % 13, valid_until=self.now + (1 if i == 1 else 600))
                for i in range(160)]
        self.publish(rows)
        query = dict(sort='quality', limit=7, profile_id='primary', profile_revision=1,
                     anonymity='anonymous', max_age_seconds=8, max_latency_ms=25)
        keys = self.server.control_api.keys.principals
        original = keys['both']
        for delta in (0, 0.25, 0.75):
            self.now += delta
            visible = self.get(key='reader', sort='quality', limit=1000)['items']
            matching = [r for r in visible if r['profile_id'] == 'primary' and r['profile_revision'] == 1
                        and r['anonymity'] == 'anonymous' and r['age_seconds'] <= 8
                        and r['latency_ms'] is not None and r['latency_ms'] <= 25]
            first = self.get(key='both', **query)
            self.assertEqual(first['items'], matching[:7])
            self.assertEqual(first['total'], len(matching))
            self.assertTrue(first['next_cursor'])

            keys['both'] = replace(original, collections=('mine',))
            own = [r for r in matching if r['collection_id'] == 'mine']
            second = self.get(key='both', cursor=first['next_cursor'], **query)
            self.assertEqual(second['items'], own[7:14])
            self.assertEqual(second['total'], len(own))
            self.assertEqual(self.get(key='both', collection_id='mine', **query)['total'], len(own))
            self.assertEqual(self.get(key='both', max_age_seconds=8, limit=1000)['total'],
                             sum(r['age_seconds'] <= 8 and r['collection_id'] == 'mine' for r in visible))
            keys['both'] = original

        # No age restriction, including expired and fresh rows.
        all_rows = self.get(key='reader', sort='quality', include_stale=True, limit=1000)['items']
        expected = [r for r in all_rows if r['collection_id'] == 'other' and r['profile_id'] == 'primary']
        actual = self.get(key='other', sort='quality', include_stale=True, profile_id='primary', limit=1000)
        self.assertEqual(actual['items'], expected)
        self.assertEqual(actual['total'], len(expected))
