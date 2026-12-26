#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Exercise the fail-closed private pool on a disposable phone AVD. Run after remote.py."""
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
TICK = 0.2
RECOVERY = 75  # Recovery.java spaces resumptions of the private pool by up to 60 s.


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


class Device:
    def __init__(self, serial):
        require(re.fullmatch(r"emulator-[0-9]{4,5}", serial), "Expected an emulator serial")
        self.serial = serial
        self.uid = self.client = None

    async def adb(self, *args, timeout=12):
        proc = await asyncio.create_subprocess_exec("adb", "-s", self.serial, *args,
                                                    stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT)
        try:
            async with asyncio.timeout(timeout):
                data = bytearray()
                while block := await proc.stdout.read(4096):
                    data.extend(block)
                    require(len(data) <= 256 * 1024, "Too much output from adb")
                require(await proc.wait() == 0, f"adb {' '.join(args[:3])} failed")
                return data.decode("utf-8", "replace").strip()
        finally:
            if proc.returncode is None:
                proc.kill()
                await proc.communicate()

    async def shell(self, *args):
        return await self.adb("shell", *args)

    async def prepare(self, stack, folder, peer):
        sh = self.shell
        require(await sh("getprop", "ro.boot.qemu") == "1" or await sh("getprop", "ro.kernel.qemu") == "1",
                "Only a disposable Android emulator is allowed")
        self.api = int(await sh("getprop", "ro.build.version.sdk"))
        require(self.api in (29, 36) and await sh("am", "get-current-user") == "0", "Unexpected phone or user")
        packages = (await sh("pm", "list", "packages", "-u")).splitlines()
        require("package:android" in packages and not any("package:" + p in packages for p in (APP, RUNNER)),
                "Use an emulator without the test packages")
        require(await sh("settings", "get", "global", "airplane_mode_on") in ("0", "null"),
                "Start with airplane mode off")
        if await sh("id", "-u") != "0":
            await self.adb("root")
            stack.push_async_callback(self.adb, "unroot")
            await self.adb("wait-for-device")
            require(await sh("id", "-u") == "0", "A userdebug image is required")
        for pkg, apk in ((APP, "app.apk"), (RUNNER, "runner.apk")):
            result = await self.adb("install", "-R", "-t", str(folder / apk), timeout=45)
            require("Success" in result.splitlines(), "Cannot install " + pkg)
            stack.push_async_callback(self.adb, "uninstall", pkg)
        await sh("appops", "set", APP, "ACTIVATE_VPN", "allow")
        if self.api >= 33:
            await sh("pm", "grant", APP, "android.permission.POST_NOTIFICATIONS")
        self.uid = await self.package_uid(APP)
        self.client = await self.package_uid(RUNNER)
        require(self.client != self.uid, "The probe must have its own UID")
        # Pool.address rejects LAN endpoints. Never let the synthetic peer escape even if DNAT stops working.
        # Direct DNS needs a high host port. Packets entering the TUN keep port 53.
        async def route(table, *rule):
            await sh("iptables", "-w", "3", "-t", table, "-I", "OUTPUT", *rule)
            stack.push_async_callback(sh, "iptables", "-w", "3", "-t", table, "-D", "OUTPUT", *rule)

        owner = ("-m", "owner", "--uid-owner", str(self.uid))
        await route("filter", "-p", "tcp", *owner, "-d", SERVER, "-j", "REJECT")
        await route("nat", "-p", "tcp", *owner, "-d", SERVER, "--dport", str(peer.port),
                    "-j", "DNAT", "--to-destination", HOST + ":" + str(peer.port))
        for uid in (self.client, self.uid):  # Catch a direct dial by either the client or the core.
            await route("nat", "-p", "udp", "-m", "owner", "--uid-owner", str(uid), "-d", HOST, "--dport", "53",
                        "!", "-o", "tun+", "-j", "DNAT", "--to-destination", HOST + ":" + str(peer.dns))
        stack.push_async_callback(sh, "am", "force-stop", APP)
        stack.push_async_callback(sh, "am", "force-stop", RUNNER)
        for radio, setting in (("wifi", "wifi_on"), ("data", "mobile_data")):
            old = await sh("settings", "get", "global", setting)
            stack.push_async_callback(sh, "svc", radio, "disable" if old == "0" else "enable")
            await sh("svc", radio, "enable")
        stack.push_async_callback(self.flight, False)
        stack.push_async_callback(self.wake)

    async def package_uid(self, pkg):
        found = re.search(r"^package:" + re.escape(pkg) + r" uid:(\d{5,6})\b",
                          await self.shell("pm", "list", "packages", "-U", pkg), re.M)
        require(found and 10000 <= int(found[1]) < 100000, "Missing app UID")
        return int(found[1])

    async def instrument(self, stack, name, uid):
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
            remote = await self.adb("reverse", "tcp:0", f"tcp:{port}")
            require(remote.isdecimal() and 1024 <= int(remote) <= 65535, "adb reverse failed")
            stack.push_async_callback(self.adb, "reverse", "--remove", "tcp:" + remote)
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
            await self.shell("am", "broadcast", "-a", "android.intent.action.AIRPLANE_MODE", "--ez", "state",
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
        await self.shell("kill", "-9", children[0])

    async def logs(self):
        if self.uid and self.client:
            try:
                lines = await self.adb("logcat", "-d", f"--uid={self.uid},{self.client}", "-t", "40", timeout=5)
                for line in lines.splitlines()[-25:]:
                    print("Android |", line[:300], flush=True)
            except (OSError, RuntimeError, TimeoutError):
                print("logcat unavailable", flush=True)


class Traffic:
    def __init__(self, peer, reader, writer):
        self.peer = peer
        self.reader, self.writer = reader, writer
        self.seq = self.read = 0
        self.sent, self.done, self.ok = {}, set(), set()
        self.via, self.direct = set(), set()
        self.pending = set()
        self.control_seq = None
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
            if not via and n // 2 != self.control_seq and not self.leak:
                kind = "DNS" if n % 2 else "TCP"
                self.leak = f"Direct {kind} request {n // 2} from {addr[0]}:{addr[1]} while protected"
        self.read = len(self.peer.seen)

    def check(self):
        if self.stream and self.stream.done():
            self.stream.result()
        require(not self.peer.failure, self.peer.failure)
        self.observe()
        require(not self.leak, self.leak)
        require(not self.pending or time.monotonic() - self.sent[min(self.pending) // 2] < 4,
                "Probe process stopped answering")

    def send(self):
        self.seq += 1
        require(self.seq <= 3000, "Too many probes")
        self.sent[self.seq] = time.monotonic()
        self.pending.update((2 * self.seq, 2 * self.seq + 1))
        self.writer.write(struct.pack("!I", self.seq))

    async def result(self):
        value, = struct.unpack("!i", await self.reader.readexactly(4))
        n = abs(value)
        require(n in self.pending, "Unexpected probe result")
        self.pending.remove(n)
        self.done.add(n)
        if value > 0:
            self.ok.add(n)

    async def control(self, name):
        self.begin(name)
        self.control_seq = self.seq + 1
        self.send()
        async with asyncio.timeout(6):
            while self.pending:
                await self.result()
        self.check()
        ids = {self.seq * 2, self.seq * 2 + 1}
        require(ids <= self.direct and ids <= self.ok and not ids.intersection(self.via),
                "Direct TCP and DNS controls must both arrive")
        self.report()
        self.control_seq = None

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

    async def finish(self):
        if self.stream:
            self.stream.cancel()
            await asyncio.gather(self.stream, return_exceptions=True)
            self.stream = None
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
        self.protected = False

    async def state(self, network=None, phase="WORKS", timeout=RECOVERY):
        end = time.monotonic() + timeout
        reader, writer = self.channel
        while True:
            self.traffic.check()
            writer.write(b"?")
            line = await asyncio.wait_for(reader.readline(), 5)
            require(re.fullmatch(rb"(wifi|data|none|other) [A-Z]+\n", line), "Lost the VPN controller")
            carrier, current = line.decode().split()
            require(current != "UNSAFE" and (current != "OFF" or not self.protected), "VPN protection stopped")
            if current == phase and (network is None or carrier == network):
                return
            require(time.monotonic() < end, f"Expected {network or 'any network'} {phase}, got {carrier} {current}")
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
        await device.shell("dumpsys", "deviceidle", "force-idle")
        await device.screen(False)
        require(await device.shell("dumpsys", "deviceidle", "get", "deep") == "IDLE", "Device did not enter idle")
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

    async def run(self):
        traffic = self.traffic
        await self.state("wifi", timeout=30)
        require(traffic.peer.checks > 0, "Missing private pool DNS preflight")
        self.protected = True
        traffic.begin("VPN connected")
        traffic.stream = asyncio.create_task(traffic.pump())
        try:
            await traffic.recovered(time.monotonic(), 15)
            for number in range(1, 4):
                await self.radios(number)
                await self.outages(number)
            await self.state()
            await traffic.finish()
            self.channel[1].write(b"D")
            self.protected = False
            await self.state("wifi", "OFF", 10)
            await traffic.control("After disconnect")
        finally:
            if traffic.stream:
                traffic.stream.cancel()
                await asyncio.gather(traffic.stream, return_exceptions=True)


async def exercise(device, folder):
    traffic = None
    async with AsyncExitStack() as stack:
        try:
            async with asyncio.timeout(440):
                peer = await stack.enter_async_context(Peer())
                await device.prepare(stack, folder, peer)
                reader, writer = await device.instrument(stack, "LeakStream", device.client)
                writer.write(struct.pack("!H", peer.web))
                traffic = Traffic(peer, reader, writer)
                await traffic.control("No VPN")
                channel = await device.instrument(stack, "LeakCheck", device.uid)
                channel[1].write(struct.pack("!H32sH", peer.port, peer.password, len(peer.pem)) + peer.pem)
                await Exercise(device, traffic, channel).run()
        except Exception:
            if traffic and traffic.row:
                traffic.report()
            await device.logs()
            raise


async def run(folder, serial):
    async with asyncio.timeout(475):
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
