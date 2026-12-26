"""Browser target, its local proxy fixture and the unsigned AltStore package."""
import asyncio
import importlib.util
import plistlib
from pathlib import Path
import tempfile
import unittest
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[2]
IOS = ROOT / "native/ios-vpn"


def script(name):
    spec = importlib.util.spec_from_file_location(name, IOS / "scripts" / (name + ".py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class BrowserTests(unittest.TestCase):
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
                         "apps.json", "LC_CODE_SIGNATURE", "__entitlements"):
            self.assertIn(fragment, workflow)
        simulator = (IOS / "scripts/simulator.sh").read_text()
        self.assertIn("browser_probe.py", simulator)
        self.assertIn("WorkbenchBrowser.app", simulator)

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
