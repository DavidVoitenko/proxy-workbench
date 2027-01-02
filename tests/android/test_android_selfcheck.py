# SPDX-License-Identifier: GPL-3.0-only
"""Static checks for Self-check ("Is everything all right") texts, SelfCheck purity, screens, and docs."""
from pathlib import Path
import re
import unittest
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[2]
PHONE = ROOT / 'native/android-vpn'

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


def existing_health_keys(folder):
    keys = set()
    for path in sorted((PHONE / 'res' / folder).glob('*.xml')):
        if path.name == 'health.xml':
            continue
        for row in ET.parse(path).getroot().findall('string'):
            name = row.get('name')
            if name and name.startswith('health_'):
                keys.add(name)
    return keys


class SelfCheckTexts(unittest.TestCase):
    def setUp(self):
        self.en = load_xml('values', 'health.xml')
        self.ru = load_xml('values-ru', 'health.xml')

    def test_identical_health_keys_no_collisions_and_clean_values(self):
        self.assertEqual(set(self.en), set(self.ru))
        self.assertGreaterEqual(len(self.en), 100)
        self.assertEqual(set(self.en) & existing_health_keys('values'), set())
        self.assertEqual(set(self.ru) & existing_health_keys('values-ru'), set())
        for lang, table in (('en', self.en), ('ru', self.ru)):
            for name, text in table.items():
                with self.subTest(lang=lang, name=name):
                    self.assertTrue(name.startswith('health_'), f'{name} must start with health_')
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
        self.assertEqual(self.ru['health_title'], 'Всё ли в порядке')
        self.assertEqual(self.en['health_title'], 'Is everything all right')
        self.assertEqual(self.ru['health_run'], 'Проверить')
        self.assertEqual(self.en['health_run'], 'Check')
        self.assertEqual(self.ru['health_copy'], 'Скопировать отчёт')
        self.assertEqual(self.en['health_copy'], 'Copy report')
        self.assertEqual(self.ru['health_summary_ok'], 'Всё в порядке')
        self.assertEqual(self.en['health_summary_ok'], 'Everything is all right')

    def test_all_new_health_keys_are_referenced_in_src(self):
        java_text = '\n'.join(p.read_text(encoding='utf-8') for p in (PHONE / 'src').rglob('*.java'))
        used = set(re.findall(r'"(health_[a-z0-9_]+)"', java_text))
        missing = set(self.en) - used
        self.assertEqual(missing, set(), f'Unused health.xml keys: {sorted(missing)}')


class SelfCheckWiring(unittest.TestCase):
    def test_self_check_is_pure_jvm_java8_with_exact_order(self):
        src = (PHONE / 'src/check/SelfCheck.java').read_text(encoding='utf-8')
        self.assertIsNone(re.search(r'^import android|android\.os\.|Context context|extends Screen', src, re.M))
        for banned in ('List.of(', 'Map.of(', '.isBlank(', 'android.util.Log', 'printStackTrace', 'System.out.', 'System.err.'):
            self.assertNotIn(banned, src)
        enum_body = src[src.index('public enum Item {'):src.index('}\n\n    public enum Action')]
        items = re.findall(r'\b[A-Z_]+\b', enum_body.split('{', 1)[1])
        self.assertEqual(items, [
            'INTERNET', 'CLOCK', 'NETWORK', 'OTHER_VPN', 'VPN_PERMISSION',
            'LISTS', 'RESERVE', 'ENGINE', 'CONNECTION', 'BATTERY',
            'NOTIFICATIONS', 'FREE_SPACE', 'UPDATE', 'CRASH',
        ])

    def test_health_screen_privacy_and_reuse(self):
        src = (PHONE / 'src/screens/HealthScreen.java').read_text(encoding='utf-8')
        self.assertNotIn('Look.allowed(', src)
        self.assertNotIn('VpnService.prepare(', src)
        self.assertNotIn('app.connect()', src)
        self.assertNotRegex(src, r'\bandroid\.util\.Log\b|printStackTrace|System\.(?:out|err)\.')
        self.assertNotRegex(src, r'URLConnection|openStream\(|WebView')
        for needed in (
            'WhyScreen.directWouldShow(',
            'WhyScreen.checkAllowed(',
            'Look.engine(',
            'ClosedNetScreen.networkState(',
            'ReserveKeeper.status(',
            'Known.listsStatus(',
            'AutoUpdate.ready(',
            'AutoUpdate.known(',
            'Checkup.result(',
            'Crash.text(',
            'Crash.show(',
            'Model.others(',
            'SelfCheck.evaluate(',
            'app.copy(report.plainText)',
            'input.doubled = Shield.doubled(app) && !Shield.sealed(app);',
        ):
            self.assertIn(needed, src)

    def test_support_more_and_home_wiring(self):
        support = (PHONE / 'src/screens/SupportScreen.java').read_text(encoding='utf-8')
        self.assertIn('new HealthScreen()', support)
        self.assertLess(support.index('new HealthScreen()'), support.index('Crash.show(app)'))

        more = (PHONE / 'src/screens/MoreScreen.java').read_text(encoding='utf-8')
        self.assertIn('case "HealthScreen": return new HealthScreen();', more)

        home = (PHONE / 'src/screens/HomeScreen.java').read_text(encoding='utf-8')
        trouble = home[home.index('private void trouble()'):]
        self.assertIn('ui_other_ways', trouble)
        self.assertIn('new HealthScreen()', trouble)
        self.assertGreater(trouble.index('new HealthScreen()'), trouble.index('ui_other_ways'))

    def test_docs_contain_self_check_sections(self):
        ru = (ROOT / 'docs/start/it-does-not-work.ru.md').read_text(encoding='utf-8')
        en = (ROOT / 'docs/start/it-does-not-work.md').read_text(encoding='utf-8')
        ru_sec = ru[ru.index('## Всё ли в порядке'):ru.index('## Спросить людей')]
        en_sec = en[en.index('## Is everything all right'):en.index('## Ask people')]
        for text in (ru_sec, en_sec):
            self.assertNotIn('!', text)
            self.assertNotIn('\u2014', text)
            self.assertNotIn('\u2013', text)
            self.assertNotRegex(text, ONE_COUNTRY)
            self.assertNotRegex(text, KEY_WORD)
            self.assertNotRegex(text, NOT_TESTED)


if __name__ == '__main__':
    unittest.main()
