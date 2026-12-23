"""Verify the actual signed HTTPS request inside a loopback-only CONNECT tunnel."""

import base64
import hashlib
from importlib.util import find_spec
import json
import os
import re
import ssl
import threading
import unittest
from unittest.mock import patch

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey

from proxy_workbench.gateway import client_adapters as clients
from proxy_workbench.sites import web_bot_auth, web_bot_keys
from proxy_workbench.base.local_network import LocalHTTPServer
from tests.proxies.providers import test_exit_sample_tls as tls_fixture


AGENT = 'https://agent.example.test/.well-known/http-message-signatures-directory'
ORIGIN = 'https://echo.example.test'
PATH = '/check?x=1&x=2'
PASSWORD = 'gateway-only-fixture'
PROXY_AUTH = 'Basic ' + base64.b64encode(('workbench:' + PASSWORD).encode()).decode()
SIGNATURE_HEADERS = {'signature', 'signature-input', 'signature-agent'}


class _Gateway(tls_fixture._ConnectHandler):
    # The inherited CONNECT handler terminates TLS locally. Only the inner
    # echo handler's do_GET records entries in server.requests.
    def do_GET(self):
        self.server.status_requests.append((self.path, dict(self.headers)))
        body = b'{"available":1}'
        self.send_response(200 if self.path == '/status' else 404)
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Connection', 'close')
        self.end_headers()
        self.wfile.write(body)


class WebBotHTTPS(unittest.TestCase):
    def setUp(self):
        # Reuse the offline socket guard, temporary CA, SAN-matched leaf and TLS context.
        tls_fixture.ExitSampleTLSTests.setUp(self)
        self.enterContext(patch.dict(os.environ, PROXY_WORKBENCH_GATEWAY_TOKEN=PASSWORD))
        self.private = Ed25519PrivateKey.generate()
        self.signer = web_bot_auth.Signer(self.private, agent=AGENT, origin=ORIGIN)
        server = self.enterContext(LocalHTTPServer(('127.0.0.1', 0), _Gateway))
        server.tls, server.lock = self.tls, threading.Lock()
        server.status_requests, server.tunnels, server.requests = [], [], []
        server.answers = [(200, b'{"ok":true}')]
        worker = threading.Thread(target=server.serve_forever, args=(.02,), daemon=True)
        worker.start()
        self.addCleanup(worker.join, 3)
        self.addCleanup(server.shutdown)
        self.server = server

    def _verify_exchange(self, client, suffix=PATH, expected=PATH):
        response = client.get(ORIGIN + suffix, timeout=5)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {'ok': True})

        for records, destination in ((self.server.status_requests, '/status'),
                                     (self.server.tunnels, 'echo.example.test:443')):
            (path, raw), = records
            self.assertEqual(path, destination)
            headers = {key.lower(): value for key, value in raw.items()}
            self.assertEqual(headers['proxy-authorization'], PROXY_AUTH)
            self.assertTrue(SIGNATURE_HEADERS.isdisjoint(headers))

        (path, raw), = self.server.requests
        self.assertEqual(path, expected)
        headers = {key.lower(): value for key, value in raw.items()}
        uri = 'https://' + headers['host'] + path
        self.assertEqual(uri, ORIGIN + expected)
        self.assertNotIn('proxy-authorization', headers)
        self.assertNotIn(PASSWORD, str(headers))
        self.assertNotIn(PROXY_AUTH, str(headers))
        self.assertEqual(headers['signature-agent'], f'pwb="{AGENT}"')

        # Parse only this application's fixed profile, independently of the signer.
        params = headers['signature-input'].removeprefix('pwb=')
        self.assertEqual(headers['signature-input'], 'pwb=' + params)
        fields = re.fullmatch(
            r'\("@method" "@target-uri" "signature-agent";key="pwb"\);created=(\d+);expires=(\d+);'
            r'keyid="([^"]+)";alg="ed25519";nonce="[^"]+";tag="web-bot-auth"', params)
        self.assertIsNotNone(fields)
        created, expires, key_id = fields.groups()
        self.assertGreater(int(expires), int(created))
        jwk, = web_bot_keys.directory(self.private)['keys']
        self.assertEqual((jwk['kty'], jwk['crv']), ('OKP', 'Ed25519'))
        self.assertNotIn('d', jwk)
        canonical = json.dumps({k: jwk[k] for k in ('crv', 'kty', 'x')}, sort_keys=True, separators=(',', ':'))
        thumbprint = base64.urlsafe_b64encode(hashlib.sha256(canonical.encode()).digest()).decode().rstrip('=')
        self.assertEqual(key_id, jwk.get('kid', thumbprint))
        public = Ed25519PublicKey.from_public_bytes(base64.urlsafe_b64decode(jwk['x'] + '='))
        encoded = re.fullmatch(r'pwb=:([a-zA-Z0-9+/]+={0,2}):', headers['signature'])
        self.assertIsNotNone(encoded)
        signature = base64.b64decode(encoded.group(1), validate=True)

        def base(method, target):
            agent = headers['signature-agent'].removeprefix('pwb=')
            return '\n'.join((f'"@method": {method}', f'"@target-uri": {target}',
                              f'"signature-agent";key="pwb": {agent}',
                              f'"@signature-params": {params}')).encode('ascii')

        public.verify(signature, base('GET', uri))
        with self.assertRaises(InvalidSignature):
            public.verify(signature, base('POST', uri))
        with self.assertRaises(InvalidSignature):
            public.verify(signature, base('GET', ORIGIN + '/check?x=2&x=1'))

    @unittest.skipUnless(find_spec('requests'), 'requests is optional')
    def test_requests_signed_get(self):
        with clients.requests_session(port=self.server.server_port, signer=self.signer) as session:
            session.verify = str(self.ca)
            self._verify_exchange(session)

    def test_httpx_signed_get(self):
        # Scope the fixture root to construction of this client. Hostname and
        # certificate verification stay enabled on the real HTTPX transport.
        context = ssl.create_default_context(cafile=self.ca)
        with patch.object(ssl, 'create_default_context', return_value=context):
            client = clients.httpx_client(port=self.server.server_port, signer=self.signer)
        with client:
            self._verify_exchange(client)

    def test_httpx_empty_path_signature_matches_actual_request(self):
        with patch.object(ssl, 'create_default_context', return_value=ssl.create_default_context(cafile=self.ca)):
            with clients.httpx_client(port=self.server.server_port, signer=self.signer) as client:
                self._verify_exchange(client, '?x=1', '/?x=1')

    @unittest.skipUnless(os.name == 'posix','private key storage requires POSIX permissions')
    def test_signed_cli_checks_owner_first_and_does_not_readvertise_a_refusal(self):
        import io
        from contextlib import redirect_stdout, redirect_stderr
        from proxy_workbench import __main__ as entry
        private = self.home.resolve() / 'account.pem'
        web_bot_keys.generate(private)
        options = ['web-bot-auth', 'check', '--agent', AGENT, '--origin', ORIGIN, '--key', str(private),
                   '--url', ORIGIN + PATH, '--port', str(self.server.server_port), '--confirm-owner']
        with redirect_stderr(io.StringIO()) as err:
            self.assertEqual(entry.main([*options, 'other.test']), 2)
        self.assertNotIn(str(private), err.getvalue())
        self.assertEqual(self.server.status_requests, [])
        self.server.answers = [(429,b'not-a-public-error')]
        with patch.object(ssl, 'create_default_context', return_value=ssl.create_default_context(cafile=self.ca)), \
                redirect_stdout(io.StringIO()) as out:
            self.assertEqual(entry.main([*options, 'echo.example.test']), 1)
        self.assertEqual(json.loads(out.getvalue()), dict(http_status=429, signature_sent=True,
                                                        verification_confirmed=False, redirected=False))
        (path, fields), = self.server.requests
        verifier = web_bot_auth.Verifier(web_bot_keys.directory(web_bot_keys.load(private)), agent=AGENT, origin=ORIGIN)
        self.assertTrue(verifier.verify('GET', ORIGIN + path, fields))
