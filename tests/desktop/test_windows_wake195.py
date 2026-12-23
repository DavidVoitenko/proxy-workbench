"""Simulated Windows notifications, an opt-in reader and a metered loopback port."""
import ctypes as ct
import json
import queue
import time
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from proxy_workbench.desktop import host as desktop, windows_events as windows
from proxy_workbench.network import trust_panel as network_trust_panel
from proxy_workbench.network.trusted import networks as trusted_networks
from tests.network.test_network_trust_panel162 import snapshot
from tests.desktop.test_trust_resume185 import DesktopSignals
from tests.desktop.test_windows_events171 import FakeWindows


class WifiWindows(FakeWindows):
    def __init__(self, case):
        super().__init__(case)
        self.callbacks = {}
        self.opened, self.closed = [], []
        self.level = 3
        self.wlan_api.WlanOpenHandle = Mock(side_effect=self.open)
        self.wlan_api.WlanCloseHandle = Mock(side_effect=self.close)
        self.wlan_api.WlanRegisterNotification = Mock(side_effect=self.register)
        self.ip_api.GetNetworkConnectivityHint = Mock(side_effect=self.read)
        self.ip_api.NotifyNetworkConnectivityHintChange = Mock(side_effect=self.listen)

    def open(self, requested, reserved, version, handle):
        version._obj.value = requested
        handle._obj.value = 20 + len(self.opened)
        self.opened.append(handle._obj.value)
        return 0

    def close(self, handle, reserved):
        self.closed.append(handle.value)
        return 0

    def register(self, handle, source, ignore_duplicates, callback, context, reserved, previous):
        self.callbacks[source] = callback
        return 0

    def listen(self, callback, context, initial, handle):
        handle._obj.value = 14
        self.callback = callback
        return 0

    def read(self, pointer):
        pointer._obj.ConnectivityLevel = self.level
        return 0

    def signal(self, level):
        self.level = level
        self.callback(None, windows._ConnectivityHint(level))

    def wifi(self, source, code):
        self.callbacks[source](ct.pointer(windows._WlanHeader(source, code)), None)


class WindowsAdapter(unittest.TestCase):
    def test_denied_roaming_keeps_connection_events_and_periodic_confirmation(self):
        api = WifiWindows(self)
        register = api.register
        api.wlan_api.WlanRegisterNotification.side_effect = (
            lambda *args: 5 if args[1] == 16 else register(*args))
        events = queue.Queue()
        self.enterContext(patch.object(windows, '_HINT_INTERVAL_S', .05))
        observer = windows.WindowsEvents(lambda *event: events.put(event))
        observer.start()
        self.addCleanup(observer.stop)
        self.assertEqual(events.get(timeout=2), ('network', {'status': 'internet_access'}))
        observer.watch_roaming(True)
        deadline = time.monotonic() + 2
        while not api.closed:
            self.assertLess(time.monotonic(), deadline)
            time.sleep(.01)
        self.assertEqual(api.closed, [21])
        self.assertEqual(list(api.callbacks), [8])
        api.wifi(8, 9)
        self.assertEqual(events.get(timeout=2), ('network', {'status': 'network_unsettled'}))
        self.assertEqual(events.get(timeout=2), ('path', {}))
        self.assertEqual(events.get(timeout=2), ('network', {'status': 'internet_access'}))
        observer.stop()
        self.assertCountEqual(api.closed, api.opened)


class WindowsDesktop(DesktopSignals):
    def setUp(self):
        super().setUp()
        self.os = WifiWindows(self)
        self.host.platform = 'win32'
        self.addCleanup(self.host.release)
        self.host.start_platform()
        self.host.adopt(SimpleNamespace(app=self.server.app, server_port=0))
        self.wait_for(lambda: 8 in self.os.callbacks)
        self.assertEqual(list(self.os.callbacks), [8])
        self.adapter = self.host.observer._windows_events

    def state(self):
        return self.panel.guard.state()['network_state']


class WindowsWiFi(WindowsDesktop):
    def setUp(self):
        super().setUp()
        self.enterContext(patch.object(network_trust_panel.sys, 'platform', 'win32'))
        self.reader = self.enterContext(patch.object(
            trusted_networks, 'current_windows_wifi', side_effect=lambda seq: (
                snapshot(seq, time.time(), online=None, captive='unknown', **self.link), b'route')))
        self.addCleanup(network_trust_panel.close, self.host.app)
        self.trusted = self.confirm(self.action('watch-live', confirm=True))
        self.wait_for(lambda: 16 in self.os.callbacks)

    def confirm(self, view, status=200):
        return self.action('windows-connectivity', state='online', confirm=True,
                           revision=view['revision'], status=status)

    def test_roam_same_ip_and_name_needs_new_check_then_approved_access_point(self):
        self.limit()
        listener = self.desk.listener
        limit = listener.gateway.network_limit
        used = sum(self.transfer())
        self.link = dict(anchors=['02:00:5e:10:01:04'])
        with self.panel.lock:
            self.os.wifi(16, 5)
            self.wait_for(lambda: limit.paused)
            self.assertFalse(limit.allowed())
            self.assertEqual(self.panel.guard.network_status()['advisory']['state'], 'hold')
        self.wait_for(lambda: self.state() == 'network_unsettled')
        self.os.signal(3)
        self.wait_for(lambda: self.action('status')['can_confirm_network'])
        self.confirm(self.trusted, status=409)
        visitor = self.confirm(self.action('status'))
        self.assertEqual(visitor['reason'], 'name_only_match')
        self.assertFalse(limit.allowed())
        self.link = {}
        self.os.wifi(16, 6)
        self.wait_for(lambda: self.state() == 'network_unsettled')
        self.os.signal(3)
        self.wait_for(lambda: self.action('status')['can_confirm_network'])
        self.assertTrue(limit.paused)
        self.confirm(self.action('status'))
        self.wait_for(lambda: not limit.paused)
        self.assertIs(listener, self.desk.listener)
        self.assertGreaterEqual(listener.info()['device_budget']['used_bytes'], used)
        self.transfer()

    def test_stop_watching_drops_roaming_and_preserves_passive_interruptions(self):
        self.assertEqual(ct.sizeof(windows._WlanHeader), 8)
        seq = self.panel.seen
        self.os.wifi(8, 10)
        self.wait_for(lambda: self.panel.seen > seq)
        self.action('stop-live', confirm=True)
        self.wait_for(lambda: self.os.closed == [21])
        self.reader.reset_mock()
        revision = self.panel.guard.state()['revision']
        with self.adapter._changed:
            self.os.wifi(8, 7)  # scan completion
            self.os.wifi(16, 8)  # signal quality
            self.os.wifi(16, 5)  # late callback after unsubscribe
            self.assertFalse(self.adapter._wifi_pending)
            self.os.wifi(8, 21)
        self.wait_for(lambda: self.panel.guard.state()['revision'] != revision)
        self.reader.assert_not_called()
        self.host.observer.stop()
        self.assertCountEqual(self.os.closed, self.os.opened)
        self.os.wifi(8, 10)
        self.assertFalse(self.adapter._wifi_pending)
        self.assertNotIn('192.0.2.1', str(desktop.journal.call_args_list))

    def test_wake_before_new_hint_or_without_permission_never_reopens_port(self):
        self.limit(auto=False)
        limit = self.desk.listener.gateway.network_limit
        self.os.power(None, 4, None)
        self.os.power(None, 18, None)
        self.wait_for(lambda: self.host.tick_after_wake.called)
        self.assertTrue(limit.paused)
        self.assertEqual(self.state(), 'network_unsettled')
        self.assertFalse(self.action('status')['can_confirm_network'])
        self.os.signal(3)
        self.wait_for(lambda: self.action('status')['can_confirm_network'])
        self.confirm(self.action('status'))
        self.assertFalse(limit.auto)
        self.assertFalse(limit.allowed())


class WindowsFile(WindowsDesktop):
    use_file = True

    def test_stale_full_hint_on_wake_cannot_clear_portal_or_authorize_old_file(self):
        self.limit()
        limit = self.desk.listener.gateway.network_limit
        self.os.signal(4)
        self.wait_for(lambda: self.state() == 'captive_portal')
        self.os.level = 3
        with self.adapter._changed:
            self.os.power(None, 4, None)
            self.os.power(None, 18, None)
            self.os.interface(None, 123, 0)
        self.wait_for(lambda: self.host.tick_after_wake.called)
        self.wait_for(lambda: not self.adapter._path_pending)
        self.assertEqual(self.state(), 'captive_portal')
        self.assertTrue(limit.paused)
        self.os.signal(3)
        self.wait_for(lambda: self.state() == 'satisfied')
        self.assertFalse(limit.allowed())
        self.source.write_text(json.dumps(snapshot(2, time.time())))
        self.wait_for(lambda: not limit.paused)
        self.transfer()
