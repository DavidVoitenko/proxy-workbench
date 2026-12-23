"""Offline evidence diagnostics, anonymity explanation and synthetic calibration tests (N38)."""
import asyncio
import copy
import hashlib
import io
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench import __main__ as cli_main
from proxy_workbench.reports import check_evidence as cev, check_explanation as ce
from proxy_workbench.proxies.checks import probes, engine as proxytool
from tests.support.offline_guard import offline_network
from tests.reports.test_check_explanation import ROOT, SECRETS, row, sample
from tests.reports.test_check_explanation_compare import plan

EXTRA_SECRETS = SECRETS + (
    '198.51.100.42',
    '198.51.100.99',
    '203.0.113.88',
    '203.0.113.99',
    'judge.invalid',
    'X-Custom-Secret',
    'Bearer synth-token',
    'secret-raw-header-value',
    'https://redirect.invalid/next',
    'raw-exception-detail',
)
DIGEST = hashlib.sha256(b'fixture-reference-payload').hexdigest()
FORBIDDEN_ADVICE = re.compile(
    r'bypass|circumvent|evade|spoof|masking|solve\s+captcha|increase\s+anonymity|'
    r'обойти|обход\s+блок|маскиров|решить\s+капч|повысить\s+анонимност|подмен[а-я]*\s+заголов',
    re.I,
)


class CheckEvidenceTests(unittest.TestCase):
    def setUp(self):
        self.guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, self.guard, [])
        self.addCleanup(self.guard.collect_children)

    def assert_safe_output(self, payload, text=''):
        dumped = json.dumps(payload, ensure_ascii=False)
        for blob in (dumped, text):
            for secret in EXTRA_SECRETS + (DIGEST,):
                self.assertNotIn(secret, blob)
        if isinstance(payload, dict):
            for key in ('evidence_report', 'evidence_comparison'):
                if key in payload:
                    self.assertNotRegex(json.dumps(payload[key], ensure_ascii=False), FORBIDDEN_ADVICE)
                    rendered = (cev.render(payload[key], payload.get('lang'))
                                if key == 'evidence_report'
                                else cev.render_comparison(payload[key], payload.get('lang')))
                    self.assertNotRegex(rendered, FORBIDDEN_ADVICE)
            if payload.get('schema') == cev.CALIBRATION_SCHEMA:
                self.assertNotRegex(dumped, FORBIDDEN_ADVICE)
                self.assertNotRegex(text, FORBIDDEN_ADVICE)

    def explain_both(self, report, **kwargs):
        out = {}
        for lang in ('ru', 'en'):
            body = ce.explain(copy.deepcopy(report), lang=lang, include_evidence=True, **kwargs)
            text = ce.render(body, lang)
            self.assert_safe_output(body, text)
            ev = body['evidence_report']
            self.assertEqual(ev['schema'], cev.SCHEMA)
            self.assertEqual(ev['version'], cev.VERSION)
            self.assertIs(ev['network_used'], False)
            self.assertIn(ev['anonymity']['status'], cev.ANONYMITY_STATUSES)
            self.assertIn(ev['anonymity']['basis'], cev.ANONYMITY_BASES)
            self.assertIn(ev['anonymity']['response_origin'], cev.JUDGE_RESPONSE_ORIGINS)
            self.assertIn(ev['failure_separation']['overall_layer'], cev.FAILURE_LAYERS)
            self.assertIn(ev['failure_separation']['decisive_attribution'], cev.FAILURE_ATTRIBUTIONS)
            self.assertIn(ev['failure_separation']['decisive_response_origin'], cev.RESPONSE_ORIGINS)
            for sig in ev['anonymity']['signals']:
                self.assertIn(sig, cev.RECOGNIZED_SIGNALS)
            for warn in ev['missing_evidence']:
                self.assertIn(warn['code'], cev.WARNING_CODES)
            for item in ev['stage_trace']['attempts']:
                self.assertIn(item['response_origin'], cev.RESPONSE_ORIGINS)
                self.assertIn(item['failure_layer'], cev.FAILURE_LAYERS)
                self.assertIn(item['failure_attribution'], cev.FAILURE_ATTRIBUTIONS)
                for st in item['stages']:
                    self.assertIn(st['provenance'], cev.STAGE_PROVENANCES)
                    self.assertIn(st['timing_source'], cev.TIMING_SOURCES)
                    self.assertTrue(set(st['marks']) <= set(cev.TRUSTED_MARKS))
            out[lang] = (body, text)
        self.assertNotEqual(out['ru'][1], out['en'][1])
        return out['en'][0], out['en'][1], out['ru'][1]

    def test_default_behavior_without_evidence_flag_is_unchanged(self):
        report = row(
            [sample(ok=True, status=200, ms=42.0, outcome='passed')],
            is_working=True,
            anonymity={'level': 'elite', 'signals': [], 'exit_ip': '198.51.100.42'},
        )
        body = ce.explain(report, lang='en')
        text = ce.render(body, 'en')
        self.assertNotIn('evidence_report', body)
        self.assertNotIn('Evidence diagnostics', text)

        cmp_body = ce.compare(report, report, lang='en')
        cmp_text = ce.render_comparison(cmp_body, 'en')
        self.assertNotIn('evidence_comparison', cmp_body)
        self.assertNotIn('Evidence and anonymity comparison', cmp_text)

        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'check.json'
            path.write_text(json.dumps(report), encoding='utf-8')
            out = io.StringIO()
            with patch('sys.stdout', out):
                self.assertEqual(ce.main([str(path), '--json', '--lang', 'en']), 0)
            self.assertNotIn('evidence_report', json.loads(out.getvalue()))

    def test_mock_transport_end_to_end_measurements_and_anonymity(self):
        target_url = 'https://example.test/private-path?token=fixture'
        judge_url = 'https://judge.invalid/echo?token=fixture'
        proxy_url = 'http://fixture-user:fixture-pass@203.0.113.7:8080'

        def run_with_replies(target_reply, judge_reply):
            replies = iter([target_reply, judge_reply])

            def fake_client(proxy, config):
                def handler(request):
                    item = next(replies)
                    if isinstance(item, Exception):
                        raise item
                    return item
                return httpx.AsyncClient(transport=httpx.MockTransport(handler), trust_env=False)

            target_spec = dict(url=target_url, method='GET', max_body_bytes=4096)
            config = proxytool.validate_targets(
                [target_spec],
                SimpleNamespace(attempts=1, timeout=2.0, max_bytes=4096),
                anonymity_config={'judge_url': judge_url},
            )
            rate = proxytool.Rate(0)
            with patch.object(proxytool, 'proxy_client', fake_client):
                s1 = asyncio.run(proxytool.request_once(proxy_url, config['targets'][0], config, rate))
                s1 = dict(s1, target=0, attempt=1)
                anon = asyncio.run(proxytool.judge_proxy(proxy_url, config, rate, {'198.51.100.42'}))
            built = proxytool.summarize(proxy_url, [s1], config)
            built.update(mode='basic', evidence='transfer_ok' if built['successes'] else 'none',
                         is_working=bool(built['successes']),
                         probe_targets=[dict(url=target_url, name='fixture-target-name', attempts=1)],
                         anonymity=anon)
            return built

        # 1. Transparent echo from MockTransport
        row_t = run_with_replies(
            httpx.Response(200, content=b'ok'),
            httpx.Response(200, json={'origin': '198.51.100.42', 'headers': {'X-Custom-Secret': 'secret-raw-header-value'}}),
        )
        body_t, _, _ = self.explain_both(row_t)
        anon_t = body_t['evidence_report']['anonymity']
        self.assertEqual((anon_t['level'], anon_t['basis'], anon_t['signals']), ('transparent', 'client_ip_leaked', ['real_ip']))
        self.assertTrue(anon_t['exit_ip_recorded'])

        # 2. Anonymous echo with proxy header markers
        row_a = run_with_replies(
            httpx.Response(200, content=b'ok'),
            httpx.Response(200, json={'origin': '203.0.113.88', 'headers': {'Via': '1.1 gw', 'X-Forwarded-For': '198.51.100.99'}}),
        )
        body_a, _, _ = self.explain_both(row_a)
        anon_a = body_a['evidence_report']['anonymity']
        self.assertEqual((anon_a['level'], anon_a['basis']), ('anonymous', 'proxy_headers_detected'))
        self.assertEqual(anon_a['signals'], ['via', 'x-forwarded-for'])

        # 3. Elite echo
        row_e = run_with_replies(
            httpx.Response(200, content=b'ok'),
            httpx.Response(200, json={'origin': '203.0.113.99', 'headers': {'User-Agent': 'secret-raw-header-value'}}),
        )
        body_e, _, _ = self.explain_both(row_e)
        anon_e = body_e['evidence_report']['anonymity']
        self.assertEqual((anon_e['level'], anon_e['basis'], anon_e['confirmed']), ('elite', 'clean_judge_echo', True))
        self.assertTrue(anon_e['exit_ip_recorded'])

        # 4. Judge challenge stays unknown
        row_c = run_with_replies(
            httpx.Response(200, content=b'ok'),
            httpx.Response(200, text='<html>Checking your browser... captcha</html>'),
        )
        body_c, _, _ = self.explain_both(row_c)
        anon_c = body_c['evidence_report']['anonymity']
        self.assertEqual((anon_c['level'], anon_c['basis'], anon_c['judge_code']),
                         ('unknown', 'judge_challenge', 'JUDGE_CHALLENGE'))

        # 5. Judge proxy 407 failure
        row_j407 = run_with_replies(
            httpx.Response(200, content=b'ok'),
            httpx.ProxyError('407 Proxy Authentication Required raw-exception-detail'),
        )
        body_j, _, _ = self.explain_both(row_j407)
        anon_j = body_j['evidence_report']['anonymity']
        self.assertEqual((anon_j['level'], anon_j['basis'], anon_j['response_origin'], anon_j['judge_failure_layer']),
                         ('unknown', 'judge_request_failed', 'no_judge_response', 'transport'))

    def test_anonymity_variants_closed_signals_and_missing_cases(self):
        # Legacy elite without exit_ip or confirmed flag
        legacy_elite = row([sample(ok=True, status=200, outcome='passed')],
                           is_working=True,
                           anonymity={'level': 'elite', 'signals': []})
        body, text, ru = self.explain_both(legacy_elite)
        ev = body['evidence_report']
        self.assertEqual(ev['anonymity']['basis'], 'elite_without_echo_address')
        self.assertFalse(ev['anonymity']['confirmed'])
        self.assertIn('anonymity_exit_address_missing', {w['code'] for w in ev['missing_evidence']})
        self.assertIn('elite', text)
        self.assertIn('Анонимность', ru)

        # Unrecognized signal strings in signals[] are dropped without echoing
        unrec_signals = row(
            [sample(ok=True, status=200, outcome='passed')],
            is_working=True,
            anonymity={'level': 'anonymous', 'signals': ['via', 'X-Custom-Secret', 'VIA', 123]},
        )
        body_u, _, _ = self.explain_both(unrec_signals)
        anon_u = body_u['evidence_report']['anonymity']
        self.assertEqual(anon_u['signals'], ['via'])
        self.assertEqual(anon_u['unrecognized_signals_count'], 3)
        self.assertIn('anonymity_unrecognized_signals', {w['code'] for w in body_u['evidence_report']['missing_evidence']})

        # Judge error HTTP_407 vs HTTP_503 vs JUDGE_UNVERIFIED vs JUDGE_INVALID
        for extra, expected in (
            ({'level': 'unknown', 'signals': [], 'error': 'HTTP_407'}, ('judge_request_failed', 'proxy', 'transport')),
            ({'level': 'unknown', 'signals': [], 'error': 'HTTP_503'}, ('judge_request_failed', 'unverified_judge_channel', 'service')),
            ({'level': 'unknown', 'signals': ['no_baseline'], 'code': 'JUDGE_UNVERIFIED'}, ('judge_unverified', 'unverified_judge_channel', 'undetermined')),
            ({'level': 'unknown', 'signals': ['empty_body'], 'code': 'JUDGE_INVALID'}, ('judge_invalid_echo', 'unverified_judge_channel', 'service')),
            ({'level': 'unknown', 'signals': []}, ('unknown_without_reason', 'unknown', 'undetermined')),
        ):
            r = row([sample(ok=True, status=200, outcome='passed')], is_working=True, anonymity=extra)
            b, _, _ = self.explain_both(r)
            a = b['evidence_report']['anonymity']
            self.assertEqual((a['basis'], a['response_origin'], a['judge_failure_layer']), expected)

        # Missing anonymity and PlanOutcome
        no_anon = row([sample(ok=True, status=200, outcome='passed')], is_working=True)
        b_none, _, _ = self.explain_both(no_anon)
        self.assertEqual(b_none['evidence_report']['anonymity']['status'], 'not_recorded')
        self.assertIn('anonymity_not_measured', {w['code'] for w in b_none['evidence_report']['missing_evidence']})

        b_plan, _, _ = self.explain_both(plan([dict(ok=True, status=200, total_ms=100.0)], ok=True))
        self.assertEqual(b_plan['evidence_report']['anonymity']['status'], 'not_recorded')

    def test_stage_trace_provenance_and_timing_sources_without_fabrication(self):
        # 1. Distinct per-stage timings in PlanOutcome
        p_distinct = plan([
            dict(ok=False, code='CONTENT_TYPE', stage='assert', status=200, bytes=40,
                 connect_ms=15.0, handshake_ms=45.0, ttfb_ms=80.0, transfer_ms=25.0, total_ms=105.0)
        ])
        b1, _, _ = self.explain_both(p_distinct)
        ev1 = b1['evidence_report']
        st1 = {s['stage']: s for s in ev1['stage_trace']['attempts'][0]['stages']}
        self.assertEqual(st1['dns']['provenance'], 'protocol_order')
        self.assertEqual((st1['connect']['provenance'], st1['connect']['timing_source'], st1['connect']['marks']),
                         ('recorded_mark', 'stage_measured', ['connect_ms']))
        self.assertEqual((st1['handshake']['provenance'], st1['handshake']['timing_source'], st1['handshake']['marks']),
                         ('recorded_mark', 'stage_measured', ['handshake_ms']))
        self.assertEqual((st1['tls']['provenance'], st1['tls']['timing_source']), ('protocol_order', 'none'))
        self.assertEqual((st1['response']['provenance'], st1['response']['timing_source']), ('recorded_mark', 'stage_measured'))
        self.assertEqual((st1['transfer']['provenance'], st1['transfer']['timing_source']), ('recorded_mark', 'stage_measured'))
        self.assertEqual((st1['checks']['provenance'], st1['checks']['timing_source']), ('recorded_mark', 'attempt_total_only'))

        # 2. Collapsed transport timings in PlanOutcome
        p_collapsed = plan([
            dict(ok=True, status=200, bytes=10, connect_ms=70.0, handshake_ms=70.0,
                 ttfb_ms=70.0, transfer_ms=5.0, total_ms=75.0)
        ], ok=True)
        b2, _, _ = self.explain_both(p_collapsed)
        st2 = {s['stage']: s for s in b2['evidence_report']['stage_trace']['attempts'][0]['stages']}
        self.assertEqual(st2['connect']['timing_source'], 'collapsed_transport_mark')
        self.assertEqual(st2['handshake']['timing_source'], 'collapsed_transport_mark')
        self.assertIsNone(st2['connect']['duration_ms'])
        self.assertIn('collapsed_transport_timings', {w['code'] for w in b2['evidence_report']['missing_evidence']})

        # 3. Shared target timings withheld across multiple attempts
        shared_row = row([
            sample(ok=False, status=503, error='HTTP_503', ms=50.0, attempt=1),
            sample(ok=True, status=200, ms=40.0, bytes=10, attempt=2, outcome='passed'),
        ])
        shared_row['probe_targets'][0].update(connect_ms=10.0, handshake_ms=20.0, ttfb_ms=35.0, transfer_ms=5.0)
        b3, _, _ = self.explain_both(shared_row)
        st3 = {s['stage']: s for s in b3['evidence_report']['stage_trace']['attempts'][0]['stages']}
        self.assertEqual(st3['connect']['timing_source'], 'shared_target_withheld')
        self.assertEqual(st3['response']['timing_source'], 'attempt_total_only')
        self.assertIn('shared_target_timings_withheld', {w['code'] for w in b3['evidence_report']['missing_evidence']})

        # 4. Generic connect error keeps DNS unobservable and pre-attempt UNREACHABLE works
        conn_err = row([sample(error='ConnectError', error_stage='tcp', error_code='UNREACHABLE', ms=None)])
        b4, _, _ = self.explain_both(conn_err)
        st4 = {s['stage']: s for s in b4['evidence_report']['stage_trace']['attempts'][0]['stages']}
        self.assertEqual((st4['dns']['status'], st4['dns']['provenance']), ('unknown', 'unrecorded'))
        w4 = {w['code'] for w in b4['evidence_report']['missing_evidence']}
        self.assertIn('dns_stage_unobservable', w4)
        self.assertIn('no_timings_recorded', w4)

        pre_attempt = dict(proxy='http://203.0.113.7:3128', samples=[], error='UNREACHABLE', checked_at=1765800000.0)
        b5, _, _ = self.explain_both(pre_attempt)
        ev5 = b5['evidence_report']
        self.assertEqual(ev5['failure_separation']['decisive_attribution'], 'proxy_transport')
        self.assertEqual(len(ev5['stage_trace']['stages_without_attempts']), 7)
        self.assertIn('no_attempts_recorded', {w['code'] for w in ev5['missing_evidence']})

    def test_service_vs_transport_separation_and_mixed_failures(self):
        # Transport failures
        for samp, exp_layer, exp_attr, exp_orig in (
            (sample(proxy_status=407, error='HTTP_407', error_stage='auth', error_code='AUTH_FAILED'),
             'transport', 'proxy_transport', 'proxy'),
            (sample(proxy_status=502, error='ProxyError', error_stage='handshake', outcome='proxy_rejected'),
             'transport', 'proxy_transport', 'proxy'),
            (sample(error='ConnectError', error_stage='dns', error_code='DNS_ERROR'),
             'transport', 'local_network', 'no_response'),
            (sample(error='SSLError', error_stage='tls', error_code='TLS_ERROR'),
             'transport', 'transport_unknown', 'no_response'),
            (sample(status=200, error='ReadError', outcome='transport_error', bytes=10),
             'transport', 'transport_unknown', 'site_via_tls'),
        ):
            r = row([samp])
            b, _, _ = self.explain_both(r)
            sep = b['evidence_report']['failure_separation']
            self.assertEqual((sep['decisive_layer'], sep['decisive_attribution'], sep['decisive_response_origin']),
                             (exp_layer, exp_attr, exp_orig))

        # Service failures: HTTPS vs plain HTTP
        https_503 = row([sample(status=503, error='HTTP_503', error_stage='target', outcome='http_5xx')])
        b_tls, _, _ = self.explain_both(https_503)
        sep_tls = b_tls['evidence_report']['failure_separation']
        self.assertEqual((sep_tls['decisive_layer'], sep_tls['decisive_attribution'], sep_tls['service_attributed_via_tls']),
                         ('service', 'service_verified_tls', True))

        http_403 = row([sample(status=403, error='HTTP_403', error_stage='target', outcome='forbidden')],
                       urls=('http://example.test/private-path',))
        b_plain, _, _ = self.explain_both(http_403)
        sep_plain = b_plain['evidence_report']['failure_separation']
        self.assertEqual((sep_plain['decisive_layer'], sep_plain['decisive_attribution'], sep_plain['service_attributed_via_tls']),
                         ('service', 'service_or_proxy_unverified', False))
        self.assertIn('plain_http_origin_unverified', {w['code'] for w in b_plain['evidence_report']['missing_evidence']})

        # Local budget
        budget_row = row([sample(status=200, error='BODY_TOO_LARGE', error_code='BODY_TOO_LARGE', budget_limited=True)])
        b_loc, _, _ = self.explain_both(budget_row)
        self.assertEqual(b_loc['evidence_report']['failure_separation']['decisive_layer'], 'local')

        # Mixed layers across attempts (attempt 1 transport timeout, attempt 2 service 403)
        mixed_row = row([
            sample(error='ReadTimeout', error_code='READ_TIMEOUT', attempt=1),
            sample(status=403, error='HTTP_403', error_stage='target', outcome='forbidden', attempt=2),
        ])
        b_mix, _, _ = self.explain_both(mixed_row)
        sep_mix = b_mix['evidence_report']['failure_separation']
        self.assertEqual(sep_mix['overall_layer'], 'mixed')
        self.assertEqual(sep_mix['decisive_layer'], 'service')
        self.assertTrue(sep_mix['mixed_failure_layers'])
        self.assertTrue(sep_mix['transport_confirmed'])

    def test_corrupted_and_legacy_records(self):
        # Corrupted anonymity block (non-dict, invalid level, bad signals type, invalid exit_ip)
        for bad_anon in (
            'corrupted-string',
            {'level': 'super-secret', 'signals': []},
            {'level': 'elite', 'signals': 'not-a-list'},
            {'level': 'elite', 'signals': [], 'exit_ip': 'not-an-ip-address'},
            {'level': 'elite', 'signals': [], 'confirmed': 'yes'},
        ):
            r = row([sample(ok=True, status=200)], is_working=True, anonymity=bad_anon)
            b, _, _ = self.explain_both(r)
            ev = b['evidence_report']
            self.assertEqual((ev['anonymity']['status'], ev['anonymity']['consistent']), ('corrupted', False))
            self.assertIn('anonymity_record_corrupted', {w['code'] for w in ev['missing_evidence']})

        # Contradictory anonymity combinations
        for bad_anon, exp_basis in (
            ({'level': 'transparent', 'signals': []}, 'unsubstantiated_level'),
            ({'level': 'anonymous', 'signals': ['real_ip']}, 'contradictory_evidence'),
            ({'level': 'elite', 'signals': ['via'], 'exit_ip': '198.51.100.42'}, 'contradictory_evidence'),
            ({'level': 'unknown', 'signals': ['via']}, 'contradictory_evidence'),
        ):
            r = row([sample(ok=True, status=200)], is_working=True, anonymity=bad_anon)
            b, _, _ = self.explain_both(r)
            ev = b['evidence_report']
            self.assertEqual((ev['anonymity']['basis'], ev['anonymity']['consistent']), (exp_basis, False))
            self.assertIn('anonymity_inconsistent', {w['code'] for w in ev['missing_evidence']})

        # Conflicting attempt markers, legacy missing fields, unknown error strings, mode below transfer
        legacy = {
            'proxy': 'unknown-scheme://203.0.113.7:8080',
            'checked_at': 1765800000.0,
            'mode': 'tcp',
            'evidence': 'tcp_open',
            'is_working': True,
            'samples': [
                {'ok': True, 'status': 200, 'proxy_status': 407, 'error': 'raw-exception-detail', 'reference': 'mismatch'},
            ],
        }
        b_leg, _, _ = self.explain_both(legacy)
        w_leg = {w['code'] for w in b_leg['evidence_report']['missing_evidence']}
        self.assertTrue({
            'proxy_scheme_missing',
            'target_scheme_missing',
            'legacy_row_fields_missing',
            'unrecognized_error_code',
            'conflicting_attempt_markers',
            'evidence_level_below_transfer',
        } <= w_leg)

    def test_untrusted_fields_do_not_substantiate_a_verdict(self):
        for anon in (
            dict(level='elite', signals=[], confirmed=False, exit_ip='198.51.100.42'),
            dict(level='elite', signals=['X-Custom-Secret'], exit_ip='198.51.100.42'),
            dict(level='elite', confirmed=True),
            dict(level='anonymous', confirmed=False, signals=['via']),
        ):
            report = row([sample(ok=True, status=200, proxy_status=407)], is_working=True,
                         checked_at=10**900, anonymity=dict(anon, checked_at=10**900))
            result, _, _ = self.explain_both(report)
            self.assertIsNone(result['checked_at'])
            self.assertEqual(result['verdict'], 'undetermined')
            ev = result['evidence_report']
            self.assertFalse(ev['anonymity']['confirmed'])
            self.assertFalse(ev['anonymity']['consistent'])
            self.assertIsNone(ev['anonymity']['checked_at'])
            self.assertEqual(ev['failure_separation']['overall_layer'], 'undetermined')
            trace = ev['stage_trace']['attempts'][0]
            self.assertEqual(trace['failure_attribution'], 'unknown')
            self.assertTrue(all(step['status'] == 'unknown' for step in trace['stages']))
        with self.assertRaisesRegex(ce.ReportFormatError, 'invalid_json'):
            ce.parse_report(b'{"samples":[{"ok":false,"ok":true}]}')
        malformed = plan([dict(ok=False, code='HTTP_4²²')])
        result, _, _ = self.explain_both(malformed)
        self.assertIsNone(result['code'])
        self.assertEqual(result['verdict'], 'undetermined')

    def test_retries_never_lend_a_response_or_timings_to_another_attempt(self):
        saved = row([sample(ok=True, status=200), sample(proxy_status=407, attempt=2)],
                    is_working=True)
        result, _, _ = self.explain_both(saved, attempt=2)
        ev = result['evidence_report']
        self.assertEqual(ev['failure_separation']['decisive_response_origin'], 'site_via_tls')
        only, = ev['stage_trace']['attempts']
        self.assertEqual((only['index'], only['response_origin']), (2, 'proxy'))
        for requests, attempts in ((2, 1), (1, 2), (1, True)):
            saved = row([sample(ok=True, status=200)], is_working=True, requests=requests)
            saved['probe_targets'][0].update(attempts=attempts, connect_ms=1, handshake_ms=2, ttfb_ms=3)
            result, _, _ = self.explain_both(saved)
            ev = result['evidence_report']
            self.assertIn('shared_target_timings_withheld', {w['code'] for w in ev['missing_evidence']})
            self.assertIsNone(result['attempts'][0]['stages'][1]['duration_ms'])
        summary = plan([dict(ok=True, status=503, code='HTTP_503', attempts=2, bytes=42,
                             total_ms=10, connect_ms=1, handshake_ms=2, ttfb_ms=3)], ok=True)
        result, _, _ = self.explain_both(summary)
        item, = result['attempts']
        for field in ('status', 'code', 'total_ms', 'bytes'):
            self.assertIsNone(item[field])
        self.assertFalse(result['evidence_report']['failure_separation']['service_attributed_via_tls'])

    def test_invalid_timings_and_missing_http_marks_are_not_measurements(self):
        for conn, hs, first, total in ((30, 20, 40, 100), (1, 2, 40, 20)):
            report = plan([dict(ok=True, status=200, connect_ms=conn, handshake_ms=hs,
                                ttfb_ms=first, total_ms=total)], ok=True)
            result, _, _ = self.explain_both(report)
            ev = result['evidence_report']
            self.assertFalse(ev['stage_trace']['attempts'][0]['per_stage_timing'])
            self.assertIn('conflicting_attempt_markers', {w['code'] for w in ev['missing_evidence']})
        result, _, _ = self.explain_both(row([sample(error='HTTP_503')]))
        self.assertFalse(result['evidence_report']['failure_separation']['service_attributed_via_tls'])
        self.assertEqual(result['owner'], 'unknown')
        result, en, ru = self.explain_both(row([sample(error='TLS_CERT_INVALID', error_stage='tls')]))
        self.assertIsNone(result['action'])
        self.assertNotIn('Disable TLS', en)
        self.assertNotIn('Отключайте проверку TLS', ru)

    def test_comparison_beyond_display_limit_preserves_global_limit(self):
        saved = row([sample(ok=True, status=200, attempt=i) for i in range(1, 34)], is_working=True)
        saved['samples'][-1] = sample(proxy_status=407, attempt=33)
        original = cev._trace_attempts

        def checked(*args):
            self.assertEqual(ce.MAX_ATTEMPTS_SHOWN, 32)
            return original(*args)

        with patch.object(cev, '_trace_attempts', checked):
            result = ce.compare(saved, saved, attempt=33, include_evidence=True)
        pair, = result['evidence_comparison']['stage_trace']['pairs']
        self.assertEqual((pair['before_index'], pair['response_origin_before']), (33, 'proxy'))
        self.assertEqual(ce.explain(saved)['attempts_shown'], 32)

    def test_compare_evidence_and_cli_integration(self):
        before = row(
            [sample(proxy_status=407, error='HTTP_407', error_stage='auth', error_code='AUTH_FAILED', ms=120.0)],
            anonymity={'level': 'transparent', 'signals': ['real_ip'], 'exit_ip': '198.51.100.42', 'confirmed': True},
        )
        after = row(
            [sample(ok=True, status=200, ms=80.0, bytes=32, outcome='passed', reference='matched')],
            is_working=True,
            evidence='transfer_ok',
            anonymity={'level': 'elite', 'signals': [], 'exit_ip': '203.0.113.88', 'confirmed': True},
        )
        for lang in ('ru', 'en'):
            cmp_res = ce.compare(copy.deepcopy(before), copy.deepcopy(after), lang=lang, include_evidence=True)
            txt = ce.render_comparison(cmp_res, lang)
            self.assert_safe_output(cmp_res, txt)
            evc = cmp_res['evidence_comparison']
            self.assertEqual(evc['schema'], cev.COMPARE_SCHEMA)
            self.assertTrue(evc['anonymity']['level_changed'])
            self.assertEqual(evc['anonymity']['signals_removed'], ['real_ip'])
            self.assertTrue(evc['failure_separation']['layer_changed'])
            self.assertIn('no_reference_integrity', evc['missing_evidence']['resolved'])

        with tempfile.TemporaryDirectory() as folder:
            f1 = Path(folder) / 'before.json'
            f2 = Path(folder) / 'after.json'
            f1.write_text(json.dumps(before), encoding='utf-8')
            f2.write_text(json.dumps(after), encoding='utf-8')

            # explain-check via __main__.main in-process
            out = io.StringIO()
            with patch('sys.stdout', out):
                code = cli_main.main(['explain-check', str(f1), '--evidence', '--json', '--lang', 'ru'])
            self.assertEqual(code, 0)
            parsed = json.loads(out.getvalue())
            self.assertEqual(parsed['evidence_report']['anonymity']['level'], 'transparent')
            self.assert_safe_output(parsed)

            # explain-check --compare --evidence via subprocess
            proc = subprocess.run(
                [sys.executable, '-m', 'proxy_workbench', 'explain-check', str(f1),
                 '--compare', str(f2), '--evidence', '--lang', 'en'],
                cwd=ROOT, capture_output=True, text=True, encoding='utf-8', timeout=30,
            )
            self.assertEqual((proc.returncode, proc.stderr), (0, ''))
            self.assertIn('Evidence and anonymity comparison', proc.stdout)
            self.assert_safe_output({}, proc.stdout)

            # Stdin + error exit code 2 stays consistent
            bad_proc = subprocess.run(
                [sys.executable, '-m', 'proxy_workbench.check_explanation', '-', '--evidence', '--json', '--lang', 'en'],
                input='{"hello": "fixture-pass"}', cwd=ROOT, capture_output=True, text=True, encoding='utf-8', timeout=30,
            )
            self.assertEqual(bad_proc.returncode, 2)
            self.assertEqual(json.loads(bad_proc.stdout)['error'], 'unsupported_format')

    def test_synthetic_calibration_module_and_cli(self):
        for lang in ('ru', 'en'):
            cal = cev.calibrate(lang=lang)
            text = cev.render_calibration(cal, lang=lang)
            self.assertTrue(cal['synthetic'])
            self.assertFalse(cal['real_check'])
            self.assertFalse(cal['network_used'])
            self.assertTrue(cal['all_passed'], cal)
            self.assertEqual(cal['schema'], cev.CALIBRATION_SCHEMA)
            self.assert_safe_output(cal, text)

        proc = subprocess.run(
            [sys.executable, '-m', 'proxy_workbench.check_evidence', '--json', '--lang', 'ru'],
            cwd=ROOT, capture_output=True, text=True, encoding='utf-8', timeout=30,
        )
        self.assertEqual((proc.returncode, proc.stderr), (0, ''))
        parsed = json.loads(proc.stdout)
        self.assertTrue(parsed['all_passed'])
        self.assert_safe_output(parsed)


if __name__ == '__main__':
    unittest.main()
