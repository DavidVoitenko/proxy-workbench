"""Offline handshake interpretation and terminal/print privacy boundary."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from proxy_workbench.reports import check_explanation as ce
from tests.support.offline_guard import offline_network
from tests.reports.test_check_explanation import ROOT, SECRETS, row, sample
from tests.reports.test_check_explanation_compare import plan


SOCKS = 'socks5h://fixture-user:fixture-pass@203.0.113.7:1080'
PRIVATE = (*SECRETS, 'raw-auth-packet', 'some-secret-value', 'sensitive-path', '<script>', '0xCA')


class HandshakeEvidence(unittest.TestCase):
    def setUp(self):
        requests = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, requests, [])
        self.addCleanup(requests.collect_children)

    def private(self, text):
        for secret in PRIVATE:
            self.assertNotIn(secret, text)

    def info(self, saved, **options):
        body = ce.explain(saved, lang='en', include_evidence=True, **options)
        self.private(ce.render(body) + json.dumps(body))
        trace, = body['evidence_report']['stage_trace']['attempts']
        return trace['handshake']

    def test_gateway_rep_exact_codes_only(self):
        for rep in range(1, 9):
            saved = row([sample(error_code=f'SOCKS5_REJECTED_{rep}', error_stage='handshake')], proxy=SOCKS)
            info = self.info(saved)
            self.assertEqual((info['step'], info['reply_byte']), ('connect_reply', rep))
            self.assertIn(f'REP=0x{rep:02X}', info['explanation'])
            self.assertNotIn('REP', info['unrecorded_fields'])
            self.assertIsNone(info['proxy_status'])
        for code in ('SOCKS5_REJECTED_05', 'SOCKS5_REJECTED_0', 'SOCKS5_REJECTED_255',
                     'SOCKS5_REJECTED_5 some-secret-value', 'SOCKS5_AUTH', 'SOCKS5_BAD_REPLY'):
            info = self.info(row([sample(error=code, reply_byte=5, detail='SOCKS5_REJECTED_5')], proxy=SOCKS))
            self.assertIsNone(info['reply_byte'])
            self.assertIn('REP', info['unrecorded_fields'])

    def test_auth_failure_and_tunnel_success_do_not_imply_reply_bytes(self):
        saved = row([sample(outcome='proxy_auth', error='ProxyError', error_code='AUTH_FAILED', error_stage='auth'),
                     sample(ok=True, status=200, attempt=2)], proxy=SOCKS)
        auth = self.info(saved, attempt=1)
        self.assertEqual(auth['step'], 'authentication')
        self.assertIsNone(auth['reply_byte'])
        self.assertIn('STATUS', auth['unrecorded_fields'])
        accepted = self.info(saved, attempt=2)
        self.assertEqual(accepted['provenance'], 'protocol_order')
        self.assertIsNone(accepted['reply_byte'])
        self.assertNotIn('0x', json.dumps(accepted))
        self.assertEqual(self.info(row([sample(error='DNS_ERROR')], proxy=SOCKS))['step'], 'not_reached')

    def test_http_status_is_never_a_socks_byte_or_substitute_for_connect(self):
        info = self.info(row([sample(proxy_status=407, error='HTTP_407')]))
        self.assertEqual((info['proxy_status'], info['reply_byte']), (407, None))
        info = self.info(row([sample(status=503, error='HTTP_503')]))
        self.assertEqual((info['step'], info['proxy_status']), ('tunnel_inferred', None))
        info = self.info(row([sample(proxy_status=200, status=503, error='HTTP_503')]))
        self.assertEqual(info['proxy_status'], 200)
        self.assertIsNone(self.info(row([sample(ok=True, status=200)], urls=('http://example.test',))))
        tls = self.info(row([sample(error='TLS_ERROR')], proxy='https://example.test'))
        self.assertEqual(tls['step'], 'unknown')

    def test_conflicts_and_pooled_retries_are_unverified(self):
        for fields in (dict(proxy_status=503), dict(status=200, error_code='SOCKS5_REJECTED_4'),
                       dict(error_code='SOCKS5_REJECTED_1', error='SOCKS5_REJECTED_2')):
            info = self.info(row([sample(**fields)], proxy=SOCKS))
            self.assertEqual((info['step'], info['reply_byte'], info['proxy_status']), ('unknown', None, None))
        target = dict(code='SOCKS5_REJECTED_5', stage='handshake')
        self.assertEqual(self.info(plan([target]))['reply_byte'], 5)
        self.assertIsNone(self.info(plan([dict(target, attempts=2)]))['reply_byte'])

    def test_real_json_and_html_commands_never_emit_packet_or_private_fields(self):
        saved = row([sample(error_code='SOCKS5_REJECTED_5', error_stage='handshake',
                            detail='raw-auth-packet', raw_reply='0xCA', headers={'Authorization': 'some-secret-value'},
                            payload='<script>')], proxy=SOCKS)
        with tempfile.TemporaryDirectory() as folder:
            dest = Path(folder) / 'sensitive-path.html'
            for args in (['--json'], ['--html', str(dest)]):
                run = subprocess.run([sys.executable, '-m', 'proxy_workbench', 'explain-check', '-',
                                      '--evidence', '--lang', 'ru', *args], input=json.dumps(saved),
                                     capture_output=True, text=True, encoding='utf-8', cwd=ROOT, timeout=30)
                self.assertEqual(run.returncode, 0, run.stderr)
                self.private(run.stdout + run.stderr)
                if args[0] == '--json':
                    evidence = json.loads(run.stdout)['evidence_report']
                    self.assertTrue(evidence['protocol_reference'][0]['reference_only'])
                    self.assertEqual(evidence['stage_trace']['attempts'][0]['handshake']['reply_byte'], 5)
                else:
                    doc = dest.read_text(encoding='utf-8')
                    self.private(doc)
                    self.assertIn('REP=0x05', doc)
                    self.assertIn('Справка по протоколу', doc)
                    self.assertIn('METHOD', doc)
