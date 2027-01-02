"""Tests for the one-tap iPhone VPN page, Telegram Mini App bridge, guide and @BotFather kit."""
import os
from pathlib import Path
import re
import unittest
from urllib.parse import urlsplit

from proxy_workbench.unblock.sharing import share
from proxy_workbench.workspace.yaml import loads_own_texts, loads_yaml
from tests.support import web_support as web


ROOT = Path(__file__).resolve().parents[2]
DOCS = ROOT / 'docs'
OUTSIDE = re.compile(
    r'''(?:src|srcset|action)=["']\s*(?:https?:)?//|@import|url\((?!#|%23)|'''
    r'''<link[^>]+rel=["'](?:stylesheet|preload|preconnect)[^>]+href=["']\s*(?:https?:)?//''',
    re.I,
)
INCLUDE_TAG = re.compile(
    r'''\{%-?\s*include(?:_cached)?\s+[\w./-]+(?:\s+[\w-]+\s*=\s*(?:"(?:[^"\\]|\\.)*"|'(?:[^'\\]|\\.)*'|[\w.-]+))*\s*-?%\}'''
)


def shape(value):
    if isinstance(value, dict):
        return {key: shape(item) for key, item in value.items()}
    if isinstance(value, list):
        return [shape(item) for item in value]
    return type(value).__name__


def texts(value, trail=''):
    if isinstance(value, dict):
        for key, item in value.items():
            yield from texts(item, f'{trail}.{key}'.lstrip('.'))
    elif isinstance(value, list):
        for index, item in enumerate(value):
            yield from texts(item, f'{trail}[{index}]')
    else:
        yield trail, value


def front_matter(path):
    raw = path.read_text(encoding='utf-8').split('---\n', 2)[1]
    rows = [line for line in raw.splitlines() if '[' not in line]
    return loads_yaml('\n'.join(rows) + '\n')


class IphoneTelegramPageTests(unittest.TestCase):
    @unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1'
                         and os.environ.get('PROXY_WORKBENCH_SITE'), 'needs Chrome and the built site')
    def test_country_list_only_after_press_and_clean_telegram_handoff(self):
        from playwright.sync_api import expect, sync_playwright
        folder = Path(os.environ['PROXY_WORKBENCH_SITE'])
        browser = self.enterContext(sync_playwright()).chromium.launch(headless=True)
        self.addCleanup(browser.close)
        page = browser.new_page(viewport=dict(width=390, height=844))
        external = []

        def serve(route):
            url = urlsplit(route.request.url)
            if url.hostname == 'local.test':
                path = folder / url.path.lstrip('/')
                if path.is_file() and path.resolve().is_relative_to(folder.resolve()):
                    return route.fulfill(path=path)
                return route.abort()
            external.append(url.hostname)
            route.fulfill(json=dict(published=34, checked_at='2026-12-25T10:00:00Z',
                                    countries={'DE': 33, 'NL': 1, '<img>': 10}),
                          headers={'Access-Control-Allow-Origin': '*'})

        page.route('**/*', serve)
        page.add_init_script("""window.events = [];
            window.TelegramWebviewProxy = {postEvent: (kind, data) => events.push([kind, JSON.parse(data)])};""")
        for name in ('iphone.html', 'iphone.ru.html'):
            external.clear()
            page.goto(f'https://local.test/{name}#tgWebAppData=user%3Dsample&tgWebAppVersion=8')
            self.assertEqual(page.evaluate('location.hash'), '')
            self.assertEqual(page.evaluate('events'), [['web_app_ready', {}]])
            page.locator('[data-app="happ"]').click()
            self.assertEqual(external, [])
            page.locator('#ip-load').click()
            expect(page.locator('#ip-country')).to_be_enabled()
            self.assertEqual(external, ['raw.githubusercontent.com'])
            self.assertEqual(page.locator('#ip-country option').count(), 2)
            # The picker omits small pools, but the all-country subscription includes them.
            counts = '34 in 2 countries' if name == 'iphone.html' else '34, стран: 2'
            self.assertIn(counts, page.locator('#ip-status').text_content())
            page.locator('#ip-country').select_option('DE')
            page.locator('#ip-add').click()
            self.assertEqual(page.evaluate('events[1][1].url'),
                             f'https://local.test/{name}?step=open&app=happ&country=DE')
            self.assertLessEqual(page.evaluate('document.documentElement.scrollWidth'), 390)

    def test_mirror_handoff_hint_and_hidden_country_select(self):
        self.assertIn('id="ip-country-label" for="ip-country" hidden', self.layout)
        self.assertIn('id="ip-country" disabled hidden', self.layout)
        self.assertIn('id="ip-mirror-hint" hidden', self.layout)
        self.assertIn('mirrorHint.hidden = mirrorBox.hidden', self.js)
        self.assertIn('countrySelect.hidden = false', self.js)
        self.assertIn('html.is-telegram-miniapp .iphone-page .button.quiet {', self.css)
        self.assertIn('border: 1px solid var(--pw-line-strong);', self.css)

    def test_iphone_js_shows_country_select_when_country_query_is_set(self):
        web.node_ok(r"""
const assert = require('node:assert/strict');
function runWithSearch(search) {
  const nodes = new Map();
  const makeNode = (id, hidden = false) => {
    const el = {
      id, hidden, disabled: false, open: false, checked: false, value: '', textContent: '', innerHTML: '', href: '',
      dataset: {}, options: [], children: [], listeners: {}, style: { setProperty() {} },
      classList: { add() {}, remove() {}, toggle() {}, contains() { return false; } },
      addEventListener(name, fn) { (this.listeners[name] ||= []).push(fn); },
      removeEventListener() {},
      setAttribute() {},
      removeAttribute() {},
      getAttribute() { return ''; },
      replaceChildren(...items) { this.children = items; },
      before() {},
      querySelector() { return null; },
      querySelectorAll() { return []; },
    };
    nodes.set(id, el);
    return el;
  };
  for (const id of ['ip-country', 'ip-country-label', 'ip-mirror-hint', 'ip-mirror-box', 'ip-load']) makeNode(id, true);
  makeNode('ip-mirror', false);
  const mainEl = makeNode('main', false);
  mainEl.dataset = { lang: 'en' };
  const i18nEl = makeNode('iphone-i18n', false);
  i18nEl.textContent = JSON.stringify({
    country_default: 'All countries', country_load: 'Load', status_loading: 'Loading',
    btn_add: 'Add {app}', btn_install: 'Install {app}', add_note_browser: '{app}',
    profile_auto_note: '', singbox_import: '', singbox_first: '', singbox_start: '', singbox_ondemand: '',
  });
  const mirror = nodes.get('ip-mirror');
  const countrySelect = nodes.get('ip-country');
  countrySelect.disabled = true;
  const countryLabelEl = nodes.get('ip-country-label');
  const document = {
    documentElement: { lang: 'en', dataset: {}, style: { setProperty() {} }, classList: { add() {}, remove() {}, toggle() {}, contains() { return false; } } },
    getElementById(id) { return nodes.get(id) || makeNode(id, false); },
    querySelector(sel) { return sel === 'main.iphone-page' ? mainEl : null; },
    querySelectorAll() { return []; },
    addEventListener() {},
  };
  const window = {
    location: { search, hash: '', href: 'https://local.test/iphone.html' + search, origin: 'https://local.test', pathname: '/iphone.html' },
    history: { replaceState() {} },
    addEventListener() {},
    removeEventListener() {},
  };
  globalThis.document = document;
  globalThis.window = window;
  globalThis.location = window.location;
  globalThis.history = window.history;
  globalThis.navigator = { language: 'en' };
  globalThis.Option = function(text, value) { this.text = text; this.value = value; };
  globalThis.URLSearchParams = URLSearchParams;
  globalThis.AbortController = AbortController;
  globalThis.matchMedia = () => ({ matches: false, addEventListener() {} });
  const src = require('node:fs').readFileSync('docs/iphone.js', 'utf8');
  eval(src);
  const initial = { selectHidden: countrySelect.hidden, labelHidden: countryLabelEl.hidden, value: countrySelect.value };
  mirror.checked = true;
  for (const fn of mirror.listeners.change || []) fn();
  const afterMirror = { selectHidden: countrySelect.hidden, labelHidden: countryLabelEl.hidden, value: countrySelect.value };
  return { initial, afterMirror };
}
const withDe = runWithSearch('?country=DE');
assert.equal(withDe.initial.selectHidden, false, 'country select should be visible for ?country=DE');
assert.equal(withDe.initial.labelHidden, false, 'country label should be visible for ?country=DE');
assert.equal(withDe.initial.value, 'DE', 'country select should hold DE for ?country=DE');
assert.equal(withDe.afterMirror.selectHidden, false, 'country select should stay visible for ?country=DE after mirror switch');
assert.equal(withDe.afterMirror.labelHidden, false, 'country label should stay visible for ?country=DE after mirror switch');
assert.equal(withDe.afterMirror.value, 'DE', 'country select should keep DE after mirror switch');
const withoutCountry = runWithSearch('');
assert.equal(withoutCountry.initial.selectHidden, true, 'country select should stay hidden without ?country=');
assert.equal(withoutCountry.initial.labelHidden, true, 'country label should stay hidden without ?country=');
""")

    def test_telegram_miniapp_latency_survives_intl_unit_error(self):
        app_path = ROOT / 'packaging/telegram-bot/app/app.js'
        sls_path = ROOT / 'packaging/telegram-bot/serverless/static/app.js'
        self.assertEqual(app_path.read_text(encoding='utf-8'), sls_path.read_text(encoding='utf-8'))
        slice_src = web.js_slice('function countries(data)', 'function proxy(', app_path.read_text(encoding='utf-8'))
        # Verify both copies handle Intl.NumberFormat throwing RangeError for style: 'unit'.
        web.node_ok(slice_src + r"""
const assert = require('node:assert/strict');
const RealNF = Intl.NumberFormat;
Intl.NumberFormat = function(locale, opts) {
  if (opts && opts.style === 'unit') throw new RangeError('unit style unsupported');
  return new RealNF(locale, opts);
};
const el = (tag, cls, ...children) => ({ tag, cls, children, dataset: {}, style: {}, append(...c) { this.children.push(...c); }, replaceChildren(...c) { this.children = c; } });
const named = (node) => node;
const toggle = (node) => node;
const btn = (cls, fn, ...children) => el('button', cls, ...children);
const icon = () => el('svg', 'icon');
const external = () => el('a', 'ext');
const status = (text) => el('p', 'status', text);
const flag = (cc) => cc;
const countryName = (lang, cc) => cc;
const matches = () => true;
const fuzzyMatches = () => true;
const touch = () => {};
const go = () => {};
const main = el('main', '');
main.insertBefore = (node) => main.children.push(node);
const u = { lang: 'en', search: 'Search', favorites: 'Favorites', all: 'All', servers: '{n} servers', countryHint: '', no_countries: '', missing: '', labels: { country: 'Country', desktop: 'Desktop' }, guides: { country: { url: '' } } };
let filter = '', favoritesOnly = false, device = 'iphone', selected = 'ALL';
const favorites = new Set();
const textOf = node => typeof node === 'string' ? node : (node.children || []).map(textOf).join(' ');
countries({ countries: new Map([['DE', 3]]), latency: { DE: 42 } });
const rendered = textOf(main);
assert.ok(rendered.includes('42 ms'), 'Expected fallback latency text, got: ' + rendered);
""")

    def test_no_filter_ends_the_variable_early(self):
        # Liquid stops at the first "}}" or "}" inside quotes, and then the whole site is not built.
        for tag in re.findall(r'\{\{.*?\}\}', (DOCS / '_layouts/iphone.html').read_text(encoding='utf-8')):
            self.assertNotRegex(tag[2:-2], '[{}]')

    @classmethod
    def setUpClass(cls):
        cls.data = loads_own_texts((DOCS / '_data' / 'iphone.yml').read_bytes())
        cls.layout = (DOCS / '_layouts' / 'iphone.html').read_text(encoding='utf-8')
        cls.css = (DOCS / 'iphone.css').read_text(encoding='utf-8')
        cls.js = (DOCS / 'iphone.js').read_text(encoding='utf-8')
        cls.miniapp_js = cls.js.split('/* One-tap iPhone server page and Telegram Mini App bridge.', 1)[1]

    def test_data_texts_have_parity_and_honest_warnings(self):
        languages = {file.stem for file in (DOCS / '_data/site').glob('*.yml')}
        self.assertEqual(len(languages), 24)
        self.assertEqual(set(self.data), languages)
        self.assertEqual(shape(self.data['en']), shape(self.data['ru']))
        for code, own in self.data.items():
            with self.subTest(lang=code):
                self.assertEqual(shape(self.data['en']), shape(own))
                for key, value in own.items():
                    self.assertEqual(sorted(re.findall(r'{\w+}', self.data['en'][key])),
                                     sorted(re.findall(r'{\w+}', value)), key)
                self.assertIn('Proxy Workbench', own['title'])
                self.assertLessEqual(len(own['title']), 85)
                self.assertTrue(20 <= len(own['description']) <= 175, len(own['description']))
                for trail, value in texts(own):
                    self.assertTrue(isinstance(value, str) and value.strip(), trail)
                    self.assertNotIn('—', value, trail)
                    self.assertNotIn('!', value, trail)
                joined = ' '.join(v.lower() for _, v in texts(own))
                if code == 'en':
                    for word in ('strangers', 'passwords', 'bank', 'not control', 'telegram does not open'):
                        self.assertIn(word, joined)
                elif code == 'ru':
                    for word in ('незнакомые люди', 'пароли', 'банк', 'не отвечает', 'telegram не открывается'):
                        self.assertIn(word, joined)

    def test_pages_layout_and_no_external_telegram_script(self):
        for expected_lang in self.data:
            filename = 'iphone.html' if expected_lang == 'en' else f'iphone.{expected_lang}.html'
            path = DOCS / 'pages' / filename
            self.assertTrue(path.is_file(), path)
            fm = front_matter(path)
            self.assertEqual((fm['layout'], fm['lang'], fm['key'], fm['entrance']), ('iphone', expected_lang, 'iphone', 'open'))
            self.assertEqual(fm['scripts'], ['iphone.js'])
            self.assertNotIn('styles', fm)

        self.assertEqual(len(re.findall(r'<h1\b', self.layout)), 1)
        self.assertNotRegex(self.layout, OUTSIDE)
        self.assertNotRegex(self.css, OUTSIDE)
        self.assertNotIn('telegram.org', self.layout.lower())
        self.assertNotIn('telegram.org', self.css.lower())
        self.assertNotIn('telegram.org', self.js.lower())

        for found in re.findall(r'\{%-?\s*include(?:_cached)?\s.*?%\}', self.layout):
            self.assertIsNotNone(INCLUDE_TAG.fullmatch(found), found)

        for target in (
            'path="start/free-telegram-proxy"',
            'path="start/iphone-without-computer"',
            'path="start/iphone-apps"',
            'path="start/iphone"',
            'path="servers"',
            'path="privacy"',
        ):
            self.assertIn(target, self.layout, target)

        self.assertIn('.iphone-page', self.css)
        self.assertIn('html.is-telegram-miniapp', self.css)
        self.assertIn('is-tg-dark', self.css)

    def test_js_safety_and_no_identity_reads(self):
        for forbidden in ('innerHTML', 'outerHTML', 'insertAdjacentHTML', 'initDataUnsafe', 'telegram-web-app.js'):
            self.assertNotIn(forbidden, self.miniapp_js, forbidden)
        self.assertNotIn("get('tgWebAppData')", self.miniapp_js)
        self.assertNotIn('get("tgWebAppData")', self.miniapp_js)
        self.assertIn("postTelegramEvent('web_app_ready'", self.miniapp_js)
        self.assertIn("postTelegramEvent('web_app_open_link'", self.miniapp_js)
        self.assertIn("credentials: 'omit'", self.miniapp_js)
        self.assertIn("referrerPolicy: 'no-referrer'", self.miniapp_js)

    def test_deeplinks_match_python_share_module(self):
        expected = {}
        for app_id in ('karing', 'hiddify', 'happ'):
            for list_url in (
                'https://raw.githubusercontent.com/DavidVoitenko/proxy-workbench/servers/fresh.txt',
                'https://raw.githubusercontent.com/DavidVoitenko/proxy-workbench/servers/servers/DE.txt',
            ):
                expected[f'{app_id}|{list_url}'] = share.deeplink(app_id, list_url, 'Workbench')
        helpers = web.js_slice('// -- iphone-miniapp helpers start --', '// -- iphone-miniapp helpers end --', self.js)
        web.node_ok(helpers + f"""
const assert = require('node:assert/strict');
const expected = {expected!r};
for (const [key, want] of Object.entries(expected)) {{
  const [app, url] = key.split('|');
  assert.equal(APPS[app].link(url), want, key);
}}
assert.equal(listUrl(LIST_BASE, 'ALL'), 'https://raw.githubusercontent.com/DavidVoitenko/proxy-workbench/servers/fresh.txt');
assert.equal(listUrl(LIST_BASE, 'DE'), 'https://raw.githubusercontent.com/DavidVoitenko/proxy-workbench/servers/servers/DE.txt');
assert.equal(listUrl(LIST_BASE, '../evil'), 'https://raw.githubusercontent.com/DavidVoitenko/proxy-workbench/servers/fresh.txt');
""")

    def test_telegram_detection_theme_hash_scrub_and_bridge(self):
        helpers = web.js_slice('// -- iphone-miniapp helpers start --', '// -- iphone-miniapp helpers end --', self.js)
        web.node_ok(helpers + """
const assert = require('node:assert/strict');

// Detection
assert.equal(detectTelegram('', {}), false);
assert.equal(detectTelegram('#section', {}), false);
assert.equal(detectTelegram('#tgWebAppData=user%3D%7B%22id%22%3A123%7D&tgWebAppVersion=8.0', {}), true);
assert.equal(detectTelegram('', { TelegramWebviewProxy: { postEvent() {} } }), true);

// Theme parsing reads ONLY theme params and rejects bad colors
const themeHash = '#tgWebAppData=user%3D%7B%22id%22%3A42%2C%22first_name%22%3A%22Alice%22%7D&tgWebAppThemeParams=' +
  encodeURIComponent(JSON.stringify({ bg_color: '#17212b', text_color: '#ffffff', button_color: '#2ea6ff', hint_color: 'javascript:alert(1)' }));
const theme = parseTelegramTheme(themeHash);
assert.equal(theme.scheme, 'dark');
assert.equal(theme.vars['--tg-bg'], '#17212b');
assert.equal(theme.vars['--tg-button'], '#2ea6ff');
assert.equal(theme.vars['--tg-hint'], undefined);
assert.deepEqual(parseTelegramTheme('#tgWebAppThemeParams=' + 'a'.repeat(5000)), { vars: {}, scheme: null });

const lightTheme = parseTelegramTheme('#tgWebAppThemeParams=' + encodeURIComponent(JSON.stringify({ bg_color: '#f4f4f5' })));
assert.equal(lightTheme.scheme, 'light');

// Hash scrubbing removes all tgWebApp* fields immediately while keeping unrelated hash
let replaced = null;
const loc = { pathname: '/iphone.ru.html', search: '?app=karing', hash: themeHash + '&keep=1' };
const hist = { replaceState(_s, _t, url) { replaced = url; } };
assert.equal(scrubTelegramHash(loc, hist), true);
assert.equal(replaced, '/iphone.ru.html?app=karing#keep=1');

let replacedClean = null;
const loc2 = { pathname: '/iphone.html', search: '', hash: '#tgWebAppData=secret&tgWebAppPlatform=ios' };
assert.equal(scrubTelegramHash(loc2, { replaceState(_s, _t, url) { replacedClean = url; } }), true);
assert.equal(replacedClean, '/iphone.html');
assert.equal(scrubTelegramHash({ pathname: '/iphone.html', search: '', hash: '#normal' }, { replaceState() { throw new Error('unexpected'); } }), false);

// Handoff URL never carries Telegram data or invalid params
assert.equal(
  buildHandoffUrl('https://proxyworkbench.com', '/iphone.ru.html', 'hiddify', 'DE', false),
  'https://proxyworkbench.com/iphone.ru.html?step=open&app=hiddify&country=DE'
);
assert.equal(
  buildHandoffUrl('https://proxyworkbench.com', '/iphone.html', 'evil', '../x', true),
  'https://proxyworkbench.com/iphone.html?step=open&app=sing-box&country=ALL&from=mirror'
);

// Bridge allowlist and transports
const events = [];
assert.equal(postTelegramEvent('web_app_ready', {}, { TelegramWebviewProxy: { postEvent(t, d) { events.push([t, d]); } } }), 'proxy');
assert.deepEqual(events[0], ['web_app_ready', '{}']);

const openEvents = [];
const proxyWin = { TelegramWebviewProxy: { postEvent(t, d) { openEvents.push([t, JSON.parse(d)]); } } };
assert.equal(postTelegramEvent('web_app_open_link', { url: 'https://proxyworkbench.com/iphone.html?step=open' }, proxyWin), 'proxy');
assert.deepEqual(openEvents[0], ['web_app_open_link', { url: 'https://proxyworkbench.com/iphone.html?step=open', try_instant_view: false }]);
assert.equal(postTelegramEvent('web_app_open_link', { url: 'javascript:alert(1)' }, proxyWin), null);
assert.equal(postTelegramEvent('web_app_open_link', { url: 'karing://install-config?url=x' }, proxyWin), null);
assert.equal(postTelegramEvent('web_app_send_data', { data: 'nope' }, proxyWin), null);

const extEvents = [];
assert.equal(postTelegramEvent('web_app_ready', {}, { external: { notify(s) { extEvents.push(JSON.parse(s)); } } }), 'external');
assert.deepEqual(extEvents[0], { eventType: 'web_app_ready', eventData: {} });

const frameEvents = [];
const frameWin = { parent: { postMessage(s, origin) { frameEvents.push([JSON.parse(s), origin]); } } };
assert.equal(postTelegramEvent('web_app_ready', {}, frameWin), 'iframe');
assert.deepEqual(frameEvents[0], [{ eventType: 'web_app_ready', eventData: {} }, '*']);
""")

    def test_theme_parser_does_not_decode_launch_identity(self):
        helpers = web.js_slice('// -- iphone-miniapp helpers start --', '// -- iphone-miniapp helpers end --', self.js)
        web.node_ok(helpers + """
const assert = require('node:assert/strict');
const URLSearchParams = class extends globalThis.URLSearchParams {
  constructor(value) {
    assert.ok(!String(value).includes('tgWebAppData'), 'identity was handed to the URL decoder');
    super(value);
  }
};
const theme = encodeURIComponent(JSON.stringify({bg_color: '#112233'}));
const hash = '#tgWebAppData=user%3D%7B%22first_name%22%3A%22Sample%22%7D&tgWebAppThemeParams=' + theme;
assert.equal(parseTelegramTheme(hash).scheme, 'dark');
assert.equal(parseTelegramTheme('#tgWebAppData=' + theme).scheme, null);
""")

    def test_fresh_count_is_an_integer_and_unbounded_bodies_are_not_read(self):
        helpers = web.js_slice('// -- iphone-miniapp helpers start --', '// -- iphone-miniapp helpers end --', self.js)
        web.node_ok(helpers + """
const assert = require('node:assert/strict');
for (const published of [null, true, [12], '12']) {
  assert.equal(parseFreshJson(JSON.stringify({published, checked_at: '2026-12-25T10:00:00Z'})), null);
}
let read = false;
const body = {text: async () => { read = true; return 'x'; }};
assert.rejects(readBoundedText(body, 1)).then(() => assert.equal(read, false));
""")

    def test_fresh_json_validation_and_bounded_reader(self):
        helpers = web.js_slice('// -- iphone-miniapp helpers start --', '// -- iphone-miniapp helpers end --', self.js)
        web.node_ok(helpers + """
const assert = require('node:assert/strict');
const good = parseFreshJson(JSON.stringify({
  published: 120,
  checked_at: '2026-12-26T08:00:00Z',
  countries: { DE: 25, US: 18, bad: 50, NL: -1, FR: '12' },
}));
assert.equal(good.published, 120);
assert.deepEqual(good.countries, { DE: 25, US: 18 });
assert.equal(parseFreshJson('x'.repeat(MAX_FRESH_BYTES + 1)), null);
assert.equal(parseFreshJson('{'), null);
assert.equal(parseFreshJson(JSON.stringify({ published: -1, checked_at: '2026-12-26T08:00:00Z' })), null);

assert.deepEqual(pickCountries({ DE: 25, NL: 4, US: 12 }, 'en').map(x => x.code), ['DE', 'US']);
assert.deepEqual(pickCountries({ NL: 4, AT: 2 }, 'en').map(x => x.code), ['AT', 'NL']);

let cancelled = false;
const oversized = new Response(new ReadableStream({
  pull(controller) { controller.enqueue(new Uint8Array(100)); },
  cancel() { cancelled = true; },
}));
readBoundedText(oversized, 150).then(
  () => { throw new Error('expected too_large'); },
  err => {
    assert.equal(err.message, 'too_large');
    assert.equal(cancelled, true);
  }
);
""")

    def test_guides_and_botfather_kit(self):
        en_guide = DOCS / 'start' / 'iphone-telegram.md'
        ru_guide = DOCS / 'start' / 'iphone-telegram.ru.md'
        for path, lang in ((en_guide, 'en'), (ru_guide, 'ru')):
            text = path.read_text(encoding='utf-8')
            fm = front_matter(path)
            self.assertEqual((fm['layout'], fm['lang'], fm['entrance'], fm['order']), ('guide', lang, 'open', 14.8))
            self.assertNotIn('—', text)
            self.assertIn('free-telegram-proxy', text)
            self.assertIn('iphone-without-computer', text)
            self.assertIn('https://proxyworkbench.com/iphone', text)
        self.assertIn('Ask an AI or write to the project', en_guide.read_text(encoding='utf-8'))
        self.assertIn('Спросите ИИ или напишите проекту', ru_guide.read_text(encoding='utf-8'))

        kit = (ROOT / 'packaging' / 'community' / 'telegram-bot.md').read_text(encoding='utf-8')
        self.assertIn('ключ бота (HTTP API Token) нигде не нужен', kit)
        self.assertIn('/newbot', kit)
        self.assertIn('/setabouttext', kit)
        self.assertIn('/setdescription', kit)
        self.assertIn('/setmenubutton', kit)
        self.assertIn('/setprivacypolicy', kit)
        self.assertIn('Configure Mini App', kit)
        self.assertIn('https://proxyworkbench.com/iphone.ru.html', kit)
        self.assertIn('https://proxyworkbench.com/iphone.html', kit)
        self.assertIn('https://proxyworkbench.com/privacy.ru.html', kit)
        self.assertIn('https://proxyworkbench.com/privacy.html', kit)
        for name in ('Proxy Workbench для iPhone', 'Proxy Workbench for iPhone'):
            self.assertIn(name, kit)
            self.assertNotIn('telegram', name.lower())
        # Verify character limits for About (<= 120) and Description (<= 512) inside table cells.
        for label, limit in (('Короткое описание (`About`)', 120), ('`About`', 120), ('Описание (`Description`)', 512), ('`Description`', 512)):
            for match in re.finditer(rf'\| \*\*{re.escape(label)}\*\* \| `([^`]+)` \|', kit):
                self.assertLessEqual(len(match.group(1)), limit, match.group(1))

    def test_auto_switching_profiles_apps_and_guide(self):
        # All 5 apps match share.deeplink() and ios_profile.app_number().
        from proxy_workbench.unblock.sharing import ios_profile

        expected = {}
        for app_id in ('sing-box', 'karing', 'hiddify', 'clash-mi', 'happ'):
            expected[f'store|{app_id}'] = str(ios_profile.app_number(app_id))
            for target_url in (
                'https://raw.githubusercontent.com/DavidVoitenko/proxy-workbench/servers/iphone.json',
                'https://raw.githubusercontent.com/DavidVoitenko/proxy-workbench/servers/iphone.yaml',
                'https://raw.githubusercontent.com/DavidVoitenko/proxy-workbench/servers/fresh.txt',
            ):
                expected[f'link|{app_id}|{target_url}'] = share.deeplink(app_id, target_url, 'Workbench')

        helpers = web.js_slice('// -- iphone-miniapp helpers start --', '// -- iphone-miniapp helpers end --', self.js)
        web.node_ok(helpers + f"""
const assert = require('node:assert/strict');
const expected = {expected!r};
for (const [key, want] of Object.entries(expected)) {{
  if (key.startsWith('store|')) {{
    const app = key.slice(6);
    assert.equal(APPS[app].store, want, key);
  }} else {{
    const [, app, url] = key.split('|');
    assert.equal(APPS[app].link(url), want, key);
  }}
}}
assert.equal(profileUrl(LIST_BASE, 'sing-box', 'ALL', ['DE']), LIST_BASE + 'iphone.json');
assert.equal(profileUrl(LIST_BASE, 'sing-box', 'DE', ['DE']), LIST_BASE + 'servers/DE.json');
assert.equal(profileUrl(LIST_BASE, 'sing-box', 'FR', ['DE']), LIST_BASE + 'iphone.json');
assert.equal(profileUrl(LIST_BASE, 'sing-box', '../bad', ['DE']), LIST_BASE + 'iphone.json');
assert.equal(profileUrl(LIST_BASE, 'clash', 'ALL', ['DE']), LIST_BASE + 'iphone.yaml');
assert.equal(profileUrl(LIST_BASE, 'clash', 'DE', ['DE']), LIST_BASE + 'servers/DE.yaml');
assert.equal(profileUrl(LIST_BASE, 'clash', 'FR', ['DE']), LIST_BASE + 'iphone.yaml');
assert.equal(profileUrl(LIST_BASE, 'links', 'DE', ['DE']), LIST_BASE + 'servers/DE.txt');
const parsed = parseFreshJson(JSON.stringify({{
  published: 50,
  checked_at: '2026-12-26T10:00:00Z',
  countries: {{ DE: 40, NL: 10 }},
  iphone_profiles: {{ sing_box: 48, clash: 48, countries: ['DE', 'bad', 'NL'] }},
}}));
assert.deepEqual(parsed.iphoneProfiles, {{ singBox: 48, clash: 48, countries: ['DE', 'NL'] }});
""")

        # sing-box is offered first and selected by default; previous buttons remain.
        self.assertIn('data-app="sing-box" aria-checked="true"', self.layout)
        for app_id in ('karing', 'hiddify', 'clash-mi', 'happ'):
            self.assertIn(f'data-app="{app_id}"', self.layout)
        self.assertLess(self.layout.index('data-app="sing-box"'), self.layout.index('data-app="karing"'))
        self.assertIn('id="ip-profile-note"', self.layout)
        self.assertIn('id="ip-ondemand"', self.layout)
        self.assertIn('id="ip-raw-address"', self.layout)
        self.assertIn('path="start/iphone-auto-switch"', self.layout)
        self.assertIn('Connect On Demand', self.data['en']['step3_ondemand_text'])
        self.assertIn('Подключаться по требованию', self.data['ru']['step3_ondemand_text'])

        en_guide = DOCS / 'start' / 'iphone-auto-switch.md'
        ru_guide = DOCS / 'start' / 'iphone-auto-switch.ru.md'
        for path, lang in ((en_guide, 'en'), (ru_guide, 'ru')):
            text = path.read_text(encoding='utf-8')
            fm = front_matter(path)
            self.assertEqual((fm['layout'], fm['lang'], fm['entrance'], fm['order']), ('guide', lang, 'open', 14.05))
            self.assertNotIn('—', text)
            self.assertNotIn('!', text)
            self.assertIn('iphone.json', text)
            self.assertIn('iphone.yaml', text)
        self.assertIn('Ask an AI or write to the project', en_guide.read_text(encoding='utf-8'))
        self.assertIn('Спросите ИИ или напишите проекту', ru_guide.read_text(encoding='utf-8'))
        self.assertIn('Подключаться по требованию', ru_guide.read_text(encoding='utf-8'))
        self.assertIn('Connect On Demand', en_guide.read_text(encoding='utf-8'))

