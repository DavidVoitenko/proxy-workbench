# SPDX-License-Identifier: GPL-3.0-only
"""Guide search index, website search behavior, anchor integrity, and Chrome checks."""
from __future__ import annotations

from functools import partial
import gzip
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import re
import runpy
import subprocess
import tempfile
import threading
import unittest

from proxy_workbench.workspace.yaml import loads_own_texts

ROOT = Path(__file__).resolve().parents[2]
DOCS = ROOT / 'docs'
OUT = DOCS / 'assets' / 'guides'
INDEX_MOD = runpy.run_path(str(ROOT / 'packaging/guide_index.py'))

# (query, expected guide slug among top 3)
PHRASES = {
    'ru': [
        ('телевизор самсунг', 'tv-samsung-lg'),
        ('ютуб', 'video-services'),
        ('не подключается', 'it-does-not-work'),
        ('не открывается сайт', 'site-does-not-open'),
        ('вайфай в отеле', 'hotel-wifi'),
        ('дискорд голосовой чат', 'discord'),
        ('плейстейшн', 'playstation'),
        ('свитч', 'nintendo-switch'),
        ('айфон', 'phone-iphone'),
        ('лагает высокий пинг', 'free-vpn-for-games'),
        ('удалить программу', 'remove-the-app'),
        ('бесплатно без регистрации', 'no-account-no-ads'),
        ('безопасно ли для банка', 'is-it-safe'),
        ('медленно работает', 'check-connection'),
        ('пропал интернет после впн', 'fix-internet'),
        ('звонки ватсап', 'whatsapp'),
        ('чатгпт не открывается', 'ai-services'),
        ('прокси для телеграма', 'free-telegram-proxy'),
        ('списали деньги за впн', 'cancel-vpn-subscription'),
        ('роутер на весь дом', 'home-router'),
        ('приглашение для родных', 'family'),
        ('семейный доступ', 'family'),
        ('openvpn ovpn ключ', 'i-have-a-key'),
        # Typo & inflection variants
        ('телевизр самсуг', 'tv-samsung-lg'),
        ('дискрод звонки', 'discord'),
        ('ютуба', 'video-services'),
    ],
    'en': [
        ('samsung smart tv', 'tv-samsung-lg'),
        ('youtube', 'video-services'),
        ('does not connect', 'it-does-not-work'),
        ('hotel wifi', 'hotel-wifi'),
        ('discord voice chat', 'discord'),
        ('playstation ps5', 'playstation'),
        ('uninstall delete app', 'remove-the-app'),
        ('safe for banking', 'is-it-safe'),
        ('high ping lag games', 'free-vpn-for-games'),
        ('free telegram proxy', 'free-telegram-proxy'),
        ('openvpn ovpn key', 'i-have-a-key'),
    ],
    'de': [
        ('samsung fernseher', 'tv-samsung-lg'),
        ('youtube video', 'video-services'),
        ('funktioniert nicht', 'it-does-not-work'),
        ('wlan im hotel', 'hotel-wifi'),
        ('discord sprachchat', 'discord'),
        ('playstation ps5', 'playstation'),
        ('app entfernen', 'remove-the-app'),
        ('wie sicher', 'is-it-safe'),
        ('vpn für spiele', 'free-vpn-for-games'),
        ('iphone verbinden', 'phone-iphone'),
    ],
    'zh-CN': [
        ('samsung 电视', 'tv-samsung-lg'),
        ('视频流媒体', 'video-services'),
        ('无法使用', 'it-does-not-work'),
        ('酒店wifi', 'hotel-wifi'),
        ('discord 语音', 'discord'),
        ('ps5', 'playstation'),
        ('卸载应用', 'remove-the-app'),
        ('安全吗', 'is-it-safe'),
        ('免费游戏vpn', 'free-vpn-for-games'),
        ('连接iphone', 'phone-iphone'),
    ],
    'ar': [
        ('تلفاز samsung', 'tv-samsung-lg'),
        ('خدمات الفيديو', 'video-services'),
        ('لا يعمل', 'it-does-not-work'),
        ('wifi في الفندق', 'hotel-wifi'),
        ('discord الصوت', 'discord'),
        ('playstation', 'playstation'),
        ('إزالة التطبيق', 'remove-the-app'),
        ('ما مدى أمانه', 'is-it-safe'),
        ('vpn مجاني للألعاب', 'free-vpn-for-games'),
        ('توصيل iphone', 'phone-iphone'),
    ],
}

# 30 realistic human questions (6 each in ru, en, es, tr, fa): FIRST result must be helpful.
LIVE_30_QUESTIONS = [
    ('ru', 'телевизор самсунг не ставится впн', ('tv-samsung-lg',)),
    ('ru', 'не открывается ютуб на айфоне', ('video-services', 'phone-iphone')),
    ('ru', 'подключился но сайты не грузятся', ('connected-but-nothing-opens',)),
    ('ru', 'тормозит дискорд в голосовом чате', ('discord',)),
    ('ru', 'в отеле вайфай просит вход и не работает впн', ('hotel-wifi',)),
    ('ru', 'как полностью удалить программу с компа', ('remove-the-app',)),
    ('en', 'vpn connected but pages wont load', ('connected-but-nothing-opens',)),
    ('en', 'how do i put vpn on my samsung tv', ('tv-samsung-lg',)),
    ('en', 'my internet broke after turning off vpn', ('fix-internet',)),
    ('en', 'discord voice chat keeps disconnecting', ('discord',)),
    ('en', 'is it safe to log into my bank', ('is-it-safe',)),
    ('en', 'high ping and lag in games', ('free-vpn-for-games',)),
    ('es', 'no se conecta el vpn', ('it-does-not-work',)),
    ('es', 'ver youtube con vpn', ('video-services',)),
    ('es', 'poner vpn en televisor samsung', ('tv-samsung-lg',)),
    ('es', 'discord llamadas de voz', ('discord',)),
    ('es', 'wifi del hotel no funciona', ('hotel-wifi',)),
    ('es', 'desinstalar la aplicacion', ('remove-the-app',)),
    ('tr', 'vpn baglanmiyor calismiyor', ('it-does-not-work',)),
    ('tr', 'youtube acilmiyor video', ('video-services',)),
    ('tr', 'samsung televizyon akilli tv', ('tv-samsung-lg',)),
    ('tr', 'discord sesli sohbet', ('discord',)),
    ('tr', 'otel wifi baglanamiyorum', ('hotel-wifi',)),
    ('tr', 'programi nasil kaldiririm silmek', ('remove-the-app',)),
    ('fa', 'فیلترشکن وصل نمیشود', ('it-does-not-work',)),
    ('fa', 'یوتیوب باز نمیشه', ('video-services',)),
    ('fa', 'تلویزیون سامسونگ', ('tv-samsung-lg',)),
    ('fa', 'دیسکورد تماس صوتی', ('discord',)),
    ('fa', 'وای فای هتل', ('hotel-wifi',)),
    ('fa', 'حذف برنامه از کامپیوتر', ('remove-the-app',)),
]

NODE_DRIVER = r"""
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const src = fs.readFileSync(process.argv[1], 'utf8');
const s = src.indexOf('// -- guides-search helpers start --');
const e = src.indexOf('// -- guides-search helpers end --');
assert(s !== -1 && e !== -1, 'missing helper markers');
const helpers = new Function(src.slice(s, e) + '\nreturn {prepareIndex, searchGuides, gfmId};')();
const payload = JSON.parse(fs.readFileSync(0, 'utf8'));
const failures = [];
let titlesChecked = 0;

for (const lang of Object.keys(payload.indexes)) {
  const prep = helpers.prepareIndex(payload.indexes[lang]);
  // Every guide in every language must be found by its own title in the top 3.
  for (const item of prep.items) {
    titlesChecked++;
    const hits = helpers.searchGuides(prep, item.title, 3);
    if (!hits.some(h => h.slug === item.slug)) {
      failures.push(`title ${lang} ${item.slug}: "${item.title}" -> [${hits.map(h => h.slug).join(', ')}]`);
    }
  }
}

for (const [lang, cases] of Object.entries(payload.phrases)) {
  const prep = helpers.prepareIndex(payload.indexes[lang]);
  for (const [query, expected] of cases) {
    const hits = helpers.searchGuides(prep, query, 3);
    if (!hits.some(h => h.slug === expected)) {
      failures.push(`phrase ${lang} "${query}" expected ${expected} -> [${hits.map(h => h.slug).join(', ')}]`);
    }
  }
  const empty = helpers.searchGuides(prep, 'zxqvkj plmnbv', 3);
  if (empty.length !== 0) {
    failures.push(`gibberish ${lang} returned ${empty.length} hits`);
  }
}

if (failures.length) {
  console.error(failures.slice(0, 30).join('\n'));
  process.exit(1);
}
console.log(JSON.stringify({titlesChecked, languages: Object.keys(payload.indexes).length}));
"""


def _render_guide_page(lang: str) -> str:
    """Render a realistic guides.<lang>.html using the actual includes and assets."""
    site = loads_own_texts((DOCS / f'_data/site/{lang}.yml').read_bytes())
    front = json.loads((DOCS / '_data/front.json').read_text(encoding='utf-8'))
    f_lang = front['texts'].get(lang, front['texts']['en'])
    p = site['guides']
    direction = 'rtl' if lang in ('ar', 'fa', 'ur') else 'ltr'

    gs_all = loads_own_texts((DOCS / '_data/guides_search.yml').read_bytes())
    gs = gs_all.get(lang, gs_all['en'])
    tree = 'start/it-does-not-work.html#tree' if lang == 'en' else f'start/it-does-not-work.{lang}.html#tree'
    vals = {
        'gs_lang': lang,
        'gs_label': gs['label'],
        'gs_clear': gs['clear'],
        'gs_empty': gs['empty'],
        'gs_ask': gs['tree'],
        'gs_write': gs['write'],
        'gs_count': gs['count'],
        'gs_err': gs['loadError'],
        'gs_mail': 'contact@proxyworkbench.com',
    }
    search_html = (
        f'<div class="guides-search" id="guides-search" data-index="/assets/guides/{lang}.json" data-lang="{lang}" data-base="/"'
        f' data-count="{vals["gs_count"]}" data-empty="{vals["gs_empty"]}" data-error="{vals["gs_err"]}">'
        f'<label class="guides-search-label" for="guides-search-input">{vals["gs_label"]}</label>'
        f'<div class="guides-search-bar">'
        f'<input id="guides-search-input" class="guides-search-input" type="search" autocomplete="off" spellcheck="false" '
        f'enterkeyhint="search" placeholder="{vals["gs_label"]}" aria-controls="guides-search-list" aria-describedby="guides-search-status">'
        f'<button type="button" class="guides-search-clear" id="guides-search-clear" aria-label="{vals["gs_clear"]}" hidden>×</button>'
        f'</div>'
        f'<p id="guides-search-status" class="guides-search-status" role="status" aria-live="polite"></p>'
        f'<ul id="guides-search-list" class="guides-search-list" hidden></ul>'
        f'<div id="guides-search-empty" class="guides-search-empty" hidden>'
        f'<p>{vals["gs_empty"]}</p>'
        f'<div class="guides-search-actions">'
        f'<a class="station" href="/{tree}">{vals["gs_ask"]}</a>'
        f'<a class="station" href="mailto:{vals["gs_mail"]}">{vals["gs_write"]}</a>'
        f'</div></div></div>'
    )

    return (
        f'<!doctype html><html lang="{lang}" dir="{direction}"><head>'
        f'<meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">'
        f'<link rel="icon" href="data:,">'
        f"<script>document.documentElement.classList.add('js');</script>"
        f'<title>{p["title"]}</title>'
        f'<link rel="stylesheet" href="/site.css">'
        f'<link rel="stylesheet" href="/guides.css">'
        f'<link rel="stylesheet" href="/guides-search.css">'
        f'<script defer src="/site.js"></script>'
        f'<script defer src="/guides-search.js"></script>'
        f'</head><body id="top" class="site"><main class="guides" id="main">'
        f'<section class="opening site-wrap">'
        f'<h1>{p["heading"]}</h1><p class="lead">{p["lead"]}</p>'
        f'<p class="choose">{f_lang.get("guides.text", "")}</p>'
        f'<nav class="guides-jump" aria-label="{p["heading"]}">'
        f'<a class="station" href="#open">{site["jobs"]["open"]}</a>'
        f'<a class="station" href="#help">{p["both"]}</a>'
        f'<a class="station" href="#proxies">{site["jobs"]["proxies"]}</a>'
        f'<a class="station" href="#experts">{f_lang.get("expert.title", "Experts")}</a>'
        f'<a class="station" href="#reference">{p["reference"]}</a>'
        f'</nav>{search_html}</section>'
        f'<div class="guides-stage"><div class="site-wrap guides-shell"><div class="guides-cabinet">'
        f'<div class="guides-drawers"><section class="guides-drawer is-open" id="open">'
        f'<h2 class="guides-label">{site["jobs"]["open"]}</h2>'
        f'<ul class="tasks"><li><a href="/start/connect.html">Connect</a><span>One button</span></li></ul>'
        f'</section></div></div></div></div>'
        f'</main></body></html>'
    )


class GuideSearchTests(unittest.TestCase):
    def test_indexes_are_current_and_within_budget(self):
        self.assertEqual(INDEX_MOD['main'](['--check']), 0, 'run python packaging/guide_index.py --write')
        langs = sorted(p.stem for p in (DOCS / '_data/site').glob('*.yml'))
        self.assertEqual(len(langs), 24)
        for lang in langs:
            path = OUT / f'{lang}.json'
            self.assertTrue(path.is_file(), path)
            size = path.stat().st_size
            self.assertLessEqual(size, 40000, f'{lang}.json is {size} bytes (> 40 KB)')
            data = json.loads(path.read_text(encoding='utf-8'))
            self.assertEqual(data['l'], lang)
            self.assertGreaterEqual(len(data['i']), 122)

    def test_pages_include_search_and_stay_lean_before_typing(self):
        inc = (DOCS / '_includes/guides-index.html').read_text(encoding='utf-8')
        self.assertIn('{% include guides-search.html %}', inc)
        css = (DOCS / 'guides-search.css').read_text(encoding='utf-8')
        js = (DOCS / 'guides-search.js').read_text(encoding='utf-8')
        eng = (DOCS / 'guides-search-engine.js').read_text(encoding='utf-8')
        self.assertNotRegex(css, r'url\(|@import|https?://', 'guides-search.css must have no external URLs')
        self.assertRegex(css, r'html:not\(\.js\)\s*\.guides-search\s*\{\s*display\s*:\s*none')
        self.assertIn('guides-search-engine.js', js)
        self.assertIn('searchGuides', eng)
        # Before the first key press, only CSS + tiny loader JS + HTML snippet are sent (<= 3 KB gz, and CSS+JS <= 3 KB raw).
        sample_html = (DOCS / '_includes/guides-search.html').read_text(encoding='utf-8')
        css_gz = len(gzip.compress(css.encode('utf-8'), 9))
        js_gz = len(gzip.compress(js.encode('utf-8'), 9))
        html_gz = len(gzip.compress(sample_html.encode('utf-8'), 9))
        self.assertLessEqual(css_gz + js_gz + html_gz, 3072, f'gz total={css_gz + js_gz + html_gz}')
        self.assertLessEqual(len(css.encode('utf-8')) + len(js.encode('utf-8')), 3072)

        langs = sorted(p.stem for p in (DOCS / '_data/site').glob('*.yml'))
        for lang in langs:
            name = 'guides.html' if lang == 'en' else f'guides.{lang}.html'
            fm = (DOCS / 'pages' / name).read_text(encoding='utf-8')
            self.assertIn('- guides-search.css', fm, name)
            self.assertIn('- guides-search.js', fm, name)

        # All 24 languages have all 7 guide-search strings wired through guides-search.html.
        gs_html = (DOCS / '_includes/guides-search.html').read_text(encoding='utf-8')
        for marker in ('site.data.guides_search', 'data-count=', 'data-empty=', 'data-error='):
            self.assertIn(marker, gs_html, marker)
        gs_data = loads_own_texts((DOCS / '_data/guides_search.yml').read_bytes())
        self.assertEqual(set(gs_data), set(langs))
        keys = {'label', 'clear', 'empty', 'tree', 'write', 'count', 'loadError'}
        for lang in langs:
            with self.subTest(guides_search_lang=lang):
                entry = gs_data[lang]
                self.assertEqual(set(entry), keys)
                self.assertIn('{n}', entry['count'])
                for k, val in entry.items():
                    self.assertTrue(isinstance(val, str) and val.strip(), f'{lang}.{k}')
                    if lang != 'en':
                        self.assertNotEqual(val, gs_data['en'][k], f'{lang}.{k}')

    def test_every_anchor_in_every_index_exists(self):
        gfm_id = INDEX_MOD['gfm_id']
        explicit_re = re.compile(r'<a\s+id="([^"]+)"\s*>\s*</a>')
        heading_re = re.compile(r'^#{1,6}\s+(.+?)\s*#*\s*$', re.M)
        site_dir = os.environ.get('PROXY_WORKBENCH_SITE')

        for path in sorted(OUT.glob('*.json')):
            data = json.loads(path.read_text(encoding='utf-8'))
            lang = data['l']
            for row in data['i']:
                raw_slug = row[0]
                foreign = raw_slug.startswith('!')
                slug = raw_slug[1:] if foreign else raw_slug
                md_name = f'{slug}.md' if (foreign or lang == 'en') else f'{slug}.{lang}.md'
                md_path = DOCS / 'start' / md_name
                self.assertTrue(md_path.is_file(), f'{lang}: missing {md_name}')
                headings = row[3] if len(row) > 3 else []
                if not headings:
                    continue
                md = md_path.read_text(encoding='utf-8').replace('\r\n', '\n')
                body = md.split('---\n', 2)[2] if md.startswith('---\n') else md
                ids = set(explicit_re.findall(body))
                seen = {}
                for h in heading_re.findall(body):
                    base = gfm_id(h)
                    n = seen.get(base, -1) + 1
                    seen[base] = n
                    ids.add(base if n == 0 else f'{base}-{n}')
                html_text = None
                if site_dir:
                    html_name = f'{slug}.html' if (foreign or lang == 'en') else f'{slug}.{lang}.html'
                    built = Path(site_dir) / 'start' / html_name
                    self.assertTrue(built.is_file(), f'missing built page {built}')
                    html_text = built.read_text(encoding='utf-8')
                for h in headings:
                    anchor = h[1] if isinstance(h, list) else gfm_id(h)
                    self.assertIn(anchor, ids, f'{lang}/{slug}: missing anchor #{anchor}')
                    if html_text is not None:
                        self.assertIn(f'id="{anchor}"', html_text, f'built {lang}/{slug}: missing id="{anchor}"')

    def test_live_30_questions_top1_and_normalization(self):
        indexes = {}
        for lang in ('ru', 'en', 'es', 'tr', 'fa'):
            indexes[lang] = json.loads((OUT / f'{lang}.json').read_text(encoding='utf-8'))
        driver = r"""
const assert = require('node:assert/strict');
const fs = require('node:fs');
const src = fs.readFileSync(process.argv[1], 'utf8');
const s = src.indexOf('// -- guides-search helpers start --');
const e = src.indexOf('// -- guides-search helpers end --');
const {prepareIndex, searchGuides, norm} = new Function(src.slice(s, e) + '\nreturn {prepareIndex, searchGuides, norm};')();
const payload = JSON.parse(fs.readFileSync(0, 'utf8'));
const preps = {};
for (const [lang, idx] of Object.entries(payload.indexes)) preps[lang] = prepareIndex(idx);
assert.equal(norm('bağlanmıyor çalışmıyor'), norm('baglanmiyor calismiyor'), 'Turkish ı normalization');
assert.equal(norm('نمی\u200cشود یوتیوب کپی'), norm('نميشود يوتيوب كپي'), 'Persian ZWNJ/Arabic normalization');
const failures = [];
for (const [lang, q, accepted] of payload.questions) {
  const hits = searchGuides(preps[lang], q, 3);
  if (!hits.length || !accepted.includes(hits[0].slug)) {
    failures.push(`${lang} "${q}" expected top1 in [${accepted.join(',')}] got [${hits.map(h => h.slug).join(',')}]`);
  }
}
if (failures.length) {
  console.error(failures.join('\n'));
  process.exit(1);
}
console.log('live 30 top1 ok');
"""
        payload = json.dumps({'indexes': indexes, 'questions': LIVE_30_QUESTIONS}, ensure_ascii=False)
        proc = subprocess.run(['node', '-e', driver, str(DOCS / 'guides-search-engine.js')],
                              input=payload, text=True, capture_output=True, timeout=60, cwd=ROOT)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn('live 30 top1 ok', proc.stdout)

    def test_every_title_and_phrase_table(self):
        indexes = {}
        for path in sorted(OUT.glob('*.json')):
            data = json.loads(path.read_text(encoding='utf-8'))
            indexes[data['l']] = data
        payload = json.dumps({'indexes': indexes, 'phrases': PHRASES}, ensure_ascii=False)
        proc = subprocess.run(['node', '-e', NODE_DRIVER, str(DOCS / 'guides-search-engine.js')],
                              input=payload, text=True, capture_output=True, timeout=60, cwd=ROOT)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        stats = json.loads(proc.stdout)
        self.assertEqual(stats['languages'], 24)
        self.assertGreaterEqual(stats['titlesChecked'], 2970)

    @unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
    def test_chrome_guides_search_ru_and_ar(self):
        from playwright.sync_api import sync_playwright

        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            for name in ('site.css', 'guides.css', 'guides-search.css', 'site.js', 'guides-search.js', 'guides-search-engine.js'):
                (tmp_path / name).write_bytes((DOCS / name).read_bytes())
            (tmp_path / 'assets' / 'guides').mkdir(parents=True)
            for lang in ('ru', 'ar'):
                (tmp_path / 'assets' / 'guides' / f'{lang}.json').write_bytes((OUT / f'{lang}.json').read_bytes())
                (tmp_path / f'guides.{lang}.html').write_text(_render_guide_page(lang), encoding='utf-8')

            class QuietHandler(SimpleHTTPRequestHandler):
                def log_message(self, format, *args):
                    pass

            handler = partial(QuietHandler, directory=str(tmp_path))
            server = ThreadingHTTPServer(('127.0.0.1', 0), handler)
            port = server.server_address[1]
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                with sync_playwright() as p:
                    browser = p.chromium.launch(headless=True, channel='chrome')
                    try:
                        for lang, query, typo, expected_slug in (
                            ('ru', 'телевизор самсунг', 'телевизр самсуг', 'tv-samsung-lg'),
                            ('ar', 'تلفاز samsung', 'تلفاز samsug', 'tv-samsung-lg'),
                        ):
                            for width, height in ((390, 844), (1280, 800)):
                                with self.subTest(lang=lang, width=width):
                                    ctx = browser.new_context(viewport={'width': width, 'height': height})
                                    page = ctx.new_page()
                                    errors = []
                                    index_requests = []
                                    engine_requests = []
                                    page.on('pageerror', lambda e: errors.append(str(e)))
                                    page.on('console', lambda m: errors.append(m.text) if m.type == 'error' else None)
                                    def _track(r):
                                        if '/assets/guides/' in r.url:
                                            index_requests.append(r.url)
                                        elif 'guides-search-engine.js' in r.url:
                                            engine_requests.append(r.url)
                                    page.on('request', _track)

                                    page.goto(f'http://127.0.0.1:{port}/guides.{lang}.html', wait_until='networkidle')
                                    # Zero index or engine requests before the first key press.
                                    self.assertEqual(index_requests, [], f'fetched index before typing: {index_requests}')
                                    self.assertEqual(engine_requests, [], f'fetched engine before typing: {engine_requests}')
                                    # No horizontal overflow.
                                    overflow = page.evaluate('document.documentElement.scrollWidth > document.documentElement.clientWidth')
                                    self.assertFalse(overflow, f'horizontal overflow at {width}px ({lang})')

                                    inp = page.locator('#guides-search-input')
                                    inp.fill(query)
                                    page.locator('#guides-search-list li').first.wait_for(state='visible', timeout=5000)
                                    self.assertEqual(len(index_requests), 1)
                                    self.assertEqual(len(engine_requests), 1)
                                    self.assertNotIn('?', index_requests[0])
                                    hrefs = page.locator('#guides-search-list a').evaluate_all('els => els.map(e => e.getAttribute("href"))')
                                    self.assertTrue(any(expected_slug in h for h in hrefs), f'{lang}: {hrefs}')
                                    if lang == 'ar':
                                        gs_ar = loads_own_texts((DOCS / '_data/guides_search.yml').read_bytes())['ar']
                                        self.assertIn(gs_ar['count'].split('{n}')[0].strip(), page.locator('#guides-search-status').inner_text())
                                    self.assertFalse(page.evaluate('document.documentElement.scrollWidth > document.documentElement.clientWidth'))

                                    # Typo forgiveness works too without fetching again.
                                    inp.fill(typo)
                                    page.locator('#guides-search-list li').first.wait_for(state='visible', timeout=5000)
                                    self.assertEqual(len(index_requests), 1)
                                    hrefs = page.locator('#guides-search-list a').evaluate_all('els => els.map(e => e.getAttribute("href"))')
                                    self.assertTrue(any(expected_slug in h for h in hrefs), f'typo {lang}: {hrefs}')

                                    # Keyboard Escape clears and hides results.
                                    inp.press('Escape')
                                    self.assertTrue(page.locator('#guides-search-list').is_hidden())

                                    # Unknown text shows empty state with #tree and mailto.
                                    inp.fill('zxqvkj plmnbv')
                                    page.locator('#guides-search-empty').wait_for(state='visible', timeout=5000)
                                    if lang == 'ar':
                                        gs_ar = loads_own_texts((DOCS / '_data/guides_search.yml').read_bytes())['ar']
                                        self.assertEqual(page.locator('#guides-search-status').inner_text().strip(), gs_ar['empty'])
                                        self.assertIn(gs_ar['empty'], page.locator('#guides-search-empty').inner_text())
                                    empty_hrefs = page.locator('#guides-search-empty a').evaluate_all('els => els.map(e => e.getAttribute("href"))')
                                    self.assertTrue(any('it-does-not-work' in h and h.endswith('#tree') for h in empty_hrefs))
                                    self.assertTrue(any(h.startswith('mailto:') for h in empty_hrefs))
                                    self.assertEqual(errors, [])
                                    ctx.close()

                        # Without JS, search field stays hidden and drawers stay visible.
                        ctx = browser.new_context(viewport={'width': 390, 'height': 844}, java_script_enabled=False)
                        page = ctx.new_page()
                        page.goto(f'http://127.0.0.1:{port}/guides.ru.html', wait_until='load')
                        self.assertTrue(page.locator('#guides-search').is_hidden())
                        self.assertTrue(page.locator('#open').is_visible())
                        ctx.close()
                    finally:
                        browser.close()
            finally:
                server.shutdown()
                server.server_close()


if __name__ == '__main__':
    unittest.main()
