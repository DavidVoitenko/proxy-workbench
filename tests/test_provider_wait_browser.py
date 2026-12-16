"""Show the actual provider pause in Chrome, using only a local test desk."""
import os
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench import personal, secrets
from tests import test_personal_browser as browser
from tests.test_provider_sync_recovery import HOST, KEY, NEW_KEY, page, row


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
class ProviderWaitBrowser(unittest.TestCase):
    setUp = browser.PersonalBrowser.setUp
    button = staticmethod(browser.PersonalBrowser.button)

    def test_preview_refresh_and_restarted_manual_account(self):
        from playwright.sync_api import expect

        # The shared page rejects all HTTP errors. Exercise expected 400
        # responses in another page under the same loopback-only route.
        tab = self.page.context.new_page()
        self.addCleanup(tab.close)
        tab.set_default_timeout(10000)
        failures = []
        tab.on('pageerror', lambda error: failures.append(type(error).__name__))
        self.addCleanup(self.assertEqual, failures, [])
        url = self.page.url
        self.page.close()
        vault = secrets.MemoryVault()
        desk = self.server.app.personal
        desk._factory = lambda: vault
        blocked = personal.engine._is_blocked_source_ip
        self.enterContext(patch.object(personal.engine, '_is_blocked_source_ip',
                                       lambda ip: str(ip) != HOST and blocked(ip)))
        replies = [httpx.Response(429, headers={'Retry-After': '10800'}, text=KEY), page(row(1)),
                   httpx.Response(429, headers={'Retry-After': '7200'}, text=NEW_KEY)]
        calls = []

        def respond(request):
            calls.append(request.url.host)
            return replies.pop(0)

        desk.sync.transport = httpx.MockTransport(respond)
        tab.goto(url)
        panel = tab.locator('#personal-providers')
        status = panel.get_by_role('status')
        key = panel.get_by_label('Webshare API key', exact=True)

        def open_system():
            panel.get_by_role('button', name='Providers · Webshare').click()
            panel.locator('select:has(option[value=system])').select_option('system')

        def limited(action, button):
            with tab.expect_response(lambda r: r.url.endswith('/api/personal/provider-' + action)) as response:
                self.button(panel, button).click()
            self.assertEqual(response.value.status, 400)
            deadline = response.value.json()['retry_at']
            stamp = tab.evaluate("at => new Date(at * 1000).toLocaleString('en')", deadline)
            text = 'Request limit reached · Earliest retry ' + stamp
            expect(status).to_have_text(text)
            for marker in (KEY, NEW_KEY):
                self.assertNotIn(marker, panel.inner_html() + response.value.text())
            return text

        open_system()
        key.fill(KEY)
        limited('preview', 'Preview list')
        expect(key).to_have_value('')
        key.fill(NEW_KEY)
        expect(status).to_be_empty()
        self.button(panel, 'Preview list').click()
        self.button(panel, 'Connect and import').click()
        expect(panel).to_contain_text('Managed entries 1')
        text = limited('refresh', 'Refresh Webshare')
        desk.close()
        restored = self.server.app.personal = personal.PersonalDesk(desk.path.parent, system_vault_factory=lambda: vault)
        restored.sync.transport = httpx.MockTransport(respond)
        restored.sync.start()
        tab.reload()
        open_system()
        expect(status).to_have_text(text)
        expect(panel.get_by_label('Refresh every hour while Workbench runs')).not_to_be_checked()
        self.assertEqual(len(calls), 3)

        # Older API responses have a fixed code only. No date can be inferred.
        tab.route('**/api/personal/provider-refresh',
                  lambda route: route.fulfill(status=400, json={'code': 'provider_rate'}))
        self.button(panel, 'Refresh Webshare').click()
        expect(status).to_contain_text('Wait at least an hour or longer if requested by the provider.')
        expect(status).not_to_contain_text('Earliest retry')
