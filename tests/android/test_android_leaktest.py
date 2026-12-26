# SPDX-License-Identifier: GPL-3.0-only
"""Run the AVD check offline. Only adb and the two Android processes are simulated."""
import asyncio
from contextlib import redirect_stdout
import hashlib
import io
from pathlib import Path
import socket
import ssl
import struct
import subprocess
import sys
import time
import unittest
from unittest.mock import AsyncMock, patch
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[2]
DEVICE = ROOT / "native/android-vpn/tests/device"
with patch.object(sys, "path", [str(DEVICE)] + sys.path):
    import leaktest as test
    import remote
    from leak_peer import address, DNS, HOST, LOCAL, SERVER

APP, RUNNER = test.APP, test.RUNNER


class Adb:
    def __init__(self, mode, api=36):
        self.mode, self.api = mode, api
        self.commands = []
        self.network, self.phase = "wifi", "OFF"
        self.tunnel = None
        self.tasks = []
        self.installed, self.ports, self.rules = [], set(), set()
        self.flight = False
        self.awake = True
        self.rooted = False
        self.root_waits = 0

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
                self.ports.remove(args[2])
                return ""
            self.ports.add(args[2])
            return args[2].split(":")[1]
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
        if cmd.startswith("getprop ro.") and cmd.endswith("qemu"):
            return "0" if self.mode == "phone" else "1"
        if cmd.startswith("pm list packages -U"):
            pkg = args[-1]
            return f"package:{pkg} uid:{10001 if pkg == APP else 10002}"
        if args[1] == "iptables":
            if "-L" in args:
                return (f"1 60 DNAT tcp -- * * 0.0.0.0/0 {SERVER} owner UID match 10001 to:{HOST}:12345\n"
                        "10 600 OTHER tcp -- * * 0.0.0.0/0 0.0.0.0/0")
            if args[6] == "-I":
                self.rules.add(args[7:])
            else:
                self.rules.remove(args[7:])
            return ""
        if cmd.startswith("am instrument"):
            app = cmd.endswith(".LeakCheck")
            reader, writer = await asyncio.open_connection(LOCAL, int(args[-2]))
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
            "dumpsys deviceidle force-idle": "OK",
            "dumpsys deviceidle get deep": "ACTIVE" if self.mode == "idle" else "IDLE",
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
                    continue
                code = "note_unconfirmed,note_blocked_retry" if self.phase == "FAILED" else "note_test"
                writer.write(f"{self.network} {self.phase} {code}\n".encode())
        finally:
            writer.close()

    async def attempt(self, seq, udp):
        direct = not self.tunnel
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
                loop = asyncio.get_running_loop()
                with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
                    sock.setblocking(False)
                    await loop.sock_connect(sock, (LOCAL, self.peer.dns))
                    await loop.sock_sendall(sock, query)
                    answer = await loop.sock_recv(sock, 512)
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
            self.web = int.from_bytes(await reader.readexactly(2), "big")
            while seq := int.from_bytes(await reader.read(4), "big"):
                for udp in (False, True):
                    try:
                        ok = await self.attempt(seq, udp)
                    except (OSError, EOFError):
                        ok = False
                    writer.write(struct.pack("!i", (2 * seq + udp) * (1 if ok else -1)))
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
                patch.object(sys, "argv", ["leaktest.py", "packages/leak", "emulator-5554"]), redirect_stdout(output):
            if message:
                with self.assertRaisesRegex(SystemExit, message):
                    test.main()
            else:
                test.main()
        self.assertFalse(adb.installed or adb.ports or adb.rules or adb.flight or adb.rooted)
        self.assertFalse(adb.peer.clients or adb.peer.peers or adb.peer.server)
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

    def test_both_phones_real_tcp_udp_tls_and_three_cycles(self):
        for api in (29, 36):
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
        self.assertEqual(sum(c[:4] == ("shell", "su", "0", "iptables") for c in adb.commands), 8)
        self.assertEqual(sum(c[:3] == ("shell", "am", "instrument") for c in adb.commands), 2)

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

    def test_even_one_direct_request_fails(self):
        for mode in ("tcp", "dns"):
            with self.subTest(mode=mode):
                _, text = self.simulate(mode, "Direct " + mode.upper() + " request")
                self.assertIn("Data off, flight", text)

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
        with self.assertRaisesRegex(RuntimeError, "No fresh TCP and DNS"):
            asyncio.run(traffic.recovered(0, 1))

    def test_late_direct_request_cannot_hide_behind_a_control_id(self):
        with redirect_stdout(io.StringIO()):
            traffic = test.Traffic(test.Peer(), None, None)
        traffic.peer.record((LOCAL, 31000), 1, True, False)
        with self.assertRaisesRegex(RuntimeError, "Direct DNS request 1"):
            traffic.check()

    def test_workflow_uses_the_two_phone_images_and_an_independent_client(self):
        workflow = (ROOT / ".github/workflows/android-tv.yml").read_text(encoding="utf-8")
        for image in ("android-29;default", "android-36;google_apis"):
            self.assertIn(f"system-images;{image};x86_64', device: pixel", workflow)
        self.assertIn("tests/device/leak_build.py", workflow)
        self.assertIn("if: matrix.device == 'pixel'\n        timeout-minutes: 12", workflow)
        self.assertIn('tests/device/leaktest.py packages/leak "$SERIAL"', workflow)
        self.assertLess(workflow.index("device/leaktest.py"), workflow.index("device/remote.py"))
        self.assertIn("!cancelled() && steps.boot.outcome == 'success'", workflow)
        self.assertIn("while (( SECONDS < deadline )); do", workflow)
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

    def test_reconnect_after_an_unreadable_window_never_uses_an_old_dump(self):
        device = remote.Device("emulator-5554")
        xml = '<?xml version="1.0"?><hierarchy><node focused="true" text="new"/></hierarchy>'
        replies = ["", "", "UI hierchary dumped to: /data/local/tmp/window.xml", xml]
        with patch.object(device, "adb", side_effect=replies) as adb, patch.object(time, "sleep"), \
                redirect_stdout(io.StringIO()):
            self.assertEqual(device.focus(), "new")
        self.assertEqual([c.args[:2] for c in adb.call_args_list],
                         [("shell", "uiautomator"), ("wait-for-device",), ("shell", "uiautomator"), ("shell", "head")])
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
