"""Stable, all-or-nothing selection from an already approved snapshot."""
from copy import deepcopy
import unittest

from proxy_workbench.proxies.results.match_union import unique_matches


def job(name, *items):
    return dict(job_id=name, as_of=100, items=list(items))


def match(proxy, latency=None, *, reused=False, country='GB'):
    row = dict(proxy=proxy, reused=reused, country=country)
    if latency is not None:
        row['latency_ms'] = latency
    return row


class CompactUnion(unittest.TestCase):
    def test_request_order_stops_at_target_and_returns_independent_rows(self):
        def first():
            yield match('b', 7)
            yield match('b', 2, reused=True)
            yield match('a', 3)
            self.fail('read beyond the requested prefix')

        batch = [dict(job_id='left', as_of=100, items=first()), job('right', match('c', 1))]
        result = unique_matches(batch, 2, None)
        self.assertEqual(result['items'], [dict(match('b', 7), job_id='left'),
                                           dict(match('a', 3), job_id='left')])
        self.assertEqual(result['reused'], 0)

    def test_stable_latency_ties_and_missing_timing_in_both_ranking_paths(self):
        for repeats in (1, 10):
            left = job('z', *([match('x'), match('b', 2), match('a', 2)] * repeats))
            right = job('a', match('b', 2, reused=True), match('a', 2, country='DE'))
            batch = [left, right]
            original = deepcopy(batch)
            result = unique_matches(batch, 3, 'latency')
            self.assertEqual(result['items'], [dict(match('b', 2, reused=True), job_id='a'),
                                               dict(match('a', 2), job_id='z'),
                                               dict(match('x'), job_id='z')])
            self.assertEqual(result['reused'], 1)
            result['items'][0]['country'] = 'FR'
            self.assertEqual(batch, original)

    def test_reassignment_consumes_the_first_copy_from_the_final_owner(self):
        batch = [job('left', match('x', 1), match('y', 2), match('free', 3), match('extra', 4)),
                 job('middle', match('y', 2), match('z', 5)),
                 job('right', match('x', 8, reused=True), match('x', 9))]
        for sort in (None, 'latency'):
            result = unique_matches(batch, 4, sort, 1)
            self.assertEqual(result['items'], [dict(match('y', 2), job_id='left'),
                                               dict(match('free', 3), job_id='left'),
                                               dict(match('z', 5), job_id='middle'),
                                               dict(match('x', 8, reused=True), job_id='right')])

    def test_shortfall_or_conflicting_minima_never_return_partial_rows(self):
        batch = [job('left', match('x'), match('x')), job('right', match('x')),
                 job('extra', match('a'), match('b'))]
        for sort in (None, 'latency'):
            self.assertIsNone(unique_matches(batch, 4, sort))
            self.assertIsNone(unique_matches(batch, 3, sort, 1))
