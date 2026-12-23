"""Desktop UDP exports using an in-memory desk and synthetic SOCKS/echo transcripts."""

import asyncio
import base64
import json
import socket
import struct
import tempfile
import time
import unittest
from contextlib import closing
from dataclasses import replace
from itertools import cycle
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

from proxy_workbench.proxies.own import desk as personal, history as personal_history
from proxy_workbench.vpn.clients import devices as vpn_devices
from proxy_workbench.vpn import udp as vpn_udp
from proxy_workbench.vpn.personal import PersonalPool
from proxy_workbench.vpn.preview import Preview
from tests.support.offline_guard import offline_network

HOST = "peer.invalid"
ADDRESS = "192.0.2.6"
RELAY_PORT = 5101
TARGET = ("198.51.100.27", 9107)
SETTINGS = (TARGET, bytes(range(32)))
POLICY = {
    "schema": 1,
    "rules": [{"match": "voice.invalid", "action": "allow"}, {"match": "mute.invalid", "action": "block"}],
}


class MeasuredDevice(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.desk = self.enterContext(closing(personal.PersonalDesk(self.home, system_vault_factory=lambda: None)))
        self.now = time.time() + 1
        self.preview = self.enterContext(closing(Preview(self.desk, clock=lambda: self.now)))
        self.enterContext(
            patch.object(vpn_udp, "time", SimpleNamespace(time=time.time, monotonic=lambda: self.now))
        )
        self.settings = self.enterContext(patch.object(vpn_udp, "_settings", return_value=SETTINGS))
        self.selection = self.add(HOST)
        self.probe = {"action": "udp-probe", "confirm_probe": True, "selection": self.selection, "confirm": True}
        self.export = {
            "action": "udp-export",
            "selection": self.selection,
            "confirm": True,
            "format": "clash",
            "destination_policy": POLICY,
            "include_credentials": False,
            "confirm_credentials": False,
        }
        self.action = self.preview.action

    def add(self, host):
        plan = self.desk.handle("preview", {"text": f"socks5h://owner:dummy-password@{host}:1080"})
        rows = self.desk.handle("import", {"ticket": plan["ticket"], "storage": "session"})["items"]
        (item,) = (row for row in rows if row["proxy"] == f"socks5h://{host}:1080")
        selection = [{k: item[k] for k in ("id", "revision", "storage")}]
        self.record(selection)
        return selection

    def record(self, selection):
        conn = self.desk._db["session"]
        (row,) = selection
        self.assertTrue(
            personal_history.record(
                conn, row["id"], row["revision"], "https://owner.invalid/", "passed", 15.0, self.now
            )
        )
        conn.execute("UPDATE personal SET checked_at=?,status='passed' WHERE id=?", (self.now, row["id"]))

    def refused(self, body, *codes):
        with self.assertRaises(personal.PersonalError) as caught:
            self.action(body)
        self.assertIn(caught.exception.code, codes)

    def transcript(self, *, status=0, relay=ADDRESS, corrupt=False):
        # Exercise the actual exchange, including the authenticated reply. No real DNS or sockets.
        reader, writer = MagicMock(), MagicMock()
        reader.at_eof.return_value = False
        reader.readexactly = AsyncMock(
            side_effect=cycle(
                [
                    b"\x05\x02",
                    b"\x01\x00",
                    bytes([5, status, 0, 1]),
                    struct.pack("!4sH", socket.inet_aton(relay), RELAY_PORT),
                ]
            )
        )
        writer.drain = AsyncMock()
        writer.get_extra_info.return_value = (ADDRESS, 1080)
        client = MagicMock()
        client.__enter__.return_value = client
        client.send.side_effect = len

        async def receive(sock, limit):
            (request,) = sock.send.call_args.args
            packet = vpn_udp._reply(request[10:], SETTINGS[1], time.time())
            return request if corrupt else request[:10] + packet

        self.lookup = self.enterContext(
            patch.object(vpn_udp.personal_check, "resolve_address", return_value=ADDRESS)
        )
        self.tcp = self.enterContext(patch.object(asyncio, "open_connection", return_value=(reader, writer)))
        self.enterContext(patch.object(vpn_udp, "socket", SimpleNamespace(**vars(socket))))
        vpn_udp.socket.socket = MagicMock(return_value=client)
        loop = SimpleNamespace(sock_recv=receive)
        self.enterContext(patch.object(vpn_udp, "asyncio", SimpleNamespace(**vars(asyncio))))
        vpn_udp.asyncio.get_running_loop = lambda: loop
        return client

    def test_pins_only_the_separate_exports_and_preserves_route_rejections(self):
        client = self.transcript()
        result = self.action(self.probe)
        self.assertEqual(result["result"], "passed")
        client.connect.assert_called_once_with((ADDRESS, RELAY_PORT))
        client.send.assert_called_once()
        self.assertEqual(
            client.send.call_args.args[0][:10],
            b"\0\0\0\1" + struct.pack("!4sH", socket.inet_aton(TARGET[0]), TARGET[1]),
        )
        self.tcp.assert_awaited_once_with(ADDRESS, 1080, family=socket.AF_INET, limit=1024)
        self.lookup.side_effect = AssertionError("export must not refresh DNS")
        status = self.action({"action": "status"})
        self.assertEqual(status["candidates"][0]["udp_measured"], result)
        report = self.action(
            {
                "action": "formats",
                "selection": self.selection,
                "confirm": True,
                "include_credentials": False,
                "confirm_credentials": False,
            }
        )
        self.assertEqual(report["transport"]["udp_checks"], ["passed"])
        self.assertEqual(report["transport"]["proxy_hostnames"], [0])
        for private in (HOST, ADDRESS, TARGET[0], "dummy-password", SETTINGS[1].hex()):
            self.assertNotIn(private, json.dumps([result, status, report]))

        saved = self.action(self.export)
        self.assertEqual(saved["filename"], "udp-only.yaml")
        doc = json.loads(saved["content"])
        (proxy,) = doc["proxies"]
        self.assertEqual(
            proxy, {"name": proxy["name"], "type": "socks5", "server": ADDRESS, "port": 1080, "udp": True}
        )
        self.assertEqual(doc["proxy-groups"], [{"name": "Personal", "type": "select", "proxies": [proxy["name"]]}])
        self.assertEqual(
            doc["rules"],
            [
                "NETWORK,TCP,REJECT",
                "IP-CIDR6,::/0,REJECT,no-resolve",
                "AND,((NETWORK,UDP),(DOMAIN,voice.invalid)),Personal",
                "DOMAIN,mute.invalid,REJECT",
                "MATCH,REJECT",
            ],
        )
        self.assertNotIn("DIRECT", saved["content"])
        self.assertNotIn(TARGET[0], saved["content"])
        ordinary = json.loads(self.action(dict(self.export, action="export"))["content"])
        self.assertEqual(ordinary["proxies"][0]["server"], HOST)
        self.assertIs(ordinary["proxies"][0]["udp"], False)
        links = dict(self.export, format="links", include_credentials=True, confirm_credentials=True)
        del links["destination_policy"]
        self.assertEqual(self.action(links)["content"], f"socks5h://owner:dummy-password@{ADDRESS}:1080\n")
        self.lookup.assert_awaited_once()

    def test_manual_note_confirmation_and_failed_probe_cannot_grant_access(self):
        client = self.transcript(status=7)
        self.refused(dict(self.probe, confirm_probe=1), "confirmation_required")
        self.tcp.assert_not_called()
        common = {"selection": self.selection, "confirm": True}
        note = json.loads(self.action(dict(common, action="udp-template"))["content"])
        note.update(result="passed", measured_at=int(self.now))
        upload = dict(
            common,
            action="udp-import",
            confirm_measurement=True,
            document=base64.b64encode(json.dumps(note).encode()).decode(),
        )
        self.assertEqual(self.action(upload)["source"], "owner")
        self.refused(upload, "invalid_evidence")
        self.refused(self.export, "udp_unavailable")
        resolve = PersonalPool.resolve
        with patch.object(
            PersonalPool, "resolve", lambda pool: [item.confirmed(udp=True) for item in resolve(pool)]
        ):
            self.refused(self.export, "udp_unavailable")
        self.assertEqual(self.action(self.probe)["result"], "failed")
        self.refused(self.export, "udp_unavailable")
        client.send.assert_not_called()

    def test_unrelated_relay_never_gets_a_datagram(self):
        client = self.transcript(relay="192.0.2.8")
        self.refused(self.probe, "udp_unavailable")
        client.connect.assert_not_called()
        client.send.assert_not_called()
        self.refused(self.export, "udp_unavailable")

    def test_same_address_as_the_echo_service_is_rejected_before_connection(self):
        client = self.transcript()
        self.lookup.return_value = TARGET[0]
        self.refused(self.probe, "udp_unavailable")
        self.tcp.assert_not_called()
        client.connect.assert_not_called()
        client.send.assert_not_called()

    def test_reflected_request_is_not_a_response(self):
        client = self.transcript(corrupt=True)
        self.refused(self.probe, "udp_unavailable")
        client.send.assert_called_once()
        self.refused(self.export, "udp_unavailable")

    def test_group_consent_and_destination_limits(self):
        self.transcript()
        self.action(self.probe)
        self.refused(dict(self.export, confirm=1), "confirmation_required")
        self.refused(dict(self.export, include_credentials=True), "confirmation_required")
        self.refused(dict(self.export, destination_policy=None), "invalid_policy")
        self.refused(dict(self.export, destination_policy={"schema": 1, "rules": []}), "invalid_policy")
        other = self.add("second.invalid")
        self.refused(dict(self.export, selection=self.selection + other), "udp_unavailable")
        self.refused(dict(self.probe, selection=self.selection + other), "invalid_selection")
        self.tcp.assert_awaited_once()

    def test_two_names_for_the_same_measured_account_refuse_the_whole_profile(self):
        self.transcript()
        self.action(self.probe)
        other = self.add("second.invalid")
        self.now += 4
        self.action(dict(self.probe, selection=other))
        self.refused(dict(self.export, selection=self.selection + other), "duplicate_exit")

    def test_interruption_forgets_the_probe_even_after_new_consent(self):
        self.transcript()
        self.action(self.probe)
        self.preview.delivery.interrupt("network", self.preview.close)
        self.refused(self.export, "preview_expired")
        revision = self.action({"action": "status"})["delivery"]["revision"]
        self.refused(dict(self.export, delivery_revision=revision), "udp_unavailable")

    def test_freshness_checked_again_after_render(self):
        self.transcript()
        expires = self.action(self.probe)["expires_at"]
        render = vpn_devices.render_udp_selection

        def late(*args, **kwargs):
            result = render(*args, **kwargs)
            self.now = expires
            return result

        with patch.object(vpn_devices, "render_udp_selection", late):
            self.refused(self.export, "approval_expired", "udp_unavailable")

    def test_new_saved_check_discards_pass(self):
        self.transcript()
        self.action(self.probe)
        self.now += 3
        self.record(self.selection)
        self.refused(self.export, "udp_unavailable")

    def test_rotation_discards_pass(self):
        self.transcript()
        self.action(self.probe)
        self.desk.handle("rotate", {"ids": [self.selection[0]["id"]], "password": "replacement"})
        self.refused(self.export, "invalid_selection")
        self.selection[0]["revision"] += 1
        self.now += 2
        self.record(self.selection)
        self.refused(self.export, "udp_unavailable")

    def test_same_revision_credential_change_discards_pass(self):
        self.transcript()
        self.action(self.probe)
        vault = self.desk._session
        (ref,) = vault.refs()
        changed = replace(vault.get(ref), password="replacement")
        with patch.object(vault, "get", return_value=changed):
            self.refused(self.export, "udp_unavailable")
        self.refused(self.export, "udp_unavailable")

    def test_echo_change_discards_pass(self):
        self.transcript()
        self.action(self.probe)
        self.settings.return_value = (TARGET, bytes(reversed(range(32))))
        self.refused(self.export, "udp_unavailable")
        self.settings.return_value = SETTINGS
        self.refused(self.export, "udp_unavailable")

    def test_blocked_measured_path_expires_even_when_original_hostname_is_allowed(self):
        self.transcript()
        denylist = self.home / "denylist.txt"
        for rule in (ADDRESS, f"socks5h://{ADDRESS}:{RELAY_PORT}", TARGET[0]):
            with self.subTest(rule=rule):
                self.now += 4
                self.action(self.probe)
                denylist.write_text(rule, encoding="utf-8")
                self.refused(self.export, "udp_unavailable")
                self.assertNotIn("udp_measured", self.action({"action": "status"})["candidates"][0])
                denylist.write_text("", encoding="utf-8")
                self.refused(self.export, "udp_unavailable")
