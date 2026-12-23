"""Public pair updater with temporary signed releases and fake GCS/S3."""
import json
import os
import sys
import unittest
from unittest.mock import patch

from proxy_workbench.delivery.catalog import releases as catalog
from tests.delivery.catalog import test_asset_bundles192 as fixture
from tests.proxies.results import test_check_bundle as checks
from tests.proxies.sources import test_source_bundle as sources


_MIRRORS = ('--mirror', 'gcs:first-bucket', '--mirror', 's3:backup-bucket')


@unittest.skipIf(os.name == 'nt' and sys.version_info < (3, 13), 'private Windows mkdir required')
class PairUpdate(unittest.TestCase):
    def setUp(self):
        self.app = fixture.SignedBundles()
        self.addCleanup(self.app.doCleanups)
        self.app.setUp()

    def publish(self, version, *, pair=True):
        app = self.app
        source = app.home / 'sources.json'
        source.write_bytes(sources.document(dict(sources.ROW, url=sources.ROW['url'] + f'/v{version}')))
        check = app.home / 'checks.json'
        check.write_bytes(checks._dump(checks._base_bundle()))
        result = app.asset('create', version, '--output', app.home / f'v{version}', '--key-stdin',
                           '--asset', 'source_bundle', source, *(['--asset', 'check_bundle', check] if pair else []))
        app.pins[version] = result['catalog_sha256']

    def update(self, version, *options, pin=None):
        app = self.app
        args = ['asset-catalog', 'update-bundles', '--data', app.data, '--version', version]
        if pin != '':
            args.extend(['--confirm-sha256', pin or app.pins[version]])
        status, text = app.invoke(*args, *options)
        for value in (str(app.home), sources.MARKER, 'service.invalid', 'backup-bucket'):
            self.assertNotIn(value, text)
        result = json.loads(text)
        self.assertEqual(status, 0 if result['ok'] else 1)
        return result

    def test_preview_fetch_then_offline_selection_and_exact_rollback(self):
        app = self.app
        self.publish(7)
        plan = self.update(7, '--preview', *_MIRRORS)
        self.assertEqual(plan['code'], 'bundle_selection_planned')
        self.assertEqual(plan['preview']['source_bundle']['unique'], 1)
        self.assertIsNone(plan['bundle_changes']['source_bundle']['before'])
        self.assertFalse(app.selection.exists())
        self.assertTrue(app.http.called)
        app.http.reset_mock()
        self.assertEqual(self.update(7, '--preview', *_MIRRORS), plan)
        applied = self.update(7, '--select-bundles', plan['select_sha256'])
        self.assertEqual(applied['current'], dict(version=7, catalog_sha256=app.pins[7]))
        app.http.assert_not_called()
        self.publish(8)
        update = self.update(8, '--preview', *_MIRRORS)
        self.assertEqual(update['current'], applied['current'])
        for kind in ('source_bundle', 'check_bundle'):
            change = update['bundle_changes'][kind]
            self.assertEqual(change['before'], applied['assets'][kind]['sha256'])
            self.assertEqual(change['after'], update['assets'][kind]['sha256'])
            self.assertEqual(change['before'] == change['after'], kind == 'check_bundle')
        app.http.reset_mock()
        done = self.update(8, '--select-bundles', update['select_sha256'])
        self.assertEqual(done['code'], 'bundles_selected')
        self.assertEqual(done['previous'], applied['current'])
        for kind in ('source-bundle', 'check-bundle'):
            self.assertEqual(app.invoke(kind, 'preview', '@signed', '--data', app.data)[0], 0)
        self.assertEqual(self.update(7, '--preview')['code'], 'version_not_newer')
        restore = app.choose(7)['restore_sha256']
        self.assertEqual(app.choose(7, '--restore-bundles', restore)['current'], applied['current'])
        self.assertEqual(self.update(8, '--preview')['code'], 'version_not_newer')
        app.http.assert_not_called()

    def test_interrupted_before_and_after_atomic_switch(self):
        app = self.app
        app.select(7)
        original = app.selection.read_bytes()
        self.publish(8)
        stage = app.cache / ('.pwb-kit-' + 'a' * 32)
        stage.mkdir(mode=0o700)
        (stage / 'catalog.json').write_bytes(b'partial')
        plan = self.update(8, '--preview', *_MIRRORS)
        app.http.reset_mock()
        token = plan['select_sha256']
        with patch.object(os, 'replace', side_effect=OSError):
            self.assertFalse(self.update(8, '--select-bundles', token)['ok'])
        self.assertEqual(app.selection.read_bytes(), original)
        self.assertEqual(self.update(8, '--preview'), plan)
        replace = os.replace

        def interrupted(*args, **kwargs):
            replace(*args, **kwargs)
            raise KeyboardInterrupt

        with patch.object(os, 'replace', side_effect=interrupted), self.assertRaises(KeyboardInterrupt):
            self.update(8, '--select-bundles', token)
        current = self.update(8, '--preview', *_MIRRORS)
        self.assertEqual(current['code'], 'bundles_current')
        self.assertEqual(current['current']['version'], 8)
        self.assertEqual(current['previous']['version'], 7)
        self.assertNotIn('select_sha256', current)
        self.assertEqual(self.update(8, '--select-bundles', token)['code'], 'version_not_newer')
        app.http.assert_not_called()

    def test_incomplete_release_and_wrong_pin_never_publish(self):
        app = self.app
        app.select(7)
        original = app.selection.read_bytes()
        self.publish(8, pair=False)
        self.assertEqual(self.update(8, '--preview', *_MIRRORS, pin='')['code'], 'catalog_pin_required')
        self.assertEqual(self.update(8, '--select-bundles', '0' * 64, *_MIRRORS)['code'], 'preview_required')
        self.assertFalse(self.update(8, '--preview')['ok'])
        app.http.assert_not_called()
        self.assertEqual(self.update(8, '--preview', *_MIRRORS, pin='0' * 64)['code'], 'catalog_mismatch')
        self.assertEqual(self.update(8, '--preview', *_MIRRORS)['code'], 'check_bundle_unavailable')
        self.assertFalse((app.cache / 'v8').exists())
        self.assertEqual(app.selection.read_bytes(), original)

    def test_approval_is_bound_to_both_revisions_and_rechecks_local_data(self):
        app = self.app
        app.select(7)
        app.fetch(8)
        app.fetch(9)
        stale = self.update(9, '--preview')['select_sha256']
        self.assertEqual(self.update(8, '--select-bundles', stale)['code'], 'install_plan_mismatch')
        self.assertTrue(self.update(8, '--select-bundles', self.update(8, '--preview')['select_sha256'])['ok'])
        original = app.selection.read_bytes()
        self.assertEqual(self.update(9, '--select-bundles', stale)['code'], 'install_plan_mismatch')
        plan = self.update(9, '--preview')
        token = plan['select_sha256']
        with patch.object(catalog.time, 'time', return_value=plan['expires_at']):
            self.assertEqual(self.update(9, '--select-bundles', token)['code'], 'catalog_expired')
        for path, error in [('v8/catalog.sig', 'invalid_catalog_signature'), ('v9/catalog.sig', 'invalid_catalog_signature'),
                            ('v9/source_bundle.json', 'asset_mismatch'), ('v9/check_bundle.json', 'asset_mismatch')]:
            file = app.cache / path
            raw = file.read_bytes()
            file.write_bytes(raw[:-1] + bytes([raw[-1] ^ 1]))
            self.assertEqual(self.update(9, '--select-bundles', token)['code'], error)
            file.write_bytes(raw)
        self.assertEqual(app.selection.read_bytes(), original)
        app.http.assert_not_called()
