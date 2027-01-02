# SPDX-License-Identifier: GPL-3.0-only
"""The scripts of the website when a source is silent, a list is old or a visitor leaves. Nothing goes to the network."""
import json
from pathlib import Path
import unittest

from proxy_workbench.workspace.yaml import loads_own_texts
from tests.support import web_support as web

DOCS = Path(__file__).resolve().parents[2] / 'docs'

# A page that has every element somebody asks for.
PAGE = r"""
const assert = require('node:assert/strict');
const nodes = new Map(), all = [];
function element(tag = 'div') {
  const classes = new Set(), listeners = {};
  const node = {
    tag, hidden: false, disabled: false, value: '', textContent: '', dataset: {}, children: [], attributes: {}, listeners,
    style: {setProperty() {}},
    classList: {add: (...n) => n.forEach(c => classes.add(c)), remove: (...n) => n.forEach(c => classes.delete(c)),
      toggle() {}, contains: c => classes.has(c)},
    append(...items) { this.children.push(...items); }, appendChild(item) { this.children.push(item); },
    replaceChildren(...items) { this.children = items; }, replaceWith() {}, remove() {}, closest: () => null, focus() {},
    setAttribute(name, value) { this.attributes[name] = String(value); if (name === 'href') this.href = value; },
    getAttribute(name) { return this.attributes[name] ?? null; }, removeAttribute(name) { delete this.attributes[name]; },
    addEventListener(name, fn) { listeners[name] = fn; }, dispatchEvent() {},
    querySelector: key => get(key), querySelectorAll: () => [],
  };
  all.push(node);
  return node;
}
const get = key => nodes.get(key) ?? nodes.set(key, element()).get(key);
const document = {
  documentElement: {lang: 'en', dataset: {}}, readyState: 'complete', body: element('body'),
  querySelector: get, querySelectorAll: () => [], getElementById: id => get('#' + id),
  createElement: element, createElementNS: (_, tag) => element(tag), createTextNode: text => text, addEventListener() {},
};
const timeout = globalThis.setTimeout;
const until = async ready => {
  for (let i = 0; i < 400 && !ready(); i++) await new Promise(resolve => timeout(resolve, 25));
  assert(ready(), 'nothing happened');
};
// A source that sends the headers and then nothing more.
const silent = signal => new Response(new ReadableStream({start(stream) {
  signal?.addEventListener('abort', () => stream.error(new DOMException('aborted', 'AbortError')));
}}));
const LIST = 'https://raw.githubusercontent.com/DavidVoitenko/proxy-workbench/servers/';
const MIRROR = 'https://cdn.jsdelivr.net/gh/DavidVoitenko/proxy-workbench@servers/';
function run(script, scope) {
  const given = {document, setTimeout: (fn, ms) => timeout(fn, ms / 20), ...scope};
  new Function(...Object.keys(given), script)(...Object.values(given));
}
const fail = error => { console.error(error); process.exitCode = 1; };
"""


def script(name):
    return (DOCS / name).read_text(encoding='utf-8')


class SiteScripts(unittest.TestCase):
    def page(self, name, steps):
        web.node_ok(PAGE + 'const script = ' + json.dumps(script(name)) + ';\n(async () => {' + steps + '})().catch(fail);')

    def test_servers_page_leaves_a_silent_source_and_gives_hiddify_the_same_mirror(self):
        words = {**loads_own_texts((DOCS / '_data/servers.yml').read_bytes())['en'], 'unit_ms': '{ms} ms'}
        self.page('servers.js', 'const words = ' + json.dumps(words) + r""";
  get('#live-i18n').textContent = JSON.stringify(words);
  const app = element('a'), rows = get('#country-rows');
  app.href = 'hiddify://import/' + LIST + 'fresh.txt';
  document.querySelectorAll = key => key === '.live-app' ? [app] : [];
  const asked = [];
  run(script, {window: {addEventListener() {}, matchMedia: () => ({matches: true, addEventListener() {}})}, location: {hash: ''},
    requestAnimationFrame: fn => timeout(() => fn(0), 0),
    fetch: async (url, {signal}) => {
      asked.push(url);
      if (url.startsWith(LIST)) return silent(signal);
      if (url === MIRROR + 'fresh.json') return Response.json({checked_at: new Date().toISOString(), published: 30,
        countries: {DE: 20, NL: 10}, best_ms: {DE: 40, NL: 50}});
      return new Response('', {status: 404});
    }});
  // A source that went quiet is left for the next one.
  await until(() => rows.children.length);
  assert(asked.includes(MIRROR + 'fresh.json'));
  const links = all.filter(node => String(node.href).startsWith('hiddify://import/')).map(node => node.href).sort();
  assert.deepEqual(links, ['fresh.txt', 'servers/DE.txt', 'servers/NL.txt'].map(name => 'hiddify://import/' + MIRROR + name));
""")

    def test_proxy_pages_leave_a_silent_source_in_safari_15(self):
        for name in ('proxies-country.js', 'proxies-lists.js'):
            with self.subTest(name):
                reader = web.js_slice('async function readJsonLimited', '  const els = {', script(name))
                self.page(name, 'const reader = ' + json.dumps(reader) + r""";
  const asked = [];
  let found;
  run(reader + `
    (typeof fetchLists === 'function' ? fetchLists() : fetchWithFallback('fresh.json', value => value)).then(answer);`, {
    AbortSignal: {}, BASES: [LIST, MIRROR], MAX_BYTES: 1000000, validateProxyLists: value => value,
    answer: value => { found = value; }, fetch: async (url, options) => {
      asked.push(url);
      return url.startsWith(LIST) ? silent(options.signal) : Response.json({ok: 1});
    }});
  await until(() => found);
  assert.equal(asked.length, 2);
  assert.equal((found.data ?? found).ok, 1);
""")

    def test_home_page_says_the_real_minutes(self):
        source = script('home.js')
        web.node_ok(PAGE + """
const $ = get, lists = element(), root = document.documentElement, number = String;
""" + web.js_slice('const applyServers =', 'const setPlainCounts =', source) + r"""
const when = get('.live-when');
when.dataset.word = 'updated';
for (const [minutes, text] of [[0, '1 minute ago'], [25, '25 minutes ago'], [45, '45 minutes ago'], [130, '2 hours ago'],
                               [60 * 72, '3 days ago']]) {
  applyServers({published: 10}, {checked_at: new Date(Date.now() - minutes * 6e4).toISOString()});
  assert.equal(when.textContent, '· updated ' + text);
}
""")

    def test_deeper_check_forgets_the_addresses_when_the_visitor_leaves(self):
        words = loads_own_texts((DOCS / '_data/vpn_check_deep.yml').read_bytes())['en']
        self.page('vpn-check.js', 'const words = ' + json.dumps(words) + r""";
  get('#vc-i18n').textContent = '{}';
  get('#vc-deep-i18n').textContent = JSON.stringify(words);
  let leave = () => {}, quiet = false;
  const leaving = [], signals = [];
  const peer = class {
    createDataChannel() {}
    async createOffer() { return {}; }
    async setLocalDescription() {
      timeout(() => {
        this.onicecandidate?.({candidate: {address: '203.0.113.55', candidate: 'candidate:1 1 udp 1 203.0.113.55 50000 typ srflx'}});
        this.onicecandidate?.({candidate: null});
      }, 0);
    }
    close() {}
  };
  run(script, {
    setTimeout: timeout,
    window: {RTCPeerConnection: peer, addEventListener: (name, fn) => { if (name === 'pagehide') leaving.push(fn); }},
    fetch: async (url, {signal}) => {
      if (quiet) { signals.push(signal); return silent(signal); }
      if (url === 'https://bash.ws/id') return new Response('0123456789abcdef');
      if (url.includes('/dnsleak/')) return Response.json([{ip: '8.8.8.8', country: 'DE', type: 'dns'}]);
      return new Response(url.includes('cdn-cgi') ? 'ip=8.8.4.4\nloc=DE\n' : '');
    },
  });
  const start = get('#vc-deep-start').listeners.click, results = get('#vc-deep-results');
  const shown = () => JSON.stringify(get('#vc-dns-list').children) + get('#vc-deep-rtc-ip').textContent;
  await start();
  get('#vc-dns-toggle').listeners.click();
  get('#vc-deep-rtc-toggle').listeners.click();
  assert.equal(results.hidden, false);
  assert.match(shown(), /8\.8\.8\.8.*203\.0\.113\.55/);
  for (const fn of leaving) fn();
  // A page that comes back from the memory of the browser shows nothing of the earlier visit.
  assert.equal(results.hidden, true);
  assert.doesNotMatch(shown(), /8\.8\.8\.8|203\.0\.113\.55/);
  quiet = true;
  const second = start();
  await until(() => signals.length >= 2);
  for (const fn of leaving) fn();
  await second;
  assert(signals.every(signal => signal.aborted));
  assert.equal(results.hidden, true);
""")

    def test_unknown_country_of_a_dns_server_is_not_another_country(self):
        source = script('vpn-check.js')
        web.node_ok(web.js_slice('// -- helpers start --', '// -- helpers end --', source)
                    + web.js_slice('const kindOf =', 'function formatUtcOffset', source)
                    + web.js_slice('// -- deep helpers start --', '// -- deep helpers end --', source) + r"""
const assert = require('node:assert/strict');
const data = parseBashWsRows(JSON.stringify([{ip: '8.8.8.8', country: 'XX', type: 'dns'}, {ip: '8.8.4.4', country: 'de', type: 'dns'}]));
assert.deepEqual(data.resolvers.map(row => row.country), ['', 'DE']);
assert.equal(classifyDns(data.resolvers, 'DE'), 'check');
assert.equal(classifyDns([{country: 'NL'}], 'XX'), 'check');
assert.equal(classifyDns([{country: 'NL'}], 'DE'), 'mismatch');
""")


if __name__ == '__main__':
    unittest.main()
