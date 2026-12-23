"""Deep cursor walks over warm combined indexes use the caller's current scope."""
from dataclasses import replace
import unittest
from unittest.mock import patch

from proxy_workbench.web.api import server as api
from tests.web.api import test_fast_result_api as fast, test_filtered_page_cost as pages


class RankedResults(unittest.TestCase):
    setUp = fast.FastResultApi.setUp
    publish = fast.FastResultApi.publish

    def request(self, query, key='mine', tag=None, status=200):
        headers = {'Authorization': 'Bearer ' + key}
        if tag:
            headers['If-None-Match'] = tag
        reply = self.client.get('/v1/results', headers=headers, params=query)
        self.assertEqual(reply.status_code, status, reply.text[:200])
        return reply

    def compare(self, query, key='mine', *, warm=False):
        pages.TOUCHED.clear()
        actual = self.request(query, key)
        if warm:
            self.assertLessEqual(len(pages.TOUCHED), len(actual.json()['items']) + 1)
        with patch.object(api.WorkbenchService, '_latency_bound', return_value=None):
            reference = self.request(query, key)
        self.assertEqual(actual.content, reference.content)
        self.assertEqual(actual.headers['etag'], reference.headers['etag'])
        return actual

    def test_deep_pages_changed_limits_permissions_and_clock(self):
        rows = [fast.record(i, collection_id=('mine', 'other', 'third')[i % 3],
                            profile_id='active' if i % 11 else 'archive',
                            profile_revision=1 if i % 13 else 2,
                            anonymity={'level': 'anonymous' if i % 19 else 'transparent'},
                            checked_at=self.now - i % 43, speed={'mbps': i % 17 if i % 23 else None})
                for i in range(6500)]
        rows[9]['valid_until'] = self.now + 1
        self.publish(rows)
        query = dict(sort='quality', limit=61, country='DE,NL', max_latency_ms=35, min_mbps=2,
                     max_age_seconds=40, profile_id='active', profile_revision=1, anonymity='anonymous',
                     include_age=False, exclude_hosting=True)
        page = self.compare(query, 'both')
        view = self.server.exports._view()
        self.assertIsNone(view._ranks)
        self.compare(query)
        ranks = view._ranks
        self.assertIsNotNone(ranks)
        count = 0
        with patch.object(api, '_AgeBound', side_effect=AssertionError('rescanned columns')):
            while True:
                count += len(page.json()['items'])
                cursor = page.json()['next_cursor']
                if not cursor:
                    break
                deep = dict(query, cursor=cursor)
                page = self.compare(deep, 'both', warm=True)
        self.assertGreater(count, 10 * query['limit'])
        self.assertEqual(page.json()['total'], count)
        tag = page.headers['etag']
        self.request(deep, 'both', tag, 304)
        keys = self.server.control_api.keys.principals
        original = keys['both']
        keys['both'] = replace(original, collections=('other',))
        denied = self.request(deep, 'both', tag)
        self.assertEqual(denied.json()['items'], [])
        self.assertLess(denied.json()['total'], count)
        self.compare(deep, 'both', warm=True)
        keys['both'] = replace(original, revoked_at=self.now)
        self.request(deep, 'both', tag, 401)
        keys['both'] = original
        before = self.compare(query, warm=True)
        self.now += .125
        changed = self.request(query, tag=before.headers['etag'])
        self.assertLess(changed.json()['total'], before.json()['total'])
        for bounds in (dict(max_age_seconds=50, max_latency_ms=20, min_mbps=12),
                       dict(max_age_seconds=2, max_latency_ms=0, min_mbps=3),
                       dict(profile_id='archive', profile_revision=2), dict(collection_id='other'), {}):
            self.compare(dict(query, **bounds), warm=True)
        self.assertIs(view._ranks, ranks)
        self.now += .875
        self.compare(query)
        self.assertIsNot(view, self.server.exports._view())

    def test_changed_orders_and_group_budget(self):
        self.publish([fast.record(i, collection_id='mine' if i % 3 else 'other',
                                  checked_at=self.now - i % 17) for i in range(600)])
        query = dict(max_age_seconds=12, max_latency_ms=30, min_mbps=2, limit=7)
        with patch.object(api, '_MIN_RANK_ROWS', 30):
            for sort, exclude in (('speed', False), ('bandwidth', False), ('bandwidth', True)):
                params = dict(query, sort=sort, exclude_hosting=exclude)
                for key in ('mine', 'reader', 'other', 'both'):
                    self.compare(params, key)
                self.compare(params, warm=True)
            with patch.object(api, '_MAX_SCOPE_GROUPS', 1):
                self.compare(query)
                self.compare(query)
                self.assertEqual(self.server.exports._view()._scope_groups, ())
            with patch.object(api, '_MAX_MEASUREMENT_ROWS', 50):
                self.compare(dict(query, sort='quality'))
                self.compare(dict(query, sort='quality'))
                self.assertIsNone(self.server.exports._view()._ranks)
