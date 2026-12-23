"""Opt-in Chrome checks for encrypted view imports on a disposable loopback server."""
from contextlib import closing
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench.workspace import settings_transfer
from proxy_workbench.desktop.updates import version_notice
from tests.support import web_support
from tests.support.offline_guard import offline_network


PASSWORD = 'local-only phrase ➜'
PREVIEW = '/api/views/encrypted-preview'
IMPORT = '/api/views/encrypted-import'


def view(name, country):
    return dict(name=name, query=dict(view='fresh', country=country), columns=['proxy'])


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
class EncryptedViewsBrowser(unittest.TestCase):
    def setUp(self):
        from playwright.sync_api import sync_playwright
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.enterContext(patch.object(version_notice.VersionNotice, 'start'))
        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        server = self.enterContext(closing(web_support.ServerFixture(home)))
        self.app = server.app
        self.app.personal._factory = lambda: None
        self.app.personal.schedule.background = False
        self.app.store_view(view('Shared', 'NL'))
        self.app.store_view(view('Identical', 'US'))
        self.original = self.app.export_views()
        incoming = dict(self.original, views=[view('Shared', 'DE'), view('<b>Omitted</b>', 'IT'),
                                              view('Identical', 'US')])
        with patch.object(settings_transfer.getpass, 'getpass', return_value=PASSWORD):
            self.bundle = settings_transfer._encrypt(json.dumps(incoming).encode())

        base = f'http://127.0.0.1:{server.server.server_port}/'
        pw = self.enterContext(sync_playwright())
        chrome = self.enterContext(closing(pw.chromium.launch(channel='chrome', headless=True, args=[
            '--disable-background-networking', '--disable-sync', '--disable-component-update',
            '--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1', '--no-proxy-server'])))
        context = self.enterContext(closing(chrome.new_context(locale='en-US', service_workers='block')))
        context.route('**/*', lambda route: route.continue_() if route.request.url.startswith(base) else route.abort())
        self.page = context.new_page()
        self.page.set_default_timeout(15000)
        failures = []
        self.page.on('pageerror', lambda error: failures.append(type(error).__name__))
        self.addCleanup(self.assertEqual, failures, [])
        self.page.goto(base + '#results')
        self.page.get_by_role('button', name='Manage views', exact=True).click()
        self.open = self.page.get_by_role('button', name='Import from encrypted file', exact=True)
        self.open.click()
        self.dialog = self.page.locator('#merge-views')
        self.preview = self.dialog.get_by_role('button', name='Preview selection')
        self.apply = self.dialog.get_by_role('button', name='Import selected views')
        self.file = self.dialog.locator('input[type=file]')
        self.password = self.dialog.locator('input[type=password]')
        self.status = self.dialog.get_by_role('status')
        self.rows = self.dialog.locator('#merge-list')

    def upload(self, name='fixture.pwsettings'):
        self.file.set_input_files(dict(name=name, mimeType='application/octet-stream', buffer=self.bundle))
        self.password.fill(PASSWORD)

    def check_cleared(self):
        from playwright.sync_api import expect
        expect(self.file).to_have_value('')
        expect(self.password).to_have_value('')
        expect(self.rows).to_be_empty()
        storage = self.page.evaluate('JSON.stringify([localStorage, sessionStorage])')
        for marker in (PASSWORD, 'fixture.pwsettings', 'Omitted'):
            self.assertNotIn(marker, storage)

    def test_select_confirm_and_refresh_without_overwriting_or_importing_other_rows(self):
        from playwright.sync_api import expect
        self.upload()
        self.preview.click()
        expect(self.rows).to_contain_text('Will be added as “Shared (2)”')
        expect(self.rows).to_contain_text('Already saved')
        expect(self.rows.locator('b')).to_have_count(0)
        expect(self.apply).to_be_enabled()
        self.dialog.get_by_label('Select all views').uncheck()
        expect(self.preview).to_be_disabled()
        expect(self.apply).to_be_disabled()
        self.rows.get_by_label('Identical').check()
        self.preview.click()
        expect(self.status).to_contain_text('To add: 0. Already saved: 1.')
        expect(self.apply).to_be_disabled()
        self.rows.get_by_label('Shared').check()
        expect(self.apply).to_be_disabled()
        with self.page.expect_response(lambda r: r.url.endswith(PREVIEW)) as checked:
            self.preview.click()
        self.assertEqual(checked.value.request.post_data_json['selected'], [1, 3])
        expect(self.status).to_contain_text('To add: 1. Already saved: 1.')
        expect(self.rows.get_by_role('checkbox')).to_have_count(3)
        self.assertEqual(self.app.export_views(), self.original)
        imports = []
        self.page.on('request', lambda r: imports.append(r) if r.url.endswith(IMPORT) else None)
        self.apply.dblclick()
        expect(self.dialog).to_be_hidden()
        self.check_cleared()
        self.assertEqual(len(imports), 1)
        body = imports[0].post_data_json
        self.assertIs(body['confirm'], True)
        self.assertEqual(body['selected'], [1, 3])
        self.assertEqual(body['preview_token'], checked.value.json()['preview_token'])
        self.assertEqual(self.app.export_views()['views'], self.original['views'] + [view('Shared (2)', 'DE')])
        expect(self.page.locator('#view-entries')).to_contain_text('Shared (2)')
        expect(self.page.locator('#saved-views')).to_contain_text('Shared (2)')

    def test_stale_preview_requires_new_confirmation(self):
        from playwright.sync_api import expect
        self.upload()
        self.preview.click()
        expect(self.apply).to_be_enabled()
        self.app.store_view(view('Concurrent', 'BR'))
        before = self.app.export_views()
        with self.page.expect_response(lambda r: r.url.endswith(IMPORT)) as changed:
            self.apply.click()
        self.assertEqual(changed.value.status, 409)
        expect(self.status).to_contain_text('Preview the file again.')
        expect(self.apply).to_be_disabled()
        self.assertEqual(self.app.export_views(), before)
        self.preview.click()
        expect(self.apply).to_be_enabled()
        self.password.fill('other local phrase')
        expect(self.apply).to_be_disabled()
        expect(self.rows).to_be_empty()
        self.page.keyboard.press('Escape')
        self.check_cleared()

    def test_input_limits_failure_and_close_while_preview_is_pending(self):
        from playwright.sync_api import expect
        self.upload('unsupported.json')
        expect(self.preview).to_be_disabled()
        self.upload()
        for value in ('x' * 11, 'x' * 1025, ' ' * 14):
            self.password.fill(value)
            expect(self.preview).to_be_disabled()
        self.password.fill('incorrect phrase')
        self.preview.click()
        expect(self.status).to_contain_text('Check the file and passphrase.')
        expect(self.apply).to_be_disabled()
        pending = []
        self.page.route('**' + PREVIEW, lambda route: pending.append(route))
        self.password.fill(PASSWORD)
        with self.page.expect_request(lambda r: r.url.endswith(PREVIEW)):
            self.preview.click()
        self.dialog.get_by_role('button', name='Close').click()
        self.check_cleared()
        self.open.click()
        with self.page.expect_response(lambda r: r.url.endswith(PREVIEW)) as delayed:
            pending[0].continue_()
        self.assertEqual(delayed.value.status, 200)
        delayed.value.finished()
        self.check_cleared()
        expect(self.apply).to_be_disabled()
        expect(self.status).to_be_empty()
        self.assertEqual(self.app.export_views(), self.original)
