"""Security regression tests for public node SSRF guards and realm-opts validation."""
from __future__ import annotations

import json
import unittest

from proxy_workbench.unblock.connection import pins
from proxy_workbench.unblock.nodes import model, options, public_nodes


class SecurityDeskNodesTests(unittest.TestCase):
    def tearDown(self):
        pins.forget()

    def test_realm_opts_loopback_server_url_rejected_for_public_nodes(self):
        raw = json.dumps({
            'proxies': [{
                'name': 'hy2-realm',
                'type': 'hysteria2',
                'server': '1.1.1.1',
                'port': 443,
                'password': 'secret',
                'realm-opts': {
                    'enable': True,
                    'server-url': 'http://127.0.0.1:8765/status',
                    'realm-id': 'cabin',
                },
            }],
        }).encode()
        nodes, skipped = public_nodes._usable(raw, allow_plain=True)
        self.assertEqual(nodes, [])
        self.assertEqual(skipped.get('local_server'), 1)

        node = model.Node.build({
            'type': 'hysteria2',
            'server': '1.1.1.1',
            'port': 443,
            'password': 'secret',
            'realm-opts': {
                'enable': True,
                'server-url': 'http://127.0.0.1:8765/status',
                'realm-id': 'cabin',
                'stun-servers': ['9.9.9.9:3478'],     # a name would be looked up
            },
        }, name='hy2-realm', source='public')
        self.assertEqual(pins.look([node]), [])

    def test_realm_opts_private_stun_server_rejected_for_public_nodes(self):
        raw = json.dumps({
            'proxies': [{
                'name': 'hy2-stun',
                'type': 'hysteria2',
                'server': '1.1.1.1',
                'port': 443,
                'password': 'secret',
                'realm-opts': {
                    'enable': True,
                    'server-url': 'https://1.1.1.1/realm',
                    'realm-id': 'cabin',
                    'stun-servers': ['192.168.1.1:3478'],
                },
            }],
        }).encode()
        nodes, skipped = public_nodes._usable(raw, allow_plain=True)
        self.assertEqual(nodes, [])
        self.assertEqual(skipped.get('local_server'), 1)

        node = model.Node.build({
            'type': 'hysteria2',
            'server': '1.1.1.1',
            'port': 443,
            'password': 'secret',
            'realm-opts': {
                'enable': True,
                'server-url': 'https://1.1.1.1/realm',
                'realm-id': 'cabin',
                'stun-servers': ['192.168.1.1:3478'],
            },
        }, name='hy2-stun', source='public')
        self.assertEqual(pins.look([node]), [])

    def test_pins_names_includes_realm_server_url_and_stun_servers(self):
        node = model.Node.build({
            'type': 'hysteria2',
            'server': '1.1.1.1',
            'port': 443,
            'password': 'secret',
            'realm-opts': {
                'enable': True,
                'server-url': 'https://internal.example/realm',
                'realm-id': 'cabin',
                'stun-servers': ['stun.internal.example:3478'],
            },
        }, name='hy2-names', source='public')
        self.assertEqual(pins.names(node), ('internal.example', 'stun.internal.example'))

    def test_public_host_rejects_nat64_and_6to4_private_addresses(self):
        for bad in (
            '64:ff9b::127.0.0.1',
            '64:ff9b::192.168.1.1',
            '2002:7f00:0001::1',
            '64:ff9b:1::1.1.1.1',
        ):
            with self.subTest(host=bad):
                self.assertFalse(public_nodes.public_host(bad))

    def test_pins_look_rejects_literal_private_public_node(self):
        for ip in ('127.0.0.1', '64:ff9b::127.0.0.1'):
            with self.subTest(ip=ip):
                node = model.Node.build({
                    'type': 'socks5',
                    'server': ip,
                    'port': 1080,
                }, name='bad-literal', source='public')
                self.assertEqual(pins.look([node]), [])

    def test_options_rejects_malformed_realm_stun_servers(self):
        for bad_stun in (['127.0.0.1:3478/bad'], ['bad host'], ['user@stun.example:3478']):
            with self.subTest(stun=bad_stun):
                with self.assertRaises(model.UnblockError) as ctx:
                    options.make({
                        'type': 'hysteria2',
                        'server': '1.1.1.1',
                        'port': 443,
                        'password': 'secret',
                        'realm-opts': {
                            'enable': True,
                            'server-url': 'https://r.example',
                            'realm-id': 'cabin',
                            'stun-servers': bad_stun,
                        },
                    })
                self.assertEqual(ctx.exception.code, 'invalid_field')


class SecurityDeskResolveTests(unittest.IsolatedAsyncioTestCase):
    async def test_resolve_refuses_literal_fake_ip_url(self):
        with self.assertRaises(model.UnblockError) as ctx:
            await public_nodes._resolve('198.18.0.1', 443, allow_private=False)
        self.assertEqual(ctx.exception.code, 'source_private_address')


if __name__ == '__main__':
    unittest.main()
