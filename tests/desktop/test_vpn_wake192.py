"""NetworkManager events to a live metered loopback port, without a panel poll."""
import socket
import threading
from unittest.mock import patch

from proxy_workbench.desktop import host as desktop, linux_events as linux
from tests.desktop.test_linux_events170 import Bus, variant
from tests.desktop.test_trust_resume185 import DesktopSignals
from tests.project.test_trust_selection169 import OTHER


class RecoveryBus(Bus):
    def __init__(self):
        super().__init__()
        self.callbacks = {}

    def signal_subscribe(self, sender, interface, signal, path, arg0, flags, callback):
        self.callbacks[arg0] = callback
        return arg0

    def signal_unsubscribe(self, token):
        del self.callbacks[token]

    def change(self, kind, key, *, sender=':1.11', invalidated=False):
        changed, missing = ({}, [key]) if invalidated else ({key: '/private-marker'}, [])
        params = variant('(sa{sv}as)', (kind, changed, missing))
        path = '/Devices/3' if kind == linux._WIRELESS else '/ActiveConnection/1'
        self.callbacks[kind](self, sender, linux._ROOT + path,
                             'org.freedesktop.DBus.Properties', 'PropertiesChanged', params)


class NetworkManagerReturn(DesktopSignals):
    def setUp(self):
        super().setUp()
        self.bus = RecoveryBus()
        self.routes_mock = desktop.network_fingerprint
        self.enterContext(patch.object(linux, '_bindings', return_value=(self.bus.gio, self.bus.glib)))
        # Only the test can advance the five-second address poll.
        with patch.object(desktop.PlatformObserver, '_loop', return_value=None):
            self.host.start_platform()
            self.observer = self.host.observer
            self.addCleanup(self.observer.stop)
            self.observer._thread.join(2)
        self.bus.run(lambda: None)
        self.events = self.observer._linux_events
        self.limit()
        self.listener = self.desk.listener
        self.restriction = self.listener.gateway.network_limit

    def report(self, level):
        def send():
            self.bus.network.network(1, level)
            self.events._flush(urgent=True)
        self.bus.run(send)

    def rejected(self):
        self.assertTrue(self.restriction.paused)
        self.assertFalse(self.restriction.allowed())
        with socket.create_connection(('127.0.0.1', self.listener.port), timeout=3) as client:
            self.assert_closed(client)

    def resumed(self):
        self.wait_for(lambda: not self.restriction.paused)
        self.assertIs(self.desk.listener, self.listener)
        self.transfer()

    def test_portal_release_uses_current_route_and_fresh_association(self):
        used = sum(self.transfer())
        self.report(2)
        self.rejected()
        self.assertEqual(self.panel.guard.state()['network_state'], 'captive_portal')
        # FULL can arrive after route loss and before the next address poll.
        self.routes_mock.return_value = ()
        self.report(4)
        self.assertFalse(self.panel.guard.state()['network_online'])
        self.rejected()
        self.report(0)
        self.routes_mock.return_value = ('192.0.2.1',)
        self.observer._poll()
        self.assertEqual(self.panel.guard.state()['network_state'], 'network_unsettled')
        self.rejected()
        self.report(3)
        self.rejected()
        self.link = OTHER
        seq = self.panel.seen
        self.report(4)
        self.wait_for(lambda: self.panel.seen > seq
                      and self.panel.observed_revision == self.panel.guard.state()['revision'])
        self.rejected()
        self.link = {}
        self.bus.run(lambda: self.bus.change(linux._WIRELESS, 'ActiveAccessPoint', invalidated=True))
        self.resumed()
        self.assertGreater(self.listener.info()['device_budget']['used_bytes'], used)

    def test_wake_and_cached_full_cannot_override_a_missing_route_or_disabled_checks(self):
        self.bus.run(lambda: self.bus.login.signal(True))
        self.routes_mock.return_value = ()
        self.bus.run(lambda: self.bus.login.signal(False))
        self.assertFalse(self.panel.guard.state()['network_online'])
        self.rejected()
        self.routes_mock.return_value = ('192.0.2.1',)
        self.bus.network.properties['ConnectivityCheckEnabled'] = variant('b', False)
        self.report(4)
        self.observer._poll()
        self.assertEqual(self.panel.guard.state()['network_state'], 'network_unsettled')
        self.rejected()
        self.bus.network.properties['ConnectivityCheckEnabled'] = variant('b', True)
        self.report(4)
        self.resumed()

    def test_roaming_and_route_changes_inside_a_burst_cancel_the_previous_read(self):
        revision = self.panel.guard.state()['revision']
        self.bus.run(lambda: self.bus.change(linux._WIRELESS, 'Bitrate'))
        self.bus.run(lambda: self.bus.change(linux._WIRELESS, 'ActiveAccessPoint', sender=':1.99'))
        self.assertEqual(self.panel.guard.state()['revision'], revision)
        self.link = OTHER
        self.bus.run(lambda: self.bus.change(linux._WIRELESS, 'ActiveAccessPoint'))
        self.rejected()
        self.link = {}

        def pending():
            self.events._next_report = float('inf')
            self.bus.change(linux._ACTIVE, 'Default6', invalidated=True)
        self.bus.run(pending)
        self.assertEqual(self.panel.guard.state()['network_state'], 'network_unsettled')
        self.rejected()
        self.routes_mock.side_effect = OSError('synthetic route failure')
        self.bus.run(lambda: self.events._flush(urgent=True))
        self.assertFalse(self.panel.guard.state()['network_online'])
        self.rejected()
        self.routes_mock.side_effect = None
        self.observer._poll()
        self.resumed()
        self.assertNotIn('private-marker', str(self.host.platform_state))

    def test_delayed_grant_check_cannot_release_a_new_pause_on_the_same_network(self):
        limit = self.restriction
        allowed, permits = limit.allowed, limit.permits
        pending, release, completed = threading.Event(), threading.Event(), threading.Event()
        results = []

        def hold_first_approval():
            ok = allowed()
            if ok and not pending.is_set():
                pending.set()
                return release.wait(5)
            return ok

        def record(**kwargs):
            result = permits(**kwargs)
            if kwargs.get('resume'):
                results.append(result)
                completed.set()
            return result

        with patch.object(limit, 'allowed', hold_first_approval), patch.object(limit, 'permits', record):
            try:
                self.report(2)
                self.report(4)
                self.assertTrue(pending.wait(4))
                self.report(2)
                seq = self.panel.seen
                self.report(4)
                self.wait_for(lambda: self.panel.seen > seq and allowed())
                self.assertTrue(limit.paused)
            finally:
                release.set()
            self.assertTrue(completed.wait(3))
            self.assertFalse(results[0])
        self.resumed()
