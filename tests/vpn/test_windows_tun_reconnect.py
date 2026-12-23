"""Use the Desktop entry point against a stopped, simulated Windows service."""
from contextlib import nullcontext
import os
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from proxy_workbench.web import app as gui
from proxy_workbench.vpn.windows import service
from proxy_workbench.vpn.exits import VpnError
from proxy_workbench.vpn.wake import DeliveryGuard
from tests.proxies.checks import test_personal_browser as browser
from tests.vpn import test_windows246 as recovery


class ExhaustedRetries(unittest.TestCase):
    def setUp(self):
        self.api = recovery.CrashedSCM()
        self.api.error, self.api.specific = 1066, 6
        self.delivery = DeliveryGuard()
        self.delivery.set_network_state(network_state='network_limited')
        self.app = SimpleNamespace(_windows_tun_panel=service.Panel(),
                                   _desktop_host=SimpleNamespace(_quitting=False),
                                   vpn_preview=SimpleNamespace(closed=False, delivery=self.delivery))
        self.enterContext(patch.object(service, '_service', return_value=nullcontext((self.api, 10))))
        self.enterContext(patch.object(service, '_service_path', return_value=self.api.path))

    def status(self):
        return service.handler(self.app, dict(action='status'))

    def start(self, token):
        return service.handler(self.app, dict(action='start', confirm=True, token=token))

    def test_only_retry_exhaustion_can_resume_offline_after_service_error(self):
        for state in ('offline', 'network_limited'):
            self.delivery.set_network_state(network_state=state)
            for code in range(12):
                with self.subTest(state=state, code=code):
                    self.api.specific = code
                    result = self.status()
                    self.assertTrue(result['failed'])
                    self.assertFalse(result['protection_verified'])
                    if code in (5, 6, 10):
                        self.assertEqual(result['actions'], ['start'])
                        self.assertEqual(result['service_code'], code)
                        self.assertEqual(self.start(result['token']), {'queued': 'start'})
                        self.assertEqual(self.api.commands.pop(), ('start', 10, 1, ('--resume-guard',)))
                        self.api.state, self.api.pid, self.api.accepts = 1, 0, 0
                    else:
                        self.assertEqual(result['actions'], [])
                    with self.assertRaises(VpnError):
                        self.start(result['token'])
        self.assertEqual(self.api.commands, [])

    def test_changed_failure_network_or_power_invalidates_confirmation(self):
        token = self.status()['token']
        self.api.specific = 10
        with self.assertRaises(VpnError):
            self.start(token)
        token = self.status()['token']
        self.delivery.set_network_state(network_state='online')
        with self.assertRaises(VpnError):
            self.start(token)
        for hold in ('network_unsettled', 'captive_portal'):
            self.delivery.set_network_state(network_state=hold)
            self.assertEqual(self.status()['actions'], [])
        self.delivery.set_network_state(network_state='offline')
        token = self.status()['token']
        for reason in ('sleep', 'wake'):
            self.delivery.interrupt(reason, lambda **kwargs: None)
        with self.assertRaises(VpnError):
            self.start(token)
        self.assertEqual(self.api.commands, [])

    def test_only_consecutive_observations_of_the_same_process_and_network_match(self):
        self.assertFalse(self.status()['unchanged'])
        self.assertTrue(self.status()['unchanged'])
        self.start(self.status()['token'])
        self.assertFalse(self.status()['unchanged'])
        self.assertTrue(self.status()['unchanged'])
        self.api.pid += 1
        self.assertFalse(self.status()['unchanged'])
        self.delivery.set_network_state(network_state='offline')
        self.assertFalse(self.status()['unchanged'])
        self.assertTrue(self.status()['unchanged'])
        observe = service._observe

        def changed(*args):
            self.delivery.set_network_state(network_state='online')
            return observe(*args)

        with patch.object(service, '_observe', changed):
            self.assertFalse(self.status()['unchanged'])
        self.assertEqual(len(self.api.commands), 1)

    def open_desktop(self):
        from tests.vpn import test_windows_panel195 as routes
        browser.PersonalBrowser.setUp(self)
        helper = routes.simulate_windows(self).return_value
        app = self.server.app
        app._desktop_host = SimpleNamespace(_quitting=False, app=app, server=self.server.server)
        app._windows_tun_panel = self.app._windows_tun_panel
        app.vpn_preview.delivery.set_network_state(network_state='network_limited')
        self.enterContext(patch.object(gui.Handler, '_windows_tun_enabled', return_value=True))
        self.page.reload()
        button = browser.PersonalBrowser.button
        panel = self.page.locator('#vpn-preview')
        button(panel, 'VPN setup').click()
        area = self.page.locator('#vpn-windows-tun')
        area.locator('summary').click()
        self.area, self.helper, self.panel = area, helper, panel
        self.start_button = button(area, 'Start installed Windows tunnel')
        self.stop = button(area, 'Stop installed Windows tunnel')
        self.refresh = button(area, 'Check installed service')

    @unittest.skipUnless(os.getenv('PROXY_WORKBENCH_TEST_CHROME') == '1', 'opt-in Chrome')
    def test_desktop_retry_after_route_failure(self):
        self.open_desktop()
        from playwright.sync_api import expect
        from tests.vpn import test_windows_panel195 as routes
        from tests.vpn.windows import test_vpn_windows_status as win
        area, helper, panel, start = self.area, self.helper, self.panel, self.start_button
        expect(area).to_contain_text('SCM 6')
        expect(area).to_contain_text('Check the core')
        expect(area).to_contain_text('saved firewall guard')
        button = browser.PersonalBrowser.button
        self.page.once('dialog', lambda dialog: dialog.dismiss())
        start.click()
        self.assertEqual(self.api.commands, [])
        helper.GetBestInterfaceEx.assert_not_called()
        healthy = helper.GetBestInterfaceEx.side_effect
        helper.GetBestInterfaceEx.side_effect = lambda address, index: (
            1231 if bytes(address) == win._V6 else healthy(address, index))
        prompts = []

        def accept(dialog):
            prompts.append(dialog.message)
            dialog.accept()

        self.page.once('dialog', accept)
        start.click()
        self.assertIn('30 seconds', prompts[0])
        self.assertIn('saved firewall guard', prompts[0])
        expect(area).to_contain_text('The service is running')
        expect(area).to_contain_text('IPv4 · via pwbtun0 · IPv6 · no route')
        expect(area).to_contain_text('may be reconnecting')
        expect(area).not_to_contain_text('Windows selected pwbtun0')
        expect(self.stop).not_to_be_visible()
        helper.GetBestInterfaceEx.side_effect = healthy
        expect(area).to_contain_text('IPv4 · via pwbtun0 · IPv6 · via pwbtun0')
        expect(area).to_contain_text('Windows selected pwbtun0 for all tested routes')
        expect(self.stop).to_be_visible()
        # Independent single checks remain available.
        check = button(panel, routes.BOTH)
        helper.GetBestInterfaceEx.side_effect = lambda *_: 1231
        self.page.on('dialog', lambda dialog: dialog.accept())
        check.click()
        expect(panel).to_contain_text('IPv4 · no route · IPv6 · no route')
        expect(panel).to_contain_text('Review the IPv4 and IPv6 routes')
        helper.GetBestInterfaceEx.side_effect = healthy
        check.click()
        expect(panel).not_to_contain_text('Review the IPv4 and IPv6 routes')
        expect(panel).to_contain_text('IPv4 · via pwbtun0 · IPv6 · via pwbtun0')
        expect(panel).to_contain_text('Verify the client and traffic separately')
        self.assertEqual(self.api.commands, [('start', 10, 1, ('--resume-guard',))])

    @unittest.skipUnless(os.getenv('PROXY_WORKBENCH_TEST_CHROME') == '1', 'opt-in Chrome')
    def test_unknown_then_timeout_disallows_replay(self):
        self.open_desktop()
        from playwright.sync_api import expect
        self.helper.GetBestInterfaceEx.side_effect = lambda *_: 5
        self.page.once('dialog', lambda dialog: dialog.accept())
        self.start_button.click()
        expect(self.area).to_contain_text('Check Windows IP Helper')
        expect(self.area).to_contain_text('IPv4 · unknown · IPv6 · unknown')
        self.page.evaluate('''() => {
            const now = Date.now;
            Date.now = () => now() + 31000;
        }''')
        expect(self.area).to_contain_text('Timed out')
        expect(self.stop).not_to_be_visible()
        self.refresh.click()
        expect(self.stop).to_be_visible()
        self.page.once('dialog', lambda dialog: dialog.dismiss())
        self.stop.click()
        self.assertEqual(self.api.commands, [('start', 10, 1, ('--resume-guard',))])

    @unittest.skipUnless(os.getenv('PROXY_WORKBENCH_TEST_CHROME') == '1', 'opt-in Chrome')
    def test_close_cancels_pending_transition_and_drops_the_old_review(self):
        self.open_desktop()
        from playwright.sync_api import expect
        original = self.api.StartServiceW

        def transition(*args):
            result = original(*args)
            self.api.state = 2
            return result

        self.api.StartServiceW = transition
        self.page.once('dialog', lambda dialog: dialog.accept())
        self.start_button.click()
        expect(self.area).to_contain_text('Waiting for two matching checks')
        self.area.locator('summary').click()
        reads = self.helper.GetBestInterfaceEx.call_count
        self.api.state = 4
        self.area.locator('summary').click()
        expect(self.stop).to_be_visible()
        self.page.wait_for_timeout(1300)
        self.assertEqual(self.helper.GetBestInterfaceEx.call_count, reads)
        self.assertEqual(len(self.api.commands), 1)
        expect(self.area).not_to_contain_text('Windows selected pwbtun0')

    @unittest.skipUnless(os.getenv('PROXY_WORKBENCH_TEST_CHROME') == '1', 'opt-in Chrome')
    def test_stopped_with_new_error_needs_a_new_decision(self):
        from playwright.sync_api import expect
        self.open_desktop()
        original = self.api.StartServiceW

        def failed(*args):
            result = original(*args)
            self.api.state, self.api.pid, self.api.accepts = 1, 0, 0
            self.api.specific = 10
            return result

        self.api.StartServiceW = failed
        self.page.once('dialog', lambda dialog: dialog.accept())
        self.start_button.click()
        expect(self.area).to_contain_text('SCM 10')
        expect(self.area).to_contain_text('Check the IPv4 gateway')
        expect(self.start_button).to_be_visible()
        expect(self.area).not_to_contain_text('Windows selected pwbtun0')
        self.page.once('dialog', lambda dialog: dialog.dismiss())
        self.start_button.click()
        self.assertEqual(self.api.commands, [('start', 10, 1, ('--resume-guard',))])
