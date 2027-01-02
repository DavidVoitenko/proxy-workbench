#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Take the pictures of the phone app in every language, on an emulator that cannot send anything.

    take.py build APK WORK              pair the x86_64 package of `build.sh --test-only` with Show.java, which puts it into its states
    take.py shoot WORK SERIAL OUT [CODE ...]    write OUT/<language of the website>/<state>.png, all languages when none is named

`build` needs the folder that build.sh has left around the package, and Java. `shoot` needs adb. The states are in Show.java. Their
pictures become files of the website with packaging/readme/demo/phone.py.
"""
import argparse
from pathlib import Path
import re
import shutil
import struct
import subprocess
import sys
import time
import zipfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "device"))
from accept import APP, require, sign_pair

RUNNER = "org.proxyworkbench.vpn.pictures"
STATES = ("off", "search-1", "search-2", "search-3", "search-4", "on-1", "on", "countries", "own-proxy")
#: The size of the pictures. The window of the emulator gets it, whatever device it imitates.
SIZE, DENSITY = (1080, 2400), 420
#: The codes of the app that the website writes in another way.
WEBSITE = {"in": "id", "zh": "zh-CN"}
DEMO = ("am", "broadcast", "-a", "com.android.systemui.demo", "-e", "command")


def languages():
    """Of the app, from Locales.java."""
    text = (HERE.parents[1] / "src/state/Locales.java").read_text(encoding="utf-8")
    return re.findall(r'"([a-z]{2})"', re.search(r"CODES = Arrays\.asList\((.*?)\);", text, re.S)[1])


def build(source, work):
    out = source.parent
    work.mkdir(parents=True)

    def run(*args, **kwargs):
        subprocess.run(args, cwd=work, check=True, **kwargs)

    sdk, app = out / "android.jar", out / "classes.jar"
    run("javac", "--release", "8", "-Xlint:-options", "-encoding", "UTF-8", "-cp", f"{sdk}:{app}", "-d", "classes", *sorted(HERE.glob("*.java")))
    run("java", "-cp", out.parent / "r8.jar", "com.android.tools.r8.D8", "--min-api", "26", "--lib", sdk, "--classpath", app,
        "--output", ".", *sorted((work / "classes").rglob("*.class")))
    run(out / "aapt2", "link", "-I", sdk, "--manifest", HERE / "manifest.xml", "-o", "runner-input.apk")
    with zipfile.ZipFile(work / "runner-input.apk", "a", zipfile.ZIP_DEFLATED) as archive:
        archive.write(work / "classes.dex", "classes.dex")
    # It refuses every package but the isolated test one, which has no key of a release.
    sign_pair(work, run, ("java", "-cp", f"{out.parent}/apksig.jar:{out}/jvm"), source)


def size_of(png):
    return struct.unpack(">II", png.read_bytes()[16:24])


def shoot(work, serial, folder, codes):
    def adb(*args, check=True, timeout=120):
        done = subprocess.run(["adb", "-s", serial, *map(str, args)], capture_output=True, text=True, timeout=timeout)
        require(not check or done.returncode == 0, f"adb {' '.join(map(str, args))[:80]} failed: {done.stdout[-300:]}{done.stderr[-300:]}")
        return done.stdout.strip()

    def shell(*args, check=True, timeout=120):
        return adb("shell", *args, check=check, timeout=timeout)

    require("1" in (shell("getprop", "ro.boot.qemu"), shell("getprop", "ro.kernel.qemu")), "Only a disposable emulator")
    # Nothing in these pictures comes from a network, and no server of anybody is asked while they are taken. The phone sees its
    # Wi-Fi, or every page would say that there is no internet, and not one packet leaves it. adb does not use this road.
    # Its program for adb starts anew with these rights, and refuses every word for a moment before and after that.
    for _ in range(20):
        adb("root", check=False)
        time.sleep(3)
        adb("wait-for-device", check=False)
        if shell("id", "-u", check=False) == "0":
            break
    else:
        require(False, "The emulator gives no rights to close its network")
    for table in ("iptables", "ip6tables"):
        rule = ("OUTPUT", "!", "-o", "lo", "-j", "REJECT")
        shell(table, "-I", *rule)
        shell(table, "-C", *rule)
    # Without a SIM card Android 16 shows a satellite in the bar of the system. In flight mode with Wi-Fi it does not.
    shell("cmd", "connectivity", "airplane-mode", "enable")
    shell("svc", "wifi", "enable")
    shell("wm", "size", f"{SIZE[0]}x{SIZE[1]}")
    shell("wm", "density", DENSITY)
    shell("cmd", "uimode", "night", "yes")
    shell("cmd", "overlay", "enable", "com.android.internal.systemui.navbar.gestural", check=False)
    shell("settings", "put", "global", "sysui_demo_allowed", "1")
    shell("settings", "put", "system", "time_12_24", "24")
    # Only the clock and the battery stay in the bar of the system: it has signs for an emulator that no phone shows.
    shell("settings", "put", "secure", "icon_blacklist", "wifi,mobile,satellite,airplane,ethernet,vpn,volume,bluetooth,alarm_clock,rotate,cast,hotspot,location,zen,data_saver")
    for name, path in ((APP, "app.apk"), (RUNNER, "runner.apk")):
        shell("pm", "uninstall", name, check=False)
        require("Success" in adb("install", "-t", "-g", work / path, timeout=240), f"{name} was not installed")
    time.sleep(5)
    for line in (("enter",), ("clock", "-e", "hhmm", "1200"), ("battery", "-e", "level", "100", "-e", "plugged", "false"),
                 ("network", "-e", "airplane", "hide", "-e", "mobile", "hide", "-e", "wifi", "hide"), ("notifications", "-e", "visible", "false")):
        shell(*DEMO, *line)
    place = f"/sdcard/Android/data/{APP}/files/pictures"
    failed = []
    for code in codes:
        target = folder / WEBSITE.get(code, code)
        for attempt in (1, 2, 3):
            began = time.monotonic()
            said = shell("am", "instrument", "-w", "-e", "code", code, f"{RUNNER}/.Show", check=False, timeout=300)
            shutil.rmtree(target, ignore_errors=True)
            if "INSTRUMENTATION_RESULT: pictures=ready" in said.splitlines():
                folder.mkdir(parents=True, exist_ok=True)
                adb("pull", f"{place}/{code}", target, timeout=180)
                wrong = [name for name in STATES if not (target / f"{name}.png").is_file() or size_of(target / f"{name}.png") != SIZE]
                if not wrong:
                    print(f"{code}: {len(STATES)} pictures in {time.monotonic() - began:.0f} s", flush=True)
                    break
                said = f"missing or of another size: {wrong}"
            print(f"{code}, try {attempt}: {said[-600:]}", flush=True)
            time.sleep(4)
        else:
            failed.append(code)
    require(not failed, f"No pictures in {failed}")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parts = parser.add_subparsers(dest="part", required=True)
    one = parts.add_parser("build")
    one.add_argument("apk", type=Path)
    one.add_argument("work", type=Path)
    two = parts.add_parser("shoot")
    two.add_argument("work", type=Path)
    two.add_argument("serial")
    two.add_argument("out", type=Path)
    two.add_argument("codes", nargs="*")
    args = parser.parse_args()
    if args.part == "build":
        build(args.apk.resolve(), args.work.resolve())
    else:
        unknown = set(args.codes) - set(languages())
        require(not unknown, f"The app does not speak {sorted(unknown)}")
        shoot(args.work.resolve(), args.serial, args.out.resolve(), args.codes or languages())


if __name__ == "__main__":
    main()
