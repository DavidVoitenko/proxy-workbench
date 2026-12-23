"""Desktop with synthetic Windows DLLs and a disposable loopback subscription."""
import ctypes as ct
import queue
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from proxy_workbench.desktop import host as desktop, windows_events as windows
from tests.vpn import test_vpn_wake as wake


class FakeWindows:
    def __init__(self, case):
        self.ready = threading.Event()
        self.registrations = []
        self.cancelled = []
        self.power_api = SimpleNamespace(
            PowerRegisterSuspendResumeNotification=Mock(side_effect=self.register_power),
            PowerUnregisterSuspendResumeNotification=Mock(side_effect=self.cancel))
        self.ip_api = SimpleNamespace(
            NotifyRouteChange2=Mock(side_effect=lambda *args: self.register_ip('route', 12, *args)),
            NotifyIpInterfaceChange=Mock(side_effect=lambda *args: self.register_ip('interface', 13, *args)),
            CancelMibChangeNotify2=Mock(side_effect=self.cancel))
        api = SimpleNamespace(**vars(ct))
        self.wlan_api = SimpleNamespace()
        dlls = {'powrprof.dll': self.power_api, 'iphlpapi.dll': self.ip_api, 'wlanapi.dll': self.wlan_api}
        api.WinDLL = Mock(side_effect=lambda name, winmode: dlls[name])
        api.WINFUNCTYPE = getattr(ct, 'WINFUNCTYPE', ct.CFUNCTYPE)
        self.load = api.WinDLL
        case.enterContext(patch.object(windows, 'ct', api))

    def register_power(self, flags, recipient, handle):
        self.registrations.append((flags, recipient._obj.Context))
        self.power = recipient._obj.Callback
        handle._obj.value = 11
        return 0

    def register_ip(self, name, number, family, callback, context, initial, handle):
        self.registrations.append((family, context, initial))
        setattr(self, name, callback)
        handle._obj.value = number
        if name == 'interface':
            self.ready.set()
        return 0

    def cancel(self, handle):
        self.cancelled.append(handle.value)
        return 0


class WindowsDesktopTests(unittest.TestCase):
    post = wake.DesktopDeliveryTests.post
    stopped = wake.DesktopDeliveryTests.stopped

    def setUp(self):
        wake.DesktopDeliveryTests.setUp(self)
        self.route = self.enterContext(patch.object(desktop, 'network_fingerprint', return_value=('192.0.2.9',)))
        self.events = queue.Queue()

        def journal(layout, name, **details):
            if name in ('platform.sleep', 'platform.wake', 'platform.network'):
                self.events.put((name, details))

        desktop.journal.side_effect = journal
        self.os = FakeWindows(self)
        self.host = desktop.DesktopHost(self.observer.on_network.__self__.layout, platform='win32', tray=False)
        self.host.tick_after_wake = Mock(return_value={})
        self.addCleanup(self.host.release)
        self.host.start_platform()
        self.observer = self.host.observer
        self.assertTrue(self.os.ready.wait(3))
        self.server = SimpleNamespace(app=self.app, server_port=0)

    def await_event(self, expected):
        name, details = self.events.get(timeout=3)
        self.assertEqual(name, 'platform.' + expected)
        return details

    def test_short_sleep_wake_pair_no_tray_and_shutdown(self):
        self.host.adopt(self.server)
        self.assertIsNone(self.host.tray)
        self.assertEqual(self.os.registrations, [(2, None), (0, None, False), (0, None, False)])
        for call in self.os.load.call_args_list:
            self.assertEqual(call.kwargs, {'winmode': 0x800})
        url = self.post(self.issue)['url']
        self.os.power(None, 0x8013, None)  # unrelated power setting
        self.os.route(None, None, 3)  # MibInitialNotification
        self.os.interface(None, None, 3)
        self.assertEqual(self.os.power(None, 4, None), 0)
        self.os.power(None, 4, None)
        self.os.power(None, 18, None)
        self.os.power(None, 7, None)
        self.await_event('sleep')
        self.await_event('wake')
        self.stopped(url, 'wake')
        self.assertEqual(self.post(self.issue, 409)['code'], 'preview_expired')
        self.observer.stop()
        self.assertFalse(self.observer._windows_events._thread.is_alive())
        self.assertCountEqual(self.os.cancelled, [11, 12, 13])
        self.os.power(None, 18, None)
        self.host.tick_after_wake.assert_called_once_with()
        self.assertTrue(self.events.empty())

    def test_sleep_before_adopt_and_path_event_cannot_resume(self):
        self.os.power(None, 4, None)
        self.await_event('sleep')
        self.host.adopt(self.server)
        self.observer._origin_wall -= 120
        self.observer._poll()
        self.os.interface(None, 123, 0)
        self.await_event('network')
        delivery = self.post({'action': 'wake-status'})['delivery']
        self.assertTrue(delivery['sleeping'])
        self.assertEqual(self.post(dict(self.issue, delivery_revision=delivery['revision']), 409)['code'],
                         'preview_expired')
        self.os.power(None, 7, None)
        self.await_event('wake')
        self.observer._poll()
        self.host.tick_after_wake.assert_called_once_with()
        self.assertFalse(self.post({'action': 'wake-status'})['delivery']['sleeping'])

    def test_same_address_route_and_interface_invalidate_review_and_unpaired_wake_revokes(self):
        self.host.adopt(self.server)
        url = self.post(self.issue)['url']
        self.os.route(None, 123, 2)
        report = self.await_event('network')
        self.assertEqual(report['source'], 'path')
        self.assertEqual(self.host.platform_state['network'], ['192.0.2.9'])
        self.assertNotIn('192.0.2.9', str(report))
        revision = self.stopped(url, 'network')
        entry, = self.post({'action': 'restore-status'})['entries']
        self.assertTrue(entry['can_resume'])
        request = dict(self.issue, action='restore-issue', entry_id=entry['entry_id'],
                       restore_revision=entry['restore_revision'], delivery_revision=revision)
        self.os.interface(None, 456, 1)
        self.await_event('network')
        self.assertEqual(self.post(request, 409)['code'], 'preview_expired')
        fresh = self.stopped(url, 'network')
        self.assertNotEqual(fresh, revision)
        self.assertEqual(self.post(dict(request, delivery_revision=fresh), 400)['code'], 'confirmation_stale')
        self.assertEqual(self.post(dict(self.issue, delivery_revision=revision), 409)['code'], 'preview_expired')
        new_url = self.post(dict(self.issue, delivery_revision=fresh))['url']
        self.os.power(None, 18, None)
        self.await_event('wake')
        self.stopped(new_url, 'wake')

    def test_route_loss_and_return_refresh_poll_baseline(self):
        self.host.adopt(self.server)
        url = self.post(self.issue)['url']
        self.route.return_value = ()
        self.os.route(None, 123, 2)
        self.await_event('network')
        self.stopped(url, 'network')
        self.assertEqual(self.post({'action': 'wake-status'})['network_blockers'], ['network_offline'])
        self.route.return_value = ('192.0.2.9',)
        self.os.route(None, 456, 1)
        self.await_event('network')
        self.assertEqual(self.post({'action': 'wake-status'})['network_blockers'], [])
        self.observer._poll()
        self.assertTrue(self.events.empty())
        self.stopped(url, 'network')


class WindowsAdapterTests(unittest.TestCase):
    def test_burst_retains_trailing_change_and_prioritizes_power(self):
        adapter = windows.WindowsEvents(Mock())
        with patch.object(windows, 'time', monotonic=Mock(return_value=100.)) as clock:
            adapter._network(None, 123, 2)
            self.assertEqual(adapter._next(), ('path', {}))
            for _ in range(500):
                adapter._network(None, 123, 1)
                adapter._network(None, 456, 2)
            adapter._power(None, 4, None)
            clock.monotonic.return_value += .125
            adapter._power(None, 18, None)
            self.assertEqual(adapter._next(), ('sleep', {}))
            self.assertEqual(adapter._next(), ('wake', {'slept_s': .125}))
            clock.monotonic.return_value += .125
            self.assertEqual(adapter._next(), ('path', {}))
            self.assertFalse(adapter._path_pending)

    def test_failed_registration_keeps_other_sources(self):
        api = FakeWindows(self)
        api.power_api.PowerRegisterSuspendResumeNotification = Mock(return_value=5)
        del api.ip_api.NotifyRouteChange2
        events = queue.Queue()
        adapter = windows.WindowsEvents(lambda *event: events.put(event))
        adapter.start()
        self.addCleanup(adapter.stop)
        self.assertTrue(api.ready.wait(3))
        api.interface(None, 123, 0)
        self.assertEqual(events.get(timeout=3), ('path', {}))
        adapter.stop()
        self.assertEqual(api.cancelled, [13])

    def test_missing_dll_keeps_clock_and_address_poll(self):
        api = FakeWindows(self)
        api.load.side_effect = OSError()
        network, wake_up = Mock(), Mock()
        observer = desktop.PlatformObserver(Mock(), wake_up, network, platform='win32', initial_network=())
        self.addCleanup(observer.stop)
        with patch.object(desktop, 'network_fingerprint', return_value=('192.0.2.9',)):
            observer.start()
            observer._windows_events._thread.join(2)
            self.assertFalse(observer._windows_events._thread.is_alive())
            observer._origin_wall -= 120
            observer._poll()
        wake_up.assert_called_once()
        network.assert_called_once_with(previous=(), current=('192.0.2.9',), source='address')
