"""Threshold counts compared with direct evaluation of synthetic check slots."""
from itertools import product
import unittest

from proxy_workbench.proxies.results.thresholds import Thresholds


def outcome(row, k):
    """Evaluate every target twice, filling missing slots with failures, then passes."""
    for fill in (False, True):
        if all(sum(fill if slot is None else slot for slot in target) >= k for target in row):
            return 'unknown' if fill else 'passed'
    return 'failed'


def reference(rows, attempts, targets, required):
    levels = []
    for k in range(1, attempts + 1):
        level = dict(required=k, passed=0, failed=0, unknown=0, gained=0, lost=0,
                     targets=[dict(target=i, passed=0, failed=0, unknown=0) for i in range(targets)])
        for row in rows:
            current, proposed = outcome(row, required), outcome(row, k)
            level[proposed] += 1
            level['gained'] += current == 'failed' and proposed == 'passed'
            level['lost'] += current == 'passed' and proposed == 'failed'
            for counts, target in zip(level['targets'], row):
                counts[outcome([target], k)] += 1
        levels.append(level)
    return levels


class ThresholdTests(unittest.TestCase):
    def test_all_two_target_three_attempt_patterns(self):
        rows = list(product(product((True, False, None), repeat=3), repeat=2))
        for minimum, required in ((0, 1), (2/3, 2), (1, 3)):
            with self.subTest(minimum=minimum):
                summary = Thresholds(targets=2, attempts=3, minimum=minimum)
                for row in rows:
                    summary.observe([t.count(True) for t in row], [t.count(False) for t in row])
                self.assertEqual(summary.result(), dict(
                    attempts=3, required=required, complete=64, partial=664, empty=1,
                    invalid=0, unnumbered=0, levels=reference(rows, 3, 2, required)))

    def test_unknown_at_either_threshold_never_counts_as_a_change(self):
        summary = Thresholds(2, 5, .6)
        summary.observe([1, 2], [3, 0], invalid=2)  # Certain failure at 3, unknown at 2.
        summary.observe([3, 4], [1, 0], unnumbered=3)  # Certain pass at 3, unknown at 4.
        summary.observe([2, 3], [2, 1])  # Unknown at 3, pass at 2 and fail at 4.
        summary.observe([0, 0], [0, 0], invalid=1, unnumbered=2)
        result = summary.result()
        self.assertEqual((result['invalid'], result['unnumbered']), (3, 5))
        self.assertEqual((result['complete'], result['partial'], result['empty']), (0, 3, 1))
        self.assertEqual([(level['gained'], level['lost']) for level in result['levels']],
                         [(1, 0), (0, 0), (0, 0), (0, 0), (0, 1)])
        self.assertEqual(result['levels'][2]['targets'], [
            dict(target=0, passed=1, failed=1, unknown=2),
            dict(target=1, passed=2, failed=0, unknown=2)])

    def test_empty_input_and_incremental_results_with_reused_counters(self):
        summary = Thresholds(1, 1, 0)
        self.assertEqual(summary.result(), dict(
            attempts=1, required=1, complete=0, partial=0, empty=0, invalid=0, unnumbered=0,
            levels=[dict(required=1, passed=0, failed=0, unknown=0, gained=0, lost=0,
                         targets=[dict(target=0, passed=0, failed=0, unknown=0)])]))
        passes, failures = [1], [0]
        summary.observe(passes, failures)
        first = summary.result()
        passes[0], failures[0] = 0, 1
        summary.observe(passes, failures)
        result = summary.result()
        self.assertEqual(result, summary.result())
        self.assertEqual(first['levels'][0]['failed'], 0)
        self.assertEqual(result['complete'], 2)
        self.assertEqual(result['levels'], reference([[[True]], [[False]]], 1, 1, 1))

    def test_maximum_dimensions_and_scanner_rounding(self):
        summary = Thresholds(20, 100, .07)
        summary.observe([7] * 19 + [6], [93] * 19 + [94])
        summary.observe([7] * 20, [93] * 20)
        result = summary.result()
        self.assertEqual(result['required'], 7)
        self.assertEqual(len(result['levels']), 100)
        self.assertEqual(result['levels'][5]['gained'], 1)
        self.assertEqual(result['levels'][7]['lost'], 1)
        self.assertEqual(result['levels'][6]['targets'][19],
                         dict(target=19, passed=1, failed=1, unknown=0))

    def test_invalid_configuration_rejected_before_allocation(self):
        for config in ((0, 3, .5), (21, 3, .5), (1, 0, .5), (1, 101, .5), (1, True, 0),
                       (1, 3, -1), (1, 3, 1.1), (1, 3, float('nan')), (1, 3, False)):
            with self.subTest(config=config), self.assertRaises(ValueError):
                Thresholds(*config)
