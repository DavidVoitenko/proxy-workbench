"""Private mobile return. Synthetic D-Bus and a real metered loopback port."""

import json
import shutil
import time
import unittest
from unittest.mock import patch

from proxy_workbench.network.trusted import networks_linux as linux
from proxy_workbench.vpn.exits import VpnError
from tests.support import web_support as web
from tests.vpn.sharing.test_network_trust_port164 import PortFixture
from tests.web.test_personal_ui import HARNESS


class Association(unittest.TestCase):
    def setUp(self):
        reader = self.reader = object.__new__(linux._Reader)
        reader.identity = linux.nm.Identity("a" * 32, ":1.23")
        reader.deadline = time.monotonic() + 8
        self.enterContext(
            patch.object(reader, "_identity", return_value=reader.identity)
        )
        self.enterContext(patch.object(linux.nm, "_bus", return_value=":1.24"))
        self.enterContext(patch.object(linux.nm, "_run", side_effect=self.route))
        self.fields = {
            "Connectivity": 4,
            "ConnectivityCheckEnabled": True,
            "PrimaryConnection": linux.nm._ROOT + "/ActiveConnection/1",
            "Type": "gsm",
            "Devices": [linux.nm._ROOT + "/Devices/3"],
            "Default": True,
            "Default6": False,
            "Ip4Connectivity": 4,
            "DeviceType": 8,
            "Uuid": "12345678-9abc-4def-8123-456789012345",
            "IpInterface": "wwan0",
            "Udi": "/org/freedesktop/ModemManager1/Modem/7",
            "DeviceId": "b" * 40,
            "DeviceIdentifier": "b" * 40,
            "OperatorCode": "00101",
            "RegistrationState": 1,
            "Apn": "lab.invalid",
            "Sid": 42,
            "Nid": 16,
            "Cdma1xRegistrationState": 2,
        }
        reader._get = self.property_value
        self.extra_route = False

    def route(self, tool, *args, **kwargs):
        self.assertEqual(tool, "ip")
        return json.dumps(
            [{"dst": "default", "dev": "wwan0"}]
            if "-4" in args
            else [{"dst": "default", "dev": "eth0"}]
            if self.extra_route
            else []
        )

    def property_value(self, path, interface, name, signature, *, owner=None):
        self.assertEqual(owner, ":1.24" if interface.startswith(linux._MM) else None)
        if name == "State":
            return 100 if interface == linux._DEVICE else 2
        if name == "ActiveConnection":
            return self.fields["PrimaryConnection"]
        return self.fields[name]

    def test_mobile_binding_tracks_the_network_and_profile_without_serializing_identifiers(
        self,
    ):
        row, first = self.reader.read()
        self.assertEqual(
            row,
            {
                "medium": "cellular",
                "name": None,
                "anchors": [],
                "captive": "no",
                "online": True,
            },
        )
        self.assertEqual(len(first), 32)
        self.fields["PrimaryConnection"] = linux.nm._ROOT + "/ActiveConnection/2"
        self.assertEqual(self.reader.read()[1], first)
        for key, value in [
            ("OperatorCode", "00102"),
            ("Apn", "other.invalid"),
            ("Uuid", "22345678-9abc-4def-8123-456789012345"),
        ]:
            with patch.dict(self.fields, {key: value}):
                self.assertNotEqual(self.reader.read()[1], first)
        self.fields["Type"] = "cdma"
        cdma = self.reader.read()[1]
        self.assertNotEqual(cdma, first)
        self.fields["Nid"] += 1
        self.assertNotEqual(self.reader.read()[1], cdma)

    def test_no_return_evidence_on_portals_or_ambiguous_connections(self):
        with patch.dict(self.fields, Ip4Connectivity=2):
            self.assertEqual(self.reader.read()[1], None)
        for change in (
            {"Devices": self.fields["Devices"] * 2},
            {"OperatorCode": ""},
            {"DeviceIdentifier": "c" * 40},
            {"Type": "cdma", "Sid": 99999},
            {"RegistrationState": 0},
            {"DeviceType": 1},
            {"Uuid": ""},
        ):
            with (
                patch.dict(self.fields, change),
                self.assertRaisesRegex(VpnError, "network_ambiguous"),
            ):
                self.reader.read()
        self.extra_route = True
        with self.assertRaisesRegex(VpnError, "network_ambiguous"):
            self.reader.read()


class MobilePort(PortFixture):
    def setUp(self):
        super().setUp()
        self.link = {"medium": "cellular", "name": None, "anchors": []}
        self.route = b"m" * 32
        self.initial = self.action("observe-live", confirm=True)
        self.number = self.desk.listener.port

    def approve(self, action, view, status=200):
        return self.action(
            action,
            confirm=True,
            revision=view["revision"],
            port=self.number,
            status=status,
        )

    def test_separate_consent_cannot_be_substituted_or_transferred(self):
        view = self.initial
        self.assertEqual(view["state"], "protect")
        self.assertFalse(view["can_trust"] or view["port"]["can_limit"])
        self.assertTrue(view["port"]["can_limit_mobile"])
        self.approve("resume-mobile", view, 409)
        self.action("limit-port", confirm=True, revision=view["revision"], status=409)
        self.action(
            "limit-mobile",
            confirm=False,
            revision=view["revision"],
            port=self.number,
            status=400,
        )
        guard = self.server.app.vpn_preview.delivery
        revision = guard.state()["revision"]
        self.route = b"n" * 32
        self.approve("limit-mobile", view, 409)
        self.assertNotEqual(guard.state()["revision"], revision)
        limited = self.approve("limit-mobile", self.action("status"))
        self.assertFalse(limited["port"]["auto"])
        self.action(
            "resume-port", confirm=True, revision=limited["revision"], status=409
        )
        mobile = self.link
        self.assertTrue(self.observe()["paused"])
        self.assertEqual(self.observe(**mobile)["remaining"], 0)

    def test_home_and_other_mobile_pause_the_port_until_a_fresh_return(self):
        limited = self.approve("limit-mobile", self.initial)
        view = self.approve("resume-mobile", limited)
        self.assertTrue(view["port"]["auto"])
        self.assertEqual(view["rules"], self.initial["rules"])
        self.transfer()
        mobile = self.link
        self.assertTrue(self.observe()["paused"])
        self.route = b"n" * 32
        self.assertTrue(self.observe(**mobile)["paused"])
        self.route = b"m" * 32
        self.assertTrue(self.observe(**mobile)["paused"])
        self.wait_for(lambda: not self.desk.listener.gateway.network_limit.paused)
        self.assertEqual(self.desk.listener.port, self.number)
        self.transfer()
        self.action("revoke-port", confirm=True, revocation=view["port"]["revocation"])
        self.assertEqual(self.observe(**mobile)["remaining"], 0)

    @unittest.skipUnless(shutil.which("node"), "node is required")
    def test_mobile_controls_bind_both_prompts_to_the_port(self):
        limited = self.approve("limit-mobile", self.initial)
        automatic = self.approve("resume-mobile", limited)
        script = (
            HARNESS
            + """
const t = key => key;
document.getElementById = id => id === 'vpn-preview' ? root : null;
root.after = element => { element.isConnected = true; root.append(element); };
"""
            + web.panel_script(web.APP_JS.with_name("network-trust.js"))
        )
        script += (
            "\nconst [initial, limited, automatic] = "
            + json.dumps([self.initial, limited, automatic])
            + ";\n"
            + """
(async () => {
  const panel = byTag('details')[0];
  answer(initial); panel.open = true; panel.events.toggle(); await tick();
  for (const [view, next, label, action] of [
      [initial, limited, 'mobileLimit', 'limit-mobile'], [limited, automatic, 'mobileResume', 'resume-mobile']]) {
    const n = calls.length;
    accepted = false;
    await click(uiLabel('trustPort.' + label));
    assert.equal(calls.length, n);
    accepted = true; answer(next);
    await click(uiLabel('trustPort.' + label));
    assert.deepEqual(calls[n][1], {action, confirm:true, revision:view.revision, port:view.port.number});
  }
})().catch(err=>{console.error(err); process.exitCode=1;});
"""
        )
        web.node_ok(script)
