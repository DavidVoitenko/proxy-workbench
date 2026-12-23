"""Public routing must refuse protected names before any upstream selection."""
import asyncio
from pathlib import Path
import tempfile
import unittest
from unittest.mock import AsyncMock

from proxy_workbench.gateway import server as gateway
from proxy_workbench.base import route_policy
from proxy_workbench.vpn import sensitive as vpn_sensitive
from tests.support.gateway_support import ScriptedClient
from tests.support.offline_guard import offline_network


class PublicGatewayTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        data = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.relay = gateway.Gateway(gateway.Pool(data))
        self.relay.connect = AsyncMock(side_effect=gateway.UpstreamError('NO_PROXIES'))

    async def request(self, wire):
        peer = ScriptedClient(wire)
        await asyncio.wait_for(self.relay.handle(peer, peer), 2)
        return peer.buf

    async def test_domains_in_all_categories_require_private_routes(self):
        for category, names in vpn_sensitive._GROUPS.items():
            name = ('sub.' + names[0]).encode('ascii')
            with self.subTest(category=category):
                self.assertTrue(route_policy.requires_personal_exit(name.decode()))
                for line in (b'GET http://' + name + b'/ HTTP/1.1\r\nHost: safe.invalid',
                             b'GET http://safe.invalid/ HTTP/1.1\r\nHost: ' + name,
                             b'CONNECT ' + name + b':443 HTTP/1.1\r\nHost: ' + name):
                    self.assertIn(b'403 Forbidden', await self.request(line + b'\r\n\r\n'))
                wire = b'\x05\x01\x00\x05\x01\x00\x03' + bytes([len(name)]) + name + b'\x01\xbb'
                self.assertEqual((await self.request(wire))[:4], b'\x05\x00\x05\x02')
        self.relay.connect.assert_not_awaited()

    async def test_ambiguous_headers_rejected_and_normal_explicit_port_preserved(self):
        request = b'GET http://safe.invalid:8080/ HTTP/1.1\r\nHost: '
        for header in (b'safe.invalid\r\nHost: safe.invalid', b'user@safe.invalid'):
            self.assertIn(b'400 Bad Request', await self.request(request + header + b'\r\n\r\n'))
        self.relay.connect.assert_not_awaited()
        self.assertIn(b'502 Bad Gateway', await self.request(request + b'safe.invalid\r\n\r\n'))
        self.assertEqual(self.relay.connect.await_args.args[:2], ('safe.invalid', 8080))
