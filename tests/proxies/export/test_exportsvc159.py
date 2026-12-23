"""Reading many short attempt records should not expand the entire attempt history."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench.base import admission as core
from proxy_workbench.proxies.export import service as es


NOW = 1_800_000_000


class ShortAttemptReads(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        samples = [dict(target=i % 2, attempt=i // 2 + 1, ok=True, status=200, ms=23, bytes=300)
                   for i in range(12)]
        rows = [dict(proxy=f'http://192.0.2.1:{10000+i}', checked_at=NOW - 30, valid_until=NOW + i,
                     samples=samples, history={'samples': [i], 'note': 'замер'})
                for i in range(256)]
        self.artifact = es.write_snapshot(self.home, rows, scope=es.ExportScope(core.Scope('c', 'p', 1)),
                                          options=es.ExportOptions(readonly=False), now=NOW)
        es.publish(self.artifact, self.home, confirm=True)
        self.ranked = self.artifact.directory / 'ranked.json'

    def test_summary_reads_preserve_nested_fields_and_recheck_deadlines(self):
        raw = self.ranked.read_bytes()
        self.assertGreater(len(raw), 256 * 1024)
        self.assertGreater(raw[:65536].count(b'\n'), 32)
        # Consumers with a strict duplicate-key fallback keep their decoder.
        self.assertIsNone(es._summary_records(raw))
        full = es.load_snapshot(self.home, now=NOW)
        expected = tuple({k: v for k, v in row.items() if k != 'samples'} for row in full.rows)
        decode = json.loads

        def observe(text, *args, **kwargs):
            result = decode(text, *args, **kwargs)
            if isinstance(result, list):
                self.assertFalse(any('samples' in row for row in result))
            return result

        with patch.object(json, 'loads', observe):
            current = es.load_snapshot(self.home, now=NOW, include_samples=False)
            later = es.load_snapshot(self.home, full.generation, now=NOW + 1, include_samples=False)
        self.assertEqual(current.rows, expected)
        self.assertEqual(later.rows, expected)
        self.assertEqual(current.fresh_rows, expected[1:])
        self.assertEqual(later.fresh_rows, expected[2:])
        self.assertEqual(len(full.rows[0]['samples']), 12)

    def test_hidden_attempt_at_end_must_parse_and_match_manifest(self):
        prefix, marker, suffix = self.ranked.read_bytes().rpartition(b'"ms": 23')
        self.assertTrue(marker)
        self.ranked.write_bytes(prefix + b'"ms": 24' + suffix)
        with self.assertRaises(es.ExportError) as caught:
            es.load_snapshot(self.home, include_samples=False)
        self.assertEqual(caught.exception.code, 'E_STATE_SNAPSHOT_MANIFEST')
        self.ranked.write_bytes(prefix + b'"ms": 2?' + suffix)
        with self.assertRaises(ValueError):
            es.load_snapshot(self.home, verify=False, include_samples=False)
