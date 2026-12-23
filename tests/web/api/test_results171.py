"""Loopback pagination over a country selection smaller than its publication."""
from dataclasses import replace
import unittest
from unittest.mock import patch

from proxy_workbench.web.api import server as api
from proxy_workbench.proxies.checks.geography import geo
from tests.web.api import test_fast_result_api as fast, test_filtered_page_cost as pages


class CountryResultPages(unittest.TestCase):
    setUp = fast.FastResultApi.setUp
    publish = fast.FastResultApi.publish
    get = fast.FastResultApi.get

    def test_only_selected_protocol_and_countries_are_sorted_then_speed_pages_seek(self):
        rows = [fast.record(i) for i in range(1280)]
        self.publish(rows)
        candidates = [pages.PUBLIC_ROW(row, self.now) for row in rows
                      if row['country'] in ('DE', 'NL') and row['proxy'].startswith('http://')]
        expected = [row for row in sorted(candidates, key=api._DEFAULT_SORT_KEYS['speed'])
                    if row['latency_ms'] is not None and row['latency_ms'] <= 25]
        query = dict(protocol='http', country='nl,DE,NL', sort='speed', max_latency_ms=25,
                     collection_id='mine', profile_revision=1, limit=7)
        with (patch.object(api, '_MAX_COUNTRY_UNION_ROWS', len(candidates)),
              patch.object(api, 'sort_rows', wraps=api.sort_rows) as ordering,
              patch.object(self.server.workbench_service, 'connection', side_effect=AssertionError),
              patch.object(api._LatencyBound, '__iter__', side_effect=AssertionError('linear seek'))):
            page = self.get(key='mine', **query)
            self.assertGreater(page['total'], 15 * query['limit'])
            actual = list(page['items'])
            while page['next_cursor']:
                pages.TOUCHED.clear()
                page = self.get(key='mine', cursor=page['next_cursor'], **query)
                self.assertLessEqual(len(pages.TOUCHED), len(page['items']) + 1)
                self.assertEqual(page['total'], len(expected))
                actual.extend(page['items'])
            self.assertEqual(actual, expected)
            self.assertEqual(ordering.call_count, 1)
            self.assertEqual(len(ordering.call_args.args[0]), len(candidates))
            self.assertNotIn('speed', self.server.exports._view()._orders)

    def test_latency_throughput_clock_and_access_are_independent(self):
        rows = [fast.record(i, checked_at=self.now - i % 16) for i in range(400)]
        rows[1]['valid_until'] = self.now + 1
        self.publish(rows)
        query = dict(country='DE,NL', max_latency_ms=25, limit=7, sort='quality')

        def compare(**extra):
            headers = {'Authorization': 'Bearer mine'}
            params = dict(query, **extra)
            actual = self.client.get('/v1/results', params=params, headers=headers)
            self.assertEqual(actual.status_code, 200)
            with patch.object(api.WorkbenchService, '_latency_bound', return_value=None):
                control = self.client.get('/v1/results', params=params, headers=headers)
            self.assertEqual(actual.content, control.content)
            self.assertEqual(actual.headers['etag'], control.headers['etag'])
            return actual.json()

        first = compare()
        self.assertTrue(first['next_cursor'])
        view = self.server.exports._view()
        self.assertIsNone(view._measurements[1][1])
        compare(max_latency_ms=0)
        compare(min_mbps=4, max_age_seconds=8, exclude_hosting=True)
        self.assertIsNotNone(view._measurements[1][1])
        self.assertEqual(compare(), first)
        compare(min_mbps=4)
        compare(country='NL,FR')
        self.assertEqual(compare(), first)
        keys = self.server.control_api.keys.principals
        original = keys['mine']
        keys['mine'] = replace(original, collections=('other',))
        denied = compare(cursor=first['next_cursor'])
        self.assertEqual((denied['items'], denied['total'], denied['next_cursor']), ([], 0, None))
        keys['mine'] = original
        before = compare(max_age_seconds=8)
        self.now += .25
        self.assertLess(compare(max_age_seconds=8)['total'], before['total'])
        self.now += .75
        self.assertEqual(compare()['total'], first['total'] - 1)
        self.assertIsNot(view, self.server.exports._view())

    def test_single_country_groups_reuse_only_normalized_codes(self):
        rows = tuple({'country': code} for code in (' de ', *(['DE'] * 99), 'NL', 'NL', ['DE'], None))
        view = api._ExportView(rows, rows, {'reader_state': 'ok'}, 0, 100)
        with patch.object(geo, 'normalize_code', wraps=geo.normalize_code) as normalize:
            self.assertEqual(view.by_country(rows, ('DE',)), rows[:100])
            self.assertEqual(view.by_country(rows, ('NL',)), rows[100:102])
            self.assertLess(normalize.call_count, 10)

    def test_invalid_key_outside_the_selection_preserves_the_original_full_sort(self):
        rows = tuple(dict(proxy=str(i), latency_ms=value, reliability=1.0,
                          country='FR' if i == 2 else 'DE')
                     for i, value in enumerate((1.0, 3.0, float('nan'), 2.0)))
        countries = ('DE', 'NL')
        view = api._ExportView(rows, rows, {'reader_state': 'ok'}, 0, 100)
        with patch.object(api, '_MAX_COUNTRY_UNION_ROWS', 3):
            selected = view.country_union('speed', None, countries)
            expected = [r for r in api.sort_rows(rows, 'speed') if r['country'] == 'DE']
            self.assertEqual(list(selected), expected)
            for minimum in (None, 1):
                query = dict(sort='speed', max_latency_ms=2, min_mbps=minimum)
                self.assertIsNone(api.WorkbenchService._latency_bound(view, selected, query, None, countries))
