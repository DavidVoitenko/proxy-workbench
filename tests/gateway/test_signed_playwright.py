"""Real Playwright APIRequestContext, ephemeral TLS and a non-forwarding loopback listener."""
import asyncio
import os
import subprocess
import sys
from pathlib import Path
import ssl
import tempfile
import threading
import unittest
from unittest.mock import patch

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from proxy_workbench.sites import web_bot_auth, web_bot_keys
from proxy_workbench.base.local_network import LocalHTTPServer
from proxy_workbench.gateway.client_adapters import signed_playwright_request
from tests.proxies.providers import test_exit_sample_tls as tls_fixture
from tests.support.offline_guard import offline_network
from tests.network.corporate.test_corporate_ca import issue, pem, private_key
from tests.sites.test_web_bot_https import AGENT, ORIGIN, PASSWORD, PROXY_AUTH, SIGNATURE_HEADERS, _Gateway


class _Origin(tls_fixture._QuietHandler):
    def do_GET(self):
        self.server.requests.append((self.command, self.path, self.headers))
        if self.path == '/reset':
            self.close_connection = True
            return
        self.send_response({'/redirect': 302, '/busy': 429}.get(self.path, 200))
        if self.path == '/redirect':
            self.send_header('Location', 'https://other.example.test/blocked')
        self.send_header('Set-Cookie', 'private=test; Path=/; Secure')
        self.send_header('Content-Length', '0')
        self.send_header('Connection', 'close')
        self.end_headers()

    do_HEAD = do_GET


class SignedPlaywrightTests(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.addCleanup(guard.collect_children)
        self.private = Ed25519PrivateKey.generate()
        self.signer = web_bot_auth.Signer(self.private, agent=AGENT, origin=ORIGIN)

    def test_public_imports_without_optional_clients(self):
        # Exercise a fresh module graph even if another test already loaded a client.
        program = """
import sys
sys.modules.update(dict(scrapy=None, playwright=None, requests=None))
from proxy_workbench.gateway.client_adapters import signed_playwright_request, signed_scrapy_fetch
assert callable(signed_playwright_request) and callable(signed_scrapy_fetch)
"""
        subprocess.run([sys.executable, '-B', '-c', program], check=True, timeout=15)

    def test_missing_optional_clients_do_not_contact_gateway(self):
        from proxy_workbench.gateway import client_adapters as clients

        modules = {name: None for name in ('scrapy', 'scrapy.exceptions', 'playwright', 'playwright.sync_api')}
        with patch.dict(sys.modules, modules), patch.object(clients, '_gateway') as gateway:
            with self.assertRaises(clients.GatewayError) as failure:
                signed_playwright_request(None, ORIGIN + '/', signer=self.signer)
            self.assertEqual(failure.exception.code, 'missing_playwright')
            with self.assertRaises(clients.GatewayError) as failure:
                asyncio.run(clients.signed_scrapy_fetch(None, ORIGIN + '/', signer=self.signer))
            self.assertEqual(failure.exception.code, 'missing_scrapy')
            gateway.assert_not_called()

    def test_refuses_before_status_or_driver_access(self):
        with patch('proxy_workbench.gateway.client_adapters._gateway') as gateway:
            for method, url in [('POST', ORIGIN + '/'), ('GET', 'https://other.example.test/'),
                                ('GET', 'http://echo.example.test/'), ('GET', ORIGIN + '/bad#part'),
                                ('GET', ORIGIN + '/a/../b'), ('GET', ORIGIN + '/%2E./b'),
                                ('HEAD', ORIGIN + "/data?x='a'")]:
                with self.subTest(method=method, url=url), self.assertRaises(web_bot_auth.AuthError):
                    signed_playwright_request(None, url, method=method, signer=self.signer)
            with self.assertRaises(web_bot_auth.AuthError):
                signed_playwright_request(None, ORIGIN + '/', signer=None)
            with patch.dict(os.environ, NODE_TLS_REJECT_UNAUTHORIZED='0'), self.assertRaises(web_bot_auth.AuthError):
                signed_playwright_request(None, ORIGIN + '/', signer=self.signer)
            gateway.assert_not_called()

    def start_fixture(self, *, trust=True):
        from playwright.sync_api import sync_playwright

        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        root = issue('Playwright ephemeral test CA')
        leaf = tls_fixture._leaf_cert(root)
        ca, cert, key = home / 'root.pem', home / 'leaf.pem', home / 'key.pem'
        ca.write_bytes(pem(root if trust else issue('Unrelated test CA')))
        cert.write_bytes(pem(leaf))
        key.write_bytes(private_key(leaf))
        self.enterContext(patch.object(tls_fixture, '_EchoHandler', _Origin))
        server = self.enterContext(LocalHTTPServer(('127.0.0.1', 0), _Gateway))
        server.tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        server.tls.load_cert_chain(cert, key)
        server.lock = threading.Lock()
        server.status_requests, server.tunnels, server.requests = [], [], []
        worker = threading.Thread(target=server.serve_forever, args=(.02,), daemon=True)
        worker.start()
        self.addCleanup(worker.join, 3)
        self.addCleanup(server.shutdown)
        with patch.dict(os.environ, NODE_EXTRA_CA_CERTS=str(ca)):
            driver = self.enterContext(sync_playwright())
        self.enterContext(patch.dict(os.environ, PROXY_WORKBENCH_GATEWAY_TOKEN=PASSWORD))
        return server, driver

    @unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'opt-in Playwright test')
    def test_one_verified_request_per_call_and_no_redirect_retry_or_cookie_reuse(self):
        server, driver = self.start_fixture()
        verifier = web_bot_auth.Verifier(web_bot_keys.directory(self.private), agent=AGENT, origin=ORIGIN)
        cases = [('GET', '/check?x=1&x=2&v=%2F', 200), ('HEAD', '/check', 200),
                 ('GET', '/redirect', 302), ('GET', '/busy', 429), ('GET', '/reset', None)]
        for index, (method, path, status) in enumerate(cases, 1):
            with self.subTest(path=path):
                options = dict(method=method, signer=self.signer, port=server.server_port)
                if status is None:
                    with self.assertRaisesRegex(web_bot_auth.AuthError, '^request_failed$'):
                        signed_playwright_request(driver, ORIGIN + path, **options)
                else:
                    self.assertEqual(signed_playwright_request(driver, ORIGIN + path, **options), status)
                for records, destination in ((server.status_requests, '/status'),
                                             (server.tunnels, 'echo.example.test:443')):
                    self.assertEqual(len(records), index)
                    endpoint, raw = records[-1]
                    self.assertEqual(endpoint, destination)
                    headers = {k.lower(): v for k, v in raw.items()}
                    self.assertEqual(headers['proxy-authorization'], PROXY_AUTH)
                    self.assertTrue(SIGNATURE_HEADERS.isdisjoint(headers))
                self.assertEqual(len(server.requests), index)
                received_method, received_path, headers = server.requests[-1]
                self.assertEqual((received_method, received_path), (method, path))
                uri = 'https://' + headers['Host'] + received_path
                self.assertTrue(verifier.verify(received_method, uri, headers))
                self.assertNotIn(PASSWORD, str(headers))
                self.assertNotIn(PROXY_AUTH, str(headers))

    @unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'opt-in Playwright test')
    def test_untrusted_certificate_stops_before_signed_request(self):
        server, driver = self.start_fixture(trust=False)
        with self.assertRaisesRegex(web_bot_auth.AuthError, '^request_failed$'):
            signed_playwright_request(driver, ORIGIN + '/private', signer=self.signer, port=server.server_port)
        self.assertEqual(len(server.tunnels), 1)
        self.assertEqual(server.requests, [])
