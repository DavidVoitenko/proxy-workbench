"""A scoped cursor walk sorts time once and reuses the stable measurement masks."""
from array import array
import math
import unittest
from unittest.mock import patch

from proxy_workbench.web.api import server as api
from tests.web.api import test_fast_result_api as fast, test_results177 as previous


class ThresholdMasks(unittest.TestCase):
    def test_only_crossing_a_measurement_requires_another_scan(self):
        class Counted(list):
            reads = 0

            def __iter__(self):
                self.reads += 1
                return super().__iter__()

        values = Counted([2., math.inf, 2., -4., -math.inf, 9., 7., 7., 2.])
        mask = api._ThresholdMask()
        for bound, scans in ((2, 1), (6.99, 1), (7, 2), (9, 3), (10, 3), (-5, 4), (-6, 4), (-4, 5)):
            self.assertEqual(mask.match(values, bound),
                             sum(1 << i for i in range(len(values)) if values[i] <= bound))
            self.assertEqual(values.reads, scans)


class ScopedIndex(unittest.TestCase):
    setUp = fast.FastResultApi.setUp
    publish = fast.FastResultApi.publish
    request = previous.RankedResults.request
    compare = previous.RankedResults.compare

    def test_second_page_reads_only_requested_rows_and_sorts_only_timestamps(self):
        self.publish([fast.record(i, checked_at=self.now - i % 16,
                                  collection_id='mine' if i % 3 else 'other',
                                  speed={'mbps': i % 8}, latency_ms=i % 21)
                      for i in range(4207)])
        query = dict(limit=13, max_age_seconds=11, max_latency_ms=18, min_mbps=1, include_age=False)
        page = self.compare(query)
        view = self.server.exports._view()
        self.assertIsNone(view._ranks)
        self.assertEqual(len(view._scope_groups), 2)
        second = dict(query, cursor=page.json()['next_cursor'])
        self.assertTrue(second['cursor'])
        self.compare(second, 'other', warm=True)
        latency, throughput, age = view._ranks
        self.assertIsInstance(age.order, array)
        self.assertEqual(len(age.order), 4207)
        self.assertFalse(hasattr(latency, 'order') or hasattr(throughput, 'order'))
        with patch.object(api, '_AgePrefix', side_effect=AssertionError('resorted timestamps')):
            original = self.compare(second, warm=True)
            self.now += .125
            moved = self.compare(second, warm=True)
            self.assertLess(moved.json()['total'], original.json()['total'])
            self.assertNotEqual(original.headers['etag'], moved.headers['etag'])
            for changes in (dict(max_age_seconds=15), dict(max_latency_ms=0),
                            dict(min_mbps=7), dict(min_mbps=8), {}):
                self.compare(dict(query, **changes), 'other', warm=True)
            self.compare(second, warm=True)

    def test_preexisting_columns_and_partial_cold_scan_do_not_drop_groups(self):
        rows = [fast.record(i, collection_id='mine' if i < 80 else 'other',
                            speed={'mbps': 5}, latency_ms=3) for i in range(120)]
        query = dict(max_age_seconds=12, max_latency_ms=3, min_mbps=5, limit=3)
        with patch.object(api, '_MIN_RANK_ROWS', 30):
            for existing in (True, False):
                rows[0]['score'] = float(existing)
                self.publish(rows)
                if existing:
                    self.request(dict(max_age_seconds=12, min_mbps=5))
                else:
                    # Valid legacy numeric strings use the per-column fallback.
                    self.server.exports._view().fresh[39]['latency_ms'] = '3'
                for key in ('mine', 'other'):
                    answer = self.compare(query, key)
                    self.assertEqual(answer.json()['total'], 80 if key == 'mine' else 40)
                self.compare(query, 'other', warm=True)
