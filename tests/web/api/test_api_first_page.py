"""Parity, invalid-data, and cache-boundary tests for cold first-page ``/v1/results`` optimization."""
import math
import unittest
from unittest.mock import patch

from proxy_workbench.web.api import server as api
from tests.web.api import test_fast_result_api as fast, test_filtered_page_cost as pages


class FirstPageParityTests(unittest.TestCase):
    setUp = fast.FastResultApi.setUp
    publish = pages.FilteredPageCostTests.publish
    get = pages.FilteredPageCostTests.get
    walk = pages.FilteredPageCostTests.walk

    def _reset_view_caches(self):
        with self.server.exports.lock:
            view = self.server.exports._cached
            fresh = api._ExportView(view.rows, view.fresh, view.status, view.since, view.until)
            self.server.exports._cached = fresh
            return fresh

    def test_24_query_variants_cold_and_warm_match_general_filter_bytes_and_etag(self):
        rows = [fast.record(i, checked_at=self.now - (i % 45),
                            latency_ms=None if i % 17 == 0 else (i * 19) % 50,
                            speed={'mbps': None if i % 13 == 0 else float((i * 3) % 12)})
                for i in range(480)]
        self.publish(rows)
        self.get(key='mine', limit=1)
        headers = {'Authorization': 'Bearer mine'}
        for sort in ('speed', 'quality', 'bandwidth'):
            for country in (None, 'NL,DE'):
                for extra in ({}, {'max_latency_ms': 25}, {'min_mbps': 4},
                              {'min_mbps': 4, 'exclude_hosting': True, 'max_latency_ms': 25}):
                    params = dict(protocol='http', max_age_seconds=25, limit=13, sort=sort, **extra)
                    if country:
                        params['country'] = country
                    with self.subTest(**params):
                        view = self._reset_view_caches()
                        cold = self.client.get('/v1/results', params=params, headers=headers)
                        self.assertEqual(cold.status_code, 200)
                        body = cold.json()
                        self.assertIsNotNone(view._checked_at)
                        with patch.object(api.WorkbenchService, '_latency_bound', return_value=None):
                            expected = self.client.get('/v1/results', params=params, headers=headers)
                        self.assertEqual(cold.content, expected.content)
                        self.assertEqual(cold.headers['etag'], expected.headers['etag'])
                        if body['next_cursor']:
                            pages.TOUCHED.clear()
                            warm = self.client.get('/v1/results',
                                                   params=dict(params, cursor=body['next_cursor']),
                                                   headers=headers)
                            self.assertEqual(warm.status_code, 200)
                            self.assertLessEqual(len(pages.TOUCHED), len(warm.json()['items']))
                            with patch.object(api.WorkbenchService, '_latency_bound', return_value=None):
                                expected_next = self.client.get(
                                    '/v1/results', params=dict(params, cursor=body['next_cursor']), headers=headers)
                            self.assertEqual(warm.content, expected_next.content)
                            self.assertEqual(warm.headers['etag'], expected_next.headers['etag'])

    def test_sort_rows_matches_default_keys_on_ties_extremes_and_malformed_values(self):
        base = dict(proxy='http://a.invalid:1', latency_ms=10.0, reliability=1.0,
                    score=5.0, jitter_ms=2.0, uptime=0.9, checks=10, mbps=4.0)
        edge_rows = [
            dict(base, proxy='http://z.invalid:1', latency_ms=None, reliability=None,
                 score=None, jitter_ms=None, uptime=None, checks=None, mbps=None),
            dict(base, proxy='http://b.invalid:1', latency_ms=2**53, reliability=1,
                 score=2**53, jitter_ms=1, uptime=1, checks=2**53, mbps=-math.inf),
            dict(base, proxy='http://a.invalid:1', latency_ms=2**53 + 1, reliability=1.0,
                 score=2**53 + 1, jitter_ms=1.0, uptime=1.0, checks=2**53 + 1, mbps=0),
            dict(base, proxy='http://c.invalid:1', latency_ms=math.inf, reliability=-math.inf,
                 score=-math.inf, jitter_ms=math.inf, uptime=-math.inf, checks=-math.inf, mbps=0.0),
            dict(base, proxy='http://d.invalid:1', latency_ms=10, reliability=0.5,
                 score=5, jitter_ms=2, uptime=0.9, checks=10, mbps=None),
        ]
        edge_rows = [dict(edge_rows[i % len(edge_rows)], seq=i) for i in range(512)]
        for sort in ('speed', 'quality', 'bandwidth', 'stability', 'uptime', 'recommended', ''):
            with self.subTest(group='edges', sort=sort):
                key = api._DEFAULT_SORT_KEYS.get(sort)
                expected = sorted(edge_rows, key=key) if key else list(edge_rows)
                self.assertEqual(api.sort_rows(edge_rows, sort), expected)

        malformed_variants = [
            dict(base, latency_ms=float('nan'), score=float('nan'), mbps=float('nan'),
                 jitter_ms=float('nan'), uptime=float('nan')),
            dict(base, latency_ms=True, reliability=False, score=True, mbps=True,
                 jitter_ms=False, uptime=True, checks=True),
            dict(base, latency_ms='12.5', reliability='0.8', score='7.5', mbps='3.0',
                 jitter_ms='1.5', uptime='0.5', checks='5'),
            dict(base, latency_ms='bad', reliability='bad', score='bad', mbps='bad',
                 jitter_ms='bad', uptime='bad', checks='bad'),
            {'proxy': 'http://only-proxy.invalid:1'},
            dict(base, proxy=None),
        ]
        for idx, bad in enumerate(malformed_variants):
            sample = [dict(base, proxy='http://m1.invalid:1'), bad, dict(base, proxy='http://m2.invalid:1')]
            sample *= 64
            for sort in ('speed', 'quality', 'bandwidth', 'stability', 'uptime'):
                with self.subTest(malformed=idx, sort=sort):
                    expected = sorted(sample, key=api._DEFAULT_SORT_KEYS[sort])
                    self.assertEqual(api.sort_rows(sample, sort), expected)

        bad_proxy = [dict(base, proxy='http://m1.invalid:1'), dict(base, proxy=123)]
        for sort in ('speed', 'quality', 'bandwidth', 'stability', 'uptime'):
            with self.subTest(bad_proxy=sort):
                with self.assertRaises(TypeError):
                    api.sort_rows(bad_proxy, sort)

        huge = [dict(base, proxy='http://x.invalid:1', latency_ms=10**400, score=10**400,
                     mbps=10**400, jitter_ms=10**400, uptime=10**400),
                dict(base, proxy='http://y.invalid:1')]
        for sort in ('speed', 'quality', 'bandwidth', 'stability', 'uptime'):
            with self.subTest(overflow=sort):
                with self.assertRaises(OverflowError):
                    api.sort_rows(huge, sort)

    def test_large_orders_and_nan_latency_use_legacy_semantics(self):
        rows = [dict(proxy=str(i), latency_ms=i % 7, reliability=1.0) for i in range(512)]
        with patch.object(api, '_MAX_SORT_ROWS', 300), patch.object(api, '_MAX_MEASUREMENT_ROWS', 300), \
                patch.object(api, '_sort_order', side_effect=AssertionError):
            self.assertEqual(api.sort_rows(rows, 'speed'), sorted(rows, key=api._SORT_KEYS['speed']))
            self.assertEqual(list(api._ExportView._build_latencies(rows, 'speed')),
                             [r['latency_ms'] for r in rows])
        rows[0]['latency_ms'] = math.nan
        for sort in ('quality', 'speed'):
            self.assertIsNone(api._ExportView._build_latencies(rows, sort))

    def test_invalid_fused_columns_cutoff_skip_oversized_and_by_country_edge_cases(self):
        rows = [pages.PUBLIC_ROW(fast.record(i, checked_at=self.now - 10), self.now) for i in range(40)]
        status = {'generation': 'g1', 'reader_state': 'ok', 'state': 'complete'}
        service = api.WorkbenchService(self.exports.parent)

        # cutoff > newest populates _checked_at and returns () without populating _measurements or _latencies.
        for extra in ({'max_latency_ms': 25}, {'min_mbps': 4, 'exclude_hosting': True}):
            view = api._ExportView(tuple(rows), tuple(rows), status, self.now - 1, self.now + 3600)
            res = service._latency_bound(view, tuple(rows), dict(max_age_seconds=5, sort='speed', **extra),
                                          None, (), clock=self.now)
            self.assertEqual(res, ())
            self.assertIsNotNone(view._checked_at)
            self.assertIsNone(view._measurements)
            self.assertFalse(view._latencies)

        # Malformed checked_at / latency_ms / mbps (including hosted rows with bad mbps) match fallback.
        bad_cases = [
            (0, 'checked_at', True),
            (0, 'checked_at', 'bad'),
            (0, 'checked_at', float('nan')),
            (0, 'checked_at', math.inf),
            (0, 'checked_at', None),
            (0, 'latency_ms', float('nan')),
            (0, 'latency_ms', 'bad'),
            (0, 'latency_ms', True),
            (0, 'mbps', float('nan')),  # rows[0] has hosting=True
            (0, 'mbps', 'bad'),
            (1, 'mbps', float('nan')),
            (1, 'mbps', '1.5'),
        ]
        for idx, field, value in bad_cases:
            mutated = [dict(r) for r in rows]
            mutated[idx][field] = value
            for extra in ({'max_latency_ms': 25}, {'min_mbps': 1, 'exclude_hosting': True}):
                with self.subTest(field=field, value=value, extra=extra):
                    view = api._ExportView(tuple(mutated), tuple(mutated), status, self.now - 1, self.now + 3600)
                    service.exports = type('Fixed', (), {'_timed_view': lambda _self, v=view, now=self.now: (v, now)})()
                    call = api.apiv1.Call('results.list',
                                          api.apiv1.Principal('k', permissions=frozenset({'read.results'})),
                                          query=dict(sort='speed', max_age_seconds=30, limit=50, **extra))
                    try:
                        with patch.object(api.WorkbenchService, '_latency_bound', return_value=None):
                            expected = service.invoke('results.list', call)
                    except (TypeError, ValueError) as exc:
                        with self.assertRaises(type(exc)):
                            service.invoke('results.list', call)
                    else:
                        actual = service.invoke('results.list', call)
                        self.assertEqual(actual, expected)
                        if field == 'checked_at':
                            self.assertIsNone(view._checked_at)

        # by_country handles whitespace/lower-case and unhashable legacy country values.
        mixed = [dict(rows[0], country=' de '), dict(rows[1], country=['NL']), dict(rows[2], country='FR')]
        view = api._ExportView(tuple(mixed), tuple(mixed), status, self.now - 1, self.now + 3600)
        self.assertEqual(view.by_country(mixed, ('DE', 'NL')), [mixed[0]])

        # Oversized order preserves existing _checked_at and _measurements.
        with patch.object(api, '_MAX_CHECKED_AT_ROWS', 10), patch.object(api, '_MAX_MEASUREMENT_ROWS', 10):
            small_view = api._ExportView(tuple(rows), tuple(rows), status, self.now - 1, self.now + 3600)
            small_view.checked_times(tuple(rows[:5]), 'speed', None, ())
            small_view.measurement_columns(tuple(rows[:5]), 'speed', None, (), exclude_hosting=True)
            age_prev, meas_prev = small_view._checked_at, small_view._measurements
            self.assertIsNone(small_view._checked_and_measurements(
                tuple(rows), 'speed', None, (), exclude_hosting=True, cutoff=self.now - 20))
            self.assertIs(small_view._checked_at, age_prev)
            self.assertIs(small_view._measurements, meas_prev)

    def test_scope_isolation_and_freshness_window_after_cold_first_page(self):
        rows = [fast.record(i, checked_at=self.now - (i % 20), valid_until=self.now + 3600)
                for i in range(120)]
        rows[4]['valid_until'] = self.now + 3
        self.publish(rows)
        query = dict(protocol='http', sort='speed', max_age_seconds=15, max_latency_ms=30, limit=5)
        mine = self.get(key='mine', **query)
        self.assertGreater(mine['total'], 0)
        self.assertEqual(self.get(key='other', **query)['total'], 0)

        self.now += 4
        after = self.get(key='mine', **query)
        self.assertLess(after['total'], mine['total'])
        with patch.object(api.WorkbenchService, '_latency_bound', return_value=None):
            self.assertEqual(after, self.get(key='mine', **query))


if __name__ == '__main__':
    unittest.main()
