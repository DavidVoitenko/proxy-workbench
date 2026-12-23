"""Exact-length evidence from a bounded response, independent of digest evidence."""
import asyncio
from contextlib import redirect_stdout, redirect_stderr
import gzip
import io
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, patch

import httpx

from proxy_workbench import __main__
from proxy_workbench.sites import integrity
from proxy_workbench.proxies.checks import pipeline, engine as proxytool
from tests.support.offline_guard import offline_network


BODY = b'Example Domain\nfirst line\n'
APPENDED = BODY + b'new line\n'
URL = 'https://fixture.invalid/data'
ADDRESS = 'http://192.0.2.1:8080'


class Stream(httpx.AsyncByteStream):
    def __init__(self, *chunks):
        self.chunks = chunks
        self.reads = 0

    async def __aiter__(self):
        for chunk in self.chunks:
            self.reads += 1
            if isinstance(chunk, Exception):
                raise chunk
            yield chunk


class ReferenceLengthTests(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.enterContext(patch.object(proxytool, 'proxy_client', self.client))
        self.calls = 0

    def client(self, proxy, config):
        def answer(request):
            self.calls += 1
            return next(self.replies)
        return httpx.AsyncClient(transport=httpx.MockTransport(answer), trust_env=False)

    def test_explicit_rule_with_original_appended_changed_and_shorter_bodies(self):
        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        ref, config = home / 'ref.txt', home / 'rule.json'
        ref.write_bytes(BODY)
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(integrity.main(['rule', '--reference', str(ref), '--url', URL]), 0)
        config.write_text(out.getvalue())
        bodies = (BODY, APPENDED, BODY.replace(b'first', b'FIRST'), BODY[:-1])
        self.replies = iter(httpx.Response(200, content=body) for body in bodies)
        addresses = [f'http://192.0.2.{i}:8080' for i in range(1, 5)]
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = __main__.main(['test', *addresses, '--config', str(config), '--workers', '1',
                                  '--rate', '0', '--attempts', '1', '--allow-private-endpoints',
                                  '--data', str(home / 'unused'), '--format', 'json'])
        self.assertEqual(code, 1, err.getvalue())
        self.assertEqual(self.calls, 4)
        self.assertNotIn('new line', out.getvalue())
        good, extra, changed, short = json.loads(out.getvalue())['items']
        self.assertEqual(good['reference_checks'], {'matched': 1})
        self.assertEqual(changed['reference_checks'], {'mismatch': 1})
        self.assertNotIn('reference_length_checks', good)
        self.assertNotIn('reference_length_checks', changed)
        self.assertEqual(extra['bytes'], len(BODY))
        self.assertEqual(extra['outcomes'], {'response_limit': 1})
        for item, direction in [(extra, 'longer'), (short, 'shorter')]:
            for evidence in [item, item['targets'][0]]:
                self.assertEqual(evidence['reference_checks'], {'unverified': 1})
                self.assertEqual(evidence['reference_length_checks'], {direction: 1})

    def test_fragmented_body_only_counts_an_overrun_already_delivered_in_full(self):
        complete = Stream(APPENDED[:5], APPENDED[5:])
        incomplete = Stream(APPENDED[:-1], b'\n')
        for stream, expected in [(complete, 'longer'), (incomplete, None)]:
            sample = self.check(httpx.Response(200, headers={'Content-Length': str(len(APPENDED))},
                                               stream=stream))
            self.assertEqual(sample.get('reference_length'), expected)
            self.assertEqual(sample['bytes'], len(BODY))
            self.assertEqual(sample['reference'], 'unverified')
        self.assertEqual((complete.reads, incomplete.reads), (2, 1))

    def check(self, reply, *, exact=True):
        self.replies = iter([reply])
        rule, _ = integrity.build_rule(BODY, URL, exact_length=exact)
        cfg = proxytool.validate_targets(rule['targets'], SimpleNamespace(
            attempts=1, timeout=1, max_bytes=1024))
        return asyncio.run(proxytool.request_once(ADDRESS, cfg['targets'][0], cfg, proxytool.Rate(0)))

    def test_uncertain_lengths_and_transport_failures_are_not_size_evidence(self):
        size = str(len(APPENDED))
        partial = Stream(BODY, b'new line\n')
        examples = [
            httpx.Response(200, headers={'Content-Length': size}, stream=partial),
            httpx.Response(200, headers={'Content-Length': size}, stream=Stream(BODY[:-1])),
            httpx.Response(200, headers={'Content-Length': size}, stream=Stream(BODY[:3], httpx.ReadError('cut'))),
            httpx.Response(200, headers={'Content-Length': size}, stream=Stream(APPENDED + b'x')),
            httpx.Response(200, headers={'Content-Length': size, 'Transfer-Encoding': 'chunked'},
                           stream=Stream(APPENDED)),
            httpx.Response(200, headers=[('Content-Length', size)] * 2, stream=Stream(APPENDED)),
            httpx.Response(200, stream=Stream(APPENDED)),
            httpx.Response(200, headers={'Content-Range': 'bytes 0-2/30'}, content=b'abc'),
            httpx.Response(200, headers={'Content-Encoding': 'gzip'}, content=gzip.compress(APPENDED)),
            httpx.Response(200, headers={'Content-Encoding': 'gzip'}, content=gzip.compress(BODY[:-1])),
            httpx.Response(502, content=APPENDED),
        ]
        for reply in examples:
            with self.subTest(headers=reply.headers):
                sample = self.check(reply)
                self.assertNotIn('reference_length', sample)
                self.assertEqual(sample['reference'], 'unverified')
        self.assertEqual(partial.reads, 1)
        self.assertEqual(self.calls, len(examples))
        sample = self.check(httpx.Response(200, content=APPENDED), exact=False)
        self.assertEqual(sample['reference'], 'mismatch')
        self.assertNotIn('reference_length', sample)

    def test_run_budget_does_not_create_length_evidence(self):
        grant = SimpleNamespace(bytes=5)
        budget = SimpleNamespace(reserve=AsyncMock(return_value=grant), settle=AsyncMock())
        token = pipeline.CURRENT_REQUEST_BUDGET.set(budget)
        try:
            sample = self.check(httpx.Response(200, content=APPENDED))
        finally:
            pipeline.CURRENT_REQUEST_BUDGET.reset(token)
        budget.settle.assert_awaited_once_with(grant, 5)
        self.assertTrue(sample['budget_limited'])
        self.assertEqual(sample['reference'], 'unverified')
        self.assertNotIn('reference_length', sample)
