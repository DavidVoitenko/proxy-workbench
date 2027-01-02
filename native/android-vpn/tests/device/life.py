#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Open VPN recovery on a fresh userdebug emulator. No external servers or UI during recovery.

    life.py FOLDER SERIAL

Phones with Android 8, 10, 16 and 17, and a television. After the process was killed, after an update, a restart and ten minutes of
deep sleep the VPN has to come back by itself, and after a manual disconnect it must stay off. night.py sleeps much longer.
"""
import asyncio
from contextlib import AsyncExitStack
import os
from pathlib import Path
import re
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
import remote
from leaktest import APP, MAIN, Device, require
from remote import words

RUNNER = "org.proxyworkbench.vpn.life"
SERVICE = APP + "/org.proxyworkbench.vpn.TunnelService"
SLEEP_SECONDS = 600
APIS = ("26", "29", "36", "37")


async def answer(reader, writer):
    """The echo of a computer: every bit turned around."""
    try:
        writer.write(bytes(255 - byte for byte in await reader.readexactly(8)))
        await writer.drain()
    except (asyncio.IncompleteReadError, ConnectionError):
        pass
    finally:
        writer.close()


class Phone(Device):
    tv = False
    rooted = True       # like the emulators for developers. The image of a television is as closed as one in a shop

    async def pid(self):
        value = ""
        for _ in range(5):          # while one process ends, the next one can be there already
            value = await self.shell("pidof " + APP + " || true")
            if not value or re.fullmatch(r"[1-9][0-9]{1,7}", value):
                return value
            await asyncio.sleep(1)
        raise RuntimeError(f"Ambiguous VPN process: {value[:60]}")

    async def report(self, previous=None):
        start = time.monotonic()
        last = "no foreground service"
        while time.monotonic() - start < 100:
            pid = await self.pid()
            if pid and pid != previous:
                services = await self.shell("dumpsys", "activity", "services", APP)
                if "isForeground=true" in services and "foregroundId=1" in services:
                    last = await self.probe()
                    if "INSTRUMENTATION_RESULT: probe=echo" in last.splitlines() and await self.pid() == pid:
                        self.answered = time.monotonic() - start
                        print(f"{self.step} | PID {pid}, foreground, TCP echo in {self.answered:.1f}s", flush=True)
                        return pid
            await asyncio.sleep(1)
        await self.explain()
        raise RuntimeError(f"No automatic recovery after {self.step}: {last[:140]}")

    async def probe(self):
        return await self.adb("shell", "am", "instrument", "-w", "-e", "echo", "phone" if self.rooted else "computer", RUNNER + "/.LifeProbe", timeout=22)

    async def explain(self):
        """What Android has written about the app, for whoever reads a failed run."""
        for command in (f"logcat -d -b events -v time | grep -E '(am|wm)_.*{APP}|am_low_memory|am_schedule_service' | tail -45",
                        f"logcat -d -b system,main,crash -v time | grep -E 'ActivityManager|ActivityTaskManager|AndroidRuntime|lowmemorykiller|TunnelService|libowned' "
                        f"| grep -v 'avc: ' | grep -E '{APP}|FATAL|restart' | tail -40",
                        # Everything that the app and its core have written themselves.
                        f"for p in $(pidof {APP}); do logcat -d -v time --pid=$p | tail -40; done",
                        f"dumpsys activity services {APP} | grep -E 'ServiceRecord|isForeground|startRequested|crashCount|restart|allowStart|lastActivity' | head -20",
                        "dumpsys activity exit-info " + APP + " | head -30"):
            try:
                print(f"--- {command.partition(' |')[0]}\n{await self.shell(command + ' || true')}", flush=True)
            except (RuntimeError, TimeoutError) as error:
                print("---", error, flush=True)

    async def lab(self, stack):
        uid = await self.ready()
        require(await self.shell("getprop", "ro.boot.qemu") == "1"
                or await self.shell("getprop", "ro.kernel.qemu") == "1", "Only a disposable emulator")
        require(await self.shell("am", "get-current-user") == "0", "Unexpected Android user")
        self.privileged = ()
        if self.rooted:
            await self.permissions(stack, uid)
        self.uid = await self.package_uid(APP)
        client = await self.package_uid(RUNNER)
        require(self.uid != client, "Probe must run outside the VPN app")
        if not self.rooted:
            return await self.echo(stack)
        # No packet for TEST-NET may reach the physical interface. Only the core gets an echo.
        target = ("-p", "tcp", "-d", "192.0.2.17", "--dport", "21387")
        await self.route(stack, "filter", *target, "!", "-o", "tun+", "-j", "REJECT")
        await self.route(stack, "nat", *target, "-m", "owner", "--uid-owner", str(self.uid),
                         "-j", "DNAT", "--to-destination", "127.0.0.1:21387")

    async def echo(self, stack):
        """The computer below the emulator takes the connection to TEST-NET. The probe has looked before that the VPN is its network."""
        require(os.environ.get("GITHUB_ACTIONS") == "true", "Only a machine of GitHub may redirect its own connections")
        server = await asyncio.start_server(answer, "127.0.0.1", 0)
        stack.push_async_callback(server.wait_closed)
        stack.callback(server.close)
        rule = ("-p", "tcp", "-d", "192.0.2.17", "--dport", "21387", "-j", "REDIRECT", "--to-ports", str(server.sockets[0].getsockname()[1]))
        for word in ("-I", "-D"):
            command = ("sudo", "iptables", "-w", "5", "-t", "nat", word, "OUTPUT", *rule)
            if word == "-I":
                await self.here(*command)
            else:
                stack.push_async_callback(self.here, *command)

    @staticmethod
    async def here(*command):
        done = await asyncio.create_subprocess_exec(*command)
        require(await done.wait() == 0, f"{command[0]} failed")

    async def die(self, pid):
        """The end of the process without a word. Without a root Android itself has to end it, as after a mistake of the app."""
        if self.rooted:
            await self.shell(*self.privileged, "kill", "-9", pid)
        else:
            await self.shell("am", "crash", pid)

    async def reboot(self, label="reboot"):
        self.begin(label)
        before = await self.shell("cat", "/proc/sys/kernel/random/boot_id")
        require(re.fullmatch(r"[0-9a-f-]{36}", before), "No boot ID")
        await self.adb("reboot")
        async with asyncio.timeout(240):
            while True:
                try:
                    current = await self.shell("cat", "/proc/sys/kernel/random/boot_id")
                    if (re.fullmatch(r"[0-9a-f-]{36}", current) and current != before
                            and await self.shell("getprop", "sys.boot_completed") == "1"):
                        break
                except (RuntimeError, TimeoutError):
                    pass
                await asyncio.sleep(2)
        await self.wake()

    async def disconnected(self, stays=False):
        """`stays`: it was off before, so one page through the VPN is one too many. No service, and the probe has an ordinary network. After an update Wi-Fi of an emulator can be away for a minute."""
        end, seen = time.monotonic() + 120, []
        while time.monotonic() < end:
            running = "TunnelService" in await self.shell("dumpsys", "activity", "services", APP)
            found = re.search(r"^INSTRUMENTATION_RESULT: probe=(.*)$", await self.probe(), re.M)
            now = ("the service runs" if running else "no service") + ", " + (found[1] if found else "no answer of the probe")
            require(not stays or found is None or found[1] != "echo", "The VPN came back after a manual disconnect")
            if now == "no service, offline" and await self.ordinary():
                now = "no service, no VPN"
            if now == "no service, no VPN":
                if seen:
                    print("Before the network was back:", "; ".join(seen), flush=True)
                return
            if now not in seen:
                seen.append(now)
            await asyncio.sleep(1)
        await self.explain()
        raise RuntimeError(f"Not disconnected after {self.step}: {'; '.join(seen)}")

    async def ordinary(self):
        """Android itself says that it has a network and that no VPN is there. The probe may be too early to see it."""
        lines = (await self.shell("dumpsys connectivity | grep -E '^ *(Active default network|NetworkAgentInfo)' | cut -c 1-160 || true")).splitlines()
        return any(re.search(r"Active default network: \d+", line) for line in lines) and not any("VPN" in line for line in lines)

    async def manual_stop(self, apk):
        self.begin("manual disconnect and package replacement")
        if self.rooted:
            said = await self.shell(*self.privileged, "am", "startservice", "-n", SERVICE, "-a", "vpn.stop")
            require("Error" not in said, said[:120])
        else:
            await self.switch_off()
        await self.disconnected()
        result = await self.adb("install", "-r", "-t", apk, timeout=60)
        require("Success" in result.splitlines(), "Update while disconnected failed")
        idle = await self.adb("shell", "am", "wait-for-broadcast-idle", timeout=90)
        require("idle" in idle.lower() and "Error" not in idle, "Broadcasts did not finish")
        await self.disconnected(stays=True)
        print("Manual disconnect survived replacement", flush=True)

    async def switch_off(self):
        """The big button while the VPN runs. The page counts the seconds then, and no tool can read a page that never rests."""
        sh, start = self.shell, ("am", "start", "-W", "-n", f"{APP}/{MAIN}")
        await sh(*start)
        await asyncio.sleep(6)
        await sh("input", "keyevent", remote.BACK)          # the window about the crash of this check, else the app itself
        for keys in ((), (remote.DOWN, remote.UP, remote.UP), (remote.UP, remote.UP, remote.UP)):
            await sh(*start)
            await asyncio.sleep(6)
            for key in (*keys, remote.OK):
                await sh("input", "dpad", "keyevent", key)
                await asyncio.sleep(1)
            for _ in range(8):
                if "TunnelService" not in await sh("dumpsys", "activity", "services", APP):
                    print("The big button has switched the VPN off", flush=True)
                    return
                await asyncio.sleep(1)
        raise RuntimeError("The big button does not switch the VPN off")

    def big_button(self, name):
        """Opens the app and presses the big button with the keys, as somebody in front of a television does."""
        device = remote.Device(self.serial)
        label, crash, welcome = (remote.plain(words("values-ru")[text]) for text in (name, "crash_title", "face_start"))
        device.shell("am", "start", "-W", "-n", f"{APP}/{MAIN}")
        time.sleep(5)
        seen, fresh = [], False
        for key in (None, remote.DOWN, remote.UP, remote.UP, remote.DOWN, remote.LEFT, remote.UP, remote.UP):
            if key and not fresh:       # a new page gives the light to its bright button by itself
                device.key(key)
            fresh = False
            if device.visible((crash,)):        # the app tells about the crash of this check, and its window is above the button
                device.key(remote.BACK)
            now = device.focus() or ""
            if now.startswith(label):
                device.key(remote.OK)
                print(f"The big button was pressed: {label}", flush=True)
                return
            if now.startswith(welcome):             # the first page of a new app, which LifeSetup has passed without a key
                device.key(remote.OK, pause=3)
                fresh = True
            seen.append(now[:60])
        raise RuntimeError(f"No light on {label!r}: {seen}, on the page {[remote.words_of(node)[:40] for node in device.nodes() if remote.words_of(node)][:25]}")

    @property
    def pins(self):
        """A television takes no shortcut, and the start screen of Android 17 asks in another way than LifeSetup knows."""
        return not self.tv and self.api < 37

    async def press(self):
        """The first start by the person: the shortcut on a phone, else the big button."""
        if self.pins:
            return await self.shortcut()
        await asyncio.to_thread(self.big_button, "connect")

    async def shortcut(self):
        await self.shell("input", "keyevent", "KEYCODE_HOME")
        label = words("values-ru")["discreet_act_start"]
        require(label.isalpha() and len(label) < 40, "Unexpected launcher label")
        # Launcher3 can reserve the first page for its initial set of apps.
        for page in range(3):
            answer = await self.adb("shell", "am", "instrument", "-w", "-e", "launch", label,
                                    RUNNER + "/.LifeProbe", timeout=25)
            if "INSTRUMENTATION_RESULT: shortcut=tapped" in answer.splitlines():
                print(f"Pinned shortcut tapped on home page {page + 1}", flush=True)
                return
            require("INSTRUMENTATION_RESULT: shortcut=another page" in answer.splitlines(),
                    "Expected the emulator launcher: " + answer[:120])
            if page < 2:
                size = await self.shell("wm", "size")
                bounds = re.fullmatch(r"Physical size: ([0-9]{3,4})x([0-9]{3,4})", size)
                require(bounds, "Unexpected emulator display")
                w, h = map(int, bounds.groups())
                await self.shell("input", "swipe", str(w * 4 // 5), str(h // 2), str(w // 5), str(h // 2), "350")
        raise RuntimeError("Launcher shortcut missing")

    async def dark(self, seconds=None, count=None):
        """`count` runs twice in the dark: at its beginning and before the screen comes on again."""
        seconds = seconds or SLEEP_SECONDS
        self.begin(f"{seconds / 60:g} minutes of deep idle")
        async with AsyncExitStack() as cleanup:
            sh = self.shell
            if await sh("dumpsys", "deviceidle", "enabled", "deep") == "0":
                await sh("dumpsys", "deviceidle", "enable", "deep")
                cleanup.push_async_callback(sh, "dumpsys", "deviceidle", "disable", "deep")
            cleanup.push_async_callback(sh, "dumpsys", "battery", "reset")
            cleanup.push_async_callback(self.wake)
            await sh("dumpsys", "battery", "unplug")
            await sh("input", "keyevent", "KEYCODE_SLEEP")
            await sh("dumpsys", "deviceidle", "force-idle", "deep")
            await self.screen(False)
            require(await sh("dumpsys", "deviceidle", "get", "deep") == "IDLE", "Not in Doze")
            if count:
                await count()
            end = time.monotonic() + seconds
            while time.monotonic() < end:
                await asyncio.sleep(min(60, max(0, end - time.monotonic())))
                await self.screen(False)
                require(await sh("dumpsys", "deviceidle", "get", "deep") == "IDLE", "Left Doze early")
            if count:
                await count()
        await self.screen(True)
        await self.report()

    async def look(self):
        """Only a fresh emulator of a known kind may be changed."""
        await self.ready()
        sh = self.shell
        require(await sh("getprop", "ro.boot.qemu") == "1" or await sh("getprop", "ro.kernel.qemu") == "1",
                "Only a disposable emulator")
        sdk = await sh("getprop", "ro.build.version.sdk")
        require(sdk in APIS and await sh("am", "get-current-user") == "0", "Unexpected image")
        self.api = int(sdk)
        packages = (await sh("pm", "list", "packages", "-u")).splitlines()
        require("package:android" in packages and not any("package:" + p in packages for p in (APP, RUNNER)),
                "Use a clean AVD")
        self.tv = "feature:android.software.leanback" in (await sh("pm", "list", "features")).splitlines()
        self.rooted = await sh("getprop", "ro.debuggable") == "1"
        print(f"Emulator | API {sdk}, {'television' if self.tv else 'phone'}, {'with' if self.rooted else 'without'} a root", flush=True)

    async def install(self, folder, cleanup):
        apk = str(folder / "app.apk")
        only_new = ("-R",) if self.api >= 28 else ()        # Android 8 does not know the word and never replaces an app without -r
        for pkg, path in ((APP, apk), (RUNNER, str(folder / "runner.apk"))):
            result = await self.adb("install", *only_new, "-t", path, timeout=90)
            require("Success" in result.splitlines(), "Installation failed")
            cleanup.push_async_callback(self.adb, "uninstall", pkg, timeout=45)
        await self.shell("appops", "set", APP, "ACTIVATE_VPN", "allow")
        if self.api >= 33:
            await self.shell("pm", "grant", APP, "android.permission.POST_NOTIFICATIONS")
        await self.wake()
        return apk

    async def first(self):
        self.begin("power guide and initial open session")
        result = await self.adb("shell", "am", "instrument", "-w", "-e", "tv", "no" if self.pins else "yes", RUNNER + "/.LifeSetup", timeout=75)
        require("INSTRUMENTATION_RESULT: setup=ready" in result.splitlines(), "Setup failed: " + result[:700])
        # Instrumentation stops its target on exit, on a slow machine a second later. Start the regular app once after that.
        async with asyncio.timeout(30):
            while await self.pid():
                await asyncio.sleep(1)
        await self.shell("am", "start", "-W", "-n", f"{APP}/{MAIN}")
        self.begin("start shortcut")
        await self.press()
        await self.shell("input", "keyevent", "KEYCODE_HOME")
        return await self.report()

    async def run(self, folder):
        await self.look()
        sh = self.shell
        async with AsyncExitStack() as cleanup:
            apk = await self.install(folder, cleanup)
            setting = ("secure", "always_on_vpn_app")
            require(await sh("settings", "get", *setting) == "null", "Unexpected always-on VPN")
            async with AsyncExitStack() as lab:
                await self.lab(lab)
                pid = await self.first()
                self.begin("process death")
                require(await self.pid() == pid and await self.package_uid(APP) == self.uid, "VPN process changed")
                await self.die(pid)
                pid = await self.report(previous=pid)
                self.begin("package replacement")
                result = await self.adb("install", "-r", "-t", apk, timeout=60)
                require("Success" in result.splitlines(), "Update failed")
                await self.report(previous=pid)
            await self.reboot()
            async with AsyncExitStack() as lab:
                await self.lab(lab)
                await self.report()
                await self.dark()
                await self.manual_stop(apk)
            # A stopped session has no saved on flag. Only Android can start it here.
            cleanup.push_async_callback(sh, "settings", "delete", *setting)
            await sh("settings", "put", *setting, APP)
            await asyncio.sleep(6)          # Android 8 writes its settings down some seconds later, and a restart would lose this one
            await self.reboot("Android always-on after reboot")
            async with AsyncExitStack() as lab:
                await self.lab(lab)
                kept = await sh("settings", "get", *setting)
                require(kept == APP, f"Lost always-on setting: {kept}")
                await self.report()
                if self.pins:
                    self.begin("start shortcut while already connected")
                    await self.shortcut()
                    await self.report()
        print("Android VPN recovery OK", flush=True)


if __name__ == "__main__":
    asyncio.run(Phone(sys.argv[2]).run(Path(sys.argv[1])))
