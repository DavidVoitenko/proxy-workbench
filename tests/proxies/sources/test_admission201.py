"""Screening through the ordinary CLI, using synthetic saved captures only."""
from contextlib import redirect_stderr, redirect_stdout
import base64
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench import __main__
from proxy_workbench.proxies.sources import domain_blocklist
from tests.support.offline_guard import offline_network


NOW = 1_798_000_000
TARGET = 'https://api.example.test'
IP = '93.184.216.34'
OTHER = '93.184.216.35'
ID = 'a' * 64
NETWORK = 'e' * 64


def encoded(value):
    return base64.b64encode(value).decode()


def capture(data):
    return dict(body=encoded(data), certificate=encoded(b'PRIVATE DER'), spki=encoded(b'PRIVATE SPKI'),
                headers=encoded(b'Content-Type: application/octet-stream'), dns=[IP, OTHER])


def attempts():
    return [dict(at=NOW - 86400 + n * 4320, probe_id=f'{n:064x}', page=0, file=1,
                 echo=json.dumps(dict(origin=IP))) for n in range(21)]


class Admission(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.enterContext(patch('proxy_workbench.vpn.admission.time.time', return_value=NOW))
        self.base = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.policy = self.base / 'ci.json'
        self.reference = self.base / 'reference.json'
        self.measurements = self.base / 'PRIVATE-owner_approved.json'
        self.policy.write_text(json.dumps(dict(
            schema=1, app='ci-build', exit_ids=[ID, 'b' * 64],
            rules=[dict(match='*.example.test', action='allow'), dict(match='accounts.google.com', action='allow')],
            sensitive_domains=dict(finance=['bank.example.test']))))
        page, file = capture(b'PRIVATE page'), capture(b'\x00' * 65537)
        self.ref = dict(schema=1, network_id=NETWORK, page=page, file=file, own_ips=[OTHER],
                        screening=dict(at=NOW, checked=[IP], hosting=[IP], xbl=[], sbl=[], firehol1=[]))
        self.data = dict(schema=1, network_id=NETWORK, captures=[dict(page, dns=[OTHER, IP]), file],
                         exits=[dict(exit_id=ID, attempts=attempts())])
        self.rows = self.data['exits'][0]['attempts']

    def run_cli(self, target=TARGET, *flags, error=None, app='ci-build', raw=None):
        self.reference.write_text(json.dumps(self.ref))
        self.measurements.write_text(raw if raw is not None else json.dumps(self.data))
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = __main__.main(['vpn-policy', 'admission', target, '--file', str(self.policy), '--app', app,
                                  '--reference', str(self.reference), '--measurements', str(self.measurements), *flags])
        self.assertEqual(code, 2 if error else 0, err.getvalue())
        self.assertFalse(out.getvalue() if error else err.getvalue())
        body = err.getvalue() if error else out.getvalue()
        for value in ('PRIVATE', IP, OTHER, 'example.test', ID, NETWORK, 'ci-build', encoded(b'PRIVATE page')):
            self.assertNotIn(value, body)
        report = json.loads(body)
        if error:
            self.assertEqual(report, {'error': error})
            return
        self.assertTrue(report['simulation'])
        self.assertEqual(report['action'], 'block')
        for row in report['exits']:
            self.assertEqual(set(row['classes']), {'own', 'untrusted', 'verified'})
            for key, result in row['classes'].items():
                self.assertEqual(result['action'], 'block')
                self.assertEqual(result['next_check'], 'blocked' if result['reasons'] else 'review')
                if key != 'own':
                    self.assertIn('unapproved_exit', result['route_reasons'])
        return report['exits']

    def test_batch_old_tampering_survives_later_matches_and_partial_capture(self):
        self.data['captures'].append(dict(capture(b'changed'), certificate=encoded(b'replaced'),
                                          spki=encoded(b'different'), dns=[IP], headers=encoded(b'altered')))
        self.data['captures'].append(dict(capture(b'changed'), certificate=encoded(b'bad'), body=None))
        bad = attempts()
        bad.insert(0, dict(bad[0], probe_id='9' * 64, at=NOW - 100000, page=2, file=3))
        self.data['exits'].append(dict(exit_id='b' * 64, attempts=bad[::-1]))
        clean, changed = self.run_cli()
        self.assertEqual((clean['number'], clean['matches_24h'], clean['checks_24h']), (1, 21, 21))
        self.assertFalse(clean['excluded'])
        for entry in clean['classes'].values():
            self.assertEqual(entry['next_check'], 'review')
        self.assertIn('verified_tls_or_reality_required', clean['classes']['verified']['route_reasons'])
        self.assertTrue(changed['excluded'])
        self.assertEqual((changed['number'], changed['matches_24h'], changed['checks']), (2, 21, 22))
        for entry in changed['classes'].values():
            self.assertEqual(set(entry['reasons']), {'page_body_changed', 'page_dns_changed', 'page_headers_changed',
                                                    'page_spki_changed', 'page_certificate_changed',
                                                    'file_certificate_changed'})

    def test_health_boundaries_and_empty_history(self):
        self.rows[0]['at'] -= 1
        self.rows[1]['page'] = self.rows[2]['file'] = None
        row = self.run_cli()[0]
        self.assertEqual((row['checks_24h'], row['matches_24h']), (20, 18))
        self.assertEqual(row['classes']['untrusted']['next_check'], 'review')
        self.rows[3]['page'] = None
        self.rows[-1]['at'] -= 900
        row = self.run_cli()[0]
        self.assertFalse(row['excluded'])
        self.assertIn('stale_canary', row['classes']['own']['reasons'])
        self.assertIn('success_90_required', row['classes']['verified']['reasons'])
        self.rows[:] = attempts()[-1:]
        row = self.run_cli()[0]
        self.assertIn('independent_matches_required', row['classes']['own']['reasons'])
        self.assertIn('checks_20_required', row['classes']['untrusted']['reasons'])
        self.assertIn('observation_24h_required', row['classes']['verified']['reasons'])
        self.rows.clear()
        self.assertIn('measurements_required', self.run_cli()[0]['classes']['own']['reasons'])

    def test_target_and_independent_local_screening(self):
        for target in ('https://bank.example.test', 'https://accounts.google.com'):
            rows = self.run_cli(target)[0]['classes']
            self.assertIn('sensitive_profile_required', rows['own']['route_reasons'])
            for name in ('untrusted', 'verified'):
                self.assertIn('sensitive_owner_only', rows[name]['reasons'])
        for target, reason in [('http://api.example.test:443', 'cleartext_http'),
                               ('api.example.test:53', 'plaintext_dns_forbidden')]:
            self.assertIn(reason, self.run_cli(target)[0]['classes']['untrusted']['reasons'])
        blocklist = self.base / 'filter.json'
        blocklist.write_text(json.dumps(domain_blocklist.Blocklist(['api.example.test'], []).document()))
        for target, flags, reason in [(TARGET, ['--transport', 'quic'], 'unsupported_transport'),
                                      (TARGET, ['--blocklist', str(blocklist)], 'domain_blocked'),
                                      ('other.test', [], 'default_block')]:
            for row in self.run_cli(target, *flags)[0]['classes'].values():
                self.assertIn(reason, row['reasons'])
        self.assertIn('wrong_application', self.run_cli(app='other')[0]['classes']['own']['reasons'])
        self.rows[-1]['echo'] = json.dumps(dict(origin=IP, Via='proxy'))
        self.ref['screening'].update(hosting=[], xbl=[IP], sbl=[IP], firehol1=[IP])
        rows = self.run_cli()[0]['classes']
        self.assertEqual(rows['own']['next_check'], 'review')
        for name in ('verified', 'untrusted'):
            self.assertEqual(set(rows[name]['reasons']), {'elite_required', 'hosting_required', 'xbl_listed',
                                                        'sbl_listed', 'firehol1_listed'})
        self.ref['screening']['at'] -= 86400
        self.assertIn('fresh_screening_required', self.run_cli()[0]['classes']['verified']['reasons'])

    def test_replays_bad_captures_and_claims_are_refused(self):
        for changes in (dict(at=NOW+1), dict(at=self.rows[0]['at']), dict(probe_id=self.rows[0]['probe_id']),
                        dict(page=True), dict(file=-1), dict(trust='own'), dict(passed=True)):
            self.rows[-1] = dict(attempts()[-1], **changes)
            self.run_cli(error='invalid_measurements')
        self.rows[-1] = attempts()[-1]
        self.run_cli(TARGET, '--app', 'other', error='invalid_arguments')
        self.run_cli(raw='{"schema":1,' + json.dumps(self.data)[1:], error='invalid_measurements')
        self.data['network_id'] = 'f' * 64
        self.run_cli(error='network_mismatch')
        self.data['network_id'] = NETWORK
        self.data['captures'][0]['body'] = 'not Base64'
        self.run_cli(error='invalid_measurements')
        self.ref['page']['certificate'] = None
        self.run_cli(error='invalid_reference')
