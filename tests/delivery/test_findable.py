"""SEO and findability checks for Proxy Workbench docs site (all 24 languages).

Source checks run directly on docs/. Built-site checks run when
PROXY_WORKBENCH_SITE points to a built Jekyll output directory.
"""
from collections import defaultdict
from html.parser import HTMLParser
import json
import os
from pathlib import Path
import re
import struct
import unittest
from urllib.parse import unquote, urljoin, urlsplit

from proxy_workbench.workspace.yaml import loads_own_texts


ROOT = Path(__file__).resolve().parents[2]
DOCS = ROOT / 'docs'
TEXTS = DOCS / '_data' / 'site'
OUTSIDE = re.compile(
    r'''(?:src|srcset|action)=["']\s*(?:https?:)?//|@import|url\((?!#|%23)|'''
    r'''<link[^>]+rel=["'](?:stylesheet|preload|preconnect)[^>]+href=["']\s*(?:https?:)?//''',
    re.I,
)
INCLUDE_VALUE = r'''(?:"(?:[^"\\]|\\.)*"|'(?:[^'\\]|\\.)*'|[\w.-]+)'''
INCLUDE_TAG = re.compile(rf'\{{%-?\s*include(?:_cached)?\s+[\w./-]+(?:\s+[\w-]+\s*=\s*{INCLUDE_VALUE})*\s*-?%\}}')
MAIN_PAGES = ('index', 'open', 'proxies', 'features', 'download', 'guides', 'try', 'servers', 'vpn-check')


def image_size(path: Path):
    data = path.read_bytes()
    if data[:4] == b'RIFF' and data[8:12] == b'WEBP':
        chunk = data[12:16]
        if chunk == b'VP8 ':
            w, h = struct.unpack('<HH', data[26:30])
            return w & 0x3fff, h & 0x3fff
        if chunk == b'VP8L':
            bits = struct.unpack('<I', data[21:25])[0]
            return (bits & 0x3fff) + 1, ((bits >> 14) & 0x3fff) + 1
        if chunk == b'VP8X':
            w = 1 + int.from_bytes(data[24:27], 'little')
            h = 1 + int.from_bytes(data[27:30], 'little')
            return w, h
    if data[:8] == b'\x89PNG\r\n\x1a\n':
        return struct.unpack('>II', data[16:24])
    return None


class FindablePage(HTMLParser):
    def __init__(self, text):
        super().__init__()
        self.lang = ''
        self.dir = ''
        self.title = ''
        self._in_title = False
        self._in_ld = False
        self._ld_buf = ''
        self.ld_raw = []
        self.meta = []
        self.canonical = []
        self.alternates = {}
        self.dup_alternates = []
        self.imgs = []
        self.crumb_html = False
        self.crumb_links = []
        self.crumb_current = False
        self._in_crumb = False
        self.pager_links = set()
        self._in_pager = False
        self.related_links = []
        self.related_heading = ''
        self._in_related = False
        self._in_related_h2 = False
        self._in_menu_langs = False
        self.menu_langs_offers = 0
        self.feed(text)

    def handle_starttag(self, tag, attrs):
        d = dict(attrs)
        cls = (d.get('class') or '').split()
        if tag == 'html':
            self.lang = d.get('lang', '')
            self.dir = d.get('dir', '')
        elif tag == 'title':
            self._in_title = True
        elif tag == 'script' and d.get('type') == 'application/ld+json':
            self._in_ld = True
            self._ld_buf = ''
        elif tag == 'meta':
            key = d.get('name') or d.get('property') or ''
            if key:
                self.meta.append((key, d.get('content', '')))
        elif tag == 'link':
            rel = (d.get('rel') or '').split()
            if 'canonical' in rel:
                self.canonical.append(d.get('href', ''))
            if 'alternate' in rel and d.get('hreflang'):
                hl = d['hreflang']
                if hl in self.alternates:
                    self.dup_alternates.append((hl, d.get('href', '')))
                self.alternates[hl] = d.get('href', '')
        elif tag == 'img':
            self.imgs.append(d)
        elif tag == 'nav':
            if 'crumb' in cls:
                self.crumb_html = True
                self._in_crumb = True
            if 'doc-pager' in cls:
                self._in_pager = True
            if 'doc-related' in cls:
                self._in_related = True
        elif tag == 'details' and 'site-menu-langs' in cls:
            self._in_menu_langs = True
        elif tag == 'h2' and self._in_related:
            self._in_related_h2 = True
        elif tag == 'span' and self._in_crumb and d.get('aria-current') == 'page':
            self.crumb_current = True
        elif tag == 'a' and d.get('href'):
            if self._in_crumb:
                self.crumb_links.append(d['href'])
            if self._in_pager:
                self.pager_links.add(d['href'])
            if self._in_related:
                self.related_links.append(d['href'])
            if self._in_menu_langs and 'data-offer' in d:
                self.menu_langs_offers += 1

    def handle_data(self, data):
        if self._in_title:
            self.title += data
        if self._in_ld:
            self._ld_buf += data
        if self._in_related_h2:
            self.related_heading += data

    def handle_endtag(self, tag):
        if tag == 'title':
            self._in_title = False
        elif tag == 'script' and self._in_ld:
            self._in_ld = False
            self.ld_raw.append(self._ld_buf.strip())
        elif tag == 'nav':
            self._in_crumb = False
            self._in_pager = False
            self._in_related = False
        elif tag == 'details':
            self._in_menu_langs = False
        elif tag == 'h2':
            self._in_related_h2 = False

    def meta_first(self, key):
        for k, v in self.meta:
            if k == key:
                return v
        return ''

    def meta_all(self, key):
        return [v for k, v in self.meta if k == key]


class FindableSourceTests(unittest.TestCase):
    def test_robots_txt_allows_crawling_and_keeps_noindex_readable(self):
        robots = (DOCS / 'robots.txt').read_text(encoding='utf-8')
        self.assertIn('User-agent: *', robots)
        self.assertIn('Allow: /', robots)
        self.assertIn('Disallow: /demo.html', robots)
        self.assertIn('Sitemap: https://proxyworkbench.com/sitemap.xml', robots)
        for noindex_page in ('guide.html', 'guide.ru.html', 'vpn-preview.ru.html', 'no-key'):
            self.assertNotIn(f'Disallow: /{noindex_page}', robots)

    def test_config_marks_legacy_and_moved_stubs_noindex_with_canonical(self):
        cfg = loads_own_texts((DOCS / '_config.yml').read_bytes())
        by_path = {entry['scope']['path']: entry['values'] for entry in cfg['defaults'] if 'path' in entry['scope']}
        self.assertEqual(by_path['demo.html'].get('sitemap'), False)
        for legacy, target in (
            ('program/guide.md', '/manual.en.html'),
            ('program/guide.ru.md', '/manual.ru.html'),
            ('development/vpn-preview.ru.md', None),
        ):
            self.assertEqual(by_path[legacy]['sitemap'], False, legacy)
            self.assertEqual(by_path[legacy]['noindex'], True, legacy)
            if target:
                self.assertEqual(by_path[legacy]['canonical_url'], target, legacy)
        for stub in sorted((DOCS / 'start').glob('no-key*.md')):
            rel = stub.relative_to(DOCS).as_posix()
            self.assertIn(rel, by_path, rel)
            self.assertEqual(by_path[rel]['sitemap'], False, rel)
            self.assertEqual(by_path[rel]['noindex'], True, rel)
            expected_canon = '/start/connect.html' if stub.name == 'no-key.md' else f"/start/connect.{stub.stem.split('.', 1)[1]}.html"
            self.assertEqual(by_path[rel]['canonical_url'], expected_canon, rel)

    def test_layouts_and_includes_follow_jekyll_grammar_and_seo_rules(self):
        files = [
            DOCS / '_layouts/base.html',
            DOCS / '_layouts/doc.html',
            DOCS / '_layouts/home.html',
            DOCS / '_includes/header.html',
            DOCS / '_includes/header-frame.html',
            DOCS / '_includes/page-rows.html',
            DOCS / '_includes/doc-links.html',
            DOCS / '_includes/shot.html',
            DOCS / '_includes/indexable-paths.html',
            DOCS / '_includes/img-dims.html',
            DOCS / '_includes/schema.html',
            DOCS / '_includes/folder-docs.html',
            DOCS / '_includes/related.html',
        ]
        for path in files:
            text = path.read_text(encoding='utf-8')
            with self.subTest(file=path.name):
                self.assertNotRegex(text, OUTSIDE)
                for found in re.findall(r'\{%-?\s*include(?:_cached)?\s.*?%\}', text):
                    self.assertIsNotNone(INCLUDE_TAG.fullmatch(found), f'{path.name}: {found}')

        base = (DOCS / '_layouts/base.html').read_text(encoding='utf-8')
        self.assertIn('normalize_whitespace', base)
        self.assertNotIn('strip_newlines', base)
        self.assertIn('indexable-paths.html', base)
        self.assertIn('{% include schema.html %}', base)
        self.assertIn('og:locale:alternate', base)
        self.assertIn('og:image:type', base)
        self.assertIn('<meta property="og:url" content="{{ canonical }}">', base)
        for tw in ('twitter:card', 'twitter:title', 'twitter:description', 'twitter:image', 'twitter:image:alt'):
            self.assertIn(f'name="{tw}"', base)

        schema = (DOCS / '_includes/schema.html').read_text(encoding='utf-8')
        for forbidden in ('AggregateRating', 'ratingValue', '"Review"', 'reviewCount'):
            self.assertNotIn(forbidden, schema)
        for allowed in ('SoftwareApplication', 'WebSite', 'BreadcrumbList', 'HowTo', 'FAQPage'):
            self.assertIn(allowed, schema)


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_SITE'), 'needs a built site')
class FindableBuiltSiteTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folder = Path(os.environ['PROXY_WORKBENCH_SITE'])
        cls.cfg = loads_own_texts((DOCS / '_config.yml').read_bytes())
        cls.root = cls.cfg['url'] + cls.cfg['baseurl'] + '/'
        cls.lang_codes = [item['code'] for item in cls.cfg['languages']]
        cls.lang_set = set(cls.lang_codes)
        cls.pages = {}
        for path in sorted(cls.folder.rglob('*.html')):
            rel = path.relative_to(cls.folder).as_posix()
            cls.pages[rel] = FindablePage(path.read_text(encoding='utf-8'))
        cls.noindex = {
            rel for rel, p in cls.pages.items()
            if 'noindex' in p.meta_first('robots') or rel == 'demo.html'
        }
        cls.indexable = {rel for rel in cls.pages if rel not in cls.noindex}
        sitemap = (cls.folder / 'sitemap.xml').read_text(encoding='utf-8')
        cls.sitemap_locs = re.findall(r'<loc>([^<]+)</loc>', sitemap)
        cls.sitemap_rels = {(loc.removeprefix(cls.root) or 'index.html') for loc in cls.sitemap_locs}
        cls.ld_parsed = {}
        for rel, p in cls.pages.items():
            parsed = []
            for raw in p.ld_raw:
                parsed.append(json.loads(raw))
            cls.ld_parsed[rel] = parsed

    def local(self, page, link):
        address = urljoin(self.root + page, link)
        if not address.startswith(self.root):
            return None
        parts = urlsplit(address)
        name = unquote(parts.path.removeprefix(urlsplit(self.root).path)) or 'index.html'
        return name, unquote(parts.fragment)

    def types_of(self, rel):
        out = set()
        for obj in self.ld_parsed[rel]:
            t = obj.get('@type')
            if isinstance(t, list):
                out.update(t)
            elif isinstance(t, str):
                out.add(t)
        return out

    def blocks_of(self, rel, schema_type):
        res = []
        for obj in self.ld_parsed[rel]:
            t = obj.get('@type')
            if t == schema_type or (isinstance(t, list) and schema_type in t):
                res.append(obj)
        return res

    def test_sitemap_matches_indexable_pages_exactly(self):
        self.assertEqual(len(self.sitemap_locs), len(self.sitemap_rels))
        self.assertEqual(self.noindex & self.sitemap_rels, set())
        self.assertEqual(self.indexable - self.sitemap_rels, set())
        self.assertEqual(self.sitemap_rels - self.indexable, set())
        for name in ('404.html', 'demo.html', 'guide.html', 'guide.ru.html', 'vpn-preview.ru.html', 'start/no-key.html', 'start/no-key.ru.html'):
            self.assertNotIn(name, self.sitemap_rels, name)

    def test_canonical_and_hreflang_across_all_24_languages(self):
        stem_groups = defaultdict(list)
        for rel in self.indexable:
            base = rel.removesuffix('.html')
            parts = base.rsplit('.', 1)
            if len(parts) == 2 and parts[1] in self.lang_set:
                stem, code = parts[0], parts[1]
            else:
                stem, code = base, 'en'
            stem_groups[stem].append((code, rel))

        for rel in self.indexable:
            p = self.pages[rel]
            expected = self.root if rel == 'index.html' else self.root + rel
            with self.subTest(page=rel, check='canonical'):
                self.assertEqual(p.canonical, [expected])
                self.assertEqual(p.dup_alternates, [])
            if p.alternates:
                self.assertEqual(p.alternates.get(p.lang), expected, rel)
                self.assertIn('x-default', p.alternates, rel)
                for hl, href in p.alternates.items():
                    target = href.removeprefix(self.root) or 'index.html'
                    self.assertIn(target, self.indexable, f'{rel} -> {hl}: {target}')
                    self.assertEqual(self.pages[target].alternates, p.alternates, f'{rel} vs {target}')

        for rel in self.noindex:
            self.assertEqual(self.pages[rel].alternates, {}, f'noindex has hreflang: {rel}')

        for stem, items in sorted(stem_groups.items()):
            if len(items) > 1:
                for code, rel in items:
                    self.assertGreaterEqual(len(self.pages[rel].alternates), len(items) + 1, f'{stem}: {rel}')

        for name in MAIN_PAGES:
            base = 'index.html' if name == 'index' else f'{name}.html'
            self.assertEqual(len(self.pages[base].alternates), len(self.lang_codes) + 1, base)

    def test_unique_titles_and_clean_descriptions(self):
        seen_titles = {}
        seen_descs = {}
        home_descs = {
            self.pages[rel].meta_first('description')
            for rel in self.indexable
            if rel == 'index.html' or re.fullmatch(r'index\.[a-z]{2}(?:-[A-Z]{2})?\.html', rel)
        }
        for rel in sorted(self.indexable):
            p = self.pages[rel]
            title = p.title.strip()
            desc = p.meta_first('description').strip()
            self.assertTrue(title, rel)
            self.assertTrue(desc, rel)
            self.assertEqual(title.count('Proxy Workbench'), 1, f'{rel}: {title}')
            tk = (p.lang, title)
            dk = (p.lang, desc)
            self.assertNotIn(tk, seen_titles, f'dup title {rel} vs {seen_titles.get(tk)}')
            self.assertNotIn(dk, seen_descs, f'dup desc {rel} vs {seen_descs.get(dk)}')
            seen_titles[tk] = rel
            seen_descs[dk] = rel
            if rel != 'index.html' and not re.fullmatch(r'index\.[a-z]{2}(?:-[A-Z]{2})?\.html', rel):
                self.assertNotIn(desc, home_descs, f'home fallback desc on {rel}')

        self.assertEqual(self.pages['try.kk.html'].title.count('Proxy Workbench'), 1)
        for sample, bad_glued in (
            ('hiddify-android.html', 'carriesHTTPS'),
            ('allowlist-from-usage.html', 'job.The'),
            ('app-routes.html', 'одноголичного'),
            ('corporate-ca.html', 'HTTPS-сервис,начните'),
            ('download-tools.html', 'withGNU'),
        ):
            desc = self.pages[sample].meta_first('description')
            self.assertNotIn(bad_glued, desc, f'{sample}: {desc}')

    def test_honest_schema_org_markup(self):
        for rel in sorted(self.indexable):
            raw_joined = '\n'.join(self.pages[rel].ld_raw)
            self.assertTrue(self.ld_parsed[rel], f'missing JSON-LD: {rel}')
            for forbidden in ('AggregateRating', 'ratingValue', '"Review"', 'reviewCount'):
                self.assertNotIn(forbidden, raw_joined, rel)
            is_home = rel == 'index.html' or re.fullmatch(r'index\.[a-z]{2}(?:-[A-Z]{2})?\.html', rel)
            is_dl = rel == 'download.html' or re.fullmatch(r'download\.[a-z]{2}(?:-[A-Z]{2})?\.html', rel)
            types = self.types_of(rel)
            if is_home:
                self.assertIn('WebSite', types, rel)
                self.assertIn('SoftwareApplication', types, rel)
            elif is_dl:
                self.assertIn('SoftwareApplication', types, rel)
                self.assertIn('BreadcrumbList', types, rel)
            else:
                self.assertIn('BreadcrumbList', types, rel)
                bc = self.blocks_of(rel, 'BreadcrumbList')[0]['itemListElement']
                self.assertGreaterEqual(len(bc), 2, rel)

        for rel in ('start/connect.html', 'start/connect.ru.html', 'start/allowed-sites-only.ar.html', 'open.html', 'proxies.html'):
            howtos = self.blocks_of(rel, 'HowTo')
            self.assertEqual(len(howtos), 1, rel)
            self.assertGreaterEqual(len(howtos[0]['step']), 2, rel)

        for rel in ('start/is-it-safe.html', 'start/choose.html'):
            self.assertNotIn('HowTo', self.types_of(rel), rel)
            self.assertNotIn('FAQPage', self.types_of(rel), rel)

        for rel in ('gateway-daily.html', 'gateway-daily.ru.html', 'start/home-gateway.html'):
            faqs = self.blocks_of(rel, 'FAQPage')
            self.assertEqual(len(faqs), 1, rel)
            self.assertGreaterEqual(len(faqs[0]['mainEntity']), 2, rel)

        self.assertNotIn('FAQPage', self.types_of('start/connect.html'))

    def test_breadcrumbs_and_related_links(self):
        doc_samples = (
            ('start/connect.html', 'Related guides'),
            ('start/connect.ru.html', 'Рядом по теме'),
            ('start/allowed-sites-only.ar.html', 'أدلة ذات صلة'),
            ('start/connect.ja.html', '関連ガイド'),
            ('start/connect.de.html', 'Verwandte Anleitungen'),
        )
        for rel, heading in doc_samples:
            p = self.pages[rel]
            self.assertTrue(p.crumb_html, rel)
            self.assertTrue(p.crumb_current, rel)
            self.assertGreaterEqual(len(p.crumb_links), 3, rel)
            self.assertEqual(p.related_heading.strip(), heading, rel)
            self.assertTrue(1 <= len(p.related_links) <= 4, (rel, p.related_links))

        for rel in sorted(self.indexable):
            p = self.pages[rel]
            if not p.related_links:
                continue
            self.assertLessEqual(len(p.related_links), 4, rel)
            for href in p.related_links:
                self.assertNotIn(href, p.pager_links, f'{rel}: dup pager link {href}')
                found = self.local(rel, href)
                self.assertIsNotNone(found, f'{rel}: external related {href}')
                target, _ = found
                self.assertNotEqual(target, rel, f'{rel}: self related')
                self.assertIn(target, self.pages, f'{rel}: broken related {href}')

    def test_images_have_dimensions_loading_and_lcp_hints(self):
        size_cache = {}
        for rel in sorted(self.indexable):
            p = self.pages[rel]
            self.assertEqual(p.menu_langs_offers, 0, f'duplicate data-offer in mobile menu: {rel}')
            for img in p.imgs:
                src = img.get('src', '')
                with self.subTest(page=rel, src=src):
                    self.assertTrue(img.get('width'), 'missing width')
                    self.assertTrue(img.get('height'), 'missing height')
                    self.assertIn(img.get('loading'), ('lazy', 'eager'), 'missing loading')
                    self.assertEqual(img.get('decoding'), 'async', 'missing decoding')
                    found = self.local(rel, src)
                    if found and not src.startswith('data:'):
                        fp = self.folder / found[0]
                        self.assertTrue(fp.is_file(), f'missing image file: {fp}')
                        if fp not in size_cache:
                            size_cache[fp] = image_size(fp)
                        dims = size_cache[fp]
                        if dims:
                            w, h = int(img['width']), int(img['height'])
                            actual_r = dims[0] / dims[1]
                            decl_r = w / h
                            self.assertAlmostEqual(decl_r, actual_r, delta=0.05, msg=f'{src}: decl {w}x{h} vs actual {dims}')

        for home_rel in ('index.html', 'index.ru.html', 'index.ar.html'):
            orb_off = next(i for i in self.pages[home_rel].imgs if 'button-off.webp' in i.get('src', ''))
            orb_on = next(i for i in self.pages[home_rel].imgs if 'button-on.webp' in i.get('src', ''))
            self.assertEqual(orb_off.get('fetchpriority'), 'high', home_rel)
            self.assertEqual(orb_off.get('loading'), 'eager', home_rel)
            self.assertEqual(orb_on.get('loading'), 'lazy', home_rel)

        for hero_rel in ('open.html', 'open.ru.html', 'proxies.html'):
            eager = [i for i in self.pages[hero_rel].imgs if i.get('loading') == 'eager']
            self.assertTrue(any(i.get('fetchpriority') == 'high' for i in eager), hero_rel)

    def test_social_preview_metadata_complete(self):
        preview = self.folder / 'assets/social-preview.png'
        self.assertEqual(image_size(preview), (1280, 640))
        required_og = ('og:type', 'og:site_name', 'og:locale', 'og:url', 'og:title', 'og:description',
                       'og:image', 'og:image:type', 'og:image:width', 'og:image:height', 'og:image:alt')
        required_tw = ('twitter:card', 'twitter:title', 'twitter:description', 'twitter:image', 'twitter:image:alt')
        for rel in sorted(self.indexable):
            p = self.pages[rel]
            for key in (*required_og, *required_tw):
                self.assertTrue(p.meta_first(key), f'{rel}: missing {key}')
            self.assertEqual(p.meta_first('og:url'), p.canonical[0], rel)
            self.assertEqual(p.meta_first('og:image:type'), 'image/png', rel)
            if len(p.alternates) > 1:
                self.assertTrue(p.meta_all('og:locale:alternate'), f'{rel}: missing og:locale:alternate')
