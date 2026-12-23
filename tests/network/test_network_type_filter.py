"""Network types must be proved by an operator's local file, without DNS or a remote API."""
from contextlib import redirect_stdout
import io
import ipaddress
import json
import os
from pathlib import Path
import socket
import tempfile
import unittest
from unittest.mock import Mock, patch

from proxy_workbench.proxies.checks.geography import geoip
from proxy_workbench.network import facts, overlap as network_overlap
from tests.support.offline_guard import offline_network
from tests.network.test_network_overlap import asn, entry


HEADER = 'network,asn,as_name,as_type,is_mobile,is_hosting,is_residential,network_type\n'
DATA = HEADER + (
    '192.0.2.0/26,AS64496,Example,isp,false,false,true,\n'
    '192.0.2.64/26,AS64496,Residential Homes,isp,false,false,,\n'
    '192.0.2.128/26,AS64496,Example,isp,true,false,,\n'
    '192.0.2.192/26,AS64497,Example,hosting,,true,,\n'
    '2001:db8::/64,AS64498,Example,isp,0,0,,Residential\n'
    '2001:db8:0:1::/64,,Residential Carrier,business,0,0,0,\n'
)


class NetworkTypeFilter(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        for obj, method in ((socket, 'getaddrinfo'), (socket, 'gethostbyname'), (socket.socket, 'connect'),
                            (socket.socket, 'connect_ex'), (socket.socket, 'sendto')):
            blocked = self.enterContext(patch.object(obj, method, side_effect=AssertionError('unexpected network')))
            self.addCleanup(blocked.assert_not_called)
        self.file = Path(self.enterContext(tempfile.TemporaryDirectory())) / 'private-marker.csv'
        self.file.write_text(DATA, encoding='utf-8')
        self.enterContext(patch.dict(os.environ, {facts.ENV_NAME: str(self.file)}))
        self.addCleanup(facts._cached.cache_clear)

    def test_explicit_types_and_exact_residential_membership(self):
        index, error = facts.configured()
        self.assertIsNone(error)
        inputs = ['http://192.0.2.63:80', 'https://192.0.2.64:443', 'socks5://192.0.2.128:1080',
                  '192.0.2.255:1080', 'socks5h://[2001:db8::3]:1080', '2001:db8:0:1::4', '203.0.113.1']
        labels = facts.lookup_types(iter(inputs), index)
        self.assertEqual(labels, ['residential', 'isp', 'mobile', 'hosting', 'residential', 'unknown', 'unknown'])
        self.assertEqual(labels, [facts.network_type(address, index) for address in inputs])
        self.assertEqual([i for i, kind in enumerate(labels) if kind == 'residential'], [0, 4])
        self.assertEqual(facts.lookup_types(inputs, None), ['unknown'] * len(inputs))
        self.assertEqual(facts.lookup_types([], index), [])

    def test_untrusted_or_ambiguous_values_never_reach_a_lookup(self):
        invalid = [None, 42, False, b'\xc0\x00\x02\x01', {}, ['192.0.2.1'], 'not-an-ip.invalid',
                   'http://user:private-marker@192.0.2.1:8000', 'https://192.0.2.1:443/path',
                   '192.0.2.1:8000?key=private-marker', 'http://192.0.2.1:0', 'http://192.0.2.1:65536',
                   '192.0.2.1/24', '[192.0.2.1]:80', '2001:db8::1%scope', '[2001:db8::1%scope]:80',
                   '::ffff:192.0.2.1%zone', ipaddress.IPv6Interface('2001:db8::1/64')]
        index = Mock()
        lookup = Mock()
        result = facts.lookup_types(invalid, index, asn_lookup=lookup)
        self.assertEqual(result, ['unknown'] * len(invalid))
        index.lookup.assert_not_called()
        lookup.assert_not_called()

    def test_explicit_conflicts_and_negative_flags_are_not_residential(self):
        cases = [
            ('isp,1,0,1,', 'unknown', 1),
            ('isp,0,1,1,', 'unknown', 1),
            ('isp,0,0,0,residential', 'unknown', 1),
            ('hosting,,,1,', 'unknown', 1),
            ('hosting,1,,,', 'unknown', 1),
            ('isp,,,true,mobile', 'unknown', 1),
            ('isp,0,0,,hosting', 'unknown', 1),
            ('isp,,,1,residential', 'residential', 0),
            ('isp,0,0,0,', 'isp', 0),
            ('business,0,0,,', 'unknown', 0),
            ('isp,0,0,,mobile', 'unknown', 1),
        ]
        for flags, kind, conflicts in cases:
            with self.subTest(flags=flags):
                self.file.write_text(HEADER + '192.0.2.0/24,64496,Example,' + flags)
                index = facts.NetworkFacts.from_file(self.file)
                self.assertEqual((facts.network_type('192.0.2.1', index), index.conflicts), (kind, conflicts))

    def test_one_lookup_per_ip_across_spelling_ports_and_address_families(self):
        index, _ = facts.configured()
        rows = ['192.0.2.1', '::ffff:c000:201', 'socks5://[::ffff:192.0.2.1]:9000',
                ipaddress.ip_address('192.0.2.1'), '2001:0db8::1', ipaddress.ip_address('2001:db8::1')]
        asns = geoip.AsnDB([asn('192.0.2.0', '192.0.2.255', 64497, 'Other')])
        with patch.object(index, 'lookup', wraps=index.lookup) as read, \
                patch.object(asns, 'lookup', wraps=asns.lookup) as second:
            actual = facts.lookup_types(rows * 100, index, asn_lookup=second)
        self.assertEqual(actual, (['unknown'] * 4 + ['residential'] * 2) * 100)
        self.assertEqual((read.call_count, second.call_count), (2, 2))
        report = network_overlap.report([entry('A', '192.0.2.1'), entry('B', '2001:db8::1')], asns, facts=index)
        self.assertEqual(report['network_facts']['asn_conflicts'], 1)
        self.assertEqual(report['network_types'], dict(mobile=0, hosting=0, residential=1, isp=0, unknown=1))
        self.assertNotIn('residential', report['providers'][0]['network_types'])

    def test_cached_replacement_validation_and_public_output(self):
        with patch.object(facts.NetworkFacts, 'from_file', wraps=facts.NetworkFacts.from_file) as read:
            for _ in range(3):
                index, error = facts.configured()
                self.assertIsNone(error)
                self.assertEqual(facts.network_type('192.0.2.1', index), 'residential')
            self.assertEqual(read.call_count, 1)
            bad = self.file.with_name('bad.csv')
            bad.write_text(DATA.replace('Residential\n', 'private-marker\n'))
            bad.replace(self.file)
            for _ in range(2):
                index, error = facts.configured()
                self.assertEqual(error, 'invalid_network_type')
                self.assertEqual(facts.network_type('192.0.2.1', index), 'unknown')
            self.assertEqual(read.call_count, 2)
        for text, expected in [(self.file.read_text(), 2), (DATA, 0)]:
            self.file.write_text(text)
            output = io.StringIO()
            with redirect_stdout(output):
                self.assertEqual(facts.main(['validate', str(self.file)]), expected)
            self.assertNotIn('private-marker', output.getvalue())
            self.assertNotIn('192.0.2.', output.getvalue())
            if not expected:
                self.assertEqual(json.loads(output.getvalue())['network_types'],
                                 dict(mobile=1, hosting=1, residential=2, isp=1, unknown=1))
