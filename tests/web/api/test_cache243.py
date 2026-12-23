"""Cursor walks through a publication with mixed freshness, via loopback."""
from dataclasses import replace
import unittest
from unittest.mock import patch

from proxy_workbench.web.api import server as api
from tests.web.api import test_fast_result_api as fast, test_filtered_page_cost as pages, test_results177 as ranked


class HistoryPages(unittest.TestCase):
    setUp = fast.FastResultApi.setUp
    publish = fast.FastResultApi.publish
    request = ranked.RankedResults.request
    get = fast.FastResultApi.get
    walk = fast.FastResultApi.walk
    assert_pages = fast.FastResultApi.assert_pages

    def test_cursor_walk_reuses_order_only_for_the_same_partition(self):
        rows = [fast.record(i, checked_at=self.now + 4 if i % 7 == 0 else self.now - 10,
                            valid_until=self.now - 1 if i % 3 == 0 and i % 7 else self.now + 90)
                for i in range(800)]
        self.publish(rows)
        public = [pages.PUBLIC_ROW(r, self.now) for r in rows]
        for order, protocol, stale, unknown in (
                ('speed', 'http', True, False), ('speed', 'http', False, True),
                ('speed', 'socks5', False, True), ('quality', 'socks5', False, True),
                ('quality', 'socks5', True, True), ('recommended', 'all', True, True)):
            wanted = [r for r in public if r['freshness'] == 'fresh'
                      or (stale and r['freshness'] == 'expired') or (unknown and r['freshness'] == 'unknown')]
            expected = [r['proxy'] for r in api.sort_rows(wanted, order)
                        if protocol == 'all' or r['protocol'] == protocol]
            replies, reads = self.walk(key='mine', limit=17, sort=order, protocol=protocol,
                                       include_stale=stale, include_unknown=unknown)
            self.assert_pages(replies, expected, 17)
            self.assertGreater(len(reads), 5)
            self.assertTrue(all(count <= 17 for count in reads[1:]), reads)

    def test_grants_age_expiry_rollback_and_replacement_are_live(self):
        rows = [fast.record(i, collection_id='mine' if i % 3 else 'other') for i in range(160)]
        rows[4].update(valid_until=self.now + 2, latency_ms=0)
        self.publish(rows)
        query = dict(include_stale=True, sort='speed', protocol='http', limit=6, include_age=False)
        first = self.request(query, 'both')
        next_page = dict(query, cursor=first.json()['next_cursor'])
        page = self.request(next_page, 'both')
        tag = page.headers['etag']
        self.request(next_page, 'both', tag, 304)
        keys = self.server.control_api.keys.principals
        keys['both'] = replace(keys['both'], collections=('other',))
        limited = self.request(next_page, 'both', tag).json()
        self.assertLess(limited['total'], page.json()['total'])
        self.assertTrue(limited['items'])
        self.assertTrue(all(r['collection_id'] == 'other' for r in limited['items']))
        bounded = dict(query, max_age_seconds=10)
        self.assertGreater(self.request(bounded).json()['total'], 0)
        self.now += 1
        self.assertEqual(self.request(bounded).json()['total'], 0)
        before = self.request(query)
        self.assertEqual(before.json()['items'][0]['freshness'], 'fresh')
        self.now += 1
        after = self.request(query, tag=before.headers['etag'])
        self.assertEqual(after.json()['items'][0]['freshness'], 'expired')
        self.assertEqual(after.json()['total'], before.json()['total'])
        self.now -= 2
        self.assertEqual(self.request(query).content, before.content)
        self.publish([fast.record(1000)])
        self.request(next_page, status=409)
        self.assertEqual(self.request(query).json()['total'], 1)

    def test_compound_filters_are_reapplied_to_the_shared_order(self):
        rows = [fast.record(i, valid_until=self.now + 30 if i % 3 else self.now - 1)
                for i in range(640)]
        self.publish(rows)
        query = dict(include_stale=True, sort='bandwidth', protocol='socks5', limit=1000)
        initial = self.request(query).json()['items']
        with patch.object(api, 'sort_rows', side_effect=AssertionError('repeated sort')):
            for country, latency, mbps in (('DE', 25, 3), ('NL', 15, 5), ('FR', 30, 2)):
                result = self.request(dict(query, country=country, max_latency_ms=latency, min_mbps=mbps)).json()
                wanted = [r for r in initial if r['country'] == country and r['mbps'] >= mbps
                          and r['latency_ms'] is not None and r['latency_ms'] <= latency]
                self.assertTrue(wanted)
                self.assertEqual(result['items'], wanted)
                self.assertEqual(result['total'], len(wanted))

    def test_oversized_selection_leaves_previous_order_intact(self):
        self.publish([fast.record(i) for i in range(80)])
        query = dict(include_unknown=True, sort='quality', limit=80)
        with patch.object(api, '_MAX_HISTORY_ROWS', 20):
            matching = self.request(dict(query, protocol='http')).json()
            view = self.server.exports._view()
            retained = view._history_order
            self.assertIsNotNone(retained)
            all_rows = self.request(query).json()
            self.assertIs(view._history_order, retained)
            self.assertEqual(matching['items'], [r for r in all_rows['items'] if r['protocol'] == 'http'])
