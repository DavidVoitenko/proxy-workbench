#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Open a file of OpenVPN in a --test-only package on an emulator, type the name and the password, connect and ask for a page.

    ovpn_file.py APK SERIAL CORE

The server is the official program, started with sudo on the same machine (packaging/native_checks/openvpn_real.py). The page and
the name server exist only behind its tunnel, and the page answers with the address that has asked. CORE is the folder with the
verified core of the desktop. Runs only on a machine of GitHub.
"""
import os
from pathlib import Path
import re
import shlex
import subprocess
import sys
import tempfile
import time

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
sys.path[:0] = [str(HERE), str(ROOT / "packaging" / "native_checks"), str(ROOT / "packaging"), str(ROOT)]
import openvpn_real
import release_start
import remote



def find(device, *wanted, seconds=60):
    """The first control with one of these words, once it is there."""
    deadline = time.monotonic() + seconds
    while True:
        nodes = device.nodes()
        for node in nodes:
            if any(word in (remote.plain(node.get("text") or ""), remote.plain(node.get("content-desc") or "")) for word in wanted):
                return node
        remote.require(time.monotonic() < deadline, f"No {wanted!r} on the page: {[node.get('text') for node in nodes if node.get('text')]}")
        time.sleep(1)


def tap(device, node):
    left, top, right, bottom = remote.bounds(node)
    device.shell("input", "tap", str((left + right) // 2), str((top + bottom) // 2))
    time.sleep(1)


def document(device, text, name):
    """A file in the folder for downloads, as the system names it for other apps."""
    with tempfile.NamedTemporaryFile("w", suffix=".ovpn", encoding="utf-8") as file:
        file.write(text)
        file.flush()
        device.adb("push", file.name, f"/sdcard/Download/{name}")
    deadline = time.monotonic() + 60
    while True:
        device.shell(f"content call --uri content://media/ --method scan_file --arg /storage/emulated/0/Download/{name} >/dev/null 2>&1", check=False)
        rows = device.shell("content query --uri content://media/external/file --projection _id:_display_name", check=False)
        found = re.search(rf"_id=(\d+), _display_name={re.escape(name)}\s*$", rows, re.M)
        if found:
            return f"content://media/external/file/{found[1]}"
        remote.require(time.monotonic() < deadline, f"Android does not know the file: {rows[-300:]}")
        time.sleep(2)


def opened(device, address):
    device.shell("am", "start", "-W", "-a", "android.intent.action.VIEW", "-d", shlex.quote(address), "-t", "application/x-openvpn-profile",
                 "--grant-read-uri-permission", "-p", remote.APP)
    time.sleep(2)


def walk(device, words, lab, case, number):
    with lab.serving(case, number) as (text, inside):
        subprocess.run(["sudo", "iptables", "-t", "nat", "-A", "POSTROUTING", "-s", f"{inside}/24", "-j", "MASQUERADE"], check=True)
        # 10.0.2.2 is the loopback address of this machine as an emulator sees it.
        text = text.replace("remote 127.0.0.1 ", "remote 10.0.2.2 ")
        opened(device, document(device, text, f"Office{number}.ovpn"))
        if case.login:
            # An empty field is not sent anywhere.
            tap(device, find(device, words["ovpn_next"]))
            find(device, words["ovpn_title"])
            for name, answer in (("ovpn_name", "person"), ("ovpn_password", "Word-7.x")):
                tap(device, find(device, words[name]))
                device.shell("input", "text", answer)
            device.key("KEYCODE_BACK")          # the keyboard
            tap(device, find(device, words["ovpn_next"]))
        tap(device, find(device, words["review_add"]))
        page = f"http://{openvpn_real.NAME}:{openvpn_real.WEB}/who"
        ask = release_start._request(page).replace("GET / ", "GET /who ") + " 2>/dev/null || true"
        deadline, answer = time.monotonic() + 120, ""
        while not (seen := re.search(rf"^{re.escape(inside.rpartition('.')[0])}\.\d+\s*$", answer, re.M)):
            remote.require(time.monotonic() < deadline, f"No page through the VPN: {answer[-200:]!r}")
            time.sleep(2)
            answer = device.shell(ask)
        remote.require(re.search(r"NetworkAgentInfo\{.*\bVPN\b.*InterfaceName: tun", device.shell("dumpsys", "connectivity")), "Android has no VPN")
        print(f"ok    {case.name}: the page inside has seen {seen[0].strip()}", flush=True)


def main(apk, serial, core):
    remote.require(os.environ.get("GITHUB_ACTIONS") == "true", "Only for a machine of GitHub")
    device, words = remote.Device(serial), remote.words("values-ru")        # the test build speaks Russian on every device
    openvpn_real.LOGIN, openvpn_real.WORD = "person", "Word-7.x"
    cases = (openvpn_real.Case("udp, login, tls-crypt", login=True, certificate=False, wrap="tls-crypt"),
             openvpn_real.Case("tcp, certificate, tls-auth", proto="tcp", wrap="tls-auth"))
    for command in ("net.ipv4.ip_unprivileged_port_start=0", "net.ipv4.ip_forward=1"):
        subprocess.run(["sudo", "sysctl", "-q", "-w", command], check=True)
    subprocess.run(["sudo", "iptables", "-I", "FORWARD", "-j", "ACCEPT"], check=True)
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        lab = openvpn_real.Lab(Path(folder).resolve(), "openvpn", Path(core).resolve(), before=("sudo",))
        # A file that wants to start a program is told so, and nothing is offered.
        for number, case in enumerate(cases):
            device.adb("uninstall", remote.APP, check=False)
            device.adb("install", "-t", "-r", apk)
            device.shell("appops", "set", remote.APP, "ACTIVATE_VPN", "allow")
            device.shell("pm", "grant", remote.APP, "android.permission.POST_NOTIFICATIONS", check=False)
            if not number:
                with lab.serving(case, 9) as (text, _):
                    opened(device, document(device, text + "up /system/bin/sh\n", "bad.ovpn"))
                    find(device, words["ovpn_err_script"])
                    print("ok    a file with a script is refused in words", flush=True)
            walk(device, words, lab, case, number)
        log = device.adb("logcat", "-d")
        wrong = [line for line in log.splitlines() if remote.BROKEN.search(line) and ("proxyworkbench" in line or "libowned" in line)]
        remote.require(not wrong, "\n".join(wrong[:20]))
        remote.require("Word-7.x" not in log and "BEGIN CERTIFICATE" not in log, "The journal of the phone repeats the file")
        device.adb("uninstall", remote.APP, check=False)


if __name__ == "__main__":
    remote.require(len(sys.argv) == 4, __doc__)
    main(*sys.argv[1:])
