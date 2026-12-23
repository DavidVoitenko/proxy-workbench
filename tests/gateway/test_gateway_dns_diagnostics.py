"""Client target counts on real loopback listeners. No fixture resolves a target."""
import asyncio
import ipaddress
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench.gateway import server as gateway
from tests.support.gateway_support import shutdown, write_export
from tests.support.offline_guard import offline_network
from tests.gateway.test_gateway_regressions import OK
from tests.support.web_support import ServerFixture


HOST = '127.0.0.1'
NAME = b'fixture-target.invalid'
IPV4 = b'192.0.2.87'
IPV6 = b'2001:db8::eff'
ERROR = b'HTTP/1.1 503 Unavailable\r\nContent-Length: 0\r\n\r\n'


class GatewayDnsDiagnostics(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))

        async def receive(reader, writer):
            try:
                head = await reader.readuntil(b'\r\n\r\n')
                if b'failure.invalid' in head:
                    writer.write(ERROR)
                elif head.startswith(b'CONNECT '):
                    writer.write(b'HTTP/1.1 200 OK\r\n\r\n')
                    await writer.drain()
                    writer.write(await reader.readexactly(4))
                else:
                    writer.write(OK)
                await writer.drain()
            finally:
                await shutdown(writer)

        receiver = await self.enterAsyncContext(await asyncio.start_server(receive, HOST, 0))
        write_export(self.home, [f'http://{HOST}:{receiver.sockets[0].getsockname()[1]}'])
        self.server = await self.enterAsyncContext(await gateway.start(self.home, host=HOST, port=0, attempts=1))
        self.addAsyncCleanup(self.server.gateway.shutdown, 0)

    def counts(self):
        return self.server.gateway.traffic_snapshot()['dns_diagnostics']

    async def send(self, wire):
        async with asyncio.timeout(4):
            reader, writer = await asyncio.open_connection(HOST, self.server.sockets[0].getsockname()[1])
            try:
                writer.write(wire)
                await writer.drain()
                writer.write_eof()
                reply = await reader.read()
                # Tunnel EOF may precede the final relay accounting.
                await asyncio.gather(*self.server.gateway.tasks)
                return reply
            finally:
                await shutdown(writer)

    async def test_protocol_matrix_through_authenticated_traffic_route(self):
        self.assertEqual(self.counts()['status'], 'no_data')
        for index, (authority, address) in enumerate((
                (NAME, b'\x03' + bytes([len(NAME)]) + NAME),
                (IPV4, b'\x01' + ipaddress.IPv4Address(IPV4.decode()).packed),
                (b'[' + IPV6 + b']', b'\x04' + ipaddress.IPv6Address(IPV6.decode()).packed))):
            request = b'GET http://' + authority + b'/private-marker HTTP/1.1\r\nHost: other.invalid\r\n\r\n'
            self.assertEqual(await self.send(request), OK)
            tunnel = await self.send(b'CONNECT ' + authority + b':443 HTTP/1.1\r\n\r\nPING')
            self.assertIn(b' 200 ', tunnel)
            self.assertTrue(tunnel.endswith(b'PING'))
            socks = await self.send(b'\x05\x01\x00\x05\x01\x00' + address + b'\x01\xbbPING')
            self.assertEqual(socks, b'\x05\x00\x05\x00\x00\x01' + bytes(6) + b'PING')
            if index == 0:
                self.assertEqual(self.counts()['status'], 'hostnames_only')
                self.assertIsNone(self.counts()['advice'])

        gui = ServerFixture(self.home)
        self.addCleanup(gui.close)
        route = '/api/gateway/traffic'
        with patch.object(gui.app, 'gateway', self.server, create=True):
            blocked = await asyncio.to_thread(gui.client.get, route, headers={'X-Workbench-Token': ''})
            self.assertEqual(blocked.status_code, 403)
            response = await asyncio.to_thread(gui.client.get, route)
        self.assertEqual(response.status_code, 200)
        report = response.json()['pool']
        counts = report['dns_diagnostics']
        self.assertEqual(counts['observed'], 9)
        self.assertEqual([counts[k] for k in ('hostname', 'ipv4', 'ipv6')], [3, 3, 3])
        self.assertEqual(counts['ip_literal'], 6)
        self.assertFalse(counts['leak_confirmed'])
        self.assertIn('socks5h', counts['advice'])
        row = dict(hostname=1, ipv4=1, ipv6=1, ip_literal=2, total=3)
        self.assertEqual(counts['by_protocol'], dict(http=row, connect=row, socks5=row))
        for marker in (NAME.decode(), IPV4.decode(), IPV6.decode(), 'private-marker', 'other.invalid', 'PING'):
            self.assertNotIn(marker, response.text)
        self.assertNotIn('dns_diagnostics', str(report['recent']))
        self.assertEqual(counts, self.counts())

    async def test_service_calls_invalid_requests_and_failures_are_excluded(self):
        for target in (b'/', b'/status', b'/metrics'):
            reply = await self.send(b'GET ' + target + b' HTTP/1.1\r\n\r\n')
            self.assertIn(b' 200 ', reply)
            self.assertNotIn(b'dns_diagnostics', reply)
        self.assertIn(b' 400 ', await self.send(b'GET /bad HTTP/1.1\r\n\r\n'))
        self.assertIn(b'\x05\x07', await self.send(b'\x05\x01\x00\x05\x03\x00\x01' + bytes(6)))
        self.assertEqual(await self.send(b'GET http://failure.invalid/ HTTP/1.1\r\n\r\n'), ERROR)
        self.assertIn(b' 502 ', await self.send(b'CONNECT failure.invalid:443 HTTP/1.1\r\n\r\n'))
        self.assertEqual(self.server.gateway.traffic_snapshot()['total']['errors'], 2)
        self.assertEqual(self.counts()['observed'], 0)
        self.assertIsNone(self.counts()['ip_literal_ratio'])
        self.assertIsNone(self.counts()['advice'])
