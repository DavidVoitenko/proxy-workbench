"""First-page work survives a scoped cursor walk without caching the caller's access."""
import unittest

from proxy_workbench.web.api import server as api
from tests.web.api import test_fast_result_api as fast, test_results177 as previous


class ScopedFirstPage(unittest.TestCase):
    setUp = fast.FastResultApi.setUp
    publish = fast.FastResultApi.publish
    request = previous.RankedResults.request
    compare = previous.RankedResults.compare

    def test_next_page_reuses_independent_limits_and_updates_age_with_different_access(self):
        rows = [fast.record(i, collection_id=('mine', 'other', 'third')[i % 3],
                            profile_id='active' if i % 7 else 'archive',
                            profile_revision=1 if i % 11 else 2,
                            checked_at=self.now - i % 41, latency_ms=i % 29,
                            speed={'mbps': i % 17}) for i in range(4139)]
        self.publish(rows)
        query = dict(limit=7, sort='quality', max_latency_ms=25, min_mbps=4,
                     profile_id='active', profile_revision=1, max_age_seconds=30,
                     exclude_hosting=True, include_age=False)
        page = self.compare(query, 'both')
        view = self.server.exports._view()
        self.assertIsNone(view._collections)
        self.assertIsNone(view._ranks)
        latency, throughput, expired = view._first_masks
        self.assertEqual(expired.bit_count(), sum(i % 41 > 30 for i in range(len(rows))))
        limits = latency.recent[0], throughput.recent[0]
        self.now += .125
        second = dict(query, cursor=page.json()['next_cursor'])
        self.assertTrue(second['cursor'])
        self.compare(second, 'mine', warm=True)
        self.assertIsNone(view._first_masks)
        ms, mbps, age = view._ranks
        self.assertIs(ms.recent[0], limits[0])
        self.assertIs(mbps.recent[0], limits[1])
        self.assertIs(age.recent[expired.bit_count()], expired)
        self.assertEqual(len(age.recent), 2)
        self.compare(dict(query, max_latency_ms=5, min_mbps=9), 'other', warm=True)
        self.compare(second, 'both', warm=True)

    def test_full_access_requires_the_middle_of_the_publication_too(self):
        rows = [fast.record(i, latency_ms=3, speed={'mbps': 5}) for i in range(4097)]
        rows[2048]['collection_id'] = 'other'
        self.publish(rows)
        query = dict(limit=5, max_latency_ms=3, min_mbps=5, max_age_seconds=10)
        page = self.compare(query, 'mine')
        self.assertEqual(page.json()['total'], len(rows) - 1)
        self.assertEqual(self.server.exports._view()._collections, {'mine', 'other'})
        self.assertEqual(self.compare(query, 'other', warm=True).json()['total'], 1)
        self.assertEqual(self.compare(query, 'both', warm=True).json()['total'], len(rows))


class FusedColumns(unittest.TestCase):
    def test_extreme_and_unsupported_measurements_remain_on_the_original_paths(self):
        valid = dict(checked_at=5, latency_ms=None, mbps=None, hosting=True)
        for field, value in (('checked_at', float('inf')), ('checked_at', float('nan')),
                             ('latency_ms', float('nan')), ('latency_ms', 10**400),
                             ('mbps', 10**400), ('mbps', float('nan')), ('mbps', True)):
            with self.subTest(field=field, value=value):
                rows = (valid, dict(valid, **{field: value}))
                view = api._ExportView(rows, rows, {}, 0, 100)
                self.assertIsNone(view._checked_and_measurements(
                    rows, 'quality', None, (), exclude_hosting=True, cutoff=1))
                self.assertIsNone(view._checked_at)
                self.assertIsNone(view._measurements)
