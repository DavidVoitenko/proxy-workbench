"""The overlap benchmark checks invariants without performance thresholds."""
import importlib.util
import json
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from tests.support.offline_guard import offline_network


spec = importlib.util.spec_from_file_location(
    'workbench_run_overlap', Path(__file__).resolve().parents[2] / 'packaging' / 'benchmark_run_overlap.py')
bench = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bench)


class BenchmarkRunOverlap(unittest.TestCase):
    def setUp(self):
        attempts = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, attempts, [])

    def test_api_samples_verify_costs_candidates_and_goal_without_timing_requirements(self):
        report = bench.benchmark(fast_ms=2, delay_ms=20, check_ms=5, repeats=1)
        self.assertTrue(report['ok'], report)
        self.assertEqual(report['external_attempts'], 0)
        self.assertEqual(set(report['scenarios']), {'all', 'want_one'})
        for name, scenario in report['scenarios'].items():
            self.assertEqual(set(scenario['saved_ms']), {'first_check', 'first_pass', 'completion'})
            self.assertEqual(set(scenario['samples']), {'sequential', 'overlap'})
            for mode, samples in scenario['samples'].items():
                sample, = samples
                self.assertEqual(sample['errors'], [])
                self.assertEqual(sample['observed'], sample['reported'])
                self.assertEqual(sample['reported']['list_requests'], 2)
                self.assertEqual(sample['reported']['check_requests'], sample['checked'])
                self.assertEqual(sample['reported']['check_bytes'], 7 * sample['checked'])
                self.assertEqual(sample['checked'] + sample['pending'], sample['candidates'])
                for metric in bench.METRICS:
                    self.assertEqual(sample['timing_ms'][metric], scenario['median_ms'][mode][metric])
                if name == 'all':
                    self.assertEqual((sample['state'], sample['checked']), ('succeeded', 2))
                else:
                    self.assertTrue(sample['goal_met'])
                    self.assertEqual((sample['stop_reason'], sample['checked']), ('want_reached', 1))
                if sample['slow_source'] == 'cancelled':
                    self.assertEqual((name, mode), ('want_one', 'overlap'))
                    self.assertEqual((sample['raw_rows'], sample['candidates'], sample['reported']['list_bytes']),
                                     (2, 1, 44))
                else:
                    self.assertEqual((sample['raw_rows'], sample['candidates'], sample['reported']['list_bytes']),
                                     (5, 2, 110))
        for marker in ('192.0.2.', '.invalid', 'k-admin', 'Bearer', 'job-'):
            self.assertNotIn(marker, json.dumps(report))

    def test_misreported_transport_cost_fails_even_when_goal_is_met(self):
        original = bench.get

        def overcharge(client, path, **kwargs):
            result = original(client, path, **kwargs)
            if kwargs.get('query') == 'progress=true':
                data = result.json()
                data['bytes'] += 1
                return SimpleNamespace(json=lambda: data)
            return result

        with patch.object(bench, 'get', overcharge):
            report = bench.benchmark(delay_ms=10, check_ms=3, repeats=1)
        self.assertFalse(report['ok'])
        for case in report['scenarios'].values():
            for rows in case['samples'].values():
                self.assertIn('transport_cost', rows[0]['errors'])

    def test_bounds_checked_before_creating_a_database(self):
        with patch.object(bench, '_sample', side_effect=AssertionError('unexpected workload')):
            for options in (dict(check_ms=0), dict(delay_ms=10, check_ms=10), dict(delay_ms=601),
                            dict(fast_ms=-1), dict(fast_ms=180),
                            dict(repeats=0), dict(repeats=6), dict(repeats=True), dict(delay_ms=float('inf'))):
                with self.subTest(options=options), self.assertRaises(ValueError):
                    bench.benchmark(**options)
