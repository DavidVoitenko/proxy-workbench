"""Private inventory counts use numeric host identity and current access evidence."""
import ipaddress
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench.proxies.checks.geography import geoip
from proxy_workbench.network import facts, overlap
from tests.network.test_network_overlap import asn, entry


HEADER = 'network,asn,as_name,as_type\n'


class NetworkIdentityTests(unittest.TestCase):
    def setUp(self):
        self.path = Path(self.enterContext(tempfile.TemporaryDirectory())) / 'synthetic.csv'

    def index(self, *rows):
        self.path.write_text(HEADER + ''.join(row + '\n' for row in rows), encoding='utf-8')
        return facts.NetworkFacts.from_file(self.path)

    def test_equivalent_spellings_and_logins_share_hosts_but_keep_entry_counts(self):
        index = self.index('::ffff:c000:200/120,AS64496,Example,isp',
                           '2001:DB8::/64,AS64497,Example Two,hosting')
        rows = [
            dict(entry('A', '192.0.2.17', 1, 0), username='login-one'),
            dict(entry('A', '192.0.2.17', 1, 1), username='login-two'),
            entry('A', '::FFFF:192.0.2.17', port=9000),
            entry('B', '0:0:0:0:0:FFFF:C000:0211', 1, 0),
            entry('A', '2001:0DB8:0000:0000:0000:0000:0000:0001', 1, 0),
            entry('B', '2001:db8::1', 1, 0),
            entry('B', 'service.invalid'),
        ]
        with patch.object(index, 'lookup', wraps=index.lookup) as lookup:
            report = overlap.report(rows, facts=index)
        self.assertEqual(lookup.call_count, 2)
        self.assertEqual(report, overlap.report(list(reversed(rows)), facts=index))
        self.assertEqual(report['network_types'], dict(mobile=0, hosting=2, isp=4, unknown=1))
        self.assertEqual((report['unknown_family'], report['unknown_asn']), (1, 0))
        self.assertEqual((report['ipv4_24'], report['ipv6_64'], report['shared_networks']), (1, 1, 2))
        self.assertEqual((report['asns'], report['shared_asns']), (2, 2))
        self.assertEqual((report['measured_7d'], report['successful_7d']), (2, 1))
        a, b = report['providers']
        self.assertEqual((a['items'], a['success_rate_7d'], b['items'], b['success_rate_7d']), (4, .5, 3, 0))
        for marker in ('192.0.2.', '2001:', 'FFFF', 'c000', 'login-', '.invalid'):
            self.assertNotIn(marker, json.dumps(report))

    def test_invalid_or_unpaired_revisions_cannot_supply_weekly_success(self):
        index = self.index('192.0.2.0/24,64496,Example,isp')
        for change in (None, True, 1.0, '1', 0, -1):
            for current, saved in ((1, change), (change, 1), (change, change)):
                with self.subTest(current=current, saved=saved):
                    row = dict(entry('A', '192.0.2.1', revision=saved), revision=current)
                    result = overlap.report([row], facts=index)
                    self.assertEqual((result['measured_7d'], result['unmeasured_items_7d']), (0, 1))
                    self.assertIsNone(result['success_rate_7d'])
        rows = [entry('A', '192.0.2.1', revision=1),
                dict(entry('A', '192.0.2.1'), revision=1),
                dict(entry('A', '192.0.2.1', 1, 0, revision=2), revision=2)]
        result = overlap.report(rows, facts=index)
        self.assertEqual((result['unmeasured_items_7d'], result['measured_7d'], result['successful_7d']), (2, 1, 0))

    def test_mapped_subranges_conflict_in_either_order_and_adjacent_ranges_stay_distinct(self):
        mapped = '::FFFF:C000:0200/121,AS64496,Left,isp'
        for other in ('192.0.2.0/24', '::ffff:192.0.2.0/121', '192.0.2.127/32'):
            right = other + ',AS64497,Right,hosting'
            for rows in ((mapped, right), (right, mapped)):
                with self.subTest(rows=rows), self.assertRaisesRegex(facts.FactError, 'overlapping_networks'):
                    self.index(*rows)
        index = self.index('192.0.2.128/25,AS64497,Right,hosting', mapped)
        self.assertEqual(index.lookup('192.0.2.127')['asn'], 64496)
        self.assertEqual(index.lookup('::ffff:192.0.2.128')['asn'], 64497)
        self.assertIsNone(index.lookup('::192.0.2.128'))  # Native IPv6, outside the mapped block.

    def test_conflicting_asns_remain_unknown_across_mapped_aliases_and_logins(self):
        index = self.index('::ffff:192.0.2.0/120,64496,One,hosting')
        other = geoip.AsnDB([asn('192.0.2.0', '192.0.2.255', 64497, 'Two')])
        rows = [entry('A', '192.0.2.1'), entry('B', '::ffff:c000:201')]
        with patch.object(other, 'lookup', wraps=other.lookup) as lookup:
            result = overlap.report(rows, other, facts=index)
        lookup.assert_called_once_with('192.0.2.1')
        self.assertEqual(result['network_facts']['asn_conflicts'], 2)
        self.assertEqual((result['shared_networks'], result['shared_asns']), (1, 0))
        self.assertEqual((result['unknown_asn'], result['network_types']['unknown']), (2, 2))
        self.assertTrue(all(not row['organizations'] for row in result['providers']))

    def test_only_literal_addresses_can_match_even_with_a_catchall(self):
        index = self.index('::ffff:0:0/96,AS64496,Example,hosting')
        for value in (True, False, 23, b'\x00' * 4, None, 'service.invalid', '::ffff:192.0.2.1%zone',
                      ipaddress.IPv4Interface('192.0.2.1/24'), ipaddress.IPv6Interface('::ffff:c000:201/120')):
            with self.subTest(value=value):
                self.assertIsNone(index.lookup(value))
        with patch.object(ipaddress, 'ip_address', side_effect=AssertionError('reparsed a numeric address')):
            for literal in (ipaddress.IPv4Address('0.0.0.0'), ipaddress.IPv6Address('::ffff:ffff:ffff')):
                self.assertEqual(index.lookup(literal)['asn'], 64496)
