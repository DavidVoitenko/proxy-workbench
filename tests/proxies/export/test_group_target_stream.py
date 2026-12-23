"""Large target histories retain an eligibility mask, not the full list of attempts."""
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench.gateway import group_targets
from proxy_workbench.proxies.export import service as exportsvc


class RankedRows(unittest.TestCase):
    def setUp(self):
        self.path = Path(self.enterContext(tempfile.TemporaryDirectory()))/'ranked.json'
        self.rows = [{'proxy': 'fixture.invalid', 'samples':[{'detail':'тест\n,}]'}]}, {'id':2}]
        self.raw = ''.join(exportsvc._ranked_blocks(self.rows)).encode()

    def read(self, raw, expected, *, checksum=None):
        self.path.write_bytes(raw)
        entry = dict(bytes=len(raw), sha256=checksum or hashlib.sha256(raw).hexdigest())
        return list(group_targets._published_rows(self.path, entry, expected))

    def test_writer_and_legacy_arrays_agree_and_invalid_frames_are_refused(self):
        for raw in (self.raw, json.dumps(self.rows).encode(), json.dumps(self.rows,indent=2).encode()):
            self.assertEqual(self.read(raw,2), self.rows)
            with self.assertRaises(ValueError):
                self.read(raw,2,checksum='a'*64)
        self.assertEqual(self.read(b'[\n\n]\n',0), [])
        for raw in (self.raw[:-2], self.raw+b'{}', self.raw.replace(b'},\n',b'}\n'),
                    b'[\n{"x":3,"x":4},\n{}\n]\n', b'[\n{},\n{},\n]\n'):
            with self.assertRaises(ValueError):
                self.read(raw,2)
        for size in (0,1,3):
            with self.assertRaises(ValueError):
                self.read(self.raw,size)

    def test_multiple_writer_blocks_decode_one_row_at_a_time(self):
        rows = [dict(id=i, samples=[{'status':200}], data='x'*3000) for i in range(500)]
        raw = ''.join(exportsvc._ranked_blocks(rows)).encode()
        reads = []
        decode = json.JSONDecoder.decode
        def observed(decoder, text, *args, **kwargs):
            reads.append(len(text))
            return decode(decoder, text, *args, **kwargs)
        with patch.object(json.JSONDecoder,'decode',observed):
            self.assertEqual(self.read(raw,len(rows)),rows)
        self.assertEqual(len(reads),len(rows))
        self.assertLess(max(reads),4096)
