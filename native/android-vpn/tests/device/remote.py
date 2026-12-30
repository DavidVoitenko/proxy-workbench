#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Walk through a --test-only package on an emulator with the keys of a remote control.

    remote.py APK SERIAL [--tv] [--shots FOLDER]

The device must be an emulator. The window of the app is protected against screenshots, so only the names of its controls are read.
Since Android 14 an emulator for developers can switch that protection off for itself, and --shots then keeps a picture of each page.
On a television every page of "More" is opened as well: it must begin at its beginning, keep away from the edges that some
televisions cut off, and let the person out with one press of Back.
Nothing connects, because the question about shared servers is answered with Back. The check of one well-known site starts the core
of the app inside its sandbox. That is what a package for another processor can break.
"""
import argparse
import http.client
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
#: The part of a picture that some televisions do not show, on every side.
EDGE = 0.05
#: The program of Google that opens every link of a television, only to say that there is no app for it.
STAND_IN = "frameworkpackagestubs"
OK, UP, DOWN, LEFT, RIGHT, BACK = (f"KEYCODE_{name}" for name in ("DPAD_CENTER", "DPAD_UP", "DPAD_DOWN", "DPAD_LEFT", "DPAD_RIGHT", "BACK"))


def require(ok, message):
    if not ok:
        sys.exit(message)


def bounds(node):
    """Left, top, right, bottom of a control in dots."""
    return tuple(int(value) for value in re.findall(r"-?\d+", node.get("bounds", ""))) or (0, 0, 0, 0)


def words_of(node):
    return node.get("content-desc") or node.get("text") or ""


def cut(nodes, width, height):
    """Words and controls that reach into the edge which a television may cut off."""
    found = []
    for node in nodes:
        left, top, right, bottom = bounds(node)
        if left <= 0 and top <= 0 and right >= width and bottom >= height:
            continue                     # the shade behind a question
        if words_of(node) and right > left and bottom > top and (left < width * EDGE - 1 or top < height * EDGE - 1
                                                                 or right > width * (1 - EDGE) + 1 or bottom > height * (1 - EDGE) + 1):
            found.append(f"{words_of(node)[:40]!r} at {bounds(node)}")
    return found


class Device:
    def __init__(self, serial, shots=None):
        self.serial = serial
        self.shots = shots
        self.taken = 0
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

    def shot(self, name):
        """A picture for a person to look at. No test depends on it."""
        if not self.shots:
            return
        self.taken += 1
        done = subprocess.run(["adb", "-s", self.serial, "exec-out", "screencap", "-p"], capture_output=True, timeout=60)
        if done.stdout.startswith(b"\x89PNG"):
            self.shots.mkdir(parents=True, exist_ok=True)
            (self.shots / f"{self.taken:02d}-{re.sub(r'[^a-z0-9]+', '-', name.lower()).strip('-')}.png").write_bytes(done.stdout)

    def size(self):
        width, height = re.findall(r"(\d+)x(\d+)", self.shell("wm", "size"))[-1]
        return int(width), int(height)

    def visible(self, word):        # one of these
        return any(one in (node.get("text") or "") + (node.get("content-desc") or "") for node in self.nodes() for one in word)


def whole(device, page):
    """Nothing of this page is in the edge, and the control with the focus is in sight."""
    nodes, (width, height) = device.nodes(), device.size()
    wrong = cut(nodes, width, height)
    require(not wrong, f"{page} reaches into the edge that a television may cut off: {wrong}")
    return nodes


def tour(device):
    """Every page of "More", one after another, as somebody finds them with the arrows."""
    back, home = shown("Back"), shown("Home") + shown("More")
    row, seen = device.focus(), []
    while row and row not in seen and row not in home:
        seen.append(row)
        require(len(seen) < 60, f"The page never ends: {seen}")
        device.key(OK, pause=2)
        nodes = whole(device, f"The page behind {row!r}")
        device.shot(f"more {len(seen):02d}")
        require(any(words_of(node) in back for node in nodes), f"The page behind {row!r} does not begin at its beginning")
        device.key(BACK)
        now = device.focus()
        require(now == row, f"Back from {row!r} leads to {now!r}")
        device.key(DOWN)
        row = device.focus()
    require(len(seen) > 15, f"Only {len(seen)} rows have been reached: {seen}")
    print(f"{len(seen)} pages open at their beginning, keep away from the edges, and Back leads to their row")


def lines(device):
    return [words_of(node) for node in device.nodes() if len(words_of(node)) > 40]


def reading(device):
    """A text of many screens without a single button: the arrow moves it on, and nothing takes the reader back to the top."""
    device.reach(DOWN, "Help", 40)
    device.key(OK)
    device.reach(DOWN, "Licenses", 20)
    device.key(OK)
    device.reach(DOWN, "Text of the GPL-3.0")
    device.key(OK, pause=3)
    first = lines(device)
    passed = [first]
    for _ in range(4):
        device.key(DOWN, DOWN)
        passed.append(lines(device))
    device.shot("long text")
    require(all(one != other for one, other in zip(passed, passed[1:])) and not set(first) & set(passed[-1]),
            f"A long text jumps back or stands still: {[page[:1] for page in passed]}")
    print("A long text can be read to its end")
    device.key(BACK, BACK, BACK)


def address(device):
    """A television without a browser shows the address and a code for a phone."""
    device.reach(DOWN, "About the project", 40)
    device.key(OK)
    device.reach(DOWN, "Website", 20)
    device.key(OK, pause=3)
    browser = device.shell("cmd", "package", "resolve-activity", "--brief", "-a", "android.intent.action.VIEW", "-d", "https://proxyworkbench.com/")
    print("A link would open", browser.splitlines()[-1])
    if STAND_IN in browser or "No activity" in browser:
        require(device.visible(shown("Tap to copy the address")), "The address of the website is not shown")
        whole(device, "The page with an address")
        device.shot("address")
        print("The address stands there with a code")
        device.key(BACK)
    else:
        device.shell("am", "force-stop", browser.splitlines()[-1].partition("/")[0])
    device.key(BACK)


def phone(device):
    """The line of a server comes from a phone, which nobody has to type with the arrows."""
    device.reach(DOWN, "My own server or proxy", 40)
    device.key(OK)
    device.wait("Type on a phone")
    device.shot("own server")
    device.key(OK, pause=3)
    nodes = whole(device, "The page with the code for a phone")
    device.shot("type on a phone")
    found = [match for node in nodes if (match := re.search(r"(10\.0\.2\.\d+):(\d+)(/\w+/)", words_of(node)))]
    require(found, "The page shows no address")
    host, port, path = found[0].groups()
    # The computer below the emulator is the phone here. Only the first network card of the emulator can be reached from it.
    opened = device.adb("emu", "redir", "add", "tcp:5599:" + port, check=False)
    try:
        link = http.client.HTTPConnection("127.0.0.1", 5599, timeout=20)
        body = "t=socks5%3A%2F%2F203.0.113.7%3A1080"
        link.request("POST", path, body, {"Host": f"{host}:{port}", "Content-Type": "application/x-www-form-urlencoded"})
        status = link.getresponse().status
    except (OSError, http.client.HTTPException) as error:
        print(f"The page cannot be reached from outside here ({opened.strip() or error}), its own test does that")
    else:
        require(status == 200, f"The page answers {status}")
        time.sleep(5)
        require(any("203.0.113.7" in words_of(node) for node in device.nodes()), "The text of the phone has not come")
        device.shot("text from a phone")
        print("A text from a phone stands on the television, which asks before it saves it")
        device.key(BACK)
    finally:
        device.adb("emu", "redir", "del", "tcp:5599", check=False)
    device.key(BACK, BACK)


def question(device):
    """The question before something that cannot be undone: a second press of OK is no answer, and Back leads out of it."""
    ask = shown("Delete all saved connections, settings, lists and reports from this phone and close the app? This cannot be undone.")
    device.reach(DOWN, "An app that does not stand out", 40)
    device.key(OK)
    device.reach(DOWN, "Erase everything", 40)
    row = device.focus()
    device.twice(OK, pause=2)
    require(device.visible(ask), "The question has not come, or the second press of OK has answered it")
    whole(device, "The question before everything is erased")
    device.shot("erase")
    device.key(BACK)
    require(not device.visible(ask) and device.focus() == row, "Back from the question leads elsewhere")
    print("A second press of OK does not erase anything, and Back leads out of the question")
    device.key(BACK)


def television(device):
    device.key(BACK)
    device.wait("More", 10)              # on the main page, from where the person had left it
    device.reach(LEFT, "Countries")
    device.key(OK, pause=3)
    device.wait("Find servers", 30)      # and not one of the tabs, although the list needs a moment
    whole(device, "The page Countries")
    device.shot("countries")
    device.key(BACK)
    device.wait("Countries", 10)
    device.reach(RIGHT, "More")
    device.key(OK)
    tour(device)
    device.key(UP)
    row = device.focus()
    device.key(LEFT)                     # nothing is beside a row, so the arrow is the short way to the tabs
    device.wait("More", 5)
    device.key(UP)
    require(device.focus() == row, "The way back from the tabs leads elsewhere")
    print("From a long page one arrow leads to the tabs")
    for part in (reading, address, question, phone):
        device.key(BACK)
        device.wait("More", 10)
        device.key(OK)
        part(device)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("apk")
    parser.add_argument("serial")
    parser.add_argument("--tv", action="store_true", help="the device is a television")
    parser.add_argument("--shots", type=Path, metavar="FOLDER", help="keep a picture of each page here")
    options = parser.parse_args()
    device = Device(options.serial, options.shots)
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
        if options.shots:                # for the whole emulator, which is thrown away afterwards
            device.shell("settings", "put", "secure", "disable_secure_windows", "1")
            print("Pictures are allowed here:", device.shell("getprop", "ro.debuggable") == "1")
        for _ in range(5):              # an old Android refuses this while it writes
            if "failed" not in device.adb("logcat", "-c", check=False):
                break
            time.sleep(1)
        device.shell("am", "start", "-W", "-n", f"{APP}/{MAIN}")
        time.sleep(4)
        if device.focus() is None:       # a screen that was touched before gives the focus only after the first key
            device.key(DOWN)
        device.wait("Get started")
        device.shot("welcome")
        if options.tv:
            whole(device, "The first page")
        device.key(OK)
        device.wait("Connect")
        print("The big button has the focus first")
        device.shot("home")
        device.twice(OK)
        device.wait("Got it, connect")   # and not the answer to it
        device.shot("question")
        if options.tv:
            whole(device, "The question about shared servers")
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
        if options.tv:
            television(device)
    finally:
        device.adb("uninstall", APP, check=False)


if __name__ == "__main__":
    main()
