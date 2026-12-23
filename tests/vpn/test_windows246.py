"""Recovery from a terminated Windows service with a simulated SCM and local Desktop."""
from contextlib import contextmanager
import ctypes as c
import os
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from proxy_workbench.web import app as gui
from proxy_workbench.vpn.windows import service
from proxy_workbench.vpn.exits import VpnError
from proxy_workbench.vpn.wake import DeliveryGuard
from tests.proxies.checks import test_personal_browser as browser
from tests.vpn import test_service203 as installed


class CrashedSCM(installed.SCM):
    error = 1067
    specific = 0

    def QueryServiceStatusEx(self, handle, kind, output, size, needed):
        result = super().QueryServiceStatusEx(handle, kind, output, size, needed)
        status = c.cast(output, c.POINTER(service._Status)).contents
        if self.state == 1:
            status.error, status.specific = self.error, self.specific
        return result

    def StartServiceW(self, handle, argc, args):
        return super().StartServiceW(handle, argc, tuple(args) if argc else None)


class GuardRecovery(unittest.TestCase):
    def setUp(self):
        self.panel = service.Panel()
        self.api = CrashedSCM()
        self.host = SimpleNamespace(_quitting=False)
        self.preview = SimpleNamespace(closed=False, delivery=DeliveryGuard())
        self.network('network_limited')
        self.enterContext(patch.object(service, '_service', self.scm))
        self.enterContext(patch.object(service, '_service_path', return_value=installed._PATH))

    @contextmanager
    def scm(self, action):
        yield self.api, 10

    def network(self, state):
        self.preview.delivery.set_network_state(network_state=state)

    def status(self):
        return self.panel.execute(self.host, self.preview, dict(action='status'))

    def start(self, token, **extra):
        return self.panel.execute(self.host, self.preview, dict(action='start', confirm=True, token=token, **extra))

    def test_offline_recovery_has_no_parameter_or_release_path(self):
        self.network('offline')
        with self.assertRaises(VpnError):
            self.start(self.status()['token'], args=['--allow-direct'])
        self.assertEqual(self.api.commands, [])
        review = self.status()
        self.assertEqual(review['actions'], ['start'])
        self.assertTrue(review['failed'])
        self.assertFalse(review['protection_verified'])
        self.assertEqual(self.start(review['token']), {'queued': 'start'})
        with self.assertRaises(VpnError):
            self.start(review['token'])
        self.assertEqual(self.api.commands, [('start', 10, 1, ('--resume-guard',))])

    def test_no_recovery_for_other_failures_or_holds(self):
        for error, specific, network in (
                (0, 0, 'network_limited'), (1066, 8, 'offline'), (1067, 1, 'offline'),
                (1067, 0, 'captive_portal'), (1067, 0, 'network_unsettled')):
            self.api.error, self.api.specific = error, specific
            self.network(network)
            self.assertEqual(self.status()['actions'], [])
        self.assertEqual(self.api.commands, [])

    def test_network_change_cannot_turn_resume_into_plain_start_or_reverse(self):
        for network in ('online', 'offline', 'network_limited'):
            token = self.status()['token']
            self.network(network)
            with self.assertRaises(VpnError):
                self.start(token)
        self.assertEqual(self.api.commands, [])

    def test_crash_and_service_identity_are_rechecked(self):
        for field, changed in (('error', 0), ('path', installed._PATH + ' --extra'),
                               ('account', 'Other'), ('pid', 123), ('start', 2)):
            token = self.status()['token']
            with patch.object(self.api, field, changed), self.assertRaises(VpnError):
                self.start(token)
        self.assertEqual(self.api.commands, [])

    def test_last_observation_invalidates_network_change_without_revision(self):
        token = self.status()['token']
        observe = service._observe
        calls = []

        def changed(*args):
            calls.append(1)
            if len(calls) == 2:
                self.network('captive_portal')
            return observe(*args)

        with patch.object(service, '_observe', changed), self.assertRaises(VpnError):
            self.start(token)
        self.assertEqual(self.api.commands, [])

    @unittest.skipUnless(os.getenv('PROXY_WORKBENCH_TEST_CHROME') == '1', 'opt-in Chrome')
    def test_desktop_confirmation_after_process_crash(self):
        from playwright.sync_api import expect
        from tests.vpn.test_windows_panel195 import simulate_windows
        browser.PersonalBrowser.setUp(self)
        simulate_windows(self)
        app = self.server.app
        app._desktop_host = SimpleNamespace(_quitting=False, app=app, server=self.server.server)
        app._windows_tun_panel = self.panel
        app.vpn_preview.delivery.set_network_state(network_state='network_limited')
        self.enterContext(patch.object(gui.Handler, '_windows_tun_enabled', return_value=True))
        self.page.reload()
        button = browser.PersonalBrowser.button
        panel = self.page.locator('#vpn-preview')
        button(panel, 'VPN setup').click()
        area = panel.locator('#vpn-windows-tun')
        area.locator('summary').click()
        start = button(area, 'Start installed Windows tunnel')
        self.page.once('dialog', lambda dialog: dialog.dismiss())
        start.click()
        self.assertEqual(self.api.commands, [])
        self.page.once('dialog', lambda dialog: dialog.accept())
        start.click()
        expect(area).to_contain_text('The service is running')
        self.assertEqual(self.api.commands, [('start', 10, 1, ('--resume-guard',))])
