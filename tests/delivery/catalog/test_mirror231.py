"""Owner review of a four-part signed release, with temporary keys and simulated mirrors."""
import json
import os
import sys
import unittest
from unittest.mock import patch

from proxy_workbench.delivery.catalog import releases as catalog, filter as filters, panel
from proxy_workbench.proxies.checks.geography import geoip
from tests.support import web_support
from tests.delivery.catalog import test_asset_bundles192 as fixture, test_catalog230 as sets
from tests.delivery.catalog import test_mirrors209 as mirrors
from tests.support.offline_guard import offline_network
from tests.delivery.catalog.test_asset_catalog149 import Response
from tests.delivery.catalog.test_asset_ui169 import ROUTE


class Release:
    publish = sets.FilterSet.publish
    read = sets.FilterSet.read

    def prepare(self):
        self.app = fixture.SignedBundles()
        self.addCleanup(self.app.doCleanups)
        self.app.setUp()
        if hasattr(self, 'server'):
            # Browser setup already created the isolated Desktop data directory.
            data = self.server.app.data.resolve()
            public = data / 'asset-publisher.pub'
            public.write_bytes(self.app.public.read_bytes())
            self.app.data, self.app.public = data, public
            self.app.selection = data / 'signed-bundles.json'
            self.app.cache = data / 'signed-assets'
        else:
            self.server = web_support.ServerFixture(self.app.data)
            self.addCleanup(self.server.close)
        self.enterContext(patch('subprocess.Popen', side_effect=AssertionError('unexpected process')))
        self.db = geoip.default_path(self.app.data)
        self.source = self.app.data / 'asset-mirrors.json'

    def configure(self, version, *, mirror=False):
        self.publish(version, mirror=mirror)
        self.plan = dict(version=version, catalog_sha256=self.app.pins[version],
                         mirrors=['gcs:first-bucket', 's3:backup-bucket'])
        self.source.write_text(json.dumps(self.plan))


def approval(action, plan):
    return dict(action=action, confirm=True, ticket=plan['ticket'])


@unittest.skipIf(os.name == 'nt' and sys.version_info < (3, 13), 'private Windows mkdir required')
class DesktopSet(Release, unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.prepare()

    def post(self, payload, code):
        response = self.server.client.post(ROUTE, json=payload)
        self.assertEqual(response.status_code, 200)
        for marker in (str(self.app.home), 'service.invalid', '192.0.2.', 'ads7.example.test',
                       'install_sha256', 'select_sha256', 'restore_sha256', self.app.public.read_text()):
            self.assertNotIn(marker, response.text)
        result = response.json()
        self.assertEqual(result['code'], code)
        if not result['ok']:
            self.assertEqual(set(result), {'ok', 'code'})
        return result

    def preview(self):
        return self.post(dict(action='set-cache'), 'set_planned')

    def install(self, version):
        self.configure(version)
        plan = self.preview()
        self.post(approval('set-install', plan), 'set_applied')
        self.read(version)
        return plan['set_sha256']

    def test_owner_only_and_explicit_source_bound_consent(self):
        self.configure(7, mirror=True)
        start = dict(action='set-plan')
        client = self.server.client
        self.assertEqual(client.post(ROUTE, json=start, headers={'X-Workbench-Token':'wrong'}).status_code, 403)
        for field in ('path', 'mirror', 'public_key', 'version', 'confirm_sha256', 'with_filter', 'apply_set'):
            self.post(dict(start, **{field:'unexpected'}), 'invalid_request')
        self.post(dict(action='set-cache'), 'set_unavailable')
        plan = self.post(start, 'set_mirrors')
        self.assertEqual(plan['mirrors'], self.plan['mirrors'])
        request = approval('set-download', plan)
        self.post(dict(request, confirm=1), 'invalid_request')
        self.post(dict(request, action='set-install'), 'install_plan_mismatch')
        self.post(request, 'install_plan_mismatch')
        request = approval('set-download', self.post(start, 'set_mirrors'))
        self.source.write_text(json.dumps(dict(self.plan, mirrors=self.plan['mirrors'][::-1])))
        self.post(request, 'install_plan_mismatch')
        self.app.http.assert_not_called()

        def change(*args):
            self.source.write_text(json.dumps(self.plan))
            return self.app.reply(*args)

        self.app.http.side_effect = change
        self.post(approval('set-download', self.post(start, 'set_mirrors')), 'changed_file')
        self.assertEqual(self.app.http.call_count, 1)
        self.assertFalse(self.db.exists())

    def test_offline_ticket_cache_and_cli_binding(self):
        self.configure(7)
        plan = self.preview()
        self.assertEqual(plan['preview']['filter']['rules'], 1)
        self.assertEqual(set(plan['assets']), {'source_bundle', 'check_bundle', 'geoip', 'filter'})
        self.assertFalse(self.app.selection.exists())
        self.assertFalse(self.db.exists())
        self.assertEqual(mirrors.SetUpdate.update(self, 7, '--preview', '--with-filter')['set_sha256'],
                         plan['set_sha256'])
        for clock in ('wall', 'mono'):
            ticket = approval('set-install', self.preview())
            pending = self.server.app._asset_set_review
            setattr(pending, clock, getattr(pending, clock) - panel._TTL)
            self.post(ticket, 'install_plan_mismatch')
        ticket = approval('set-install', self.preview())
        with patch.object(self.server.app, 'running', return_value=True):
            self.post(ticket, 'set_busy')
        self.post(ticket, 'install_plan_mismatch')
        ticket = approval('set-install', self.preview())
        signature = self.app.cache / 'v7' / 'catalog.sig'
        raw = signature.read_bytes()
        signature.write_bytes(bytes(64))
        self.post(ticket, 'invalid_catalog_signature')
        signature.write_bytes(raw)
        self.post(ticket, 'install_plan_mismatch')
        self.assertFalse(self.db.exists())
        ticket = approval('set-install', self.preview())
        self.post(ticket, 'set_applied')
        self.post(ticket, 'install_plan_mismatch')
        self.read(7)
        self.assertNotIn('ticket', self.post(dict(action='set-cache'), 'set_current'))
        self.app.http.assert_not_called()

    def test_modified_mirror_plan_during_offline_verification_cannot_apply(self):
        self.configure(7)
        ticket = approval('set-install', self.preview())
        validate = catalog._checked_asset

        def change(*args):
            self.source.write_text(json.dumps(dict(self.plan, catalog_sha256='0' * 64)))
            return validate(*args)

        with patch.object(catalog, '_checked_asset', side_effect=change):
            self.post(ticket, 'changed_file')
        self.assertFalse(self.db.exists())
        self.assertFalse(self.app.selection.exists())
        self.app.http.assert_not_called()

    def test_three_part_approval_cannot_restore_a_four_part_set(self):
        self.install(7)
        self.configure(8)
        digest = mirrors.SetUpdate.update(self, 8, '--preview')['set_sha256']
        self.assertTrue(mirrors.SetUpdate.update(self, 8, '--apply-set', digest)['ok'])
        self.post(dict(action='set-restore-plan', original_sha256=digest), 'incomplete_set')
        self.assertFalse((self.db.parent / '.signed-country/v8/set-restore').exists())
        self.app.http.assert_not_called()

    def test_interrupted_selection_recovery_and_full_rollback(self):
        self.install(7)
        self.configure(8)
        plan = self.preview()
        self.assertEqual(plan['bundles']['version'], 7)
        self.assertEqual(plan['filter']['version'], 7)
        self.server.app.geo_cache = ('old', object())
        with patch.object(filters, '_replace', side_effect=OSError):
            self.post(approval('set-install', plan), 'set_unavailable')
        self.assertEqual(self.server.app.geo_cache, (None, None))
        self.read()
        self.assertTrue(self.preview()['resume'])
        path = self.app.data / 'signed-filter.json'
        path.write_bytes(b'{}')
        recover = dict(action='set-recover-plan', original_sha256=plan['set_sha256'])
        self.post(dict(recover, original_sha256='0' * 64), 'set_history_mismatch')
        fresh = self.post(recover, 'set_planned')
        self.assertNotEqual(fresh['set_sha256'], plan['set_sha256'])
        self.post(approval('set-install', fresh), 'set_applied')
        self.read(8)
        undo = dict(recover, action='set-restore-plan')
        self.post(dict(undo, original_sha256=fresh['set_sha256']), 'set_history_mismatch')
        rollback = self.post(undo, 'set_restore_planned')
        self.assertEqual(rollback['version'], 7)
        self.post(approval('set-install', rollback), 'install_plan_mismatch')
        ticket = approval('set-restore', self.post(undo, 'set_restore_planned'))
        self.post(ticket, 'set_restored')
        self.post(undo, 'set_already_restored')
        self.read(7)
        self.app.http.assert_not_called()


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'opt-in Desktop browser test')
class BrowserSet(Release, unittest.TestCase):
    def test_cancel_resume_commit_reopen_and_restore(self):
        from playwright.sync_api import expect
        from tests.proxies.checks import test_personal_browser as browser

        browser.PersonalBrowser.setUp(self)
        self.prepare()
        self.configure(7)
        area = self.page.locator('#asset-review')
        status = area.get_by_role('status')
        button = lambda name: area.get_by_role('button', name=name, exact=True)
        button('Signed data set').click()
        cache, apply = button('Review cached set offline'), button('Apply verified set')
        cache.click()
        expect(area).to_contain_text('Rules · 1')
        self.page.once('dialog', lambda dialog: dialog.accept())
        apply.click()
        expect(status).to_contain_text('Data set 7 applied')
        self.app.http.assert_not_called()
        self.configure(8, mirror=True)
        mirrors = button('Review approved mirrors')
        download = button('Download or resume and verify')
        mirrors.click()
        expect(area).to_contain_text('s3:backup-bucket')
        self.page.once('dialog', lambda dialog: dialog.dismiss())
        download.click()
        self.app.http.assert_not_called()

        def stop(host, path, deadline):
            # Only the database changes between these signed releases.
            if path.endswith(geoip.DB_NAME):
                return Response(status=503)
            return self.app.reply(host, path, deadline)

        self.app.http.side_effect = stop
        self.page.once('dialog', lambda dialog: dialog.accept())
        download.click()
        expect(status).to_contain_text('Download interrupted')
        self.app.http.side_effect = self.app.reply
        mirrors.click()
        self.page.once('dialog', lambda dialog: dialog.accept())
        download.click()
        expect(area).to_contain_text('Release files reused from cache · 3')
        self.app.http.reset_mock()
        self.page.once('dialog', lambda dialog: dialog.dismiss())
        apply.click()
        self.read(7)
        cache.click()
        expect(status).to_contain_text('Target release 8')
        digest = area.locator('p').filter(has_text='set_sha256 · SHA-256').locator('code').text_content()
        with patch.object(filters, '_replace', side_effect=OSError):
            self.page.once('dialog', lambda dialog: dialog.accept())
            apply.click()
            expect(area).to_contain_text('Application could not be confirmed')
        expect(area).to_contain_text(digest)
        self.read()
        cache.click()
        expect(area).to_contain_text('Interrupted operation')
        self.page.once('dialog', lambda dialog: dialog.accept())
        apply.click()
        expect(status).to_contain_text('Data set 8 applied')
        self.read(8)
        cache.click()
        expect(status).to_contain_text('already current')
        expect(apply).to_have_count(0)
        area.locator('summary').click()
        area.get_by_label('Original set_sha256').fill(digest)
        button('Review full rollback').click()
        expect(status).to_contain_text('Target release 7')
        self.page.once('dialog', lambda dialog: dialog.accept())
        button('Restore previous set').click()
        expect(status).to_contain_text('Data set 7 restored')
        self.read(7)
        self.app.http.assert_not_called()
