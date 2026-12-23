"""Enable installed-service controls only with independent local approval."""
from contextlib import closing
import os
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.desktop import host as desktop, tun_session as session
from proxy_workbench.web import app as gui
from tests.desktop import test_vpn_session192 as ordinary
from tests.vpn import test_linux_controls193 as linux


_PATH = '/api/tun-session'
_ACTION = dict(action='enable', confirm=True)


class Installed(unittest.TestCase):
    def setUp(self):
        ordinary.DesktopSession.setUp(self)
        os.environ.pop('PROXY_WORKBENCH_HOST_VPN', None)
        self.confirm = self.enterContext(patch.object(session, '_confirm', return_value=True))
        self.base = f'http://127.0.0.1:{self.server.server.server_port}/'
        self.client = self.enterContext(httpx.Client(base_url=self.base, trust_env=False, headers={
            'Sec-Fetch-Site': 'same-origin', 'Sec-Fetch-Mode': 'same-origin', 'Sec-Fetch-Dest': 'empty',
            'Origin': self.base.rstrip('/'), 'X-Workbench-Request': 'gui'}))
        token = self.client.post('/api/session').raise_for_status().json()['session']
        self.client.headers['X-Workbench-Session'] = token

    def adopt(self, platform='linux'):
        self.host.platform = platform
        for module in (desktop, gui, session):
            self.enterContext(patch.object(module, 'sys', SimpleNamespace(platform=platform)))
        self.host.adopt(self.server.server)

    def test_requires_desktop_preview_and_current_owner_tab(self):
        self.assertEqual(self.client.post(_PATH, json=_ACTION).status_code, 404)
        self.adopt()
        self.assertEqual(self.client.post(_PATH, json=_ACTION).status_code, 404)
        self.assertTrue(self.host._enable_vpn_session())
        self.assertIn('data-tun-session', self.client.get('/').text)
        self.assertEqual(self.server.client.post(_PATH, json=_ACTION).status_code, 403)
        for changes in (dict(confirm=1), dict(action='start'), dict(command='start'), dict(platform='win32')):
            self.assertEqual(self.client.post(_PATH, json=dict(_ACTION, **changes)).status_code, 400)
        self.confirm.assert_not_called()
        self.confirm.return_value = False
        self.assertEqual(self.client.post(_PATH, json=_ACTION).json(), dict(enabled=False, platform='linux'))
        self.assertEqual(self.client.post('/api/linux-tun', json=dict(action='status')).status_code, 404)
        self.assertNotIn('data-linux-tun', self.client.get('/').text)
        self.confirm.return_value = True
        self.assertEqual(self.client.post(_PATH, json=_ACTION).json(), dict(enabled=True, platform='linux'))
        html = self.client.get('/').text
        self.assertNotIn('data-tun-session', html)
        self.assertIn('data-linux-tun', html)
        self.assertNotIn('host-vpn.js', html)
        self.assertNotIn('wireguard-panel.js', html)
        self.assertNotIn('tailnet-panel.js', html)
        self.assertNotIn('PROXY_WORKBENCH_HOST_VPN', os.environ)
        self.assertFalse(desktop.preferences_path(self.host.layout).exists())
        self.assertEqual(self.client.post(_PATH, json=_ACTION).status_code, 409)
        self.assertEqual(self.confirm.call_count, 2)
        self.assertEqual(self.client.post('/api/host-vpn', json=dict(action='list')).status_code, 404)
        self.assertEqual(self.client.post('/api/windows-tun', json=dict(action='status')).status_code, 404)
        self.assertEqual(self.server.client.post('/api/linux-tun', json=dict(action='status')).status_code, 403)

    def test_explicit_launch_policy_wins(self):
        os.environ['PROXY_WORKBENCH_HOST_VPN'] = '0'
        self.adopt()
        self.assertTrue(self.host._enable_vpn_session())
        self.assertNotIn('data-tun-session', self.client.get('/').text)
        self.assertEqual(self.client.post(_PATH, json=_ACTION).status_code, 404)
        self.confirm.assert_not_called()

    def test_no_access_on_sleep_late_answer_unavailable_dialog_or_changed_authority(self):
        self.adopt()
        self.assertTrue(self.host._enable_vpn_session())
        self.host.observer._native_sleeping = True
        self.assertEqual(self.client.post(_PATH, json=_ACTION).status_code, 409)
        self.confirm.assert_not_called()
        self.host.observer._native_sleeping = False
        with patch.object(session, 'time', SimpleNamespace(monotonic=unittest.mock.Mock(side_effect=(0, 60)))):
            self.assertEqual(self.client.post(_PATH, json=_ACTION).status_code, 409)
        self.confirm.side_effect = OSError('private')
        response = self.client.post(_PATH, json=_ACTION)
        self.assertEqual(response.status_code, 409)
        self.assertNotIn('private', response.text)

        def at_prompt(_):
            self.host._quitting = True
            return True

        self.confirm.side_effect = at_prompt
        self.assertEqual(self.client.post(_PATH, json=_ACTION).status_code, 409)
        self.assertIsNone(self.server.app._tun_session._installed)

    def test_platform_controls_do_not_query_the_service_on_enable(self):
        for platform, marker in (('darwin', 'macos'), ('win32', 'windows'), ('linux', 'linux')):
            with self.subTest(platform=platform):
                self.adopt(platform)
                self.assertTrue(self.host._enable_vpn_session())
                panel = SimpleNamespace(host=self.host, execute=unittest.mock.Mock(side_effect=AssertionError))
                with patch.object(session, '_panel', return_value=panel):
                    self.assertEqual(self.client.post(_PATH, json=_ACTION).json(),
                                     dict(enabled=True, platform=platform))
                self.assertIn(f'data-{marker}-tun="1"', self.client.get('/').text)
                panel.execute.assert_not_called()
                with patch.dict(os.environ, PROXY_WORKBENCH_HOST_VPN='0'):
                    self.assertNotIn(f'data-{marker}-tun', self.client.get('/').text)

    @unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'opt-in Chrome')
    def test_cancel_then_open_the_real_panel_and_confirm_only_one_action(self):
        from playwright.sync_api import sync_playwright, expect
        self.adopt()
        linux.Setup.mock_services(self)
        pw = self.enterContext(sync_playwright())
        browser = self.enterContext(closing(pw.chromium.launch(channel='chrome', headless=True, args=[
            '--disable-background-networking', '--disable-sync', '--disable-component-update',
            '--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1', '--no-proxy-server'])))
        context = self.enterContext(closing(browser.new_context(locale='en-US', service_workers='block')))
        context.route('**/*', lambda route: route.continue_()
                      if route.request.url.startswith(self.base) else route.abort())
        page = context.new_page()
        page.set_default_timeout(12000)
        page.goto(self.base + '#sources')
        page.on('dialog', lambda d: d.accept())
        page.get_by_role('button', name='Show VPN setup for this session', exact=True).click()
        setup = page.get_by_role('button', name='VPN setup', exact=True)
        setup.click()
        show = page.get_by_role('button', name='Show installed tunnel panel')
        self.confirm.return_value = False
        show.click()
        expect(page.get_by_text('The panel stays off.')).to_be_visible()
        self.assertFalse(self.commands)
        self.confirm.return_value = True
        show.click()
        panel = page.locator('#vpn-linux-tun')
        expect(panel).to_be_visible()
        self.assertFalse(self.commands)
        panel.locator('summary').click()
        start = panel.get_by_role('button', name='Start installed tunnel', exact=True)
        expect(panel).to_contain_text('Both services are stopped')
        # The Desktop fixture starts offline. Showing the panel cannot
        # remove that hold or authorize a service command.
        expect(start).to_have_count(0)
        self.server.app.vpn_preview.delivery.set_network_state(route_available=True, network_state='satisfied')
        panel.get_by_role('button', name='Refresh tunnel status', exact=True).click()
        start.click()
        expect(panel).to_contain_text('Tunnel routes are active')
        self.assertEqual(len(self.commands), 1)
        self.assertEqual(self.commands[0][-2:], ('start', 'proxy-workbench-tun.service'))
        page.reload()
        setup.click()
        expect(panel).to_be_visible()
        expect(show).to_have_count(0)
        self.assertEqual(len(self.commands), 1)


class Dialog(unittest.TestCase):
    def test_fixed_native_prompt_has_no_service_command_or_dynamic_fields(self):
        with patch.dict(os.environ, DISPLAY=':1'), patch.object(session.subprocess, 'run') as command:
            for code, expected in ((0, True), (1, False), (5, False)):
                command.return_value = SimpleNamespace(returncode=code)
                self.assertIs(session._confirm('linux'), expected)
            argv, = command.call_args.args
            self.assertEqual(argv[0], '/usr/bin/zenity')
            self.assertIn('--default-cancel', argv)
            self.assertIn('--timeout=60', argv)
            self.assertNotIn('systemctl', argv)
        with patch('proxy_workbench.desktop.updates.desktop_macos.dialog', return_value=False) as dialog:
            self.assertFalse(session._confirm('darwin'))
            self.assertTrue(dialog.call_args.kwargs['confirm'])
        with patch('proxy_workbench.desktop.updates.desktop_install._dialog', return_value=False) as dialog:
            self.assertFalse(session._confirm('win32'))
            self.assertTrue(dialog.call_args.kwargs['confirm'])
