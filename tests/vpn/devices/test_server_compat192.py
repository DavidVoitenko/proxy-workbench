"""Recheck all approved profiles against a reviewed snapshot through device-bundle."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench.vpn.devices import bundle_check as checker
from proxy_workbench.vpn import distribution as dist
from tests.support import offline_guard
from tests.vpn import test_bundle_compat168 as policy
from tests.vpn.devices import test_client_versions149 as fixture


class SnapshotCommands:
    cli = fixture.ClientVersions.cli
    requirements = policy.BundleMinimumTests.requirements

    def save(self, clash, sing, version):
        target = 'sing-box@' + version
        snapshot = self.requirements(mihomo='1.19.35', **{'sing-box': '1.11.0'})
        self.policy = Path(snapshot[-1])
        self.options = [*snapshot, '--check-client', 'clash', *clash, '--minimum-client', 'clash', '1.19.35',
                        '--check-client', target, *sing, '--minimum-client', target, '1.11.0',
                        '--confirm-client-check']
        export = ['--client', target, '--client', 'clash', '--with-manifest', *self.options]
        preview = self.cli(*export)
        self.assertEqual(preview['server_source'], 'snapshot')
        self.assertEqual([r['client_check']['compatibility'] for r in preview['clients']], ['compatible'] * 2)
        confirm = ['--confirm', preview['confirmation']]
        with patch.object(checker, '_isolation', return_value=['/missing/PRIVATE-isolator']):
            self.assertEqual(self.cli(*export, *confirm, error=True)['code'], 'client_unverified')
        self.assertFalse(self.output.exists())
        self.assertTrue(self.cli(*export, *confirm)['written'])
        saved = self.output / 'server.json'
        self.assertEqual(self.policy.read_bytes(), saved.read_bytes())
        manifest = self.output / 'bundle.json'
        self.assertEqual(preview['manifest_sha256'], hashlib.sha256(manifest.read_bytes()).hexdigest())
        self.assertEqual(json.loads(manifest.read_bytes())['server_source'], 'snapshot')
        self.base = ['device-bundle', '--recheck', str(self.output), '--manifest-sha256', preview['manifest_sha256'],
                     '--confirm-owner']


@unittest.skipUnless(sys.platform in ('darwin', 'linux'), 'POSIX bundle staging')
class SnapshotTests(SnapshotCommands, unittest.TestCase):
    pin = fixture.ClientVersions.pin

    def setUp(self):
        fixture.ClientVersions.setUp(self)
        self.enterContext(patch.object(checker, 'server_core', side_effect=AssertionError('unexpected probe')))
        self.save(self.pin()[-2:], self.pin('sing-box@1.14.0', name='sing')[-2:], '1.14.0')
        self.base.append('--confirm-credentials')

    def test_distinguish_rejected_and_unchecked_clients(self):
        options = self.options.copy()
        options[options.index('clash') + 2] = '0' * 64
        result = self.cli(*options, error=True)
        self.assertEqual(result['code'], 'client_unverified')
        clash, sing = (r['client_check'] for r in result['clients'])
        self.assertEqual((clash['status'], clash['compatibility']), ('wrong_hash', 'unverified'))
        self.assertEqual((sing['status'], sing['compatibility']), ('passed', 'compatible'))
        self.requirements(mihomo='1.19.35', **{'sing-box': '1.15.0'})
        table = self.cli(*options, '--table', error=True)
        self.assertIn('wrong_hash | unverified', table)
        self.assertIn('version_too_old | incompatible', table)
        self.assertEqual(self.cli(*options, error=True)['code'], 'client_incompatible')

    def test_config_rejection_and_checker_launch_failure_are_different(self):
        options = self.options.copy()
        pos = options.index('clash') + 1
        options[pos:pos + 2] = self.pin(name='reject', case='reject')[-2:]
        report = self.cli(*options, error=True)
        self.assertEqual(report['code'], 'client_incompatible')
        rejected = report['clients'][0]['client_check']
        self.assertEqual((rejected['status'], rejected['compatibility']), ('invalid_config', 'incompatible'))
        with patch.object(checker, '_isolation', return_value=['/missing/PRIVATE-isolator']):
            report = self.cli(*options, error=True)
        self.assertEqual(report['code'], 'client_unverified')
        self.assertEqual([r['client_check']['status'] for r in report['clients']], ['check_unavailable'] * 2)

    def test_changed_policy_invalidates_result_and_downgrade_never_reaches_a_client(self):
        check = checker.check

        def replace(*args, **kwargs):
            result = check(*args, **kwargs)
            self.policy.write_bytes(self.policy.read_bytes() + b'\n')
            return result

        with patch.object(checker, 'check', side_effect=replace):
            self.assertEqual(self.cli(*self.options, error=True)['code'], 'plan_changed')
        doc = json.loads(self.policy.read_bytes())
        self.policy.write_text(json.dumps(dict(doc, serverVersion='1.19.34')))
        with patch.object(subprocess, 'Popen', side_effect=AssertionError('unexpected launch')):
            self.assertEqual(self.cli(*self.options, error=True)['code'], 'server_downgrade')
            self.requirements(mihomo='1.19.35')
            self.assertEqual(self.cli(*self.options, error=True)['code'], 'invalid_server_requirements')


_ARCHIVE = 'PROXY_WORKBENCH_TEST_MIHOMO_ARCHIVE'
_SING = 'PROXY_WORKBENCH_TEST_SING_BOX'


@unittest.skipUnless(sys.platform in ('darwin', 'linux') and os.environ.get(_ARCHIVE) and os.environ.get(_SING),
                     'requires local Mihomo archive and pinned sing-box executable, SHA-256 and exact version')
class InstalledClients(SnapshotCommands, unittest.TestCase):
    def test_recheck_both_installed_clients_in_one_invocation(self):
        guard = self.enterContext(offline_guard.offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        source = self.home / 'PRIVATE-file'
        source.write_text('https://private-host.invalid:8443\nsocks5://other.invalid:1080\n')
        source.chmod(0o600)
        self.output = self.home / 'PRIVATE-bundle'
        self.base = ['device-bundle', '--input', str(source), '--input-format', 'links',
                     '--output', str(self.output), '--confirm-owner']
        directory = self.home / 'local'
        dist.install(directory, archive=Path(os.environ[_ARCHIVE]))
        binary, digest, _ = dist.resolve_pinned(directory)
        version = os.environ[_SING + '_VERSION']
        self.save([str(binary), digest], [os.environ[_SING], os.environ[_SING + '_SHA256']], version)
        source.unlink()
        doc = json.loads(self.policy.read_bytes())
        self.policy.write_text(json.dumps(dict(doc, serverVersion='1.19.36')))
        before = {p.name: p.stat().st_ctime_ns for p in self.output.iterdir()}
        report = self.cli(*self.options)
        self.assertFalse(report['written'])
        self.assertEqual(report['previous_server_source'], 'snapshot')
        self.assertEqual(report['server_source'], 'snapshot')
        self.assertEqual(report['server_version'], '1.19.36')
        self.assertEqual([(r['client_check']['program'], r['client_check']['installed_version'],
                           r['client_check']['status']) for r in report['clients']],
                         [('mihomo', '1.19.35', 'passed'), ('sing-box', version, 'passed')])
        self.assertEqual(before, {p.name: p.stat().st_ctime_ns for p in self.output.iterdir()})
