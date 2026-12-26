"""Browser target, its local proxy fixture and the unsigned AltStore package."""
import asyncio
import importlib.util
import json
import plistlib
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[2]
IOS = ROOT / "native/ios-vpn"


def script(name):
    spec = importlib.util.spec_from_file_location(name, IOS / "scripts" / (name + ".py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class BrowserTests(unittest.TestCase):
    def test_browser_icon_has_a_universal_source(self):
        folder = IOS / "Resources/Assets.xcassets/AppIcon.appiconset"
        image, = json.loads((folder / "Contents.json").read_text())["images"]
        self.assertEqual(image["idiom"], "universal")
        png = (folder / image["filename"]).read_bytes()
        self.assertEqual(png[:8], b"\x89PNG\r\n\x1a\n")
        self.assertEqual(int.from_bytes(png[16:20], "big"), 1024)
        self.assertEqual(int.from_bytes(png[20:24], "big"), 1024)
        self.assertEqual(png[25], 2, "RGB app icon without an alpha channel")

    def test_browser_pause_does_not_offer_direct_access(self):
        home = (IOS / "App/HomeView.swift").read_text()
        prompt = home.split("private var pauseMessage: String {", 1)[1].split("#else", 1)[0]
        self.assertIn("browser_wait", prompt)
        self.assertNotIn("quick_pause_hide_ask", prompt)

    def test_target_without_special_entitlements(self):
        project = (IOS / "WorkbenchVPN.xcodeproj/project.pbxproj").read_text()
        target = project.split("T00000000000000000000005 /* WorkbenchBrowser */ = {")[1].split("productType")[0]
        self.assertIn("/* Browser */", target)
        self.assertNotIn("TunnelExtension", target)
        self.assertNotIn("Embed App Extensions", target)
        configs = project.split("CF0000000000000000000011 /* Debug */ = {")[1].split("/* End XCBuildConfiguration")[0]
        self.assertEqual(configs.count("IPHONEOS_DEPLOYMENT_TARGET = 17.0"), 2)
        self.assertNotIn("CODE_SIGN_ENTITLEMENTS", configs)
        self.assertNotIn("HevSocks5Tunnel", configs)
        self.assertEqual(configs.count("-framework LibXray"), 2)
        info = plistlib.loads((IOS / "Config/Browser.plist").read_bytes())
        self.assertNotIn("NSExtension", info)
        self.assertNotIn("UIBackgroundModes", info)
        self.assertEqual(len(info["CFBundleLocalizations"]), 24)

    def test_all_locales_and_workflow(self):
        for path in (IOS / "Resources").glob("*.lproj/Localizable.strings"):
            text = path.read_text()
            for key in ("browser_scope", "browser_profile", "browser_wait", "browser_country", "ads_title",
                        "browser_private", "browser_address", "browser_tabs", "browser_catalog"):
                self.assertIn(f'"{key}" = "', text, path)
        workflow = (ROOT / ".github/workflows/ios-app.yml").read_text()
        for fragment in ("-scheme WorkbenchBrowser", "browser_source.py", "WorkbenchBrowser-unsigned.ipa",
                         "browser_host.py --core", "PW_BROWSER_HOST_TEST=1",
                         "apps.json", "LC_CODE_SIGNATURE", "__entitlements"):
            self.assertIn(fragment, workflow)
        simulator = (IOS / "scripts/simulator.sh").read_text()
        self.assertIn("browser_probe.py", simulator)
        self.assertIn("WorkbenchBrowser.app", simulator)

    def test_system_qr_prompt_uses_the_android_translations(self):
        sync = script("sync_l10n")
        for directory, locale in sync.LOCALE_MAP.items():
            with self.subTest(locale=locale):
                translations = sync.load_locale_strings(sync.ANDROID_RES / directory)
                camera = translations["scan_hint"] + " " + translations["scan_permission"]
                path = IOS / "Resources" / (locale + ".lproj") / "InfoPlist.strings"
                self.assertIn(f'"NSCameraUsageDescription" = "{sync.escape_apple_strings(camera)}";',
                              path.read_text())

    def test_unsigned_ipa_source_rejects_extension_or_signature(self):
        source = script("browser_source")
        info = plistlib.loads((IOS / "Config/Browser.plist").read_bytes())
        info.update(CFBundleIdentifier=source.BUNDLE, CFBundleExecutable="WorkbenchBrowser",
                    CFBundleVersion="2", CFBundleShortVersionString="1.0", MinimumOSVersion="17.0")
        with tempfile.TemporaryDirectory() as work:
            path = Path(work) / "WorkbenchBrowser-unsigned.ipa"
            root = "Payload/WorkbenchBrowser.app/"
            for extra in ("", "PlugIns/a.appex/a", "_CodeSignature/CodeResources", "app.entitlements",
                          "embedded.mobileprovision"):
                with ZipFile(path, "w") as archive:
                    archive.writestr(root + "Info.plist", plistlib.dumps(info))
                    archive.writestr(root + "WorkbenchBrowser", b"fixture")
                    if extra:
                        archive.writestr(root + extra, b"")
                if extra:
                    with self.assertRaises(ValueError):
                        source.source(path)
                    continue
                app = source.source(path)["apps"][0]
                self.assertEqual(app["appPermissions"]["entitlements"], [])
                self.assertEqual(app["bundleIdentifier"], source.BUNDLE)
                version = app["versions"][0]
                self.assertEqual(version["size"], path.stat().st_size)
                self.assertEqual(version["version"], "1.0")
                self.assertTrue(version["downloadURL"].endswith("/" + path.name))
                self.assertEqual(app["appPermissions"]["privacy"],
                                 {"NSCameraUsageDescription": info["NSCameraUsageDescription"]})

            for change in ({"NSExtension": {}}, {"CFBundleVersion": [2]}, {"NSCameraUsageDescription": True}):
                with ZipFile(path, "w") as archive:
                    archive.writestr(root + "Info.plist", plistlib.dumps(info | change))
                    archive.writestr(root + "WorkbenchBrowser", b"fixture")
                with self.assertRaises(ValueError):
                    source.source(path)

    def test_both_guides_match_the_altstore_source(self):
        source = script("browser_source")
        for suffix in (".md", ".ru.md"):
            guide = (ROOT / "docs/phone" / ("ios-browser" + suffix)).read_text()
            for part in ("order: 44", "entrance: open", "https://proxyworkbench.com/iphone.html",
                         "WorkbenchBrowser-unsigned.ipa", source.BASE + "apps.json", "AltServer",
                         "Sideloadly", "Apple ID", "WebRTC", "DNS", "Telegram"):
                self.assertIn(part, guide)

    def test_socks_fixture_requires_credentials_and_domain_names(self):
        probe = script("browser_probe")

        class Capture(bytearray):
            async def drain(self):
                pass

            def write(self, data):
                self.extend(data)

            def close(self):
                pass

            async def wait_closed(self):
                pass

        async def exchange(data):
            reader = asyncio.StreamReader()
            reader.feed_data(data)
            reader.feed_eof()
            writer = Capture()
            visited = set()
            await probe.serve(reader, writer, visited)
            return visited, writer

        prefix = bytes([5, 1, 2, 1, 36]) + bytes(36) + bytes([36]) + bytes(36)
        with self.assertRaises(ValueError):
            asyncio.run(exchange(bytes([5, 1, 0])))
        with self.assertRaises(ValueError):
            asyncio.run(exchange(prefix + bytes([5, 1, 0, 1])))
        host = b"probe.invalid"
        visited, result = asyncio.run(exchange(
            prefix + bytes([5, 1, 0, 3, len(host)]) + host + bytes([0, 80]) + b"GET / HTTP/1.1\r\n\r\n"))
        self.assertEqual(visited, {"probe.invalid"})
        self.assertIn(probe.PAGE, result)

    def test_core_warnings_never_count_as_a_success_signal(self):
        with patch.dict("sys.modules", browser_probe=script("browser_probe")):
            host = script("browser_host")

        async def check(lines):
            reader = asyncio.StreamReader()
            reader.feed_data(lines)
            reader.feed_eof()
            await host.expect_signal(reader, b"loaded\n")

        warning = b"2026/12/26 [Warning] common/errors: deprecated outbound\n"
        asyncio.run(check(warning + b"loaded\n"))
        for data in (warning, warning + b"blocked\n", b"failure\nloaded\n", warning * 32 + b"loaded\n"):
            with self.assertRaises(RuntimeError):
                asyncio.run(check(data))

    def test_direct_trap_is_reachable_and_counts_a_real_request(self):
        probe = script("browser_probe")

        async def check():
            trap = probe.DirectTrap()
            async with await asyncio.start_server(trap, "127.0.0.1", 0) as server:
                self.assertEqual(trap.connections, 0)
                reader, writer = await asyncio.open_connection("127.0.0.1", server.sockets[0].getsockname()[1])
                try:
                    writer.write(b"GET /direct HTTP/1.1\r\nHost: 127.0.0.1\r\n\r\n")
                    await writer.drain()
                    reply = await asyncio.wait_for(reader.read(), timeout=10)
                    self.assertTrue(reply.startswith(b"HTTP/1.1 200 OK"))
                    self.assertTrue(reply.endswith(b"\r\n\r\ndirect"))
                    self.assertEqual(trap.connections, 1)
                finally:
                    writer.close()
                    await writer.wait_closed()

        asyncio.run(check())
