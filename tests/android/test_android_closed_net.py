# SPDX-License-Identifier: GPL-3.0-only
"""Static checks for Closed networks texts, NetState purity, HomeScreen, MoreScreen, and ClosedNetScreen."""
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


def load_closed(folder):
    path = PHONE / 'res' / folder / 'closed.xml'
    rows = ET.parse(path).getroot().findall('string')
    result = {}
    for row in rows:
        name = row.get('name')
        assert name not in result, f'Duplicate {name} in {path}'
        result[name] = row.text or ''
    return result


class ClosedNetTexts(unittest.TestCase):
    def setUp(self):
        self.en = load_closed('values')
        self.ru = load_closed('values-ru')

    def test_both_files_have_identical_closed_keys_and_clean_values(self):
        self.assertEqual(set(self.en), set(self.ru))
        self.assertEqual(len(self.en), 39)
        for lang, table in (('en', self.en), ('ru', self.ru)):
            for name, text in table.items():
                with self.subTest(lang=lang, name=name):
                    self.assertTrue(name.startswith('closed_'), f'{name} must start with closed_')
                    self.assertTrue(text.strip() and text == text.strip())
                    self.assertNotIn('!', text)
                    self.assertNotIn("'", text)
                    self.assertNotIn('"', text)
                    self.assertNotIn('  ', text)
                    self.assertNotRegex(text, ONE_COUNTRY)
                    self.assertNotRegex(text, KEY_WORD)
                    en_ph = []
                    for match in PLACEHOLDER.finditer(self.en[name]):
                        self.assertIsNotNone(match.group(2), f'Unnumbered placeholder in en {name}: {self.en[name]}')
                        en_ph.append(match.group(1))
                    ph = []
                    for match in PLACEHOLDER.finditer(text):
                        self.assertIsNotNone(match.group(2), f'Unnumbered placeholder in {lang} {name}: {text}')
                        ph.append(match.group(1))
                    self.assertEqual(sorted(ph), sorted(en_ph))

    def test_exact_required_words_and_short_more_summaries(self):
        self.assertEqual(self.ru['closed_title'], 'Закрытые сети')
        self.assertEqual(self.en['closed_title'], 'Closed networks')
        self.assertEqual(self.ru['closed_net_ordinary'], 'Сеть обычная')
        self.assertEqual(self.en['closed_net_ordinary'], 'Ordinary network')
        self.assertEqual(self.ru['closed_net_approved'], 'Здесь открываются только разрешённые сайты')
        self.assertEqual(self.en['closed_net_approved'], 'Only approved sites open here')
        self.assertEqual(self.ru['closed_net_offline'], 'Нет интернета')
        self.assertEqual(self.en['closed_net_offline'], 'No internet')
        self.assertEqual(self.ru['closed_reserve_empty'], 'Запаса пока нет')
        self.assertEqual(self.en['closed_reserve_empty'], 'No reserve yet')
        self.assertEqual(self.ru['closed_get_ready'], 'Подготовить')
        self.assertEqual(self.en['closed_get_ready'], 'Get ready')
        self.assertEqual(self.ru['closed_check_now'], 'Проверить сейчас')
        self.assertEqual(self.en['closed_check_now'], 'Check now')
        for key in (
            'closed_short_approved', 'closed_short_offline', 'closed_short_ordinary_ready',
            'closed_short_ordinary_empty', 'closed_short_ready', 'closed_short_empty',
            'closed_short_preparing',
        ):
            self.assertLessEqual(len(self.ru[key].split()), 3, f'Too many words in ru {key}: {self.ru[key]}')
            self.assertLessEqual(len(self.en[key].split()), 3, f'Too many words in en {key}: {self.en[key]}')

    def test_all_closed_keys_are_referenced_in_src_and_none_are_missing(self):
        java_text = '\n'.join(p.read_text(encoding='utf-8') for p in (PHONE / 'src').rglob('*.java'))
        used = set(re.findall(r'"(closed_[a-z0-9_]+)"', java_text))
        self.assertEqual(used, set(self.en))
        self.assertEqual(used, set(self.ru))


class ClosedNetWiring(unittest.TestCase):
    def test_net_state_is_pure_jvm_java8(self):
        src = (PHONE / 'src/search/NetState.java').read_text(encoding='utf-8')
        self.assertIsNone(re.search(r'^import android|android\.os\.|Context context|extends Screen', src, re.M))
        self.assertNotIn('List.of(', src)
        self.assertNotIn('.isBlank(', src)

    def test_home_screen_shows_nothing_when_unknown_and_opens_closed_net(self):
        src = (PHONE / 'src/screens/HomeScreen.java').read_text(encoding='utf-8')
        self.assertIn('net != NetState.Kind.UNKNOWN', src)
        self.assertIn('networkLine(net);', src)
        self.assertIn('new ClosedNetScreen()', src)
        self.assertIn('amber ? ui.warn() : ui.ink()', src)
        self.assertIn('(low ? (net != NetState.Kind.UNKNOWN ? 164 : 176)', src)
        self.assertIn('+ ":" + net;', src)

    def test_more_screen_links_and_restores_closed_net(self):
        src = (PHONE / 'src/screens/MoreScreen.java').read_text(encoding='utf-8')
        self.assertIn('case "ClosedNetScreen": return new ClosedNetScreen();', src)
        self.assertIn('NetState.moreSummary(net, reserve.count, reserve.running)', src)
        self.assertIn('new ClosedNetScreen()', src)

    def test_closed_net_screen_wiring_and_safety(self):
        src = (PHONE / 'src/screens/ClosedNetScreen.java').read_text(encoding='utf-8')
        self.assertNotIn('Look.allowed(', src)
        self.assertIn('WhyScreen.checkAllowed(', src)
        self.assertIn('ReserveKeeper.metered(app)', src)
        self.assertIn('ReserveKeeper.prepare(app)', src)
        self.assertIn('new EntryScreen(null)', src)
        self.assertIn('new WarpScreen()', src)
        self.assertIn('new GiveScreen(null)', src)
        self.assertIn('closed_reserve_honest', src)

    def test_no_forbidden_logging_or_modern_apis_in_changed_files(self):
        for rel in (
            'src/search/NetState.java',
            'src/search/ReserveKeeper.java',
            'src/screens/ClosedNetScreen.java',
            'src/screens/WhyScreen.java',
            'src/screens/HomeScreen.java',
            'src/screens/MoreScreen.java',
        ):
            code = (PHONE / rel).read_text(encoding='utf-8')
            self.assertNotRegex(code, r'\bandroid\.util\.Log\b|printStackTrace|System\.(?:out|err)\.', rel)

    def test_closed_net_limited_network_scoped_outcome_consumed_and_general_fallback(self):
        why = (PHONE / 'src/screens/WhyScreen.java').read_text(encoding='utf-8')
        self.assertIn('public static boolean limited(Context context)', why)
        self.assertNotIn('public static boolean limited()', why)
        lim = why[why.index('public static boolean limited(Context context)'):why.index('@Override public String title()')]
        self.assertIn('active(context)', lim)
        run = (PHONE / 'src/search/AutoRun.java').read_text(encoding='utf-8')
        self.assertIn('WhyScreen.limited(context)', run)
        screen = (PHONE / 'src/screens/ClosedNetScreen.java').read_text(encoding='utf-8')
        build = screen[screen.index('@Override public void build()'):screen.index('private String olderDate(')]
        self.assertIn('ReserveKeeper.takeOutcome()', build)
        keeper = (PHONE / 'src/search/ReserveKeeper.java').read_text(encoding='utf-8')
        collect = keeper[keeper.index('private static void collect('):keeper.index('private static void test(')]
        self.assertIn('Reserve.prepareSources(', collect)
        self.assertIn('Reserve.TESTS', collect)


class PackedReserve(unittest.TestCase):
    def test_the_servers_that_came_with_the_app_fill_an_empty_reserve_in_time(self):
        run = (ROOT / 'native/android-vpn/src/search/AutoRun.java').read_text(encoding='utf-8')
        turn = run[run.index('else if (way == Way.RESERVE) {\n            AutoWay run'):]
        self.assertLess(turn.index('ReserveKeeper.sow(context);'), turn.index('ReserveKeeper.load(context)'))
        self.assertIn('@Override public boolean reserve() { return true; }', run)


if __name__ == '__main__':
    unittest.main()
