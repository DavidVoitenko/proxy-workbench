"""Quality ordering of a fresh publication and narrower country selections."""
import unittest
from unittest.mock import patch

from proxy_workbench.web.api import server as api
from tests.web.api import test_fast_result_api as fast, test_filtered_page_cost as pages


class QualitySelection(unittest.TestCase):
    setUp = fast.FastResultApi.setUp
    publish = fast.FastResultApi.publish
    get = fast.FastResultApi.get

    def test_shuffled_quality_order_with_missing_measurements_and_equal_keys(self):
        rows = [dict(proxy=str(i % 7), latency_ms=None if i % 3 else 13,
                     score=None if i % 5 == 0 else i % 11, seq=i) for i in range(500)]
        key = api._DEFAULT_SORT_KEYS['quality']
        self.assertEqual(api.sort_rows(rows, 'quality'), sorted(rows, key=key))
        rows[301]['score'] = '8.5'
        self.assertEqual(api.sort_rows(rows, 'quality'), sorted(rows, key=key))

    def test_ordered_first_page_and_cursor_match_full_sort_and_general_filter(self):
        rows = [fast.record(i, checked_at=self.now - i % 16) for i in range(960)]
        key = api._DEFAULT_SORT_KEYS['quality']
        rows.sort(key=key)
        self.publish(rows)
        query = dict(sort='quality', country='nl,DE,NL', min_mbps=4, max_age_seconds=8, limit=7)
        headers = {'Authorization': 'Bearer mine'}
        with patch.object(api, '_sort_order', side_effect=AssertionError('redundant sort')):
            first = self.client.get('/v1/results', params=query, headers=headers)
            self.assertEqual(first.status_code, 200)
            cursor = first.json()['next_cursor']
            self.assertTrue(cursor)
            second = self.client.get('/v1/results', params=dict(query, cursor=cursor), headers=headers)
        self.assertEqual(self.get(key='other', **query)['total'], 0)
        view = self.server.exports._view()
        with (patch.object(view, 'country_union', return_value=sorted(
                (r for r in view.fresh if r['country'] in ('DE', 'NL')), key=key)),
              patch.object(api.WorkbenchService, '_latency_bound', return_value=None)):
            for response, params in ((first, query), (second, dict(query, cursor=cursor))):
                control = self.client.get('/v1/results', params=params, headers=headers)
                self.assertEqual(response.content, control.content)
                self.assertEqual(response.headers['etag'], control.headers['etag'])
        self.now += .25
        self.assertLess(self.get(key='mine', **query)['total'], first.json()['total'])

    def test_reuse_only_covering_protocol_and_country_selections(self):
        rows = tuple(pages.PUBLIC_ROW(fast.record(i), self.now) for i in range(1200))
        countries = ('DE', 'NL')
        for source in ('all', 'protocol', 'countries'):
            with self.subTest(source=source):
                view = api._ExportView(rows, rows, {'reader_state': 'ok'}, 0, self.now + 1)
                if source == 'countries':
                    view.country_union('quality', None, ('DE', 'FR', 'NL'))
                else:
                    view.selection('quality', 'http' if source == 'protocol' else None)
                with patch.object(api, 'sort_rows', side_effect=AssertionError('redundant sort')):
                    selected = view.country_union('quality', 'http', countries)
                expected = sorted((r for r in rows if r['country'] in countries and r['protocol'] == 'http'),
                                  key=api._DEFAULT_SORT_KEYS['quality'])
                self.assertEqual(list(selected), expected)
                # A wider protocol or a new country can add rows to the answer.
                wider = view.country_union('quality', None, ('DE', 'FR'))
                self.assertEqual(list(wider), sorted((r for r in rows if r['country'] in ('DE', 'FR')),
                                                    key=api._DEFAULT_SORT_KEYS['quality']))

    def test_late_inversions_ties_and_nan_outside_the_selection(self):
        rows = [dict(proxy='a', latency_ms=1, score=2, seq=i, country='DE') for i in range(160)]
        for change in (dict(proxy='b'), dict(latency_ms=None), dict(score=1), dict(score=None)):
            sample = rows[:]
            sample[-2] = dict(sample[-2], **change)
            expected = sorted(sample, key=api._DEFAULT_SORT_KEYS['quality'])
            self.assertEqual(api.sort_rows(sample, 'quality'), expected)
        rows[-2] = dict(rows[-2], country='FR', score=float('nan'))
        rows[-1] = dict(rows[-1], score=3)
        view = api._ExportView(rows, rows, {'reader_state': 'ok'}, 0, self.now + 1)
        view.ordered('quality')
        selected = view.country_union('quality', None, ('DE', 'NL'))
        self.assertEqual(list(selected), sorted((r for r in rows if r['country'] == 'DE'),
                                                key=api._DEFAULT_SORT_KEYS['quality']))
