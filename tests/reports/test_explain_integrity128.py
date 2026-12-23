"""Public and private reference marks in the offline walkthrough."""
import io
import json
import unittest
from contextlib import redirect_stdout
from unittest.mock import patch

from proxy_workbench.reports import check_explanation as ce
from tests.support.offline_guard import offline_network
from tests.reports.test_check_explanation import SECRETS, row, sample


class ReferenceEvidence(unittest.TestCase):
    def setUp(self):
        requests = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, requests, [])

    def explain(self, *, lang='en', **fields):
        saved = row([sample(**fields, source='fixture-source', sha256='abcd' * 16,
                            body='fixture-body', detail='fixture-pass')], is_working=fields.get('ok', False))
        result = ce.explain(saved, include_evidence=True, lang=lang)
        evidence = result['evidence_report']
        trace, = evidence['stage_trace']['attempts']
        text = ce.render(result)
        for secret in (*SECRETS, 'fixture-source', 'abcd' * 16):
            self.assertNotIn(secret, text + json.dumps(result))
        self.assertIn(trace['integrity_reason'], text)
        self.assertNotIn('no_reference_integrity', {w['code'] for w in evidence['missing_evidence']})
        self.assertNotEqual(trace['owner'], 'proxy')
        return trace, result

    def test_private_status_is_independent_of_http_admission(self):
        for state, basis in [('matched', 'length_and_sha256'), ('changed', 'length_or_sha256')]:
            for lang in ('ru', 'en'):
                trace, result = self.explain(lang=lang, ok=True, status=200, reference_status=state)
                self.assertEqual(result['verdict'], 'positive')
                self.assertEqual((trace['integrity'], trace['integrity_basis']), (state, basis))
                self.assertIn('SHA-256', trace['integrity_reason'])
                self.assertIn('reference_status', trace['stages'][-1]['marks'])
                if state == 'changed':
                    self.assertIn('или' if lang == 'ru' else ' or ', trace['integrity_reason'])
        trace, result = self.explain(status=200, reference_status='matched', error='CONTENT_MISMATCH',
                                     outcome='assertion', error_stage='assertion')
        self.assertEqual((trace['integrity'], result['verdict']), ('matched', 'negative'))

    def test_length_and_digest_are_separate(self):
        for expected, fields in (
            ('length_matched', dict(ok=True, exact_length='matched')),
            ('matched', dict(reference='matched', error='JSON_ASSERT', outcome='assertion')),
            ('longer', dict(reference='unverified', reference_length='longer', error='BODY_TOO_LARGE')),
            ('shorter', dict(exact_length='shorter', error='BODY_TOO_SMALL')),
            ('hash_mismatch', dict(reference='mismatch', error='HASH_MISMATCH')),
        ):
            with self.subTest(expected=expected):
                trace, _ = self.explain(status=200, **fields)
                self.assertEqual(trace['integrity'], expected)
                if expected == 'longer':
                    self.assertIn('SHA-256 was not verified', trace['integrity_reason'])
                if expected == 'length_matched':
                    self.assertNotIn('SHA-256', trace['integrity_reason'])

    def test_unverified_reasons_require_evidence(self):
        for expected, fields in (
            ('decode_failed', dict(status=200, error='DecodingError', error_code='UNKNOWN_FAILURE',
                                   error_stage='target', outcome='other')),
            ('no_usable_response', dict(status=503, error='HTTP_503', outcome='http_5xx')),
            ('budget', dict(status=200, error='BODY_TOO_LARGE', budget_limited=True)),
            ('unverified', dict(status=200, ok=True)),
        ):
            trace, result = self.explain(reference_status='unverified', **fields)
            self.assertEqual((trace['integrity_basis'], trace['integrity']), (expected, 'unverified'))
            if expected == 'decode_failed':
                self.assertIn('decode', result['reason'])
                self.assertIsNone(result['title'])

    def test_conflicts_cannot_claim_a_match_or_difference(self):
        for fields in (dict(reference_status=['fixture-pass']), dict(reference_status='fixture-pass'),
                       dict(reference_status='changed', reference='matched'),
                       dict(reference_status='changed', budget_limited=True),
                       dict(reference_status='matched', error='DecodingError'),
                       dict(reference_status='changed', proxy_status=407),
                       dict(exact_length='shorter'), dict(reference='mismatch')):
            with self.subTest(fields=fields):
                trace, result = self.explain(ok=True, status=200, **fields)
                self.assertEqual((trace['integrity'], trace['integrity_basis']), ('unverified', 'conflict'))
                self.assertEqual(result['verdict'], 'undetermined')

    def test_cli_selected_attempt_never_borrows_a_sibling_or_counter(self):
        saved = row([sample(ok=True, status=200, reference_status='changed'),
                     sample(ok=True, status=200, attempt=2)], is_working=True, reference_skipped=1)
        out = io.StringIO()
        with patch('sys.stdin', io.TextIOWrapper(io.BytesIO(json.dumps(saved).encode()))), redirect_stdout(out):
            self.assertEqual(ce.main(['-', '--attempt', '2', '--json', '--lang', 'ru', '--evidence']), 0)
        trace, = json.loads(out.getvalue())['evidence_report']['stage_trace']['attempts']
        self.assertIsNone(trace['integrity'])
        self.assertNotIn('integrity_reason', trace)
