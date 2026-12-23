"""One private destination policy with in-memory clients and no upstream dial."""
import asyncio
import ipaddress
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, patch

from proxy_workbench.gateway import server as gateway
from proxy_workbench.proxies.own import gateway as personal_gateway
from proxy_workbench.base import route_policy
from tests.support.gateway_support import ScriptedClient
from tests.support.offline_guard import offline_network


NAME = 'bücher.invalid'.encode('idna')
ALLOWED = ('service.invalid', NAME.decode('ascii'), '192.0.2.4', '2001:db8::4')


class GatewayPolicyEdges(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        policy = route_policy.Policy(dict(schema=1, rules=[dict(match=name, action='allow') for name in ALLOWED]))
        self.gateway = personal_gateway._PrivateGateway(
            home, gateway.Bind(), SimpleNamespace(canonical='http://127.0.0.1:8001'),
            None, None, None, SimpleNamespace(release=lambda _: None),
            grant_guard=SimpleNamespace(destination_policy=policy, revoked=False))
        self.gateway.connect = AsyncMock(side_effect=gateway.UpstreamError('NO_PROXIES'))

    async def send(self, wire):
        peer = ScriptedClient(wire)
        await asyncio.wait_for(self.gateway.handle(peer, peer), 2)
        return peer.buf

    async def test_declared_host_trailer_refused_before_upstream_selection(self):
        for trailer in (b'Trailer: Host', b'Trailer: X-Hash\r\nTrailer: Foo, \thOsT , Bar'):
            request = (b'POST http://service.invalid/ HTTP/1.1\r\nHost: service.invalid\r\n'
                       b'Transfer-Encoding: chunked\r\n' + trailer + b'\r\n\r\n0\r\n\r\n')
            self.assertIn(b' 400 ', await self.send(request))
        self.gateway.connect.assert_not_awaited()

    async def test_undeclared_host_trailer_closes_stream_without_forwarding_trailers(self):
        reader = asyncio.StreamReader()
        reader.feed_data(b'1\r\nx\r\n0\r\nX-Hash: fine\r\nhOST: other.invalid\r\n\r\n')
        reader.feed_eof()
        writer = ScriptedClient()
        writer.exchange = self.gateway._traffic.begin('forward')
        await gateway._forward_body(reader, writer, 1, None, None)
        self.assertTrue(writer.closed)
        self.assertEqual(writer.buf, b'1\r\nx\r\n0\r\n')

    async def test_socks_malformed_and_unlisted_names_never_reach_selection(self):
        intro = b'\x05\x01\x00\x05\x01\x00'
        for name in (b'unknown.invalid', b'xn--.invalid', b'\xff.invalid'):
            response = await self.send(intro + bytes([3, len(name)]) + name + b'\x01\xbb')
            self.assertIn(response[:4], (b'\x05\x00\x05\x02', b'\x05\x00\x05\x07'))
        self.gateway.connect.assert_not_awaited()

    async def test_socks_idna_domain_and_ip_forms(self):
        intro = b'\x05\x01\x00\x05\x01\x00'
        for name in (NAME, NAME.upper() + b'.', b'service.invalid.'):
            response = await self.send(intro + bytes([3, len(name)]) + name + b'\x01\xbb')
            self.assertEqual(response[:4], b'\x05\x00\x05\x01')
            self.assertEqual(self.gateway.connect.await_args.args, (name.lower().decode('ascii'), 443))
        for kind, address in ((1, ALLOWED[2]), (4, ALLOWED[3])):
            response = await self.send(intro + bytes([kind]) + ipaddress.ip_address(address).packed + b'\x01\xbb')
            self.assertEqual(response[:4], b'\x05\x00\x05\x01')
            self.assertEqual(self.gateway.connect.await_args.args, (address, 443))

    async def test_initial_authority_port_and_legacy_requests_without_host(self):
        for line in (b'GET http://service.invalid:8080/ HTTP/1.1\r\nHost: service.invalid',
                     b'CONNECT service.invalid:8443 HTTP/1.1\r\nHost: service.invalid:443'):
            self.assertIn(b' 403 ', await self.send(line + b'\r\n\r\n'))
        self.gateway.connect.assert_not_awaited()
        for line in (b'GET http://service.invalid/ HTTP/1.0',
                     b'GET http://service.invalid./ HTTP/1.1',
                     b'GET http://' + NAME + b'/ HTTP/1.1\r\nHost: ' + NAME.upper(),
                     b'CONNECT service.invalid:443 HTTP/1.1',
                     b'CONNECT service.invalid.:8443 HTTP/1.1\r\nHost: service.invalid:8443',
                     b'GET http://192.0.2.4/ HTTP/1.1\r\nHost: 192.0.2.4',
                     b'CONNECT [2001:db8::4]:443 HTTP/1.1\r\nHost: [2001:db8::4]'):
            self.assertIn(b' 502 ', await self.send(line + b'\r\n\r\n'))

    async def test_private_guard_checks_normalized_numeric_targets_before_access_lookup(self):
        with patch.object(personal_gateway.engine, 'load_local_denylist',
                          return_value=SimpleNamespace(error=True)) as load:
            for host in (ALLOWED[2], ALLOWED[2] + '.', ALLOWED[3] + '.'):
                with self.assertRaises(gateway.UpstreamError):
                    await self.gateway._tunnel(self.gateway.endpoint.canonical, host, 443, False)
            load.assert_not_called()
            with self.assertRaises(gateway.UpstreamError):
                await self.gateway._tunnel(self.gateway.endpoint.canonical, 'service.invalid.', 443, False)
            load.assert_called_once()
