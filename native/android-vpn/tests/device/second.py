#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""One emulator hands the app to a second one that needs another package, as a phone does for a TV box.

    second.py FOLDER GIVER TAKER

FOLDER is packages/second of android-tv.yml: the app, its packages for 32-bit and 64-bit ARM under the same key, and one of a
stranger. First the giver fetches the package for a TV box from this script instead of GitHub, and must refuse every file that was
changed or signed by somebody else. Then a person opens the page with the keys, the taker downloads the file without internet,
installs it and starts it.
"""
import argparse
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import re
import subprocess
import sys
import threading
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
import remote
from remote import APP, BACK, DOWN, MAIN, OK, RIGHT, Device, require, shown

RUNNER = "org.proxyworkbench.vpn.second"
#: The version in AndroidManifest.xml. Only a release changes it.
NAME = "workbench-vpn-0.1-android-armv7.apk"
#: What the app has to say about each of them, see OtherCheck.java. A file whose checksum is wrong is not even opened.
REFUSED = {"missing": "mirrors_failed", "changed": "mirrors_failed", "broken": "mirrors_failed", "stranger": "unverified", "wrong": "mirrors_failed"}
PAGE = "/data/local/tmp/page.html"
FILE = "/data/local/tmp/box.apk"


def answers(good, stranger, wrong):
    """{folder: (file, line of the checksum list)}. Whoever changes a file at its source can change the list too."""
    def line(data):
        return f"{hashlib.sha256(data).hexdigest()}  {NAME}\n".encode()

    broken = bytearray(good)
    broken[len(broken) // 2] ^= 1
    return {"missing": (good, b""), "changed": (bytes(broken), line(good)), "broken": (bytes(broken), line(broken)),
            "stranger": (stranger, line(stranger)), "wrong": (wrong, line(wrong)), "good": (good, line(good))}


def serve(files):
    class Answer(BaseHTTPRequestHandler):
        def do_GET(self):
            kind, _, name = self.path.strip("/").partition("/")
            body = {NAME: files[kind][0], "SHA256SUMS": files[kind][1]}.get(name) if kind in files else None
            self.send_response(200 if body else 404)
            self.send_header("Content-Length", str(len(body or b"")))
            self.end_headers()
            self.wfile.write(body or b"")

        def log_message(self, *_):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Answer)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


def results(text):
    return dict(re.findall(r"^INSTRUMENTATION_RESULT: (\w+)=(.*)$", text, re.M))


def fetch(giver, files):
    """The checks of the app on the real files."""
    server = serve(files)
    try:
        giver.adb("reverse", "tcp:22011", f"tcp:{server.server_port}")
        found = results(giver.adb("shell", "am", "instrument", "-w", "-e", "port", "22011", RUNNER + "/.OtherCheck", timeout=400))
    finally:
        server.shutdown()
        giver.adb("reverse", "--remove", "tcp:22011", check=False)
    wrong = {kind: found.get(kind) for kind, code in REFUSED.items() if found.get(kind) != code}
    require(not wrong, f"Not refused as expected: {wrong}")
    digest = hashlib.sha256(files["good"][0]).hexdigest()
    require(found.get("good") == "kept " + digest, f"The genuine file: {found.get('good')}")
    print("Refused and deleted:", ", ".join(f"{kind} ({code})" for kind, code in REFUSED.items()), flush=True)
    print(f"The genuine package for 32-bit devices was kept, {len(files['good'][0]) >> 20} MB, and needs about {found.get('space')} MB there", flush=True)
    return digest


def chip(giver, name):
    """One of the kinds of devices. They stand beside each other."""
    for key in (RIGHT, DOWN, remote.LEFT, remote.LEFT, RIGHT, RIGHT, DOWN):
        if (giver.focus() or "").startswith(shown(name)):
            break
        giver.key(key)
    require((giver.focus() or "").startswith(shown(name)), f"The arrows do not reach {name!r}, but {giver.focus()!r}")
    giver.key(OK, pause=2)


def page(giver):
    """With the keys, as on a television, to the page that hands over the app. Returns its address."""
    giver.shell("am", "start", "-W", "-n", f"{APP}/{MAIN}")
    time.sleep(4)
    if giver.focus() is None:
        giver.key(DOWN)
    giver.wait("Get started")
    giver.key(OK)
    giver.wait("Connect")
    giver.reach(DOWN, "Home")
    giver.reach(RIGHT, "More")
    giver.key(OK)
    giver.wait("Share the app")
    giver.key(OK)
    giver.reach(DOWN, "GitHub does not open?")
    giver.key(OK, pause=2)

    giver.reach(DOWN, "A phone or tablet")
    chip(giver, "A phone or tablet")                # this emulator is a Chromebook for the app, so the file for phones is not here
    require(giver.visible(shown("Download the file")), "The page does not offer to fetch the file for phones")
    require(not giver.visible(shown("Share over Wi-Fi")), "The page offers a file that is not here")
    giver.reach(DOWN, "Download the file")
    giver.key(OK, pause=3)
    for _ in range(40):                             # there is no release 0.1, so every real place says that it has no such file
        if giver.visible(shown("The app could not be downloaded from any place. Connect first or try later.")):
            break
        time.sleep(3)
    else:
        sys.exit("The page does not say that the download failed: " + str([remote.words_of(node) for node in giver.nodes()][:30]))
    print("A tap asks the real places of the updates, and a missing file is told", flush=True)

    flight(giver, True)
    giver.key(BACK, pause=2)
    giver.reach(DOWN, "GitHub does not open?")
    giver.key(OK, pause=3)
    giver.reach(DOWN, "A phone or tablet")
    chip(giver, "A phone or tablet")
    there = [text.partition("%1$s")[0] for text in shown("There is no internet now. You can hand over only the file that is already here: “%1$s”.")]
    require(giver.visible(there), "Without internet the page does not say that only its own file is here")
    flight(giver, False)
    print("Without internet the page says that only the own file can be handed over", flush=True)

    giver.reach(remote.UP, "A phone or tablet")
    chip(giver, "A TV, a TV box or an old phone")
    need = [text.partition("%1$s")[0] for text in shown("The other device needs about %1$s of free space.")]
    require(giver.visible(need), "The page does not say how much space the other device needs")
    giver.reach(DOWN, "Share over Wi-Fi")
    giver.key(OK, pause=4)
    found = [match for node in giver.nodes() if (match := re.search(r"(10\.0\.2\.\d+):(\d+)(/\w+/)", remote.words_of(node)))]
    require(found, "The page shows no address")
    return found[0].groups()


def flight(device, on):
    """Airplane mode, which Android 10 and older only take as a setting and a broadcast of the system."""
    if int(device.shell("getprop", "ro.build.version.sdk")) >= 30:
        device.shell("cmd", "connectivity", "airplane-mode", "enable" if on else "disable")
    else:
        device.shell("settings", "put", "global", "airplane_mode_on", "1" if on else "0")
        device.shell("su", "0", "am", "broadcast", "-a", "android.intent.action.AIRPLANE_MODE", "--ez", "state", "true" if on else "false")
    time.sleep(6)
    for _ in range(0 if on else 20):        # until the network is back
        if "VALIDATED" in device.shell("dumpsys connectivity | grep -m 1 'NetworkAgentInfo.*VALIDATED'", check=False):
            break
        time.sleep(3)


def get(taker, road, name, target):
    """One file of the page. These images have no program for that, so the request goes through nc, and its head is cut off."""
    host, port, path = road
    raw = target + ".raw"
    # The computer leads this port to the first emulator. The page only answers under its own address.
    done = taker.shell(f"(printf 'GET {path}{name} HTTP/1.1\\r\\nHost: {host}:{port}\\r\\n\\r\\n'; sleep 40) | timeout 90 nc 10.0.2.2 5599 > {raw}; "
                       f"echo $? $(stat -c %s {raw})", check=False)
    print(f"{name or 'The page'} came, nc ends with {done}", flush=True)
    head = taker.adb("shell", f"head -c 700 {raw} | od -An -v -tx1")
    bytes_ = bytes.fromhex("".join(head.split()))
    end = bytes_.find(b"\r\n\r\n") + 4
    require(bytes_.startswith(b"HTTP/1.1 200 ") and end > 4, f"The page answers {bytes_[:80]!r}")
    taker.shell(f"tail -c +{end + 1} {raw} > {target}")


def take(taker, road, digest):
    """Downloads the page and the file as a browser of the second device does, and installs it."""
    get(taker, road, "", PAGE)
    text = taker.shell("cat", PAGE)
    first, second = text.find(NAME), text.find(NAME.replace("armv7", "x86_64"))
    require(0 < first < second, "The page does not offer the chosen package first and the own one below it")
    require(shown("A TV, a TV box or an old phone")[0] in remote.plain(text), "The page does not say for which device the file is")
    get(taker, road, NAME, FILE)
    got = taker.shell("sha256sum", FILE).split()[0]
    require(got == digest, f"The second device has another file: {got}")
    print("The second device has the file, byte for byte, without internet", flush=True)
    kinds = taker.shell("getprop", "ro.product.cpu.abilist")
    done = taker.shell("pm", "install", "-t", FILE, check=False)
    if "armeabi-v7a" not in kinds.split(","):
        print(f"This image runs no 32-bit programs for ARM ({kinds}), so the file was not installed here: {done[:120]}", flush=True)
        return
    require("Success" in done, f"The second device refuses the file: {done[:300]}")
    try:
        used = re.search(r"primaryCpuAbi=(\S+)", taker.shell(f"dumpsys package {APP}"))
        require(used and used[1] == "armeabi-v7a", f"Installed for another processor: {used and used[1]}")
        taker.shell("am", "start", "-W", "-n", f"{APP}/{MAIN}")
        time.sleep(8)
        if taker.focus() is None:
            taker.key(DOWN)
        taker.wait("Get started")
        print("Installed as a 32-bit app for ARM, and it opens", flush=True)
    finally:
        taker.adb("uninstall", APP, check=False)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("folder", type=Path)
    parser.add_argument("giver")
    parser.add_argument("taker")
    options = parser.parse_args()
    giver, taker = Device(options.giver), Device(options.taker)
    for device in (giver, taker):
        require(device.shell("getprop", "ro.boot.qemu") == "1" or device.shell("getprop", "ro.kernel.qemu") == "1", "Only for emulators")
        require(APP not in device.shell("pm", "list", "packages"), "The test app is there already")
    files = answers(*((options.folder / f"{name}.apk").read_bytes() for name in ("other-armv7", "stranger", "other-arm64")))
    try:
        for name in ("app", "runner"):
            giver.adb("install", "-t", str(options.folder / f"{name}.apk"))
        # An emulator has two network cards, and the computer reaches only the first one. So the one for Wi-Fi goes.
        giver.shell("svc", "wifi", "disable")
        digest = fetch(giver, files)
        road = page(giver)
        port = road[1]
        print("The page stands at", road[0], flush=True)
        giver.adb("emu", "redir", "add", f"tcp:5599:{port}")
        take(taker, road, digest)
        giver.key(BACK)
    finally:
        giver.adb("emu", "redir", "del", "tcp:5599", check=False)
        for name in (APP, RUNNER):
            giver.adb("uninstall", name, check=False)


if __name__ == "__main__":
    try:
        main()
    except subprocess.TimeoutExpired as late:
        sys.exit(f"No answer in time: {late.cmd}")
