# SPDX-License-Identifier: GPL-3.0-only
"""Static checks for Android app polish: strings, pure helpers, zero-alloc drawing, haptics, and boundaries."""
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
PLACEHOLDER = re.compile(r'%(.)(\$s)?')


def load_polish(folder):
    path = PHONE / 'res' / folder / 'polish.xml'
    rows = ET.parse(path).getroot().findall('string')
    result = {}
    for row in rows:
        name = row.get('name')
        assert name not in result, f'Duplicate {name} in {path}'
        result[name] = row.text or ''
    return result


class PolishTexts(unittest.TestCase):
    def setUp(self):
        self.en = load_polish('values')
        self.ru = load_polish('values-ru')

    def test_the_word_on_the_big_button_never_breaks(self):
        """On a small connected screen the button is small, and "Отключить" stood there in two pieces."""
        lens = (PHONE / 'src/ui/ConnectView.java').read_text('utf-8')
        measure = lens[lens.index('void onMeasure('):]
        self.assertLess(measure.index('fit(max);'), measure.index('words.measure('))

    def test_both_files_have_identical_clean_polish_keys(self):
        self.assertEqual(set(self.en), set(self.ru))
        self.assertEqual(len(self.en), 24)
        for lang, table in (('en', self.en), ('ru', self.ru)):
            for name, text in table.items():
                with self.subTest(lang=lang, name=name):
                    self.assertTrue(name.startswith('polish_'), name)
                    self.assertTrue(text.strip() and text == text.strip())
                    self.assertNotIn('!', text)
                    self.assertNotIn('—', text)
                    self.assertNotIn("'", text)
                    self.assertNotIn('"', text)
                    self.assertNotIn('…', text)
                    self.assertNotIn('  ', text)
                    self.assertNotRegex(text, ONE_COUNTRY)
                    self.assertNotRegex(text, KEY_WORD)
                    en_ph = sorted(m.group(1) for m in PLACEHOLDER.finditer(self.en[name]))
                    ph = []
                    for m in PLACEHOLDER.finditer(text):
                        self.assertIsNotNone(m.group(2), f'Unnumbered placeholder in {lang} {name}: {text}')
                        ph.append(m.group(1))
                    self.assertEqual(sorted(ph), en_ph)

    def test_all_polish_keys_are_referenced_in_src(self):
        java_text = '\n'.join(p.read_text(encoding='utf-8') for p in (PHONE / 'src').rglob('*.java'))
        used = set(re.findall(r'"(polish_[a-z0-9_]+)"', java_text))
        self.assertEqual(used, set(self.en))
        self.assertEqual(used, set(self.ru))


class PolishPurityAndViews(unittest.TestCase):
    def test_pure_helpers_have_no_android_or_java11_apis(self):
        for rel in ('src/state/ServiceFace.java', 'src/state/SessionSummary.java', 'src/state/Polish.java'):
            src = (PHONE / rel).read_text(encoding='utf-8')
            self.assertIsNone(re.search(r'^import android|android\.os\.|Context context|extends Screen', src, re.M), rel)
            self.assertNotIn('List.of(', src, rel)
            self.assertNotIn('Set.of(', src, rel)
            self.assertNotIn('.isBlank(', src, rel)

    def test_custom_views_avoid_allocations_in_ondraw_and_silence_talkback(self):
        for rel in ('src/ui/ServiceBadgeView.java', 'src/ui/QuietScene.java'):
            src = (PHONE / rel).read_text(encoding='utf-8')
            self.assertIn('IMPORTANT_FOR_ACCESSIBILITY_NO', src, rel)
            start = src.index('protected void onDraw(')
            end = src.index('private static final class SignDrawable', start) if 'SignDrawable' in src else len(src)
            self.assertNotIn('new ', src[start:end], rel)
        badge = (PHONE / 'src/ui/ServiceBadgeView.java').read_text(encoding='utf-8')
        sign_draw = badge[badge.index('@Override public void draw(Canvas c)'):badge.index('@Override public int getIntrinsicWidth()')]
        self.assertNotIn('new ', sign_draw)

    def test_haptics_respect_phone_setting_and_guard_api30(self):
        src = (PHONE / 'src/ui/Haptics.java').read_text(encoding='utf-8')
        self.assertNotIn('FLAG_IGNORE_GLOBAL_SETTING', src)
        self.assertIn('Build.VERSION.SDK_INT >= 30', src)
        self.assertIn('HapticFeedbackConstants.CONFIRM', src)
        self.assertIn('HapticFeedbackConstants.REJECT', src)

    def test_session_summary_is_memory_only(self):
        src = (PHONE / 'src/state/SessionSummary.java').read_text(encoding='utf-8')
        for forbidden in ('SharedPreferences', 'File(', 'FileOutputStream', 'ObjectOutputStream'):
            self.assertNotIn(forbidden, src)

    def test_no_ellipsis_checking_in_service_rows(self):
        svc = (PHONE / 'src/screens/settings/ServicesScreen.java').read_text(encoding='utf-8')
        self.assertNotIn('"\\u2026"', svc)
        self.assertIn('ServiceFace.statusText(', svc)
        opens = (PHONE / 'src/screens/OpensScreen.java').read_text(encoding='utf-8')
        self.assertIn('ServiceFace.summarize(', opens)

    def test_no_forbidden_logging_in_new_files(self):
        for rel in (
            'src/state/ServiceFace.java',
            'src/state/SessionSummary.java',
            'src/state/Polish.java',
            'src/ui/Haptics.java',
            'src/ui/ServiceBadgeView.java',
            'src/ui/QuietScene.java',
        ):
            code = (PHONE / rel).read_text(encoding='utf-8')
            self.assertNotRegex(code, r'\bandroid\.util\.Log\b|printStackTrace|System\.(?:out|err)\.', rel)

    def test_shield_route_single_shot_and_quiet_scene_transparent(self):
        shield = (PHONE / 'src/screens/settings/ShieldScreen.java').read_text(encoding='utf-8')
        route = shield[shield.index('static final class Route'):]
        self.assertNotIn('INFINITE', route)
        self.assertIn('PASS_MS = 1_100', route)
        self.assertIn('AnimatorListenerAdapter', route)

        quiet = (PHONE / 'src/ui/QuietScene.java').read_text(encoding='utf-8')
        self.assertNotIn('ui.background()', quiet)
        on_draw = quiet[quiet.index('protected void onDraw('):]
        self.assertNotIn('new ', on_draw)

        parts = (PHONE / 'src/ui/Parts.java').read_text(encoding='utf-8')
        mark = parts[parts.index('public static final class Mark'):parts.index('public static final class Toggle')]
        mark_draw = mark[mark.index('public void draw('):mark.index('setAlpha(')]
        self.assertNotIn('new ', mark_draw)


if __name__ == '__main__':
    unittest.main()
