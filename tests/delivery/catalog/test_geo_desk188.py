"""Owner Desktop GeoIP installation and recovery, synthetic files and loopback only."""
import os
from pathlib import Path
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from proxy_workbench.delivery.catalog import releases as catalog, panel
from proxy_workbench.proxies.checks.geography import geo, geoip
from proxy_workbench.base import maintenance
from tests.support import web_support
from tests.support.offline_guard import offline_network
from tests.delivery.catalog.test_asset_ui169 import ROUTE
from tests.proxies.checks.geography.test_signed_geo187 import country


def release(home, key, version=7, code='DE'):
    public = key.public_key().public_bytes_raw()
    (home / 'asset-publisher.pub').write_text(public.hex())
    cache = home / 'signed-assets'
    cache.mkdir(mode=0o700, exist_ok=True)
    root = cache / f'v{version}'
    root.mkdir(mode=0o700)
    assets = {}
    for kind, raw in (
            ('geodata', b'{"tzdb":"2026a","cldr":"123","regions":{"DE":["de-DE","Test/Private"]}}'),
            ('geoip', country(code))):
        (root / catalog._asset_name(kind)).write_bytes(raw)
        assets[kind] = dict(size=len(raw), sha256=catalog._sha(raw))
    now = int(time.time())
    manifest = catalog._json(dict(format='proxy-workbench-assets-v1', publisher=catalog._sha(public),
                                  version=version, issued_at=now - 60, expires_at=now + 3600, assets=assets))
    (root / 'catalog.json').write_bytes(manifest)
    (root / 'catalog.sig').write_bytes(key.sign(catalog._DOMAIN + manifest))
    return dict(action='geoip-plan', version=str(version), confirm_sha256=catalog._sha(manifest))


@unittest.skipIf(os.name == 'nt' and sys.version_info < (3, 13), 'private Windows mkdir required')
class DesktopGeoIP(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.enterContext(patch.object(catalog, '_fetch', side_effect=AssertionError))
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.server = web_support.ServerFixture(self.home)
        self.addCleanup(self.server.close)
        self.key = Ed25519PrivateKey.generate()
        self.request = release(self.home, self.key)
        self.folder = self.home / 'signed-assets' / 'v7'
        self.live = geoip.default_path(self.home)
        self.public = self.home / 'asset-publisher.pub'

    def post(self, payload, expected):
        response = self.server.client.post(ROUTE, json=payload)
        self.assertEqual(response.status_code, 200)
        for marker in (str(self.home), 'Test/Private', '192.0.2.', '2001:db8', 'install_sha256',
                       'restore_sha256', self.key.public_key().public_bytes_raw().hex()):
            self.assertNotIn(marker, response.text)
        result = response.json()
        self.assertEqual(result['code'], expected)
        if not result['ok']:
            self.assertEqual(set(result), {'ok', 'code'})
        return result

    def plan(self, restore=False):
        result = self.post(dict(self.request, action='geoip-restore-plan' if restore else 'geoip-plan'),
                           'geoip_restore_planned' if restore else 'geoip_planned')
        self.assertFalse(result['applied'])
        self.assertEqual(result['valid_seconds'], panel._TTL)
        self.assertEqual(result['ranges'], dict(ipv4_ranges=1, ipv6_ranges=1, countries=2))
        return dict(self.request, action='geoip-restore' if restore else 'geoip-install',
                    ticket=result['ticket'], confirm=True)

    def test_owner_only_no_client_paths_or_key_and_explicit_one_shot(self):
        denied = self.server.client.post(ROUTE, json=self.request, headers={'X-Workbench-Token': 'wrong'})
        self.assertEqual(denied.status_code, 403)
        for field in ('path', 'data', 'cache', 'directory', 'public_key_file', 'public_key', 'files', 'ticket'):
            self.post(dict(self.request, **{field: 'outside'}), 'invalid_request')
        for version in ('../7', '07', '7/../8', '７', 7, True):
            self.post(dict(self.request, version=version), 'invalid_version')
        self.post(dict(self.request, confirm_sha256='0' * 64), 'catalog_mismatch')
        self.post(dict(self.request, confirm_sha256=None), 'invalid_digest')
        old = self.plan()
        payload = self.plan()
        self.post(old, 'install_plan_mismatch')
        for change in (dict(confirm=1), dict(confirm=False), dict(ticket=None), dict(install_geoip='0' * 64)):
            self.post(dict(payload, **change), 'invalid_request')
        self.post(dict(payload, action='geoip-restore'), 'install_plan_mismatch')
        self.post(payload, 'install_plan_mismatch')
        self.assertFalse(self.live.parent.exists())
        payload = self.plan()
        self.assertTrue(self.post(payload, 'geoip_installed')['applied'])
        self.post(payload, 'install_plan_mismatch')
        self.post(dict(self.request, action='geoip-restore-plan'), 'geoip_backup_unavailable')
        self.assertEqual(self.server.app.geo().lookup('192.0.2.2'), 'DE')

    def test_reverify_key_release_all_files_lifetime_and_busy(self):
        for path, replacement, expected in (
                (self.public, b'0' * 64, 'invalid_catalog_signature'),
                (self.folder / 'geodata.json', b'{}', 'asset_mismatch'),
                (self.folder / geoip.DB_NAME, country('IT'), 'asset_mismatch'),
                (self.folder / 'catalog.sig', bytes(64), 'invalid_catalog_signature')):
            payload = self.plan()
            before = path.read_bytes()
            path.write_bytes(replacement)
            self.post(payload, expected)
            path.write_bytes(before)
            self.post(payload, 'install_plan_mismatch')
        payload = self.plan()
        self.server.app._asset_geoip_review.wall -= panel._TTL
        self.post(payload, 'install_plan_mismatch')
        with patch.object(catalog.time, 'time', return_value=time.time() + 4000):
            self.post(self.request, 'catalog_expired')
        payload = self.plan()
        with patch.object(self.server.app, 'running', return_value=True):
            self.post(payload, 'geoip_busy')
        payload = self.plan()
        with maintenance.exclusive_lock(self.home / 'workbench.lock'):
            self.post(payload, 'geoip_busy')
        self.assertFalse(self.live.exists())
        payload = self.plan()
        self.live.parent.mkdir()
        self.live.write_bytes(country('IT'))
        self.post(payload, 'install_plan_mismatch')
        self.assertEqual(self.live.read_bytes(), country('IT'))

    def test_expiry_during_reverification_and_busy_geoip_writer(self):
        payload = self.plan()
        pending = self.server.app._asset_geoip_review
        checked = catalog._checked_asset

        def expire(*args):
            pending.mono -= panel._TTL
            return checked(*args)

        with patch.object(catalog, '_checked_asset', side_effect=expire):
            self.post(payload, 'install_plan_mismatch')
        payload = self.plan()
        self.live.parent.mkdir()
        with catalog.dist._writer(self.live.parent):
            self.post(payload, 'geoip_busy')
        self.assertFalse(self.live.exists())
        self.assertFalse((self.live.parent / '.signed-country').exists())

    def test_offline_rollback_rechecks_local_state_and_keeps_version_floor(self):
        self.post(self.plan(), 'geoip_installed')
        self.assertEqual(self.server.app.geo().lookup('192.0.2.1'), 'DE')
        first = self.request
        self.request = release(self.home, self.key, 8, 'IT')
        self.post(self.plan(), 'geoip_installed')
        self.assertEqual(self.server.app.geo().lookup('192.0.2.1'), 'IT')
        (self.home / 'signed-assets').rename(self.home / 'unavailable')
        payload = self.plan(restore=True)
        self.live.write_bytes(country('FR'))
        self.post(payload, 'geoip_changed')
        self.post(dict(self.request, action='geoip-restore-plan'), 'geoip_changed')
        self.live.write_bytes(country('IT'))
        payload = self.plan(restore=True)
        backup = self.live.parent / '.signed-country' / 'v8' / 'previous.gz'
        backup.write_bytes(country('FR'))
        self.post(payload, 'geoip_backup_mismatch')
        self.assertEqual(self.live.read_bytes(), country('IT'))
        backup.write_bytes(country('DE'))
        with patch.object(catalog.time, 'time', return_value=time.time() + 4000):
            payload = self.plan(restore=True)
            self.assertTrue(self.post(payload, 'geoip_restored')['applied'])
            self.post(payload, 'install_plan_mismatch')
        self.assertEqual(self.server.app.geo().lookup('192.0.2.1'), 'DE')
        self.assertEqual(geo.database_status(self.live).version, 'catalog-v7')
        (self.home / 'unavailable').rename(self.home / 'signed-assets')
        self.post(first, 'version_not_newer')
        self.post(self.request, 'version_not_newer')

    @unittest.skipUnless(os.name == 'posix', 'POSIX permissions and links')
    def test_unsafe_local_files_and_cache(self):
        for path in (self.folder, self.folder.parent, self.public):
            path.chmod(0o777)
            self.post(self.request, 'unsafe_permissions')
            path.chmod(0o700 if path.is_dir() else 0o600)
            other = path.with_name('outside')
            path.rename(other)
            path.symlink_to(other)
            self.post(self.request, 'unsafe_path')
            path.unlink()
            other.rename(path)
        self.assertFalse(self.live.exists())


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'opt-in Desktop browser test')
class DesktopGeoIPBrowser(unittest.TestCase):
    def test_cancel_change_install_and_restore(self):
        from playwright.sync_api import expect
        from tests.proxies.checks import test_personal_browser as browser

        browser.PersonalBrowser.setUp(self)
        request = release(self.home, Ed25519PrivateKey.generate())
        live = geoip.default_path(self.home)
        live.parent.mkdir()
        live.write_bytes(country('IT'))
        area = self.page.locator('#asset-review')
        area.get_by_role('button', name='Signed GeoIP database').click()
        area.get_by_label('Expected release number').fill('7')
        pin = area.get_by_label('Expected SHA-256 of catalog.json')
        pin.fill(request['confirm_sha256'])
        plan = area.get_by_role('button', name='Preview GeoIP installation')
        install = area.get_by_role('button', name='Install GeoIP database')
        with self.page.expect_request('**' + ROUTE) as sent:
            plan.click()
        self.assertEqual(sent.value.post_data_json, request)
        expect(area).to_contain_text('IPv4 ranges · 1')
        self.page.once('dialog', lambda dialog: dialog.dismiss())
        install.click()
        self.assertEqual(live.read_bytes(), country('IT'))
        pin.fill('0' * 64)
        expect(install).to_have_count(0)
        pin.fill(request['confirm_sha256'])
        plan.click()
        self.page.on('dialog', lambda dialog: dialog.accept())
        install.click()
        expect(area.get_by_role('status')).to_contain_text('GeoIP release 7 installed')
        self.assertEqual(live.read_bytes(), country('DE'))
        area.get_by_role('button', name='Preview GeoIP rollback').click()
        area.get_by_role('button', name='Restore previous GeoIP database').click()
        expect(area.get_by_role('status')).to_contain_text('Previous GeoIP database restored')
        self.assertEqual(live.read_bytes(), country('IT'))
        current = area.locator('p').filter(has_text='Current database').locator('code')
        expect(current).to_have_text(catalog._sha(country('IT')))
