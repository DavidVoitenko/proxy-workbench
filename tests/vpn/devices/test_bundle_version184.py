"""Recheck the original private bundle through the ordinary CLI, using only synthetic clients."""
import hashlib
import json
import stat
import subprocess
import sys
import unittest
from unittest.mock import patch

from proxy_workbench.vpn.devices import bundle as device_bundle, bundle_check as checker
from proxy_workbench.vpn import distribution as dist
from tests.vpn import test_server_compat170 as fixture


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


@unittest.skipUnless(sys.platform in ('darwin', 'linux'), 'POSIX bundle staging')
class SavedBundleTests(unittest.TestCase):
    setUp = fixture.ServerSnapshot.setUp
    pin = fixture.ServerSnapshot.pin
    cli = fixture.ServerSnapshot.cli
    release = fixture.ServerSnapshot.release
    install = fixture.ServerSnapshot.install
    install_release = fixture.ServerSnapshot.install_release

    def save(self, *, sing=False):
        self.target_label = 'sing-box@1.14.0'
        export = [*self.clients, *self.server]
        self.checks = [*self.clients[2:], *self.server]
        if sing:
            args = [*self.pin(self.target_label, name='sing'), '--minimum-client', self.target_label, '1.11.0',
                    '--server-minimum', 'sing-box', '1.11.0']
            export.extend(args)
            self.checks.extend(args[2:])
        plan = self.cli(*export, '--with-manifest')
        confirm = ['--confirm', plan['confirmation']]
        self.assertEqual(self.cli(*export, *confirm, error=True)['code'], 'plan_changed')
        self.assertFalse(self.output.exists())
        saved = self.cli(*export, '--with-manifest', *confirm)
        self.record = self.output / 'bundle.json'
        self.profile = self.output / 'personal-device.yaml'
        self.snapshot = self.output / 'server.json'
        self.assertEqual(saved['manifest_sha256'], plan['manifest_sha256'])
        self.assertEqual(digest(self.record), plan['manifest_sha256'])
        self.assertEqual(stat.S_IMODE(self.record.stat().st_mode), 0o600)
        self.assertNotIn('PRIVATE', self.record.read_text())
        self.base = ['device-bundle', '--recheck', str(self.output), '--manifest-sha256', plan['manifest_sha256'],
                     '--confirm-owner', '--confirm-credentials']
        self.original = self.files()

    def files(self):
        return {p.name: (p.stat().st_ino, p.stat().st_ctime_ns, p.read_bytes()) for p in self.output.iterdir()}

    def test_upgraded_core_and_clients_check_saved_bytes_without_source_or_export(self):
        self.save(sing=True)
        (self.home / 'PRIVATE-file').unlink()
        self.install_release('1.19.36', previous=self.first)
        pins = [*self.pin(name='new', banner='Mihomo Meta v1.19.36')[2:],
                *self.pin(self.target_label, name='next', banner='sing-box version 1.15.0')[2:]]
        args = [*pins, '--confirm-client-check', '--minimum-client', 'clash', '1.19.35',
                '--minimum-client', self.target_label, '1.12.0', *self.server, '--server-minimum', 'sing-box', '1.15.0']
        with patch.object(device_bundle, '_render', side_effect=AssertionError('unexpected render')), \
                patch.object(device_bundle, '_publish', side_effect=AssertionError('unexpected write')):
            result = self.cli(*args)
        self.assertFalse(result['written'])
        self.assertEqual(result['previous_server_source'], 'installed_core')
        self.assertEqual(result['server_source'], 'installed_core')
        self.assertEqual(result['previous_server_version'], '1.19.35')
        self.assertEqual(result['server_version'], '1.19.36')
        clash, sing = (row['client_check'] for row in result['clients'])
        self.assertEqual(clash['installed_version'], '1.19.36')
        self.assertEqual(sing['previous_version'], '1.14.0')
        self.assertEqual(sing['minimum_version'], '1.15.0')
        self.assertEqual(sing['status'], 'passed')
        self.assertEqual((self.home / 'new.sha256').read_text(), digest(self.profile))
        self.assertEqual((self.home / 'next.sha256').read_text(), digest(self.output / 'sing-box-1.14.0.json'))
        self.assertEqual(self.original, self.files())

    def test_incomplete_approvals_and_changed_files_stop_before_any_process(self):
        self.save()
        with patch.object(subprocess, 'Popen', side_effect=AssertionError('unexpected process')):
            original = self.base
            for base, code in [(original[:-1], 'credential_confirmation_required'),
                               (original[:-2], 'confirmation_required'),
                               (original[:3] + original[5:], 'trusted_sha256_required'),
                               (original + ['--confirm', '0' * 64], 'invalid_arguments'),
                               (original + ['--output', str(self.home)], 'invalid_arguments')]:
                self.base = base
                self.assertEqual(self.cli(*self.checks, error=True)['code'], code)
            self.base = original
            self.assertEqual(self.cli(*self.checks[:-len(self.server)], error=True)['code'], 'server_probe_required')
            for path, code in [(self.record, 'manifest_mismatch'), (self.snapshot, 'snapshot_mismatch'),
                               (self.profile, 'profile_mismatch')]:
                content = path.read_bytes()
                path.write_bytes(content + b'\n')
                self.assertEqual(self.cli(*self.checks, error=True)['code'], code)
                path.write_bytes(content)
            self.profile.chmod(0o644)
            self.assertEqual(self.cli(*self.checks, error=True)['code'], 'unsafe_permissions')
            self.profile.chmod(0o600)
            extra = self.output / 'PRIVATE-extra'
            extra.touch()
            self.assertEqual(self.cli(*self.checks, error=True)['code'], 'unexpected_file')
            extra.unlink()
            self.profile.rename(self.home / 'missing')
            self.assertEqual(self.cli(*self.checks, error=True)['code'], 'missing_file')
            self.profile.symlink_to(self.home / 'missing')
            self.assertEqual(self.cli(*self.checks, error=True)['code'], 'unexpected_file')

    def test_even_a_pinned_document_cannot_add_fields_or_change_the_target(self):
        self.save()
        obj = json.loads(self.record.read_bytes())
        with patch.object(subprocess, 'Popen', side_effect=AssertionError('unexpected process')):
            self.record.write_text(json.dumps(dict(obj, profiles={'links': obj['profiles']['clash']})))
            self.base[4] = digest(self.record)
            self.assertEqual(self.cli(*self.checks, error=True)['code'], 'invalid_manifest')
            profile = json.loads(self.profile.read_bytes())
            profile['proxies'][0]['PRIVATE-option'] = True
            self.profile.write_text(json.dumps(profile))
            obj['profiles']['clash']['sha256'] = digest(self.profile)
            self.record.write_text(json.dumps(obj))
            self.base[4] = digest(self.record)
            self.assertEqual(self.cli(*self.checks, error=True)['code'], 'invalid_profile')

    def test_new_limits_and_version_bounds_apply_before_sharing_credentials(self):
        self.save(sing=True)
        for version, reason, outcome in [('1.13.5', 'version_too_old', 'incompatible'),
                                         ('1.15.1', 'version_unverified', 'unverified')]:
            args = self.checks.copy()
            pos = args.index(self.target_label)
            args[pos+1:pos+3] = self.pin(self.target_label, name='blocked', banner='sing-box version ' + version)[-2:]
            result = self.cli(*args, error=True)
            self.assertEqual(result['code'], 'client_' + outcome)
            self.assertEqual(result['clients'][1]['client_check']['compatibility'], outcome)
            self.assertEqual(result['clients'][0]['client_check']['status'], 'passed')
            self.assertEqual(result['clients'][1]['client_check']['status'], reason)
            self.assertFalse((self.home / 'blocked.sha256').exists())
        table = self.cli(*self.checks[:-1], '1.15.0', '--table', error=True)
        self.assertIn('version_too_old', table)
        self.assertEqual(self.files(), self.original)

    def test_replacement_during_client_validation_invalidates_verdict(self):
        self.save()
        real = checker.check

        def replace(*args, **kwargs):
            result = real(*args, **kwargs)
            self.profile.write_bytes(self.profile.read_bytes() + b'\n')
            return result

        with patch.object(checker, 'check', side_effect=replace):
            self.assertEqual(self.cli(*self.checks, error=True)['code'], 'changed_file')

    def test_core_pin_and_snapshot_are_verified_again(self):
        self.save()
        with patch.object(checker, 'check', side_effect=AssertionError('unexpected client check')):
            result = self.cli(*self.checks[:-1], '1.19.36', '--server-requirements', str(self.snapshot), error=True)
            self.assertEqual(result['code'], 'stale_server_requirements')
        binary = dist.resolve(self.data)
        real = checker.check

        def replace(*args, **kwargs):
            result = real(*args, **kwargs)
            binary.chmod(0o700)
            binary.write_bytes(b'changed')
            return result

        with patch.object(checker, 'check', side_effect=replace):
            self.assertEqual(self.cli(*self.checks, error=True)['code'], 'binary_mismatch')
        self.assertEqual(self.files(), self.original)
