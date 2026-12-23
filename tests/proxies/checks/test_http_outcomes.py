"""Offline diagnostic evidence for completed HTTP attempts and one-off reports."""
import asyncio
from contextlib import redirect_stderr, redirect_stdout
import hashlib
import io
import json
from pathlib import Path
import socket
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench import __main__
from proxy_workbench.proxies.checks import engine as p


PROXY = 'http://192.0.2.7:8080'
URL = 'https://service.invalid/fixture'
PRIVATE = 'private-test-marker'
FORM = b'<html><FORM ID="captcha-form"><input name="private-test-marker"></FORM></html>'


class HttpOutcomes(unittest.TestCase):
    def setUp(self):
        for obj, name in ((socket.socket, 'connect'), (socket.socket, 'connect_ex'), (socket, 'getaddrinfo')):
            guard = self.enterContext(patch.object(obj, name, side_effect=AssertionError('unexpected network')))
            self.addCleanup(guard.assert_not_called)
        self.enterContext(patch.object(p, 'proxy_client', self.client))
        self.calls = []

    def client(self, proxy, config):
        def answer(request):
            self.calls.append(proxy)
            reply = next(self.replies)
            if isinstance(reply, Exception):
                raise reply
            return reply
        return httpx.AsyncClient(transport=httpx.MockTransport(answer), trust_env=False)

    def check(self, *replies, **rules):
        self.replies = iter(replies)
        self.calls.clear()
        args = SimpleNamespace(attempts=len(replies), timeout=1, max_bytes=1024)
        cfg = p.validate_targets([dict(url=URL, **rules)], args)
        row = asyncio.run(p.check_proxy(PROXY, cfg, p.Rate(0)))
        self.assertEqual(self.calls, [PROXY] * len(replies))
        self.assertEqual(row['outcomes'], row['probe_targets'][0]['outcomes'])
        self.assertNotIn(PRIVATE, json.dumps(row))
        return row

    def test_transport_status_and_content_are_independent(self):
        row = self.check(httpx.ConnectTimeout(PRIVATE), httpx.Response(403), httpx.Response(429),
                         httpx.Response(407), httpx.Response(401), httpx.Response(503),
                         httpx.Response(200, content=FORM), httpx.Response(200, content=b'ok'))
        self.assertEqual((row['http_responses'], row['successes'], row['requests']), (7, 1, 8))
        self.assertEqual(row['reliability'], 1/8)
        expected = ['transport_error', 'forbidden', 'rate_limit', 'proxy_auth', 'http_error',
                    'http_5xx', 'verification_required', 'passed']
        self.assertEqual([s['outcome'] for s in row['samples']], expected)
        self.assertEqual(row['outcomes'], dict.fromkeys(expected, 1))
        self.assertNotIn('reference_checks', row)
        self.assertEqual([s['error_stage'] for s in row['samples'][:-1]],
                         ['tcp', 'target', 'rate_limit', 'auth', 'target', 'target', 'assertion'])

    def test_proxy_auth_during_connect_never_implies_a_target_reply(self):
        row = self.check(httpx.ProxyError('407 ' + PRIVATE), httpx.ProxyError('unrelated 407 ' + PRIVATE),
                         httpx.ProxyError('403 ' + PRIVATE))
        self.assertEqual(row['http_responses'], 2)
        self.assertEqual(row['outcomes'], {'proxy_auth': 1, 'transport_error': 1, 'proxy_rejected': 1})
        self.assertIsNone(row['samples'][0]['status'])
        self.assertEqual(row['samples'][0]['proxy_status'], 407)
        self.assertIsNone(row['samples'][2]['status'])
        self.assertEqual(row['samples'][2]['proxy_status'], 403)
        self.assertFalse(row['is_working'])

    def test_status_only_verification_response_is_not_a_success_or_a_transport_error(self):
        headers = {'Content-Type': 'text/html; charset=utf-8', 'Cf-Mitigated': 'challenge',
                   'Set-Cookie': PRIVATE}
        reply = httpx.Response(200, headers=headers, content=PRIVATE.encode() * 200)
        row = self.check(reply)
        self.assertEqual(row['outcomes'], {'verification_required': 1})
        self.assertFalse(row['is_working'])
        self.assertEqual(row['samples'][0]['bytes'], 0)
        self.assertEqual(row['http_responses'], 1)
        self.assertNotIn('cf-mitigated', json.dumps(row).lower())
        for fields in ({'Content-Type':'text/html'}, dict(headers, **{'Cf-Mitigated':'unrelated'}),
                       dict(headers, **{'Content-Type':'application/json'})):
            self.assertTrue(self.check(httpx.Response(200, headers=fields, content=b'ok'))['is_working'])
        # Explicit body rules remain authoritative.
        self.assertTrue(self.check(httpx.Response(200, headers=headers, content=b'expected'),
                                   contains='expected')['is_working'])

    def test_only_explicit_html_forms_change_a_status_only_check(self):
        for body, media, ok in (
                (FORM, 'text/html; charset=utf-8', False),
                (b'<form action="/verification?next=x"></form>', 'text/html', False),
                (b'<form id="signup"><input name="captcha"></form>', 'text/html', True),
                (b'<!-- <form id="captcha"> --><p>verification</p>', 'text/html', True),
                (b'<script>const s = \'<form id="captcha">\';</script>', 'text/html', True),
                (FORM, 'text/plain', True), (FORM, 'application/json', True)):
            with self.subTest(media=media, body=body):
                row = self.check(httpx.Response(200, content=body, headers={'Content-Type': media}))
                self.assertEqual(row['is_working'], ok)
                self.assertEqual(row['http_responses'], 1)

    def test_explicit_profile_wins_even_with_a_nonstandard_status_or_form(self):
        for status in (403, 407, 429, 503):
            with self.subTest(status=status):
                row = self.check(httpx.Response(status, content=b'ok'), statuses=[status])
                self.assertEqual(row['outcomes'], {'passed': 1})
        for rule in (dict(contains='captcha'), dict(not_contains='denied'),
                     dict(sha256=hashlib.sha256(FORM).hexdigest())):
            with self.subTest(rule=rule):
                row = self.check(httpx.Response(200, content=FORM), **rule)
                self.assertTrue(row['is_working'])
        row = self.check(httpx.Response(200, content=FORM), contains='expected')
        self.assertEqual(row['outcomes'], {'assertion': 1})

    def test_hash_evidence_is_never_inferred_from_an_error_or_partial_body(self):
        digest = hashlib.sha256(b'known').hexdigest()
        row = self.check(httpx.Response(200, content=b'known'), httpx.Response(200, content=b'changed'),
                         httpx.Response(502), httpx.Response(200, content=b'x' * 1025),
                         httpx.ReadError(PRIVATE), sha256=digest.upper())
        self.assertEqual(row['reference_checks'], {'matched': 1, 'mismatch': 1, 'unverified': 3})
        self.assertEqual(row['outcomes'], {'passed': 1, 'hash_mismatch': 1, 'http_5xx': 1,
                                           'response_limit': 1, 'transport_error': 1})
        self.assertNotIn(digest, json.dumps(row).lower())
        row = self.check(httpx.Response(200, content=b'known'), sha256=digest,
                         json_assertions=[dict(path='ok', op='exists')])
        self.assertEqual(row['reference_checks'], {'matched': 1})
        self.assertEqual(row['outcomes'], {'assertion': 1})

    def test_failed_service_does_not_invent_a_hash_check_for_a_skipped_target(self):
        args = SimpleNamespace(attempts=2, timeout=1, max_bytes=1024, fail_fast=True, min_success=1)
        cfg = p.validate_targets([dict(url=URL), dict(url=URL + '/other', sha256='0' * 64)], args)
        self.replies = iter([httpx.Response(503)])
        row = asyncio.run(p.check_proxy(PROXY, cfg, p._CheckRun(0, cfg)))
        self.assertEqual(self.calls, [PROXY])
        self.assertEqual(row['outcomes'], {'http_5xx': 1})
        first, skipped = row['probe_targets']
        self.assertEqual(first['outcomes'], row['outcomes'])
        self.assertEqual((skipped['skipped'], skipped['outcomes'], skipped['http_responses']), (True, {}, 0))
        self.assertNotIn('reference_checks', row)

    def test_cli_counts_settled_attempts_only_even_with_passed_only(self):
        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        cfg = home / 'targets.json'
        cfg.write_text(json.dumps({'targets': [{'url': URL + '?' + PRIVATE, 'sha256': '0' * 64}]}))
        for passed_only in (True, False):
            with self.subTest(passed_only=passed_only):
                self.calls.clear()
                self.replies = iter([httpx.Response(403), httpx.Response(200, content=PRIVATE.encode()),
                                     httpx.Response(429, headers={'Retry-After': '60'})])
                out, err = io.StringIO(), io.StringIO()
                with redirect_stdout(out), redirect_stderr(err):
                    code = __main__.main(['test', PROXY, 'http://192.0.2.8:8080', 'http://192.0.2.9:8080',
                                          '--allow-private-endpoints', '--config', str(cfg), '--data', str(home),
                                          '--workers', '1', '--rate', '0', '--attempts', '1', '--json',
                                          *(['--passed-only'] if passed_only else [])])
                self.assertEqual((code, len(self.calls)), (1, 3))
                self.assertNotIn(PRIVATE, out.getvalue() + err.getvalue())
                report = json.loads(out.getvalue())
                self.assertEqual((report['failed'], report['pending'], report['http_responses']), (2, 1, 2))
                self.assertEqual(report['stop_reason'], 'RATE_LIMITED')
                self.assertEqual(report['outcomes'], {'forbidden': 1, 'hash_mismatch': 1})
                if passed_only:
                    self.assertEqual(report['items'], [])
                else:
                    failed = report['items'][1]
                    self.assertEqual(failed['reference_checks'], {'mismatch': 1})
                    self.assertEqual(failed['targets'][0]['outcomes'], {'hash_mismatch': 1})
                    self.assertEqual(failed['errors'], ['HASH_MISMATCH'])
