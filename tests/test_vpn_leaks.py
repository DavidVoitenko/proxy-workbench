"""Private, synthetic before/after evidence. All CLI children inherit the socket guard."""
from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
import unittest

from proxy_workbench import vpn_leaks as leaks
from tests.offline_guard import offline_network


def paired():
    return {
        'version': 1,
        'expected': {'ipv4': ['198.51.100.2'], 'ipv6': ['2001:db8:1::2'],
                     'dns': ['203.0.113.8', '2001:db8:2::8'], 'webrtc': ['198.51.100.2']},
        'before': {'ipv4': ['192.0.2.1'], 'ipv6': ['2001:db8::1'],
                   'dns': ['192.0.2.53'], 'webrtc': ['192.0.2.1']},
        'after': {'ipv4': ['::ffff:c633:6402'], 'ipv6': ['2001:0DB8:1:0:0:0:0:2'],
                  'dns': ['203.0.113.8', '::ffff:203.0.113.8'], 'webrtc': ['198.51.100.2']},
    }


class LeakTests(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.addCleanup(guard.collect_children)

    def cli(self, raw, *arguments):
        run = subprocess.run([sys.executable, '-B', '-m', 'proxy_workbench.vpn_leaks', *arguments],
                             input=raw, capture_output=True, timeout=10,
                             cwd=Path(__file__).resolve().parents[1])
        self.assertEqual(run.stderr, b'')
        for marker in (b'PRIVATE', b'198.51.', b'2001:', b'192.0.', b'203.0.', b'::ffff:', b'::1'):
            self.assertNotIn(marker, run.stdout)
        return run.returncode, json.loads(run.stdout)

    def test_exact_canonical_comparison_no_input_mutation_or_disclosure(self):
        source = paired()
        snapshot = deepcopy(source)
        report = leaks.evaluate(source)
        self.assertEqual(source, snapshot)
        self.assertEqual(report['verdict'], 'no_leak_observed')
        self.assertEqual(set(report['checks']), set(leaks.CHANNELS))
        self.assertEqual(report['checks']['dns']['after_count'], 1)
        self.assertEqual(self.cli(json.dumps(source).encode()), (0, report))

    def test_mixed_resolvers_cannot_hide_a_single_disallowed_observation(self):
        source = paired()
        source['after']['dns'] += ['2001:db8:2::8', '::ffff:c000:235', '192.0.2.53', '203.0.113.80']
        del source['after']['webrtc']
        report = leaks.evaluate(source)
        self.assertEqual(report['verdict'], 'leak_signal')
        resolver = report['checks']['dns']
        self.assertEqual((resolver['after_count'], resolver['outside_count'], resolver['baseline_matches']),
                         (4, 2, 1))
        self.assertEqual(report['checks']['webrtc']['verdict'], 'incomplete')
        self.assertEqual(self.cli(json.dumps(source).encode()), (1, report))

    def test_any_unapproved_egress_is_a_signal_even_without_a_baseline(self):
        for channel, address in (('ipv4', '198.51.100.20'), ('ipv6', '2001:db8:1::20'),
                                 ('webrtc', '::ffff:192.0.2.1'), ('dns', '203.0.113.81')):
            with self.subTest(channel=channel):
                source = paired()
                source.pop('before')
                source['after'][channel].append(address)
                report = leaks.evaluate(source)
                self.assertEqual(report['verdict'], 'leak_signal')
                self.assertEqual(report['checks'][channel]['reason'], 'outside_allowlist')

    def test_shared_baseline_and_cross_channel_direct_addresses_are_inconclusive(self):
        for channel in leaks.CHANNELS:
            with self.subTest(channel=channel):
                source = paired()
                source['before'][channel] = source['after'][channel]
                report = leaks.evaluate(source)
                self.assertEqual(report['verdict'], 'incomplete')
                self.assertEqual(report['checks'][channel]['reason'], 'indistinguishable_from_baseline')
        source = paired()
        source['after']['webrtc'] = ['::ffff:192.0.2.1']
        source['before']['webrtc'] = ['192.0.2.77']
        row = leaks.evaluate(source)['checks']['webrtc']
        self.assertEqual((row['verdict'], row['baseline_matches']), ('leak_signal', 1))

    def test_explicit_block_differs_from_missing_path_or_unsupported_ipv6(self):
        source = paired()
        for channel in ('ipv6', 'webrtc'):
            source['expected'][channel] = source['after'][channel] = 'blocked'
        self.assertEqual(leaks.evaluate(source)['verdict'], 'no_leak_observed')
        for channel in ('ipv6', 'webrtc'):
            case = deepcopy(source)
            case['after'][channel] = case['before'][channel]
            report = leaks.evaluate(case)
            self.assertEqual(report['verdict'], 'leak_signal')
            self.assertEqual(report['checks'][channel]['reason'], 'blocked_path_observed')
        source['before']['ipv6'] = 'unavailable'
        for after in ('unavailable', 'blocked'):
            source['after']['ipv6'] = after
            report = leaks.evaluate(source)
            self.assertEqual(report['verdict'], 'incomplete')
            self.assertEqual(report['checks']['ipv6']['reason'], 'ipv6_unavailable')
        self.assertEqual(self.cli(json.dumps(source).encode()), (2, report))
        source['after']['ipv6'] = ['2001:db8::9']
        self.assertEqual(leaks.evaluate(source)['verdict'], 'leak_signal')

    def test_ipv6_block_also_applies_to_browser_egress_but_not_to_upstream_dns(self):
        source = paired()
        source['expected']['ipv6'] = source['after']['ipv6'] = 'blocked'
        source['after']['dns'] = ['2001:db8:2::8']
        self.assertEqual(leaks.evaluate(source)['verdict'], 'no_leak_observed')
        del source['expected']['webrtc']
        source['after']['webrtc'] = ['2001:db8::1']
        report = leaks.evaluate(source)
        self.assertEqual(report['verdict'], 'leak_signal')
        self.assertEqual(report['checks']['webrtc']['reason'], 'blocked_ipv6_observed')

    def test_missing_unknown_or_empty_never_counts_as_a_success(self):
        for section in leaks.SECTIONS:
            for channel in leaks.CHANNELS:
                for value in (None, 'unknown', [], 'omitted'):
                    with self.subTest(section=section, channel=channel, value=value):
                        source = paired()
                        if value == 'omitted':
                            del source[section][channel]
                        else:
                            source[section][channel] = value
                        report = leaks.evaluate(source)
                        self.assertEqual(report['verdict'], 'incomplete')
                        self.assertEqual(report['checks'][channel]['verdict'], 'incomplete')
        source = paired()
        source['after']['webrtc'] = 'blocked'
        self.assertEqual(leaks.evaluate(source)['checks']['webrtc']['reason'], 'expected_path_unverified')

    def test_invalid_families_scopes_types_and_non_external_addresses(self):
        for value in (True, 1, {}, None, 'PRIVATE.invalid', '192.0.2.1:53', '192.0.2.01', '192.0.2.1/24',
                      '192.0.2.1 ', '[2001:db8::7]', '2001:db8::7%PRIVATE', '::', '::ffff:127.0.0.1',
                      'fd00::1', 'fe80::1', 'fec0::1', '::1', '10.0.0.1', '224.0.0.1', 'ff02::1'):
            with self.subTest(value=value):
                source = paired()
                source['after']['dns'].append(value)
                report = leaks.evaluate(source)
                self.assertEqual(report['verdict'], 'invalid_input')
                self.assertEqual(report['reason'], 'invalid_after_dns')
        source = paired()
        source['after']['ipv6'] = ['::ffff:192.0.2.1']
        self.assertEqual(leaks.evaluate(source)['reason'], 'invalid_after_ipv6')
        source = paired()
        source['before']['ipv4'] = ['2001:db8::1']
        self.assertEqual(leaks.evaluate(source)['reason'], 'invalid_before_ipv4')
        source = paired()
        source['expected'].update(ipv6='blocked', webrtc=['2001:db8::2'])
        self.assertEqual(leaks.evaluate(source)['reason'], 'conflicting_ipv6_policy')

    def test_bad_json_duplicate_keys_and_invalid_values_fail_closed(self):
        for raw in (b'\xff', b'{', b'[]', b'{"version":true}', b'{"version":1.0}', b'{"version":2}',
                    b'{"version":1,"after":{"dns":[],"dns":["192.0.2.53"]}}',
                    b'{"version":1,"after":{"PRIVATE":null}}', b'[' * 5000 + b']' * 5000,
                    b' ' * (leaks.MAX_BYTES + 1)):
            self.assertEqual(leaks.evaluate_json(raw)['verdict'], 'invalid_input')
        source = paired()
        source['after']['dns'] *= leaks.MAX_ADDRESSES
        self.assertEqual(leaks.evaluate(source)['verdict'], 'invalid_input')
        code, result = self.cli(b'{"version":1,"after":{"dns":["PRIVATE-user:pwd@192.0.2.1"]}}')
        self.assertEqual((code, result['reason']), (3, 'invalid_after_dns'))
        code, result = self.cli(b'', '--PRIVATE-argument')
        self.assertEqual((code, result['reason']), (3, 'stdin_only'))
