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
from proxy_workbench.delivery.release_provenance import asset_names, linux_packages
from proxy_workbench.workspace.yaml import loads_own_texts, loads_yaml
from tests.delivery.test_findable import image_size
from tests.support import web_support as web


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

    def test_no_brace_stands_inside_of_a_printed_value(self):
        """Liquid ends `{{ "{n} files" }}` at the first brace and refuses the whole site. In `{% assign %}` it is allowed."""
        for path in sorted([*(DOCS / '_layouts').glob('*.html'), *(DOCS / '_includes').glob('*.html'), *DOCS.glob('*.html')]):
            for found in re.findall(r'\{\{-?[^{}]*[{}](?!\})[^{}]*', path.read_text(encoding='utf-8')):
                self.assertNotRegex(found, r'\{\w+\}?', path.name)

    def test_every_language_has_the_same_texts(self):
        english = shape({k: v for k, v in self.languages['en'].items() if k != 'opens'})
        known = {item['code'] for item in self.config['languages']}
        opens_shape = shape(self.languages['en']['opens'])
        for code, data in self.languages.items():
            with self.subTest(code=code):
                self.assertIn(code, known)
                core = {k: v for k, v in data.items() if k != 'opens'}
                # A name may live in another file per language, the rest must match.
                self.assertEqual(shape(core), english)
                for trail, text in texts(core):
                    self.assertTrue(isinstance(text, str) and text.strip(), trail)
                    self.assertLessEqual(set(re.findall(r'\{\w+\}', text)), {'{version}', '{sources}', '{n}', '{file}', '{system}', '{date}'}, trail)
                if 'opens' in data:
                    self.assertEqual(shape(data['opens']), opens_shape)
                    for trail, text in texts(data['opens']):
                        self.assertTrue(isinstance(text, str) and text.strip(), f'opens.{trail}')
                        self.assertNotIn('!', text, f'opens.{trail}')
                        self.assertNotIn('—', text, f'opens.{trail}')
                        self.assertLessEqual(set(re.findall(r'\{\w+\}', text)), {'{open}', '{total}', '{names}', '{n}', '{service}'}, f'opens.{trail}')
        self.assertIn('opens', self.languages['en'])
        self.assertIn('opens', self.languages['ru'])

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

    def test_the_pages_are_read_once_for_the_whole_site(self):
        """GitHub gives the site ten minutes. A template that walks through all pages is made once, with include_cached."""
        self.assertIs(load(DOCS / '_config.yml')['relative_links']['enabled'], False)
        walkers = {path.name for path in (DOCS / '_includes').glob('*.html') if 'site.pages' in path.read_text(encoding='utf-8')}
        self.assertEqual(walkers, {'page-rows.html', 'command-words.html'})
        for path in [*(DOCS / '_layouts').glob('*.html'), *(DOCS / '_includes').glob('*.html')]:
            text = path.read_text(encoding='utf-8')
            self.assertNotIn('site.pages', text if path.parent.name == '_layouts' else '', path.name)
            self.assertNotRegex(text, r'\{%-?\s*include (?:page-rows|command-words|own-addresses|paths|indexable-paths|starts|chain|folder-docs)\.html', path.name)

    def test_the_two_parts_have_one_name_each(self):
        for code, data in self.languages.items():
            with self.subTest(code=code):
                self.assertEqual(set(data['jobs']), {'open', 'proxies'})
        for name in ('_layouts/home.html', '_includes/header-frame.html', '_includes/guides-index.html', '_layouts/features.html'):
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
        self.assertIn('''{%- assign body = text | replace: 'href="../../', root | replace: 'href="../', docs | replace: ''', layout)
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

    def test_pages_that_the_program_and_the_installers_name_exist(self):
        """Somebody without internet, or whose app does not start, reads such an address from a message."""
        address = re.compile(r'https://proxyworkbench\.com/([\w./-]+\.(?:html|sh|ps1))')
        files = [DOCS / 'install.sh', DOCS / 'install.ps1', ROOT / 'action.yml', *ROOT.glob('compose*.yml')]
        for folder in ('proxy_workbench', 'frontend', 'packaging', 'extensions', 'integrations', 'native/android-vpn/src',
                       'native/android-vpn/res'):
            files += [path for path in (ROOT / folder).rglob('*') if path.suffix in (
                '.py', '.js', '.mjs', '.html', '.json', '.sh', '.iss', '.xml', '.java', '.yml', '.md')]
        named, missing = set(), set()
        for path in files:
            for page in address.findall(path.read_text(encoding='utf-8')):
                named.add(page)
                stem = page.removesuffix('.html')
                if not (f'{stem}.md' in SOURCES or f'{stem}.html' in SOURCES or page.endswith(('.sh', '.ps1')) and (DOCS / page).is_file()):
                    missing.add(f'{path.relative_to(ROOT).as_posix()}: {page}')
        self.assertGreater(len(named), 100)
        self.assertEqual(sorted(missing), [])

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
                 DOCS / 'site.css', DOCS / 'iphone.css', DOCS / 'development/roadmap.css']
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

    def test_no_two_guides_share_a_place(self):
        """"Back" and "Next" and the translation of a guide are found by its entrance and its number."""
        places = {}
        for path in sorted((ROOT / 'docs/start').glob('*.md')):
            head = path.read_text(encoding='utf-8').split('---', 2)[1]
            found = dict(re.findall(r'^(lang|entrance|order): *(.+?) *$', head, re.M))
            if found.get('order'):
                places.setdefault((found['lang'], found['entrance'], float(found['order'])), []).append(path.name)
        self.assertTrue(places)
        self.assertEqual({place: names for place, names in places.items() if len(names) > 1}, {})

    def test_download_page_warns_first_and_names_real_files(self):
        page = (DOCS / '_layouts/download.html').read_text(encoding='utf-8')
        before = page[:page.index('{{ files }}')]
        self.assertIn('p.notice', before)
        self.assertIn('href="#check"', before)
        self.assertIn('id="check"', page)
        for command in ("(Get-FileHash -Algorithm SHA256 -LiteralPath 'FILE').Hash", "shasum -a 256 'FILE'",
                        "sha256sum 'FILE'"):
            self.assertIn(command, page)
        # The files for Windows on ARM and the packages for Linux are shown for 4.8.0 and later only.
        arm = r'(?s)\{%- if since_48 %\}(?:(?!endif).)*?\{%- endif %\}'
        self.assertEqual(len(re.findall(arm, page)), 2)
        for version, shown in (('4.7.0', re.sub(arm, '', page)), ('4.8.0', page), (PRODUCT_VERSION, re.sub(arm, '', page))):
            published = asset_names(f'v{version}') | {'SHA256SUMS'}
            names = re.findall(r'\{\{ files \}\}([^"]+)"', shown)
            self.assertGreater(len(names), 8)
            for name in names:
                with self.subTest(name=name, version=version):
                    self.assertIn(name.replace('{{ version }}', version), published)
        for kind in ('setup.exe', 'portable.zip'):
            self.assertEqual(page.count('{{ files }}proxy-workbench-{{ version }}-windows-arm64-' + kind), 1)
        for arch in ('x86_64', 'arm64'):
            for name in linux_packages('VERSION', arch):
                self.assertEqual(page.count('{{ files }}' + name.replace('VERSION', '{{ version }}')), 1)
        # In a page from right to left the dot of a bare ".deb" jumps to its end.
        self.assertEqual(re.findall(r'>\.(?:deb|rpm)[ <]', page.replace('<bdi>.', '')), [])
        self.assertIn("windows: ['arm', 'windows-x64', 'windows-arm']", page)

    def test_the_steps_name_the_buttons_of_the_installer_in_the_language_of_the_page(self):
        """Since 4.8.0 Setup speaks the language of Windows. Before, each page said that it is in English."""
        for code, data in self.languages.items():
            steps = data['download']['check']['open']['windows']
            with self.subTest(language=code):
                self.assertEqual('**Next**' in steps, code == 'en')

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
        if tuple(map(int, PRODUCT_VERSION.split('.')[:2])) < (4, 8):
            linked = {name for name in linked if not re.search(r'-windows-arm64-|\.deb$|\.rpm$', name)}
        self.assertLessEqual({name for name in linked if not name.endswith(('.sha256', 'SHA256SUMS'))}, names)

    def test_an_old_phone_hears_at_once_that_the_app_does_not_fit(self):
        page = (DOCS / '_layouts/download.html').read_text(encoding='utf-8')
        oldest = int(re.search(r'minSdkVersion="(\d+)"', (ROOT / 'native/android-vpn/AndroidManifest.xml').read_text(encoding='utf-8'))[1])
        self.assertEqual(oldest, 26)                    # Android 8
        self.assertIn('version < 8)', page)
        self.assertIn('lang == "en" or lang == "ru" or url_foreign', page)
        self.assertIn('#old-phone', page)
        for guide_name in ('start/tv-console-router.md', 'start/tv-console-router.ru.md'):
            self.assertEqual((DOCS / guide_name).read_text(encoding='utf-8').count('<a id="old-phone"></a>'), 1, guide_name)
        de_guide = (DOCS / 'start/phone-android.de.md').read_text(encoding='utf-8')
        self.assertIn('Auf einem Samsung-Handy lässt sich die App nicht installieren oder aktualisieren.', de_guide)
        self.assertNotIn('Ein Samsung-Handy lässt sich nicht installieren', de_guide)
        for code, words in self.languages.items():
            with self.subTest(code):
                android = words['download']['android']
                self.assertEqual(android['old'].count('{version}'), 1)
                self.assertIn('8', android['old'])
                self.assertTrue(android['old_link'] and android['trouble'])
                suffix = '' if code == 'en' else f'.{code}'
                guide = (DOCS / f'start/phone-android{suffix}.md').read_text(encoding='utf-8')
                self.assertEqual(guide.count('<a id="does-not-install"></a>'), 1)
                self.assertEqual(guide.count('](#does-not-install)'), 1)
                self.assertIn('Auto Blocker', guide)

    def test_download_page_hides_computer_only_sections_on_phones(self):
        page = (DOCS / '_layouts/download.html').read_text(encoding='utf-8')
        for os_name in ('windows', 'mac', 'android', 'linux'):
            self.assertIn(f'data-for-os="{os_name}"', page)
        self.assertIn('id="check-update"', page)
        self.assertIn("oneCommand.hidden = (name === 'android' || name === 'iphone')", page)
        self.assertIn("checkUpdate.hidden = (name === 'android' || name === 'iphone')", page)
        self.assertIn("for (const line of document.querySelectorAll('[data-for-os]')) line.hidden = (name !== 'docker' && line.dataset.forOs !== name);", page)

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
        self.assertIn('path="servers"', (DOCS / '_includes' / 'header-frame.html').read_text(encoding='utf-8'))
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

    def test_free_lists_report_page(self):
        data = load(DOCS / '_data/report.yml')
        self.assertEqual(shape(data['en']), shape(data['ru']))
        for file, lang in [('report.html', 'en'), ('report.ru.html', 'ru')]:
            fields = front_matter(DOCS / 'pages' / file)
            self.assertEqual((fields['layout'], fields['lang'], fields['key']), ('report', lang, 'report'))
            self.assertEqual(fields['scripts'], ['report.js'])
            for _, value in texts(data[lang]):
                self.assertTrue(value.strip())
                self.assertNotIn('—', value)
        layout = (DOCS / '_layouts/report.html').read_text(encoding='utf-8')
        self.assertIn('servers/report.json', layout)
        self.assertIn('{{ p.method }}', layout)
        self.assertEqual(layout.count('<svg class="well" role="img"'), 2)
        for marker in ('id="downloads"', 'instagram', 'reddit', 'google_search'):
            self.assertIn(marker, layout, marker)
        css = (DOCS / 'report.css').read_text(encoding='utf-8')
        self.assertNotRegex(css, OUTSIDE)
        self.assertIn('is-wide', css)
        script = (DOCS / 'report.js').read_text(encoding='utf-8')
        self.assertIn('createElementNS', script)
        self.assertIn('aria-label', script)
        self.assertNotIn('innerHTML', script)
        for marker in ('instagram', 'reddit', 'google_search', 'parseDownloads', 'is-wide'):
            self.assertIn(marker, script, marker)
        servers = (DOCS / '_layouts/servers.html').read_text(encoding='utf-8')
        for marker in ('path="report"', 'report.json', 'report.js', 'data-dropped'):
            self.assertIn(marker, servers)

    def test_report_uses_the_last_completed_day_for_fresh_list_downloads(self):
        script = (DOCS / 'report.js').read_text(encoding='utf-8')
        web.node_ok("""
const assert = require('node:assert/strict');
const nodes = {};
const document = {
  documentElement: {lang: 'en'},
  querySelector: key => key === '#report-link' ? null : nodes[key] ??= {
    hidden: true, dataset: {}, parentElement: {}, replaceWith(node) { this.date = node.dateTime; },
    replaceChildren() {},
  },
  querySelectorAll: () => [], createElement: () => ({}),
};
Date.now = () => Date.parse('2026-12-25T12:00:00Z');
// packaging/fresh_report.py appends today's row without a download count.
const rows = [
  {t: '2026-12-22T00:00:00Z', jsdelivr: {downloads: 99}},
  {t: '2026-12-23T21:00:00Z', jsdelivr: {downloads: 0, label_en: 'untrusted'}},
  {t: '2026-12-24T21:00:00Z', jsdelivr: {downloads: -1}},
  {t: '2026-12-25T10:00:00Z', servers: 3},
];
const fetch = async () => new Response(JSON.stringify({schema: 1, rows}));
""" + script + """
setImmediate(() => {
  assert.equal(document.querySelector('#downloads').hidden, false);
  assert.equal(document.querySelector('#list-downloads').hidden, false);
  assert.equal(document.querySelector('[data-count="downloads"]').textContent, '0');
  assert.equal(document.querySelector('#downloads time').date, '2026-12-23');
});
""")
        layout = (DOCS / '_layouts/report.html').read_text(encoding='utf-8')
        self.assertIn('fresh.txt', layout)
        self.assertIn('jsDelivr', layout)

    def test_live_servers_opens_section_and_texts(self):
        layout = (DOCS / '_layouts' / 'servers.html').read_text(encoding='utf-8')
        map_pos = layout.index('id="map-section"')
        opens_pos = layout.index('id="opens-section"')
        countries_pos = layout.index('id="countries-section"')
        self.assertLess(map_pos, opens_pos)
        self.assertLess(opens_pos, countries_pos)
        for marker in ('id="opens-grid"', 'id="opens-time"', 'id="country-service-filter"', 'id="opens-i18n"', '| default: opens_en.'):
            self.assertIn(marker, layout, marker)

        servers_js = (DOCS / 'servers.js').read_text(encoding='utf-8')
        for marker in ('opens.json', 'validateOpens', 'OPENS_MAX_AGE_MS', 'OPENS_MAX_SERVICES',
                       'countryName', 'pluralKey', 'aria-pressed'):
            self.assertIn(marker, servers_js, marker)
        self.assertNotIn('innerHTML', servers_js)

        servers_css = (DOCS / 'servers.css').read_text(encoding='utf-8')
        self.assertIn('.live-opens-', servers_css)
        self.assertIn('.live-service-filter', servers_css)
        self.assertNotRegex(servers_css, OUTSIDE)

        app_en = (ROOT / 'frontend/app/en.mjs').read_text(encoding='utf-8')
        app_ru = (ROOT / 'frontend/app/ru.mjs').read_text(encoding='utf-8')
        self.assertIn("'workspace.unblock.ai.title': \"For AI services\"", app_en)
        self.assertIn("'workspace.unblock.ai.title': \"Для ИИ-сервисов\"", app_ru)
        self.assertIn('**For AI services**', self.languages['en']['opens']['note'])
        self.assertIn('**Для ИИ-сервисов**', self.languages['ru']['opens']['note'])
        self.assertIn('ещё', self.languages['ru']['opens']['more_many'])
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
        site_css = (DOCS / 'who-sees.css').read_text(encoding='utf-8')
        for marker in ('.ws-fallback', 'html:not(.js) .ws-interactive', 'html.js .ws-fallback',
                       '[dir="rtl"] .ws-svg', '@media (prefers-reduced-motion: reduce)'):
            self.assertIn(marker, site_css, marker)
        for md in ('docs/start/is-it-safe.md', 'docs/start/is-it-safe.ru.md',
                   'docs/start/vpn-proxy-tor-dns.md', 'docs/start/vpn-proxy-tor-dns.ru.md'):
            self.assertIn('<!-- who-sees -->', (ROOT / md).read_text(encoding='utf-8'), md)
        self.assertIn("include who-sees.html", (DOCS / '_layouts/doc.html').read_text(encoding='utf-8'))
        self.assertIn("include who-sees.html", (DOCS / '_layouts/features.html').read_text(encoding='utf-8'))

    def test_vpn_check_pages_texts_and_script(self):
        codes = [item['code'] for item in self.config['languages']]
        self.assertEqual(len(codes), 24)
        for code in codes:
            name = 'vpn-check.html' if code == 'en' else f'vpn-check.{code}.html'
            with self.subTest(page=name):
                self.assertIn(name, SOURCES)
                fields = front_matter(SOURCES[name])
                self.assertEqual((fields['layout'], fields['lang'], fields['key']), ('vpn-check', code, 'vpn_check'))
                self.assertEqual(fields['scripts'], ['vpn-check.js'])
                vc = self.languages[code]['vpn_check']
                self.assertIn('Proxy Workbench', vc['title'])
                self.assertLessEqual(len(vc['title']), 85)
                self.assertTrue(20 <= len(vc['description']) <= 175, len(vc['description']))
                for trail, value in texts(vc):
                    self.assertTrue(isinstance(value, str) and value.strip(), trail)
                    self.assertNotIn('!', value, trail)
                    self.assertNotIn('—', value, trail)
                    self.assertNotIn('you are protected', value.lower(), trail)
                    self.assertNotIn('вы защищены', value.lower(), trail)
        layout = (DOCS / '_layouts/vpn-check.html').read_text(encoding='utf-8')
        css = (DOCS / 'vpn-check.css').read_text(encoding='utf-8')
        js = (DOCS / 'vpn-check.js').read_text(encoding='utf-8')
        self.assertNotRegex(css, OUTSIDE)
        self.assertIn('cloudflare.com/cdn-cgi/trace', layout)
        self.assertIn('<noscript>', layout)
        self.assertIn('https://www.cloudflare.com/cdn-cgi/trace', js)
        self.assertIn('stun:stun.cloudflare.com:3478', js)
        initial = layout[:layout.index('id="vc-results"')]
        self.assertIn('{{ p.rtc_note }}', initial)
        self.assertIn('2606:4700:4700::1111', initial)
        self.assertNotIn('innerHTML', js)
        self.assertIn('path="vpn-check"', (DOCS / '_includes/footer.html').read_text(encoding='utf-8'))
        for rel in ('privacy.md', 'privacy.ru.md', 'privacy-technical.md', 'privacy-technical.ru.md'):
            raw = (DOCS / rel).read_text(encoding='utf-8')
            self.assertIn('/cdn-cgi/trace', raw, rel)
            self.assertIn('stun.cloudflare.com', raw, rel)
        web.node_ok(web.js_slice('// -- helpers start --', '// -- helpers end --', js) + """
const assert = require('node:assert/strict');
assert.deepEqual(parseTrace('fl=1\\nip=203.0.113.42\\nloc=pl\\n'), { ip: '203.0.113.42', loc: 'PL' });
assert.deepEqual(parseTrace('ip=2001:db8::1\\nloc=DE\\n'), { ip: '2001:db8::1', loc: 'DE' });
assert.equal(parseTrace('ip=not-an-ip\\nloc=DE\\n'), null);
assert.equal(parseTrace('ip=203.0.113.42\\nloc=DEU\\n'), null);
assert.equal(parseTrace('x'.repeat(16385)), null);
assert.equal(maskIp('203.0.113.42'), '203.0.•••.•••');
assert.equal(maskIp('2001:db8:85a3::8a2e:370:7334'), '2001:db8:••••:••••');
assert.equal(isPublicIp('203.0.113.42'), true);
assert.equal(isPublicIp('10.0.0.1'), false);
assert.equal(isPublicIp('192.168.1.5'), false);
assert.equal(isPublicIp('172.16.0.1'), false);
assert.equal(isPublicIp('127.0.0.1'), false);
assert.equal(isPublicIp('100.64.0.1'), false);
assert.equal(isPublicIp('::1'), false);
assert.equal(isPublicIp('fe80::1'), false);
assert.equal(isPublicIp('fd00::1'), false);
assert.equal(isPublicIp('::ffff:192.168.1.1'), false);
assert.equal(isPublicIp('abc.local'), false);
assert.equal(compareTimezone('Europe/Warsaw', -60, 'PL'), 'match');
assert.equal(compareTimezone('Europe/Warsaw', -60, 'US'), 'diff');
assert.equal(compareTimezone('Europe/Kiev', -120, 'UA'), 'match');
assert.equal(compareTimezone('Etc/GMT-1', -60, 'PL'), 'match');
assert.equal(compareTimezone('UTC', 0, 'ZZ'), 'unknown');
""")

    def test_report_stops_reading_before_parsing_an_oversized_response(self):
        script = (DOCS / 'report.js').read_text(encoding='utf-8')
        web.node_ok("""
const assert = require('node:assert/strict');
const document = {documentElement: {lang: 'en'}, querySelector: () => ({dataset: {}})};
let cancelled = false, reads = 0;
const fetch = async () => new Response(new ReadableStream({
  pull(controller) {
    if (++reads > 3) controller.close();
    else controller.enqueue(new Uint8Array(600000));
  },
  cancel() { cancelled = true; },
}));
""" + script + """
setImmediate(() => assert.equal(cancelled, true));
""")

    def test_vpn_check_rejects_oversize_stream_and_closes_webrtc_on_failure(self):
        script = (DOCS / 'vpn-check.js').read_text(encoding='utf-8')
        web.node_ok("""
const assert = require('node:assert/strict');
let closed = false, cancelled = false, reads = 0;
const window = {RTCPeerConnection: class {
  createDataChannel() {}
  createOffer() { return new Promise(() => {}); }
  close() { closed = true; }
}};
const nodes = {};
const document = {documentElement: {lang: 'en'}, querySelector: key => nodes[key] ??= {
  textContent: '{"err_bad_reply":"invalid"}', classList: {add() {}, remove() {}},
  addEventListener(_, action) { this.click = action; }, setAttribute() {},
}};
const fetch = async () => new Response(new ReadableStream({
  pull(controller) {
    if (++reads > 3) controller.close();
    else controller.enqueue(new Uint8Array(9000));
  },
  cancel() { cancelled = true; },
}));
""" + script + """
nodes['#vc-start'].click().then(() => {
  assert.equal(nodes['#vc-status-text'].textContent, 'invalid');
  assert.equal(cancelled, true, 'read past 16 KiB');
  assert.equal(closed, true, 'STUN still running when a new check is permitted');
});
""")

    def test_vpn_check_compares_public_addresses_without_hiding_differences(self):
        script = (DOCS / 'vpn-check.js').read_text(encoding='utf-8')
        web.node_ok(web.js_slice('// -- helpers start --', '// -- helpers end --', script)
                    + web.js_slice('const kindOf =', 'function formatUtcOffset', script) + """
const assert = require('node:assert/strict');
assert.notEqual(lineOf('::ffff:203.0.113.1'), lineOf('::ffff:198.51.100.2'));
assert.equal(lineOf('::ffff:cb00:7101'), lineOf('203.0.113.1'));
assert.equal(kindOf('::ffff:203.0.113.1'), 4);
assert.equal(lineOf('2001:db8:0:1::1'), lineOf('2001:0db8:0000:0001::1'));
assert.notEqual(lineOf('2001:db8::1'), lineOf('2001:db8::2'));
assert.equal(isPublicIp('198.18.0.1'), false); // Android TUN, not a public WebRTC address.
assert.equal(parseTrace('ip=192.0.2.1::1\\nloc=DE'), null);
""")

    def test_vpn_check_webrtc_timeout_is_not_a_clean_result(self):
        script = (DOCS / 'vpn-check.js').read_text(encoding='utf-8')
        web.node_ok(web.js_slice('function probeWebRtc(', 'async function fetchTrace(', script) + """
const assert = require('node:assert/strict');
let expire, closed = false;
const setTimeout = callback => { expire = callback; };
const window = {RTCPeerConnection: class {
  createDataChannel() {}
  createOffer() { return new Promise(() => {}); }
  close() { closed = true; }
}};
const pending = probeWebRtc(3000);
expire();
pending.then(result => {
  assert.equal(closed, true);
  assert.equal(result.status, 'unavailable');
});
""")

    def test_vpn_check_keeps_public_related_addresses_and_checks_both_countries(self):
        script = (DOCS / 'vpn-check.js').read_text(encoding='utf-8')
        web.node_ok(web.js_slice('// -- helpers start --', '// -- helpers end --', script)
                    + web.js_slice('const extractCandidateIps', 'function probeWebRtc(', script)
                    + web.js_slice('const kindOf =', 'function formatUtcOffset', script) + """
const assert = require('node:assert/strict');
const site = {ip: '2001:db8::1', loc: 'DE'};
const other = '203.0.113.55';
const TRACE_BY_KIND = {4: 'ipv4'};
const fetchTrace = async () => ({ip: other, loc: 'PL'});
seenBySites(site.ip, [other], site.loc).then(seen => assert.equal(seen.has(lineOf(other)), false));
for (const source of [{relatedAddress: other}, {candidate: 'candidate:1 1 udp 1 2001:db8::1 50000 typ srflx raddr 203.0.113.55 rport 50001'}]) {
  assert.ok(extractCandidateIps({address: site.ip, ...source}).includes(other));
}
""")

    def test_iphone_picker_page_and_links(self):
        en_path = DOCS / 'start' / 'iphone.md'
        ru_path = DOCS / 'start' / 'iphone.ru.md'
        for path in (en_path, ru_path, DOCS / 'iphone.css', DOCS / 'iphone.js'):
            self.assertTrue(path.is_file(), path)
        en_fm = front_matter(en_path)
        ru_fm = front_matter(ru_path)
        self.assertEqual((en_fm['layout'], en_fm['lang'], en_fm['entrance']), ('guide', 'en', 'open'))
        self.assertEqual((ru_fm['layout'], ru_fm['lang'], ru_fm['entrance']), ('guide', 'ru', 'open'))
        self.assertEqual(en_fm['order'], ru_fm['order'])
        way_ids = ('sing-box', 'hiddify', 'karing', 'own-key', 'wifi', 'home-gateway')
        for code, path, warn_words in (
            ('en', en_path, ('strangers', 'bank', 'passwords')),
            ('ru', ru_path, ('незнакомые люди', 'банк', 'пароли')),
        ):
            text = path.read_text(encoding='utf-8')
            self.assertNotIn('—', text, path.name)
            for marker in (*way_ids, 'turn-on-by-itself', 'data-question="pc"', 'data-question="key"', 'data-question="open"'):
                self.assertIn(marker, text, f'{code}: {marker}')
            for word in warn_words:
                self.assertIn(word, text.lower(), f'{code}: {word}')
        self.assertIn('(iphone.md)', (DOCS / 'start' / 'phone-iphone.md').read_text(encoding='utf-8'))
        self.assertIn('(iphone.ru.md)', (DOCS / 'start' / 'phone-iphone.ru.md').read_text(encoding='utf-8'))
        self.assertIn('(iphone.md)', (DOCS / 'start' / 'iphone-without-computer.md').read_text(encoding='utf-8'))
        self.assertIn('(iphone.ru.md)', (DOCS / 'start' / 'iphone-without-computer.ru.md').read_text(encoding='utf-8'))
        for code, data in self.languages.items():
            self.assertEqual(data['download']['iphone']['setup_path'], 'start/iphone', code)
            phone_item = next(item for item in data['open']['ways']['items'] if item['id'] == 'phone')
            self.assertEqual(phone_item['also'], 'start/iphone', code)
        front = json.loads((DOCS / '_data/front.json').read_text(encoding='utf-8'))
        self.assertIn('start/iphone.html', front['texts']['en']['guides.open'])
        self.assertIn('start/iphone.ru.html', front['texts']['ru']['guides.open'])
        self.assertNotRegex((DOCS / 'iphone.css').read_text(encoding='utf-8'), OUTSIDE)
        for code, path, gw_link, card_hint, country_hint, step6_parts in (
            ('en', en_path, 'home-gateway.md#will-it-fit-me',
             'server card below the big button', 'another country',
             ('IP Address', 'Subnet Mask', 'Router', 'Configure IP', 'Save', 'Configure DNS', 'remove the old')),
            ('ru', ru_path, 'home-gateway.ru.md#подойдёт-ли-мне-этот-способ',
             'карточку сервера под большой кнопкой', 'в другой стране',
             ('IP-адрес', 'Маску подсети', 'Маршрутизатор', 'Настройка IP', 'Сохранить', 'Настройка DNS', 'удалите старые')),
        ):
            text = path.read_text(encoding='utf-8')
            self.assertNotIn('PW_NET_DRIVER', text, code)
            self.assertNotIn('ipvlan', text.lower(), code)
            self.assertIn('Ethernet', text, code)
            self.assertIn(gw_link, text, code)
            hiddify = text.split('<section class="iphone-way" id="hiddify"', 1)[1].split('</section>', 1)[0]
            after_h7 = hiddify.split('\n7.', 1)[1]
            self.assertIn(card_hint, after_h7, code)
            self.assertIn(country_hint, after_h7, code)
            gateway = text.split('<section class="iphone-way" id="home-gateway"', 1)[1].split('</section>', 1)[0]
            before_6, after_6 = gateway.split('\n6.', 1)
            self.assertIn('IPv6', before_6, code)
            self.assertIn('IPv4', after_6, code)
            step6 = after_6.split('\n\n', 1)[0]
            for part in step6_parts:
                self.assertIn(part, step6, f'{code}: {part}')
            if code == 'ru':
                self.assertIn("PROXY_WORKBENCH_LANG='ru'", gateway)
        web.node_ok(web.js_slice('const CHAINS = {', 'const syncHash =', (DOCS / 'iphone.js').read_text(encoding='utf-8')) + """
const assert = require('node:assert/strict');
state.pc = 'no'; state.key = 'no'; state.open = null;
assert.equal(resolve().chainKey, 'sing-box-nopc');
assert.deepEqual(CHAINS['sing-box-nopc'], ['sing-box', 'karing', 'hiddify']);
state.key = 'idk';
assert.equal(resolve().chainKey, 'sing-box-nopc');
state.key = 'yes';
assert.equal(resolve().chainKey, 'own-key-nopc');
assert.deepEqual(CHAINS['own-key-nopc'], ['own-key', 'sing-box', 'karing', 'hiddify']);
state.pc = 'yes'; state.key = 'no'; state.open = 'apps';
assert.equal(resolve().chainKey, 'sing-box');
assert.deepEqual(CHAINS['sing-box'], ['sing-box', 'karing', 'hiddify', 'wifi', 'home-gateway', 'own-key']);
assert.equal(HASH_PRESETS['sing-box'].chain, 'sing-box-nopc');
assert.equal(HASH_PRESETS.hiddify.chain, 'hiddify-nopc');
assert.equal(HASH_PRESETS.karing.chain, 'karing-nopc');
assert.deepEqual(CHAINS['karing-nopc'], ['karing', 'hiddify', 'sing-box']);
assert.equal(HASH_PRESETS['own-key'].chain, 'own-key-nopc');
""")

    def test_home_gateway_and_whole_computer_steps(self):
        for code, rel, parts in (
            ('en', 'start/home-gateway.md',
             ('device IP address', 'subnet mask', 'gateway', 'DNS', 'Save', 'Configure IP', 'Configure DNS', 'remove the old')),
            ('ru', 'start/home-gateway.ru.md',
             ('IP-адрес устройства', 'маску подсети', 'шлюз', 'DNS', 'Сохранить', 'Настройка IP', 'Настройка DNS', 'удалите старые')),
        ):
            text = (DOCS / rel).read_text(encoding='utf-8')
            self.assertNotIn('—', text, rel)
            step6 = text.split('\n6.', 1)[1].split('\n\n', 1)[0]
            for part in parts:
                self.assertIn(part, step6, f'{code}: {part}')
        for code, rel, heading, reach, save in (
            ('en', 'start/whole-computer.md', '## Only some programs', 'Whole computer, every program (VPN)', '**Save**'),
            ('ru', 'start/whole-computer.ru.md', '## Только некоторые программы', 'Весь компьютер, все программы (VPN)', '**Сохранить**'),
        ):
            text = (DOCS / rel).read_text(encoding='utf-8')
            self.assertNotIn('—', text, rel)
            section = text.split(heading, 1)[1].split('\n## ', 1)[0]
            step4 = section.split('\n4.', 1)[1].split('\n\n', 1)[0]
            self.assertIn(reach, step4, code)
            self.assertIn(save, step4, code)


class Page(HTMLParser):
    def __init__(self, text):
        super().__init__()
        self.links, self.ids, self.alternates, self.meta, self.title, self.lang, self.dir = [], set(), {}, {}, '', '', ''
        self.sizes = []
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
            self.links.extend(attrs[key] for key in ('href', 'src') if attrs.get(key))
        # A list of one picture in several sizes: "small.webp 360w, large.webp 520w".
        for key in ('srcset', 'data-srcset', 'imagesrcset'):
            for part in filter(None, map(str.split, (attrs.get(key) or '').split(','))):
                self.links.append(part[0])
                self.sizes.append((part[0], part[1] if len(part) > 1 else ''))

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

    def test_every_size_of_a_picture_exists_and_is_as_wide_as_the_page_says(self):
        widths = {}
        for name, page in self.pages.items():
            for link, width in page.sizes:
                found = self.local(name, link)
                self.assertIsNotNone(found, f'{name}: {link}')
                path = self.folder / found[0]
                self.assertTrue(path.is_file(), f'{name}: {link}')
                if width.endswith('w') and path.suffix == '.webp':
                    if path not in widths:
                        widths[path] = image_size(path)[0]
                    self.assertEqual(int(width[:-1]), widths[path], f'{name}: {link}')

    def test_no_page_leads_out_of_the_site_by_a_relative_link(self):
        # _includes/doc-links.html turns "x.md" into an address. A document that the site has not is read on GitHub.
        for path in self.folder.rglob('*.html'):
            text = path.read_text(encoding='utf-8')
            self.assertNotIn('href="../', text, path.name)
            self.assertNotRegex(text, r'href="(?!https?:|mailto:|data:)[^"]*\.md[#"]', path.name)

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
                    # The old Android warning is a separate note.
                    notice = page.locator('#unsigned.caution').bounding_box()
                    self.assertIsNotNone(notice, name)
                    self.assertFalse(page.locator('#android-old').is_visible(), name)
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

    def test_report_has_text_and_download_without_javascript(self):
        data = load(DOCS / '_data/report.yml')
        for suffix, lang in [('', 'en'), ('.ru', 'ru')]:
            name = f'report{suffix}.html'
            self.assertEqual(self.pages[name].headings, 1)
            html = (self.folder / name).read_text(encoding='utf-8')
            self.assertIn(data[lang]['safety'], html)
            self.assertIn('<h2>Где открываются сайты</h2>' if lang == 'ru' else '<h2>Where sites open</h2>', html)
            self.assertIn('href="https://raw.githubusercontent.com/DavidVoitenko/proxy-workbench/servers/report.json"', html)
            self.assertIn(f'/servers{suffix}.html', html)
            self.assertIn(f'id="report-link" href="/{name}"', (self.folder / f'servers{suffix}.html').read_text(encoding='utf-8'))

    @unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
    def test_free_lists_report_and_forgery_link(self):
        from playwright.sync_api import sync_playwright

        stamp = '2026-12-25T10:00:00Z'
        row = {'t': stamp, 'servers': 321, 'proxies': 17, 'tested': 3200, 'forged': 0,
               'life': {'sample': 400, 'over_3h': 305, 'over_24h': 150, 'over_72h': 62, 'median_h': 18},
               'connect': {'total': 15, 'opened_any': 12, 'per_100': 80, 'checked_at': stamp},
               'opens': {'gemini': 46, 'claude': 0, 'copilot': '<img>'}}
        rows = [{'t': '2026-12-24T11:00:00Z', 'tested': 100, 'forged': 7}, row]

        def serve(route):
            if route.request.url.endswith('/report.json'):
                return route.fulfill(json={'schema': 1, 'rows': rows}, headers={'Access-Control-Allow-Origin': '*'})
            found = self.local('', route.request.url)
            path = self.folder / found[0] if found else None
            if path and path.is_file():
                return route.fulfill(body=path.read_bytes(), content_type=TYPES.get(path.suffix, 'application/octet-stream'))
            route.abort()

        chrome = self.enterContext(sync_playwright()).chromium.launch(channel='chrome', headless=True)
        self.addCleanup(chrome.close)
        context = chrome.new_context()
        self.addCleanup(context.close)
        context.route('**/*', serve)
        page = context.new_page()
        page.add_init_script("Date.now = () => Date.parse('2026-12-25T11:00:00Z')")
        errors = []
        page.on('pageerror', lambda exc: errors.append(str(exc)))
        for suffix in ('', '.ru'):
            page.goto(self.root + f'servers{suffix}.html')
            page.locator('#report-link').filter(has_text='· 0').click()
            page.locator('#report-data').wait_for()
            self.assertTrue(page.url.endswith(f'/report{suffix}.html'))
            self.assertEqual(page.locator('#report-data svg[role="img"]').count(), 2)
            self.assertIn('305', page.locator('#life svg').get_attribute('aria-label'))
            self.assertIn('7', page.locator('#forgeries svg').get_attribute('aria-label'))
            self.assertEqual(page.locator('#services dd:visible').all_text_contents(), ['0', '46'])
            self.assertEqual(page.locator('#connect strong').inner_text(), '80')
            for width in (390, 820, 1440):
                page.set_viewport_size({'width': width, 'height': 850})
                for theme in ('light', 'dark'):
                    page.emulate_media(color_scheme=theme)
                    self.assertLessEqual(page.evaluate('document.documentElement.scrollWidth'), width)

        rows[:] = [{'t': stamp, 'servers': 7, 'tested': 3, 'forged': 5, 'life': [], 'opens': {'chatgpt': '<img>'}}]
        page.reload()
        page.locator('#report-data').wait_for()
        self.assertEqual(page.locator('#report-data dd:visible').all_text_contents(), ['7'])
        self.assertFalse(page.locator('#connect').is_visible())
        self.assertFalse(page.locator('#downloads').is_visible())
        rows[:] = [{'t': '2026-12-23T12:00:00Z', 'servers': 3}]
        page.reload()
        page.locator('#report-status').filter(has_text='недоступны').wait_for()
        self.assertFalse(page.locator('#report-data').is_visible())
        self.assertTrue(page.locator('#report-file').is_visible())

        # Five cards with downloads + new services (instagram, reddit, google_search): no grid hole.
        rows[:] = [
            {'t': '2026-12-24T11:00:00Z', 'tested': 100, 'forged': 7},
            {**row,
             'downloads': {'count': 412, 'date': '2026-12-25'},
             'opens': {'gemini': 46, 'claude': 0, 'instagram': 31, 'reddit': 22, 'google_search': 19, 'copilot': '<img>'}},
        ]
        page.set_viewport_size({'width': 1440, 'height': 900})
        page.goto(self.root + 'report.ru.html')
        page.locator('#downloads:not([hidden])').wait_for()
        self.assertEqual(page.locator('#services dd:visible').all_text_contents(), ['0', '46', '31', '22', '19'])
        self.assertIn('412', page.locator('#downloads strong').inner_text())
        self.assertIn('is-wide', page.locator('#downloads').get_attribute('class') or '')
        self.assertEqual(page.locator('.report-grid > .card.is-wide').count(), 1)
        self.assertEqual(page.locator('.report-grid > .card:visible').count(), 5)

        # Invalid downloads field stays hidden, leaving 4 balanced cards.
        rows[:] = [
            {'t': '2026-12-24T11:00:00Z', 'tested': 100, 'forged': 7},
            {**row, 'downloads': {'count': -5, 'date': 'not-a-date'}},
        ]
        page.reload()
        page.locator('#report-data').wait_for()
        self.assertFalse(page.locator('#downloads').is_visible())
        self.assertEqual(page.locator('.report-grid > .card:visible').count(), 4)
        self.assertEqual(page.locator('.report-grid > .card.is-wide').count(), 0)

        # Odd subset (3 cards): last visible card expands across full row.
        rows[:] = [{
            't': stamp, 'servers': 10, 'tested': 10, 'forged': 1,
            'life': {'sample': 10, 'over_3h': 8, 'over_24h': 4, 'over_72h': 2, 'median_h': 12},
            'downloads': {'count': 99, 'date': '2026-12-25'},
        }]
        page.reload()
        page.locator('#downloads:not([hidden])').wait_for()
        self.assertEqual(page.locator('.report-grid > .card:visible').count(), 3)
        self.assertIn('is-wide', page.locator('#downloads').get_attribute('class') or '')
        self.assertEqual(errors, [])

    @unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
    def test_servers_page_opens_section_and_filters(self):
        from datetime import datetime, timedelta, timezone
        from playwright.sync_api import sync_playwright

        now = datetime.now(timezone.utc)
        fresh_ts = (now - timedelta(minutes=15)).strftime('%Y-%m-%dT%H:%M:%SZ')
        stale_ts = (now - timedelta(hours=25)).strftime('%Y-%m-%dT%H:%M:%SZ')

        base_countries = {
            'DE': 12, 'NL': 10, 'US': 8, 'JP': 7, 'HK': 6, 'RU': 5,
            'AL': 4, 'AT': 4, 'BR': 3, 'CA': 3, 'FR': 3, 'GB': 3,
        }
        fresh_payload = json.dumps({
            'checked_at': fresh_ts,
            'published': sum(base_countries.values()),
            'countries': base_countries,
            'best_ms': {cc: 40 + i for i, cc in enumerate(base_countries)},
        }).encode('utf-8')
        proxies_payload = json.dumps({
            'checked_at': fresh_ts,
            'published': 20,
            'countries': {'DE': 10, 'NL': 5, 'US': 5},
            'kinds': {'http': 12, 'socks5': 8},
        }).encode('utf-8')
        history_payload = json.dumps({'rows': []}).encode('utf-8')
        works_payload = json.dumps({'updated': '', 'rows': []}).encode('utf-8')

        def make_opens(ts, services, countries):
            return json.dumps({
                'schema': 1,
                'checked_at': ts,
                'services': services,
                'countries': countries,
            }).encode('utf-8')

        four_services = [
            {'id': 'chatgpt', 'name': 'ChatGPT'},
            {'id': 'claude', 'name': 'Claude'},
            {'id': 'gemini', 'name': 'Gemini'},
            {'id': 'copilot', 'name': 'Copilot'},
        ]
        opens_countries = {}
        for cc in base_countries:
            opens_countries[cc] = {
                'chatgpt': {'asked': 3, 'opened': 0 if cc in ('HK', 'RU') else 3, 'refused': 3 if cc in ('HK', 'RU') else 0},
                'claude': {'asked': 3, 'opened': 3 if cc == 'DE' else 0, 'refused': 0 if cc == 'DE' else 3},
                'gemini': {'asked': 3, 'opened': 0 if cc in ('AL', 'RU') else 2, 'refused': 1 if cc == 'RU' else 0},
                'copilot': {'asked': 3, 'opened': 3, 'refused': 0},
            }

        def serve_with(opens_body, opens_status=200):
            def handler(route):
                url = route.request.url
                if url.endswith('/fresh.json'):
                    return route.fulfill(body=fresh_payload, content_type='application/json')
                if url.endswith('/proxies.json'):
                    return route.fulfill(body=proxies_payload, content_type='application/json')
                if url.endswith('/history.json'):
                    return route.fulfill(body=history_payload, content_type='application/json')
                if url.endswith('/works.json'):
                    return route.fulfill(body=works_payload, content_type='application/json')
                if url.endswith('/opens.json'):
                    if opens_status != 200:
                        return route.fulfill(status=opens_status, body=b'not found')
                    return route.fulfill(body=opens_body, content_type='application/json')
                found = self.local('', url)
                path = self.folder / found[0] if found else None
                if path is not None and path.is_file():
                    return route.fulfill(body=path.read_bytes(), content_type=TYPES.get(path.suffix, 'application/octet-stream'))
                return route.abort()
            return handler

        chrome = self.enterContext(sync_playwright()).chromium.launch(channel='chrome', headless=True)
        self.addCleanup(chrome.close)

        # (a) Fresh data, card order, counts, lamp state, capped refused list, filter interactions
        errors = []
        ctx = chrome.new_context(viewport={'width': 1280, 'height': 900})
        self.addCleanup(ctx.close)
        ctx.route('**/*', serve_with(make_opens(fresh_ts, four_services, opens_countries)))
        page = ctx.new_page()
        page.on('pageerror', lambda exc: errors.append(str(exc)))
        page.goto(self.root + 'servers.html')
        page.locator('#opens-section:not([hidden])').wait_for()
        self.assertEqual(page.locator('#opens-title').inner_text(), 'Where ChatGPT and other AI open')
        cards = page.locator('#opens-grid button.live-opens-card')
        self.assertEqual(cards.count(), 4)
        self.assertEqual(cards.locator('.live-opens-name').all_inner_texts(), ['ChatGPT', 'Claude', 'Gemini', 'Copilot'])
        self.assertIn('Opens in 10 of 12 countries', cards.nth(0).inner_text())
        self.assertIn('Opens in 1 of 12 countries', cards.nth(1).inner_text())
        self.assertIn('Opens in 10 of 11 countries', cards.nth(2).inner_text())
        self.assertIn('Opens in 12 of 12 countries', cards.nth(3).inner_text())
        self.assertIn('is-on', cards.nth(0).locator('.lamp').get_attribute('class'))
        self.assertNotIn('is-on', cards.nth(1).locator('.lamp').get_attribute('class'))
        self.assertIn('and 5 more', cards.nth(1).locator('.live-opens-refused').inner_text())
        self.assertEqual(cards.nth(3).locator('.live-opens-refused').count(), 0)

        # (b) Filter composes with search, sort, map and clears via #clear-country-filter
        cards.nth(0).click()
        self.assertEqual(cards.nth(0).get_attribute('aria-pressed'), 'true')
        self.assertTrue(page.locator('#country-service-filter').is_visible())
        self.assertEqual(page.locator('#country-service-filter').inner_text(), 'Only countries where ChatGPT opens')
        row_codes = page.locator('#country-rows .live-country-code').all_inner_texts()
        self.assertNotIn('HK', row_codes)
        self.assertNotIn('RU', row_codes)
        self.assertIn('DE', row_codes)

        page.locator('#country-search').fill('DE')
        self.assertEqual(page.locator('#country-rows .live-country-code').all_inner_texts(), ['DE'])
        page.locator('#country-search').fill('')
        page.locator('.live-sort-keys [data-sort="name"]').click()
        sorted_names = page.locator('#country-rows .live-country-name').all_inner_texts()
        self.assertEqual(sorted_names, sorted(sorted_names))

        page.locator('.map-marker[data-code="HK"]').click(force=True)
        self.assertEqual(page.locator('#country-rows tr').count(), 0)
        page.locator('#clear-country-filter').click()
        self.assertEqual(cards.nth(0).get_attribute('aria-pressed'), 'false')
        self.assertTrue(page.locator('#country-service-filter').is_hidden())
        self.assertIn('HK', page.locator('#country-rows .live-country-code').all_inner_texts())
        self.assertEqual(errors, [])

        # (c) Stale (>24h) and 404 keep #opens-section hidden with zero errors
        for body, status in ((make_opens(stale_ts, four_services, opens_countries), 200), (b'', 404)):
            e2 = []
            c2 = chrome.new_context(viewport={'width': 1280, 'height': 900})
            c2.route('**/*', serve_with(body, opens_status=status))
            p2 = c2.new_page()
            p2.on('pageerror', lambda exc: e2.append(str(exc)))
            p2.goto(self.root + 'servers.html')
            p2.locator('#countries-section:not([hidden])').wait_for()
            self.assertTrue(p2.locator('#opens-section').is_hidden())
            self.assertEqual(e2, [])
            c2.close()

        # (d) Hostile / >8 services sanitized and capped at 8
        many_services = [{'id': f'svc{i}', 'name': f'<img src=x onerror="window.__xss=1"> S{i}'} for i in range(10)]
        hostile_countries = {
            'DE': {f'svc{i}': {'asked': 2, 'opened': 1, 'refused': 0} for i in range(10)},
            'XX': {'svc0': {'asked': 1, 'opened': 1, 'refused': 0}},
            'NL': {'svc0': {'asked': 2, 'opened': 2, 'refused': 1}, 'unknown': {'asked': 1, 'opened': 1, 'refused': 0}},
        }
        c3 = chrome.new_context(viewport={'width': 1280, 'height': 900})
        c3.route('**/*', serve_with(make_opens(fresh_ts, many_services, hostile_countries)))
        p3 = c3.new_page()
        p3.goto(self.root + 'servers.html')
        p3.locator('#opens-section:not([hidden])').wait_for()
        self.assertEqual(p3.locator('#opens-grid button.live-opens-card').count(), 8)
        self.assertIsNone(p3.evaluate('window.__xss'))
        self.assertEqual(p3.locator('#opens-grid img').count(), 0)
        self.assertIn('Opens in 1 of 1 country', p3.locator('#opens-grid button.live-opens-card').first.inner_text())
        c3.close()

        # (e) Translated headings, falling back to English only when a translation is missing.
        for name in ('servers.de.html', 'servers.ar.html'):
            if not (self.folder / name).is_file():
                continue
            c4 = chrome.new_context(viewport={'width': 390, 'height': 844})
            c4.route('**/*', serve_with(make_opens(fresh_ts, four_services, opens_countries)))
            p4 = c4.new_page()
            p4.goto(self.root + name)
            p4.locator('#opens-section:not([hidden])').wait_for()
            translated = load(TEXTS / (name.split('.')[1] + '.yml')).get('opens', {})
            self.assertEqual(p4.locator('#opens-title').inner_text(),
                             translated.get('heading') or 'Where ChatGPT and other AI open')
            self.assertLessEqual(p4.evaluate('document.documentElement.scrollWidth'), 390, name)
            c4.close()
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
                                      'start/vpn-proxy-tor-dns.html', 'start/vpn-proxy-tor-dns.ru.html',
                                      'features.html', 'features.ru.html', 'features.ar.html')
                   if (self.folder / name).is_file()]
        self.assertTrue({'start/is-it-safe.html', 'start/is-it-safe.ru.html',
                         'start/vpn-proxy-tor-dns.html', 'start/vpn-proxy-tor-dns.ru.html',
                         'features.html', 'features.ru.html'} <= set(targets), targets)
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
                if name == 'features.ar.html':          # Translated, and nothing English is left in it.
                    self.assertIn(loads_yaml((DOCS / '_data/site/ar.yml').read_text(encoding='utf-8'))['who_sees']['lead'], raw)
                    self.assertNotIn('Free server', raw)

    def test_iphone_picker_is_built_and_linked(self):
        for page_name in ('start/iphone.html', 'start/iphone.ru.html'):
            self.assertIn(page_name, self.pages, page_name)
        for src, expected in (
            ('download.html', 'start/iphone.html'),
            ('download.ru.html', 'start/iphone.ru.html'),
            ('index.html', 'start/iphone.html'),
            ('index.ru.html', 'start/iphone.ru.html'),
            ('guides.html', 'start/iphone.html'),
            ('guides.ru.html', 'start/iphone.ru.html'),
            ('start/phone-iphone.html', 'start/iphone.html'),
            ('start/iphone-without-computer.html', 'start/iphone.html'),
        ):
            self.assertIn(expected, (self.folder / src).read_text(encoding='utf-8'), src)

    @unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
    def test_iphone_picker_flow_and_no_js(self):
        from playwright.sync_api import sync_playwright

        outside = []

        def serve(route):
            found = self.local('', route.request.url)
            path = self.folder / found[0] if found else None
            if path is None or not path.is_file():
                outside.append(route.request.url)
                return route.abort()
            route.fulfill(body=path.read_bytes(), content_type=TYPES.get(path.suffix, 'application/octet-stream'))

        chrome = self.enterContext(sync_playwright()).chromium.launch(channel='chrome', headless=True)
        self.addCleanup(chrome.close)

        # Without JS all five ways stay visible and fit on 320px.
        nojs = chrome.new_context(viewport={'width': 320, 'height': 800}, java_script_enabled=False)
        nojs.route('**/*', serve)
        page = nojs.new_page()
        page.goto(self.root + 'start/iphone.html')
        self.assertFalse(page.locator('.iphone-picker').is_visible())
        for way_id in ('sing-box', 'hiddify', 'karing', 'own-key', 'wifi', 'home-gateway'):
            self.assertTrue(page.locator(f'#{way_id}').is_visible(), way_id)
        self.assertLessEqual(page.evaluate('document.documentElement.scrollWidth'), 320)
        nojs.close()

        # With JS the questions reveal one way at a time and keep it in the hash.
        ctx = chrome.new_context(viewport={'width': 390, 'height': 844}, java_script_enabled=True)
        ctx.route('**/*', serve)
        page = ctx.new_page()
        page.goto(self.root + 'start/iphone.html')
        self.assertTrue(page.locator('.iphone-picker').is_visible())
        self.assertTrue(page.locator('[data-question="pc"]').is_visible())
        self.assertFalse(page.locator('[data-question="key"]').is_visible())
        self.assertEqual(page.locator('.iphone-way:visible').count(), 0)

        page.locator('[data-question="pc"] button[data-value="no"]').click()
        self.assertTrue(page.locator('[data-question="key"]').is_visible())
        page.locator('[data-question="key"] button[data-value="no"]').click()
        self.assertEqual(page.locator('.iphone-way:visible').count(), 1)
        self.assertTrue(page.locator('#sing-box').is_visible())
        self.assertTrue(page.url.endswith('#sing-box'))

        page.locator('#sing-box .iphone-next').click()
        self.assertEqual(page.locator('.iphone-way:visible').count(), 1)
        self.assertTrue(page.locator('#karing').is_visible())
        self.assertTrue(page.url.endswith('#karing'))
        page.locator('#karing .iphone-next').click()
        self.assertTrue(page.locator('#hiddify').is_visible())
        self.assertTrue(page.locator('#hiddify .iphone-next').is_hidden())
        self.assertTrue(page.locator('#hiddify .iphone-alt-link').is_visible())

        page.locator('[data-question="key"] button[data-value="yes"]').click()
        self.assertEqual(page.locator('.iphone-way:visible').count(), 1)
        self.assertTrue(page.locator('#own-key').is_visible())
        self.assertTrue(page.url.endswith('#own-key'))
        page.locator('#own-key .iphone-next').click()
        self.assertTrue(page.locator('#sing-box').is_visible())
        page.locator('#sing-box .iphone-next').click()
        self.assertTrue(page.locator('#karing').is_visible())
        page.locator('#karing .iphone-next').click()
        self.assertTrue(page.locator('#hiddify').is_visible())
        self.assertTrue(page.locator('#hiddify .iphone-next').is_hidden())
        self.assertTrue(page.locator('#hiddify .iphone-alt-link').is_visible())

        page.goto(self.root + 'start/iphone.html#karing')
        self.assertTrue(page.locator('#karing').is_visible())
        page.locator('#karing .iphone-next').click()
        self.assertTrue(page.locator('#hiddify').is_visible())
        page.locator('#hiddify .iphone-next').click()
        self.assertTrue(page.locator('#sing-box').is_visible())
        self.assertTrue(page.locator('#sing-box .iphone-next').is_hidden())
        self.assertTrue(page.locator('#sing-box .iphone-alt-link').is_visible())

        page.locator('.iphone-reset').click()
        page.locator('[data-question="pc"] button[data-value="yes"]').click()
        page.locator('[data-question="key"] button[data-value="no"]').click()
        self.assertTrue(page.locator('[data-question="open"]').is_visible())
        page.locator('[data-question="open"] button[data-value="browser"]').click()
        self.assertEqual(page.locator('.iphone-way:visible').count(), 1)
        self.assertTrue(page.locator('#wifi').is_visible())
        self.assertTrue(page.url.endswith('#wifi'))

        page.locator('[data-question="key"] button[data-value="yes"]').click()
        self.assertEqual(page.locator('.iphone-way:visible').count(), 1)
        self.assertTrue(page.locator('#own-key').is_visible())
        self.assertTrue(page.url.endswith('#own-key'))

        page.goto(self.root + 'start/iphone.ru.html#home-gateway')
        self.assertEqual(page.locator('.iphone-way:visible').count(), 1)
        self.assertTrue(page.locator('#home-gateway').is_visible())
        for width in (320, 390, 820, 1440):
            page.set_viewport_size({'width': width, 'height': 844})
            self.assertLessEqual(page.evaluate('document.documentElement.scrollWidth'), width, width)
        ctx.close()
        self.assertEqual(outside, [])

    def test_iphone_and_home_screen_pages_keep_the_selected_language(self):
        sitemap = (self.folder / 'sitemap.xml').read_text(encoding='utf-8')
        for stem in ('iphone', 'my'):
            names = {code: f'{stem}.html' if code == 'en' else f'{stem}.{code}.html' for code in self.directions}
            alternates = {code: self.root + name for code, name in names.items()}
            alternates['x-default'] = alternates['en']
            for code, name in names.items():
                with self.subTest(page=name):
                    page = self.pages[name]
                    self.assertEqual((page.lang, page.dir), (code, self.directions[code]))
                    self.assertEqual(page.alternates, alternates)
                    self.assertIn(f'<loc>{self.root}{name}</loc>', sitemap)
                    links = {item[0] for href in page.links if (item := self.local(name, href))}
                    self.assertLessEqual(set(names.values()), links)
                    if stem == 'iphone':
                        self.assertIn(name.replace('iphone', 'my'), links)
                        self.assertLessEqual({'ip-full', 'ip-smart', 'builtin', 'builtin-check'}, page.ids)
                    else:
                        manifest = 'assets/' + name.replace('.html', '.webmanifest')
                        self.assertTrue((self.folder / manifest).is_file())
                        self.assertIn(f'href="/{manifest}"', (self.folder / name).read_text(encoding='utf-8'))

    def test_vpn_check_built_pages(self):
        sitemap = (self.folder / 'sitemap.xml').read_text(encoding='utf-8')
        for code in self.directions:
            name = 'vpn-check.html' if code == 'en' else f'vpn-check.{code}.html'
            with self.subTest(page=name):
                self.assertIn(name, self.pages)
                page = self.pages[name]
                self.assertEqual(page.headings, 1, name)
                self.assertEqual(page.dir, self.directions[code], name)
                self.assertIn('x-default', page.alternates, name)
                self.assertIn(f'<loc>{self.root}{name}</loc>', sitemap)
                raw = (self.folder / name).read_text(encoding='utf-8')
                self.assertIn('https://www.cloudflare.com/cdn-cgi/trace', raw)

    @unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
    def test_vpn_check_interactive_privacy_and_errors(self):
        from playwright.sync_api import sync_playwright

        trace_mode = {'kind': 'ok', 'body': 'fl=1\nip=198.51.100.77\nloc=DE\n', 'status': 200}
        external_hits = []

        by_kind = []            # What a site sees over IPv4 when it sees IPv6 first.
        def serve(route):
            url = route.request.url
            if url == 'https://1.1.1.1/cdn-cgi/trace' and by_kind:
                return route.fulfill(body=by_kind[0], content_type='text/plain', headers={'Access-Control-Allow-Origin': '*'})
            if url == 'https://www.cloudflare.com/cdn-cgi/trace':
                external_hits.append(url)
                if trace_mode['kind'] == 'fail':
                    return route.abort('connectionfailed')
                if trace_mode['kind'] == 'status':
                    return route.fulfill(status=trace_mode['status'], body='refused', headers={'Access-Control-Allow-Origin': '*'})
                return route.fulfill(body=trace_mode['body'], content_type='text/plain', headers={'Access-Control-Allow-Origin': '*'})
            found = self.local('', url)
            path = self.folder / found[0] if found else None
            if path and path.is_file():
                return route.fulfill(body=path.read_bytes(), content_type=TYPES.get(path.suffix, 'application/octet-stream'))
            external_hits.append(url)
            route.abort()

        mock_rtc = """
        window.RTCPeerConnection = function() {
          this.onicecandidate = null;
          this.createDataChannel = () => {};
          this.close = () => {};
          this.createOffer = () => Promise.resolve({});
          this.setLocalDescription = () => {
            setTimeout(() => {
              if (this.onicecandidate) {
                this.onicecandidate({ candidate: { address: '203.0.113.55', candidate: 'candidate:1 1 udp 1 203.0.113.55 50000 typ srflx' } });
                this.onicecandidate({ candidate: null });
              }
            }, 10);
            return Promise.resolve();
          };
        };
        """

        chrome = self.enterContext(sync_playwright()).chromium.launch(channel='chrome', headless=True)
        self.addCleanup(chrome.close)

        # No-JS fallback shows trace link and hides interactive button.
        nojs = chrome.new_context(viewport={'width': 390, 'height': 844}, java_script_enabled=False)
        nojs.route('**/*', serve)
        p_nojs = nojs.new_page()
        p_nojs.goto(self.root + 'vpn-check.html')
        self.assertEqual(p_nojs.locator('.vc-noscript').count(), 2)
        self.assertEqual(p_nojs.locator('.vc-interactive').count(), 2)
        for area, link in (('.vc-bench', 'https://www.cloudflare.com/cdn-cgi/trace'),
                           ('#vc-deep', 'https://bash.ws/dnsleak')):
            self.assertTrue(p_nojs.locator(f'{area} .vc-noscript a[href="{link}"]').is_visible())
            self.assertFalse(p_nojs.locator(f'{area} .vc-interactive').is_visible())
        self.assertEqual(external_hits, [])
        nojs.close()

        # Interactive flow: zero requests on load, check, mask/reveal, WebRTC leak, self-check, errors.
        ctx = chrome.new_context(viewport={'width': 1440, 'height': 900}, timezone_id='Europe/Warsaw')
        ctx.route('**/*', serve)
        page = ctx.new_page()
        page.add_init_script(mock_rtc)
        errors = []
        page.on('pageerror', lambda exc: errors.append(str(exc)))
        page.goto(self.root + 'vpn-check.ru.html')
        page.wait_for_load_state('networkidle')
        self.assertEqual(external_hits, [])
        self.assertFalse(page.locator('#vc-results').is_visible())

        page.locator('#vc-start').click()
        page.locator('#vc-results:not([hidden])').wait_for()
        self.assertEqual(external_hits, ['https://www.cloudflare.com/cdn-cgi/trace'])
        self.assertEqual(page.locator('#vc-country-code').inner_text(), 'DE')
        self.assertEqual(page.locator('#vc-ip').inner_text(), '198.51.•••.•••')
        page.locator('#vc-ip-toggle').click()
        self.assertEqual(page.locator('#vc-ip').inner_text(), '198.51.100.77')
        page.locator('#vc-ip-toggle').click()
        self.assertEqual(page.locator('#vc-ip').inner_text(), '198.51.•••.•••')
        self.assertIn('Не совпадает', page.locator('#vc-tz-verdict').inner_text())
        self.assertTrue(page.locator('#vc-rtc-extra').is_visible())
        self.assertEqual(page.locator('#vc-rtc-ip').inner_text(), '203.0.•••.•••')
        page.locator('#vc-rtc-toggle').click()
        self.assertEqual(page.locator('#vc-rtc-ip').inner_text(), '203.0.113.55')
        page.locator('#vc-ans-no').click()
        answer_no = page.locator('#vc-answer-text').inner_text()
        self.assertTrue(answer_no.strip())
        self.assertNotIn('вы защищены', answer_no.lower())
        page.locator('#vc-ans-yes').click()
        self.assertIn('вашу страну', page.locator('#vc-answer-text').inner_text())

        # A line with both kinds: sites see IPv6, WebRTC names the IPv4 address of the same line. That is no leak.
        usual = trace_mode['body']
        for seen, leak in (('203.0.113.55', False), ('198.51.100.9', True)):
            trace_mode['body'], by_kind[:] = 'ip=2001:db8:1:2::5\nloc=DE\n', [f'ip={seen}\nloc=DE\n']
            page.locator('#vc-start').click()
            page.wait_for_function("document.getElementById('vc-ip').textContent.startsWith('2001')")
            page.locator('#vc-results:not([hidden])').wait_for()
            self.assertEqual(page.locator('#vc-rtc-extra').is_visible(), leak, seen)
        trace_mode['body'] = usual
        by_kind.clear()

        for name in ('vpn-check.html', 'vpn-check.ru.html', 'vpn-check.ar.html', 'vpn-check.fa.html'):
            page.goto(self.root + name)
            page.locator('#vc-start').click()
            page.locator('#vc-results:not([hidden])').wait_for()
            for width in (1440, 820, 390):
                page.set_viewport_size({'width': width, 'height': 900})
                for theme in ('light', 'dark'):
                    page.emulate_media(color_scheme=theme)
                    self.assertLessEqual(page.evaluate('document.documentElement.scrollWidth'), width, f'{name} {width} {theme}')

        # HTTP 503 refusal and network error messages.
        page.goto(self.root + 'vpn-check.ru.html')
        trace_mode.update(kind='status', status=503)
        page.locator('#vc-start').click()
        page.locator('#vc-status.is-error').wait_for()
        self.assertIn('503', page.locator('#vc-status-text').inner_text())
        trace_mode.update(kind='fail')
        page.locator('#vc-start').click()
        page.locator('#vc-status-text').filter(has_text='Не удалось связаться').wait_for()
        self.assertEqual(errors, [])
        ctx.close()


if __name__ == '__main__':
    unittest.main()
