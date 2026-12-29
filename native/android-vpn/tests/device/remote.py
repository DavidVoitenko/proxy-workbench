#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Walk through a --test-only package on an emulator with the keys of a remote control.

    remote.py APK SERIAL [--tv]

The device must be an emulator. The window of the app is protected against screenshots, so only the names of its controls are read.
Nothing connects, because the question about shared servers is answered with Back. The check of one well-known site starts the core
of the app inside its sandbox. That is what a package for another processor can break.
"""
import argparse
import re
from pathlib import Path
import subprocess
import sys
import time
import xml.etree.ElementTree as ET

APP = "org.proxyworkbench.vpn.test"
MAIN = "org.proxyworkbench.vpn.MainActivity"
#: What Android writes when a program is made for another processor, asks the kernel for something forbidden, or falls over.
BROKEN = re.compile(r"Fatal signal|SIGSYS|SIGSEGV|FATAL EXCEPTION|OutOfMemoryError|CANNOT LINK|bad ELF|seccomp prevented|has unsupported e_machine")


def plain(text):
    """Without the hard spaces with which the app keeps short words on one line."""
    return text.replace("\u00a0", " ").replace("\u202f", " ")


def words(folder):
    path = Path(__file__).resolve().parents[2] / "res" / folder
    return {node.get("name"): plain("".join(node.itertext()).replace("\\'", "'").strip('"'))
            for file in sorted(path.glob("*.xml")) for node in ET.parse(file).iter("string")}


def shown(english):
    """What the test build shows instead of these words: it speaks Russian on every device, see Locales."""
    names = [name for name, text in words("values").items() if text == english]
    require(names, f"No text of the app is {english!r}")
    russian = words("values-ru")
    return tuple(russian[name] for name in names)       # The same English word can stand for two Russian ones.


#: Any of them comes from the core. Without a network it would be another one.
ANSWERS = ("The site opens", "Your network blocks this site", "The site refuses your address", "Not all sites open here")
OK, UP, DOWN, LEFT, RIGHT, BACK = (f"KEYCODE_{name}" for name in ("DPAD_CENTER", "DPAD_UP", "DPAD_DOWN", "DPAD_LEFT", "DPAD_RIGHT", "BACK"))


def require(ok, message):
    if not ok:
        sys.exit(message)


class Device:
    def __init__(self, serial):
        self.serial = serial
        self.named = None

    def source(self, name):
        """The kind of keys. Before Android 9 the tool refuses the word in front of a key, and the key works without it."""
        if self.named is None:
            self.named = int(self.shell("getprop", "ro.build.version.sdk")) >= 28
        return ("dpad" if "DPAD" in name else "keyboard",) if self.named else ()

    def adb(self, *command, check=True, timeout=180):
        done = subprocess.run(["adb", "-s", self.serial, *command], capture_output=True, text=True, timeout=timeout)
        require(not check or done.returncode == 0, f"adb {command[0]} failed: {done.stdout}{done.stderr}")
        return done.stdout if check or done.stdout else done.stderr

    def shell(self, *command, check=True):
        return self.adb("shell", *command, check=check).strip()

    def key(self, *names, pause=1.2):
        for name in names:
            self.shell("input", *self.source(name), "keyevent", name)
            time.sleep(pause)     # longer than the time in which a page ignores a second press of OK

    def twice(self, name, pause=1.2):
        """The same key two times at once. Many people press again when a slow box does not answer."""
        self.shell("input", *self.source(name), "keyevent", name, name)
        time.sleep(pause)

    def nodes(self):
        for attempt in range(1, 6):
            try:
                # Never reuse the previous window when the dump has failed.
                report = self.adb("shell", "uiautomator", "dump", "/data/local/tmp/window.xml",
                                  check=False, timeout=20)
                if "dumped to:" not in report:
                    reason = " ".join(report.split())[:180] or "no response"
                    raise ValueError(f"uiautomator did not write the window ({reason})")
                # Not more than this. The head of Android 8.0 counts only lines.
                text = self.adb("shell", "dd", "if=/data/local/tmp/window.xml", "bs=2097153", "count=1",
                                check=False, timeout=8).strip()
                if not text.startswith("<?xml") or len(text) > 2097152:
                    raise ValueError("missing or oversized window")
                nodes = list(ET.fromstring(text).iter("node"))
            except (subprocess.TimeoutExpired, ValueError, ET.ParseError) as error:
                print(f"Window read {attempt}/5 | {error}", flush=True)
                if attempt < 5:
                    try:
                        self.adb("wait-for-device", check=False, timeout=10)
                    except subprocess.TimeoutExpired:
                        print("ADB did not reconnect within 10s", flush=True)
                    time.sleep(2)
                continue
            for node in nodes:
                for name in ("text", "content-desc"):
                    node.set(name, plain(node.get(name) or ""))
            return nodes
        sys.exit("The window cannot be read after 5 attempts")

    def focus(self):
        """The name of the control that has the focus."""
        for node in self.nodes():
            if node.get("focused") == "true" and "ScrollView" not in node.get("class", ""):
                return node.get("content-desc") or node.get("text") or " ".join(n.get("text") for n in node.iter("node") if n.get("text"))
        return None

    def wait(self, wanted, seconds=60):
        """Until a control whose name begins like this has the focus."""
        wanted = shown(wanted)
        end = time.monotonic() + seconds
        seen = None
        while time.monotonic() < end:
            seen = self.focus()
            if seen and seen.startswith(wanted):
                return
            time.sleep(1)
        there = [(node.get("class", "").rpartition(".")[2], node.get("text") or node.get("content-desc"), node.get("focusable"), node.get("focused"))
                 for node in self.nodes()]
        print("The window:", *[row for row in there if row[1] or row[3] == "true"][:40], sep="\n  ")
        sys.exit(f"Expected the focus on {wanted!r}, found {seen!r}")

    def reach(self, key, wanted, presses=16):
        """Press this arrow until a control whose name begins like this has the focus. Everything on the way can be reached."""
        wanted, passed = shown(wanted), []
        for _ in range(presses):
            passed.append(self.focus())
            if passed[-1] and passed[-1].startswith(wanted):
                return
            self.key(key)
        sys.exit(f"{wanted!r} cannot be reached with {key}: {passed}")

    def visible(self, word):        # one of these
        return any(one in (node.get("text") or "") + (node.get("content-desc") or "") for node in self.nodes() for one in word)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("apk")
    parser.add_argument("serial")
    parser.add_argument("--tv", action="store_true", help="the device is a television")
    options = parser.parse_args()
    device = Device(options.serial)
    require(device.shell("getprop", "ro.boot.qemu") == "1" or device.shell("getprop", "ro.kernel.qemu") == "1", "Only for an emulator")
    require(APP not in device.shell("pm", "list", "packages"), "The test app is there already")
    print("Android", device.shell("getprop", "ro.build.version.release"), device.shell("getprop", "ro.product.cpu.abilist"),
          "page size", device.shell("getconf", "PAGE_SIZE", check=False))
    device.adb("install", "-t", options.apk)
    try:
        if options.tv:
            require("android.software.leanback" in device.shell("pm", "list", "features"), "Not an image for televisions")
            start = device.shell("cmd", "package", "query-activities", "--brief", "-a", "android.intent.action.MAIN",
                                 "-c", "android.intent.category.LEANBACK_LAUNCHER")
            require(APP in start, "The start screen of a television does not show the app")
        for _ in range(5):              # an old Android refuses this while it writes
            if "failed" not in device.adb("logcat", "-c", check=False):
                break
            time.sleep(1)
        device.shell("am", "start", "-W", "-n", f"{APP}/{MAIN}")
        time.sleep(4)
        if device.focus() is None:       # a screen that was touched before gives the focus only after the first key
            device.key(DOWN)
        device.wait("Get started")
        device.key(OK)
        device.wait("Connect")
        print("The big button has the focus first")
        device.twice(OK)
        device.wait("Got it, connect")   # and not the answer to it
        device.key(DOWN)
        device.wait("Without strangers’ servers")
        device.key(BACK)
        device.wait("Connect")
        device.key(RIGHT)
        if device.focus().startswith(shown("Connect")):     # upright, the rows are below the button
            device.key(DOWN)
        device.wait("Country")
        device.reach(DOWN, "Home")
        device.reach(RIGHT, "More")
        device.key(OK)
        device.reach(DOWN, "A site does not open?")
        print("The arrows lead to every page and to the rows")
        device.key(OK)
        device.wait("Check")
        device.key(UP)                   # one of the known sites
        device.twice(OK, pause=5)        # the core starts, asks and ends. The second press must not cancel it
        for _ in range(20):
            found = [answer for answer in ANSWERS if device.visible(shown(answer))]
            if found:
                break
            time.sleep(3)
        log = device.adb("logcat", "-d")
        wrong = [line for line in log.splitlines() if BROKEN.search(line) and ("proxyworkbench" in line or "libowned" in line)]
        require(not wrong, "\n".join(wrong))
        require(found, "The check of a site has no answer, so the core does not work here")
        print("The core says:", found[0])
        memory = [line.split() for line in device.shell("dumpsys", "meminfo", APP, check=False).splitlines() if line.split()[:1] == ["TOTAL"]]
        print("Memory of the app in KB:", memory[0][1] if memory else "unknown", "| limit of its heap",
              device.shell("getprop", "dalvik.vm.heapgrowthlimit", check=False) or "unknown")
        device.key(BACK)
        device.wait("A site does not open?")
        print("The core ran, and Back leads to the same row")
    finally:
        device.adb("uninstall", APP, check=False)


if __name__ == "__main__":
    main()
