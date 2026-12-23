"""Preview delivery identifiers do not change the stable release policy."""
import unittest
from proxy_workbench.delivery import offline_delivery, update_preflight
from proxy_workbench.vpn.exits import VpnError


class DeliveryVersion(unittest.TestCase):
    def test_preview_identifiers_are_limited_to_offline_transfer(self):
        for suffix in ('b1', 'b2', 'a4', 'rc3'):
            v = '3.2.0' + suffix
            self.assertEqual(offline_delivery._validate_version(v), v)
            self.assertFalse(update_preflight.VERSION.fullmatch(v))
        for suffix in ('\n', 'beta', 'b01', 'rc', '-dev', 'b3+user', 'a1.2', '/file', 'b１２'):
            with self.assertRaises(VpnError):
                offline_delivery._validate_version('3.2.0' + suffix)
