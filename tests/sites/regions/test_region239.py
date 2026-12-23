"""Offline Desktop imports with a disposable operator and signed synthetic packages."""
import base64
import hashlib
import os
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from proxy_workbench.sites.regions import options as desktop, presets
from tests.proxies.checks import test_personal_browser as browser
from tests.sites.regions import test_region236 as batch


def encoded(raw):
    return base64.b64encode(raw).decode('ascii')


class DesktopImport(unittest.TestCase):
    release = batch.BatchRegionTests.release
    catalog = batch.BatchRegionTests.catalog

    def setUp(self):
        batch.BatchRegionTests.setUp(self)
        self.app = SimpleNamespace(data=self.data)
        self.key_path = self.data / desktop.PUBLIC_KEY

    def preview(self, raw):
        return dict(action='preview', package=encoded(raw), country='DE', public_key=self.key)

    def approve(self, request):
        result = desktop.action(self.app, request)
        return dict(request, action='install', confirm=True, revision=result['revision'],
                    preview_sha256=result['preview_sha256'], digest=result['digest'])

    def refused(self, request, error):
        with self.assertRaisesRegex(presets.PresetError, '^' + error + '$'):
            desktop.action(self.app, request)

    def test_key_is_external_and_a_configured_key_cannot_be_overridden(self):
        request = self.preview(self.catalog(7).read_bytes())
        self.refused(dict(request, public_key=''), 'publisher_required')
        self.refused(dict(request, path='PRIVATE'), 'invalid_request')
        self.refused(dict(request, public_key='0' * 64), 'invalid_signature')
        self.assertFalse(self.data.exists())
        self.data.mkdir()
        self.key_path.write_bytes((self.key.upper() + '\r\n').encode('ascii'))
        other = Ed25519PrivateKey.generate()
        signed = self.catalog(8, signer=other).read_bytes()
        self.refused(dict(self.preview(signed), public_key=other.public_key().public_bytes_raw().hex()),
                     'invalid_publisher')
        self.refused(dict(self.preview(signed), public_key=''), 'invalid_signature')
        approved = self.approve(dict(request, public_key=''))
        self.key_path.write_text('bad')
        self.refused(approved, 'invalid_publisher')
        self.refused(request, 'invalid_publisher')
        self.assertFalse((self.data / 'region-presets').exists())

    def test_confirmation_covers_exact_file_country_revision_and_baseline(self):
        raw = self.catalog(7).read_bytes()
        approved = self.approve(self.preview(raw))
        self.assertFalse(self.data.exists())
        changed = raw + b'\n'
        for args, error in [
            (dict(confirm=1), 'confirmation_required'),
            (dict(package=encoded(changed)), 'revision_changed'),
            (dict(package=encoded(changed), digest=hashlib.sha256(changed).hexdigest()), 'plan_changed'),
            (dict(country='NL'), 'plan_changed'),
            (dict(preview_sha256=None), 'invalid_request'),
            (dict(revision=6), 'revision_changed'),
            (dict(package=encoded(raw.replace(b'"rate": 10', b'"rate": 11'))), 'invalid_signature'),
        ]:
            self.refused(dict(approved, **args), error)
        self.assertFalse(self.data.exists())
        presets.install(self.data, self.catalog(5), self.key, confirmed=True)
        self.refused(approved, 'plan_changed')
        fresh = self.approve(self.preview(raw))
        publish = presets._publish

        def race(*args, **kwargs):
            later = self.catalog(6).read_bytes()
            publish(self.data, later, presets._verified(later, self.key), self.key, None)
            return publish(*args, **kwargs)

        with patch.object(presets, '_publish', side_effect=race):
            self.refused(fresh, 'plan_changed')
        self.assertEqual(presets.show(self.data, 'DE', self.key)['revision'], 6)

    def test_expired_floor_country_retention_and_separate_application(self):
        old = self.catalog(6, expires_at=self.now)
        presets.install(self.data, old, self.key, confirmed=True, now=self.now - 1)
        for revision in (5, 6):
            self.refused(self.preview(self.catalog(revision).read_bytes()), 'revision_not_newer')
        self.refused(self.preview(self.catalog(7, codes=('NL',)).read_bytes()), 'country_unavailable')
        request = self.preview(self.catalog(8, codes=('DE', 'FR'), rate=15).read_bytes())
        preview = desktop.action(self.app, request)
        self.assertEqual(preview['changes']['DE']['before']['rate'], 10)
        self.assertEqual(preview['changes']['DE']['after']['rate'], 15)
        approved = self.approve(request)
        with patch.object(presets, '_clock', return_value=self.now + 600):
            self.refused(approved, 'expired')
        with patch.object(presets, '_sync_directory', side_effect=OSError):
            result = desktop.action(self.app, approved)
        self.assertEqual(result['storage_warning'], 'directory_sync_failed')
        self.assertEqual(result['warning']['en'], 'Review.')
        self.assertEqual(result['countries'], ['DE', 'FR'])
        self.refused(approved, 'revision_not_newer')
        apply = dict(action='apply', country='DE', public_key=self.key, revision=8, confirm=True)
        self.refused(dict(apply, digest='0' * 64), 'release_digest_mismatch')
        self.assertEqual(desktop.action(self.app, dict(apply, digest=result['digest']))['options']['rate'], 15)


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
class Browser(unittest.TestCase):
    release = batch.BatchRegionTests.release
    catalog = batch.BatchRegionTests.catalog

    def test_review_cancel_install_then_apply(self):
        import time
        from playwright.sync_api import expect

        browser.PersonalBrowser.setUp(self)
        self.root = self.source = self.home
        self.now = int(time.time())
        self.signer = Ed25519PrivateKey.generate()
        key = self.signer.public_key().public_bytes_raw().hex()
        data = self.server.app.data
        presets.install(data, self.catalog(4), key, confirmed=True)
        (data / desktop.PUBLIC_KEY).write_text(key)
        raw = self.catalog(7, codes=('DE', 'FR'), rate=32).read_bytes()
        page = self.page
        page.locator('[data-tab="scan"]').first.click()
        area = page.locator('#region-options')
        area.locator('summary').first.click()
        country = area.locator('#region-options-country')
        country.fill('DE')
        before = page.locator('#rate').input_value()
        area.locator('#region-options-file').set_input_files(
            dict(name='PRIVATE.json', mimeType='application/json', buffer=raw))
        with page.expect_response(lambda r: r.url.endswith('/api/region-options')) as response:
            area.get_by_role('button', name='Review signed file').click()
        self.assertNotIn('PRIVATE', response.value.request.post_data)
        expect(area).to_contain_text('Installed revision 4 → proposed revision 7')
        for summary in ('Added countries FR', 'Removed countries NL', 'Changed countries DE'):
            expect(area).to_contain_text(summary)
        area.get_by_text('Compare settings by country').click()
        expect(area.locator('details')).to_contain_text('10 → 32')
        install = area.get_by_role('button', name='Install package')
        page.once('dialog', lambda dialog: dialog.dismiss())
        install.click()
        self.assertEqual(presets.show(data, 'DE', key)['revision'], 4)
        dialogs = []
        page.on('dialog', lambda dialog: (dialogs.append(dialog.message), dialog.accept()))
        install.click()
        expect(area.get_by_role('status')).to_contain_text('Package installed')
        self.assertIn(hashlib.sha256(raw).hexdigest(), dialogs[0])
        self.assertEqual(presets.show(data, 'DE', key)['revision'], 7)
        expect(country).to_have_value('DE')
        expect(page.locator('#rate')).to_have_value(before)
        self.assertEqual(area.locator('datalist option').evaluate_all('rows => rows.map(r => r.value)'), ['DE', 'FR'])
        area.get_by_role('button', name='Apply to form').click()
        expect(page.locator('#rate')).to_have_value('32')
        area.get_by_role('button', name='Undo changes').click()
        expect(page.locator('#rate')).to_have_value(before)
        country.fill('FR')
        area.get_by_role('button', name='Preview preset').click()
        expect(area).to_contain_text('FR · revision 7')
        expect(area).not_to_contain_text('workspace.')
