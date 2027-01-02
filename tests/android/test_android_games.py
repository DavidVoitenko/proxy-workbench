# SPDX-License-Identifier: GPL-3.0-only
"""Static checks for Games and calls texts, Calls purity, GamesScreen, AutoRun, Go engine wiring, and docs."""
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
NOT_TESTED = re.compile(r'not tested|не проверено', re.I)
PLACEHOLDER = re.compile(r'%(.)(\$s)?')


def load_games(folder):
    path = PHONE / 'res' / folder / 'games.xml'
    rows = ET.parse(path).getroot().findall('string')
    result = {}
    for row in rows:
        name = row.get('name')
        assert name not in result, f'Duplicate {name} in {path}'
        result[name] = row.text or ''
    return result


class GamesTexts(unittest.TestCase):
    def setUp(self):
        self.en = load_games('values')
        self.ru = load_games('values-ru')

    def test_both_files_have_identical_games_keys_and_clean_values(self):
        self.assertEqual(set(self.en), set(self.ru))
        self.assertEqual(len(self.en), 26)
        for lang, table in (('en', self.en), ('ru', self.ru)):
            for name, text in table.items():
                with self.subTest(lang=lang, name=name):
                    self.assertTrue(name.startswith('games_'), f'{name} must start with games_')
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
        self.assertEqual(self.ru['games_title'], 'Игры и звонки')
        self.assertEqual(self.en['games_title'], 'Games and calls')
        self.assertEqual(self.ru['games_find'], 'Найти сервер для игр')
        self.assertEqual(self.en['games_find'], 'Find a server for games')
        self.assertEqual(self.ru['games_none_better'], 'Лучше этого сервера не нашлось')
        self.assertEqual(self.en['games_none_better'], 'No better server found')
        self.assertEqual(self.ru['games_apps_section'], 'Только игра через VPN')
        self.assertEqual(self.en['games_apps_section'], 'Only the game uses the VPN')
        self.assertEqual(self.ru['games_all_apps'], 'Все приложения')
        self.assertEqual(self.en['games_all_apps'], 'All apps')

    def test_all_games_keys_are_referenced_in_src_and_none_are_missing(self):
        java_text = '\n'.join(p.read_text(encoding='utf-8') for p in (PHONE / 'src').rglob('*.java'))
        used = set(re.findall(r'"(games_[a-z0-9_]+)"', java_text))
        self.assertEqual(used, set(self.en))
        self.assertEqual(used, set(self.ru))


class GamesWiring(unittest.TestCase):
    def test_calls_is_pure_jvm_java8(self):
        src = (PHONE / 'src/state/Calls.java').read_text(encoding='utf-8')
        self.assertIsNone(re.search(r'^import android|android\.os\.|Context context|extends Screen', src, re.M))
        self.assertNotIn('List.of(', src)
        self.assertNotIn('.isBlank(', src)
        self.assertIn('GAMES_MS = 80', src)
        self.assertIn('CALLS_MS = 150', src)
        self.assertIn('GAIN_MS = 15', src)
        self.assertIn('SAMPLE = 5', src)
        self.assertIn('LIMIT_MS = 20_000', src)

    def test_games_screen_wiring_and_safety(self):
        src = (PHONE / 'src/screens/GamesScreen.java').read_text(encoding='utf-8')
        self.assertIn('CATEGORY_GAME', src)
        self.assertIn('FLAG_IS_GAME', src)
        self.assertIn('state.apps(', src)
        self.assertIn('saveApps(', src)
        self.assertIn('VpnRequest.open(', src)
        self.assertIn('games_only_shows_address', src)
        self.assertIn('apps_gap', src)
        self.assertIn('new AppsScreen()', src)
        self.assertIn('new AddScreen()', src)
        self.assertIn('Shield.doubled(', src)
        self.assertNotIn('app.connect()', src)
        self.assertNotRegex(src, r'\bandroid\.util\.Log\b|printStackTrace|System\.(?:out|err)\.')

    def test_autorun_and_model_wiring(self):
        run = (PHONE / 'src/search/AutoRun.java').read_text(encoding='utf-8')
        self.assertIn('public static void forGames(MainActivity app)', run)
        self.assertIn('Shield.doubled(app)', run)
        self.assertIn('Calls.pickBest(', run)
        self.assertIn('Calls.SAMPLE', run)
        self.assertIn('Calls.LIMIT_MS', run)
        self.assertIn('report.udp', run)
        self.assertEqual(run.count('run.hiding();'), 2)
        model = (PHONE / 'src/state/Model.java').read_text(encoding='utf-8')
        self.assertIn('public static void findForGames(MainActivity app)', model)
        self.assertIn('public static boolean findingForGames()', model)
        self.assertIn('public static boolean gamesMissed()', model)

    def test_build_sh_runs_calls_test(self):
        build = (PHONE / 'build.sh').read_text(encoding='utf-8')
        self.assertIn('state.CallsTest', build)

    def test_go_engine_wires_calls_and_udp(self):
        policy = (PHONE / 'engine/policy.go').read_text(encoding='utf-8')
        self.assertIn('Calls        bool', policy)
        self.assertIn('Udp    [][2]int', policy)
        calls = (PHONE / 'engine/calls.go').read_text(encoding='utf-8')
        self.assertIn('func callTimes(', calls)
        self.assertIn('type calling struct', calls)
        session = (PHONE / 'engine/session.go').read_text(encoding='utf-8')
        self.assertIn('callTimes(proxies)', session)
        self.assertIn('view.Udp = append(view.Udp,', session)
        services = (PHONE / 'engine/services.go').read_text(encoding='utf-8')
        self.assertIn('if r.Calls {', services)
        self.assertIn('score = udp(row.at)', services)

    def test_docs_mention_games_and_calls(self):
        ru = (ROOT / 'docs/start/phone-android.ru.md').read_text(encoding='utf-8')
        en = (ROOT / 'docs/start/phone-android.md').read_text(encoding='utf-8')
        ru_part = ru[ru.index('## Что ещё умеет приложение'):ru.index('## Если не получилось')]
        en_part = en[en.index('## What else the app can do'):en.index('## If it did not work')]
        self.assertIn('Игры и звонки', ru_part)
        self.assertIn('Games and calls', en_part)

    def test_games_resets_deadline_per_way_and_offers_public_for_single_own(self):
        run = (PHONE / 'src/search/AutoRun.java').read_text(encoding='utf-8')
        use = run[run.index('@Override public void use(Way way)'):run.index('private OpenNodes untried(')]
        self.assertIn('gamesEnd = 0;', use)
        self.assertIn('gamesSampled = 0;', use)
        check = run[run.index('private void check(OpenNodes list, Way way,'):run.index('private void take(')]
        self.assertIn('int priorSampled = gamesSampled;', check)
        self.assertIn('priorSampled + measuredUdp.size()', check)
        screen = (PHONE / 'src/screens/GamesScreen.java').read_text(encoding='utf-8')
        find = screen[screen.index('private void findServer()'):screen.index('private void reconnectNow()')]
        self.assertIn('Model.ownServers(app) <= 1', find)
        self.assertNotIn('Model.ownServers(app) == 0', find)

    def test_games_screen_keeps_expanded_limit_and_reads_fresh_state_on_confirm(self):
        screen = (PHONE / 'src/screens/GamesScreen.java').read_text(encoding='utf-8')
        self.assertIn('private int shown, limit = PORTION;', screen)
        self.assertIn('limit += PORTION;', screen)
        self.assertIn('portion(p, area, list, keys, limit);', screen)
        toggle = screen[screen.index('private boolean toggleGame('):screen.index('private void connect()')]
        self.assertIn('OpenNodes latest = app.state();', toggle)
        self.assertIn('latest.apps(true, latest.outside,', toggle)


if __name__ == '__main__':
    unittest.main()
