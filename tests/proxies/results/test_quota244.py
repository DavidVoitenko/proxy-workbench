"""Ordered quota repair on heavily overlapping private job snapshots."""
from copy import deepcopy
import unittest

from proxy_workbench.proxies.results.match_union import quota_owners, unique_matches


def batch_of(*groups):
    return [dict(job_id=str(i), as_of=100, items=[dict(proxy=address, reused=bool(i)) for address in group])
            for i, group in enumerate(groups)]


class OverlappingQuotas(unittest.TestCase):
    def test_nested_lists_do_not_rescan_the_displaced_prefix_for_each_slot(self):
        reads = 0

        class Row(dict):
            def __getitem__(self, key):
                nonlocal reads
                if key == 'proxy':
                    reads += 1
                return super().__getitem__(key)

        batch = batch_of(range(666), range(333))
        for entry in batch:
            entry['items'] = list(map(Row, entry['items']))
        answer = unique_matches(batch, 666, None, 333)
        self.assertEqual([(r['job_id'], r['proxy']) for r in answer['items']],
                         [('0', n) for n in range(333, 666)] + [('1', n) for n in range(333)])
        self.assertEqual(answer['reused'], 333)
        # Count actual row accesses instead of depending on a wall-clock limit.
        self.assertLess(reads, 8 * 999)
        reads = 0
        self.assertEqual(quota_owners(batch, 333), {row['proxy']: row['job_id'] for row in answer['items']})
        self.assertLess(reads, 8 * 999)

    def test_failed_branch_then_two_transfers_through_the_same_jobs(self):
        batch = batch_of((6, 7), (0, 1, 6, 2, 3), (2, 3, 4, 5), (0, 0, 1))
        batch[-1]['items'][0]['country'] = 'GB'
        batch[-1]['items'][1]['country'] = 'DE'
        source = deepcopy(batch)
        # The first job has no replacement. Both paths must continue past
        # its 6 and move a second-job address through the third job.
        answer = unique_matches(batch, 8, None, 2)
        self.assertEqual([(r['job_id'], r['proxy']) for r in answer['items']],
                         [('0', 6), ('0', 7), ('1', 2), ('1', 3), ('2', 4), ('2', 5), ('3', 0), ('3', 1)])
        self.assertEqual(answer['items'][6]['country'], 'GB')
        self.assertEqual(batch, source)

    def test_one_missing_address_in_a_subset_with_a_surplus_elsewhere(self):
        batch = batch_of(range(399), range(200), range(400, 800))
        for sort in (None, 'latency'):
            self.assertIsNone(unique_matches(batch, 600, sort, 200))
        self.assertIsNone(quota_owners(batch, 200))
        # A fresh snapshot at the same size now allows exactly 400 distinct
        # addresses across the first two jobs.
        batch[1]['items'][-1]['proxy'] = 399
        self.assertEqual(len(quota_owners(batch, 200)), 600)
        self.assertEqual(unique_matches(batch, 600, None, 200)['found'], 600)
