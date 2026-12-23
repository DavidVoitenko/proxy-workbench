"""Warm GET /v1/results pages keep their order and recheck current visibility."""
import unittest
from unittest.mock import patch

from proxy_workbench.web.api import server as api, stability as api_stability
from proxy_workbench.base.storage import db
from tests.web.api import test_fast_result_api as fast, test_filtered_page_cost as pages, test_stable245 as stable


class LatencyPages(unittest.TestCase):
    setUp = fast.FastResultApi.setUp
    publish = fast.FastResultApi.publish
    get = fast.FastResultApi.get

    def test_numeric_column_scanned_once_per_interval_and_order(self):
        class Counted(list):
            reads = 0

            def __iter__(self):
                self.reads += 1
                return super().__iter__()

        build = api._ExportView._build_latencies
        self.publish([fast.record(i, latency_ms=None if i % 13 == 0 else i % 29 * 2)
                      for i in range(4100)])
        query = dict(limit=19, max_latency_ms=30, sort='quality', include_age=False)
        with patch.object(api._ExportView, '_build_latencies', staticmethod(
                lambda rows, sort: Counted(build(rows, sort)))):
            first = self.get(**query)
            view = self.server.exports._view()
            column = view._latencies['quality', None, None]
            second = self.get(cursor=first['next_cursor'], **query)
            self.assertEqual(self.get(**dict(query, max_latency_ms=31))['total'], first['total'])
            self.assertEqual(column.reads, 1)
            changed = self.get(**dict(query, max_latency_ms=32))
            self.assertGreater(changed['total'], first['total'])
            self.assertEqual(column.reads, 2)
            reordered = self.get(**dict(query, sort='bandwidth'))
            self.assertEqual(self.get(key='other', **query)['total'], 0)
            with patch.object(api.WorkbenchService, '_latency_bound', return_value=None):
                self.assertEqual(second, self.get(cursor=first['next_cursor'], **query))
                self.assertEqual(reordered, self.get(**dict(query, sort='bandwidth')))


class StablePages(unittest.TestCase):
    setUp = stable.StableResults.setUp
    add = stable.StableResults.add
    observe = stable.StableResults.observe
    publish = stable.StableResults.publish
    request = stable.StableResults.request

    def test_reuse_full_order_prefix_and_mask_until_scope_or_version_changes(self):
        for i in range(1, 41):
            self.add(i)
        self.publish()
        with patch.object(api, '_MIN_RANK_ROWS', 16):
            for filters in ({}, dict(sort='speed', max_latency_ms=24),
                            dict(sort='quality', max_latency_ms=34)):
                query = dict(limit=3, **filters)
                first = self.request(**query)
                pages.TOUCHED.clear()
                second = self.request(cursor=first.json()['next_cursor'], **query)
                self.assertLessEqual(len(pages.TOUCHED), 3)
                self.assertEqual(second.json()['total'], filters.get('max_latency_ms', 40))
                self.assertEqual(second.json()['stream_id'], first.json()['stream_id'])
                expected = self.request(limit=40, **filters).json()['items']
                self.assertEqual(second.json()['items'], expected[3:6])
                narrower = self.request(limit=40, sort=query.get('sort', 'speed'), max_latency_ms=21)
                self.assertEqual(narrower.json()['items'], [r for r in expected if r['latency_ms'] <= 21])
            self.assertEqual(self.request(key='scoped', **query).json()['total'], 0)
            self.assertEqual(self.request(**query).json()['total'], 34)
            with self.conn:
                self.conn.execute('DELETE FROM observations WHERE endpoint_id=?',
                                  (db.endpoint_id(self.rows[10]['proxy']),))
            self.request(cursor=first.json()['next_cursor'], status=409, **query)
            self.assertEqual(self.request(**query).json()['total'], 33)

    def test_same_size_masks_cannot_share_addresses_or_cursor(self):
        for i in range(1, 7):
            self.add(i)
        self.publish()
        self.request()
        view = self.server.exports._view()

        def select(mask):
            rows = api._MaskedRows(view.fresh, mask, None)
            self.assertEqual(list(rows), rows[:])
            return api_stability.select(self.service, view, rows, self.now, None, None)

        left, tag = select(0b000101)
        right, other = select(0b100010)
        self.assertEqual(left, (view.fresh[0], view.fresh[2]))
        self.assertEqual(right, (view.fresh[1], view.fresh[5]))
        self.assertNotEqual(tag, other)
        self.assertEqual(select(0)[0], ())
