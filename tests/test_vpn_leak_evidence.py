"""Address classes and pairing boundaries. Every literal here is a test string."""
from contextlib import redirect_stdout
import io
import json
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from proxy_workbench import vpn_leaks as leaks, vpn_readiness as readiness
from tests.offline_guard import offline_network
from tests.test_vpn_leaks import paired


def public_shaped():
    """Generated numeric fixtures only. No address is contacted or resolved."""
    return dict(version=1,
                expected=dict(ipv4=['11.1.1.2'], ipv6=['2600:1::2'], dns=['11.1.1.53'], webrtc=['11.1.1.2']),
                before=dict(ipv4=['11.1.1.1'], ipv6=['2600:1::1'], dns=['11.1.1.52'], webrtc=['11.1.1.1']),
                after=dict(ipv4=['::ffff:11.1.1.2'], ipv6=['2600:1::2'], dns=['11.1.1.53'], webrtc=['11.1.1.2']))


class LeakEvidenceTests(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.addCleanup(guard.collect_children)

    def evaluate(self, document):
        raw = json.dumps(document).encode()
        report = leaks.evaluate_json(raw)
        self.assertEqual(report, leaks.evaluate(document))
        for marker in ('11.1.', '192.0.', '198.51.', '203.0.', '2001:', '2600:', 'ffff:', 'PRIVATE'):
            self.assertNotIn(marker, json.dumps(report))
        return report

    def test_address_class_is_derived_after_mapping_and_cannot_be_asserted_by_input(self):
        for case, kind in ((paired(), 'documentation_only'), (public_shaped(), 'public_only')):
            report = self.evaluate(case)
            self.assertEqual((report['address_kind'], report['verdict']), (kind, 'no_leak_observed'))
            self.assertEqual(self.evaluate(dict(case, address_kind='public_only'))['verdict'], 'invalid_input')
        report = self.evaluate(dict(version=1))
        self.assertEqual((report['address_kind'], report['verdict']), ('no_addresses', 'incomplete'))

    def test_no_synthetic_policy_or_observation_can_complete_a_mixed_test(self):
        for section in leaks.SECTIONS:
            for channel in leaks.CHANNELS:
                with self.subTest(section=section, channel=channel):
                    case = public_shaped()
                    sample = paired()[section][channel]
                    case[section][channel].extend(sample)
                    if section == 'after':
                        case['expected'][channel].extend(sample)
                    report = self.evaluate(case)
                    self.assertEqual((report['address_kind'], report['verdict']), ('mixed', 'incomplete'))
                    self.assertEqual(report['checks'][channel]['reason'], 'mixed_address_evidence')
        case = paired()
        case['before'] = public_shaped()['before']
        self.assertEqual(self.evaluate(case)['verdict'], 'incomplete')

    def test_mixed_evidence_preserves_a_known_blocked_ipv6_signal(self):
        case = public_shaped()
        case['expected']['ipv6'] = case['after']['ipv6'] = 'blocked'
        case['after']['webrtc'] = ['2001:db8::1']
        report = self.evaluate(case)
        self.assertEqual((report['address_kind'], report['verdict']), ('mixed', 'leak_signal'))
        self.assertEqual(report['checks']['webrtc']['reason'], 'blocked_ipv6_observed')

    def test_special_scoped_and_mapped_local_literals_cannot_prove_an_external_path(self):
        for literal in ('192.0.0.9', '192.88.99.17', '2001:20::1', '2002:c0a8:101::1', '3fff::1',
                        '198.18.0.1', '2001:2::1', '100.64.0.1', '::ffff:192.88.99.17',
                        '::ffff:a9fe:1234', '::ffff:10.0.0.1', '::ffff:11.1.1.2%PRIVATE',
                        'fe80::a%PRIVATE', '2600:1::2%PRIVATE'):
            with self.subTest(literal=literal):
                case = public_shaped()
                case['expected']['dns'] = case['after']['dns'] = [literal]
                report = self.evaluate(case)
                self.assertEqual((report['verdict'], report['reason']), ('invalid_input', 'invalid_expected_dns'))

    def test_phase_swap_and_wrong_channel_do_not_validate_even_with_the_same_address_union(self):
        case = public_shaped()
        case['before'], case['after'] = case['after'], case['before']
        self.assertEqual(self.evaluate(case)['verdict'], 'leak_signal')
        case = public_shaped()
        after = case['after']
        after['webrtc'], after['dns'] = after['dns'], after['webrtc']
        result = self.evaluate(case)
        for channel in ('webrtc', 'dns'):
            self.assertEqual(result['checks'][channel]['reason'], 'outside_allowlist')
        case = public_shaped()
        case['before']['ipv6'] = 'unavailable'
        case['expected']['ipv6'] = case['after']['ipv6'] = 'blocked'
        self.assertEqual(self.evaluate(case)['checks']['ipv6']['reason'], 'ipv6_unavailable')

    def test_readiness_does_not_authorize_protection_from_fixture_or_mixed_evidence(self):
        mixed = paired()
        mixed['before'] = public_shaped()['before']
        with patch.object(readiness, '_core', return_value=dict(state='unknown', code='not_installed')):
            for sample, complete in ((paired(), True), (mixed, False)):
                report = readiness.assess(None, leaks=json.dumps(sample).encode())
                self.assertIs(report['leak_evidence_complete'], complete)
                self.assertIs(report['can_enable_tunnel'], False)
                self.assertEqual(report['checks']['firewall']['state'], 'failed')
                if not complete:
                    self.assertEqual(report['checks']['leaks']['state'], 'unknown')

    def test_mixed_cli_exit_and_closed_input_report_only_fixed_codes(self):
        case = paired()
        case['before'] = public_shaped()['before']
        raw = io.BytesIO(json.dumps(case).encode())
        def run():
            output = io.StringIO()
            with patch.object(leaks.sys, 'stdin', SimpleNamespace(buffer=raw)), redirect_stdout(output):
                code = leaks.main([])
            return code, json.loads(output.getvalue())
        self.assertEqual(run(), (2, self.evaluate(case)))
        raw.close()
        self.assertEqual(run(), (3, dict(version=1, verdict='invalid_input', reason='read_failed')))
