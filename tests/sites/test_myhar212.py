"""Diagnostic preset through Desktop, a running group and a loopback TLS test service."""
import hashlib
import hmac
import json
import os
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.sites import owner_fetch_har, web_bot_auth
from tests.proxies.providers import test_exit_sample_tls as tls
from tests.sites import test_har178 as presets
from tests.sites import test_owner_har183 as client, test_web_bot_https as wire


FIRST = 'ProxyWorkbench-Diagnostic/1.0'
SECOND = 'ProxyWorkbench-Diagnostic/2.0'


class _Check(tls._QuietHandler):
    def do_GET(self):
        fields = list(self.headers.items())
        self.server.requests.append((self.path, fields))
        self.server.verifier.verify('GET', wire.ORIGIN + self.path, fields)
        valid = (self.headers.get_all('User-Agent') == [self.server.expected]
                 and 'Via' not in self.headers and 'X-Forwarded-For' not in self.headers)
        self.send_response(204 if valid else 400)
        self.send_header('Cache-Control', 'no-store')
        self.send_header('Connection', 'close')
        self.end_headers()


@unittest.skipUnless(os.name == 'posix' and hasattr(os, 'O_NOFOLLOW'), 'POSIX key storage')
class DiagnosticHeaders(unittest.TestCase):
    cli = client.OwnerHarClient.cli
    configure = presets.SignedComparison.configure
    post = presets.SignedComparison.post

    def setUp(self):
        client.OwnerHarClient.setUp(self)
        self.data = self.home / 'desktop'
        self.enterContext(patch.object(tls, '_EchoHandler', _Check))
        self.server.verifier = web_bot_auth.Verifier(self.directory, agent=wire.AGENT, origin=wire.ORIGIN)
        self.select(FIRST)

    def select(self, agent):
        self.server.expected = agent
        self.configure(json.dumps(dict(health=dict(presets.HEALTH, user_agent=agent))))

    def test_wire_and_repeat_bind_the_rule_without_disclosing_it(self):
        original = httpx.AsyncClient.build_request

        def build(*args, **kwargs):
            request = original(*args, **kwargs)
            request.headers.update([('Via', '1.1 test'), ('vIA', '1.1 second'),
                                    ('x-Forwarded-for', '192.0.2.77')])
            return request

        with patch.object(httpx.AsyncClient, 'build_request', build):
            summary, _ = self.cli(0, self.before)
        self.assertEqual(summary['status'], 204)
        raw = self.before.read_text()
        log = json.loads(raw)['log']
        self.assertEqual(log['entries'][0]['request']['headers'], [])
        scope = log[owner_fetch_har.SCOPE_FIELD]
        repeat = dict(record_har=True, preset='health', repeat_scope=scope)
        self.select(SECOND)
        self.assertIn('403', self.cli(2, self.after, '--repeat', str(self.before)))
        self.assertFalse(self.after.exists())
        self.configure(json.dumps(presets.PRESETS))
        self.assertEqual(self.post(**repeat).status_code, 403)
        self.assertEqual(len(self.server.tunnels), 1)
        self.select(FIRST)
        result = self.post(**repeat)
        self.assertEqual(result.status_code, 200)
        self.assertEqual(result.json()['log']['entries'][0]['response']['status'], 204)
        self.assertEqual(len(self.server.requests), 2)
        for path, pairs in self.server.requests:
            self.assertEqual(path, '/ready')
            sent = httpx.Headers(pairs)
            self.assertEqual(sent.get_list('User-Agent'), [FIRST])
            self.assertEqual(sent['X-Workbench-Marker'], 'probe-a')
            self.assertFalse({'via', 'x-forwarded-for', 'proxy-authorization'} & set(sent))
            self.assertNotIn(self.capability, repr(pairs))
            for secret in (FIRST, 'probe-a', self.capability, self.target, *(sent[k] for k in wire.SIGNATURE_HEADERS)):
                self.assertNotIn(secret, raw + result.text + repr(summary) + repr(self.server.tunnels))
        self.select(SECOND)
        self.assertEqual(self.post(preset='health').json()['status'], 204)

    def test_invalid_rules_and_caller_overrides_stop_before_connect(self):
        for name in ('user_agent', 'user-agent', 'Via', 'X-Forwarded-For'):
            self.assertEqual(self.post(preset='health', **{name: FIRST}).status_code, 400)
        for agent in (None, '', FIRST + ' ', FIRST + '\r\nVia: test', 'Mozilla/5.0', 'Other/1.0', []):
            self.configure(json.dumps(dict(health=presets.HEALTH, bad=dict(presets.HEALTH, user_agent=agent))))
            self.assertEqual(self.post(preset='health').status_code, 403)
        self.assertFalse(self.server.tunnels)

    def test_late_header_change_blocks_the_get_and_recording(self):
        send = httpx.AsyncClient.send

        async def changed(client, request, **kwargs):
            request.headers.update({'User-Agent': SECOND})
            return await send(client, request, **kwargs)

        with patch.object(httpx.AsyncClient, 'send', changed):
            reply = self.post(preset='health', record_har=True)
        self.assertEqual(reply.json(), {'code': 'fetch_failed'})
        self.assertFalse(self.server.requests)

    def test_legacy_scope_still_matches(self):
        self.configure(json.dumps(presets.PRESETS))
        log = self.post(preset='health', record_har=True).json()['log']
        original = (self.target, self.body['group'], 'DE', wire.AGENT, self.directory['keys'][0]['kid'],
                    'health', ('en', 'application/json', 'probe-a'))
        key = (self.data / '.owner-fetch' / 'har-key').read_bytes()
        encoded = json.dumps(original, separators=(',', ':')).encode('ascii')
        self.assertEqual(log[owner_fetch_har.SCOPE_FIELD], hmac.digest(key, encoded, hashlib.sha256).hex())
        self.assertNotIn(FIRST, repr(self.server.requests))
