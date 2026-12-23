"""Optional real Crawlee SDKs against a non-forwarding loopback TLS fixture."""
import asyncio
from http.server import ThreadingHTTPServer
import os
from pathlib import Path
import shutil
import ssl
import subprocess
import tempfile
import threading
import unittest
from unittest.mock import patch

from tests.support.offline_guard import offline_network
from tests.proxies.own.test_ca_integration import Connect, Target, service_cert
from tests.network.corporate.test_corporate_ca import issue, pem, private_key


CODES = (204, 302, 403, 429)


class Listener(Connect):
    def do_GET(self):
        self.server.checks.append((self.path, self.headers))
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b'{"available":1}' if len(self.server.checks) <= len(CODES) else b'{"available":2}')


def health(handler):
    server = handler.server
    server.requests.append((handler.path, handler.headers))
    code = CODES[len(server.requests) - 1]
    handler.send_response(code)
    if code == 302:
        handler.send_header('Location', '/unexpected')
    if code == 429:
        handler.send_header('Retry-After', '60')
    handler.end_headers()


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CRAWLEE') == '1', 'opt-in Crawlee SDK tests')
class CrawleeSDK(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.enterContext(patch.dict(os.environ, PROXY_WORKBENCH_GATEWAY_TOKEN='', NO_PROXY='*'))
        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        root = issue('Temporary Crawlee test CA')
        leaf = service_cert(root)
        self.ca, cert, key = home / 'root.pem', home / 'site.pem', home / 'site.key'
        self.ca.write_bytes(pem(root))
        cert.write_bytes(pem(leaf))
        key.write_bytes(private_key(leaf))
        self.enterContext(patch.object(Target, 'do_HEAD', health, create=True))
        self.server = self.enterContext(ThreadingHTTPServer(('127.0.0.1', 0), Listener))
        self.server.tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        self.server.tls.load_cert_chain(cert, key)
        self.server.checks, self.server.tunnels, self.server.requests = [], [], []
        worker = threading.Thread(target=self.server.serve_forever, args=(.02,), daemon=True)
        worker.start()
        self.addCleanup(worker.join, 2)
        self.addCleanup(self.server.shutdown)

    def assert_exchange(self):
        for records, path, count in ((self.server.checks, '/status', len(CODES) + 1),
                                     (self.server.tunnels, 'site.test:443', len(CODES)),
                                     (self.server.requests, '/health', len(CODES))):
            self.assertEqual([p for p, _ in records], [path] * count)
            for _, headers in records:
                self.assertNotIn('Proxy-Authorization', headers)
                self.assertNotIn('Authorization', headers)
        for _, headers in self.server.requests:
            self.assertEqual(headers['Host'], 'site.test')

    def test_python(self):
        from integrations.crawlee.monitor import monitor

        async def run():
            for code in CODES:
                self.assertEqual(await monitor(port=self.server.server_port, owner_host='site.test'), code)
            with self.assertLogs('crawlee', level='ERROR'), self.assertRaisesRegex(
                    RuntimeError, 'Health check unavailable'):
                await monitor(port=self.server.server_port, owner_host='site.test')

        with patch('certifi.where', return_value=str(self.ca)):
            asyncio.run(run())
        self.assert_exchange()

    def test_javascript(self):
        script = """
import assert from 'node:assert/strict';
import net from 'node:net';
const port = Number(process.env.PRIVATE_PORT);
const connect = net.Socket.prototype.connect;
net.Socket.prototype.connect = function (...args) {
    const options = Array.isArray(args[0]) ? args[0][0] : args[0];
    assert.equal(options.host, '127.0.0.1');
    assert.equal(Number(options.port), port);
    return connect.apply(this, args);
};
const { monitor } = await import('./integrations/crawlee/monitor.mjs');
const input = { port, ownerHost: 'site.test' };
for (const code of [204, 302, 403, 429]) assert.equal(await monitor(input), code);
await assert.rejects(monitor(input), /Health check unavailable/);
"""
        env = {'NO_PROXY': '*', 'NODE_EXTRA_CA_CERTS': str(self.ca), 'PRIVATE_PORT': str(self.server.server_port)}
        result = subprocess.run([shutil.which('node') or 'node', '--input-type=module', '-'], input=script,
                                cwd=Path(__file__).resolve().parents[2], env=env, text=True,
                                capture_output=True, timeout=30)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, '')
        self.assert_exchange()
