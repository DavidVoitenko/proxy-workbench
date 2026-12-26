"""Read-only preflight with fake adapters and route lookups."""
import json
import unittest
from dataclasses import replace
from unittest import mock

from proxy_workbench.network import system_proxy
from proxy_workbench.unblock.connection import elevated, elevated_windows
from proxy_workbench.unblock.service import truth
from tests.unblock.service import test_unblock_service as base


class Conflicts(base.Case):
    def setUp(self):
        super().setUp()
        self.tunnel = self.enterContext(mock.patch.object(elevated, 'tunnel_name', return_value=None, create=True))

    def test_proxy_is_never_touched_and_its_values_are_private(self):
        self.adapter.fields = {'HTTPEnable': 1, 'HTTPProxy': 'private.example', 'HTTPPort': 8123}
        result = self.ok('network.conflicts')
        self.assertEqual((result['code'], result['next']), ('other_proxy', 'proxy_settings'))
        self.assertNotIn('private.example', json.dumps(result))
        self.assertEqual(self.adapter.writes, [])
        self.adapter.fields['HTTPEnable'] = 0
        self.assertIsNone(self.ok('network.conflicts')['code'])

    def test_route_wins_and_proxy_is_also_reported(self):
        self.tunnel.return_value = 'WireGuard'
        self.adapter.fields = system_proxy.MacOS.target(9090)
        self.service.private.set(port=9090)
        result = self.ok('network.conflicts')
        self.assertEqual((result['code'], result['name'], result['next']), ('other_vpn', 'WireGuard', 'vpn_settings'))
        self.assertIs(result['proxy'], True)
        self.assertEqual(self.adapter.writes, [])

    def test_auto_proxy_and_unavailable_read(self):
        auto = replace(self.adapter.read(), pac=True)
        with mock.patch.object(self.adapter, 'read', return_value=auto):
            self.assertEqual(self.ok('network.conflicts')['code'], 'other_proxy')
        with mock.patch.object(self.adapter, 'read', side_effect=OSError('private.example')):
            result = self.ok('network.conflicts')
        self.assertEqual(result['code'], 'unknown')
        self.assertIsNone(result['proxy'])
        self.assertNotIn('private.example', json.dumps(result))

    def test_no_inspection_of_our_running_adapter(self):
        self.connect()
        self.assertEqual(self.act('network.conflicts')['code'], 'already_running')
        self.tunnel.assert_not_called()

    def test_only_the_current_switch_and_matching_values_prove_ownership(self):
        manager = self.service.manager
        self.adapter.fields = system_proxy.MacOS.target(9090)
        with mock.patch.object(manager, 'status', return_value={'state': 'active', 'port': 9090}):
            self.assertFalse(truth._foreign_proxy(manager))
            self.adapter.fields['HTTPSPort'] = 9091
            self.assertTrue(truth._foreign_proxy(manager))
        self.assertEqual(self.adapter.writes, [])


class Routes(unittest.TestCase):
    def test_windows_uses_the_active_route_without_reading_saved_proxy_values(self):
        from proxy_workbench.network import system_proxy_windows as desktop
        with mock.patch.object(truth.sys, 'platform', 'win32'), mock.patch.object(desktop, '_Native') as native:
            for flags, expected in ((1, False), (2, True), (5, True), (9, True), (16, None)):
                native.return_value.lan.return_value = flags, 'socks=private.test:1080'
                self.assertIs(truth._foreign_proxy(None), expected)
            manager = mock.Mock()
            manager.switch.operations = desktop.Operations()
            manager.status.return_value = {'state': 'active', 'port': 9090}
            native.return_value.lan.return_value = 2, system_proxy.Windows.target(9090)['ProxyServer']
            self.assertFalse(truth._foreign_proxy(manager))
            native.return_value.transaction.assert_not_called()

    def test_an_active_windows_proxy_need_not_be_one_the_switch_can_write(self):
        manager = mock.Mock()
        manager.switch.adapter = system_proxy.Windows
        manager.status.return_value = {'state': 'off'}
        read = manager.switch.operations.read
        for enabled in (1, 0):
            fields = {'ProxyEnable': enabled, 'ProxyServer': 'socks=private.test:1080'}
            read.return_value = system_proxy.Snapshot('scope', fields, False, False, False, False)
            self.assertIs(truth._foreign_proxy(manager), bool(enabled))
        manager.switch.operations.compare_exchange.assert_not_called()

    def test_gnome_proxy_is_seen_even_when_the_switch_could_not_restore_it(self):
        from proxy_workbench.network import system_proxy_gnome as desktop
        with mock.patch.object(truth.sys, 'platform', 'linux'), \
                mock.patch.object(desktop, '_desktop_scope'), \
                mock.patch.object(desktop.CommandOperations, '_environment', return_value=({}, 'scope')), \
                mock.patch.object(desktop, '_command') as read, \
                mock.patch.object(desktop, 'desktop_operations') as adapter:
            adapter.return_value.read.side_effect = system_proxy.ProxyError('unsupported_settings')
            for mode, expected in (("'manual'", True), ("'auto'", True), ("'none'", False), ("'bad'", None)):
                read.return_value = mode
                self.assertIs(truth._foreign_proxy(None), expected)
                read.assert_called_with('get', 'mode', env={})

    def test_windows_tunnel_detected_by_driver_name(self):
        api = mock.Mock()
        api.GetBestInterfaceEx.return_value = 0
        with mock.patch.object(elevated_windows, '_dll', return_value=api), \
                mock.patch.object(elevated_windows, '_card', return_value=(6, b'Wintun Userspace Tunnel')):
            self.assertEqual(elevated_windows.tunnel_name(), 'VPN')

    def test_wireguard_with_an_arbitrary_linux_interface_name(self):
        with mock.patch.object(elevated.sys, 'platform', 'linux'), \
                mock.patch.object(elevated, '_source', return_value='192.0.2.1'), \
                mock.patch.object(elevated, '_linux_link', return_value='private'), \
                mock.patch.object(elevated.Path, 'exists', return_value=False), \
                mock.patch.object(elevated.Path, 'read_text', return_value='DEVTYPE=wireguard\n'):
            self.assertEqual(elevated.tunnel_name(), 'WireGuard')

    def test_wireguard_on_the_windows_route_even_if_the_kind_is_generic(self):
        api = mock.Mock()
        api.GetBestInterfaceEx.return_value = 0
        with mock.patch.object(elevated_windows, '_dll', return_value=api), \
                mock.patch.object(elevated_windows, '_card', return_value=(6, b'WireGuard Tunnel private')):
            self.assertEqual(elevated_windows.tunnel_name(), 'WireGuard')

    def test_macos_reads_only_enable_flags_including_socks(self):
        from proxy_workbench.network import system_proxy_macos
        with mock.patch.object(truth.sys, 'platform', 'darwin'), \
                mock.patch.object(system_proxy_macos, '_session') as opened:
            native = opened.return_value.__enter__.return_value
            native._items.return_value = {'SOCKSEnable': 37, 'SOCKSProxy': 40}
            native._scalar.return_value = 1
            self.assertTrue(truth._foreign_proxy(None))
            native._scalar.assert_called_once_with(37)
            opened.return_value.__exit__.assert_called_once()

    def test_only_fixed_names_leave_the_route_reader(self):
        for link, label in [('utun7', 'VPN'), ('tun0', 'VPN'), ('wg4', 'WireGuard'),
                            ('WireGuard1', 'WireGuard'), ('tailscale0', 'Tailscale'),
                            ('utun_private', 'VPN'), ('en0', None)]:
            with self.subTest(link=link), mock.patch.object(elevated.sys, 'platform', 'darwin'), \
                    mock.patch.object(elevated.host, '_run', return_value=(0, f'  interface: {link}\n')):
                self.assertEqual(elevated.tunnel_name(), label)
                self.assertEqual(elevated.other_vpn(), bool(label))
