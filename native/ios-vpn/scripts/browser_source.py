#!/usr/bin/env python3
"""Check the unsigned browser artifact and derive AltStore metadata from the IPA."""
import datetime
import json
from pathlib import Path
import plistlib
import stat
import sys
import zipfile

BUNDLE = "org.proxyworkbench.browser"
BASE = "https://github.com/DavidVoitenko/proxy-workbench/releases/latest/download/"
ICON = "https://proxyworkbench.com/assets/icon-512.png"


def source(ipa: Path) -> dict:
    if ipa.stat().st_size > 256 * 1024 * 1024:
        raise ValueError("IPA too large")
    with zipfile.ZipFile(ipa) as archive:
        root = "Payload/WorkbenchBrowser.app/"
        names = set(archive.namelist())
        if (len(archive.filelist) > 4096 or len(names) != len(archive.filelist)
                or root + "Info.plist" not in names or root + "WorkbenchBrowser" not in names
                or archive.getinfo(root + "Info.plist").file_size > 65536):
            raise ValueError("Unexpected IPA structure")
        if any(not entry.filename.startswith(root) and entry.filename != "Payload/"
               or stat.S_ISLNK(entry.external_attr >> 16)
               or "\\" in entry.filename
               or any(part in entry.filename.split("/") for part in ("..", "PlugIns", "_CodeSignature"))
               or entry.filename.endswith((".appex", ".entitlements", ".mobileprovision"))
               for entry in archive.filelist):
            raise ValueError("Unexpected extension, signing material or payload")
        app = plistlib.loads(archive.read(root + "Info.plist"))
        required = ("CFBundleDisplayName", "CFBundleVersion", "CFBundleShortVersionString", "NSCameraUsageDescription")
        if (not isinstance(app, dict) or any(not isinstance(app.get(k), str) or not app[k].strip() for k in required)
                or app.get("CFBundleIdentifier") != BUNDLE or app.get("CFBundleExecutable") != "WorkbenchBrowser"
                or app.get("MinimumOSVersion") != "17.0" or "NSExtension" in app or "UIBackgroundModes" in app
                or not 0 < archive.getinfo(root + "WorkbenchBrowser").file_size <= 256 * 1024 * 1024):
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
