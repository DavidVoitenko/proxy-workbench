"""Synthetic macOS menu events, opt-in observations and a metered loopback port."""
import json
import time
from unittest.mock import Mock, patch

from proxy_workbench.desktop import host as desktop
from proxy_workbench.network import trust_panel as network_trust_panel
from proxy_workbench.network.trusted import networks as trusted_networks
from proxy_workbench.vpn.exits import VpnError
from tests.network.test_network_trust_panel162 import snapshot
from tests.desktop.test_trust_resume185 import DesktopSignals


class MacDesktop(DesktopSignals):
    def setUp(self):
        super().setUp()
        self.host.platform = 'darwin'
        self.host.status = Mock(return_value={'ok': True})
        self.host.observer = desktop.PlatformObserver(
            self.host.on_sleep, self.host.on_wake, self.host.on_network, platform='darwin')
        self.event('network', status='satisfied')

    def event(self, name, **fields):
        self.assertIn(f'channel.emit(["event": "{name}",', desktop.TRAY_HELPER_SOURCE)
        self.assertTrue(self.host.handle(dict(event=name, **fields))['ok'])


class MacWiFi(MacDesktop):
    def setUp(self):
        super().setUp()
        self.enterContext(patch.object(network_trust_panel.sys, 'platform', 'darwin'))
        self.wifi = self.enterContext(patch.object(
            trusted_networks, 'current_mac_wifi', side_effect=lambda seq: (
                snapshot(seq, time.time(), online=None, captive='unknown', **self.link), b'route')))
        self.addCleanup(network_trust_panel.close, self.host.app)
        self.trusted = self.confirm(self.action('watch-live', confirm=True))

    def confirm(self, view, state='online', status=200):
        return self.action('mac-connectivity', state=state, confirm=True,
                           revision=view['revision'], status=status)

    def test_roaming_on_same_route_interrupts_before_background_recheck(self):
        source = desktop.TRAY_HELPER_SOURCE
        for callback in ('ssidDidChange', 'bssidDidChange', 'linkDidChange', 'powerStateDidChange'):
            self.assertIn(callback + 'ForWiFiInterface(withName _: String) { wifiChanged() }', source)
        self.limit()
        listener = self.desk.listener
        limit = listener.gateway.network_limit
        used = sum(self.transfer())
        with self.panel.lock:
            seq = self.panel.seen
            self.link = dict(anchors=['02:00:5e:10:01:04'])
            self.event('path')
            self.assertTrue(limit.paused)
            self.assertFalse(limit.allowed())
            self.assertEqual(self.panel.guard.network_status()['advisory']['state'], 'hold')
        self.wait_for(lambda: self.panel.seen > seq)
        visitor = self.action('status')
        self.assertEqual(visitor['reason'], 'captive_unknown')
        self.assertEqual(self.confirm(visitor)['state'], 'protect')
        self.assertFalse(limit.allowed())
        self.link = {}
        seq = self.panel.seen
        self.event('path')
        self.wait_for(lambda: self.panel.seen > seq)
        self.assertFalse(limit.allowed())
        self.confirm(visitor, status=409)
        self.confirm(self.action('status'))
        self.wait_for(lambda: not limit.paused)
        self.assertIs(listener, self.desk.listener)
        self.assertGreaterEqual(listener.info()['device_budget']['used_bytes'], used)
        self.transfer()

    def test_short_sleep_does_not_confer_return_permission(self):
        self.limit(auto=False)
        limit = self.desk.listener.gateway.network_limit
        seq = self.panel.seen
        with self.panel.lock:
            self.event('sleep')
            self.event('wake')
            self.assertTrue(limit.paused)
        self.wait_for(lambda: self.panel.seen > seq)
        self.confirm(self.action('status'))
        self.assertFalse(limit.allowed())
        self.assertFalse(limit.auto)

    def test_hidden_association_cannot_reuse_previous_approval(self):
        self.limit()
        limit = self.desk.listener.gateway.network_limit
        self.wifi.side_effect = VpnError('wifi_hidden')
        self.event('path')
        self.wait_for(lambda: self.panel.failed)
        self.assertFalse(self.action('status')['can_confirm_network'])
        self.assertIsNone(self.panel.wifi_evidence)
        self.assertFalse(limit.allowed())

    def test_portal_and_route_return_require_fresh_statement(self):
        self.limit()
        limit = self.desk.listener.gateway.network_limit
        paused = self.confirm(self.action('status'), 'portal')
        self.assertTrue(paused['port']['paused'])
        self.event('network', status='requires_connection')
        self.event('network', status='internet_access')  # Not an NWPath status.
        self.assertEqual(self.panel.guard.state()['network_state'], 'network_unsettled')
        self.assertFalse(self.action('status')['can_confirm_network'])
        with patch.object(desktop, 'network_fingerprint', return_value=()):
            self.event('network', status='satisfied')
            self.assertIs(self.panel.guard.state()['network_online'], False)
            self.assertFalse(self.action('status')['can_confirm_network'])
        seq = self.panel.seen
        self.event('network', status='satisfied')
        self.wait_for(lambda: self.panel.seen > seq)
        self.assertTrue(limit.paused)
        self.assertIsNone(self.panel.wifi_evidence)
        self.confirm(paused, status=409)
        self.confirm(self.action('status'))
        self.wait_for(lambda: not limit.paused)

    def test_background_read_without_port_rule_and_no_reads_after_stop(self):
        seq = self.panel.seen
        self.event('path')
        self.wait_for(lambda: self.panel.seen > seq)
        view = self.action('status')
        self.assertTrue(view['can_confirm_network'])
        self.assertEqual(view['reason'], 'captive_unknown')
        self.action('stop-live', confirm=True)
        self.wifi.reset_mock()
        self.event('path')
        self.assertFalse(self.panel.refresh.is_set())
        self.wifi.assert_not_called()

    def test_event_during_confirmation_cannot_reclassify_old_reading(self):
        self.action('stop-live', confirm=True)
        view = self.action('observe-live', confirm=True)
        observe = self.panel.preview.observe_network

        def race(raw):
            self.event('path')
            return observe(raw)

        with patch.object(self.panel.preview, 'observe_network', side_effect=race):
            self.confirm(view, status=409)
        self.assertEqual(self.panel.guard.network_status()['advisory']['state'], 'hold')


class MacSnapshot(MacDesktop):
    use_file = True

    def test_sleep_clock_gap_and_fresh_file_return_without_tab(self):
        self.limit()
        listener = self.desk.listener
        limit = listener.gateway.network_limit
        stale = snapshot(2, time.time())
        self.event('sleep')
        self.host.observer._origin_wall -= 120
        self.host.observer._poll()
        self.host.tick_after_wake.assert_not_called()
        self.assertTrue(self.panel.guard.state()['sleeping'])
        with patch.object(desktop, 'network_fingerprint', return_value=()):
            self.event('wake')
        self.host.tick_after_wake.assert_called_once_with()
        self.assertIs(self.panel.guard.state()['network_online'], False)
        self.assertTrue(limit.paused)
        self.source.write_text(json.dumps(stale))
        self.event('network', status='satisfied')
        self.assertFalse(limit.allowed())
        self.source.write_text(json.dumps(snapshot(3, time.time(), captive='yes')))
        self.wait_for(lambda: self.panel.seen == 3)
        self.assertFalse(limit.allowed())
        self.source.write_text(json.dumps(snapshot(4, time.time())))
        self.wait_for(lambda: not limit.paused)
        self.assertIs(self.desk.listener, listener)
        self.transfer()
