"""One-shot route choices via Desktop, with synthetic IP Helper observations only."""
import ctypes
import os
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from proxy_workbench.vpn import distribution as vpn_distribution, preview as vpn_preview
from proxy_workbench.vpn.windows import status as vpn_windows_status
from tests.proxies.checks import test_personal_browser as browser
from tests.vpn import test_vpn_preview as fixture
from tests.vpn.windows import test_vpn_windows_status as win
from tests.vpn.test_vpn_two_hop185 import add


REQUEST = dict(action='windows-status', confirm=True)
TARGETS = ['93.184.216.34', '93.184.216.35']
BOTH = 'Check Windows routes for IPv4 and IPv6'
SPLIT = 'Check selected IPv4 addresses'


def simulate_windows(test):
    test.enterContext(patch.object(vpn_preview, 'sys', SimpleNamespace(platform='win32')))
    test.enterContext(patch.object(vpn_distribution, '_target', return_value='windows-arm64'))
    dll = test.enterContext(patch.object(ctypes, 'WinDLL', create=True))
    dll.return_value.GetAdaptersAddresses.side_effect = win.adapters({'name': win._PRIVATE}, {})
    paths = {win._V4: win._INDEX4, win._V6: win._INDEX6,
             bytes.fromhex('02000000 5db8d822') + bytes(20): win._INDEX4,
             bytes.fromhex('02000000 5db8d823') + bytes(20): 87}

    def choose(address, index):
        index._obj.value = paths[bytes(address)]
        return 0

    dll.return_value.GetBestInterfaceEx.side_effect = choose
    return dll


class WindowsPanel(unittest.TestCase):
    def setUp(self):
        fixture.DesktopPreview.setUp(self)
        self.client = fixture.DesktopPreview.start(self)
        self.dll = simulate_windows(self)

    def send(self, body, expected=200, **kwargs):
        reply = self.client.post(fixture.URL, json=body, **kwargs)
        self.assertEqual(reply.status_code, expected, reply.json().get('code'))
        for marker in ('93.184.', '192.0.2', '2001:db8', win._PRIVATE, win._ALIAS, str(win._INDEX4),
                       str(win._INDEX6), str(win._LUID)):
            self.assertNotIn(marker, reply.text)
        if expected == 200:
            self.assertEqual(reply.headers['Cache-Control'], 'no-store')
        return reply.json()

    def test_only_confirmed_local_requests_on_windows(self):
        self.send(REQUEST, 403, headers={'X-Workbench-Token': ''})
        self.send(REQUEST, 403, headers={'Origin': 'https://other.invalid'})
        self.send(dict(action='windows-status'), 400)
        for value in (False, None, 'true', 1):
            self.assertEqual(self.send(dict(REQUEST, confirm=value), 400)['code'], 'confirmation_required')
        for field in ('path', 'command', 'platform', 'target', 'selection', 'adapter', 'delivery_revision'):
            self.send({**REQUEST, field: win._PRIVATE}, 400)
        for targets in ([], None, TARGETS[0], TARGETS * 129, [TARGETS[0]] * 2, ['127.0.0.1'], [1], ['::1'],
                        ['168.63.129.16'], ['192.0.2.1'], [win._PRIVATE], ['224.0.0.1'], [TARGETS[1] + ':443']):
            self.assertEqual(self.send(dict(REQUEST, targets=targets), 400)['code'], 'invalid_targets')
        for platform in ('darwin', 'linux'):
            with patch.object(vpn_preview.sys, 'platform', platform):
                for body in (REQUEST, dict(REQUEST, targets=TARGETS)):
                    self.assertEqual(self.send(body, 400)['code'], 'unsupported_platform')
        self.dll.assert_not_called()

    def test_only_states_and_counts_are_returned(self):
        with patch.object(self.desk, '_items', side_effect=AssertionError('unexpected personal data access')):
            default = self.send(REQUEST)
            split = self.send(dict(REQUEST, targets=TARGETS))
        self.assertEqual(self.dll.call_count, 2)
        self.assertEqual(default, dict(local_checks_match=True, ownership_verified=False, protection_verified=False,
                                       interface='up', dns='listed', ipv4='adapter', ipv6='adapter',
                                       hint='verify_ownership_and_traffic_separately'))
        self.assertEqual(split, dict(local_checks_match=False, ownership_verified=False, protection_verified=False,
                                     interface='up', dns='listed', checked=2, matched=1, hint='review_split_routes'))
        self.dll.side_effect = OSError(win._PRIVATE)
        self.assertEqual(self.send(REQUEST)['hint'], 'check_ip_helper')

    def test_never_echo_extra_data_or_claim_protection(self):
        valid = self.send(REQUEST)
        with patch.object(vpn_windows_status, '_snapshot') as read:
            read.return_value = (0, dict(valid, raw=win._PRIVATE))
            self.assertEqual(self.send(REQUEST), valid)
            for change in (dict(ownership_verified=True), dict(protection_verified=True), dict(dns=win._PRIVATE),
                           dict(ipv4='other'), dict(interface='inactive'), dict(hint=win._PRIVATE)):
                read.return_value = (0, valid | change)
                self.send(REQUEST, 400)
            read.return_value = (0, dict(valid, checked=2, matched=3))
            self.send(dict(REQUEST, targets=TARGETS), 400)


@unittest.skipUnless(os.getenv('PROXY_WORKBENCH_TEST_CHROME') == '1', 'opt-in offline Chrome test')
class WindowsBrowser(unittest.TestCase):
    def setUp(self):
        browser.PersonalBrowser.setUp(self)
        self.panel = self.page.locator('#vpn-preview')

    def test_default_and_split_without_core_or_personal_proxies(self):
        from playwright.sync_api import expect

        dll = simulate_windows(self)
        button = browser.PersonalBrowser.button
        button(self.panel, 'VPN setup').click()
        both, split = button(self.panel, BOTH), button(self.panel, SPLIT)
        expect(both).to_be_enabled()
        expect(split).to_be_disabled()
        expect(self.panel).not_to_contain_text('Device VPN is off')
        self.page.once('dialog', lambda d: d.dismiss())
        both.click()
        dll.assert_not_called()
        prompts = []

        def accept(dialog):
            prompts.append(dialog.message)
            dialog.accept()

        self.page.on('dialog', accept)
        both.click()
        expect(self.panel).to_contain_text('IPv4 · via pwbtun0 · IPv6 · via pwbtun0')
        expect(self.panel).to_contain_text('DNS · server listed')
        expect(self.panel).to_contain_text('Verify the client and traffic separately')
        targets = self.panel.get_by_label('Enter 1–256 distinct public IPv4 addresses')
        targets.fill(win._PRIVATE)
        expect(self.panel).not_to_contain_text('IPv4 · via pwbtun0')
        split.click()
        dll.assert_called_once()
        targets.fill('\n'.join(TARGETS))
        split.click()
        expect(self.panel).to_contain_text('Routes via pwbtun0 · 1 of 2')
        expect(self.panel).to_contain_text('Review the selected routes')
        dll.side_effect = OSError(win._PRIVATE)
        both.click()
        expect(self.panel).to_contain_text('Check Windows IP Helper')
        expect(self.panel).not_to_contain_text('Routes via pwbtun0')
        self.assertEqual(dll.call_count, 3)
        self.assertEqual([p.splitlines()[0] for p in prompts], [BOTH, SPLIT, BOTH])
        for prompt in prompts:
            self.assertIn('adapter ownership, DNS operation, leaks or traffic protection', prompt)
        for marker in (win._PRIVATE, *TARGETS):
            self.assertNotIn(marker, ''.join(prompts) + self.panel.inner_text())

    def test_selecting_a_windows_profile_on_another_host_does_not_read(self):
        from playwright.sync_api import expect

        self.enterContext(patch.object(vpn_distribution, '_target', return_value='darwin-arm64'))
        read = self.enterContext(patch.object(vpn_windows_status, '_snapshot'))
        add(self.server.app.personal, 'Office', TARGETS[0])
        browser.PersonalBrowser.button(self.panel, 'VPN setup').click()
        for mode in ('default', 'split'):
            area = self.panel.locator('#vpn-' + mode + '-tun')
            area.locator('summary').click()
            area.get_by_role('combobox').select_option('windows')
            expect(area).to_contain_text('pwbtun0')
        for name in (BOTH, SPLIT):
            expect(browser.PersonalBrowser.button(self.panel, name)).to_have_count(0)
        read.assert_not_called()
