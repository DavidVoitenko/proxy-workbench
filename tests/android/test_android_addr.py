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


if __name__ == '__main__':
    unittest.main()
