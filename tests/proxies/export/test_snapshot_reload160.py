"""Public snapshot switches must release old data and fully verify new rows."""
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


class SnapshotReloadTests(unittest.TestCase):
    def setUp(self):
        attempts = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, attempts, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.now = NOW
        self.enterContext(patch.object(api.time, 'time', lambda: self.now))
        self.reader = api.Exports(self.home)

    def publish(self, prefix, count=640):
        rows = (dict(ws.measurement(f'http://{prefix}-{i}.invalid:8080', now=NOW, age=10,
                                    valid_for=20 + i // 100, country='DE' if i % 2 else 'FR'),
                     provider={'name': 'Проверка', 'samples': [i, None]},
                     source_keys=[prefix, str(i)]) for i in range(count))
        artifact = exportsvc.write_snapshot(
            self.home, rows, scope=exportsvc.ExportScope(core.Scope('public-base', ws.profile_id(), 1)),
            now=NOW, options=exportsvc.ExportOptions(readonly=False),
            client=exportsvc.resolve_client_target(environ={}))
        exportsvc.publish(artifact, self.home, confirm=True)
        return artifact

    def test_one_verified_read_releases_previous_view_before_decoding_each_replacement(self):
        original = exportsvc.load_snapshot
        previous = None
        loaded = []

        def observe(*args, **kwargs):
            if previous is not None:
                self.assertIsNone(previous())
                self.assertFalse(self.reader.rows)
            self.assertTrue(kwargs['verify'])
            loaded.append(kwargs['generation'])
            return original(*args, **kwargs)

        with patch.object(exportsvc, 'load_snapshot', observe):
            for prefix in ('first', 'second', 'third', 'fourth'):
                artifact = self.publish(prefix)
                previous = weakref.ref(self.reader._cached) if self.reader._cached is not None else None
                with patch.object(api, 'time_state_of', wraps=api.time_state_of) as timing:
                    rows, status = self.reader.load()
                    self.assertEqual(timing.call_count, 7)
                self.assertEqual(len(rows), 640)
                self.assertEqual(status['generation'], artifact.generation)
                self.assertEqual(rows[-1]['source_keys'], [prefix, '639'])
                self.assertEqual(self.reader._view().until, NOW + 10)
                self.assertEqual(loaded[-1], artifact.generation)
            self.assertEqual(len(loaded), 4)
            self.now += 10
            self.assertEqual(len(self.reader.load()[0]), 540)
            self.now -= 10
            self.assertEqual(len(self.reader.load()[0]), 640)
            self.assertEqual(len(loaded), 4)

    def test_equal_boolean_and_numeric_clock_fields_never_share_a_decision(self):
        clocks = [(1, NOW + 1), (True, NOW + 1), (1, NOW + 1), (NOW, 1),
                  (NOW, True), (NOW, None), (NOW, []), (NOW, {}), (NOW + 2, NOW + 9)]
        records = [dict(proxy=f'http://row-{i}.invalid:8080', checked_at=start, valid_until=end,
                        history=dict(checks=1, passes=1)) for i, (start, end) in enumerate(clocks)]
        (self.home / 'ranked.json').write_text(json.dumps(records), encoding='utf-8')
        for self.now in (NOW, NOW + 1, NOW + 2, NOW - 1):
            view = self.reader._view()
            expected = [api.public_row(row, now=self.now) for row in records]
            for item, reference in zip(view.rows, expected, strict=True):
                for key in ('freshness', 'time_state', 'ttl_backfilled'):
                    self.assertEqual(item[key], reference[key])
            self.assertEqual([row['proxy'] for row in view.fresh],
                             [row['proxy'] for row in expected if row['freshness'] == 'fresh'])

    def test_short_attempts_are_dropped_between_batches_and_late_errors_are_refused(self):
        artifact = self.publish('short')
        ranked = artifact.directory / 'ranked.json'
        full = exportsvc.load_snapshot(self.home)
        expected = tuple({k: v for k, v in row.items() if k != 'samples'} for row in full.rows)
        decode = json.loads
        batches = []

        def observe(raw, *args, **kwargs):
            result = decode(raw, *args, **kwargs)
            if isinstance(result, list):
                if batches:
                    self.assertNotIn('samples', batches[-1])
                batches.append(result[-1])
            return result

        with patch.object(json, 'loads', observe):
            self.assertEqual(exportsvc.load_snapshot(self.home, include_samples=False).rows, expected)
        self.assertGreater(len(batches), 1)
        self.assertEqual(len(self.reader.load()[0]), len(full.rows))
        prefix, marker, tail = ranked.read_bytes().rpartition(b'"attempt": 1')
        self.assertTrue(marker)
        ranked.write_bytes(prefix + b'"attempt": 9' + tail)
        rows, status = self.reader.load()
        self.assertEqual((rows, status['reader_detail']), ([], 'E_STATE_SNAPSHOT_MANIFEST'))
        ranked.write_bytes(prefix + b'"attempt": ?' + tail)
        with self.assertRaises(ValueError):
            exportsvc.load_snapshot(self.home, verify=False, include_samples=False)
        self.assertEqual(self.reader.load()[0], [])

    def test_nested_delimiter_in_valid_input_uses_whole_document_fallback(self):
        artifact = self.publish('nested')
        ranked = artifact.directory / 'ranked.json'
        raw = ranked.read_bytes()
        # The first candidate separator is inside an array of metadata.
        end = raw.index(b'},\n{', 64 * 1024 + 1)
        raw = raw[:end] + b',"tags":[{"a":1},\n{"b":2}]' + raw[end:]
        ranked.write_bytes(raw)
        self.assertIsNone(exportsvc._summary_records(raw, allow_short_rows=True))
        rows = exportsvc.load_snapshot(self.home, verify=False, include_samples=False).rows
        self.assertEqual([row['tags'] for row in rows if 'tags' in row], [[{'a': 1}, {'b': 2}]])
        self.assertEqual(len(rows), 640)
