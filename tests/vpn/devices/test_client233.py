"""Offline file verification through the ordinary device-bundle CLI."""
import hashlib
import json
import os
import subprocess
import sys
import unittest
from unittest.mock import patch

from proxy_workbench.vpn.devices import bundle as device_bundle
from tests.vpn.devices import test_bundle229 as batch, test_server_compat192 as mixed


@unittest.skipUnless(sys.platform in ('darwin', 'linux'), 'POSIX bundle staging')
class VerifyFiles(unittest.TestCase):
    cli = batch.BatchTests.cli
    pin = batch.BatchTests.pin
    requirements = batch.BatchTests.requirements
    files = batch.BatchTests.files

    def setUp(self):
        batch.BatchTests.setUp(self)
        self.base.append('--verify-files')
        self.single = ['--recheck', str(self.output), '--manifest-sha256', self.pairs[2]]
        self.profile = self.output / 'sing-box-1.13.5.json'
        self.enterContext(patch.object(subprocess, 'Popen', side_effect=AssertionError('unexpected process')))

    def test_single_and_batch_without_checkers_or_writes(self):
        before = self.files()
        doc = self.cli(*self.single)
        self.assertEqual(doc['schema'], 'device-bundle-files/1')
        self.assertTrue(doc['ok'])
        self.assertFalse(doc['written'])
        self.assertEqual(doc['client_check'], 'not_run')
        self.assertEqual(doc['client_summary'], {target: dict(passed=1, failed=0)
                                                 for target in (self.first, self.second)})
        doc = self.cli(*self.pairs)
        self.assertEqual(doc['client_summary'][self.second], dict(passed=2, failed=0))
        self.assertEqual([row['code'] for row in doc['bundles']], ['ok', 'ok'])
        self.assertNotIn('confirmation', doc)
        self.assertNotIn('sha256', json.dumps(doc))
        for digest in self.pairs[2::3]:
            self.assertNotIn(digest, json.dumps(doc))
        self.assertEqual(self.files(), before)

    def test_bad_profile_and_snapshot_do_not_hide_other_files(self):
        self.profile.write_bytes(self.profile.read_bytes() + b'\n')
        snapshot = self.output / 'server.json'
        snapshot.write_bytes(snapshot.read_bytes() + b'\n')
        doc = self.cli(*self.pairs, error=True)
        self.assertFalse(doc['ok'])
        first, second = doc['bundles']
        self.assertEqual(first['snapshot'], 'snapshot_mismatch')
        self.assertEqual([r['code'] for r in first['clients']], ['profile_mismatch', 'ok'])
        self.assertTrue(second['ok'])
        table = self.cli(*self.pairs, '--table', error=True)
        for label in ('Bundle 2 ok', 'server.json snapshot_mismatch', 'profile_mismatch',
                      self.first + ' | 0 | 1', self.second + ' | 2 | 0', 'Files verification_failed'):
            self.assertIn(label, table)

    def test_wrong_manifest_cannot_supply_targets_or_hide_next_bundle(self):
        manifest = self.output / 'bundle.json'
        manifest.write_bytes(manifest.read_bytes().replace(b'sing-box', b'PRIVATE'))
        for digest, expected in [(self.pairs[2], 'manifest_mismatch'), ('PRIVATE', 'trusted_sha256_required'),
                                 (hashlib.sha256(manifest.read_bytes()).hexdigest(), 'invalid_manifest')]:
            doc = self.cli(*self.pairs[:2], digest, *self.pairs[3:], error=True)
            bad, good = doc['bundles']
            self.assertEqual(bad['code'], expected)
            self.assertEqual(bad['clients'], [])
            self.assertTrue(good['ok'])
            self.assertEqual(doc['client_summary'], {self.second: dict(passed=1, failed=0)})

    def test_matching_digest_still_requires_valid_structure_and_private_permissions(self):
        self.profile.chmod(0o644)
        result = self.cli(*self.single, error=True)
        self.assertEqual(result['bundles'][0]['clients'][0]['code'], 'unsafe_permissions')
        self.profile.chmod(0o600)
        self.profile.write_bytes(b'{"PRIVATE": true}')
        manifest = self.output / 'bundle.json'
        doc = json.loads(manifest.read_bytes())
        doc['profiles'][self.first]['sha256'] = hashlib.sha256(self.profile.read_bytes()).hexdigest()
        manifest.write_text(json.dumps(doc))
        digest = hashlib.sha256(manifest.read_bytes()).hexdigest()
        result = self.cli(*self.single[:-1], digest, error=True)
        self.assertEqual([row['code'] for row in result['bundles'][0]['clients']], ['invalid_profile', 'ok'])

    def test_missing_extra_and_unsafe_files(self):
        self.profile.unlink()
        row = self.cli(*self.single, error=True)['bundles'][0]
        self.assertEqual([c['code'] for c in row['clients']], ['missing_file', 'ok'])
        original = self.other / 'sing-box-1.14.0.json'
        self.profile.symlink_to(original)
        row = self.cli(*self.single, error=True)['bundles'][0]
        self.assertEqual(row['clients'][0]['code'], 'unsafe_path')
        self.profile.unlink()
        os.link(original, self.profile)
        row = self.cli(*self.single, error=True)['bundles'][0]
        self.assertEqual(row['clients'][0]['code'], 'unsafe_path')
        self.profile.unlink()
        (self.other / 'PRIVATE-secret').write_text('PRIVATE')
        doc = self.cli(*self.pairs, error=True)
        self.assertEqual(doc['bundles'][1]['code'], 'unexpected_file')

    def test_no_ambiguous_consent_or_duplicate_directory(self):
        for extra in (self.options, self.pairs, ['--confirm-client-check'], ['--confirm-loopback-check'],
                      ['--confirm-running-exchange'], ['--reissue', 'PRIVATE'], ['--output', 'PRIVATE'],
                      ['--require-client-matrix'], ['--confirm', ''], ['--server-data', 'PRIVATE']):
            self.assertEqual(self.cli(*self.single, *extra, error=True)['code'], 'invalid_arguments')
        self.assertEqual(self.cli(*self.single[:2], error=True)['code'], 'trusted_sha256_required')
        duplicate = self.cli(*(self.pairs[:3] * 2), error=True)
        self.assertEqual(duplicate['bundles'][1]['code'], 'duplicate_bundle')
        self.base.remove('--confirm-credentials')
        row = self.cli(*self.single, error=True)['bundles'][0]
        self.assertEqual([c['code'] for c in row['clients']], ['credential_confirmation_required'] * 2)
        self.base.remove('--confirm-owner')
        self.assertEqual(self.cli(*self.pairs, error=True)['code'], 'confirmation_required')

    def test_late_change_invalidates_earlier_successes(self):
        read = device_bundle._saved_profile

        def change(folder, *args):
            if folder == self.other:
                self.profile.write_bytes(b'PRIVATE')
            return read(folder, *args)

        with patch.object(device_bundle, '_saved_profile', side_effect=change):
            doc = self.cli(*self.pairs, error=True)
        self.assertEqual([row['code'] for row in doc['bundles']], ['changed_file', 'ok'])
        self.assertEqual(doc['client_summary'][self.first], dict(passed=0, failed=1))
        self.assertEqual(doc['client_summary'][self.second], dict(passed=1, failed=1))


@unittest.skipUnless(sys.platform in ('darwin', 'linux'), 'POSIX bundle staging')
class VerifyCommand(mixed.SnapshotCommands, unittest.TestCase):
    setUp = mixed.SnapshotTests.setUp
    pin = mixed.SnapshotTests.pin

    def test_module_exit_codes_and_mixed_clients(self):
        command = [sys.executable, '-B', '-m', 'proxy_workbench', *self.base, '--verify-files']
        for expected in (0, 2):
            if expected:
                (self.output / 'personal-device.yaml').write_bytes(b'PRIVATE')
            proc = subprocess.run(command, capture_output=True, timeout=15)
            self.assertEqual(proc.returncode, expected)
            self.assertFalse(proc.stderr)
            for marker in (b'PRIVATE', b'private-host', str(self.home).encode(), self.base[4].encode()):
                self.assertNotIn(marker, proc.stdout)
            summary = json.loads(proc.stdout)['client_summary']
            self.assertEqual(summary['clash']['failed'], int(bool(expected)))
            self.assertEqual(summary['sing-box@1.14.0'], dict(passed=1, failed=0))
