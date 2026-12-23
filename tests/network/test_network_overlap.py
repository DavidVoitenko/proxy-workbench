"""Aggregate-only network diagnostics on synthetic private desk records."""
import ipaddress
import json
import socket
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from proxy_workbench.proxies.checks.geography import geoip
from proxy_workbench.network import overlap


def entry(provider, host, checks=1, passed=1, *, port=8080, **extra):
    authority = f'[{host}]' if ':' in host else host
    return dict(provider=provider, proxy=f'http://{authority}:{port}', status='passed',
                history=dict(checks_7d=checks, passed_7d=passed, **extra))


def asn(first, last, number, org):
    return ipaddress.ip_address(first), ipaddress.ip_address(last), number, org


class OverlapTests(unittest.TestCase):
    def setUp(self):
        for obj, func in ((socket.socket, 'connect'), (socket.socket, 'connect_ex'),
                          (socket, 'getaddrinfo'), (socket, 'gethostbyname')):
            guard = self.enterContext(patch.object(obj, func, side_effect=AssertionError('unexpected network')))
            self.addCleanup(guard.assert_not_called)
        self.index = geoip.AsnDB([
            asn('192.0.2.0', '192.0.2.255', 64496, 'One'),
            asn('198.51.100.0', '198.51.100.255', 64496, 'One'),
            asn('2001:db8::', '2001:db8:0:1:ffff:ffff:ffff:ffff', 64497, 'Two'),
        ])

    def test_network_success_and_provider_overlap_count_prefixes_once(self):
        rows = [entry('A', '192.0.2.1', 10, 4), entry('A', '192.0.2.1', 1, 0, port=9090),
                entry('A', '198.51.100.1', 0, 0), entry('A', '2001:db8::1'),
                entry('B', '192.0.2.23', 1, 0), entry('B', '2001:db8::2'),
                entry('B', '2001:db8:0:1::1', 1, 0), entry('C', '192.0.2.55', 1, 0)]
        with patch.object(self.index, 'lookup', wraps=self.index.lookup) as lookup:
            data = overlap.report(rows, self.index)
        self.assertEqual(lookup.call_count, 7)
        self.assertEqual((data['processed'], data['total'], data['networks']), (8, 8, 4))
        self.assertEqual((data['ipv4_24'], data['ipv6_64'], data['asns']), (2, 2, 2))
        self.assertEqual((data['shared_networks'], data['shared_asns']), (2, 2))
        self.assertEqual((data['measured_7d'], data['successful_7d'], data['unmeasured_7d']), (3, 2, 1))
        self.assertEqual(data['success_rate_7d'], 2/3)
        self.assertTrue(data['incomplete'])
        self.assertFalse(data['truncated'])
        a, b, c = data['providers']
        self.assertEqual((a['items'], a['networks'], a['success_rate_7d']), (4, 3, 1))
        self.assertEqual(a['organizations'], [dict(asn=64496, org='One', networks=2),
                                              dict(asn=64497, org='Two', networks=1)])
        self.assertEqual((b['success_rate_7d'], c['success_rate_7d']), (1/3, 0))
        self.assertEqual([r['shared_networks'] for r in data['overlaps']], [2, 1, 1])
        self.assertEqual(data['overlaps'][0], dict(left='A', right='B', ipv4_24=1, ipv6_64=1,
                                                   shared_networks=2, shared_asns=2))
        self.assertEqual(data, overlap.report(list(reversed(rows)), self.index))

    def test_asn_overlap_does_not_imply_a_shared_prefix(self):
        data = overlap.report([entry('A', '192.0.2.1'), entry('B', '198.51.100.1')], self.index)
        self.assertFalse(data['incomplete'])
        self.assertEqual(data['shared_networks'], 0)
        self.assertEqual(data['shared_asns'], 1)
        pair, = data['overlaps']
        self.assertEqual((pair['shared_networks'], pair['shared_asns']), (0, 1))

    def test_ambiguous_or_missing_facts_never_become_zero_percent_success(self):
        rows = [entry('A', 'service.invalid'), entry('A', '192.0.2.12', 0, 0),
                entry('B', '198.51.100.1', 1, 2), entry('B', '198.51.100.2', True, True),
                dict(entry('C', '203.0.113.1', revision=1), revision=2), None]
        failed = SimpleNamespace(lookup=Mock(side_effect=OSError('private-marker')))
        for db in (None, failed):
            with self.subTest(db=bool(db)):
                data = overlap.report(rows, db)
                self.assertEqual((data['unknown_family'], data['unknown_asn'], data['unknown_provider']), (2, 4, 1))
                self.assertEqual((data['unmeasured_7d'], data['measured_7d'], data['successful_7d']), (3, 0, 0))
                self.assertIsNone(data['success_rate_7d'])
                self.assertTrue(data['incomplete'])
                self.assertEqual(data['asns'], 0)
                self.assertNotIn('private-marker', json.dumps(data))
        self.assertEqual(failed.lookup.call_count, 4)
        self.assertNotIn('service.invalid', str(failed.lookup.call_args_list))

    def test_mapped_ipv4_and_unlabelled_accesses_do_not_inflate_sharing(self):
        rows = [entry('A', '192.0.2.1'), entry('A', '::ffff:192.0.2.1'), entry('', '192.0.2.4', truncated=True)]
        with patch.object(self.index, 'lookup', wraps=self.index.lookup) as lookup:
            data = overlap.report(rows, self.index)
        self.assertEqual(lookup.call_count, 2)
        self.assertEqual((data['networks'], data['ipv6_64'], data['history_truncated']), (1, 0, 1))
        self.assertEqual(data['shared_networks'], 0)
        self.assertEqual(data['overlaps'], [])
        self.assertTrue(data['incomplete'])
        self.assertEqual(data['providers'][-1]['provider'], '')

    def test_response_contains_no_endpoint_userinfo_or_site_details(self):
        row = dict(entry('Safe', '192.0.2.17', sites=[{'origin':'https://private-marker.invalid'}]),
                   id='private-marker', username='private-marker', note='private-marker', auth=True)
        other = dict(row, proxy='http://user:private-marker@192.0.2.22:8000',
                     provider='http://private-marker.invalid/')
        index = SimpleNamespace(lookup=Mock(return_value=dict(asn=64500, org='192.0.2.17:private-marker')))
        data = overlap.report([row, other, entry('192.0.2.99', '2001:db8::5')], index)
        public = json.dumps(data)
        for marker in ('192.0.2', '2001:db8', 'private-marker', 'http://', 'user:', 'sites', '8080'):
            self.assertNotIn(marker, public)
        self.assertEqual(index.lookup.call_count, 2)
        self.assertEqual((data['unknown_provider'], data['unknown_family'], data['unknown_org']), (2, 1, 2))

    def test_bounded_work_stops_before_a_new_provider_and_marks_partial_reports(self):
        rows = [entry(name, '192.0.2.1') for name in ('A', 'B', 'C')]
        with patch.object(overlap, 'MAX_ITEMS', 2):
            data = overlap.report(rows, self.index)
            self.assertEqual((data['processed'], data['total'], data['stop_reason']), (2, 3, 'item_limit'))
            self.assertTrue(data['truncated'])
            self.assertFalse(overlap.report(rows[:2], self.index)['truncated'])
        with patch.object(overlap, 'MAX_PROVIDERS', 1):
            data = overlap.report(rows, self.index)
            self.assertEqual((data['processed'], data['stop_reason']), (1, 'provider_limit'))
            self.assertTrue(data['incomplete'])
        with patch.object(overlap, 'time', SimpleNamespace(monotonic=Mock(side_effect=[0, .1, 2]))):
            data = overlap.report(rows, self.index)
            self.assertEqual((data['processed'], data['stop_reason']), (1, 'time_limit'))
            self.assertTrue(data['truncated'])

    def test_presentation_limits_do_not_change_full_counters(self):
        rows = [entry(f'P{i}', '192.0.2.3') for i in range(22)]
        rows.append(entry('P0', '2001:db8::10'))
        with patch.object(overlap, 'MAX_ORGANIZATIONS', 1):
            data = overlap.report(rows, self.index)
        self.assertEqual((data['processed'], data['networks'], data['shared_networks']), (23, 2, 1))
        self.assertEqual((len(data['overlaps']), data['overlap_count']), (200, 231))
        self.assertTrue(data['providers'][0]['organizations_truncated'])
        self.assertEqual(data['providers'][0]['asns'], 2)
        self.assertTrue(data['truncated'])
        self.assertTrue(data['incomplete'])
        self.assertIsNone(data['stop_reason'])
