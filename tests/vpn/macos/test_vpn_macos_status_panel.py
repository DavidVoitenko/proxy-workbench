"""Simulated signed Desktop, service and route reads. No host inspection."""
import json
import os
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from proxy_workbench.desktop import host as desktop
from proxy_workbench.web import app as gui
from proxy_workbench.vpn.macos import control
from proxy_workbench.vpn.macos import status, status_panel as panel
from proxy_workbench.vpn.exits import VpnError
from proxy_workbench.vpn.wake import DeliveryGuard
from tests.proxies.checks import test_personal_browser as browser
from tests.vpn.macos import test_sysvpn201 as installed, test_vpn_macos_status as mac
from tests.support import web_support
from tests.support.offline_guard import offline_network


class Observation(unittest.TestCase):
    def setUp(self):
        self.user = SimpleNamespace(getuid=lambda: 501, geteuid=lambda: 501, getgid=lambda: 20,
                                    getegid=lambda: 20, getpid=lambda: 9876)
        self.enterContext(patch.object(panel, 'sys', SimpleNamespace(platform='darwin')))
        self.enterContext(patch.object(panel, 'os', self.user))
        self.enterContext(patch.object(panel, 'desktop', SimpleNamespace(frozen=lambda: True,
                                                                      macos_bundle=lambda: control._BUNDLE)))
        self.files = self.enterContext(patch.object(panel, '_files', return_value=(1, 2, 3)))
        self.helper = self.enterContext(patch.object(control, '_helper', return_value='helper-digest'))
        self.launcher = self.enterContext(patch.object(control, '_desktop', return_value='launcher-digest'))
        self.tools = {mac.JOB: installed.RUNNING, mac.PS: mac.PROCESS, mac.DNS: mac.RESOLVER,
                      mac.V4: mac.route(mac.V4[-1]), mac.V6: mac.route(mac.V6[-1])}
        self.display = ('/usr/bin/codesign', '--display', '--verbose=4', str(control._BUNDLE))
        self.tools[self.display] = 'TeamIdentifier=' + installed.TEAM + '\n'
        self.verify = ('/usr/bin/codesign', '--verify', '--strict', '--verbose=2', '--deep', '-R',
                       panel._app_requirement(installed.TEAM, panel.PRODUCT_VERSION), '9876')
        self.tools[self.verify] = mac.PRIVATE
        self.reader = self.enterContext(patch.object(status, '_read', side_effect=self.read))
        self.preview = SimpleNamespace(closed=False, delivery=DeliveryGuard())
        self.host = SimpleNamespace(app=SimpleNamespace(vpn_preview=self.preview), _quitting=False)
        self.host.app._macos_tun_panel = panel.Panel(self.host)

    def read(self, *command):
        reply = self.tools[command]
        return (0, reply) if isinstance(reply, str) else reply

    def begin(self, mode='after_start', **extra):
        payload = dict(action='begin', confirm=True, mode=mode)
        payload.update(extra)
        self.token = panel.handler(self.host.app, payload)['token']

    def check(self, matched=False):
        result = panel.handler(self.host.app, dict(action='read', token=self.token))
        self.assertIs(result['matched_twice'], matched)
        self.assertFalse(result['protection_verified'] or result['ownership_verified'] or
                         result['installed_profile_verified'])
        for secret in (mac.PRIVATE, mac.HOME, 'utun7', 'en0', '12:34:56', '12345', '198.51.',
                       installed.TEAM, 'helper-digest', 'launcher-digest', self.token):
            self.assertNotIn(secret, json.dumps(result))
        return result

    def test_strict_scope_non_root_and_live_signature(self):
        for other in (dict(action='start'), dict(action='stop'), dict(mode='pf-arm'), dict(confirm=1),
                      dict(command='start'), dict(profile='private'), dict(team='fake'), dict(pid=4)):
            with self.assertRaises(VpnError):
                self.begin(**other)
        with patch.object(self.user, 'geteuid', return_value=0), self.assertRaises(VpnError):
            self.begin()
        self.reader.assert_not_called()
        for cmd, reply in ((self.display, self.tools[self.display] * 2), (self.verify, (1, mac.PRIVATE))):
            with patch.dict(self.tools, {cmd: reply}), self.assertRaises(VpnError):
                self.begin()
                self.check()
        self.helper.assert_not_called()
        self.begin('once')
        self.assertTrue(self.check()['done'])
        self.helper.assert_called_once_with(installed.TEAM)
        self.launcher.assert_called_once_with(installed.TEAM)
        with self.assertRaises(VpnError):
            self.check()

    def test_exact_consecutive_job_process_and_route_identities(self):
        self.begin()
        self.assertTrue(self.check()['local_checks_match'])
        self.tools[mac.JOB] = installed.RUNNING.replace('runs = 1', 'runs = 2')
        self.check()
        self.tools[mac.PS] = mac.PROCESS.replace('12:34:56', '12:34:57')
        self.check()
        for cmd in (mac.V4, mac.V6, mac.DNS):
            self.tools[cmd] = self.tools[cmd].replace('utun7', 'utun9')
        self.check()
        with patch.dict(self.tools, {mac.V4: (1, 'private')}):
            self.assertEqual(self.check()['hint'], 'check_local_tools')
        self.check()
        self.assertTrue(self.check(True)['done'])

    def test_installed_job_and_stopped_routes(self):
        self.begin('after_stop')
        self.tools[mac.JOB] = installed.STOPPED
        self.check()
        self.check()
        self.tools[mac.V4] = mac.route(mac.V4[-1], 'en0')
        self.tools[mac.V6] = mac.route(mac.V6[-1], 'en0')
        self.check()
        self.tools[mac.V4] = mac.route(mac.V4[-1], 'en1')
        self.check()
        self.check(True)
        self.tools[mac.JOB] = mac.DAEMON  # Missing fixed plist path.
        self.begin()
        self.assertEqual(self.check()['service'], 'unexpected')

    def test_expiry_cancel_replacement_and_concurrent_changes(self):
        self.begin()
        self.host.app._macos_tun_panel.deadline = 0
        with self.assertRaises(VpnError):
            self.check()
        self.begin()
        panel.handler(self.host.app, dict(action='cancel', token=self.token))
        with self.assertRaises(VpnError):
            self.check()
        self.reader.assert_not_called()
        self.begin()
        self.check()
        self.helper.return_value = 'replacement'
        with self.assertRaises(VpnError):
            self.check()
        self.begin()
        self.files.side_effect = [(1, 2, 3), (2, 3, 4)]
        with self.assertRaises(VpnError):
            self.check()
        self.files.side_effect = PermissionError('private')
        self.begin()
        with self.assertRaises(VpnError) as error:
            self.check()
        self.assertEqual(error.exception.code, 'access_denied')

    def test_strict_browser_session_and_read_only_payload(self):
        import httpx

        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.dict(os.environ, PROXY_WORKBENCH_HOST_VPN='1',
                                     PROXY_WORKBENCH_VPN_PREVIEW='1', PROXY_WORKBENCH_DATA=str(home)))
        server = web_support.ServerFixture(home)
        self.addCleanup(server.close)
        self.enterContext(patch.object(gui, 'sys', SimpleNamespace(platform='darwin')))
        origin = f'http://127.0.0.1:{server.server.server_port}'
        headers = {'Origin': origin, 'X-Workbench-Request': 'gui', 'Sec-Fetch-Site': 'same-origin',
                   'Sec-Fetch-Mode': 'same-origin', 'Sec-Fetch-Dest': 'empty', 'Content-Type': 'application/json'}
        client = self.enterContext(httpx.Client(base_url=origin, trust_env=False, headers=headers))
        client.headers['X-Workbench-Session'] = client.post('/api/session').json()['session']
        path = '/api/macos-tun'
        requested = dict(action='begin', mode='once', confirm=True)
        self.assertEqual(client.post(path, json=requested).status_code, 404)
        host = SimpleNamespace(server=server.server, app=server.app, _quitting=False)
        server.app._macos_tun_panel = panel.Panel(host)
        for payload in (dict(requested, command='start'), dict(requested, confirm=1),
                        dict(requested, path='/private/file'), dict(action='read', token='wrong')):
            self.assertEqual(client.post(path, json=payload).status_code, 400)
        self.assertEqual(client.post(path, content=b'{"action":"begin","action":"read"}').status_code, 400)
        self.assertEqual(client.post(path + '?x', json=requested).status_code, 400)
        self.assertEqual(client.post(path, content=b' ' * 513).status_code, 413)
        self.reader.assert_not_called()
        ticket = client.post(path, json=requested).json()
        self.files.side_effect = PermissionError(mac.PRIVATE)
        result = client.post(path, json=dict(ticket, action='read'))
        self.assertEqual(result.status_code, 409)
        self.assertEqual(result.json()['code'], 'access_denied')
        self.assertNotIn(mac.PRIVATE, result.text)

    def test_transition_and_launch_change_while_reading_routes(self):
        self.begin()
        self.tools[mac.JOB] = installed.RUNNING.replace('state = running', 'state = spawning')
        self.assertEqual(self.check()['service'], 'transition')
        self.tools[mac.JOB] = installed.RUNNING
        self.check()

        def move(*command):
            if command == mac.V6:
                self.tools[mac.JOB] = installed.STOPPED
            return self.read(*command)

        self.reader.side_effect = move
        self.assertEqual(self.check()['service'], 'changed')
        self.reader.side_effect = self.read
        self.tools[mac.JOB] = installed.RUNNING
        self.check()
        self.check(True)

    @unittest.skipUnless(os.getenv('PROXY_WORKBENCH_TEST_CHROME') == '1', 'opt-in Chrome')
    def test_owner_browser_after_administrator_command(self):
        from playwright.sync_api import expect
        browser.PersonalBrowser.setUp(self)
        self.enterContext(patch.dict(os.environ, PROXY_WORKBENCH_HOST_VPN='1',
                                     PROXY_WORKBENCH_DATA=str(self.home)))
        layout = desktop.resolve_layout(platform='darwin', home=self.home)
        with patch.object(desktop, 'network_fingerprint', return_value=()):
            host = desktop.DesktopHost(layout, ['--data', str(self.home), '--no-tray'], platform='darwin')
        self.enterContext(patch.object(gui, 'sys', SimpleNamespace(platform='darwin')))
        with patch.object(desktop, 'sys', SimpleNamespace(platform='darwin', frozen=False)):
            host.adopt(self.server.server)
        path = '/api/macos-tun'
        self.assertEqual(self.server.client.post(path, json=dict(action='begin')).status_code, 403)
        self.page.reload()
        button = browser.PersonalBrowser.button
        button(self.page.locator('#vpn-preview'), 'VPN setup').click()
        area = self.page.locator('#vpn-macos-tun')
        area.locator('summary').click()
        once = button(area, 'Check installed service')
        start = button(area, 'Check after administrator start')
        stop = button(area, 'Check after administrator stop')
        self.page.once('dialog', lambda dialog: dialog.dismiss())
        start.click()
        self.reader.assert_not_called()
        self.page.on('dialog', lambda dialog: dialog.accept())
        once.click()
        expect(area).to_contain_text('Expected path and owner')
        expect(area).not_to_contain_text('Two consecutive checks')
        self.tools[mac.V6] = mac.route(mac.V6[-1], 'utun9')
        start.click()
        expect(area).to_contain_text('Different utun interfaces')
        self.tools[mac.V6] = mac.route(mac.V6[-1])
        expect(area).to_contain_text('Two consecutive checks')
        self.tools[mac.JOB] = installed.STOPPED
        stop.click()
        expect(area).to_contain_text('Waiting for two matching checks')
        self.tools[mac.V4] = mac.route(mac.V4[-1], 'en0')
        self.tools[mac.V6] = mac.route(mac.V6[-1], 'en0')
        expect(area).to_contain_text('Two consecutive checks')
        start.click()
        expect(area).to_contain_text('Waiting for two matching checks')
        button(area, 'Cancel').click()
        expect(area).to_contain_text('Check stopped')
        before = self.reader.call_count
        self.page.wait_for_timeout(1200)
        self.assertEqual(self.reader.call_count, before)
        start.click()
        expect(area).to_contain_text('Waiting for two matching checks')
        self.page.evaluate('() => { const now = Date.now; Date.now = () => now() + 31000; }')
        expect(area).to_contain_text('Timed out')
        for secret in ('utun7', 'utun9', mac.PRIVATE, installed.TEAM, '12345', 'en0'):
            self.assertNotIn(secret, area.inner_text())


class BoundedObservation(unittest.TestCase):
    def test_cancel_during_tool_read_terminates_only_the_reader(self):
        with patch.object(status.subprocess, 'Popen') as spawn, patch.object(status.selectors, 'DefaultSelector') as selector:
            child = spawn.return_value.__enter__.return_value
            child.poll.return_value = None
            wait = selector.return_value.__enter__.return_value.select
            wait.return_value = []
            guard = status._watch.set(lambda: None if not wait.called else self.interrupt())
            try:
                with self.assertRaises(VpnError):
                    status._read(*mac.JOB)
            finally:
                status._watch.reset(guard)
            wait.assert_called_once_with(0.2)
            child.kill.assert_called_once_with()

    def interrupt(self):
        raise VpnError('interrupted')
