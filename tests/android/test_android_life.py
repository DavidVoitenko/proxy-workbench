# SPDX-License-Identifier: GPL-3.0-only
"""Integration points for recovery, OEM help and the opt-in launcher shortcut."""
import asyncio
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import AsyncMock, Mock, call, patch
import xml.etree.ElementTree as ET

PHONE = Path(__file__).resolve().parents[2] / "native/android-vpn"
NS = "{http://schemas.android.com/apk/res/android}"
with patch.object(sys, "path", [str(PHONE / "tests/device")] + sys.path):
    import life
    import night
    import fill_texts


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
        phone.adb = AsyncMock(side_effect=["1", "30", "0"])
        with self.assertRaisesRegex(RuntimeError, "Unexpected image"):
            await phone.run(Path("."))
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
            call("shell", "am", "instrument", "-w", "-e", "echo", "phone", life.RUNNER + "/.LifeProbe", timeout=22)] * 2)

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

    async def test_a_vpn_that_comes_back_after_a_manual_disconnect_is_a_failure(self):
        phone = life.Phone("emulator-5554")
        phone.explain = AsyncMock()
        phone.shell = AsyncMock(return_value="Active default network: none")
        phone.probe = AsyncMock(side_effect=["INSTRUMENTATION_RESULT: probe=offline", "INSTRUMENTATION_RESULT: probe=no VPN"])
        with redirect_stdout(StringIO()) as said, patch.object(asyncio, "sleep", new_callable=AsyncMock):
            await phone.disconnected(stays=True)
            self.assertIn("no service, offline", said.getvalue())
            phone.probe = AsyncMock(return_value="INSTRUMENTATION_RESULT: probe=echo")
            with self.assertRaisesRegex(RuntimeError, "came back after a manual disconnect"):
                await phone.disconnected(stays=True)

    async def test_android_itself_may_say_that_there_is_an_ordinary_network(self):
        phone = life.Phone("emulator-5554")
        wifi = "Active default network: 102\n  NetworkAgentInfo{network{102} ni{WIFI CONNECTED}}"
        for text, answer in ((wifi, True), (wifi + "\n  NetworkAgentInfo{network{103} ni{VPN CONNECTED extra: VPN:x}}", False), ("Active default network: none", False)):
            phone.shell = AsyncMock(return_value=text)
            self.assertEqual(await phone.ordinary(), answer, text)

    async def test_a_television_and_android_17_are_started_with_the_big_button(self):
        phone = life.Phone("emulator-5554")
        phone.shortcut = AsyncMock()
        for api, tv, pins in ((36, False, True), (36, True, False), (37, False, False)):
            phone.api, phone.tv = api, tv
            self.assertEqual(phone.pins, pins)
        phone.big_button = pressed = Mock()
        await phone.press()
        pressed.assert_called_once_with("connect")
        phone.shortcut.assert_not_awaited()

    def test_the_light_has_to_come_to_the_button_first(self):
        device = Mock()
        device.visible.return_value = False
        device.focus.side_effect = [None, "Начать", "Подключить"]
        with redirect_stdout(StringIO()), patch.object(life.remote, "Device", return_value=device), patch.object(life.time, "sleep"):
            life.Phone("emulator-5554").big_button("connect")
        self.assertEqual(device.key.call_args_list, [call(life.remote.DOWN), call(life.remote.OK, pause=3), call(life.remote.OK)])

    async def test_a_sleep_is_counted_in_the_dark_at_its_beginning_and_at_its_end(self):
        phone, steps = life.Phone("emulator-5554"), []
        phone.report = AsyncMock(side_effect=lambda: steps.append("page"))
        phone.screen = AsyncMock(side_effect=lambda on: steps.append("bright" if on else "dark"))

        async def shell(*args):
            return "IDLE" if args[-2:] == ("get", "deep") else "1" if args[-2:] == ("enabled", "deep") else ""

        async def count():
            steps.append("count")

        phone.shell = shell
        with redirect_stdout(StringIO()), patch.object(asyncio, "sleep", new_callable=AsyncMock):
            await phone.dark(.01, count)
        self.assertEqual((steps[:2], steps[-3:]), (["dark", "count"], ["count", "bright", "page"]))
        self.assertEqual(steps.count("count"), 2)


class Night(unittest.TestCase):
    @staticmethod
    def row(cycle, **more):
        return {"cycle": cycle, "seconds": 720, "back": 3.0, "restarted": False, "memory": 90000,
                "wakeups": 900, "cpu_ms": 1500, "alarms": 4, "packets": 30, "bytes": 2000, **more}

    def test_the_numbers_of_android_are_read(self):
        self.assertEqual(night.used("2411 (orkbench) vpn) S 312 312 0 0 -1 1077936448 9 0 0 0 61 23 0 0 20 0"), 84)
        text = "  u0a91:com.other +9m0s running, 7 wakeups:\n  u0a94:" + night.APP + " +1m2s345ms running, 12 wakeups:\n"
        self.assertEqual((night.alarms(text), night.alarms("")), (12, 0))
        rule = "      41     3280 all  --  *  !tun+  0.0.0.0/0  0.0.0.0/0  owner UID match 10094 /* pwb-night */"
        self.assertEqual((night.sent("Chain OUTPUT (policy ACCEPT)\n" + rule), night.sent("Chain OUTPUT")), ((41, 3280), (0, 0)))
        before = {"wakeups": 100, "cpu_ms": 50, "alarms": 2, "packets": 10, "bytes": 500}
        after = {"wakeups": 220, "cpu_ms": 40, "alarms": 3, "packets": 12, "bytes": 900}
        self.assertEqual(night.hourly(before, after, 720), {"wakeups": 600, "cpu_ms": 0, "alarms": 5, "packets": 10, "bytes": 2000})
        # A television without a root tells less, and the rest works with what there is.
        less = night.hourly({"cpu_ms": 100, "alarms": 1, "pids": ()}, {"cpu_ms": 400, "alarms": 1, "pids": ()}, 1800)
        self.assertEqual(less, {"cpu_ms": 600, "alarms": 0})
        row = {"cycle": 1, "seconds": 1800, "back": 2.0, "restarted": False, "memory": 90000, **less}
        self.assertEqual(night.judge([row]), [])
        self.assertIn("| 1 | 30 | 2.0 | 600 | 0 | 88 |", night.table([row], "Android TV", []))

    def test_a_night_fails_by_its_numbers(self):
        calm = [self.row(cycle) for cycle in range(1, 25)]
        self.assertEqual(night.judge(calm), [])
        self.assertEqual(night.judge([]), ["no sleep was measured"])
        for change, word in (({"back": 99.0}, "only after 99 s"), ({"restarted": True}, "started the app")):
            self.assertIn(word, night.judge([*calm[:5], self.row(6, **change), *calm[6:]])[0])
        self.assertIn("wake-ups of threads: 999999", night.judge([self.row(n, wakeups=999999) for n in range(1, 7)])[0])
        # Each hour is below the limit, and the last ones cost much more than the first.
        growing = [self.row(n, cpu_ms=400 * n) for n in range(1, 25)]
        self.assertIn("processor, ms grow", night.judge(growing)[0])
        # One noisy hour is no trouble.
        self.assertEqual(night.judge([*calm[:9], self.row(10, wakeups=999999), *calm[10:]]), [])
        page = night.table(calm[:2], "Android TV", ["something"])
        self.assertEqual(page.count("\n| "), 4)
        self.assertIn("- something", page)

    def test_the_workflow_runs_it_before_a_release_and_every_week(self):
        workflow = (PHONE.parents[1] / ".github/workflows/android-tv.yml").read_text(encoding="utf-8")
        for part in ("startsWith(github.head_ref, 'release/')", "tests/device/life.py packages/life",
                     "tests/device/night.py packages/life", "tests/device/soak.py"):
            self.assertIn(part, workflow)
        sleep = workflow[workflow.index("\n  life:"):workflow.index("\n  night:")]
        for image in ("android-26;default", "android-29;default", "android-36;google_apis", "android-37.0;google_apis", "android-36;android-tv"):
            self.assertIn(f"system-images;{image};x86_64", sleep)
        self.assertEqual(set(life.APIS), {"26", "29", "36", "37"})
        self.assertFalse((PHONE.parents[1] / ".github/workflows/androidlife.yml").exists())

    def test_a_trial_marks_the_words_that_are_not_translated(self):
        with tempfile.TemporaryDirectory() as place:
            res = Path(place)
            for folder, rows in (("values", '<string name="a">One</string><string name="b">Two</string>'), ("values-de", '<string name="a">Eins</string>')):
                (res / folder).mkdir()
                (res / folder / "strings.xml").write_text(f"<resources>{rows}</resources>", encoding="utf-8")
            (res / "values-night").mkdir()
            (res / "values-night/themes.xml").write_text("<resources/>", encoding="utf-8")
            self.assertEqual((fill_texts.fill(res), fill_texts.fill(res)), (1, 0))
            self.assertIn('<string name="b">Two *</string>', (res / "values-de/trial-words.xml").read_text(encoding="utf-8"))
            self.assertFalse((res / "values-night/trial-words.xml").exists())
            (res / "values/strings.xml").write_text(
                '<resources><string name="a">One</string><string name="b">Two</string><string name="c">Three</string></resources>',
                encoding="utf-8")
            self.assertEqual(fill_texts.fill(res), 1)
            trial = (res / "values-de/trial-words.xml").read_text(encoding="utf-8")
            self.assertIn('<string name="b">Two *</string>', trial)
            self.assertIn('<string name="c">Three *</string>', trial)
        workflow = (PHONE.parents[1] / ".github/workflows/android-tv.yml").read_text(encoding="utf-8")
        self.assertIn("if: inputs.trial\n        run: python3 -I -B native/android-vpn/tests/device/fill_texts.py", workflow)
