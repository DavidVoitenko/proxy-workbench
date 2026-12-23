"""Loopback parity and work per page of a broad /v1/results query."""
from dataclasses import replace
import unittest
from unittest.mock import patch

from proxy_workbench.web.api import server as api
from tests.web.api import test_fast_result_api as fast, test_filtered_page_cost as pages, test_results177 as results


class TimedPages(unittest.TestCase):
    publish = fast.FastResultApi.publish
    request = results.RankedResults.request

    def setUp(self):
        fast.FastResultApi.setUp(self)
        self.enterContext(patch.object(api, '_MAX_CHECKED_AT_ROWS', 64))
        self.enterContext(patch.object(api, '_MAX_MEASUREMENT_ROWS', 64))
        self.rows = [fast.record(i, country='NL', checked_at=self.now - 2 * (i % 7),
                                 score=i % 5, speed={'mbps': None if i % 31 == 0 else 2 * (i % 8)})
                     for i in range(512)]
        # The HTTP partition already follows the quality order, including ties.
        for row in self.rows[::4]:
            row.update(score=1, latency_ms=3)
        self.rows[2]['valid_until'] = self.now + 2
        self.publish(self.rows)
        self.query = dict(sort='speed', min_mbps=4, max_age_seconds=11, limit=17, include_age=False)

    def compare(self, query, *, warm=False, tag=None):
        pages.TOUCHED.clear()
        actual = self.request(query, tag=tag)
        if warm:
            self.assertLessEqual(len(pages.TOUCHED), len(actual.json()['items']) + 1)
        exports = self.server.exports
        view = exports._view()
        reference = api._ExportView(view.rows, view.fresh, view.status, view.since, view.until)
        with patch.object(exports, '_view', return_value=reference), \
                patch.object(reference, 'large_candidates', return_value=None):
            full = self.request(query)
        self.assertEqual(actual.content, full.content)
        self.assertEqual(actual.headers['etag'], full.headers['etag'])
        return actual

    def test_follow_every_cursor_without_recounting_or_freezing_displayed_age(self):
        for params in (self.query, dict(self.query, sort='quality', protocol='http', country='NL')):
            page = self.compare(params)
            tag = page.headers['etag']
            self.now += .125
            self.request(params, tag=tag, status=304)
            self.compare(dict(params, min_mbps=3), warm=True)
            timed = dict(params, include_age=True)
            before = self.compare(timed, warm=True)
            self.now += .125
            self.compare(timed, warm=True, tag=before.headers['etag'])
            seen = []
            while True:
                seen.extend(item['proxy'] for item in page.json()['items'])
                cursor = page.json()['next_cursor']
                if not cursor:
                    break
                page = self.compare(dict(params, cursor=cursor), warm=True)
            self.assertEqual(len(set(seen)), page.json()['total'])

    def test_cross_both_age_and_throughput_boundaries_and_expire(self):
        query = self.query
        first = self.compare(query)
        same = self.compare(dict(query, max_age_seconds=10), warm=True)
        self.assertEqual(same.json()['total'], first.json()['total'])
        for changes in (dict(max_age_seconds=12), dict(min_mbps=2), dict(min_mbps=5),
                        dict(max_latency_ms=7), dict(exclude_hosting=True), dict(profile_id='other')):
            self.compare(dict(query, **changes))
        self.compare(query)
        self.now += 1
        self.compare(query, warm=True)
        self.now += .25
        fewer = self.compare(query, tag=first.headers['etag'])
        self.assertLess(fewer.json()['total'], first.json()['total'])
        self.compare(query, warm=True)
        self.now += .75
        expired = self.compare(query)
        self.assertEqual(expired.json()['total'], fewer.json()['total'] - 1)
        self.assertIsNone(self.server.exports._view()._throughput_mask)

    def test_narrow_scope_revocation_and_replacement(self):
        self.rows[3]['collection_id'] = 'other'
        self.publish(self.rows)
        keys = self.server.control_api.keys.principals
        original = keys['mine']
        keys['mine'] = replace(original, collections=('mine', 'other'))
        narrow = self.compare(dict(self.query, min_mbps=14))
        self.assertLess(narrow.json()['total'], len(self.rows) // 8)
        self.assertIsNone(self.server.exports._view()._throughput_mask)
        first = self.compare(self.query)
        cursor = dict(self.query, cursor=first.json()['next_cursor'])
        self.compare(cursor, warm=True)
        keys['mine'] = original
        limited = self.compare(self.query, tag=first.headers['etag'])
        self.assertEqual(limited.json()['total'], first.json()['total'] - 1)
        self.compare(cursor)
        keys['mine'] = replace(original, revoked_at=self.now)
        self.request(cursor, status=401)
        keys['mine'] = original
        self.publish([self.rows[2]])
        self.request(cursor, status=409)
        self.assertEqual(self.compare(self.query, tag=first.headers['etag']).json()['total'], 1)
