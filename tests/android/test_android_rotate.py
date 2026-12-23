# SPDX-License-Identifier: GPL-3.0-only
"""Static checks for periodic address rotation (rotate): texts, pure logic, wiring, permissions, and docs."""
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


def load_rotate(folder):
    path = PHONE / 'res' / folder / 'rotate.xml'
    rows = ET.parse(path).getroot().findall('string')
    result = {}
    for row in rows:
        name = row.get('name')
        assert name not in result, f'Duplicate {name} in {path}'
        result[name] = row.text or ''
    return result


class RotateTexts(unittest.TestCase):
    def setUp(self):
        self.en = load_rotate('values')
        self.ru = load_rotate('values-ru')

    def test_both_files_have_identical_rotate_keys_and_clean_values(self):
        self.assertEqual(set(self.en), set(self.ru))
        self.assertEqual(len(self.en), 9)
        for lang, table in (('en', self.en), ('ru', self.ru)):
            for name, text in table.items():
                with self.subTest(lang=lang, name=name):
                    self.assertTrue(name.startswith('rotate_'), f'{name} must start with rotate_')
                    self.assertTrue(text.strip() and text == text.strip())
                    self.assertNotIn('!', text)
                    self.assertNotIn('\u2014', text)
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
        self.assertEqual(self.ru['rotate_title'], 'Менять адрес самому')
        self.assertEqual(self.en['rotate_title'], 'Change the address by itself')
        self.assertEqual(self.ru['rotate_next'], 'Новый адрес через %1$s мин')
        self.assertEqual(self.en['rotate_next'], 'New address in %1$s min')

    def test_all_rotate_keys_are_referenced_in_src(self):
        java_text = '\n'.join(p.read_text(encoding='utf-8') for p in (PHONE / 'src').rglob('*.java'))
        used = set(re.findall(r'"(rotate_[a-z0-9_]+)"', java_text))
        self.assertEqual(used, set(self.en))
        self.assertEqual(used, set(self.ru))


class RotateWiring(unittest.TestCase):
    def test_rotate_java_is_pure_and_java8_compatible(self):
        src = (PHONE / 'src/state/Rotate.java').read_text(encoding='utf-8')
        self.assertIsNone(re.search(r'^import android|android\.os\.|Context context|extends Screen', src, re.M))
        for api in ('List.of(', 'Set.of(', 'Map.of(', '.isBlank('):
            self.assertNotIn(api, src)

    def test_manifest_adds_no_exact_alarm_or_new_permissions(self):
        root = ET.parse(PHONE / 'AndroidManifest.xml').getroot()
        perms = {row.get(NS + 'name').rsplit('.', 1)[1] for row in root.findall('uses-permission')}
        self.assertNotIn('SCHEDULE_EXACT_ALARM', perms)
        self.assertNotIn('USE_EXACT_ALARM', perms)

    def test_tunnel_service_owns_rotate_timer_without_alarms(self):
        src = (PHONE / 'src/TunnelService.java').read_text(encoding='utf-8')
        self.assertIn('new Rotate()', src)
        self.assertIn('rotateTick', src)
        self.assertIn('AutoRun.rotateBackground(', src)
        self.assertIn('AutoRun.abortRotate()', src)
        self.assertIn('syncRotate()', src)
        self.assertIn('rotate.stop()', src)
        self.assertNotIn('setExact', src)
        self.assertNotIn('AlarmManager', src)

    def test_autorun_and_autoway_wiring(self):
        run = (PHONE / 'src/search/AutoRun.java').read_text(encoding='utf-8')
        self.assertIn('rotateBackground(', run)
        self.assertIn('abortRotate()', run)
        self.assertIn('userSearching()', run)
        self.assertIn('pinnedByHand(owner, store.state)', run)
        self.assertIn('Beside.Phase.OFF', run)
        self.assertIn('wanted == null && bare.isEmpty() && avoid == null && !Safety.any(context)', run)
        self.assertIn('state.strangers.isEmpty() && bare.isEmpty() && avoid == null && wish() == null && !search.quiet()', run)

        way = (PHONE / 'src/search/AutoWay.java').read_text(encoding='utf-8')
        self.assertIn('void rotate()', way)
        self.assertIn('boolean rotating()', way)
        self.assertIn('boolean peeking()', way)

    def test_screens_and_restore_wiring(self):
        expert = (PHONE / 'src/screens/settings/ExpertScreen.java').read_text(encoding='utf-8')
        self.assertIn('rotate_title', expert)
        self.assertIn('new RotateScreen()', expert)

        screen = (PHONE / 'src/screens/settings/RotateScreen.java').read_text(encoding='utf-8')
        self.assertIn('Rotate.INTERVALS', screen)
        for key in ('rotate_waits_pause', 'rotate_waits_tv', 'rotate_waits_own', 'rotate_note'):
            self.assertIn(key, screen)

        more = (PHONE / 'src/screens/MoreScreen.java').read_text(encoding='utf-8')
        self.assertIn('case "RotateScreen": return new RotateScreen();', more)

        home = (PHONE / 'src/screens/HomeScreen.java').read_text(encoding='utf-8')
        self.assertIn('Rotate.homeLabel(', home)
        self.assertIn('new RotateScreen()', home)

    def test_build_sh_runs_rotate_test(self):
        build = (PHONE / 'build.sh').read_text(encoding='utf-8')
        self.assertIn('state.RotateTest', build)

    def test_docs_mention_rotate_without_forbidden_punctuation(self):
        en = (ROOT / 'docs/start/phone-android.md').read_text(encoding='utf-8')
        ru = (ROOT / 'docs/start/phone-android.ru.md').read_text(encoding='utf-8')
        self.assertIn('Change the address by itself', en)
        self.assertIn('Менять адрес самому', ru)
        for text in (en, ru):
            for line in text.splitlines():
                if 'Change the address by itself' in line or 'Менять адрес самому' in line:
                    self.assertNotIn('!', line)
                    self.assertNotIn('\u2014', line)

    def test_no_forbidden_logging(self):
        for rel in (
            'src/state/Rotate.java',
            'src/RotateStore.java',
            'src/search/AutoWay.java',
            'src/search/AutoRun.java',
            'src/TunnelService.java',
            'src/screens/settings/RotateScreen.java',
            'src/screens/settings/ExpertScreen.java',
            'src/screens/MoreScreen.java',
            'src/screens/HomeScreen.java',
        ):
            code = (PHONE / rel).read_text(encoding='utf-8')
            self.assertNotRegex(code, r'\bandroid\.util\.Log\b|printStackTrace|System\.(?:out|err)\.', rel)


if __name__ == '__main__':
    unittest.main()
