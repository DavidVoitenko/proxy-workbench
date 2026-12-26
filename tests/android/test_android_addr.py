# SPDX-License-Identifier: GPL-3.0-only
"""Regression checks for Android address-leak protection (addr): continuity, wake recovery, NAT-T docs, Android 17."""
from pathlib import Path
import re
import unittest
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[2]
PHONE = ROOT / 'native/android-vpn'
NS = '{http://schemas.android.com/apk/res/android}'


class AndroidAddrTest(unittest.TestCase):
    def test_failed_restart_shows_the_live_app_scope_and_refusal(self):
        service = (PHONE / 'src/TunnelService.java').read_text(encoding='utf-8')
        home = (PHONE / 'src/screens/HomeScreen.java').read_text(encoding='utf-8')
        status = service[service.index('public static String status()'):service.index('private static String words(')]
        halted = home[home.index('private void halted()'):home.index('private void trouble()')]
        self.assertIn('blockedScope()', status)
        self.assertIn('TunnelService.blockedScope()', halted)
        scope = service[service.index('public static String blockedScope()'):].split('\n    }', 1)[0]
        for part in ('apart()', 'onlyApps()', 'lockdown()', '"apps_only_hint"', '"apps_direct"'):
            self.assertIn(part, scope)
        self.assertNotIn('.names()', scope)  # The notification never lists installed packages.
        restart = service[service.index('void restart(VpnRequest next)'):service.index('private void freeze()')]
        # A failed post-establish check leaves the new connection in charge of the retained interface.
        self.assertIn('connection.refusal = refusal;', restart)

    def test_old_timers_cannot_open_a_halted_tunnel(self):
        service = (PHONE / 'src/TunnelService.java').read_text(encoding='utf-8')
        freeze = service[service.index('private void freeze()'):service.index('private boolean reopened()')]
        self.assertIn('PauseAlarm.cancel(TunnelService.this);', freeze)
        self.assertLess(freeze.index('PauseAlarm.cancel('), freeze.index('AutoRun.halt('))
        start = service[service.index('public int onStartCommand('):service.index('if (STOP.equals(action))')]
        self.assertIn('PauseAlarm.AUTO_OFF.equals(action)', start)
        self.assertIn('connection.phase() == Recovery.Phase.HALTED', start)
        alarm = (PHONE / 'src/PauseAlarm.java').read_text(encoding='utf-8')
        self.assertNotIn('AutoRun.halt();', alarm)
        self.assertEqual(alarm.count('stopService(context, AUTO_OFF);'), 2)
        self.assertEqual(alarm.count('TunnelService.health.good()'), 2)
        receiver = alarm[alarm.index('@Override public void onReceive('):]
        self.assertLess(receiver.index('timer.expired('), receiver.index('AUTO_OFF.equals(action)'))

    def test_search_cannot_release_a_halted_tunnel(self):
        run = (PHONE / 'src/search/AutoRun.java').read_text(encoding='utf-8')
        for method, action in (('private void begin(MainActivity', 'prepare('),
                               ('public static void resume(Application', 'RUN.prepare('),
                               ('private void disconnect()', 'app.disconnect()')):
            with self.subTest(method=method):
                body = run[run.index(method):].split('\n    }', 1)[0]
                self.assertIn('TunnelService.phase() == Recovery.Phase.HALTED', body[:body.index(action)])
        save = run[run.index('private boolean save(OpenNodes choice)'):].split('\n    }', 1)[0]
        self.assertIn('return TunnelService.update(saved.state);', save)

    def test_tunnel_continuity_and_fail_closed(self):
        service = (PHONE / 'src/TunnelService.java').read_text(encoding='utf-8')
        restart = service[service.index('void restart(VpnRequest next)'):service.index('private void freeze()')]
        self.assertIn('ParcelFileDescriptor before = tun;', restart)
        self.assertLess(restart.index('establish(next, false);'), restart.index('finally { TunnelService.close(before); }'))
        self.assertIn('tun = before;', restart)
        self.assertIn('failedStart(next);', restart)

        update = service[service.index('boolean update(OpenNodes next)'):service.index('private void reported(')]
        self.assertIn('freeze();', update)
        self.assertNotIn('end(', update)

        protects = service[service.index('static boolean protectsSession('):service.index('static void reconnect(')]
        for part in ('Recovery.Phase.HALTED', 'current.always()', 'current.locked()',
                     'current.nodes.hide', 'current.nodes.tor()', 'Shield.level(context) != Shield.Level.ONE'):
            self.assertIn(part, protects)
        self.assertIn('if (!protectsSession(this)) AutoRun.bare();', service)
        self.assertIn('!protectsSession(this)', service[service.index('if (PAUSE.equals(action)'):service.index('if (STOP_PAUSED.equals(action)')])
        self.assertIn('AutoNetWatch.stillAtHome(this)', service)

        autonet = (PHONE / 'src/AutoNetWatch.java').read_text(encoding='utf-8')
        self.assertIn('if (TunnelService.protectsSession(context)) return;', autonet)
        self.assertIn('static boolean stillAtHome(', autonet)
        self.assertIn('TunnelService.protectsSession(context)', autonet[autonet.index('static boolean stillAtHome('):])

        pause = (PHONE / 'src/screens/PauseSheet.java').read_text(encoding='utf-8')
        self.assertIn('private static boolean protectPause(', pause)
        self.assertIn('app.state().tor()', pause)
        self.assertIn('Shield.level(app) != Shield.Level.ONE', pause)

        home = (PHONE / 'src/screens/HomeScreen.java').read_text(encoding='utf-8')
        self.assertIn('private void halted()', home)
        self.assertIn('else if (halted) halted();', home)
        self.assertIn('":" + halted + ":" + net;', home)
        self.assertLess(home.index('private void halted()'), home.index('private void trouble()'))
        trouble = home[home.index('private void trouble()'):]
        self.assertLess(trouble.index('bright.text()'), trouble.index('home_turn_off'))

    def test_wake_recovery_without_alarms(self):
        service = (PHONE / 'src/TunnelService.java').read_text(encoding='utf-8')
        self.assertNotIn('AlarmManager', service)
        self.assertIn('private static final long SLEPT_MS = 30_000L;', service)
        on_create = service[service.index('@Override public void onCreate()'):service.index('private void onRotateTick()')]
        self.assertIn('if (!screenOn) darkSince = SystemClock.elapsedRealtime();', on_create)
        woken = service[service.index('Intent.ACTION_SCREEN_ON.equals(action)'):service.index('AutoRun.screenOn();')]
        self.assertIn('connection.recheck();', woken)
        self.assertIn('connection.selectDefault();', woken)
        self.assertIn('look();', woken)

        recovery = (PHONE / 'src/session/Recovery.java').read_text(encoding='utf-8')
        check_now = recovery[recovery.index('public final boolean checkNow()'):recovery.index('public final boolean checkingManually()')]
        self.assertIn('if (phase == Phase.FAILED) renew();', check_now)
        self.assertIn('else if (phase == Phase.SETTLING && pending != null && now() >= pendingAt)', check_now)

        core = (PHONE / 'src/session/CoreSession.java').read_text(encoding='utf-8')
        self.assertIn('control(output);', core)
        self.assertNotIn('if (open != null) control(output);', core)

        go_main = (PHONE / 'engine/main.go').read_text(encoding='utf-8')
        self.assertIn('waitForPrivateCheck(nudge)', go_main)
        self.assertIn('func waitForPrivateCheck(', go_main)

    def test_nat_t_keepalive_not_used_and_documented(self):
        for path in (PHONE / 'src').rglob('*.java'):
            code = path.read_text(encoding='utf-8')
            self.assertNotIn('IpSecManager', code, path.name)
            self.assertNotIn('createSocketKeepalive', code, path.name)
        for doc in ('docs/phone/phone-networks.md', 'docs/phone/phone-networks.ru.md'):
            text = (ROOT / doc).read_text(encoding='utf-8')
            self.assertIn('https://github.com/GrapheneOS/os-issue-tracker/issues/8617', text, doc)
            self.assertIn('https://developer.android.com/reference/android/net/VpnService', text, doc)
            self.assertIn('https://developer.android.com/reference/android/net/SocketKeepalive', text, doc)
            self.assertNotIn('—', text, doc)

    def test_android_17_manifest_fgs_receivers_and_stops(self):
        root = ET.parse(PHONE / 'AndroidManifest.xml').getroot()
        sdk = root.find('uses-sdk')
        self.assertEqual(sdk.get(NS + 'minSdkVersion'), '29')
        self.assertEqual(sdk.get(NS + 'targetSdkVersion'), '35')
        perms = {row.get(NS + 'name') for row in root.findall('uses-permission')}
        self.assertIn('android.permission.FOREGROUND_SERVICE_SYSTEM_EXEMPTED', perms)
        app = root.find('application')
        vpn = next(row for row in app.findall('service') if row.get(NS + 'name') == '.TunnelService')
        self.assertEqual(vpn.get(NS + 'foregroundServiceType'), 'systemExempted')
        for elem in app.iter():
            self.assertIsNone(elem.get(NS + 'screenOrientation'))
            self.assertNotEqual(elem.get(NS + 'resizeableActivity'), 'false')
        for tag in ('service', 'receiver'):
            for elem in app.findall(tag):
                name = elem.get(NS + 'name')
                if name != '.QuickTile':
                    self.assertEqual(elem.get(NS + 'exported'), 'false', name)

        service = (PHONE / 'src/TunnelService.java').read_text(encoding='utf-8')
        enter = service[service.index('private void enterForeground('):service.index('private void stopCancelledStart()')]
        self.assertIn('if (Build.VERSION.SDK_INT >= 34)', enter)
        self.assertIn('startForeground(1, notification(message), ServiceInfo.FOREGROUND_SERVICE_TYPE_SYSTEM_EXEMPTED);', enter)

        for path in (PHONE / 'src').rglob('*.java'):
            lines = path.read_text(encoding='utf-8').splitlines()
            for idx, line in enumerate(lines):
                if re.search(r'(?<!un)registerReceiver\(', line):
                    window = '\n'.join(lines[max(0, idx - 1):idx + 2])
                    self.assertIn('Build.VERSION.SDK_INT >= 33', window, f'{path.name}:{idx + 1}')
                    self.assertIn('RECEIVER_NOT_EXPORTED', window, f'{path.name}:{idx + 1}')

        autorun = (PHONE / 'src/search/AutoRun.java').read_text(encoding='utf-8')
        disc = autorun[autorun.index('private void disconnect()'):autorun.index('@Override public void use(Way way)')]
        self.assertIn('catch (RuntimeException refused)', disc)
        self.assertIn('context.stopService(', disc)

        tile = (PHONE / 'src/QuickTile.java').read_text(encoding='utf-8')
        stop = tile[tile.index('private void stop()'):tile.index('private void start()')]
        self.assertIn('catch (RuntimeException refused)', stop)
        self.assertIn('stopService(', stop)

        build = (PHONE / 'build.sh').read_text(encoding='utf-8')
        self.assertIn('< 16384', build)

    def test_pause_sheet_checks_live_session_protection(self):
        service = (PHONE / 'src/TunnelService.java').read_text(encoding='utf-8')
        self.assertIn('public static boolean protectsSession(Context context)', service)
        pause = (PHONE / 'src/screens/PauseSheet.java').read_text(encoding='utf-8')
        protect = pause[pause.index('private static boolean protectPause('):pause.index('public static void askNotificationPause(')]
        self.assertIn('TunnelService.protectsSession(app)', protect)

    def test_halted_restart_checks_tor_warp_and_sealed_consent(self):
        service = (PHONE / 'src/TunnelService.java').read_text(encoding='utf-8')
        restart = service[service.index('void restart(VpnRequest next)'):service.index('private void freeze()')]
        halted = restart[restart.index('if (phase() == Phase.HALTED)'):restart.index('ParcelFileDescriptor before = tun;')]
        for check in (
            'saved.tor() && !Tor.on(TunnelService.this)',
            'saved.warp() && !Warp.accepted(TunnelService.this)',
            'Shield.sealed(TunnelService.this) && !Warp.accepted(TunnelService.this)',
        ):
            self.assertIn(check, halted)

    def test_stop_service_fallback_records_manual_off_and_cancels_pause(self):
        autorun = (PHONE / 'src/search/AutoRun.java').read_text(encoding='utf-8')
        self.assertIn('import org.proxyworkbench.vpn.AutoNetWatch;', autorun)
        self.assertIn('import org.proxyworkbench.vpn.PauseAlarm;', autorun)
        disc = autorun[autorun.index('private void disconnect()'):autorun.index('@Override public void use(Way way)')]
        fallback = disc[disc.index('catch (RuntimeException refused)'):]
        self.assertLess(fallback.index('context.stopService('), fallback.index('PauseAlarm.cancel(context);'))
        self.assertLess(fallback.index('context.stopService('), fallback.index('AutoNetWatch.manualOff(context);'))

        tile = (PHONE / 'src/QuickTile.java').read_text(encoding='utf-8')
        stop = tile[tile.index('private void stop()'):tile.index('private void start()')]
        fallback = stop[stop.index('catch (RuntimeException refused)'):]
        self.assertLess(fallback.index('stopService('), fallback.index('PauseAlarm.cancel(this);'))
        self.assertLess(fallback.index('stopService('), fallback.index('AutoNetWatch.manualOff(this);'))

    def test_wake_grace_pure_java_and_wired_into_recovery(self):
        wake_grace_path = PHONE / 'src/session/WakeGrace.java'
        wake_grace = wake_grace_path.read_text(encoding='utf-8')
        self.assertIsNone(re.search(r'^import android|android\.os\.|Context context|extends Screen', wake_grace, re.M))
        for symbol in (
            'WAKE_WINDOW_MS = 30_000L;',
            'MAX_SPAN_MS = 120_000L;',
            'FIRST_RETRY_MS = 3_000L;',
            'NEXT_RETRY_MS = 5_000L;',
            'LIVE_FAILURE_LIMIT = 3;',
            'MAX_RETRIES = 3;',
            'public void onWake(long nowMs)',
            'public void onSuccess()',
            'public void onNetworkLost()',
            'public void onRetryStarted()',
            'public boolean onNetworkReady(long nowMs)',
            'public Decision onFailure(long nowMs, boolean networkLive, boolean networkValidated)',
        ):
            self.assertIn(symbol, wake_grace)

        self.assertTrue((PHONE / 'tests/unit/session/WakeGraceTest.java').is_file())
        build = (PHONE / 'build.sh').read_text(encoding='utf-8')
        self.assertIn('session.WakeGraceTest', build)

        recovery = (PHONE / 'src/session/Recovery.java').read_text(encoding='utf-8')
        for part in (
            'private final WakeGrace wakeGrace = new WakeGrace();',
            'public final void woke()',
            'public final void wakeHealthy()',
            'private void laterWake(long delay)',
            'pendingWake && wakeGrace.onNetworkReady(now())',
            'WakeGrace.Decision decision = wakeGrace.onFailure(now(), live, validated);',
            'tell(Phase.SETTLING, "note_checking_dns", "note_blocked");',
        ):
            self.assertIn(part, recovery)

        recovery_test = (PHONE / 'tests/unit/session/RecoveryTest.java').read_text(encoding='utf-8')
        self.assertIn('private static void wakeGrace()', recovery_test)
        self.assertIn('wakeGrace();', recovery_test[recovery_test.index('public static void main('):])

        service = (PHONE / 'src/TunnelService.java').read_text(encoding='utf-8')
        self.assertNotIn('AlarmManager', service)
        look = service[service.index('public static void look()'):service.index('public static boolean examine(')]
        self.assertIn('current.woke();', look)
        reported = service[service.index('private void reported(OpenNodes.Report fresh)'):service.index('@Override public void cancelWorker()')]
        self.assertIn('wakeHealthy();', reported)

    def test_halted_restart_refusal_reports_existing_localized_reasons(self):
        service = (PHONE / 'src/TunnelService.java').read_text(encoding='utf-8')
        self.assertIn('public static String reconnectRefusal()', service)
        restart = service[service.index('void restart(VpnRequest next)'):service.index('private void freeze()')]
        self.assertIn('refusal = null;', restart)
        for branch in (
            'saved.tor() && !Tor.on(TunnelService.this)',
            'saved.warp() && !Warp.accepted(TunnelService.this)',
            'Shield.sealed(TunnelService.this) && !Warp.accepted(TunnelService.this)',
            'if (nodes.exposed(saved))',
            'if (bare(TunnelService.this, saved))',
            'catch (Exception unreadable)',
            'catch (Exception failure)',
        ):
            idx = restart.index(branch)
            self.assertIn('refusal =', restart[idx:idx + 600], branch)

        main = (PHONE / 'src/MainActivity.java').read_text(encoding='utf-8')
        reconnect = main[main.index('public void reconnect()'):main.index('private VpnRequest openRequest()')]
        for part in ('if (starting())', 'if (!readable()', 'TunnelService.reconnectRefusal()', 'say(why, Ui.BAD)'):
            self.assertIn(part, reconnect)

        res_dirs = sorted(p for p in (PHONE / 'res').iterdir() if p.is_dir() and p.name.startswith('values'))
        locale_strings = {}
        for d in res_dirs:
            strings = {}
            for xml_path in sorted(d.glob('*.xml')):
                for elem in ET.parse(xml_path).getroot().findall('string'):
                    strings[elem.attrib['name']] = elem.text or ''
            locale_strings[d.name] = strings

        referenced_keys = set(re.findall(r'Lang\.t\("([a-z0-9_]+)"\)', restart + '\n' + reconnect))
        self.assertTrue(referenced_keys)
        for key in sorted(referenced_keys):
            for locale, strings in locale_strings.items():
                self.assertIn(key, strings, f'Missing {key} in {locale}')
                self.assertNotIn('%', strings[key], f'Unexpected placeholder in {locale}/{key}')

        en_keys = set(locale_strings['values'])
        drawables = {p.stem for p in (PHONE / 'res').glob('drawable*/*')}
        problem_src = (PHONE / 'src/state/Problem.java').read_text(encoding='utf-8')
        problem_groups = problem_src[problem_src.index('GROUPS = {'):problem_src.index('};')]
        problem_codes = set(re.findall(r'"([a-z0-9_]+)"', problem_groups))
        allowed_literals = en_keys | drawables | problem_codes
        for name in ('src/TunnelService.java', 'src/session/Recovery.java', 'src/MainActivity.java'):
            code = (PHONE / name).read_text(encoding='utf-8')
            code = re.sub(r'(?m)^\s*(?://|\*|/\*).*$', '', code)
            for literal in re.findall(r'"([a-z]+(?:_[a-z0-9]+)+)"', code):
                self.assertIn(literal, allowed_literals, f'Non-resource snake_case literal {literal} in {name}')


if __name__ == '__main__':
    unittest.main()
