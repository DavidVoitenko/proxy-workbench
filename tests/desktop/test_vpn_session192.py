"""Activate the optional VPN tools only from a local Desktop tab."""
import os
from pathlib import Path
import tempfile
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from proxy_workbench.desktop import host as desktop
from proxy_workbench.vpn import wake as vpn_wake
from tests.support import web_support
from tests.support.offline_guard import offline_network


class DesktopSession(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.enterContext(patch.dict(os.environ, {}))
        os.environ.pop('PROXY_WORKBENCH_VPN_PREVIEW', None)
        self.enterContext(patch.object(desktop, 'network_fingerprint', return_value=()))
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.host = desktop.DesktopHost(desktop.resolve_layout({desktop.DATA_ENV: str(self.home)}), tray=False)
        self.host.observer = SimpleNamespace(_native_lock=threading.Lock(), _native_sleeping=False)
        self.server = web_support.ServerFixture(self.home)
        self.addCleanup(self.server.close)
        self.server.app.personal._factory = lambda: None
        self.server.app.personal.schedule.background = False

    def test_explicit_launch_override_and_direct_tokens_cannot_activate(self):
        os.environ['PROXY_WORKBENCH_VPN_PREVIEW'] = '0'
        self.host.adopt(self.server.server)
        self.assertNotIn('vpn-session-enable', self.server.client.get('/').text)
        self.assertIsNone(self.server.app._vpn_session_start)
        response = self.server.client.post('/api/personal/vpn-session', json={'action':'enable', 'confirm':True})
        self.assertEqual(response.status_code, 403)
        self.assertIsNone(self.server.app.vpn_preview)

    def test_first_activation_inherits_holds_and_no_stored_preference(self):
        self.host.adopt(self.server.server)
        self.host.observer._native_sleeping = True
        self.assertFalse(self.host._enable_vpn_session())
        self.host.observer._native_sleeping = False
        self.host.platform_state['network_state'] = 'captive_portal'
        self.assertTrue(self.host._enable_vpn_session())
        preview = self.server.app.vpn_preview
        self.assertIsNotNone(preview)
        self.assertIsNone(self.server.app._network_trust.thread)
        self.assertEqual(preview.delivery.state()['network_state'], 'captive_portal')
        self.assertTrue(self.host._enable_vpn_session())
        self.assertIs(self.server.app.vpn_preview, preview)
        self.assertFalse(desktop.preferences_path(self.host.layout).exists())
        self.assertNotIn('PROXY_WORKBENCH_VPN_PREVIEW', os.environ)
        vpn_wake.interrupt(self.server.app, 'sleep')
        self.assertTrue(preview.delivery.state()['sleeping'])

    @unittest.skipUnless(os.getenv('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
    def test_decline_then_open_setup_in_the_current_browser(self):
        from playwright.sync_api import sync_playwright, expect
        self.host.adopt(self.server.server)
        url = f'http://127.0.0.1:{self.server.server.server_port}/'
        pw = self.enterContext(sync_playwright())
        chrome = pw.chromium.launch(channel='chrome', headless=True, args=[
            '--disable-background-networking', '--disable-sync', '--disable-component-update',
            '--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1', '--no-proxy-server'])
        self.addCleanup(chrome.close)
        context = chrome.new_context(locale='en-US', service_workers='block')
        self.addCleanup(context.close)
        context.route('**/*', lambda route: route.continue_() if route.request.url.startswith(url) else route.abort())
        page = context.new_page()
        page.set_default_timeout(7000)
        page.goto(url + '#sources')
        enable = page.get_by_role('button', name='Show VPN setup for this session', exact=True)
        page.once('dialog', lambda dialog: dialog.dismiss())
        enable.click()
        self.assertIsNone(self.server.app.vpn_preview)
        page.once('dialog', lambda dialog: dialog.accept())
        with page.expect_response('**/api/personal/vpn-session') as result:
            enable.click()
        self.assertEqual(result.value.status, 200)
        panel = page.locator('#vpn-preview')
        expect(panel).to_be_visible()
        expect(enable).to_have_count(0)
        with page.expect_response('**/api/personal/vpn-preview') as loaded:
            panel.get_by_role('button', name='VPN setup', exact=True).click()
        self.assertEqual(loaded.value.status, 200)
        expect(panel.get_by_role('button', name='Refresh', exact=True)).to_be_visible()
        expect(panel.locator('> p[role="status"]')).to_be_empty()
        status = self.server.app.vpn_preview.action({'action':'status'})
        self.assertFalse(status['running'] or status['tunnel'])
        self.assertNotIn('PROXY_WORKBENCH_VPN_PREVIEW', os.environ)
