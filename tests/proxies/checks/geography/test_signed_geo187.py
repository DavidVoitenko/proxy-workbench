"""Offline GeoIP releases with temporary signing keys and synthetic ranges."""
from contextlib import redirect_stdout
import gzip
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from proxy_workbench import __main__ as cli
from proxy_workbench.delivery.catalog import releases as catalog, geoip as asset_catalog_geoip
from proxy_workbench.proxies.checks.geography import geo, geoip


def country(code):
    return gzip.compress(f'192.0.2.0,192.0.2.255,{code}\r\n2001:db8::,2001:db8::ff,NL\n'.encode(), mtime=0)


@unittest.skipIf(os.name == 'nt' and sys.version_info < (3, 13), 'private Windows mkdir required')
class SignedGeoTests(unittest.TestCase):
    def setUp(self):
        for call in ('socket.getaddrinfo', 'socket.socket.connect', 'subprocess.Popen'):
            self.enterContext(patch(call, side_effect=AssertionError(call)))
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.data = self.home / 'workbench'
        self.data.mkdir()
        self.path = geoip.default_path(self.data)
        self.public = self.home / 'test.pub'
        self.key = Ed25519PrivateKey.generate()
        self.public.write_text(self.key.public_key().public_bytes_raw().hex())
        self.releases = {}

    def invoke(self, version, *args):
        buf = io.StringIO()
        seed = self.key.private_bytes_raw().hex()
        stdin = io.TextIOWrapper(io.BytesIO(seed.encode() if args[0] == 'create' else b''))
        with stdin, redirect_stdout(buf), patch.object(sys, 'stdin', stdin):
            rc = cli.main(['asset-catalog', *map(str, args), '--version', str(version),
                           '--public-key-file', str(self.public)])
        for marker in (str(self.home), seed, '192.0.2.', '2001:db8'):
            self.assertNotIn(marker, buf.getvalue())
        report = json.loads(buf.getvalue())
        self.assertEqual(rc, 0 if report['ok'] else 1)
        return report

    def create(self, version, body):
        source = self.home / 'source.gz'
        source.write_bytes(body)
        folder = self.home / f'v{version}'
        report = self.invoke(version, 'create', '--key-stdin', '--output', folder, '--asset', 'geoip', source)
        if report['ok']:
            self.releases[version] = folder, report['catalog_sha256']
        return report

    def action(self, version, *args, restore=False, data=None):
        folder, digest = self.releases[version]
        command = ['restore-geoip'] if restore else ['verify', '--directory', folder]
        return self.invoke(version, *command, '--data', data or self.data, '--confirm-sha256', digest, *args)

    def install(self, version, body):
        self.assertTrue(self.create(version, body)['ok'])
        plan = self.action(version, '--preview')
        self.assertEqual(plan['code'], 'geoip_planned')
        self.assertFalse(plan['applied'])
        report = self.action(version, '--install-geoip', plan['install_sha256'])
        self.assertEqual(report['code'], 'geoip_installed')
        self.assertTrue(report['applied'])
        self.assertEqual(self.path.read_bytes(), body)

    def test_signed_mirror_install_update_restore_and_floor(self):
        old = country('DE')
        created = self.create(7, old)
        folder, digest = self.releases[7]
        cache = self.home / 'cache'
        with patch.object(catalog._Mirrors, 'get', lambda _, name, limit: (folder / name).read_bytes()):
            fetched = self.invoke(7, 'fetch', '--cache', cache, '--mirror', 's3:test-bucket',
                                  '--confirm-sha256', digest)
        self.assertEqual(fetched['assets'], created['assets'])
        self.releases[7] = cache / 'v7', digest
        plan = self.action(7, '--preview')
        self.assertEqual(plan['preview']['geoip'], dict(countries=2, ipv4_ranges=1, ipv6_ranges=1))
        self.assertFalse(self.path.parent.exists())
        self.assertEqual(self.action(7, '--install-geoip', plan['install_sha256'])['code'], 'geoip_installed')
        self.assertEqual(geoip.CountryDB.from_file(self.path).lookup('2001:db8::a'), 'NL')
        self.assertEqual(self.action(7, '--preview', restore=True)['code'], 'geoip_backup_unavailable')
        self.install(8, country('FR'))
        self.assertEqual(geoip.CountryDB.from_file(self.path).lookup('192.0.2.1'), 'FR')
        self.assertEqual(geo.database_status(self.path).version, 'catalog-v8')
        self.assertEqual(self.action(7, '--preview')['code'], 'version_not_newer')
        self.releases[8][0].rename(self.home / 'removed-release')
        with patch.object(catalog.time, 'time', return_value=3000000000):
            recovery = self.action(8, '--preview', restore=True)
            self.assertEqual(recovery['previous_sha256'], catalog._sha(old))
            self.assertEqual(self.action(8, '--restore-sha256', digest, restore=True)['code'], 'install_plan_mismatch')
            report = self.action(8, '--restore-sha256', recovery['restore_sha256'], restore=True)
            self.assertEqual(report['code'], 'geoip_restored')
        self.assertEqual(self.path.read_bytes(), old)
        self.assertEqual(geo.database_status(self.path).version, 'catalog-v7')
        self.assertEqual(self.action(7, '--preview')['code'], 'version_not_newer')
        self.install(9, country('IT'))

    def test_stale_plan_pins_signature_and_workspace(self):
        self.create(1, country('DE'))
        folder, digest = self.releases[1]
        args = ['verify', '--directory', folder, '--data', self.data, '--preview']
        self.assertEqual(self.invoke(1, *args)['code'], 'catalog_pin_required')
        self.assertEqual(self.invoke(1, *args, '--confirm-sha256', '0' * 64)['code'], 'catalog_mismatch')
        self.assertEqual(self.action(1, '--install-geoip', digest)['code'], 'install_plan_mismatch')
        plan = self.action(1, '--preview')
        install = ['--install-geoip', plan['install_sha256']]
        other = self.home / 'other'
        other.mkdir()
        self.assertEqual(self.action(1, *install, data=other)['code'], 'install_plan_mismatch')
        self.assertFalse((other / 'geoip').exists())
        self.path.parent.mkdir()
        self.path.write_bytes(country('IT'))
        self.assertEqual(self.action(1, *install)['code'], 'install_plan_mismatch')
        (folder / geoip.DB_NAME).write_bytes(country('FR'))
        self.assertEqual(self.action(1, *install)['code'], 'asset_mismatch')
        (folder / 'catalog.sig').write_bytes(bytes(64))
        self.assertEqual(self.action(1, *install)['code'], 'invalid_catalog_signature')
        self.assertEqual(self.path.read_bytes(), country('IT'))

    def test_interrupted_rename_retry_and_tampered_backup(self):
        self.path.parent.mkdir()
        old = country('IT')
        self.path.write_bytes(old)
        self.create(4, country('DE'))
        pin = self.action(4, '--preview')['install_sha256']
        with patch.object(asset_catalog_geoip.os, 'replace', side_effect=OSError):
            self.assertFalse(self.action(4, '--install-geoip', pin)['ok'])
        self.assertEqual(self.path.read_bytes(), old)
        self.assertFalse(geo.meta_path(self.path).exists())
        again = self.action(4, '--preview')
        self.assertTrue(again['resume'])
        self.assertTrue(self.action(4, '--install-geoip', again['install_sha256'])['ok'])
        self.assertEqual(self.action(4, '--preview')['code'], 'version_not_newer')
        recovery = self.action(4, '--preview', restore=True)
        backup = self.path.parent / '.signed-country' / 'v4' / 'previous.gz'
        backup.write_bytes(country('BE'))
        failed = self.action(4, '--restore-sha256', recovery['restore_sha256'], restore=True)
        self.assertEqual(failed['code'], 'geoip_backup_mismatch')
        self.assertEqual(self.path.read_bytes(), country('DE'))

    def test_finish_only_metadata_after_crash_and_preserve_original_backup(self):
        self.install(1, country('IT'))
        self.create(2, country('NL'))
        pin = self.action(2, '--preview')['install_sha256']
        replace = asset_catalog_geoip._replace

        def fail_status(writer, target, *args):
            if target == geo.meta_path(self.path):
                raise OSError('simulated metadata interruption')
            replace(writer, target, *args)

        with patch.object(asset_catalog_geoip, '_replace', side_effect=fail_status):
            self.assertFalse(self.action(2, '--install-geoip', pin)['ok'])
        self.assertEqual(geo.database_status(self.path).version, 'catalog-v1')
        old_stamp = self.path.stat().st_ino, self.path.stat().st_mtime_ns
        retry = self.action(2, '--preview')
        self.assertTrue(retry['metadata_only'])
        self.assertEqual(self.action(2, '--install-geoip', pin)['code'], 'install_plan_mismatch')
        self.assertTrue(self.action(2, '--install-geoip', retry['install_sha256'])['ok'])
        self.assertEqual(geo.database_status(self.path).version, 'catalog-v2')
        self.assertEqual((self.path.stat().st_ino, self.path.stat().st_mtime_ns), old_stamp)
        self.assertEqual(self.action(2, '--preview')['code'], 'version_not_newer')
        plan = self.action(2, '--preview', restore=True)
        self.assertTrue(self.action(2, '--restore-sha256', plan['restore_sha256'], restore=True)['ok'])
        self.assertEqual(geo.database_status(self.path).version, 'catalog-v1')
        self.assertEqual(self.action(2, '--preview')['code'], 'version_not_newer')

    def test_crash_before_applied_marker_cannot_replace_unrelated_metadata(self):
        self.create(1, country('IT'))
        plan = self.action(1, '--preview')
        with patch.object(asset_catalog_geoip, '_mark_applied', side_effect=OSError):
            self.assertFalse(self.action(1, '--install-geoip', plan['install_sha256'])['ok'])
        self.assertTrue(self.action(1, '--preview')['metadata_only'])
        geo.write_meta(self.path, geo.COUNTRY_DATABASE, 'foreign')
        self.assertEqual(self.action(1, '--preview')['code'], 'version_not_newer')
        self.assertEqual(geo.database_status(self.path).version, 'foreign')

    def test_bad_rows_crc_trailing_member_and_size(self):
        valid = country('DE')
        rows = [b'192.0.2.2,192.0.2.1,DE', b'192.0.2.0,::1,DE', b'::1,::1,ZZ',
                b'::1,::2,DE,extra', b'::1,::2,de', b'::1,::2,DE\n::2,::3,NL',
                b'::1,::2,DE\n' + b'x' * 100, b'::1,::2,DE\n<script>', b'::1%lo,::2,DE']
        for raw in [*(gzip.compress(row) for row in rows), valid[:-2], valid + valid, valid + b'!', b'{}']:
            self.assertEqual(self.create(1, raw)['code'], 'invalid_asset')
        for field in ('MAX_COUNTRY_BYTES', 'MAX_COUNTRY_ROWS'):
            with patch.object(geoip, field, 1):
                self.assertEqual(self.create(1, valid)['code'], 'invalid_asset')
        self.assertFalse((self.home / 'v1').exists())

    @unittest.skipUnless(os.name == 'posix', 'POSIX links')
    def test_links_and_forged_history(self):
        self.install(1, country('DE'))
        self.create(2, country('FR'))
        other = self.home / 'linked'
        other.symlink_to(self.data)
        self.assertEqual(self.action(2, '--preview', data=other)['code'], 'unsafe_path')
        history = self.path.parent / '.signed-country'
        (history / 'v1' / 'catalog.sig').write_bytes(bytes(64))
        self.assertEqual(self.action(2, '--preview')['code'], 'invalid_catalog_signature')
        self.assertEqual(self.path.read_bytes(), country('DE'))
