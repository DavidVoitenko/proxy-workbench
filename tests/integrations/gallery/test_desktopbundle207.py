"""Approved subsets of a test-signed release in the owner window, entirely offline."""
import base64
from contextlib import closing, redirect_stdout
import io
import json
import os
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench import __main__ as cli
from proxy_workbench.base.storage import db
from proxy_workbench.integrations.gallery import profiles as profile_gallery
from proxy_workbench.proxies.checks import profiles
from tests.support import web_support
from tests.support.offline_guard import offline_network
from tests.delivery.catalog.test_asset_ui169 import ROUTE, encode, release


IDS = ['demo-public-api', 'demo-status-page', 'service-basic']


def signed():
    entries = [profile_gallery.load_entry(profile_gallery.DEFAULT_GALLERY / (name + '.json')) for name in IDS]
    return release(profile_bundle=json.dumps(entries).encode())


def files(home, body):
    folder = home / 'release'
    folder.mkdir()
    for name, value in body['files'].items():
        (folder / name).write_bytes(base64.b64decode(value))
    key = home / 'publisher.pub'
    key.write_bytes(base64.b64decode(body['public_key']))
    return folder, key


def saved(home):
    with closing(db.connect(home, read_only=True)) as conn:
        return profiles.ProfileStore(conn).list(include_archived=True)


class DesktopBundle(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.server = web_support.ServerFixture(self.home)
        self.addCleanup(self.server.close)
        self.body = signed()
        self.plan = dict(self.body, action='plan-profiles', profile_ids=IDS[1:][::-1])

    def post(self, payload):
        response = self.server.client.post(ROUTE, json=payload)
        self.assertEqual(response.status_code, 200)
        for marker in ('example.invalid', str(self.home), self.body['public_key'], 'PRIVATE'):
            self.assertNotIn(marker, response.text)
        return response.json()

    def install(self):
        data = self.post(self.plan)
        self.assertEqual(data['code'], 'profiles_planned')
        self.assertFalse(data['applied'])
        self.assertEqual([row['id'] for row in data['profiles']], IDS[1:])
        return dict(self.plan, action='install-profiles', confirm=True, ticket=data['ticket'])

    def test_strict_selection_and_one_shot_confirmation(self):
        preview = self.post(self.body)
        self.assertEqual([row['id'] for row in preview['preview']['profile_bundle']], IDS)
        self.assertNotIn('ticket', preview)
        for bad in ([], IDS[:1] * 2, ['PRIVATE'], [None], [True], IDS[0]):
            self.assertEqual(self.post(dict(self.plan, profile_ids=bad))['code'], 'invalid_profile_selection')
        self.assertEqual(self.post(release(profile_bundle=b'[{}]'))['code'], 'invalid_asset')
        payload = self.install()
        for change in (dict(confirm=1), dict(db='/PRIVATE'), dict(archive_sha256='0' * 64)):
            self.assertEqual(self.post(dict(payload, **change))['code'], 'invalid_request')
        self.assertEqual(self.post(dict(payload, profile_ids=IDS[:2]))['code'], 'install_plan_mismatch')
        self.assertEqual(self.post(payload)['code'], 'install_plan_mismatch')
        self.assertEqual(self.post(dict(self.install(), action='archive-profiles'))['code'], 'install_plan_mismatch')
        altered = dict(self.body['files'], **{'profile.json': encode(b'{}')})
        self.assertEqual(self.post(dict(self.install(), files=altered))['code'], 'asset_mismatch')
        self.assertFalse((self.home / db.DB_FILENAME).exists())

    def test_second_write_rollback_and_stale_archive(self):
        db.migrate(self.home)
        original = profile_gallery.install
        count = 0

        def fail_second(*args, **kwargs):
            nonlocal count
            count += 1
            if count == 2:
                raise sqlite3.OperationalError('PRIVATE')
            return original(*args, **kwargs)

        with patch.object(profile_gallery, 'install', side_effect=fail_second):
            self.assertEqual(self.post(self.install())['code'], 'profile_database_unavailable')
        self.assertEqual(count, 2)
        self.assertFalse(saved(self.home))
        result = self.post(self.install())
        undo = dict(self.plan, action='archive-profiles', ticket=result['ticket'], confirm=True)
        with closing(db.connect(self.home)) as conn:
            store = profiles.ProfileStore(conn)
            store.create('Local', store.list()[0].spec, is_default=True)
        self.assertEqual(self.post(undo)['code'], 'archive_plan_mismatch')
        self.assertFalse(any(row.archived for row in saved(self.home)))
        self.assertEqual(self.post(dict(self.plan, profile_ids=IDS[:2]))['code'], 'profile_conflict')

    def test_first_import_receipt_usable_by_cli(self):
        folder, key = files(self.home, self.body)
        result = self.post(self.install())
        self.assertEqual(result['code'], 'profiles_installed')
        self.assertEqual({row.profile_id for row in saved(self.home)}, {r['profile_id'] for r in result['profiles']})
        self.assertFalse(any(row.is_default for row in saved(self.home)))
        with redirect_stdout(io.StringIO()) as out:
            rc = cli.main(['asset-catalog', 'verify', '--directory', str(folder), '--version', '7',
                           '--public-key-file', str(key), '--confirm-sha256', self.body['confirm_sha256'],
                           '--db', str(self.home), '--profile-id', IDS[1], '--profile-id', IDS[2],
                           '--archive-profiles', result['archive_sha256']])
        self.assertEqual(json.loads(out.getvalue())['code'], 'profiles_archived')
        self.assertEqual(rc, 0)
        self.assertEqual([row.archived for row in saved(self.home)], [True, True])
        self.assertEqual(self.post(self.plan)['code'], 'profile_conflict')


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'opt-in Desktop browser test')
class DesktopBundleBrowser(unittest.TestCase):
    def test_choose_cancel_import_and_archive(self):
        from playwright.sync_api import expect
        from tests.proxies.checks import test_personal_browser as browser

        browser.PersonalBrowser.setUp(self)
        body = signed()
        folder, key = files(self.home, body)
        area = self.page.locator('#asset-review')
        button = lambda name: area.get_by_role('button', name=name, exact=True)
        button('Review a release').click()
        area.get_by_label('Trusted Ed25519 public key file').set_input_files(key)
        area.get_by_label('Expected release number').fill('7')
        area.get_by_label('Expected SHA-256 of catalog.json').fill(body['confirm_sha256'])
        area.get_by_label('Local release folder').set_input_files(folder)
        button('Verify and preview').click()
        expect(area.get_by_role('checkbox')).to_have_count(3)
        plan = button('Preview selected profiles')
        expect(plan).to_be_disabled()
        for name in IDS[1:]:
            area.get_by_role('checkbox', name=name).check()
        plan.click()
        install = button('Import selected profiles')
        expect(install).to_be_enabled()
        expect(area).not_to_contain_text(IDS[0])
        self.page.once('dialog', lambda dialog: dialog.dismiss())
        install.click()
        expect(install).to_be_enabled()
        self.page.on('dialog', lambda dialog: dialog.accept())
        with self.page.expect_request('**' + ROUTE) as request:
            install.click()
        self.assertEqual(request.value.post_data_json['profile_ids'], IDS[1:])
        expect(area.get_by_role('status')).to_contain_text('Profiles saved · 2')
        expect(area).to_contain_text('Archive receipt')
        records = saved(self.home)
        self.assertEqual(len(records), 2)
        for row in records:
            expect(area).to_contain_text(row.profile_id)
            self.assertFalse(row.archived or row.is_default)
        button('Archive this batch').click()
        expect(area.get_by_role('status')).to_contain_text('Profiles archived · 2')
        self.assertEqual([row.archived for row in saved(self.home)], [True, True])
        expect(button('Archive this batch')).to_have_count(0)
