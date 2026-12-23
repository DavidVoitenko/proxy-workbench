"""One checked stream per published ranking, with an all-or-nothing fallback."""
import hashlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import weakref

from proxy_workbench.web.api import server as api
from proxy_workbench.base import admission as core
from proxy_workbench.proxies.export import service as exportsvc
from tests.support import web_support as ws
from tests.support.offline_guard import offline_network


NOW = 1_800_000_000


class SnapshotStreamTests(unittest.TestCase):
    def setUp(self):
        attempts = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, attempts, [])
        self.enterContext(patch.object(api.time, 'time', lambda: NOW))
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.reader = api.Exports(self.home)

    def publish(self, prefix='item'):
        rows = (dict(ws.measurement(f'http://{prefix}-{i}.invalid:8080', now=NOW, age=2,
                                    country='DE' if i % 2 else 'FR'),
                     network_id='default' if i % 3 else 'other',
                     provider={'name': 'Проверка', 'samples': [i]}) for i in range(720))
        artifact = exportsvc.write_snapshot(
            self.home, rows, scope=exportsvc.ExportScope(core.Scope('public-base', ws.profile_id(), 1)),
            now=NOW, options=exportsvc.ExportOptions(readonly=False),
            client=exportsvc.resolve_client_target(environ={}))
        exportsvc.publish(artifact, self.home, confirm=True)
        return artifact.directory / 'ranked.json'

    def replace(self, path, raw):
        path.write_bytes(raw)
        for metadata in (path.parent / 'status.json', self.home / 'current.json'):
            body = json.loads(metadata.read_bytes())
            body['manifest'][path.name] = dict(bytes=len(raw), sha256=hashlib.sha256(raw).hexdigest())
            metadata.write_bytes(json.dumps(body).encode())

    def test_one_bounded_read_and_no_second_list_pinning_the_source_rows(self):
        path = self.publish()
        raw = path.read_bytes()
        reads = []
        original_open, decode, project = Path.open, json.loads, api.public_row
        refs = []

        class History(dict):
            pass

        class Stream(io.BytesIO):
            def read(self, size=-1):
                reads.append(size)
                return super().read(size)

            def readline(self, size=-1):
                reads.append(size)
                return super().readline(size)

            def seek(self, *args):
                raise AssertionError('unexpected second pass')

        def opened(file, *args, **kwargs):
            if file == path:
                reads.append('open')
                return Stream(raw)
            return original_open(file, *args, **kwargs)

        def parse(*args, **kwargs):
            rows = decode(*args, **kwargs)
            if isinstance(rows, list) and rows:
                rows[0]['history'] = History(rows[0]['history'])
                refs.append(weakref.ref(rows[0]['history']))
            return rows

        def observe(row, *args, **kwargs):
            if row['proxy'] == 'http://item-719.invalid:8080':
                self.assertGreater(len(refs), 2)
                self.assertIsNone(refs[0]())
            return project(row, *args, **kwargs)

        with patch.object(Path, 'open', opened), patch.object(json, 'loads', parse), \
                patch.object(api, 'public_row', observe):
            view = self.reader._view()
            self.assertIs(view, self.reader._view())
        self.assertEqual(reads.count('open'), 1)
        self.assertTrue(all(0 < n <= 65536 for n in reads[1:]))
        self.assertEqual(view.stability_candidates, bytes(i % 3 != 0 for i in range(720)))
        self.assertEqual(view.rows, tuple(project(row, NOW) for row in json.loads(raw)))

    def test_manifest_covers_already_decoded_bytes_even_if_the_file_is_repaired(self):
        path = self.publish()
        raw = path.read_bytes()
        position = raw.index(b'"attempt": 1') + len(b'"attempt": ')
        with path.open('r+b') as file:
            file.seek(position)
            file.write(b'9')
        original = json.loads
        repaired = False

        def repair(*args, **kwargs):
            nonlocal repaired
            rows = original(*args, **kwargs)
            if isinstance(rows, list) and not repaired:
                with path.open('r+b') as file:
                    file.seek(position)
                    file.write(b'1')
                repaired = True
            return rows

        with patch.object(json, 'loads', repair):
            rows, status = self.reader.load()
        self.assertTrue(repaired)
        self.assertEqual((rows, status['reader_detail']), ([], 'E_STATE_SNAPSHOT_MANIFEST'))
        self.assertEqual(len(api.Exports(self.home).load()[0]), 720)

    def test_switch_during_decode_is_pinned_only_for_the_in_flight_reader(self):
        first = self.publish('one')
        decode = json.loads
        second = None

        def switch(*args, **kwargs):
            nonlocal second
            rows = decode(*args, **kwargs)
            if isinstance(rows, list) and second is None:
                second = self.publish('two')
            return rows

        with patch.object(json, 'loads', switch):
            before = self.reader._view()
        after = self.reader._view()
        for view, path, name in ((before, first, 'one'), (after, second, 'two')):
            self.assertEqual(view.status['generation'], path.parent.name)
            self.assertEqual(len(view.fresh), 720)
            self.assertTrue(all(row['proxy'].startswith(f'http://{name}-') for row in view.fresh))

    def test_verified_fallback_discards_earlier_batches_and_rejects_bad_tails(self):
        path = self.publish()
        raw = path.read_bytes()
        cut = raw.index(b'},\n{', 64 * 1024 + 1)
        nested = raw[:cut] + b',"more":[{"v":1},\n{"v":2}]' + raw[cut:]
        self.replace(path, nested)
        rows = exportsvc.load_snapshot(self.home, include_samples=False).rows
        self.assertEqual(len(rows), 720)
        self.assertEqual([r['more'] for r in rows if 'more' in r], [[{'v': 1}, {'v': 2}]])
        self.assertEqual(len(self.reader.load()[0]), 720)
        for bad in (raw[:-3], raw[:-3] + b',\n', raw + b'[]', raw[:-3] + b',null]\n',
                    raw[:raw.rindex(b'"attempt": 1')] + b'"attempt": ?}]}\n]\n'):
            with self.subTest(tail=bad[-18:]):
                self.replace(path, bad)
                rows, status = self.reader.load()
                self.assertEqual((rows, status['reader_state']), ([], 'broken'))

    def test_ending_and_multibyte_text_can_cross_any_read_boundary(self):
        raw = '[\n{"text":"ёжик"},\n{"samples":[{"id":2}]}\n]\n'.encode()
        for split in range(3, len(raw) + 1):
            with self.subTest(offset=split), io.BytesIO(raw) as stream:
                digest = hashlib.sha256()
                rows = exportsvc._short_summaries(stream, stream.read(split), digest)
                self.assertEqual(rows, [{'text': 'ёжик'}, {}])
                self.assertEqual(digest.digest(), hashlib.sha256(raw).digest())
