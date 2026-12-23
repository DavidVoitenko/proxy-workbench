"""Loopback clients and a terminal HTTP fixture. No forwarding or target DNS."""
import asyncio
from functools import partial
import importlib.util
import os
import unittest
from unittest.mock import patch

import httpx
import socksio

from proxy_workbench.gateway import client_adapters as clients, server as gateway, group_ports
from proxy_workbench.base import route_policy
from proxy_workbench.vpn import sensitive as vpn_sensitive
from tests.support.gateway_support import GatewayCase, shutdown
from tests.support.offline_guard import offline_network


IP = '192.0.2.10'
PUBLIC = 'normal.demo.invalid'
GROUP = dict(schema=1, rules=[
    dict(match='blocked.demo.invalid', action='block'),
    dict(match='blocked.finance.demo.invalid', action='block'),
    dict(match='*.demo.invalid', action='allow'),
    dict(match='192.0.2.0/24', action='allow'),
])


class SensitiveClientTests(GatewayCase):
    async def asyncSetUp(self):
        violations = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, violations, [])
        await super().asyncSetUp()
        # Exercise the production matcher with synthetic suffixes in addition
        # to its real catalog. No client is ever given a real service name.
        self.names = {category: f'{category}.demo.invalid' for category in sorted(vpn_sensitive.CATEGORIES)}
        self.assertEqual(len(self.names), 8)
        domains = dict(vpn_sensitive.BUILTIN)
        domains.update({name: category for category, name in self.names.items()})
        self.enterContext(patch.object(vpn_sensitive, 'matches', partial(vpn_sensitive.matches, domains=domains)))
        self.connections = 0

        async def terminal(reader, writer):
            self.connections += 1
            try:
                await reader.readuntil(b'\r\n\r\n')
                writer.write(b'HTTP/1.1 200 OK\r\nContent-Length: 0\r\nConnection: close\r\n\r\n')
                await writer.drain()
            finally:
                await shutdown(writer)

        self.publish([f'http://127.0.0.1:{await self.listen(terminal)}'])

    async def gateway_for(self, *, group=False, private=False):
        if group:
            manager = group_ports.GroupPorts(self.home)
            self.addCleanup(manager.close)
            identity = manager.action(dict(action='save', name='Test', port=8981))['groups'][0]['id']
            manager.action(dict(action='policy-set', id=identity, policy=GROUP))
            pool = manager._pool(manager._groups[identity])
        else:
            pool = gateway.Pool(self.home)
        await pool.arefresh()
        self.reserve = self.enterContext(patch.object(pool, 'reserve', wraps=pool.reserve))
        self.relay = gateway.Gateway(pool, private=private)
        self.port = await self.listen(self.relay.handle)
        self.addAsyncCleanup(self.relay.shutdown, 0)
        self.proxy = f'http://127.0.0.1:{self.port}'

    async def socks_reply(self, host):
        async with asyncio.timeout(4):
            reader, writer = await asyncio.open_connection('127.0.0.1', self.port)
            try:
                client = socksio.SOCKS5Connection()
                method = socksio.SOCKS5AuthMethod.NO_AUTH_REQUIRED
                client.send(socksio.SOCKS5AuthMethodsRequest([method]))
                writer.write(client.data_to_send())
                self.assertEqual(client.receive_data(await reader.readexactly(2)).method, method)
                client.send(socksio.SOCKS5CommandRequest.from_address(socksio.SOCKS5Command.CONNECT, (host, 443)))
                writer.write(client.data_to_send())
                return client.receive_data(await reader.readexactly(10)).reply_code
            finally:
                await shutdown(writer)

    async def check_categories(self, policy):
        async with httpx.AsyncClient(proxy=self.proxy, trust_env=False) as client:
            for category, name in self.names.items():
                with self.subTest(category=category):
                    host = f'Login.{name.upper()}.'
                    if policy:
                        self.assertTrue(policy.allows(host, 443))
                        self.assertTrue(policy.allows(IP, 80))
                    self.assertEqual(route_policy.dry_run(policy, host, public_gateway=True)['reason'], 'personal_only')
                    before = self.relay._personal_only_refusals
                    self.assertEqual((await client.get(f'http://{name}/')).status_code, 403)
                    self.assertEqual((await client.get(f'http://{IP}/', headers={'Host': host})).status_code, 403)
                    with self.assertRaisesRegex(httpx.ProxyError, '403'):
                        await client.get(f'https://{host}/')
                    # Set the outer CONNECT header, not a header inside TLS.
                    proxy = httpx.Proxy(self.proxy, headers={'Host': host + ':443'})
                    async with httpx.AsyncClient(proxy=proxy, trust_env=False) as tunnel:
                        with self.assertRaisesRegex(httpx.ProxyError, '403'):
                            await tunnel.get(f'https://{IP}/')
                    self.assertEqual(await self.socks_reply(host), socksio.SOCKS5ReplyCode.CONNECTION_NOT_ALLOWED_BY_RULESET)
                    self.reserve.assert_not_called()
                    self.assertEqual(self.connections, 0)
                    self.assertEqual(self.relay._personal_only_refusals - before, 5)

            # A bare IP carries no name. Normal group restrictions still apply.
            for target in (PUBLIC, IP):
                self.assertEqual((await client.get(f'http://{target}/')).status_code, 200)
                self.assertEqual(await self.socks_reply(target), socksio.SOCKS5ReplyCode.SUCCEEDED)
            self.assertEqual(self.connections, 4)

    async def test_unrestricted_public_gateway(self):
        await self.gateway_for()
        await self.check_categories(None)

    async def test_group_permissions_never_override_protection(self):
        await self.gateway_for(group=True)
        async with httpx.AsyncClient(proxy=self.proxy, trust_env=False) as client:
            for target in ('blocked.demo.invalid', '192.0.3.1'):
                self.assertEqual((await client.get(f'http://{target}/')).status_code, 403)
            self.assertEqual((await client.get(f'http://{IP}/', headers={'Host': PUBLIC})).status_code, 403)
            self.assertEqual(self.relay._personal_only_refusals, 0)
            # Even an explicit group block must give the same reason as preview.
            name = 'blocked.finance.demo.invalid'
            self.assertFalse(self.relay.pool.route_policy.allows(name, 80))
            self.assertEqual((await client.get(f'http://{name}/')).status_code, 403)
            self.assertEqual(self.relay._personal_only_refusals, 1)
            self.reserve.assert_not_called()
        await self.check_categories(self.relay.pool.route_policy)

    @unittest.skipUnless(importlib.util.find_spec('requests'), 'optional Requests client')
    async def test_requests_adapter(self):
        await self.gateway_for(group=True)
        self.enterContext(patch.dict(os.environ, PROXY_WORKBENCH_GATEWAY_TOKEN=''))

        def exercise():
            with clients.requests_session(port=self.port) as client:
                for name in self.names.values():
                    response = client.get(f'http://{IP}/', headers={'Host': name}, timeout=4, allow_redirects=False)
                    self.assertEqual(response.status_code, 403)
                self.reserve.assert_not_called()
                self.assertEqual(self.connections, 0)
                self.assertEqual(client.get(f'http://{PUBLIC}/', timeout=4, allow_redirects=False).status_code, 200)

        await asyncio.to_thread(exercise)
        self.assertEqual(self.connections, 1)
        self.assertEqual(self.relay._personal_only_refusals, 8)

    async def test_private_listener_keeps_its_own_policy(self):
        await self.gateway_for(group=True, private=True)
        async with httpx.AsyncClient(proxy=self.proxy, trust_env=False) as client:
            self.assertEqual((await client.get('http://blocked.demo.invalid/')).status_code, 403)
            self.reserve.assert_not_called()
            self.assertEqual((await client.get(f'http://{self.names["finance"]}/')).status_code, 200)
            self.assertEqual(self.connections, 1)
