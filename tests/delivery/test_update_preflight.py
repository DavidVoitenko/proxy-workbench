"""Private temporary fixtures only. No signing service, native tool or installer."""
import base64
from contextlib import closing, redirect_stdout
import hashlib
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from proxy_workbench.base.storage import db
from proxy_workbench.desktop import host as desktop
from proxy_workbench.delivery import update_preflight as check
from proxy_workbench.base.branding import PRODUCT_VERSION, PROJECT_URL
from tests.support.offline_guard import offline_network


class SignedFixture(unittest.TestCase):
    def setUp(self):
        attempts = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, attempts, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.data = self.home / 'fixture-data'
        self.data.mkdir()
        self.database = self.data / db.DB_FILENAME
        db.migrate(self.database)
        self.manifest = self.home / 'update.json'
        version = f"{int(PRODUCT_VERSION.split('.')[0]) + 1}.0.0"
        self.artifact = self.home / f'proxy-workbench-{version}-macos-arm64.dmg'
        self.artifact.write_bytes(b'fixture' + b'koly' + bytes(6) + b'\x02\x00' + bytes(500))
        # Deterministic disposable test material, never a deployment trust root.
        self.fixture = Ed25519PrivateKey.from_private_bytes(bytes(range(32)))
        public = self.fixture.public_key().public_bytes_raw()
        self.key = public.hex()
        self.fields = dict(product='proxy-workbench', version=version, channel='stable',
                           min_data_schema=18, max_data_schema=21, target_data_schema=db.SCHEMA_VERSION,
                           url=f'{PROJECT_URL}/releases/download/v{version}/{self.artifact.name}',
                           key_id=hashlib.sha256(public).hexdigest(),
                           size=self.artifact.stat().st_size, sha256=desktop.sha256_file(self.artifact))
        self.sign()

    def sign(self, **overrides):
        payload = dict(self.fields, **overrides)
        raw = json.dumps(payload, sort_keys=True, separators=(',', ':'), ensure_ascii=False).encode()
        digest = self.fixture.sign(b'proxy-workbench-update-v1\0' + raw)
        payload['signature'] = base64.b64encode(digest).decode()
        self.manifest.write_text(json.dumps(payload), encoding='utf-8')
        return payload


class LocalPreview(SignedFixture):
    def preview(self, key=None, *, system='darwin', machine='arm64'):
        args = ['--manifest', str(self.manifest), '--artifact', str(self.artifact), '--data', str(self.data)]
        if key != '':
            args += ['--publisher-key', self.key if key is None else key]
        stream = io.StringIO()
        with patch.object(check.sys, 'platform', system), patch.object(check, '_windows_x64_available', return_value=machine.lower() in ('amd64', 'x86_64')), \
                patch.object(check.platform, 'machine', return_value=machine), \
                patch.object(desktop, 'signature_of', side_effect=AssertionError('unexpected OS tool')), \
                patch.object(desktop, 'apply_update', side_effect=AssertionError('unexpected install')), \
                redirect_stdout(stream):
            exit_code = check.main(args)
        result = json.loads(stream.getvalue())
        self.assertNotIn(str(self.home), stream.getvalue())
        self.assertNotIn(self.key, stream.getvalue())
        self.assertEqual(exit_code, int(not result['ok']))
        self.assertFalse(result['backup_created'])
        self.assertFalse(result['applied'])
        return result

    def test_signed_metadata_matches_actual_bytes_and_no_changes_are_made(self):
        before = {item: item.read_bytes() for item in self.home.rglob('*') if item.is_file()}
        result = self.preview()
        self.assertEqual(result['code'], 'preview_only')
        self.assertTrue(result['publisher_verified'] and result['package_verified'])
        self.assertEqual(result['data_schema'], db.SCHEMA_VERSION)
        self.assertTrue(result['rollback_plan'])
        self.assertEqual(before, {item: item.read_bytes() for item in self.home.rglob('*') if item.is_file()})

    def test_signature_is_independent_of_claims_and_checksums(self):
        self.assertEqual(self.preview('')['code'], 'trusted_public_key_required')
        self.assertEqual(self.preview('00' * 32)['code'], 'publisher_key_mismatch')
        payload = self.sign()
        payload['target_data_schema'] = 19
        self.manifest.write_text(json.dumps(payload), encoding='utf-8')
        self.assertEqual(self.preview()['code'], 'invalid_publisher_signature')
        payload.pop('signature')
        self.manifest.write_text(json.dumps(payload), encoding='utf-8')
        self.assertEqual(self.preview()['code'], 'signed_update_manifest_required')

    def test_substitution_and_invalid_headers_are_detected_even_with_correct_size(self):
        blob = self.artifact.read_bytes()
        self.artifact.write_bytes(b'x' * len(blob))
        self.assertEqual(self.preview()['code'], 'artifact_mismatch')
        self.sign(sha256=desktop.sha256_file(self.artifact))
        self.assertEqual(self.preview()['code'], 'unexpected_container')

    def test_windows_pe_bootstrap_and_platform_mismatch(self):
        self.assertEqual(self.preview(system='linux')['code'], 'unsupported_desktop_target')
        self.assertEqual(self.preview(machine='x86_64')['code'], 'wrong_artifact_pointer')
        version = self.fields['version']
        self.artifact = self.home / f'proxy-workbench-{version}-windows-x64-setup.exe'
        stub = bytearray(256)
        stub[:2], stub[60], stub[64:70], stub[86], stub[88:90] = b'MZ', 64, b'PE\0\0L\1', 2, b'\x0b\x01'
        self.artifact.write_bytes(stub)
        self.sign(url=f'{PROJECT_URL}/releases/download/v{version}/{self.artifact.name}',
                  sha256=desktop.sha256_file(self.artifact), size=len(stub))
        self.assertTrue(self.preview(system='win32', machine='AMD64')['ok'])

    def test_signed_wrong_pointer_and_unsafe_downgrade_are_rejected(self):
        for url in ('file:///other', self.fields['url'] + '?redirect', 'https://other.invalid/private'):
            self.sign(url=url)
            self.assertEqual(self.preview()['code'], 'wrong_artifact_pointer')
        for version in ('1.0.0', PRODUCT_VERSION, '4.0.0rc1'):
            self.sign(version=version)
            self.assertEqual(self.preview()['code'], 'newer_stable_version_required')
        next_schema = db.SCHEMA_VERSION + 1
        for schema in (db.SCHEMA_VERSION - 1, next_schema):
            self.sign(target_data_schema=schema, max_data_schema=next_schema)
            self.assertEqual(self.preview()['code'], 'unsafe_schema_transition')
        self.sign(min_data_schema=next_schema, max_data_schema=next_schema, target_data_schema=next_schema)
        self.assertEqual(self.preview()['code'], 'unsupported_database')

    def test_duplicate_keys_invalid_sha_and_ambiguous_sizes_are_not_accepted(self):
        for fields in (dict(size=True), dict(sha256='zero'), dict(size=1.5), dict(max_data_schema=None)):
            self.sign(**fields)
            self.assertFalse(self.preview()['ok'])
        self.sign()
        raw = self.manifest.read_text(encoding='utf-8')
        self.manifest.write_text('{"channel":"stable",' + raw[1:], encoding='utf-8')
        self.assertEqual(self.preview()['code'], 'duplicate_manifest_key')

    def test_pending_marker_and_corrupt_database_fail_closed(self):
        self.database.write_bytes(b'not SQLite')
        self.assertEqual(self.preview()['code'], 'database_not_verified')
        candidate = desktop.read_manifest(self.manifest)
        self.assertFalse(desktop.schema_compatible(self.data, candidate).compatible)
        (self.data / 'update-state.json.pending').write_text('{}', encoding='utf-8')
        self.assertEqual(self.preview()['code'], 'pending_update')

    def test_artifact_changed_while_inspecting_data_is_no_longer_verified(self):
        def swap(data):
            self.artifact.write_bytes(b'changed after hashing')
            return db.SCHEMA_VERSION
        with patch.object(check, '_database', side_effect=swap):
            result = self.preview()
        self.assertEqual(result['code'], 'changed_during_check')
        self.assertFalse(result['package_verified'])

    def test_known_stop_blocks_offline_preview_while_broken_marker_keeps_preview(self):
        marker = self.data / 'update-rollout.json'
        marker.write_text(json.dumps(dict(restricted='', stopped=[self.fields['version']])), encoding='utf-8')
        result = self.preview()
        self.assertFalse(result['ok'])
        self.assertEqual(result['code'], 'catalog_unpublished')
        marker.write_text('{', encoding='utf-8')
        result = self.preview()
        self.assertTrue(result['ok'])
        self.assertEqual(result['code'], 'preview_only')

    def test_known_stop_survives_simulated_linux_tmp_under_darwin_and_windows_targets(self):
        from proxy_workbench.base import local_files

        marker = self.data / 'update-rollout.json'
        marker.write_text(json.dumps(dict(restricted='', stopped=[self.fields['version']])), encoding='utf-8')

        if os.name == 'posix':
            real_lstat = Path.lstat
            real_is_symlink = Path.is_symlink
            fake_tmp = Path('/tmp/pwb-linux-stop-test/update-rollout.json')

            def linux_lstat(path, *args, **kwargs):
                if path == Path('/private') or str(path).startswith('/private/tmp/pwb-linux-stop-test'):
                    raise FileNotFoundError(str(path))
                if path == Path('/tmp'):
                    return real_lstat(Path('/private/tmp') if Path('/private/tmp').exists() else path)
                if path == fake_tmp.parent:
                    return real_lstat(self.data)
                return real_lstat(path, *args, **kwargs)

            def linux_is_symlink(path):
                if path == Path('/tmp'):
                    return False
                return real_is_symlink(path)

            with (patch.object(local_files.sys, 'platform', 'darwin'),
                  patch.object(Path, 'lstat', linux_lstat),
                  patch.object(Path, 'is_symlink', linux_is_symlink)):
                self.assertEqual(local_files.local_path(fake_tmp), fake_tmp)

            # Also verify preview under darwin target with an unresolved macOS /var path.
            data_path = self.data
            if data_path.parts[:3] == ('/', 'private', 'var'):
                data_path = Path('/var', *data_path.parts[3:])
            self.data = data_path
            result = self.preview(system='darwin', machine='arm64')
            self.assertFalse(result['ok'])
            self.assertEqual(result['code'], 'catalog_unpublished')

        # Windows preview with the same unresolved /var data path must still honor the stop marker.
        version = self.fields['version']
        self.artifact = self.home / f'proxy-workbench-{version}-windows-x64-setup.exe'
        stub = bytearray(256)
        stub[:2], stub[60], stub[64:70], stub[86], stub[88:90] = b'MZ', 64, b'PE\0\0L\1', 2, b'\x0b\x01'
        self.artifact.write_bytes(stub)
        self.sign(url=f'{PROJECT_URL}/releases/download/v{version}/{self.artifact.name}',
                  sha256=desktop.sha256_file(self.artifact), size=len(stub))
        result = self.preview(system='win32', machine='AMD64')
        self.assertFalse(result['ok'])
        self.assertEqual(result['code'], 'catalog_unpublished')


class IsolatedFileTransfer(unittest.TestCase):
    def setUp(self):
        attempts = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, attempts, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.data = self.home / 'data'
        self.data.mkdir()
        (self.data / 'settings').write_bytes(b'old settings')
        self.old = self.home / 'original'
        self.old.write_bytes(b'old')
        self.new = self.home / 'candidate'
        self.new.write_bytes(b'new')
        self.payload = dict(version='4.0.0', url='https://example.invalid/candidate',
                            sha256=desktop.sha256_file(self.new), size=3)
        self.layout = desktop.Layout(self.data, self.home / 'cache', self.home / 'logs',
                                     'per-user', self.data, 'fixture')
        self.plan = desktop.plan_update(self.layout, self.payload, self.new, executable=self.old, platform='linux')
        self.previous = self.home / 'original.previous'

    def test_reject_post_preview_replacement_and_failed_backup_before_install(self):
        self.new.write_bytes(b'bad')
        self.assertFalse(desktop.apply_update(self.plan, execute=True).applied)
        self.new.write_bytes(b'new')
        with patch.object(desktop, '_copy_tree', return_value=None):
            self.assertFalse(desktop.apply_update(self.plan, execute=True).applied)
        self.assertEqual(self.old.read_bytes(), b'old')
        self.assertFalse(self.previous.exists())

    def test_claimed_signature_interpreter_and_installer_are_never_transferred(self):
        for extras, target in ((dict(signature='invented'), self.old), ({}, None)):
            plan = desktop.plan_update(self.layout, dict(self.payload, **extras), self.new,
                                       executable=target, platform='linux')
            self.assertFalse(plan.ready)
        exe = self.home / 'target.exe'
        exe.write_bytes(b'MZ')
        self.assertFalse(desktop.plan_update(self.layout, self.payload, self.new,
                                            executable=exe, platform='linux').ready)

    def test_pending_copy_protects_previous_version_and_verifies_rollback_pair(self):
        self.assertTrue(desktop.apply_update(self.plan, execute=True).ok)
        self.assertEqual(self.previous.read_bytes(), b'old')
        another = desktop.plan_update(self.layout, self.payload, self.new, executable=self.old, platform='linux')
        self.assertFalse(desktop.apply_update(another, execute=True).applied)
        self.assertEqual(self.previous.read_bytes(), b'old')
        (self.plan.backup / 'settings').write_bytes(b'tampered')
        self.assertFalse(desktop.rollback(self.plan, execute=True).rolled_back)
        self.assertEqual(self.old.read_bytes(), b'new')
        self.assertEqual((self.data / 'settings').read_bytes(), b'old settings')
        self.assertEqual(self.previous.read_bytes(), b'old')

    def test_mismatched_pending_pointer_and_damaged_previous_copy_are_refused(self):
        self.assertTrue(desktop.apply_update(self.plan, execute=True).ok)
        pending = self.data / 'update-state.json.pending'
        saved = pending.read_bytes()
        pending.write_text('{"target":"elsewhere"}', encoding='utf-8')
        self.assertFalse(desktop.rollback(self.plan, execute=True).rolled_back)
        pending.write_bytes(saved)
        self.previous.write_bytes(b'wrong')
        self.assertFalse(desktop.rollback(self.plan, execute=True).rolled_back)
        self.assertEqual(self.old.read_bytes(), b'new')

    def test_newer_saved_database_cannot_be_restored_to_the_old_program(self):
        db.migrate(self.data / db.DB_FILENAME)
        plan = desktop.plan_update(self.layout, self.payload, self.new, executable=self.old, platform='linux')
        self.assertTrue(desktop.apply_update(plan, execute=True).ok)
        with closing(db.connect(plan.backup / db.DB_FILENAME)) as conn:
            conn.execute('PRAGMA user_version=999')
        self.assertFalse(desktop.rollback(plan, execute=True).rolled_back)
        self.assertEqual(self.old.read_bytes(), b'new')
        self.assertEqual(self.previous.read_bytes(), b'old')

    def test_failed_program_restore_preserves_new_data_and_previous_copy(self):
        self.assertTrue(desktop.apply_update(self.plan, execute=True).ok)
        (self.data / 'settings').write_bytes(b'new settings')
        move = desktop.os.replace
        def fail(source, target):
            if source == self.previous:
                raise OSError('fixture')
            return move(source, target)
        with patch.object(desktop.os, 'replace', side_effect=fail):
            self.assertFalse(desktop.rollback(self.plan, execute=True).rolled_back)
        self.assertEqual((self.data / 'settings').read_bytes(), b'new settings')
        self.assertEqual(self.old.read_bytes(), b'new')
        self.assertEqual(self.previous.read_bytes(), b'old')
