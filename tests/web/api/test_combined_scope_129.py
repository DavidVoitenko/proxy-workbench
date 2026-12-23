"""Loopback parity of age columns with verified, uniform results filters."""
from dataclasses import replace
import unittest
from unittest.mock import patch

from proxy_workbench.web.api import server as api
from tests.web.api import test_fast_result_api as fast, test_filtered_page_cost as pages
from tests.support import web_support as ws


class CombinedScope(unittest.TestCase):
    setUp = fast.FastResultApi.setUp
    publish = fast.FastResultApi.publish
    get = fast.FastResultApi.get

    def compare(self, query, *, warm=False):
        headers = {'Authorization': 'Bearer mine'}
        pages.TOUCHED.clear()
        actual = self.client.get('/v1/results', params=query, headers=headers)
        self.assertEqual(actual.status_code, 200, actual.text[:250])
        body = actual.json()
        if warm:
            self.assertLessEqual(len(pages.TOUCHED), len(body['items']) + 1)
        with patch.object(api.WorkbenchService, '_latency_bound', return_value=None):
            reference = self.client.get('/v1/results', params=query, headers=headers)
        self.assertEqual(actual.content, reference.content)
        self.assertEqual(actual.headers['etag'], reference.headers['etag'])
        return body

    def test_age_and_ttl_edges_and_scope_changes_between_pages(self):
        rows = [fast.record(i, checked_at=self.now - (20 if i % 3 == 0 else 5),
                            anonymity={'level': 'anonymous'}, latency_ms=8, hosting=False,
                            speed={'mbps': 5}) for i in range(320)]
        rows[0].update(checked_at=self.now - 9.5)
        rows[4].update(valid_until=self.now + 1)
        self.publish(rows)
        query = dict(protocol='http', country='NL,DE', sort='speed', limit=4, max_age_seconds=10,
                     profile_id=ws.profile_id(), profile_revision=1, anonymity='transparent',
                     min_mbps=4, max_latency_ms=8, exclude_hosting=True)
        first = self.compare(query)
        self.assertTrue(first['next_cursor'])
        view = self.server.exports._view()
        self.assertIsNotNone(view._checked_at)
        self.assertIsNotNone(view._measurements)
        following = dict(query, cursor=first['next_cursor'])
        self.compare(following, warm=True)
        self.compare(dict(query, collection_id='mine', country='DE'))
        self.compare(dict(query, collection_id='mine', country='DE'), warm=True)
        self.assertEqual(self.compare(dict(query, profile_revision=2))['total'], 0)
        self.assertEqual(self.compare(dict(query, anonymity='elite'))['total'], 0)

        self.now += 0.5
        self.assertEqual(self.compare(query)['total'], first['total'])
        self.now += 0.25
        self.assertEqual(self.compare(query, warm=True)['total'], first['total'] - 1)
        self.now += 0.25
        self.assertEqual(self.compare(query)['total'], first['total'] - 2)
        self.assertIsNot(self.server.exports._view(), view)

        keys = self.server.control_api.keys.principals
        original = keys['mine']
        keys['mine'] = replace(original, collections=('other',))
        denied = self.compare(following)
        self.assertEqual((denied['items'], denied['total'], denied['next_cursor']), ([], 0, None))
        keys['mine'] = original
        self.assertTrue(self.compare(following)['items'])
        keys['mine'] = replace(original, revoked_at=self.now)
        self.assertEqual(self.get(key='mine', status=401, **following)['error']['code'], 'E_AUTH_REVOKED')

    def test_mixed_profiles_never_share_a_filtered_subset(self):
        rows = [fast.record(i, checked_at=self.now - (i % 15), profile_revision=1 + (i % 3 == 0))
                for i in range(120)]
        self.publish(rows)
        query = dict(country='DE', max_age_seconds=10, sort='quality', limit=5)
        total = self.compare(query)['total']
        one = self.compare(dict(query, profile_revision=1))['total']
        two = self.compare(dict(query, profile_revision=2))['total']
        self.assertTrue(one and two)
        self.assertEqual(one + two, total)
        self.assertEqual(self.compare(query)['total'], total)
