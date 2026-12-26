"""Project checks for the standalone iPhone and iPad app (`native/ios-vpn`)."""
from __future__ import annotations

import json
from pathlib import Path
import re
import subprocess
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
IOS_DIR = ROOT / "native" / "ios-vpn"
ANDROID_RES = ROOT / "native" / "android-vpn" / "res"
WORKFLOW = ROOT / ".github" / "workflows" / "ios-app.yml"
DOC_EN = ROOT / "docs" / "phone" / "ios-app.md"
DOC_RU = ROOT / "docs" / "phone" / "ios-app.ru.md"

EXPECTED_LOCALES = {
    "ar", "az", "bn", "de", "en", "es", "fa", "fr",
    "hi", "id", "it", "ja", "kk", "ko", "my", "pl",
    "pt", "ru", "tr", "uk", "ur", "uz", "vi", "zh-Hans",
}

STRINGS_KEY_RE = re.compile(r'^"([^"]+)"\s*=\s*"', re.MULTILINE)


class IosAppProjectTests(unittest.TestCase):
    def test_required_files_exist(self):
        required = [
            IOS_DIR / "LICENSE",
            IOS_DIR / "APP_STORE_EXCEPTION.md",
            IOS_DIR / "THIRD_PARTY_LICENSES.md",
            IOS_DIR / "deps.json",
            IOS_DIR / "README.md",
            IOS_DIR / "WorkbenchVPN.xcodeproj" / "project.pbxproj",
            IOS_DIR / "WorkbenchVPN.xcodeproj" / "xcshareddata" / "xcschemes" / "WorkbenchVPN.xcscheme",
            IOS_DIR / "TunnelExtension" / "PacketTunnelProvider.swift",
            IOS_DIR / "TunnelExtension" / "RealTunnelCore.swift",
            IOS_DIR / "Shared" / "Core.swift",
            IOS_DIR / "Shared" / "SignedListVerifier.swift",
            IOS_DIR / "scripts" / "build_cores.sh",
            IOS_DIR / "scripts" / "sync_l10n.py",
            IOS_DIR / "scripts" / "run_host_tests.sh",
            WORKFLOW,
            DOC_EN,
            DOC_RU,
        ]
        for path in required:
            self.assertTrue(path.is_file(), f"Missing required file: {path}")

    def test_license_and_app_store_exception(self):
        lic = (IOS_DIR / "LICENSE").read_text(encoding="utf-8")
        exc = (IOS_DIR / "APP_STORE_EXCEPTION.md").read_text(encoding="utf-8")
        self.assertIn("GNU GENERAL PUBLIC LICENSE", lic)
        self.assertIn("Version 3", lic)
        self.assertIn("Section 7", exc)
        self.assertIn("Apple App Store", exc)
        self.assertIn("GPL-3.0-only", exc)

    def test_pinned_dependencies_manifest(self):
        deps = json.loads((IOS_DIR / "deps.json").read_text(encoding="utf-8"))
        self.assertEqual(deps["schema"], 1)
        self.assertEqual(deps["libXray"]["license"], "MPL-2.0")
        self.assertEqual(deps["hevSocks5Tunnel"]["license"], "MIT")
        for key in ("libXray", "hevSocks5Tunnel"):
            item = deps[key]
            self.assertTrue(item["url"].startswith("https://"))
            self.assertRegex(item["commit"], r"^[0-9a-f]{40}$")
            self.assertRegex(item["sha256"], r"^[0-9a-f]{64}$")

    def test_xcode_project_uses_synchronized_folders_and_supports_ipad(self):
        pbxproj = (IOS_DIR / "WorkbenchVPN.xcodeproj" / "project.pbxproj").read_text(encoding="utf-8")
        self.assertIn("objectVersion = 77;", pbxproj)
        self.assertIn("PBXFileSystemSynchronizedRootGroup", pbxproj)
        self.assertIn('TARGETED_DEVICE_FAMILY = "1,2";', pbxproj)
        for target in ("WorkbenchVPN", "WorkbenchVPNTunnel", "WorkbenchVPNTests"):
            self.assertIn(f"name = {target};", pbxproj)
        # Ensure we didn't introduce xcodegen configuration files.
        self.assertFalse((IOS_DIR / "project.yml").exists())

    def test_all_24_localizations_complete_and_valid(self):
        res_dir = IOS_DIR / "Resources"
        found = {p.name.removesuffix(".lproj") for p in res_dir.glob("*.lproj") if p.is_dir()}
        self.assertEqual(found, EXPECTED_LOCALES)

        key_sets: dict[str, set[str]] = {}
        for locale in sorted(EXPECTED_LOCALES):
            strings_file = res_dir / f"{locale}.lproj" / "Localizable.strings"
            self.assertTrue(strings_file.is_file(), f"Missing {strings_file}")
            text = strings_file.read_text(encoding="utf-8")
            self.assertNotRegex(text, r"%\d+\$s", f"Unconverted Android placeholder in {locale}")
            key_sets[locale] = set(STRINGS_KEY_RE.findall(text))
            self.assertGreater(len(key_sets[locale]), 200)

        en_keys = key_sets["en"]
        for locale, keys in key_sets.items():
            self.assertEqual(keys, en_keys, f"Key mismatch in {locale}")

        if sys.platform == "darwin":
            files = [str(res_dir / f"{loc}.lproj" / "Localizable.strings") for loc in sorted(EXPECTED_LOCALES)]
            res = subprocess.run(["plutil", "-lint", *files], capture_output=True, text=True)
            self.assertEqual(res.returncode, 0, res.stdout + res.stderr)

    def test_signed_list_keys_and_fixture_match_project(self):
        signed_py = (ROOT / "proxy_workbench" / "unblock" / "nodes" / "signed_list.py").read_text(encoding="utf-8")
        swift_verifier = (IOS_DIR / "Shared" / "SignedListVerifier.swift").read_text(encoding="utf-8")
        py_keys = re.findall(r"[0-9a-f]{64}", signed_py)
        self.assertEqual(len(py_keys), 2)
        for key in py_keys:
            self.assertIn(key, swift_verifier)

        android_fixture = (ROOT / "native" / "android-vpn" / "engine" / "testdata" / "signed_list.txt").read_bytes()
        ios_fixture = (IOS_DIR / "Tests" / "Fixtures" / "signed_list.txt").read_bytes()
        self.assertEqual(ios_fixture, android_fixture)

    def test_workflow_structure_and_pins(self):
        text = WORKFLOW.read_text(encoding="utf-8")
        self.assertIn("permissions:\n  contents: read", text)
        self.assertIn("ci/iosapp", text)
        self.assertIn("pw-ios", text)
        self.assertIn("macos-15", text)
        self.assertIn("CODE_SIGNING_ALLOWED=NO", text)
        self.assertIn("WorkbenchVPN-unsigned.ipa", text)
        # Every external action uses a full 40-char commit SHA.
        for match in re.finditer(r"uses:\s+([^@\s]+)@(\S+)", text):
            ref = match.group(2)
            self.assertRegex(ref, r"^[0-9a-f]{40}$", f"Unpinned action: {match.group(0)}")

    def test_docs_frontmatter_links_and_style(self):
        en = DOC_EN.read_text(encoding="utf-8")
        ru = DOC_RU.read_text(encoding="utf-8")
        for label, text in (("en", en), ("ru", ru)):
            self.assertIn("entrance: open", text, label)
            self.assertIn("order: 43", text, label)
        self.assertIn("[Русский](ios-app.ru.md)", en)
        self.assertIn("[English](ios-app.md)", ru)
        self.assertIn("Telegram", en)
        self.assertIn("Telegram", ru)
        self.assertNotIn("—", ru, "Russian doc must not use em-dash inside sentences")


if __name__ == "__main__":
    unittest.main()
