"""Use the Desktop page and loopback API, with synthetic native VPN and observer calls."""
import json
import os
import socket
import sys
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from proxy_workbench.vpn import (
    host_vpn_panel, leaks as vpn_leaks, observe as vpn_observe, observe_pair as vpn_observe_pair,
)
from tests.proxies.checks import test_personal_browser as browser
from tests.vpn.test_vpn_observe_pair import UUID, ORIGIN


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1'
                     and sys.platform in ('linux', 'darwin'), 'opt-in Desktop VPN browser test')
class PairBrowser(unittest.TestCase):
    button = staticmethod(browser.PersonalBrowser.button)

    def test_operator_still_approves_activation_then_second_capture_runs_once(self):
        from playwright.sync_api import expect

        self.enterContext(patch.dict(os.environ, PROXY_WORKBENCH_HOST_VPN='1'))
        changes = []

        def system(app, payload):
            action = payload['action']
            changes.append(action)
            if action == 'list':
                return dict(ok=True, ownership='ok', active_profiles=0, other_tunnels=0,
                            profiles=[dict(uuid=UUID, type='vpn', state='inactive')])
            self.assertEqual(payload['uuid'], UUID)
            self.assertEqual(payload['operation'], 'connect')
            return dict(ok=True, uuid=UUID, type='vpn', operation='connect',
                        state='activated' if action == 'apply' else 'inactive',
                        managed_by_workbench=action == 'apply', confirmation='mock', expires_in=60)

        def snapshot(connected):
            self.assertEqual(connected, 'apply' in changes)
            return 'revision', 'owned' if connected else None

        self.enterContext(patch.object(host_vpn_panel, 'handler', system))
        for method in ('_mac', '_linux'):
            self.enterContext(patch.object(vpn_observe_pair.ProfileWatch, method, side_effect=snapshot))
        self.enterContext(patch.object(vpn_leaks, 'observation_policy', vpn_leaks._decode))
        self.enterContext(patch.object(vpn_observe, 'socket', SimpleNamespace(
            getaddrinfo=lambda *args: [], AF_INET=socket.AF_INET, SOCK_STREAM=socket.SOCK_STREAM,
            gaierror=socket.gaierror)))
        self.enterContext(patch.object(vpn_observe, '_resolve', return_value={'ipv4': '192.0.2.1'}))
        request = self.enterContext(patch.object(vpn_observe, '_request', side_effect=[
            ('192.0.2.1', []), ('198.51.100.2', [])]))
        browser.PersonalBrowser.setUp(self)
        self.page.evaluate("""() => {
            window.pwbRtcPair = () => ({clear(){}, async capture() {return {
                captured_at: Math.floor(Date.now()/1000), ipv4:0, ipv6:0, state:'partial',
                comparison:{ipv4:'rtcUnknown',ipv6:'rtcUnknown'}
            }}});
        }""")
        now = int(time.time())
        policy = dict(version=1, revision=3, device_id='device', run_id='trial',
                      valid_from=now - 15, valid_until=now + 180, expected={'ipv4': ['198.51.100.2']})
        panel = self.page.locator('#observe-panel')
        panel.locator('summary').first.click()
        panel.get_by_label('Your HTTPS origin without a path').fill(ORIGIN)
        panel.get_by_label('Independent policy JSON').set_input_files(
            dict(name='local.json', mimeType='application/json', buffer=json.dumps(policy).encode()))
        panel.get_by_label('Measure twice with one approval').check()
        panel.get_by_label('Show the observed addresses', exact=False).check()
        host = panel.locator('#host-vpn')
        self.button(host, 'Load VPN profiles').click()
        host.locator('select').select_option('0')
        self.button(panel, 'Review policy locally').click()
        expect(panel).to_contain_text('Policy accepted')
        panel.get_by_label('I control this HTTPS service', exact=False).check()
        self.page.once('dialog', lambda d: d.accept())
        self.button(panel, 'Start both measurements').click()
        expect(panel).to_contain_text('Baseline recorded')
        self.assertEqual(request.call_count, 1)
        self.assertEqual(changes, ['list'])
        self.button(host, 'Review connection').click()
        self.button(self.page, 'Connect VPN').click()
        expect(panel).to_contain_text('Incomplete evidence')
        self.assertEqual(changes, ['list', 'preview', 'apply'])
        self.assertEqual(request.call_count, 2)
        expect(self.page.locator('#page-gateway #host-vpn')).to_have_count(1)
        expect(host).to_have_count(0)
        expect(panel).to_contain_text('192.0.2.1')
        expect(panel).to_contain_text('198.51.100.2')
        with self.page.expect_download() as downloaded:
            self.button(panel, 'Save report without addresses').click()
        saved = downloaded.value.path().read_text()
        self.assertNotIn('192.0.2.', saved)
        self.assertNotIn('198.51.100.', saved)
        self.assertNotIn(UUID, saved)
        self.button(panel, 'Hide addresses now').click()
        expect(panel).not_to_contain_text('192.0.2.1')
        expect(panel).not_to_contain_text('198.51.100.2')
