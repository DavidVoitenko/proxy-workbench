"""One approval for sources, checks, GeoIP and a signed filter, using only test keys."""
import json
import os
import sys
import unittest
from unittest.mock import patch

from proxy_workbench.delivery.catalog import bundles, filter as filters
from proxy_workbench.delivery.catalog import geoip as country
from proxy_workbench.proxies.checks.geography import geo, geoip
from tests.delivery.catalog import test_mirrors209 as sets, test_asset_catalog149 as assets
from tests.proxies.sources import test_source_bundle as sources
from tests.proxies.results import test_check_bundle as checks
from tests.proxies.checks.geography import test_signed_geo187 as countries


@unittest.skipIf(os.name == 'nt' and sys.version_info < (3, 13), 'private Windows mkdir required')
class FilterSet(unittest.TestCase):
    def setUp(self):
        self.client = sets.SetUpdate()
        self.addCleanup(self.client.doCleanups)
        self.client.setUp()
        self.app = self.client.app
        self.db = self.client.database
        self.path = self.app.data / 'signed-filter.json'
        self.folder = self.db.parent / '.signed-country' / 'v8'

    def publish(self, version, *, mirror=False):
        app = self.app
        source, compiled = app.home / 'list.txt', app.home / f'list-{version}.json'
        source.write_text(f'ads{version}.example.test\n')
        rc, text = app.invoke('domain-blocklist', 'compile', source, '--strict', '--output', compiled)
        self.assertEqual(rc, 0, text)
        args = ['--asset', 'filter', compiled]
        for kind, raw in [('source_bundle', sources.document(sources.ROW)),
                          ('check_bundle', checks._dump(checks._base_bundle())),
                          ('geoip', countries.country('DE' if version == 7 else 'FR'))]:
            path = app.home / kind
            path.write_bytes(raw)
            args.extend(['--asset', kind, path])
        root = app.home if mirror else app.cache
        root.mkdir(exist_ok=True, mode=0o700)
        created = app.asset('create', version, '--output', root / f'v{version}', '--key-stdin', *args)
        app.pins[version] = created['catalog_sha256']
        return created

    def update(self, version, *options):
        return self.client.update(version, '--with-filter', *(options or ('--preview',)))

    def install(self, version):
        self.publish(version)
        plan = self.update(version)
        self.assertEqual(plan['code'], 'set_planned')
        self.assertNotIn('select_sha256', plan['filter'])
        pin = plan['set_sha256']
        result = self.update(version, '--apply-set', pin)
        self.assertEqual(result['code'], 'set_applied')
        self.assertEqual(result['filter']['current']['version'], version)
        return pin

    def read(self, version=None):
        for command in ('source-bundle', 'check-bundle'):
            rc, text = self.app.invoke(command, 'preview', '@signed', '--data', self.app.data)
            self.assertEqual(rc == 0, bool(version), text)
        rc, text = self.app.invoke('domain-blocklist', 'check', f'ads{version}.example.test',
                                   '--signed-filter', self.app.data)
        self.assertEqual(rc == 0, bool(version), text)
        if version:
            self.assertTrue(json.loads(text)['blocked'])
            self.assertEqual(geoip.CountryDB.from_file(self.db).lookup('192.0.2.1'), 'DE' if version == 7 else 'FR')
        else:
            with self.assertRaises(ValueError):
                geoip.CountryDB.from_file(self.db)

    def restore(self, original, *options):
        rc, text = self.app.invoke('asset-catalog', 'restore-set', '--version', 8, '--data', self.app.data,
                                   '--confirm-sha256', self.app.pins[8], '--original-sha256', original,
                                   *(options or ('--preview',)))
        result = json.loads(text)
        self.assertEqual(rc == 0, result['ok'])
        return result

    def test_offline_preview_binding_and_real_consumers(self):
        self.install(7)
        self.read(7)
        self.assertEqual(self.update(7)['code'], 'set_current')
        release = self.publish(8)
        old = self.client.update(8, '--preview')
        plan = self.update(8)
        self.assertEqual(plan['preview']['filter']['rules'], 1)
        self.assertEqual(plan['filter']['current']['version'], 7)
        for digest in (old['set_sha256'], release['catalog_sha256'], release['assets']['filter']['sha256']):
            self.assertEqual(self.update(8, '--apply-set', digest)['code'], 'install_plan_mismatch')
        self.assertEqual(self.client.update(8, '--apply-set', plan['set_sha256'])['code'], 'install_plan_mismatch')
        self.path.write_bytes(self.path.read_bytes())
        self.assertEqual(self.update(8, '--apply-set', plan['set_sha256'])['code'], 'install_plan_mismatch')
        self.assertFalse(self.folder.exists())
        self.read(7)
        self.app.http.assert_not_called()

    def test_missing_filter_and_mirror_resume_without_an_external_connection(self):
        app = self.app
        self.client.publish(6)
        self.assertEqual(self.update(6, *sets._PREVIEW)['code'], 'filter_unavailable')
        self.assertTrue(all(c.args[1].endswith(('catalog.json', 'catalog.sig')) for c in app.http.call_args_list))
        self.publish(7, mirror=True)

        def stop(host, path, deadline):
            if path.endswith('source_bundle.json'):
                return assets.Response(status=503)
            return app.reply(host, path, deadline)

        app.http.side_effect = stop
        self.assertEqual(self.update(7, *sets._PREVIEW)['code'], 'download_failed')
        self.assertFalse(self.path.exists())
        app.http.side_effect = app.reply
        plan = self.update(7, *sets._PREVIEW)
        self.assertIn('filter', plan['reused_assets'])
        app.http.reset_mock()
        self.assertEqual(self.update(7, '--apply-set', plan['set_sha256'])['code'], 'set_applied')
        self.read(7)
        app.http.assert_not_called()

    def test_interrupt_each_publication_and_commit_then_resume(self):
        self.install(7)
        self.publish(8)
        for module, stop in ((country, self.db), (country, geo.meta_path(self.db)),
                             (bundles, self.app.selection), (filters, self.path)):
            replace = module._replace

            def crash(writer, path, *args):
                if path == stop:
                    raise OSError
                replace(writer, path, *args)

            with self.subTest(stop=stop.name):
                approval = self.update(8)['set_sha256']
                with patch.object(module, '_replace', side_effect=crash):
                    self.assertFalse(self.update(8, '--apply-set', approval)['ok'])
                self.read()
                self.assertEqual(self.client.update(8, '--preview')['code'], 'set_update_pending')
                self.assertEqual(self.update(8, '--apply-set', approval)['code'], 'install_plan_mismatch')
        pin = self.update(8)['set_sha256']
        with patch.object(filters.files, 'publish_private_file', side_effect=OSError):
            self.assertFalse(self.update(8, '--apply-set', pin)['ok'])
        self.read()
        stamps = [country._stamp(p) for p in (self.db, self.path, self.app.selection)]
        final = self.update(8)
        self.assertTrue(final['resume'])
        self.assertEqual(final['filter']['code'], 'filter_current')
        self.assertEqual(self.update(8, '--apply-set', final['set_sha256'])['code'], 'set_applied')
        self.assertEqual([country._stamp(p) for p in (self.db, self.path, self.app.selection)], stamps)
        self.read(8)

    def test_recover_lost_selection_requires_original_digest(self):
        self.install(7)
        self.publish(8)
        original = self.update(8)['set_sha256']
        with patch.object(filters, '_replace', side_effect=OSError):
            self.assertFalse(self.update(8, '--apply-set', original)['ok'])
        self.path.write_bytes(b'{}')
        self.assertFalse(self.update(8)['ok'])
        self.assertFalse(self.update(8, '--recover-set', '0' * 64, '--preview')['ok'])
        recovery = ('--recover-set', original)
        plan = self.update(8, *recovery, '--preview')
        self.assertEqual(plan['recovered_from'], original)
        done = self.update(8, *recovery, '--apply-set', plan['set_sha256'])
        self.assertEqual(done['code'], 'set_applied')
        self.read(8)
        self.assertFalse(self.update(8, *recovery, '--preview')['ok'])

    def test_restore_including_interrupted_filter_write_and_floor(self):
        self.install(7)
        pin = self.install(8)
        latest = self.path.read_bytes()
        self.assertEqual(self.restore(pin)['filter']['previous']['version'], 7)
        replace = country._replace

        def stop(writer, path, *args):
            if path == self.path:
                raise OSError
            replace(writer, path, *args)

        approval = self.restore(pin)['restore_sha256']
        with patch.object(country, '_replace', side_effect=stop):
            self.assertFalse(self.restore(pin, '--restore-sha256', approval)['ok'])
        self.read()
        plan = self.restore(pin)
        self.assertTrue(plan['resume'])
        self.assertEqual(self.restore(pin, '--restore-sha256', plan['restore_sha256'])['code'], 'set_restored')
        self.read(7)
        self.assertFalse(self.update(8)['ok'])
        verify = self.app.asset('verify', 8, '--directory', self.app.cache / 'v8', '--filter', self.app.data,
                                '--confirm-sha256', self.app.pins[8], '--preview')
        self.assertEqual(verify['code'], 'version_not_newer')
        restored = self.path.read_bytes()
        self.path.write_bytes(latest)
        self.read()
        self.path.write_bytes(restored)
        self.install(9)
        self.read(9)

    def test_damaged_cache_history_and_selection_replay(self):
        self.install(7)
        old = self.path.read_bytes()
        self.publish(8)
        digest = self.update(8)['set_sha256']
        for name in ('catalog.sig', 'filter.json', 'source_bundle.json', 'check_bundle.json', geoip.DB_NAME):
            path = self.app.cache / 'v8' / name
            raw = path.read_bytes()
            path.write_bytes(raw[:-1])
            self.assertFalse(self.update(8, '--apply-set', digest)['ok'])
            self.assertFalse(self.folder.exists())
            path.write_bytes(raw)
        self.assertTrue(self.update(8, '--apply-set', digest)['ok'])
        for path in (self.path, self.folder / 'catalog.sig', self.folder / 'set-applied',
                     self.folder / 'set-plan.json', self.folder / 'set-filter', self.db, geo.meta_path(self.db)):
            with self.subTest(path=path.name):
                raw = path.read_bytes()
                path.write_bytes(old if path == self.path else raw[:-1])
                self.read()
                path.write_bytes(raw)
        self.read(8)

    @unittest.skipUnless(os.name == 'posix', 'directory flush')
    def test_first_install_directory_flush_failure_with_no_previous_selection(self):
        import stat
        self.publish(8)
        approval = self.update(8)['set_sha256']
        sync = os.fsync

        def fail(fd):
            if stat.S_ISDIR(os.fstat(fd).st_mode) and self.folder.exists():
                raise OSError
            sync(fd)

        with patch.object(country.os, 'fsync', side_effect=fail):
            self.assertFalse(self.update(8, '--apply-set', approval)['ok'])
        self.assertFalse(self.db.exists())
        self.assertFalse(self.path.exists())
        self.assertFalse(self.app.selection.exists())
        plan = self.update(8)
        self.assertTrue(plan['resume'])
        self.assertTrue(self.update(8, '--apply-set', plan['set_sha256'])['ok'])
        self.read(8)
        self.assertEqual(self.restore(approval)['code'], 'set_recovery_unavailable')

    def test_old_selections_can_be_recovered_if_already_at_target(self):
        app = self.app
        self.publish(8)
        verify = ('--directory', app.cache / 'v8', '--filter', app.data, '--confirm-sha256', app.pins[8])
        digest = app.asset('verify', 8, *verify, '--preview')['select_sha256']
        self.assertTrue(app.asset('verify', 8, *verify, '--select-filter', digest)['ok'])
        self.assertTrue(app.choose(8, '--select-bundles', app.choose(8)['select_sha256'])['ok'])
        approval = self.update(8)['set_sha256']
        with patch.object(country, '_replace', side_effect=OSError):
            self.assertFalse(self.update(8, '--apply-set', approval)['ok'])
        self.path.write_bytes(b'{}')
        app.selection.write_bytes(b'{}')
        args = ('--recover-set', approval)
        fresh = self.update(8, *args, '--preview')['set_sha256']
        self.assertTrue(self.update(8, *args, '--apply-set', fresh)['ok'])
        self.read(8)

    def test_cancel_interrupted_update_and_prevent_independent_rollback(self):
        self.install(7)
        self.publish(8)
        approval = self.update(8)['set_sha256']
        with patch.object(filters, '_replace', side_effect=OSError):
            self.assertFalse(self.update(8, '--apply-set', approval)['ok'])
        self.read()
        retry = self.restore(approval)['restore_sha256']
        self.assertTrue(self.restore(approval, '--restore-sha256', retry)['ok'])
        self.read(7)
        self.install(9)
        self.assertEqual(self.app.choose(7)['code'], 'restore_set_required')
        self.read(9)

    def test_a_later_independent_choice_needs_a_signed_manifest(self):
        self.install(7)
        self.publish(8)
        original = self.path.read_bytes()
        forged = json.loads(original)
        forged['active'] = dict(version=8, catalog_sha256='1' * 64)
        self.path.write_bytes(bundles._json(forged))
        self.read()
        self.path.write_bytes(original)
        verify = ('--directory', self.app.cache / 'v8', '--filter', self.app.data,
                  '--confirm-sha256', self.app.pins[8])
        pin = self.app.asset('verify', 8, *verify, '--preview')['select_sha256']
        self.assertTrue(self.app.asset('verify', 8, *verify, '--select-filter', pin)['ok'])
        self.assertEqual(self.app.invoke('source-bundle', 'preview', '@signed', '--data', self.app.data)[0], 0)
        self.assertEqual(geoip.CountryDB.from_file(self.db).lookup('192.0.2.1'), 'DE')
        rc, response = self.app.invoke('domain-blocklist', 'check', 'ads8.example.test',
                                       '--signed-filter', self.app.data)
        self.assertEqual(rc, 0)
        self.assertTrue(json.loads(response)['blocked'])
