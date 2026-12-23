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
from proxy_workbench.workspace.yaml import loads_yaml


ROOT = Path(__file__).resolve().parents[2]
DOCS = ROOT / 'docs'
TEXTS = DOCS / '_data' / 'site'
PAGES = {'index': 'home', 'open': 'open', 'proxies': 'proxies', 'features': 'features',
         'download': 'download', 'guides': 'guides', 'try': 'try'}
# Fields that name a page, a section or a picture. They are the same in every language.
FIXED = {'id', 'path', 'also', 'shot', 'update_path', 'update_anchor'}
OUTSIDE = re.compile(r'''(?:src|srcset|action)=["']\s*(?:https?:)?//|@import|url\((?!#|%23)|'''
                     r'''<link[^>]+rel=["'](?:stylesheet|preload|preconnect)[^>]+href=["']\s*(?:https?:)?//''', re.I)
TYPES = {'.html': 'text/html; charset=utf-8', '.css': 'text/css', '.js': 'text/javascript', '.png': 'image/png'}
FEATURE_STATES = {'released', 'next', 'simulated_only'}


def load(path):
    return loads_yaml(path.read_bytes())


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
    return any((DOCS / name).is_file() for name in names)


class SiteSources(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.config = load(DOCS / '_config.yml')
        cls.languages = {path.stem: load(path) for path in sorted(TEXTS.glob('*.yml'))}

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
                    self.assertLessEqual(set(re.findall(r'\{\w+\}', text)), {'{version}', '{sources}'}, trail)

    def test_every_language_has_every_page(self):
        for code in self.languages:
            for page, key in PAGES.items():
                name = f'{page}.html' if code == 'en' else f'{page}.{code}.html'
                if name == 'guides.html':       # The English list opens the older guides.md.
                    self.assertTrue((DOCS / 'guides.md').is_file())
                    continue
                with self.subTest(page=name):
                    fields = front_matter(DOCS / name)
                    self.assertEqual((fields['lang'], fields['key']), (code, key))
                    self.assertTrue((DOCS / '_layouts' / f'{fields["layout"]}.html').is_file())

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
            for page, early in data.get('before', {}).items():
                with self.subTest(code=code, before=page):
                    self.assertLessEqual(len(early.get('title', '')), 85)
                    self.assertLessEqual(len(early.get('description', '')), 175)
        self.assertEqual(len(seen), 2 * len(PAGES) * len(self.languages))

    def test_nothing_is_promised_before_its_release(self):
        """Until next_since is out, the pages say first what the published version does."""
        note = (DOCS / '_includes/next-note.html').read_text(encoding='utf-8')
        self.assertIn('{%- unless next_out -%}', note)
        self.assertIn('{{ repo }}/releases', note)
        now, coming = (tuple(map(int, self.config['release'][name].split('.'))) for name in ('version', 'next_since'))
        if now >= coming:
            self.skipTest('that version is out, the texts may be deleted')
        for code, data in self.languages.items():
            before = data['before']
            with self.subTest(code=code):
                self.assertTrue({'title', 'description', 'heading', 'heading_2', 'lead', 'install'} <= set(before['home']))
                for text in (before['home']['install'], before['download']['lead'], before['download']['android'],
                             data['common']['next_note']):
                    self.assertIn('{version}', text)
                self.assertIn('Trojan/TLS', before['download']['android'])
        page = (DOCS / '_layouts/open.html').read_text(encoding='utf-8')
        button = page.index('path="download"')
        self.assertIn('{% if next_out %}', page[:button])
        self.assertIn('next-note.html', page[button:page.index('</section>')])

    def test_the_two_parts_have_one_name_each(self):
        for code, data in self.languages.items():
            with self.subTest(code=code):
                self.assertEqual(set(data['jobs']), {'open', 'proxies'})
        for name in ('_includes/header.html', '_includes/guides-index.html', '_layouts/home.html', '_layouts/features.html'):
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

    def test_named_pages_exist(self):
        for code, data in self.languages.items():
            for trail, text in texts(data):
                field = trail.rsplit('.', 1)[-1]
                if field in {'path', 'also', 'setup_path', 'update_path', 'android_path'} and text != 'ask':
                    self.assertTrue(target_exists(text, code), f'{code} {trail}: {text}')
                if field == 'shot':
                    self.assertTrue((DOCS / f'assets/screenshots/{text}-dark.png').is_file(), text)

    def test_version_and_sources_come_from_the_product(self):
        release = self.config['release']
        self.assertEqual(release['version'], PRODUCT_VERSION)
        catalog = json.loads((ROOT / 'proxy_workbench/source-catalog.json').read_text(encoding='utf-8'))
        self.assertEqual(release['sources'], sum(item['enabled_by_default'] for item in catalog['sources']))
        shared = ROOT / 'packaging/readme/common.yml'
        if shared.is_file():
            readme = load(shared)
            self.assertEqual(release['next_since'], readme['open_internet_since'])
            self.assertEqual(self.config['languages'], readme['languages'])

    def test_nothing_is_loaded_from_another_site(self):
        files = [*DOCS.glob('*.html'), *(DOCS / '_layouts').glob('*.html'), *(DOCS / '_includes').glob('*.html'),
                 DOCS / 'site.css', DOCS / 'roadmap.css', DOCS / 'demo.css']
        for path in files:
            with self.subTest(path=path.name):
                self.assertNotRegex(path.read_text(encoding='utf-8'), OUTSIDE)

    def test_old_sections_of_the_home_page_stay(self):
        home = (DOCS / '_layouts/home.html').read_text(encoding='utf-8')
        for anchor in ('install', 'vpn', 'api', 'workflow', 'workspace', 'documentation'):
            self.assertEqual(home.count(f'id="{anchor}"'), 1, anchor)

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
        # The files of the next release appear only together with it.
        coming = ''.join(re.findall(r'\{%-? if next_out -?%\}(.*?)\{%', page, re.S))
        names = re.findall(r'\{\{ files \}\}([^"]+)"', page)
        self.assertGreater(len(names), 8)
        for name in names:
            with self.subTest(name=name):
                if 'AppImage' in name and f'}}}}{name}"' in coming:
                    continue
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
        page = re.sub(r'\{%-? if next_out -?%\}.*?\{%-? endif -?%\}', '', page, flags=re.S)
        linked = {name.replace('{{ version }}', PRODUCT_VERSION) for name in re.findall(r'\{\{ files \}\}([^"]+)"', page)}
        self.assertLessEqual({name for name in linked if not name.endswith(('.sha256', 'SHA256SUMS'))}, names)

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
        page = (DOCS / 'roadmap.html').read_text(encoding='utf-8')
        self.assertIn('layout: base', page)
        for part in ('id="items"', 'id="search"', 'id="rows"', '"roadmap-data.js"', '"roadmap.js"'):
            self.assertIn(part, page)

    def test_functions_follow_the_contract_of_the_page(self):
        path = DOCS / '_data/features.yml'
        if not path.is_file():
            self.skipTest('docs/_data/features.yml is not written yet, the page shows its short lists')
        data = load(path)
        groups = [group['id'] for group in data['groups']]
        self.assertEqual(len(groups), len(set(groups)))
        ids = [item['id'] for item in data['functions']]
        self.assertEqual(len(ids), len(set(ids)))
        for item in data['functions']:
            with self.subTest(id=item['id']):
                self.assertIn(item['entrance'], {'open', 'proxies', 'both'})
                self.assertIn(item['group'], groups)
                self.assertIn(item['status'], FEATURE_STATES)
                for code in self.languages:
                    self.assertTrue(item['title'][code].strip() and item['benefit'][code].strip())


class Page(HTMLParser):
    def __init__(self, text):
        super().__init__()
        self.links, self.ids, self.alternates, self.meta, self.title, self.lang = [], set(), {}, {}, '', ''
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
        cls.own = [f'{page}.html' if code == 'en' else f'{page}.{code}.html' for code in codes for page in PAGES]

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
                    self.assertEqual(page.locator('label[for=picked]').is_visible(), script)
                    self.assertEqual(page.locator('.sums').is_visible(), not script)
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


if __name__ == '__main__':
    unittest.main()
