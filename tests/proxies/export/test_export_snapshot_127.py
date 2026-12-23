"""Checked snapshot reads for wide records and multi-block companion files."""
import hashlib
import os
from pathlib import Path
import stat
import sys
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench.base import admission as core
from proxy_workbench.proxies.export import service as es


class SnapshotReads(unittest.TestCase):
    def test_incomplete_or_nonregular_companion_is_not_an_empty_export(self):
        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        path = home / 'proxies.txt'
        path.write_bytes(b'')
        entry = dict(sha256=hashlib.sha256(b'').hexdigest())

        def verify(**extra):
            es._verify_manifest(home, 'fixture', {path.name: dict(entry, **extra)}, b'')

        verify()  # Legacy entry with no byte count.
        with self.assertRaises(es.ExportError) as caught:
            verify(bytes=1)
        self.assertEqual(caught.exception.code, 'E_STATE_SNAPSHOT_MANIFEST')
        with patch.object(es, 'open', create=True) as opened:
            stream = opened.return_value.__enter__.return_value
            with path.open('rb') as real:
                stream.fileno.return_value = real.fileno()
                for failure in (None, OSError('interrupted')):
                    stream.readinto.side_effect = [failure]
                    with self.subTest(failure=failure), self.assertRaises(es.ExportError) as caught:
                        verify(bytes=0)
                    self.assertEqual(caught.exception.code, 'E_STATE_SNAPSHOT_MANIFEST')
                path.write_bytes(b'x')
                stream.readinto.side_effect = [0]  # Truncated between fstat and read.
                with self.assertRaises(es.ExportError):
                    verify(bytes=1)
            stream.readinto.reset_mock()
            with patch.object(os, 'fstat') as info:
                info.return_value.st_mode = stat.S_IFIFO
                with self.assertRaises(es.ExportError):
                    verify(bytes=0)
            stream.readinto.assert_not_called()

    def test_long_integer_guard_covers_unaligned_runs_in_hidden_samples(self):
        # Exercise the guard independently of the interpreter's configured
        # limit. A possible overflow must request complete Python decoding.
        limit = 643
        stride = limit // 4
        padding = b'{"samples":["' + b'x' * 4096 + b'"]},\n'
        prefix = b'[\n' + padding * 64
        with patch.object(sys, 'get_int_max_str_digits', return_value=limit):
            for offset in (0, 1, stride - 1, stride, stride + 1):
                with self.subTest(offset=offset):
                    line = b'{"samples":['
                    start = prefix + line + b' ' * ((offset - len(line)) % stride)
                    end = b']}\n]\n'
                    self.assertEqual(es._summary_records(start + b'9' * limit + end), [{}] * 65)
                    self.assertIsNone(es._summary_records(start + b'9' * (limit + 1) + end))

    def test_only_ranking_is_read_whole_and_csv_tail_is_verified(self):
        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        scope = es.ExportScope(core.Scope('fixture', 'profile', 1))
        rows = [dict(proxy=f'http://192.0.2.1:{10000 + i}', provider='x' * 4096) for i in range(40)]
        client = es.ResolvedClientTarget(es.singbox_target('1.10.0'), source='options')
        artifact = es.write_snapshot(home, rows, scope=scope, client=client,
                                     options=es.ExportOptions(readonly=False))
        es.publish(artifact, home, confirm=True)
        with patch.object(Path, 'read_bytes', autospec=True, side_effect=Path.read_bytes) as reads:
            self.assertEqual(len(es.load_snapshot(home, include_samples=False).rows), len(rows))
        reads.assert_called_once_with(artifact.directory / 'ranked.json')
        csv = artifact.directory / 'ranked.csv'
        self.assertGreater(csv.stat().st_size, 128 * 1024)
        with csv.open('r+b') as handle:
            handle.seek(-1, 2)
            handle.write(b'!')
        with self.assertRaises(es.ExportError) as caught:
            es.load_snapshot(home, include_samples=False)
        self.assertEqual(caught.exception.code, 'E_STATE_SNAPSHOT_MANIFEST')
        self.assertEqual(caught.exception.context['name'], 'ranked.csv')
