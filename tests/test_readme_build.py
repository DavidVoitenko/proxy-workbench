"""README.md and its translations come from packaging/readme and stay true to the release."""
from contextlib import redirect_stderr, redirect_stdout
import io
from pathlib import Path
import re
from runpy import run_path
import unittest
from xml.etree import ElementTree

from proxy_workbench.branding import PRODUCT_VERSION
from proxy_workbench.release_provenance import asset_names


ROOT = Path(__file__).resolve().parents[1]
BUILD = run_path(str(ROOT / 'packaging' / 'readme' / 'build.py'))
COMMON, TEXTS = BUILD['catalog']()
ENGLISH = TEXTS['en']
AVATARS = 'https://avatars.githubusercontent.com/u/'


def page(code, version, assets=None, facts=None):
    return BUILD['render'](code, TEXTS[code], ENGLISH, COMMON, version, assets, facts)


class ReadmeBuild(unittest.TestCase):
    def test_files_match_their_strings(self):
        out = io.StringIO()
        with redirect_stdout(out), redirect_stderr(out):
            status = BUILD['main'](['--check'])
        self.assertEqual(status, 0, out.getvalue())
        self.assertEqual({path.name for path in ROOT.glob('README*.md')}, set(map(BUILD['readme_name'], TEXTS)))

    def test_the_first_screen_names_the_app_the_languages_and_the_downloads(self):
        for code in TEXTS:
            with self.subTest(language=code):
                first, rest = page(code, PRODUCT_VERSION).split('<a id="download"></a>')
                own = next(item['name'] for item in COMMON['languages'] if item['code'] == code)
                self.assertIn(f'<b>{own}</b>', first)
                self.assertEqual(len(re.findall(r'href="README[^"]*\.md"', first)), len(TEXTS) - 1)
                self.assertLess(first.index(COMMON['hero']['dark']), first.index('# Proxy Workbench'))
                self.assertIn(COMMON['hero']['light'], first)
                # The folded warning, downloads, two ways to begin, the choice, all functions, guides, limits.
                order = [rest.index(part) for part in ('<details>', '-setup.exe)', '<table>', '| --- | --- | --- | --- |')]
                texts = {**ENGLISH, **TEXTS[code]}
                order += [rest.index(f'## {texts[f"{part}.title"]}\n') for part in ('features', 'works', 'guides', 'limits', 'help')]
                self.assertEqual(order, sorted(order))

    def test_the_first_button_leads_to_the_files_and_the_star_is_asked_once_after_the_functions(self):
        for code in TEXTS:
            text, texts = page(code, PRODUCT_VERSION), {**ENGLISH, **TEXTS[code]}
            with self.subTest(language=code):
                first, rest = text.split('<a id="download"></a>')
                self.assertRegex(first, rf'<a href="#download"><img src="docs/assets/readme/download\.{code}\.svg"')
                self.assertNotIn(texts['contributing.star'], first)
                self.assertEqual((text.count(texts['contributing.star']), text.count(BUILD['STAR'])), (1, 1))
                last_function = max(rest.index(texts[f'can.{name}']) for name, places in COMMON['can'].items() if places != 'later')
                self.assertLess(last_function, rest.index(BUILD['STAR']))
                # A way for somebody without an account stands right below, and nobody is sent into a file of 10 000 lines.
                self.assertRegex(rest[rest.index(BUILD['STAR']):], rf'^[^\n]+\n\n[^\n]+\]\({re.escape(BUILD["WEBSITE"])}\)')
                self.assertNotIn('/edit/main/', text)
        for code, words in (('en', 'Everybody can see who gave one'), ('ru', 'Все видят, кто её поставил')):
            self.assertIn(words, TEXTS[code]['contributing.star'])
        for path, drawing in BUILD['buttons'](TEXTS).items():
            self.assertTrue(ElementTree.fromstring(drawing).tag.endswith('svg'), path)

    def test_the_table_of_networks_shows_only_what_people_reported(self):
        def show(code, rows):
            return page(code, PRODUCT_VERSION, facts=dict(works=dict(updated='2027-01-04', rows=rows), people=[]))

        empty, form = show('ru', []), 'issues/new?template=where-it-works.yml'
        self.assertIn(TEXTS['ru']['works.none'], empty)
        self.assertNotIn(TEXTS['ru']['works.mobile'], empty)
        rows = [dict(country='Kenya', mobile=[7, 9], way='direct'), dict(country='Peru', home=[0, 5], way=None)]
        for code, names in (('en', ('Kenya', 'Peru')), ('ru', ('Кения', 'Перу'))):
            text = show(code, rows)
            self.assertIn(f'| {names[0]} | 7 / 9 |  | {TEXTS[code]["works.way.direct"]} |', text)
            self.assertIn(f'| {names[1]} |  | 0 / 5 |  |', text)
            self.assertIn('2027-01-04', text)
            self.assertNotIn(TEXTS[code]['works.none'], text)
        for text in (empty, show('en', rows)):
            self.assertIn(form, text)
            self.assertIn('public' if 'Kenya' in text else 'видно всем', text)

    def test_both_columns_have_three_steps_and_one_target(self):
        for code in TEXTS:
            text = page(code, PRODUCT_VERSION)
            with self.subTest(language=code):
                cells = text.split('<table>', 1)[1].split('</table>', 1)[0].split('</td>')[:2]
                for cell in cells:
                    self.assertEqual(re.findall(r'^\*\*([123])\.\*\* \S', cell, re.M), ['1', '2', '3'])
                    self.assertEqual(len(re.findall(r'\]\(([^)]+)\)', cell)), 1)

    def test_the_pictures_are_real_files_and_the_phone_stands_beside_the_computer(self):
        for code in TEXTS:
            text = page(code, PRODUCT_VERSION)
            with self.subTest(language=code):
                pictures = re.findall(r'(?:src|srcset)="([^"]+)"', text)
                for picture in pictures:
                    if not picture.startswith((BUILD['BADGES'] + '/', AVATARS)):
                        self.assertTrue((ROOT / picture).is_file(), picture)
                self.assertEqual(sum(picture.startswith(BUILD['BADGES'] + '/') for picture in pictures), 3)
                top = text[:text.index('<table>')].rsplit('\n\n', 2)[1]
                self.assertRegex(top, r'open/connected\S*\.webp.+open/android-on\S*\.webp')

    def test_the_table_of_functions_names_a_place_for_each(self):
        names = {key.partition('.')[2] for key in ENGLISH if key.startswith('can.')} - {'what', 'computer', 'phone'}
        self.assertEqual(set(COMMON['can']), names)
        for name, places in COMMON['can'].items():
            self.assertTrue(places == 'later' or places and set(places.split()) <= {'computer', 'phone'}, name)
        for code in ('en', 'ru'):
            for name, places in COMMON['can'].items():
                if places == 'later':
                    self.assertNotIn(TEXTS[code][f'can.{name}'], page(code, PRODUCT_VERSION))
                    continue
                marks = ' | '.join('✓' if place in places.split() else '' for place in ('computer', 'phone'))
                self.assertIn(f'| {TEXTS[code][f"can.{name}"]} | {marks} |', page(code, PRODUCT_VERSION))

    def test_every_function_and_every_guide_is_linked(self):
        shown = {key.partition('.')[0] for key in ENGLISH}
        self.assertLessEqual(set(BUILD['FEATURES']), shown)
        for code in ('en', 'ru'):
            text = page(code, PRODUCT_VERSION)
            for key in ENGLISH:
                if key.partition('.')[0] in BUILD['FEATURES']:
                    line = BUILD['LINK'].sub('](', TEXTS[code][key]).split('](')[0]
                    self.assertIn(line.partition('{')[0], text, key)
            own = {path.name for path in (ROOT / 'docs/start').glob('*.ru.md')}
            guides = own if code == 'ru' else {name.replace('.ru.md', '.md') for name in own}
            linked = set(re.findall(r'\(docs/start/([^)#]+)', text))
            # The short page no-key only leads to connect.
            self.assertEqual(guides - linked, {'no-key.ru.md' if code == 'ru' else 'no-key.md'})

    def test_a_page_in_the_same_language_is_preferred(self):
        self.assertEqual(BUILD['translated']('docs/privacy.md#x', 'ru'), 'docs/privacy.ru.md#x')
        self.assertEqual(BUILD['translated']('docs/privacy.md', 'pl'), 'docs/privacy.md')
        self.assertEqual(BUILD['translated']('https://example.org/a.md', 'ru'), 'https://example.org/a.md')

    def test_a_file_outside_the_release_is_refused(self):
        name = f'proxy-workbench-{PRODUCT_VERSION}-macos-arm64.dmg'
        with self.assertRaisesRegex(ValueError, f'has no file {re.escape(name)}'):
            page('en', PRODUCT_VERSION, asset_names(f'v{PRODUCT_VERSION}') - {name})

    def test_translation_mistakes_are_named_and_a_missing_string_stays_english(self):
        own = {'download.title': 'Laden', 'privacy.others': '[Mehr](@privat)', 'features.title': ' ', 'extra': 'x'}
        found = '\n'.join(BUILD['problems']('de', own, ENGLISH, COMMON['links']))
        for line in ('download.title: other placeholders', 'privacy.others: other placeholders or links',
                     'privacy.others: no link @privat', 'features.title: empty', 'extra: not in en.yml'):
            self.assertIn(line, found)
        self.assertIn('features.title', BUILD['missing']({'en': ENGLISH, 'de': {}})['de'])
        text = BUILD['render']('de', {}, ENGLISH, COMMON)
        self.assertIn(ENGLISH['features.title'], text)
        self.assertIn('](docs/manual.en.md)', text)

    def test_originals_are_complete_and_every_line_is_short(self):
        gaps = BUILD['missing'](TEXTS)
        for code in ('en', 'ru'):
            self.assertEqual(gaps[code], [])
            for key, text in TEXTS[code].items():
                if key.partition('.')[0] in BUILD['FEATURES']:
                    text = re.sub(r'\]\([^)]*\)', ']', text)
                    self.assertLessEqual(len(re.findall(r"\w[\w’'./-]*", text)), 32, f'{code} {key}')
        self.assertIn('<!-- mcp-name: io.github.DavidVoitenko/proxy-workbench -->', page('en', PRODUCT_VERSION))

    def test_nothing_is_promised_that_nobody_can_keep(self):
        for code, pattern in (('en', r'100 ?%|every site opens|guarantee|anonymous|госуслуг'),
                              ('ru', r'100 ?%|любые сайты|гарант|анонимн(?!ость)|госуслуг|рубл')):
            for key, text in TEXTS[code].items():
                self.assertNotRegex(text.lower(), pattern, key)

    def test_repository_card_fits_github_limits(self):
        card = BUILD['load']('repository.yml')
        self.assertLessEqual(len(card['description']), 350)
        self.assertLessEqual(len(card['topics']), 20)
        self.assertEqual(len(card['topics']), len(set(card['topics'])))
        for topic in card['topics']:
            self.assertRegex(topic, r'^[a-z0-9][a-z0-9-]{0,49}$')


if __name__ == '__main__':
    unittest.main()
