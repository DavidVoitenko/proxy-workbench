"""Offline walkthrough of one saved check (N38). Synthetic reports only."""
import copy
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout

from proxy_workbench.reports import check_explanation as ce
from proxy_workbench.proxies.checks import probes
from tests.support.offline_guard import offline_network

SECRETS = ('fixture-user', 'fixture-pass', '203.0.113.7', 'example.test', 'private-path',
           'token=fixture', 'fixture-target-name', 'fixture-body', 'Authorization', 'fixture-dnsbl')
ROOT = Path(__file__).resolve().parents[2]


def row(samples, *, proxy='http://fixture-user:fixture-pass@203.0.113.7:8080',
        urls=('https://example.test/private-path?token=fixture',), **extra):
    """A result row in the shape proxytool.check_proxy stores in results.payload."""
    targets = [dict(target_id='fixture-target-name', ok=False, code=None, stage=None, status=None, bytes=0,
                    attempts=sum(1 for s in samples if s.get('target') == index), url=url,
                    ttfb_ms=None, transfer_ms=None, total_ms=None, connect_ms=None, handshake_ms=None,
                    detail='fixture-body Authorization: Basic Zm9v', body_limit=262144, connection='cold')
               for index, url in enumerate(urls)]
    data = dict(proxy=proxy, reliability=0, min_target_reliability=0, latency_ms=None, jitter_ms=None,
                score=0, successes=sum(s['ok'] for s in samples), requests=len(samples),
                checked_at=1765800000.0, samples=samples, mode='basic', evidence='none',
                is_working=False, probe_targets=targets)
    data.update(extra)
    return data


def sample(**fields):
    base = dict(ok=False, status=None, ms=100.0, bytes=0, error=None, target=0, attempt=1)
    base.update(fields)
    return base


class CheckExplanationTests(unittest.TestCase):
    def setUp(self):
        self.attempts = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, self.attempts, [])

    def both(self, report, **kwargs):
        """Explain in both languages, check that no private value leaks, return the English body."""
        result = {}
        for lang in ('ru', 'en'):
            body = ce.explain(copy.deepcopy(report), lang=lang, **kwargs)
            text = ce.render(body, lang)
            dumped = json.dumps(body, ensure_ascii=False)
            for secret in SECRETS:
                self.assertNotIn(secret, dumped)
                self.assertNotIn(secret, text)
            self.assertIs(body['network_used'], False)
            self.assertIn(body['verdict'], ce.VERDICTS)
            self.assertTrue(body['reason'])
            for item in body['attempts']:
                self.assertEqual([s['stage'] for s in item['stages']], list(ce.STAGES))
                self.assertTrue(all(s['status'] in ce.STAGE_STATES for s in item['stages']))
            result[lang] = (body, text)
        self.assertNotEqual(result['ru'][1], result['en'][1])
        return result['en'][0], result['en'][1], result['ru'][1]

    @staticmethod
    def states(item):
        return {s['stage']: s['status'] for s in item['stages']}

    def test_connect_407_is_a_proxy_failure_before_the_site(self):
        report = row([sample(proxy_status=407, error='HTTP_407', error_stage='auth', error_code='AUTH_FAILED',
                             outcome='proxy_auth', ms=120.5)], code='AUTH_FAILED', stage='auth')
        body, text, ru = self.both(report)
        self.assertEqual((body['verdict'], body['owner'], body['code']), ('negative', 'proxy', 'AUTH_FAILED'))
        states = self.states(body['attempts'][0])
        self.assertEqual(states['handshake'], 'failed')
        self.assertEqual(states['connect'], 'passed')
        self.assertEqual(states['response'], 'not_reached')
        self.assertEqual(body['attempts'][0]['stages'][2]['elapsed_ms'], 120.5)
        self.assertIn('407', text)
        self.assertIn('Прокси', ru)
        self.assertEqual(body['proxy_scheme'], 'http')

    def test_plain_http_407_status_is_also_proxy_auth(self):
        report = row([sample(status=407, error='HTTP_407', error_stage='auth', outcome='proxy_auth')],
                     urls=('http://example.test/private-path',))
        body, _text, _ru = self.both(report)
        self.assertEqual((body['kind'], body['owner'], body['verdict']), ('proxy_auth', 'proxy', 'negative'))

    def test_429_through_tls_is_the_site_and_does_not_condemn_the_proxy(self):
        report = row([sample(status=429, error='HTTP_429', error_stage='rate_limit', outcome='rate_limit'),
                      sample(ok=True, status=200, ms=40.0, bytes=12, outcome='passed', attempt=2)],
                     code='HTTP_429', stage='rate_limit')
        body, text, ru = self.both(report)
        self.assertEqual((body['verdict'], body['owner'], body['kind']), ('undetermined', 'site', 'rate_limit'))
        self.assertEqual(body['decisive_attempt'], 1)
        self.assertEqual(body['attempts_passed'], 1)
        self.assertEqual(self.states(body['attempts'][0])['tls'], 'passed')
        self.assertEqual(self.states(body['attempts'][1])['checks'], 'passed')
        self.assertIn('429', text)
        self.assertIn('Сайт', ru)

    def test_429_without_tls_cannot_name_the_responder(self):
        report = row([sample(status=429, error='HTTP_429', error_stage='rate_limit')],
                     urls=('http://example.test/private-path',))
        body, _text, _ru = self.both(report)
        self.assertEqual(body['owner'], 'proxy_or_site')
        self.assertEqual(self.states(body['attempts'][0])['tls'], 'skipped')

    def test_tls_failure_on_plain_http_target_stays_visible(self):
        report = row([sample(error='SSLError', error_stage='tls', error_code='TLS_ERROR')],
                     proxy='https://203.0.113.7:443', urls=('http://example.test/private-path',))
        body, _text, _ru = self.both(report)
        self.assertEqual((body['kind'], body['owner'], body['verdict']), ('tls', 'unknown', 'undetermined'))
        self.assertEqual(self.states(body['attempts'][0])['tls'], 'failed')

    def test_connect_429_comes_from_the_proxy(self):
        report = row([sample(proxy_status=429, error='HTTP_429', error_stage='rate_limit',
                             outcome='proxy_rejected')])
        body, _text, _ru = self.both(report)
        self.assertEqual((body['owner'], body['verdict']), ('proxy', 'undetermined'))
        self.assertEqual(self.states(body['attempts'][0])['handshake'], 'failed')

    def test_dns_failure_is_the_network_and_undetermined(self):
        report = row([sample(error='ConnectError', error_stage='dns', error_code='DNS_ERROR',
                             outcome='transport_error')], proxy='socks5://fixture-user:fixture-pass@203.0.113.7:1080')
        body, text, ru = self.both(report)
        self.assertEqual((body['verdict'], body['owner'], body['code']), ('undetermined', 'network', 'DNS_ERROR'))
        states = self.states(body['attempts'][0])
        self.assertEqual(states['dns'], 'failed')
        self.assertEqual(states['connect'], 'not_reached')
        self.assertIn('network of this device', text)
        self.assertIn('Сеть', ru)
        self.assertEqual(body['proxy_scheme'], 'socks5')

    def test_generic_connect_error_keeps_dns_unknown(self):
        report = row([sample(error='ConnectError', error_stage='tcp', error_code='UNREACHABLE')])
        body, _text, _ru = self.both(report)
        self.assertEqual((body['owner'], body['verdict']), ('proxy', 'negative'))
        states = self.states(body['attempts'][0])
        self.assertEqual((states['dns'], states['connect']), ('unknown', 'failed'))

    def test_incomplete_transfer_after_a_status_is_undetermined(self):
        report = row([sample(status=200, error='RemoteProtocolError', error_stage='handshake',
                             error_code='HANDSHAKE_ERROR', outcome='transport_error', bytes=512)])
        body, text, _ru = self.both(report)
        self.assertEqual((body['kind'], body['verdict'], body['owner']), ('incomplete', 'undetermined', 'unknown'))
        states = self.states(body['attempts'][0])
        self.assertEqual((states['response'], states['transfer'], states['checks']),
                         ('passed', 'failed', 'not_reached'))
        self.assertEqual(body['title'], 'Response was cut short')
        self.assertIn('HTTP 200', text)

    def test_budget_cut_is_local_not_a_proxy_fault(self):
        report = row([sample(status=200, error='BODY_TOO_LARGE', error_stage='target',
                             error_code='BODY_TOO_LARGE', budget_limited=True)])
        body, _text, _ru = self.both(report)
        self.assertEqual((body['owner'], body['verdict']), ('local', 'undetermined'))
        self.assertEqual(self.states(body['attempts'][0])['transfer'], 'stopped')

    def test_wrong_content_type_is_a_format_failure_of_the_site(self):
        plan = probes.PlanOutcome(
            endpoint='http://fixture-user:fixture-pass@203.0.113.7:8080', mode='basic', evidence='handshake_ok',
            ok=False, code='CONTENT_TYPE', stage='assert', started_at=10.0, finished_at=10.25,
            targets=(probes.TargetOutcome(target_id='fixture-target-name', ok=False, code='CONTENT_TYPE',
                                          stage='assert', status=200, bytes=40,
                                          url='https://example.test/private-path', ttfb_ms=90.0,
                                          transfer_ms=30.0, total_ms=120.0, connect_ms=20.0,
                                          handshake_ms=55.0, detail="fixture-body 'text/html'"),))
        body, text, ru = self.both(plan.to_public())
        self.assertEqual(body['source_format'], 'plan_outcome')
        self.assertEqual((body['kind'], body['verdict'], body['owner']), ('format', 'negative', 'site'))
        self.assertEqual(body['duration_ms'], 250.0)
        stages = {s['stage']: s for s in body['attempts'][0]['stages']}
        self.assertEqual(stages['checks']['status'], 'failed')
        self.assertEqual(stages['response']['elapsed_ms'], 90.0)
        self.assertEqual(stages['transfer']['duration_ms'], 30.0)
        self.assertEqual(stages['connect']['duration_ms'], 20.0)
        self.assertEqual(stages['handshake']['duration_ms'], 35.0)
        self.assertEqual(stages['checks']['elapsed_ms'], 120.0)
        self.assertIn('Unexpected content type', text)
        self.assertIn('Неожиданный тип содержимого', ru)

    def test_same_moment_timings_are_not_shown_as_separate_stages(self):
        # The built-in transport stamps one moment into connect, handshake and first byte.
        plan = probes.PlanOutcome(
            endpoint='socks5h://203.0.113.7:1080', mode='basic', evidence='transfer_ok', ok=True,
            targets=(probes.TargetOutcome(target_id='0', ok=True, stage='target', status=200, bytes=5,
                                          url='https://example.test/', ttfb_ms=70.0, transfer_ms=5.0,
                                          total_ms=75.0, connect_ms=70.0, handshake_ms=70.0),))
        body, text, _ru = self.both(plan.to_public())
        self.assertEqual((body['verdict'], body['owner'], body['code']), ('positive', None, None))
        stages = {s['stage']: s for s in body['attempts'][0]['stages']}
        self.assertIsNone(stages['connect']['duration_ms'])
        self.assertIsNone(stages['handshake']['elapsed_ms'])
        self.assertEqual(stages['response']['elapsed_ms'], 70.0)
        self.assertEqual(stages['checks']['elapsed_ms'], 75.0)
        self.assertIn('Result: positive', text)

    def test_json_assertion_and_403_and_latency(self):
        body, _t, _r = self.both(row([sample(status=200, error='JSON_ASSERT', error_stage='assertion',
                                             error_code='JSON_ASSERT')]))
        self.assertEqual((body['kind'], body['code']), ('format', 'JSON_ASSERT'))
        body, _t, _r = self.both(row([sample(status=403, error='HTTP_403', error_stage='target',
                                             outcome='forbidden')]))
        self.assertEqual((body['kind'], body['owner'], body['verdict']), ('blocked', 'site', 'negative'))
        body, _t, _r = self.both(row([sample(ok=True, status=200, outcome='passed')],
                                     code='E_TARGET_LATENCY_EXCEEDED'))
        self.assertEqual((body['kind'], body['verdict']), ('latency', 'negative'))

    def test_prefilter_row_without_attempts(self):
        report = dict(proxy='http://203.0.113.7:3128', reliability=0, min_target_reliability=0,
                      latency_ms=None, jitter_ms=None, score=0, successes=0, requests=0,
                      checked_at=1765800000.0, samples=[], error='UNREACHABLE')
        body, _text, _ru = self.both(report)
        self.assertEqual((body['verdict'], body['owner'], body['attempts_total']), ('negative', 'proxy', 0))
        self.assertEqual(body['stages_without_attempts'][1], dict(stage='connect', status='failed',
                                                                  elapsed_ms=None, duration_ms=None))
        report.update(error=None, reputation={'dnsbl': ['fixture-dnsbl']})
        body, _text, _ru = self.both(report)
        self.assertEqual((body['kind'], body['verdict']), ('reputation', 'undetermined'))

    def test_unknown_codes_are_never_echoed(self):
        report = row([sample(error='fixture-pass leaked', error_code='Authorization fixture-user')])
        body, text, _ru = self.both(report)
        self.assertEqual((body['kind'], body['owner'], body['verdict']), ('other', 'unknown', 'undetermined'))
        self.assertIs(body['attempts'][0]['code_recognized'], False)
        self.assertIn('unrecognized code', text)

    def test_attempt_selection(self):
        report = row([sample(status=429, error='HTTP_429'), sample(status=200, error='HTTP_500', attempt=2)])
        body, _text, _ru = self.both(report, attempt=2)
        self.assertEqual([item['index'] for item in body['attempts']], [2])
        with self.assertRaises(ce.ReportFormatError) as raised:
            ce.explain(report, attempt=3)
        self.assertEqual(raised.exception.code, 'attempt_out_of_range')

    def test_invalid_report_formats(self):
        cases = {
            b'{not json': 'invalid_json',
            b'{"a": NaN}': 'invalid_json',
            b'\xff\xfe': 'invalid_json',
            b'[]': 'not_single_check',
            b'[{"proxy": "x", "samples": []}, {"proxy": "y", "samples": []}]': 'not_single_check',
            b'"text"': 'unsupported_format',
            b'{"hello": 1}': 'unsupported_format',
            b'{"proxy": "x", "samples": {}}': 'invalid_samples',
            b'{"proxy": "x", "samples": [{"status": 200}]}': 'invalid_sample',
            b'{"endpoint": "x", "evidence": "none", "ok": false, "targets": [1]}': 'invalid_target',
            b'{"endpoint": "x", "evidence": "none", "ok": "no", "targets": []}': 'invalid_verdict',
        }
        for raw, code in cases.items():
            with self.subTest(raw=raw), self.assertRaises(ce.ReportFormatError) as raised:
                ce.parse_report(raw)
            self.assertEqual(raised.exception.code, code)
        with self.assertRaises(ce.ReportFormatError) as raised:
            ce.parse_report(b' ' * (ce.MAX_REPORT_BYTES + 1))
        self.assertEqual(raised.exception.code, 'too_large')
        single = ce.parse_report(json.dumps([row([sample(ok=True, status=200)], is_working=True)]).encode())
        self.assertEqual(ce.explain(single, lang='en')['verdict'], 'positive')

    def test_cli_in_process_and_child(self):
        with tempfile.TemporaryDirectory() as folder:
            good = Path(folder) / 'check.json'
            good.write_text(json.dumps(row([sample(proxy_status=407, error='HTTP_407')])), encoding='utf-8')
            bad = Path(folder) / 'bad.json'
            bad.write_text('{"hello": "fixture-pass"}', encoding='utf-8')
            out, err = io.StringIO(), io.StringIO()
            with redirect_stdout(out), redirect_stderr(err):
                self.assertEqual(ce.main([str(good), '--json', '--lang', 'ru']), 0)
            self.assertEqual(json.loads(out.getvalue())['owner'], 'proxy')
            out, err = io.StringIO(), io.StringIO()
            with redirect_stdout(out), redirect_stderr(err):
                self.assertEqual(ce.main([str(bad), '--lang', 'en']), 2)
            self.assertEqual(out.getvalue(), '')
            self.assertIn('not a single-check report', err.getvalue())
            self.assertNotIn('fixture-pass', err.getvalue())
            out = io.StringIO()
            with redirect_stdout(out):
                self.assertEqual(ce.main([str(Path(folder) / 'missing.json'), '--json', '--lang', 'en']), 2)
            self.assertEqual(json.loads(out.getvalue())['error'], 'unreadable')
            for lang, word in (('ru', 'Итог: отрицательный'), ('en', 'Result: negative')):
                env = dict(os.environ, PROXY_WORKBENCH_LANG=lang)
                child = subprocess.run([sys.executable, '-m', 'proxy_workbench.check_explanation', str(good)],
                                       env=env, cwd=ROOT, text=True, capture_output=True, timeout=30,
                                       encoding='utf-8')
                self.attempts.collect_children()
                self.assertEqual(child.returncode, 0, child.stderr)
                self.assertIn(word, child.stdout)
                for secret in SECRETS:
                    self.assertNotIn(secret, child.stdout + child.stderr)


if __name__ == '__main__':
    unittest.main()
