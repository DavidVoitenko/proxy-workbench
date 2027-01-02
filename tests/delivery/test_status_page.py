# SPDX-License-Identifier: GPL-3.0-only
"""The "Is it working now?" status page (docs/pages/status*.html) and Telegram bot /status command."""
from __future__ import annotations

import json
import os
from pathlib import Path
import re
import subprocess
import unittest

from proxy_workbench.workspace.yaml import loads_own_texts, loads_yaml
from tests.support import web_support as web


ROOT = Path(__file__).resolve().parents[2]
DOCS = ROOT / 'docs'
OUTSIDE = re.compile(r'''(?:src|srcset|action)=["']\s*(?:https?:)?//|@import|url\((?!#|%23)|'''
                     r'''<link[^>]+rel=["'](?:stylesheet|preload|preconnect)[^>]+href=["']\s*(?:https?:)?//''', re.I)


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
        for idx, item in enumerate(value):
            yield from texts(item, f'{trail}[{idx}]')
    else:
        yield trail, value


def front_matter(path):
    raw = path.read_text(encoding='utf-8').split('---\n')[1]
    return loads_yaml('\n'.join(line for line in raw.splitlines() if '[' not in line) + '\n')


def load_status_i18n():
    return loads_own_texts((DOCS / '_data/status.yml').read_bytes())


class StatusPageStaticTests(unittest.TestCase):
    def test_data_pages_layout_css_js_and_safety(self):
        data = load_status_i18n()
        self.assertEqual(set(data), {'en', 'ru', 'ar'})
        self.assertEqual(shape(data['en']), shape(data['ru']))
        self.assertEqual(shape(data['en']), shape(data['ar']))
        for code, own in data.items():
            with self.subTest(lang=code):
                self.assertIn('Proxy Workbench', own['title'])
                self.assertLessEqual(len(own['title']), 85)
                self.assertTrue(20 <= len(own['description']) <= 175, len(own['description']))
                for trail, val in texts(own):
                    self.assertTrue(isinstance(val, str) and val.strip(), trail)
                    self.assertNotIn('!', val, trail)
                    self.assertNotIn('—', val, trail)
                # Never claim everything is broken.
                self.assertNotIn('всё сломано', own['state_unknown'].lower())
                self.assertNotIn('everything is broken', own['state_unknown'].lower())

        for name, expected_lang in (('status.html', 'en'), ('status.ru.html', 'ru')):
            fields = front_matter(DOCS / 'pages' / name)
            self.assertEqual((fields['layout'], fields['lang'], fields['key']), ('status', expected_lang, 'status'))
            self.assertEqual(fields['scripts'], ['status.js'])
            self.assertNotIn('styles', fields, 'base.html auto-loads status.css for layout: status')

        layout = (DOCS / '_layouts/status.html').read_text(encoding='utf-8')
        self.assertNotRegex(layout, OUTSIDE)
        self.assertNotIn('href="https://t.me/ProxyWorkbenchBot"', layout)
        for marker in ('<noscript>', 'servers', 'fresh.json', 'status-i18n', 'id="st-verdict"',
                       'id="st-sentence"', 'role="status"', 'aria-live="polite"', 'id="st-bars"',
                       'id="st-services"', 'id="st-honest"', 'site.telegram_bot_url', 'start/it-does-not-work'):
            self.assertIn(marker, layout, marker)

        css = (DOCS / 'status.css').read_text(encoding='utf-8')
        self.assertNotRegex(css, OUTSIDE)
        css_code = re.sub(r'/\*.*?\*/', '', css, flags=re.S)
        self.assertNotRegex(css_code, r'(?i)\b(?:red|crimson|firebrick|darkred|maroon)\b|#(?:f00|ff0000|e00|d00|c00|dc2626|ef4444|b91c1c)\b')

        script = (DOCS / 'status.js').read_text(encoding='utf-8')
        self.assertNotIn('innerHTML', script)
        self.assertNotIn('location.search', script)
        self.assertNotIn('URLSearchParams', script)
        self.assertNotIn('?state=', script)
        self.assertIn('raw.githubusercontent.com', script)
        self.assertIn('raw.githack.com', script)
        self.assertIn('AbortController', script)
        self.assertIn('MAX_BYTES', script)
        self.assertIn("headers.get('date')", script)

        footer = (DOCS / '_includes/footer.html').read_text(encoding='utf-8')
        self.assertIn('include link.html path="status"', footer)

        readme = (ROOT / 'README.md').read_text(encoding='utf-8')
        self.assertNotIn('status.html', readme)


class StatusPageJsTests(unittest.TestCase):
    def run_case(self, lang, scenarios_js):
        data = load_status_i18n()[lang]
        script = (DOCS / 'status.js').read_text(encoding='utf-8')
        code = f"""
const assert = require('node:assert/strict');
const i18n = {json.dumps(data, ensure_ascii=False)};
const LANG = {json.dumps(lang)};
const SCRIPT = {json.dumps(script)};

function makeDom() {{
  const nodes = {{}};
  const mk = (tag, id = '') => {{
    const classes = new Set();
    const n = {{
      tag, id, textContent: '', hidden: false, disabled: false, dataset: {{}}, children: [], attrs: {{}}, listeners: {{}},
      classList: {{
        add(...cs) {{ cs.forEach(c => classes.add(c)); }},
        remove(...cs) {{ cs.forEach(c => classes.delete(c)); }},
        contains(c) {{ return classes.has(c); }},
      }},
      setAttribute(k, v) {{ this.attrs[k] = String(v); }},
      getAttribute(k) {{ return this.attrs[k] ?? null; }},
      removeAttribute(k) {{ delete this.attrs[k]; }},
      append(...items) {{ this.children.push(...items); }},
      replaceChildren(...items) {{ this.children = [...items]; }},
      addEventListener(ev, fn) {{ (this.listeners[ev] ??= []).push(fn); }},
    }};
    return n;
  }};
  const main = mk('main');
  main.dataset.lang = LANG;
  nodes['status-i18n'] = {{ textContent: JSON.stringify(i18n) }};
  const doc = {{
    querySelector: sel => sel === 'main.status-page' ? main : null,
    getElementById: id => nodes[id] ??= mk('div', id),
    createElement: tag => mk(tag),
  }};
  return {{ doc, get: id => doc.getElementById(id) }};
}}

const iso = ts => new Date(ts).toISOString().replace(/\\.\\d{{3}}Z$/, 'Z');
const flush = () => new Promise(r => setTimeout(r, 25));

async function runScenario({{ nowMs, headerDate, files, failRaw = false, failAll = false }}) {{
  const origNow = Date.now;
  Date.now = () => nowMs;
  const dom = makeDom();
  const asked = [];
  const fakeFetch = async (url) => {{
    asked.push(url);
    if (failAll) throw new Error('offline');
    if (failRaw && url.startsWith('https://raw.githubusercontent.com/')) throw new Error('blocked');
    const name = url.split('/').pop();
    const val = files[name];
    if (val === undefined) return new Response('', {{ status: 404 }});
    if (typeof val === 'function') return val();
    const headers = new Headers({{ 'content-type': 'application/json' }});
    if (headerDate) headers.set('date', new Date(headerDate).toUTCString());
    const body = typeof val === 'string' ? val : JSON.stringify(val);
    return new Response(body, {{ status: 200, headers }});
  }};
  const fn = new Function('document', 'fetch', 'setTimeout', 'clearTimeout', 'AbortController', 'TextDecoder', 'Intl', 'Date', 'JSON', SCRIPT);
  try {{
    fn(dom.doc, fakeFetch, setTimeout, clearTimeout, AbortController, TextDecoder, Intl, Date, JSON);
    await flush();
    return {{ ...dom, asked }};
  }} finally {{
    Date.now = origNow;
  }}
}}

const BASE = Date.parse('2027-01-02T15:00:00Z');
const makeHistory = (servers = 2000, endTs = BASE - 2 * 3600000, count = 24) => ({{
  schema: 1,
  rows: Array.from({{ length: count }}, (_, i) => ({{
    t: iso(endTs - (count - 1 - i) * 3 * 3600000),
    servers,
    proxies: 200,
    survival: {{ tested: 300, alive: 270 }},
  }})),
}});
const makeFresh = (overrides = {{}}) => ({{
  schema: 1,
  checked_at: iso(BASE - 2 * 3600000),
  asked: 10000,
  opened: 5500,
  answered: 4500,
  published: 1800,
  countries: {{ DE: 100, NL: 90, US: 80, FR: 70, GB: 60, JP: 50 }},
  ...overrides,
}});
const makeOpens = (overrides = {{}}) => ({{
  schema: 1,
  checked_at: iso(BASE - 2 * 3600000),
  services: [{{ id: 'chatgpt', name: 'ChatGPT' }}, {{ id: 'reddit', name: 'Reddit' }}],
  countries: {{
    DE: {{ chatgpt: {{ asked: 2, opened: 2, refused: 0 }}, reddit: {{ asked: 2, opened: 0, refused: 2 }} }},
    NL: {{ chatgpt: {{ asked: 2, opened: 1, refused: 1 }}, reddit: {{ asked: 2, opened: 1, refused: 1 }} }},
  }},
  ...overrides,
}});
const makeProxies = (overrides = {{}}) => ({{
  checked_at: iso(BASE - 2 * 3600000),
  asked: 5000, opened: 300, answered: 250, published: 220,
  ...overrides,
}});

(async () => {{
{scenarios_js}
}})().catch(e => {{ console.error(e); process.exitCode = 1; }});
"""
        web.node_ok(code)

    def test_states_validation_mirrors_and_clock_skew_in_en_ru_ar(self):
        scenarios = r"""
  // 1. Fresh green state + 7-day bars with SR text + services + proxies
  let r = await runScenario({
    nowMs: BASE,
    files: { 'fresh.json': makeFresh(), 'history.json': makeHistory(2000), 'opens.json': makeOpens(), 'proxies.json': makeProxies() },
  });
  assert.ok(r.get('st-verdict').classList.contains('is-ok'), LANG + ' fresh ok');
  const expectedStart = i18n.state_ok.split('{n}')[0];
  assert.ok(r.get('st-sentence').textContent.includes(expectedStart.trim()), r.get('st-sentence').textContent);
  assert.equal(r.get('st-bars').children.length, 24);
  for (const li of r.get('st-bars').children) {
    const sr = li.children.find(c => c.attrs && c.attrs.class === 'site-hidden');
    assert.ok(sr && sr.textContent.length > 5, 'bar missing screen-reader label');
  }
  assert.equal(r.get('st-services').children.length, 2);
  assert.equal(r.get('st-numbers').hidden, false);

  // 2. Half as many (800 vs median 2000) -> yellow
  r = await runScenario({
    nowMs: BASE,
    files: { 'fresh.json': makeFresh({ published: 800, countries: { DE: 100 } }), 'history.json': makeHistory(2000) },
  });
  assert.ok(r.get('st-verdict').classList.contains('is-warn'), LANG + ' half warn');
  assert.equal(r.get('st-sentence').textContent, i18n.state_warn);

  // 3. 6 hours old -> yellow
  r = await runScenario({
    nowMs: BASE,
    files: { 'fresh.json': makeFresh({ checked_at: iso(BASE - 6 * 3600000) }), 'history.json': makeHistory(2000) },
  });
  assert.ok(r.get('st-verdict').classList.contains('is-warn'), LANG + ' 6h warn');
  assert.equal(r.get('st-sentence').textContent, i18n.state_warn);

  // 4. 2 days old -> grey with stale note
  r = await runScenario({
    nowMs: BASE,
    files: { 'fresh.json': makeFresh({ checked_at: iso(BASE - 48 * 3600000) }), 'history.json': makeHistory(2000) },
  });
  assert.ok(r.get('st-verdict').classList.contains('is-unknown'), LANG + ' 2d unknown');
  assert.equal(r.get('st-sentence').textContent, i18n.state_unknown);

  // 5. Broken JSON -> grey with offline note
  r = await runScenario({
    nowMs: BASE,
    files: { 'fresh.json': '{not json', 'history.json': '{bad' },
  });
  assert.ok(r.get('st-verdict').classList.contains('is-unknown'), LANG + ' broken json');
  assert.equal(r.get('st-detail').textContent, i18n.state_offline_note);

  // 6. No network -> grey with GitHub-blocked note
  r = await runScenario({ nowMs: BASE, files: {}, failAll: true });
  assert.ok(r.get('st-verdict').classList.contains('is-unknown'), LANG + ' no network');
  assert.equal(r.get('st-detail').textContent, i18n.state_offline_note);

  // 7. Mirror fallback raw.githubusercontent.com -> raw.githack.com
  r = await runScenario({
    nowMs: BASE,
    failRaw: true,
    files: { 'fresh.json': makeFresh(), 'history.json': makeHistory(2000) },
  });
  assert.ok(r.get('st-verdict').classList.contains('is-ok'), LANG + ' mirror ok');
  assert.ok(r.asked.some(u => u.startsWith('https://raw.githack.com/')));

  // 8. Strange values treated as missing -> grey
  for (const bad of [
    makeFresh({ published: -5 }),
    makeFresh({ published: '1800' }),
    makeFresh({ published: 99999 }),
    makeFresh({ checked_at: '2027-02-30T00:00:00Z' }),
    JSON.stringify({ schema: 1, pad: 'x'.repeat(2 * 1024 * 1024 + 64) }),
  ]) {
    r = await runScenario({ nowMs: BASE, files: { 'fresh.json': bad } });
    assert.ok(r.get('st-verdict').classList.contains('is-unknown'), LANG + ' invalid rejected');
  }

  // 9. Visitor clock off by +1 day and -1 day -> HTTP Date header fixes it
  for (const skew of [86400000, -86400000]) {
    r = await runScenario({
      nowMs: BASE + skew,
      headerDate: BASE,
      files: { 'fresh.json': makeFresh(), 'history.json': makeHistory(2000) },
    });
    assert.ok(r.get('st-verdict').classList.contains('is-ok'), LANG + ' skew ' + skew);
  }

  // 10. Mixed HTTP Date headers: only fresh.json sends Date while clock is behind by 1 day.
  {
    const origNow = Date.now;
    Date.now = () => BASE - 86400000;
    const dom = makeDom();
    const fakeFetch = async (url) => {
      const name = url.split('/').pop();
      const map = { 'fresh.json': makeFresh(), 'history.json': makeHistory(2000), 'opens.json': makeOpens(), 'proxies.json': makeProxies() };
      const headers = new Headers({ 'content-type': 'application/json' });
      if (name === 'fresh.json') headers.set('date', new Date(BASE).toUTCString());
      return new Response(JSON.stringify(map[name]), { status: 200, headers });
    };
    const fn = new Function('document', 'fetch', 'setTimeout', 'clearTimeout', 'AbortController', 'TextDecoder', 'Intl', 'Date', 'JSON', SCRIPT);
    try {
      fn(dom.doc, fakeFetch, setTimeout, clearTimeout, AbortController, TextDecoder, Intl, Date, JSON);
      await flush();
    } finally {
      Date.now = origNow;
    }
    assert.ok(dom.get('st-verdict').classList.contains('is-ok'), LANG + ' mixed date verdict');
    assert.equal(dom.get('st-bars').children.length, 24, LANG + ' mixed date bars');
    assert.equal(dom.get('st-services').children.length, 2, LANG + ' mixed date services');
    assert.notEqual(dom.get('st-stat-proxies').textContent, i18n.stat_unavailable, LANG + ' mixed date proxies');
  }

  // 11. Zero published servers with fresh timestamp and no history.json must not say "No newer check has arrived yet".
  r = await runScenario({
    nowMs: BASE,
    files: { 'fresh.json': makeFresh({ checked_at: iso(BASE - 600000), asked: 100, opened: 50, answered: 10, published: 0, countries: {} }) },
  });
  assert.ok(r.get('st-verdict').classList.contains('is-warn'), LANG + ' zero published warn');
  assert.notEqual(r.get('st-detail').textContent, i18n.state_warn_old.replace('{n}', '0').replace('{when}', i18n.just_now), LANG + ' zero published detail');
  assert.ok(!r.get('st-detail').textContent.includes(i18n.state_warn_old.split('{when}')[1].trim()), LANG + ' zero published false old text');

  // 12. Missing proxies.json falls back to fresh.proxies embedded in fresh.json.
  r = await runScenario({
    nowMs: BASE,
    files: { 'fresh.json': makeFresh({ proxies: makeProxies({ published: 220 }) }), 'history.json': makeHistory(2000) },
  });
  assert.equal(r.get('st-stat-proxies').textContent, new Intl.NumberFormat(LANG).format(220), LANG + ' fresh.proxies fallback');
"""
        for lang in ('ru', 'en', 'ar'):
            with self.subTest(lang=lang):
                self.run_case(lang, scenarios)


class StatusBotTests(unittest.TestCase):
    def test_worker_status_command_all_states_and_top_countries(self):
        script = r"""
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {webcrypto} from 'node:crypto';
if (!globalThis.crypto) globalThis.crypto = webcrypto;
const worker = (await import('data:text/javascript;base64,' + readFileSync('packaging/telegram-bot/worker.js').toString('base64'))).default;
const dialog = JSON.parse(readFileSync('packaging/telegram-bot/dialog.json', 'utf8'));
const origin = 'https://work.example.org';
const env = {BOT_TOKEN: '123456:' + 'T'.repeat(35), WEBHOOK_SECRET: 's'.repeat(40), WORKER_URL: origin};
const BASE = Date.parse('2027-01-02T15:00:00Z');
Date.now = () => BASE;
const iso = ts => new Date(ts).toISOString().replace(/\.\d{3}Z$/, 'Z');
const listBase = 'https://raw.githubusercontent.com/DavidVoitenko/proxy-workbench/servers/';
let files = {}, sent = [], uid = 0;

globalThis.fetch = async (url, opts) => {
  if (url.startsWith(listBase)) {
    const name = url.slice(listBase.length);
    const val = files[name];
    if (val === undefined) return new Response('', {status: 404});
    if (val === 'throw') throw new Error('offline');
    return new Response(typeof val === 'string' ? val : JSON.stringify(val), {
      status: 200, headers: {'content-type': 'application/json', 'date': new Date(BASE).toUTCString()},
    });
  }
  sent.push(JSON.parse(opts.body));
  return Response.json({ok: true, result: true});
};

const hist = (servers = 2000) => ({
  schema: 1,
  rows: Array.from({length: 24}, (_, i) => ({t: iso(BASE - (24 - i) * 3600000), servers})),
});
const fresh = (over = {}) => ({
  schema: 1, checked_at: iso(BASE - 2 * 3600000), published: 1800,
  countries: {DE: 100, NL: 90, US: 80, FR: 70, GB: 60, JP: 50, ES: 40},
  ...over,
});

async function ask(lang) {
  sent = [];
  const id = 1000 + (++uid);
  const res = await worker.fetch(new Request(origin + '/telegram', {
    method: 'POST',
    headers: {'Content-Type': 'application/json', 'X-Telegram-Bot-Api-Secret-Token': env.WEBHOOK_SECRET},
    body: JSON.stringify({
      update_id: uid,
      message: {from: {id, is_bot: false, language_code: lang}, chat: {id, type: 'private'}, text: '/status'},
    }),
  }), env);
  assert.equal(res.status, 200);
  assert.equal(sent.length, 1);
  return sent[0];
}

for (const lang of ['ru', 'en']) {
  const d = dialog[lang];
  // ok
  files = {'fresh.json': fresh(), 'history.json': hist(2000)};
  let m = await ask(lang);
  assert.ok(m.text.includes(d.statusOk.split('{n}')[0].trim()), m.text);
  const topLines = m.text.split(d.statusTop)[1].trim().split('\n\n')[0].split('\n').filter(Boolean);
  assert.equal(topLines.length, 5, 'must show top 5 countries');
  const btns = m.reply_markup.inline_keyboard.flat();
  assert.ok(btns.some(b => b.callback_data === 'help'), 'must include help button');
  assert.ok(btns.some(b => b.url === (lang === 'ru' ? 'https://proxyworkbench.com/status.ru.html' : 'https://proxyworkbench.com/status.html')));

  // warn (half as many)
  files = {'fresh.json': fresh({published: 800, countries: {DE: 100}}), 'history.json': hist(2000)};
  m = await ask(lang);
  assert.ok(m.text.includes(d.statusWarn), m.text);

  // warn (6 h old)
  files = {'fresh.json': fresh({checked_at: iso(BASE - 6 * 3600000)}), 'history.json': hist(2000)};
  m = await ask(lang);
  assert.ok(m.text.includes(d.statusWarn), m.text);

  // unknown (2 days old)
  files = {'fresh.json': fresh({checked_at: iso(BASE - 48 * 3600000)}), 'history.json': hist(2000)};
  m = await ask(lang);
  assert.ok(m.text.includes(d.statusUnknown), m.text);

  // unknown (offline)
  files = {'fresh.json': 'throw', 'history.json': 'throw'};
  m = await ask(lang);
  assert.ok(m.text.includes(d.statusUnknown) && m.text.includes(d.statusOffline), m.text);
}
console.log('worker status ok');
"""
        res = subprocess.run(['node', '--input-type=module', '-e', script], cwd=ROOT, text=True, capture_output=True, timeout=30)
        self.assertEqual(res.returncode, 0, res.stderr[-1400:])

    def test_serverless_bot_status_command_and_cache(self):
        script = r"""
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {createContext, runInContext, SourceTextModule, SyntheticModule} from 'node:vm';

const root = new URL('./packaging/telegram-bot/serverless/tgcloud/', 'file://' + process.cwd() + '/');
const context = createContext(typeof Uint8Array.fromBase64 === 'function' ? {} : {atob, btoa});
const BASE = Date.parse('2027-01-02T15:00:00Z');
const iso = ts => new Date(ts).toISOString().replace(/\.\d{3}Z$/, 'Z');
const origNow = Date.now;
Date.now = () => BASE;
runInContext(`Date.now = () => ${BASE};`, context);

let files = {}, fetches = 0, calls = [], uid = 0;
const store = () => {
  const m = new Map();
  return {
    clear() { m.clear(); },
    async get(k) { return m.get(k) ?? null; },
    async set(k, v) { m.set(k, v); },
    async add(k, v) { if (m.has(k)) return false; m.set(k, v); return true; },
    async incr(k) { const n = (m.get(k) || 0) + 1; m.set(k, n); return n; },
    async delete(k) { return m.delete(k); },
  };
};
const sdk = {
  cache: store(), kv: store(),
  tasks: {async enqueue() {}},
  async fetch(url) {
    fetches++;
    const name = url.split('/').pop();
    const val = files[name];
    if (val === 'throw') throw new Error('offline');
    if (val === undefined) return {status: 404, text: async () => ''};
    return {status: 200, text: async () => typeof val === 'string' ? val : JSON.stringify(val)};
  },
  api: new Proxy({}, {get: (_, method) => async input => {
    calls.push({method, ...input});
    if (method === 'getChatMenuButton') return {type: 'default'};
    return {message_id: 10};
  }}),
  InputFile: class { constructor(bytes) { this.bytes = bytes; } },
  EndpointError: class extends Error {},
};
const mock = new SyntheticModule(Object.keys(sdk), function() {
  for (const [k, v] of Object.entries(sdk)) this.setExport(k, v);
}, {context});
const mods = new Map();
const read = (name, ref) => {
  if (name === 'sdk') return mock;
  const url = new URL(name, ref?.identifier || root);
  if (!mods.has(url.href)) mods.set(url.href, new SourceTextModule(readFileSync(url, 'utf8'), {context, identifier: url.href}));
  return mods.get(url.href);
};
const mod = read('handlers/message.js');
await mod.link(read);
await mod.evaluate();
const handle = mod.namespace.default;
const dialog = read('lib/dialog.js').namespace.DIALOG;

const hist = (servers = 2000) => ({
  schema: 1,
  rows: Array.from({length: 24}, (_, i) => ({t: iso(BASE - (24 - i) * 3600000), servers})),
});
const fresh = (over = {}) => ({
  schema: 1, checked_at: iso(BASE - 2 * 3600000), published: 1800,
  countries: {DE: 100, NL: 90, US: 80, FR: 70, GB: 60, JP: 50},
  ...over,
});

async function ask(lang) {
  calls = [];
  const id = 2000 + (++uid);
  await handle({from: {id, is_bot: false, language_code: lang}, chat: {id, type: 'private'}, text: '/status'});
  return calls.at(-1);
}

try {
  // Fresh green + caching check
  files = {'fresh.json': fresh(), 'history.json': hist(2000)};
  fetches = 0;
  let m = await ask('ru');
  assert.ok(m.caption.includes(dialog.ru.statusOk.split('{n}')[0].trim()), m.caption);
  assert.equal(fetches, 2);
  await ask('ru');
  assert.equal(fetches, 2, 'second /status must use cache');

  // Half warn
  sdk.cache.clear();
  files = {'fresh.json': fresh({published: 800, countries: {DE: 100}}), 'history.json': hist(2000)};
  m = await ask('en');
  assert.ok(m.caption.includes(dialog.en.statusWarn), m.caption);

  // 6h warn
  sdk.cache.clear();
  files = {'fresh.json': fresh({checked_at: iso(BASE - 6 * 3600000)}), 'history.json': hist(2000)};
  m = await ask('ar');
  assert.ok(m.caption.includes(dialog.ar.statusWarn), m.caption);

  // 2d unknown
  sdk.cache.clear();
  files = {'fresh.json': fresh({checked_at: iso(BASE - 48 * 3600000)}), 'history.json': hist(2000)};
  m = await ask('ru');
  assert.ok(m.caption.includes(dialog.ru.statusUnknown), m.caption);

  // offline unknown
  sdk.cache.clear();
  files = {'fresh.json': 'throw', 'history.json': 'throw'};
  m = await ask('en');
  assert.ok(m.caption.includes(dialog.en.statusUnknown) && m.caption.includes(dialog.en.statusOffline), m.caption);
} finally {
  Date.now = origNow;
}
console.log('serverless status ok');
"""
        res = subprocess.run(['node', '--experimental-vm-modules', '--no-warnings', '--input-type=module', '-e', script],
                             cwd=ROOT, text=True, capture_output=True, timeout=30)
        self.assertEqual(res.returncode, 0, res.stderr[-1400:])


def _render_status_page(lang):
    data = load_status_i18n()[lang]
    direction = 'rtl' if lang == 'ar' else 'ltr'
    servers_href = '/servers.ru.html' if lang == 'ru' else '/servers.html'
    body = (DOCS / '_layouts/status.html').read_text(encoding='utf-8').split('---\n', 2)[2]
    body = body.replace('{{ p | jsonify | replace: "</", "<\\/" }}', json.dumps(data, ensure_ascii=False))
    body = body.replace('{{ lang }}', lang)
    body = body.replace('{{ version }}', '4.7.0')
    body = body.replace('{{ release_date }}', '2027-01-02')
    body = body.replace('{{ raw_base }}', 'https://raw.githubusercontent.com/DavidVoitenko/proxy-workbench/servers')
    body = body.replace('{{ repo }}', 'https://github.com/DavidVoitenko/proxy-workbench')
    body = body.replace('{{ site.telegram_bot_url }}', 'https://t.me/ProxyWorkbenchBot')
    body = re.sub(r'\{%-?\s*include link\.html path="servers"\s*-?%\}<a([^>]*)href="\{\{\s*url\s*\}\}([^"]*)"',
                  rf'<a\1href="{servers_href}\2"', body)
    body = re.sub(r'\{%-?\s*include link\.html path="[^"]+"\s*-?%\}<a([^>]*)href="\{\{\s*url\s*\}\}([^"]*)"',
                  r'<a\1href="/download.html\2"', body)
    body = re.sub(r'\{\{\s*p\.([a-z0-9_]+)\s*\}\}', lambda m: str(data.get(m[1], '')), body)
    body = re.sub(r'\{%.*?%\}', '', body, flags=re.S)
    body = re.sub(r'\{\{[^}]+\}\}', '', body)
    return (f'<!doctype html><html lang="{lang}" dir="{direction}"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width, initial-scale=1">'
            '<meta name="color-scheme" content="light dark">'
            "<script>document.documentElement.classList.add('js');</script>"
            f'<title>{data["title"]}</title>'
            '<link rel="stylesheet" href="/site.css"><link rel="stylesheet" href="/status.css">'
            '<script defer src="/status.js"></script></head>'
            f'<body id="top" class="site"><div id="main" tabindex="-1">{body}</div></body></html>')


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
class StatusPageBrowserTests(unittest.TestCase):
    def test_chrome_390_1280_light_dark_rtl_sr_and_noscript(self):
        from playwright.sync_api import sync_playwright

        now_iso = '2027-01-02T15:00:00Z'
        checked_iso = '2027-01-02T13:00:00Z'
        fresh = {'schema': 1, 'checked_at': checked_iso, 'asked': 10000, 'opened': 5600,
                 'answered': 4500, 'published': 1800, 'countries': {'DE': 100, 'NL': 90, 'US': 80}}
        hist = {'schema': 1, 'rows': [
            {'t': f'2026-12-{27 + (i // 4):02d}T{(i % 4) * 6:02d}:00:00Z', 'servers': 1700 + (i % 5) * 80,
             'proxies': 200, 'survival': {'tested': 300, 'alive': 270}}
            for i in range(20)
        ]}
        opens = {'schema': 1, 'checked_at': checked_iso,
                 'services': [{'id': 'chatgpt', 'name': 'ChatGPT'}, {'id': 'reddit', 'name': 'Reddit'}],
                 'countries': {'DE': {'chatgpt': {'asked': 2, 'opened': 2, 'refused': 0},
                                      'reddit': {'asked': 2, 'opened': 0, 'refused': 2}}}}
        proxies = {'checked_at': checked_iso, 'asked': 5000, 'opened': 300, 'answered': 250, 'published': 220}
        pages = {
            '/status.html': _render_status_page('en'),
            '/status.ru.html': _render_status_page('ru'),
            '/status.ar.html': _render_status_page('ar'),
        }

        with sync_playwright() as pw:
            browser = pw.chromium.launch(channel='chrome', headless=True, args=[
                '--disable-background-networking', '--disable-sync', '--disable-component-update',
                '--host-resolver-rules=MAP * ~NOTFOUND', '--proxy-server=http://127.0.0.1:1'])
            try:
                for scheme in ('light', 'dark'):
                    ctx = browser.new_context(color_scheme=scheme, reduced_motion='reduce',
                                              viewport={'width': 1280, 'height': 900})
                    def handle(route):
                        u = route.request.url
                        headers = {
                            'date': 'Sat, 02 Jan 2027 15:00:00 GMT',
                            'access-control-allow-origin': '*',
                            'access-control-expose-headers': 'date',
                        }
                        if u.endswith('/fresh.json'):
                            return route.fulfill(json=fresh, headers=headers)
                        if u.endswith('/history.json'):
                            return route.fulfill(json=hist, headers=headers)
                        if u.endswith('/opens.json'):
                            return route.fulfill(json=opens, headers=headers)
                        if u.endswith('/proxies.json'):
                            return route.fulfill(json=proxies, headers=headers)
                        if u.startswith('http://site.local'):
                            path = u.split('http://site.local', 1)[1].split('?')[0]
                            if path in pages:
                                return route.fulfill(body=pages[path], content_type='text/html; charset=utf-8')
                            fp = DOCS / path.lstrip('/')
                            if fp.is_file():
                                ct = 'text/css' if fp.suffix == '.css' else 'text/javascript'
                                return route.fulfill(path=fp, content_type=ct)
                        return route.abort()
                    ctx.route('**/*', handle)
                    page = ctx.new_page()
                    page.set_default_timeout(8000)

                    for path in ('/status.html', '/status.ru.html', '/status.ar.html'):
                        page.goto('http://site.local' + path)
                        page.wait_for_selector('#st-verdict.is-ok')
                        sentence = page.locator('#st-sentence').inner_text()
                        self.assertIn(str(2) if path != '/status.ar.html' else 'ساعتين', sentence, f'Date header ignored on {path}: {sentence}')
                        sr_texts = page.evaluate("() => [...document.querySelectorAll('#st-bars li .site-hidden')].map(n => n.textContent.trim())")
                        self.assertGreater(len(sr_texts), 0, path)
                        self.assertTrue(all(sr_texts), path)
                        contrast = page.evaluate("""() => {
                            const s = getComputedStyle(document.querySelector('#st-sentence'));
                            const b = getComputedStyle(document.querySelector('#st-verdict'));
                            const parse = c => c.match(/\\d+/g).slice(0,3).map(Number);
                            const lum = c => c.map(v => { v /= 255; return v <= 0.03928 ? v/12.92 : Math.pow((v+0.055)/1.055, 2.4); });
                            const L = c => { const [r,g,bl] = lum(parse(c)); return 0.2126*r + 0.7152*g + 0.0722*bl; };
                            const l1 = L(s.color), l2 = L(b.backgroundColor);
                            return (Math.max(l1,l2)+0.05)/(Math.min(l1,l2)+0.05);
                        }""")
                        self.assertGreaterEqual(contrast, 4.5, f'contrast {contrast:.2f} on {path} {scheme}')
                        for width, height in ((390, 844), (1280, 900)):
                            page.set_viewport_size({'width': width, 'height': height})
                            page.wait_for_timeout(120)
                            overflow = page.evaluate('() => document.documentElement.scrollWidth - document.documentElement.clientWidth')
                            self.assertLessEqual(overflow, 0, f'overflow {overflow} on {path} {width} {scheme}')
                        running = page.evaluate("() => document.getAnimations().filter(a => a.playState === 'running').length")
                        self.assertEqual(running, 0, path)
                    ctx.close()

                # No-script fallback check
                ns_ctx = browser.new_context(java_script_enabled=False, viewport={'width': 390, 'height': 844})
                ns_ctx.route('**/*', lambda route: (
                    route.fulfill(body=pages[route.request.url.split('http://site.local', 1)[1]],
                                  content_type='text/html; charset=utf-8')
                    if route.request.url.split('http://site.local', 1)[1] in pages
                    else route.fulfill(path=DOCS / route.request.url.split('http://site.local/', 1)[1],
                                       content_type='text/css')
                    if route.request.url.startswith('http://site.local/')
                    else route.abort()
                ))
                ns_page = ns_ctx.new_page()
                for path, expected_link in (('/status.html', '/servers.html'), ('/status.ru.html', '/servers.ru.html')):
                    ns_page.goto('http://site.local' + path)
                    hrefs = ns_page.eval_on_selector_all('noscript a', 'els => els.map(e => e.getAttribute("href"))')
                    self.assertIn(expected_link, hrefs, path)
                    self.assertFalse(ns_page.locator('#st-verdict').is_visible(), path)
                ns_ctx.close()
            finally:
                browser.close()


if __name__ == '__main__':
    unittest.main()
