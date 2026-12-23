"""One explicitly confirmed profile from a synthetic local release, loopback only."""
import base64
from contextlib import closing
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench.delivery.catalog import panel
from proxy_workbench.base.storage import db
from proxy_workbench.integrations.gallery import profiles as profile_gallery
from proxy_workbench.proxies.checks import profiles
from tests.support import web_support
from tests.support.offline_guard import offline_network
from tests.delivery.catalog.test_asset_ui169 import ROUTE, encode, release


class AssetProfile(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.server = web_support.ServerFixture(self.home)
        self.addCleanup(self.server.close)
        self.body = release()
        self.database = self.home / db.DB_FILENAME

    def post(self, payload):
        response = self.server.client.post(ROUTE, json=payload)
        self.assertEqual(response.status_code, 200)
        for marker in ('example.invalid', str(self.home), self.body['public_key'], 'PRIVATE'):
            self.assertNotIn(marker, response.text)
        return response.json()

    def plan(self):
        result = self.post(dict(self.body, action='plan'))
        self.assertEqual(result['code'], 'profile_planned')
        self.assertFalse(result['applied'])
        self.assertEqual(result['valid_seconds'], 120)
        self.assertEqual(result['profile']['targets'], ['demo.api-version', 'demo.api-health'])
        return dict(self.body, action='install', ticket=result['ticket'], confirm=True)

    def saved(self):
        with closing(db.connect(self.database, read_only=True)) as conn:
            return profiles.ProfileStore(conn).list(include_archived=True)

    def test_explicit_one_shot_create_in_fresh_workspace(self):
        self.assertNotIn('ticket', self.post(self.body))
        payload = self.plan()
        for change in (dict(confirm=1), dict(confirm=False), dict(db='/PRIVATE'), dict(path='/PRIVATE'),
                       dict(install_profile='0' * 64), dict(ticket=None)):
            self.assertEqual(self.post(dict(payload, **change)), dict(ok=False, code='invalid_request'))
        self.assertFalse(self.database.exists())
        self.assertEqual(self.post(dict(payload, ticket=self.body['confirm_sha256']))['code'], 'install_plan_mismatch')
        result = self.post(payload)
        self.assertEqual(result['code'], 'profile_installed')
        self.assertTrue(result['applied'])
        self.assertEqual(self.post(payload)['code'], 'install_plan_mismatch')
        self.assertEqual(self.post(dict(self.body, action='plan'))['code'], 'profile_conflict')
        saved, = self.saved()
        self.assertEqual((saved.profile_id, saved.revision), (result['profile_id'], result['profile_revision']))
        self.assertFalse(saved.is_default)
        self.assertFalse((self.home / 'last-profile.txt').exists())
        self.assertFalse(self.server.app.running())

    def test_reverify_all_bytes_and_bind_to_one_release(self):
        old = self.plan()
        payload = self.plan()
        self.assertEqual(self.post(old)['code'], 'install_plan_mismatch')
        files = dict(payload['files'])
        files['filter.json'] = encode(base64.b64decode(files['filter.json']) + b' ')
        self.assertEqual(self.post(dict(payload, files=files))['code'], 'asset_mismatch')
        self.assertEqual(self.post(payload)['code'], 'install_plan_mismatch')
        other = dict(release(), action='install', ticket=self.plan()['ticket'], confirm=True)
        self.assertEqual(self.post(other)['code'], 'install_plan_mismatch')
        self.assertFalse(self.database.exists())

    def test_database_creation_edit_and_busy_reject_stale_plan(self):
        new = self.plan()
        db.migrate(self.home)
        self.assertEqual(self.post(new)['code'], 'install_plan_mismatch')
        payload = self.plan()
        entry = profile_gallery.validate_entry(json.loads(base64.b64decode(self.body['files']['profile.json'])))
        with closing(db.connect(self.database)) as conn:
            profiles.ProfileStore(conn).create('Intervening', entry.spec)
        self.assertEqual(self.post(payload)['code'], 'install_plan_mismatch')
        busy = self.plan()
        with patch.object(self.server.app, 'running', return_value=True):
            self.assertEqual(self.post(busy)['code'], 'profile_database_unavailable')
        self.assertEqual([row.name for row in self.saved()], ['Intervening'])
        self.assertTrue(self.post(self.plan())['applied'])
        self.assertEqual(len(self.saved()), 2)

    def test_expiry_before_and_during_insert_rolls_back(self):
        db.migrate(self.home)
        payload = self.plan()
        self.server.app._asset_profile_review.mono -= panel._TTL
        self.assertEqual(self.post(payload)['code'], 'install_plan_mismatch')
        payload = self.plan()
        pending = self.server.app._asset_profile_review
        install = profile_gallery.install

        def expire(*args, **kwargs):
            ref = install(*args, **kwargs)
            pending.wall -= panel._TTL
            return ref

        with patch.object(profile_gallery, 'install', side_effect=expire) as inserted:
            self.assertEqual(self.post(payload)['code'], 'install_plan_mismatch')
            inserted.assert_called_once()
        self.assertFalse(self.saved())


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'opt-in Desktop browser test')
class AssetProfileBrowser(unittest.TestCase):
    def test_preview_cancel_edit_and_confirm(self):
        from playwright.sync_api import expect
        from tests.proxies.checks import test_personal_browser as browser

        browser.PersonalBrowser.setUp(self)
        payload = release()
        folder = self.home / 'release'
        folder.mkdir()
        for name, value in payload['files'].items():
            (folder / name).write_bytes(base64.b64decode(value))
        key = self.home / 'publisher.pub'
        key.write_bytes(base64.b64decode(payload['public_key']))
        area = self.page.locator('#asset-review')
        area.get_by_role('button', name='Review a release').click()
        area.get_by_label('Trusted Ed25519 public key file').set_input_files(key)
        area.get_by_label('Expected release number').fill('7')
        area.get_by_label('Local release folder').set_input_files(folder)
        pin = area.get_by_label('Expected SHA-256 of catalog.json')
        install = area.get_by_role('button', name='Import one profile')

        def preview():
            pin.fill(payload['confirm_sha256'])
            area.get_by_role('button', name='Verify and preview').click()
            area.get_by_role('button', name='Preview profile import').click()
            expect(area).to_contain_text('demo.api-version')
            expect(area).not_to_contain_text('example.invalid')

        preview()
        self.page.once('dialog', lambda dialog: dialog.dismiss())
        install.click()
        expect(install).to_be_enabled()
        pin.fill('0' * 64)
        expect(install).to_have_count(0)
        preview()
        self.page.once('dialog', lambda dialog: dialog.accept())
        with self.page.expect_request('**' + ROUTE) as request:
            install.click()
        self.assertIs(request.value.post_data_json['confirm'], True)
        expect(area.get_by_role('status')).to_contain_text('Profile saved')
        expect(install).to_have_count(0)
        with closing(db.connect(self.home, read_only=True)) as conn:
            saved, = profiles.ProfileStore(conn).list()
        expect(area.get_by_role('status')).to_contain_text(saved.profile_id)
        self.assertFalse(saved.is_default)
