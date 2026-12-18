# SPDX-License-Identifier: GPL-3.0-only
"""Run the isolated ReDroid acceptance. This Linux guest contains one loopback ADB transport."""
import os
from pathlib import Path
import re
import secrets
import select
import socket
import struct
import subprocess
import sys
import time

from prepare import APP, RUNNER, WORK

ADB = ["adb", "-s", "emulator-5554"]
PACKAGES = [(APP, "app"), (RUNNER, "runner"),
            ("org.example.route.one", "one"), ("org.example.route.two", "two")]
ROOT = Path("/tmp/network")
DIRECT, A, B = "93.184.216.33", "93.184.216.41", "93.184.216.42"
ROUTES = {"direct": DIRECT, "A": A, "B": B}
SCENARIO = (
    "credentials saved checked approved notification-handled tun-established dns-success "
    "network-down lost network-up restored review-cancel switch-b refused recovered stopped "
    "fallback-start fallback-ok fallback-stopped cancelled-review split-a split-b split-stopped "
    "split-paused mobile-stopped removed"
).split()


def run(*args):
    return subprocess.check_output(args, timeout=55, text=True).strip()


def shell(*args):
    return run(*ADB, "shell", *args)


def ip(*args):
    return run("ip", *args)


def wait_until(test, timeout=20):
    end = time.monotonic() + timeout
    while not test():
        if time.monotonic() > end:
            raise TimeoutError("Guest state did not settle")
        time.sleep(0.2)


def isolated():
    if not __debug__ or sys.platform != "linux" or os.geteuid() != 0:
        raise RuntimeError("Requires the disposable Linux guest")
    assert Path("/scripts/mode").read_text() == "test"
    assert set(os.listdir("/sys/class/net")) == {"lo", "eth0"}
    assert set(ip("netns", "exec", "peer241", "ls", "/sys/class/net").split()) == {"lo", "testwan"}
    assert not ip("-n", "peer241", "route", "show", "default")
    assert not ip("-n", "peer241", "-6", "route", "show", "default")
    assert "eth0@if" in ip("link", "show", "eth0")
    assert run(*ADB, "get-state") == "device"
    assert shell("getprop", "ro.product.model") == "redroid13_arm64_only"
    assert shell("getprop", "ro.build.version.sdk") == "33"
    assert shell("getprop", "ro.product.cpu.abilist") == "arm64-v8a"
    assert shell("am", "get-current-user") == "0" and shell("pm", "list", "users").count("UserInfo{") == 1
    present = shell("pm", "list", "packages", "-u").splitlines()
    assert "package:android" in present and all("package:" + p not in present for p, _ in PACKAGES)


def peer_log():
    return (ROOT / "peer.log").read_text()


def root_ns():
    return peer_log().count("DNS_TCP " + A + " ROOT_NS")


def bad_certificates():
    return (ROOT / "server.log").read_text().lower().count("bad certificate")


def probe(name, phase, expected):
    tag = phase + "-" + name
    component = "org.example.route." + name + "/org.proxyworkbench.probes.Probe"
    output = shell("am", "instrument", "--user", "0", "-w", "-e", "tag", tag, component)
    info = dict(re.findall(r"^INSTRUMENTATION_RESULT: ([a-z0-9]+)=(.+)$", output, re.M))
    assert info.get("tag") == tag and output.endswith("INSTRUMENTATION_CODE: -1")
    print("PROBE", phase, name, info, flush=True)
    assert info["transport"] == ("eth" if expected == "direct" else "vpn")
    packets = ("tcp4", "udp4", "tcp6", "udp6")
    if expected == "blocked":
        assert all(info[k] in ("socket", "blocked") for k in packets)
        assert info["dns"] in ("timeout", "blocked")
        assert tag not in peer_log()
    else:
        assert all(info[k] == expected for k in packets) and info["dns"] == "ok"
        dns = re.findall(r"^PEER DNS_UDP ([.0-9]+) " + re.escape(tag + ".lab241.test") + "$", peer_log(), re.M)
        assert dns and set(dns) == {ROUTES[expected]}, (tag, dns)
        print("DNS_SOURCE", tag, dns[0])
    return int(info["uid"])


def ethernet_ready():
    index = socket.if_nametoindex("eth0")
    table = str(1000 + index)
    return ("2001:db8:23:" in ip("-6", "addr", "show", "dev", "eth0", "scope", "global", "-tentative")
            and "default" in ip("-6", "route", "show", "table", table))


def advertiser():
    """Fresh peer link-local address after loss also needs fresh router advertisements."""
    wait_until(lambda: "fe80:" in ip("-n", "peer241", "-6", "addr", "show",
                                    "dev", "testwan", "scope", "link", "-tentative"))
    with (ROOT / "ra.log").open("ab") as log:
        return subprocess.Popen(["ip", "netns", "exec", "peer241", "/usr/sbin/radvd", "-n",
                                 "-m", "stderr", "-C", str(ROOT / "radvd.conf"),
                                 "-p", str(ROOT / "radvd.pid")], stdout=log, stderr=log)


class Test:
    def __init__(self):
        self.ra = advertiser()
        self.index = None
        self.uids = None
        self.dns = 0
        self.bad = 0
        self.dials = 0
        self.original = None

    def stop_ra(self):
        if self.ra.poll() is None:
            self.ra.terminate()
            self.ra.wait(timeout=5)

    def both(self, phase, first, second=None):
        pair = (probe("one", phase, first), probe("two", phase, second or first))
        assert pair[0] != pair[1]
        if self.uids is None:
            self.uids = pair
        assert self.uids == pair

    def check_tun(self, stage):
        index = socket.if_nametoindex("tun0")
        if self.index is None:
            # Android publishes the network agent after establish() returns.
            self.index = index
            wait_until(lambda: all("default" in ip(family, "route", "show", "table", "all", "dev", "tun0")
                                   for family in ("-4", "-6")), timeout=5)
        assert self.index == index == socket.if_nametoindex("tun0")
        ipv4 = ip("-4", "route", "show", "table", "all", "dev", "tun0")
        ipv6 = ip("-6", "route", "show", "table", "all", "dev", "tun0")
        addr = ip("addr", "show", "dev", "tun0")
        assert "default" in ipv4 and "default" in ipv6
        assert "198.18.0.1/30" in addr and "fdfe:dcba:9876::1/126" in addr
        print("TUN", stage, index, "both default routes", "ROOT_NS_A", root_ns())

    def step(self, stage):
        print("EVENT", stage, flush=True)
        if stage == "credentials":
            return " ".join((ROOT / "creds").read_text().splitlines())
        if stage == "saved":
            wait_until(ethernet_ready)
            self.both(stage, "direct")
        if stage == "checked":
            assert not Path("/sys/class/net/tun0").exists()
            assert "DNS_TCP " + A + " ROOT_NS" in peer_log()
            assert "DNS_TCP " + B + " ROOT_NS" in peer_log()
            assert bad_certificates() > 0
        if stage in ("approved", "notification-handled"):
            time.sleep(0.5)
        if stage in ("tun-established", "dns-success", "lost", "restored", "review-cancel", "switch-b",
                     "refused", "recovered", "fallback-ok", "split-a", "split-b", "split-paused"):
            self.check_tun(stage)
        if stage in ("dns-success", "restored", "review-cancel", "recovered", "fallback-ok"):
            self.both(stage, "A")
        if stage == "dns-success":
            self.dns = root_ns()
            self.original = shell("dumpsys connectivity | grep 'Active default network'")
            assert "none" not in self.original
            print("UNDERLAY", self.original)
        if stage == "network-down":
            ip("-n", "peer241", "link", "set", "testwan", "down")
            self.stop_ra()
        if stage == "lost":
            assert "LOWER_UP" not in ip("link", "show", "eth0")
            wait_until(lambda: "none" in shell("dumpsys connectivity | grep 'Active default network'"))
            assert root_ns() == self.dns
            print("UNDERLAY none")
        if stage == "network-up":
            ip("-n", "peer241", "link", "set", "testwan", "up")
            ip("-n", "peer241", "-6", "addr", "replace", "2001:db8:23::2/64", "dev", "testwan", "nodad")
            self.ra = advertiser()
        if stage == "restored":
            current = shell("dumpsys connectivity | grep 'Active default network'")
            assert "none" not in current and root_ns() > self.dns
            print("UNDERLAY", current, "DNS rechecked without new consent")
        if stage == "switch-b":
            self.both(stage, "B")
            self.bad = bad_certificates()
        if stage == "refused":
            assert bad_certificates() > self.bad
            self.both(stage, "blocked")
        if stage in ("stopped", "fallback-stopped", "split-stopped", "mobile-stopped", "cancelled-review", "removed"):
            wait_until(lambda: not Path("/sys/class/net/tun0").exists())
            self.index = None
        if stage in ("stopped", "mobile-stopped"):
            wait_until(ethernet_ready)
            self.both(stage, "direct")
        if stage == "fallback-start":
            self.bad = bad_certificates()
        if stage == "fallback-ok":
            assert bad_certificates() > self.bad
            print("BACKUP_TLS_FAILURES", bad_certificates() - self.bad)
        if stage in ("split-a", "split-b"):
            self.both(stage, "A" if stage == "split-a" else "B", "direct")
        if stage == "split-stopped":
            self.dials = (ROOT / "server.log").read_text().count("inbound connection from")
        if stage == "split-paused":
            self.both(stage, "blocked", "direct")
            assert (ROOT / "server.log").read_text().count("inbound connection from") == self.dials
            print("NO_SERVER_DIAL_WHILE_PAUSED")
        return "OK"


def exercise(uid):
    name = "vpn-lab-" + secrets.token_hex(16)
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as server:
        server.bind("\0" + name)
        server.listen(1)
        command = [*ADB, "shell", "am", "instrument", "--user", "0", "-w", "-e", "controller", name,
                   RUNNER + "/.TunnelCheck"]
        test = Test()
        proc = subprocess.Popen(command, stdout=subprocess.PIPE, text=True)
        try:
            wait_until(lambda: proc.poll() is not None or bool(select.select([server], [], [], 0.2)[0]))
            assert proc.poll() is None
            with server.accept()[0] as conn:
                conn.settimeout(65)
                _, actual, _ = struct.unpack("3i", conn.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12))
                assert uid == actual
                with conn.makefile("rb") as channel:
                    for stage in SCENARIO:
                        line = channel.readline(80)
                        if not line:
                            break
                        assert line == (stage + "\n").encode()
                        conn.sendall((test.step(stage) + "\n").encode())
            result = proc.communicate(timeout=25)[0]
            print(result)
            assert stage == "removed" and line and "stage=passed" in result
            assert result.strip().endswith("INSTRUMENTATION_CODE: -1") and proc.returncode == 0
        finally:
            test.stop_ra()
            if proc.poll() is None:
                proc.terminate()
                proc.wait(timeout=10)


def main():
    isolated()
    installed = []
    try:
        for package, stem in PACKAGES:
            output = run(*ADB, "install", "--user", "0", "-R", "-t", str(WORK / (stem + ".apk")))
            assert "Success" in output.splitlines()
            installed.append(package)
        uid = int(shell("pm list packages -U " + APP).split("uid:")[1].split()[0])
        print("VPN_UID", uid)
        exercise(uid)
    finally:
        for package in reversed(installed):
            print("UNINSTALL", package, run(*ADB, "uninstall", package))
    isolated()
    print("B13_NETWORK_OK")


if __name__ == "__main__":
    main()
