"""Filtered /v1/results pages over the production loopback server and a synthetic publication."""
from urllib.parse import urlsplit
from unittest.mock import Mock, patch
import unittest

from proxy_workbench.web.api import server as api
from tests.web.api import test_filtered_page_cost as pages
from tests.support.offline_guard import offline_network


def record(index, **changes):
    row = pages.record(index)
    row.update(country=('DE', 'NL', 'DE', 'FR')[index // 4 % 4],
               latency_ms=None if index % 17 == 0 else index % 37, hosting=index % 5 == 0)
    row.update(changes)
    return row


class FastResultApi(unittest.TestCase):
    publish = pages.FilteredPageCostTests.publish
    get = pages.FilteredPageCostTests.get
    walk = pages.FilteredPageCostTests.walk
    assert_pages = pages.FilteredPageCostTests.assert_pages

    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        pages.FilteredPageCostTests.setUp(self)

    def test_single_country_sorts_only_candidates_and_skips_recount_on_deep_speed_pages(self):
        rows = [record(i) for i in range(2400)]
        self.publish(rows)
        query = dict(protocol='http', sort='speed', country='de,DE')
        candidates = [r for r in rows if r['country'] == 'DE' and urlsplit(r['proxy']).scheme == 'http']
        candidates.sort(key=lambda r: (r['latency_ms'] if r['latency_ms'] is not None else float('inf'),
                                       r['proxy']))
        # A speed bound selects a prefix. A new arbitrary bound may reuse the
        # same index but must never add a cached list for that bound.
        key = Mock(wraps=api._SORT_KEYS['speed'])
        with patch.dict(api._SORT_KEYS, speed=key), \
                patch.object(api._LatencyBound, '__iter__', side_effect=AssertionError('linear page scan')):
            for bound in (22, 0, 36, 600000):
                result, touched = self.walk(key='mine', limit=13, max_latency_ms=bound, **query)
                expected = [r['proxy'] for r in candidates
                            if r['latency_ms'] is not None and r['latency_ms'] <= bound]
                self.assert_pages(result, expected, 13)
                self.assertTrue(all(n <= 13 for n in touched[1:]), touched)
                self.assertEqual(key.call_count, len(candidates))
        view = self.server.exports._view()
        self.assertEqual(len(view._latencies), 1)
        self.assertEqual(len(view._orders), 1)
        self.assertEqual(self.get(key='other', max_latency_ms=22, **query)['total'], 0)
        self.assertEqual(self.get(key='mine', profile_id='unrelated', **query)['items'], [])
        self.assertEqual(self.get(key='mine', profile_revision=3, **query)['items'], [])

    def test_scoped_results_follow_clock_age_and_current_generation(self):
        rows = [record(i) for i in range(100)]
        rows[4].update(country='DE', valid_until=self.now + 4)
        generation = self.publish(rows)
        query = dict(country='DE', protocol='http', sort='speed', max_latency_ms=36)
        initial = self.get(key='mine', limit=2, **query)
        self.assertEqual(initial['generation'], generation)
        cursor = initial['next_cursor']
        self.assertTrue(cursor)
        self.now += 4
        current = self.get(key='mine', **query)
        self.assertEqual(current['total'], initial['total'] - 1)
        self.assertNotIn(rows[4]['proxy'], [r['proxy'] for r in current['items']])
        self.assertTrue(all(row['age_seconds'] == 14 for row in current['items']))
        self.assertEqual(self.get(max_age_seconds=13, **query)['total'], 0)
        self.assertEqual(self.get(include_stale=True, **query)['total'], initial['total'])
        self.now -= 4
        self.assertEqual(self.get(max_age_seconds=10, **query)['total'], initial['total'])
        self.publish([record(800, collection_id='other')], collection='other')
        conflict = self.get(key='mine', cursor=cursor, status=409, limit=2, **query)
        self.assertEqual(conflict['error']['code'], 'E_CONFLICT_REVISION')
        self.assertEqual(self.get(key='mine', **query)['total'], 0)
        self.assertEqual(self.get(key='other', **query)['total'], 1)

    def test_combined_filters_keep_published_order_for_ties_and_multiple_countries(self):
        rows = [record(i, score=1) for i in range(340)]
        self.publish(rows)
        for country in ('DE', 'DE,NL'):
            selected = [r for r in rows if r['country'] in country.split(',') and r['proxy'].startswith('http://')
                        and not r['hosting'] and r['speed']['mbps'] >= 4]
            for order in ('quality', 'speed', 'stability', 'bandwidth', 'uptime'):
                with self.subTest(country=country, order=order):
                    result, _ = self.walk(limit=7, key='mine', country=country, protocol='http', sort=order,
                                          min_mbps=4, max_age_seconds=10, exclude_hosting=True)
                    expected = api.sort_rows([pages.PUBLIC_ROW(r, self.now) for r in selected], order)
                    self.assert_pages(result, [r['proxy'] for r in expected], 7)

    def test_api_uses_only_the_verified_publication_even_if_a_different_database_is_present(self):
        generation = self.publish([record(i) for i in range(160)])
        query = dict(protocol='http', sort='speed', country='DE', max_latency_ms=36, limit=3)
        service = self.server.workbench_service
        unrelated = self.exports.parent / 'unrelated.sqlite3'
        unrelated.write_bytes(b'private-unrelated-database')
        with patch.object(service, 'db_path', unrelated), \
                patch.object(service, 'connection', side_effect=AssertionError('unexpected database read')):
            first = self.get(key='mine', **query)
            self.assertTrue(first['next_cursor'])
            self.assertEqual(self.get(key='other', **query)['items'], [])
            ranked = self.exports / 'generations' / generation / 'ranked.json'
            ranked.chmod(0o600)
            ranked.write_text('[]', encoding='utf-8')
            self.assertEqual(self.get(key='mine', **query)['items'], [])
            refused = self.get(key='mine', status=409, cursor=first['next_cursor'], **query)
            self.assertEqual(refused['error']['code'], 'E_CONFLICT_REVISION')
