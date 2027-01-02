"""The help tree: three questions, one step, and no message of the program without a place."""
import copy
import json
from pathlib import Path
import re
from runpy import run_path
import unittest


ROOT = Path(__file__).resolve().parents[2]
TOOL = run_path(str(ROOT / 'packaging' / 'help_tree.py'))
START = ROOT / 'docs' / 'start'
FAMILIES = ('it-does-not-work', 'connect', 'connected-but-nothing-opens')


def leaves(data):
    """Every way through the three questions, with the step at its end."""
    for device in data['tree']:
        for seen in device.get('see', ()):
            for net, step in (seen.get('net') or {'': seen.get('step')}).items():
                yield device, seen, net, step


class HelpTreeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = TOOL['tree']()
        cls.catalogs = {code: found[0] for code, found in run_path(str(ROOT / 'packaging' / 'locale_coverage.py'))['catalogs']().items()}
        cls.phone = TOOL['android_strings']('en')

    def test_the_guides_hold_the_same_tree_as_the_program(self):
        stale = [path.name for path, text in TOOL['pages']() if not path.is_file() or path.read_text(encoding='utf-8') != text]
        self.assertEqual(stale, [], 'run: python packaging/help_tree.py --write')

    def test_the_phone_shows_the_same_tree_and_every_step_has_its_screen(self):
        """pages() above also holds native/android-vpn/help_tree.json, so that the copy cannot fall behind."""
        self.assertIn(TOOL['PHONE'], [path for path, _ in TOOL['pages']()])
        copy_ = json.loads(TOOL['PHONE'].read_text(encoding='utf-8'))
        self.assertEqual([device['id'] for device in copy_['tree']], [device['id'] for device in self.data['tree']])
        self.assertEqual(len(copy_['words']), 24)
        screen = (ROOT / 'native/android-vpn/src/screens/HelpTreeScreen.java').read_text(encoding='utf-8')
        known = set(re.findall(r'case "([a-z-]+)":', screen[screen.index('private static Screen screen('):]))
        android = json.loads(TOOL['ANDROID'].read_text(encoding='utf-8'))
        wanted = {name for found in android['open'].values() for name in (found.values() if isinstance(found, dict) else [found])}
        self.assertEqual(wanted - known - {''}, set())
        self.assertEqual({name for name in android['open'] if not name.startswith('android-')}, set(android) - {'open', 'fine'})
        # An icon without a file would close the app.
        icons = set(re.findall(r'(?:return|\?|:) "([a-z]+)"', screen[screen.index('private void see('):screen.index('private void step(')])) - {'home', 'cafe', 'work'}
        self.assertGreater(len(icons), 5)
        for icon in icons | {'help', 'list'}:
            self.assertTrue((ROOT / f'native/android-vpn/res/drawable/line_{icon}.xml').is_file(), icon)
        for name in ('native/android-vpn/build.sh', 'native/android-vpn/release/release.py', 'packaging/fdroid/build.sh'):
            self.assertIn('assets/help_tree.json', (ROOT / name).read_text(encoding='utf-8'), name)
        self.assertIn('seen == null || (seen.step == null && seen.nets.isEmpty())', screen)

    def test_the_phone_leads_there_from_an_error_from_help_and_from_the_self_check(self):
        screens = ROOT / 'native/android-vpn/src/screens'
        home = (screens / 'HomeScreen.java').read_text(encoding='utf-8')
        self.assertIn('HelpTreeScreen.about(app,"trouble_" + now.reason', home[home.index('private void trouble()'):])
        for name in ('SupportScreen', 'HealthScreen', 'HowScreen'):
            self.assertIn('HelpTreeScreen.offer(p, ', (screens / f'{name}.java').read_text(encoding='utf-8'), name)
        page = (screens / 'HelpTreeScreen.java').read_text(encoding='utf-8')
        # Nothing here asks the network. Only a guide does, in the browser and after a tap.
        for word in ('Look.Download', 'HttpURLConnection', 'java.net', 'WebView'):
            self.assertNotIn(word, page)
        self.assertEqual(page.count('Pages.open('), 1)
        label = page[page.index('private String label('):page.index('private void act(')]
        act = page[page.index('private void act('):]
        self.assertIn('Screen target = screen(open); return target == null ? "" : target.title();', label)
        self.assertIn('Screen target = screen(open); if (target != null) app.open(target);', act)

    def test_every_message_has_a_step_or_is_a_calm_state(self):
        self.assertEqual(TOOL['gaps'](self.data, self.catalogs['en'], self.phone), [],
                         'a new message needs a place in frontend/app/help-tree-data.js or packaging/help_tree_android.json')
        # The check itself notices a message that was forgotten.
        less = copy.deepcopy(self.data)
        for entry in less['messages']:
            entry['keys'] = ' '.join(key for key in entry['keys'].split() if key != '~err.noneWork')
        self.assertEqual(TOOL['gaps'](less, self.catalogs['en'], self.phone), ['workspace.unblock.err.noneWork'])
        self.assertEqual(TOOL['gaps'](self.data, self.catalogs['en'], {**self.phone, 'trouble_new_one': 'New.'}), ['%trouble_new_one'])

    def test_every_answer_of_the_service_leads_to_a_message_of_the_tree(self):
        script = (ROOT / 'proxy_workbench/ui/unblock.js').read_text(encoding='utf-8')
        names = {'err.' + name for name in re.findall(r"(?:^|[ {])(\w+): '", re.search(r'const groups = \{(.+?)\n  \};', script, re.S)[1])}
        special = script[script.index('// These have a better message elsewhere'):script.index('// The service may answer with a wider code')]
        names |= set(re.findall(r"\['\w+', '([\w.]+)'\]", special))
        areas = script[script.index('const areaErrors = {'):script.index('let bareWish')]
        names |= {name for name in re.findall(r"'([a-z]+\.\w+)'", areas) if 'workspace.unblock.' + name in self.catalogs['en']}
        self.assertGreater(len(names), 130)
        known = {key for entry in self.data['messages'] for key in entry['keys'].split()}
        self.assertEqual({name for name in names if '~' + name not in known} - {'own.hint'}, set())   # own.hint is an invitation, not a refusal.

    def test_every_way_ends_in_one_step_in_every_language(self):
        ways = list(leaves(self.data))
        self.assertGreater(len(ways), 20)
        tiles = re.search(r'const TOOL_TILES = \{(.+?)\n\};', (ROOT / 'frontend/app/all-tools.js').read_text(encoding='utf-8'), re.S)[1]
        page = (ROOT / 'proxy_workbench/ui/index.html').read_text(encoding='utf-8')
        self.assertEqual(len(self.data['words']), 24)
        for language in self.data['words']:
            words = TOOL['Words'](language, self.catalogs, self.data)
            for device, seen, net, step in ways:
                with self.subTest(language=language, seen=seen['id'], net=net):
                    if seen.get('site') or 'here' in seen:
                        continue
                    self.assertTrue(words.say(seen['say'], seen.get('said')).strip())
                    self.assertGreater(len(words.say(step['do']).strip()), 3)
                    self.assertTrue(TOOL['page'](step['guide'], language).is_file())
        for step in [step for *_, step in ways if step] + self.data['messages']:
            if step.get('tool'):
                self.assertRegex(tiles, rf"(?m)^    {step['tool']}: \[")
            if step.get('at'):
                self.assertIn(f'id="{step["at"].split(" ")[0][1:]}"', page)

    def test_the_words_of_the_tree_are_complete(self):
        fields = set(self.data['words']['en'])
        for language, words in self.data['words'].items():
            with self.subTest(language=language):
                self.assertEqual(set(words), fields)
                self.assertEqual({key: text for key, text in words.items() if not text.strip()}, {})
                self.assertEqual([key for key, text in words.items() if '{said}' in text], ['long'])
                for key in fields:
                    if key.startswith('#'):
                        self.assertEqual(words[key], TOOL['head'](TOOL['page'](key[1:], language), 'title'))
                    elif language != 'en':
                        self.assertNotEqual(words[key], self.data['words']['en'][key], key)

    def test_markdown_and_html_are_escaped_without_quote_entities(self):
        escaped = TOOL['escape_md']("Can't read <file> with *a* _b_ `c` \"q\"")
        self.assertEqual(escaped, "Can't read &lt;file&gt; with \\*a\\* \\_b\\_ \\`c\\` \"q\"")

    def test_the_tree_in_the_guides_needs_no_script(self):
        for language in self.data['words']:
            text = TOOL['page']('it-does-not-work', language).read_text(encoding='utf-8')
            with self.subTest(language=language):
                self.assertNotIn('<script', text)
                self.assertEqual(text.count('<details'), text.count('</details>'))
                block = text[text.index(TOOL['BEGIN']):text.index(TOOL['END'])]
                for anchor in ('computer', 'android', 'iphone', 'tv', 'not-yet'):
                    self.assertEqual(text.count(f'<a id="{anchor}"></a>'), 1)
                for anchor in ('computer', 'android', 'iphone', 'tv'):
                    self.assertIn(f'<a id="{anchor}"></a>\n\n<details markdown="1">', block)
                # Every fold ends in a link or holds the next question.
                for body in re.findall(r'</summary>((?:(?!<details|</details>).)+)</details>', block, re.S):
                    self.assertIn('](', body)

    def test_where_to_begin_and_the_first_connection_lead_to_the_tree(self):
        for language in self.data['words']:
            tree = TOOL['page']('it-does-not-work', language).name + '#tree'
            messages = TOOL['page']('messages', language).name
            with self.subTest(language=language):
                self.assertIn(f']({tree})', TOOL['page']('connect', language).read_text(encoding='utf-8'))
                choose = TOOL['page']('choose', language).read_text(encoding='utf-8')
                self.assertIn(f']({tree})', choose)
                self.assertIn(f']({messages})', choose)

    def test_the_guides_name_the_buttons_as_the_program_does(self):
        """Twelve languages once said that the program speaks only English, and gave its buttons in English."""
        english = self.catalogs['en']
        keys = ('shell.unblock', 'workspace.unblock.connect', 'workspace.unblock.disconnect', 'workspace.unblock.home.again',
                'workspace.unblock.home.ways', 'workspace.unblock.home.on', 'workspace.unblock.home.trouble', 'workspace.unblock.phase.bypass')
        for language in self.data['words']:
            own = self.catalogs[{'zh-CN': 'zh'}.get(language, language)]
            for family in FAMILIES:
                text = TOOL['page'](family, language).read_text(encoding='utf-8')
                bold = {name.strip('“”«».') for name in re.findall(r'\*\*([^*\n]+)\*\*', text)}
                with self.subTest(language=language, page=family):
                    self.assertEqual({english[key] for key in keys if own[key] != english[key]} & bold, set())


if __name__ == '__main__':
    unittest.main()
