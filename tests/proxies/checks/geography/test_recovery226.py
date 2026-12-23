"""Workbench GeoIP must never load an uncommitted restore-set generation."""
import os
import stat
import sys
import unittest
from unittest.mock import patch

from proxy_workbench.delivery.catalog import geoip as country
from proxy_workbench.proxies.own import exit_country
from proxy_workbench.proxies.checks.geography import geo, geoip
from proxy_workbench.sites.regions import run as region_run
from tests.delivery.catalog import test_backup225 as backup
from tests.proxies.checks.geography import test_signed_geo187 as countries


@unittest.skipIf(os.name == 'nt' and sys.version_info < (3, 13), 'private Windows mkdir required')
class CountryRestore(unittest.TestCase):
    def setUp(self):
        self.case = case = backup.RestoreSet()
        self.addCleanup(case.doCleanups)
        case.setUp()
        self.assertEqual(case.install()['code'], 'set_applied')
        self.db = case.db
        self.marker = case.folder / 'set-restored'
        self.assertEqual(self.lookup(), 'FR')

    def lookup(self):
        return geoip.CountryDB.load_optional(self.db).lookup('192.0.2.1')

    def test_desktop_cannot_serve_a_cached_country_during_partial_restore(self):
        from types import SimpleNamespace
        from proxy_workbench.web.app import App

        app = SimpleNamespace(data=self.case.app.data, geo_cache=(None, None))
        self.assertEqual(App.geo(app).lookup('192.0.2.1'), 'FR')
        replace = country._replace

        def stop(writer, target, *args):
            if target == self.db:
                raise OSError
            replace(writer, target, *args)

        with patch.object(country, '_replace', side_effect=stop):
            self.assertFalse(self.case.confirm()['ok'])
        self.assertIsNone(App.geo(app))
        self.assertEqual(app.geo_cache, (None, None))
        self.assertTrue(self.case.confirm()['ok'])
        self.assertEqual(App.geo(app).lookup('192.0.2.1'), 'DE')

    def test_crash_at_each_write_then_resume_without_replacing_the_database(self):
        case = self.case
        replace = country._replace
        for stop in (self.db, case.meta, case.app.selection, case.folder / 'restored', self.marker):
            def fail(writer, target, *args):
                if target == stop:
                    raise OSError
                replace(writer, target, *args)

            with self.subTest(stop=stop.name):
                with patch.object(country, '_replace', side_effect=fail):
                    self.assertFalse(case.confirm()['ok'])
                self.assertTrue(case.undo()['resume'])
                for reader in (geoip.country_revision, geoip.CountryDB.from_file, geoip.CountryDB.load_optional,
                               geo.read_meta):
                    with self.assertRaisesRegex(ValueError, 'set_restore_pending'):
                        reader(self.db)
                status = geo.geo_status(case.app.data)['country']
                self.assertFalse(status['available'])
                self.assertEqual(status['error'], 'set_restore_pending')
                with self.assertRaises(region_run.RegionRunError):
                    region_run.load_country_db(self.db)
                self.assertEqual(exit_country.ExitCountries(case.app.data).problem, 'error')
                with self.assertRaisesRegex(ValueError, 'set_restore_pending'):
                    geo.install_database(self.db, countries.country('IT'), 'country', 'manual',
                                         geoip.validate_download)
        stamp = country._stamp(self.db)
        self.assertEqual(case.confirm()['code'], 'set_restored')
        self.assertEqual(country._stamp(self.db), stamp)
        self.assertEqual(self.lookup(), 'DE')
        self.assertEqual(region_run.load_country_db(self.db).lookup('192.0.2.1'), 'DE')
        self.assertEqual(geo.database_status(self.db).version, 'catalog-v7')
        case.restored()

    @unittest.skipUnless(os.name == 'posix', 'replace an open file')
    def test_restore_during_indexing_invalidates_an_already_open_handle(self):
        parse = geoip._parse_rows

        def switch(handle):
            yield from parse(handle)
            self.assertEqual(self.case.confirm()['code'], 'set_restored')

        with patch.object(geoip, '_parse_rows', switch):
            with self.assertRaisesRegex(ValueError, 'geoip_changed'):
                self.lookup()
        self.assertEqual(self.lookup(), 'DE')

    def test_corrupt_commit_status_selection_or_country_never_looks_restored(self):
        case = self.case
        prior = case.app.selection.read_bytes()
        self.assertTrue(case.confirm()['ok'])
        for path, bad in ((self.marker, b'1'), (case.meta, b'{}'), (case.app.selection, prior),
                          (self.db, countries.country('IT')), (case.folder / 'set-restore', b'0' * 64)):
            with self.subTest(path=path.name):
                good = path.read_bytes()
                path.write_bytes(bad)
                with self.assertRaises(ValueError):
                    self.lookup()
                self.assertFalse(geo.database_status(self.db).present)
                self.assertEqual(case.undo()['code'], 'set_restore_changed')
                case.dispatch(False)
                path.write_bytes(good)
                self.assertEqual(self.lookup(), 'DE')

    @unittest.skipUnless(os.name == 'posix', 'private history')
    def test_unsafe_marker_and_permissions_fail_closed(self):
        self.assertTrue(self.case.confirm()['ok'])
        self.marker.chmod(0o666)
        with self.assertRaisesRegex(ValueError, 'unsafe_permissions'):
            self.lookup()
        saved = self.marker.with_name('saved')
        self.marker.rename(saved)
        self.marker.symlink_to(saved)
        with self.assertRaisesRegex(ValueError, 'unsafe_path'):
            self.lookup()

    @unittest.skipUnless(os.name == 'posix', 'directory descriptors')
    def test_directory_flush_error_keeps_readers_out_until_retry(self):
        sync = os.fsync

        def interrupt(fd):
            if stat.S_ISDIR(os.fstat(fd).st_mode) and self.case.meta.read_bytes() == self.case.old:
                raise OSError
            sync(fd)

        with patch.object(os, 'fsync', interrupt):
            self.assertFalse(self.case.confirm()['ok'])
        self.assertFalse(self.marker.exists())
        with self.assertRaisesRegex(ValueError, 'set_restore_pending'):
            self.lookup()
        self.assertTrue(self.case.confirm()['ok'])
        self.assertEqual(self.lookup(), 'DE')

    def test_manual_country_database_remains_independent(self):
        with patch.object(country, '_replace', side_effect=OSError):
            self.assertFalse(self.case.confirm()['ok'])
        self.assertEqual(self.lookup(), 'FR')
        other = geoip.default_path(self.case.app.home / 'manual')
        other.parent.mkdir(parents=True)
        other.write_bytes(countries.country('IT'))
        self.assertEqual(geoip.CountryDB.load_optional(other).lookup('192.0.2.1'), 'IT')
        self.assertEqual([p.name for p in other.parent.iterdir()], [other.name])
