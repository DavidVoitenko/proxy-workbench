# SPDX-License-Identifier: GPL-3.0-only
"""Run the AVD check offline. Only adb and the two Android processes are simulated."""
import asyncio
from contextlib import redirect_stdout
import hashlib
import io
from pathlib import Path
import ssl
import struct
import subprocess
import sys
import time
import unittest
from unittest.mock import AsyncMock, Mock, patch
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[2]
DEVICE = ROOT / "native/android-vpn/tests/device"
with patch.object(sys, "path", [str(DEVICE)] + sys.path):
    import leaktest as test
    import leak_peer
    import remote
    from leak_peer import address, DNS, HOST, LOCAL, SERVER

APP, RUNNER = test.APP, test.RUNNER


class Clock:
    # TLS needs the real calendar. Only the probe deadlines run on simulated time.
    time = staticmethod(time.time)

    def __init__(self):
        self.now = 0.0

    def monotonic(self):
        return self.now


class Adb:
    def __init__(self, mode, api=36):
        self.mode, self.api = mode, api
        self.commands = []
        self.network, self.phase = "wifi", "OFF"
        self.tunnel = None
        self.tasks = []
        self.installed, self.ports, self.rules = [], {}, set()
        self.flight = False
        self.awake = True
        self.deep_enabled = api != 29
        self.rooted = False
        self.root_waits = 0
        self.clock = Clock()
        self.stopping = False
        self.controls = []
        self.stalls = 0
        self.thaw = None
        self.lock = ""

    async def spawn(self, binary, flag, serial, *args, **kwargs):
        if (binary, flag, serial) != ("adb", "-s", "emulator-5554"):
            raise AssertionError("Unscoped adb command")
        data = await self.command(*args)

        class Process:
            returncode = 0
            stdout = asyncio.StreamReader()

            async def wait(self):
                return self.returncode

        process = Process()
        process.stdout.feed_data((data + "\r\n").encode())
        process.stdout.feed_eof()
        return process

    async def command(self, *args, **kwargs):
        self.commands.append(args)
        if args[0] == "reverse":
            if args[1] == "--remove":
                del self.ports[args[2]]
                return ""
            if len(args) != 4 or args[1] != "--no-rebind" or args[2] == "tcp:0":
                raise RuntimeError("Expected a distinct adb endpoint")
            if args[2] in self.ports or self.mode == "busy" and args[2] == "tcp:22002":
                raise RuntimeError("Cannot rebind this port")
            self.ports[args[2]] = int(args[3].split(":")[1])
            return ""
        if args[0] == "install":
            if self.mode == "install" and self.installed:
                return "Failure"
            self.installed.append(RUNNER if self.installed else APP)
            return "Success"
        if args[0] == "uninstall":
            self.installed.remove(args[1])
            if self.mode == "cleanup" and args[1] == RUNNER:
                raise RuntimeError("uninstall failed")
            return "Success"
        if args[0] == "logcat":
            if any(arg.startswith("--uid") for arg in args):
                raise RuntimeError("unknown option --uid")
            if "LeakCore:V" in args:
                return "core, exit 2"
            if self.mode == "logcat":
                raise RuntimeError("log buffer busy")
            return "fixture log"
        if args[0] in ("root", "unroot"):
            if self.mode == "production":
                return "adbd cannot run as root in production builds"
            self.rooted = args[0] == "root"
            if self.mode == "restart-timeout":
                raise TimeoutError("transport reset during restart")
            return ""
        if args[0] == "wait-for-device":
            if self.rooted:
                self.root_waits += 1
                if self.mode == "offline" or self.mode == "reconnect" and self.root_waits == 1:
                    raise TimeoutError("device offline")
            return ""
        if args[0] != "shell":
            raise AssertionError(args)
        if args[1:3] == ("su", "0"):
            if self.mode != "su":
                raise RuntimeError("su unavailable")
            if args[3:] == ("id", "-u"):
                return "0"
            args = ("shell", *args[3:])
        cmd = " ".join(args[1:])
        if cmd.startswith("sh -c 'echo "):
            name, file = cmd[len("sh -c 'echo "):-1].split(" > /sys/power/")
            if file == "wake_unlock" and name != self.lock:
                raise RuntimeError("sh exited 1")
            self.lock = name if file == "wake_lock" and self.mode != "no-lock" else ""
            return ""
        if cmd == "cat /sys/power/wake_lock":
            return self.lock
        if cmd == "getprop sys.boot_completed" and self.thaw is not None:
            self.thaw.set()
            self.thaw = None
            if self.mode not in ("probe-hung", "suspends"):
                raise TimeoutError("adb shell getprop timed out")
        if cmd.startswith("getprop ro.") and cmd.endswith("qemu"):
            return "0" if self.mode == "phone" else "1"
        if cmd.startswith("pm list packages -U"):
            pkg = args[-1]
            return f"package:{pkg} uid:{10001 if pkg == APP else 10002}"
        if args[1] == "iptables":
            if "-L" in args:
                lines = [f"1 60 DNAT tcp -- * * 0.0.0.0/0 {SERVER} owner UID match 10001 to:{LOCAL}:22001",
                         "10 600 OTHER tcp -- * * 0.0.0.0/0 0.0.0.0/0"]
                for rule in self.rules:
                    if HOST not in rule or self.mode == "lost-rule" and "udp" in rule:
                        continue
                    uid = rule[rule.index("--uid-owner") + 1]
                    protocol = rule[rule.index("-p") + 1]
                    syn = self.mode == "direct-syn" or self.mode == "frozen-syn" and self.stalls
                    hits = int(uid == "10002") + int(syn and uid == "10001" and protocol == "tcp")
                    lines.append(f"{hits} 60 DNAT {protocol} -- * !tun+ 0.0.0.0/0 {HOST} owner UID match {uid} "
                                 f"{protocol} dpt:{rule[rule.index('--dport') + 1]} to:{rule[-1]}")
                return "\n".join(lines)
            if args[6] == "-I":
                self.rules.add(args[7:])
            else:
                self.rules.remove(args[7:])
            return ""
        if cmd.startswith("am instrument"):
            app = cmd.endswith(".LeakCheck")
            reader, writer = await asyncio.open_connection(LOCAL, self.ports["tcp:" + args[-2]])
            writer.write(struct.pack("!I", 10001 if app or self.mode == "uid" else 10002))
            run = self.app if app else self.stream
            self.tasks.append(asyncio.create_task(run(reader, writer)))
            return ""
        if cmd.startswith(("cmd connectivity airplane-mode", "settings put global airplane_mode_on")):
            self.flight = args[-1] in ("enable", "1")
            return ""
        if cmd.startswith("input keyevent"):
            self.awake = args[-1] != "KEYCODE_SLEEP" or self.mode == "screen"
            return ""
        if cmd.startswith("dumpsys power"):
            return "mWakefulness=" + ("Awake" if self.awake else "Asleep")
        if cmd == "dumpsys deviceidle enabled deep":
            return "unknown" if self.mode == "bad-idle-setting" else str(int(self.deep_enabled))
        if cmd in ("dumpsys deviceidle enable deep", "dumpsys deviceidle disable deep"):
            self.deep_enabled = args[-2] == "enable"
            return ""
        if cmd == "dumpsys deviceidle force-idle":
            return "OK" if self.deep_enabled else "Unable to go deep idle; not enabled"
        if cmd == "dumpsys deviceidle get deep":
            if (self.mode.startswith("frozen") or self.mode == "probe-hung" or self.mode == "suspends" and not self.lock) and (
                    not self.stalls or self.mode == "frozen-twice"):
                self.stalls += 1
                self.thaw = asyncio.Event()
            return "IDLE" if self.deep_enabled and self.mode != "idle" else "ACTIVE"
        if cmd.startswith("dumpsys connectivity"):
            return "Active default network: 100"
        if cmd.startswith("dumpsys vpn_management"):
            return "VPN on tun0" if self.api >= 30 else "Can't find service: vpn_management"
        if cmd.startswith(("appops ", "pm grant ", "am broadcast ", "am force-stop ", "wm ", "dumpsys deviceidle unforce")):
            return ""
        if cmd.startswith("svc "):
            if args[-1] == "disable":
                self.network = "data" if args[2] == "wifi" else "none"
            elif args[2] == "wifi":
                self.network = "wifi"
            elif self.network == "none":
                self.network = "data"
            self.phase = "WAITING" if self.network == "none" else "WORKS"
            return ""
        if cmd == "kill -9 567":
            self.phase = "FAILED"
            return ""
        if cmd.startswith("am start "):
            self.phase = "WORKS"
            return ""
        return {
            "getprop ro.build.version.sdk": str(self.api),
            "am get-current-user": "0",
            "pm list packages -u": "package:android" + ("\npackage:" + APP if self.mode == "dirty" else ""),
            "id -u": "0" if self.rooted else "2000",
            "getprop sys.boot_completed": "1",
            "date +%s": str(int(time.time()) + (86400 if self.mode == "clock" else 0)),
            "settings get global airplane_mode_on": str(int(self.flight)),
            "settings get global wifi_on": "1",
            "settings get global mobile_data": "1",
            "pidof " + APP: "123",
            "ps -A -o PID,PPID,NAME": "888 444 libowned.so\n" + ("" if self.mode == "child" else "567 123 libowned.so"),
        }[cmd]

    async def through(self, kind, dst, payload, length):
        name = "wrong.invalid" if self.mode == "tls" else "gateway.invalid"
        reader, writer = await asyncio.open_connection(LOCAL, self.peer.port, ssl=self.tls, server_hostname=name)
        try:
            writer.write(self.header + bytes([kind]) + dst + b"\r\n" + payload)
            return await reader.readexactly(length)
        finally:
            writer.close()
            await writer.wait_closed()

    async def app(self, reader, writer):
        try:
            port, password, length = struct.unpack("!H32sH", await reader.readexactly(36))
            self.tls = ssl.create_default_context(cadata=(await reader.readexactly(length)).decode())
            if password != self.peer.password or port != self.peer.port:
                raise AssertionError("Wrong pool")
            self.header = hashlib.sha224(password).hexdigest().encode() + b"\r\n"
            # The private core must receive an NS record before it will enable the TUN.
            query = struct.pack("!6H", 99, 256, 1, 0, 0, 0) + b"\x00\x00\x02\x00\x01"
            try:
                answer = await self.through(1, address(DNS, 53), b"\x00\x11" + query, 43)
                if answer[2:4] != query[:2] or answer[8:10] != b"\0\1":
                    raise AssertionError("Wrong DNS preflight")
            except ssl.SSLCertVerificationError:
                if self.mode != "tls":
                    raise
                self.phase = "FAILED"
            self.tunnel = True
            if self.mode == "unsafe":
                self.phase = "UNSAFE"
            if self.mode in ("start-failure", "logcat"):
                self.phase = "FAILED"
            while command := await reader.read(1):
                if command == b"D":
                    self.phase = "OFF"
                    self.tunnel = False
                    self.stopping = self.mode == "stopping"
                    continue
                code = "note_unconfirmed,note_blocked_retry" if self.phase == "FAILED" else "note_test"
                if self.phase == "OFF":
                    code = "note_dns_works" if self.stopping else "note_off"
                    self.clock.now += 0.125
                    self.stopping = False
                writer.write(f"{self.network} {self.phase} {code}\n".encode())
        finally:
            writer.close()

    async def attempt(self, seq, udp):
        direct = not self.tunnel
        if self.mode == "frozen-leak" and self.stalls and self.thaw is None and udp:
            direct = True
        if direct and udp and (self.mode == "blind" or self.mode == "not-restored" and seq > 1):
            return False
        if self.tunnel and self.phase == "WAITING" and self.flight:
            direct = self.mode == ("dns" if udp else "tcp")
        if not direct and self.phase != "WORKS":
            return False
        tag = f"{seq:08x}".encode()
        if udp:
            query = struct.pack("!6H", seq, 256, 1, 0, 0, 0) + b"\x08" + tag + b"\x06lab241\x04test\0\0\1\0\1"
            if direct:
                reader, writer = await asyncio.open_connection(LOCAL, self.relay)
                try:
                    writer.write(query)
                    answer = await reader.readexactly(54)
                finally:
                    writer.close()
                    await writer.wait_closed()
            else:
                dst = address(HOST, 53)
                frame = dst + struct.pack("!H", len(query)) + b"\r\n" + query
                answer = (await self.through(3, dst, frame, 65))[11:]
            return len(answer) == 54 and answer[12:38] == query[12:]
        query = b"GET /" + tag + b" HTTP/1.0\r\n\r\n"
        if direct:
            reader, writer = await asyncio.open_connection(LOCAL, self.web)
            try:
                writer.write(query)
                answer = await reader.readexactly(46)
            finally:
                writer.close()
                await writer.wait_closed()
        else:
            answer = await self.through(1, address(HOST, self.web), query, 46)
        return answer.endswith(tag)

    async def stream(self, reader, writer):
        try:
            writer.write(struct.pack("!H", 53 if self.mode == "bad-dns-port" else 16605))
            self.web, relay = struct.unpack("!HH", await reader.readexactly(4))
            self.relay = self.ports[f"tcp:{relay}"]
            while seq := int.from_bytes(await reader.read(4), "big"):
                if self.thaw is not None:
                    self.clock.now += 4
                    await self.thaw.wait()
                if self.tunnel is False:
                    self.controls.append((seq, self.clock.now))
                    self.clock.now += 0.25
                for udp in (False, True):
                    try:
                        ok = await self.attempt(seq, udp)
                    except (OSError, EOFError):
                        ok = False
                    result = 2 * seq + udp
                    error = 0
                    if self.tunnel is False:
                        if self.mode == "late-reply" and len(self.controls) == 1 and udp:
                            error = 2
                        if self.mode == "split-replies" and len(self.controls) % 2 == udp:
                            error = 4
                        if self.mode == "wrong-reply" and not udp:
                            error = 1
                    writer.write(struct.pack("!i", result if ok and not error else -(error << 16 | result)))
                if self.mode == "stalled":
                    return
        finally:
            writer.close()


@unittest.skipIf(sys.platform == 'win32', 'the peer of the check needs the loopback addresses 127.0.0.x of a Unix machine')
class Emulator(unittest.TestCase):
    def simulate(self, mode, message=None, api=36):
        adb = Adb(mode, api)
        output = io.StringIO()

        async def run(folder, serial):
            try:
                async with asyncio.timeout(30):
                    await real_run(folder, serial)
            finally:
                for task in adb.tasks:
                    if not task.done():
                        task.cancel()
                for result in await asyncio.gather(*adb.tasks, return_exceptions=True):
                    if isinstance(result, Exception) and not isinstance(result, (OSError, EOFError)):
                        raise result

        real_run = test.run
        adb.peer = test.Peer()
        with patch.object(test, "run", run), patch.object(asyncio, "create_subprocess_exec", adb.spawn), \
                patch.object(test, "Peer", return_value=adb.peer), patch.object(test, "TICK", 0.02), \
                patch.object(test, "time", adb.clock), \
                patch.object(sys, "argv", ["leaktest.py", "packages/leak", "emulator-5554"]), redirect_stdout(output):
            if message:
                with self.assertRaisesRegex(SystemExit, message):
                    test.main()
            else:
                test.main()
        self.assertFalse(adb.installed or adb.ports or adb.rules or adb.flight or adb.rooted or adb.lock)
        self.assertFalse(adb.peer.clients or adb.peer.peers or adb.peer.server or adb.peer.relay.is_serving())
        if message:
            self.assertIn("Failed step |", output.getvalue())
            self.assertIn("Last app state |", output.getvalue())
            self.assertIn("Server / site last 20s |", output.getvalue())
            if mode != "phone":
                self.assertIn("Android | " + ("RuntimeError log buffer busy" if mode == "logcat" else "fixture log"),
                              output.getvalue())
                self.assertIn("Mihomo | core, exit 2", output.getvalue())
                self.assertIn("dumpsys connectivity | Active default network", output.getvalue())
                self.assertIn("dumpsys vpn_management |", output.getvalue())
        return adb, output.getvalue()

    def test_every_phone_real_tcp_udp_tls_and_three_cycles(self):
        for api in (26, 28, 29, 36):
            with self.subTest(api=api):
                adb, text = self.simulate("ok", api=api)
                self.assertIn("No VPN", text)
                self.assertIn("After disconnect", text)
                for action in ("Wi-Fi to data", "Data off, flight", "Server stopped", "Sleep and wake", "Core, reopen app"):
                    self.assertEqual(text.count(action), 3)
                self.assertEqual(adb.commands.count(("shell", "kill", "-9", "567")), 3)
                self.assertIn(("shell", "appops", "set", APP, "ACTIVATE_VPN", "allow"), adb.commands)
                self.assertEqual(len([v for v in adb.peer.seen if not v[-1]]), 4)
                self.assertTrue(all(addr[0] == LOCAL and addr[1] > 0 for addr, _, _ in adb.peer.seen))
                self.assertEqual(adb.commands[-4:], [("unroot",), ("wait-for-device",),
                                 ("shell", "getprop", "sys.boot_completed"), ("shell", "id", "-u")])

    def test_su_on_disposable_image_keeps_adbd_and_probe_unprivileged(self):
        adb, _ = self.simulate("su", api=29)
        self.assertFalse(any(c[0] in ("root", "unroot") for c in adb.commands))
        self.assertEqual(adb.commands.count(("shell", "su", "0", "kill", "-9", "567")), 3)
        rules = [c for c in adb.commands if c[:4] == ("shell", "su", "0", "iptables")]
        self.assertEqual(sum("-L" not in c and (HOST not in c or "udp" in c) for c in rules), 8)
        self.assertEqual(sum(HOST in c and "tcp" in c for c in rules), 4)
        self.assertEqual(sum("-L" in c for c in rules), 1)
        self.assertEqual(sum(c[:3] == ("shell", "am", "instrument") for c in adb.commands), 2)

    def test_android_8_needs_other_words_for_the_same(self):
        for api, root, word in ((26, ("su", "0"), ()), (28, (), ("-R",)), (29, (), ("-R",))):
            with self.subTest(api=api):
                adb, _ = self.simulate("su", api=api)
                self.assertIn(("shell", *root, "svc", "wifi", "disable"), adb.commands)
                self.assertTrue(all(c[:-1] == ("install", *word, "-t") for c in adb.commands if c[0] == "install"))

    def test_deep_idle_is_enabled_only_if_needed_and_restored_even_on_failure(self):
        prefix = ("shell", "dumpsys", "deviceidle")
        for api, mode in ((29, "ok"), (29, "idle"), (36, "ok")):
            with self.subTest(api=api, mode=mode):
                adb, text = self.simulate(mode, "enter idle" if mode == "idle" else None, api)
                self.assertEqual(adb.deep_enabled, api != 29)
                self.assertEqual(adb.commands.count((*prefix, "enable", "deep")), int(api == 29))
                self.assertEqual(adb.commands.count((*prefix, "disable", "deep")), int(api == 29))
                self.assertEqual(adb.commands.count((*prefix, "get", "deep")), 1 if mode == "idle" else 3)
                if mode == "idle":
                    self.assertIn("ACTIVE", text)
                    self.assertTrue(adb.awake)

    def test_unknown_deep_idle_setting_stops_before_changing_it(self):
        adb, _ = self.simulate("bad-idle-setting", "Unexpected deep idle setting")
        idle = [c[3:] for c in adb.commands if c[:3] == ("shell", "dumpsys", "deviceidle")]
        self.assertEqual(idle, [("enabled", "deep")])
        self.assertFalse(adb.tasks)

    def test_only_app_server_dial_goes_to_the_assigned_adb_port(self):
        adb, _ = self.simulate("ok")
        self.assertIn(("reverse", "--no-rebind", "tcp:22001", f"tcp:{adb.peer.port}"), adb.commands)
        owner = ("-p", "tcp", "-m", "owner", "--uid-owner", "10001", "-d", SERVER)
        block = ("shell", "iptables", "-w", "3", "-t", "filter", "-I", "OUTPUT", *owner, "-j", "REJECT")
        route = ("shell", "iptables", "-w", "3", "-t", "nat", "-I", "OUTPUT", *owner,
                 "--dport", str(adb.peer.port), "-j", "DNAT", "--to-destination", f"{LOCAL}:22001")
        self.assertLess(adb.commands.index(block), adb.commands.index(route))
        self.assertIn(("reverse", "--remove", "tcp:22001"), adb.commands)

    def test_busy_port_is_neither_rebound_nor_removed(self):
        adb, _ = self.simulate("busy", "Cannot rebind this port")
        self.assertNotIn(("reverse", "--remove", "tcp:22002"), adb.commands)
        self.assertFalse(adb.peer.seen)

    def test_both_uids_expose_direct_packets_but_never_redirect_tun(self):
        adb, _ = self.simulate("ok")
        self.assertEqual(adb.relay, adb.peer.relay_port)
        for uid in ("10001", "10002"):
            for protocol, port, target in (("tcp", adb.peer.web, "22002"), ("udp", 53, "16605")):
                for action in ("-I", "-D"):
                    self.assertIn(("shell", "iptables", "-w", "3", "-t", "nat", action, "OUTPUT",
                                   "-p", protocol, "-m", "owner", "--uid-owner", uid, "-d", HOST,
                                   "--dport", str(port), "!", "-o", "tun+", "-j", "DNAT",
                                   "--to-destination", f"{LOCAL}:{target}"), adb.commands)

    def test_untrusted_listener_cannot_redirect_probes_to_system_ports(self):
        adb, _ = self.simulate("bad-dns-port", "Invalid direct DNS port")
        self.assertFalse(adb.peer.seen)
        self.assertFalse(any(HOST in args and "-I" in args for args in adb.commands))

    def test_each_reverse_mapping_keeps_a_distinct_requested_endpoint(self):
        adb, _ = self.simulate("ok")
        endpoints = [c[2] for c in adb.commands if c[:2] == ("reverse", "--no-rebind")]
        self.assertEqual(len(endpoints), 5)
        self.assertEqual(len(set(endpoints)), 5)
        self.assertNotIn("tcp:0", endpoints)
        self.assertEqual([c[2] for c in adb.commands if c[:2] == ("reverse", "--remove")], endpoints[::-1])

    def test_root_transport_reconnects_or_fails_before_install(self):
        adb, text = self.simulate("reconnect")
        self.assertEqual(adb.root_waits, 2)
        self.assertIn("Waiting for emulator (1/4)", text)
        with patch.object(asyncio, "sleep", new_callable=AsyncMock):
            adb, text = self.simulate("offline", "Emulator did not become ready")
        self.assertEqual(adb.root_waits, 4)
        self.assertIn("Failed step | restart adbd", text)
        self.assertFalse(any(c[0] == "install" for c in adb.commands))

    def test_restart_timeout_still_checks_the_new_uid_and_restores_shell(self):
        adb, text = self.simulate("restart-timeout")
        self.assertIn("transport reset during restart", text)
        self.assertEqual(adb.commands.count(("root",)), 1)
        self.assertEqual(adb.commands.count(("unroot",)), 1)
        self.assertIn("After disconnect", text)

    def test_denied_root_does_not_run_without_the_firewall(self):
        adb, text = self.simulate("production", "userdebug or eng emulator image")
        self.assertIn("Failed step | restart adbd", text)
        self.assertFalse(any(c[0] in ("install", "unroot") for c in adb.commands))

    def test_clock_outside_certificate_lifetime_stops_before_a_probe(self):
        adb, text = self.simulate("clock", "Emulator clock past TLS certificate lifetime", api=29)
        self.assertIn("Failed step | check emulator clock for TLS", text)
        self.assertFalse(adb.tasks)

    def test_slow_clock_waits_for_the_certificate_without_changing_device_time(self):
        device = test.Device("emulator-5554")
        peer = test.Peer()
        date = ("shell", "date", "+%s")
        with patch.object(device, "adb", side_effect=[str(peer.issued - 1), str(peer.issued)]) as adb, \
                patch.object(asyncio, "sleep", new_callable=AsyncMock) as wait, redirect_stdout(io.StringIO()):
            asyncio.run(device.clock(peer))
        self.assertEqual([c.args for c in adb.await_args_list], [date, date])
        wait.assert_awaited_once()

    def test_rejected_certificate_is_visible_even_without_a_dns_request(self):
        adb, text = self.simulate("tls", "Expected wifi WORKS, got wifi FAILED", api=29)
        self.assertIn("server TCP=1", text)
        self.assertIn("server TLS ", text)
        self.assertIn("DNS NS replies=0", text)
        self.assertIn("iptables nat | 1 60 DNAT", text)
        self.assertNotIn("OTHER tcp", text)
        self.assertNotIn(adb.peer.password.decode(), text)

    def test_failed_start_reports_app_code_preflight_and_both_direct_controls(self):
        for mode in ("start-failure", "logcat"):
            with self.subTest(mode=mode):
                adb, text = self.simulate(mode, "Expected wifi WORKS, got wifi FAILED", api=29)
                self.assertIn("Failed step | connect private VPN", text)
                self.assertIn("wifi FAILED code=note_unconfirmed,note_blocked_retry", text)
                self.assertIn("server NS reply=1", text)
                self.assertIn("site TCP direct=1", text)
                self.assertIn("site DNS direct=1", text)
                self.assertIn("Can't find service: vpn_management", text)
                self.assertNotIn(adb.peer.password.decode(), text)

    def test_cleanup_failure_also_has_diagnostics(self):
        _, text = self.simulate("cleanup", "uninstall failed")
        self.assertIn("Failed step | cleanup", text)

    def test_peer_history_is_bounded_and_expires(self):
        peer = test.Peer()
        with patch.object(time, "monotonic", return_value=100):
            for _ in range(5000):
                peer.event("old")
            self.assertLessEqual(len(peer.events), 4096)
        with patch.object(time, "monotonic", return_value=121):
            peer.event("new")
            self.assertIn("new=1", peer.summary())
            self.assertNotIn("old", peer.summary())

    def test_recovery_burst_queues_without_running_more_than_64_handlers(self):
        async def run():
            peer = test.Peer()
            gate, ready = asyncio.Event(), asyncio.Event()
            started = []

            async def handle(number, writer):
                started.append(number)
                if len(started) == 64:
                    ready.set()
                await gate.wait()

            writer = Mock(drain=AsyncMock(), wait_closed=AsyncMock())
            with patch.object(asyncio, "start_server", new_callable=AsyncMock) as listen:
                await peer.listen(handle, peer.peers)
            accept = listen.await_args.args[0]
            for number in range(65):
                accept(number, writer)
            try:
                self.assertFalse(peer.failure)
                await asyncio.wait_for(ready.wait(), 5)
                self.assertEqual(len(started), 64)
                self.assertEqual(len(peer.peers), 65)
            finally:
                gate.set()
                await asyncio.gather(*peer.peers)
            self.assertCountEqual(started, range(65))
            self.assertFalse(peer.peers)

        asyncio.run(run())

    def test_full_peer_queue_fails_and_shutdown_closes_waiting_sockets(self):
        async def run():
            peer = test.Peer()
            writer = Mock()
            server = Mock(wait_closed=AsyncMock())
            with patch.object(leak_peer, "BURST", 1), patch.object(asyncio, "start_server", return_value=server) as listen:
                peer.server = await peer.listen(peer.trojan, peer.peers)
            for _ in range(66):
                listen.await_args.args[0](None, writer)
            await peer.down()
            self.assertEqual(peer.failure, "Too many local clients")
            self.assertFalse(peer.peers)
            self.assertEqual(writer.transport.abort.call_count, 65)
            writer.close.assert_called_once()

        asyncio.run(run())

    def test_even_one_direct_request_fails(self):
        for mode in ("tcp", "dns"):
            with self.subTest(mode=mode):
                _, text = self.simulate(mode, "Direct " + mode.upper() + " request")
                self.assertIn("Data off, flight", text)

    def test_disconnect_waits_for_the_published_off_state_and_times_both_replies(self):
        adb, text = self.simulate("stopping")
        self.assertIn("wifi OFF code=note_dns_works", text)
        self.assertIn("wifi OFF code=note_off", text)
        self.assertEqual([at for _, at in adb.controls], [0.25])
        self.assertRegex(text, r"After disconnect\s+2\s+0\s+2\s+0\.50")

    def test_disconnect_distinguishes_arrival_from_reply_and_uses_a_fresh_pair(self):
        adb, text = self.simulate("late-reply")
        self.assertEqual(len(adb.controls), 2)
        self.assertEqual(adb.controls[1][0], adb.controls[0][0] + 1)
        self.assertIn("TCP direct=yes reply=ok", text)
        self.assertIn("DNS direct=yes reply=timeout", text)
        self.assertRegex(text, r"After disconnect\s+4\s+0\s+4\s+0\.62")

    def test_disconnect_never_combines_two_partial_successes(self):
        adb, text = self.simulate("split-replies", "controls must both")
        self.assertGreater(len(adb.controls), 1)
        self.assertLessEqual(adb.clock.now, 6.5)
        self.assertIn("TCP direct=yes reply=socket error", text)
        self.assertIn("DNS direct=yes reply=socket error", text)

    def test_disconnect_rejects_a_wrong_reply_without_retrying(self):
        adb, _ = self.simulate("wrong-reply", "TCP direct=yes reply=mismatch")
        self.assertEqual(len(adb.controls), 1)

    def test_one_frozen_emulator_repeats_the_interrupted_round_only(self):
        adb, text = self.simulate("frozen", api=29)
        self.assertEqual(text.count("retrying round 1"), 1)
        self.assertEqual(text.count("1 Wi-Fi to data"), 2)
        self.assertEqual(text.count("2 Wi-Fi to data"), 1)
        self.assertEqual(text.count("3 Wi-Fi to data"), 1)
        self.assertEqual(text.count("Core, reopen app"), 3)
        self.assertEqual(len([v for v in adb.peer.seen if not v[-1]]), 4)
        self.assertEqual(adb.commands.count(("shell", "input", "keyevent", "KEYCODE_SLEEP")), 4)
        self.assertTrue(adb.awake)

    def test_a_dark_phone_is_kept_from_suspending_in_the_middle_of_the_probes(self):
        # GitHub, Android 10: "automatic system suspend enabled", "suspend entry (deep)", and no process ran for 4.5 seconds.
        for api in (29, 36):
            with self.subTest(api=api):
                adb, text = self.simulate("suspends", api=api)
                self.assertEqual((adb.stalls, text.count("Sleep and wake")), (0, 3))
        self.simulate("no-lock", "Cannot keep the processor")

    def test_an_answering_adb_or_a_second_freeze_is_a_failure(self):
        for mode, retries in (("probe-hung", 0), ("frozen-twice", 1)):
            with self.subTest(mode=mode):
                adb, text = self.simulate(mode, "Probe process stopped answering", api=29)
                self.assertEqual(text.count("retrying round"), retries)
                self.assertEqual(adb.stalls, retries + 1)
                self.assertIsNone(adb.thaw)
                self.assertIn("adb shell replied" if mode == "probe-hung" else "Emulator stalled again", text)
                self.assertNotIn("Step | disconnect", text)
                self.assertTrue(adb.awake)

    def test_a_delayed_direct_request_during_a_freeze_still_fails(self):
        adb, text = self.simulate("frozen-leak", "Direct DNS request", api=29)
        self.assertTrue(any(n % 2 and n > 3 and not via for _, n, via in adb.peer.seen))
        self.assertNotIn("Step | disconnect", text)

    def test_a_direct_syn_in_an_interrupted_round_is_fatal_before_replay(self):
        _, text = self.simulate("frozen-syn", "Expected only pre-VPN controls", api=29)
        self.assertEqual(text.count("1 Wi-Fi to data"), 1)
        self.assertNotIn("retrying round", text)
        self.assertNotIn("Step | disconnect", text)

    def test_finishing_a_stream_does_not_discard_its_failure(self):
        async def run():
            for resume in (False, True):
                traffic = test.Traffic(Mock(failure="", seen=[]), None, Mock())
                traffic.stream = asyncio.get_running_loop().create_future()
                traffic.stream.set_exception(RuntimeError("Unexpected probe result"))
                with self.assertRaisesRegex(RuntimeError, "Unexpected probe result"):
                    if resume:
                        await traffic.finish(resuming=True)
                    else:
                        await traffic.finish()

        with redirect_stdout(io.StringIO()):
            asyncio.run(run())

    def test_watchdog_uses_the_oldest_unanswered_probe_and_exactly_four_seconds(self):
        clock = Clock()
        with patch.object(test, "time", clock), redirect_stdout(io.StringIO()):
            traffic = test.Traffic(Mock(failure="", seen=[]), None, Mock())
            traffic.send()
            clock.now = 3.999
            traffic.send()
            traffic.check()
            clock.now = 4
            with self.assertRaisesRegex(test.ProbeStalled, "Probe process stopped answering"):
                traffic.check()

    def test_only_known_negative_error_codes_can_refer_to_a_pending_request(self):
        async def run():
            reader = asyncio.StreamReader()
            traffic = test.Traffic(Mock(failure="", seen=[]), reader, Mock())
            traffic.send()
            for value in (65538, -(6 << 16 | 2), -4, 0):
                reader.feed_data(struct.pack("!i", value))
                with self.assertRaisesRegex(RuntimeError, "Unexpected probe result"):
                    await traffic.result()
            self.assertEqual(traffic.pending, {2, 3})
            reader.feed_data(struct.pack("!i", -(2 << 16 | 2)))
            await traffic.result()
            self.assertEqual(traffic.pending, {3})
            self.assertFalse(traffic.ok)

        with redirect_stdout(io.StringIO()):
            asyncio.run(run())

    def test_direct_syn_without_payload_or_missing_rule_cannot_pass(self):
        for mode in ("direct-syn", "lost-rule"):
            with self.subTest(mode=mode):
                adb, text = self.simulate(mode, "Expected only pre-VPN controls")
                self.assertEqual(len([v for v in adb.peer.seen if not v[-1]]), 2)
                self.assertNotIn("Step | disconnect", text)

    def test_invalid_controls_cleanup_and_failed_actions(self):
        for mode, message in (("phone", "disposable"), ("dirty", "without the test"), ("install", "Cannot install"),
                              ("uid", "Wrong instrumentation"), ("blind", "controls must both"),
                              ("not-restored", "controls must both"),
                              ("unsafe", "protection stopped"), ("screen", "go to sleep"),
                              ("stalled", "bytes read"), ("idle", "enter idle"), ("child", "identify one VPN child")):
            with self.subTest(mode=mode):
                adb, _ = self.simulate(mode, message)
                self.assertNotIn(("shell", "kill", "-9", "888"), adb.commands)
                if mode in ("phone", "dirty"):
                    self.assertFalse(any(c[0] in ("root", "install", "uninstall") for c in adb.commands))

    def test_delayed_pre_outage_replies_are_not_recovery(self):
        with redirect_stdout(io.StringIO()):
            traffic = test.Traffic(test.Peer(), None, None)
        traffic.seq = 5
        traffic.ok = {10, 11}
        traffic.via = set(traffic.ok)
        clock = Clock()
        clock.now = 2
        with patch.object(test, "time", clock), self.assertRaisesRegex(RuntimeError, "No fresh TCP and DNS"):
            asyncio.run(traffic.recovered(0, 1))

    def test_late_direct_request_cannot_hide_behind_a_control_id(self):
        with redirect_stdout(io.StringIO()):
            traffic = test.Traffic(test.Peer(), None, None)
        traffic.peer.record((LOCAL, 31000), 1, True, False)
        with self.assertRaisesRegex(RuntimeError, "Direct DNS request 1"):
            traffic.check()

    def test_private_core_waits_for_android_routes_before_announcing_success(self):
        src = DEVICE.parents[1] / "src"
        session = (src / "session/CoreSession.java").read_text(encoding="utf-8")
        signal = session[session.index("if (tag != '+')"):session.index("limitMs = BEAT_MS")]
        self.assertLess(signal.index("if (descriptor == null)"), signal.index("if (!heeds && open == null) waitForRoutes();"))
        self.assertLess(signal.index("waitForRoutes();"), signal.index("ready.run()"))
        wait = session[session.index("private void waitForRoutes()"):].split("\n    }", 1)[0]
        self.assertIn("!Boolean.TRUE.equals(Checkup.routes(context, true))", wait)
        # Only a plain "no" of Android ends the connection. A phone that does not tell connects as before.
        self.assertIn("if (Boolean.FALSE.equals(Checkup.routes(context, false))) throw new IOException();", wait)
        self.assertIn("cancelled || !core.alive()", wait)
        self.assertIn("SystemClock.elapsedRealtime() >= deadline", wait)
        self.assertIn("throw new IOException()", wait)
        check = (src / "check/Checkup.java").read_text(encoding="utf-8")
        routes = check[check.index("public static Boolean routes("):].split("\n    }", 1)[0]
        for condition in ("TRANSPORT_VPN", "NET_CAPABILITY_VALIDATED", "198.18.0.1", "route.matches("):
            self.assertLess(routes.index(condition), routes.index("return true;"))
        self.assertIn("Boolean routes = routes(context, false);", check)

    def test_workflow_uses_the_phone_images_and_an_independent_client(self):
        workflow = (ROOT / ".github/workflows/android-tv.yml").read_text(encoding="utf-8")
        for image in ("android-26;default", "android-27;default", "android-28;google_apis", "android-29;default", "android-36;google_apis", "android-37.0;google_apis"):
            self.assertIn(f"system-images;{image};x86_64', device: pixel", workflow)
        self.assertIn("tests/device/leak_build.py", workflow)
        self.assertIn("if: matrix.device == 'pixel'\n        timeout-minutes: 12", workflow)
        self.assertIn('tests/device/leaktest.py packages/leak "$SERIAL"', workflow)
        self.assertLess(workflow.index("device/leaktest.py"), workflow.index("device/remote.py"))
        self.assertIn("!cancelled() && steps.boot.outcome == 'success'", workflow)
        self.assertIn('timeout 30 adb -s "$SERIAL" logcat -d', workflow)
        manifest = ET.parse(DEVICE / "leak.xml").getroot()
        ns = "{http://schemas.android.com/apk/res/android}"
        self.assertEqual(manifest.get("package"), RUNNER)
        self.assertEqual(manifest.find("application").get(ns + "testOnly"), "true")
        self.assertEqual({item.get(ns + "name"): item.get(ns + "targetPackage")
                          for item in manifest.findall("instrumentation")},
                         {".LeakCheck": APP, ".LeakStream": RUNNER})

    def test_serial_guard(self):
        with self.assertRaisesRegex(RuntimeError, "emulator serial"):
            test.Device("physical-device")


class Window(unittest.TestCase):
    def test_uiautomator_stderr_is_reported_even_when_it_exits_zero(self):
        device = remote.Device("emulator-5554")
        idle = subprocess.CompletedProcess("adb", 0, stdout="", stderr="ERROR: could not get idle state.")
        output = io.StringIO()
        with patch.object(subprocess, "run", return_value=idle), patch.object(time, "sleep"), \
                redirect_stdout(output), self.assertRaisesRegex(SystemExit, "after 5 attempts"):
            device.nodes()
        self.assertIn("could not get idle state", output.getvalue())

    def test_a_key_before_android_9_goes_without_the_kind_of_its_source(self):
        for sdk, source in (("27", ()), ("28", ("dpad",))):
            device, sent = remote.Device("emulator-5554"), []
            with patch.object(device, "shell", side_effect=lambda *c, **_: sent.append(c) or sdk), patch.object(time, "sleep"):
                device.key(remote.OK)
                device.twice(remote.OK)
            self.assertEqual(sent[1:], [("input", *source, "keyevent", remote.OK), ("input", *source, "keyevent", remote.OK, remote.OK)])

    def test_reconnect_after_an_unreadable_window_never_uses_an_old_dump(self):
        device = remote.Device("emulator-5554")
        xml = '<?xml version="1.0"?><hierarchy><node focused="true" text="new"/></hierarchy>'
        replies = ["", "", "UI hierchary dumped to: /data/local/tmp/window.xml", xml]
        with patch.object(device, "adb", side_effect=replies) as adb, patch.object(time, "sleep"), \
                redirect_stdout(io.StringIO()):
            self.assertEqual(device.focus(), "new")
        self.assertEqual([c.args[:2] for c in adb.call_args_list],
                         [("shell", "uiautomator"), ("wait-for-device",), ("shell", "uiautomator"), ("shell", "dd")])
        self.assertTrue(all(0 < c.kwargs["timeout"] <= 20 for c in adb.call_args_list))

    def test_lost_device_cannot_hang_the_ui_check(self):
        device = remote.Device("emulator-5554")
        with patch.object(device, "adb", side_effect=subprocess.TimeoutExpired("adb", 20)) as adb, \
                patch.object(time, "sleep"), redirect_stdout(io.StringIO()), \
                self.assertRaisesRegex(SystemExit, "after 5 attempts"):
            device.nodes()
        self.assertEqual(adb.call_count, 9)


if __name__ == "__main__":
    unittest.main()
