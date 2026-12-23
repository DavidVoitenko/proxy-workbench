"""Temporary publisher pins for private wheels, signed assets and the Mihomo core."""
import json
import os
from pathlib import Path
import runpy
import sys
import tempfile
import unittest
from unittest.mock import patch

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from proxy_workbench.delivery.catalog import releases as catalog
from tests.delivery.catalog import test_asset_ui169 as review, test_catalog230 as sets
from tests.delivery import test_prepare236 as prepare
from tests.delivery.catalog import test_resumeproxy213 as desktop

ROOT = Path(__file__).resolve().parents[3]


def public_key():
    return Ed25519PrivateKey.generate().public_key().public_bytes_raw()


class BuildInput(unittest.TestCase):
    def test_only_the_verified_public_key_enters_staging(self):
        builder = runpy.run_path(str(ROOT / 'packaging/build_asset_wheel.py'))
        read = builder['read_publisher']
        base = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        key = Ed25519PrivateKey.generate()
        public = key.public_key().public_bytes_raw()
        fingerprint = catalog._sha(public)
        path = base / 'publisher.pub'
        for value in (b'', b'ff', b'-----BEGIN PRIVATE KEY-----', b'x' * 64, b'aa' * 128,
                      key.private_bytes_raw().hex().encode(), public_key().hex().encode()):
            path.write_bytes(value)
            with self.assertRaises(ValueError):
                read(path, fingerprint)
        path.write_bytes(public.hex().upper().encode() + b'\r\n')
        self.assertEqual(read(path, fingerprint), public)
        with self.assertRaises(ValueError):
            read(path, '')
        with self.assertRaises(ValueError):
            read(path.with_suffix('.seed'), fingerprint)
        if os.name == 'posix':
            link = base / 'link.pub'
            link.symlink_to(path)
            with self.assertRaises(ValueError):
                read(link, fingerprint)
        stage = base / 'staged'
        pinned = builder['stage'](stage, public)
        self.assertIn(public.hex().encode(), pinned)
        self.assertNotIn(key.private_bytes_raw().hex().encode(), pinned)
        self.assertEqual((stage / builder['MODULE']).read_bytes(), pinned)
        self.assertIn(builder['MARKER'], (ROOT / builder['MODULE']).read_bytes())
        self.assertIsNone(catalog._BUILTIN_PUBLISHER)


@unittest.skipIf(os.name == 'nt' and sys.version_info < (3, 13), 'private Windows mkdir required')
class PublisherPin(unittest.TestCase):
    def fixture(self, cls):
        fx = cls()
        self.addCleanup(fx.doCleanups)
        fx.setUp()
        return fx

    def pin(self, path):
        public = bytes.fromhex(path.read_text())
        path.rename(path.with_suffix('.saved'))
        self.enterContext(patch.object(catalog, '_BUILTIN_PUBLISHER', public))
        return catalog._sha(public)

    def test_prepare_data_and_core_then_reject_substitution_before_download(self):
        fx = self.fixture(prepare.Preparation)
        app = fx.app
        publisher = self.pin(app.public)

        def plan(*flags):
            status, result = app.invoke('asset-catalog', 'prepare', '--data', app.data, *fx.flags, *flags)
            report = json.loads(result)
            self.assertEqual(status, 0 if report['ok'] else 1, report)
            return report

        first = plan()
        self.assertEqual(first['plan']['assets']['publisher'], publisher)
        self.assertNotEqual(first['plan']['desktop']['key_id'], publisher)
        approval = ('--download', first['download_sha256'])
        app.public.write_text(public_key().hex())
        self.assertEqual(plan(*approval)['code'], 'publisher_changed')
        app.http.assert_not_called()
        app.public.rename(app.home / 'wrong.pub')
        ready = plan(*approval)
        self.assertEqual(ready['code'], 'updates_cached')
        self.assertFalse(app.public.exists())
        app.http.reset_mock()
        self.assertEqual(plan('--verify-cache'), ready)
        app.http.assert_not_called()

    def test_cli_direct_verification_and_explicit_file_conflict(self):
        fx = self.fixture(sets.FilterSet)
        app = fx.app
        fx.publish(7, mirror=True)
        publisher = self.pin(app.public)

        def run(action, *flags):
            status, result = app.invoke('asset-catalog', action, '--version', 7, *flags)
            report = json.loads(result)
            self.assertEqual(status, 0 if report['ok'] else 1, report)
            return report

        fetch = ('--cache', app.cache, '--mirror', 's3:backup-bucket')
        app.public.write_text(public_key().hex())
        self.assertEqual(run('fetch', *fetch, '--public-key-file', app.public)['code'], 'publisher_changed')
        app.http.assert_not_called()
        app.public.rename(app.home / 'other.pub')
        self.assertEqual(run('fetch', *fetch)['publisher'], publisher)
        verify = ('--directory', app.cache / 'v7', '--confirm-sha256', app.pins[7])
        self.assertEqual(run('verify', *verify)['code'], 'catalog_verified')
        self.assertEqual(run('verify', *verify, '--public-key-file', app.public)['code'], 'public_key_missing')
        self.assertEqual(run('verify', *verify, '--bundles', app.data, '--preview')['code'], 'bundle_selection_planned')
        app.public.write_text(public_key().hex())
        self.assertEqual(run('verify', *verify, '--data', app.data, '--preview')['code'], 'publisher_changed')
        self.assertEqual(run('restore-geoip', '--data', app.data, '--confirm-sha256', app.pins[7],
                             '--preview')['code'], 'publisher_changed')
        app.public.write_bytes(app.public.with_suffix('.saved').read_bytes())
        self.assertEqual(run('verify', *verify, '--public-key-file', app.public)['publisher'], publisher)
        with patch.object(catalog, '_BUILTIN_PUBLISHER', b''):
            self.assertEqual(run('verify', *verify, '--public-key-file', app.public)['code'], 'invalid_public_key')
        with patch.object(catalog, '_BUILTIN_PUBLISHER', public_key()):
            self.assertEqual(run('verify', *verify)['code'], 'invalid_catalog_signature')

    def test_desktop_mirror_review_and_local_upload_cannot_replace_pin(self):
        fx = self.fixture(desktop.DesktopCore)
        path = fx.home / 'asset-publisher.pub'
        publisher = self.pin(path)
        for kind in ('core', 'set'):
            self.assertEqual(fx.post(dict(action=kind + '-plan'), kind + '_mirrors')['publisher'], publisher)
        response = fx.server.client.post(review.ROUTE, json=review.release())
        self.assertEqual(response.json(), dict(ok=False, code='publisher_changed'))
        download = fx.download()
        path.write_text(public_key().hex())
        fx.post(download, 'publisher_changed')
        fx.post(dict(action='set-plan'), 'publisher_changed')
        fx.http.assert_not_called()
        path.rename(fx.home / 'other.pub')
        fx.post(fx.download(), 'core_planned')
        fx.install()
        self.assertFalse(fx.live.exists())

    def test_offline_selection_readers_and_restore_follow_pin(self):
        fx = self.fixture(sets.FilterSet)
        fx.publish(7)
        fx.publish(8, mirror=True)
        self.pin(fx.app.public)
        for version in (7, 8):
            if version == 8:
                (fx.app.home / 'v8').rename(fx.app.cache / 'v8')
            plan = fx.update(version)
            self.assertEqual(plan['code'], 'set_planned')
            pin = plan['set_sha256']
            self.assertEqual(fx.update(version, '--apply-set', pin)['code'], 'set_applied')
            fx.read(version)
        restore = fx.restore(pin)
        self.assertEqual(fx.restore(pin, '--restore-sha256', restore['restore_sha256'])['code'], 'set_restored')
        fx.read(7)
        fx.app.public.write_text(public_key().hex())
        fx.read()
        fx.app.http.assert_not_called()
