"""Simulate Linux Desktop D-Bus callbacks. No host bus, power or network changes."""
import queue
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from proxy_workbench.desktop import host as desktop, linux_events as linux
from tests.vpn import test_vpn_wake as wake


def variant(signature, value):
    return SimpleNamespace(get_type_string=lambda: signature, unpack=lambda: value)


class Proxy:
    def __init__(self, service, owner, **properties):
        self.service, self.owner, self.properties = service, owner, properties
        self.handlers = {}

    def get_name(self):
        return self.service

    def get_name_owner(self):
        return self.owner

    def get_cached_property(self, key):
        return self.properties.get(key)

    def connect(self, name, callback):
        self.handlers[name] = callback
        return name

    def disconnect(self, name):
        del self.handlers[name]

    def change_owner(self, owner):
        self.owner = owner
        self.handlers['notify::g-name-owner'](self, None)

    def signal(self, asleep, sender=':1.10', signal='PrepareForSleep'):
        self.handlers['g-signal'](self, sender, signal, variant('(b)', (asleep,)))

    def network(self, number, connectivity=4):
        path = f'{linux._ROOT}/ActiveConnection/{number}' if number else '/'
        self.properties.update(PrimaryConnection=variant('o', path), Connectivity=variant('u', connectivity))
        self.handlers['g-properties-changed'](self, self.properties, [])


class Bus:
    def __init__(self, sleeping=False):
        self.login = Proxy(linux._LOGIN, ':1.10', PreparingForSleep=variant('b', sleeping))
        self.network = Proxy(linux._NM, ':1.11', Connectivity=variant('u', 4),
                             PrimaryConnection=variant('o', linux._ROOT + '/ActiveConnection/1'))
        self.actions = queue.Queue()
        self.closed = False
        self.cancel = Mock(is_cancelled=Mock(return_value=False))
        self.set_exit_on_close = Mock()
        self.gio = SimpleNamespace(
            Cancellable=Mock(new=Mock(return_value=self.cancel)),
            DBusConnectionFlags=SimpleNamespace(AUTHENTICATION_CLIENT=1, MESSAGE_BUS_CONNECTION=2),
            DBusConnection=Mock(new_for_address_sync=Mock(return_value=self)),
            DBusSignalFlags=SimpleNamespace(NONE=0),
            DBusProxyFlags=SimpleNamespace(DO_NOT_AUTO_START=8),
            DBusProxy=Mock(new_sync=Mock(side_effect=[self.login, self.network])))
        self.context = Mock(iteration=self.iteration)
        self.glib = SimpleNamespace(MainContext=Mock(new=Mock(return_value=self.context)),
                                    timeout_source_new=Mock())

    def iteration(self, block):
        try:
            self.actions.get(timeout=.02)()
        except queue.Empty:
            pass

    def signal_subscribe(self, sender, interface, signal, path, arg0, flags, callback):
        self.callback = callback
        return 42

    def signal_unsubscribe(self, token):
        self.callback = None

    def is_closed(self):
        return self.closed

    def close_sync(self, _):
        self.closed = True

    def run(self, action):
        done = threading.Event()

        def dispatch():
            action()
            done.set()

        self.actions.put(dispatch)
        if not done.wait(3):
            raise AssertionError('missing GLib callback')


class LinuxDesktopTests(unittest.TestCase):
    post = wake.DesktopDeliveryTests.post
    stopped = wake.DesktopDeliveryTests.stopped

    def setUp(self):
        wake.DesktopDeliveryTests.setUp(self)
        self.enterContext(patch.object(desktop, 'network_fingerprint', return_value=('192.0.2.9',)))
        self.host = desktop.DesktopHost(self.observer.on_network.__self__.layout, platform='linux', tray=False)
        self.host.tick_after_wake = Mock(return_value={})
        self.server = SimpleNamespace(app=self.app, server_port=0)

    def start(self, sleeping=False):
        bus = self.bus = Bus(sleeping)
        self.enterContext(patch.object(linux, '_bindings', return_value=(bus.gio, bus.glib)))
        self.addCleanup(self.host.release)
        self.host.start_platform()
        self.observer = self.host.observer
        bus.run(lambda: None)
        self.host.adopt(self.server)

    def await_revision(self, previous=None):
        deadline = time.monotonic() + 3
        while time.monotonic() < deadline:
            response = self.client.post(wake.URL, json={'action': 'wake-status'})
            status = response.json()
            if response.status_code == 409:
                self.assertIn(status['code'], ('busy', 'preview_expired'))
            elif status['delivery']['revision'] != previous:
                return status
            time.sleep(.02)
        self.fail('missing Desktop interruption')

    def test_short_sleep_no_tray_no_browser_and_shutdown(self):
        self.start()
        bus, login = self.bus, self.bus.login
        self.assertIsNone(self.host.tray)
        bus.gio.DBusConnection.new_for_address_sync.assert_called_once_with(
            'unix:path=/run/dbus/system_bus_socket', 3, None, bus.cancel)
        for call in bus.gio.DBusProxy.new_sync.call_args_list:
            self.assertEqual(call.args[1], 8)
        url = self.post(self.issue)['url']
        bus.run(lambda: login.signal(True, sender=':1.99'))
        with patch('proxy_workbench.network.system_proxy_runtime.leave') as leave:
            bus.run(lambda: login.signal(False, signal='PrepareForShutdown'))
            bus.run(lambda: login.signal(True, sender=':1.99', signal='PrepareForShutdown'))
            leave.assert_not_called()
            bus.run(lambda: login.signal(True, signal='PrepareForShutdown'))
            leave.assert_called_once_with()
        self.assertIsNone(self.post({'action': 'wake-status'})['delivery']['revision'])
        bus.run(lambda: login.signal(True))
        asleep = self.stopped(url, 'sleep')
        bus.run(lambda: login.signal(False))
        awake = self.stopped(url, 'wake')
        self.assertNotEqual(asleep, awake)
        self.assertEqual(self.post(self.issue, 409)['code'], 'preview_expired')
        self.host.tick_after_wake.assert_called_once_with()

        events = self.observer._linux_events
        self.observer.stop()
        self.assertTrue(bus.closed)
        self.assertFalse(events._thread.is_alive())
        self.assertFalse(login.handlers or bus.network.handlers)
        self.assertIsNone(bus.callback)
        bus.cancel.cancel.assert_called_once_with()
        bus.set_exit_on_close.assert_called_once_with(False)
        bus.context.pop_thread_default.assert_called_once_with()
        bus.glib.timeout_source_new.return_value.destroy.assert_called_once_with()
        events._emit('wake')
        self.host.tick_after_wake.assert_called_once_with()

    def test_sleep_before_adoption_and_timer_before_native_wake(self):
        self.start(sleeping=True)
        self.assertTrue(self.post({'action': 'wake-status'})['delivery']['sleeping'])
        self.observer._origin_wall -= 120
        self.observer._poll()
        self.host.tick_after_wake.assert_not_called()
        self.bus.run(lambda: self.bus.login.signal(False))
        self.observer._poll()
        self.host.tick_after_wake.assert_called_once_with()
        self.assertFalse(self.post({'action': 'wake-status'})['delivery']['sleeping'])

    def test_same_address_switch_and_service_loss_require_new_review(self):
        self.start()
        bus, manager = self.bus, self.bus.network
        url = self.post(self.issue)['url']
        bus.run(lambda: manager.network(1))
        self.assertIsNone(self.post({'action': 'wake-status'})['delivery']['revision'])
        bus.run(lambda: manager.network(2))
        status = self.await_revision()
        self.assertNotIn('ActiveConnection', str(status))
        revision = self.stopped(url, 'network')
        self.assertEqual(self.host.platform_state['network'], ['192.0.2.9'])
        review = self.post({'action': 'restore-status'})['entries'][0]
        self.assertTrue(review['can_resume'])
        url = self.post(dict(self.issue, delivery_revision=revision))['url']
        bus.run(lambda: manager.change_owner(None))
        lost = self.stopped(url, 'network')
        self.assertNotEqual(lost, revision)
        self.assertEqual(self.await_revision(revision)['network_blockers'], ['network_offline'])
        bus.run(lambda: manager.change_owner(':1.20'))
        self.assertEqual(self.await_revision(lost)['network_blockers'], [])
        self.stopped(url, 'network')
        self.assertEqual(self.post(dict(self.issue, delivery_revision=revision), 409)['code'], 'preview_expired')

    def test_primary_devices_change_can_keep_the_same_activation_and_address(self):
        self.start()
        bus = self.bus
        url = self.post(self.issue)['url']
        params = variant('(sa{sv}as)', (linux._ACTIVE, {'Devices': ['/synthetic']}, []))

        def change(number, sender=':1.11'):
            bus.callback(bus, sender, linux._ROOT + f'/ActiveConnection/{number}',
                         'org.freedesktop.DBus.Properties', 'PropertiesChanged', params)

        bus.run(lambda: change(2))
        bus.run(lambda: change(1, ':1.111'))
        self.assertIsNone(self.post({'action': 'wake-status'})['delivery']['revision'])
        bus.run(lambda: change(1))
        self.stopped(url, 'network')

    def test_bus_loss_during_retry_and_clean_exit(self):
        self.start()
        url = self.post(self.issue)['url']
        self.bus.run(lambda: self.bus.close_sync(None))
        self.assertEqual(self.await_revision()['network_blockers'], ['network_offline'])
        self.stopped(url, 'network')
        self.observer.stop()
        self.assertFalse(self.observer._linux_events._thread.is_alive())
        self.bus.gio.DBusConnection.new_for_address_sync.assert_called_once()


class SignalTests(unittest.TestCase):
    def test_rate_limit_retains_last_status_and_short_outage(self):
        emit = Mock()
        events = linux.LinuxEvents(emit)
        manager = Bus().network
        manager.connect('g-properties-changed', events._properties)
        with patch.object(linux, 'time', monotonic=Mock(return_value=10.)) as clock:
            events._owner(manager)
            for _ in range(50):
                manager.network(0, connectivity=1)
                manager.network(1)
            self.assertEqual(emit.call_count, 2)
            emit.assert_called_with('network', {'status': 'offline'})
            clock.monotonic.return_value += 1
            events._flush()
            self.assertEqual(emit.call_count, 3)
            emit.assert_called_with('network', {'status': 'satisfied'})
            manager.network(1, connectivity=2)
            clock.monotonic.return_value += 1
            events._flush()
            emit.assert_called_with('network', {'status': 'captive_portal'})

    def test_two_services_must_both_return_before_recovery(self):
        bus = Bus()
        report = Mock()
        events = linux.LinuxEvents(report)
        for proxy in (bus.login, bus.network):
            proxy.connect('notify::g-name-owner', events._owner)
            events._owner(proxy)
        bus.login.change_owner(None)
        bus.network.change_owner(None)
        report.assert_called_with('network', {'status': 'requires_connection'})
        bus.network.change_owner(':1.21')
        events._flush(urgent=True)
        report.assert_called_with('network', {'status': 'requires_connection'})
        bus.login.change_owner(':1.22')
        events._flush(urgent=True)
        report.assert_called_with('network', {'status': 'satisfied'})

    def test_gio_unavailable_leaves_address_observer(self):
        network = Mock()
        observer = desktop.PlatformObserver(Mock(), Mock(), network, platform='linux', initial_network=())
        self.addCleanup(observer.stop)
        with patch.object(linux, '_bindings', side_effect=ImportError), \
                patch.object(desktop, 'network_fingerprint', return_value=('192.0.2.42',)):
            observer.start()
            observer._linux_events._thread.join(2)
            observer._poll()
        network.assert_called_once_with(previous=(), current=('192.0.2.42',), source='address')
