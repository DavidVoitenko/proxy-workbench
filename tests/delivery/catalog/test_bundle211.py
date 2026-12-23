"""Recover the signed selection after GeoIP publication, through the offline CLI."""
import json
import os
import sys
import unittest
from unittest.mock import patch

from proxy_workbench.delivery.catalog import bundles, geoip as country_db
from proxy_workbench.proxies.checks.geography import geo
from tests.delivery.catalog import test_mirrors209 as sets
from tests.proxies.checks.geography import test_signed_geo187 as countries


@unittest.skipIf(os.name == 'nt' and sys.version_info < (3, 13), 'private Windows mkdir required')
class SetRecovery(unittest.TestCase):
    def setUp(self):
        client = sets.SetUpdate()
        self.addCleanup(client.doCleanups)
        client.setUp()
        client.install()
        client.publish(8)
        self.app, self.database = client.app, client.database
        self.update = client.update
        self.original = self.update(8, *sets._PREVIEW)['set_sha256']
        self.app.http.reset_mock()
        self.addCleanup(self.app.http.assert_not_called)
        self.folder = self.database.parent / '.signed-country' / 'v8'
        self.checkpoint = self.folder / 'set-plan.json'
        self.selection = self.app.selection

    def stop(self):
        with patch.object(bundles, '_replace', side_effect=OSError):
            self.assertFalse(self.update(8, '--apply-set', self.original)['ok'])
        self.assertEqual(self.database.read_bytes(), countries.country('FR'))
        self.assertEqual(geo.database_status(self.database).version, 'catalog-v8')

    def recover(self, *args):
        return self.update(8, '--recover-set', self.original, *(args or ('--preview',)))

    def test_missing_selection_preserves_rollback_and_consumes_recovery(self):
        prior = json.loads(self.selection.read_bytes())['active']
        self.stop()
        state = country_db._stamps(self.database)
        self.assertEqual(self.recover()['code'], 'bundle_selection_present')
        self.selection.unlink()
        self.assertEqual(self.update(8, '--preview')['code'], 'bundle_history_missing')
        self.assertEqual(self.recover('--preview', *sets._MIRRORS)['code'], 'recovery_offline_only')
        plan = self.recover()
        self.assertEqual(plan['recovered_from'], self.original)
        self.assertEqual(plan['bundles']['current'], prior)
        self.assertEqual(plan['geoip']['code'], 'geoip_current')
        self.assertFalse(self.selection.exists())
        self.assertEqual(self.recover('--apply-set', self.original)['code'], 'install_plan_mismatch')
        applied = self.recover('--apply-set', plan['set_sha256'])
        self.assertEqual(applied['code'], 'set_applied')
        self.assertEqual(applied['bundles']['current']['version'], 8)
        self.assertEqual(applied['bundles']['previous'], prior)
        self.assertEqual(country_db._stamps(self.database), state)
        self.assertEqual(self.update(8, '--preview')['code'], 'set_current')
        for command in ('source-bundle', 'check-bundle'):
            self.assertEqual(self.app.invoke(command, 'preview', '@signed', '--data', self.app.data)[0], 0)
        undo = self.app.choose(7)['restore_sha256']
        restored = self.app.choose(7, '--restore-bundles', undo)
        self.assertEqual(restored['current'], prior)
        self.assertEqual(restored['highest_version'], 8)
        self.assertEqual(self.update(8, '--preview')['code'], 'version_not_newer')
        self.selection.unlink()
        self.assertEqual(self.recover()['code'], 'set_recovery_unavailable')

    def test_corrupt_selection_stale_plan_and_another_interruption(self):
        self.stop()
        self.selection.write_bytes(b'{')
        self.assertEqual(self.update(8, '--preview')['code'], 'invalid_bundle_selection')
        first = self.recover()['set_sha256']
        self.selection.write_bytes(b'{}')
        self.assertEqual(self.recover('--apply-set', first)['code'], 'install_plan_mismatch')
        fresh = self.recover()['set_sha256']
        with patch.object(bundles, '_replace', side_effect=OSError):
            self.assertFalse(self.recover('--apply-set', fresh)['ok'])
        self.assertEqual(self.selection.read_bytes(), b'{}')
        self.assertEqual(self.recover('--apply-set', self.recover()['set_sha256'])['code'], 'set_applied')

    def test_original_digest_and_both_signed_manifests_are_checked_again(self):
        self.stop()
        self.selection.unlink()
        new = self.recover()['set_sha256']
        self.assertEqual(self.update(8, '--preview', '--recover-set', self.app.pins[8])['code'],
                         'set_history_mismatch')
        for path, code in ((self.checkpoint, 'set_history_mismatch'),
                           (self.app.cache / 'v7' / 'catalog.sig', 'invalid_catalog_signature'),
                           (self.app.cache / 'v8' / 'catalog.sig', 'invalid_catalog_signature'),
                           (self.app.cache / 'v8' / 'source_bundle.json', 'asset_mismatch'),
                           (self.folder / 'catalog.sig', 'invalid_catalog_signature')):
            with self.subTest(path=path):
                data = path.read_bytes()
                path.write_bytes(data[:-1])
                self.assertEqual(self.recover('--apply-set', new)['code'], code)
                self.assertFalse(self.selection.exists())
                path.write_bytes(data)
        self.database.write_bytes(countries.country('NL'))
        self.assertFalse(self.recover('--apply-set', new)['ok'])
        self.assertFalse(self.selection.exists())

    def test_repair_interrupted_status_without_losing_previous_selection(self):
        replace = country_db._replace

        def fail_status(writer, target, *args):
            if target == geo.meta_path(self.database):
                raise OSError
            replace(writer, target, *args)

        with patch.object(country_db, '_replace', side_effect=fail_status):
            self.assertFalse(self.update(8, '--apply-set', self.original)['ok'])
        self.selection.unlink()
        before = country_db._stamp(self.database)
        plan = self.recover()
        self.assertTrue(plan['geoip']['metadata_only'])
        result = self.recover('--apply-set', plan['set_sha256'])
        self.assertEqual(result['bundles']['previous']['version'], 7)
        self.assertEqual(country_db._stamp(self.database), before)
        self.assertEqual(geo.database_status(self.database).version, 'catalog-v8')

    def test_change_during_final_switch_does_not_publish_selection(self):
        self.stop()
        self.selection.unlink()
        fresh = self.recover()['set_sha256']
        replace = bundles._replace

        def switch_database(*args):
            self.database.write_bytes(countries.country('NL'))
            replace(*args)

        with patch.object(bundles, '_replace', side_effect=switch_database):
            self.assertEqual(self.recover('--apply-set', fresh)['code'], 'changed_file')
        self.assertFalse(self.selection.exists())

    @unittest.skipUnless(os.name == 'posix', 'local link permissions')
    def test_refuse_selection_link_even_when_it_points_to_invalid_json(self):
        self.stop()
        self.selection.unlink()
        other = self.app.home / 'other.json'
        other.write_bytes(b'{}')
        self.selection.symlink_to(other)
        self.assertEqual(self.recover()['code'], 'unsafe_path')
        self.assertEqual(other.read_bytes(), b'{}')
        self.assertTrue(self.selection.is_symlink())
