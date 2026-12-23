# SPDX-License-Identifier: GPL-3.0-only
"""Static checks for quick daily features: pause, notification actions, widget, recent countries, auto-off."""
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
NOT_TESTED = re.compile(r'not tested|не проверено', re.I)
PLACEHOLDER = re.compile(r'%(.)(\$s)?')


def load_quick(folder):
    path = PHONE / 'res' / folder / 'quick.xml'
    rows = ET.parse(path).getroot().findall('string')
    result = {}
    for row in rows:
        name = row.get('name')
        assert name not in result, f'Duplicate {name} in {path}'
        result[name] = row.text or ''
    return result


class QuickTexts(unittest.TestCase):
    def setUp(self):
        self.en = load_quick('values')
        self.ru = load_quick('values-ru')

    def test_both_files_have_identical_quick_keys_and_clean_values(self):
        self.assertEqual(set(self.en), set(self.ru))
        self.assertEqual(len(self.en), 18)
        for lang, table in (('en', self.en), ('ru', self.ru)):
            for name, text in table.items():
                with self.subTest(lang=lang, name=name):
                    self.assertTrue(name.startswith('quick_'), f'{name} must start with quick_')
                    self.assertTrue(text.strip() and text == text.strip())
                    self.assertNotIn('!', text)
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

    def test_exact_required_words(self):
        self.assertEqual(self.ru['quick_pause'], 'Пауза')
        self.assertEqual(self.en['quick_pause'], 'Pause')
        self.assertEqual(self.ru['quick_resume_now'], 'Включить сейчас')
        self.assertEqual(self.en['quick_resume_now'], 'Turn on now')
        self.assertEqual(self.ru['quick_off_hour'], 'Отключить через час')
        self.assertEqual(self.en['quick_off_hour'], 'Turn off in an hour')
        self.assertEqual(self.ru['quick_widget_pin'], 'Поставить кнопку на главный экран')
        self.assertEqual(self.ru['quick_remove'], 'Убрать')

    def test_all_quick_keys_are_referenced_in_src(self):
        java_text = '\n'.join(p.read_text(encoding='utf-8') for p in (PHONE / 'src').rglob('*.java'))
        used = set(re.findall(r'"(quick_[a-z0-9_]+)"', java_text))
        self.assertEqual(used, set(self.en))
        self.assertEqual(used, set(self.ru))


class QuickPurityAndWiring(unittest.TestCase):
    def test_pure_classes_have_no_android_or_java11_apis(self):
        for rel in ('src/state/PauseTimer.java', 'src/state/WidgetFace.java', 'src/state/RecentCountries.java'):
            src = (PHONE / rel).read_text(encoding='utf-8')
            self.assertIsNone(re.search(r'^import android|android\.os\.|Context context|extends Screen', src, re.M), rel)
            self.assertNotIn('List.of(', src, rel)
            self.assertNotIn('Set.of(', src, rel)
            self.assertNotIn('.isBlank(', src, rel)

    def test_manifest_adds_widget_and_pause_receiver_without_new_permissions(self):
        root = ET.parse(PHONE / 'AndroidManifest.xml').getroot()
        perms = {row.get(NS + 'name').rsplit('.', 1)[1] for row in root.findall('uses-permission')}
        self.assertNotIn('SCHEDULE_EXACT_ALARM', perms)
        self.assertNotIn('USE_EXACT_ALARM', perms)
        receivers = {row.get(NS + 'name'): row for row in root.find('application').findall('receiver')}
        self.assertIn('.PauseAlarm', receivers)
        self.assertIn('.Widget', receivers)
        self.assertEqual(receivers['.PauseAlarm'].get(NS + 'exported'), 'false')
        self.assertEqual(receivers['.Widget'].get(NS + 'exported'), 'false')

    def test_pause_alarm_uses_set_and_allow_while_idle_and_boot(self):
        src = (PHONE / 'src/PauseAlarm.java').read_text(encoding='utf-8')
        self.assertIn('setAndAllowWhileIdle', src)
        self.assertIn('PauseTimer.canPause(', src)
        self.assertIn('static boolean boot(', src)
        self.assertNotIn('setExact', src)

    def test_pause_does_not_send_stop_through_autorun_halt(self):
        alarm = (PHONE / 'src/PauseAlarm.java').read_text(encoding='utf-8')
        pause = alarm[alarm.index('public static void pause('):alarm.index('public static void autoOff(')]
        self.assertIn('AutoRun.halt(false);', pause)
        self.assertNotIn('AutoRun.halt();', pause)
        run = (PHONE / 'src/search/AutoRun.java').read_text(encoding='utf-8')
        stop = run[run.index('@Override public void stop() {'):run.index('private void disconnect() {')]
        self.assertIn('disconnectOnStop', stop)

    def test_tunnel_service_notification_and_pause_wiring(self):
        src = (PHONE / 'src/TunnelService.java').read_text(encoding='utf-8')
        self.assertIn('action(this, "disconnect", STOP)', src)
        self.assertIn('action(this, "face_other", OTHER)', src)
        self.assertIn('action(this, "quick_pause", PAUSE)', src)
        self.assertIn('PauseAlarm.boot(context)', src)
        self.assertIn('connection.nodes.hide', src)
        self.assertIn('isLockdownEnabled()', src)
        self.assertIn('QuickStore.recordCountry(', src)
        self.assertIn('Widget.changed(this)', src)

    def test_home_auto_and_widget_wiring(self):
        home = (PHONE / 'src/screens/HomeScreen.java').read_text(encoding='utf-8')
        self.assertIn('PauseSheet.show(app)', home)
        self.assertIn('quick_resume_now', home)
        self.assertIn('recentCountries(code)', home)
        self.assertIn('QuickStore.hideRecent(app)', home)
        auto = (PHONE / 'src/screens/settings/AutoScreen.java').read_text(encoding='utf-8')
        self.assertIn('widgetRow(p);', auto)
        self.assertIn('Widget.offer(app)', auto)
        self.assertIn('quick_widget_pin', auto)
        widget = (PHONE / 'src/Widget.java').read_text(encoding='utf-8')
        self.assertIn('requestPinAppWidget', widget)
        self.assertIn('VpnService.prepare(context) == null', widget)

    def test_build_sh_runs_new_jvm_tests(self):
        build = (PHONE / 'build.sh').read_text(encoding='utf-8')
        for test in ('state.PauseTimerTest', 'state.WidgetFaceTest', 'state.RecentCountriesTest'):
            self.assertIn(test, build)

    def test_docs_mention_new_features(self):
        en = (ROOT / 'docs/start/phone-android.md').read_text(encoding='utf-8')
        ru = (ROOT / 'docs/start/phone-android.ru.md').read_text(encoding='utf-8')
        for word in ('Pause and auto turn off', 'Notification buttons', 'Home screen widget', 'Recent countries'):
            self.assertIn(word, en)
        for word in ('Пауза и отключение по времени', 'Кнопки в уведомлении', 'Виджет на главном экране', 'Недавние страны'):
            self.assertIn(word, ru)

    def test_no_forbidden_logging_in_new_or_touched_files(self):
        for rel in (
            'src/state/PauseTimer.java',
            'src/state/WidgetFace.java',
            'src/state/RecentCountries.java',
            'src/QuickStore.java',
            'src/PauseAlarm.java',
            'src/WidgetFlag.java',
            'src/Widget.java',
            'src/screens/PauseSheet.java',
            'src/screens/HomeScreen.java',
            'src/screens/settings/AutoScreen.java',
            'src/TunnelService.java',
        ):
            code = (PHONE / rel).read_text(encoding='utf-8')
            self.assertNotRegex(code, r'\bandroid\.util\.Log\b|printStackTrace|System\.(?:out|err)\.', rel)


if __name__ == '__main__':
    unittest.main()
