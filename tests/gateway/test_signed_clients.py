"""One loopback listener emulates gateway status, CONNECT and the TLS origin."""
from http.server import ThreadingHTTPServer
import os
from pathlib import Path
import ssl
import tempfile
import threading
import unittest
from unittest.mock import patch

import httpx
try:
    import requests
except ImportError:
    requests = None

from proxy_workbench.gateway import client_adapters as clients
from tests.support.offline_guard import offline_network
from tests.proxies.own.test_ca_integration import Connect, Target, service_cert
from tests.network.corporate.test_corporate_ca import issue, pem, private_key


ORIGIN = 'https://site.test:8443'
FIELDS = {'Signature-Agent': '"https://agent.test"', 'Signature-Input': 'test-input',
          'Signature': 'test-signature'}


class FakeSigner:
    def __init__(self):
        self.calls = []
        self.fields = FIELDS

    def headers(self, method, url):
        if not url.startswith(ORIGIN + '/'):
            raise ValueError('Unexpected origin')
        self.calls.append((method, url))
        return self.fields.copy()


class Listener(Connect):
    def do_GET(self):
        self.server.status.append((self.path, self.headers))
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b'{"available":1}')


def receive_head(handler):
    handler.server.requests.append((handler.path, handler.headers))
    handler.send_response(200)
    handler.end_headers()


class SignedClients(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.enterContext(patch.dict(os.environ, PROXY_WORKBENCH_GATEWAY_TOKEN='local-test-token'))
        root = issue('Temporary test CA')
        leaf = service_cert(root)
        temp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.ca, cert, key = temp / 'root.pem', temp / 'site.pem', temp / 'site.key'
        self.ca.write_bytes(pem(root))
        cert.write_bytes(pem(leaf))
        key.write_bytes(private_key(leaf))
        self.server = self.enterContext(ThreadingHTTPServer(('127.0.0.1', 0), Listener))
        self.enterContext(patch.object(Target, 'do_HEAD', receive_head, create=True))
        self.server.tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        self.server.tls.load_cert_chain(cert, key)
        self.server.requests, self.server.tunnels, self.server.status = [], [], []
        worker = threading.Thread(target=self.server.serve_forever, args=(.02,), daemon=True)
        worker.start()
        self.addCleanup(worker.join, 2)
        self.addCleanup(self.server.shutdown)
        self.signer = FakeSigner()
        self.port = self.server.server_port

    def client(self, factory, *, trust=True):
        if factory is clients.httpx_client and trust:
            with patch('certifi.where', return_value=str(self.ca)):
                return self.enterContext(factory(port=self.port, signer=self.signer))
        client = self.enterContext(factory(port=self.port, signer=self.signer))
        if trust:
            client.verify = str(self.ca)
        return client

    def check_route(self, client):
        self.assertEqual(client.head(ORIGIN, timeout=3).status_code, 200)
        self.assertEqual(len(self.server.status), 1)
        self.assertEqual(self.server.status[0][0], '/status')
        self.assertEqual(len(self.server.tunnels), 3)
        for _, headers in self.server.status + self.server.tunnels:
            self.assertTrue(headers.get('Proxy-Authorization', '').startswith('Basic '))
            self.assertTrue(all(name not in headers for name in FIELDS))
        self.assertEqual(len(self.server.requests), 3)
        for (path, headers), signed in zip(self.server.requests, self.signer.calls, strict=True):
            self.assertEqual(signed, ('HEAD' if path == '/' else 'GET', ORIGIN + path))
            self.assertNotIn('Proxy-Authorization', headers)
            self.assertEqual(headers['Host'], 'site.test:8443')
            for name, value in FIELDS.items():
                self.assertEqual(headers.get_all(name), [value])

    @unittest.skipIf(requests is None, 'optional Requests dependency')
    def test_requests_pins_proxy_and_blocks_redirects(self):
        client = self.client(clients.requests_session)
        client.proxies.clear()
        response = client.get(ORIGIN + '/a b', params={'key': 'two words'}, timeout=3,
                              proxies={'https://site.test': 'http://127.0.0.1:1'})
        self.assertEqual(response.status_code, 200)
        self.assertNotIn('Signature', response.request.headers)
        redirect = client.get(ORIGIN + '/redirect', allow_redirects=True, timeout=3)
        self.assertEqual(redirect.status_code, 302)
        self.assertIsNone(redirect.next)
        self.check_route(client)
        with self.assertRaises(ValueError):
            client.get(ORIGIN + '/', verify=False)

    def test_httpx_signs_after_hooks_and_blocks_redirects(self):
        client = self.client(clients.httpx_client)

        def edit(request):
            if request.method == 'GET' and request.url.path != '/redirect':
                request.url = request.url.copy_add_param('late', 'added')

        client.event_hooks['request'].append(edit)
        response = client.get(ORIGIN + '/a b', params={'key': 'two words'}, timeout=3)
        self.assertEqual(response.status_code, 200)
        self.assertNotIn('Signature', response.request.headers)
        self.assertIn('late=added', self.signer.calls[0][1])
        redirect = client.get(ORIGIN + '/redirect', follow_redirects=True, timeout=3)
        self.assertEqual(redirect.status_code, 302)
        self.assertIsNone(redirect.next_request)
        self.check_route(client)
        for option in ({'sni_hostname': 'other.test'}, {'target': b'/other'}):
            with self.assertRaises(ValueError):
                client.get(ORIGIN + '/', extensions=option)

    def test_rejects_conflicting_headers_body_and_incompatible_signer(self):
        for factory in (clients.httpx_client, clients.requests_session):
            if requests is None and factory is clients.requests_session:
                continue
            with self.subTest(factory=factory.__name__):
                self.signer = FakeSigner()
                client = self.client(factory)
                url = ORIGIN + '/'
                for header in ('Host', 'siGNature', 'Signature-Input', 'Signature-Agent',
                               'Signature-Extra', 'Authorization', 'Cookie', 'Proxy-Authorization',
                               'Content-Length', 'Transfer-Encoding'):
                    with self.subTest(name=header), self.assertRaises(ValueError):
                        client.get(url, headers={header: 'conflict'})
                with self.assertRaises(ValueError):
                    client.post(url)
                with self.assertRaises(ValueError):
                    client.request('GET', url, json={'private': True})
                for other in ('http://site.test/', 'https://other.test/', 'https://user@site.test/'):
                    with self.assertRaises(ValueError):
                        client.get(other)
                self.assertEqual(self.signer.calls, [])
                for fields in ({}, dict(FIELDS, Extra='x'), dict(FIELDS, Signature=1),
                               dict(FIELDS, Signature='value\r\nOther: bad')):
                    self.signer.fields = fields
                    with self.assertRaises(ValueError):
                        client.head(url)
                self.assertEqual(self.signer.calls, [('HEAD', url)] * 4)
                self.assertEqual(self.server.tunnels, [])

    def test_untrusted_tls_authority_is_rejected(self):
        for factory in (clients.httpx_client, clients.requests_session):
            if requests is None and factory is clients.requests_session:
                continue
            client = self.client(factory, trust=False)
            error = httpx.ConnectError if factory is clients.httpx_client else requests.exceptions.SSLError
            with self.assertRaises(error):
                client.get(ORIGIN + '/', timeout=3)
        self.assertEqual(self.server.requests, [])
