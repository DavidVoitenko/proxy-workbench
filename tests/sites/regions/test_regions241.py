"""Desktop mirror approval uses the existing signed, offline asset workflow."""
import json
import os
import sys
import time
from types import SimpleNamespace
import unittest

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from proxy_workbench.delivery.catalog import releases as asset_catalog, bundles
from proxy_workbench.sites.regions import options as desktop, presets
from proxy_workbench.delivery.pipx_update import _json, _sha
from tests.proxies.checks import test_personal_browser as browser
from tests.sites.regions import test_region240 as prior


@unittest.skipIf(os.name == 'nt' and sys.version_info < (3, 13), 'private Windows mkdir required')
class DesktopMirrors(unittest.TestCase):
    release = prior.RegionalMirrors.release
    catalog = prior.RegionalMirrors.catalog
    cli = prior.RegionalMirrors.cli

    def setUp(self):
        prior.RegionalMirrors.setUp(self)
        self.app = SimpleNamespace(data=self.data)
        self.operator = self.data / desktop.PUBLIC_KEY
        self.operator.write_text(self.key)
        self.show = dict(action='show', country='DE', public_key='')
        self.installed = desktop.action(self.app, self.show)
        self.preview = dict(self.show, action='preview_mirrors', language='ru',
                            revision=6, digest=self.installed['digest'])

    def approve(self):
        token = desktop.action(self.app, self.preview)['preview_sha256']
        return dict(self.preview, action='apply_mirrors', confirm=True, preview_sha256=token)

    def refused(self, payload, code):
        with self.assertRaisesRegex(presets.PresetError, '^' + code + '$'):
            desktop.action(self.app, payload)

    def test_only_the_order_changes_with_two_cached_catalogs_and_an_existing_selection(self):
        cache = self.data / 'signed-assets'
        cache.mkdir(mode=0o700)
        pins = []
        for version in (7, 8):
            folder = cache / f'v{version}'
            folder.mkdir(mode=0o700)
            raw = _json(dict(format='proxy-workbench-assets-v1', version=version, publisher=_sha(self.public),
                             issued_at=self.now - 60, expires_at=self.now + 600,
                             assets=dict(geoip=dict(size=1, sha256='0'*64))))
            (folder / 'catalog.json').write_bytes(raw)
            (folder / 'catalog.sig').write_bytes(self.asset_key.sign(asset_catalog._DOMAIN + raw))
            pins.append(dict(version=version, catalog_sha256=_sha(raw)))
        state = self.data / 'signed-bundles.json'
        state.write_bytes(_json(dict(format=bundles._FORMAT, publisher=_sha(self.public),
                                     highest=8, active=pins[1], previous=pins[0])))
        state.chmod(0o600)
        old = ['jsdelivr:team/data@' + 'a'*40, 's3:previous']
        self.path.write_bytes(_json(dict(pins[1], mirrors=old)))

        def snapshot():
            return {p: (p.stat().st_ino, p.read_bytes()) for p in self.data.rglob('*')
                    if p.is_file() and p != self.path and p.name != '.install.lock'}

        before = snapshot()
        shown = desktop.action(self.app, self.preview)
        self.assertEqual(shown['previous_mirrors'], old)
        self.assertEqual(shown['warning'], 'Проверьте.')
        self.assertEqual(shown['asset_publisher_sha256'], _sha(self.public))
        self.assertEqual(shown['plan'], dict(pins[1], mirrors=self.mirrors))
        self.assertEqual(shown['previous_sha256'], _sha(self.path.read_bytes()))
        self.assertNotIn(str(self.root), json.dumps(shown))
        self.assertNotIn(self.key, json.dumps(shown))
        self.assertEqual(desktop.action(self.app, self.approve())['status'], 'applied')
        self.assertEqual(json.loads(self.path.read_bytes()), shown['plan'])
        self.assertEqual(snapshot(), before)
        stamp = self.path.stat().st_ino
        self.assertFalse(desktop.action(self.app, self.preview)['changed'])
        self.assertEqual(desktop.action(self.app, self.approve())['status'], 'unchanged')
        self.assertEqual(self.path.stat().st_ino, stamp)

    def test_confirmation_is_independent_and_accepts_no_paths_urls_or_download_switches(self):
        approved = self.approve()
        for extra in (dict(path='PRIVATE'), dict(mirrors=['s3:other']), dict(allow_download=True),
                      dict(plan=self.plan), dict(package='PRIVATE'), dict(revision=True),
                      dict(digest=None), dict(preview_sha256=None)):
            self.refused(dict(approved, **extra), 'invalid_request')
        self.refused(dict(approved, confirm=1), 'confirmation_required')
        self.refused(dict(self.preview, confirm=True), 'invalid_request')
        self.refused(dict(approved, revision=5), 'revision_changed')
        self.refused(dict(approved, digest='0'*64), 'release_digest_mismatch')
        self.refused(dict(approved, language='unknown'), 'invalid_language')
        self.refused(dict(approved, language='en'), 'plan_changed')
        self.refused(dict(approved, country='NL'), 'plan_changed')
        cli = self.cli(*self.de)
        self.assertNotIn('previous_mirrors', cli)
        self.refused(dict(approved, preview_sha256=cli['preview_sha256']), 'plan_changed')
        self.assertEqual(self.path.read_bytes(), self.original)

    def test_replacement_of_any_reviewed_file_invalidates_approval(self):
        for path in (self.operator, self.publisher, self.path, presets._latest(self.data / 'region-presets')):
            with self.subTest(name=path.name):
                approved = self.approve()
                copy = self.root / 'replacement'
                copy.write_bytes(path.read_bytes())
                copy.replace(path)
                self.refused(approved, 'plan_changed')
        approved = self.approve()
        presets.install(self.data, self.release(7, countries=self.countries), self.key, confirmed=True)
        self.refused(approved, 'release_digest_mismatch')
        self.assertEqual(self.path.read_bytes(), self.original)

    def test_without_a_plan_or_recommendation_the_form_still_works(self):
        self.path.rename(self.root / 'saved')
        self.refused(self.preview, 'mirror_plan_required')
        form = dict(self.show, action='apply', revision=6, confirm=True, digest=self.installed['digest'])
        self.assertEqual(desktop.action(self.app, form)['options'], self.installed['options'])
        presets.install(self.data, self.catalog(7), self.key, confirmed=True)
        digest = desktop.action(self.app, self.show)['digest']
        self.refused(dict(self.preview, revision=7, digest=digest), 'asset_mirrors_unavailable')
        self.assertEqual(desktop.action(self.app, dict(form, revision=7, digest=digest))['revision'], 7)
        self.assertFalse(self.path.exists())


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
class Browser(unittest.TestCase):
    release = prior.RegionalMirrors.release
    catalog = prior.RegionalMirrors.catalog

    def test_install_compare_cancel_change_country_and_replace_separately(self):
        from playwright.sync_api import expect

        browser.PersonalBrowser.setUp(self)
        self.root = self.source = self.home
        self.now = int(time.time())
        self.signer = Ed25519PrivateKey.generate()
        key = self.signer.public_key().public_bytes_raw().hex()
        data = self.server.app.data
        presets.install(data, self.catalog(4), key, confirmed=True)
        (data / desktop.PUBLIC_KEY).write_text(key)
        public = Ed25519PrivateKey.generate().public_key().public_bytes_raw()
        (data / 'asset-publisher.pub').write_text(public.hex())
        old = ['https://example.org/approved/files', 'gcs:second-bucket']
        new = ['gcs:de-first', 's3:backup-de']
        plan = dict(version=8, catalog_sha256='1'*64, mirrors=old)
        path = data / 'asset-mirrors.json'
        path.write_bytes(_json(plan))
        countries = json.loads(self.catalog(7, rate=37).read_bytes())['countries']
        countries['DE']['asset_mirrors'] = new
        raw = self.release(7, countries=countries).read_bytes()
        page = self.page
        page.locator('[data-tab="scan"]').first.click()
        area = page.locator('#region-options')
        area.locator('summary').first.click()
        country = area.locator('#region-options-country')
        country.fill('DE')
        before = page.locator('#rate').input_value()
        area.locator('#region-options-file').set_input_files(
            dict(name='PRIVATE.json', mimeType='application/json', buffer=raw))
        area.get_by_role('button', name='Review signed file').click()
        panel = area.locator('#region-options-mirrors')
        compare = panel.get_by_role('button', name='Compare mirrors')
        replace = panel.get_by_role('button', name='Replace mirror list')
        expect(panel).to_contain_text(new[0])
        expect(compare).to_be_hidden()
        page.once('dialog', lambda dialog: dialog.accept())
        area.get_by_role('button', name='Install package').click()
        compare.click()
        expect(replace).to_be_visible()
        expect(panel.locator('li')).to_have_text(old + new)
        expect(panel).to_contain_text(_sha(public))
        expect(panel).to_contain_text(plan['catalog_sha256'])
        expect(panel.locator('a')).to_have_count(0)
        prompts = []
        page.once('dialog', lambda dialog: (prompts.append(dialog.message), dialog.dismiss()))
        replace.click()
        self.assertIn('\n'.join(old), prompts[0])
        self.assertIn('\n'.join(new), prompts[0])
        self.assertEqual(path.read_bytes(), _json(plan))
        country.fill('NL')
        expect(replace).to_be_hidden()
        area.get_by_role('button', name='Preview preset').click()
        expect(area).to_contain_text('NL · revision 7')
        expect(compare).to_be_hidden()
        country.fill('DE')
        area.get_by_role('button', name='Preview preset').click()
        compare.click()
        page.on('dialog', lambda dialog: dialog.accept())
        with page.expect_response(lambda r: r.url.endswith('/api/region-options')) as response:
            replace.click()
        expect(panel).to_contain_text('Mirror list saved')
        self.assertNotIn('gcs:', response.value.request.post_data)
        self.assertEqual(json.loads(path.read_bytes()), dict(plan, mirrors=new))
        expect(page.locator('#rate')).to_have_value(before)
        compare.click()
        expect(panel).to_contain_text('already matches')
        expect(replace).to_be_hidden()
        expect(area).not_to_contain_text('workspace.')
        area.get_by_role('button', name='Apply to form').click()
        expect(page.locator('#rate')).to_have_value('37')
        area.get_by_role('button', name='Undo changes').click()
        expect(page.locator('#rate')).to_have_value(before)
        self.assertEqual(json.loads(path.read_bytes()), dict(plan, mirrors=new))
