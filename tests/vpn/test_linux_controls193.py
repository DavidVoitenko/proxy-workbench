"""Owner actions use the installed service names only. No service is started here."""
import os
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from proxy_workbench.vpn.linux import controls
from proxy_workbench.vpn.exits import VpnError
from proxy_workbench.vpn.wake import DeliveryGuard
from tests.proxies.checks import test_personal_browser as browser


class Setup:
    def mock_services(self):
        self.panel = controls.Panel()
        self.stamps = self.enterContext(patch.object(controls, '_units', return_value=(['initial'], True)))
        self.conflict = self.enterContext(patch.object(controls, '_conflict', return_value=False))
        self.state = dict(ready=False, core='stopped', guard_unit='stopped', interface='missing',
                          ipv4='other', ipv6='other', firewall_verified=False)
        self.enterContext(patch.object(controls.status, '_snapshot', side_effect=lambda: dict(self.state)))
        self.commands = []

        def command(*args):
            self.commands.append(args)
            if args[-2:] == ('start', 'proxy-workbench-tun.service'):
                self.state.update(ready=True, core='running', guard_unit='active', interface='present')
            elif args[-2:] == ('stop', 'proxy-workbench-tun.service'):
                self.state.update(ready=False, core='stopped', interface='missing')
            elif args[-2:] == ('stop', 'proxy-workbench-guard.service'):
                self.state.update(guard_unit='stopped')
            else:
                raise AssertionError('unexpected command')
            return SimpleNamespace(returncode=0)
        self.enterContext(patch.object(controls.status, '_read', side_effect=command))
        self.enterContext(patch.object(controls, 'sys', SimpleNamespace(platform='linux')))
        self.enterContext(patch.object(controls, 'os', SimpleNamespace(
            geteuid=lambda:1000, getuid=lambda:1000, getegid=lambda:1000, getgid=lambda:1000)))


class Decisions(Setup, unittest.TestCase):
    def setUp(self):
        self.mock_services()
        self.host = SimpleNamespace(_quitting=False)
        self.preview = SimpleNamespace(closed=False, delivery=DeliveryGuard())

    def send(self, **body):
        return self.panel.execute(self.host, self.preview, body)

    def plan(self, action):
        reply = self.send(action='status')
        self.assertIn(action, reply['actions'])
        return dict(action=action, confirm=True, token=reply['token'])

    def test_preexisting_release_token_does_not_override_new_boot_settings(self):
        self.state['guard_unit'] = 'active'
        previous = self.plan('release')
        self.stamps.return_value = (['initial'], False)
        with self.assertRaisesRegex(VpnError, 'preview_expired'):
            self.send(**previous)
        view = self.send(action='status')
        self.assertEqual(view['actions'], ['start'])
        self.assertTrue(view['release_managed'])
        self.assertFalse(self.commands)

    def test_guard_release_requires_known_dependency_state(self):
        manual = dict(UnitFileState='static', RequiredBy=controls.status._CORE, BoundBy='')
        self.assertTrue(controls._manual_release(manual))
        self.assertTrue(controls._manual_release(dict(manual, UnitFileState='disabled')))
        for changed in (dict(UnitFileState='enabled'), dict(UnitFileState='enabled-runtime'),
                        dict(RequiredBy='NetworkManager.service'), dict(BoundBy='networking.service')):
            self.assertFalse(controls._manual_release(manual | changed))
        for field in manual:
            self.assertFalse(controls._manual_release({k:v for k,v in manual.items() if k != field}))

    def test_explicit_decisions_are_distinct_and_one_use(self):
        start = self.plan('start')
        self.send(**start)
        with self.assertRaises(VpnError):
            self.send(**start)
        stop = self.plan('stop')
        with self.assertRaises(VpnError):
            self.send(**(stop | {'action':'release'}))
        self.send(**self.plan('stop'))
        self.assertEqual(self.state['guard_unit'], 'active')
        self.send(**self.plan('release'))
        self.assertEqual([x[-2:] for x in self.commands], [('start', 'proxy-workbench-tun.service'),
                         ('stop', 'proxy-workbench-tun.service'), ('stop', 'proxy-workbench-guard.service')])
        self.assertTrue(all(x[:4] == ('systemctl','--system','--no-ask-password','--no-block') for x in self.commands))

    def test_stale_review_and_holds_never_change_service_state(self):
        start = self.plan('start')
        self.stamps.return_value = (['replaced'], True)
        with self.assertRaises(VpnError):
            self.send(**start)
        start = self.plan('start')
        with self.assertRaises(VpnError):
            self.send(**start, path='/tmp/untrusted')
        start = self.plan('start')
        self.conflict.return_value = True
        with self.assertRaises(VpnError):
            self.send(**start)
        self.conflict.return_value = False
        start = self.plan('start')
        self.preview.delivery.set_network_state(network_state='captive_portal')
        with self.assertRaises(VpnError):
            self.send(**start)
        self.assertEqual(self.commands, [])


@unittest.skipUnless(os.getenv('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
class LinuxDesktop(Setup, unittest.TestCase):
    def test_cancel_start_stop_and_separate_release(self):
        from playwright.sync_api import expect
        from proxy_workbench.web import app as gui
        browser.PersonalBrowser.setUp(self)
        self.mock_services()
        app = self.server.app
        app._desktop_host = SimpleNamespace(_quitting=False, app=app, server=self.server.server)
        app._linux_tun_panel = self.panel
        self.enterContext(patch.object(gui.Handler, '_linux_tun_enabled', return_value=True))
        self.assertEqual(self.server.client.post('/api/linux-tun',json=dict(action='status')).status_code,403)
        self.page.reload()
        button = browser.PersonalBrowser.button
        panel = self.page.locator('#vpn-preview')
        button(panel, 'VPN setup').click()
        area = panel.locator('#vpn-linux-tun')
        area.locator('summary').click()
        start = button(area, 'Start installed tunnel')
        self.page.once('dialog', lambda d:d.dismiss())
        start.click()
        self.assertFalse(self.commands)
        self.page.on('dialog', lambda d:d.accept())
        start.click()
        expect(area).to_contain_text('Tunnel routes are active')
        button(area, 'Stop tunnel and keep protection').click()
        expect(area).to_contain_text('The guard service is active')
        button(area, 'Remove traffic block').click()
        expect(area).to_contain_text('Both services are stopped')
        self.assertEqual(len(self.commands), 3)
