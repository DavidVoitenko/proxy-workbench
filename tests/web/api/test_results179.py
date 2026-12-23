"""Switching numeric limits reuses recent positions but never a caller's selection."""
import math
import unittest

from proxy_workbench.web.api import server as api
from tests.web.api import test_results177 as previous, test_fast_result_api as fast


class RecentMasks(unittest.TestCase):
    def test_intervals_reuse_ties_and_evict_the_least_recent_scan(self):
        class Counted(list):
            reads = 0

            def __iter__(self):
                self.reads += 1
                return super().__iter__()

        capacity = api._MAX_MASKS_PER_COLUMN
        values = Counted([math.inf, 0, *reversed(range(capacity + 1)), 0])
        mask = api._ThresholdMask()
        for limit in (*range(capacity), .5, capacity, 0, 1):
            self.assertEqual(mask.match(values, limit),
                             sum(1 << i for i in range(len(values)) if values[i] <= limit))
            self.assertLessEqual(len(mask.recent), capacity)
        self.assertEqual(values.reads, capacity + 2)
        ordered = Counted(sorted(values))
        mask = api._ThresholdMask(ordered=True)
        for limit in (-1, 0, .5, capacity, capacity + 1):
            self.assertEqual(mask.match(ordered, limit),
                             sum(1 << i for i in range(len(ordered)) if ordered[i] <= limit))
        self.assertEqual(ordered.reads, 0)

    def test_switched_moving_ages_change_only_positions_near_the_closest_prefix(self):
        class Positions(list):
            changed = 0

            def __getitem__(self, index):
                value = super().__getitem__(index)
                if isinstance(index, slice):
                    self.changed += len(value)
                return value

        timestamps = [i * 13 % 100 for i in range(200)]
        age = api._AgePrefix(timestamps)
        age.order = Positions(age.order)
        for step, cutoff in enumerate((20, 80, 20, 80, 21, 79, *range(101), 20)):
            age.order.changed = 0
            self.assertEqual(age.expired(timestamps, cutoff),
                             sum(1 << i for i, stamp in enumerate(timestamps) if stamp < cutoff))
            if step < 6:
                self.assertEqual(age.order.changed, (40, 40, 0, 0, 2, 2)[step])
            self.assertLessEqual(len(age.recent), api._MAX_MASKS_PER_COLUMN)


class SwitchingResults(unittest.TestCase):
    setUp = fast.FastResultApi.setUp
    publish = fast.FastResultApi.publish
    request = previous.RankedResults.request
    compare = previous.RankedResults.compare

    def test_revisit_filters_with_other_permissions_and_a_moving_clock(self):
        self.publish([fast.record(i, collection_id='mine' if i % 3 else 'other',
                                  checked_at=self.now - i % 53) for i in range(4123)])
        for sort, exclude in (('quality', False), ('speed', False),
                              ('bandwidth', False), ('bandwidth', True)):
            first = dict(sort=sort, limit=9, max_latency_ms=25, min_mbps=4,
                         max_age_seconds=40, include_age=False, exclude_hosting=exclude)
            second = dict(first, max_latency_ms=8, min_mbps=7, max_age_seconds=12)
            self.compare(first)
            tag = self.compare(first).headers['etag']
            self.compare(second, 'other', warm=True)
            self.compare(first, 'other', warm=True)
            self.request(first, 'mine', tag, 304)
            self.now += 1
            changed = self.compare(first, warm=True)
            self.assertNotEqual(changed.headers['etag'], tag)
            self.compare(second, warm=True)
