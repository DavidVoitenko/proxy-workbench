import json
import unittest

from proxy_workbench.unblock.nodes.model import FIELDS, IMPORT_FIELDS, SECRETS, Node, UnblockError, unique


VLESS = {'type': 'vless', 'server': 'Example.COM', 'port': '443', 'uuid': 'a-secret-id', 'tls': True,
         'servername': 'www.example.org', 'client-fingerprint': 'chrome',
         'reality-opts': {'public-key': 'pk', 'short-id': '01'}}


class Model(unittest.TestCase):
    def test_build_normalizes_and_public_hides_the_account(self):
        node = Node.build(VLESS, ' My \x00 node ')
        self.assertEqual((node.server, node.port, node.name), ('example.com', 443, 'My node'))
        self.assertEqual((node.security, node.transport, node.sni), ('reality', 'tcp', 'www.example.org'))
        self.assertNotIn('a-secret-id', json.dumps(node.public()) + repr(node))

    def test_unknown_type_field_and_values_are_rejected(self):
        for options, code in (({'type': 'direct'}, 'unsupported_type'),
                              (dict(VLESS, script='x'), 'unsupported_field'),
                              (dict(VLESS, **{'dialer-proxy': 'x'}), 'unsupported_field'),
                              (dict(VLESS, server='a b'), 'invalid_server'),
                              (dict(VLESS, port=0), 'invalid_port'),
                              (dict(VLESS, uuid=object()), 'invalid_field')):
            with self.subTest(code=code), self.assertRaises(UnblockError) as caught:
                Node.build(options)
            self.assertEqual(caught.exception.code, code)

    def test_half_of_a_surrogate_pair_is_an_invalid_field(self):
        """It has no bytes: `key` and `unique` would fail with an error of their own."""
        for options in (dict(VLESS, uuid='a\ud83d'), dict(VLESS, **{'reality-opts': {'public-key': '\udc00'}}),
                        dict(VLESS, **{'ws-opts': {'headers': {'X\ud800': 'a'}}}), dict(VLESS, alpn=['\udfff'])):
            with self.subTest(options), self.assertRaisesRegex(UnblockError, '^invalid_field$'):
                Node.build(options)
        node = Node.build(dict(VLESS, uuid='\U0001f680'), 'a\ud83db')
        self.assertEqual((node.name, unique([node, node])), ('a b', [node]))

    def test_what_every_kind_uses(self):
        for options, transport, over_udp, security in (
                ({'type': 'hysteria'}, 'quic', True, 'tls'), ({'type': 'tuic'}, 'quic', True, 'tls'),
                ({'type': 'hysteria2'}, 'quic', True, 'tls'), ({'type': 'wireguard'}, 'udp', True, 'none'),
                ({'type': 'mieru', 'transport': 'UDP'}, 'udp', True, 'none'), ({'type': 'mieru'}, 'tcp', False, 'none'),
                ({'type': 'vmess', 'network': 'mkcp'}, 'mkcp', True, 'none'), ({'type': 'ssr'}, 'tcp', False, 'none'),
                ({'type': 'vless', 'network': 'xhttp', 'tls': True, 'alpn': ['h3']}, 'xhttp', True, 'tls'),
                ({'type': 'vless', 'network': 'xhttp', 'tls': True, 'alpn': ['h2']}, 'xhttp', False, 'tls'),
                ({'type': 'snell'}, 'tcp', False, 'none'), ({'type': 'anytls'}, 'tcp', False, 'tls')):
            with self.subTest(options):
                node = Node.build({'server': 'a.example', 'port': 1, **options})
                self.assertEqual((node.transport, node.over_udp, node.security), (transport, over_udp, security))

    def test_identity_ignores_the_label_and_copies_are_independent(self):
        first, second = Node.build(VLESS, 'one'), Node.build(VLESS, 'two')
        self.assertEqual(first, second)
        changed = first.outbound(via='Hop')
        changed['reality-opts']['public-key'] = 'other'
        self.assertEqual(first.options['reality-opts']['public-key'], 'pk')
        self.assertEqual(changed['dialer-proxy'], 'Hop')
        self.assertNotEqual(first, first.replace(server='198.51.100.7'))

    def test_unique_keeps_order_and_makes_labels_distinct(self):
        nodes = [Node.build(dict(VLESS, port=p), 'same') for p in (1, 2, 2, 3)]
        self.assertEqual([n.name for n in unique(nodes)], ['same', 'same (2)', 'same (3)'])

    def test_secret_fields_belong_to_known_types(self):
        self.assertFalse(SECRETS - frozenset().union(*IMPORT_FIELDS.values()))


if __name__ == '__main__':
    unittest.main()
