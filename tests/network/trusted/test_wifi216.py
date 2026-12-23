"""Regression cases for NetworkManager SSID bytes, roaming and private labels."""
import json
import time
import unittest
from unittest.mock import patch

from proxy_workbench.network import trust_panel as network_trust_panel
from proxy_workbench.network.trusted import networks as tn, networks_linux as linux
from proxy_workbench.vpn.exits import VpnError


class WifiAssociation(unittest.TestCase):
    def read(self, octets, *, changed=False):
        root = linux.nm._ROOT
        ap = root + '/AccessPoint/7'
        device = root + '/Devices/3'
        replies = iter([
            (device, 'Mode', 'u', 2),
            (device, 'ActiveAccessPoint', 'o', ap),
            (ap, 'Ssid', 'ay', octets),
            (ap, 'HwAddress', 's', '02:00:00:00:01:00'),
            (device, 'ActiveAccessPoint', 'o', root + '/AccessPoint/9' if changed else ap),
        ])

        def busctl(tool, *args, **kwargs):
            path, key, signature, value = next(replies)
            self.assertEqual(tool, 'busctl')
            self.assertEqual((args[-3], args[-1]), (path, key))
            return json.dumps(dict(type=signature, data=value))

        reader = object.__new__(linux._Reader)
        reader.identity = linux.nm.Identity('a' * 32, ':1.23')
        reader.deadline = time.monotonic() + 8
        with patch.object(linux.nm, '_run', side_effect=busctl):
            _, name, anchor = reader._wifi(device)
        return tn.parse_event(dict(type='snapshot', seq=1, observed_at=time.time(), medium='wifi',
                                   name=name, anchors=[anchor], online=True, captive='no'))

    def test_one_byte_name_does_not_prevent_private_rule_creation(self):
        for name in ('e', 'R', '1'):
            with self.subTest(name=name):
                snapshot = self.read(list(name.encode()))
                self.assertEqual(snapshot.name, name)
                policy = tn.TrustPolicy.new()
                label = network_trust_panel._label(policy, snapshot)
                self.assertNotIn(name.casefold(), label.casefold())
                policy = policy.with_network(snapshot, label=label)
                self.assertEqual(policy.match(snapshot)[1], 'trusted_match')

    def test_exact_utf8_name_requires_the_approved_access_point(self):
        name = 'Кафе: тест'
        snapshot = self.read(list(name.encode()))
        self.assertEqual(snapshot.name, name)
        policy = tn.TrustPolicy.new().with_network(snapshot, label='Away')
        other = tn.parse_event(dict(type='snapshot', seq=2, observed_at=time.time(), medium='wifi',
                                    name=name, anchors=['02:00:00:00:03:00'], online=True, captive='no'))
        self.assertEqual(policy.match(other), (None, 'name_only_match'))
        self.assertEqual(policy.match(self.read(list((name + ' ').encode()))), (None, 'unknown_network'))

    def test_cached_properties_cannot_complete_a_read_after_roaming(self):
        with self.assertRaisesRegex(VpnError, 'network_ambiguous'):
            self.read(list(b'away'), changed=True)
