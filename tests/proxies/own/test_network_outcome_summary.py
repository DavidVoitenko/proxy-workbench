"""Tests for exact confirmed-observation outcome summaries by subnet and ASN."""
from contextlib import closing
import json
from pathlib import Path
import socket
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from proxy_workbench.base.storage import db
from proxy_workbench.proxies.checks.geography import geoip
from proxy_workbench.network import facts, overlap
from proxy_workbench.proxies.own import desk as personal, history as personal_history
from tests.network.test_network_overlap import asn


NOW = 1_800_000_000
URL = 'https://service.invalid/ready'


def item(provider, host, checks=0, passed=0, *, unknown=0, port=8080, scheme='http',
         item_id=None, status='passed', revision=None, history_revision=None,
         access_revision=None, stability=..., truncated=False, last_ok=None,
         trimmed_at=None, checked_at=None, expires=None, history=..., **extra):
    authority = f'[{host}]' if ':' in host else host
    record = dict(provider=provider, proxy=f'{scheme}://{authority}:{port}', status=status, **extra)
    if item_id is not None:
        record['id'] = item_id
    if revision is not None:
        record['revision'] = revision
    if access_revision is not None:
        record['access_revision'] = access_revision
    if checked_at is not None:
        record['checked_at'] = checked_at
    if expires is not None:
        record['expires'] = expires
    if history is ...:
        hist = dict(checks_7d=checks, passed_7d=passed, unknown_7d=unknown, truncated=truncated)
        if history_revision is not None:
            hist['revision'] = history_revision
        if stability is not ...:
            if stability is not None:
                hist['stability_7d'] = stability
        elif checks or unknown:
            hist['stability_7d'] = dict(
                observations=checks + unknown,
                access_failures=checks - passed,
                site_failures=0,
                inconclusive=unknown,
                last_check_at=NOW - 60,
                last_definite_at=(NOW - 60) if checks else None,
            )
        if last_ok is not None:
            hist['last_ok'] = last_ok
        if trimmed_at is not None:
            hist['trimmed_at'] = trimmed_at
        record['history'] = hist
    else:
        record['history'] = history
    return record


class NetworkOutcomeSummaryTests(unittest.TestCase):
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

    def test_pooled_outcomes_replace_at_least_one_prefix_metric_and_preserve_report_api(self):
        rows = [
            # Prefix 192.0.2.0/24: mixed across two items (8/10 + 0/10 -> 8/20)
            item('A', '192.0.2.1', checks=10, passed=8, unknown=2,
                 stability=dict(observations=12, access_failures=2, site_failures=1, inconclusive=1,
                                last_check_at=NOW - 30, last_definite_at=NOW - 30)),
            item('B', '192.0.2.2', checks=10, passed=0),
            # Prefix 198.51.100.0/24: all passed
            item('A', '198.51.100.5', checks=4, passed=4),
            # Prefix 2001:db8::/64: all failed
            item('B', '2001:db8::1', checks=5, passed=0, unknown=1),
            # Prefix 2001:db8:0:1::/64: neutral-only unmeasured
            item('A', '2001:db8:0:1::1', checks=0, passed=0, unknown=3,
                 stability=dict(observations=3, access_failures=0, site_failures=2, inconclusive=1,
                                last_check_at=NOW - 20, last_definite_at=None)),
            # Prefix 203.0.113.0/24 (no ASN): completely unmeasured
            item('B', '203.0.113.9', history=None, status='unchecked'),
        ]
        legacy = overlap.report(rows, self.index)
        self.assertNotIn('outcomes', legacy)
        self.assertEqual((legacy['measured_7d'], legacy['successful_7d']), (3, 2))
        self.assertEqual(legacy['success_rate_7d'], 2 / 3)

        combined = overlap.report(rows, self.index, outcomes=True, now=NOW)
        self.assertEqual({k: v for k, v in combined.items() if k != 'outcomes'}, legacy)

        summary = overlap.outcome_summary(rows, self.index, now=NOW)
        self.assertEqual(combined['outcomes'], summary)
        self.assertEqual(summary['schema'], 'network-outcomes/1')
        self.assertEqual(summary, overlap.outcome_summary(list(reversed(rows)), self.index, now=NOW))

        ov = summary['overall']
        self.assertEqual((ov['items'], ov['measured_items'], ov['unmeasured_items'], ov['neutral_only_items']),
                         (6, 4, 2, 1))
        self.assertEqual((ov['passed'], ov['failed'], ov['checks']), (12, 17, 29))
        self.assertAlmostEqual(ov['success_rate'], 12 / 29)
        self.assertAlmostEqual(ov['error_rate'], 17 / 29)
        self.assertEqual((ov['excluded_neutral'], ov['site_failures'], ov['inconclusive'], ov['unclassified_neutral']),
                         (6, 3, 3, 0))
        self.assertEqual((ov['networks'], ov['measured_networks'], ov['unmeasured_networks'],
                          ov['neutral_only_networks']), (5, 3, 2, 1))
        self.assertEqual((ov['all_passed_networks'], ov['mixed_networks'], ov['all_failed_networks']), (1, 1, 1))

    def test_unique_input_addresses_families_and_single_lookup_per_ip(self):
        rows = [
            item('A', '192.0.2.17', checks=3, passed=2, port=8000, scheme='http'),
            item('A', '192.0.2.17', checks=2, passed=1, port=9000, scheme='socks5'),
            item('B', '::ffff:192.0.2.17', checks=1, passed=0, port=7000),
            item('A', '2001:0DB8:0000:0000:0000:0000:0000:0001', checks=4, passed=4),
            item('B', '2001:db8::1', checks=0, passed=0, history=None, status='unchecked'),
            item('B', 'proxy.invalid', checks=2, passed=1),
        ]
        with patch.object(self.index, 'lookup', wraps=self.index.lookup) as lookup:
            result = overlap.report(rows, self.index, outcomes=True, now=NOW)
        self.assertEqual(lookup.call_count, 2)
        summary = result['outcomes']
        ov = summary['overall']
        self.assertEqual((ov['unique_addresses'], ov['measured_addresses']), (2, 2))
        self.assertEqual((ov['ipv4_24'], ov['ipv6_64'], ov['networks']), (1, 1, 2))
        v4, v6 = summary['families']['ipv4_24'], summary['families']['ipv6_64']
        unk = summary['unknown_family']
        self.assertEqual((v4['items'], v4['unique_addresses'], v4['checks'], v4['passed'], v4['failed']), (3, 1, 6, 3, 3))
        self.assertEqual((v6['items'], v6['unique_addresses'], v6['checks'], v6['passed'], v6['failed']), (2, 1, 4, 4, 0))
        self.assertEqual((unk['items'], unk['measured_items'], unk['checks'], unk['passed'], unk['failed']),
                         (1, 1, 2, 1, 1))
        self.assertEqual(v4['items'] + v6['items'] + unk['items'], ov['items'])
        self.assertEqual(v4['checks'] + v6['checks'] + unk['checks'], ov['checks'])
        self.assertEqual(v4['passed'] + v6['passed'] + unk['passed'], ov['passed'])

    def test_asn_breakdown_missing_asn_and_asn_conflicts(self):
        path = Path(self.enterContext(tempfile.TemporaryDirectory())) / 'facts.csv'
        path.write_text(
            'network,asn,as_name,as_type\n'
            '192.0.2.0/25,64496,One,isp\n'
            '192.0.2.128/25,64500,Three,hosting\n'
            '198.51.100.0/24,64499,Conflict,hosting\n',
            encoding='utf-8',
        )
        local_facts = facts.NetworkFacts.from_file(path)
        asn_db = geoip.AsnDB([
            asn('192.0.2.0', '192.0.2.127', 64496, 'One'),
            asn('198.51.100.0', '198.51.100.255', 64496, 'One'),
        ])
        rows = [
            item('A', '192.0.2.10', checks=5, passed=5),
            item('B', '192.0.2.200', checks=5, passed=1),
            # Conflicts between asn_db (64496) and local_facts (64499)
            item('A', '198.51.100.10', checks=4, passed=2),
            # Missing in both asn_db and local_facts
            item('B', '203.0.113.10', checks=3, passed=0, unknown=2,
                 stability=dict(observations=5, access_failures=3, site_failures=1, inconclusive=1,
                                last_check_at=NOW - 10, last_definite_at=NOW - 10)),
            # Hostname -> unknown_family
            item('B', 'unknown.invalid', checks=2, passed=2),
        ]
        summary = overlap.outcome_summary(rows, asn_db, facts=local_facts, now=NOW)
        self.assertEqual(summary['network_facts']['asn_conflicts'], 1)
        self.assertEqual(summary['missing_asn']['asn_conflicts'], 1)
        self.assertEqual((summary['missing_asn']['items'], summary['missing_asn']['checks'],
                          summary['missing_asn']['passed'], summary['missing_asn']['failed'],
                          summary['missing_asn']['excluded_neutral']), (2, 7, 2, 5, 2))
        self.assertEqual(summary['asn_count'], 2)
        by_asn = {row['asn']: row for row in summary['asns']}
        self.assertEqual(by_asn[64496]['networks'], 1)
        self.assertEqual(by_asn[64500]['networks'], 1)
        # Conservation across ASNs + missing_asn + unknown_family
        ov = summary['overall']
        for metric in ('items', 'checks', 'passed', 'failed', 'excluded_neutral'):
            total = sum(r[metric] for r in summary['asns']) + summary['missing_asn'][metric] + summary['unknown_family'][metric]
            self.assertEqual(total, ov[metric], metric)
        self.assertEqual(
            sum(r['unique_addresses'] for r in summary['asns']) + summary['missing_asn']['unique_addresses'],
            ov['unique_addresses'],
        )

        no_asn = overlap.outcome_summary(rows, asn_db=None, facts=None, now=NOW)
        self.assertFalse(no_asn['asn_available'])
        self.assertEqual(no_asn['asn_count'], 0)
        self.assertEqual(no_asn['missing_asn']['items'], 4)
        self.assertEqual(no_asn['missing_asn']['checks'], 17)

    def test_two_provider_comparison_overall_shared_networks_and_shared_asns(self):
        rows = [
            # Shared prefix 192.0.2.0/24 (AS64496)
            item('Alpha', '192.0.2.1', checks=10, passed=9, unknown=1),
            item('Beta', '192.0.2.2', checks=10, passed=5),
            # Shared ASN 64496 only (different prefixes)
            item('Alpha', '198.51.100.1', checks=5, passed=5),
            # Provider-only ASNs
            item('Beta', '2001:db8::1', checks=5, passed=0),
            # Third unmeasured provider (neutral-only) and unlabelled row
            item('Gamma', '2001:db8:0:1::1', checks=0, passed=0, unknown=2,
                 stability=dict(observations=2, access_failures=0, site_failures=2, inconclusive=0,
                                last_check_at=NOW - 15, last_definite_at=None)),
            item('', '192.0.2.99', checks=2, passed=2),
        ]
        summary = overlap.outcome_summary(rows, self.index, now=NOW)
        self.assertEqual(summary['provider_comparison_count'], 3)
        pairs = {(p['left'], p['right']): p for p in summary['provider_comparisons']}
        ab = pairs[('Alpha', 'Beta')]
        self.assertTrue(ab['comparable'])
        self.assertFalse(ab['partial'])
        self.assertAlmostEqual(ab['success_rate_diff'], (14 / 15) - (5 / 15))
        self.assertAlmostEqual(ab['error_rate_diff'], (1 / 15) - (10 / 15))
        self.assertEqual((ab['shared_addresses'], ab['shared_networks'], ab['left_only_networks'], ab['right_only_networks']),
                         (0, 1, 1, 1))
        self.assertEqual((ab['shared_asns'], ab['left_only_asns'], ab['right_only_asns']), (1, 0, 1))

        on_nets = ab['on_shared_networks']
        self.assertEqual((on_nets['networks'], on_nets['measured_networks'], on_nets['comparable']), (1, 1, True))
        self.assertEqual((on_nets['left']['passed'], on_nets['left']['checks']), (9, 10))
        self.assertEqual((on_nets['right']['passed'], on_nets['right']['checks']), (5, 10))
        self.assertAlmostEqual(on_nets['success_rate_diff'], 0.4)
        self.assertAlmostEqual(on_nets['error_rate_diff'], -0.4)

        on_asns = ab['on_shared_asns']
        self.assertEqual((on_asns['asns'], on_asns['comparable']), (1, True))
        self.assertEqual((on_asns['left']['passed'], on_asns['left']['checks']), (14, 15))
        self.assertEqual((on_asns['right']['passed'], on_asns['right']['checks']), (5, 10))
        self.assertAlmostEqual(on_asns['success_rate_diff'], (14 / 15) - 0.5)

        ag = pairs[('Alpha', 'Gamma')]
        self.assertFalse(ag['comparable'])
        self.assertTrue(ag['partial'])
        self.assertIsNone(ag['success_rate_diff'])
        self.assertIsNone(ag['error_rate_diff'])
        self.assertFalse(any(p['left'] == '' or p['right'] == '' for p in summary['provider_comparisons']))

    def test_prevents_double_counting_and_resolves_duplicate_ids_order_independently(self):
        # 1. Exact duplicate access ID (even with mapped IPv4 alias) counted once
        dup_a = item('A', '192.0.2.1', checks=6, passed=5, item_id='acc-1', revision=2, history_revision=2)
        dup_b = item('A', '::ffff:192.0.2.1', checks=6, passed=5, item_id='acc-1', revision=2, history_revision=2)
        # 2. Same access ID with superseded revision 1 and current revision 2 -> rev 1 stale, rev 2 kept
        old_rev = item('A', '192.0.2.2', checks=4, passed=0, item_id='acc-2', revision=1, history_revision=1)
        new_rev = item('A', '192.0.2.2', checks=4, passed=4, item_id='acc-2', revision=2, history_revision=2)
        # 3. Conflicting entries at same (id, revision) -> both excluded
        conf_1 = item('A', '192.0.2.3', checks=3, passed=3, item_id='acc-3', revision=1, history_revision=1)
        conf_2 = item('A', '192.0.2.3', checks=3, passed=0, item_id='acc-3', revision=1, history_revision=1)
        # 4. Mixed versioned and unversioned with same ID -> conflict
        mix_1 = item('A', '192.0.2.4', checks=2, passed=2, item_id='acc-4', revision=1, history_revision=1)
        mix_2 = item('A', '192.0.2.4', checks=2, passed=2, item_id='acc-4')
        # 5. Distinct logins on the same endpoint IP (different IDs) -> pooled checks, 1 unique address
        login_1 = item('A', '198.51.100.1', checks=5, passed=4, item_id='login-1',
                       stability=dict(observations=5, access_failures=1, site_failures=0, inconclusive=0,
                                      last_check_at=NOW - 10, last_definite_at=NOW - 10))
        login_1['history'].update(checks_24h=3, passed_24h=2, recent_checks=5, recent_passed=4,
                                  sites=[dict(origin='https://site.invalid', checks=5, passed=4)])
        login_2 = item('A', '198.51.100.1', checks=5, passed=1, item_id='login-2')

        rows = [dup_a, dup_b, old_rev, new_rev, conf_1, conf_2, mix_1, mix_2, login_1, login_2]
        forward = overlap.outcome_summary(rows, self.index, now=NOW)
        reverse = overlap.outcome_summary(list(reversed(rows)), self.index, now=NOW)
        self.assertEqual(forward, reverse)
        self.assertEqual(forward['excluded'], dict(
            stale_items=1, stale_history=0, revision_mismatch=0, invalid_history=0,
            duplicate_histories=1, conflicting_histories=4,
        ))
        self.assertEqual(forward['active_items'], 4)
        self.assertEqual((forward['overall']['checks'], forward['overall']['passed'], forward['overall']['failed']),
                         (20, 14, 6))
        self.assertEqual(forward['overall']['unique_addresses'], 3)
        self.assertTrue(forward['incomplete'])

    def test_excludes_revision_mismatches_stale_entries_stale_history_and_invalid_history(self):
        rows = [
            # Stale items
            item('A', '192.0.2.1', checks=5, passed=5, status='delete_pending'),
            item('A', '192.0.2.2', checks=5, passed=5, status='unavailable'),
            item('A', '192.0.2.3', checks=5, passed=5, status='expired'),
            item('A', '192.0.2.4', checks=5, passed=5, expires='2027-01-14'),  # NOW is 2027-01-15 UTC
            # Revision mismatches
            item('A', '192.0.2.5', checks=5, passed=5, revision=2, history_revision=1),
            item('A', '192.0.2.6', checks=5, passed=5, revision=True, history_revision=True),
            item('A', '192.0.2.7', checks=5, passed=5, revision=1, access_revision=2, history_revision=1),
            item('A', '192.0.2.8', history=None, revision=1, access_revision=2, status='unchecked'),
            # Stale history (> 7d or future)
            item('A', '192.0.2.9', checks=3, passed=3,
                 stability=dict(observations=3, access_failures=0, site_failures=0, inconclusive=0,
                                last_check_at=NOW - overlap.WINDOW_SECONDS - 1,
                                last_definite_at=NOW - overlap.WINDOW_SECONDS - 1)),
            item('A', '192.0.2.10', checks=3, passed=3,
                 stability=dict(observations=3, access_failures=0, site_failures=0, inconclusive=0,
                                last_check_at=NOW + 10, last_definite_at=NOW + 10)),
            item('A', '192.0.2.11', checks=3, passed=1, last_ok=NOW - overlap.WINDOW_SECONDS - 5),
            item('A', '192.0.2.12', checks=3, passed=3, stability=None, checked_at=NOW - overlap.WINDOW_SECONDS - 5),
            item('A', '192.0.2.13', checks=3, passed=3, trimmed_at=NOW + 1),
            # Invalid history / non-dict
            item('A', '192.0.2.14', checks=3, passed=4),
            item('A', '192.0.2.15', checks=3, passed=2,
                 stability=dict(observations=99, access_failures=1, site_failures=0, inconclusive=0,
                                last_check_at=NOW - 10, last_definite_at=NOW - 10)),
            item('A', '192.0.2.16', checks=3, passed=2,
                 stability=dict(observations=3, access_failures=2, site_failures=0, inconclusive=0,
                                last_check_at=NOW - 10, last_definite_at=NOW - 10)),
            item('A', '192.0.2.17', checks=3, passed=2, item_id='a1',
                 history=dict(access_id='a2', checks_7d=3, passed_7d=2)),
            None,
            # One valid measured entry + one valid zero-passed entry with old last_ok (>7d is allowed when passed==0)
            item('A', '192.0.2.18', checks=4, passed=3),
            item('A', '192.0.2.19', checks=2, passed=0, last_ok=NOW - 10 * 86400),
        ]
        summary = overlap.outcome_summary(rows, self.index, now=NOW)
        self.assertEqual(summary['excluded'], dict(
            stale_items=4, stale_history=5, revision_mismatch=4, invalid_history=5,
            duplicate_histories=0, conflicting_histories=0,
        ))
        self.assertEqual(summary['processed'], 20)
        self.assertEqual(summary['active_items'], 16)
        self.assertEqual((summary['overall']['checks'], summary['overall']['passed'], summary['overall']['failed']),
                         (6, 3, 3))
        for bad_now in (True, False, -1, float('nan'), float('inf'), 'now', 10**13):
            with self.subTest(now=bad_now), self.assertRaisesRegex(ValueError, 'invalid_time'):
                overlap.outcome_summary([], now=bad_now)

    def test_privacy_omits_ips_prefixes_logins_ids_and_sensitive_strings(self):
        secret_row = dict(
            item('Safe', '192.0.2.17', checks=5, passed=4, unknown=1,
                 item_id='sec_0123456789abcdef0123456789abcdef',
                 sites=[{'origin': 'https://private-marker.invalid'}]),
            username='private-login',
            note='private-note',
            proxy='http://user:secret-pass@192.0.2.17:8123',
        )
        unsafe_provider = item('http://private-marker.invalid/path', '2001:db8::5', checks=2, passed=1)
        bad_db = SimpleNamespace(lookup=Mock(return_value=dict(asn=64500, org='192.0.2.17:private-marker')))
        summary = overlap.outcome_summary([secret_row, unsafe_provider], bad_db, now=NOW)
        dumped = json.dumps(summary)
        for marker in ('192.0.2', '2001:db8', 'private-marker', 'private-login', 'private-note',
                       'secret-pass', 'sec_0123', '8123', 'http://', 'sites'):
            self.assertNotIn(marker, dumped)

        failing_db = SimpleNamespace(lookup=Mock(side_effect=OSError('db-secret-leak')))
        failed_summary = overlap.outcome_summary([item('Safe', '192.0.2.17', checks=1, passed=1)], failing_db, now=NOW)
        self.assertNotIn('db-secret-leak', json.dumps(failed_summary))

    def test_bounds_and_presentation_limits(self):
        rows = [item(f'P{i:02d}', '192.0.2.3', checks=2, passed=1) for i in range(5)]
        with patch.object(overlap, 'MAX_ITEMS', 2):
            res = overlap.outcome_summary(rows, self.index, now=NOW)
            self.assertEqual((res['processed'], res['total'], res['stop_reason']), (2, 5, 'item_limit'))
            self.assertTrue(res['truncated'])
        with patch.object(overlap, 'MAX_PROVIDERS', 2):
            res = overlap.outcome_summary(rows, self.index, now=NOW)
            self.assertEqual((res['processed'], res['stop_reason']), (2, 'provider_limit'))
            self.assertTrue(res['truncated'])
        with patch.object(overlap, 'time', SimpleNamespace(monotonic=Mock(side_effect=[0, 0.1, 2.0]))):
            res = overlap.outcome_summary(rows, self.index, now=NOW)
            self.assertEqual((res['processed'], res['stop_reason']), (1, 'time_limit'))
            self.assertTrue(res['truncated'])

        many_asns = geoip.AsnDB([asn(f'192.0.{i}.0', f'192.0.{i}.255', 64500 + i, f'Org{i}') for i in range(4)])
        asn_rows = [item('P0', f'192.0.{i}.1', checks=i + 1, passed=1) for i in range(4)]
        with patch.object(overlap, 'MAX_ORGANIZATIONS', 2):
            res = overlap.outcome_summary(asn_rows, many_asns, now=NOW)
            self.assertEqual((res['asn_count'], len(res['asns']), res['asns_truncated']), (4, 2, True))
            self.assertTrue(res['providers'][0]['asns_truncated'])
            self.assertTrue(res['truncated'])

        pair_rows = [item(f'P{i}', '192.0.2.1', checks=2, passed=1) for i in range(4)]
        with patch.object(overlap, 'MAX_PAIRS', 2):
            res = overlap.outcome_summary(pair_rows, self.index, now=NOW)
            self.assertEqual((res['provider_comparison_count'], len(res['provider_comparisons']),
                              res['provider_comparisons_truncated']), (6, 2, True))
            self.assertTrue(res['truncated'])

    def test_integration_with_real_personal_history_summary(self):
        conn = self.enterContext(closing(personal._connect(':memory:')))
        endpoints = [
            ('a1', 'Alpha', 'http://192.0.2.10:8080'),
            ('a2', 'Alpha', 'http://198.51.100.10:8080'),
            ('b1', 'Beta', 'http://192.0.2.20:8080'),
        ]
        for key, provider, proxy in endpoints:
            eid = db.endpoint_id(proxy)
            conn.execute('INSERT OR IGNORE INTO endpoints VALUES(?,?)', (eid, proxy))
            conn.execute("INSERT INTO accesses VALUES(?,?,'none',NULL,1,?,NULL)",
                         (key, eid, NOW - 10 * personal_history.DAY))
            conn.execute("INSERT INTO personal(id,revision,provider,note,expires,limit_mb) VALUES(?,1,?,'','',0)",
                         (key, provider))

        # Aged-out (> 7d) event must be excluded by personal_history.summary
        personal_history.record(conn, 'a1', 1, URL, 'proxy_error', 50, NOW - 8 * personal_history.DAY)
        personal_history.record(conn, 'a1', 1, URL, 'passed', 20, NOW - 100)
        personal_history.record(conn, 'a1', 1, URL, 'passed', 25, NOW - 90)
        personal_history.record(conn, 'a1', 1, URL, 'proxy_error', 15, NOW - 80)
        personal_history.record(conn, 'a1', 1, URL, 'blocked', 15, NOW - 70)
        personal_history.record(conn, 'a1', 1, URL, 'rate_limit', 15, NOW - 60)

        personal_history.record(conn, 'a2', 1, URL, 'passed', 10, NOW - 50)

        personal_history.record(conn, 'b1', 1, URL, 'auth_failed', 10, NOW - 40)
        personal_history.record(conn, 'b1', 1, URL, 'service_error', 10, NOW - 30)

        histories = personal_history.summary(conn, now=NOW)
        items = []
        for row in personal._records(conn):
            record = personal._public(row, 'session')
            record['history'] = histories.get(row['id'])
            items.append(record)

        summary = overlap.outcome_summary(items, self.index, now=NOW)
        ov = summary['overall']
        self.assertEqual((ov['items'], ov['measured_items'], ov['unique_addresses']), (3, 3, 3))
        self.assertEqual((ov['passed'], ov['failed'], ov['checks']), (3, 2, 5))
        self.assertAlmostEqual(ov['success_rate'], 3 / 5)
        self.assertAlmostEqual(ov['error_rate'], 2 / 5)
        self.assertEqual((ov['excluded_neutral'], ov['site_failures'], ov['inconclusive'], ov['unclassified_neutral']),
                         (3, 2, 1, 0))
        self.assertEqual((ov['networks'], ov['all_passed_networks'], ov['mixed_networks'], ov['all_failed_networks']),
                         (2, 1, 1, 0))
        pair, = summary['provider_comparisons']
        self.assertEqual((pair['left'], pair['right']), ('Alpha', 'Beta'))
        self.assertAlmostEqual(pair['on_shared_networks']['success_rate_diff'], 2 / 3)
        self.assertAlmostEqual(pair['on_shared_asns']['success_rate_diff'], 0.75)
