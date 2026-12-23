"""Saved content-coded HTTP bodies. No network, proxy or real service."""
import asyncio
from contextlib import redirect_stderr, redirect_stdout
import gzip
import io
import json
import os
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import zlib

import httpx

from proxy_workbench.sites import integrity
from proxy_workbench.proxies.checks import engine as proxytool
from tests.support.offline_guard import offline_network
from tests.sites.test_integrity import BODY, MARKER, PROXY, URL


ENCODINGS = {'gzip': gzip.compress, 'deflate': zlib.compress}


class EncodedResponseTests(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.reference = self.home / 'PRIVATE-reference'
        self.reference.write_bytes(BODY)
        self.sample = self.home / 'PRIVATE-body'
        self.enterContext(patch.object(integrity, 'tr', lambda ru, en: en))

    def report(self, *args, status=0, as_json=True):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = integrity.main(['report', '--reference', str(self.reference), *map(str, args),
                                   *(['--json'] if as_json else [])])
        self.assertEqual(code, status)
        text, error = out.getvalue(), err.getvalue()
        for marker in (MARKER, 'PRIVATE', str(self.home), 'fixture-proxy-secret', 'Traceback', 'zlib.error'):
            self.assertNotIn(marker, text + error)
        if code == integrity.EXIT_ERROR:
            self.assertFalse(text)
            self.assertTrue(error)
            return error
        self.assertFalse(error)
        return json.loads(text) if as_json else text

    def test_decoded_length_offsets_and_comparison_are_explicit(self):
        for name, encode in ENCODINGS.items():
            with self.subTest(encoding=name):
                packed = encode(BODY)
                self.sample.write_bytes(packed)
                raw = self.report('--sample', self.sample, status=1)
                self.assertNotIn('encoding', raw['sample'])
                self.assertEqual(raw['sample']['sample_bytes'], len(packed))
                args = ('--sample', self.sample, '--sample-encoding', name, '--expected-bytes', len(BODY))
                result = self.report(*args, '--max-bytes', len(BODY))
                self.assertEqual(result['status'], 'consistent')
                self.assertEqual(result['sample'], dict(encoding=name, encoded_bytes=len(packed),
                                                       sample_complete=True, sample_bytes=len(BODY),
                                                       reference_bytes=len(BODY), kind='identical'))
                self.assertIn(name, self.report(*args, as_json=False))
                self.assertEqual(self.sample.read_bytes(), packed)
                self.sample.write_bytes(encode(BODY[:-1] + b'X'))
                changed = self.report(*args, status=1)['sample']
                self.assertEqual((changed['kind'], changed['first_difference']), ('same_length_changed', len(BODY)-1))
                self.sample.write_bytes(encode(BODY.replace(b'\n', b'\r\n')))
                self.assertEqual(self.report(*args, status=1)['sample']['kind'], 'newlines_only')

    def test_incomplete_corrupt_and_extra_streams_never_supply_a_comparison(self):
        for name, encode in ENCODINGS.items():
            packed = encode(BODY)
            bad_checksum = packed[:-1] + bytes([packed[-1] ^ 1])
            wrong = zlib.compress(BODY) if name == 'gzip' else gzip.compress(BODY)
            for data in (b'', BODY, wrong, packed[:3], packed[:-1], bad_checksum, packed + b'x', packed + packed):
                with self.subTest(encoding=name, size=len(data)):
                    self.sample.write_bytes(data)
                    self.report('--sample', self.sample, '--sample-encoding', name, status=2)
            with self.assertRaises(integrity.IntegrityError):
                integrity.build_report(BODY, sample=packed, sample_complete=False, sample_encoding=name)
        raw = zlib.compressobj(wbits=-zlib.MAX_WBITS)
        with self.assertRaises(integrity.IntegrityError):
            integrity.decode_sample(raw.compress(BODY) + raw.flush(), 'deflate')

    def test_input_and_output_caps_are_independent_and_no_partial_match_escapes(self):
        for name, encode in ENCODINGS.items():
            self.sample.write_bytes(encode(BODY + b'x' * (2 * 1024**2)))
            self.report('--sample', self.sample, '--sample-encoding', name, '--max-bytes', len(BODY), status=2)
            self.sample.write_bytes(encode(BODY))
            with patch.object(integrity, 'MAX_ENCODED_BYTES', len(self.sample.read_bytes())-1), \
                    patch.object(zlib, 'decompressobj', side_effect=AssertionError('oversize file')):
                self.report('--sample', self.sample, '--sample-encoding', name, status=2)
            for limit in (0, True, integrity.MAX_REFERENCE_BYTES+1):
                with self.assertRaises(integrity.IntegrityError):
                    integrity.decode_sample(encode(BODY), name, limit)

    def test_missing_unknown_or_ambiguous_encoding_is_refused_without_echo(self):
        self.sample.write_bytes(gzip.compress(BODY))
        self.report('--sample-encoding', 'gzip', status=2)
        for name in ('br', 'gzip,deflate', 'PRIVATE-coding', 'unknown', ''):
            self.report('--sample', self.sample, '--sample-encoding', name, status=2)
        self.report('--sample', self.sample, '--sample-encoding', 'gzip', '--sample-encoding', 'deflate', status=2)

    def test_refuses_unstable_or_non_regular_input_before_reporting(self):
        self.sample.write_bytes(gzip.compress(BODY))
        args = ('--sample-encoding', 'gzip')
        for path in (self.home, self.home / 'PRIVATE-missing', '//PRIVATE-host/share', 'https://PRIVATE.invalid/'):
            self.report('--sample', path, *args, status=2)
        original = os.lstat
        reads = 0

        def changed(path):
            nonlocal reads
            info = original(path)
            if path == str(self.sample):
                reads += 1
                if reads == 2:
                    return original(self.reference)
            return info

        with patch.object(os, 'lstat', side_effect=changed):
            self.report('--sample', self.sample, *args, status=2)
        self.assertEqual(reads, 2)
        link = self.home / 'PRIVATE-link'
        try:
            link.symlink_to(self.sample)
        except (OSError, NotImplementedError):
            return
        self.report('--sample', link, *args, status=2)

    def test_saved_checker_evidence_is_separate_from_local_decoding(self):
        for name, encode in ENCODINGS.items():
            packed = encode(BODY)
            self.sample.write_bytes(packed)

            def client(proxy, config):
                def respond(request):
                    return httpx.Response(200, headers={'Content-Encoding': name, 'Content-Length': str(len(packed))},
                                          stream=httpx.ByteStream(packed))
                return httpx.AsyncClient(transport=httpx.MockTransport(respond), trust_env=False)

            for exact_length, expected in ((True, 'unverified'), (False, 'matched')):
                with self.subTest(encoding=name, exact=exact_length):
                    rules, _ = integrity.build_rule(BODY, URL, exact_length=exact_length)
                    cfg = proxytool.validate_targets(rules['targets'], SimpleNamespace(
                        attempts=1, timeout=1, max_bytes=integrity.DEFAULT_MAX_BYTES))
                    with patch.object(proxytool, 'proxy_client', client):
                        row = asyncio.run(proxytool.check_proxy(PROXY, cfg, proxytool.Rate(0)))
                    self.assertEqual(row['reference_checks'], {expected: 1})
                    saved = self.home / 'PRIVATE-saved.json'
                    result = proxytool._direct_result(PROXY, row, SimpleNamespace(min_success=1, max_latency=0))
                    saved.write_text(json.dumps({'items': [result]}), encoding='utf-8')
                    report = self.report('--sample', self.sample, '--sample-encoding', name, '--results', saved,
                                         '--target-index', 0, status=3 if exact_length else 0)
                    self.assertEqual(report['sample']['kind'], 'identical')
                    self.assertEqual(report['results']['reference_checks'][expected], 1)
