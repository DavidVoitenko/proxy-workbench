# SPDX-License-Identifier: GPL-3.0-only
"""Static checks for Move to another phone texts, wiring, docs, and desktop .pwopen interoperability."""
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import unittest
import xml.etree.ElementTree as ET

from proxy_workbench.unblock.sharing import handoff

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


def find_jdk_bin():
    candidates = []
    if os.environ.get('JAVA_HOME'):
        candidates.append(Path(os.environ['JAVA_HOME'], 'bin'))
    candidates.append(Path('/private/tmp/claude-503/s/237261393012/scratchpad/tools/jdk/Contents/Home/bin'))
    for path in candidates:
        if (path / 'javac').is_file() and (path / 'java').is_file():
            return path
    return None


class MoveTexts(unittest.TestCase):
    def setUp(self):
        self.en = load_xml('values', 'move.xml')
        self.ru = load_xml('values-ru', 'move.xml')

    def test_identical_keys_and_clean_values(self):
        self.assertEqual(set(self.en), set(self.ru))
        self.assertGreaterEqual(len(self.en), 30)
        for lang, table in (('en', self.en), ('ru', self.ru)):
            for name, text in table.items():
                with self.subTest(lang=lang, name=name):
                    self.assertTrue(name.startswith('move_'), f'{name} must start with move_')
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
        self.assertEqual(self.ru['move_title'], 'Перенести на другой телефон')
        self.assertEqual(self.en['move_title'], 'Move to another phone')
        self.assertEqual(self.ru['move_already'], 'У меня уже есть это приложение')
        self.assertEqual(self.en['move_already'], 'I already have this app')
        self.assertEqual(self.ru['move_way_qr'], 'Код с экрана')
        self.assertEqual(self.ru['move_way_file'], 'Файл')

    def test_all_move_keys_are_referenced_in_src(self):
        java_text = '\n'.join(p.read_text(encoding='utf-8') for p in (PHONE / 'src').rglob('*.java'))
        used = set(re.findall(r'"(move_[a-z0-9_]+)"', java_text))
        missing = set(self.en) - used
        self.assertEqual(missing, set(), f'Unused move.xml keys: {sorted(missing)}')


class MoveWiring(unittest.TestCase):
    def test_entry_points_exist(self):
        more = (PHONE / 'src/screens/MoreScreen.java').read_text(encoding='utf-8')
        support = (PHONE / 'src/screens/SupportScreen.java').read_text(encoding='utf-8')
        welcome = (PHONE / 'src/screens/WelcomeScreen.java').read_text(encoding='utf-8')
        main = (PHONE / 'src/MainActivity.java').read_text(encoding='utf-8')
        scan = (PHONE / 'src/screens/keys/ScanScreen.java').read_text(encoding='utf-8')
        self.assertIn('new MoveScreen()', more)
        self.assertIn('case "MoveScreen": return new MoveScreen();', more)
        self.assertIn('new MoveScreen()', support)
        self.assertIn('move_already', welcome)
        self.assertIn('new MoveScreen(true)', welcome)
        self.assertIn('hasPhoneMove()', main)
        self.assertIn('new MoveScreen((Handoff) found)', main)
        self.assertIn('complete.isMove()', scan)
        self.assertIn('new MoveScreen((Handoff) found)', scan)

    def test_phone_move_is_pure_java(self):
        src = (PHONE / 'src/state/PhoneMove.java').read_text(encoding='utf-8')
        self.assertNotRegex(src, r'^import android|android\.os\.|Context context|extends Screen')

    def test_no_autoconnect_or_warp_consent_or_device_state(self):
        store = (PHONE / 'src/state/MoveStore.java').read_text(encoding='utf-8')
        screen = (PHONE / 'src/screens/MoveScreen.java').read_text(encoding='utf-8')
        for forbidden in ('app.connect(', 'AutoRun.start(', 'Shield.renew(', 'Model.agree(', 'Warp.accept(', 'PauseAlarm.pause('):
            self.assertNotIn(forbidden, store)
            self.assertNotIn(forbidden, screen)
        for excluded in ('list-v1', 'reserve-v1', 'atlas-v1', 'warp-v1', 'FieldReport', 'Crash.'):
            self.assertNotIn(excluded, store)

    def test_docs_mention_move_to_another_phone(self):
        en_guide = (ROOT / 'docs/start/phone-android.md').read_text(encoding='utf-8')
        ru_guide = (ROOT / 'docs/start/phone-android.ru.md').read_text(encoding='utf-8')
        en_manual = (ROOT / 'docs/program/manual.en.md').read_text(encoding='utf-8')
        ru_manual = (ROOT / 'docs/program/manual.ru.md').read_text(encoding='utf-8')
        self.assertIn('Move to another phone', en_guide)
        self.assertIn('Перенести на другой телефон', ru_guide)
        self.assertIn('Move to another phone', en_manual)
        self.assertIn('Перенести на другой телефон', ru_manual)


class MoveDesktopInterop(unittest.TestCase):
    def test_desktop_opens_phone_move_bundles(self):
        tools = find_jdk_bin()
        if tools is None:
            self.skipTest('JDK is needed')
        names = [
            path.relative_to(PHONE).as_posix()
            for path in sorted((PHONE / 'src').rglob('*.java'), key=lambda p: p.name)
            if not re.search(r'^import android|android\.os\.|Context context|extends Screen', path.read_text('utf-8'), re.M)
        ]
        with tempfile.TemporaryDirectory() as work:
            full_bundle = Path(work, 'full.pwopen')
            empty_bundle = Path(work, 'empty.pwopen')
            env = dict(os.environ, PWB_MOVE_BUNDLE=str(full_bundle), PWB_MOVE_EMPTY_BUNDLE=str(empty_bundle))
            for command in (
                [tools / 'javac', '-nowarn', '-encoding', 'UTF-8', '-d', work, *names, 'tests/unit/state/Texts.java', 'tests/unit/state/PhoneMoveTest.java'],
                [tools / 'java', '-cp', work, 'org.proxyworkbench.vpn.state.PhoneMoveTest'],
            ):
                done = subprocess.run(command, cwd=PHONE, timeout=300, capture_output=True, env=env)
                self.assertEqual(done.returncode, 0, done.stderr.decode(errors='replace')[-4000:])

            full_pass = Path(str(full_bundle) + '.password').read_text('ascii')
            opened = handoff.open_bundle(full_bundle.read_bytes(), full_pass)
            self.assertTrue(opened.sealed)
            self.assertEqual([(n.name, n.server) for n in opened.nodes], [('Home EU', 'eu.example.org'), ('Office NL', 'nl.example.org')])
            self.assertIsNone(opened.moving)
            self.assertEqual([item.name for item in opened.files], ['phone-settings.pwb'])

            empty_pass = Path(str(empty_bundle) + '.password').read_text('ascii')
            opened_empty = handoff.open_bundle(empty_bundle.read_bytes(), empty_pass)
            self.assertTrue(opened_empty.sealed)
            self.assertEqual(opened_empty.nodes, ())
            self.assertIsNone(opened_empty.moving)
            self.assertEqual([item.name for item in opened_empty.files], ['phone-settings.pwb'])


if __name__ == '__main__':
    unittest.main()
