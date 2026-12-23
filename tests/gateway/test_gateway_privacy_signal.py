"""One private warning per filtered HTTP request. No fixture forwards traffic."""
import asyncio
import base64
import json
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench.gateway import server as gateway
from proxy_workbench.base import i18n, secrets
from tests.support.gateway_support import shutdown, write_export
from tests.support.offline_guard import offline_network
from tests.gateway.test_gateway_regressions import OK
from tests.web.test_gateway_traffic_ui import HARNESS, SCRIPT
from tests.support.web_support import ServerFixture, node_ok, panel_script


HOST = '127.0.0.1'
BASIC = base64.b64encode(b'test:synthetic-secret')
AUTH = b'aUtHoRiZaTiOn: Basic ' + BASIC + b'\r\n'
COOKIE = b'Cookie: synthetic-cookie\r\n'
TARGET = b'POST http://hidden.invalid/private-path HTTP/1.1\r\nHost: hidden.invalid\r\n'
CHUNKS = b'4\r\nDATA\r\n0\r\n'
SAFE = b'X-Checksum: match\r\n\r\n'
OPAQUE = b'\x16\x03\x03\x00\x17Cookie: opaque-fixture'


class PrivacySignal(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.received = []

        async def receive(reader, writer):
            try:
                wire = await reader.readuntil(b'\r\n\r\n')
                if wire.startswith(b'CONNECT '):
                    writer.write(b'HTTP/1.1 200 OK\r\n\r\n')
                    await writer.drain()
                    data = await reader.readexactly(len(OPAQUE))
                    self.received.append(data)
                    writer.write(data)
                    await writer.drain()
                    return
                if b'Transfer-Encoding: chunked' in wire:
                    wire += await reader.readuntil(b'\r\n\r\n')
                self.received.append(wire)
                writer.write(OK)
                await writer.drain()
            finally:
                await shutdown(writer)

        receiver = await self.enterAsyncContext(await asyncio.start_server(receive, HOST, 0))
        write_export(self.home, [f'http://{HOST}:{receiver.sockets[0].getsockname()[1]}'])

    async def start(self, **options):
        server = await self.enterAsyncContext(await gateway.start(self.home, port=0, **options))
        self.addAsyncCleanup(server.gateway.shutdown, 0)
        self.port = server.sockets[0].getsockname()[1]
        return server

    async def send(self, data):
        async with asyncio.timeout(4):
            reader, writer = await asyncio.open_connection(HOST, self.port)
            try:
                writer.write(data)
                await writer.drain()
                return await reader.read()
            finally:
                await shutdown(writer)

    async def test_forward_headers_trailers_and_both_have_one_warning_each(self):
        server = await self.start()
        self.assertEqual(server.gateway.traffic_snapshot()['filtered_http_requests'], 0)
        with patch.object(i18n, 'LANG', 'en'), self.assertLogs('proxy_workbench.gateway', 'WARNING') as logs:
            self.assertEqual(await self.send(TARGET + AUTH + COOKIE + b'Content-Length: 0\r\n\r\n'), OK)
            for head, trailers in ((b'', AUTH), (COOKIE + COOKIE, AUTH + COOKIE), (b'', b'')):
                data = TARGET + head + b'Transfer-Encoding: chunked\r\n\r\n' + CHUNKS + trailers + SAFE
                self.assertEqual(await self.send(data), OK)
        self.assertEqual(len(self.received), 4)
        for i, wire in enumerate(self.received):
            if i:
                self.assertTrue(wire.endswith(CHUNKS + SAFE))
            self.assertNotIn(b'cookie:', wire.lower())
            self.assertNotIn(b'authorization:', wire.lower())
            self.assertNotIn(BASIC, wire)
            self.assertNotIn(b'synthetic-', wire)
        self.assertEqual(len(logs.output), 3)
        self.assertEqual(len(set(logs.output)), 1)
        self.assertIn('plain HTTP', logs.output[0])
        self.assertIn('HTTPS', logs.output[0])

        gui = ServerFixture(self.home)
        self.addCleanup(gui.close)
        route = '/api/gateway/traffic'
        with patch.object(gui.app, 'gateway', server, create=True):
            blocked = await asyncio.to_thread(gui.client.get, route, headers={'X-Workbench-Token': ''})
            self.assertEqual(blocked.status_code, 403)
            response = await asyncio.to_thread(gui.client.get, route)
        self.assertEqual(response.status_code, 200)
        report = response.json()['pool']
        self.assertEqual(report['filtered_http_requests'], 3)
        self.assertEqual(report['total']['requests'], 4)
        self.assertEqual(report['total']['errors'], 0)
        self.assertNotIn('filtered_http_requests', json.dumps(report['recent']))
        for marker in ('hidden.invalid', 'private-path', BASIC.decode(), 'synthetic-', 'X-Checksum', 'DATA'):
            self.assertNotIn(marker, response.text + str(logs.output))
        for path in (b'/metrics', b'/status'):
            reply = await self.send(b'GET ' + path + b' HTTP/1.1\r\n\r\n')
            self.assertIn(b' 200 ', reply)
            self.assertNotIn(b'filtered_http_requests', reply)

    async def test_connect_payload_is_opaque_and_does_not_increment_the_counter(self):
        server = await self.start()
        with self.assertNoLogs('proxy_workbench.gateway', 'WARNING'):
            reply = await self.send(b'CONNECT hidden.invalid:443 HTTP/1.1\r\n\r\n' + OPAQUE)
        self.assertIn(b' 200 ', reply)
        self.assertTrue(reply.endswith(OPAQUE))
        self.assertEqual(self.received, [OPAQUE])
        self.assertEqual(server.gateway.traffic_snapshot()['filtered_http_requests'], 0)

    async def test_authenticated_upstream_and_plain_requests_do_not_trigger_warnings(self):
        def credentials(row, scheme):
            return secrets.TransportCredentials(secrets.MODE_HTTP_BASIC, scheme, 'fixture', 1,
                                                proxy_authorization='Basic upstream-fixture')
        server = await self.start(credentials=credentials)
        with self.assertNoLogs('proxy_workbench.gateway', 'WARNING'):
            self.assertEqual(await self.send(TARGET + AUTH + COOKIE + b'\r\n'), OK)
            self.assertEqual(await self.send(TARGET + b'\r\n'), OK)
        self.assertIn(AUTH + COOKIE, self.received[0])
        self.assertEqual(server.gateway.traffic_snapshot()['filtered_http_requests'], 0)


@unittest.skipUnless(shutil.which('node'), 'node is required')
class TrafficNotice(unittest.TestCase):
    def test_notice_is_local_to_the_affected_listener_and_uses_only_a_count(self):
        node_ok(HARNESS + panel_script(SCRIPT) + r"""
(async () => {
  const pool = stats(), personal = stats();
  pool.filtered_http_requests = 3;
  personal.filtered_http_requests = 'private-marker';
  answer({pool, private: personal});
  await visit('gateway');
  const [shared, own] = root.all('section');
  assert.match(shared.textContent, /since startup · 3/i);
  assert.match(shared.textContent, /plain HTTP.*HTTPS/);
  assert.doesNotMatch(own.textContent, /private-marker|HTTPS/);
  lang = 'ru';
  document.events['pwb:language']();
  assert.match(root.textContent, /Шлюз удалил.*HTTPS/);
  answer({pool: stats(), private: null});
  await visit('gateway');
  assert.doesNotMatch(root.textContent, /Шлюз удалил|HTTPS/);
})().catch(err => { console.error(err); process.exitCode = 1; });
""")
