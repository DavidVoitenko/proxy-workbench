"""Mixed target and retry evidence from synthetic saved reports."""
import json
import unittest

from proxy_workbench.reports import check_explanation as ce
from tests.support.offline_guard import offline_network
from tests.reports.test_check_explanation import SECRETS, row, sample


class MixedDiagnosis(unittest.TestCase):
    def setUp(self):
        requests = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, requests, [])

    def mixed(self, error='DecodingError'):
        report = row([
            sample(status=200, error='HASH_MISMATCH', reference='mismatch', outcome='hash_mismatch'),
            sample(status=200, error=error, error_code='UNKNOWN_FAILURE', target=1, reference='unverified'),
            sample(status=200, attempt=2, ok=True, reference='matched')],
            urls=('http://example.test/private-path', 'https://example.test/private-path'))
        report['probe_targets'][0].update(ok=True, successes=1)
        return report

    def test_passing_target_does_not_decide_failure(self):
        for error, basis in [('ReadError', 'read_failed'), ('DecodingError', 'decode_failed')]:
            report = self.mixed(error)
            body = ce.explain(report, lang='en', include_evidence=True)
            self.assertEqual((body['decisive_attempt'], body['verdict']), (2, 'undetermined'))
            first, second, third = body['evidence_report']['stage_trace']['attempts']
            self.assertEqual(first['response_origin'], 'proxy_or_site_plain_http')
            self.assertEqual(first['integrity'], 'hash_mismatch')
            self.assertEqual(second['response_origin'], 'site_via_tls')
            self.assertEqual((second['integrity'], second['integrity_basis']), ('unverified', basis))
            self.assertEqual(third['integrity'], 'matched')
            for secret in SECRETS:
                self.assertNotIn(secret, ce.render(body) + json.dumps(body))

    def test_unverified_reference_is_not_a_site_content_failure(self):
        report = row([sample(status=200, error='REFERENCE_UNVERIFIED', error_stage='assertion',
                             outcome='assertion', reference='unverified')])
        body = ce.explain(report, lang='en', include_evidence=True)
        self.assertEqual((body['verdict'], body['owner']), ('undetermined', 'unknown'))
        self.assertIn('not established', body['reason'])
        trace, = body['evidence_report']['stage_trace']['attempts']
        self.assertEqual(trace['failure_layer'], 'undetermined')
        self.assertEqual([s['status'] for s in trace['stages'][-3:]], ['passed', 'unknown', 'unknown'])

    def test_compare_does_not_label_decode_failure_as_a_broken_transfer(self):
        result = ce.compare(self.mixed('ReadError'), self.mixed(), lang='en', include_evidence=True)
        self.assertEqual([(i['before'], i['after']) for i in result['incomplete_reasons']], [(1, 0), (0, 1)])
        self.assertNotIn('transfer broke off', ce.render_comparison(result))
        pair = result['evidence_comparison']['stage_trace']['pairs'][1]
        self.assertEqual((pair['integrity_basis_before'], pair['integrity_basis_after']),
                         ('read_failed', 'decode_failed'))

    def test_successful_http_attempts_can_have_different_comparisons(self):
        def saved(state):
            return row([sample(ok=True, status=200, reference_status=state)], is_working=True)
        diff = ce.compare(saved('matched'), saved('changed'), include_evidence=True, lang='ru')
        self.assertEqual(diff['pairs_changed'], 1)
        self.assertFalse(diff['verdict_changed'])
        self.assertIn('отличается от эталона', ce.render_comparison(diff))
        self.assertEqual(ce.compare(saved('matched'), saved('matched'))['pairs_changed'], 0)
