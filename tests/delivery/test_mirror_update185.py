"""Public CLI to Desktop's local package verifier. No network, OS tools or installer."""
import base64
from contextlib import redirect_stderr
import io
import json
import os
import sys
import unittest
from unittest.mock import patch

from proxy_workbench import __main__ as entry
from proxy_workbench.base.storage import db
from proxy_workbench.desktop.updates import desktop as updates
from proxy_workbench.delivery import update_preflight as check
from proxy_workbench.workspace import transfer
from tests.delivery import test_update_mirrors170 as mirrors


@unittest.skipIf(os.name == 'nt' and sys.version_info < (3, 13), 'private Windows mkdir required')
class MirrorHandoff(unittest.TestCase):
    def setUp(self):
        self.fx = mirrors.UpdateMirrors()
        self.addCleanup(self.fx.doCleanups)
        self.fx.setUp()
        self.data = self.fx.home / 'stopped'
        self.data.mkdir(mode=0o700)
        self.key = self.data / updates.PUBLIC_KEY
        self.key.write_text(self.fx.public + '\n', encoding='ascii')
        self.database = self.data / db.DB_FILENAME
        db.migrate(self.database)
        self.folder = self.data / updates.DIRECTORY
        self.catalog = self.folder / updates.CATALOG
        self.state = self.data / updates.STATE_NAME

    def fetch(self):
        self.assertEqual(self.fx.fetch()['code'], 'update_fetched')
        self.fx.transport.side_effect = AssertionError('staging must be offline')
        self.package = self.folder / self.fx.name

    def stage(self, *extra, pin=None, version=None):
        return self.fx.cli('--stage-version', version or self.fx.version, '--data', self.data,
                           '--cache', self.fx.cache, '--confirm-sha256', pin or mirrors.digest(self.fx.catalog), *extra)

    def verify_desktop(self):
        result, signed = updates._inspect(self.data, check.PRODUCT_VERSION)
        self.assertTrue(result['available'])
        self.assertEqual(signed, json.loads(self.fx.catalog))
        verified, _ = updates._inspect(self.data, check.PRODUCT_VERSION, expected=(signed, self.fx.name))
        self.assertEqual(verified['code'], 'package_verified')
        self.assertNotIn('install_token', verified)
        self.assertNotIn('_pins', verified)

    def test_mac_handoff_preserves_workspace_and_requires_desktop_checks(self):
        before = {p: p.read_bytes() for p in self.data.iterdir()}
        self.fetch()
        self.assertFalse(self.folder.exists())
        report = self.stage('--publisher-key', self.fx.public.upper())
        self.assertEqual(report['code'], 'update_staged')
        self.assertTrue(report['publisher_verified'] and report['package_verified'])
        self.assertFalse(report['backup_created'])
        self.assertEqual(report['next_action'], 'verify_local_package')
        self.assertEqual(report['data_schema'], db.SCHEMA_VERSION)
        self.assertEqual(report['catalog_sha256'], mirrors.digest(self.fx.catalog))
        self.assertEqual(report['sha256'], mirrors.digest(self.fx.assets[self.fx.name]))
        self.assertEqual(report['size'], len(self.fx.assets[self.fx.name]))
        self.assertEqual({p.name for p in self.folder.iterdir()}, {self.fx.name, updates.CATALOG})
        self.assertFalse(self.package.samefile(self.fx.target / self.fx.name))
        self.assertFalse(self.catalog.samefile(self.fx.target / updates.CATALOG))
        self.assertEqual(before, {p: p.read_bytes() for p in self.data.iterdir() if p != self.folder})
        self.verify_desktop()

    def test_windows_resumes_after_package_publication_and_retries_without_replacement(self):
        check.sys.platform = 'win32'
        self.fx.machine.return_value = 'AMD64'
        self.fx.name = check._target(self.fx.version)
        self.fetch()
        with patch.object(transfer, '_publish_file', side_effect=OSError('PRIVATE')):
            self.assertFalse(self.stage()['ok'])
        stamp = check._stamp(self.package)
        self.assertFalse(self.catalog.exists())
        self.assertTrue(self.stage()['ok'])
        self.assertEqual(check._stamp(self.package), stamp)
        catalog_stamp = check._stamp(self.catalog)
        self.assertTrue(self.stage()['ok'])
        self.assertEqual(check._stamp(self.catalog), catalog_stamp)
        self.verify_desktop()

    def test_requires_explicit_pinned_offline_action_and_local_trust_anchor(self):
        self.fetch()
        args = ['update-preflight', '--stage-version', self.fx.version, '--cache', str(self.fx.cache),
                '--data', str(self.data)]
        for extra in ([], ['--confirm-sha256', 'PRIVATE', '--mirror', 's3:test-bucket'],
                      ['--confirm-sha256', 'PRIVATE', '--create-recovery', 'PRIVATE']):
            with self.assertRaises(SystemExit) as exc, redirect_stderr(io.StringIO()) as err:
                entry.main([*args, *extra])
            self.assertEqual(exc.exception.code, 2)
            self.assertNotIn('PRIVATE', err.getvalue())
        self.assertEqual(self.stage(pin='0' * 64)['code'], 'catalog_mismatch')
        self.assertEqual(self.stage('--publisher-key', 'ef' * 32)['code'], 'publisher_key_mismatch')
        self.key.unlink()
        self.assertEqual(self.stage('--publisher-key', self.fx.public)['code'], 'trusted_public_key_required')
        self.assertFalse(self.folder.exists())

    def test_revalidates_all_signatures_size_digest_and_platform(self):
        self.fetch()
        source = self.fx.target / self.fx.name
        original = source.read_bytes()
        for bad in (original[:-1], b'x' * len(original)):
            source.write_bytes(bad)
            self.assertEqual(self.stage()['code'], 'artifact_mismatch')
        source.write_bytes(original)
        self.fx.machine.return_value = 'other'
        self.assertEqual(self.stage()['code'], 'unsupported_desktop_target')
        self.fx.machine.return_value = 'arm64'
        signed = json.loads(self.fx.catalog)
        other = next(k for k in signed['entries'] if k != self.fx.name)
        signed['entries'][other]['size'] += 1
        signed['signature'] = base64.b64encode(self.fx.key.sign(check._signed_fields(signed, catalog=True))).decode()
        raw = json.dumps(signed).encode()
        (self.fx.target / updates.CATALOG).write_bytes(raw)
        self.assertEqual(self.stage(pin=mirrors.digest(raw))['code'], 'invalid_publisher_signature')
        self.assertFalse(self.folder.exists())

    def test_refuses_rollback_from_cache_or_desktop_and_running_or_missing_database(self):
        self.fetch()
        self.assertEqual(self.stage(version=mirrors.release(1))['code'], 'latest_cached_version_required')
        state = updates._load(self.state)
        self.state.write_text(json.dumps(dict(state, highest=mirrors.release(1))), encoding='ascii')
        self.assertEqual(self.stage()['code'], 'catalog_rollback')
        self.state.unlink()
        lock = self.data / 'desktop-instance.lock'
        lock.write_bytes(b'busy')
        self.assertEqual(self.stage()['code'], 'instance_running')
        lock.unlink()
        self.database.unlink()
        self.assertEqual(self.stage()['code'], 'database_required')
        self.assertFalse(self.folder.exists())

    def test_rejects_conflicting_destination_and_late_substitution(self):
        self.fetch()
        self.folder.mkdir(mode=0o700)
        self.catalog.write_bytes(b'unrelated')
        self.catalog.chmod(0o600)
        self.assertEqual(self.stage()['code'], 'catalog_mismatch')
        self.assertEqual(self.catalog.read_bytes(), b'unrelated')
        self.catalog.unlink()
        original = check._verify_package

        def swap(path, candidate):
            stamp = original(path, candidate)
            if path.parent.name.startswith('.pwb-kit-'):
                self.key.write_text('0' * 64, encoding='ascii')
            return stamp

        with patch.object(check, '_verify_package', side_effect=swap):
            self.assertEqual(self.stage()['code'], 'changed_during_check')
        self.assertEqual(list(self.folder.iterdir()), [])

    def test_links_and_competing_installer_are_never_replaced(self):
        self.fetch()
        self.folder.mkdir(mode=0o700)
        os.link(self.fx.target / self.fx.name, self.package)
        self.assertEqual(self.stage()['code'], 'unsafe_path')
        self.assertFalse(self.catalog.exists())
        self.package.unlink()
        original = os.link

        def compete(src, dst, **kwargs):
            self.package.write_bytes(b'keep me')
            return original(src, dst, **kwargs)

        with patch.object(os, 'link', side_effect=compete):
            self.assertEqual(self.stage()['code'], 'output_exists')
        self.assertFalse(self.catalog.exists())
        self.assertEqual(self.package.read_bytes(), b'keep me')
