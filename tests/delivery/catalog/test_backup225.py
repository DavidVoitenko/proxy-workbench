"""Reverse the last signed three-file update through the public offline commands."""
import json
import os
import sys
import unittest
from unittest.mock import patch

from proxy_workbench.delivery.catalog import releases as catalog, bundles
from proxy_workbench.delivery.catalog import geoip as country
from proxy_workbench.proxies.checks.geography import geo, geoip
from tests.delivery.catalog import test_mirrors209 as sets
from tests.proxies.checks.geography import test_signed_geo187 as countries


@unittest.skipIf(os.name == 'nt' and sys.version_info < (3, 13), 'private Windows mkdir required')
class RestoreSet(unittest.TestCase):
    def setUp(self):
        self.client = sets.SetUpdate()
        self.addCleanup(self.client.doCleanups)
        self.client.setUp()
        self.client.install()
        self.app = self.client.app
        self.db = self.client.database
        self.meta = geo.meta_path(self.db)
        self.old = self.meta.read_bytes()
        self.folder = self.db.parent / '.signed-country' / 'v8'
        self.client.publish(8)
        self.original = self.client.update(8, *sets._PREVIEW)['set_sha256']
        self.app.http.reset_mock()
        self.addCleanup(self.app.http.assert_not_called)

    def install(self):
        return self.client.update(8, '--apply-set', self.original)

    def undo(self, *args, original=None, pin=None):
        rc, text = self.app.invoke('asset-catalog', 'restore-set', '--version', 8, '--data', self.app.data,
                                   '--confirm-sha256', pin or self.app.pins[8], '--original-sha256',
                                   original or self.original, *(args or ('--preview',)))
        self.assertNotIn(str(self.app.home), text)
        self.assertNotIn('service.invalid', text)
        report = json.loads(text)
        self.assertEqual(rc, 0 if report['ok'] else 1)
        return report

    def confirm(self, digest=None):
        return self.undo('--restore-sha256', digest or self.undo()['restore_sha256'])

    def dispatch(self, ok):
        for command in ('source-bundle', 'check-bundle'):
            rc, result = self.app.invoke(command, 'preview', '@signed', '--data', self.app.data)
            self.assertEqual(rc == 0, ok, result)

    def restored(self):
        self.assertEqual(self.db.read_bytes(), countries.country('DE'))
        self.assertEqual(self.meta.read_bytes(), self.old)
        state = json.loads(self.app.selection.read_bytes())
        self.assertEqual(state['active'], dict(version=7, catalog_sha256=self.app.pins[7]))
        self.assertEqual(state['highest'], 8)
        self.assertIsNone(state['previous'])
        self.assertEqual(self.undo()['code'], 'set_already_restored')
        self.assertEqual(self.client.update(8, '--preview')['code'], 'version_not_newer')
        self.assertEqual(self.app.choose(8)['code'], 'version_not_newer')
        self.dispatch(True)

    def test_completed_restore_floor_replay_and_later_upgrade(self):
        self.assertEqual(self.install()['code'], 'set_applied')
        plan = self.undo()
        self.assertEqual(plan['code'], 'set_restore_planned')
        self.assertEqual(plan['current']['version'], 8)
        self.assertEqual(plan['previous']['version'], 7)
        self.assertFalse(plan['resume'])
        self.assertFalse((self.folder / 'set-restore').exists())
        self.assertEqual(self.confirm(self.original)['code'], 'install_plan_mismatch')
        self.assertEqual(self.confirm(plan['restore_sha256'])['code'], 'set_restored')
        self.restored()
        self.assertFalse(self.confirm(plan['restore_sha256'])['ok'])
        self.client.publish(9)
        (self.app.home / 'v9').rename(self.app.cache / 'v9')
        plan = self.client.update(9, '--preview')
        self.assertEqual(self.client.update(9, '--apply-set', plan['set_sha256'])['code'], 'set_applied')
        self.assertEqual(self.undo()['code'], 'version_mismatch')
        self.dispatch(True)

    def test_undo_interrupted_before_selection(self):
        with patch.object(bundles, '_replace', side_effect=OSError):
            self.assertFalse(self.install()['ok'])
        self.dispatch(False)
        self.assertEqual(self.confirm()['code'], 'set_restored')
        self.restored()

    def test_missing_selection_only_during_interrupted_update(self):
        with patch.object(bundles, '_replace', side_effect=OSError):
            self.assertFalse(self.install()['ok'])
        self.app.selection.unlink()
        self.assertIsNone(self.undo()['current'])
        self.assertTrue(self.confirm()['ok'])
        self.restored()

    def test_cannot_replace_a_missing_committed_selection_or_another_release(self):
        self.assertTrue(self.install()['ok'])
        self.app.selection.unlink()
        self.assertEqual(self.undo()['code'], 'bundle_selection_changed')
        self.assertFalse(self.app.selection.exists())
        self.assertEqual(self.db.read_bytes(), countries.country('FR'))

    def test_reject_mixed_previous_versions_even_if_geoip_bytes_match(self):
        # v8 and v9 contain identical GeoIP bytes. Only select v9 bundles.
        self.assertTrue(self.install()['ok'])
        self.client.publish(9)
        (self.app.home / 'v9').rename(self.app.cache / 'v9')
        self.assertTrue(self.app.choose(9, '--select-bundles', self.app.choose(9)['select_sha256'])['ok'])
        self.client.publish(10)
        (self.app.home / 'v10').rename(self.app.cache / 'v10')
        plan = self.client.update(10, '--preview')
        self.assertTrue(self.client.update(10, '--apply-set', plan['set_sha256'])['ok'])
        rc, text = self.app.invoke('asset-catalog', 'restore-set', '--version', 10, '--data', self.app.data,
                                   '--confirm-sha256', self.app.pins[10], '--original-sha256',
                                   plan['set_sha256'], '--preview')
        self.assertEqual(rc, 1)
        self.assertEqual(json.loads(text)['code'], 'set_recovery_unavailable')
        self.assertEqual(geo.database_status(self.db).version, 'catalog-v10')

    def test_undo_interrupted_before_status_and_before_geoip(self):
        replace = country._replace
        for stop in (self.db, self.meta):
            def fail(writer, path, *args):
                if path == stop:
                    raise OSError
                replace(writer, path, *args)
            approval = self.client.update(8, '--preview')['set_sha256']
            with patch.object(country, '_replace', side_effect=fail):
                self.assertFalse(self.client.update(8, '--apply-set', approval)['ok'])
            self.assertEqual(self.undo()['code'], 'set_restore_planned')
        self.assertEqual(self.confirm()['code'], 'set_restored')
        self.restored()

    def test_interrupt_every_restore_step_then_finish_without_republishing(self):
        self.assertTrue(self.install()['ok'])
        replace = country._replace
        for stop in (self.db, self.meta, self.app.selection, self.folder / 'restored', self.folder / 'set-restored'):
            def fail(writer, path, *args):
                if path == stop:
                    raise OSError
                replace(writer, path, *args)
            with self.subTest(stop=stop.name):
                approval = self.undo()['restore_sha256']
                with patch.object(country, '_replace', side_effect=fail):
                    self.assertFalse(self.confirm(approval)['ok'])
                self.dispatch(False)
                self.assertEqual(self.app.choose(7)['code'], 'set_restore_pending')
                self.assertEqual(self.client.update(8, '--preview')['code'], 'set_restore_pending')
                self.assertTrue(self.undo()['resume'])
                self.assertEqual(self.confirm(approval)['code'], 'install_plan_mismatch')
        self.assertEqual(self.confirm()['code'], 'set_restored')
        self.restored()

    def test_stale_revision_both_writer_locks_and_retained_edits(self):
        self.assertTrue(self.install()['ok'])
        approval = self.undo()['restore_sha256']
        for directory in (self.app.cache, self.db.parent):
            with catalog.dist._writer(directory):
                self.assertFalse(self.confirm(approval)['ok'])
            self.assertFalse((self.folder / 'set-restore').exists())
        self.app.selection.write_bytes(self.app.selection.read_bytes())
        self.assertEqual(self.confirm(approval)['code'], 'install_plan_mismatch')
        approval = self.undo()['restore_sha256']
        record = json.loads(self.meta.read_bytes())
        self.meta.write_bytes(catalog._json(dict(record, installed_at=12)))
        self.assertEqual(self.confirm(approval)['code'], 'geoip_changed')
        self.assertEqual(json.loads(self.meta.read_bytes())['installed_at'], 12)
        self.assertEqual(self.db.read_bytes(), countries.country('FR'))
        self.assertFalse((self.folder / 'set-restore').exists())

    def test_history_signatures_cache_contents_pins_and_expiry(self):
        self.assertTrue(self.install()['ok'])
        self.assertEqual(self.undo(original='1' * 64)['code'], 'set_history_mismatch')
        self.assertEqual(self.undo(pin='1' * 64)['code'], 'catalog_mismatch')
        self.assertEqual(self.undo(original='unknown')['code'], 'invalid_digest')
        for path in (self.folder / 'set-plan.json', self.folder / 'previous.gz', self.folder / 'previous.meta.json',
                     self.folder / 'catalog.sig', self.folder.parent / 'v7' / 'catalog.sig', self.app.public,
                     self.app.cache / 'v7' / 'source_bundle.json', self.app.cache / 'v7' / 'check_bundle.json',
                     self.app.cache / 'v7' / geoip.DB_NAME, self.app.cache / 'v8' / 'catalog.sig', self.db):
            with self.subTest(path=path.name):
                approval = self.undo()['restore_sha256']
                content = path.read_bytes()
                path.write_bytes(content[:-1])
                self.assertFalse(self.confirm(approval)['ok'])
                self.assertFalse((self.folder / 'set-restore').exists())
                path.write_bytes(content)
        plan = self.undo()
        with patch('time.time', return_value=plan['expires_at']):
            self.assertEqual(self.confirm(plan['restore_sha256'])['code'], 'catalog_expired')
        self.assertFalse((self.folder / 'set-restore').exists())

    def test_concurrent_edit_during_publication_is_retained(self):
        self.assertTrue(self.install()['ok'])
        replace = country._replace

        def change(writer, path, *args):
            if path == self.app.selection:
                self.db.write_bytes(countries.country('NL'))
            replace(writer, path, *args)

        with patch.object(country, '_replace', side_effect=change):
            self.assertEqual(self.confirm()['code'], 'changed_file')
        self.assertEqual(self.undo()['code'], 'geoip_changed')
        self.assertEqual(self.db.read_bytes(), countries.country('NL'))
        self.dispatch(False)

    def test_stale_selection_and_replayed_cancelled_selection_block_signed_use(self):
        old = self.app.selection.read_bytes()
        self.assertTrue(self.install()['ok'])
        new = self.app.selection.read_bytes()
        self.app.selection.write_bytes(old)
        self.dispatch(False)
        self.assertEqual(self.undo()['code'], 'bundle_selection_changed')
        self.app.selection.write_bytes(new)
        self.assertTrue(self.confirm()['ok'])
        self.app.selection.write_bytes(new)
        self.dispatch(False)

    @unittest.skipUnless(os.name == 'posix', 'local links')
    def test_linked_backup_refused_before_any_write(self):
        self.assertTrue(self.install()['ok'])
        backup = self.folder / 'previous.gz'
        backup.unlink()
        backup.symlink_to(self.app.cache / 'v7' / geoip.DB_NAME)
        self.assertEqual(self.undo()['code'], 'unsafe_path')
        self.assertFalse((self.folder / 'set-restore').exists())
        self.assertEqual(self.db.read_bytes(), countries.country('FR'))

    def test_no_silent_fallback_after_restore(self):
        self.assertTrue(self.install()['ok'])
        self.assertTrue(self.confirm()['ok'])
        self.db.write_bytes(countries.country('FR'))
        self.dispatch(False)
        self.db.write_bytes(countries.country('DE'))
        self.dispatch(True)
        (self.app.cache / 'v7' / 'source_bundle.json').write_bytes(b'{}')
        self.dispatch(False)

    def test_separate_bundle_rollback_cannot_be_reinterpreted_as_full_update(self):
        self.assertTrue(self.install()['ok'])
        plan = self.app.choose(7)
        self.assertTrue(self.app.choose(7, '--restore-bundles', plan['restore_sha256'])['ok'])
        self.assertEqual(self.undo()['code'], 'bundle_selection_changed')
        self.assertEqual(self.db.read_bytes(), countries.country('FR'))
