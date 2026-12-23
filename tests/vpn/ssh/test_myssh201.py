"""Saved SSH profiles in the owner Desktop, using only synthetic keys and local sockets."""

import base64
import json
import os
import sys
import unittest
from unittest.mock import patch

from proxy_workbench.desktop import host as desktop
from proxy_workbench.vpn.ssh import port as ssh_port
from tests.desktop import test_ssh_panel183 as posix
from tests.support import web_support


@unittest.skipUnless(sys.platform in ('darwin', 'linux') and os.getuid() != 0, 'ordinary POSIX login')
class SavedDesktop(unittest.TestCase):
    # The existing private worker fixture checks the TLS name and verification
    # flags, then simulates the encrypted GET / response through real SOCKS5.
    setUp = posix.Desktop.setUp
    request = posix.Desktop.request
    review = posix.Desktop.review

    def test_owner_only_reapproval_and_drift(self):
        self.preview = {'action': 'save-preview', 'profile': 'files'}
        saved = {'action': 'saved'}
        self.request(saved, status=403, token='other')
        self.assertFalse(self.request(dict(self.preview, allow='127.0.0.1:443'))['ok'])
        approval = self.review()
        self.assertEqual(self.request(saved)['saved'], [])
        self.command.assert_not_called()
        row = self.request(approval)
        self.assertTrue(row['bookmarked'])
        self.assertFalse(self.request({'action': 'check', 'session': row['session'], 'port': 443})['ok'])
        self.assertTrue(self.request({'action': 'stop', 'session': row['session']})['ok'])
        self.assertFalse(self.request(approval)['ok'])
        path = self.home / 'ssh-profiles.json'
        self.assertEqual(path.stat().st_mode & 0o777, 0o600)
        for value in (row['password'], row['session'], 'fixture', 'PRIVATE KEY', str(self.home),
                      self.spec['server'], self.spec['allow'], '127.0.0.1', 'sp1.', approval['confirmation']):
            self.assertNotIn(value, path.read_text())
        with patch.object(ssh_port, '_input', side_effect=AssertionError):
            self.assertEqual(self.request(saved)['saved'], [{'profile': 'files', 'changed': False, 'https': None}])
        approval = self.review()
        self.key.write_bytes(b'ssh-ed25519 ' + base64.b64encode(ssh_port._PREFIX + bytes(range(32))))
        self.assertFalse(self.request(approval)['ok'])
        self.assertTrue(self.request(saved)['saved'][0]['changed'])
        self.assertTrue(self.request(self.preview)['changed'])
        self.command.assert_called_once()
        self.assertTrue(self.request({'action': 'forget', 'profile': 'files'})['ok'])
        self.assertTrue(self.key.exists())
        self.assertEqual(self.request(saved)['saved'], [])
        path.write_text('{"files":{"https":{"result":"passed","body":"fixture"}}}')
        self.assertTrue(self.request(saved)['storage_error'])
        self.assertEqual(self.request(self.preview)['code'], 'ssh_storage')
        self.command.assert_called_once()

    @unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
    def test_desktop_save_check_reload_reconnect_and_export(self):
        from playwright.sync_api import expect, sync_playwright

        self.panel.close()
        server = web_support.ServerFixture(self.home)
        self.addCleanup(server.close)
        desk = server.app.personal
        desk._factory = lambda: None
        desk.schedule.background = False
        ticket = desk.handle('preview', {'text': 'http://owner.invalid:8123'})['ticket']
        ordinary = desk.handle('import', {'ticket': ticket, 'storage': 'session', 'provider': 'Local'})['items'][0]
        with patch.object(desktop, 'journal'):
            desktop.DesktopHost.adopt(self.host, server.server)
        self.addCleanup(server.app._ssh_port.close)
        url = f'http://127.0.0.1:{server.server.server_port}/'
        playwright = self.enterContext(sync_playwright())
        chrome = playwright.chromium.launch(channel='chrome', headless=True, args=[
            '--disable-background-networking', '--disable-sync', '--disable-component-update',
            '--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1', '--no-proxy-server'])
        self.addCleanup(chrome.close)
        context = chrome.new_context(locale='en-US', service_workers='block')
        context.route('**/*', lambda route: route.continue_() if route.request.url.startswith(url) else route.abort())
        page = context.new_page()
        page.set_default_timeout(10000)
        page.goto(url + '#sources')
        panel = page.locator('#page-sources #ssh-port')
        saved = panel.locator('#ssh-saved-profiles')
        dialog = panel.locator('dialog')
        start = dialog.locator('button.primary')

        def approve():
            expect(dialog).to_contain_text('SHA256:')
            expect(start).to_contain_text('Save in My proxies')
            expect(start).to_be_disabled()
            dialog.get_by_role('checkbox').check()
            start.click()
            expect(saved).to_contain_text('127.0.0.1:')

        panel.get_by_role('button', name='Load profiles').click()
        panel.get_by_role('button', name='Review SSH connection').click()
        approve()
        panel.get_by_role('button', name='Check now', exact=False).click()
        expect(saved).to_contain_text('HTTP 200')
        self.assertEqual([x['id'] for x in desk.handle('list', {})['items']], [ordinary['id']])
        exported = desk.handle('export', {'ids': [ordinary['id']]})['content']
        self.assertEqual(exported.strip(), 'http://owner.invalid:8123')
        panel.get_by_role('button', name='Close port').click()
        expect(saved).not_to_contain_text('127.0.0.1:')
        page.reload()
        expect(saved).to_contain_text('Disconnected')
        expect(saved).to_contain_text('HTTP 200')
        self.command.assert_called_once()
        self.profile.write_text(json.dumps(dict(self.spec, ssh_port=2222)))
        page.reload()
        expect(saved).to_contain_text('The profile or a key has changed')
        expect(saved).not_to_contain_text('HTTP 200')
        saved.get_by_role('button', name='Review SSH connection').click()
        expect(dialog).to_contain_text(':2222')
        self.command.assert_called_once()
        approve()
        expect(saved).not_to_contain_text('HTTP 200')
        panel.get_by_role('button', name='Close port').click()
        expect(saved).not_to_contain_text('127.0.0.1:')
        self.assertEqual(self.command.call_count, 2)
