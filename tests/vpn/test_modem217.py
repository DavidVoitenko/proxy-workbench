"""Offline regression cases for the GSM control port and its PPP data path."""

import json
import unittest
from unittest.mock import patch

from proxy_workbench.network.trusted import networks_linux as linux
from proxy_workbench.vpn.exits import VpnError
from tests.network.trusted import test_mobilewan216 as mobile


class GsmPpp(unittest.TestCase):
    def setUp(self):
        # Reuse the property fixture. Only the data interface carries IP traffic.
        fixture = mobile.Association()
        self.addCleanup(fixture.doCleanups)
        fixture.setUp()
        self.reader = fixture.reader
        self.fields = fixture.fields
        self.fields.update(Interface="ttyACM0", IpInterface="ppp0")
        self.default = dict(dst="default", gateway="192.0.2.1", dev="ppp0", metric=700)
        self.routes = [self.default]
        self.enterContext(patch.object(linux.nm, "_run", side_effect=self.route))

    def route(self, tool, *args, **kwargs):
        self.assertEqual(tool, "ip")
        self.assertEqual(args[2:], ("route", "show", "default"))
        return json.dumps(self.routes if "-4" in args else [])

    def test_same_modem_and_apn_cannot_transfer_consent_to_another_profile(self):
        event, approved = self.reader.read()
        self.assertEqual(event["medium"], "cellular")
        self.assertIsNone(event["name"])
        self.assertEqual(len(approved), 32)
        with patch.dict(self.fields, Uuid="32345678-9abc-4def-8123-456789012345"):
            self.assertNotEqual(self.reader.read()[1], approved)
        self.fields["PrimaryConnection"] = linux.nm._ROOT + "/ActiveConnection/19"
        self.assertEqual(self.reader.read()[1], approved)

    def test_second_default_even_on_same_ppp_link_blocks_return(self):
        approved = self.reader.read()[1]
        self.routes.append(dict(self.default, metric=2800))
        with self.assertRaisesRegex(VpnError, "network_ambiguous"):
            self.reader.read()
        self.routes.pop()
        self.assertEqual(self.reader.read()[1], approved)
        self.default["dev"] = "ttyACM0"
        with self.assertRaisesRegex(VpnError, "network_ambiguous"):
            self.reader.read()
