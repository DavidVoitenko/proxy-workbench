"""Synthetic Desktop signals with a metered local port and no live network reads."""
import json
import time
from unittest.mock import Mock, patch

from proxy_workbench.desktop import host as desktop
from proxy_workbench.network import trust_panel as network_trust_panel
from proxy_workbench.network.trusted import networks as trusted_networks
from tests.network.test_network_trust_panel162 import snapshot
from tests.vpn.sharing.test_network_trust_port164 import PortFixture


class DesktopSignals(PortFixture):
    def setUp(self):
        super().setUp()
        self.enterContext(patch.object(desktop, 'journal'))
        self.enterContext(patch.object(desktop, 'network_fingerprint', return_value=('192.0.2.1',)))
        self.enterContext(patch.object(desktop, 'mark_jobs_suspended', return_value=dict(jobs=[], errors=[])))
        self.enterContext(patch.object(desktop, 'close_job_sleeps', return_value={}))
        layout = desktop.Layout(self.home, self.home / 'cache', self.home / 'logs', 'checkout', self.home, 'test')
        self.host = desktop.DesktopHost(layout, platform='linux', tray=False)
        self.host.app = self.server.app
        self.host.tick_after_wake = Mock(return_value={})
        self.signal = desktop.PlatformObserver(self.host.on_sleep, self.host.on_wake, self.host.on_network).native_event
        self.panel = self.server.app._network_trust


class ResumePort(DesktopSignals):
    def test_short_sleep_rechecks_and_resumes_only_existing_port(self):
        approved = self.limit()
        listener = self.desk.listener
        limit = listener.gateway.network_limit
        used = sum(self.transfer())
        selection = [dict(id=self.ids[0], revision=1, storage='session')]
        preview = 'personal/vpn-preview'
        issued = self.post(preview, action='issue', confirm=True, selection=selection, format='links',
                           include_credentials=True, confirm_credentials=True, minutes=5,
                           delivery_revision=self.panel.guard.state()['revision'])
        self.assertIn('url', issued)
        # Neither the UI nor the periodic watcher can observe the intervening sleep.
        with self.panel.lock:
            seq = self.panel.seen
            self.signal('sleep')
            self.assertTrue(limit.paused)
            self.signal('wake')
            self.assertFalse(limit.allowed())
        self.wait_for(lambda: not limit.paused)
        self.assertGreater(self.panel.seen, seq)
        self.assertIs(listener, self.desk.listener)
        self.assertLessEqual(limit.remaining(), approved['port']['remaining'])
        self.assertGreaterEqual(listener.info()['device_budget']['used_bytes'], used)
        self.transfer()
        status = self.post(preview, action='status')
        self.assertFalse(status['devices']['listening'])
        self.assertEqual(status['devices']['served'], [])
        self.assertTrue(status['restore']['has_pending'])

    def test_wake_without_sleep_or_return_consent_cannot_skip_pause(self):
        self.limit(auto=False)
        limit = self.desk.listener.gateway.network_limit
        self.signal('wake')
        self.assertTrue(limit.paused)
        self.assertEqual(self.observe()['remaining'], 0)
        self.assertFalse(limit.auto)

    def test_route_loss_and_portal_override_positive_observer(self):
        self.signal('network', dict(status='satisfied'))
        self.limit()
        limit = self.desk.listener.gateway.network_limit
        self.host.on_network(current=())
        self.assertTrue(self.observe()['paused'])
        self.assertFalse(limit.allowed())
        self.signal('network', dict(status='captive_portal'))
        self.host.on_network(current=('192.0.2.1',))
        self.assertTrue(self.observe()['paused'])
        self.assertFalse(limit.allowed())
        self.signal('network', dict(status='satisfied'))
        self.wait_for(lambda: not limit.paused)
        self.transfer()

    def test_wifi_needs_new_statement_even_for_same_access_point(self):
        self.enterContext(patch.object(network_trust_panel.sys, 'platform', 'win32'))
        self.enterContext(patch.object(trusted_networks, 'current_windows_wifi',
                                       side_effect=lambda seq: (snapshot(seq, time.time()), b'route')))
        view = self.action('watch-live', confirm=True)
        self.trusted = self.action('windows-connectivity', state='online', confirm=True, revision=view['revision'])
        self.limit()
        limit = self.desk.listener.gateway.network_limit
        seq = self.panel.seen
        self.signal('sleep')
        self.signal('wake')
        self.wait_for(lambda: self.panel.seen > seq)
        self.assertTrue(limit.paused)
        self.assertFalse(limit.allowed())
        view = self.action('status')
        self.assertEqual(view['reason'], 'captive_unknown')
        self.action('windows-connectivity', state='online', confirm=True, revision=view['revision'])
        self.wait_for(lambda: not limit.paused)


class ResumeFile(DesktopSignals):
    use_file = True

    def test_queued_file_from_before_path_change_cannot_authorize_return(self):
        self.limit()
        limit = self.desk.listener.gateway.network_limit
        old = snapshot(2, time.time())
        self.host.on_network(source='path')
        self.source.write_text(json.dumps(old))
        self.assertTrue(self.action('observe', confirm=True)['port']['paused'])
        self.assertFalse(limit.allowed())
        self.source.write_text(json.dumps(snapshot(3, time.time())))
        self.wait_for(lambda: not limit.paused)
        self.transfer()
