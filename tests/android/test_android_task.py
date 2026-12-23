# SPDX-License-Identifier: GPL-3.0-only
"""Static checks for the What for (Task) feature: texts, pure Task class, UI, session wiring, Go engine, and docs."""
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


def load_task(folder):
    path = PHONE / 'res' / folder / 'task.xml'
    rows = ET.parse(path).getroot().findall('string')
    result = {}
    for row in rows:
        name = row.get('name')
        assert name not in result, f'Duplicate {name} in {path}'
        result[name] = row.text or ''
    return result


class TaskTexts(unittest.TestCase):
    def setUp(self):
        self.en = load_task('values')
        self.ru = load_task('values-ru')

    def test_both_files_have_identical_clean_task_keys(self):
        self.assertEqual(set(self.en), set(self.ru))
        self.assertGreaterEqual(len(self.en), 20)
        for lang, table in (('en', self.en), ('ru', self.ru)):
            for name, text in table.items():
                with self.subTest(lang=lang, name=name):
                    self.assertTrue(name.startswith('task_'), f'{name} must start with task_')
                    self.assertTrue(text.strip() and text == text.strip())
                    self.assertNotIn('!', text)
                    self.assertNotIn('\u2014', text)
                    self.assertNotIn("'", text)
                    self.assertNotIn('"', text)
                    self.assertNotIn('  ', text)
                    self.assertNotRegex(text, ONE_COUNTRY)
                    self.assertNotRegex(text, KEY_WORD)
                    self.assertNotRegex(text, NOT_TESTED)
                    en_ph = sorted(m.group(1) for m in PLACEHOLDER.finditer(self.en[name]))
                    ph = []
                    for m in PLACEHOLDER.finditer(text):
                        self.assertIsNotNone(m.group(2), f'Unnumbered placeholder in {lang} {name}: {text}')
                        ph.append(m.group(1))
                    self.assertEqual(sorted(ph), en_ph)

    def test_exact_required_words(self):
        self.assertEqual(self.ru['task_any'], 'Всё подряд')
        self.assertEqual(self.en['task_any'], 'Everything')
        self.assertEqual(self.ru['task_video'], 'Видео')
        self.assertEqual(self.en['task_video'], 'Video')
        self.assertEqual(self.ru['task_calls'], 'Звонки')
        self.assertEqual(self.en['task_calls'], 'Calls')
        self.assertEqual(self.ru['task_games'], 'Игры')
        self.assertEqual(self.en['task_games'], 'Games')
        self.assertEqual(self.ru['task_ai'], 'ИИ')
        self.assertEqual(self.en['task_ai'], 'AI')
        self.assertEqual(self.ru['task_for_video'], 'Для видео')
        self.assertEqual(self.en['task_for_video'], 'For video')

    def test_all_task_keys_are_referenced_in_src(self):
        java_text = '\n'.join(p.read_text(encoding='utf-8') for p in (PHONE / 'src').rglob('*.java'))
        used = set(re.findall(r'"(task_[a-z0-9_]+)"', java_text)) - {'task_missed'}
        self.assertEqual(used, set(self.en))
        self.assertEqual(used, set(self.ru))


class TaskWiring(unittest.TestCase):
    def test_task_java_is_pure_jvm_java8(self):
        src = (PHONE / 'src/search/Task.java').read_text(encoding='utf-8')
        self.assertIsNone(re.search(r'^import android|android\.os\.|Context context|extends Screen', src, re.M))
        for api in ('List.of(', 'Set.of(', 'Map.of(', '.isBlank('):
            self.assertNotIn(api, src)
        self.assertIn('VIDEO_MAX_BYTES = 1_000_000', src)
        self.assertIn('EXTRA_BUDGET_MS = 6_000L', src)
        self.assertIn('Queue.Kind.of(node)', src)

    def test_task_screen_and_home_chip_and_restore(self):
        screen = (PHONE / 'src/screens/TaskScreen.java').read_text(encoding='utf-8')
        self.assertIn('Task.Kind.values()', screen)
        self.assertIn('p.answer(', screen)
        self.assertIn('setFocusedByDefault(chosen)', screen)
        self.assertIn('new ServicesScreen()', screen)
        self.assertIn('AutoRun.forTask(app, kind)', screen)
        self.assertIn('task_fallback', screen)
        self.assertNotRegex(screen, r'\bandroid\.util\.Log\b|printStackTrace|System\.(?:out|err)\.')

        home = (PHONE / 'src/screens/HomeScreen.java').read_text(encoding='utf-8')
        self.assertIn('taskLine(TaskStore.get(app),', home)
        self.assertIn('new TaskScreen()', home)
        self.assertIn('task_fallback', home)
        self.assertIn('low && ui.large() && !landscape', home)

        more = (PHONE / 'src/screens/MoreScreen.java').read_text(encoding='utf-8')
        self.assertIn('case "TaskScreen": return new TaskScreen();', more)

    def test_java_session_and_search_wiring(self):
        run = (PHONE / 'src/search/AutoRun.java').read_text(encoding='utf-8')
        self.assertIn('public static void forTask(MainActivity app, Task.Kind kind)', run)
        self.assertIn('Task.allowVideoDownload(', run)
        self.assertIn('Task.decide(', run)
        self.assertIn('Task.order(', run)
        self.assertIn('report.kbps', run)
        self.assertIn('report.spread', run)
        self.assertIn('report.taskMissed', run)

        core = (PHONE / 'src/session/CoreSession.java').read_text(encoding='utf-8')
        self.assertIn('base.put("Task", task.wire())', core)
        self.assertIn('base.put("TaskMetered", true)', core)

        health = (PHONE / 'src/session/Health.java').read_text(encoding='utf-8')
        self.assertIn('public final boolean taskMissed;', health)

        nodes = (PHONE / 'src/servers/OpenNodes.java').read_text(encoding='utf-8')
        self.assertIn('public final Map<Integer, Integer> kbps;', nodes)
        self.assertIn('public final Map<Integer, Integer> spread;', nodes)
        self.assertIn('public final boolean taskMissed;', nodes)

    def test_build_sh_runs_task_test(self):
        build = (PHONE / 'build.sh').read_text(encoding='utf-8')
        self.assertIn('search.TaskTest', build)

    def test_go_engine_wires_task_measurements_and_pilot(self):
        task_go = (PHONE / 'engine/task.go').read_text(encoding='utf-8')
        self.assertIn('measureTaskVideo(', task_go)
        self.assertIn('measureTaskUDP(', task_go)
        self.assertIn('evaluateTask(', task_go)
        self.assertIn('rankForTask(', task_go)
        self.assertIn('chosenPairsForTask(', task_go)
        self.assertIn('1_000_000', task_go)

        policy = (PHONE / 'engine/policy.go').read_text(encoding='utf-8')
        self.assertIn('Task         string', policy)
        self.assertIn('TaskMetered  bool', policy)
        self.assertIn('validTask(r.Task)', policy)
        self.assertIn('TaskMissed bool', policy)

        health = (PHONE / 'engine/health.go').read_text(encoding='utf-8')
        self.assertIn('p.rankForTask(p.ranked())', health)
        self.assertIn('p.now.TaskMissed = p.taskMissed', health)

        session = (PHONE / 'engine/session.go').read_text(encoding='utf-8')
        self.assertIn('r.evaluateTask(', session)

        services = (PHONE / 'engine/services.go').read_text(encoding='utf-8')
        self.assertIn('measureTaskVideo(taskCtx', services)
        self.assertIn('measureTaskUDP(taskCtx', services)

        double = (PHONE / 'engine/double.go').read_text(encoding='utf-8')
        self.assertIn('chosenPairsForTask(', double)

    def test_docs_mention_task_without_forbidden_punctuation(self):
        en = (ROOT / 'docs/start/phone-android.md').read_text(encoding='utf-8')
        ru = (ROOT / 'docs/start/phone-android.ru.md').read_text(encoding='utf-8')
        self.assertIn('**What for.**', en)
        self.assertIn('**Для чего.**', ru)
        for text in (en, ru):
            for line in text.splitlines():
                if '**What for.**' in line or '**Для чего.**' in line:
                    self.assertNotIn('!', line)
                    self.assertNotIn('\u2014', line)
                    self.assertNotRegex(line, NOT_TESTED)


class NothingWhole(unittest.TestCase):
    def test_a_network_that_cuts_every_server_still_gets_one(self):
        """A task wants a good server. Where every one stops after the first kilobytes, the best of them is better than none."""
        run = (ROOT / 'native/android-vpn/src/search/AutoRun.java').read_text(encoding='utf-8')
        branch = run[run.index('if (taskMode) {\n                    if (report.taskMissed)'):]
        branch = branch[:branch.index('continue;')]
        self.assertIn('if (!search.quiet() && place < second) {', branch)
        self.assertIn('spare = row.getKey();', branch)
        self.assertIn('int picked = decision.picked >= 0 ? decision.picked : cut[0];', run)
        self.assertIn('boolean matched = decision.picked >= 0 && decision.matched', run)


if __name__ == '__main__':
    unittest.main()
