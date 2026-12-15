"""Local policy equivalence at IPv4 and IPv6 range boundaries."""
import hashlib
import ipaddress
import random
import socket
import unittest
from unittest.mock import patch

from proxy_workbench import proxytool as p
from proxy_workbench.reputation import Denylist


class DenylistRanges(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(patch.object(socket, 'getaddrinfo', side_effect=AssertionError('unexpected DNS')))
        self.addCleanup(guard.assert_not_called)

    def test_adjacent_overlapping_and_single_address_ranges_keep_rule_precedence(self):
        lines = ['192.0.2.0/28', '192.0.2.16/28', '192.0.2.2/31', '192.0.2.33/32',
                 '192.0.2.19', 'http://192.0.2.19:80', '2001:db8::/127', '2001:db8::2/128',
                 '2001:db8::4/128', '2001:db8::5/128']
        rules = Denylist.from_text('\ufeff' + '\n'.join(lines + lines), p.normalize_custom)
        self.assertEqual((rules.rules, rules.invalid), (len(lines), []))
        self.assertEqual(rules.match('http://192.0.2.19:80'), 'proxy')
        self.assertEqual(rules.match('http://192.0.2.19:81'), 'ip')
        self.assertEqual(rules.match('socks5://192.0.2.31:8080'), 'cidr')
        self.assertIsNone(rules.match('http://192.0.2.32:80'))
        self.assertEqual(rules.match('http://192.0.2.33:80'), 'cidr')
        self.assertEqual(rules.match('http://[2001:db8::2]:80'), 'cidr')
        self.assertIsNone(rules.match('http://[2001:db8::3]:80'))
        self.assertEqual(rules.match('http://[2001:db8::4]:80'), 'cidr')
        self.assertIsNone(rules.match('http://host.invalid:80'))
        keys = ['cidr:' + item for item in lines[:4] + lines[6:]] + ['ip:' + lines[4], 'proxy:' + lines[5]]
        expected = hashlib.sha256('\n'.join(sorted(keys)).encode()).hexdigest()
        self.assertEqual(rules.digest, expected)

    def test_whole_family_and_largest_possible_addresses_do_not_spill_to_other_family(self):
        for network, members, other in (
                ('0.0.0.0/0', ['0.0.0.0', '255.255.255.255'], '[::1]'),
                ('::/0', ['[::]', '[ffff:ffff:ffff:ffff:ffff:ffff:ffff:ffff]'], '0.0.0.1')):
            rules = Denylist.from_text(network)
            for host in members:
                self.assertEqual(rules.match(f'http://{host}:80'), 'cidr')
            self.assertIsNone(rules.match(f'http://{other}:80'))

    def test_mixed_ranges_match_the_standard_library_at_every_edge(self):
        rng = random.Random(58)
        nets = []
        samples = []
        for pool in (ipaddress.ip_network('192.0.2.0/24'), ipaddress.ip_network('2001:db8::/32')):
            for _ in range(128):
                length = rng.randint(pool.prefixlen + 4, pool.max_prefixlen)
                address = pool.network_address + rng.randrange(pool.num_addresses)
                subnet = ipaddress.ip_network((address, length), strict=False)
                nets.append(subnet)
                samples.extend((subnet.network_address - 1, subnet.network_address, address,
                                subnet.broadcast_address, subnet.broadcast_address + 1))
        rules = Denylist(networks=nets)
        for address in samples:
            host = f'[{address}]' if address.version == 6 else str(address)
            expected = 'cidr' if any(address in net for net in nets) else None
            self.assertEqual(rules.match(f'http://{host}:8080'), expected, host)
