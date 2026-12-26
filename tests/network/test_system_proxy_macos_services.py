"""Different network services before and after a crash. Only synthetic SC and networksetup."""
import unicodedata
from unittest.mock import patch

from proxy_workbench.network import system_proxy as sp
from tests.network.test_system_proxy_macos_setup import (
    BEFORE,
    OTHER,
    PORT,
    TARGET,
    Fixture,
    effective,
    owned,
)


class Services(Fixture):
    def setUp(self):
        super().setUp()
        self.start(BEFORE['on'])
        self.name = 'Сеть дома (Café 2)'
        self.api.names['service-a'] = self.name
        self.services[1] = self.name, 'en0'
        self.api.SCNetworkServiceGetInterface = lambda service: 'en0' if service == 'service-a' else 'bridge0'
        self.api.SCNetworkInterfaceGetBSDName = lambda interface: interface
        self.api.SCNetworkServiceCopy = lambda prefs, scope: scope

    def other_network(self):
        self.api.SCDynamicStoreCopyMultiple = lambda store, keys, patterns: {
            'v4': {'PrimaryService': 'service-z', 'PrimaryInterface': 'bridge0'}}
        self.api.SCDynamicStoreCopyProxies = lambda store: dict(OTHER, __SCOPED__={
            'bridge0': OTHER.copy(), 'en0': self.api.live.copy()})

    def restart(self):
        state = self.operations.read()
        with self.switch._guard():
            self.switch._save(self.switch._record(state, PORT))
        self.api.disk.update(TARGET)
        self.api.live = effective(self.api.disk)
        self.operations, self.switch = self.launch()

    def test_quit_after_switching_from_wifi_to_ethernet(self):
        self.run_switch(self.other_network)
        self.assertRestored(BEFORE['on'])
        self.assertEqual({command[1] for command in self.commands}, {self.name})

    def test_reboot_before_wifi_is_available(self):
        self.restart()
        self.api.connected = False
        plan = self.switch.inspect_recovery()
        self.assertEqual(plan.action, 'restore')
        self.assertEqual(self.commands, [])
        self.switch.recover(confirmed=True, reviewed=plan)
        self.assertRestored(BEFORE['on'])

    def test_crash_and_new_primary_uses_original_service_even_if_renamed(self):
        self.restart()
        self.other_network()
        self.name = 'Другая сеть 2'
        self.api.names['service-a'] = self.name
        self.services[1] = self.name, 'en0'
        with self.switch._guard():
            self.switch._restore(self.switch._load(), after_crash=True)
        self.assertRestored(BEFORE['on'])

    def test_conflict_on_original_device_left_alone(self):
        self.restart()
        self.other_network()
        self.api.live = OTHER
        with self.assertRaises(sp.ProxyError):
            self.switch.recover(confirmed=True)
        self.assertEqual(self.commands, [])
        self.assertTrue(self.switch.journal.exists())
        self.assertEqual(owned(self.api.disk), TARGET)

    def test_no_matching_service_or_reused_device(self):
        self.restart()
        self.other_network()
        for names in ({'service-z': self.name}, self.api.names):
            with patch.object(self.api, 'names', names), patch.object(
                    self.api, 'SCNetworkServiceGetInterface', return_value='bridge0'):
                with self.assertRaises(sp.ProxyError):
                    self.switch.recover(confirmed=True)
                self.assertEqual(self.commands, [])
                self.assertTrue(self.switch.journal.exists())

    def test_split_ipv4_and_ipv6_do_not_choose_a_service_to_activate(self):
        self.api.SCDynamicStoreCopyMultiple = lambda *args: {
            'v4': {'PrimaryService': 'service-z', 'PrimaryInterface': 'bridge0'},
            'v6': {'PrimaryService': 'service-a', 'PrimaryInterface': 'en0'}}
        with self.assertRaises(sp.ProxyError):
            self.run_switch()
        self.assertEqual(self.commands, [])

    def test_canonically_equivalent_name_on_shared_device_uses_tool_spelling(self):
        self.name = unicodedata.normalize('NFD', self.name)
        self.services[1] = self.name, 'en0'
        self.services.append(('Office', 'en0'))
        self.run_switch()
        self.assertRestored(BEFORE['on'])

    def test_ambiguous_normalized_name_or_malformed_list_never_writes(self):
        self.services.append((unicodedata.normalize('NFD', self.name), 'en1'))
        with self.assertRaises(sp.ProxyError):
            self.run_switch()
        self.assertEqual(self.commands, [])
        for bad in (b'\xff', b'x' * (2**20 + 1), b'(1) Wi-Fi\n(Hardware Port: Wifi, Device: en0)\n(2) broken\n'):
            with patch.object(self.operations.writer, '_start') as tool:
                tool.return_value.returncode, tool.return_value.stdout = 0, bad
                with self.assertRaises(sp.ProxyError):
                    self.operations.writer._find(('Wi-Fi',), 'en0')

    def test_device_now_named_for_another_service_prevents_every_write(self):
        self.services = [('Thunderbolt Bridge', 'en0')]
        with self.assertRaises(sp.ProxyError):
            self.operations.read()
        self.assertEqual(self.commands, [])

    def test_global_with_no_route_is_ignored_when_only_ipv4_is_available(self):
        self.api.SCDynamicStoreCopyMultiple = lambda *args: {
            'v4': {'PrimaryService': 'service-a', 'PrimaryInterface': 'en0'}, 'v6': {}}
        self.run_switch()
        self.assertRestored(BEFORE['on'])

    def test_original_disk_edit_survives_review_on_other_network(self):
        self.restart()
        self.other_network()
        plan = self.switch.inspect_recovery()
        self.api.disk.update(OTHER)
        self.api.live = effective(self.api.disk)
        with self.assertRaises(sp.ProxyError):
            self.switch.recover(confirmed=True, reviewed=plan)
        self.assertEqual(self.commands, [])
        self.assertTrue(self.switch.journal.exists())
