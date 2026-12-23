"""Offline regression cases for the boundary between CONNECT, TLS and the service."""
import io
import json
import unittest
from contextlib import redirect_stdout
from unittest.mock import patch

from proxy_workbench.reports import check_explanation as ce
from tests.support.offline_guard import offline_network
from tests.reports.test_check_explanation import SECRETS, row, sample


class CheckBoundaryTests(unittest.TestCase):
    def setUp(self):
        requests = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, requests, [])

    def trace(self, report):
        result = ce.explain(report, include_evidence=True, lang='en')
        evidence = result['evidence_report']
        trace = evidence['stage_trace']['attempts'][0]
        self.assertEqual(result['verdict'], 'undetermined')
        for secret in SECRETS:
            self.assertNotIn(secret, json.dumps(result) + ce.render(result))
        return result, trace, {s['stage']: s for s in trace['stages']}

    def test_explicit_connect_before_cert_failure_cli(self):
        report = row([sample(proxy_status=200, error_code='TLS_CERT_INVALID', error_stage='tls',
                             error='SSLCertVerificationError', detail='fixture-pass')])
        result, trace, stages = self.trace(report)
        self.assertEqual((result['kind'], trace['response_origin']), ('tls', 'no_response'))
        self.assertEqual(stages['handshake']['marks'], ['proxy_status'])
        self.assertEqual(stages['handshake']['provenance'], 'recorded_mark')
        self.assertEqual(stages['tls']['status'], 'failed')
        self.assertEqual(stages['response']['status'], 'not_reached')
        self.assertEqual(ce.attempt_summary(report, 1)['kind'], 'tls')
        out = io.StringIO()
        with patch('sys.stdin', io.TextIOWrapper(io.BytesIO(json.dumps(report).encode()))), redirect_stdout(out):
            self.assertEqual(ce.main(['-', '--evidence', '--lang', 'ru']), 0)
        self.assertIn('Прокси принял CONNECT', out.getvalue())
        self.assertNotIn('прокси отказал', out.getvalue().lower())
        for secret in SECRETS:
            self.assertNotIn(secret, out.getvalue())

    def test_tls_hop_is_inferred_only_when_unambiguous(self):
        failure = sample(error='SSLError', error_stage='tls', error_code='TLS_ERROR')
        direct = row([failure])
        result, _, stages = self.trace(direct)
        self.assertIn('Protocol order', result['reason'])
        self.assertEqual(stages['handshake']['provenance'], 'protocol_order')
        double = row([failure], proxy='https://203.0.113.7')
        result, _, stages = self.trace(double)
        self.assertIn('does not identify', result['reason'])
        self.assertEqual(stages['handshake']['status'], 'unknown')
        self.assertEqual(stages['handshake']['provenance'], 'unrecorded')
        plain = row([failure], proxy='https://203.0.113.7', urls=('http://example.test',))
        result, _, stages = self.trace(plain)
        self.assertIn('TLS to the HTTPS proxy', result['reason'])
        self.assertEqual(stages['handshake']['status'], 'not_reached')
        self.assertEqual(stages['tls']['status'], 'failed')

    def test_connect_and_site_have_independent_statuses(self):
        for status in (429, 503):
            with self.subTest(status=status):
                report = row([sample(proxy_status=200, status=status, error=f'HTTP_{status}')])
                result, trace, stages = self.trace(report)
                self.assertEqual((result['owner'], trace['failure_layer']), ('site', 'service'))
                self.assertEqual(stages['response']['status'], 'failed')
                self.assertEqual(stages['handshake']['status'], 'passed')
                refused = row([sample(proxy_status=status, outcome='proxy_rejected', error='ProxyError')])
                result, trace, stages = self.trace(refused)
                self.assertEqual((result['owner'], trace['failure_layer']), ('proxy', 'transport'))
                self.assertIn('CONNECT', result['reason'])
                self.assertEqual(stages['handshake']['status'], 'failed')
                self.assertEqual(stages['response']['status'], 'not_reached')

    def test_unsupported_or_conflicting_connect_cannot_establish_a_tunnel(self):
        for attempt in (sample(proxy_status=200), sample(proxy_status=200, error='DNS_ERROR'),
                        sample(proxy_status=200, outcome='proxy_rejected', error='TLS_ERROR'),
                        sample(proxy_status=503, status=200)):
            with self.subTest(attempt=attempt):
                result, trace, stages = self.trace(row([attempt]))
                self.assertEqual(trace['failure_layer'], 'undetermined')
                self.assertTrue(all(s['status'] == 'unknown' for s in stages.values()))
                self.assertIn('conflicting_attempt_markers',
                              {w['code'] for w in result['evidence_report']['missing_evidence']})

    def test_local_network_and_dns_do_not_condemn_proxy(self):
        for code, dns in (('DNS_TIMEOUT', 'failed'), ('DEVICE_DNS_FAILURE', 'failed'),
                          ('LOCAL_NETWORK_UNAVAILABLE', 'unknown'), ('DEVICE_NETWORK_DOWN', 'unknown')):
            with self.subTest(code=code):
                result, trace, stages = self.trace(row([sample(error_code=code)]))
                self.assertEqual((result['owner'], trace['failure_attribution']), ('network', 'local_network'))
                self.assertEqual(stages['dns']['status'], dns)
                self.assertEqual(stages['handshake']['status'], 'not_reached')
                if code == 'DNS_TIMEOUT':
                    self.assertIn('timed out', result['reason'])

    def test_row_only_dns_and_service_codes_do_not_invent_http_marks(self):
        for code, kind in (('DEVICE_DNS_FAILURE', 'dns'), ('TARGET_OUTAGE', 'target_unavailable'),
                           ('LOCAL_NETWORK_UNAVAILABLE', 'device_network')):
            result = ce.explain(row([], code=code), include_evidence=True, lang='en')
            self.assertEqual((result['kind'], result['code'], result['attempts_total']), (kind, code, 0))
            ev = result['evidence_report']
            self.assertEqual(ev['failure_separation']['decisive_response_origin'], 'no_response')
            if kind == 'dns':
                stages = ev['stage_trace']['stages_without_attempts']
                self.assertEqual((stages[0]['status'], stages[0]['marks']), ('failed', ['row_error']))
                self.assertEqual(stages[1]['status'], 'not_reached')
                self.assertEqual(ev['failure_separation']['decisive_attribution'], 'local_network')

    def test_intermittent_failure_does_not_prove_a_network_outage(self):
        report = row([sample(error='ReadTimeout', error_code='READ_TIMEOUT'),
                      sample(ok=True, status=200, attempt=2, outcome='passed')], is_working=True)
        result = ce.explain(report, include_evidence=True, lang='en')
        sep = result['evidence_report']['failure_separation']
        self.assertEqual((result['verdict'], sep['attempt_layers']['transport']), ('positive', 1))
        self.assertEqual(result['attempts'][0]['owner'], 'proxy_or_site')
        self.assertIn('no_network_control', {w['code'] for w in result['evidence_report']['missing_evidence']})
