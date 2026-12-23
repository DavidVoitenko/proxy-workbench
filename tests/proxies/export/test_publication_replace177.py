"""Cold API reads and complete replacements with repeated measurement fields."""
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.web.api import server as api
from proxy_workbench.base import admission as core
from proxy_workbench.proxies.export import service as exportsvc
from tests.support import web_support as ws
from tests.support.offline_guard import offline_network


NOW = 1_800_000_000
ROWS = 720


class PublicationReplacement(unittest.TestCase):
    def setUp(self):
        requests = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, requests, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.root = self.home / 'exports'
        self.reader = api.Exports(self.root)
        self.now = NOW
        self.enterContext(patch.object(api.time, 'time', lambda: self.now))

    def publish(self, prefix):
        records = (dict(ws.measurement(f'http://{prefix}-{i}.invalid:8080', now=NOW, age=1,
                                       valid_for=20 if i % 2 else 5, country='DE' if i % 2 else 'FR'),
                        source_keys=['one'], provider={'name': 'Проверка "адреса"\n' + prefix})
                   for i in range(ROWS))
        item = exportsvc.write_snapshot(
            self.root, records, scope=exportsvc.ExportScope(core.Scope('public-base', ws.profile_id(), 1)),
            now=NOW, options=exportsvc.ExportOptions(readonly=False),
            client=exportsvc.resolve_client_target(environ={}))
        exportsvc.publish(item, self.root, confirm=True)
        return item.directory / 'ranked.json'

    def replace(self, path, raw):
        path.write_bytes(raw)
        for metadata in (path.parent / 'status.json', self.root / 'current.json'):
            status = json.loads(metadata.read_bytes())
            status['manifest'][path.name] = dict(bytes=len(raw), sha256=hashlib.sha256(raw).hexdigest())
            metadata.write_text(json.dumps(status), encoding='utf-8')

    def test_one_verified_load_for_four_clients_with_all_new_addresses(self):
        self.publish('before')
        server = api.make_api_server(self.home, host='127.0.0.1', port=0, token='local-fixture',
                                     execute_jobs=False)
        thread = threading.Thread(target=server.serve_forever, args=(.02,), daemon=True)
        thread.start()
        self.addCleanup(thread.join, 5)
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        with httpx.Client(base_url=f'http://127.0.0.1:{server.server_port}', trust_env=False,
                          timeout=10, headers={'Authorization': 'Bearer local-fixture'}) as client:
            self.assertEqual(client.get('/status').json()['available'], ROWS)
            before = server.exports._view()
            path = self.publish('after')
            original = json.loads
            batches = []
            barrier = threading.Barrier(4)

            def read():
                barrier.wait(timeout=5)
                response = client.get('/proxies?country=DE&limit=16')
                response.raise_for_status()
                return response.json()

            def decode(text, *args, **kwargs):
                result = original(text, *args, **kwargs)
                if isinstance(result, list) and result and 'samples' in result[0]:
                    batches.append(len(result))
                return result

            with (patch.object(json, 'loads', decode),
                  patch.object(exportsvc, 'load_snapshot', wraps=exportsvc.load_snapshot) as load,
                  ThreadPoolExecutor(max_workers=4) as pool):
                requests = [pool.submit(read) for _ in range(4)]
                answers = [task.result() for task in requests]
            load.assert_called_once()
            self.assertTrue(load.call_args.kwargs['verify'])
            self.assertGreater(len(server.exports._block_index), 10)
            self.assertEqual(len(batches), 1)
            self.assertLess(batches[0], ROWS // 4)
            expected = tuple(api.public_row(row, NOW) for row in exportsvc.load_snapshot(self.root).rows)
            after = server.exports._view()
            self.assertEqual(after.rows, expected)
            self.assertTrue(all('before-' in row['proxy'] for row in before.fresh))
            for body in answers:
                self.assertEqual(body['generation'], path.parent.name)
                self.assertEqual(body['proxies'], list(expected[1:32:2]))
            self.assertIsNot(after.rows[-1]['provider'], after.rows[-3]['provider'])
            self.now += 4
            self.assertEqual(client.get('/status').json()['available'], ROWS // 2)
            self.assertEqual(len(after.fresh), ROWS)
            self.now = NOW
            self.assertEqual(client.get('/status').json()['available'], ROWS)

    def test_late_metadata_change_and_escaped_address_match_normal_decoding(self):
        path = self.publish('current')
        lines = path.read_bytes().split(b'\n')
        lines[400] = lines[400].replace(b'current-', b'current-\\u0061')
        lines[600] = lines[600].replace(b'"access_revision": 1', b'"access_revision": true')
        lines[601] = lines[601].replace(b'"provider": ', b'"generation": "other", "provider": ')
        lines[602] = lines[602].replace(b'"provider": ', b'"proxy": "http://last.invalid:80", "provider": ')
        self.replace(path, b'\n'.join(lines))
        view = self.reader._view()
        expected = tuple(api.public_row(row, NOW) for row in exportsvc.load_snapshot(self.root).rows)
        self.assertEqual(view.rows, expected)
        self.assertIn('current-a399', view.rows[399]['proxy'])
        self.assertEqual(view.rows[601]['host'], 'last.invalid')
        self.assertEqual(view.stability_candidates[598:602], b'\x01\x00\x00\x01')
        self.assertFalse(self.reader._block_index)

    def test_bad_address_or_separator_never_joins_two_valid_rows(self):
        path = self.publish('item')
        raw = path.read_bytes()
        for before, after in ((b'item-600.', b'item-\\z600.'),
                              (b'},\n{"proxy": "http://item-600.', b'}\n{"proxy": "http://item-600.')):
            with self.subTest(before=before):
                self.assertIn(before, raw)
                self.replace(path, raw.replace(before, after))
                rows, status = self.reader.load()
                self.assertEqual((rows, status['reader_state']), ([], 'broken'))
                self.assertFalse(self.reader._block_index)

    def test_recognized_row_still_needs_the_manifest_and_valid_attempts(self):
        path = self.publish('rows')
        raw = path.read_bytes()
        # A valid, same-length address change inside a repeated batch.
        path.write_bytes(raw.replace(b'rows-600.', b'rows-bad.'))
        self.assertEqual(self.reader.load()[1]['reader_detail'], 'E_STATE_SNAPSHOT_MANIFEST')
        path.write_bytes(raw)
        self.assertEqual(len(self.reader.load()[0]), ROWS)
        path = self.publish('next')
        companion = path.with_name('proxies.txt')
        contents = companion.read_bytes()
        companion.write_bytes(contents.replace(b'next-600.', b'next-bad.'))
        self.assertEqual(self.reader.load()[1]['reader_detail'], 'E_STATE_SNAPSHOT_MANIFEST')
        companion.write_bytes(contents)
        self.assertEqual(len(self.reader.load()[0]), ROWS)
        prefix, marker, suffix = path.read_bytes().rpartition(b'"attempt": 1')
        self.assertTrue(marker)
        self.replace(path, prefix + b'"attempt": ?' + suffix)
        rows, status = self.reader.load()
        self.assertEqual((rows, status['reader_state']), ([], 'broken'))
        self.assertFalse(self.reader._block_index)
