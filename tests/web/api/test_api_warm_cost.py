"""A warm age-filtered page must fetch only its own rows from the indexed order."""
import unittest
from unittest.mock import patch

from proxy_workbench.web.api import server as api
from tests.web.api import test_fast_result_api as fast


class TrackedOrder:
    """Observe row references, including those fetched without reading any fields."""

    def __init__(self, rows):
        self.rows = rows
        self.reads = []

    def __len__(self):
        return len(self.rows)

    def __getitem__(self, index):
        row = self.rows[index]
        self.reads.append(row['proxy'])
        return row


class WarmPageCost(unittest.TestCase):
    setUp = fast.FastResultApi.setUp
    publish = fast.FastResultApi.publish
    get = fast.FastResultApi.get

    def test_age_count_and_offset_skip_unrequested_rows(self):
        self.publish([fast.record(i, checked_at=self.now - i % 45) for i in range(600)])
        for sort, extra in (('quality', {}), ('speed', dict(max_latency_ms=25)),
                            ('bandwidth', dict(min_mbps=4, max_latency_ms=25)),
                            ('quality', dict(min_mbps=4, max_latency_ms=25, exclude_hosting=True))):
            with self.subTest(sort=sort, extra=extra):
                query = dict(protocol='http', sort=sort, max_age_seconds=30, limit=3, **extra)
                first = self.get(key='mine', **query)
                self.assertIsNotNone(first['next_cursor'])
                query.update(cursor=first['next_cursor'])
                view = self.server.exports._view()
                order = TrackedOrder(view.selection(sort, 'http'))
                self.now += 1
                with patch.object(view, 'selection', return_value=order):
                    page = self.get(key='mine', **query)
                self.assertTrue(page['items'])
                self.assertEqual(order.reads, [row['proxy'] for row in page['items']])
                with patch.object(api.WorkbenchService, '_latency_bound', return_value=None):
                    self.assertEqual(page, self.get(key='mine', **query))
                self.assertEqual(self.get(key='other', **query)['total'], 0)
