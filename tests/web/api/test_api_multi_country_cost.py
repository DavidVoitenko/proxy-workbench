"""Loopback /v1/results pages with several country codes in one filter."""
from dataclasses import replace
import json
import unittest
from unittest.mock import patch

from proxy_workbench.web.api import server as api
from tests.web.api import test_fast_result_api as fast, test_filtered_page_cost as pages


class MultiCountryPages(unittest.TestCase):
    setUp = fast.FastResultApi.setUp
    publish = pages.FilteredPageCostTests.publish
    get = pages.FilteredPageCostTests.get
    walk = pages.FilteredPageCostTests.walk
    assert_pages = pages.FilteredPageCostTests.assert_pages

    def test_deep_cursors_do_not_rescan_the_generation_or_retain_each_combination(self):
        rows = [fast.record(i) for i in range(1600)]
        self.publish(rows)
        query = dict(country='NL,de,NL', sort='quality', protocol='http')
        result, touched = self.walk(key='mine', limit=7, **query)
        expected = [pages.PUBLIC_ROW(r, self.now) for r in rows
                    if r['country'] in ('DE', 'NL') and r['proxy'].startswith('http://')]
        self.assert_pages(result, [r['proxy'] for r in api.sort_rows(expected, 'quality')], 7)
        self.assertGreater(len(result), 40)
        self.assertTrue(all(n <= 7 for n in touched[1:]), touched)
        view = self.server.exports._view()
        with patch.object(view, 'by_country', side_effect=AssertionError('repeated country scan')):
            again = self.get(country='DE,NL', protocol='http', sort='quality', limit=7)
            self.assertEqual(again['items'], result[0]['items'])
        # An index hit cannot weaken the API's binding to the original query.
        conflict = self.get(status=409, cursor=result[0]['next_cursor'], country='FR,NL',
                            protocol='http', sort='quality')
        self.assertEqual(conflict['error']['code'], 'E_CONFLICT_REVISION')
        for country in ('DE,FR', 'DE,JP', 'NL,FR,JP', 'DE,NL,FR', 'AA,ZZ'):
            self.get(country=country, sort='speed', max_latency_ms=25, limit=1)
        self.assertEqual((len(view._orders), len(view._latencies)), (0, 0))
        empty = self.get(country='ZZ,AA,ZZ', sort='speed')
        self.assertEqual((empty['items'], empty['total'], empty['next_cursor']), ([], 0, None))
        late = self.get(key='mine', cursor=result[-2]['next_cursor'], limit=7, **query)
        self.assertEqual(late, result[-1])

    def test_warm_order_never_reuses_permissions_age_or_expired_membership(self):
        rows = [fast.record(i) for i in range(200)]
        rows[0]['valid_until'] = self.now + 3
        self.publish(rows)
        query = dict(country='NL,DE', sort='quality', limit=4)
        initial = self.get(key='mine', **query)
        self.assertTrue(initial['next_cursor'])
        self.assertEqual(self.get(key='other', **query)['total'], 0)
        keys = self.server.control_api.keys.principals
        keys['mine'] = replace(keys['mine'], revoked_at=self.now)
        denied = self.get(key='mine', status=401, cursor=initial['next_cursor'], **query)
        self.assertEqual(denied['error']['code'], 'E_AUTH_REVOKED')
        self.assertEqual(self.get(key='both', max_age_seconds=10, **query)['total'], initial['total'])
        self.now += .5
        self.assertEqual(self.get(max_age_seconds=10, **query)['total'], 0)
        self.now += 2.5
        after = self.get(key='both', **query)
        self.assertEqual(after['total'], initial['total'] - 1)
        self.assertTrue(all(item['age_seconds'] == 13 for item in after['items']))
        self.assertEqual(self.get(include_stale=True, **query)['total'], initial['total'])
        self.now -= 3
        self.assertEqual(self.get(key='both', **query), initial)
        self.publish([fast.record(400)])
        self.get(key='both', status=409, cursor=initial['next_cursor'], **query)

    def test_oversized_matches_use_the_same_order_and_do_not_expand_the_budget(self):
        rows = [fast.record(i) for i in range(240)]
        self.publish(rows)
        with patch.object(api, '_MAX_COUNTRY_UNION_ROWS', 16):
            small = self.get(country='NL,JP', sort='speed', protocol='socks5')
            self.assertEqual(small['total'], 15)
            view = self.server.exports._view()
            cached = view._country_union
            self.assertEqual(len(cached[1]), 15)
            result, _ = self.walk(country='DE,NL', sort='speed', limit=11)
            expected = [pages.PUBLIC_ROW(r, self.now) for r in rows if r['country'] in ('DE', 'NL')]
            self.assert_pages(result, [r['proxy'] for r in api.sort_rows(expected, 'speed')], 11)
            self.assertIs(view._country_union, cached)

    def test_legacy_mixed_scope_keeps_publication_order_and_guards_every_row(self):
        self.exports.mkdir(parents=True, exist_ok=True)
        rows = [fast.record(i, collection_id='mine' if i % 3 else 'other') for i in range(60)]
        rows[0]['collection_id'] = ['mine']
        (self.exports / 'ranked.json').write_text(json.dumps(rows), encoding='utf-8')
        for key in ('mine', 'other'):
            result, _ = self.walk(key=key, country='DE,NL,DE', limit=3)
            expected = [r['proxy'] for r in rows if r['collection_id'] == key and r['country'] in ('DE', 'NL')]
            self.assert_pages(result, expected, 3)
        self.assertIsNone(self.server.exports._view()._country_union)
