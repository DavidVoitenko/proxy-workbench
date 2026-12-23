"""Portal recovery through Linux Desktop, simulated D-Bus and a metered local client."""
import json
from types import SimpleNamespace
from unittest.mock import patch

from proxy_workbench.desktop import host as desktop, linux_events as linux
from proxy_workbench.network.trusted import networks as tn
from proxy_workbench.network.trusted import networks_linux as reader
from tests.desktop.test_linux_events170 import variant
from tests.network.test_network_trust_panel162 import HOME, MAC
from tests.desktop.test_trust_resume185 import DesktopSignals
from tests.desktop import test_vpn_wake192 as wake


class LinuxPortalReturn(DesktopSignals):
    report = wake.NetworkManagerReturn.report
    rejected = wake.NetworkManagerReturn.rejected
    resumed = wake.NetworkManagerReturn.resumed

    def setUp(self):
        super().setUp()
        self.bus = wake.RecoveryBus()
        self.routes_mock = desktop.network_fingerprint
        self.enterContext(patch.object(linux, '_bindings', return_value=(self.bus.gio, self.bus.glib)))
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
        self.fields = dict(Connectivity=4, ConnectivityCheckEnabled=True,
                           PrimaryConnection=linux._ROOT + '/ActiveConnection/1',
                           Type='802-11-wireless', Devices=[linux._ROOT + '/Devices/3'],
                           ActiveConnection=linux._ROOT + '/ActiveConnection/1',
                           Default=True, Default6=True, Ip4Connectivity=4, Ip6Connectivity=4,
                           Mode=2, ActiveAccessPoint=linux._ROOT + '/AccessPoint/7',
                           Ssid=list(HOME.encode()), HwAddress=MAC)
        # Exercise the actual double-read adapter on every subsequent event.
        self.enterContext(patch.object(reader, 'sys', SimpleNamespace(platform='linux')))
        self.enterContext(patch.object(reader, 'os', SimpleNamespace(
            getuid=lambda: 1000, geteuid=lambda: 1000, getgid=lambda: 1000, getegid=lambda: 1000)))
        self.enterContext(patch.object(reader.nm, '_run', side_effect=self.busctl))
        tn.current_network.side_effect = reader.snapshot
        self.bus.gio.DBusCallFlags = SimpleNamespace(NO_AUTO_START=1)
        self.bus.glib.Variant = variant
        self.bus.network.set_cached_property = self.bus.network.properties.__setitem__
        self.bus.network.call = self.get_property
        self.bus.network.call_finish = lambda result: result
        self.calls = []
        self.pending = []

    def busctl(self, name, *args, **kwargs):
        self.assertEqual(name, 'busctl')
        if 'call' in args:
            value = 'a' * 32 if args[-1] == 'GetId' else ':1.11'
            return json.dumps(dict(type='s', data=[value]))
        self.assertIn('get-property', args)
        owner, _, interface, key = args[-4:]
        self.assertEqual(owner, ':1.11')
        value = (100 if interface == linux._DEVICE else 2) if key == 'State' else self.fields[key]
        signature = ('o' if key in ('ActiveConnection', 'ActiveAccessPoint', 'PrimaryConnection')
                     else 'ay' if key == 'Ssid' else 'ao' if key == 'Devices'
                     else {str: 's', int: 'u', bool: 'b'}[type(value)])
        return json.dumps(dict(type=signature, data=value))

    def get_property(self, method, params, flags, timeout, cancel, callback):
        service, key = params.unpack()
        self.calls.append((method, service, flags, key))
        value = variant(dict(Connectivity='u', ConnectivityCheckEnabled='b', PrimaryConnection='o')[key],
                        self.fields[key])
        reply = SimpleNamespace(get_child_value=lambda i: SimpleNamespace(get_variant=lambda: value))
        self.pending.append(lambda: callback(self.bus.network, reply))

    def recheck(self):
        # Advance only the observer's retry deadline, never the grant clock.
        self.bus.run(lambda: setattr(self.events, '_next_check', 0))
        self.bus.run(lambda: None)
        while self.pending:
            self.bus.run(self.pending.pop(0))
        self.bus.run(lambda: self.events._flush(urgent=True))

    def family(self, key, level):
        seq = self.panel.seen
        self.fields[key] = level

        def notify():
            params = variant('(sa{sv}as)', (linux._DEVICE, {key: level}, []))
            self.bus.callbacks[linux._DEVICE](self.bus, ':1.11', self.fields['Devices'][0],
                'org.freedesktop.DBus.Properties', 'PropertiesChanged', params)
            self.events._flush(urgent=True)

        self.bus.run(notify)
        self.wait_for(lambda: self.panel.seen > seq or self.panel.failed)

    def test_device_portal_and_return_with_unchanged_aggregate(self):
        used = sum(self.transfer())
        self.family('Ip6Connectivity', 2)
        self.rejected()
        self.assertEqual(self.action('status')['reason'], 'captive_portal')
        self.bus.run(lambda: self.bus.login.signal(True))
        self.bus.run(lambda: self.bus.login.signal(False))
        self.family('Ip4Connectivity', 4)
        self.rejected()
        self.fields['HwAddress'] = '02:00:5e:10:01:06'
        self.family('Ip6Connectivity', 4)
        self.rejected()
        self.fields['HwAddress'] = MAC
        self.family('Ip6Connectivity', 4)
        self.resumed()
        self.assertGreater(self.listener.info()['device_budget']['used_bytes'], used)

    def test_lost_full_notification_after_sleep_rechecks_route_policy_and_grant(self):
        left = self.restriction.remaining()
        self.fields['Connectivity'] = 2
        self.report(2)
        self.rejected()
        self.bus.run(lambda: self.bus.login.signal(True))
        self.fields['Connectivity'] = 4
        self.fields['ConnectivityCheckEnabled'] = False
        self.bus.run(lambda: self.bus.login.signal(False))
        self.recheck()
        self.rejected()
        self.fields['ConnectivityCheckEnabled'] = True
        self.routes_mock.return_value = ()
        self.recheck()
        self.assertEqual(self.panel.guard.state()['network_state'], 'offline')
        self.rejected()
        self.routes_mock.return_value = ('192.0.2.1',)
        self.observer._poll()
        self.resumed()
        self.assertLess(self.restriction.remaining(), left)
        self.assertEqual({call[:3] for call in self.calls},
                         {('org.freedesktop.DBus.Properties.Get', linux._NM, 1)})
        self.assertEqual({call[-1] for call in self.calls},
                         {'PrimaryConnection', 'ConnectivityCheckEnabled', 'Connectivity'})

    def test_stale_reply_and_manual_pause_cannot_be_bypassed(self):
        self.report(2)
        self.wait_for(lambda: bool(self.pending))
        for _ in range(2):
            self.bus.run(self.pending.pop(0))
        stale = self.pending.pop(0)
        self.report(3)
        self.bus.run(stale)
        self.assertEqual(self.panel.guard.state()['network_state'], 'network_limited')
        self.rejected()
        self.action('suspend-port', confirm=True, revocation=self.restriction.revocation)
        self.recheck()
        self.assertEqual(self.panel.guard.state()['network_state'], 'satisfied')
        self.rejected()
