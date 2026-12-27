"""The VPN setup port authenticates before reaching the operator's checked access."""

import base64
import os
import socket
import time
import unittest
from unittest.mock import patch

from proxy_workbench.proxies.own import check as personal_check, history as personal_history
from proxy_workbench.vpn import wake as vpn_wake
from tests.proxies.checks import test_personal_browser as browser
from tests.vpn import test_vpn_preview as fixture
from tests.vpn.test_vpn_two_hop185 import add


def basic(token, user="workbench"):
    return b"Basic " + base64.b64encode((user + ":" + token).encode("ascii"))


class Protected(unittest.TestCase):
    def setUp(self):
        fixture.DesktopPreview.setUp(self)
        self.client = fixture.DesktopPreview.start(self)
        self.upstream = self.enterContext(socket.socket())
        self.upstream.bind(("127.0.0.1", 0))
        self.upstream.listen()
        self.upstream.settimeout(3)
        self.enterContext(
            patch.object(personal_check, "resolve_address", return_value="127.0.0.1")
        )
        spec = "http://user:private-password@private.invalid:" + str(
            self.upstream.getsockname()[1]
        )
        ticket = self.desk.handle("preview", {"text": spec})["ticket"]
        (row,) = self.desk.handle(
            "import", {"ticket": ticket, "storage": "session", "provider": "Owner"}
        )["items"]
        stamp = time.time()
        conn = self.desk._db["session"]
        self.assertTrue(
            personal_history.record(
                conn,
                row["id"],
                row["revision"],
                "https://owner.invalid/a",
                "passed",
                10.0,
                stamp,
            )
        )
        conn.execute(
            "UPDATE personal SET checked_at=?,status='passed',latency_ms=10 WHERE id=?",
            (stamp, row["id"]),
        )
        self.access = {k: row[k] for k in ("id", "storage", "revision")}
        self.start = {
            "action": "private-port-open",
            "confirm": True,
            "confirm_port": True,
            "selection": [self.access],
        }

    def send(self, body, expected=200):
        response = self.client.post(fixture.URL, json=body)
        self.assertEqual(response.status_code, expected, response.json().get("code"))
        self.assertNotIn("private-password", response.text)
        self.assertNotIn("private.invalid", response.text)
        self.assertIn("no-store", response.headers["Cache-Control"])
        return response.json()

    def connect(self, info):
        return self.enterContext(
            socket.create_connection(("127.0.0.1", info["port"]), timeout=3)
        )

    def stop(self, info, expected=200):
        return self.send(
            {
                "action": "private-port-close",
                "binding": info["binding"],
                "confirm": True,
            },
            expected,
        )

    def test_password_returned_once_rotated_and_rejected_after_stop(self):
        previous = None
        for _ in range(2):
            info = self.send(self.start)
            self.assertRegex(info["password"], r"^[A-Za-z0-9_-]{32}$")
            self.assertNotEqual(info["password"], self.server.app.token)
            self.assertEqual(self.desk.listener.listen_host, "127.0.0.1")
            self.assertFalse(self.desk.listener.lan)
            self.assertEqual(
                self.send({"action": "status"})["private_port"],
                {"port": info["port"], "binding": info["binding"]},
            )
            self.assertNotIn(info["password"], str(self.desk.handle("list", {})))
            self.assertTrue(
                self.desk.handle("list", {})["listener"]["password_required"]
            )
            if previous:
                self.assertNotEqual(previous["password"], info["password"])
                self.stop(previous, 409)
            with self.connect(info) as s:
                s.sendall(b"GET /status HTTP/1.1\r\nHost: localhost\r\n\r\n")
                self.assertIn(b" 407 ", s.recv(2048))
            with self.connect(info) as s:
                s.sendall(
                    b"GET /metrics HTTP/1.1\r\nHost: localhost\r\nAuthorization: "
                    + basic(info["password"])
                    + b"\r\n\r\n"
                )
                self.assertIn(b" 200 ", s.recv(2048))
            if previous:
                with self.connect(info) as s:
                    s.sendall(
                        b"GET /status HTTP/1.1\r\nHost: localhost\r\nProxy-Authorization: "
                        + basic(previous["password"])
                        + b"\r\n\r\n"
                    )
                    self.assertIn(b" 407 ", s.recv(2048))
            self.assertEqual(self.stop(info), {"closed": True})
            with self.assertRaises(OSError):
                self.connect(info)
            previous = info

    def test_only_upstream_credentials_cross_the_tunnel(self):
        info = self.send(self.start)
        for auth in [b"", basic(info["password"], "wrong")]:
            c = self.connect(info)
            c.sendall(
                b"CONNECT site.invalid:443 HTTP/1.1\r\nHost: site.invalid:443\r\nProxy-Authorization: "
                + auth
                + b"\r\n\r\n"
            )
            self.assertIn(b" 407 ", c.recv(1024))
        c = self.connect(info)
        c.sendall(
            b"CONNECT site.invalid:443 HTTP/1.1\r\nHost: site.invalid:443\r\nProxy-Authorization: "
            + basic(info["password"])
            + b"\r\n\r\n"
        )
        p = self.enterContext(self.upstream.accept()[0])
        p.settimeout(2)
        wire = p.recv(4096)
        self.assertIn(basic("private-password", "user"), wire)
        self.assertNotIn(basic(info["password"]), wire)
        p.sendall(b"HTTP/1.1 200 OK\r\n\r\n")
        self.assertIn(b" 200 ", c.recv(1024))
        c.sendall(b"marker")
        self.assertEqual(p.recv(6), b"marker")
        self.stop(info)

    def test_socks_auth_and_sleep(self):
        info = self.send(self.start)
        c = self.connect(info)
        c.sendall(b"\x05\x01\x00")
        self.assertEqual(c.recv(2), b"\x05\xff")
        c = self.connect(info)
        c.sendall(b"\x05\x02\x00\x02")
        self.assertEqual(c.recv(2), b"\x05\x02")
        c.sendall(b"\x01\x09workbench\x20" + info["password"].encode())
        self.assertEqual(c.recv(2), b"\x01\x00")
        vpn_wake.interrupt(self.server.app, "sleep")
        self.assertIsNone(self.desk.listener)
        with self.assertRaises(OSError):
            self.connect(info)

    def test_invalid_confirmation_and_revision_never_open(self):
        for changed in [
            {"confirm": False},
            {"confirm_port": False},
            {"token": "chosen"},
            {"port": 12345},
            {"selection": [self.access | {"revision": 12}]},
        ]:
            self.send(self.start | changed, 400)
            self.assertIsNone(self.desk.listener)


@unittest.skipUnless(os.getenv("PROXY_WORKBENCH_TEST_CHROME") == "1", "Chrome opt-in")
class Browser(unittest.TestCase):
    def test_scope_and_forget_after_reload(self):
        from playwright.sync_api import expect

        browser.PersonalBrowser.setUp(self)
        add(
            self.server.app.personal,
            "Office",
            "93.184.216.34",
            password="private-password",
        )
        panel = self.page.locator("#vpn-preview")
        button = browser.PersonalBrowser.button
        button(panel, "VPN setup").click()
        panel.get_by_role("checkbox", name="Office").check()
        panel.get_by_label("I trust these personal proxies for this operation.").check()
        self.page.once("dialog", lambda dialog: dialog.accept())
        button(panel, "Open password-protected port").click()
        box = panel.locator("#vpn-local-port")
        button(box, "Show temporary password").click()
        secret = box.locator("code").nth(1).text_content()
        self.assertEqual(len(secret), 32)
        button(box, "Hide temporary password").click()
        self.assertNotIn(secret, box.inner_html())
        self.page.reload()
        button(panel, "VPN setup").click()
        expect(box).to_contain_text("To get a new password")
        self.assertNotIn(secret, self.page.content())
        button(box, "Close protected port").click()
        expect(box).to_be_empty()
        self.assertIsNone(self.server.app.personal.listener)
