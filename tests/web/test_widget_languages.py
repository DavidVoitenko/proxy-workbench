"""The stand-alone widgets take every word from the dictionary, so they speak all languages of the interface."""
import os
import re
import unittest

from tests.support import web_support as ws


# Widget: the beginnings of its keys and the place where it stands.
WIDGETS = {
    'start-guide': ('guide.', '#start-guide'),
    'quick-start': ('quickStart.', '#quick-start'),
    'eco': ('eco.', '#eco-mode'),
    'share-report': ('shareReport.', '#share-report'),
    'quality': ('quality.', '#quality-dashboard'),
    'quality-report': ('qualityReport.', None),
    'allowlist-from-usage': ('ciRules.', '#allowlist-from-usage'),
}
BEGINNINGS = tuple(begins for begins, _ in WIDGETS.values())
# The same word or unit in both languages.
SAME = {'qualityReport.ms', 'qualityReport.start', 'ciRules.port', 'quality.timeout', 'quality.points'}


class WidgetWords(unittest.TestCase):
    def test_every_word_has_a_key_and_no_widget_keeps_a_table_of_its_own(self):
        english = ws.dictionaries()['en']
        for name, (begins, _) in WIDGETS.items():
            source = (ws.APP_JS.parent / f'{name}.js').read_text(encoding='utf-8')
            with self.subTest(widget=name):
                self.assertIsNone(re.search(r'^ +(?:en|ru|uk|de): *[{\[]', source, re.M))
                self.assertNotRegex(source, r"lang === 'ru' \? '[А-Яа-яё]")
                shared = dict(re.findall(r"\b(\w+): '(\w+\.[\w.]+)'", source))       # Words that other tables use too.
                used = {shared.get(key, begins + key) for key in re.findall(r"\b(?:word|w)\('([\w.]+)'[,)]", source)}
                used |= {'quality.' + key for key in re.findall(r"\bq\('(\w+)'\)", source)} | set(re.findall(r"\bt\('(\w+\.[\w.]+)'[,)]", source))
                self.assertGreater(len(used), 1)
                self.assertEqual(used - set(english), set())

    def test_no_language_shows_english(self):
        words = ws.dictionaries()
        self.assertEqual(len(words), 24)
        keys = [key for key in words['en'] if key.startswith(BEGINNINGS)]
        self.assertGreater(len(keys), 190)
        for code, texts in words.items():
            if code != 'en':
                self.assertEqual([key for key in keys if key not in SAME and texts.get(key, '') in ('', words['en'][key])], [], code)


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
class WidgetsInTheBrowser(unittest.TestCase):
    def setUp(self):
        from tests.web import test_ux_audit
        test_ux_audit.UxAuditBrowserTests.setUp(self)
        self.page = test_ux_audit.UxAuditBrowserTests._new_page(self, 'de', 'dark', 1280, 900, advanced=True)
        self.failures = []
        self.page.on('pageerror', lambda error: self.failures.append(str(error)))

    def shown(self):
        """The text of the widgets on all pages, also of what is folded, with titles and labels."""
        places = [place for _, place in WIDGETS.values() if place] + ['#workspace-mode', '#share-report-dialog', '#page-help .help-hero-actions']
        return self.page.evaluate("""places => places.map(place => { const root = document.querySelector(place);
            return [root, ...root.querySelectorAll('*')].map(node => [node.title, node.ariaLabel, node.placeholder,
              ...[...node.childNodes].filter(part => part.nodeType === 3).map(part => part.data.trim())].filter(Boolean).join('\\n')).join('\\n'); }).join('\\n')""", places)

    def test_all_languages_without_a_reload(self):
        words = ws.dictionaries()
        self.page.goto(self.url + '#scan')
        self.page.locator('#start-guide [data-guide=results]').wait_for()
        self.page.locator('#eco-advice').get_by_text(re.compile('[0-9]')).wait_for()
        for code in words:
            if code == 'en':
                continue
            self.page.evaluate('code => setLang(code)', code)
            foreign = {text for key, text in words['en'].items() if key.startswith(BEGINNINGS) and key not in SAME
                       and '{' not in text and len(text) > 5 and text not in words[code].values()}
            with self.subTest(language=code):
                self.assertEqual(self.page.evaluate('document.documentElement.lang'), code)
                seen = [self.shown()]
                for key in ('guide.goal', 'guide.demo', 'guide.hide', 'guide.results', 'guide.errors', 'guide.list', 'guide.settings',
                            'quickStart.title', 'quickStart.advanced', 'quickStart.privacy', 'eco.title', 'shareReport.preview',
                            'shareReport.empty', 'quality.title', 'ciRules.title', 'ciRules.intro'):
                    self.assertIn(words[code][key], seen[0], key)
                self.assertIn(words[code]['eco.advice'].split('{n}')[0].strip(), seen[0])
                for route in ('results', 'errors', 'list', 'settings'):
                    self.page.evaluate("route => document.querySelector(`#start-guide [data-guide=${route}]`).click()", route)
                    for _ in range(2 if route == 'settings' else 3):
                        seen.append(self.page.evaluate("document.querySelector('#start-guide').textContent"))
                        self.page.evaluate("document.querySelector('#start-guide [data-guide=next]').click()")
                    self.page.evaluate("document.querySelector('#start-guide [data-guide=resume]').click()")
                lines = {line.strip() for text in seen for line in text.split('\n')}
                self.assertEqual(sorted(foreign & lines), [])
                self.assertNotRegex('\n'.join(seen), r'\{\w+\}|undefined')
        self.assertEqual(self.failures, [])
