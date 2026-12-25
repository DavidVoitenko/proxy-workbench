"""The website in docs/: one layout for every language, honest downloads, no outside resources.

The checks read the sources. To check the finished pages as well, build docs/ with Jekyll
and name the folder with the result: PROXY_WORKBENCH_SITE=/path/to/_site
"""
import hashlib
from html.parser import HTMLParser
import json
import os
from pathlib import Path
import re
import unittest
from urllib.parse import unquote, urljoin, urlsplit

from proxy_workbench.base.branding import PRODUCT_VERSION
from proxy_workbench.cli.parser import parser as cli_parser
from proxy_workbench.delivery.release_provenance import asset_names
from proxy_workbench.workspace.yaml import loads_own_texts, loads_yaml


ROOT = Path(__file__).resolve().parents[2]
DOCS = ROOT / 'docs'
TEXTS = DOCS / '_data' / 'site'
#: The folders of docs/ are for GitHub. On the site a page keeps its address without a folder, only start/ is one.
SOURCES = {(f'start/{path.name}' if path.parent.name == 'start' else path.name): path
           for path in DOCS.rglob('*') if path.suffix in ('.md', '.html') and path.parent.name not in ('readme', 'contributing', '_layouts', '_includes')}
PAGES = {'index': 'home', 'open': 'open', 'proxies': 'proxies', 'features': 'features',
         'download': 'download', 'guides': 'guides', 'try': 'try'}
# Fields that name a page, a section or a picture. They are the same in every language.
FIXED = {'id', 'path', 'also', 'shot', 'update_path', 'update_anchor'}
OUTSIDE = re.compile(r'''(?:src|srcset|action)=["']\s*(?:https?:)?//|@import|url\((?!#|%23)|'''
                     r'''<link[^>]+rel=["'](?:stylesheet|preload|preconnect)[^>]+href=["']\s*(?:https?:)?//''', re.I)
TYPES = {'.html': 'text/html; charset=utf-8', '.css': 'text/css', '.js': 'text/javascript', '.png': 'image/png',
         '.webp': 'image/webp'}


def load(path):
    return loads_own_texts(path.read_bytes())


def shape(value, name=''):
    """The keys, list lengths and fixed fields of a text file, without the texts."""
    if isinstance(value, dict):
        return {key: shape(item, key) for key, item in value.items()}
    if isinstance(value, list):
        return [shape(item) for item in value]
    return value if name in FIXED else type(value).__name__


def texts(value, trail=''):
    if isinstance(value, dict):
        for key, item in value.items():
            yield from texts(item, f'{trail}.{key}'.lstrip('.'))
    elif isinstance(value, list):
        for number, item in enumerate(value):
            yield from texts(item, f'{trail}[{number}]')
    else:
        yield trail, value


def front_matter(path):
    return load_text(path.read_text(encoding='utf-8').split('---\n')[1])


def load_text(text):
    # The parser reads block lists only, the stubs of the demo use the short form.
    rows = [line for line in text.splitlines() if '[' not in line]
    return loads_yaml('\n'.join(rows) + '\n')


def target_exists(path, lang):
    names = [f'{path}.{lang}.md', f'{path}.{lang}.html', f'{path}.en.md', f'{path}.md', f'{path}.html']
    return any(name in SOURCES for name in names)


class SiteSources(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.config = load(DOCS / '_config.yml')
        cls.languages = {path.stem: load(path) for path in sorted(TEXTS.glob('*.yml'))}

    def test_every_include_is_one_that_jekyll_can_read(self):
        """GitHub Pages refuses the whole site for one `id=pair[0]`, and nobody hears of it: the old pages simply stay."""
        value = r'''(?:"(?:[^"\\]|\\.)*"|'(?:[^'\\]|\\.)*'|[\w.-]+)'''
        tag = re.compile(rf'\{{%-?\s*include(?:_cached)?\s+[\w./-]+(?:\s+[\w-]+\s*=\s*{value})*\s*-?%\}}')
        for path in sorted([*DOCS.rglob('*.html'), *DOCS.rglob('*.md')]):
            for found in re.findall(r'\{%-?\s*include(?:_cached)?\s.*?%\}', path.read_text(encoding='utf-8')):
                self.assertIsNotNone(tag.fullmatch(found), f'{path.name}: {found}')

    def test_every_language_has_the_same_texts(self):
        english = shape(self.languages['en'])
        known = {item['code'] for item in self.config['languages']}
        for code, data in self.languages.items():
            with self.subTest(code=code):
                self.assertIn(code, known)
                # A name may live in another file per language, the rest must match.
                self.assertEqual(shape(data), english)
                for trail, text in texts(data):
                    self.assertTrue(isinstance(text, str) and text.strip(), trail)
                    self.assertLessEqual(set(re.findall(r'\{\w+\}', text)), {'{version}', '{sources}', '{n}', '{file}', '{system}'}, trail)

    def test_every_common_language_has_site_data_pages_and_readme(self):
        common = load(ROOT / 'packaging' / 'readme' / 'common.yml')
        self.assertEqual(self.config['languages'], common['languages'])
        servers = load(DOCS / '_data' / 'servers.yml')
        for item in common['languages']:
            code = item['code']
            with self.subTest(code=code):
                self.assertIn(code, self.languages)
                self.assertIn(code, servers)
                for page in (*PAGES, 'servers'):
                    name = f'{page}.html' if code == 'en' else f'{page}.{code}.html'
                    self.assertIn(name, SOURCES)
                readme = ROOT / ('README.md' if code == 'en' else f'docs/readme/README.{code}.md')
                self.assertTrue(readme.is_file(), readme)

    def test_rtl_direction_ltr_code_and_plural_rules(self):
        setup = (DOCS / '_includes/setup.html').read_text(encoding='utf-8')
        base = (DOCS / '_layouts/base.html').read_text(encoding='utf-8')
        site_css = (DOCS / 'site.css').read_text(encoding='utf-8')
        servers_css = (DOCS / 'servers.css').read_text(encoding='utf-8')
        servers_js = (DOCS / 'servers.js').read_text(encoding='utf-8')
        guide_list = (DOCS / '_includes/guide-list.html').read_text(encoding='utf-8')
        self.assertIn('assign lang_dir = "ltr"', setup)
        self.assertIn('<html lang="{{ lang }}" dir="{{ lang_dir }}">', base)
        self.assertIn('direction: ltr', site_css)
        for selector in ('#world-map', '.live-map-frame', '.live-chart-svg'):
            self.assertIn(selector, servers_css)
        self.assertIn('direction: ltr', servers_css)
        self.assertIn('Intl.PluralRules', servers_js)
        self.assertIn('Intl.DateTimeFormat', servers_js)
        self.assertNotIn("lang === 'ru' || lang === 'uk'", servers_js)
        self.assertIn('en-mark', guide_list)
        self.assertIn('EN</sup>', guide_list)

    def test_every_language_has_every_page(self):
        for code in self.languages:
            for page, key in PAGES.items():
                name = f'{page}.html' if code == 'en' else f'{page}.{code}.html'
                with self.subTest(page=name):
                    fields = front_matter(SOURCES[name])
                    self.assertEqual((fields['lang'], fields['key']), (code, key))
                    self.assertTrue((DOCS / '_layouts' / f'{fields["layout"]}.html').is_file())

    def test_a_translated_guide_stays_in_its_language(self):
        """A link goes to the English page only for a section that the translation may lack, or to switch the language."""
        switch = {'english', 'in english', 'английский', 'अंग्रेज़ी', 'по-английски', 'английской версии'}
        for path in DOCS.rglob('*.md'):
            name = re.fullmatch(r'(.+)\.([a-z]{2}(?:-[A-Z]{2})?)\.md', path.name)
            if not name or path.parent.name in ('readme', 'contributing'):
                continue
            text, code = path.read_text(encoding='utf-8'), name[2]
            with self.subTest(page=path.name):
                for page in re.findall(r'(?:github\.io/proxy-workbench|proxyworkbench\.com)/([\w-]+)\.html', text):
                    self.assertFalse((DOCS / 'pages' / f'{page}.{code}.html').is_file(), f'{page}.html')
                for title, link in re.findall(r'\[([^\]]+)\]\(([^)#:]+)\.md\)', text):
                    own = path.parent / f'{link}.{code}.md'
                    self.assertFalse(own.is_file() and title.casefold() not in switch, f'{title}: {link}.md')
                if path.parent.name == 'start' and (english := path.with_name(name[1] + '.md')).is_file():
                    for key in ('entrance', 'order'):       # The list of guides finds a translation by these two.
                        line = re.compile(rf'(?m)^{key}: .*$')
                        self.assertEqual(line.findall(text), line.findall(english.read_text(encoding='utf-8')), key)

    def test_titles_and_descriptions_fit_a_search_result(self):
        seen = set()
        for code, data in self.languages.items():
            for key in PAGES.values():
                with self.subTest(code=code, page=key):
                    title, about = (data[key][field].replace('{version}', PRODUCT_VERSION) for field in ('title', 'description'))
                    self.assertIn('Proxy Workbench', title)
                    self.assertLessEqual(len(title), 85)
                    self.assertTrue(20 <= len(about) <= 175, len(about))
                    seen.update({(code, title), (code, about)})
        self.assertEqual(len(seen), 2 * len(PAGES) * len(self.languages))

    def test_the_two_parts_have_one_name_each(self):
        for code, data in self.languages.items():
            with self.subTest(code=code):
                self.assertEqual(set(data['jobs']), {'open', 'proxies'})
        for name in ('_layouts/home.html', '_includes/header.html', '_includes/guides-index.html', '_layouts/features.html'):
            text = (DOCS / name).read_text(encoding='utf-8')
            self.assertIn('t.jobs.open', text, name)
            self.assertIn('t.jobs.proxies', text, name)

    def test_the_command_of_the_proxies_page_needs_no_other_file(self):
        page = (DOCS / '_layouts/proxies.html').read_text(encoding='utf-8')
        command = re.search(r'proxy-workbench (run [^<]+)</code>', page)[1].split()
        self.assertNotIn('--config', command)
        args = cli_parser().parse_args(command)
        self.assertEqual((args.url, args.want, args.check_as_collected, args.cancel_on_goal),
                         ('https://example.com/', 5, True, True))

    def test_links_out_of_the_docs_lead_to_github(self):
        layout = (DOCS / '_layouts/doc.html').read_text(encoding='utf-8')
        self.assertIn('''{%- assign body = content | replace: 'href="../../', root | replace: 'href="../', docs | replace: ''', layout)
        self.assertEqual(re.findall(r'\{\{ content', layout), [])

    def test_named_pages_exist(self):
        for code, data in self.languages.items():
            for trail, text in texts(data):
                field = trail.rsplit('.', 1)[-1]
                if field in {'path', 'also', 'setup_path', 'update_path', 'android_path'} and text != 'ask':
                    self.assertTrue(target_exists(text, code), f'{code} {trail}: {text}')
                if field == 'shot':
                    for ending in ('.webp', '.ru.webp'):
                        self.assertTrue((DOCS / f'assets/screenshots/{text}{ending}').is_file(), text)

    def test_the_copy_before_an_update_is_the_complete_one(self):
        download = self.languages['en']['download']
        self.assertEqual(f"docs/program/{download['update_path']}.md#{download['update_anchor']}",
                         load(ROOT / 'packaging' / 'readme' / 'common.yml')['links']['backup']['default'])

    def test_version_and_sources_come_from_the_product(self):
        release = self.config['release']
        self.assertEqual(release['version'], PRODUCT_VERSION)
        catalog = json.loads((ROOT / 'proxy_workbench/source-catalog.json').read_text(encoding='utf-8'))
        self.assertEqual(release['sources'], sum(item['enabled_by_default'] for item in catalog['sources']))
        shared = ROOT / 'packaging/readme/common.yml'
        if shared.is_file():
            self.assertEqual(self.config['languages'], load(shared)['languages'])

    def test_nothing_is_loaded_from_another_site(self):
        # demo.html and demo.css have their own check in test_offline_demo.py.
        files = [*(path for path in [*DOCS.glob('*.html'), *DOCS.glob('pages/*.html')] if path.name != 'demo.html'), *(DOCS / '_layouts').glob('*.html'), *(DOCS / '_includes').glob('*.html'),
                 DOCS / 'site.css', DOCS / 'development/roadmap.css']
        for path in files:
            with self.subTest(path=path.name):
                self.assertNotRegex(path.read_text(encoding='utf-8'), OUTSIDE)

    def test_old_sections_of_the_home_page_stay(self):
        home = (DOCS / '_layouts/home.html').read_text(encoding='utf-8')
        for anchor in ('install', 'api', 'workflow', 'workspace', 'documentation'):
            self.assertEqual(home.count(f'id="{anchor}"'), 1, anchor)
        for anchor in ('vpn', 'proxies', 'choice', 'functions', 'limits'):       # The README and older pages lead to them.
            self.assertEqual(home.count(f'id="{anchor}"'), 1, anchor)
        self.assertIn('== "iphone" %} id="phones"', home)

    def test_download_page_warns_first_and_names_real_files(self):
        page = (DOCS / '_layouts/download.html').read_text(encoding='utf-8')
        before = page[:page.index('{{ files }}')]
        self.assertIn('p.notice', before)
        self.assertIn('href="#check"', before)
        self.assertIn('id="check"', page)
        for command in ("(Get-FileHash -Algorithm SHA256 -LiteralPath 'FILE').Hash", "shasum -a 256 'FILE'",
                        "sha256sum 'FILE'"):
            self.assertIn(command, page)
        published = asset_names(f'v{PRODUCT_VERSION}') | {'SHA256SUMS'}
        names = re.findall(r'\{\{ files \}\}([^"]+)"', page)
        self.assertGreater(len(names), 8)
        for name in names:
            with self.subTest(name=name):
                self.assertIn(name.replace('{{ version }}', PRODUCT_VERSION), published)

    def test_checksums_belong_to_the_published_files(self):
        """A new version makes the old list invisible, a list of the current version is complete."""
        rows = [line.split('  ') for line in self.config['release']['checksums']]
        for digest, name in rows:
            self.assertRegex(digest, '^[0-9a-f]{64}$', name)
        names = {name for _, name in rows}
        self.assertEqual((len(names), len({digest for digest, _ in rows})), (len(rows), len(rows)))
        page = (DOCS / '_layouts/download.html').read_text(encoding='utf-8')
        self.assertIn('site.release.checksums[0] contains stamp', page)
        if f'-{PRODUCT_VERSION}-' not in rows[0][1]:
            self.skipTest(f'the checksums of {PRODUCT_VERSION} are not in docs/_config.yml yet')
        self.assertLessEqual(names, asset_names(f'v{PRODUCT_VERSION}'))
        linked = {name.replace('{{ version }}', PRODUCT_VERSION) for name in re.findall(r'\{\{ files \}\}([^"]+)"', page)}
        self.assertLessEqual({name for name in linked if not name.endswith(('.sha256', 'SHA256SUMS'))}, names)

    def test_an_old_phone_hears_at_once_that_the_app_does_not_fit(self):
        page = (DOCS / '_layouts/download.html').read_text(encoding='utf-8')
        oldest = int(re.search(r'minSdkVersion="(\d+)"', (ROOT / 'native/android-vpn/AndroidManifest.xml').read_text(encoding='utf-8'))[1])
        self.assertEqual(oldest, 29)                    # Android 10
        self.assertIn('version < 10', page)
        for code, words in self.languages.items():
            with self.subTest(code):
                android = words['download']['android']
                self.assertEqual(android['old'].count('{version}'), 1)
                self.assertIn('10', android['old'])
                self.assertTrue(android['old_link'] and android['trouble'])
                suffix = '' if code == 'en' else f'.{code}'
                guide = (DOCS / f'start/phone-android{suffix}.md').read_text(encoding='utf-8')
                self.assertEqual(guide.count('<a id="does-not-install"></a>'), 1)
                self.assertEqual(guide.count('](#does-not-install)'), 1)
                self.assertIn('Auto Blocker', guide)

    def test_download_texts_say_what_a_checksum_proves(self):
        markers = {'en': ('no publisher signature', 'SHA-256', 'release page of this project', '64',
                          'Do not open the file', 'missing or differs', 'does not verify the publisher'),
                   'ru': ('без подписи издателя', 'SHA-256', 'на странице выпуска этого проекта', '64',
                          'Не открывайте файл', 'суммы нет или она отличается', 'Издателя оно не подтверждает')}
        for code, wanted in markers.items():
            text = ' '.join(value for _, value in texts(self.languages[code]['download']))
            for marker in wanted:
                self.assertIn(marker, text)

    def test_roadmap_keeps_its_address_and_scripts(self):
        page = (DOCS / 'development/roadmap.html').read_text(encoding='utf-8')
        self.assertIn('layout: base', page)
        for part in ('id="items"', 'id="search"', 'id="rows"', '"development/roadmap-data.js"', '"development/roadmap.js"'):
            self.assertIn(part, page)

    def test_the_front_page_tells_the_story_of_the_readme_in_its_order(self):
        front = json.loads((DOCS / '_data/front.json').read_text(encoding='utf-8'))
        self.assertEqual(set(front['texts']), set(self.languages))
        english = front['texts']['en']
        for code, own in front['texts'].items():
            self.assertEqual(set(own), set(english), code)
            self.assertEqual(set(front['names'][code]), {key for part in front['parts'] for key in part['lines']}, code)
            for key, text in own.items():
                self.assertNotRegex(text, r'\]\(@|\]\(docs/|\.md[)#]|\{\w+\}', f'{code} {key}')
        home = (DOCS / '_layouts/home.html').read_text(encoding='utf-8')
        # The button, whose servers these are, the VPN, the public lists, the proxies, who sees what, every function, the files, the guides.
        order = [home.index(part) for part in ('intro.line', 'class="orb"', 'intro.free', 'id="vpn"', 'intro.what', 'id="proxies"', 'id="choice"',
                                               'id="limits"', 'id="functions"', 'id="install"', 'id="documentation"')]
        self.assertEqual(order, sorted(order))
        for name in ('home', 'features'):
            self.assertIn('front.parts', (DOCS / f'_layouts/{name}.html').read_text(encoding='utf-8'), name)

    def test_live_servers_page_and_texts(self):
        data = load(DOCS / '_data' / 'servers.yml')
        self.assertEqual(set(data), {path.stem for path in (DOCS / '_data' / 'site').glob('*.yml')})
        for code in data:
            self.assertEqual(shape(data['en']), shape(data[code]), code)
        for code, own in data.items():
            with self.subTest(code=code):
                self.assertIn('Proxy Workbench', own['title'])
                self.assertLessEqual(len(own['title']), 85)
                self.assertTrue(20 <= len(own['description']) <= 175, len(own['description']))
                for trail, value in texts(own):
                    self.assertTrue(isinstance(value, str) and value.strip(), trail)
                    self.assertNotIn('!', value, trail)
                    self.assertNotIn('—', value, trail)
        for name, expected_lang in (('servers.html', 'en'), *((f'servers.{code}.html', code) for code in data if code != 'en')):
            fields = front_matter(DOCS / 'pages' / name)
            self.assertEqual((fields['layout'], fields['lang'], fields['key']), ('servers', expected_lang, 'servers'))
            self.assertEqual(fields['styles'], ['servers.css'])
            self.assertEqual(fields['scripts'], ['servers.js'])
        for rel in ('_layouts/servers.html', 'servers.css', 'servers.js'):
            self.assertTrue((DOCS / rel).is_file(), rel)
        self.assertNotRegex((DOCS / 'servers.css').read_text(encoding='utf-8'), OUTSIDE)
        self.assertIn('path="servers"', (DOCS / '_includes' / 'header.html').read_text(encoding='utf-8'))
        readme_index = (DOCS / 'README.md').read_text(encoding='utf-8')
        self.assertIn('servers.html', readme_index)
        self.assertIn('servers.ru.html', readme_index)
        self.assertEqual(data['en']['history_heading'], 'How the list changes')
        self.assertEqual(data['ru']['history_heading'], 'Как меняется список')
        self.assertEqual(data['ru']['works_heading'], 'Где это работает у людей')
        layout = (DOCS / '_layouts' / 'servers.html').read_text(encoding='utf-8')
        for marker in ('id="history-section"', 'id="history-sr-table"', 'id="works-section"',
                       'data-works-url=', 'issues/new?template=where-it-works.yml', 'history.json'):
            self.assertIn(marker, layout, marker)
        works_doc = json.loads((DOCS / 'works.json').read_text(encoding='utf-8'))
        self.assertIn('updated', works_doc)
        self.assertIsInstance(works_doc['rows'], list)
        privacy_en = (DOCS / 'privacy.md').read_text(encoding='utf-8')
        privacy_ru = (DOCS / 'privacy.ru.md').read_text(encoding='utf-8')
        self.assertIn('history.json', privacy_en)
        self.assertIn('counts nobody', privacy_en)
        self.assertIn('history.json', privacy_ru)
        self.assertIn('никого не считает', privacy_ru)

    def test_who_sees_texts_are_complete_and_clean(self):
        en_ws = self.languages['en']['who_sees']
        ru_ws = self.languages['ru']['who_sees']
        self.assertEqual(shape(ru_ws), shape(en_ws))
        for code, ws in (('en', en_ws), ('ru', ru_ws)):
            with self.subTest(code=code):
                for trail, value in texts(ws):
                    self.assertTrue(isinstance(value, str) and value.strip(), trail)
                    self.assertNotIn('!', value, trail)
                    self.assertNotIn('—', value, trail)
                joined = ' '.join(value.lower() for _, value in texts(ws))
                if code == 'en':
                    self.assertNotRegex(joined, r'\block\b')
                else:
                    self.assertNotRegex(joined, r'\b(?:замок|замк)')
        self.assertIn('first knows your address and not the sites', en_ws['cases']['double']['summary'])
        self.assertIn('second knows the sites and not your address', en_ws['cases']['double']['summary'])
        self.assertIn('VPN', en_ws['cases']['double']['summary'])
        self.assertIn('hides nothing from your internet provider', en_ws['cases']['noserver']['summary'])
        self.assertIn('sign in', en_ws['footnote'])
        self.assertIn('free proxy without encryption', en_ws['footnote'])
        self.assertIn('первый знает ваш адрес, но не сайты', ru_ws['cases']['double']['summary'])
        self.assertIn('второй знает сайты, но не ваш адрес', ru_ws['cases']['double']['summary'])
        self.assertIn('VPN', ru_ws['cases']['double']['summary'])
        self.assertIn('От провайдера он ничего не скрывает', ru_ws['cases']['noserver']['summary'])
        self.assertIn('вошли в аккаунт', ru_ws['footnote'])
        self.assertIn('бесплатный прокси без шифрования', ru_ws['footnote'])
        inc = (DOCS / '_includes/who-sees.html').read_text(encoding='utf-8')
        self.assertIn('site.data.site.en.who_sees', inc)

    def test_who_sees_facts_and_structure(self):
        inc = (DOCS / '_includes/who-sees.html').read_text(encoding='utf-8')
        self.assertNotRegex(inc, OUTSIDE)
        self.assertNotIn('<img', inc)
        found = re.search(r'assign ws_specs = "([^"]+)"', inc)
        self.assertIsNotNone(found)
        specs = {}
        for row in found[1].split(';'):
            cid, p_bits, mode, s1_bits, s2_bits, site_bits = row.split('|')
            specs[cid] = (p_bits, mode, s1_bits, s2_bits, site_bits)
        expected = {
            'direct':   ('1,1,0,1', 'none',   '0,0,0,0', '0,0,0,0', '1,1,1,1'),
            'free':     ('1,0,0,0', 'single', '1,1,0,1', '0,0,0,0', '0,1,1,1'),
            'own':      ('1,0,0,0', 'single', '1,1,0,1', '0,0,0,0', '0,1,1,1'),
            'double':   ('1,0,0,0', 'double', '1,0,0,0', '0,1,0,1', '0,1,1,1'),
            'noserver': ('1,1,0,1', 'none',   '0,0,0,0', '0,0,0,0', '1,1,1,1'),
        }
        self.assertEqual(specs, expected)
        for marker in ('role="tablist"', 'role="tab"', 'role="tabpanel"', 'aria-live="polite"',
                       'class="ws-fallback"', '<table class="ws-table">', '<caption>', 'ws-lamp'):
            self.assertIn(marker, inc, marker)
        site_css = (DOCS / 'site.css').read_text(encoding='utf-8')
        for marker in ('.ws-fallback', 'html:not(.js) .ws-interactive', 'html.js .ws-fallback',
                       '[dir="rtl"] .ws-svg', '@media (prefers-reduced-motion: reduce)'):
            self.assertIn(marker, site_css, marker)
        for md in ('docs/start/is-it-safe.md', 'docs/start/is-it-safe.ru.md'):
            self.assertIn('<!-- who-sees -->', (ROOT / md).read_text(encoding='utf-8'), md)
        self.assertIn("include who-sees.html", (DOCS / '_layouts/doc.html').read_text(encoding='utf-8'))
        self.assertIn("include who-sees.html", (DOCS / '_layouts/features.html').read_text(encoding='utf-8'))


class Page(HTMLParser):
    def __init__(self, text):
        super().__init__()
        self.links, self.ids, self.alternates, self.meta, self.title, self.lang, self.dir = [], set(), {}, {}, '', '', ''
        self.headings = 0
        self._title = False
        self.feed(text)

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if attrs.get('id'):
            self.ids.add(attrs['id'])
        if tag == 'a' and attrs.get('name'):
            self.ids.add(attrs['name'])
        if tag == 'html':
            self.lang = attrs.get('lang')
            self.dir = attrs.get('dir')
        elif tag == 'title':
            self._title = True
        elif tag == 'h1':
            self.headings += 1
        elif tag == 'meta':
            self.meta[attrs.get('name') or attrs.get('property')] = attrs.get('content')
        elif tag == 'link' and attrs.get('hreflang'):
            self.alternates[attrs['hreflang']] = attrs['href']
        if tag in {'a', 'img', 'script', 'source'} or tag == 'link' and attrs.get('rel') in {'stylesheet', 'canonical'}:
            self.links.extend(attrs[key] for key in ('href', 'src', 'srcset') if attrs.get(key))

    def handle_data(self, data):
        if self._title:
            self.title += data

    def handle_endtag(self, tag):
        if tag == 'title':
            self._title = False


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_SITE'), 'needs a built site')
class BuiltSite(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folder = Path(os.environ['PROXY_WORKBENCH_SITE'])
        config = load(DOCS / '_config.yml')
        cls.root = config['url'] + config['baseurl'] + '/'
        cls.pages = {path.relative_to(cls.folder).as_posix(): Page(path.read_text(encoding='utf-8'))
                     for path in cls.folder.rglob('*.html')}
        codes = [path.stem for path in TEXTS.glob('*.yml')]
        cls.directions = {item['code']: item.get('dir', 'ltr') for item in config['languages']}
        # Until the checksums of this version are copied into _config.yml, the page can only show the steps by hand.
        cls.sums = f'-{PRODUCT_VERSION}-' in config['release']['checksums'][0]
        cls.own = [f'{page}.html' if code == 'en' else f'{page}.{code}.html' for code in codes for page in PAGES]
        cls.servers = [f'servers.html' if code == 'en' else f'servers.{code}.html' for code in codes]

    def local(self, page, link):
        """The file and the anchor a link of `page` leads to, or None for another site."""
        address = urljoin(self.root + page, link)
        if not address.startswith(self.root):
            return None
        parts = urlsplit(address)
        name = unquote(parts.path.removeprefix(urlsplit(self.root).path)) or 'index.html'
        return name, unquote(parts.fragment)

    def test_links_of_the_site_pages_lead_somewhere(self):
        guides = [name for name in self.pages if name.startswith('start/')]
        broken = []
        for name in [*self.own, 'roadmap.html', *guides]:
            for link in self.pages[name].links:
                found = self.local(name, link)
                if found is None or link.startswith('data:'):
                    continue
                target, anchor = found
                if not (self.folder / target).is_file():
                    broken.append(f'{name}: {link}')
                elif anchor and target.endswith('.html') and anchor not in self.pages[target].ids:
                    broken.append(f'{name}: no section {link}')
        self.assertEqual(broken, [])

    def test_no_page_leads_out_of_the_site_by_a_relative_link(self):
        for path in self.folder.glob('*.html'):
            self.assertNotIn('href="../', path.read_text(encoding='utf-8'), path.name)

    def test_every_page_has_its_own_header_title_and_language(self):
        for name, page in self.pages.items():
            if name == 'demo.html':
                continue
            with self.subTest(page=name):
                self.assertTrue(page.title.strip())
                self.assertTrue(page.meta.get('description'))
                self.assertRegex(page.meta['og:url'], '^' + re.escape(self.root))
                self.assertIn('main', page.ids)
                self.assertEqual(page.lang, 'ru' if name.endswith('.ru.html') else page.lang)
        for name in [*self.own, *self.servers]:
            page = self.pages[name]
            with self.subTest(page=name, check='dir'):
                self.assertEqual(page.dir, self.directions[page.lang], name)
        for code in self.directions:
            if code == 'en' or (DOCS / f'start/connect.{code}.md').is_file():
                continue
            for page_name in (f'guides.{code}.html', f'open.{code}.html', f'index.{code}.html'):
                raw = (self.folder / page_name).read_text(encoding='utf-8')
                self.assertIn('start/connect.html', raw, page_name)
                self.assertIn('EN</sup>', raw, page_name)
        for name in self.own:
            self.assertEqual(self.pages[name].headings, 1, name)

    def test_translations_point_at_each_other(self):
        for name, page in self.pages.items():
            for code, address in page.alternates.items():
                target, _ = self.local(name, address)
                with self.subTest(page=name, code=code):
                    self.assertIn(target, self.pages)
                    self.assertEqual(self.pages[target].alternates, page.alternates)
        for name in self.own:
            self.assertIn('x-default', self.pages[name].alternates, name)

    def test_sitemap_lists_the_site_pages(self):
        sitemap = (self.folder / 'sitemap.xml').read_text(encoding='utf-8')
        for name in [*self.own, 'roadmap.html']:
            address = self.root + ('' if name == 'index.html' else name)
            self.assertIn(f'<loc>{address}</loc>', sitemap)
        self.assertNotIn('acceptance-22', sitemap)
        self.assertNotIn(f'<loc>{self.root}demo.html</loc>', sitemap)

    @unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
    def test_pages_fit_and_the_warning_comes_before_the_buttons(self):
        from playwright.sync_api import sync_playwright

        def serve(route):
            found = self.local('', route.request.url)
            path = self.folder / found[0] if found else None
            if path is None or not path.is_file():
                outside.append(route.request.url)
                return route.abort()
            route.fulfill(body=path.read_bytes(), content_type=TYPES.get(path.suffix, 'application/octet-stream'))

        outside = []
        chrome = self.enterContext(sync_playwright()).chromium.launch(channel='chrome', headless=True)
        self.addCleanup(chrome.close)
        for width, script in ((1280, True), (360, True), (360, False)):
            context = chrome.new_context(viewport={'width': width, 'height': 800}, java_script_enabled=script)
            context.route('**/*', serve)
            page = context.new_page()
            for name in self.own:
                page.goto(self.root + name)
                box = page.locator('.site-footer').bounding_box()
                self.assertLessEqual(box['x'] + box['width'], width, name)
                if script:
                    self.assertLessEqual(page.evaluate('document.documentElement.scrollWidth'), width, name)
                if name.startswith('download'):
                    notice = page.locator('.caution').bounding_box()
                    button = page.locator('a[href*="/releases/download/"]').first
                    self.assertTrue(button.is_visible())
                    self.assertLess(notice['y'] + notice['height'], button.bounding_box()['y'])
                    # The page checks a file itself. Without JavaScript the steps by hand are open.
                    self.assertEqual(page.locator('label[for=picked]').is_visible(), script and self.sums)
                    self.assertEqual(page.locator('.sums').is_visible(), self.sums and not script)
                    self.assertEqual(page.locator('#by-hand').get_attribute('open') is None, script and self.sums)
            context.close()
        self.assertEqual(outside, [])

    @unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
    def test_the_page_checks_a_file_and_offers_the_language_of_the_visitor(self):
        from playwright.sync_api import sync_playwright

        sent = []

        def serve(route):
            sent.append((route.request.method, route.request.url))
            path = self.folder / self.local('', route.request.url)[0]
            route.fulfill(body=path.read_bytes(), content_type=TYPES.get(path.suffix, 'application/octet-stream'))

        chrome = self.enterContext(sync_playwright()).chromium.launch(channel='chrome', headless=True)
        self.addCleanup(chrome.close)
        context = chrome.new_context(locale='ru-RU')
        self.addCleanup(context.close)
        context.route('**/*', serve)
        page = context.new_page()
        page.goto(self.root + 'download.html')
        self.assertEqual(page.locator('.site-offer a').get_attribute('href'), urlsplit(self.root).path + 'download.ru.html')
        page.goto(self.root + 'download.ru.html')
        self.assertEqual(page.locator('.site-offer').count(), 0)
        if not self.sums:
            self.skipTest(f'the checksums of {PRODUCT_VERSION} are not in docs/_config.yml yet')
        before = len(sent)
        content = b'a downloaded file'
        name = page.locator('[data-sum]').first.locator('th').text_content()
        for expected, digest in (('differs', '0' * 64), ('match', hashlib.sha256(content).hexdigest())):
            page.locator('[data-sum]').first.evaluate('(row, digest) => { row.dataset.sum = digest }', digest)
            page.locator('#picked').set_input_files([])
            page.locator('#picked').set_input_files({'name': 'x.bin', 'mimeType': 'application/octet-stream', 'buffer': content})
            page.locator(f'#verdict.{expected}').wait_for()
            self.assertEqual(name in page.locator('#verdict').inner_text(), expected == 'match')
            self.assertEqual(page.locator('#ask').is_visible(), expected == 'differs')
        self.assertEqual(sent[before:], [])

    def test_who_sees_built_pages_and_facts(self):
        class MatrixParser(HTMLParser):
            def __init__(self):
                super().__init__()
                self.stack = []
                self.interactive = {}
                self.fallback = {}
                self.tabs = 0
                self.panels = 0
                self.fallback_rows = 0
                self.has_live = False
                self.has_lamp = False
                self.has_verdict = False

            def handle_starttag(self, tag, attrs):
                d = dict(attrs)
                cls = (d.get('class') or '').split()
                if tag in {'div', 'table', 'section', 'article', 'ul', 'ol', 'li', 'dl', 'dd', 'span', 'tr', 'td', 'th', 'p', 'button'}:
                    self.stack.append((tag, cls))
                if d.get('role') == 'tab':
                    self.tabs += 1
                if d.get('role') == 'tabpanel':
                    self.panels += 1
                if d.get('role') == 'status' and d.get('aria-live') == 'polite':
                    self.has_live = True
                if 'ws-lamp' in cls:
                    self.has_lamp = True
                if 'ws-verdict' in cls:
                    self.has_verdict = True
                if tag == 'tr' and any('ws-fallback' in c for _, c in self.stack) and d.get('data-case'):
                    self.fallback_rows += 1
                if d.get('data-sees') and d.get('data-case') and d.get('data-actor') and d.get('data-item'):
                    key = (d['data-case'], d['data-actor'], d['data-item'])
                    if any('ws-panel' in c for _, c in self.stack):
                        self.interactive[key] = d['data-sees']
                    elif any('ws-fallback' in c for _, c in self.stack):
                        self.fallback[key] = d['data-sees']

            def handle_endtag(self, tag):
                for idx in range(len(self.stack) - 1, -1, -1):
                    if self.stack[idx][0] == tag:
                        del self.stack[idx:]
                        break

        items = ('ip', 'sites', 'https', 'http')
        expected = {}
        cases = {
            'direct':   {'provider': '1101', 'site': '1111'},
            'free':     {'provider': '1000', 'server': '1101', 'site': '0111'},
            'own':      {'provider': '1000', 'server': '1101', 'site': '0111'},
            'double':   {'provider': '1000', 'server1': '1000', 'server2': '0101', 'site': '0111'},
            'noserver': {'provider': '1101', 'site': '1111'},
        }
        for cid, actors in cases.items():
            actors = {'you': '1111', **actors}
            for actor, bits in actors.items():
                for item, bit in zip(items, bits):
                    expected[(cid, actor, item)] = 'yes' if bit == '1' else 'no'

        targets = [name for name in ('start/is-it-safe.html', 'start/is-it-safe.ru.html',
                                      'features.html', 'features.ru.html', 'features.ar.html')
                   if (self.folder / name).is_file()]
        self.assertTrue({'start/is-it-safe.html', 'start/is-it-safe.ru.html', 'features.html', 'features.ru.html'} <= set(targets), targets)
        for name in targets:
            with self.subTest(page=name):
                raw = (self.folder / name).read_text(encoding='utf-8')
                parser = MatrixParser()
                parser.feed(raw)
                self.assertEqual(parser.tabs, 5)
                self.assertEqual(parser.panels, 5)
                self.assertEqual(parser.fallback_rows, 5)
                self.assertTrue(parser.has_live)
                self.assertTrue(parser.has_lamp)
                self.assertTrue(parser.has_verdict)
                self.assertEqual(parser.interactive, expected)
                self.assertEqual(parser.fallback, expected)
                if name == 'features.ar.html':
                    self.assertIn('lang="en"', raw)
                    self.assertIn('Free server', raw)


if __name__ == '__main__':
    unittest.main()
