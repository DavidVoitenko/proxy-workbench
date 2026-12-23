"""Offline VPN diagnostics over synthetic installations, selections and snapshots."""
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from proxy_workbench.vpn import distribution as dist, readiness as ready
from proxy_workbench.vpn.exits import Source, parse_exit
from tests.support.offline_guard import offline_network
from tests.vpn.test_vpn_conflicts import LINUX_CLEAN, LINUX_CONFLICT, envelope, linux
from tests.vpn.test_vpn_distribution import BODY, UNIX, sha
from tests.vpn.test_vpn_leaks import paired


def encoded(document):
    return json.dumps(document).encode()


def routes(text=LINUX_CLEAN):
    return encoded(envelope(linux(text), system_proxy={'format': 'none'},
                            plan={'full_tunnel': True, 'ipv6': 'tunnel', 'prefixes': ['10.66.0.0/24'],
                                  'ports': {'port': 0, 'api_port': 8765, 'gateway_port': 8899}}))


class ReadinessTests(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.addCleanup(guard.collect_children)
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.data = self.home / 'PRIVATE-data'
        self.owned = parse_exit('https://PRIVATE-user:PRIVATE-password@PRIVATE-host.invalid:8443',
                                source=Source.OWNER_APPROVED)

    def verify(self, report):
        self.assertIs(report['can_enable_tunnel'], False)
        for key in ('helper', 'tun', 'firewall', 'dns', 'ipv6', 'datagrams', 'recovery'):
            self.assertEqual(report['checks'][key]['state'], 'failed')
        for marker in ('PRIVATE', str(self.home), self.owned.id, 'wg-private', 'lan-private',
                       '2001:', '192.0.', '203.0.', '198.51.', 'fe80:', sha(BODY)):
            self.assertNotIn(marker, json.dumps(report))
        return report['checks']

    def cli(self, *args, code=0):
        result = subprocess.run([sys.executable, '-B', '-m', 'proxy_workbench.vpn_readiness',
                                 '--data', str(self.data), *map(str, args)],
                                capture_output=True, timeout=15, cwd=Path(__file__).resolve().parents[2])
        self.assertEqual(result.returncode, code)
        self.assertEqual(result.stderr, b'')
        report = json.loads(result.stdout)
        self.verify(report)
        return report

    def test_cli_rechecks_both_exports_without_approving_or_creating_data(self):
        leaks = self.home / 'PRIVATE-observations'
        conflicts = self.home / 'PRIVATE-interfaces'
        leaks.write_bytes(encoded(paired()))
        conflicts.write_bytes(routes())
        report = self.cli('--leaks', leaks, '--conflicts', conflicts)
        checks = report['checks']
        self.assertEqual(checks['core']['state'], 'failed')
        self.assertEqual(checks['exits']['state'], 'unknown')
        self.assertFalse(report['can_check_config'])
        self.assertTrue(report['leak_evidence_complete'])
        self.assertEqual(checks['leaks']['state'], 'passed')
        self.assertEqual(checks['conflicts']['state'], 'passed')
        self.assertFalse(self.data.exists())

    @unittest.skipUnless(os.name == 'posix' and hasattr(os, 'O_NOFOLLOW'), 'POSIX config checker')
    def test_pinned_binary_allows_config_attempt_only_and_tamper_is_detected(self):
        # Synthetic pin and bytes, never execute anything or open a socket.
        version = 'v1.0.0'
        archive = f'mihomo-{UNIX}-{version}.gz'
        pin = dict(archive=archive, archive_size=1, archive_sha256='0'*64, member=None,
                   size=len(BODY), sha256=sha(BODY))
        manifest = self.home / 'PRIVATE-manifest'
        manifest.write_bytes(encoded(dict(version=version, targets={UNIX: pin})))
        root = self.data / 'vpn-core'
        self.data.mkdir(mode=0o700)
        root.mkdir(mode=0o700)
        active = root / 'active.json'
        active.write_bytes(encoded(dict(platform=UNIX, version=version, previous=None)))
        active.chmod(0o600)
        binary = root / archive[:-3]
        binary.write_bytes(BODY)
        binary.chmod(0o500)
        self.enterContext(patch.object(dist, '_target', return_value=UNIX))
        self.enterContext(patch.object(dist, '_MANIFEST', manifest))
        self.enterContext(patch.object(socket, 'socket', side_effect=AssertionError('network')))
        self.enterContext(patch.object(subprocess, 'Popen', side_effect=AssertionError('process')))
        args = dict(exits=[self.owned], leaks=encoded(paired()), conflicts=routes())
        report = ready.assess(self.data, **args)
        checks = self.verify(report)
        self.assertTrue(report['can_check_config'])
        self.assertTrue(report['leak_evidence_complete'])
        self.assertEqual(checks['core']['code'], 'pinned_binary_verified')
        self.assertEqual(checks['exits']['count'], 1)
        binary.chmod(0o600)
        binary.write_bytes(b'X' * len(BODY))
        binary.chmod(0o500)
        report = ready.assess(self.data, **args)
        self.assertFalse(report['can_check_config'])
        self.assertEqual(self.verify(report)['core']['code'], 'binary_mismatch')
        self.assertTrue(report['leak_evidence_complete'])

    def test_no_imported_public_row_or_duplicate_can_grant_config_readiness(self):
        imported = parse_exit('http://PRIVATE-host.invalid:8080', source=Source.IMPORT)
        self.enterContext(patch.object(dist, 'status', return_value=dict(ok=True, code='ok')))
        self.enterContext(patch.object(ready, 'os', SimpleNamespace(name='posix', O_NOFOLLOW=1)))
        for exits, code in ((None, 'selection_not_supplied'), ([], 'selection_size'),
                            ([self.owned] * 31, 'selection_size'), ([self.owned] * 2, 'duplicate_exit'),
                            ([self.owned.public()], 'unapproved_exit'), ([self.owned, imported], 'unapproved_exit'),
                            ({'confirm': True}, 'invalid_selection')):
            with self.subTest(code=code):
                report = ready.assess(self.data, exits=exits)
                self.assertFalse(report['can_check_config'])
                self.assertEqual(self.verify(report)['exits']['code'], code)
        report = ready.assess(self.data, exits=[self.owned])
        checks = self.verify(report)
        self.assertTrue(report['can_check_config'])
        self.assertEqual(checks['leaks']['state'], 'unknown')
        self.assertEqual(checks['conflicts']['state'], 'unknown')
        self.assertFalse(report['leak_evidence_complete'])
        with patch.object(ready, 'os', SimpleNamespace(name='unsupported')):
            report = ready.assess(self.data, exits=[self.owned])
            self.assertFalse(report['can_check_config'])
            self.assertEqual(self.verify(report)['checker']['code'], 'check_unavailable')

    def test_leak_signal_and_coverage_are_independent_of_checker_and_conflicts(self):
        observations = paired()
        observations['after']['dns'].append('192.0.2.53')
        with patch.object(dist, 'status', side_effect=OSError('PRIVATE-error')):
            report = ready.assess(self.data, leaks=encoded(observations), conflicts=routes(LINUX_CONFLICT))
        checks = self.verify(report)
        self.assertTrue(report['leak_evidence_complete'])
        self.assertEqual(checks['core']['state'], 'unknown')
        self.assertEqual(checks['leaks']['code'], 'leak_signal')
        self.assertEqual(checks['leaks']['channels']['dns']['state'], 'failed')
        self.assertEqual(checks['conflicts']['code'], 'conflict_signal')
        self.assertIn('ipv4_split_default', [item['code'] for item in checks['conflicts']['findings']])
        del observations['before']['dns']
        report = ready.assess(self.data, leaks=encoded(observations))
        self.assertEqual(self.verify(report)['leaks']['code'], 'leak_signal')
        self.assertFalse(report['leak_evidence_complete'])
        observations = paired()
        observations['before']['ipv6'] = 'unavailable'
        report = ready.assess(self.data, leaks=encoded(observations), conflicts=LINUX_CLEAN.encode())
        self.assertFalse(report['leak_evidence_complete'])
        checks = self.verify(report)
        self.assertEqual(checks['leaks']['channels']['ipv6']['code'], 'ipv6_unavailable')
        self.assertEqual(checks['conflicts']['state'], 'unknown')

    def test_rejects_self_reported_success_and_untrusted_nested_types(self):
        forged = encoded(dict(version=1, can_enable_tunnel=True, helper=True, firewall=True,
                              verdict='no_leak_observed', complete=True, path='PRIVATE-secret'))
        report = ready.assess(self.data, leaks=forged, conflicts=forged)
        checks = self.verify(report)
        self.assertFalse(report['leak_evidence_complete'])
        for name in ('leaks', 'conflicts'):
            self.assertEqual(checks[name]['code'], 'invalid_input')
        malformed = encoded(envelope({'format': ['PRIVATE']}))
        report = ready.assess(self.data, conflicts=malformed, leaks=encoded(paired()))
        self.assertEqual(self.verify(report)['conflicts']['state'], 'failed')
        self.assertTrue(report['leak_evidence_complete'])

    def test_cli_refuses_capability_flags_without_echoing_arguments(self):
        result = subprocess.run([sys.executable, '-B', '-m', 'proxy_workbench.vpn_readiness',
                                 '--data', str(self.data), '--enable-tunnel', 'PRIVATE-secret'],
                                capture_output=True, timeout=15, cwd=Path(__file__).resolve().parents[2])
        self.assertEqual(result.returncode, 2)
        self.assertEqual(result.stdout, b'')
        self.assertEqual(json.loads(result.stderr), {'code': 'invalid_arguments', 'can_enable_tunnel': False})

    def test_core_errors_or_inconsistent_status_do_not_hide_an_independent_signal(self):
        for status in (None, {'ok': False, 'code': 'PRIVATE-error'}, {'ok': 1, 'code': 'ok'},
                       {'ok': True, 'code': 'binary_mismatch'}, {'ok': False, 'code': []}):
            with patch.object(dist, 'status', return_value=status):
                report = ready.assess(self.data, exits=[self.owned], conflicts=routes(LINUX_CONFLICT))
            checks = self.verify(report)
            self.assertFalse(report['can_check_config'])
            self.assertEqual(checks['core']['state'], 'unknown')
            self.assertEqual(checks['conflicts']['code'], 'conflict_signal')

    def test_cli_unreadable_export_does_not_hide_other_findings(self):
        conflicts = self.home / 'PRIVATE-conflicts'
        conflicts.write_bytes(routes(LINUX_CONFLICT))
        report = self.cli('--leaks', self.home / 'PRIVATE-missing', '--conflicts', conflicts, code=3)
        self.assertEqual(report['checks']['leaks']['reason'], 'file_missing')
        self.assertEqual(report['checks']['conflicts']['code'], 'conflict_signal')
        self.assertFalse(report['leak_evidence_complete'])
