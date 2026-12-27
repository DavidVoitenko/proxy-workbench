"""Owner-approved version floors on the ordinary offline bundle CLI."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench.vpn.devices import bundle as device_bundle
from proxy_workbench.vpn import core as vpn_core, distribution as vpn_distribution
from proxy_workbench.vpn.clients import devices as vpn_devices
from tests.support import offline_guard
from tests.vpn.devices import test_client_versions149 as fixture


@unittest.skipUnless(sys.platform in ('darwin', 'linux'), 'POSIX bundle staging')
class BundleMinimumTests(unittest.TestCase):
    setUp = fixture.ClientVersions.setUp
    pin = fixture.ClientVersions.pin
    cli = fixture.ClientVersions.cli

    def requirements(self, **minimums):
        path = self.home / 'PRIVATE-server.json'
        path.write_text(json.dumps(dict(schema=1, serverVersion='1.19.35', minClientVer=minimums)))
        path.chmod(0o600)
        return ['--server-requirements', str(path)]

    def test_server_minimum_precedes_config_check(self):
        target = 'sing-box@1.13.5'
        args = [*self.pin(target, banner='sing-box version 1.13.5'), '--confirm-client-check',
                '--minimum-client', target, '1.11.0', *self.requirements(**{'sing-box': '1.14.0'})]
        plan = self.cli(*args)
        report = plan['clients'][0]['client_check']
        self.assertEqual(plan['server_version'], '1.19.35')
        self.assertEqual(report['minimum_version'], report['server_minimum_version'])
        self.assertEqual(report['minimum_version'], '1.14.0')
        self.assertEqual(report['approved_minimum_version'], '1.11.0')
        self.assertEqual(report['status'], 'version_too_old')
        self.assertIsNone(plan['confirmation'])
        self.assertFalse((self.home / 'client.sha256').exists())

    def test_server_file_bound_to_preview_and_rechecked_during_write(self):
        policy = self.requirements(mihomo='1.19.35')
        path = Path(policy[-1])
        original = path.read_bytes()
        args = [*self.pin(), '--confirm-client-check', '--minimum-client', 'clash', '1.19.35', *policy]
        confirm = ['--confirm', self.cli(*args)['confirmation']]
        path.write_bytes(original + b'\n')
        self.assertEqual(self.cli(*args, *confirm, error=True)['code'], 'plan_changed')
        path.write_bytes(original)
        publish = device_bundle._publish

        def change_during_write(*args):
            self.requirements(mihomo='1.19.34')
            return publish(*args)

        with patch.object(device_bundle, '_publish', side_effect=change_during_write):
            self.assertEqual(self.cli(*args, *confirm, error=True)['code'], 'plan_changed')
        self.assertFalse(self.output.exists())
        self.assertFalse(list(self.home.glob('.pwb-device-*')))

    def test_missing_duplicate_or_unapproved_server_minimum_cannot_run(self):
        args = [*self.pin(), '--confirm-client-check']
        owner = ['--minimum-client', 'clash', '1.19.35']
        policy = self.requirements(mihomo='1.19.35')
        with patch.object(subprocess, 'Popen', side_effect=AssertionError('unexpected process')):
            self.assertEqual(self.cli(*args, *policy, error=True)['code'], 'missing_client_minimum')
            for invalid in [policy * 2, policy + ['--client', 'links']]:
                self.assertEqual(self.cli(*args, *owner, *invalid, error=True)['code'], 'invalid_server_requirements')
            for invalid in ['{}', '{"mihomo":"latest"}', '{"mihomo":"1.19.35","mihomo":"1.19.34"}',
                            '{"mihomo":"1.19.35","other":"1.19.35"}']:
                Path(policy[-1]).write_text('{"schema":1,"serverVersion":"1.19.35","minClientVer":' + invalid + '}')
                self.assertEqual(self.cli(*args, *owner, *policy, error=True)['code'], 'invalid_server_requirements')

    def test_owner_minimum_is_bound_even_if_both_versions_pass(self):
        target = 'sing-box@1.14'
        args = [*self.pin(target), '--confirm-client-check']
        minimum = ['--minimum-client', target, '1.14.0']
        plan = self.cli(*args, *minimum)
        report = plan['clients'][0]['client_check']
        self.assertEqual(report['approved_minimum_version'], '1.14.0')
        self.assertEqual(report['minimum_version'], report['installed_version'])
        self.assertEqual(report['profile_minimum_version'], '1.11.0')
        self.assertEqual(report['maximum_verified_version'], '1.15.0')
        self.assertEqual(report['versioned_fields'], ['route.rules[].action'])
        self.assertIn('min 1.14.0, passed', self.cli(*args, *minimum, '--table'))
        confirm = ['--confirm', plan['confirmation']]
        for changed in ([], ['--minimum-client', target, '1.11.0']):
            self.assertEqual(self.cli(*args, *changed, *confirm, error=True)['code'], 'plan_changed')
        self.assertFalse(self.output.exists())
        self.assertTrue(self.cli(*args, *minimum, *confirm)['written'])

    def test_too_old_never_sees_the_candidate_other_client_can_publish(self):
        pinned = next(iter(vpn_distribution._pins('linux-amd64')))[1:]
        target = 'sing-box@1.13.5'
        args = [*self.pin(target, banner='sing-box version 1.13.5', name='old'),
                *self.pin(banner=f'Mihomo Meta v{pinned} PRIVATE-extra'), '--confirm-client-check',
                '--minimum-client', target, '1.14.0', '--minimum-client', 'clash', pinned]
        plan = self.cli(*args)
        old, current = plan['clients']
        self.assertEqual(old['client_check']['installed_version'], '1.13.5')
        self.assertEqual(old['rejected'], {'version_too_old': [1]})
        self.assertFalse(old['ready'])
        self.assertIsNone(old['filename'])
        report = current['client_check']
        self.assertEqual(report['minimum_version'], pinned)
        self.assertEqual(report['versioned_fields'], ['proxy-groups', 'rules'])
        self.assertEqual(report['status'], 'passed')
        self.cli(*args, '--confirm', plan['confirmation'])
        self.assertFalse((self.home / 'old.sha256').exists())
        self.assertEqual(list(self.output.iterdir()), [self.output / current['filename']])

    def test_invalid_or_partial_approval_never_starts_any_client(self):
        args = [*self.pin(), *self.pin('sing-box@1.14', name='sing'), '--confirm-client-check']
        clash = ['--minimum-client', 'clash', '1.19.35']
        sing = ['--minimum-client', 'sing-box@1.14.0', '1.11.0']
        with patch.object(subprocess, 'Popen', side_effect=AssertionError('unexpected process')):
            self.assertEqual(self.cli(*args, *clash, error=True)['code'], 'missing_client_minimum')
            for invalid in [clash + sing + sing, ['--minimum-client', 'links', '1.19.35'],
                            clash[:-1] + ['1.19.34'], *[sing[:-1] + [text] for text in
                            ('1.10.0', '1.15.1', 'latest', '1.11', '1.011.0', '1.11.0-rc')]]:
                with self.subTest(invalid=invalid):
                    self.assertEqual(self.cli(*args, *invalid, error=True)['code'], 'invalid_client_minimum')
            self.assertEqual(self.cli('--client', 'clash', *clash, error=True)['code'], 'invalid_client_minimum')

    def test_structural_limits_apply_before_the_version_probe(self):
        with patch.object(subprocess, 'Popen', side_effect=AssertionError('unexpected process')):
            for target in ('sing-box@1.10.0', 'sing-box@1.15.1'):
                plan = self.cli(*self.pin(target), '--confirm-client-check', '--minimum-client', target, '1.11.0')
                report = plan['clients'][0]['client_check']
                self.assertEqual(report['status'], 'not_run')
                self.assertIsNone(report['installed_version'])
                self.assertIsNone(plan['confirmation'])

    def test_unreviewed_renderer_option_never_reaches_a_client(self):
        def changed(*args, **kwargs):
            doc = json.loads(vpn_devices.render_clash(*args, **kwargs).to_bytes())
            doc['proxies'][0]['new-option'] = True
            return vpn_core._encode(doc)

        with patch.dict(vpn_devices.RENDERERS, clash=changed), \
                patch.object(subprocess, 'Popen', side_effect=AssertionError('unexpected process')):
            blocked = self.cli(*self.pin(), '--confirm-client-check', '--minimum-client', 'clash', '1.19.35')
            self.assertEqual(blocked['clients'][0]['rejected'], {'unreviewed_profile_fields': [1]})
            self.assertIsNone(blocked['confirmation'])
            self.assertFalse(self.output.exists())


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_MIHOMO_ARCHIVE') and sys.platform in ('darwin', 'linux'),
                     'requires the locally pinned Mihomo archive and supported isolation')
class InstalledBundleTests(unittest.TestCase):
    cli = fixture.ClientVersions.cli
    requirements = BundleMinimumTests.requirements

    def test_isolated_mihomo_accepts_the_confirmed_profile(self):
        guard = self.enterContext(offline_guard.offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        source = self.home / 'PRIVATE-file'
        source.write_text('https://private-host.invalid:8443\nsocks5://other.invalid:1080\n')
        source.chmod(0o600)
        self.output = self.home / 'PRIVATE-bundle'
        self.base = ['device-bundle', '--input', str(source), '--input-format', 'links',
                     '--output', str(self.output), '--confirm-owner']
        directory = self.home / 'validation'
        vpn_distribution.install(directory, archive=Path(os.environ['PROXY_WORKBENCH_TEST_MIHOMO_ARCHIVE']))
        binary, digest, version = vpn_distribution.resolve_pinned(directory)
        args = ['--client', 'clash', '--check-client', 'clash', str(binary), digest, '--confirm-client-check',
                '--minimum-client', 'clash', version[1:], *self.requirements(mihomo=version[1:])]
        plan = self.cli(*args)
        report = plan['clients'][0]['client_check']
        self.assertEqual(report['status'], 'passed')
        self.assertEqual('v' + report['installed_version'], version)
        self.assertTrue(self.cli(*args, '--confirm', plan['confirmation'])['written'])
        self.assertTrue((self.output / plan['clients'][0]['filename']).is_file())
