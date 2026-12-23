"""Private handoff only. Never start the Apple daemon, create a TUN or change routes."""

import hashlib
import io
import json
import os
import plistlib
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

from proxy_workbench import __main__
from proxy_workbench.vpn import core as vpn_core, distribution as vpn_distribution
from proxy_workbench.vpn.macos import service as vpn_macos_service
from proxy_workbench.vpn.exits import Source, VpnError, parse_exit
from proxy_workbench.vpn.clients.profile_review import approved_default
from tests.proxies.checks import test_personal_browser as browser
from tests.vpn import test_vpn_preview as fixture
from tests.vpn.test_vpn_two_hop185 import add

SERVER, RESOLVER = "93.184.216.34", "93.184.216.35"
PASSWORD = "only-in-the-profile"
ARCHIVE = "PROXY_WORKBENCH_TEST_MIHOMO_ARCHIVE"


class ProfileApproval(unittest.TestCase):
    def setUp(self):
        fixture.DesktopPreview.setUp(self)
        self.client = fixture.DesktopPreview.start(self)
        self.account = add(self.desk, "Office", SERVER, password=PASSWORD)
        self.pin = self.enterContext(
            patch.object(
                vpn_distribution,
                "resolve_pinned",
                return_value=(Path("/local"), "a" * 64, "v1.19.35"),
            )
        )
        self.check = self.enterContext(
            patch.object(vpn_core.Mihomo, "check", return_value=vpn_core.CheckStatus.OK)
        )

    def api(self, body, expected=200):
        response = self.client.post(fixture.URL, json=body)
        self.assertEqual(response.status_code, expected, response.json().get("code"))
        if expected != 200 or body.get("step") != "save":
            for marker in (PASSWORD, SERVER, RESOLVER, "default.json", '"content"'):
                self.assertNotIn(marker, response.text)
        return response.json()

    def test_platform_cannot_change_after_approval(self):
        for mode in ("default", "split"):
            body = {
                "action": mode + "-tun-export",
                "selection": [self.account],
                "confirm": True,
                "target": "macos",
                "upstream_ip": RESOLVER,
                "step": "review",
            }
            consent = "confirm_default_route" if mode == "default" else "confirm_routes"
            if mode == "split":
                body.update(dns_ip="2001:db8::53", targets=["93.184.216.36"])
            for bad in ["utun9", "darwin", "", None, [], {}, True]:
                self.api(body | {"target": bad}, 400)
            review = self.api(body)
            save = body | {
                consent: True,
                "step": "save",
                "confirm_credentials": True,
                "token": review["token"],
            }
            self.api(save | {"target": "linux"}, 409)
            self.api(save, 409)
            save.update(token=self.api(body)["token"])
            result = self.api(save)
            self.assertEqual(self.check.call_args.kwargs["target"], "macos")
            self.assertEqual(result["filename"], f"macos-personal-{mode}-tun.yaml")
            doc = json.loads(result["content"])
            self.assertEqual(
                doc["tun"]["dns-mode"], "native" if mode == "default" else "disabled"
            )
            self.assertNotIn("device", doc["tun"])
            self.assertNotIn("external-controller", doc)
            self.assertEqual(doc["proxies"][0]["password"], PASSWORD)
            with self.assertRaises(VpnError):
                approved_default(result["content"].encode(), target="linux")
            if mode == "default":
                self.assertEqual(
                    approved_default(result["content"].encode(), target="macos")[1],
                    RESOLVER,
                )
            else:
                with self.assertRaises(VpnError):
                    approved_default(result["content"].encode(), target="macos")


class Handoff(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.source = self.home / "macos-personal-default-tun.yaml"
        self.target = self.home / "review"
        self.exits = [
            parse_exit(
                f"https://owner:{PASSWORD}@{SERVER}:8443", source=Source.OWNER_APPROVED
            )
        ]
        self.source.write_bytes(
            vpn_core.default_route_document(
                self.exits, RESOLVER, target="macos"
            ).to_bytes()
        )
        self.source.chmod(0o600)
        self.base = [
            "vpn-policy",
            "macos-service",
            "--data",
            str(self.home),
            "--profile",
            str(self.source),
            "--output",
            str(self.target),
            "--confirm-owner",
        ]

    def cli(self, *args, ok=True):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = __main__.main(self.base + list(args))
        self.assertEqual(code, 0 if ok else 2, err.getvalue())
        for marker in (PASSWORD, SERVER, RESOLVER, str(self.home)):
            self.assertNotIn(marker, out.getvalue() + err.getvalue())
        return json.loads(out.getvalue() if ok else err.getvalue())

    def test_launch_contract_never_uses_an_input_path_or_activates(self):
        doc = plistlib.loads(vpn_macos_service._launchd())
        self.assertFalse(doc["RunAtLoad"] or doc["KeepAlive"])
        self.assertEqual(
            doc["Program"], "/Library/PrivilegedHelperTools/ProxyWorkbench/vpn-helper"
        )
        self.assertEqual(doc["ProgramArguments"], [doc["Program"], "macos-service"])
        self.assertEqual(doc["Umask"], 0o077)
        self.assertEqual(doc["HardResourceLimits"]["Core"], 0)
        self.assertNotIn("Sockets", doc)
        self.assertNotIn("EnvironmentVariables", doc)

    @unittest.skipUnless(
        sys.platform == "darwin" and os.geteuid() != 0, "macOS local preflight"
    )
    def test_reject_changed_data_and_linux_file(self):
        with (
            patch.object(
                vpn_distribution,
                "resolve_pinned",
                return_value=(Path("/private/demo"), "1" * 64, "v1.19.35"),
            ),
            patch.object(
                vpn_core.Mihomo, "check", return_value=vpn_core.CheckStatus.OK
            ),
        ):
            review = self.cli()
            self.source.write_bytes(
                self.source.read_bytes().replace(PASSWORD.encode(), b"changed")
            )
            self.assertEqual(
                self.cli("--confirm", review["confirmation"], ok=False)["error"],
                "plan_changed",
            )
            self.source.write_bytes(
                vpn_core.default_route_document(self.exits, RESOLVER).to_bytes()
            )
            self.assertEqual(self.cli(ok=False)["error"], "invalid_default_tun")
            self.assertFalse(self.target.exists())

    @unittest.skipUnless(
        sys.platform == "darwin" and os.geteuid() != 0, "macOS local preflight"
    )
    def test_ipv6_check_requires_exact_file_and_explicit_consent(self):
        raw = vpn_core._default_bytes(
            self.exits, RESOLVER, target="macos", ipv6_tcp=True
        ).to_bytes()
        with (
            patch.object(
                vpn_distribution, "resolve_pinned",
                return_value=(Path("/private/demo"), "1" * 64, "v1.19.35"),
            ) as resolve,
            patch.object(vpn_core.Mihomo, "check", return_value=vpn_core.CheckStatus.OK) as check,
        ):
            flag = "--confirm-ipv6"
            self.assertEqual(self.cli(flag, ok=False)["error"], "invalid_default_tun")
            self.source.write_bytes(raw + b" ")
            self.assertEqual(self.cli(flag, ok=False)["error"], "invalid_default_tun")
            self.source.write_bytes(raw)
            self.assertEqual(self.cli(ok=False)["error"], "invalid_default_tun")
            resolve.assert_not_called()
            check.assert_not_called()
            review = self.cli(flag)
            self.assertEqual(review["profile_check"], "syntax_only")
            self.assertEqual(review["ipv6_tcp"], "via_approved_https")
            self.assertFalse(review["direct_ipv6"] or review["firewall_verified"])
            self.assertEqual(review["udp"], "blocked_except_intercepted_dns")
            self.assertIsNone(check.call_args.args[0][0].ipv6)
            self.assertEqual(check.call_args.kwargs, dict(
                target="macos", default_resolver=RESOLVER, ipv6_tcp=True, reviewed_default=raw,
            ))
            confirm = ["--confirm", review["confirmation"]]
            self.assertEqual(self.cli(*confirm, ok=False)["error"], "invalid_default_tun")
            check.return_value = vpn_core.CheckStatus.INVALID_CONFIG
            self.assertEqual(self.cli(flag, *confirm, ok=False)["error"], "invalid_config")
            check.return_value = vpn_core.CheckStatus.OK
            self.source.write_bytes(raw.replace(PASSWORD.encode(), b"changed"))
            self.assertEqual(self.cli(flag, *confirm, ok=False)["error"], "plan_changed")
            self.assertFalse(self.target.exists())

    @unittest.skipUnless(
        sys.platform == "darwin" and os.environ.get(ARCHIVE),
        "local Mac and pinned core",
    )
    def test_cli_with_installed_core_and_apple_plist_parser(self):
        self.check_installed_core()

    @unittest.skipUnless(
        sys.platform == "darwin" and os.environ.get(ARCHIVE),
        "local Mac and pinned core",
    )
    def test_ipv6_cli_with_installed_core_and_apple_plist_parser(self):
        self.source.write_bytes(vpn_core._default_bytes(
            self.exits, RESOLVER, target="macos", ipv6_tcp=True
        ).to_bytes())
        self.base.append("--confirm-ipv6")
        self.check_installed_core()

    def check_installed_core(self):
        vpn_distribution.install(self.home, archive=Path(os.environ[ARCHIVE]))
        review = self.cli()
        self.assertFalse(review["written"] or review["installed"] or review["started"])
        self.assertFalse(self.target.exists())
        result = self.cli("--confirm", review["confirmation"])
        self.assertTrue(result["written"])
        plist = self.target / (vpn_macos_service.LABEL + ".plist")
        self.assertEqual(
            {p.name for p in self.target.iterdir()}, {plist.name, "default.sha256"}
        )
        self.assertEqual(
            (self.target / "default.sha256").read_text(),
            hashlib.sha256(self.source.read_bytes()).hexdigest() + "\n",
        )
        subprocess.run(
            ["/usr/bin/plutil", "-lint", str(plist)],
            capture_output=True,
            timeout=5,
            check=True,
        )
        for path in self.target.iterdir():
            self.assertEqual(path.stat().st_mode & 0o077, 0)
            self.assertEqual(
                hashlib.sha256(path.read_bytes()).hexdigest(),
                result["sha256"][path.name],
            )
            self.assertNotIn(PASSWORD.encode(), path.read_bytes())
        self.assertEqual(
            self.cli("--confirm", review["confirmation"], ok=False)["error"],
            "output_exists",
        )


@unittest.skipUnless(
    os.getenv("PROXY_WORKBENCH_TEST_CHROME") == "1"
    and sys.platform == "darwin"
    and os.getenv(ARCHIVE),
    "Chrome and pinned macOS core",
)
class Browser(unittest.TestCase):
    def test_select_platform_and_download_after_new_consent(self):
        from playwright.sync_api import expect

        browser.PersonalBrowser.setUp(self)
        vpn_distribution.install(self.home, archive=Path(os.environ[ARCHIVE]))
        add(self.server.app.personal, "Office", SERVER, password=PASSWORD)
        panel = self.page.locator("#vpn-preview")
        button = browser.PersonalBrowser.button
        button(panel, "VPN setup").click()
        panel.get_by_role("checkbox", name="Office").check()
        area = panel.locator("#vpn-default-tun")
        area.locator("summary").click()
        area.get_by_role("textbox").fill(RESOLVER)
        trust = panel.get_by_label("I trust these personal proxies for this operation.")
        trust.check()
        area.get_by_role("combobox").select_option("macos")
        expect(trust).not_to_be_checked()
        expect(area).to_contain_text("native DNS")
        trust.check()
        dialogs = []

        def accept(dialog):
            dialogs.append(dialog.message)
            dialog.accept()

        self.page.on("dialog", accept)
        with self.page.expect_download(timeout=13000) as downloaded:
            button(area, "Check and save default route profile").click()
        self.assertIn("macOS profile", dialogs[0])
        self.assertIn("passwords", dialogs[1])
        self.assertEqual(
            downloaded.value.suggested_filename, "macos-personal-default-tun.yaml"
        )
        doc = json.loads(downloaded.value.path().read_bytes())
        self.assertNotIn("device", doc["tun"])
        self.assertEqual(doc["tun"]["dns-mode"], "native")
        self.assertFalse(
            self.server.client.post(fixture.URL, json={"action": "status"}).json()[
                "tunnel"
            ]
        )
