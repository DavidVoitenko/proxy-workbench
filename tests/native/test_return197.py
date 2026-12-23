"""Simulated native notifications and metered loopback clients only."""
import threading
import time
from unittest.mock import patch

from tests.desktop import test_macos_wake194 as mac
from tests.desktop import test_windows_wake195 as win
from tests.network.test_network_trust_panel162 import snapshot
from tests.desktop.test_trust_resume185 import DesktopSignals


class WindowsReturn(win.WindowsDesktop):
    def setUp(self):
        super().setUp()
        self.enterContext(patch.object(win.network_trust_panel.sys, 'platform', 'win32'))
        self.route = b'route'
        self.enterContext(patch.object(
            win.trusted_networks, 'current_windows_wifi', side_effect=lambda seq: (
                snapshot(seq, time.time(), online=None, captive='unknown', **self.link), self.route)))
        self.addCleanup(win.network_trust_panel.close, self.host.app)
        self.trusted = self.confirm(self.action('watch-live', confirm=True))
        self.wait_for(lambda: 16 in self.os.callbacks)
        self.listener = self.desk.listener
        self.approved = self.limit()['port']
        self.restriction = self.listener.gateway.network_limit

    def confirm(self, view, state='online'):
        return self.action('windows-connectivity', state=state, confirm=True, revision=view['revision'])

    def wake(self):
        self.os.power(None, 4, None)
        self.os.power(None, 18, None)
        self.wait_for(lambda: self.host.tick_after_wake.called and self.state() == 'network_unsettled')
        self.assertTrue(self.restriction.paused)
        self.assertFalse(self.restriction.allowed())

    def online(self):
        self.os.signal(3)
        self.wait_for(lambda: self.action('status')['can_confirm_network'])

    def test_wake_then_reassociation_return_only_this_port_without_user_or_tab(self):
        used = sum(self.transfer())
        self.wake()
        self.os.signal(3)
        self.wait_for(lambda: not self.restriction.paused)
        self.assertTrue(self.action('status')['port']['native_return'])
        self.assertIsNone(self.panel.wifi_evidence)
        self.assertEqual(self.panel.guard.network_status()['advisory']['reason'], 'captive_unknown')
        self.transfer()
        self.os.wifi(16, 6)
        self.wait_for(lambda: self.state() == 'network_unsettled')
        self.assertTrue(self.restriction.paused)
        self.os.signal(3)
        self.wait_for(lambda: not self.restriction.paused)
        self.assertIs(self.listener, self.desk.listener)
        self.assertGreaterEqual(self.listener.info()['device_budget']['used_bytes'], used)
        self.assertLessEqual(self.restriction.remaining(), self.approved['remaining'])
        self.transfer()

    def test_portal_survives_full_hint_and_wake_until_owner_confirms(self):
        self.os.signal(4)
        self.wait_for(lambda: self.state() == 'captive_portal')
        self.online()
        self.wake()
        self.online()
        view = self.action('status')
        self.assertEqual(view['reason'], 'captive_portal')
        self.assertTrue(view['port']['paused'])
        self.assertFalse(self.restriction.allowed())
        self.confirm(view)
        self.wait_for(lambda: not self.restriction.paused)
        self.transfer()

    def test_full_access_during_the_watchers_own_stop_is_read_without_waiting(self):
        # A failed reading closes deliveries on the watcher thread. The host
        # event that overlaps it must not wait for the next periodic reading.
        closing, reported, release = threading.Event(), threading.Event(), threading.Event()
        self.addCleanup(release.set)
        close, read, refresh = self.panel.preview.close, self.panel._wifi_read, self.panel.refresh_port
        failures = [OSError('interrupted reading')]

        def held_close(**options):
            if threading.current_thread() is self.panel.thread:
                closing.set()
                release.wait(4)
            return close(**options)

        def broken_once(*args):
            if failures:
                raise failures.pop()
            return read(*args)

        def observed_refresh():
            refresh()
            if closing.is_set():
                reported.set()

        self.enterContext(patch.object(self.panel.preview, 'close', held_close))
        self.enterContext(patch.object(self.panel, '_wifi_read', broken_once))
        self.enterContext(patch.object(self.panel, 'refresh_port', observed_refresh))
        self.os.signal(4)
        self.assertTrue(closing.wait(4))
        self.os.signal(3)
        self.assertTrue(reported.wait(4))
        release.set()
        self.wait_for(lambda: self.action('status')['can_confirm_network'])

    def test_owner_portal_cannot_be_forgotten_by_a_generation_change(self):
        self.confirm(self.action('status'), 'portal')
        self.wake()
        self.online()
        self.assertTrue(self.restriction.paused)
        self.assertFalse(self.restriction.allowed())
        self.assertEqual(self.action('status')['reason'], 'captive_portal')

    def test_changed_route_or_access_point_and_revocation(self):
        self.wake()
        self.route = b'elsewhere'
        self.online()
        self.assertFalse(self.restriction.allowed())
        self.route = b'route'
        self.link = dict(anchors=['02:00:5e:10:01:04'])
        self.assertTrue(self.action('observe-live', confirm=True)['port']['paused'])
        self.assertFalse(self.restriction.allowed())
        self.link = {}
        self.action('revoke-port', confirm=True, revocation=self.approved['revocation'])
        self.assertTrue(self.action('observe-live', confirm=True)['port']['paused'])
        self.assertFalse(self.restriction.allowed())

    def test_queued_restriction_revokes_native_proof_before_worker_or_grant_commit(self):
        self.wake()
        self.os.signal(3)
        self.wait_for(lambda: not self.restriction.paused)
        with self.adapter._changed:
            observed = self.panel.observation
            self.os.signal(4)
            self.assertFalse(self.restriction.allowed())
            self.assertFalse(self.restriction.permits(resume=observed))
        self.wait_for(lambda: self.state() == 'captive_portal')

    def test_fresh_hint_must_agree_with_the_desktop_report(self):
        self.wake()
        with self.panel.lock:
            self.os.signal(3)
            self.wait_for(lambda: self.state() == 'satisfied')
            # The worker accepted full access, but the live recheck finds a
            # portal before Windows has sent another notification.
            self.os.level = 4
        self.wait_for(lambda: self.state() == 'captive_portal')
        self.assertTrue(self.restriction.paused)
        self.online()
        self.assertFalse(self.restriction.allowed())
        self.assertEqual(self.action('status')['reason'], 'captive_portal')

    def test_old_approval_cannot_resume_a_new_listener(self):
        self.wake()
        self.post('personal/disconnect')
        self.connect()
        self.online()
        self.assertIsNot(self.listener, self.desk.listener)
        self.assertIsNone(self.desk.listener.gateway.network_limit)
        self.assertFalse(self.restriction.permits(resume=self.panel.observation))

    def test_expired_budget_cannot_resume(self):
        self.wake()
        self.restriction.mono -= 3601
        self.online()
        self.assertTrue(self.restriction.paused)
        self.assertFalse(self.restriction.allowed())
        self.assertFalse(self.action('status')['port']['auto'])


class MacReturn(mac.MacDesktop):
    def test_route_is_not_an_internet_or_portal_check(self):
        self.enterContext(patch.object(mac.network_trust_panel.sys, 'platform', 'darwin'))
        self.enterContext(patch.object(
            mac.trusted_networks, 'current_mac_wifi', side_effect=lambda seq: (
                snapshot(seq, time.time(), online=None, captive='unknown'), b'route')))
        view = self.action('watch-live', confirm=True)
        self.trusted = self.action('mac-connectivity', state='online', confirm=True, revision=view['revision'])
        self.limit()
        self.event('sleep')
        self.event('wake')
        self.event('network', status='satisfied')
        self.wait_for(lambda: self.action('status')['can_confirm_network'])
        self.assertTrue(self.action('status')['port']['paused'])
        self.assertFalse(self.desk.listener.gateway.network_limit.allowed())


class LinuxReturn(DesktopSignals):
    def test_native_full_requires_new_matching_observation(self):
        self.limit()
        limit = self.desk.listener.gateway.network_limit
        with self.panel.lock:
            self.link = dict(online=None, captive='unknown')
            self.signal('sleep')
            self.signal('wake')
            self.signal('network', {'status': 'satisfied'})
            seq = self.panel.seen
        self.wait_for(lambda: self.panel.seen > seq)
        self.assertFalse(limit.allowed())
        self.link = {}
        self.signal('network', {'status': 'satisfied'})
        self.wait_for(lambda: not limit.paused)
        self.transfer()
