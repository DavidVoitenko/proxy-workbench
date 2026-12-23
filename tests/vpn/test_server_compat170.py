"""Generate and compare private server snapshots on the ordinary offline bundle CLI."""
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench.cli import completion
from proxy_workbench.vpn.devices import bundle as device_bundle, bundle_check as checker
from proxy_workbench.vpn import distribution as dist
from tests.support import offline_guard
from tests.vpn.devices import test_client_versions149 as fixture
from tests.vpn import test_vpn_distribution as storage


@unittest.skipUnless(sys.platform in ('darwin', 'linux'), 'POSIX bundle staging')
class ServerSnapshot(unittest.TestCase):
    pin = fixture.ClientVersions.pin
    cli = fixture.ClientVersions.cli
    release = storage.Distribution.release
    install = storage.Distribution.install

    def setUp(self):
        fixture.ClientVersions.setUp(self)
        self.data = self.home / 'PRIVATE-data'
        self.archive = self.home / 'PRIVATE-archive'
        self.manifest = self.home / 'PRIVATE-manifest'
        self.enterContext(patch.object(dist, '_MANIFEST', self.manifest))
        self.target = self.enterContext(patch.object(dist, '_target'))
        self.first = self.install_release('1.19.35')
        self.clients = [*self.pin(), '--confirm-client-check', '--minimum-client', 'clash', '1.19.35']
        self.server = ['--server-data', str(self.data), '--server-minimum', 'mihomo', '1.19.35']

    def install_release(self, version, *, banner=None, previous=None):
        stub = self.pin(name='server', banner=banner or 'Mihomo Meta v' + version)
        manifest = self.release(binary=Path(stub[-2]).read_bytes(), version='v' + version, previous=previous)
        self.install()
        return manifest

    def test_publish_private_snapshot_and_compare_before_checking_clients(self):
        args = [*self.clients, *self.server]
        plan = self.cli(*args)
        self.assertEqual(plan['server_version'], '1.19.35')
        self.assertEqual(plan['server_snapshot'], 'server.json')
        self.assertIn('Server snapshot server.json', self.cli(*args, '--table'))
        self.assertFalse(self.output.exists())
        self.assertTrue(self.cli(*args, '--confirm', plan['confirmation'])['written'])
        saved = self.output / 'server.json'
        self.assertEqual(stat.S_IMODE(saved.stat().st_mode), 0o600)
        self.assertEqual(stat.S_IMODE(self.output.stat().st_mode), 0o700)
        content = saved.read_bytes()
        self.assertEqual(json.loads(content), dict(schema=1, serverVersion='1.19.35', minClientVer={'mihomo': '1.19.35'}))
        self.assertEqual(self.cli(*args, error=True)['code'], 'output_exists')
        self.assertFalse((self.home / 'server.sha256').exists())
        self.base[self.base.index('--output') + 1] = str(self.home / 'other')
        compare = ['--server-requirements', str(saved)]
        confirmed = self.cli(*args, *compare)['confirmation']
        saved.write_bytes(content + b'\n')
        self.assertEqual(self.cli(*args, *compare, '--confirm', confirmed, error=True)['code'], 'plan_changed')
        with patch.object(checker, 'check', side_effect=AssertionError('unexpected client check')):
            changed = [*args[:-1], '1.19.36']
            self.assertEqual(self.cli(*changed, *compare, error=True)['code'], 'stale_server_requirements')
            self.install_release('1.19.36', previous=self.first)
            self.assertEqual(self.cli(*args, *compare, error=True)['code'], 'stale_server_requirements')
        self.assertEqual(saved.read_bytes(), content + b'\n')
        self.assertEqual(self.cli(*args)['server_version'], '1.19.36')

    def test_explicit_server_limits_are_independent_of_owner_approval(self):
        target = 'sing-box@1.14'
        sing = [*self.pin(target, name='sing'), '--minimum-client', target, '1.13.0']
        args = [*self.clients, *sing, *self.server, '--server-minimum', 'sing-box', '1.15.0']
        plan = self.cli(*args)
        report = plan['clients'][1]['client_check']
        self.assertEqual(report['approved_minimum_version'], '1.13.0')
        self.assertEqual(report['server_minimum_version'], '1.15.0')
        self.assertEqual(report['status'], 'version_too_old')
        self.assertFalse((self.home / 'sing.sha256').exists())
        refused = self.cli(*self.clients, *self.server[:-1], '1.19.36')
        self.assertIsNone(refused['confirmation'])
        self.assertFalse(self.output.exists())
        self.cli(*args, '--confirm', plan['confirmation'])
        self.assertEqual({p.name for p in self.output.iterdir()}, {'personal-device.yaml', 'server.json'})
        self.assertEqual(json.loads((self.output / 'server.json').read_bytes())['minClientVer'],
                         {'mihomo': '1.19.35', 'sing-box': '1.15.0'})

    def test_missing_duplicate_or_malformed_policy_never_executes(self):
        _, options = completion._grammar({})
        for flag in ('--server-data', '--server-minimum'):
            self.assertIn(flag, options['flags/device-bundle'])
        with patch.object(subprocess, 'Popen', side_effect=AssertionError('unexpected process')):
            for flags in [self.server[:2], self.server[2:], self.server * 2, self.server + self.server[2:],
                          self.server[:-1] + ['latest'], self.server[:-2] + ['clash', '1.19.35'],
                          self.server + ['--client', 'links']]:
                with self.subTest(flags=flags):
                    self.assertEqual(self.cli(*self.clients, *flags, error=True)['code'], 'invalid_server_requirements')
            self.assertEqual(self.cli(*self.clients[:-3], *self.server, error=True)['code'], 'missing_client_minimum')
            binary = dist.resolve(self.data)
            binary.chmod(0o700)
            binary.write_bytes(b'X' * binary.stat().st_size)
            binary.chmod(0o500)
            self.assertEqual(self.cli(*self.clients, *self.server, error=True)['code'], 'binary_mismatch')

    def test_isolation_and_matching_banner_are_required(self):
        args = [*self.clients, *self.server]
        with patch.object(checker, '_isolation', return_value=['/missing/PRIVATE-isolator']):
            self.assertEqual(self.cli(*args, error=True)['code'], 'check_unavailable')
        self.install_release('1.19.36', banner='Mihomo Meta v1.19.35', previous=self.first)
        self.assertEqual(self.cli(*args, error=True)['code'], 'server_version_mismatch')
        self.assertFalse((self.home / 'client.sha256').exists())

    def test_tampering_during_final_version_probe_aborts_publication(self):
        args = [*self.clients, *self.server]
        confirm = ['--confirm', self.cli(*args)['confirmation']]
        binary = dist.resolve(self.data)
        invoke = checker._invoke

        def tamper(command, directory, *, version):
            result = invoke(command, directory, version=version)
            if list(self.home.glob('.pwb-device-*')):
                self.assertEqual(command[-1], '-v')
                self.assertFalse(list(directory.glob('config.*')))
                binary.chmod(0o700)
                binary.write_bytes(b'changed')
                binary.chmod(0o500)
            return result

        with patch.object(checker, '_invoke', side_effect=tamper):
            self.assertEqual(self.cli(*args, *confirm, error=True)['code'], 'binary_mismatch')
        self.assertFalse(list(self.home.glob('.pwb-device-*')))
        self.assertFalse(self.output.exists())

    def test_binding_and_fresh_probe_during_publication(self):
        args = [*self.clients, *self.server]
        confirm = ['--confirm', self.cli(*args)['confirmation']]
        other = self.home / 'PRIVATE-other'
        dist.install(other, archive=self.archive)
        moved = [*self.clients, '--server-data', str(other), *self.server[2:]]
        self.assertEqual(self.cli(*moved, *confirm, error=True)['code'], 'plan_changed')
        publish = device_bundle._publish

        def update(*values):
            self.install_release('1.19.36', previous=self.first)
            return publish(*values)

        with patch.object(device_bundle, '_publish', side_effect=update):
            self.assertEqual(self.cli(*args, *confirm, error=True)['code'], 'plan_changed')
        self.assertFalse(list(self.home.glob('.pwb-device-*')))
        self.assertFalse(self.output.exists())


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_MIHOMO_ARCHIVE') and sys.platform in ('darwin', 'linux'),
                     'requires the locally pinned Mihomo archive and supported isolation')
class InstalledServer(unittest.TestCase):
    cli = fixture.ClientVersions.cli

    def test_offline_server_snapshot_from_verified_active_installation(self):
        guard = self.enterContext(offline_guard.offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        source = self.home / 'PRIVATE-file'
        source.write_text('https://private-host.invalid:8443\n')
        source.chmod(0o600)
        self.output = self.home / 'PRIVATE-bundle'
        self.base = ['device-bundle', '--input', str(source), '--input-format', 'links',
                     '--output', str(self.output), '--confirm-owner']
        directory = self.home / 'installation'
        dist.install(directory, archive=Path(os.environ['PROXY_WORKBENCH_TEST_MIHOMO_ARCHIVE']))
        binary, digest, tag = dist.resolve_pinned(directory)
        args = ['--client', 'clash', '--check-client', 'clash', str(binary), digest, '--confirm-client-check',
                '--minimum-client', 'clash', tag[1:], '--server-data', str(directory),
                '--server-minimum', 'mihomo', tag[1:]]
        plan = self.cli(*args)
        self.assertEqual(plan['server_version'], tag[1:])
        self.assertEqual(plan['clients'][0]['client_check']['status'], 'passed')
        self.assertTrue(self.cli(*args, '--confirm', plan['confirmation'])['written'])
        self.assertEqual(json.loads((self.output / 'server.json').read_bytes()),
                         dict(schema=1, serverVersion=tag[1:], minClientVer={'mihomo': tag[1:]}))
