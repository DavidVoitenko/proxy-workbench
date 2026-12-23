"""Detailed publication data stays exact while the worker reuses sample offsets."""
import hashlib
import json
from pathlib import Path
import socket
import unittest
from unittest.mock import patch

from proxy_workbench.base.storage import db
from proxy_workbench.proxies.export import service as exportsvc
from proxy_workbench.proxies.jobs import runner as jobrunner, store as jobs
from proxy_workbench.proxies.checks import engine as proxytool
from tests.proxies.checks.test_scan_reuse_performance import database, PROFILE, SAMPLES


class SampleIndexTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.object(socket.socket, 'connect', side_effect=AssertionError('unexpected network')))
        self.conn, self.proxies = self.enterContext(database(8))
        self.home = Path(self.conn.execute('PRAGMA database_list').fetchone()[2]).parent
        self.directory = self.home / 'exports'
        self.worker = jobrunner.JobRunner(self.home)
        self.addCleanup(self.worker.stop)
        self.store = jobs.JobStore(self.conn)
        self.scope = jobs.Scope(db.PUBLIC_COLLECTION_ID, PROFILE, 1)
        self.enterContext(patch.object(exportsvc, 'resolve_client_target',
                                       return_value=exportsvc.resolve_client_target(environ={})))

    def publish(self, expected_state='succeeded'):
        job = self.store.submit('export', self.scope)
        result, = self.worker.run_pending()
        self.assertEqual((result['state'], result['job_id']), (expected_state, job.id))
        return result

    def test_execution_checkpoint_only_keeps_export_counters_and_identity(self):
        result = self.publish()
        state = self.store.checkpoint(result['job_id'], 'execution')['state']
        self.assertEqual(state['generation'], proxytool.current_generation_name(self.directory))
        self.assertEqual((state['exported'], state['checked'], state['requests'], state['bytes']), (8, 8, 0, 0))
        self.assertIn('credentials', result['result'])
        self.assertIn('compat', result['result'])
        self.assertTrue({'credentials', 'compat', 'targets', 'directory', 'manifest'}.isdisjoint(state))
        self.assertFalse(any(isinstance(value, (list, dict)) for value in state.values()))
        with self.assertRaises(jobs.Validation):
            self.store.save_checkpoint(result['job_id'], 'unsafe', {'nested': {'credentials': 'synthetic'}})

    def test_warm_worker_only_expands_new_or_changed_payloads(self):
        self.publish()
        self.assertEqual(len(self.worker._sample_spans), 8)
        decode = json.loads
        expanded = []

        def observe(text, *args, **kwargs):
            result = decode(text, *args, **kwargs)
            if isinstance(result, dict) and isinstance(result.get('samples'), list):
                expanded.append(result['proxy'])
            return result

        with patch.object(json, 'loads', observe):
            self.publish()
            self.assertEqual(expanded, [])
            address = self.proxies[0]
            raw = self.conn.execute('SELECT payload FROM results WHERE proxy=?', (address,)).fetchone()[0]
            self.conn.execute('UPDATE results SET payload=? WHERE proxy=?',
                              (raw.replace('"ms": 23', '"ms": 97', 1), address))
            self.publish()
            self.assertEqual(expanded, [address])
            self.publish()
            self.assertEqual(expanded, [address])
            self.assertNotIn(hashlib.sha256(raw.encode()).digest(), self.worker._sample_spans)
        stored = {r['proxy']: r for r in exportsvc.load_snapshot(self.directory).rows}
        self.assertEqual(stored[address]['samples'][0]['ms'], 97)
        self.assertEqual(stored[self.proxies[1]]['samples'], SAMPLES)

    def test_index_is_bounded_contains_no_payloads_and_is_discarded_on_stop(self):
        with patch.object(proxytool, '_MAX_SAMPLE_SPANS', 3):
            for _ in range(2):
                self.publish()
                self.assertEqual(len(self.worker._sample_spans), 3)
                for key, bounds in self.worker._sample_spans.items():
                    self.assertIs(type(key), bytes)
                    self.assertEqual(len(key), 32)
                    self.assertEqual(len(bounds), 2)
                    self.assertTrue(all(type(i) is int for i in bounds))
                self.assertEqual(len(exportsvc.load_snapshot(self.directory).rows), len(self.proxies))
        self.worker.stop()
        self.assertEqual(self.worker._sample_spans, {})

    def test_bad_input_and_access_metadata_are_rechecked_even_after_a_cache_hit(self):
        self.publish()
        bad, secret, changed = self.proxies[:3]
        self.conn.execute("UPDATE results SET payload=payload || char(0) || 'x' WHERE proxy=?", (bad,))
        self.conn.execute("UPDATE results SET payload=json_set(payload,'$.token','synthetic-private') "
                          "WHERE proxy=?", (secret,))
        self.conn.execute("UPDATE results SET payload=json_set(payload,'$.access_revision',2) "
                          "WHERE proxy=?", (changed,))
        for _ in range(2):
            self.publish('partial')
            snapshot = exportsvc.load_snapshot(self.directory)
            self.assertCountEqual([row['proxy'] for row in snapshot.rows], set(self.proxies) - {bad, changed})
            self.assertNotIn('synthetic-private', json.dumps(snapshot.rows))

    def test_midstream_failure_keeps_previous_generation_and_cleans_incomplete_files(self):
        self.publish()
        pointer = exportsvc.read_pointer(self.directory)
        generations = set((self.directory / 'generations').iterdir())

        def interrupted(rows):
            yield '[\n'
            raise OSError('synthetic disk failure')

        with patch.object(exportsvc, '_ranked_blocks', interrupted):
            job = self.store.submit('export', self.scope)
            result, = self.worker.run_pending()
            self.assertEqual((result['state'], self.store.job(job.id).state), ('failed', 'failed'))
        self.assertEqual(set((self.directory / 'generations').iterdir()), generations)
        self.assertEqual(exportsvc.load_snapshot(self.directory).generation, pointer.generation)
        self.publish()
        self.assertNotEqual(exportsvc.read_pointer(self.directory).generation, pointer.generation)

    def test_streamed_utf8_and_manifest_match_a_single_json_document(self):
        for i, address in enumerate(self.proxies):
            raw = self.conn.execute('SELECT payload FROM results WHERE proxy=?', (address,)).fetchone()[0]
            row = json.loads(raw)
            samples = row.pop('samples')
            samples[0]['message'] = ('замер 😀 %d' % i) * 7500
            samples[0]['nested'] = {'samples': ['quoted "samples": null']}
            row = dict(samples=samples, **row) if i % 2 else dict(row, samples=samples)
            self.conn.execute('UPDATE results SET payload=? WHERE proxy=?',
                              (json.dumps(row, ensure_ascii=False), address))
        for _ in range(2):
            self.publish()
            snapshot = exportsvc.load_snapshot(self.directory)
            expected = ('[\n' + ',\n'.join(json.dumps(r, ensure_ascii=False) for r in snapshot.rows) + '\n]\n').encode()
            self.assertGreater(len(expected), 512 * 1024)
            self.assertEqual((self.directory / 'ranked.json').read_bytes(), expected)
            self.assertEqual(snapshot.manifest['ranked.json'],
                             {'sha256': hashlib.sha256(expected).hexdigest(), 'bytes': len(expected)})
