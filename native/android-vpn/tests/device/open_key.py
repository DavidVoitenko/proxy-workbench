#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Give a key to a --test-only package on an emulator, as another app does, and open a page through its VPN.

    open_key.py APK SERIAL

The same check stands before every release (packaging/release_start.py), there for the signed package and one version of Android.
leaktest.py is about the private pool. This one goes the way of most people: the big button, the open mode, a server that answers.
"""
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parents[3] / "packaging")]
import release_start
import remote
from proxy_workbench.vpn.devices import cable_install       # release_start knows the way there


def installers(apk, serial):
    """The words with which the computer program installs the app by cable and on a television, on this version of Android."""
    device, size = remote.Device(serial), Path(apk).stat().st_size
    words = cable_install.install_words(int(device.shell("getprop", "ro.build.version.sdk")), size)
    # Only a test package needs -t. It stands behind -R, see install_words().
    user = words.index("--user")
    command = ["adb", "-s", serial, "shell", "-T", "-e", "none", *words[:user], "-t", *words[user:]]
    for wanted in ("Success", "Failure [INSTALL_FAILED_ALREADY_EXISTS"):
        with open(apk, "rb") as stream:
            done = subprocess.run(command, stdin=stream, capture_output=True, text=True, timeout=180)
        remote.require(wanted in done.stdout + done.stderr, f"{' '.join(words)}: {(done.stdout + done.stderr)[:600]}")
    row = device.shell("pm", "list", "packages", "--user", "0", "--show-versioncode", remote.APP)
    remote.require(row == f"package:{remote.APP} versionCode:1", f"Unexpected list of packages: {row}")
    device.adb("uninstall", remote.APP)
    print("The installers of the computer program work, and a second copy is refused", flush=True)


class Testable(remote.Device):
    """Differs from the signed package only in the word for a test package."""

    def adb(self, *command, **more):
        if command[0] == "install":
            command = ("install", "-t", *command[1:])
        elif command == ("logcat", "-c"):
            more["check"] = False       # Android 8.0 does not always clear it. Then older lines are read once more
        return super().adb(*command, **more)


def main(apk, serial):
    installers(apk, serial)
    remote.Device = Testable
    words = remote.words
    release_start.APP = remote.APP
    remote.words = lambda folder: words("values-ru")        # the test build speaks Russian on every device
    try:
        release_start.android(Path(apk), serial, "0.1")     # the version in AndroidManifest.xml, which only a release changes
    except release_start.StartError as error:
        sys.exit(str(error))
    finally:
        remote.Device(serial).adb("uninstall", remote.APP, check=False)


if __name__ == "__main__":
    remote.require(len(sys.argv) == 3, __doc__)
    main(*sys.argv[1:])
