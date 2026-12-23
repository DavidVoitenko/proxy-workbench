"""Offline regression cases for the local package tools, using disposable fixtures."""
import base64
from contextlib import redirect_stdout
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import warnings

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from proxy_workbench.desktop import host as desktop
from proxy_workbench.delivery import update_preflight as check
from tests.support.offline_guard import offline_network
from tests.project.test_check_download import checker
from tests.delivery.test_sign_update import VERSION, dmg, pe, signer


class PackageAuthenticity(unittest.TestCase):
    def setUp(self):
        attempts = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, attempts, [])
        for name in ('signature_of', 'apply_update'):
            self.enterContext(patch.object(desktop, name, side_effect=AssertionError(name)))
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.artifact = self.root / f'proxy-workbench-{VERSION}-macos-arm64.dmg'
        self.artifact.write_bytes(dmg())
        self.manifest = self.root / 'pointer.json'
        self.key = Ed25519PrivateKey.generate()
        self.public = self.key.public_key().public_bytes_raw().hex()
        self.fields, _ = signer.describe(self.artifact, min_data_schema=1, max_data_schema=1,
                                         target_data_schema=1, public_key=self.public)
        self.sidecar = Path(str(self.artifact) + '.sha256')
        self.sidecar.write_text(f'{self.fields["sha256"]}  {self.artifact.name}\n', encoding='utf-8')

    def pointer(self, **edits):
        payload = dict(self.fields, **edits)
        payload['signature'] = base64.b64encode(self.key.sign(check._signed_fields(payload))).decode()
        self.manifest.write_text(json.dumps(payload), encoding='utf-8')
        return payload

    def preview(self):
        with patch.object(check.sys, 'platform', 'darwin'), patch.object(check.platform, 'machine', return_value='arm64'):
            return check.preview(self.manifest, self.artifact, self.root, publisher_key=self.public)

    def issue(self, artifact=None):
        args = ['--artifact', str(artifact or self.artifact), '--min-data-schema', '1', '--max-data-schema', '1',
                '--target-data-schema', '1', '--public-key', self.public, '--sign', '--output', str(self.manifest)]
        with redirect_stdout(io.StringIO()) as out:
            status = signer.main(args)
        result = json.loads(out.getvalue())
        self.assertNotIn(self.key.private_bytes_raw().hex(), out.getvalue())
        self.assertEqual(status, 1)
        self.assertFalse(result['ok'] or result['written'] or result['signed'])
        self.assertFalse(self.manifest.exists())
        return result['code']

    def test_artifact_becomes_empty_at_prompt(self):
        def changed(*args, **kwargs):
            self.artifact.write_bytes(b'')
            return self.key.private_bytes_raw().hex()
        with patch.object(signer.getpass, 'getpass', side_effect=changed):
            self.assertEqual(self.issue(), 'changed_during_check')

    def test_no_visible_prompt_fallback(self):
        def echo(*args, **kwargs):
            warnings.warn('terminal echo enabled', signer.getpass.GetPassWarning)
            self.fail('must abort before reading an echoed key')
        with patch.object(signer.getpass, 'getpass', side_effect=echo):
            self.assertEqual(self.issue(), 'private_key_required')

    def test_invalid_pe_machine_and_optional_header_pair(self):
        file = self.root / f'proxy-workbench-{VERSION}-windows-x64-setup.exe'
        damaged = bytearray(pe())
        damaged[88:90] = b'\x0b\x02'
        file.write_bytes(damaged)
        with patch.object(signer, 'read_private_key', side_effect=AssertionError('unexpected key request')):
            self.assertEqual(self.issue(file), 'unexpected_container')
        damaged[68:70] = b'\x64\x86'  # PE32+ with the matching x64 machine
        file.write_bytes(damaged)
        fields, _ = signer.describe(file, min_data_schema=1, max_data_schema=1, target_data_schema=1)
        self.assertEqual(fields['sha256'], desktop.sha256_file(file))

    def test_duplicate_extra_and_invalid_schema_in_signed_input(self):
        self.pointer()
        raw = self.manifest.read_text(encoding='utf-8')
        self.manifest.write_text('{"\\u0075rl":"ambiguous",' + raw[1:], encoding='utf-8')
        self.assertEqual(self.preview()['code'], 'duplicate_manifest_key')
        self.pointer(extra='unrecognized')
        self.assertEqual(self.preview()['code'], 'invalid_manifest')
        self.pointer(min_data_schema=0)
        self.assertEqual(self.preview()['code'], 'invalid_schema_contract')

    def test_noncanonical_signature_and_malformed_trust_anchor(self):
        payload = self.pointer()
        # The last four pad bits do not change the decoded 64-byte signature.
        sig = payload['signature']
        alphabet = 'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/'
        payload['signature'] = sig[:-3] + alphabet[alphabet.index(sig[-3]) + 1] + '=='
        self.assertEqual(base64.b64decode(sig), base64.b64decode(payload['signature']))
        self.manifest.write_text(json.dumps(payload), encoding='utf-8')
        with patch.object(check, '_database', side_effect=AssertionError('premature data access')):
            self.assertEqual(self.preview()['code'], 'invalid_publisher_signature')
            self.public = 1
            self.assertEqual(self.preview()['code'], 'trusted_public_key_required')

    def test_manifest_changed_during_preview_revokes_both_verification_flags(self):
        self.pointer()

        def change_manifest(data):
            self.manifest.write_bytes(b'{}')
            return None

        with patch.object(check, '_database', side_effect=change_manifest):
            result = self.preview()
        self.assertEqual(result['code'], 'changed_during_check')
        self.assertFalse(result['ok'] or result['publisher_verified'] or result['package_verified'])

    def test_right_digest_and_publisher_wrong_release_tag(self):
        self.pointer(url=self.fields['url'].replace(f'/v{VERSION}/', '/v0.0.0/'))
        result = self.preview()
        self.assertEqual(result['code'], 'wrong_artifact_pointer')
        self.assertTrue(result['publisher_verified'])
        self.assertFalse(result['package_verified'])

    def test_symlink_inputs_never_verify(self):
        self.pointer()
        for path, code in ((self.sidecar, 'checksums_unavailable'), (self.manifest, None),
                           (self.artifact, 'download_unavailable')):
            with self.subTest(path=path.name):
                original = self.root / 'real'
                path.rename(original)
                try:
                    path.symlink_to(original)
                except OSError:
                    self.skipTest('requires symlink support')
                if code:
                    self.assertEqual(checker.check_download(self.artifact)['code'], code)
                if path != self.sidecar:
                    self.assertEqual(self.preview()['code'], 'local_file_required')
                path.unlink()
                original.rename(path)

    def test_opened_descriptor_must_match_the_selected_file(self):
        self.pointer()
        # Simulate the OS opening a different regular file during a pathname race.
        other = self.root / 'unrelated'
        real_open = os.open
        for path, verify in ((self.artifact, self.preview), (self.manifest, self.preview),
                             (self.sidecar, lambda: checker.check_download(self.artifact)),
                             (self.artifact, lambda: checker.check_download(self.artifact))):
            with self.subTest(path=path.name):
                other.write_bytes(path.read_bytes())

                def swapped(name, flags, *args, **kwargs):
                    return real_open(other if Path(name) == path else name, flags, *args, **kwargs)
                with patch.object(os, 'open', side_effect=swapped):
                    self.assertFalse(verify()['ok'])

    def test_reject_remote_destination_before_filesystem_access(self):
        with patch.object(Path, 'exists', side_effect=AssertionError('unexpected stat')), \
                patch.object(Path, 'is_symlink', side_effect=AssertionError('unexpected lstat')), \
                self.assertRaisesRegex(signer.Refusal, 'local_file_required'):
            signer.write_new(Path('//example.invalid/share/pointer.json'), b'fixture')

    def test_output_race_detects_in_place_changes(self):
        real_link = os.link

        def race(temp, output):
            real_link(temp, output)
            output.write_bytes(b'changed')

        with patch.object(signer.os, 'link', side_effect=race), self.assertRaises(signer.Refusal):
            signer.write_new(self.manifest, b'fixture')

    def test_output_race_preserves_a_replacement(self):
        real_link = os.link

        def race(temp, output):
            real_link(temp, output)
            unrelated = self.root / 'other'
            unrelated.write_bytes(b'other writer')
            unrelated.replace(output)
        with patch.object(signer.os, 'link', side_effect=race), self.assertRaises(signer.Refusal):
            signer.write_new(self.manifest, b'fixture')
        self.assertEqual(self.manifest.read_bytes(), b'other writer')
