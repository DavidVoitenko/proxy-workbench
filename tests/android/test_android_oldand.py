# SPDX-License-Identifier: GPL-3.0-only
"""Checks for battery wake-up budget (idea-15), Android 8/9 API guards (idea-156),
Android TV 24h stability (idea-141), and off-main Beside.localAddresses()."""

from pathlib import Path
import re
import unittest
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[2]
PHONE = ROOT / 'native' / 'android-vpn'
SRC = PHONE / 'src'
ENGINE = PHONE / 'engine'
NS = '{http://schemas.android.com/apk/res/android}'


def read(rel: str) -> str:
    return (PHONE / rel).read_text(encoding='utf-8')


def java_long(text: str, name: str) -> int:
    match = re.search(rf'\b{re.escape(name)}\s*=\s*([0-9_]+)L?\s*;', text)
    assert match, f'Constant {name} not found'
    return int(match.group(1).replace('_', ''))


def go_duration_ms(text: str, name: str) -> int:
    match = re.search(rf'\b{re.escape(name)}\s*=\s*(\d+)\s*\*\s*time\.(Second|Minute)', text)
    assert match, f'Go duration {name} not found'
    value = int(match.group(1))
    return value * (1_000 if match.group(2) == 'Second' else 60_000)


def fake_clock_periodic(interval_ms: int, duration_ms: int = 3_600_000) -> int:
    return duration_ms // interval_ms


def fake_clock_backoff(base_ms: int, max_ms: int, duration_ms: int = 3_600_000) -> int:
    now = 0
    fails = 0
    count = 0
    while True:
        delay = min(max_ms, base_ms << min(fails, 3))
        if now + delay > duration_ms:
            return count
        now += delay
        count += 1
        fails = min(fails + 1, 8)


class BatteryBudgetTests(unittest.TestCase):
    def test_pure_power_budget_and_build_wiring(self):
        pb = read('src/session/PowerBudget.java')
        self.assertIsNone(re.search(r'^import android|android\.os\.|Context context|extends Screen', pb, re.M))
        for api in ('List.of(', 'Set.of(', 'Map.of(', '.isBlank('):
            self.assertNotIn(api, pb)
        self.assertTrue((PHONE / 'tests/unit/session/PowerBudgetTest.java').is_file())
        build = read('build.sh')
        self.assertIn('session.PowerBudgetTest', build)

    def test_fake_clock_hourly_wakeup_reductions(self):
        pb = read('src/session/PowerBudget.java')
        health = read('engine/health.go')
        svc = read('src/TunnelService.java')
        autorun = read('src/search/AutoRun.java')

        # Go engine idle glances: awake 5s->15s (720->240/h), asleep 60s->300s (60->12/h)
        glance_awake = go_duration_ms(health, 'glance')
        glance_asleep = go_duration_ms(health, 'glanceAsleep')
        self.assertEqual(glance_awake, java_long(pb, 'GLANCE_AWAKE_MS'))
        self.assertEqual(glance_asleep, java_long(pb, 'GLANCE_ASLEEP_MS'))
        self.assertEqual(fake_clock_periodic(glance_awake), 240)
        self.assertEqual(fake_clock_periodic(glance_asleep), 12)
        # Calls/connections starting while screen is off still wake wait() immediately.
        wait_fn = health[health.index('func (p *pilot) wait()'):health.index('func (r relay) now()')]
        self.assertIn('case <-stirred:', wait_fn)
        self.assertIn('if step > glanceBusy {', wait_fn)
        self.assertNotIn('if step > glanceBusy && !asleep.Load()', wait_fn)

        # Beside steady checks asleep: 15s->120s (240->30/h); pending resume stays 15s.
        beside_awake = java_long(pb, 'BESIDE_AWAKE_MS')
        beside_asleep = java_long(pb, 'BESIDE_ASLEEP_MS')
        self.assertEqual(fake_clock_periodic(beside_awake), 240)
        self.assertEqual(fake_clock_periodic(beside_asleep), 30)
        self.assertIn('PowerBudget.besideCheckDelayMs(screenOn, beside.hasPendingResume())', svc)

        # Failed open-mode retries asleep: 60s flat (60/h) -> 60s/120s/240s/300s (13 in hour 1, 12 in hour 2).
        retry_base = java_long(pb, 'OPEN_RETRY_ASLEEP_BASE_MS')
        retry_max = java_long(pb, 'OPEN_RETRY_ASLEEP_MAX_MS')
        self.assertEqual(fake_clock_backoff(retry_base, retry_max, 3_600_000), 13)
        self.assertEqual(fake_clock_backoff(retry_base, retry_max, 7_200_000) - 13, 12)
        self.assertIn('PowerBudget.openRetryDelayMs(awake, asleepRetries)', svc)

        # Limit peeks: awake 120s->300s (30->12/h), asleep cutoff 600s->60s + screenOff cancels pending peek.
        peek_awake = java_long(pb, 'PEEK_AWAKE_MS')
        peek_asleep = java_long(pb, 'PEEK_ASLEEP_MS')
        self.assertEqual(fake_clock_periodic(peek_awake), 12)
        self.assertEqual(peek_asleep, 60_000)
        self.assertIn('PEEK_MS = PowerBudget.PEEK_AWAKE_MS', autorun)
        self.assertIn('ASLEEP_MS = PowerBudget.PEEK_ASLEEP_MS', autorun)
        self.assertIn('public static void screenOff()', autorun)
        self.assertIn('RUN.main.removeCallbacks(RUN.peek);', autorun)
        self.assertIn('AutoRun.screenOff();', svc)

        # Rotation never schedules while screen is off.
        self.assertIn('if (PowerBudget.shouldScheduleRotate(rotate.counting(), screenOn))', svc)

        # Capability/block changes (e.g. Wi-Fi RSSI) do not spawn beside-check threads.
        links = svc[svc.index('ConnectivityManager.NetworkCallback links ='):svc.index('Connection(Vault account')]
        caps_cb = links[links.index('onCapabilitiesChanged('):links.index('onLinkPropertiesChanged(')]
        block_cb = links[links.index('onBlockedStatusChanged('):links.index('onCapabilitiesChanged(')]
        self.assertIn('reconsider(false);', caps_cb)
        self.assertIn('reconsider(false);', block_cb)
        self.assertNotIn('reconsider(true);', caps_cb)
        self.assertNotIn('reconsider(true);', block_cb)

        # No wake locks or alarms added in TunnelService.
        self.assertNotIn('WakeLock', svc)
        self.assertNotIn('AlarmManager', svc)


class BesideOffMainTests(unittest.TestCase):
    def test_check_beside_now_never_calls_local_addresses_on_main(self):
        svc = read('src/TunnelService.java')
        check = svc[svc.index('private void checkBesideNow()'):svc.index('private void pauseBeside()')]
        worker_start = check.index('new Thread(() -> {')
        post_start = check.index('main.post(() -> {')
        self.assertNotIn('Beside.localAddresses()', check[:worker_start])
        self.assertIn('Beside.localAddresses()', check[worker_start:post_start])
        self.assertNotIn('Beside.localAddresses()', check[post_start:])
        self.assertNotIn('main.hasCallbacks(besideTick)', svc)


class AndroidTvDayLongTests(unittest.TestCase):
    def test_tv_sleep_dream_link_change_trim_and_task_removal(self):
        svc = read('src/TunnelService.java')
        self.assertIn('PowerManager.ACTION_DEVICE_IDLE_MODE_CHANGED', svc)
        self.assertIn('Intent.ACTION_DREAMING_STOPPED', svc)
        self.assertIn('PowerBudget.effectiveAwake(screenOn, deviceIdle, sharing())', svc)
        self.assertIn('PowerBudget.shouldWakeRecover(darkSince, SystemClock.elapsedRealtime(), SLEPT_MS)', svc)
        self.assertIn('PowerBudget.linkPropertiesChanged(prev, fp)', svc)
        self.assertIn('session.look();', svc[svc.index('onLinkPropertiesChanged('):svc.index('Connection(Vault account')])
        self.assertIn('public void onTrimMemory(int level)', svc)
        self.assertIn('public void onLowMemory()', svc)
        self.assertIn('public void onTaskRemoved(Intent rootIntent)', svc)
        task_removed = svc[svc.index('public void onTaskRemoved('):svc.index('public void onDestroy()')]
        self.assertNotIn('stopSelf', task_removed)
        self.assertNotIn('closeTunnel', task_removed)
        # Keep open-mode restart intact without repeating the token.
        self.assertEqual(svc.count('START_STICKY'), 1)

        main = read('src/MainActivity.java')
        self.assertIn('public void onTrimMemory(int level)', main)
        self.assertIn('Model.trimMemory();', main)
        self.assertIn('Known.trimMemory(false);', main)

        known = read('src/search/Known.java')
        self.assertIn('public static void trimMemory(boolean severe)', known)
        model = read('src/state/Model.java')
        self.assertIn('public static void trimMemory()', model)

        core = read('src/session/CoreSession.java')
        self.assertIn('public synchronized void trimMemory()', core)
        self.assertIn("control.write('M')", core)

        go_main = read('engine/main.go')
        self.assertIn('return 40, 48 << 20', go_main)
        self.assertIn("case b[0] == 'M':", go_main)
        self.assertIn('debug.FreeOSMemory()', go_main)


class OldAndroidApiGuardTests(unittest.TestCase):
    def test_android_8_is_the_oldest_everywhere(self):
        for manifest in ('AndroidManifest.xml', 'tests/device/AndroidManifest.xml', 'tests/device/leak.xml', 'tests/device/life.xml'):
            root = ET.parse(PHONE / manifest).getroot()
            self.assertEqual(root.find('uses-sdk').get(NS + 'minSdkVersion'), '26', manifest)
        build = read('build.sh')
        self.assertRegex(build, r'(?m)^api=26\b')
        self.assertIn('--min-api 26 ', build)
        self.assertIn('setMinApiLevel(26)', read('tests/levels/Levels.java'))
        self.assertIn("minSdkVersion:'26'", read('release/release.py'))
        self.assertEqual((ROOT / 'packaging/fdroid/build.sh').read_text(encoding='utf-8').count('--min-api 26 '), 2)
        for signer in ('release/SignApk.java', 'tests/TestApk.java'):
            text = read(signer)
            # Android 8 reads only the second kind of signature, Android 9 and later the third.
            self.assertIn('.setMinSdkVersion(26)', text)
            self.assertIn('.setMaxCheckedPlatformVersion(27)', text)
            self.assertIn('setMinCheckedPlatformVersion(28)', text)
        from proxy_workbench.vpn.devices import cable_install
        self.assertEqual(cable_install.MIN_SDK, 26)

    def test_nobody_asks_old_android_for_the_switch_that_it_does_not_tell(self):
        svc = read('src/TunnelService.java')
        self.assertEqual((svc.count('isLockdownEnabled()'), svc.count('isAlwaysOn()')), (1, 1))
        self.assertIn('return tellsLockdown() ? isLockdownEnabled()', svc)
        self.assertIn('return tellsLockdown() ? isAlwaysOn()', svc)
        for path in SRC.rglob('*.java'):
            if path.name != 'TunnelService.java':
                self.assertNotRegex(path.read_text(encoding='utf-8'), r'\bis(LockdownEnabled|AlwaysOn)\(', path.name)
        # Nothing on the screen or in a notice calls the internet closed there.
        self.assertIn('if (tellsLockdown() && locks()) {', svc[svc.index('public void onDestroy()'):])
        self.assertIn('Safety.state(TunnelService.this, health, tellsLockdown() ? locks() : null);', svc)
        auto = read('src/screens/settings/AutoScreen.java')
        self.assertLess(auto.index('if (!TunnelService.tellsLockdown()) p.hint(page, "help", t("old_block")'), auto.index('else if (always)'))
        self.assertIn('app::vpnSettings', auto)
        guard = read('src/ui/Guard.java')
        self.assertIn('Lang.t("old_title"), Lang.t("old_block"), "", app::vpnSettings', guard)

    def test_the_words_about_the_switch_exist_in_every_language(self):
        seen = {}
        for folder in sorted((PHONE / 'res').glob('values*')):
            if not (folder / 'strings.xml').exists():
                continue
            texts = {row.get('name'): row.text for row in ET.parse(folder / 'old_android.xml').getroot()}
            self.assertEqual(set(texts), {'old_title', 'old_block'}, folder.name)
            self.assertRegex(texts['old_block'], '8.{1,30}9', folder.name)
            seen[folder.name] = tuple(texts.values())
        self.assertEqual((len(seen), len(set(seen.values()))), (24, 24))

    def test_a_network_counts_as_open_where_android_never_says_it(self):
        base = read('src/session/LinkCallback.java')
        self.assertIn('@Override public void onBlockedStatusChanged(Network network, boolean blocked) { }', base)
        self.assertIn('if (!OldAndroid.tells(Build.VERSION.SDK_INT)) onBlockedStatusChanged(network, false);', base)
        # Whoever waits for this word before a start would wait for ever without the base class.
        waiting = {'TunnelService.java': 'links = new LinkCallback()', 'CheckPanel.java': 'class Pass extends LinkCallback',
                   'UsbPanel.java': 'callback = new LinkCallback()'}
        for path in SRC.rglob('*.java'):
            text = path.read_text(encoding='utf-8')
            if 'onBlockedStatusChanged(' in text and path.name != 'LinkCallback.java':
                self.assertIn(waiting[path.name], text)
        svc = read('src/TunnelService.java')
        links = svc[svc.index('links = new LinkCallback()'):svc.index('Connection(Vault account')]
        self.assertIn('super.onLinkPropertiesChanged(network, linkProperties);', links)
        # And whoever asked in the moment between two networks asks again, there only and not for ever.
        again = svc[svc.index('private void lookAgain()'):svc.index('private void selectDefault()')]
        self.assertIn('if (tellsLockdown() || phase() != Phase.WAITING || looks >= 6) return;', again)
        self.assertIn('main.postDelayed(reconcile, 500L << looks++);', again)
        self.assertIn('looks = 0;', svc[svc.index('private void reconsider('):svc.index('private String linkFingerprint(')])

    def test_newer_classes_have_a_way_without_them(self):
        look = read('src/check/Look.java')
        self.assertLess(look.index('if (Build.VERSION.SDK_INT < 29) {'), look.index('DnsResolver.getInstance()'))
        self.assertIn('asked.getAllByName(name)', look)
        self.assertIn('NAMES.allowCoreThreadTimeOut(true)', look)
        card = read('src/screens/CardScreen.java')
        save = card[card.index('private void save()'):]
        self.assertLess(save.index('if (Build.VERSION.SDK_INT < 29) {'), save.index('RELATIVE_PATH'))
        self.assertIn('Intent.ACTION_CREATE_DOCUMENT', read('src/MainActivity.java'))
        self.assertIn('if (Build.VERSION.SDK_INT >= 29) tile.setSubtitle(subtitle);', read('src/QuickTile.java'))
        self.assertIn('Build.VERSION.SDK_INT < 27 && !ui.dark ? View.SYSTEM_UI_FLAG_LIGHT_NAVIGATION_BAR : 0', read('src/MainActivity.java'))
        signin = read('src/screens/SignInScreen.java')
        self.assertIn('if (Build.VERSION.SDK_INT >= 29) return InetAddresses.parseNumericAddress(host);', signin)
        self.assertIn('Os.inet_pton(', signin)

    def test_a_list_that_does_not_fit_into_the_memory_ends_nothing(self):
        look = read('src/check/Look.java')
        ask = look[look.index('private Map<String, Object> ask(long limitMs)'):look.index('private static byte[] frame(')]
        full = ask[ask.index('catch (OutOfMemoryError full)'):ask.index('catch (Exception unavailable)')]
        self.assertIn('if (taken != null && !cancelled) return new LinkedHashMap<>();', full)
        self.assertIn('throw new IOException();', full)
        self.assertIn('catch (IOException | RuntimeException | OutOfMemoryError broken)', look)
        self.assertIn('OutOfMemoryError', read('tests/device/remote.py'))

    def test_old_phones_run_on_emulators(self):
        workflow = (ROOT / '.github/workflows/android-tv.yml').read_text(encoding='utf-8')
        for image in ('26;default', '27;default', '28;google_apis'):
            self.assertIn(f"system-images;android-{image};x86_64', device: pixel", workflow)
        self.assertEqual((workflow.count('key: yes}'), workflow.count('memory: 1024, ')), (3, 1))
        self.assertIn('tests/device/open_key.py packages/workbench-vpn-x86_64-test.apk', workflow)
        # boot.sh starts the emulator, and its third word is the memory.
        self.assertIn("boot.sh \"$SERIAL\" ${{ matrix.gpu || 'swiftshader_indirect' }} ${{ matrix.memory || 3072 }}", workflow)
        boot = read('tests/device/boot.sh')
        self.assertIn('memory=${3:-3072}', boot)
        self.assertIn('-memory "$memory"', boot)
        self.assertIn('self.api in (26, 27, 28, 29, 36, 37)', read('tests/device/leaktest.py'))

    def test_safe_api_28_and_29_calls_are_guarded(self):
        svc = read('src/TunnelService.java')
        self.assertNotRegex(svc, r'(?<!>= 29\) )builder\.setMetered\(false\)')
        self.assertIn('Build.VERSION.SDK_INT < 28 || caps.hasCapability(NetworkCapabilities.NET_CAPABILITY_NOT_SUSPENDED)', svc)

        applock = read('src/AppLock.java')
        self.assertIn('if (Build.VERSION.SDK_INT < 29) return false;', applock)
        self.assertIn('if (Build.VERSION.SDK_INT >= 28) frame.setAccessibilityPaneTitle(', applock)

        main = read('src/MainActivity.java')
        self.assertIn('Build.VERSION.SDK_INT >= 28 ? insets.getDisplayCutout() : null', main)
        self.assertIn('if (Build.VERSION.SDK_INT >= 28) page.setAccessibilityPaneTitle(', main)
        self.assertIn('if (Build.VERSION.SDK_INT >= 29)', main[main.index('public void networks()'):main.index('private void begin()')])

        autonet = read('src/AutoNetWatch.java')
        self.assertIn('if (Build.VERSION.SDK_INT >= 29) intent.setIdentifier(', autonet)

        tasker = read('src/TaskerControl.java')
        self.assertIn('if (android.os.Build.VERSION.SDK_INT >= 28) context.getMainExecutor()', tasker)

        autoupdate = read('src/update/AutoUpdate.java')
        plan = autoupdate[autoupdate.index('public static void plan('):autoupdate.index('private static void tonight(')]
        self.assertIn('if (Build.VERSION.SDK_INT >= 28)', plan)
        self.assertIn('JobInfo.NETWORK_TYPE_UNMETERED', plan)

        apkfiles = read('src/update/ApkFiles.java')
        self.assertIn('Build.VERSION.SDK_INT >= 28 ? PackageManager.GET_SIGNING_CERTIFICATES', apkfiles)
        self.assertIn('Build.VERSION.SDK_INT >= 28 ? info.getLongVersionCode() : info.versionCode', apkfiles)

        reserve = read('src/search/ReserveKeeper.java')
        self.assertIn('if (android.os.Build.VERSION.SDK_INT >= 28)', reserve[reserve.index('static boolean roaming('):reserve.index('public static boolean metered(')])

        discreet = read('src/DiscreetStore.java')
        self.assertIn('if (android.os.Build.VERSION.SDK_INT >= 28)', discreet[discreet.index('public static void nameTask('):])

        scan = read('src/screens/keys/ScanScreen.java')
        self.assertIn('if (android.os.Build.VERSION.SDK_INT >= 28)', scan[scan.index('public static String read('):])

        # All weighted Typeface.create and setAccessibilityHeading calls live behind Ui helpers.
        for path in sorted((SRC).rglob('*.java')):
            text = path.read_text(encoding='utf-8')
            if path.name == 'Ui.java':
                continue
            self.assertNotRegex(text, r'Typeface\.create\([^,]+,\s*\d+,\s*false\)', path.name)
            self.assertNotIn('.setAccessibilityHeading(true)', text, path.name)


if __name__ == '__main__':
    unittest.main()
