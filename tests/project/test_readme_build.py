"""README.md and its translations come from packaging/readme and stay true to the release."""
from contextlib import redirect_stderr, redirect_stdout
import io
import json
import os
from pathlib import Path
import re
from runpy import run_path
import unittest
from urllib.parse import unquote
from xml.etree import ElementTree

from proxy_workbench.base.branding import PRODUCT_VERSION
from proxy_workbench.delivery.release_provenance import asset_names


ROOT = Path(__file__).resolve().parents[2]
BUILD = run_path(str(ROOT / 'packaging' / 'readme' / 'build.py'))
COMMON, TEXTS = BUILD['catalog']()
#: The address of the website, for the patterns below.
WEBSITE = re.escape(BUILD['WEBSITE'])
ENGLISH = TEXTS['en']
AVATARS = 'https://avatars.githubusercontent.com/u/'


def page(code, version, assets=None, community=None):
    """The page with its addresses as seen from the root of the repository."""
    def from_root(match):
        path = match[2]
        return match[0] if path[0] == '#' or '://' in path else match[1] + os.path.normpath(os.path.join(folder, path)).replace(os.sep, '/') + match[3]

    folder = os.path.dirname(BUILD['readme_name'](code))
    text = BUILD['render'](code, TEXTS[code], ENGLISH, COMMON, version, assets, community)
    return re.sub(r'(\]\(|(?:href|src|srcset)=")([^)"\s]+)([)"])', from_root, text)


class ReadmeBuild(unittest.TestCase):
    def test_files_match_their_strings(self):
        out = io.StringIO()
        with redirect_stdout(out), redirect_stderr(out):
            status = BUILD['main'](['--check'])
        self.assertEqual(status, 0, out.getvalue())
        self.assertEqual({'README.md', *(f'docs/readme/{path.name}' for path in (ROOT / 'docs/readme').iterdir())}, set(map(BUILD['readme_name'], TEXTS)))

    def test_the_first_screen_names_the_app_the_languages_and_the_downloads(self):
        for code in TEXTS:
            with self.subTest(language=code):
                text, words = page(code, PRODUCT_VERSION), {**ENGLISH, **TEXTS[code]}
                first = text[:text.index('</div>')]
                own = next(item['name'] for item in COMMON['languages'] if item['code'] == code)
                self.assertIn(f'<b>{own}</b>', first)
                self.assertEqual(len(re.findall(r'href="(?:docs/readme/)?README[^"]*\.md"', first)), len(TEXTS) - 1)
                # The languages are closed: the page begins with the application itself, what it is, the files, and how to check a file.
                self.assertTrue(first.lstrip().startswith(('<!--', '<div')) and first.index('<details>') < first.index(f'<b>{own}</b>') < first.index('</details>'))
                promise = BUILD['SENTENCE'].split(BUILD['tied'](words['intro.line']), maxsplit=1)[0].rstrip('.。।။۔')
                marks = ['</details>', '/hero-light.webp', '<h1>', promise, BUILD['SENTENCE'].split(words['intro.check'])[0], 'signs/get-android-light.svg',
                         'signs/get-windows-light.svg', 'signs/get-iphone-light.svg', '(#check-the-file)']
                self.assertEqual([first.index(mark) for mark in marks], sorted(first.index(mark) for mark in marks))
                for file in re.findall(r'releases/download/v[^/]+/([^"]+)"><picture', first):
                    self.assertIn(file, asset_names('v' + PRODUCT_VERSION))
                # Why it is free, the VPN, the proxies, is it safe, all files, and then everything else.
                parts = ['signs/wide-lock', *(f'<a id="{name}"></a>' for name in ('free-vpn', 'free-proxies', 'know', 'download', 'everything', 'experts', 'guides', 'where-it-works', 'help', 'license'))]
                self.assertEqual([text.index(part) for part in parts], sorted(text.index(part) for part in parts))
                for anchor in re.findall(r'\]\(#([a-z-]+)\)|href="#([a-z-]+)"', text):
                    self.assertIn(f'<a id="{anchor[0] or anchor[1]}"></a>', text)

    def test_nothing_technical_stands_before_the_line(self):
        for code in ('en', 'ru'):
            simple, _, rest = page(code, PRODUCT_VERSION).partition(BUILD['RULE'])
            self.assertLess(simple.index('<a id="know"></a>'), simple.index('<a id="download"></a>'))
            for word in ('API', 'MCP', 'n8n', 'Docker', 'WARP', 'DNSBL', 'VLESS', 'PAC'):
                self.assertNotIn(word, re.sub(r'<details>.*?</details>', '', simple, flags=re.S), word)
            for part in (*BUILD['EASY'], *BUILD['EXPERT']):
                self.assertIn(f'&nbsp; <b>{TEXTS[code][part + ".title"]}</b>&nbsp;·&nbsp;', rest)
            self.assertLess(rest.index(f'<b>{TEXTS[code]["comfort.title"]}</b>'), rest.index('<a id="experts"></a>'))
            self.assertLess(rest.index('<a id="experts"></a>'), rest.index(f'<b>{TEXTS[code]["ways.title"]}</b>'))

    def test_the_star_is_asked_once_after_the_functions(self):
        for code in TEXTS:
            text, words = page(code, PRODUCT_VERSION), {**ENGLISH, **TEXTS[code]}
            with self.subTest(language=code):
                self.assertEqual((text.count('☆'), text.count(BUILD['STAR'])), (words['star.give'].count('☆'), 1))
                self.assertLess(text.index('<a id="download"></a>'), text.index(BUILD['STAR']))
                # Nobody who wants to correct one phrase is sent into a file of ten thousand lines.
                self.assertNotIn('/edit/main/', text)
        for code, public in (('en', 'Everybody can see'), ('ru', 'видят все')):
            self.assertIn(public, TEXTS[code]['star.give'])
        signs = run_path(str(ROOT / 'packaging/readme/demo/signs.py'))
        self.assertEqual({name: (signs['OUT'] / name).read_text(encoding='utf-8') for name, _ in signs['files']()}, dict(signs['files']()))
        for path in signs['OUT'].glob('*.svg'):
            self.assertTrue(ElementTree.parse(path).getroot().tag.endswith('svg'), path.name)

    def test_the_table_of_networks_shows_only_what_people_reported(self):
        def show(code, rows):
            return page(code, PRODUCT_VERSION, community={'works.json': dict(updated='2027-01-04', rows=rows), 'people.json': dict(people=[])})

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

    def test_the_vpn_and_the_proxies_have_three_steps_a_picture_and_a_guide(self):
        for code in TEXTS:
            text = page(code, PRODUCT_VERSION)
            for name, following, picture, guide in (('free-vpn', 'free-proxies', 'screenshots/readme/android-film', 'connect'), ('free-proxies', 'know', '/proxies-light', 'find-free-proxies')):
                with self.subTest(language=code, part=name):
                    part = text[text.index(f'<a id="{name}"></a>'):text.index(f'<a id="{following}"></a>')]
                    self.assertEqual(re.findall(r'^([0-9])\. \S', part, re.M), ['1', '2', '3'])
                    self.assertIn(picture, part)
                    self.assertNotIn('<details>', part)
                    self.assertRegex(part, rf'[^\]]\]\({WEBSITE}start/{guide}\S*\.html\)')

    def test_the_pictures_are_real_files(self):
        for code in TEXTS:
            text = page(code, PRODUCT_VERSION)
            with self.subTest(language=code):
                pictures = re.findall(r'(?:src|srcset)="([^"]+)"', text)
                # Three scenes, each for a computer and for a phone, in the light and in the dark.
                self.assertEqual(len(re.findall(r'srcset="[^"]+-dark\.webp"', text)), 6)
                self.assertEqual(len(re.findall(r'(?:src|srcset)="[^"]+-light\.webp"', text)), 6)
                for picture in pictures:
                    if not picture.startswith((BUILD['BADGES'] + '/', BUILD['LIVE_BADGES'], AVATARS)):
                        self.assertTrue((ROOT / picture).is_file(), picture)
                self.assertEqual(sum(picture.startswith(BUILD['BADGES'] + '/') for picture in pictures), 3)
                self.assertEqual(sum(picture.startswith(BUILD['LIVE_BADGES']) for picture in pictures), 3)
                expected_page = 'servers.html' if code == 'en' else f'servers.{code}.html'
                self.assertIn(expected_page, text)
                self.assertIn('https://github.com/DavidVoitenko/proxy-workbench/tree/servers', text)
                self.assertIn(BUILD['LIVE_RAW'] + 'fresh.txt', text)
                self.assertIn(BUILD['LIVE_RAW'] + 'proxies.txt', text)

    def test_the_table_of_functions_names_a_place_for_each(self):
        self.assertEqual(set(COMMON['can']), {key.partition('.')[2] for key in ENGLISH if key.startswith('can.')} - {'title', 'computer', 'phone'})
        for name, places in COMMON['can'].items():
            self.assertTrue(places == 'later' or places and set(places.split()) <= {'computer', 'phone'}, name)
        for code in ('en', 'ru'):
            text = page(code, PRODUCT_VERSION)
            for name, places in COMMON['can'].items():
                words = TEXTS[code][f'can.{name}']
                if places == 'later':
                    self.assertNotIn(words, text)
                else:
                    self.assertIn(f"| {words} | {' | '.join('✓' if place in places.split() else '–' for place in ('computer', 'phone'))} |", text)

    def test_every_folder_of_the_top_level_is_explained(self):
        folders = {path.name for path in ROOT.iterdir() if path.is_dir() and not path.name.startswith('.') and any(path.rglob('*.*'))}
        named = {key.partition('.')[2] for key in ENGLISH if key.startswith('folders.')} - {'title'}
        self.assertLessEqual(named, folders)
        self.assertLessEqual(folders - named, {'data', 'dist', 'build', 'node_modules', 'results'})

    def test_every_function_and_every_guide_is_linked(self):
        shown = {key.partition('.')[0] for key in ENGLISH}
        self.assertLessEqual(set(BUILD['FEATURES']), shown)
        for code in ('en', 'ru'):
            text = page(code, PRODUCT_VERSION)
            for key in ENGLISH:
                if key.partition('.')[0] in BUILD['FEATURES']:
                    line = BUILD['LINK'].sub('](', TEXTS[code][key]).replace('**', '').split('](')[0]
                    self.assertIn(line.partition('{')[0], text.replace('**', ''), key)
            own = {path.name for path in (ROOT / 'docs/start').glob('*.ru.md')}
            guides = own if code == 'ru' else {name.replace('.ru.md', '.md') for name in own}
            linked = {name + '.md' for name in re.findall(rf'\({WEBSITE}start/([^)#]+)\.html', text)}
            # The short page no-key only leads to connect.
            self.assertEqual(guides - linked, {'no-key.ru.md' if code == 'ru' else 'no-key.md'})

    def test_a_page_of_the_website_is_not_opened_on_github(self):
        # GitHub shows the head of such a page as a table above its text.
        for code in TEXTS:
            text = page(code, PRODUCT_VERSION)
            for name in re.findall(r'\]\((docs/[^)#]+\.md)', text):
                self.assertFalse((ROOT / name).read_text(encoding='utf-8').startswith('---'), name)
            for name in re.findall(rf'{WEBSITE}([^)#"]+)\.html', text):
                self.assertTrue(list((ROOT / 'docs').rglob(f'{name.removeprefix("start/")}.md')) + list((ROOT / 'docs').rglob(f'{name}.html')), f'{code} {name}')

    def test_a_link_to_an_english_page_says_so(self):
        for code in TEXTS:
            text = page(code, PRODUCT_VERSION)
            for target, mark in re.findall(r'\]\((docs/[^)#]+\.md)[^)]*\)(<sup>EN</sup>)?', text):
                own = code == 'en' or f'.{code}.' in target or any(choice.get(code, '').startswith(target) for choice in COMMON['links'].values())
                self.assertEqual(bool(mark), not own, f'{code} {target}')
            self.assertEqual({**ENGLISH, **TEXTS[code]}['guides.english'] in text, '<sup>EN</sup>' in text)

    def test_a_translation_knows_the_english_it_was_made_from(self):
        english, sources = {'a': 'One', 'b': 'Two'}, {'de': {'a': BUILD['fingerprint']('One'), 'b': BUILD['fingerprint']('Old')}}
        self.assertEqual(BUILD['outdated']({'en': english, 'ru': {'a': 'Один'}, 'de': {'a': 'Eins', 'b': 'Zwei'}}, sources), {'de': ['b']})

    def test_bold_words_of_a_language_without_spaces_are_html(self):
        cases = (
            ('ja', '**無料（VPN）。**続き', '<b>無料（VPN）。</b>続き'),
            ('zh-CN', '**免费（VPN）。**继续', '<b>免费（VPN）。</b>继续'),
            ('ko', '**Mac(Apple 칩)**은 선택', '<b>Mac(Apple 칩)</b>은 선택'),
            ('fa', '**واژه (VPN)**\u200cها', '<b>واژه (VPN)</b>\u200cها'),
            ('ar', '**اتصال (VPN)**وفتح', '<b>اتصال (VPN)</b>وفتح'),
            ('hi', '**कनेक्ट।**आगे', '<b>कनेक्ट।</b>आगे'),
        )
        for code, source, expected in cases:
            with self.subTest(language=code):
                text = BUILD['render'](code, {'intro.vpn': source}, ENGLISH, COMMON)
                self.assertIn(expected, text)

    def test_every_common_language_has_its_source_and_readme(self):
        codes = [item['code'] for item in COMMON['languages']]
        self.assertEqual(set(codes), set(TEXTS))
        for code in codes:
            with self.subTest(language=code):
                self.assertTrue((ROOT / 'packaging/readme' / f'{code}.yml').is_file())
                self.assertTrue((ROOT / BUILD['readme_name'](code)).is_file())

    def test_rtl_readmes_use_one_rtl_block_and_keep_code_ltr(self):
        front = json.loads((ROOT / BUILD['SITE']).read_text(encoding='utf-8'))
        rtl_codes = [item['code'] for item in COMMON['languages'] if item.get('dir') == 'rtl']
        self.assertTrue({'fa', 'ar'} <= set(rtl_codes))
        for code in rtl_codes:
            with self.subTest(language=code):
                text = (ROOT / BUILD['readme_name'](code)).read_text(encoding='utf-8')
                self.assertEqual(text.count('<div dir="rtl">'), 1)
                self.assertIn('<div dir="rtl">\n\n<div align="center">', text)
                self.assertTrue(text.endswith('\n\n</div>\n'))
                self.assertIn('<div align="center">', text)
                self.assertIn('<p align="center">', text)
                # Commands, code blocks and the mermaid drawing stay LTR with blank lines around Markdown.
                def is_ltr(marker, start=0):
                    before = text[:text.index(marker, start)]
                    return before.rfind('<div dir="ltr">\n\n') > before.rfind('\n\n</div>')

                for marker in ("(Get-FileHash -Algorithm SHA256 -LiteralPath 'FILE').Hash", '```sh', '```mermaid'):
                    self.assertTrue(is_ltr(marker), f'{code}: {marker} is not wrapped in <div dir="ltr">')
                # The table of files has words in both columns, so it begins on the right like every other table of the page.
                self.assertFalse(is_ltr('windows-x64-setup.exe', text.index('<a id="download"></a>')), code)
                # Every **...** from own strings is converted to HTML <b>...</b>.
                self.assertNotRegex(text, r'\*\*[^*]+\*\*')
                # Missing docs/start pages lead to English with <sup>EN</sup> in both README and front.json.
                if not (ROOT / f'docs/start/connect.{code}.md').is_file():
                    self.assertIn('start/connect.html)<sup>EN</sup>', text)
                    self.assertIn('start/connect.html)<sup>EN</sup>', front['texts'][code]['guides.open'])

    @unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
    def test_tables_fit_the_page_of_a_phone(self):
        from playwright.sync_api import sync_playwright

        chrome = self.enterContext(sync_playwright()).chromium.launch(channel='chrome', headless=True)
        self.addCleanup(chrome.close)
        window = chrome.new_page(viewport={'width': 390, 'height': 800})
        sources = json.loads((ROOT / 'packaging/readme/translated.json').read_text(encoding='utf-8'))
        old = BUILD['outdated'](TEXTS, sources)
        for code, gaps in BUILD['missing'](TEXTS).items():
            if gaps or old.get(code):
                continue        # A page with words of two languages says nothing about its width.
            tables = re.findall(r'(?:^\|.*\n)+', page(code, PRODUCT_VERSION), re.M)
            html = ''
            for table in tables:
                rows = [re.sub(r'\*\*(.+?)\*\*', r'<b>\1</b>', re.sub(r'\[([^\]]+)\]\([^)]+\)', r'\1', row)).strip('| ').split(' | ')
                        for row in table.strip().split('\n') if not re.match(r'\| :?--', row)]
                html += '<table>' + ''.join('<tr>' + ''.join(f'<td>{cell}</td>' for cell in row) + '</tr>' for row in rows) + '</table>'
            # The measures of GitHub on a phone 390 px wide.
            window.set_content('<style>body{margin:0;width:324px;font:16px/1.5 -apple-system,"Segoe UI","Noto Sans",Helvetica,Arial,sans-serif}'
                               'table{display:block;width:max-content;max-width:100%;overflow:auto;border-collapse:collapse}'
                               'td{padding:6px 13px;border:1px solid}sub{font-size:75%}img{max-width:100%}</style>' + html)
            wide = window.evaluate('[...document.querySelectorAll("table")].map(table => table.scrollWidth - table.clientWidth)')
            self.assertEqual([extra for extra in wide if extra > 0], [], code)

    def test_a_page_in_the_same_language_is_preferred(self):
        self.assertEqual(BUILD['translated']('docs/privacy.md#x', 'ru'), 'docs/privacy.ru.md#x')
        self.assertEqual(BUILD['translated']('docs/privacy.md', 'pl'), 'docs/privacy.md')
        self.assertEqual(BUILD['translated']('https://example.org/a.md', 'ru'), 'https://example.org/a.md')

    def test_a_file_outside_the_release_is_refused(self):
        name = f'proxy-workbench-{PRODUCT_VERSION}-macos-arm64.dmg'
        with self.assertRaisesRegex(ValueError, f'has no file {re.escape(name)}'):
            page('en', PRODUCT_VERSION, asset_names(f'v{PRODUCT_VERSION}') - {name})

    def test_translation_mistakes_are_named_and_a_missing_string_stays_english(self):
        own = {'download.title': 'Laden', 'privacy.others': '[Mehr](@privat)', 'limits.title': ' ', 'extra': 'x'}
        found = '\n'.join(BUILD['problems']('de', own, ENGLISH, COMMON['links']))
        for line in ('download.title: other placeholders', 'privacy.others: other placeholders or links',
                     'privacy.others: no link @privat', 'limits.title: empty', 'extra: not in en.yml'):
            self.assertIn(line, found)
        self.assertIn('limits.title', BUILD['missing']({'en': ENGLISH, 'de': {}})['de'])
        text = BUILD['render']('de', {}, ENGLISH, COMMON)
        self.assertIn(ENGLISH['limits.title'], text)
        self.assertIn('/manual.en.html)<sup>EN</sup>', text)

    def test_the_name_of_a_novelty_is_found_in_every_script(self):
        rest = 'Press once. **Twice** does nothing.'
        for start in ('**[Pause](start/connect.html#pause).**', '\u200f<b>[Pause](start/connect.html#pause).</b>',
                      '<b>[Pause](start/connect.html#pause)</b>。'):
            self.assertEqual(BUILD['news'](f'{start} {rest}'), ['Pause', 'start/connect.html#pause', rest, False], start)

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
                              ('ru', r'100 ?%|любые сайты|(?<!без )гарант|анонимн(?!ость)|госуслуг|рубл')):
            for key, text in TEXTS[code].items():
                self.assertNotRegex(text.lower(), pattern, key)

    def test_the_headline_keeps_a_short_word_with_the_next_one(self):
        self.assertEqual(BUILD['tied']('Free VPN and free proxies. One app finds them and checks them.'),
                         'Free VPN and\u00a0free proxies. One app finds them and checks them.')
        self.assertIn('<h1>Free VPN and\u00a0free proxies</h1>', page('en', PRODUCT_VERSION))

    def test_badges_have_letters_that_the_service_can_draw(self):
        for code in TEXTS:
            for label in re.findall(r'shields\.io/[^"]*?label=([^&"]+)', page(code, PRODUCT_VERSION)):
                self.assertNotRegex(unquote(label), r'[\u0590-\u109f]', code)       # Arabic, Indic and Burmese letters come out torn apart

    def test_repository_card_fits_github_limits(self):
        card = BUILD['load']('repository.yml')
        self.assertLessEqual(len(card['description']), 350)
        self.assertLessEqual(len(card['topics']), 20)
        self.assertEqual(len(card['topics']), len(set(card['topics'])))
        for topic in card['topics']:
            self.assertRegex(topic, r'^[a-z0-9][a-z0-9-]{0,49}$')


if __name__ == '__main__':
    unittest.main()
