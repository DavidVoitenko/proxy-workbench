"""Offline desktop catalog round trips, using only disposable keys and local fixtures."""
import base64
from contextlib import redirect_stderr, redirect_stdout
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from proxy_workbench import __main__
from proxy_workbench.base.storage import db
from proxy_workbench.desktop import host as desktop
from proxy_workbench.delivery import update_preflight as check
from tests.support.offline_guard import offline_network
from tests.delivery.test_sign_update import VERSION, dmg, pe, signer


class DesktopCatalog(unittest.TestCase):
    def setUp(self):
        attempts = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, attempts, [])
        self.enterContext(patch.object(desktop, 'apply_update', side_effect=AssertionError('unexpected install')))
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.dist = self.home / 'dist'
        self.dist.mkdir()
        self.data = self.home / 'data'
        self.data.mkdir()
        db.migrate(self.data / db.DB_FILENAME)
        self.output = self.home / 'updates.json'
        self.arm = self.dist / f'proxy-workbench-{VERSION}-macos-arm64.dmg'
        self.intel = self.dist / f'proxy-workbench-{VERSION}-macos-x86_64.dmg'
        self.windows = self.dist / f'proxy-workbench-{VERSION}-windows-x64-setup.exe'
        self.arm.write_bytes(dmg())
        self.intel.write_bytes(b'intel' + dmg())
        self.windows.write_bytes(pe())
        (self.dist / 'SHA256SUMS').write_bytes(b'ignored')
        self.key = Ed25519PrivateKey.generate()
        self.public = self.key.public_key().public_bytes_raw().hex()

    def invoke(self, main, args):
        with redirect_stdout(io.StringIO()) as out, redirect_stderr(io.StringIO()) as err:
            status = main(args)
        for value in (self.key.private_bytes_raw().hex(), str(self.home)):
            self.assertNotIn(value, out.getvalue() + err.getvalue())
        result = json.loads(out.getvalue())
        self.assertEqual(status, int(not result['ok']))
        return result

    def issue(self, *, dry=False, prompt=None, public=None):
        args = ['--release-dir', str(self.dist), '--min-data-schema', '1',
                '--max-data-schema', str(db.SCHEMA_VERSION), '--target-data-schema', str(db.SCHEMA_VERSION),
                '--public-key', public or self.public]
        if not dry:
            args += ['--sign', '--output', str(self.output)]
        with patch.object(signer.getpass, 'getpass', side_effect=prompt,
                          return_value=self.key.private_bytes_raw().hex()) as read:
            result = self.invoke(signer.main, args)
            self.assertLessEqual(read.call_count, 1)
            if dry:
                read.assert_not_called()
        return result

    def preview(self, system='darwin', machine='arm64', *, public=None, single=None):
        if single:
            args = ['--manifest', str(single), '--artifact', str(self.arm)]
        else:
            args = ['--catalog', str(self.output), '--release-dir', str(self.dist)]
        args.extend(['--data', str(self.data), '--publisher-key', public or self.public])
        with patch.object(check.sys, 'platform', system), patch.object(check, '_windows_x64_available', return_value=machine.lower() in ('amd64', 'x86_64')), \
                patch.object(check.platform, 'machine', return_value=machine):
            result = self.invoke(__main__.main, ['update-preflight', *args])
        self.assertFalse(result['applied'] or result['backup_created'])
        return result

    def test_dry_run_all_targets_and_standalone_v1_pointer(self):
        before = set(self.home.iterdir())
        dry = self.issue(dry=True)
        self.assertEqual(dry['code'], 'dry_run')
        self.assertEqual(set(dry['fields']['entries']), {self.arm.name, self.intel.name, self.windows.name})
        self.assertEqual(set(self.home.iterdir()), before)
        self.assertEqual(self.issue()['code'], 'signed')
        catalog = json.loads(self.output.read_text())
        self.assertNotIn(self.key.private_bytes_raw().hex(), self.output.read_text())
        for system, machine, artifact in (('darwin', 'arm64', self.arm), ('darwin', 'x86_64', self.intel),
                                          ('win32', 'AMD64', self.windows)):
            result = self.preview(system, machine)
            self.assertEqual(result['code'], 'preview_only')
            self.assertTrue(result['publisher_verified'] and result['package_verified'])
            self.assertEqual(result['artifact'], artifact.name)
            self.assertEqual(result['data_schema'], db.SCHEMA_VERSION)
        self.windows.unlink()
        self.intel.unlink()
        self.assertTrue(self.preview()['ok'])
        pointer = self.home / 'standalone.json'
        pointer.write_text(json.dumps(catalog['entries'][self.arm.name]))
        self.assertTrue(self.preview(single=pointer)['ok'])
        self.assertEqual(self.preview('linux')['code'], 'unsupported_desktop_target')

    def test_bad_release_or_existing_output_refused_before_key_prompt(self):
        def refuse(code):
            self.assertEqual(self.issue(prompt=AssertionError('unexpected key request'))['code'], code)
            self.assertFalse(self.output.exists())
        other = self.dist / 'proxy-workbench-1.0.0-macos-arm64.dmg'
        other.write_bytes(dmg())
        refuse('mixed_release_versions')
        other = other.rename(self.dist / 'proxy-workbench-1.0.0b1-macos-arm64.dmg')
        refuse('unsupported_artifact_name')
        other.unlink()
        self.windows.write_bytes(dmg())
        refuse('unexpected_container')
        for path in (self.arm, self.intel, self.windows):
            path.unlink()
        refuse('no_desktop_artifacts')
        self.arm.write_bytes(dmg())
        self.assertTrue(self.issue()['ok'])
        self.assertEqual(self.preview('win32', 'AMD64')['code'], 'target_not_in_catalog')
        original = self.output.read_bytes()
        self.assertEqual(self.issue(prompt=AssertionError('unexpected key request'))['code'], 'output_exists')
        self.assertEqual(original, self.output.read_bytes())

    def test_wrong_key_and_changed_release_do_not_create_output(self):
        self.assertEqual(self.issue(public='00' * 32)['code'], 'private_key_mismatch')

        def changed(*args, **kwargs):
            self.intel.write_bytes(dmg())
            return self.key.private_bytes_raw().hex()
        self.assertEqual(self.issue(prompt=changed)['code'], 'changed_during_check')
        self.assertFalse(self.output.exists())

    def test_catalog_and_each_pointer_must_verify(self):
        self.assertTrue(self.issue()['ok'])
        original = self.output.read_text()
        with patch.object(check, '_artifact_digest', side_effect=AssertionError('premature package access')):
            self.assertEqual(self.preview(public='00' * 32)['code'], 'publisher_key_mismatch')
            catalog = json.loads(original)
            del catalog['entries'][self.windows.name]
            self.output.write_text(json.dumps(catalog))
            self.assertEqual(self.preview()['code'], 'invalid_publisher_signature')
            # Even a valid outer signature cannot authorize a damaged pointer for another host.
            catalog = json.loads(original)
            catalog['entries'][self.windows.name]['size'] += 1
            message = check._signed_fields(catalog, catalog=True)
            catalog['signature'] = base64.b64encode(self.key.sign(message)).decode()
            self.output.write_text(json.dumps(catalog))
            self.assertEqual(self.preview()['code'], 'invalid_publisher_signature')
            self.output.write_text('{"entries":{},' + original[1:])
            self.assertEqual(self.preview()['code'], 'duplicate_manifest_key')

    def test_package_changes_schema_and_catalog_race(self):
        self.assertTrue(self.issue()['ok'])
        self.arm.write_bytes(b'x' + dmg()[1:])
        self.assertEqual(self.preview()['code'], 'artifact_mismatch')
        self.arm.write_bytes(dmg())
        with patch.object(check, 'PRODUCT_VERSION', VERSION):
            self.assertEqual(self.preview()['code'], 'newer_stable_version_required')
        with patch.object(check, '_database', return_value=db.SCHEMA_VERSION + 1):
            self.assertEqual(self.preview()['code'], 'unsupported_database')

        def replace(data):
            self.output.write_bytes(b'{}')
            return db.SCHEMA_VERSION
        with patch.object(check, '_database', side_effect=replace):
            result = self.preview()
        self.assertEqual(result['code'], 'changed_during_check')
        self.assertFalse(result['publisher_verified'] or result['package_verified'])
