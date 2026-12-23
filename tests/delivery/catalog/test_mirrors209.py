"""One reviewed release for @signed sources, checks and GeoIP, using simulated HTTPS."""
import json
import os
import sys
import unittest
from unittest.mock import patch

from proxy_workbench.delivery.catalog import releases as catalog, bundles
from proxy_workbench.delivery.catalog import geoip as country_db
from proxy_workbench.proxies.checks.geography import geo, geoip
from tests.delivery.catalog import test_asset_bundles192 as fixture, test_asset_catalog149 as fixtures
from tests.proxies.results import test_check_bundle as checks
from tests.proxies.checks.geography import test_signed_geo187 as countries
from tests.proxies.sources import test_source_bundle as sources


_MIRRORS = ('--mirror', 'gcs:first-bucket', '--mirror', 's3:backup-bucket')
_PREVIEW = ('--preview', '--resume', *_MIRRORS)


@unittest.skipIf(os.name == 'nt' and sys.version_info < (3, 13), 'private Windows mkdir required')
class SetUpdate(unittest.TestCase):
    def setUp(self):
        for call in ('socket.getaddrinfo', 'socket.socket.connect', 'subprocess.Popen'):
            self.enterContext(patch(call, side_effect=AssertionError(call)))
        self.app = fixture.SignedBundles()
        self.addCleanup(self.app.doCleanups)
        self.app.setUp()
        self.database = geoip.default_path(self.app.data)

    def publish(self, version, omit=None):
        app = self.app
        contents = dict(source_bundle=sources.document(sources.ROW),
                        check_bundle=checks._dump(checks._base_bundle()),
                        geoip=countries.country('DE' if version == 7 else 'FR'))
        assets = []
        for kind, body in contents.items():
            if kind != omit:
                path = app.home / kind
                path.write_bytes(body)
                assets.extend(['--asset', kind, path])
        created = app.asset('create', version, '--output', app.home / f'v{version}', '--key-stdin', *assets)
        app.pins[version] = created['catalog_sha256']

    def update(self, version, *options):
        app = self.app
        rc, text = app.invoke('asset-catalog', 'update-set', '--data', app.data, '--version', version,
                              '--confirm-sha256', app.pins[version], *options)
        for marker in (str(app.home), sources.MARKER, 'service.invalid', '192.0.2.', 'backup-bucket'):
            self.assertNotIn(marker, text)
        result = json.loads(text)
        self.assertEqual(rc, 0 if result['ok'] else 1)
        return result

    def install(self):
        self.publish(7)
        plan = self.update(7, '--preview', *_MIRRORS)
        self.assertEqual(self.update(7, '--apply-set', plan['set_sha256'])['code'], 'set_applied')
        self.app.http.reset_mock()

    def test_interruption_reuses_signed_objects_then_applies_offline(self):
        app = self.app
        self.install()
        original = app.selection.read_bytes()
        self.publish(8)

        def stop(host, path, deadline):
            if path.endswith('/source_bundle.json'):
                return fixtures.Response(status=503)
            return app.reply(host, path, deadline)

        app.http.side_effect = stop
        self.assertEqual(self.update(8, *_PREVIEW)['code'], 'download_failed')
        self.assertFalse((app.cache / 'v8').exists())
        self.assertEqual(app.selection.read_bytes(), original)
        self.assertEqual(self.database.read_bytes(), countries.country('DE'))
        app.http.side_effect = app.reply
        app.http.reset_mock()
        plan = self.update(8, *_PREVIEW)
        self.assertEqual(plan['code'], 'set_planned')
        self.assertEqual(plan['reused_assets'], ['check_bundle', 'geoip'])
        self.assertEqual([(c.args[0], c.args[1].split('/')[-1]) for c in app.http.call_args_list],
                         [('storage.googleapis.com', 'source_bundle.json'), ('s3.amazonaws.com', 'source_bundle.json')])
        self.assertEqual(plan['geoip']['previous_sha256'], catalog._sha(countries.country('DE')))
        self.assertEqual(plan['bundles']['current']['version'], 7)
        self.assertEqual(plan['preview']['geoip']['ipv4_ranges'], 1)
        self.assertNotIn('select_sha256', plan['bundles'])
        self.assertNotIn('install_sha256', plan['geoip'])
        app.http.reset_mock()
        self.assertEqual(self.update(8, '--preview')['set_sha256'], plan['set_sha256'])
        done = self.update(8, '--apply-set', plan['set_sha256'])
        self.assertEqual(done['code'], 'set_applied')
        self.assertEqual(done['bundles']['current']['version'], 8)
        self.assertEqual(done['geoip']['code'], 'geoip_installed')
        self.assertEqual(geoip.CountryDB.from_file(self.database).lookup('192.0.2.1'), 'FR')
        self.assertEqual(geo.database_status(self.database).version, 'catalog-v8')
        for command in ('source-bundle', 'check-bundle'):
            self.assertEqual(app.invoke(command, 'preview', '@signed', '--data', app.data)[0], 0)
        self.assertEqual(self.update(8, '--preview')['code'], 'set_current')
        self.assertEqual(self.update(7, '--preview')['code'], 'version_not_newer')
        app.http.assert_not_called()

    def test_refuse_each_missing_kind_before_object_download(self):
        app = self.app
        self.install()
        before = app.selection.read_bytes()
        for version, missing in enumerate(('geoip', 'check_bundle', 'source_bundle'), 8):
            self.publish(version, omit=missing)
            self.assertEqual(self.update(version, *_PREVIEW)['code'], missing + '_unavailable')
            self.assertTrue(all(c.args[1].endswith(('catalog.json', 'catalog.sig'))
                                for c in app.http.call_args_list))
            self.assertFalse((app.cache / f'v{version}').exists())
            self.assertFalse(list(app.cache.glob('.pwb-resume-*')))
        self.assertEqual(app.selection.read_bytes(), before)
        self.assertEqual(self.database.read_bytes(), countries.country('DE'))

    def test_stale_database_or_selection_and_corrupt_release_cannot_apply(self):
        app = self.app
        self.publish(7)
        plan = self.update(7, *_PREVIEW)
        app.http.reset_mock()
        approve = ('--apply-set', plan['set_sha256'])
        self.assertEqual(self.update(7, *approve, *_MIRRORS)['code'], 'preview_required')
        self.assertEqual(self.update(7, '--apply-set', app.pins[7])['code'], 'install_plan_mismatch')
        self.assertFalse(self.database.parent.exists())
        self.database.parent.mkdir()
        self.database.write_bytes(countries.country('NL'))
        self.assertEqual(self.update(7, *approve)['code'], 'install_plan_mismatch')
        self.assertFalse(app.selection.exists())
        stale = self.update(7, '--preview')['set_sha256']
        app.choose(7, '--select-bundles', app.choose(7)['select_sha256'])
        self.assertEqual(self.update(7, '--apply-set', stale)['code'], 'install_plan_mismatch')
        fresh = self.update(7, '--preview')['set_sha256']
        for name, code in [('catalog.sig', 'invalid_catalog_signature'), (geoip.DB_NAME, 'asset_mismatch'),
                           ('source_bundle.json', 'asset_mismatch'), ('check_bundle.json', 'asset_mismatch')]:
            path = app.cache / 'v7' / name
            raw = path.read_bytes()
            path.write_bytes(raw[:-1])
            self.assertEqual(self.update(7, '--apply-set', fresh)['code'], code)
            path.write_bytes(raw)
        self.assertEqual(self.database.read_bytes(), countries.country('NL'))
        self.assertEqual(self.update(7, '--apply-set', fresh)['code'], 'set_applied')
        self.assertEqual(self.database.read_bytes(), countries.country('DE'))
        app.http.assert_not_called()

    def test_finish_only_unpublished_changes_after_two_crash_points(self):
        app = self.app
        self.install()
        before = app.selection.read_bytes()
        self.publish(8)
        first = self.update(8, *_PREVIEW)['set_sha256']
        app.http.reset_mock()
        replace = country_db._replace

        def interrupt_status(writer, target, *args):
            if target == geo.meta_path(self.database):
                raise OSError
            replace(writer, target, *args)

        with patch.object(country_db, '_replace', side_effect=interrupt_status):
            self.assertFalse(self.update(8, '--apply-set', first)['ok'])
        second = self.update(8, '--preview')
        self.assertTrue(second['geoip']['metadata_only'])
        self.assertEqual(app.selection.read_bytes(), before)
        self.assertEqual(self.update(8, '--apply-set', first)['code'], 'install_plan_mismatch')
        with patch.object(bundles, '_replace', side_effect=OSError):
            self.assertFalse(self.update(8, '--apply-set', second['set_sha256'])['ok'])
        self.assertEqual(app.selection.read_bytes(), before)
        state = country_db._stamps(self.database)
        third = self.update(8, '--preview')
        self.assertEqual(third['geoip']['code'], 'geoip_current')
        self.assertEqual(self.update(8, '--apply-set', third['set_sha256'])['code'], 'set_applied')
        self.assertEqual(country_db._stamps(self.database), state)
        self.assertEqual(self.update(8, '--preview')['code'], 'set_current')
        app.http.assert_not_called()
