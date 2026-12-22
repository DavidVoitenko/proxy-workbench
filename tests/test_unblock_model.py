import json
import unittest

from proxy_workbench.unblock.model import FIELDS, SECRETS, Node, UnblockError, unique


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
        self.assertFalse(SECRETS - frozenset().union(*FIELDS.values()))


if __name__ == '__main__':
    unittest.main()
