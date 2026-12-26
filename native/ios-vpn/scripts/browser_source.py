#!/usr/bin/env python3
"""Check the unsigned browser artifact and derive AltStore metadata from the IPA."""
import datetime
import json
from pathlib import Path
import plistlib
import sys
import zipfile

BUNDLE = "org.proxyworkbench.browser"
BASE = "https://github.com/DavidVoitenko/proxy-workbench/releases/latest/download/"
ICON = "https://proxyworkbench.com/assets/icon-512.png"


def source(ipa: Path) -> dict:
    with zipfile.ZipFile(ipa) as archive:
        root = "Payload/WorkbenchBrowser.app/"
        info = archive.getinfo(root + "Info.plist")
        if info.file_size > 65536 or len(archive.filelist) > 4096:
            raise ValueError("Unexpected IPA structure")
        if any(not entry.filename.startswith(root) and entry.filename != "Payload/"
               or any(part in entry.filename.split("/") for part in ("..", "PlugIns", "_CodeSignature"))
               or entry.filename.endswith((".appex", ".entitlements", ".mobileprovision"))
               for entry in archive.filelist):
            raise ValueError("Unexpected extension, signing material or payload")
        app = plistlib.loads(archive.read(info))
        if (app.get("CFBundleIdentifier") != BUNDLE or app.get("CFBundleExecutable") != "WorkbenchBrowser"
                or app.get("MinimumOSVersion") != "17.0" or not app.get("NSCameraUsageDescription")
                or app.get("UIBackgroundModes") or archive.getinfo(root + "WorkbenchBrowser").file_size < 1):
            raise ValueError("Invalid browser app")
    version = {
        "version": app["CFBundleShortVersionString"],
        "buildVersion": app["CFBundleVersion"],
        "date": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "downloadURL": BASE + ipa.name,
        "size": ipa.stat().st_size,
        "minOSVersion": app["MinimumOSVersion"],
    }
    return {
        "name": "Proxy Workbench",
        "identifier": BUNDLE + ".source",
        "sourceURL": BASE + "apps.json",
        "iconURL": ICON,
        "apps": [{
            "name": app["CFBundleDisplayName"],
            "bundleIdentifier": BUNDLE,
            "developerName": "Proxy Workbench",
            "localizedDescription": "Browse through your chosen server inside this app on iPhone or iPad.",
            "iconURL": ICON,
            "versions": [version],
            "appPermissions": {"entitlements": [], "privacy": {"NSCameraUsageDescription": app["NSCameraUsageDescription"]}},
        }],
        "news": [],
    }


if __name__ == "__main__":
    path = Path(sys.argv[1])
    path.with_name("apps.json").write_text(json.dumps(source(path), indent=2) + "\n", encoding="utf-8")
