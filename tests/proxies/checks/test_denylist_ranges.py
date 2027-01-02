"""Local policy equivalence at IPv4 and IPv6 range boundaries."""
import hashlib
import ipaddress
import random
import socket
import unittest
from unittest.mock import patch
from urllib.parse import urlsplit

from proxy_workbench.proxies.checks import engine as p, reputation
from proxy_workbench.proxies.checks.reputation import Denylist


class DenylistRanges(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(patch.object(socket, 'getaddrinfo', side_effect=AssertionError('unexpected DNS')))
        self.addCleanup(guard.assert_not_called)

    def test_numeric_cache_is_bounded_and_never_reuses_an_admission_decision(self):
        rules = Denylist.from_text('192.0.2.0/28')
        endpoint = 'http://192.0.2.5:8080'
        with patch.object(reputation, '_LITERAL_LIMIT', 3):
            for i in range(32):
                name = f'192.0.2.{i}'
                self.assertEqual(rules.match(f'http://{name}:80'), 'cidr' if i < 16 else None)
                self.assertLessEqual(len(rules._literals), 3)
            self.assertEqual(rules.match(endpoint), 'cidr')
            rules.ips.add(ipaddress.ip_address('192.0.2.5'))
            self.assertEqual(rules.match(endpoint), 'ip')
            rules.proxies.add(endpoint)
            self.assertEqual(rules.match(endpoint), 'proxy')
            self.assertEqual(rules.match('socks5://192.0.2.5:1080'), 'ip')
            rules.proxies.clear()
            rules.ips.clear()
            self.assertEqual(rules.match(endpoint), 'cidr')
            self.assertIsNone(Denylist.from_text('198.51.100.0/24').match(endpoint))
        self.assertTrue(all(str(ipaddress.ip_address(host)) == host for host in rules._literals))

    def test_the_ipv6_form_of_an_ipv4_address_does_not_slip_past_a_rule(self):
        for rule, kind in (('192.0.2.5', 'ip'), ('192.0.2.0/24', 'cidr'),
                           ('::ffff:192.0.2.5', 'ip'), ('::ffff:192.0.2.0/120', 'cidr')):
            rules = Denylist.from_text(rule)
            for endpoint in ('http://192.0.2.5:8080', 'http://[::ffff:192.0.2.5]:8080',
                             'socks5://[::ffff:c000:205]:1080'):
                with self.subTest(rule=rule, endpoint=endpoint):
                    self.assertEqual(rules.match(endpoint), kind)
            self.assertIsNone(rules.match('http://[::ffff:198.51.100.5]:8080'))
        self.assertEqual(Denylist.from_text('::/0').match('http://[2001:db8::1]:80'), 'cidr')

    def test_noncanonical_authorities_keep_the_standard_url_and_ip_parser_semantics(self):
        rules = Denylist.from_text('192.0.2.0/24\n2001:db8::/32')
        cases = ('https://192.0.2.1:8080/path', 'HTTP://192.0.2.4:80', '//192.0.2.5:123',
                 'http://[2001:DB8::7]:8000', 'socks5://[2001:db8::9%zone]:8000',
                 'socks4://[192.0.2.5]:80', 'https://192.0.2.999:80', 'http://192.0.2.001:80',
                 'http://[2001:db8::1', 'https://a.b.c.invalid:80', 'http://example.invalid:80/192.0.2.7')
        for endpoint in cases:
            with self.subTest(endpoint=endpoint):
                try:
                    ip = ipaddress.ip_address(urlsplit(endpoint).hostname)
                    expected = 'cidr' if any(ip in network for network in rules.networks) else None
                except ValueError:
                    expected = None
                self.assertEqual(rules.match(endpoint), expected)
        self.assertFalse(rules._literals)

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
