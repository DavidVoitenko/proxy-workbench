"""One signed owner GET through a local HTTP gateway and an in-process TLS origin."""

import base64
import ssl
import threading
import unittest
from unittest.mock import patch

from proxy_workbench.sites import owner_fetch, web_bot_auth, web_bot_keys
from tests.proxies.providers import test_exit_sample_tls as tls_fixture
from tests.sites import test_web_bot_https as wire


TARGET = wire.ORIGIN + wire.PATH
BODY = '{"message":"café"}'.encode('utf-8')


class _OwnerOrigin(tls_fixture._QuietHandler):
    def do_GET(self):
        server = self.server
        with server.lock:
            server.requests.append((self.path, list(self.headers.items())))
        self.send_response(server.status)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Language', 'en-US')
        self.send_header('Set-Cookie', 'private-cookie=do-not-export')
        self.send_header('X-Debug', 'private-debug')
        if server.status == 302:
            self.send_header('Location', '/private-redirect')
        if server.status == 429:
            self.send_header('Retry-After', '0')
        if server.encoding:
            self.send_header('Content-Encoding', server.encoding)
        if server.chunked:
            self.send_header('Transfer-Encoding', 'chunked')
        else:
            self.send_header('Content-Length', str(len(server.body)))
        self.send_header('Connection', 'close')
        self.end_headers()
        if server.stall:
            # Release on cleanup. A client ignoring its timeout would see a valid body.
            server.release.wait(5)
        if server.chunked:
            for data in (server.body[:1024], server.body[1024:]):
                self.wfile.write(b'%x\r\n' % len(data) + data + b'\r\n')
            self.wfile.write(b'0\r\n\r\n')
        else:
            self.wfile.write(server.body)


class OwnerFetchWire(unittest.TestCase):
    def setUp(self):
        # Keep the existing guarded /status, CONNECT, fake CA and fresh signer.
        # Only the HTTPS reply handler changes to exercise streaming and refusals.
        self.enterContext(patch.object(tls_fixture, '_EchoHandler', _OwnerOrigin))
        wire.WebBotHTTPS.setUp(self)
        self.server.status = 200
        self.server.body = BODY
        self.server.chunked = self.server.stall = False
        self.server.encoding = None
        self.server.release = threading.Event()
        self.addCleanup(self.server.release.set)

    def fetch(self, **options):
        trusted = ssl.create_default_context(cafile=self.ca)
        with patch.object(ssl, 'create_default_context', return_value=trusted):
            return owner_fetch.fetch(TARGET, port=self.server.server_port, signer=self.signer, **options)

    def assert_exchange(self, output):
        for events, destination in ((self.server.status_requests, '/status'),
                                    (self.server.tunnels, 'echo.example.test:443')):
            (path, fields), = events
            self.assertEqual(path, destination)
            headers = {key.lower(): value for key, value in fields.items()}
            self.assertTrue(wire.SIGNATURE_HEADERS.isdisjoint(headers))
            self.assertEqual(headers['proxy-authorization'], wire.PROXY_AUTH)

        (path, fields), = self.server.requests
        self.assertEqual(path, wire.PATH)
        headers = {key.lower(): value for key, value in fields}
        self.assertEqual('https://' + headers['host'] + path, TARGET)
        self.assertNotIn('proxy-authorization', headers)
        self.assertNotIn(wire.PASSWORD, str(fields))
        self.assertNotIn(wire.PROXY_AUTH, str(fields))
        directory = web_bot_keys.directory(self.private)
        verifier = web_bot_auth.Verifier(directory, agent=wire.AGENT, origin=wire.ORIGIN)
        self.assertEqual(verifier.verify('GET', TARGET, fields), directory['keys'][0]['kid'])

        for marker in ('example.test', wire.PATH, '127.0.0.1', wire.PASSWORD, wire.PROXY_AUTH,
                       'private-cookie', 'private-debug', 'private-redirect', 'private-body', 'private-encoding',
                       headers['signature'], headers['signature-input'], str(self.home)):
            self.assertNotIn(marker, repr(output))

    def test_success_only_returns_allowed_headers_and_exact_body(self):
        result = self.fetch()
        self.assert_exchange(result)
        self.assertEqual(result, dict(status=200, bytes=len(BODY),
                                      headers={'content-type': 'application/json', 'content-language': 'en-US'},
                                      body_base64=base64.b64encode(BODY).decode('ascii')))

    def assert_refusal(self, status):
        self.server.status = status
        self.server.body = b'private-body'
        result = self.fetch()
        self.assert_exchange(result)
        self.assertEqual(result, dict(status=status, headers={}, body_base64='', bytes=0))

    def test_redirect_is_not_followed(self):
        self.assert_refusal(302)

    def test_rate_limit_is_not_retried(self):
        self.assert_refusal(429)

    def assert_failure(self, code, **options):
        with self.assertRaises(owner_fetch.OwnerFetchError) as caught:
            self.fetch(**options)
        self.assertEqual(caught.exception.code, code)
        self.assert_exchange((str(caught.exception), repr(caught.exception), vars(caught.exception)))

    def test_announced_oversized_body_is_rejected(self):
        self.server.body = b'x' * 1025
        self.assert_failure('too_large', max_bytes=1024)

    def test_chunked_body_exceeds_limit_on_last_byte(self):
        self.server.body = b'x' * 1025
        self.server.chunked = True
        self.assert_failure('too_large', max_bytes=1024)

    def test_unsupported_content_encoding_is_rejected(self):
        self.server.encoding = 'private-encoding'
        self.assert_failure('unsupported_encoding')

    def test_timeout_after_headers_is_not_retried(self):
        self.server.stall = True
        self.assert_failure('timeout', timeout=1.0)
