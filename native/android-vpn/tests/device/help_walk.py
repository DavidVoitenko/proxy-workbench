#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Walk through the help in three questions in airplane mode, with the keys of a remote control or with a finger.

    help_walk.py APK SERIAL [--finger]

Every answer must lead to one step with a button, and Back to the same answer. Then the same help is opened from an error, from the
self-check and from "Help", and its buttons lead to the right pages. The phone has no network all the time.
"""
import argparse
import json
from pathlib import Path
import re
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
import remote
from remote import APP, BACK, DOWN, LEFT, MAIN, OK, RIGHT, UP, Device, bounds, require, shown, words_of
from second import flight

TREE = json.loads((Path(__file__).resolve().parents[2] / "help_tree.json").read_text(encoding="utf-8"))
TEXTS = remote.words("values-ru")       # the test build speaks Russian on every device
ANDROID = next(device for device in TREE["tree"] if device["id"] == "android")


def say(name):
    """As HelpTree.say() does it."""
    text = TEXTS[name[1:]] if name.startswith("%") else TREE["words"]["ru"][name]
    return remote.plain(re.sub(r"%(?:\d+\$)?[sd]", "…", text))


class Person(Device):
    """Presses what has a name, with the keys or with a finger."""
    finger = False

    def there(self, text, nodes=None):
        return [node for node in nodes or self.nodes() if words_of(node).startswith(text)]

    def see(self, *texts, seconds=12):
        """Until one of these texts stands on the page."""
        end = time.monotonic() + seconds
        while True:
            nodes = self.nodes()
            for text in texts:
                if self.there(text, nodes):
                    return text
            if time.monotonic() > end:
                sys.exit(f"Expected one of {texts}, found {[words_of(node) for node in nodes if words_of(node)][:40]}")
            time.sleep(1)

    def press(self, text):
        if not self.finger:
            return self.arrow(text)
        width, height = self.size()
        for _ in range(12):
            nodes = self.nodes()
            # The tabs lie above the end of a page, and a finger would hit them.
            tabs = [bounds(node)[1] for node in self.there(shown("Countries")[0], nodes) if bounds(node)[1] > height * 3 // 4]
            end = min(tabs, default=height) - height // 60
            # A button has the same words as the headline above it on some pages.
            for node in sorted(self.there(text, nodes), key=lambda one: one.get("clickable") != "true"):
                left, top, right, bottom = bounds(node)
                if right > left and height // 12 < (top + bottom) // 2 < end:
                    self.shell("input", "tap", str((left + right) // 2), str((top + bottom) // 2))
                    time.sleep(1.5)
                    return None
            self.shell("input", "swipe", str(width // 2), str(height * 7 // 10), str(width // 2), str(height * 4 // 10), "300")
            time.sleep(1)
        sys.exit(f"{text!r} is not on the page: {[words_of(node) for node in self.nodes() if words_of(node)][:40]}")

    def arrow(self, text):
        """Down to the end of the page, and up again: the light may stand on the bright button in the middle."""
        now = self.focus() or ""
        passed = [now]
        for key in (DOWN, UP):
            for _ in range(40):
                if now.startswith(text):
                    self.key(OK, pause=1.5)
                    return
                self.key(key, pause=.4)
                before, now = now, self.focus() or ""
                if now == before:
                    break
                passed.append(now)
        sys.exit(f"{text!r} cannot be reached with the arrows: {passed}")

    def back(self, times=1):
        self.key(*[BACK] * times)

    def tab(self, name):
        text = shown(name)[0]
        if not self.finger:
            tabs = [shown(one)[0] for one in ("Home", "Countries", "More")]
            for _ in range(40):                 # the tabs are below the last row of every page
                if (now := self.focus()) in tabs:
                    break
                self.key(DOWN, pause=.5)
            else:
                sys.exit("The arrow down does not lead to the tabs")
            steps = tabs.index(text) - tabs.index(now)
            self.key(*[RIGHT if steps > 0 else LEFT] * abs(steps), OK)
            return
        node = max(self.there(text), key=lambda one: bounds(one)[1])         # the tabs are at the bottom
        left, top, right, bottom = bounds(node)
        self.shell("input", "tap", str((left + right) // 2), str((top + bottom) // 2))
        time.sleep(1.5)


def labels(step):
    """What can stand on the button of this step. The names of the pages come from their titles."""
    own = {"networks": "help_other_network", "sign-in": "help_sign_in", "date": "help_date", "vpn-settings": "help_settings",
           "fastest": "help_fastest", "connect": "connect", "home": "face_home", "countries": "face_countries", "health": "health_title",
           "closed": "closed_title", "site": "site_title", "check": "check_title"}
    return remote.plain(TEXTS[own[step["open"]]])


def alone(person):
    """Whether Android has no network at all. Airplane mode leaves the cable of a television alone."""
    line = person.shell("dumpsys connectivity | grep -m 1 'Active default network'", check=False)
    print("The network:", line.strip() or "unknown", flush=True)
    return line.strip().endswith("none")


def answers(person):
    """Every way through the questions ends in one step."""
    count = 0
    for seen in ANDROID["see"]:
        if "open" in seen:                  # leads to a page of the app at once
            continue
        ways = list(seen.get("net", {"": seen.get("step")}).items())
        for net, step in ways:
            person.press(say(seen["say"]))
            if net:
                person.see(say("@net"))
                person.press(say(TREE["nets"][net]))
            person.see(labels(step))
            person.see(say("@guide"))
            person.back(2 if net else 1)
            person.see(say(seen["say"]))
            count += 1
    return count


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("apk")
    parser.add_argument("serial")
    parser.add_argument("--finger", action="store_true")
    options = parser.parse_args()
    person = Person(options.serial)
    person.finger = options.finger
    require(person.shell("getprop", "ro.boot.qemu") == "1" or person.shell("getprop", "ro.kernel.qemu") == "1", "Only for an emulator")
    require(APP not in person.shell("pm", "list", "packages"), "The test app is there already")
    person.adb("install", "-t", options.apk)
    help_ = shown("Help in three questions")[0]
    try:
        flight(person, True)
        alone(person)
        person.shell("appops", "set", APP, "ACTIVATE_VPN", "allow")
        person.shell("am", "start", "-W", "-n", f"{APP}/{MAIN}")
        time.sleep(4)
        if not person.finger and person.focus() is None:
            person.key(DOWN)
        person.press(shown("Get started")[0])
        person.tab("More")
        person.press(shown("Help")[0])
        person.press(help_)
        person.see(say("@see"))
        print(f"{answers(person)} answers end in one step with a button, and Back leads to the answer", flush=True)

        # All messages, and the group of one of them.
        person.press(say("@all"))
        clock = next(group for group in TREE["groups"] if group["id"] == "clock")
        person.press(say(clock["name"]))
        person.see(say("%" + clock["keys"][0]))
        person.see(remote.plain(TEXTS["help_date"]))
        person.back(2)
        # A button opens the right page.
        person.press(say("%site_title"))
        person.press(remote.plain(TEXTS["site_title"]))
        person.see(shown("Check")[0])
        person.back(3)
        print("The messages stand with their step, and a button leads to its page", flush=True)

        # The self-check has the same entrance.
        person.press(remote.plain(TEXTS["health_title"]))
        person.press(help_)
        person.see(say("@see"))
        person.back(3)

        # And an error of the main page. Without a network nothing connects, and the server of a stranger is not even asked about.
        cut = alone(person)
        if cut:
            person.tab("Home")
            person.press(remote.plain(TEXTS["connect"]))        # there are two Russian words for "Connect"
            person.press(shown("Without strangers’ servers")[0])
            person.see(help_, seconds=60)
            person.press(help_)
            text = person.see(*(say("%" + name) for name in ("trouble_no_network", "trouble_no_internet")))
            person.see(say("@guide"))
            print(f"The error leads to its step: {text}", flush=True)
        else:
            print("This device still has a network, so nothing fails on its main page", flush=True)
        log = person.adb("logcat", "-d")
        wrong = [line for line in log.splitlines() if remote.BROKEN.search(line) and ("proxyworkbench" in line or "libowned" in line)]
        require(not wrong, "\n".join(wrong))
        print("Help in three questions works", "without a network" if cut else "in airplane mode", "with a finger" if person.finger else "with a remote control", flush=True)
    finally:
        flight(person, False)
        person.adb("uninstall", APP, check=False)


if __name__ == "__main__":
    main()
