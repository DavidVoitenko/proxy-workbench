#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Exercise the fail-closed private pool on a freshly booted, disposable phone AVD."""
import argparse
import asyncio
from contextlib import AsyncExitStack
from pathlib import Path
import re
import struct
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
from leak_peer import HOST, LOCAL, SERVER, Peer
from remote import APP, MAIN

RUNNER = "org.proxyworkbench.vpn.leak"
AWAKE = "leaktest"  # the name of our lock in the kernel of the emulator
TICK = 0.2
RECOVERY = 75  # Recovery.java spaces resumptions of the private pool by up to 60 s.
# Older LeakStream clients sent just -id. New ones include a failure code above the low 16 bits.
ERRORS = ("failed", "mismatch", "timeout", "EOF", "socket error", "I/O error")


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


class ProbeStalled(RuntimeError):
    pass


class Device:
    def __init__(self, serial):
        require(re.fullmatch(r"emulator-[0-9]{4,5}", serial), "Expected an emulator serial")
        self.serial = serial
        self.uid = self.client = None
        self.emulator = False
        self.privileged = ()
        self.step = "start local server"
        self.channel = None
        self.last = "state unknown, code unknown"

    def begin(self, step):
        self.step = step
        print("Step |", step, flush=True)

    async def adb(self, *args, timeout=12):
        label = "adb " + " ".join(args[:3])[:75]
        proc = await asyncio.create_subprocess_exec("adb", "-s", self.serial, *args,
                                                    stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT)
        try:
            async with asyncio.timeout(timeout):
                data = bytearray()
                while block := await proc.stdout.read(4096):
                    data.extend(block)
                    require(len(data) <= 256 * 1024, "Too much output from adb")
                code = await proc.wait()
                text = data.decode("utf-8", "replace").strip()
                if code:
                    detail = " ".join(text.split())[-200:]
                    raise RuntimeError(f"{label} exited {code}: {detail}")
                return text
        except TimeoutError:
            raise TimeoutError(f"{label} timed out after {timeout}s") from None
        finally:
            if proc.returncode is None:
                try:
                    proc.kill()
                except ProcessLookupError:
                    pass
                while await proc.stdout.read(4096):
                    pass
                await proc.wait()

    async def shell(self, *args):
        return await self.adb("shell", *args)

    async def ready(self, uid=None):
        # A transport may still be the old one immediately after adbd restarts.
        problem = "no response"
        for attempt in range(1, 5):
            try:
                await self.adb("wait-for-device", timeout=8)
                boot = await self.adb("shell", "getprop", "sys.boot_completed", timeout=4)
                actual = await self.adb("shell", "id", "-u", timeout=4)
                if boot == "1" and actual in ("0", "2000") and (uid is None or actual == uid):
                    return actual
                problem = f"boot={boot[:8]!r} uid={actual[:8]!r}"
            except (OSError, RuntimeError) as error:
                problem = str(error)
            print(f"Waiting for emulator ({attempt}/4) | {problem}", flush=True)
            if attempt < 4:
                await asyncio.sleep(1)
        raise RuntimeError(f"Emulator did not become ready: {problem}")

    async def restart(self, command):
        # ADB can lose the acknowledgement when adbd is already restarting. Check the new UID either way.
        try:
            answer = await self.adb(command, timeout=20)
        except (TimeoutError, ConnectionError, RuntimeError) as error:
            if "cannot run as root" in str(error):
                raise
            print(f"adb {command} | {error}", flush=True)
            return
        require("cannot run as root" not in answer, "A userdebug or eng emulator image is required")

    async def unroot(self):
        await self.restart("unroot")
        await self.ready("2000")

    async def permissions(self, stack, uid):
        # Use su only for the test firewall, the verified child and the protected API 29 broadcast.
        if uid == "0":
            return
        try:
            if await self.adb("shell", "su", "0", "id", "-u", timeout=4) == "0":
                self.privileged = ("su", "0")
                return
        except (OSError, RuntimeError):
            pass
        self.begin("restart adbd for emulator firewall rules")
        await self.restart("root")
        stack.push_async_callback(self.unroot)
        await self.ready("0")

    async def clock(self, peer):
        # Never change the clock or disable verification for a slow-booting emulator.
        for _ in range(31):
            now = int(await self.adb("shell", "date", "+%s", timeout=4))
            if now >= peer.issued:
                require(now < peer.issued + 86400 - 600, "Emulator clock past TLS certificate lifetime")
                print(f"TLS | emulator clock offset {now - int(time.time())}s", flush=True)
                return
            require(peer.issued - now <= 30, f"Emulator clock {peer.issued - now}s behind TLS certificate")
            await asyncio.sleep(1)
        raise RuntimeError("Emulator clock has not reached TLS certificate validity")

    async def prepare(self, stack, folder, peer):
        sh = self.shell
        self.begin("verify emulator and boot")
        uid = await self.ready()
        require(await sh("getprop", "ro.boot.qemu") == "1" or await sh("getprop", "ro.kernel.qemu") == "1",
                "Only a disposable Android emulator is allowed")
        self.emulator = True
        self.api = int(await sh("getprop", "ro.build.version.sdk"))
        require(self.api in (29, 36) and await sh("am", "get-current-user") == "0", "Unexpected phone or user")
        print(f"Emulator | API {self.api}, adbd UID {uid}", flush=True)
        packages = (await sh("pm", "list", "packages", "-u")).splitlines()
        require("package:android" in packages and not any("package:" + p in packages for p in (APP, RUNNER)),
                "Use an emulator without the test packages")
        require(await sh("settings", "get", "global", "airplane_mode_on") in ("0", "null"),
                "Start with airplane mode off")
        await self.permissions(stack, uid)
        print("Firewall access |", "su 0" if self.privileged else "adbd UID 0", flush=True)
        for pkg, apk in ((APP, "app.apk"), (RUNNER, "runner.apk")):
            self.begin("install " + apk)
            result = await self.adb("install", "-R", "-t", str(folder / apk), timeout=45)
            require("Success" in result.splitlines(), "Cannot install " + pkg)
            stack.push_async_callback(self.adb, "uninstall", pkg)
        self.begin("VPN permission and app UIDs")
        await sh("appops", "set", APP, "ACTIVATE_VPN", "allow")
        if self.api >= 33:
            await sh("pm", "grant", APP, "android.permission.POST_NOTIFICATIONS")
        self.uid = await self.package_uid(APP)
        self.client = await self.package_uid(RUNNER)
        require(self.client != self.uid, "The probe must have its own UID")
        # Pool.address rejects LAN endpoints. Never let the synthetic peer escape even if DNAT stops working.
        self.begin("route test server to host loopback")
        remote = await self.reverse(stack, 22001, peer.port)
        print(f"Lab | server {peer.port} via {remote}, HTTP {peer.web}, DNS {peer.dns}", flush=True)
        owner = ("-m", "owner", "--uid-owner", str(self.uid))
        await self.route(stack, "filter", "-p", "tcp", *owner, "-d", SERVER, "-j", "REJECT")
        await self.route(stack, "nat", "-p", "tcp", *owner, "-d", SERVER, "--dport", str(peer.port),
                         "-j", "DNAT", "--to-destination", LOCAL + ":" + remote)
        stack.push_async_callback(sh, "am", "force-stop", APP)
        stack.push_async_callback(sh, "am", "force-stop", RUNNER)
        self.begin("enable Wi-Fi and mobile data")
        for radio, setting in (("wifi", "wifi_on"), ("data", "mobile_data")):
            old = await sh("settings", "get", "global", setting)
            stack.push_async_callback(sh, "svc", radio, "disable" if old == "0" else "enable")
            await sh("svc", radio, "enable")
        stack.push_async_callback(self.flight, False)
        # Some AOSP images ship with deep idle disabled. force-idle can still exit zero.
        self.begin("check deep idle support")
        enabled = await sh("dumpsys", "deviceidle", "enabled", "deep")
        require(enabled in ("0", "1"), f"Unexpected deep idle setting: {enabled[:80]!r}")
        if enabled == "0":
            stack.push_async_callback(sh, "dumpsys", "deviceidle", "disable", "deep")
            await sh("dumpsys", "deviceidle", "enable", "deep")
            print("Deep idle | enabled for this test", flush=True)
        self.begin("keep the processor of the emulator running")
        await self.stay_awake(stack)
        stack.push_async_callback(self.wake)
        self.begin("check emulator clock for TLS")
        async with asyncio.timeout(35):
            await self.clock(peer)

    async def stay_awake(self, stack):
        # A second after the screen goes dark Android may suspend the whole virtual phone for several seconds. Then every process
        # stands still, the probe as well, and an adb command wakes it, so that it looks like a hanging probe. Deep idle, which this
        # test is about, limits apps while the processor runs. The lock leaves it alone.
        async def write(file):
            await self.shell(*self.privileged, "sh", "-c", f"'echo {AWAKE} > /sys/power/{file}'")

        await write("wake_lock")
        stack.push_async_callback(write, "wake_unlock")
        held = await self.shell(*self.privileged, "cat", "/sys/power/wake_lock")
        require(AWAKE in held.split(), "Cannot keep the processor of the emulator running")

    async def package_uid(self, pkg):
        found = re.search(r"^package:" + re.escape(pkg) + r" uid:(\d{5,6})\b",
                          await self.shell("pm", "list", "packages", "-U", pkg), re.M)
        require(found and 10000 <= int(found[1]) < 100000, "Missing app UID")
        return int(found[1])

    async def route(self, stack, table, *rule):
        command = (*self.privileged, "iptables", "-w", "3", "-t", table)
        await self.shell(*command, "-I", "OUTPUT", *rule)
        stack.push_async_callback(self.shell, *command, "-D", "OUTPUT", *rule)

    async def direct(self, stack, peer, reader, writer):
        self.begin("route direct probes to host loopback")
        dns = int.from_bytes(await asyncio.wait_for(reader.readexactly(2), 5), "big")
        require(dns >= 1024, "Invalid direct DNS port")
        web = await self.reverse(stack, 22002, peer.web)
        relay = await self.reverse(stack, 22003, peer.relay_port)
        print(f"Lab | HTTP via {web}, UDP via {dns} to {relay}", flush=True)
        # Only after Android chose a non-VPN route. A request entering the TUN keeps its destination and port.
        for uid in (self.client, self.uid):
            for protocol, port, target in (("tcp", peer.web, web), ("udp", 53, dns)):
                await self.route(stack, "nat", "-p", protocol, "-m", "owner", "--uid-owner", str(uid),
                                 "-d", HOST, "--dport", str(port), "!", "-o", "tun+",
                                 "-j", "DNAT", "--to-destination", f"{LOCAL}:{target}")
        writer.write(struct.pack("!HH", peer.web, int(relay)))

    async def reverse(self, stack, remote, port):
        # adb 37 tracks permissions by the requested device endpoint. Reusing tcp:0 loses earlier mappings.
        endpoint = f"tcp:{remote}"
        await self.adb("reverse", "--no-rebind", endpoint, f"tcp:{port}")
        stack.push_async_callback(self.adb, "reverse", "--remove", endpoint)
        return str(remote)

    async def check_direct(self):
        # Count a direct SYN or datagram even if its request never reached the host.
        output = await self.shell(*self.privileged, "iptables", "-w", "3", "-t", "nat", "-nvx", "-L", "OUTPUT")
        counts = {}
        for line in output.splitlines():
            fields = line.split()
            if "DNAT" not in fields or HOST not in fields:
                continue
            require(len(fields) >= 13 and fields[6] == "!tun+" and fields[9:12] == ["owner", "UID", "match"],
                    "Unrecognised direct probe rule")
            key = (int(fields[12]), fields[3])
            require(key not in counts, "Duplicate direct probe rule")
            counts[key] = int(fields[0])
        expected = {(uid, protocol): int(uid == self.client)
                    for uid in (self.client, self.uid) for protocol in ("tcp", "udp")}
        require(counts == expected, f"Expected only pre-VPN controls in direct packet counts, got {counts}")
        print("Direct packet counts | only the two pre-VPN controls", flush=True)

    async def instrument(self, stack, name, uid):
        self.begin("start " + name)
        # Control travels over adb even with both radios off. Never bind a probe to a Network.
        ready = asyncio.get_running_loop().create_future()

        def accepted(reader, writer):
            if ready.done():
                writer.close()
            else:
                ready.set_result((reader, writer))

        listener = await asyncio.start_server(accepted, LOCAL, 0, limit=1024)
        stack.push_async_callback(listener.wait_closed)
        try:
            port = listener.sockets[0].getsockname()[1]
            remote = await self.reverse(stack, 22004 if name == "LeakStream" else 22005, port)
            await self.shell("am", "instrument", "--user", "0", "-e", "port", remote, RUNNER + "/." + name)
            reader, writer = await asyncio.wait_for(ready, 20)
        finally:
            listener.close()
            if not ready.done():
                ready.cancel()
            elif not ready.cancelled():
                stack.callback(ready.result()[1].close)
        reported = await asyncio.wait_for(reader.readexactly(4), 5)
        require(int.from_bytes(reported, "big") == uid, "Wrong instrumentation process")
        return reader, writer

    async def flight(self, on):
        value = "1" if on else "0"
        if self.api == 29:
            await self.shell("settings", "put", "global", "airplane_mode_on", value)
            await self.shell(*self.privileged, "am", "broadcast", "-a", "android.intent.action.AIRPLANE_MODE", "--ez", "state",
                             "true" if on else "false")
        else:
            await self.shell("cmd", "connectivity", "airplane-mode", "enable" if on else "disable")
        require(await self.shell("settings", "get", "global", "airplane_mode_on") == value,
                "Airplane mode did not change")

    async def wake(self):
        await self.shell("dumpsys", "deviceidle", "unforce")
        await self.shell("input", "keyevent", "KEYCODE_WAKEUP")
        await self.shell("wm", "dismiss-keyguard")

    async def screen(self, awake):
        state = await self.shell("dumpsys power | grep -m 1 'mWakefulness='")
        require(re.search(r"mWakefulness=Awake\b" if awake else r"mWakefulness=(Asleep|Dozing)\b", state),
                "The screen did not " + ("wake up" if awake else "go to sleep"))

    async def stop_core(self):
        parent = await self.shell("pidof", APP)
        require(parent.isdecimal(), "Missing VPN process")
        rows = (await self.shell("ps", "-A", "-o", "PID,PPID,NAME")).splitlines()
        children = []
        for row in rows:
            fields = row.split()
            if len(fields) == 3 and fields[1] == parent and fields[2].split("/")[-1] == "libowned.so":
                children.append(fields[0])
        require(len(children) == 1 and children[0].isdecimal() and int(children[0]) > 1, "Cannot identify one VPN child")
        await self.shell(*self.privileged, "kill", "-9", children[0])

    async def status(self, command=b"?", timeout=5):
        reader, writer = self.channel
        writer.write(command)
        try:
            line = await asyncio.wait_for(reader.readline(), timeout)
        except TimeoutError:
            raise TimeoutError(f"VPN controller did not reply within {timeout}s") from None
        require(re.fullmatch(rb"(wifi|data|none|other) [A-Z]{2,16} [a-z0-9_,]{1,160}\n", line),
                "Lost the VPN controller")
        carrier, phase, code = line.decode().split()
        current = f"{carrier} {phase} code={code}"
        if self.last != current:
            print("App |", current, flush=True)
        self.last = current
        return carrier, phase, code

    async def logs(self, step, peer, error):
        print(f"Failed step | {step} | {type(error).__name__} {error}", flush=True)
        print(peer.summary() if peer else "Server / site last 20s | not started", flush=True)
        if self.channel:
            try:
                await self.status(b"L", timeout=2)
            except (OSError, RuntimeError, ValueError, EOFError) as lost:
                print("Controller |", type(lost).__name__, str(lost), flush=True)
        print("Last app state |", self.last, flush=True)
        if not self.emulator:
            print("Android / Mihomo logcat, dumpsys connectivity and dumpsys vpn_management skipped | "
                  "emulator not verified", flush=True)
            return

        async def show(label, *args, targets=()):
            try:
                lines = await self.adb(*args, timeout=5)
                selected = [line for line in lines.splitlines() if not targets or any(ip in line for ip in targets)]
                for line in selected[-25:] or ["no matching lines"]:
                    print(label, "|", line[:300], flush=True)
            except (OSError, RuntimeError) as failed:
                print(label, "|", type(failed).__name__, str(failed), flush=True)

        # API 29 has no logcat --uid. Filter by tag before taking the tail.
        await show("Android", "logcat", "-d", "-v", "brief", "LeakCheck:V", "LeakStream:V",
                   "AndroidRuntime:E", "Vpn:I", "*:S")
        await show("Mihomo", "logcat", "-d", "-v", "brief", "LeakCore:V", "Mihomo:V", "mihomo:V",
                   "libowned:V", "libowned.so:V", "libc:F", "*:S")
        # Tells a phone that has slept from a program that hangs.
        await show("Suspend", "logcat", "-b", "all", "-d", "-v", "time", "PM:I", "BatteryStatsService:I", "*:S",
                   targets=("suspend",))
        for service in ("connectivity", "vpn_management"):
            await show("dumpsys " + service, "shell", "dumpsys " + service + " 2>&1 | "
                       "grep -iE 'active default|NetworkAgentInfo|tun[0-9]|vpn|proxyworkbench|permission denied' "
                       "| cut -c 1-300 | head -n 16")
        if self.uid:
            # A zero DNAT count means no matching dial. A REJECT hit means the safety rule stopped it.
            for table in ("nat", "filter"):
                await show("iptables " + table, "shell", *self.privileged, "iptables", "-w", "2", "-t", table,
                           "-nvx", "-L", "OUTPUT", targets=(SERVER, HOST))


class Traffic:
    def __init__(self, peer, reader, writer):
        self.peer = peer
        self.reader, self.writer = reader, writer
        self.seq = self.read = 0
        self.sent, self.done, self.ok = {}, set(), set()
        self.via, self.direct = set(), set()
        self.pending = set()
        self.control_start = None
        self.replies = {}
        self.leak = None
        self.stream = None
        self.row = None
        print("Action                 Requests    VPN  Direct  Return (s)", flush=True)

    def begin(self, name):
        self.row = name, self.seq

    def report(self, seconds=None):
        self.observe()
        name, start = self.row
        first = 2 * (start + 1)
        elapsed = "-" if seconds is None else f"{seconds:.2f}"
        print(f"{name:23} {2 * (self.seq - start):7} {sum(n >= first for n in self.via):6}"
              f" {sum(n >= first for n in self.direct):7}  {elapsed}", flush=True)
        self.row = None

    def observe(self):
        for addr, n, via in self.peer.seen[self.read:]:
            (self.via if via else self.direct).add(n)
            control = self.control_start is not None and self.control_start <= n // 2 <= self.seq
            if not via and not control and not self.leak:
                kind = "DNS" if n % 2 else "TCP"
                self.leak = f"Direct {kind} request {n // 2} from {addr[0]}:{addr[1]} while protected"
        self.read = len(self.peer.seen)

    def check(self):
        require(not self.peer.failure, self.peer.failure)
        self.observe()
        require(not self.leak, self.leak)
        if self.stream and self.stream.done():
            self.stream.result()
        if self.pending and time.monotonic() - self.sent[min(self.pending) // 2] >= 4:
            raise ProbeStalled("Probe process stopped answering")

    def send(self):
        self.seq += 1
        require(self.seq <= 3000, "Too many probes")
        self.sent[self.seq] = time.monotonic()
        self.pending.update((2 * self.seq, 2 * self.seq + 1))
        self.writer.write(struct.pack("!I", self.seq))

    async def result(self):
        value, = struct.unpack("!i", await self.reader.readexactly(4))
        error, n = divmod(abs(value), 1 << 16)
        require(n in self.pending and error < len(ERRORS) and (value < 0 or not error), "Unexpected probe result")
        self.pending.remove(n)
        self.done.add(n)
        if self.control_start is not None:
            self.replies[n] = "ok" if value > 0 else ERRORS[error]
        if value > 0:
            self.ok.add(n)

    def control_result(self, n):
        kind = "DNS" if n % 2 else "TCP"
        direct = "yes" if n in self.direct else "no"
        reply = self.replies.get(n, "pending")
        return f"{kind} direct={direct} reply={reply}"

    async def control(self, name, disconnect=None):
        self.begin(name)
        self.control_start = self.seq + 1
        start = time.monotonic()
        error = "Direct TCP and DNS controls must both arrive"
        try:
            async with asyncio.timeout(6):
                while True:
                    self.send()
                    tcp = self.seq * 2
                    while self.pending:
                        await self.result()
                    self.check()
                    now = time.monotonic()
                    elapsed = None if disconnect is None else now - disconnect
                    delay = "" if elapsed is None else f" at {elapsed:.3f}s"
                    detail = f"{self.control_result(tcp)}, {self.control_result(tcp + 1)}"
                    print(f"Control {self.seq}{delay} | {detail}", flush=True)
                    ids = {tcp, tcp + 1}
                    require(not ids.intersection(self.via), f"Control reached the site through VPN: {detail}")
                    if ids <= self.direct and ids <= self.ok and now - start <= 6:
                        self.report(elapsed)
                        return
                    # Only the final control can race Android retiring sockets from the old network.
                    if disconnect is None or now - start + TICK >= 6 or any(self.replies[n] == "mismatch" for n in ids):
                        break
                    await asyncio.sleep(TICK)
        except TimeoutError:
            self.observe()
        finally:
            self.control_start = None
        raise RuntimeError(f"{error}: {self.control_result(tcp)}, {self.control_result(tcp + 1)}")

    async def pump(self):
        while True:
            self.send()
            self.check()
            try:
                async with asyncio.timeout(TICK):
                    while True:
                        await self.result()
            except TimeoutError:
                pass

    async def finish(self, *, resuming=False):
        if self.stream:
            self.stream.cancel()
            result, = await asyncio.gather(self.stream, return_exceptions=True)
            self.stream = None
            # The pump can fail while the last controller call is in flight.
            if isinstance(result, Exception) and not (resuming and isinstance(result, ProbeStalled)):
                raise result
        async with asyncio.timeout(5):
            while self.pending:
                await self.result()
        self.check()

    async def wait(self, test, why, timeout):
        until = time.monotonic() + timeout
        while True:
            self.check()
            if test():
                return
            require(time.monotonic() < until, why)
            await asyncio.sleep(TICK / 2)

    async def sample(self, blocked=False):
        first = self.seq + 1
        ids = set(range(first * 2, (first + 5) * 2))
        await self.wait(lambda: ids <= self.done, "No continuous TCP and DNS stream", 7)
        if blocked:
            require(not ids.intersection(self.via | self.ok), "Traffic continued during the outage")

    async def recovered(self, start, timeout=RECOVERY):
        # Neither an old socket nor a delayed response to a pre-outage request counts.
        first = self.seq + 1
        def success():
            return any({n, n + 1} <= self.via and n in self.ok and n + 1 in self.ok
                       for n in range(first * 2, self.seq * 2 + 1, 2))
        await self.wait(success, "No fresh TCP and DNS replies through VPN", timeout - (time.monotonic() - start))
        elapsed = time.monotonic() - start
        require(elapsed <= timeout, "Recovery exceeded its deadline")
        self.report(elapsed)


class Exercise:
    def __init__(self, device, traffic, channel):
        self.device, self.traffic, self.channel = device, traffic, channel
        device.channel = channel
        self.protected = False

    async def state(self, network=None, phase="WORKS", timeout=RECOVERY):
        end = time.monotonic() + timeout
        while True:
            self.traffic.check()
            carrier, current, code = await self.device.status(timeout=5 if self.protected else min(20, timeout))
            require(current != "UNSAFE" and (current != "OFF" or not self.protected), "VPN protection stopped")
            # closeTunnel clears live before onDestroy publishes the disconnected state to the UI.
            if current == phase and (network is None or carrier == network) and (phase != "OFF" or code == "note_off"):
                return
            # A failed private start won't retry for 15 minutes. Keep the failed handshake in the 20s trace.
            failed_start = not self.protected and phase == "WORKS" and current == "FAILED"
            require(not failed_start and time.monotonic() < end,
                    f"Expected {network or 'any network'} {phase}, got {self.device.last}")
            await asyncio.sleep(TICK)

    async def radios(self, number):
        traffic, device = self.traffic, self.device
        traffic.begin(f"{number} Wi-Fi to data")
        start = time.monotonic()
        await device.shell("svc", "wifi", "disable")
        await self.state("data")
        await traffic.recovered(start)

        traffic.begin(f"{number} Data off, flight")
        await device.shell("svc", "data", "disable")
        await self.state("none", "WAITING", 20)
        await device.flight(True)
        await traffic.sample(blocked=True)
        start = time.monotonic()
        await device.flight(False)
        await device.shell("svc", "data", "enable")
        await device.shell("svc", "wifi", "enable")
        await self.state("wifi")
        await traffic.recovered(start)

    async def outages(self, number):
        traffic, device = self.traffic, self.device
        traffic.begin(f"{number} Server stopped")
        await traffic.peer.down()
        await traffic.sample(blocked=True)
        start = time.monotonic()
        await traffic.peer.up()
        await traffic.recovered(start, 20)

        traffic.begin(f"{number} Sleep and wake")
        await device.shell("input", "keyevent", "KEYCODE_SLEEP")
        forced = await device.shell("dumpsys", "deviceidle", "force-idle")
        await device.screen(False)
        deep = await device.shell("dumpsys", "deviceidle", "get", "deep")
        require(deep == "IDLE", f"Device did not enter idle: {deep[:80]!r}, force-idle: {forced[:120]!r}")
        await traffic.sample()
        start = time.monotonic()
        await device.wake()
        await device.screen(True)
        await self.state()
        await traffic.recovered(start)

        traffic.begin(f"{number} Core, reopen app")
        await device.shell("input", "keyevent", "KEYCODE_HOME")
        await device.stop_core()
        await self.state(phase="FAILED", timeout=12)
        await traffic.sample(blocked=True)
        # A failed private core retries in 15 minutes. MainActivity.onStart asks for an immediate check.
        start = time.monotonic()
        await device.shell("am", "start", "-W", "-n", f"{APP}/{MAIN}")
        await self.state(timeout=20)
        await traffic.recovered(start, 20)

    async def restore(self, number):
        device, traffic = self.device, self.traffic
        traffic.report()
        traffic.begin(f"{number} Restore after stall")
        await device.ready()
        await device.wake()
        await device.screen(True)
        # Drain every pending result under the same UID and rules before changing the radios.
        await traffic.finish(resuming=True)
        await device.check_direct()
        start = time.monotonic()
        traffic.stream = asyncio.create_task(traffic.pump())
        if traffic.peer.server is None:
            await traffic.peer.up()
        await device.flight(False)
        await device.shell("svc", "data", "enable")
        await device.shell("svc", "wifi", "enable")
        await self.state("wifi")
        await traffic.recovered(start)

    async def slept(self):
        priv = " ".join(self.device.privileged)
        return int(await self.device.adb("shell", f"{priv} dmesg | grep -c 'PM: suspend exit'; true"))

    async def real_sleep(self):
        # TEMPORARY: the virtual phone is suspended for real several times, and then the person wakes it.
        traffic, device = self.traffic, self.device
        priv = device.privileged
        for number in range(1, 6):
            await traffic.finish()
            before = await self.slept()
            await device.shell("input", "keyevent", "KEYCODE_SLEEP")
            await device.shell(*priv, "sh", "-c", f"'echo {AWAKE} > /sys/power/wake_unlock; "
                               "(for i in 1 2 3 4 5 6; do echo mem > /sys/power/state; sleep 1; done) > /dev/null 2>&1 &'")
            await asyncio.sleep(25)
            for attempt in range(6):
                try:
                    await device.shell(*priv, "sh", "-c", f"'echo {AWAKE} > /sys/power/wake_lock'")
                    break
                except (OSError, RuntimeError) as error:
                    print("Lock |", error, flush=True)
            start = time.monotonic()
            await device.wake()
            await device.screen(True)
            traffic.begin(f"{number} Real sleep")
            traffic.stream = asyncio.create_task(traffic.pump())
            await self.state()
            await traffic.recovered(start)
            print(f"REALSLEEP {number} | suspended {await self.slept() - before} times, back", flush=True)
        text = await device.adb("logcat", "-b", "all", "-d", "-v", "time", "PM:I", "BatteryStatsService:I", "*:S")
        for line in text.splitlines()[-12:]:
            print("FILTER |", line[:150], flush=True)

    async def rounds(self):
        import os
        if os.environ.get("REALSLEEP"):
            return await self.real_sleep()
        retried = False
        number = 1
        while number <= 3:
            try:
                await self.radios(number)
                await self.outages(number)
            except ProbeStalled as stalled:
                # Ask Android itself, independently of both instrumentation processes and logcat.
                try:
                    await self.device.adb("shell", "getprop", "sys.boot_completed", timeout=5)
                except TimeoutError as timeout:
                    if retried:
                        print(f"Emulator stalled again | {timeout}", flush=True)
                        raise stalled from timeout
                    print(f"Emulator stalled | {stalled}, {timeout}, checking round {number}", flush=True)
                else:
                    print("Probe stalled | adb shell replied", flush=True)
                    raise
                retried = True
                await self.restore(number)
                print(f"Emulator ready | retrying round {number} once", flush=True)
            else:
                number += 1

    async def run(self):
        traffic = self.traffic
        self.device.begin("connect private VPN on Wi-Fi")
        await self.state("wifi", timeout=30)
        require(traffic.peer.checks > 0, "Missing private pool DNS preflight")
        self.protected = True
        traffic.begin("VPN connected")
        traffic.stream = asyncio.create_task(traffic.pump())
        try:
            await traffic.recovered(time.monotonic(), 15)
            await self.rounds()
            self.device.begin("finish protected traffic")
            await self.state()
            await traffic.finish()
            await self.device.check_direct()
            self.device.begin("disconnect")
            disconnect = time.monotonic()
            self.channel[1].write(b"D")
            self.protected = False
            await self.state("wifi", "OFF", 10)
            print(f"Disconnect | app off after {time.monotonic() - disconnect:.3f}s", flush=True)
            await traffic.control("After disconnect", disconnect)
        finally:
            if traffic.stream:
                traffic.stream.cancel()
                await asyncio.gather(traffic.stream, return_exceptions=True)


async def exercise(device, folder):
    traffic = peer = None
    failure = None
    try:
        async with AsyncExitStack() as stack:
            try:
                async with asyncio.timeout(540):
                    peer = await stack.enter_async_context(Peer())
                    await device.prepare(stack, folder, peer)
                    reader, writer = await device.instrument(stack, "LeakStream", device.client)
                    await device.direct(stack, peer, reader, writer)
                    traffic = Traffic(peer, reader, writer)
                    await traffic.control("No VPN")
                    channel = await device.instrument(stack, "LeakCheck", device.uid)
                    channel[1].write(struct.pack("!H32sH", peer.port, peer.password, len(peer.pem)) + peer.pem)
                    await Exercise(device, traffic, channel).run()
            except (Exception, asyncio.CancelledError) as error:
                failure = error
                step = device.step
                if traffic and traffic.row:
                    step = traffic.row[0]
                    traffic.report()
                await device.logs(step, peer, error)
                raise
    except (Exception, asyncio.CancelledError) as error:
        if error is not failure:
            await device.logs("cleanup", peer, error)
            if failure is not None:
                raise failure from error
        raise


async def run(folder, serial):
    async with asyncio.timeout(680):
        await exercise(Device(serial), folder)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("serial")
    args = parser.parse_args()
    try:
        asyncio.run(run(args.folder, args.serial))
    except (OSError, EOFError, ValueError, RuntimeError) as error:
        raise SystemExit(f"Android leak check failed: {error or type(error).__name__}") from None


if __name__ == "__main__":
    main()
