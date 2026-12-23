"""Encrypted reference checks with controlled losses on 127.0.0.1 only."""
import json
import unittest
from unittest.mock import patch

from proxy_workbench.network.dns import lab
from tests.network.dns import test_dns_baseline as baseline
from tests.network.dns.test_dns_lab import RECORDS, case, cases


class ReferenceCliTests(unittest.TestCase):
    setUp = baseline.DnsBaselineTests.setUp
    serve = baseline.DnsBaselineTests.serve
    run_cli = baseline.DnsBaselineTests.run_cli
    assert_anonymous = baseline.DnsBaselineTests.assert_anonymous

    def test_only_same_round_confirmations_count_and_loss_is_not_divergence(self):
        clean = lab.LoopbackZone(RECORDS)
        changed = lab.LoopbackZone({'a.lab.test': {'A': ['192.0.2.99']}})
        dot_zone = lab.LoopbackZone(RECORDS)
        dot = self.serve(zone=dot_zone)
        doh = self.serve(doh=True, zone=clean)
        # Two lost packets, one divergent reply, one divergence without
        # a reliable reference and finally a good reply. TCP always works.
        udp_answers = iter([None, None, changed, changed, clean])
        dot_answers = iter([clean, clean, clean, changed, clean])

        def plain(data, transport):
            zone = next(udp_answers) if transport == 'udp' else clean
            return zone.answer(data, transport) if zone else None

        def encrypted(data, transport):
            return next(dot_answers).answer(data, transport)

        with patch.object(self.zone, 'answer', plain), patch.object(dot_zone, 'answer', encrypted):
            raw = self.run_cli(dot, doh, cases(case()), '--recommend', '--rounds', '5',
                               '--timeout', '0.5', expected_status=1)
        report = json.loads(raw)
        self.assertEqual(report['summary']['sent'], 20)
        self.assertEqual(report['recommendation']['eligible_transports'], ['tcp', 'doh'])
        row, = report['case_conditions']
        self.assertEqual(row['transports']['udp']['mismatched'], 2)
        ref = row['encrypted_reference']
        self.assertEqual((ref['confirmed_rounds'], ref['unconfirmed_rounds']), (4, 1))
        self.assertEqual(ref['udp'], dict(matched=1, mismatched=1, missing=2, timeouts=2,
                                          longest_timeout_streak=2))
        self.assertEqual(ref['tcp'], dict(matched=4, mismatched=0, missing=0, timeouts=0,
                                          longest_timeout_streak=0))
        self.assertEqual(lab.load_baseline_json(raw), report)


class ReferenceAccountingTests(unittest.TestCase):
    def test_missing_reference_breaks_streak_and_never_joins_different_rounds(self):
        row = dict(udp='timeout', tcp='truncated', dot='match', doh='match')
        lost = [dict(row, dot='timeout'), dict(row, doh='tls_error')]
        unpaired = lab._encrypted_reference(lost)
        self.assertEqual(unpaired['confirmed_rounds'], 0)
        self.assertFalse(any(unpaired['udp'].values()))
        paired = lab._encrypted_reference([row, *lost, row])
        self.assertEqual(paired['udp']['longest_timeout_streak'], 1)
        self.assertEqual(paired['tcp']['missing'], 2)
        self.assertEqual(paired['tcp']['timeouts'], 0)
        self.assertEqual(paired['tcp']['mismatched'], 0)

    def test_late_valid_reply_does_not_confirm_a_reference(self):
        zone = lab.LoopbackZone(RECORDS)
        query, = lab.load_cases(cases(case()))
        pace = lab._Pacer(50, deadline=100)
        with patch.object(lab, 'time') as clock:
            clock.monotonic.side_effect = [10, 10, 10.501]
            result = lab._exchange(lambda port, data, deadline: zone.answer(data, 'tcp'),
                                   1, query, 0.5, pace, {'sent': 0})
        self.assertEqual(result, ('timeout', None, None))
