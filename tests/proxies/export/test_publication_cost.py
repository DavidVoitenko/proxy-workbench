"""Reading one publication must not repeat pointer work that cannot have changed.

Synthetic generations only, written to a temporary directory and served on
loopback under ``offline_network()``.
"""
from contextlib import contextmanager
import importlib.util
import json
import os
from pathlib import Path
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.web.api import server as api
from proxy_workbench.proxies.export import service as exportsvc
from proxy_workbench.proxies.checks import engine as proxytool
from tests.support.offline_guard import offline_network

spec = importlib.util.spec_from_file_location(
    'workbench_api_soak_fixture', Path(__file__).resolve().parents[3] / 'packaging' / 'benchmark_api_soak.py')
soak = importlib.util.module_from_spec(spec)
spec.loader.exec_module(soak)

ROWS = 24
READERS = 6


class PointerCostTests(unittest.TestCase):
    def setUp(self):
        attempts = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, attempts, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.root = self.home / 'exports'
        self.real_now = time.time()
        self.first = soak._snapshot(self.root, 'first', ROWS, self.real_now)
        self.second = soak._snapshot(self.root, 'second', ROWS, self.real_now)
        exportsvc.publish(self.first, self.root, confirm=True)
        self.pointer = self.root / exportsvc.POINTER_NAME

    @contextmanager
    def settled_clock(self, seconds=60):
        """The reader's clock, moved past the pointer's settle window."""
        with patch.object(api.time, 'time', return_value=self.real_now + seconds):
            yield

    @contextmanager
    def counted(self):
        calls = {'pointer': 0, 'digest': 0, 'snapshot': []}
        pointer, digest, snapshot = api.proxytool_export_manifest, api._manifest_digest, exportsvc.load_snapshot

        def read_pointer(*args, **kwargs):
            calls['pointer'] += 1
            return pointer(*args, **kwargs)

        def hash_manifest(*args, **kwargs):
            calls['digest'] += 1
            return digest(*args, **kwargs)

        def load(*args, **kwargs):
            calls['snapshot'].append(kwargs.get('verify'))
            return snapshot(*args, **kwargs)

        with patch.object(api, 'proxytool_export_manifest', read_pointer), \
                patch.object(api, '_manifest_digest', hash_manifest), \
                patch.object(exportsvc, 'load_snapshot', load):
            yield calls

    def generation_of(self, reader):
        rows, status = reader.load()
        return status['generation'], rows

    def test_settled_pointer_is_parsed_and_hashed_once(self):
        reader = api.Exports(self.root)
        with self.settled_clock(), self.counted() as calls:
            for _ in range(25):
                generation, rows = self.generation_of(reader)
                self.assertEqual(generation, self.first.generation)
                self.assertEqual(len(rows), ROWS)
        self.assertEqual((calls['pointer'], calls['digest'], calls['snapshot']), (1, 1, [True]))

    def test_fresh_pointer_is_read_on_every_request_inside_the_settle_window(self):
        # A coarse file-system clock can hide a same-size rewrite made in the
        # same tick, so a just-written pointer is never trusted by its stamp.
        reader = api.Exports(self.root)
        with patch.object(api.time, 'time', return_value=os.stat(self.pointer).st_mtime + 1), \
                self.counted() as calls:
            for _ in range(5):
                self.assertEqual(self.generation_of(reader)[0], self.first.generation)
        self.assertEqual(calls['pointer'], 5)
        self.assertEqual(calls['snapshot'], [True])

    def test_concurrent_readers_switch_together_with_one_verified_load_per_publication(self):
        reader = api.Exports(self.root)
        seen, errors = [], []
        with self.settled_clock():
            reader.load()
            with self.counted() as calls:
                for current in (self.second, self.first, self.second):
                    exportsvc.publish(current, self.root, confirm=True)
                    barrier = threading.Barrier(READERS)

                    def read():
                        try:
                            barrier.wait(5)
                            for _ in range(3):
                                rows, status = reader.load()
                                seen.append((status['generation'], {row['proxy'].split('-')[0] for row in rows}))
                        except Exception as exc:  # reported below, in the test thread
                            errors.append(exc)

                    threads = [threading.Thread(target=read) for _ in range(READERS)]
                    for thread in threads:
                        thread.start()
                    for thread in threads:
                        thread.join(10)
                    expected = (current.generation, {'http://' + ('first' if current is self.first else 'second')})
                    self.assertEqual(seen[-READERS * 3:], [expected] * (READERS * 3))
        self.assertEqual(errors, [])
        # One pointer parse and one checksum-verified decode for each publication,
        # however many readers raced for it.
        self.assertEqual(calls['pointer'], 3)
        self.assertEqual(calls['digest'], 3)
        self.assertEqual(calls['snapshot'], [True, True, True])

    def test_in_place_pointer_edit_with_the_same_size_is_noticed(self):
        exportsvc.publish(self.second, self.root, confirm=True)
        second = self.pointer.read_bytes().rstrip()
        exportsvc.publish(self.first, self.root, confirm=True)
        first = self.pointer.read_bytes().rstrip()
        width = max(len(first), len(second))
        self.pointer.write_bytes(first.ljust(width))  # JSON allows trailing whitespace
        inode = os.stat(self.pointer).st_ino
        reader = api.Exports(self.root)
        with self.settled_clock():
            self.assertEqual(self.generation_of(reader)[0], self.first.generation)
            self.assertEqual(self.generation_of(reader)[0], self.first.generation)
            with open(self.pointer, 'r+b') as handle:
                handle.write(second.ljust(width))
            self.assertEqual((os.stat(self.pointer).st_ino, os.stat(self.pointer).st_size), (inode, width))
            generation, rows = self.generation_of(reader)
            self.assertEqual(generation, self.second.generation)
            self.assertTrue(all(row['proxy'].startswith('http://second-') for row in rows))

    def test_unreadable_pointer_and_damaged_generation_are_still_refused(self):
        reader = api.Exports(self.root)
        with self.settled_clock():
            self.assertEqual(self.generation_of(reader)[0], self.first.generation)
            original = self.pointer.read_bytes()
            temporary = self.root / 'pointer.tmp'
            temporary.write_text('{not json', encoding='utf-8')
            os.replace(temporary, self.pointer)
            for _ in range(2):
                rows, status = reader.load()
                self.assertEqual((rows, status['reader_detail']), ([], 'E_STATE_NO_SNAPSHOT'))
            temporary.write_bytes(original)
            os.replace(temporary, self.pointer)
            self.assertEqual(len(self.generation_of(reader)[1]), ROWS)
            self.pointer.unlink()
            self.assertEqual(reader.load()[1]['reader_detail'], 'E_STATE_NO_SNAPSHOT')
            temporary.write_bytes(original)
            os.replace(temporary, self.pointer)
            self.assertEqual(len(self.generation_of(reader)[1]), ROWS)
            ranked = self.first.directory / 'ranked.json'
            ranked.write_bytes(ranked.read_bytes().replace(b'first-', b'other-'))
            rows, status = reader.load()
            self.assertEqual((rows, status['reader_detail']), ([], 'E_STATE_SNAPSHOT_MANIFEST'))


class LoopbackReadersTests(unittest.TestCase):
    def setUp(self):
        attempts = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, attempts, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        root = self.home / 'exports'
        now = time.time()
        self.snapshots = [soak._snapshot(root, name, ROWS, now) for name in ('amber', 'blue')]
        exportsvc.publish(self.snapshots[0], root, confirm=True)
        self.root = root
        self.enterContext(patch.object(api.time, 'time', return_value=now + 60))
        self.server = api.make_api_server(self.home, host='127.0.0.1', port=0, token='local-fixture',
                                          execute_jobs=False)
        thread = threading.Thread(target=self.server.serve_forever, args=(.02,), daemon=True)
        thread.start()
        self.addCleanup(thread.join, 5)
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.url = f'http://127.0.0.1:{self.server.server_port}'

    def test_status_and_country_reads_share_one_pointer_parse_per_publication(self):
        errors, answers = [], []

        def client(count):
            try:
                with httpx.Client(base_url=self.url, trust_env=False, timeout=5,
                                  headers={'Authorization': 'Bearer local-fixture'}) as http:
                    for _ in range(count):
                        status = http.get('/status')
                        page = http.get('/proxies', params={'country': 'DE', 'limit': 4})
                        if status.status_code != 200 or page.status_code != 200:
                            raise AssertionError((status.status_code, page.status_code))
                        body = page.json()
                        answers.append((status.json()['generation'], status.json()['available'],
                                        body['generation'], frozenset(row['country'] for row in body['proxies']),
                                        len(body['proxies'])))
            except Exception as exc:  # reported below, in the test thread
                errors.append(exc)

        parsed = []
        original = api.proxytool_export_manifest
        with patch.object(api, 'proxytool_export_manifest',
                          lambda *a, **k: parsed.append(1) or original(*a, **k)), \
                patch.object(exportsvc, 'load_snapshot', wraps=exportsvc.load_snapshot) as loads:
            for current in (self.snapshots[1], self.snapshots[0]):
                exportsvc.publish(current, self.root, confirm=True)
                answers.clear()
                threads = [threading.Thread(target=client, args=(4,)) for _ in range(4)]
                for thread in threads:
                    thread.start()
                for thread in threads:
                    thread.join(20)
                self.assertEqual(errors, [])
                self.assertEqual(set(answers), {(current.generation, ROWS, current.generation, frozenset({'DE'}), 4)})
        self.assertEqual(len(parsed), 2)
        self.assertEqual(loads.call_count, 2)
        self.assertTrue(all(call.kwargs['verify'] for call in loads.call_args_list))


if __name__ == '__main__':
    unittest.main()
