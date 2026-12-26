# SPDX-License-Identifier: GPL-3.0-only
"""Integration points for recovery, OEM help and the opt-in launcher shortcut."""
import asyncio
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
import sys
import unittest
from unittest.mock import AsyncMock, call, patch
import xml.etree.ElementTree as ET

PHONE = Path(__file__).resolve().parents[2] / "native/android-vpn"
NS = "{http://schemas.android.com/apk/res/android}"
with patch.object(sys, "path", [str(PHONE / "tests/device")] + sys.path):
    import life


def source(path):
    return (PHONE / "src" / (path + ".java")).read_text(encoding="utf-8")


class LifeTests(unittest.TestCase):
    def test_disconnect_and_revoke_forget_the_session_before_teardown(self):
        service = source("TunnelService")
        stop = service.split("if (STOP.equals(action)) {", 1)[1].split("boolean saved =", 1)[0]
        self.assertLess(stop.index("clearSavedOn(this)"), stop.index("PauseAlarm.cancel(this)"))
        revoke = service.split("public void onRevoke()", 1)[1].split("public void onTrimMemory", 1)[0]
        self.assertLess(revoke.index("clearSavedOn(this)"), revoke.index('end("note_revoked")'))

    def test_sticky_restart_honours_pause_and_expired_auto_off(self):
        command = source("TunnelService").split("public int onStartCommand(", 1)[1]
        restore = command.split("if (saved) Shield.again()", 1)[0]
        self.assertIn("if (intent == null", restore)
        self.assertIn('getBoolean("on", false)', restore)
        self.assertIn("PauseAlarm.boot(this)", restore)
        self.assertLess(restore.index("return kept(); // it runs already"), restore.index("PauseAlarm.boot(this)"))
        self.assertLess(restore.index("PauseAlarm.boot(this)"), restore.index("enterForeground("))

    def test_auto_off_can_arrive_before_the_service_returns(self):
        alarm = source("PauseAlarm")
        # The alarm and a returning activity can both consume the timer before a sticky restart.
        for entry in ("public static PauseTimer current(", "public void onReceive(", "static boolean boot("):
            body = alarm.split(entry, 1)[1].split("\n    }", 1)[0]
            self.assertIn("finishAutoOff(context);", body, entry)
            if "stopService(context, AUTO_OFF)" in body:
                self.assertLess(body.index("finishAutoOff(context)"), body.index("stopService(context, AUTO_OFF)"))
        finish = alarm.split("private static void finishAutoOff(", 1)[1].split("\n    }", 1)[0]
        self.assertIn("if (TunnelService.active < 0 && !TunnelService.starting()) {", finish)
        self.assertLess(finish.index("TunnelService.clearSavedOn(context)"), finish.index("cancel(context)"))
        self.assertIn("AutoNetWatch.manualOff(context)", finish.split("}", 1)[0])

    def test_power_guide_does_not_change_android_settings(self):
        app = ET.parse(PHONE / "AndroidManifest.xml").getroot()
        for perm in app.findall("uses-permission"):
            self.assertNotIn(perm.get(NS + "name").split(".")[-1],
                             {"REQUEST_IGNORE_BATTERY_OPTIMIZATIONS", "WAKE_LOCK"})
        guide = source("screens/settings/LifeScreen")
        for action in ("ACTION_APPLICATION_DETAILS_SETTINGS", "ACTION_IGNORE_BATTERY_OPTIMIZATION_SETTINGS",
                       "ACTION_APP_NOTIFICATION_SETTINGS"):
            self.assertIn("Settings." + action, guide)
        self.assertIn("Build.MANUFACTURER", guide)
        self.assertIn("Build.BRAND", guide)
        self.assertIn("AutoNetWatch.batteryExempt", guide)
        self.assertIn("void resumed()", guide)
        self.assertNotIn("startService(", guide)
        self.assertIn("new LifeScreen()", source("screens/settings/AutoScreen"))
        self.assertIn('case "LifeScreen": return new LifeScreen()', source("screens/MoreScreen"))
        self.assertIn("new String[]{CHANNEL, SEEN, LOST}", source("TunnelService"))

    def test_instructions_in_english_and_russian(self):
        names = {"life_" + name for name in ("samsung", "xiaomi", "huawei", "oppo", "vivo", "oneplus",
                                              "android", "recovery", "shortcut")}
        versions = []
        for lang in ("values", "values-ru"):
            res = ET.parse(PHONE / "res" / lang / "life.xml").getroot()
            rows = {group.get("name"): [item.text for item in group] for group in res.findall("string-array")}
            self.assertEqual(set(rows), names)
            self.assertEqual(len(res), len(names))
            for name, items in rows.items():
                self.assertEqual(len(items), 3, name)
                for text in items:
                    self.assertTrue(text.strip() and text == text.strip())
                    self.assertNotRegex(text, r'[!—{}]|  ')
            versions.append(rows)
        for name in names:
            self.assertEqual(len(versions[0][name]), len(versions[1][name]))
            self.assertNotEqual(versions[0][name][-1], versions[1][name][-1])

    def test_pin_only_by_request_and_start_only_via_widget_guards(self):
        app = ET.parse(PHONE / "AndroidManifest.xml").getroot().find("application")
        activity = next(a for a in app.findall("activity") if a.get(NS + "name") == ".QuickConnect")
        self.assertEqual(activity.get(NS + "exported"), "false")
        self.assertIsNone(activity.find("intent-filter"))
        self.assertIn("QuickConnect.offer(app)", source("screens/settings/AutoScreen"))
        link = source("QuickConnect")
        for guard in ("isRequestPinShortcutSupported", "requestPinShortcut", "isKeyguardLocked",
                      "DiscreetStore.lockEnabled", "Widget.connectOnly", "FLAG_ACTIVITY_LAUNCHED_FROM_HISTORY"):
            self.assertIn(guard, link)
        self.assertNotIn("startForegroundService", link)
        widget = source("Widget")
        self.assertIn("face.shortcut(", widget)
        self.assertIn("face.tap(", widget)
        self.assertIn('!"vpn".equals(Look.link(context))', widget)
        self.assertIn("VpnService.prepare(context) == null", widget)
        self.assertIn("state.PowerGuideTest", (PHONE / "build.sh").read_text(encoding="utf-8"))

    def test_refused_quick_start_keeps_the_pause_and_saved_search(self):
        start = source("TunnelService").split("static boolean quickStart(", 1)[1].split("\n    }", 1)[0]
        self.assertRegex(start, r"if \(context\.startForegroundService\(.*\) == null\)\s+return false;")
        self.assertLess(start.index("catch (RuntimeException refused) { return false; }"),
                        start.index("AutoRun.searchNext(context)"))
        self.assertIn("if (!TunnelService.quickStart(this)) open();", source("QuickTile"))
        resume = source("Widget").split("case RESUME:", 1)[1].split("default:", 1)[0]
        self.assertIn("if (!TunnelService.quickStart(context)) open(context);", resume)
        self.assertNotIn("PauseAlarm.", resume)
        for screen in ("Widget", "QuickTile"):
            self.assertNotIn("AutoRun.searchNext(", source(screen))
            self.assertIn("catch (RuntimeException unavailable) { permitted = false; }", source(screen))
        establish = source("TunnelService").split("private void establish(", 1)[1].split("\n    }", 1)[0]
        self.assertLess(establish.index("builder.establish()"), establish.index("PauseAlarm.clearPauseIfPaused(this)"))


class DeviceChecks(unittest.IsolatedAsyncioTestCase):
    async def test_shortcut_on_the_next_home_page_and_no_swipe_in_an_app(self):
        phone = life.Phone("emulator-5554")
        phone.shell = AsyncMock(side_effect=["", "Physical size: 1080x1920", ""])
        phone.adb = AsyncMock(side_effect=["INSTRUMENTATION_RESULT: shortcut=another page",
                                           "INSTRUMENTATION_RESULT: shortcut=tapped"])
        with redirect_stdout(StringIO()):
            await phone.shortcut()
        self.assertEqual(phone.adb.await_count, 2)
        self.assertEqual(phone.shell.await_args_list[-1],
                         call("input", "swipe", "864", "960", "216", "960", "350"))
        phone.shell = AsyncMock()
        phone.adb = AsyncMock(return_value="INSTRUMENTATION_RESULT: shortcut=not on home screen")
        with self.assertRaisesRegex(RuntimeError, "launcher"):
            await phone.shortcut()
        phone.shell.assert_awaited_once_with("input", "keyevent", "KEYCODE_HOME")

    async def test_only_clean_emulators_can_change_settings(self):
        with self.assertRaises(RuntimeError):
            life.Phone("phone")
        phone = life.Phone("emulator-5554")
        phone.ready = AsyncMock(return_value="2000")
        phone.adb = AsyncMock(side_effect=["0", "0"])
        with self.assertRaisesRegex(RuntimeError, "disposable"):
            await phone.run(Path("."))
        self.assertEqual(phone.adb.await_args_list, [
            call("shell", "getprop", "ro.boot.qemu"), call("shell", "getprop", "ro.kernel.qemu")])
        phone.adb = AsyncMock(side_effect=["1", "36", "0", "package:android\npackage:" + life.APP])
        with self.assertRaisesRegex(RuntimeError, "clean AVD"):
            await phone.run(Path("."))
        self.assertEqual(phone.adb.await_count, 4)

    async def test_report_requires_new_pid_and_echo_from_independent_app(self):
        phone = life.Phone("emulator-5554")
        phone.pid = AsyncMock(side_effect=["33", "42", "42", "42"])
        phone.shell = AsyncMock(return_value="TunnelService isForeground=true foregroundId=1")
        phone.adb = AsyncMock(side_effect=["INSTRUMENTATION_RESULT: probe=no VPN",
                                           "INSTRUMENTATION_RESULT: probe=echo"])
        with redirect_stdout(StringIO()), patch.object(asyncio, "sleep", new_callable=AsyncMock):
            self.assertEqual(await phone.report(previous="33"), "42")
        self.assertEqual(phone.shell.await_count, 2)
        self.assertEqual(phone.adb.await_args_list, [
            call("shell", "am", "instrument", "-w", life.RUNNER + "/.LifeProbe", timeout=22)] * 2)

    async def test_early_wake_is_a_failure_and_restores_the_emulator(self):
        self.assertEqual(life.SLEEP_SECONDS, 600)
        phone = life.Phone("emulator-5554")
        phone.screen = AsyncMock()
        phone.report = AsyncMock()
        idle = iter(["IDLE", "ACTIVE"])

        async def shell(*args):
            if args == ("dumpsys", "deviceidle", "enabled", "deep"):
                return "0"
            if args == ("dumpsys", "deviceidle", "get", "deep"):
                return next(idle)
            return ""

        phone.shell = AsyncMock(side_effect=shell)
        with redirect_stdout(StringIO()), patch.object(asyncio, "sleep", new_callable=AsyncMock):
            with self.assertRaisesRegex(RuntimeError, "Left Doze"):
                await phone.dark()
        phone.report.assert_not_awaited()
        self.assertIn(call("dumpsys", "deviceidle", "unforce"), phone.shell.await_args_list)
        self.assertEqual(phone.shell.await_args_list[-2:], [
            call("dumpsys", "battery", "reset"), call("dumpsys", "deviceidle", "disable", "deep")])
