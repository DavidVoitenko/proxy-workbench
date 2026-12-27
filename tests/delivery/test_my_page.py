"""Home Screen page, its profile links and optional offline copy."""
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
from threading import Thread
import unittest
from urllib.parse import urljoin

from proxy_workbench.workspace.yaml import loads_own_texts, loads_yaml
from tests.support import web_support as web


ROOT = Path(__file__).resolve().parents[2]
DOCS = ROOT / 'docs'


class MyPageTests(unittest.TestCase):
    def test_localized_app_and_installation(self):
        layout = (DOCS / '_layouts/my.html').read_text(encoding='utf-8')
        texts = loads_own_texts((DOCS / '_data/my.yml').read_bytes())
        languages = {file.stem for file in (DOCS / '_data/site').glob('*.yml')}
        self.assertEqual(len(languages), 24)
        self.assertEqual(set(texts), languages)
        self.assertIn('hreflang="{{ item.code }}"', layout)
        self.assertIn('dir="{{ lang_dir }}"', layout)
        self.assertEqual(texts['en'].keys(), texts['ru'].keys())
        self.assertIn('apple-mobile-web-app-capable', layout)
        self.assertIn('apple-touch-icon.png', layout)
        self.assertIn('shortcuts://run-shortcut?name=Proxy%20Workbench', layout)
        self.assertIn('SagerNet/sing-box-for-apple', layout)
        self.assertIn('GPL', layout)
        self.assertEqual(layout.count('<h1'), 1)
        self.assertNotRegex(layout, r'(?:src|action)="https?://')
        for lang in sorted(languages):
            suffix = '' if lang == 'en' else '.' + lang
            self.assertEqual(texts['en'].keys(), texts[lang].keys(), lang)
            for value in texts[lang].values():
                self.assertIsInstance(value, str)
                self.assertTrue(value.strip())
                self.assertNotIn('—', value)
            page = f'my{suffix}.html'
            source = (DOCS / 'pages' / page).read_text(encoding='utf-8')
            fields = loads_yaml(source.split('---\n')[1])
            self.assertEqual((fields['layout'], fields['lang'], fields['key']), ('my', lang, 'my'))
            manifest = DOCS / 'assets' / f'my{suffix}.webmanifest'
            app = json.loads(manifest.read_text(encoding='utf-8'))
            self.assertEqual(app['name'], 'Proxy Workbench')
            self.assertEqual(app['display'], 'standalone')
            self.assertEqual(app['lang'], lang)
            for key in ('start_url', 'scope'):
                self.assertEqual(urljoin(manifest.as_uri(), app[key]), (DOCS / page).as_uri())
            for icon in app['icons']:
                self.assertTrue((manifest.parent / icon['src']).is_file())
            guide = (DOCS / 'start' / f'iphone-home-screen{suffix}.md').read_text(encoding='utf-8')
            self.assertIn('https://proxyworkbench.com/' + page, guide)
            self.assertIn('Start sing-box', guide)
            self.assertIn('16.4', guide)
            self.assertIn('GitHub', guide.strip().splitlines()[-1])
            self.assertNotIn('—', guide)
            self.assertIn('entrance: open', guide)
            self.assertIn('order: 14.06', guide)

    def test_trace_and_profiles_reject_bad_data(self):
        source = (DOCS / 'my.js').read_text(encoding='utf-8')
        helpers = web.js_slice('const isRegion =', 'async function readText', source)
        web.node_ok(helpers + r"""
const assert = require('node:assert/strict');
assert.deepEqual(parseTrace('ip=203.0.113.8\r\nloc=PT\r\n'), {ip:'203.0.113.8',country:'PT'});
assert.equal(parseTrace('loc=DE\nip=2001:0db8::1').ip, parseTrace('loc=DE\nip=2001:db8::1').ip);
for (const bad of [null, 'loc=ZZ\nip=1.1.1.1', 'loc=AB\nip=444.1.1.1', 'ip=1.2.3.4',
                   'ip=1.2.3.4\nloc=DE\nloc=PT','loc=DE\nip=:::','loc=<>\nip=1.1.1.1',
                   'ip=1.2.3.4\nloc=PT\n'+'x'.repeat(16384)]) assert.equal(parseTrace(bad), null);
const raw = {
  checked_at:'2025-01-01T00:00:00Z', published:25,
  countries:{PT:2,DE:14,FR:9,XX:5,NL:true,ES:'9',CA:100, '...':4},
  iphone_profiles:{sing_box:12,countries:['PT','DE','DE','XX','NL','ES','CA','...',['PT']]},
  unwanted:'ignored',
};
for (const bad of [null, [], {...raw,published:-1}, {...raw,published:'3'}, {...raw,published:Infinity},
                   {...raw,checked_at:'2025-02-31T01:00:00Z'}, {...raw,checked_at:[]},
                   {...raw,checked_at:'2099-01-01T00:00:00Z'}]) assert.equal(summary(bad), null);
const list = summary(raw);
assert.deepEqual(list.countries, {PT:2,DE:14});
assert.deepEqual(summary(list), list);
assert.ok(!('unwanted' in list));
assert.deepEqual(summary({...raw,iphone_profiles:null}).countries, {});
assert.deepEqual(summary({...raw,iphone_profiles:{sing_box:'1',countries:['PT']}}).countries,{});
const base='https://example.test/servers/';
for (const bad of ['FR', 'PT#', ['PT'], '../', '//', 'ES', '__proto__', 'ZZ', '']) {
  assert.equal(profile(base,bad,list),null);
}
assert.equal(profile(base,'PT',list).href,
  'sing-box://import-remote-profile?url=https%3A%2F%2Fexample.test%2Fservers%2Fservers%2FPT.json#Proxy%20Workbench%20PT');
assert.equal(profile(base,'ALL',null).href,
  'sing-box://import-remote-profile?url=https%3A%2F%2Fexample.test%2Fservers%2Fiphone.json#Proxy%20Workbench');
""")

    def test_bounded_download_and_cancellation(self):
        source = (DOCS / 'my.js').read_text(encoding='utf-8')
        web.node_ok(web.js_slice('async function readText', 'const get =', source) + r"""
const assert = require('node:assert/strict');
const window = new EventTarget();
let signal;
const fetch = async (url, opts) => {
  assert.equal(opts.credentials, 'omit');
  assert.equal(opts.redirect, 'error');
  assert.equal(opts.referrerPolicy, 'no-referrer');
  assert.equal(opts.cache, 'no-store');
  signal = opts.signal;
  if (url === 'cancel') {
    return new Promise((resolve, reject) => {
      signal.addEventListener('abort', () => reject(new Error('aborted')));
      window.dispatchEvent(new Event('pagehide'));
    });
  }
  return new Response(url, {status:url === 'error' ? 502 : 200});
};
(async () => {
  assert.equal(await readText('abcd',4),'abcd');
  assert.ok(signal.aborted);
  await assert.rejects(readText('abcé',4), /Too large/);
  assert.ok(signal.aborted);
  await assert.rejects(readText('error',100), /No response/);
  assert.ok(signal.aborted);
  await assert.rejects(readText('cancel',100), /aborted/);
})().catch(err => { console.error(err); process.exitCode = 1; });
""")

    def test_worker_keeps_each_language_in_its_own_cache(self):
        worker = (DOCS / 'my-sw.js').read_text(encoding='utf-8')
        languages = sorted(loads_own_texts((DOCS / '_data/my.yml').read_bytes()))
        web.node_ok("const languages = " + json.dumps(languages) + ";\n" + """
const assert = require('node:assert/strict');
for (const code of languages) {
  const name = code === 'en' ? 'my' : 'my.' + code;
  const root = 'https://example.test/docs/';
  const self = {registration: {scope: root + name + '.html'}, addEventListener() {}};
""" + worker + """
  assert.equal(lang, code);
  assert.equal(prefix, 'pw-my-' + code + '-');
  assert.ok(Number(version.slice(prefix.length)) > 8);
  assert.equal(files[0], self.registration.scope);
  assert.ok(files.includes(root + 'assets/' + name + '.webmanifest'));
  assert.equal(files.filter(url => url.endsWith('.html')).length, 1);
}
""")

    def test_worker_handles_only_the_local_shell(self):
        worker = (DOCS / 'my-sw.js').read_text(encoding='utf-8')
        web.node_ok("""
const assert = require('node:assert/strict');
const scope = 'https://example.test/site/my.ru.html';
const events = {};
const self = {registration: {scope}, addEventListener: (key, fn) => {events[key] = fn;}};
const matches = [];
const caches = {match: async (url, opts) => {
  assert.match(opts.cacheName, /^pw-my-ru-[0-9]+$/);
  matches.push(url);
  return {url, type:'basic', status:200, redirected:false};
}};
const fetch = () => assert.fail('cached files must work without the network');
""" + worker + """
for (const url of [scope+'?x=3#home', 'https://example.test/site/my.js', 'https://example.test/site/my.css',
                   'https://example.test/site/my.html', 'https://example.test/site/iphone.ru.html',
                   'https://www.cloudflare.com/cdn-cgi/trace', 'https://example.test/other/my.js',
                   'https://external.test/my.js', 'https://example.test/site/my.js?other=1']) {
  const request = {method:'GET',mode:url.startsWith(scope)?'navigate':'cors',url};
  events.fetch({request,respondWith(){}});
  events.fetch({request:{...request,method:'POST'},respondWith(){assert.fail('POST');}});
}
assert.deepEqual(matches,[scope,'https://example.test/site/my.js','https://example.test/site/my.css']);
""")


class LocalSite(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1' and os.environ.get('PROXY_WORKBENCH_SITE'),
                     'needs Playwright and a built site')
class MyBrowserTests(unittest.TestCase):
    def setUp(self):
        from playwright.sync_api import sync_playwright

        folder = Path(os.environ['PROXY_WORKBENCH_SITE'])
        server = self.enterContext(ThreadingHTTPServer(('127.0.0.1', 0), partial(LocalSite, directory=str(folder))))
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(thread.join)
        self.addCleanup(server.shutdown)
        self.root = f'http://127.0.0.1:{server.server_port}/'
        engine = self.enterContext(sync_playwright()).chromium
        browser = engine.launch(headless=True)
        self.addCleanup(browser.close)
        self.context = browser.new_context(is_mobile=True, has_touch=True, viewport=dict(width=320, height=568))
        self.page = self.context.new_page()
        self.errors = []
        self.page.on('pageerror', lambda error: self.errors.append(str(error)))

    def test_private_window_and_share_fallback(self):
        from playwright.sync_api import expect

        page = self.page
        page.add_init_script("""
            Object.defineProperty(window, 'localStorage', {get() { throw new Error('unavailable'); }});
            Object.defineProperty(navigator, 'share', {value: undefined});
            Object.defineProperty(navigator, 'clipboard', {value: undefined});
            window.fetch = async () => new Response('ip=2001:db8::1\\nloc=PT');
        """)
        page.goto(self.root + 'my.html?private=1')
        page.locator('#check').click()
        expect(page.locator('#status')).to_have_text('Portugal')
        expect(page.locator('#thanks')).to_be_hidden()
        page.locator('#same').click()
        expect(page.locator('#answer')).to_contain_text('VPN may be off')
        page.locator('#check').click()
        expect(page.locator('#difference')).to_contain_text('same')
        expect(page.locator('#answer')).to_be_empty()
        page.locator('footer .share').click()
        expect(page.locator('#share-result')).to_have_text('https://proxyworkbench.com/my.html')
        self.assertEqual(self.errors, [])

    def test_first_run_country_check_shortcut_offline_and_undo(self):
        from playwright.sync_api import expect

        page, context, root = self.page, self.context, self.root
        page.add_init_script("""
            window.calls = [];
            window.shares = [];
            Object.defineProperty(navigator, 'share', {value: async data => shares.push(data)});
            window.trace = 'ip=203.0.113.9\\nloc=PT\\n';
            window.catalog = {published:32, checked_at:new Date().toISOString().replace(/\\.\\d+Z$/, 'Z'),
                              countries:{DE:29,PT:2,GB:1},iphone_profiles:{sing_box:12,countries:['DE','PT']}};
            window.fetch = async (url, opts) => {
              calls.push(String(url));
              if (url === 'https://www.cloudflare.com/cdn-cgi/trace') return new Response(trace);
              if (url.endsWith('/fresh.json')) return new Response(JSON.stringify(catalog));
              throw new Error('unexpected network call');
            };
            document.addEventListener('click', event => {
              if (event.target.closest('a[href^="shortcuts:"],a[href^="sing-box:"]')) event.preventDefault();
            });
        """)
        page.goto(root + 'my.ru.html?private=1#fragment')
        power = page.locator('#power')
        save = page.locator('#save')
        shortcut = page.locator('#use-shortcut')
        expect(save).to_be_enabled()
        expect(save).not_to_be_checked()
        expect(shortcut).not_to_be_checked()
        expect(power).to_have_attribute('href', '#setup')
        self.assertEqual(page.evaluate('Object.keys(localStorage)'), [])
        self.assertEqual(page.evaluate('navigator.serviceWorker.getRegistrations().then(rs => rs.length)'), 0)
        power.click()
        expect(page.locator('#setup .import')).to_be_visible()
        page.locator('#shortcut summary').click()
        shortcut.check()
        expect(power).to_have_attribute('href', 'shortcuts://run-shortcut?name=Proxy%20Workbench')
        power.click()
        expect(page.locator('#pending')).to_be_visible()
        expect(page.locator('#status')).to_have_text('VPN не проверен')
        self.assertEqual(page.evaluate('calls'), [])
        page.locator('#profiles summary').click()
        expect(page.locator('#count')).to_contain_text('32')
        expect(page.locator('#stale')).to_be_hidden()
        choices = page.locator('#country')
        expect(choices.locator('option')).to_have_count(3)
        choices.select_option('PT')
        self.assertTrue(page.locator('#profiles .import').get_attribute('href').endswith(
            'servers%2Fservers%2FPT.json#Proxy%20Workbench%20PT'))
        self.assertEqual(page.evaluate('calls'), [page.locator('main').get_attribute('data-base') + 'fresh.json'])
        page.evaluate("catalog.iphone_profiles.countries = ['DE']; catalog.checked_at = '2025-01-01T00:00:00Z'")
        page.locator('#refresh').click()
        expect(page.locator('#stale')).to_be_visible()
        expect(choices).to_have_value('PT')
        self.assertIsNone(page.locator('#profiles .import').get_attribute('href'))
        choices.select_option('DE')
        page.locator('#profiles summary').click()
        check = page.locator('#check')
        page.evaluate("window.good = trace; trace = 'loc=PT'")
        check.click()
        expect(page.locator('#check-error')).to_be_visible()
        expect(page.locator('#thanks')).to_be_hidden()
        expect(page.locator('#status')).to_have_text('VPN не проверен')
        page.evaluate('trace = good')
        check.click()
        expect(page.locator('#status')).to_have_text('Португалия')
        page.locator('#same').click()
        expect(page.locator('#thanks')).to_be_hidden()
        page.locator('#different').click()
        expect(page.locator('#thanks')).to_be_visible()
        expect(page.locator('#answer')).to_contain_text('Похоже')
        page.locator('#thanks .share').click()
        self.assertEqual(page.evaluate('shares'), [{'title': 'Proxy Workbench', 'url': 'https://proxyworkbench.com/my.ru.html'}])
        page.locator('#dismiss').click()
        page.evaluate("trace = good.replace('113.9','113.10')")
        check.click()
        expect(page.locator('#difference')).to_contain_text('изменился')
        expect(page.locator('#thanks')).to_be_hidden()
        self.assertNotIn('PT', page.evaluate('JSON.stringify(localStorage)'))
        page.locator('.to-home').click()
        save.check()
        expect(page.locator('#saved')).to_have_text('Копия доступна без сети', timeout=20000)
        self.assertEqual(page.evaluate('navigator.serviceWorker.getRegistrations().then(rs => rs.map(r => r.scope))'),
                         [root + 'my.ru.html'])
        self.assertNotIn('203.0.113', page.evaluate('JSON.stringify(localStorage)'))
        for el in ('#help summary', '#setup summary', '#shortcut summary'):
            page.locator(el).click()
        self.assertLessEqual(page.evaluate('document.documentElement.scrollWidth'), 320)
        context.set_offline(True)
        page.reload()
        expect(page.locator('#offline')).to_be_visible()
        expect(page.locator('#status')).to_have_text('Португалия')
        expect(page.locator('#count')).to_contain_text('32')
        expect(page.locator('#country-name')).to_have_text('Германия')
        expect(page.locator('#compare')).to_be_hidden()
        expect(power).to_have_attribute('href', 'shortcuts://run-shortcut?name=Proxy%20Workbench')
        self.assertEqual(page.evaluate('calls'), [])
        context.set_offline(False)
        page.locator('#shortcut summary').click()
        shortcut.uncheck()
        expect(power).to_have_attribute('href', '#setup')
        page.locator('#home summary').click()
        save.uncheck()
        expect(save).to_be_enabled()
        expect(page.locator('#saved')).to_be_empty()
        self.assertEqual(page.evaluate('caches.keys()'), [])
        self.assertEqual(page.evaluate('Object.keys(localStorage)'), ['pw.my.thanks'])
        page.reload()
        expect(page.locator('#status')).to_have_text('VPN не проверен')
        expect(power).to_have_attribute('href', '#setup')
        self.assertEqual(page.evaluate('navigator.serviceWorker.getRegistrations().then(rs => rs.length)'), 0)
        check.click()
        expect(page.locator('#compare')).to_be_visible()
        expect(page.locator('#thanks')).to_be_hidden()
        self.assertEqual(self.errors, [])

    def test_both_entry_points_verify_before_import_and_offer_a_check_on_return(self):
        from playwright.sync_api import expect

        page = self.page
        page.add_init_script(r"""
            window.requests = [];
            window.catalog = {published:32, checked_at:'2025-01-01T00:00:00Z',
                              countries:{DE:29,PT:3},iphone_profiles:{sing_box:12,countries:['DE','PT']}};
            window.fetch = async (url, options) => {
              requests.push(String(url));
              if (url.endsWith('/trace')) return new Response('ip=203.0.113.8\nloc=PT');
              if (!url.endsWith('/fresh.json')) throw Error('unexpected request');
              if (window.hold) await new Promise(resolve => window.resume = resolve);
              return Response.json(catalog);
            };
            document.addEventListener('click', event => {
              if (event.target.closest('a[href^="sing-box:"]')) event.preventDefault();
            });
        """)
        for home in (True, False):
            with self.subTest(home=home):
                page.goto(self.root + ('my.ru.html' if home else 'iphone.ru.html'))
                if home:
                    page.locator('#power').click()
                box = page.locator('#setup .smart' if home else '#ip-smart')
                add = page.locator('#setup .import' if home else '#ip-add')
                note = page.locator('#setup .smart-result' if home else '#ip-smart-result')
                before = add.get_attribute('href')
                self.assertIn('iphone.json', before)
                expect(box).not_to_be_checked()
                self.assertEqual(page.evaluate('requests'), [])
                box.click()
                expect(note).to_contain_text('выбран обычный профиль')
                expect(box).not_to_be_checked()
                expect(add).to_have_attribute('href', before)
                page.evaluate('catalog.iphone_profiles.smart = {json:{countries:["DE"]}}; window.hold = true')
                box.check()
                page.wait_for_function('typeof window.resume === "function"')
                self.assertIsNone(add.get_attribute('href'))
                page.evaluate('window.hold = false; window.resume()')
                expect(note).to_be_hidden()
                self.assertIn('iphone.ru.json', add.get_attribute('href'))
                if home:
                    expect(page.locator('#profiles .smart')).to_be_checked()
                    self.assertEqual(page.locator('#profiles .import').get_attribute('href'), add.get_attribute('href'))
                box.uncheck()
                expect(add).to_have_attribute('href', before)
                add.click()
                page.evaluate("""() => {
                  for (const hidden of [true, false]) {
                    Object.defineProperty(document, 'hidden', {configurable:true, value:hidden});
                    document.dispatchEvent(new Event('visibilitychange'));
                  }
                }""")
                expect(page.locator('#pending')).to_be_visible()
                expect(page.locator('#check')).to_be_focused()
                self.assertEqual(len(page.evaluate('requests')), 2)
                self.assertTrue(all(u.endswith('/fresh.json') for u in page.evaluate('requests')))
                page.locator('#check').click()
                expect(page.locator('#observed')).to_have_text('Португалия')
                expect(page.locator('#check-refresh')).to_be_visible()
                page.locator('#same').click()
                expect(page.locator('#answer')).to_contain_text('другую страну')
                page.evaluate("catalog.checked_at = new Date().toISOString().replace(/\\.\\d+Z$/, 'Z')")
                page.locator('#check-refresh').click()
                expect(page.locator('#check-stale')).to_be_hidden()
                self.context.set_offline(True)
                page.locator('#check').click()
                expect(page.locator('#check-error')).to_contain_text('Wi-Fi')
                self.context.set_offline(False)
                self.assertEqual(self.errors, [])
