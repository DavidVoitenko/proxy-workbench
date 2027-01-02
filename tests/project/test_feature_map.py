"""The public roadmap must cover exactly the current acceptance tables."""
from collections import Counter
import json
from pathlib import Path
import re
import unittest


DOCS = Path(__file__).resolve().parents[2] / 'docs'
STATES = {
    'Проверено': 'verified', 'Внедрено': 'review', 'Частично': 'partial',
    'Открыто': 'open', 'Отложено': 'deferred', 'Ограничено': 'limited',
}


class FeatureMap(unittest.TestCase):
    def test_each_requirement_has_one_matching_status_and_link(self):
        raw = (DOCS / 'development/roadmap-data.js').read_text(encoding='utf-8')
        items = json.loads(raw.removeprefix('const roadmapItems = ').removesuffix(';\n'))
        indexed = {item['id']: item for item in items}
        self.assertEqual(len(items), len(indexed))
        totals = Counter()
        for prefix, filename in [('mob', 'development/phone-roadmap.ru.md'), ('core', 'development/roadmap.ru.md'),
                                 ('extra', 'development/roadmap-2.ru.md'), ('vpn', 'development/vpn-roadmap.ru.md'),
                                 ('idea', 'development/ideas.ru.md'), ('site', 'development/site-help.ru.md')]:
            source = (DOCS / filename).read_text(encoding='utf-8')
            for number, status, text in re.findall(r'^\| ([^|]+?) \| ([^|]+?) \| (.*) \|$', source, re.M):
                if status not in STATES:
                    continue
                key = prefix + '-' + number.translate(str.maketrans('ВИНБ.', 'vinb-'))
                with self.subTest(key=key):
                    self.assertIn(f'<a id="feature-{key}"></a>', text)
                    item = indexed.pop(key)
                    self.assertEqual(item['number'], number)
                    self.assertEqual(item['status'], STATES[status])
                    self.assertTrue(item['title'].strip() and item['now'].strip())
                    self.assertEqual(item['status'] == 'deferred', bool(item.get('waits', '').strip()), 'What waits says for what')
                    if item['status'] in {'review', 'partial', 'open'}:
                        self.assertTrue(item['todo'].strip())
                    if 'guide' in item:
                        self.assertRegex(item['guide'], r'^[A-Za-z0-9._-]+\.md$')
                        self.assertEqual(len(list(DOCS.rglob(item['guide']))), 1, item['guide'])
                    totals[status] += 1
        self.assertFalse(indexed)
        self.assertEqual(len(items), 544)
        self.assertEqual(sum(item['id'].startswith('mob-') for item in items), 56)
        self.assertEqual(sum(item['id'].startswith('vpn-v') for item in items), 31)
        next_items = [item for item in items if item.get('next')]
        self.assertEqual(Counter(item['next'] for item in next_items), {'4.1': 20, '4.2': 9, '4.3': 47, '4.4': 70, '4.5': 67, '4.6': 32, '4.7': 17})
        self.assertTrue(all(item['status'] != 'verified' for item in next_items))
        script = (DOCS / 'development/roadmap.js').read_text(encoding='utf-8')
        sources_block = script.split('const sources = {', 1)[1].split('};', 1)[0]
        self.assertLess(sources_block.index('mob:'), sources_block.index('core:'))
        self.assertIn("made: ['Сделанные идеи'", sources_block)       # A finished idea never disappears from the map.
        cells = ['**Всего**', *(f'**{totals[status]}**' for status in STATES), f'**{len(items)}**']
        self.assertIn('| ' + ' | '.join(cells) + ' |', (DOCS / 'development/implementation.ru.md').read_text(encoding='utf-8'))

    def test_each_open_idea_stands_in_one_of_the_next_versions(self):
        data = (DOCS / 'development/versions-data.js').read_text(encoding='utf-8')
        steps = json.loads(data.split('const nextVersions = ', 1)[1].removesuffix(';\n'))
        placed = Counter(idea for step in steps for idea in step['ideas'])
        self.assertEqual(set(placed.values()), {1})
        states = {item['id']: item['status'] for item in self.topics()}
        self.assertEqual({i for i, state in states.items() if state in {'open', 'partial'}} - placed.keys(), set())
        self.assertEqual(placed.keys() - states.keys(), set())
        numbers = [[int(part) for part in step['version'].split('.')] for step in steps]
        self.assertEqual(numbers, sorted(numbers))

    def topics(self):
        raw = (DOCS / 'development/roadmap-data.js').read_text(encoding='utf-8')
        return json.loads(raw.removeprefix('const roadmapItems = ').removesuffix(';\n'))

    def test_the_history_is_linked_from_both_manuals(self):
        for file in ('program/manual.ru.md', 'program/manual.en.md'):
            self.assertIn('roadmap.html?list=tunnel', (DOCS / file).read_text(encoding='utf-8'))
        self.assertIn('roadmap.html', (DOCS / 'development/next.md').read_text(encoding='utf-8'))
        html = (DOCS / 'development/roadmap.html').read_text(encoding='utf-8')
        data = (DOCS / 'development/functions-data.js').read_text(encoding='utf-8')
        functions = json.loads(data.split('const functionItems = ', 1)[1].split(';\n', 1)[0])
        pages = json.loads(data.split('const guidePages = ', 1)[1].removesuffix(';\n'))
        self.assertIn(f'Функций в программе: {len(functions)}.', html)
        plans = (DOCS / 'development/versions-data.js').read_text(encoding='utf-8')
        steps = json.loads(plans.split('const nextVersions = ', 1)[1].removesuffix(';\n'))
        states = {item['id']: item['status'] for item in self.topics()}
        left = [sum(states[idea] not in {'review', 'verified'} for idea in step['ideas']) for step in steps]
        current = next((place for place, size in enumerate(left) if size), None)
        self.assertIn(f'<li>Готово: {len(functions)}</li>', html)
        if current is None:
            self.assertNotIn('<li>Делаем сейчас', html)
            self.assertNotIn('<li>Дальше по версиям', html)
        else:
            self.assertIn(f'<li>Делаем сейчас, версия {steps[current]["version"]}: {left[current]}</li>', html)
            self.assertIn(f'<li>Дальше по версиям: {sum(left) - left[current]}</li>', html)
        waits = sum(state == 'deferred' for state in states.values())
        if waits: self.assertIn(f'<li>Пока отложено: {waits}</li>', html)
        named = {row[5] for row in functions if row[5]} | {item['guide'] for item in self.topics() if 'guide' in item}
        self.assertEqual(named - pages.keys(), set())
        for file in ('roadmap.js', 'roadmap.css', 'roadmap-data.js', 'functions-data.js', 'versions-data.js'):
            self.assertIn(f'"development/{file}"', html)
            self.assertTrue((DOCS / 'development' / file).is_file())
