"""The English text inside the HTML is the one of the dictionary, until the scripts put the language of the person there."""
from pathlib import Path
import runpy
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
TOOL = runpy.run_path(str(ROOT / 'frontend' / 'reserve_texts.py'))


class ReserveTexts(unittest.TestCase):
    def test_the_html_says_what_the_dictionary_says(self):
        self.assertEqual([path.name for path in TOOL['stale']()], [], 'run python frontend/reserve_texts.py --write, then frontend/build.py --write')

    def test_only_a_text_that_differs_is_corrected(self):
        texts = TOOL['words']("""export default {
    'a.plain': "Sites & “pages”",
    'a.single': 'Don\\'t <stop>',
    'a.gap': "Servers: {count}",
    'a.label': "Say \\"yes\\"",
  };
""")
        self.assertEqual(texts['a.single'], "Don't <stop>")
        page = ('<b data-i18n="a.plain">Old</b><i class="x" data-i18n="a.single">Old</i><p data-i18n="a.plain"></p>'
                '<small data-i18n="a.gap">Servers: 0</small><span data-i18n="a.plain"><svg></svg>Old</span><u data-i18n="a.none">Mine</u>'
                '<button title="Old" data-i18n-title="a.label" data-i18n="a.plain">Sites &amp; “pages”</button>')
        self.assertEqual(TOOL['corrected'](page, texts), (
            '<b data-i18n="a.plain">Sites &amp; “pages”</b><i class="x" data-i18n="a.single">Don\'t &lt;stop&gt;</i><p data-i18n="a.plain"></p>'
            '<small data-i18n="a.gap">Servers: 0</small><span data-i18n="a.plain"><svg></svg>Old</span><u data-i18n="a.none">Mine</u>'
            '<button title="Say &quot;yes&quot;" data-i18n-title="a.label" data-i18n="a.plain">Sites &amp; “pages”</button>'))

    def test_a_changed_word_of_the_dictionary_names_the_page(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / 'app').mkdir()
            (root / 'index').mkdir()
            (root / 'app' / 'en.mjs').write_text("export default {\n    'a': \"New\",\n  };\n", encoding='utf-8')
            (root / 'index' / 'one.html').write_text('<b data-i18n="a">Old</b>', encoding='utf-8')
            (root / 'index' / 'two.html').write_text('<b data-i18n="a">New</b>', encoding='utf-8')
            self.assertEqual({path.name: page for path, page in TOOL['stale'](root).items()}, {'one.html': '<b data-i18n="a">New</b>'})


if __name__ == '__main__':
    unittest.main()
