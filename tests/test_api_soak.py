"""API reader invalidation and bounded local HTTP load, on synthetic data."""
import importlib.util
import json
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch

from proxy_workbench import api, exportsvc
from tests.offline_guard import offline_network

spec = importlib.util.spec_from_file_location(
    'workbench_api_soak', Path(__file__).resolve().parents[1] / 'packaging' / 'benchmark_api_soak.py')
soak = importlib.util.module_from_spec(spec)
spec.loader.exec_module(soak)


class PinnedPublicationTests(unittest.TestCase):
    def setUp(self):
        attempts = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, attempts, [])
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.now = time.time()
        self.first = soak._snapshot(self.root, 'first', 128, self.now)
        self.second = soak._snapshot(self.root, 'second', 128, self.now)
        exportsvc.publish(self.first, self.root, confirm=True)
        self.pinned = api.Exports(self.root, generation=self.first.generation)

    def test_pinned_reader_does_not_decode_again_on_unrelated_pointer_changes(self):
        active = api.Exports(self.root)
        with patch.object(exportsvc, 'load_snapshot', wraps=exportsvc.load_snapshot) as reads:
            for current in (self.first, self.second, self.first, self.second, self.first):
                exportsvc.publish(current, self.root, confirm=True)
                pinned, status = self.pinned.load()
                self.assertEqual(status['generation'], self.first.generation)
                self.assertTrue(all(item['proxy'].startswith('http://first-') for item in pinned))
                self.assertEqual(active.load()[1]['generation'], current.generation)
            self.assertEqual(reads.call_count, 6)  # five active reads, one pinned read
            self.assertTrue(all(call.kwargs['verify'] for call in reads.call_args_list))
        self.assertEqual((self.pinned.revision, active.revision), (1, 5))

    def test_pinning_preserves_expiry_clock_rollback_and_manifest_refusal(self):
        self.assertEqual(len(self.pinned.load()[0]), 128)
        exportsvc.publish(self.second, self.root, confirm=True)
        with patch.object(api.time, 'time', return_value=self.now + 3601):
            expired, status = self.pinned.load()
            self.assertEqual(expired, [])
            self.assertEqual(status['state'], 'stale')
        self.assertEqual(len(self.pinned.load()[0]), 128)
        ranked = self.first.directory / 'ranked.json'
        original = ranked.read_bytes()
        ranked.write_bytes(original.replace(b'first-', b'other-'))
        rows, status = self.pinned.load()
        self.assertEqual(rows, [])
        self.assertEqual(status['reader_detail'], 'E_STATE_SNAPSHOT_MANIFEST')
        ranked.write_bytes(original)
        self.assertEqual(len(self.pinned.load()[0]), 128)
        meta = self.first.directory / 'status.json'
        payload = json.loads(meta.read_bytes())
        payload['generation'] = self.second.generation
        meta.write_text(json.dumps(payload), encoding='utf-8')
        self.assertEqual(self.pinned.load()[1]['reader_detail'], 'E_STATE_SNAPSHOT_MIXED')


class SoakHarnessTests(unittest.TestCase):
    def test_local_readers_switch_generation_and_stop(self):
        with patch.object(soak, 'rss_mib', return_value=80):
            report = soak.benchmark(seconds=2, rows=128, rps=8, switch_s=1)
        self.assertTrue(report['ok'], report)
        self.assertEqual((report['switches'], report['loads']), (1, 2))
        self.assertEqual(report['statuses'], {'200': report['http']['requests']})
        self.assertGreater(report['repeat']['requests'], 0)
        self.assertGreaterEqual(report['during_load']['requests'], 2)
        self.assertTrue(report['server_stopped'])

    def test_memory_stop_and_load_bounds(self):
        with patch.object(soak, 'rss_mib', return_value=120):
            result = soak.benchmark(seconds=10, rows=64, budget_mib=100)
        self.assertFalse(result['ok'])
        self.assertEqual(result['http']['requests'], 0)
        self.assertTrue(result['server_stopped'])
        for option in (dict(seconds=0), dict(rows=1_000_000), dict(rps=100), dict(switch_s=0)):
            with self.assertRaises(ValueError):
                soak.benchmark(**option)
