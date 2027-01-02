"""The pages of all functions come from packaging/functions and names each one once, with a document that exists."""
import json
from pathlib import Path
import re
from runpy import run_path
import unittest

ROOT = Path(__file__).resolve().parents[2]
BUILD = run_path(str(ROOT / 'packaging/functions/build.py'))
GROUPS = json.loads((ROOT / 'packaging/functions/groups.json').read_text(encoding='utf-8'))


class FunctionsPage(unittest.TestCase):
    def test_the_lists_are_complete_and_the_pages_follow_them(self):
        areas = BUILD['load'](ROOT / 'packaging/functions')
        self.assertEqual(BUILD['problems'](areas, GROUPS), [])
        whole = set(areas) == set(BUILD['AREAS'])
        for name in ('functions.md', 'functions.ru.md', 'functions-expert.md', 'functions-expert.ru.md'):
            self.assertEqual((ROOT / 'docs/program' / name).is_file(), whole, name)
        self.assertEqual(BUILD['main'](['--check']), 0)

    def test_simple_ones_come_first_and_a_weak_guide_is_no_link(self):
        def row(name, level, ok):
            return dict(id=name, group='Телефоны', level=level, ru=name, en=name, what_ru='Да.', what_en='Yes.', where='', guide='docs/program/uninstall.ru.md', guide_ok=ok)

        areas = {area: [] for area in BUILD['AREAS']} | {'vpn': [row('hard', 'expert', True)], 'phone': [row('easy', 'simple', False)]}
        text = BUILD['render']('en', areas, GROUPS, '1.2.3')
        self.assertLess(text.index('- easy. Yes.'), text.index('[1 functions in this part](functions-expert.md#expert-vpn)'))
        self.assertNotIn('hard', text)
        self.assertIn('- [hard](uninstall.md). Yes.', BUILD['render']('en', areas, GROUPS, '1.2.3', 'expert'))
        self.assertIn('- [hard](uninstall.ru.md). Да.', BUILD['render']('ru', areas, GROUPS, '1.2.3', 'expert'))
        self.assertEqual(BUILD['problems']({'vpn': [row('a', 'simple', True), row('a', 'odd', True)]}, {}),
                         ['a: twice', 'groups.json has no English name for Телефоны', 'a: level odd'])

    def test_the_two_pages_together_name_everything_and_fit_each_other(self):
        """_layouts/doc.html puts each list of the second page under the heading of the first one that has the same mark."""
        areas = BUILD['load'](ROOT / 'packaging/functions')
        for ending in ('.md', '.ru.md'):
            first, second = ((ROOT / 'docs/program' / (name + ending)).read_text(encoding='utf-8') for name in ('functions', 'functions-expert'))
            lines = lambda text: [line for line in text.split('\n## ', 1)[1].splitlines() if line.startswith('- ')]
            self.assertEqual(len(lines(first)) + len(lines(second)), sum(map(len, areas.values())))
            marks = re.findall(r'<a id="(expert-\w+)"></a>\n\n## ', second)
            self.assertEqual(len(marks), len(BUILD['AREAS']))
            self.assertEqual(re.findall(r'<a id="(expert-\w+)"></a>\n\n### .+\n\n\[[^\]]+\]\(functions-expert[.\w]*#\1\)', first), marks)
        layout = (ROOT / 'docs/_layouts/doc.html').read_text(encoding='utf-8')
        self.assertIn('a[href*="functions-expert"][href*="#expert-"]', layout)


    def test_closednets_entries_have_english_locations(self):
        vpn = {row['id']: row for row in json.loads((ROOT / 'packaging/functions/vpn.json').read_text(encoding='utf-8'))}
        for ident in ('vpn-hosting-memory', 'vpn-app-proof', 'vpn-networks-laboratory'):
            where_en = vpn[ident].get('where_en', '')
            self.assertTrue(where_en.strip(), f'{ident}: missing where_en')
            self.assertIsNone(re.search(r'[А-Яа-яЁё]', where_en), f'{ident}: cyrillic in where_en')


if __name__ == '__main__':
    unittest.main()
