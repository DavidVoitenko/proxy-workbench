"""Integrity, compatibility and decoding cost of a new API generation."""
import json
from pathlib import Path
import sqlite3
import sys
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench.web.api import server as api
from proxy_workbench.base import admission as core
from proxy_workbench.proxies.export import service as exportsvc
from tests.support import web_support as ws


class CompactReadTests(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.now = 1_800_000_000
        self.enterContext(patch.object(api.time, 'time', lambda: self.now))
        samples = [dict(attempt=n, ms=17, ok=True, status=200, target=0, note='fixture' * 8)
                   for n in range(24)]
        self.rows = [ws.measurement(f'http://192.0.2.1:{10000+i}', now=self.now, samples=samples)
                     for i in range(128)]
        scope = exportsvc.ExportScope(identity=core.Scope('public-base', ws.profile_id(), 1))
        artifact = exportsvc.write_snapshot(self.home, self.rows, scope=scope, now=self.now,
                                            options=exportsvc.ExportOptions(readonly=False))
        exportsvc.publish(artifact, self.home, confirm=True)
        self.ranked = artifact.directory / 'ranked.json'

    def test_api_verifies_the_same_bytes_it_decodes_without_expanding_samples(self):
        original_open, decode = Path.open, json.loads
        reads, full_decodes = [], []

        def observe(path, *args, **kwargs):
            if path == self.ranked:
                reads.append(path)
            return original_open(path, *args, **kwargs)

        def parse(raw, *args, **kwargs):
            result = decode(raw, *args, **kwargs)
            if isinstance(result, list):
                full_decodes.extend(r for r in result if isinstance(r, dict) and 'samples' in r)
            return result

        reader = api.Exports(self.home)
        with patch.object(Path, 'open', observe), patch.object(json, 'loads', parse):
            for _ in range(3):
                fresh, status = reader.load()
                self.assertEqual((len(fresh), status['available']), (128, 128))
        self.assertEqual(reads, [self.ranked])
        self.assertEqual(len(full_decodes), 0)
        self.assertEqual(exportsvc.load_snapshot(self.home).rows[0]['samples'], self.rows[0]['samples'])

    def test_missing_json_extension_falls_back_to_complete_python_validation(self):
        original = exportsvc.load_snapshot(self.home)
        expected = tuple({k: v for k, v in row.items() if k != 'samples'} for row in original.rows)
        with patch.object(sqlite3, 'connect', side_effect=sqlite3.OperationalError('unavailable')) as connect:
            fallback = exportsvc.load_snapshot(self.home, include_samples=False)
        connect.assert_called_once()
        self.assertEqual(fallback.rows, expected)
        self.assertEqual(fallback.manifest, original.manifest)
        self.assertEqual(fallback.rows, exportsvc.load_snapshot(self.home, include_samples=False).rows)

    def test_damaged_separator_or_hidden_invalid_value_is_not_silently_removed(self):
        raw = self.ranked.read_bytes()
        cases = [raw.replace(b'},\n{', b'}\n{', 1),
                 raw.replace(b'},\n{', b'},,\n{', 1),
                 raw.replace(b'},\n{', b'}\x00garbage},\n{', 1),
                 raw.replace(b'"ms": 17', b'"ms": 17x', 1),
                 raw.replace(b'"ms": 17', b'"ms": [1,]', 1)]
        limit = sys.get_int_max_str_digits()
        if limit:
            cases.append(raw.replace(b'"ms": 17', b'"ms": ' + b'9' * (limit + 1), 1))
        for index, corrupted in enumerate(cases):
            with self.subTest(case=index):
                self.assertNotEqual(corrupted, raw)
                self.ranked.write_bytes(corrupted)
                with self.assertRaises(ValueError):
                    exportsvc.load_snapshot(self.home, verify=False, include_samples=False)
        self.ranked.write_bytes(raw.replace(b'"ms": 17', b'"ms": ' + b'[' * 1200 + b']' * 1200, 1))
        rows, status = api.Exports(self.home).load()
        self.assertEqual((rows, status['reader_state']), ([], 'broken'))
