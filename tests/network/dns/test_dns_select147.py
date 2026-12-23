"""Fresh loopback DNS selection and private Workbench client export only."""
from contextlib import redirect_stdout
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench.network.dns import lab
from proxy_workbench.vpn.clients import devices as vpn_devices
from proxy_workbench.vpn import exits as vpn_exits
from tests.support.offline_guard import offline_network
from tests.network.dns.test_dns_lab import ROOT, RECORDS, SECRETS, case, cases


class ProfileSelection(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.addCleanup(guard.collect_children)
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.source = self.root / 'personal-device.yaml'
        self.copy = self.root / 'selected.yaml'
        self.cases = self.root / 'cases.json'
        self.cases.write_text(json.dumps(cases(case())))
        self.write_source()

    def write_source(self, credentials=False):
        auth = 'owner:fixture-secret@' if credentials else ''
        node = vpn_exits.parse_exit(f'https://{auth}proxy.example:8443', source=vpn_exits.Source.OWNER_APPROVED)
        policy = dict(schema=1, rules=[dict(match='service.example', action='allow')])
        self.source.write_bytes(vpn_devices.render_clash(
            [node], include_credentials=credentials, confirm=credentials, destination_policy=policy,
        ).to_bytes())
        self.source.chmod(0o600)

    def zone(self, **opts):
        zone = self.enterContext(lab.LoopbackZone(RECORDS, **opts))
        return f'{lab.HOST}:{zone.port}'

    def args(self, a, b, transport='udp', rounds=2):
        return ['servers', '--server', a, '--server', b, '--transport', transport,
                '--cases', str(self.cases), '--rounds', str(rounds), '--qps', '50',
                '--apply-to-clash', str(self.source), str(self.copy), '--confirm-owner']

    def invoke(self, args, code):
        with redirect_stdout(io.StringIO()) as out:
            self.assertEqual(lab.main(args), code)
        self.check_private(out.getvalue().encode())
        return json.loads(out.getvalue())

    def check_private(self, raw):
        for value in (*SECRETS, b'proxy.example', b'fixture-secret', str(self.root).encode()):
            self.assertNotIn(value, raw)

    def test_cli_writes_second_server_and_keeps_restricted_profile(self):
        slow = self.zone(faults={'a.lab.test': {'delay'}}, delay=0.08)
        fast = self.zone()
        original = self.source.read_bytes()
        result = subprocess.run(
            [sys.executable, '-B', '-m', 'proxy_workbench', 'dns-lab', *self.args(slow, fast)],
            capture_output=True, timeout=15, cwd=ROOT,
        )
        self.assertEqual((result.returncode, result.stderr), (0, b''))
        self.check_private(result.stdout)
        report = json.loads(result.stdout)
        self.assertEqual(report['selection']['best_server'], 'server_2')
        self.assertEqual(report['profile'], dict(status='written', server='server_2', transport='udp'))
        self.assertEqual(self.source.read_bytes(), original)
        if os.name == 'posix':
            self.assertEqual(self.copy.stat().st_mode & 0o777, 0o600)
        profile = json.loads(self.copy.read_bytes())
        dns = profile.pop('dns')
        self.assertEqual(profile, json.loads(original))
        self.assertEqual(profile['rules'], ['NETWORK,UDP,REJECT', 'DOMAIN,service.example,Personal', 'MATCH,REJECT'])
        self.assertEqual(dns, {
            'enable': True, 'ipv6': False, 'enhanced-mode': 'normal',
            'use-hosts': False, 'use-system-hosts': False,
            'nameserver': ['udp://' + fast], 'proxy-server-nameserver': ['udp://' + fast],
            'default-nameserver': ['udp://' + fast], 'fallback': [],
        })

    def test_only_eligible_server_tcp_and_separate_credential_consent(self):
        self.write_source(credentials=True)
        good = self.zone()
        args = self.args(good, self.zone(faults={'a.lab.test': {'servfail'}}), transport='tcp')
        self.assertEqual(self.invoke(args, 2)['reason'], 'credentials_confirmation_required')
        self.assertFalse(self.copy.exists())
        report = self.invoke(args + ['--confirm-credentials'], 1)
        self.assertEqual(report['verdict'], 'fail')
        self.assertEqual(report['profile'], dict(status='written', server='server_1', transport='tcp'))
        profile = json.loads(self.copy.read_bytes())
        self.assertEqual(profile['proxies'][0]['password'], 'fixture-secret')
        self.assertEqual(profile['dns']['nameserver'], ['tcp://' + good])

    def test_no_export_for_tie_insufficient_data_or_no_winner(self):
        first, second = self.zone(), self.zone()
        bad = self.zone(faults={'a.lab.test': {'servfail'}})
        bad2 = self.zone(faults={'a.lab.test': {'servfail'}})
        retry = self.zone(faults={'a.lab.test': {'tc_udp'}})
        with patch.object(lab.time, 'perf_counter', return_value=0):
            for args, reason in (
                (self.args(first, second), 'tie'),
                (self.args(first, second, rounds=1), 'insufficient_data'),
                (self.args(first, bad, rounds=1), 'insufficient_data'),
                (self.args(bad, bad2), 'no_eligible_server'),
                (self.args(bad, retry, transport='auto'), 'mixed_transport'),
            ):
                with self.subTest(reason=reason):
                    report = self.invoke(args, 1)
                    self.assertEqual(report['profile'], dict(status='refused', reason=reason))
                    self.assertFalse(self.copy.exists())

    def test_missing_approval_external_input_or_unsafe_profile_refused_before_measurement(self):
        args = self.args('127.0.0.1:5353', '127.0.0.1:5354')
        with patch.object(lab, 'compare_servers', side_effect=AssertionError):
            for command in [args[:-1], args + ['--output', str(self.copy)],
                            self.args('192.0.2.1:53', '127.0.0.1:5353'),
                            self.args('127.0.0.1:5353', '127.0.0.1:5354', transport='doh')]:
                self.assertEqual(self.invoke(command, 2)['verdict'], 'invalid_input')
            self.copy.write_bytes(b'keep')
            self.assertEqual(self.invoke(args, 2)['reason'], 'output_exists')
            self.assertEqual(self.copy.read_bytes(), b'keep')
            original = json.loads(self.source.read_bytes())
            for override in ({'dns': {'enable': False}}, {'rules': ['NETWORK,UDP,REJECT', 'MATCH,DIRECT']}):
                self.source.write_text(json.dumps({**original, **override}))
                self.assertEqual(self.invoke(args, 2)['reason'], 'invalid_profile')

    def test_fixed_path_and_missing_ca_reject_none_without_type_error(self):
        from proxy_workbench.network.dns import lab_profile as dns_lab_profile, lab_windows as dns_lab_windows

        for bad in (None, b'ca.pem', 123, ''):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                dns_lab_windows.fixed_path(bad)
        with self.assertRaises(lab.LabInputError):
            dns_lab_profile._pin(None)
        with patch.object(lab, 'compare_servers', side_effect=AssertionError):
            report = self.invoke(self.args('127.0.0.1:5353', '127.0.0.1:5354', transport='doh'), 2)
        self.assertEqual((report['verdict'], report['reason']), ('invalid_input', 'invalid_ca'))
        self.assertFalse(self.copy.exists())

    def test_auto_report_is_separate_and_an_ipv4_answer_is_required(self):
        bad = self.zone(faults={'a.lab.test': {'servfail'}})
        good = self.zone()
        args = self.args(bad, good, transport='auto')
        self.cases.write_text(json.dumps(cases(case(qtype='AAAA', addresses=[]))))
        report = self.invoke(args, 1)
        self.assertEqual(report['selection']['best_server'], 'server_2')
        self.assertEqual(report['profile'], dict(status='refused', reason='insufficient_data'))
        self.assertFalse(self.copy.exists())

        self.cases.write_text(json.dumps(cases(case())))
        saved = self.root / 'report.json'
        with redirect_stdout(io.StringIO()) as out:
            self.assertEqual(lab.main(args + ['--output', str(saved)]), 1)
        self.assertEqual(out.getvalue(), '')
        self.check_private(saved.read_bytes())
        self.assertEqual(json.loads(saved.read_bytes())['profile'],
                         dict(status='written', server='server_2', transport='udp'))
        self.assertEqual(json.loads(self.copy.read_bytes())['dns']['nameserver'], ['udp://' + good])

    def test_partial_save_preserves_the_receipt(self):
        args = self.args(self.zone(), self.zone(faults={'a.lab.test': {'servfail'}}))
        with patch.object(lab, 'write_report_file', side_effect=FileExistsError):
            receipt = self.invoke(args + ['--output', str(self.root / 'report.json')], 2)
        self.assertEqual(receipt['reason'], 'output_exists')
        self.assertEqual(receipt['profile']['status'], 'written')
        self.assertTrue(self.copy.is_file())
