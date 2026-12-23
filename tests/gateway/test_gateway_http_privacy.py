"""Verify the exact HTTP bytes an upstream receives, using in-memory streams."""
import asyncio

from proxy_workbench.base import secrets
from tests.gateway.test_gateway_regressions import OK, WireCase


HEAD = (b'POST http://fixture.invalid/path HTTP/1.1\r\nHost: fixture.invalid\r\n'
        b'Connection: keep-alive\r\nCookie: session=private-value\r\n'
        b'cOoKiE: second-private\r\naUtHoRiZaTiOn: Bearer private-token\r\n'
        b'Proxy-Authorization: Basic private-client\r\nX-Trace: keep\r\n')
NEXT = b'GET http://fixture.invalid/second HTTP/1.1\r\nCookie: private-next\r\n\r\n'


class ForwardPrivacy(WireCase):
    async def exchange(self, framing, body, expected, *, credentials=None):
        received = []

        async def upstream(reader, writer):
            received.append(await reader.readuntil(b'\r\n\r\n'))
            received.append(await reader.readexactly(len(expected)))
            # A pipelined second request must never enter the raw upload.
            try:
                extra = await asyncio.wait_for(reader.read(4096), .05)
            except asyncio.TimeoutError:
                extra = b''
            received.append(extra)
            writer.write(OK)
            await writer.drain()

        running, _ = await self.start_forwarder(upstream, credentials=credentials)
        reader, _ = await self.client(running, HEAD + framing + b'\r\n' + body + NEXT)
        self.assertEqual(await asyncio.wait_for(reader.read(), 2), OK)
        await self.assert_released(running)
        header, actual, extra = received
        self.assertEqual((actual, extra), (expected, b''))
        self.assertIn(b'X-Trace: keep', header)
        self.assertIn(b'Connection: close', header)
        self.assertNotIn(b'private-client', header)
        return header

    async def test_open_upstream_strips_all_credentials_and_bounds_the_upload(self):
        with self.assertLogs('proxy_workbench.gateway') as logs:
            for framing, body in ((b'', b''), (b'Content-Length: 4\r\n', b'DATA')):
                with self.subTest(framing=framing):
                    head = await self.exchange(framing, body, body)
                    self.assertNotIn(b'private-', head)
                    self.assertNotIn(b'cookie:', head.lower())
                    self.assertNotIn(b'authorization:', head.lower())
        self.assertNotIn('private-', str(logs.output))
        self.assertNotIn('fixture.invalid', str(logs.output))

    async def test_chunked_body_keeps_safe_trailers_but_stops_at_the_end(self):
        data = b'4;flag=yes\r\nDATA\r\n0\r\n'
        trailer = b'X-Checksum: ok\r\n\r\n'
        body = data + b'Cookie: private-trailer\r\nAuthorization: private-value\r\n' + trailer
        with self.assertLogs('proxy_workbench.gateway'):
            head = await self.exchange(b'Transfer-Encoding: chunked\r\n', body, data + trailer)
        self.assertNotIn(b'private-', head)

    async def test_authenticated_upstream_preserves_origin_headers_and_uses_its_own_access(self):
        def private_access(row, scheme):
            return secrets.TransportCredentials(secrets.MODE_HTTP_BASIC, scheme, 'fixture', 1,
                                                proxy_authorization='Basic upstream-fixture')

        head = await self.exchange(b'', b'', b'', credentials=private_access)
        self.assertIn(b'Cookie: session=private-value', head)
        self.assertIn(b'aUtHoRiZaTiOn: Bearer private-token', head)
        self.assertIn(b'Proxy-Authorization: Basic upstream-fixture', head)

    async def test_connect_payload_remains_opaque(self):
        opaque = b'\x16\x03\x03\x00\x17Cookie: opaque-fixture'
        received = []

        async def upstream(reader, writer):
            await reader.readuntil(b'\r\n\r\n')
            writer.write(b'HTTP/1.1 200 OK\r\n\r\n')
            await writer.drain()
            received.append(await reader.readexactly(len(opaque)))
            writer.write(opaque)
            await writer.drain()

        running, _ = await self.start_forwarder(upstream)
        reader, writer = await self.client(running, b'CONNECT fixture.invalid:443 HTTP/1.1\r\n\r\n' + opaque)
        writer.write_eof()
        self.assertIn(b' 200 ', await asyncio.wait_for(reader.readuntil(b'\r\n\r\n'), 2))
        self.assertEqual(await asyncio.wait_for(reader.read(), 2), opaque)
        self.assertEqual(received, [opaque])

    async def test_ambiguous_request_framing_is_rejected_before_connection(self):
        async def unexpected(reader, writer):
            self.fail('unexpected upstream')

        running, _ = await self.start_forwarder(unexpected)
        for field in (b'Content-Length: 1\r\nContent-Length: 2',
                      b'Transfer-Encoding: chunked\r\nContent-Length: 1',
                      b' Cookie: value', b'X-Test: ok\nCookie: value'):
            with self.subTest(field=field):
                reader, _ = await self.client(running, HEAD + field + b'\r\n\r\n')
                self.assertIn(b' 400 ', await asyncio.wait_for(reader.read(), 2))
        self.assertFalse(self.mock_tasks)
