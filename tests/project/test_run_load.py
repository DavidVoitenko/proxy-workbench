"""Regression tests for the disposable combined-run soak harness."""
from collections import Counter
import importlib.util
import json
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from tests.support.offline_guard import offline_network


spec = importlib.util.spec_from_file_location(
    'workbench_run_load', Path(__file__).resolve().parents[2] / 'packaging' / 'benchmark_run_load.py')
load = importlib.util.module_from_spec(spec)
spec.loader.exec_module(load)


class RunLoadTests(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.rss = self.enterContext(patch.object(load, 'rss_mib', return_value=80))

    def exercise(self, **options):
        result = load.benchmark(seconds=1, **options)
        self.assertTrue(result['worker_stopped'])
        self.assertTrue(result['workspace_removed'])
        self.assertEqual(result['external_attempts'], 0)
        for marker in ('192.0.2.', '.invalid', 'k-admin', 'Bearer', 'job-', 'private-marker'):
            self.assertNotIn(marker, json.dumps(result))
        return result

    def test_runs_and_progress_share_one_queue_and_finish_both_budget_cases(self):
        result = self.exercise()
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['errors'], {})
        jobs = result['jobs']
        self.assertGreaterEqual(jobs, 2)
        self.assertEqual(result['job_states'], {'succeeded': jobs // 2, 'partial': jobs // 2})
        self.assertEqual(result['observations'], jobs * 7)
        self.assertEqual(result['peak_queue_depth'], 2)
        self.assertEqual(result['final_queue_depth'], 0)
        self.assertEqual(result['checks_before_slow_reply'], jobs)
        self.assertGreater(result['queues_seen_growing'], 0)
        self.assertGreaterEqual(result['live_polls'], result['queues_seen_growing'])
        self.assertEqual(result['statuses'], {'202': jobs, '200': result['progress']['count']})
        self.assertEqual(result['worker']['count'], jobs)
        self.assertEqual(result['submit']['count'], jobs)
        self.assertEqual(result['peak_sampled_mib'], 80)
        self.assertEqual(result['growth_mib'], 0)
        self.assertEqual(result['samples'][-1][1], jobs)
        for key in ('submit', 'progress', 'worker', 'submit_to_terminal_poll'):
            self.assertLessEqual(result[key]['p50_ms'], result[key]['p95_ms'])

    def test_transport_overcharge_and_live_counter_mismatch_fail_the_run(self):
        original = load.get

        def misreport(*args, **kwargs):
            response = original(*args, **kwargs)
            data = response.json()
            if data['state'] == 'running':
                data['progress']['unfinished'] += 1
            else:
                data['collect']['bytes'] += 1
                data['budget_remaining']['requests'] += 1
            return SimpleNamespace(status_code=response.status_code, json=lambda: data)

        with patch.object(load, 'get', misreport):
            result = self.exercise()
        self.assertFalse(result['ok'])
        self.assertIn('queue_progress', result['errors'])
        self.assertIn('collect_bytes', result['errors'])
        self.assertIn('check_requests', result['errors'])

    def test_failed_reader_stops_and_removes_only_the_disposable_workspace(self):
        with patch.object(load, 'get', side_effect=RuntimeError('private-marker')):
            result = self.exercise()
        self.assertFalse(result['ok'])
        self.assertEqual(result['errors']['RuntimeError'], 1)
        self.assertIn('database', result['errors'])

    def test_stop_before_admission_when_memory_budget_is_already_spent(self):
        result = self.exercise(budget_mib=64)
        self.assertFalse(result['ok'])
        self.assertEqual(result['errors'], {'memory_budget': 1})
        self.assertEqual(result['statuses'], {})
        self.assertEqual(result['jobs'], 0)

    def test_queue_regression_and_sample_windows(self):
        errors = Counter()
        previous = (8, 4, 17)
        for total, finished, seq in ((7, 4, 17), (8, 3, 17), (8, 4, 16)):
            progress = dict(total=total, finished=finished, unfinished=total - finished, last_seq=seq)
            load._progress({'progress': progress}, previous, errors)
        self.assertEqual(errors, {'queue_progress': 3})
        self.assertEqual(load._windows(list(range(10))), ([2, 3], [8, 9]))

    def test_bounds_and_no_destination_argument(self):
        with patch.object(load, '_exercise', side_effect=AssertionError('unexpected workload')):
            for options in (dict(seconds=0), dict(seconds=True), dict(seconds=601), dict(budget_mib=1025),
                            dict(growth_mib=-1), dict(growth_mib=float('nan'))):
                with self.subTest(options=options), self.assertRaises(ValueError):
                    load.benchmark(**options)
            with self.assertRaises(TypeError):
                load.benchmark(url='https://invalid.invalid/')
            with self.assertRaises(TypeError):
                load.benchmark(data='private-marker')
