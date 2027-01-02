"""Check Compose's public route policy using only synthetic offline destinations."""
import asyncio
import base64
from pathlib import Path
import tempfile
import unittest
from unittest.mock import AsyncMock, patch

from proxy_workbench.gateway import container_gateway, server as gateway
from proxy_workbench.base import route_policy
from tests.support.gateway_support import ScriptedClient
from tests.support.offline_guard import offline_network


class ContainerGatewayPolicyTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        data = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.pool = gateway.Pool(data)
        self.token = 'fixture-password-only-for-tests'
        self.relay = container_gateway._listener(self.pool, self.token, gateway.Bind(host='0.0.0.0', lan=True))
        self.relay.connect = AsyncMock(side_effect=gateway.UpstreamError('NO_PROXIES'))
        self.enterContext(patch.object(route_policy, 'requires_personal_exit',
                                       side_effect=lambda host: host == 'protected.invalid'))

    async def request(self, wire):
        peer = ScriptedClient(wire)
        await asyncio.wait_for(self.relay.handle(peer, peer), 2)
        return peer.buf

    def http(self, line, token=None):
        auth = b'' if token is None else (
            b'\r\nProxy-Authorization: Basic ' + base64.b64encode(b'workbench:' + token.encode()))
        return self.request(line + auth + b'\r\n\r\n')

    async def test_protected_destinations_are_refused_before_upstream_selection(self):
        for line in (b'GET http://protected.invalid/ HTTP/1.1\r\nHost: protected.invalid',
                     b'GET http://ordinary.invalid/ HTTP/1.1\r\nHost: protected.invalid',
                     b'CONNECT protected.invalid:443 HTTP/1.1\r\nHost: protected.invalid'):
            with self.subTest(line=line):
                self.assertIn(b'403 Forbidden', await self.http(line, self.token))
        host = b'protected.invalid'
        password = self.token.encode()
        wire = (b'\x05\x01\x02\x01\x09workbench' + bytes([len(password)]) + password +
                b'\x05\x01\x00\x03' + bytes([len(host)]) + host + b'\x01\xbb')
        self.assertEqual((await self.request(wire))[:6], b'\x05\x02\x01\x00\x05\x02')
        self.relay.connect.assert_not_awaited()

    async def test_authentication_and_ordinary_routing_are_unchanged(self):
        line = b'GET http://ordinary.invalid/ HTTP/1.1\r\nHost: ordinary.invalid'
        self.assertIn(b'407 Proxy Authentication Required', await self.http(line))
        self.assertIn(b'407 Proxy Authentication Required', await self.http(line, 'wrong'))
        self.relay.connect.assert_not_awaited()
        self.assertIn(b'502 Bad Gateway', await self.http(line, self.token))
        self.relay.connect.assert_awaited_once()
        self.assertEqual(self.relay.connect.await_args.args[:2], ('ordinary.invalid', 80))

    async def test_a_session_name_keeps_its_address_as_the_guide_says(self):
        password = self.token.encode()
        line = b'GET http://ordinary.invalid/ HTTP/1.1\r\nHost: ordinary.invalid'
        for secret, answer in ((password, b'502 Bad Gateway'), (b'wrong', b'407 Proxy Authentication Required')):
            auth = b'\r\nProxy-Authorization: Basic ' + base64.b64encode(b'session-a1:' + secret) + b'\r\n\r\n'
            self.assertIn(answer, await self.request(line + auth))
        self.relay.connect.assert_awaited_once()
        self.assertEqual(self.relay.connect.await_args.kwargs['session'], 'a1')
        host = b'ordinary.invalid'
        wire = (b'\x05\x01\x02\x01\x0asession-a1' + bytes([len(password)]) + password +
                b'\x05\x01\x00\x03' + bytes([len(host)]) + host + b'\x01\xbb')
        self.assertEqual((await self.request(wire))[:4], b'\x05\x02\x01\x00')
        self.assertEqual(self.relay.connect.await_args.kwargs['session'], 'a1')

    async def test_status_and_traffic_still_redact_pool_addresses(self):
        marker = 'http://192.0.2.14:8080'
        snapshot = AsyncMock(side_effect=lambda limit: {'top': [marker] if limit else []})
        with patch.object(self.pool, 'asnapshot', snapshot):
            reply = await self.http(b'GET /status HTTP/1.1\r\nHost: localhost', self.token)
        self.assertIn(b'200 OK', reply)
        snapshot.assert_awaited_once_with(0)
        self.assertNotIn(marker.encode(), reply)
        self.relay._traffic.failed_attempt(marker)
        report = self.relay.traffic_snapshot(include_proxies=True)
        self.assertEqual(report['proxies'], [])
        self.assertNotIn(marker, str(report))

    async def test_ordinary_forwarding_normalizes_host_to_the_selected_authority(self):
        peer = ScriptedClient(b'')
        fields = [(b'host', b'Host: alternate.invalid')]
        refused = await self.relay._http_policy_refusal(
            peer, 'ordinary.invalid:8080', fields, 'ordinary.invalid', 8080, '/',
            'http://ordinary.invalid:8080/')
        self.assertFalse(refused)
        self.assertEqual(fields, [(b'host', b'Host: ordinary.invalid:8080')])

    async def test_private_listener_keeps_its_personal_route_policy(self):
        self.relay = gateway.Gateway(self.pool, token=self.token, private=True)
        self.relay.connect = AsyncMock(side_effect=gateway.UpstreamError('NO_PROXIES'))
        line = b'CONNECT protected.invalid:443 HTTP/1.1\r\nHost: protected.invalid'
        self.assertIn(b'502 Bad Gateway', await self.http(line, self.token))
        self.relay.connect.assert_awaited_once()
