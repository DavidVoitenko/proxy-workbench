"""Interpret synthetic HTTP and CONNECT replies without contacting either party."""
import json
import subprocess
import sys
import unittest

from proxy_workbench.reports import check_explanation as ce
from tests.support.offline_guard import offline_network
from tests.reports.test_check_explanation import ROOT, SECRETS, row, sample
from tests.reports.test_check_explanation_compare import plan


class GatewayExplanations(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.addCleanup(guard.collect_children)

    def test_exact_refusal_in_saved_rows_and_plan_outcomes(self):
        for status in (502, 503, 504):
            code = f'HTTP_{status}'
            saved = row([sample(status=status, error=code, error_code='HTTP_5XX',
                                error_stage='target', outcome='http_5xx')])
            summary = ce.attempt_summary(saved, 1)
            self.assertEqual((summary['status'], summary['proxy_status']), (status, None))
            self.assertEqual((summary['kind'], summary['owner'], summary['verdict']),
                             ('target_unavailable', 'site', 'undetermined'))
            for report in (saved, plan([dict(status=status, code=code, stage='target')]),
                           row([sample(status=status)]), row([sample(error=code)])):
                for lang in ('ru', 'en'):
                    body = ce.explain(report, lang=lang)
                    self.assertEqual((body['kind'], body['verdict'], body['code']),
                                     ('target_unavailable', 'undetermined', code))
                    self.assertIn(f'HTTP {status}', body['reason'])
                    self.assertIsNone(body['action'])
                    attempt, = body['attempts']
                    self.assertEqual(attempt['code'], code)
                    self.assertEqual(attempt['stages'][4]['status'], 'failed')
            plain = row([sample(status=status, error=code)], urls=('http://example.test/',))
            self.assertEqual(ce.attempt_summary(plain, 1)['owner'], 'proxy_or_site')

    def test_connect_failed_before_the_site_could_reply(self):
        for status in (502, 503, 504):
            saved = row([sample(proxy_status=status, error='ProxyError', error_code='HANDSHAKE_ERROR',
                                error_stage='handshake', outcome='proxy_rejected')])
            summary = ce.attempt_summary(saved, 1)
            self.assertEqual((summary['kind'], summary['verdict'], summary['owner']),
                             ('proxy_rejected', 'undetermined', 'proxy'))
            self.assertEqual((summary['status'], summary['proxy_status']), (None, status))
            stages = {step['stage']: step['status'] for step in summary['stages']}
            self.assertEqual((stages['handshake'], stages['response']), ('failed', 'not_reached'))
            for lang in ('ru', 'en'):
                body = ce.explain(saved, lang=lang)
                self.assertIn(f'HTTP {status}', body['reason'])
                self.assertIn('CONNECT', body['reason'])
                self.assertIsNone(body['title'])
                self.assertIsNone(body['action'])

    def test_accepted_status_preserves_success_or_later_failure(self):
        for status in (502, 503, 504):
            for fields, kind, verdict in (
                    (dict(ok=True, outcome='passed'), 'passed', 'positive'),
                    (dict(error='CONTENT_MISMATCH', error_stage='assertion'), 'format', 'negative'),
                    (dict(error='HASH_MISMATCH'), 'format', 'negative'),
                    (dict(error='BODY_TOO_LARGE'), 'size_rule', 'negative'),
                    (dict(error='ReadTimeout', error_code='TIMEOUT'), 'incomplete', 'undetermined')):
                saved = row([sample(status=status, **fields)], is_working=fields.get('ok', False))
                summary = ce.attempt_summary(saved, 1)
                self.assertEqual((summary['kind'], summary['verdict']), (kind, verdict))
                self.assertEqual(summary['stages'][4]['status'], 'passed')
                self.assertEqual(ce.explain(saved)['kind'], kind)

    def test_missing_and_conflicting_codes_cannot_supply_a_status(self):
        saved = row([sample(error_code='TARGET_UNAVAILABLE')])
        for lang in ('ru', 'en'):
            body = ce.explain(saved, lang=lang)
            self.assertEqual((body['kind'], body['verdict']), ('target_unavailable', 'undetermined'))
            self.assertIsNone(body['attempts'][0]['status'])
            self.assertNotRegex(ce.render(body), r'50[234]')
            compared = ce.compare(row([sample(status=502)]), row([sample(status=504)]), lang=lang)
            self.assertTrue(compared['pairs'][0]['changed'])
            self.assertNotIn('503', ce.render_comparison(compared))
        conflict = ce.explain(row([sample(status=502, error='HTTP_504')]))
        self.assertEqual((conflict['kind'], conflict['verdict'], conflict['owner']),
                         ('other', 'undetermined', 'unknown'))

    def test_bilingual_cli_distinguishes_the_responder_and_never_echoes_private_data(self):
        for lang, response, tunnel in (('ru', 'Получен ответ HTTP 502', 'Прокси ответил HTTP 504'),
                                       ('en', 'returned HTTP 502', 'proxy replied HTTP 504')):
            for data, phrase in ((sample(status=502, error='HTTP_502'), response),
                                 (sample(proxy_status=504, error='ProxyError'), tunnel)):
                result = subprocess.run([sys.executable, '-m', 'proxy_workbench.check_explanation',
                                         '-', '--attempt', '1', '--lang', lang],
                                        input=json.dumps(row([data])), cwd=ROOT, capture_output=True,
                                        text=True, encoding='utf-8', timeout=30)
                self.assertEqual((result.returncode, result.stderr), (0, ''))
                self.assertIn(phrase, result.stdout)
                self.assertNotIn('503', result.stdout)
                for secret in SECRETS:
                    self.assertNotIn(secret, result.stdout)
