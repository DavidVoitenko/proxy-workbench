"""Desktop must recheck a restored set on changes and before fresh offline reads."""
import json
import os
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from proxy_workbench.delivery.catalog import releases as catalog, geoip as country
from proxy_workbench.proxies.checks.geography import geo, geoip
from proxy_workbench.sites.regions import run as region_run
from proxy_workbench.web.app import App
from tests.delivery.catalog import test_backup225 as backup
from tests.proxies.checks.geography import test_signed_geo187 as countries


@unittest.skipIf(os.name == 'nt' and sys.version_info < (3, 13), 'private Windows mkdir required')
class RestoredCountry(unittest.TestCase):
    def setUp(self):
        self.case = case = backup.RestoreSet()
        self.addCleanup(case.doCleanups)
        case.setUp()
        self.assertEqual(case.install()['code'], 'set_applied')
        self.app = SimpleNamespace(data=case.app.data, geo_cache=(None, None))
        self.marker = case.folder / 'set-restored'
        self.assertEqual(case.confirm()['code'], 'set_restored')
        self.db = self.lookup('DE')

    def lookup(self, code):
        db = App.geo(self.app)
        if code:
            self.assertEqual(db.lookup('192.0.2.1'), code)
        else:
            self.assertIsNone(db)
            self.assertEqual(self.app.geo_cache, (None, None))
        return db

    @unittest.skipUnless(os.name == 'posix', 'requires change time')
    def test_repeated_desktop_hits_avoid_directory_scans_and_file_reads(self):
        with patch.object(catalog, '_catalog', wraps=catalog._catalog) as verify, \
                patch('os.scandir', wraps=os.scandir) as scan, patch('os.open', wraps=os.open) as opened:
            for _ in range(500):
                self.assertIs(self.lookup('DE'), self.db)
            verify.assert_not_called()
            scan.assert_not_called()
            opened.assert_not_called()

    def test_new_readers_reauthenticate_even_with_a_warm_index(self):
        case = self.case
        for reader in (geoip.CountryDB.from_file, geo.read_meta, geo.database_status, region_run.load_country_db):
            with self.subTest(reader=reader.__name__), patch.object(catalog, '_catalog', wraps=catalog._catalog) as verify:
                self.assertTrue(reader(case.db))
                self.assertEqual({call.args[2] for call in verify.call_args_list}, {7, 8})
        case.dispatch(True)
        (case.app.cache / 'v7' / 'check_bundle.json').write_bytes(b'{}')
        case.dispatch(False)
        self.assertIs(self.lookup('DE'), self.db)

    def test_tampered_history_status_or_live_data_invalidates_a_warm_index(self):
        case = self.case
        older = case.folder.parent / 'v7'
        paths = (case.app.public, case.app.selection, case.folder / 'set-plan.json', case.folder / 'set-restore',
                 self.marker, case.folder / 'restored', case.folder / 'before.json', case.folder / 'catalog.json',
                 case.folder / 'catalog.sig', older / 'catalog.json', older / 'catalog.sig', case.meta, case.db)
        for path in paths:
            with self.subTest(file=path.name, parent=path.parent.name):
                good = path.read_bytes()
                bad = countries.country('NL') if path == case.db else bytes([good[0] ^ 1]) + good[1:]
                info = path.stat()
                path.write_bytes(bad)
                if os.name == 'posix':
                    os.utime(path, ns=(info.st_atime_ns, info.st_mtime_ns))
                self.lookup(None)
                path.write_bytes(good)
                self.lookup('DE')

    def test_replacing_the_commit_marker_reloads_the_index_and_missing_commit_blocks_it(self):
        other = self.marker.with_name('replacement')
        other.write_bytes(self.marker.read_bytes())
        other.replace(self.marker)
        self.assertIsNot(self.lookup('DE'), self.db)
        self.marker.rename(other)
        self.lookup(None)
        self.case.dispatch(False)
        other.rename(self.marker)
        self.lookup('DE')

    @unittest.skipUnless(os.name == 'posix', 'private history')
    def test_permissions_and_new_history_entries_cannot_hide_behind_a_cached_revision(self):
        case = self.case
        for path in (case.app.cache, case.app.selection, case.folder.parent / 'v7', self.marker):
            with self.subTest(path=path.name):
                mode = path.stat().st_mode
                path.chmod(mode | 0o022)
                self.lookup(None)
                path.chmod(mode)
                self.lookup('DE')
        (case.folder.parent / 'unexpected').mkdir()
        self.lookup(None)

    def test_upgrading_a_restored_set_checks_its_history_and_resumes_an_interrupted_undo(self):
        case = self.case
        case.client.publish(9)
        (case.app.home / 'v9').rename(case.app.cache / 'v9')
        plan = case.client.update(9, '--preview')
        saved = self.marker.read_bytes()
        self.marker.write_bytes(b'1')
        self.assertFalse(case.client.update(9, '--apply-set', plan['set_sha256'])['ok'])
        self.assertFalse(case.client.update(9, '--preview')['ok'])
        self.assertFalse((case.folder.parent / 'v9').exists())
        self.marker.write_bytes(saved)
        self.assertEqual(case.client.update(9, '--apply-set', plan['set_sha256'])['code'], 'set_applied')
        self.lookup('FR')
        case.dispatch(True)

        def undo(*options):
            _, report = case.app.invoke('asset-catalog', 'restore-set', '--version', 9, '--data', case.app.data,
                                        '--confirm-sha256', case.app.pins[9], '--original-sha256', plan['set_sha256'],
                                        *(options or ['--preview']))
            return json.loads(report)

        replace = country._replace

        def stop(writer, target, *args):
            if target == case.db:
                raise OSError
            replace(writer, target, *args)

        pin = undo()['restore_sha256']
        with patch.object(country, '_replace', side_effect=stop):
            self.assertFalse(undo('--restore-sha256', pin)['ok'])
        self.lookup(None)
        case.dispatch(False)
        resumed = undo()
        self.assertTrue(resumed['resume'])
        self.assertEqual(undo('--restore-sha256', resumed['restore_sha256'])['code'], 'set_restored')
        self.lookup('DE')
        case.dispatch(True)
        self.assertEqual(geo.database_status(case.db).version, 'catalog-v7')
