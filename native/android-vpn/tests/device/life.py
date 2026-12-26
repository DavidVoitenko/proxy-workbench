#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Open VPN recovery on a fresh userdebug emulator. No external servers or UI during recovery."""
import asyncio
from contextlib import AsyncExitStack
from pathlib import Path
import re
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
from leaktest import APP, MAIN, Device, require
from remote import words

RUNNER = "org.proxyworkbench.vpn.life"
SERVICE = APP + "/org.proxyworkbench.vpn.TunnelService"
SLEEP_SECONDS = 600


class Phone(Device):
    async def pid(self):
        value = await self.shell("pidof " + APP + " || true")
        require(not value or re.fullmatch(r"[1-9][0-9]{1,7}", value), "Ambiguous VPN process")
        return value

    async def report(self, previous=None):
        start = time.monotonic()
        last = "no foreground service"
        while time.monotonic() - start < 100:
            pid = await self.pid()
            if pid and pid != previous:
                services = await self.shell("dumpsys", "activity", "services", APP)
                if "isForeground=true" in services and "foregroundId=1" in services:
                    last = await self.adb("shell", "am", "instrument", "-w", RUNNER + "/.LifeProbe", timeout=22)
                    if "INSTRUMENTATION_RESULT: probe=echo" in last.splitlines() and await self.pid() == pid:
                        print(f"{self.step} | PID {pid}, foreground, TCP echo in {time.monotonic()-start:.1f}s", flush=True)
                        return pid
            await asyncio.sleep(1)
        raise RuntimeError(f"No automatic recovery after {self.step}: {last[:140]}")

    async def lab(self, stack):
        uid = await self.ready()
        require(await self.shell("getprop", "ro.boot.qemu") == "1"
                or await self.shell("getprop", "ro.kernel.qemu") == "1", "Only a disposable emulator")
        require(await self.shell("am", "get-current-user") == "0", "Unexpected Android user")
        self.privileged = ()
        await self.permissions(stack, uid)
        self.uid = await self.package_uid(APP)
        client = await self.package_uid(RUNNER)
        require(self.uid != client, "Probe must run outside the VPN app")
        # No packet for TEST-NET may reach the physical interface. Only the core gets an echo.
        target = ("-p", "tcp", "-d", "192.0.2.17", "--dport", "21387")
        await self.route(stack, "filter", *target, "!", "-o", "tun+", "-j", "REJECT")
        await self.route(stack, "nat", *target, "-m", "owner", "--uid-owner", str(self.uid),
                         "-j", "DNAT", "--to-destination", "127.0.0.1:21387")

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

    async def disconnected(self):
        async with asyncio.timeout(45):
            while True:
                status = await self.shell("dumpsys", "activity", "services", APP)
                if "TunnelService" not in status:
                    check = await self.adb("shell", "am", "instrument", "-w", RUNNER + "/.LifeProbe", timeout=22)
                    if "INSTRUMENTATION_RESULT: probe=no VPN" in check.splitlines():
                        return
                await asyncio.sleep(1)

    async def manual_stop(self, apk):
        self.begin("manual disconnect and package replacement")
        answer = await self.shell(*self.privileged, "am", "startservice", "-n", SERVICE, "-a", "vpn.stop")
        require("Error" not in answer, answer[:120])
        await self.disconnected()
        result = await self.adb("install", "-r", "-t", apk, timeout=60)
        require("Success" in result.splitlines(), "Update while disconnected failed")
        idle = await self.adb("shell", "am", "wait-for-broadcast-idle", timeout=90)
        require("idle" in idle.lower() and "Error" not in idle, "Broadcasts did not finish")
        await self.disconnected()
        print("Manual disconnect survived replacement", flush=True)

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

    async def dark(self):
        self.begin("10 minutes of deep idle")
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
            end = time.monotonic() + SLEEP_SECONDS
            while time.monotonic() < end:
                await asyncio.sleep(min(60, max(0, end - time.monotonic())))
                await self.screen(False)
                require(await sh("dumpsys", "deviceidle", "get", "deep") == "IDLE", "Left Doze early")
        await self.screen(True)
        await self.report()

    async def run(self, folder):
        await self.ready()
        sh = self.shell
        require(await sh("getprop", "ro.boot.qemu") == "1" or await sh("getprop", "ro.kernel.qemu") == "1",
                "Only a disposable emulator")
        require(await sh("getprop", "ro.build.version.sdk") in ("29", "36")
                and await sh("am", "get-current-user") == "0", "Unexpected image")
        packages = (await sh("pm", "list", "packages", "-u")).splitlines()
        require("package:android" in packages and not any("package:" + p in packages for p in (APP, RUNNER)),
                "Use a clean AVD")
        async with AsyncExitStack() as cleanup:
            apk = str(folder / "app.apk")
            for pkg, path in ((APP, apk), (RUNNER, str(folder / "runner.apk"))):
                result = await self.adb("install", "-R", "-t", path, timeout=60)
                require("Success" in result.splitlines(), "Installation failed")
                cleanup.push_async_callback(self.adb, "uninstall", pkg, timeout=45)
            await sh("appops", "set", APP, "ACTIVATE_VPN", "allow")
            setting = ("secure", "always_on_vpn_app")
            require(await sh("settings", "get", *setting) == "null", "Unexpected always-on VPN")
            if int(await sh("getprop", "ro.build.version.sdk")) >= 33:
                await sh("pm", "grant", APP, "android.permission.POST_NOTIFICATIONS")
            await self.wake()
            async with AsyncExitStack() as lab:
                await self.lab(lab)
                self.begin("power guide and initial open session")
                result = await self.adb("shell", "am", "instrument", "-w", RUNNER + "/.LifeSetup", timeout=75)
                require("INSTRUMENTATION_RESULT: setup=ready" in result.splitlines(), "Setup failed: " + result[:160])
                # Instrumentation stops its target on exit. Start the regular app once, then leave it alone.
                await sh("am", "start", "-W", "-n", f"{APP}/{MAIN}")
                self.begin("start shortcut")
                await self.shortcut()
                await sh("input", "keyevent", "KEYCODE_HOME")
                pid = await self.report()
                self.begin("process death")
                require(await self.pid() == pid and await self.package_uid(APP) == self.uid, "VPN process changed")
                await sh(*self.privileged, "kill", "-9", pid)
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
            await self.reboot("Android always-on after reboot")
            async with AsyncExitStack() as lab:
                await self.lab(lab)
                require(await sh("settings", "get", *setting) == APP, "Lost always-on setting")
                await self.report()
                self.begin("start shortcut while already connected")
                await self.shortcut()
                await self.report()
        print("Android VPN recovery OK", flush=True)


if __name__ == "__main__":
    asyncio.run(Phone(sys.argv[2]).run(Path(sys.argv[1])))
    require(not (Path(sys.argv[1]).parent / "texts-failed").exists(), "JVM TextsTest failed during build")
