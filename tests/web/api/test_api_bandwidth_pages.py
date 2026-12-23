"""Loopback HTTP parity and work per page for throughput filters."""
from unittest.mock import patch
import unittest

from proxy_workbench.web.api import server as api
from tests.web.api import test_fast_result_api as fast, test_filtered_page_cost as pages


class BandwidthPages(unittest.TestCase):
    setUp = fast.FastResultApi.setUp
    publish = fast.FastResultApi.publish
    get = fast.FastResultApi.get

    def _fixture(self):
        self.publish([fast.record(i, speed={'mbps': None if i % 23 == 0 else (i % 31) / 2})
                      for i in range(960)])

    def test_bounds_and_hosting_change_without_reusing_filtered_results(self):
        self._fixture()
        for sort in ('bandwidth', 'speed', 'quality', 'recommended'):
            for omit in (False, True, False):
                query = dict(protocol='http', sort=sort, limit=7, min_mbps=1, country='NL,DE',
                             exclude_hosting=omit)
                with self.subTest(**query):
                    first = self.get(key='mine', **query)
                    self.assertIsNotNone(first['next_cursor'])
                    view = self.server.exports._view()
                    cache = view._measurements
                    self.assertIsNotNone(cache)
                    for args in (query, dict(query, cursor=first['next_cursor']),
                                 dict(query, min_mbps=4.5, max_latency_ms=25),
                                 dict(query, max_latency_ms=0), dict(query, min_mbps=15),
                                 dict(query, min_mbps=16)):
                        headers = {'Authorization': 'Bearer mine'}
                        pages.TOUCHED.clear()
                        response = self.client.get('/v1/results', params=args, headers=headers)
                        self.assertEqual(response.status_code, 200)
                        self.assertLessEqual(len(pages.TOUCHED), len(response.json()['items']))
                        self.assertIs(view._measurements, cache)
                        with patch.object(api.WorkbenchService, '_latency_bound', return_value=None):
                            expected = self.client.get('/v1/results', params=args, headers=headers)
                        self.assertEqual(response.content, expected.content)
                        self.assertEqual(response.headers['etag'], expected.headers['etag'])

    def test_bandwidth_sorted_deep_page_uses_prefix_and_rechecks_access(self):
        self._fixture()
        query = dict(sort='bandwidth', min_mbps=7.5, limit=73)
        first = self.get(key='mine', **query)
        self.assertGreater(first['total'], 3 * query['limit'])
        with patch.object(api, 'compress', side_effect=AssertionError('scanned throughput column')), \
                patch.object(api.WorkbenchService, '_filter_rows', side_effect=AssertionError('filtered all rows')):
            cursor = first['next_cursor']
            rows = list(first['items'])
            while cursor:
                page = self.get(key='mine', cursor=cursor, **query)
                rows.extend(page['items'])
                cursor = page['next_cursor']
            self.assertEqual(len(rows), first['total'])
            self.assertGreaterEqual(rows[-1]['mbps'], query['min_mbps'])
        self.assertEqual(self.get(key='other', **query)['total'], 0)
        self.assertEqual(self.get(key='mine', profile_id='other', **query)['total'], 0)
        self.now += 3601
        self.assertEqual(self.get(key='mine', **query)['total'], 0)

    def test_protocol_filters_before_sort_only_on_validated_publications(self):
        rows = [pages.PUBLIC_ROW(fast.record(i), self.now) for i in range(120)]
        rows[0]['country'] = ' de '
        rows[4]['country'] = ['NL']
        for state in ('ok', 'legacy'):
            with self.subTest(state=state):
                view = api._ExportView(rows, rows, {'reader_state': state}, 0, self.now + 1)
                expected = [r for r in api.sort_rows(rows, 'speed') if r['protocol'] == 'http']
                self.assertEqual(list(view.by_protocol('speed', 'http')), expected)
                self.assertEqual('speed' in view._orders, state == 'legacy')
                self.assertEqual(view.by_country(rows[:8], ('NL', 'DE')),
                                 [r for r in rows[:8] if r is not rows[4]])
                complete = view.ordered('quality')
                with patch.object(api, 'sort_rows', side_effect=AssertionError('repeated full sort')):
                    self.assertEqual(list(view.by_protocol('quality', 'http')),
                                     [r for r in complete if r['protocol'] == 'http'])
