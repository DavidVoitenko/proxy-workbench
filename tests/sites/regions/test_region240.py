"""Signed bucket recommendations and approval through the ordinary offline CLI."""
from contextlib import redirect_stdout
import hashlib
import io
import json
import os
import sys
import unittest
from unittest.mock import patch

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from proxy_workbench import __main__ as app
from proxy_workbench.delivery.catalog import releases as asset_catalog
from proxy_workbench.base import local_files as corporate_bundle
from proxy_workbench.sites.regions import presets
from proxy_workbench.delivery.catalog import bundles
from proxy_workbench.delivery.pipx_update import _json, _sha
from tests.sites.regions import test_region236 as batch, test_region_presets137 as module


@unittest.skipIf(os.name == 'nt' and sys.version_info < (3, 13), 'private Windows mkdir required')
class RegionalMirrors(unittest.TestCase):
    release = batch.BatchRegionTests.release
    catalog = batch.BatchRegionTests.catalog
    cli = batch.BatchRegionTests.cli

    def setUp(self):
        batch.BatchRegionTests.setUp(self)
        self.data.mkdir(mode=0o700)
        self.path = self.data / 'asset-mirrors.json'
        self.plan = dict(version=8, catalog_sha256='1' * 64, mirrors=['s3:previous'])
        self.original = json.dumps(self.plan).encode()
        self.path.write_bytes(self.original)
        self.publisher = self.data / 'asset-publisher.pub'
        self.asset_key = Ed25519PrivateKey.generate()
        self.public = self.asset_key.public_key().public_bytes_raw()
        self.publisher.write_text(self.public.hex())
        self.countries = json.loads(self.catalog(5).read_bytes())['countries']
        self.mirrors = ['gcs:de-first', 's3:de-second']
        self.countries['DE']['asset_mirrors'] = self.mirrors
        self.countries['NL']['asset_mirrors'] = self.mirrors[::-1]
        self.release(6, countries=self.countries)
        self.cli('--confirm')
        self.command = ['region-presets', 'asset-mirrors', '--data', str(self.data), '--public-key', self.key]
        self.de = ('--country', 'de', '--language', 'ru')

    def prepare(self):
        text = io.StringIO()
        with redirect_stdout(text):
            self.assertEqual(app.main(['asset-catalog', 'prepare', '--data', str(self.data), '--data-set']), 0)
        result = json.loads(text.getvalue())
        self.assertEqual(result['code'], 'preparation_planned')
        return result

    def test_review_and_replace_only_roots_then_read_through_preparation(self):
        before = self.prepare()
        files = set(self.data.iterdir())
        shown = presets.show(self.data, 'DE', self.key)
        self.assertEqual(shown['asset_mirrors'], self.mirrors)
        preview = self.cli(*self.de)
        self.assertEqual(set(self.data.iterdir()), files)
        self.assertEqual(self.path.read_bytes(), self.original)
        self.assertEqual(preview['warning'], 'Проверьте.')
        self.assertEqual(preview['previous_sha256'], hashlib.sha256(self.original).hexdigest())
        expected = dict(self.plan, mirrors=self.mirrors)
        self.assertEqual(preview['plan'], expected)
        token = ('--confirm-mirrors', preview['preview_sha256'])
        self.cli('--country', 'NL', '--language', 'ru', *token, error='plan_changed')
        self.cli(*self.de, '--allow-download', error='invalid_arguments')
        self.cli(*self.de, *token, *token, error='invalid_arguments')
        self.cli(*self.de, '--mirror', 's3:replacement', error='invalid_arguments')
        self.assertEqual(self.cli(*self.de, *token)['status'], 'applied')
        self.assertEqual(json.loads(self.path.read_bytes()), expected)
        self.assertEqual(set(self.data.iterdir()), files)
        after = self.prepare()
        self.assertEqual(after['plan']['assets'], dict(expected, publisher=_sha(self.public)))
        self.assertNotEqual(after['download_sha256'], before['download_sha256'])
        self.cli(*self.de, *token, error='plan_changed')
        fresh = self.cli(*self.de)
        self.assertFalse(fresh['changed'])
        self.assertEqual(self.cli(*self.de, '--confirm-mirrors', fresh['preview_sha256'])['status'], 'unchanged')

    def test_builtin_asset_publisher_and_independent_regional_confirmation(self):
        self.publisher.rename(self.publisher.with_suffix('.saved'))
        with patch.object(asset_catalog, '_BUILTIN_PUBLISHER', self.public):
            review = self.cli(*self.de)
            self.assertEqual(review['asset_publisher_sha256'], _sha(self.public))
            apply = (*self.de, '--confirm-mirrors', review['preview_sha256'])
            self.assertEqual(self.cli(*apply)['status'], 'applied')
            self.assertEqual(self.prepare()['plan']['assets']['mirrors'], self.mirrors)
            self.assertFalse(self.publisher.exists())
            self.publisher.write_text('00' * 32)
            self.cli(*self.de, error='publisher_changed')

    def test_sign_and_preview_mirror_only_change_then_refuse_tampering(self):
        self.countries['DE']['asset_mirrors'].reverse()
        doc = json.loads(self.release(7, countries=self.countries).read_bytes())
        del doc['signature']
        unsigned = self.root / 'input'
        unsigned.write_bytes(_json(doc))
        signed = self.source / 'update.json'
        self.command = ['region-presets', 'sign', str(unsigned), '--public-key', self.key]
        seed = self.signer.private_bytes_raw().hex().encode()
        with patch('sys.stdin', io.TextIOWrapper(io.BytesIO(seed))):
            self.cli('--key-stdin', '--output', str(signed))
        preview = presets.update(self.data, self.source, self.key, preview=True)
        self.assertTrue(preview['changes']['DE']['asset_mirrors_changed'])
        self.assertEqual(preview['changed'], ['DE'])
        self.assertNotIn('de-first', json.dumps(preview))
        signed.write_bytes(signed.read_bytes().replace(b'de-first', b'zz-first'))
        with self.assertRaisesRegex(presets.PresetError, '^invalid_signature$'):
            presets.verify(signed, self.key)
        self.assertEqual(self.path.read_bytes(), self.original)

    def test_only_distinct_bucket_names_and_no_unrequested_invalid_entries(self):
        for value in (None, [], 's3:abc', ['github'], ['gcs:abc'] * 2, [True],
                      ['s3:abc', 's3:def', 's3:ghi', 'gcs:jkl'], ['s3:127.0.0.1'],
                      ['https://example.org/PRIVATE'], ['gcs:bucket?PRIVATE'], ['s3:a/b'],
                      ['jsdelivr:org/repo@' + '1'*40], [{'name': 's3:abc', 'key': 'PRIVATE'}]):
            with self.subTest(value=value):
                self.countries['NL']['asset_mirrors'] = value
                candidate = self.release(7, countries=self.countries)
                with self.assertRaisesRegex(presets.PresetError, '^invalid_asset_mirrors$'):
                    presets.verify(candidate, self.key)
        presets.install(self.data, self.catalog(7), self.key, confirmed=True)
        self.cli(*self.de, error='asset_mirrors_unavailable')
        self.assertEqual(self.path.read_bytes(), self.original)

    def test_review_binds_exact_local_plan_both_publishers_and_latest_release(self):
        def confirm():
            return (*self.de, '--confirm-mirrors', self.cli(*self.de)['preview_sha256'])

        args = confirm()
        self.path.write_bytes(self.original + b' ')
        self.cli(*args, error='plan_changed')
        args = confirm()
        self.publisher.write_text('2'*64)
        self.cli(*args, error='plan_changed')
        args = confirm()
        pinned = self.data / 'region-publisher.pub'
        pinned.write_text('3'*64)
        self.cli(*args, error='invalid_publisher')
        pinned.write_text(self.key)
        presets.install(self.data, self.release(7, countries=self.countries), self.key, confirmed=True)
        self.cli(*args, error='plan_changed')
        args = confirm()
        with patch.object(presets, '_clock', side_effect=[self.now, self.now + 600]):
            self.cli(*args, error='expired')
        self.assertEqual(self.path.read_bytes(), self.original + b' ')

    def test_concurrent_edit_and_storage_failure_leave_owners_file_in_place(self):
        args = (*self.de, '--confirm-mirrors', self.cli(*self.de)['preview_sha256'])
        with patch.object(presets.os, 'replace', side_effect=OSError):
            self.cli(*args, error='storage_error')
        self.assertEqual(self.path.read_bytes(), self.original)
        write = corporate_bundle._write
        edited = _json(dict(self.plan, version=9))

        def race(*params):
            write(*params)
            self.path.write_bytes(edited)

        with patch.object(corporate_bundle, '_write', side_effect=race):
            self.cli(*args, error='plan_changed')
        self.assertEqual(self.path.read_bytes(), edited)
        self.assertFalse(list(self.data.glob('.pwb-*')))

    @unittest.skipUnless(os.name == 'posix', 'POSIX links and permissions')
    def test_do_not_follow_unsafe_owner_plan(self):
        saved = self.path.rename(self.root / 'saved')
        self.path.symlink_to(saved)
        self.cli(*self.de, error='unsafe_path')
        self.path.unlink()
        self.path.hardlink_to(saved)
        self.cli(*self.de, error='unsafe_path')
        self.assertEqual(saved.read_bytes(), self.original)

    def test_module_entry_refuses_a_stale_plan_after_cache_removal(self):
        cli = module.RegionalPresetTests.cli
        args = ('asset-mirrors', '--data', self.data, *self.de)
        preview = cli(self, *args)
        active = dict(version=8, catalog_sha256=self.plan['catalog_sha256'])
        state = dict(format=bundles._FORMAT, publisher=_sha(self.public), highest=9, active=active, previous=None)
        selection = self.data / 'signed-bundles.json'
        selection.write_bytes(_json(state))
        selection.chmod(0o600)
        cli(self, *args, '--confirm-mirrors', preview['preview_sha256'], failure='version_not_newer')
        self.assertEqual(self.path.read_bytes(), self.original)

    def test_require_owner_plan_and_keep_cached_floor_even_when_expired(self):
        self.path.rename(self.root / 'saved')
        self.cli(*self.de, error='mirror_plan_required')
        self.path.write_bytes(b'{}')
        self.cli(*self.de, error='invalid_mirror_plan')
        self.path.write_bytes(self.original)
        cache = self.data / 'signed-assets' / 'v9'
        cache.parent.mkdir(mode=0o700)
        cache.mkdir(mode=0o700)
        raw = _json(dict(format='proxy-workbench-assets-v1', publisher=_sha(self.public),
                         issued_at=self.now - 600, expires_at=self.now - 1, version=9,
                         assets=dict(geoip=dict(size=1, sha256='0'*64))))
        (cache / 'catalog.json').write_bytes(raw)
        (cache / 'catalog.sig').write_bytes(self.asset_key.sign(asset_catalog._DOMAIN + raw))
        self.cli(*self.de, error='version_not_newer')
        self.assertEqual(self.path.read_bytes(), self.original)
