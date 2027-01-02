# SPDX-License-Identifier: GPL-3.0-only
"""Static checks for automatic VPN in strange Wi-Fi and mobile networks (autonet)."""
from pathlib import Path
import re
import unittest
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[2]
PHONE = ROOT / 'native/android-vpn'
NS = '{http://schemas.android.com/apk/res/android}'

ONE_COUNTRY = re.compile(
    r'госуслуг|держпослуг|\bросси|\bрф\b|\bсбер|яндекс|мтс\b|мегафон|билайн|теле2|rustore|вконтакте|russia|\biran|иран|china\b|китай|türkiye|turkey',
    re.I,
)
KEY_WORD = re.compile(r'(?iu)\bkeys?\b|(?<![а-яіїє])ключ(?!ен|а?ть|и(?:те|ть|л))')
NOT_TESTED = re.compile(r'not tested|не тестировал|не проверялся на|не проверено', re.I)
PLACEHOLDER = re.compile(r'%(.)(\$s)?')


def load_xml(folder, filename):
    path = PHONE / 'res' / folder / filename
    rows = ET.parse(path).getroot().findall('string')
    result = {}
    for row in rows:
        name = row.get('name')
        assert name not in result, f'Duplicate {name} in {path}'
        result[name] = row.text or ''
    return result


class AutoNetTexts(unittest.TestCase):
    def setUp(self):
        self.en = load_xml('values', 'auto_net.xml')
        self.ru = load_xml('values-ru', 'auto_net.xml')

    def test_identical_keys_and_clean_values(self):
        self.assertEqual(set(self.en), set(self.ru))
        self.assertGreaterEqual(len(self.en), 40)
        for lang, table in (('en', self.en), ('ru', self.ru)):
            for name, text in table.items():
                with self.subTest(lang=lang, name=name):
                    self.assertTrue(name.startswith('autonet_'), f'{name} must start with autonet_')
                    self.assertTrue(text.strip() and text == text.strip())
                    self.assertNotIn('!', text)
                    self.assertNotIn('\u2014', text)
                    self.assertNotIn('\u2013', text)
                    self.assertNotIn("'", text)
                    self.assertNotIn('"', text)
                    self.assertNotIn('  ', text)
                    self.assertNotRegex(text, ONE_COUNTRY)
                    self.assertNotRegex(text, KEY_WORD)
                    self.assertNotRegex(text, NOT_TESTED)
                    en_ph = []
                    for match in PLACEHOLDER.finditer(self.en[name]):
                        self.assertIsNotNone(match.group(2), f'Unnumbered placeholder in en {name}: {self.en[name]}')
                        en_ph.append(match.group(1))
                    ph = []
                    for match in PLACEHOLDER.finditer(text):
                        self.assertIsNotNone(match.group(2), f'Unnumbered placeholder in {lang} {name}: {text}')
                        ph.append(match.group(1))
                    self.assertEqual(sorted(ph), sorted(en_ph))

    def test_required_exact_labels(self):
        self.assertEqual(self.ru['autonet_title'], 'В чужом Wi-Fi включать VPN')
        self.assertEqual(self.en['autonet_title'], 'Turn on in a strange Wi-Fi')
        self.assertEqual(self.ru['autonet_now_strange'], 'Сейчас: чужая сеть')
        self.assertEqual(self.en['autonet_now_strange'], 'Now: strange network')
        self.assertEqual(self.ru['autonet_mark_home'], 'Это дома')
        self.assertEqual(self.en['autonet_mark_home'], 'This is home')

    def test_all_autonet_keys_are_referenced_in_src(self):
        java_text = '\n'.join(p.read_text(encoding='utf-8') for p in (PHONE / 'src').rglob('*.java'))
        used = set(re.findall(r'"(autonet_[a-z0-9_]+)"', java_text))
        missing = set(self.en) - used
        self.assertEqual(missing, set(), f'Unused auto_net.xml keys: {sorted(missing)}')


class AutoNetWiring(unittest.TestCase):
    def test_pure_class_has_no_android_or_java11_apis(self):
        src = (PHONE / 'src/state/AutoNet.java').read_text(encoding='utf-8')
        self.assertIsNone(re.search(r'^import android|android\.os\.|Context context|extends Screen', src, re.M))
        for api in ('List.of(', 'Set.of(', 'Map.of(', '.isBlank('):
            self.assertNotIn(api, src)

    def test_manifest_adds_receiver_without_location_wifi_or_wakelock_permissions(self):
        root = ET.parse(PHONE / 'AndroidManifest.xml').getroot()
        perms = {row.get(NS + 'name').rsplit('.', 1)[1] for row in root.findall('uses-permission')}
        for forbidden in ('ACCESS_FINE_LOCATION', 'ACCESS_COARSE_LOCATION', 'ACCESS_BACKGROUND_LOCATION',
                          'ACCESS_WIFI_STATE', 'WAKE_LOCK', 'CHANGE_WIFI_STATE'):
            self.assertNotIn(forbidden, perms)
        receivers = {row.get(NS + 'name'): row for row in root.find('application').findall('receiver')}
        self.assertIn('.AutoNetReceiver', receivers)
        self.assertEqual(receivers['.AutoNetReceiver'].get(NS + 'exported'), 'false')

    def test_where_reuses_salted_hash_without_wifi_names_or_location(self):
        where = (PHONE / 'src/search/Where.java').read_text(encoding='utf-8')
        self.assertIn('public static String print(Context context, Network network)', where)
        self.assertIn('hash(context, raw, "")', where)
        self.assertNotIn('WifiManager', where)
        self.assertNotIn('getSSID', where)
        self.assertNotIn('getBSSID', where)

    def test_watch_uses_pending_intent_validated_and_notification_fallback(self):
        watch = (PHONE / 'src/AutoNetWatch.java').read_text(encoding='utf-8')
        self.assertIn('registerNetworkCallback(', watch)
        self.assertIn('PendingIntent.getBroadcast(', watch)
        self.assertIn('PendingIntent.FLAG_MUTABLE', watch)
        self.assertIn('NET_CAPABILITY_VALIDATED', watch)
        self.assertIn('catch (RuntimeException refused)', watch)
        self.assertIn('TunnelService.icon(context)', watch)
        self.assertNotIn('WakeLock', watch)
        self.assertNotIn('Timer(', watch)
        self.assertNotIn('ScheduledExecutor', watch)
        self.assertNotIn('WifiManager', watch)
        self.assertNotIn('prepare(this)', watch)
        self.assertIn('VpnService.prepare(context)', watch)
        self.assertIn('channel.setLockscreenVisibility(Notification.VISIBILITY_SECRET)', watch)

    def test_screens_service_boot_main_store_and_build_wiring(self):
        auto = (PHONE / 'src/screens/settings/AutoScreen.java').read_text(encoding='utf-8')
        self.assertIn('new AutoNetScreen()', auto)
        self.assertIn('AutoNetStore.load(app)', auto)
        self.assertIn('autonet_title', auto)

        screen = (PHONE / 'src/screens/settings/AutoNetScreen.java').read_text(encoding='utf-8')
        self.assertIn('autonet_mark_home', screen)
        self.assertIn('autonet_router_note', screen)
        self.assertIn('autonet_mobile', screen)
        self.assertIn('ACTION_IGNORE_BATTERY_OPTIMIZATION_SETTINGS', screen)
        self.assertIn('app::vpnSettings', screen)
        self.assertNotIn('entry.id', screen.split('p.text(row,')[1].split(';')[0])

        more = (PHONE / 'src/screens/MoreScreen.java').read_text(encoding='utf-8')
        self.assertIn('case "AutoNetScreen": return new AutoNetScreen();', more)

        service = (PHONE / 'src/TunnelService.java').read_text(encoding='utf-8')
        self.assertIn('AutoNetWatch.manualOff(this)', service)
        self.assertIn('AutoNetWatch.manualOn(this)', service)
        self.assertIn('AutoNetWatch.onAutoStart(this)', service)
        self.assertIn('AutoNetWatch.onStopped(this)', service)

        restarted = (PHONE / 'src/Restarted.java').read_text(encoding='utf-8')
        self.assertIn('AutoNetWatch.sync(context, true)', restarted)

        main = (PHONE / 'src/MainActivity.java').read_text(encoding='utf-8')
        self.assertIn('AutoNetWatch.sync(this)', main)

        store = (PHONE / 'src/servers/OpenStore.java').read_text(encoding='utf-8')
        self.assertIn('AutoNetWatch.cleared(context)', store)

        build = (PHONE / 'build.sh').read_text(encoding='utf-8')
        self.assertIn('state.AutoNetTest', build)

    def test_docs_mention_strange_wifi_without_forbidden_punctuation(self):
        en = (ROOT / 'docs/start/phone-android.md').read_text(encoding='utf-8')
        ru = (ROOT / 'docs/start/phone-android.ru.md').read_text(encoding='utf-8')
        self.assertIn('Turn on in a strange Wi-Fi', en)
        self.assertIn('В чужом Wi-Fi включать VPN', ru)
        for text in (en, ru):
            for line in text.splitlines():
                if 'Turn on in a strange Wi-Fi' in line or 'В чужом Wi-Fi включать VPN' in line:
                    self.assertNotIn('!', line)
                    self.assertNotIn('\u2014', line)

    def test_no_forbidden_logging_in_new_or_touched_files(self):
        for rel in (
            'src/state/AutoNet.java',
            'src/search/Where.java',
            'src/AutoNetStore.java',
            'src/AutoNetWatch.java',
            'src/AutoNetReceiver.java',
            'src/screens/settings/AutoNetScreen.java',
            'src/screens/settings/AutoScreen.java',
            'src/screens/MoreScreen.java',
            'src/TunnelService.java',
            'src/Restarted.java',
            'src/MainActivity.java',
            'src/servers/OpenStore.java',
        ):
            code = (PHONE / rel).read_text(encoding='utf-8')
            self.assertNotRegex(code, r'\bandroid\.util\.Log\b|printStackTrace|System\.(?:out|err)\.', rel)


class AfterAPause(unittest.TestCase):
    def test_a_pause_and_a_restart_keep_that_the_vpn_turned_on_by_itself(self):
        def part(file, begin, end):
            source = (PHONE / 'src' / file).read_text(encoding='utf-8')
            return source[source.index(begin):source.index(end, source.index(begin))]
        self.assertIn('paused(System.currentTimeMillis())', part('AutoNetWatch.java', 'public static void onStopped(', '\n    }\n'))
        for file, begin in (('PauseAlarm.java', 'public static void resumeNow('), ('TunnelService.java', 'static void restarted(')):
            self.assertIn('AutoNetWatch.EXTRA_AUTO, AutoNetStore.autoStarted(context)', part(file, begin, '\n    }\n'))


if __name__ == '__main__':
    unittest.main()
