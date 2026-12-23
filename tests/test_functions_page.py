"""The page of all functions comes from packaging/functions and names each one once, with a document that exists."""
import json
from pathlib import Path
from runpy import run_path
import unittest

ROOT = Path(__file__).resolve().parents[1]
BUILD = run_path(str(ROOT / 'packaging/functions/build.py'))
GROUPS = json.loads((ROOT / 'packaging/functions/groups.json').read_text(encoding='utf-8'))


class FunctionsPage(unittest.TestCase):
    def test_the_lists_are_complete_and_the_pages_follow_them(self):
        areas = BUILD['load'](ROOT / 'packaging/functions')
        self.assertEqual(BUILD['problems'](areas, GROUPS), [])
        whole = set(areas) == set(BUILD['AREAS'])
        for name in ('functions.md', 'functions.ru.md'):
            self.assertEqual((ROOT / 'docs/program' / name).is_file(), whole, name)
        self.assertEqual(BUILD['main'](['--check']), 0)

    def test_simple_ones_come_first_and_a_weak_guide_is_no_link(self):
        def row(name, level, ok):
            return dict(id=name, group='Телефоны', level=level, ru=name, en=name, what_ru='Да.', what_en='Yes.', where='', guide='docs/program/uninstall.ru.md', guide_ok=ok)

        areas = {area: [] for area in BUILD['AREAS']} | {'vpn': [row('hard', 'expert', True)], 'phone': [row('easy', 'simple', False)]}
        text = BUILD['render']('en', areas, GROUPS, '1.2.3')
        self.assertLess(text.index('- easy. Yes.'), text.index('- [hard](uninstall.md). Yes.'))
        self.assertIn('- [hard](uninstall.ru.md). Да.', BUILD['render']('ru', areas, GROUPS, '1.2.3'))
        self.assertEqual(BUILD['problems']({'vpn': [row('a', 'simple', True), row('a', 'odd', True)]}, {}),
                         ['a: twice', 'groups.json has no English name for Телефоны', 'a: level odd'])


if __name__ == '__main__':
    unittest.main()
