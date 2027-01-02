#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""What TalkBack, the screen reader of Android, says about the big button, the country, an error and the disconnect.

    talkback.py FOLDER SERIAL

FOLDER has the app and a voice that writes down instead of speaking, see Voice.java. The reader is the one of the image. Nothing here
looks at the screen: the next key depends only on what was said, as it does for a person who cannot see. Nobody else's server is used.
"""
from pathlib import Path
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
from remote import APP, BACK, DOWN, LEFT, MAIN, OK, RIGHT, UP, Device, plain, require, shown, words
from second import flight

READER = "com.google.android.marvin.talkback"
VOICE = "org.proxyworkbench.vpn.voice"
TEXTS = words("values-ru")      # the test build speaks Russian on every device


class Listener(Device):
    seen = 0

    def heard(self):
        """What was said since the last question."""
        lines = [line.partition("PwbVoice: ")[2] for line in self.adb("logcat", "-d", "-v", "tag", "-s", "PwbVoice:I").splitlines() if "PwbVoice: " in line]
        new, self.seen = lines[self.seen:], len(lines)
        return [plain(line).strip() for line in new]

    def until(self, *wanted, seconds=30, silent=False):
        """Until the voice says one of these words. Everything that it has said on the way comes back."""
        said, end = [], time.monotonic() + seconds
        while time.monotonic() < end:
            time.sleep(1)
            said += self.heard()
            if any(word in line for line in said for word in wanted):
                return said
        if silent:
            return said
        sys.exit(f"TalkBack has not said {wanted}, but {said[-25:]}")

    def find(self, wanted, keys):
        """Arrows until the voice names this control."""
        said = []
        for key in keys:
            self.key(key, pause=1)
            said += (new := self.until(*wanted, seconds=3, silent=True))
            if any(word in line for line in new for word in wanted):
                return next(line for line in new if any(word in line for word in wanted))
        sys.exit(f"TalkBack does not name {wanted} with {keys}: {said}")


def main(folder, serial):
    device = Listener(serial)
    require(device.shell("getprop", "ro.boot.qemu") == "1", "Only for an emulator")
    require(READER in device.shell("pm", "list", "packages"), "This image has no TalkBack")
    for name in ("app", "runner"):
        device.adb("install", "-t", str(Path(folder, name + ".apk")))
    try:
        device.shell("appops", "set", APP, "ACTIVATE_VPN", "allow")
        device.shell("pm", "grant", APP, "android.permission.POST_NOTIFICATIONS", check=False)
        device.shell("settings", "put", "secure", "tts_default_synth", VOICE)
        device.shell("settings", "put", "secure", "enabled_accessibility_services", READER + "/.TalkBackService")
        device.shell("settings", "put", "secure", "accessibility_enabled", "1")
        time.sleep(10)
        device.key(BACK, BACK)          # its own first page
        print("TalkBack", device.shell(f"dumpsys package {READER} | grep -m 1 versionName"), "| first words:", device.heard()[:4], flush=True)
        device.shell("am", "start", "-W", "-n", f"{APP}/{MAIN}")
        start, connect, off = shown("Get started"), (plain(TEXTS["connect"]),), (plain(TEXTS["disconnect"]),)
        device.until(*start, seconds=8, silent=True)
        said = device.find(start, (DOWN, DOWN, DOWN, DOWN, UP, UP))
        print("First page:", said, flush=True)
        device.key(OK)

        said = device.find(connect, (DOWN, UP, DOWN, DOWN, UP, UP))
        print("The big button:", said, flush=True)
        said = device.find(shown("Country"), (RIGHT, DOWN, DOWN, DOWN))
        print("The country:", said, flush=True)

        flight(device, True)
        said = device.find(connect, (UP, LEFT, UP, UP))
        device.key(OK)
        device.find(shown("Without strangers’ servers"), (DOWN, DOWN, DOWN, DOWN, UP, UP))
        device.heard()
        device.key(OK)
        none = tuple(plain(TEXTS[name]) for name in ("trouble_no_network", "trouble_no_internet"))
        said = device.until(*none, seconds=60)
        print("The error, said by itself:", next(line for line in said if any(word in line for word in none)), flush=True)
        flight(device, False)

        retry = (plain(TEXTS["help_retry"]),) + connect + off
        for _ in range(4):                          # the search may have gone on by itself as soon as the network was back
            said = device.find(retry, (DOWN, DOWN, UP, UP, UP, DOWN, DOWN, DOWN))
            if off[0] in said:
                break
            device.key(OK)
            device.until(*(plain(TEXTS[name]) for name in ("health_connected", "health_ordinary_open", "disconnect")), seconds=40, silent=True)
        require(off[0] in said, f"No button to disconnect was named: {said}")
        print("The disconnect:", said, flush=True)
        device.key(OK)
        said = device.find(connect, (DOWN, UP, DOWN, UP, UP))
        print("And after it:", said, flush=True)
        print("TalkBack names connect, country, error and disconnect", flush=True)
    finally:
        device.shell("settings", "delete", "secure", "enabled_accessibility_services", check=False)
        device.shell("settings", "delete", "secure", "tts_default_synth", check=False)
        for name in (APP, VOICE):
            device.adb("uninstall", name, check=False)


if __name__ == "__main__":
    require(len(sys.argv) == 3, __doc__)
    main(*sys.argv[1:])
