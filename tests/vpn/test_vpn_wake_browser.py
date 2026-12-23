"""Automatic local recovery hints in the visible VPN panel, using synthetic signals."""
import os
import threading
import time
import unittest
from unittest.mock import patch

from proxy_workbench.network.trusted import networks as trusted_networks
from proxy_workbench.vpn.wake import interrupt
from tests.vpn import test_vpn_restore_browser as browser


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
class WakePanel(unittest.TestCase):
    setUp = browser.RestoreBrowser.setUp
    button = staticmethod(browser.RestoreBrowser.button)
    request = browser.RestoreBrowser.request
    status = browser.RestoreBrowser.status
    read = browser.RestoreBrowser.read

    def signal(self):
        self.page.evaluate('''() => {
          for (let i = 0; i < 10; ++i) window.dispatchEvent(new Event('online'));
        }''')

    def test_sleep_wifi_sign_in_and_repeated_observations_require_manual_replacement(self):
        from playwright.sync_api import expect

        preview = self.app.vpn_preview
        preview.attach_network_tracker(trusted_networks.NetworkTracker(trusted_networks.TrustPolicy.new()))

        def observe(seq, captive):
            preview.observe_network(dict(type='snapshot', seq=seq, observed_at=time.time(),
                                         medium='wifi', name='PrivateHotel', anchors=['aa:bb:cc:dd:ee:02'],
                                         online=True, captive=captive))

        observe(1, 'no')
        self.button(self.panel, 'VPN setup').click()
        self.panel.get_by_role('checkbox', name='Alpha').check()
        self.panel.get_by_label('Device profile format').select_option('links')
        self.panel.get_by_label(browser.TRUST).check()
        self.page.once('dialog', lambda dialog: dialog.accept())
        self.button(self.panel, 'Create local subscription').click()
        old = self.link.input_value()
        self.read(old)
        interrupt(self.app, 'sleep')
        # No browser event or manual refresh. The local timer must notice sleep.
        expect(self.panel).to_contain_text('Delivery is paused while this device is asleep.', timeout=10000)
        expect(self.link).to_have_count(0)
        self.read(old, revoked=True)

        interrupt(self.app, 'wake')
        interrupt(self.app, 'network', network_state='unsatisfied')
        self.signal()
        network = self.restore.get_by_role('status')
        expect(network).to_contain_text('Wait for the connection to return')
        interrupt(self.app, 'network', network_state='satisfied')
        observe(2, 'yes')
        with self.request('wake-status') as paused:
            self.signal()
        self.assertEqual(paused.value.json()['network_blockers'], ['captive_portal'])
        self.assertNotIn('PrivateHotel', paused.value.text())
        expect(network).to_contain_text('Wait for the connection to return')
        observe(3, 'no')
        # Login may finish without another browser online event.
        expect(network).to_contain_text('The network no longer blocks review.', timeout=10000)
        expect(self.panel).not_to_contain_text('Refresh the list and confirm the new selection.')
        expect(self.button(self.panel, 'Refresh')).to_be_visible()
        self.assertFalse(self.status()['devices']['listening'])
        self.assertNotIn('restore-status', self.actions)
        self.assertNotIn('restore-issue', self.actions)
        self.button(self.restore, browser.REVIEW).click()
        selection = self.restore.get_by_role('checkbox', name='Alpha')
        consent = self.restore.get_by_label(browser.TRUST)
        expect(selection).not_to_be_checked()
        expect(consent).not_to_be_checked()
        selection.check()
        consent.check()
        observe(4, 'no')
        observe(2, 'yes')
        before = len(self.actions)
        with self.request('wake-status'):
            self.signal()
        expect(consent).to_be_checked()
        self.assertEqual(self.actions[before:], ['wake-status'])
        self.page.once('dialog', lambda dialog: dialog.accept())
        self.button(self.restore, browser.REPLACE).click()
        self.read(self.link.input_value())
        self.read(old, revoked=True)
        self.assertEqual(self.actions.count('restore-issue'), 1)

    def test_delayed_wake_read_cannot_replace_a_newly_opened_panel(self):
        from playwright.sync_api import expect

        self.button(self.panel, 'VPN setup').click()
        expect(self.panel.get_by_role('checkbox', name='Alpha')).to_be_visible()
        preview = self.app.vpn_preview
        action = preview.action
        entered, release = threading.Event(), threading.Event()

        def delayed(body):
            result = action(body)
            if body.get('action') == 'wake-status' and not entered.is_set():
                entered.set()
                if not release.wait(12):
                    raise AssertionError('Response barrier expired')
            return result

        self.page.expose_function('wakeReadEntered', entered.is_set)
        with patch.object(preview, 'action', delayed), self.request('wake-status'):
            try:
                self.signal()
                self.page.wait_for_function('() => wakeReadEntered()')
                self.button(self.panel, 'Close').click()
                interrupt(self.app, 'network', network_state='satisfied')
                self.button(self.panel, 'VPN setup').click()
                alpha = self.panel.get_by_role('checkbox', name='Alpha')
                alpha.check()
            finally:
                release.set()
        with self.request('wake-status'):
            self.signal()
        expect(alpha).to_be_checked()
        self.assertEqual(self.actions.count('status'), 2)
