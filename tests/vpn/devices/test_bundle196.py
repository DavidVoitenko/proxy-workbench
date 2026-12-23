"""Reissue an entire verified private bundle using the normal offline CLI."""
import hashlib
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench.vpn.devices import bundle as device_bundle, bundle_check as checker
from proxy_workbench.vpn import distribution as dist
from tests.support import offline_guard
from tests.vpn.devices import test_client_versions149 as clients, test_server_compat192 as saved


@unittest.skipUnless(sys.platform in ('darwin', 'linux'), 'POSIX bundle staging')
class ReissueTests(saved.SnapshotCommands, unittest.TestCase):
    pin = clients.ClientVersions.pin

    def setUp(self):
        clients.ClientVersions.setUp(self)
        self.old = 'sing-box@1.14.0'
        self.save(self.pin()[-2:], self.pin(self.old, name='sing')[-2:], '1.14.0')
        self.original = {f.name: (f.stat().st_ctime_ns, f.read_bytes()) for f in self.output.iterdir()}
        self.base.append('--confirm-credentials')
        self.new = self.home / 'PRIVATE-new'
        self.issue = ['--reissue', str(self.new)]
        self.args = [*self.options, *self.issue]
        (self.home / 'PRIVATE-file').unlink()

    def test_upgraded_clients_receive_exact_saved_files_and_set_the_new_floor(self):
        pos = self.args.index(self.old) + 1
        self.args[pos:pos + 2] = self.pin(self.old, name='next', banner='sing-box version 1.15.0')[-2:]
        self.requirements(mihomo='1.19.35', **{'sing-box': '1.15.0'})
        plan = self.cli(*self.args)
        table = self.cli(*self.args, '--table')
        for value in (plan['confirmation'], plan['manifest_sha256'], 'sing-box-1.15.0.json'):
            self.assertIn(value, table)
        self.assertFalse(self.new.exists())
        with patch.object(device_bundle, '_render', side_effect=AssertionError('unexpected render')):
            result = self.cli(*self.args, '--confirm', plan['confirmation'])
        self.assertTrue(result['written'])
        self.assertEqual(self.original, {f.name: (f.stat().st_ctime_ns, f.read_bytes()) for f in self.output.iterdir()})
        self.assertEqual(stat.S_IMODE(self.new.stat().st_mode), 0o700)
        self.assertTrue(all(stat.S_IMODE(f.stat().st_mode) == 0o600 for f in self.new.iterdir()))
        self.assertEqual((self.new / 'server.json').read_bytes(), self.policy.read_bytes())
        self.assertEqual((self.new / 'sing-box-1.15.0.json').read_bytes(), self.original['sing-box-1.14.0.json'][1])
        self.assertEqual((self.new / 'personal-device.yaml').read_bytes(), self.original['personal-device.yaml'][1])
        self.assertEqual(hashlib.sha256((self.new / 'bundle.json').read_bytes()).hexdigest(), plan['manifest_sha256'])
        self.base[2], self.base[4] = str(self.new), plan['manifest_sha256']
        checked = self.cli(*['sing-box@1.15.0' if arg == self.old else arg for arg in self.args[:-2]])
        self.assertEqual(checked['clients'][1]['client_check']['previous_version'], '1.15.0')

    def test_every_client_must_pass_even_after_confirmation(self):
        confirm = ['--confirm', self.cli(*self.args)['confirmation']]
        for failure, reason, code in [('reject', 'invalid_config', 'client_incompatible'),
                                      ('old', 'version_too_old', 'client_incompatible'),
                                      ('wrong', 'wrong_hash', 'client_unverified')]:
            args = self.args.copy()
            pos = args.index('clash') + 1
            if failure == 'reject':
                args[pos:pos + 2] = self.pin(name='reject', case='reject')[-2:]
            elif failure == 'old':
                args[args.index('--minimum-client') + 2] = '1.19.36'
            else:
                args[pos + 1] = '0' * 64
            for extra in ([], confirm):
                report = self.cli(*args, *extra, error=True)
                self.assertEqual(report['code'], code)
                self.assertEqual([r['client_check']['status'] for r in report['clients']], [reason, 'passed'])
                self.assertFalse(report.get('confirmation'))
                self.assertFalse(self.new.exists())

    def test_approval_is_specific_to_pins_policy_and_destination(self):
        confirm = ['--confirm', self.cli(*self.args)['confirmation']]
        changed = self.args.copy()
        pos = changed.index('clash') + 1
        changed[pos:pos + 2] = self.pin(name='other')[-2:]
        for args in (changed, [*self.args[:-1], str(self.home / 'other')]):
            self.assertEqual(self.cli(*args, *confirm, error=True)['code'], 'plan_changed')
        self.policy.write_bytes(self.policy.read_bytes() + b'\n')
        self.assertEqual(self.cli(*self.args, *confirm, error=True)['code'], 'plan_changed')
        self.assertFalse(self.new.exists())

    def test_profiles_cannot_merge_on_upgrade(self):
        manifest = self.output / 'bundle.json'
        doc = json.loads(manifest.read_bytes())
        other = 'sing-box@1.13.5'
        doc['profiles'][other] = dict(doc['profiles'][self.old], installed='1.13.5')
        profile = self.output / 'sing-box-1.13.5.json'
        profile.write_bytes(self.original['sing-box-1.14.0.json'][1])
        profile.chmod(0o600)
        manifest.write_text(json.dumps(doc))
        self.base[4] = hashlib.sha256(manifest.read_bytes()).hexdigest()
        args = [*self.args, *self.pin(other, name='additional')[2:], '--minimum-client', other, '1.11.0']
        self.assertEqual(self.cli(*args, error=True)['code'], 'duplicate_client')
        self.assertFalse(self.new.exists())

    def test_invalid_requests_never_expose_profiles(self):
        with patch.object(subprocess, 'Popen', side_effect=AssertionError('unexpected launch')):
            for extra, code in [([*self.issue, *self.issue], 'invalid_arguments'),
                                (['--reissue', str(self.output / 'new')], 'invalid_arguments'),
                                (['--reissue', str(self.output)], 'output_exists'),
                                (['--confirm', '0' * 64], 'invalid_arguments')]:
                self.assertEqual(self.cli(*self.options, *extra, error=True)['code'], code)
            self.base.remove('--confirm-credentials')
            self.assertEqual(self.cli(*self.args, error=True)['code'], 'credential_confirmation_required')

    def test_final_version_and_late_file_changes_abort_staged_output(self):
        confirm = ['--confirm', self.cli(*self.args)['confirmation']]
        invoke = checker._invoke
        for change, code in [('banner', 'plan_changed'), ('policy', 'plan_changed'),
                             ('client', 'plan_changed'), ('saved', 'changed_file'), ('staged', 'changed_file')]:
            def interfere(command, directory, *, version):
                result = invoke(command, directory, version=version)
                stage = next(self.home.glob('.pwb-device-*'), None)
                if stage and command[-1] == 'version':
                    self.assertTrue(version)
                    self.assertFalse(list(directory.glob('config.*')))
                    if change == 'banner':
                        return b'sing-box version 1.15.0'
                    path = {'policy': self.policy, 'client': self.home / 'PRIVATE-client',
                            'saved': self.output / 'server.json', 'staged': stage / 'server.json'}[change]
                    path.write_bytes(path.read_bytes())
                return result

            with self.subTest(change=change), patch.object(checker, '_invoke', side_effect=interfere):
                self.assertEqual(self.cli(*self.args, *confirm, error=True)['code'], code)
                self.assertFalse(self.new.exists())
                self.assertFalse(list(self.home.glob('.pwb-device-*')))

    def test_changed_validator_input_cannot_be_approved(self):
        invoke = checker._invoke

        def edit(command, directory, *, version):
            result = invoke(command, directory, version=version)
            if not version:
                (directory / command[-1]).write_bytes(b'{}')
            return result

        with patch.object(checker, '_invoke', side_effect=edit):
            report = self.cli(*self.args, error=True)
        self.assertEqual([r['client_check']['status'] for r in report['clients']], ['changed_file'] * 2)
        self.assertFalse(self.new.exists())


@unittest.skipUnless(sys.platform in ('darwin', 'linux') and os.environ.get(saved._ARCHIVE)
                     and os.environ.get(saved._SING), 'requires local Mihomo archive and pinned sing-box')
class InstalledClients(saved.SnapshotCommands, unittest.TestCase):
    def test_two_installed_clients_and_active_core_reissue_without_source(self):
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
        dist.install(directory, archive=Path(os.environ[saved._ARCHIVE]))
        binary, digest, tag = dist.resolve_pinned(directory)
        version = os.environ[saved._SING + '_VERSION']
        self.save([str(binary), digest], [os.environ[saved._SING], os.environ[saved._SING + '_SHA256']], version)
        source.unlink()
        new = self.home / 'PRIVATE-new'
        args = [*self.options[2:], '--server-data', str(directory), '--server-minimum', 'mihomo', tag[1:],
                '--server-minimum', 'sing-box', version]
        plan = self.cli(*args, '--reissue', str(new))
        self.assertEqual(plan['server_source'], 'installed_core')
        self.assertFalse(new.exists())
        result = self.cli(*args, '--reissue', str(new), '--confirm', plan['confirmation'])
        self.assertTrue(result['written'])
        self.assertEqual([(r['client_check']['installed_version'], r['client_check']['status'])
                          for r in result['clients']], [(tag[1:], 'passed'), (version, 'passed')])
        self.assertEqual(json.loads((new / 'server.json').read_bytes())['minClientVer']['sing-box'], version)
        self.base[2], self.base[4] = str(new), plan['manifest_sha256']
        self.assertEqual(self.cli(*args)['previous_server_source'], 'installed_core')
