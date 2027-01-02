# SPDX-License-Identifier: GPL-3.0-only
"""Proof tests for real bugs in docs/*.js site scripts."""
from pathlib import Path
import json
import unittest

from proxy_workbench.workspace.yaml import loads_own_texts
from tests.support import web_support as web


ROOT = Path(__file__).resolve().parents[2]
DOCS = ROOT / 'docs'


class DocsScriptsBugsTests(unittest.TestCase):
    def test_vpn_check_deep_privacy_pagehide_recheck_and_partial_reply(self):
        script = (DOCS / 'vpn-check.js').read_text(encoding='utf-8')
        en_deep = json.dumps(loads_own_texts((DOCS / '_data/vpn_check_deep.yml').read_bytes())['en'], ensure_ascii=False)
        node_test = f"""
const assert = require('node:assert/strict');

function makeNode(initialText = '') {{
  const attrs = {{}};
  const classes = new Set();
  return {{
    textContent: initialText,
    hidden: false,
    disabled: false,
    className: '',
    children: [],
    dataset: {{}},
    listeners: {{}},
    classList: {{
      add(...names) {{ for (const n of names) classes.add(n); }},
      remove(...names) {{ for (const n of names) classes.delete(n); }},
      contains(n) {{ return classes.has(n); }},
    }},
    setAttribute(k, v) {{ attrs[k] = String(v); }},
    getAttribute(k) {{ return attrs[k]; }},
    addEventListener(type, fn) {{ this.listeners[type] = fn; }},
    appendChild(child) {{ this.children.push(child); return child; }},
    replaceChildren(...items) {{ this.children = items; }},
  }};
}}

function createEnv(fetchImpl, rtcImpl) {{
  const nodes = {{
    '#vc-i18n': makeNode(JSON.stringify({{ err_bad_reply: 'bad', err_network: 'net', err_timeout: 'timeout', err_refused: 'HTTP {{n}}' }})),
    '#vc-start': makeNode('Check'),
    '#vc-status': makeNode(),
    '#vc-lamp': makeNode(),
    '#vc-status-text': makeNode(),
    '#vc-results': makeNode(),
    '#vc-country': makeNode(),
    '#vc-country-code': makeNode(),
    '#vc-ip': makeNode(),
    '#vc-ip-toggle': makeNode(),
    '#vc-tz-lamp': makeNode(),
    '#vc-tz-verdict': makeNode(),
    '#vc-tz-value': makeNode(),
    '#vc-rtc-lamp': makeNode(),
    '#vc-rtc-verdict': makeNode(),
    '#vc-rtc-extra': makeNode(),
    '#vc-rtc-ip': makeNode(),
    '#vc-rtc-toggle': makeNode(),
    '#vc-ans-yes': makeNode(),
    '#vc-ans-no': makeNode(),
    '#vc-answer': makeNode(),
    '#vc-answer-text': makeNode(),
    '#vc-deep-i18n': makeNode({json.dumps(en_deep)}),
    '#vc-deep-start': makeNode('Run deeper check'),
    '#vc-deep-status': makeNode(),
    '#vc-deep-lamp': makeNode(),
    '#vc-deep-status-text': makeNode(),
    '#vc-deep-results': makeNode(),
    '#vc-dns-lamp': makeNode(),
    '#vc-dns-verdict': makeNode(),
    '#vc-dns-detail': makeNode(),
    '#vc-dns-exit': makeNode(),
    '#vc-dns-list-wrap': makeNode(),
    '#vc-dns-toggle': makeNode(),
    '#vc-dns-list': makeNode(),
    '#vc-dns-advice': makeNode(),
    '#vc-deep-rtc-lamp': makeNode(),
    '#vc-deep-rtc-verdict': makeNode(),
    '#vc-deep-rtc-detail': makeNode(),
    '#vc-deep-rtc-extra': makeNode(),
    '#vc-deep-rtc-ip': makeNode(),
    '#vc-deep-rtc-toggle': makeNode(),
    '#vc-deep-rtc-action': makeNode(),
  }};
  nodes['#vc-deep-results'].hidden = true;
  const calls = [];
  let rtcClosed = 0;
  const window = new EventTarget();
  window.RTCPeerConnection = class {{
    constructor() {{ this.onicecandidate = null; }}
    createDataChannel() {{}}
    createOffer() {{ return Promise.resolve({{}}); }}
    setLocalDescription() {{ return rtcImpl(this); }}
    close() {{ rtcClosed += 1; }}
  }};
  const document = {{
    documentElement: {{ lang: 'en' }},
    querySelector: sel => nodes[sel] || null,
    createElement: () => makeNode(),
  }};
  const fetch = (url, opts) => {{ calls.push({{ url, opts }}); return fetchImpl(url, opts); }};
  const origSetTimeout = globalThis.setTimeout;
  const fastTimeout = (cb, ms) => origSetTimeout(cb, Math.min(ms, 40));
  const fn = new Function('window', 'document', 'fetch', 'setTimeout', 'clearTimeout', 'Response', 'ReadableStream', 'TransformStream', 'AbortController', 'Intl', 'Date', {json.dumps(script)});
  fn(window, document, fetch, fastTimeout, globalThis.clearTimeout, Response, ReadableStream, TransformStream, AbortController, Intl, Date);
  return {{ nodes, calls, window, getRtcClosed: () => rtcClosed }};
}}

(async () => {{
  // 1. referrerPolicy === 'no-referrer' on bash.ws requests and probes, plus HTTP 206 rejection.
  const partialEnv = createEnv(async url => {{
    if (url === 'https://bash.ws/id') return new Response('0123456789abcdef', {{ status: 206 }});
    if (url === 'https://www.cloudflare.com/cdn-cgi/trace') return new Response('ip=198.51.100.77\\nloc=DE\\n');
    throw new Error('unexpected url: ' + url);
  }}, peer => {{
    queueMicrotask(() => peer.onicecandidate({{ candidate: null }}));
    return Promise.resolve();
  }});
  await partialEnv.nodes['#vc-deep-start'].listeners.click();
  const idCall = partialEnv.calls.find(c => c.url === 'https://bash.ws/id');
  assert.ok(idCall, 'expected bash.ws/id call');
  assert.equal(idCall.opts.referrerPolicy, 'no-referrer', 'fetchBashWsText must set referrerPolicy: no-referrer');
  assert.match(partialEnv.nodes['#vc-dns-verdict'].textContent, /206/, 'HTTP 206 from bash.ws/id must be rejected');

  // 2. Normal flow checks probe referrerPolicy, recheck clears revealed IPs, and pagehide aborts in-flight check.
  let run = 0;
  let releasePending;
  const pendingCalls = [];
  const env = createEnv(async (url, opts) => {{
    if (run === 2) {{
      pendingCalls.push({{ url, opts }});
      return new Promise((resolve, reject) => {{
        opts.signal?.addEventListener('abort', () => reject(Object.assign(new Error('aborted'), {{ name: 'AbortError' }})));
        releasePending = () => resolve(new Response('ip=198.51.100.77\\nloc=DE\\n'));
      }});
    }}
    if (url === 'https://bash.ws/id') return new Response('0123456789abcdef');
    if (url.endsWith('.0123456789abcdef.bash.ws/')) {{
      assert.equal(opts.referrerPolicy, 'no-referrer', 'triggerBashWsProbes must set referrerPolicy: no-referrer');
      return new Response('');
    }}
    if (url === 'https://bash.ws/dnsleak/test/0123456789abcdef?json') {{
      return new Response(JSON.stringify([
        {{ ip: '198.51.100.77', country: 'de', org: 'Exit ISP', type: 'ip' }},
        {{ ip: '203.0.113.11', country: 'pl', org: 'Local ISP', type: 'dns' }},
      ]));
    }}
    if (url === 'https://www.cloudflare.com/cdn-cgi/trace') {{
      return new Response('ip=198.51.100.77\\nloc=DE\\n');
    }}
    throw new Error('unexpected url: ' + url);
  }}, peer => {{
    if (run === 1) {{
      queueMicrotask(() => {{
        peer.onicecandidate({{ candidate: {{ address: '203.0.113.55', candidate: 'candidate:1 1 udp 1 203.0.113.55 50000 typ srflx' }} }});
        peer.onicecandidate({{ candidate: null }});
      }});
    }}
    return Promise.resolve();
  }});

  run = 1;
  await env.nodes['#vc-deep-start'].listeners.click();
  env.nodes['#vc-dns-toggle'].listeners.click();
  env.nodes['#vc-deep-rtc-toggle'].listeners.click();
  assert.equal(env.nodes['#vc-dns-list'].children[0].children[1].textContent, '203.0.113.11');
  assert.equal(env.nodes['#vc-deep-rtc-ip'].textContent, '203.0.113.55');

  run = 2;
  const second = env.nodes['#vc-deep-start'].listeners.click();
  assert.equal(env.nodes['#vc-dns-list'].children.length, 0, 'recheck must clear revealed DNS IPs immediately');
  assert.equal(env.nodes['#vc-deep-rtc-ip'].textContent, '', 'recheck must clear revealed WebRTC IPs immediately');
  assert.equal(env.nodes['#vc-dns-toggle'].getAttribute('aria-pressed'), 'false');
  assert.equal(env.nodes['#vc-deep-rtc-toggle'].getAttribute('aria-pressed'), 'false');

  const closedBefore = env.getRtcClosed();
  env.window.dispatchEvent(new Event('pagehide'));
  const traceCall = pendingCalls.find(c => c.url === 'https://www.cloudflare.com/cdn-cgi/trace');
  const bashCall = pendingCalls.find(c => c.url === 'https://bash.ws/id');
  assert.ok(traceCall && traceCall.opts.signal && traceCall.opts.signal.aborted, 'pagehide must abort trace fetch');
  assert.ok(bashCall && bashCall.opts.signal && bashCall.opts.signal.aborted, 'pagehide must abort bash.ws fetch');
  assert.equal(env.getRtcClosed(), closedBefore + 1, 'pagehide must close RTCPeerConnection');
  assert.equal(env.nodes['#vc-deep-results'].hidden, true);
  if (releasePending) releasePending();
  await second;
  assert.equal(env.nodes['#vc-deep-results'].hidden, true, 'aborted check must not reveal results');
  assert.equal(env.nodes['#vc-dns-list'].children.length, 0);
  assert.equal(env.nodes['#vc-deep-rtc-ip'].textContent, '');
}})().catch(err => {{ console.error(err); process.exitCode = 1; }});
"""
        web.node_ok(node_test)

    def test_vpn_check_deep_rejects_unknown_geoip_codes(self):
        script = (DOCS / 'vpn-check.js').read_text(encoding='utf-8')
        helpers = web.js_slice('// -- helpers start --', '// -- helpers end --', script)
        kind = web.js_slice('const kindOf =', 'function formatUtcOffset', script)
        deep = web.js_slice('// -- deep helpers start --', '// -- deep helpers end --', script)
        web.node_ok(helpers + kind + deep + """
const assert = require('node:assert/strict');
const parsed = parseBashWsRows(JSON.stringify([
  { ip: '198.51.100.10', country: 'XX', org: 'Unknown Exit', type: 'ip' },
  { ip: '203.0.113.1', country: 'ZZ', org: 'Unknown DNS', type: 'dns' },
  { ip: '203.0.113.2', country: 'XX', org: 'Unknown DNS 2', type: 'dns' },
]));
assert.equal(parsed.exit.country, '');
assert.equal(parsed.resolvers[0].country, '');
assert.equal(parsed.resolvers[1].country, '');
assert.equal(classifyDns([{ ip: '203.0.113.1', country: 'XX' }], 'XX'), 'check');
assert.equal(classifyDns([{ ip: '203.0.113.1', country: 'XX' }], 'DE'), 'check');
assert.equal(classifyDns([{ ip: '203.0.113.1', country: 'ZZ' }], 'DE'), 'check');
""")

    def test_servers_stalled_body_and_oversized_response_fall_back_to_mirror(self):
        script = (DOCS / 'servers.js').read_text(encoding='utf-8')
        snippet = (
            web.js_slice('const REPO =', 'const HIDDIFY =', script) + '\n'
            + web.js_slice('const FETCH_TIMEOUT_MS =', 'const OPENS_MAX_AGE_MS =', script) + '\n'
            + web.js_slice('const cleanCounts =', 'const validateSurvival =', script) + '\n'
            + web.js_slice('async function fetchWithTimeout', 'async function copyText', script)
        )
        web.node_ok(snippet + """
const assert = require('node:assert/strict');
const origSetTimeout = globalThis.setTimeout;
const good = { checked_at: '2026-12-26T10:00:00Z', published: 3, countries: { DE: 3 } };

(async () => {
  // Case A: mirror 0 stalls after returning HTTP 200 headers.
  let stalledAborted = false;
  let callsA = [];
  const fetchA = async (url, opts) => {
    callsA.push({ url, opts });
    if (url.startsWith(BASES[0])) {
      return new Response(new ReadableStream({
        start(controller) {
          opts?.signal?.addEventListener('abort', () => {
            stalledAborted = true;
            controller.error(new Error('aborted'));
          });
        },
      }), { status: 200 });
    }
    return new Response(JSON.stringify(good), { status: 200 });
  };
  const runA = new Function('fetch', 'setTimeout', 'clearTimeout', 'Response', 'ReadableStream', 'AbortController', 'TextDecoder',
    `${""" + json.dumps(snippet) + """}; return fetchJsonWithFallback('fresh.json', validateSummary);`
  )(fetchA, (cb, ms) => origSetTimeout(cb, Math.min(ms, 30)), globalThis.clearTimeout, Response, ReadableStream, AbortController, TextDecoder);
  const resA = await Promise.race([
    runA,
    new Promise((_, reject) => origSetTimeout(() => reject(new Error('stalled_body_hang')), 250)),
  ]);
  assert.equal(stalledAborted, true, 'stalled body must be aborted on timeout');
  assert.equal(resA.mirrorIndex, 1);

  // Case B: mirror 0 streams > 2 MiB; must cancel and fall back to mirror 1.
  let oversizedCancelled = false;
  let chunks = 0;
  const fetchB = async url => {
    if (url.startsWith(BASES[0])) {
      return new Response(new ReadableStream({
        pull(controller) {
          if (++chunks > 6) controller.close();
          else controller.enqueue(new Uint8Array(512 * 1024));
        },
        cancel() { oversizedCancelled = true; },
      }), { status: 200 });
    }
    return new Response(JSON.stringify(good), { status: 200 });
  };
  const resB = await new Function('fetch', 'setTimeout', 'clearTimeout', 'Response', 'ReadableStream', 'AbortController', 'TextDecoder',
    `${""" + json.dumps(snippet) + """}; return fetchJsonWithFallback('fresh.json', validateSummary);`
  )(fetchB, origSetTimeout, globalThis.clearTimeout, Response, ReadableStream, AbortController, TextDecoder);
  assert.equal(oversizedCancelled, true, 'oversized response stream must be cancelled');
  assert.equal(resB.mirrorIndex, 1);

  // Case C: mirror 0 returns HTTP 206; must reject and fall back to mirror 1, with privacy flags.
  let optsC = null;
  const fetchC = async (url, opts) => {
    if (url.startsWith(BASES[0])) {
      optsC = opts;
      return new Response(JSON.stringify(good), { status: 206 });
    }
    return new Response(JSON.stringify(good), { status: 200 });
  };
  const resC = await new Function('fetch', 'setTimeout', 'clearTimeout', 'Response', 'ReadableStream', 'AbortController', 'TextDecoder',
    `${""" + json.dumps(snippet) + """}; return fetchJsonWithFallback('fresh.json', validateSummary);`
  )(fetchC, origSetTimeout, globalThis.clearTimeout, Response, ReadableStream, AbortController, TextDecoder);
  assert.equal(resC.mirrorIndex, 1);
  assert.equal(optsC.credentials, 'omit');
  assert.equal(optsC.referrerPolicy, 'no-referrer');
})().catch(err => { console.error(err); process.exitCode = 1; });
""")

    def test_servers_validate_summary_rejects_empty_error_json_and_bad_countries(self):
        script = (DOCS / 'servers.js').read_text(encoding='utf-8')
        snippet = (
            web.js_slice('const OPENS_MAX_AGE_MS =', 'const MAP_W =', script) + '\n'
            + web.js_slice('const cleanCounts =', 'const validateSurvival =', script) + '\n'
            + web.js_slice('const isPlainObj =', 'async function fetchWithTimeout', script)
        )
        web.node_ok(snippet + """
const assert = require('node:assert/strict');
assert.equal(validateSummary({}), null);
assert.equal(validateSummary({ error: 'blocked' }), null);
assert.equal(validateSummary({ published: 10 }), null);
assert.equal(validateSummary({ checked_at: 'bad', published: 10 }), null);
const valid = validateSummary({
  checked_at: '2026-12-26T10:00:00Z',
  published: 10,
  countries: { DE: 10, XX: 5, ZZ: 2, FR: 0 },
});
assert.deepEqual(valid.countries, { DE: 10 });
const now = Date.now();
const opens = validateOpens({
  schema: 1,
  checked_at: new Date(now - 60000).toISOString(),
  services: [{ id: 'chatgpt', name: 'ChatGPT' }],
  countries: {
    DE: { chatgpt: { asked: 2, opened: 2, refused: 0 } },
    ZZ: { chatgpt: { asked: 2, opened: 2, refused: 0 } },
    XX: { chatgpt: { asked: 2, opened: 2, refused: 0 } },
  },
}, now);
assert.deepEqual([...opens.services[0].openCodes], ['DE']);
""")

    def test_proxies_country_validate_fresh_rejects_empty_error_json(self):
        script = (DOCS / 'proxies-country.js').read_text(encoding='utf-8')
        helpers = web.js_slice('// -- helpers start --', '// -- helpers end --', script)
        web.node_ok(helpers + """
const assert = require('node:assert/strict');
assert.equal(validateFreshSummary({}), null);
assert.equal(validateFreshSummary({ message: 'rate limit' }), null);
assert.equal(validateFreshSummary({ checked_at: 'not-a-date', countries: { DE: 5 } }), null);
assert.equal(validateFreshSummary({ checked_at: '2026-12-26T10:00:00Z', countries: { DE: 5 } }).countries.DE, 5);
""")

    def test_iphone_country_validation_and_smart_state_transitions(self):
        script = (DOCS / 'iphone.js').read_text(encoding='utf-8')
        words = loads_own_texts((DOCS / '_data/iphone.yml').read_bytes())['en']
        helpers = web.js_slice('// -- iphone-miniapp helpers start --', '// -- iphone-miniapp helpers end --', script)
        web.node_ok(helpers + """
const assert = require('node:assert/strict');
assert.equal(validCountry('XX'), 'ALL');
assert.equal(validCountry('ZZ'), 'ALL');
const parsed = parseFreshJson(JSON.stringify({
  published: 10,
  checked_at: new Date().toISOString().replace(/\\.\\d+Z$/, 'Z'),
  countries: { DE: 10 },
  iphone_profiles: {
    sing_box: 10,
    clash: 10,
    countries: ['DE', 'XX', 'ZZ'],
    smart: { json: { countries: ['DE', 'XX'] }, yaml: { countries: ['DE', 'ZZ'] } },
  },
}));
assert.deepEqual(parsed.iphoneProfiles.countries, ['DE']);
assert.deepEqual(parsed.iphoneProfiles.smart, []);
""")
        web.node_ok(
            'const script = ' + json.dumps(script) + ';\n'
            'const words = ' + json.dumps(words) + ';\n' + r"""
const assert = require('node:assert/strict');
const vm = require('node:vm');

function makePage({ query = '', fetchImpl }) {
  function element(dataset = {}) {
    const classes = new Set();
    const attrs = {};
    return {
      dataset,
      hidden: false,
      disabled: false,
      checked: false,
      value: 'ALL',
      textContent: '',
      classList: {
        add(...ns) { for (const n of ns) classes.add(n); },
        remove(...ns) { for (const n of ns) classes.delete(n); },
        toggle(n, f) { if (f === undefined ? !classes.has(n) : f) classes.add(n); else classes.delete(n); },
        contains(n) { return classes.has(n); },
      },
      style: { setProperty() {} },
      addEventListener(event, fn) { this[event] = fn; },
      removeEventListener(event) { delete this[event]; },
      removeAttribute(key) { delete attrs[key]; delete this[key]; },
      setAttribute(key, value) { attrs[key] = String(value); },
      getAttribute(key) { return attrs[key]; },
      replaceChildren() {},
    };
  }
  const main = element({ lang: 'en' });
  const apps = ['sing-box', 'clash-mi', 'karing', 'hiddify', 'happ'].map(app => element({ app }));
  const ids = {};
  const document = {
    ...element(),
    documentElement: element(),
    querySelector: key => key === 'main.iphone-page' ? main : null,
    querySelectorAll: () => apps,
    getElementById: key => ids[key] ??= element(),
  };
  const location = new URL('https://local.test/iphone.html' + query);
  const window = element();
  ids['iphone-i18n'] = { textContent: JSON.stringify(words) };
  vm.runInNewContext(script, {
    document, location, window, history: {}, URL, URLSearchParams,
    navigator: { language: 'en' }, fetch: fetchImpl, Response, AbortController,
    setTimeout, clearTimeout, TextDecoder, Option: class {},
  });
  const toggle = flag => { ids['ip-smart'].checked = flag; return ids['ip-smart'].change(); };
  return { ids, apps, toggle, address: () => ids['ip-address'].textContent };
}

(async () => {
  const nowIso = new Date().toISOString().replace(/\.\d+Z$/, 'Z');

  // 1. Network failure on smart check reveals mirror option.
  const failPage = makePage({ fetchImpl: async () => { throw new Error('offline'); } });
  failPage.ids['ip-mirror-box'].hidden = true;
  await failPage.toggle(true);
  assert.equal(failPage.ids['ip-mirror-box'].hidden, false, 'smart fetch failure must reveal mirror box');

  // 2. Smart available for json only: clash-mi shows unavailable, switching back to sing-box clears it.
  const jsonOnlyPage = makePage({
    fetchImpl: async () => Response.json({
      published: 10,
      checked_at: nowIso,
      countries: { DE: 10 },
      iphone_profiles: { sing_box: 10, clash: 10, countries: ['DE'], smart: { json: { countries: ['DE'] } } },
    }),
  });
  await jsonOnlyPage.toggle(true);
  assert.equal(jsonOnlyPage.ids['ip-smart-result'].hidden, true);
  jsonOnlyPage.apps[1].click(); // clash-mi
  assert.equal(jsonOnlyPage.ids['ip-smart-result'].hidden, false);
  jsonOnlyPage.apps[0].click(); // sing-box
  assert.equal(jsonOnlyPage.ids['ip-smart-result'].hidden, true, 'switching back to sing-box must clear unavailable notice');

  // 3. Switching to mirror in full mode does not falsely show smart_missing.
  const mirrorPage = makePage({
    fetchImpl: async () => Response.json({
      published: 10,
      checked_at: nowIso,
      countries: { DE: 10 },
      iphone_profiles: { sing_box: 10, clash: 10, countries: ['DE'], smart: { json: { countries: ['DE'] } } },
    }),
  });
  await mirrorPage.toggle(true);
  mirrorPage.ids['ip-mirror'].checked = true;
  mirrorPage.ids['ip-mirror'].change();
  assert.equal(mirrorPage.ids['ip-smart'].checked, false);
  assert.equal(mirrorPage.ids['ip-smart-result'].hidden, true, 'switching to mirror must not show smart_missing');

  // 4. Switching to karing aborts in-flight smart fetch.
  let seenSignal = null;
  const abortPage = makePage({
    fetchImpl: async (_url, opts) => {
      seenSignal = opts.signal;
      return new Promise((_resolve, reject) => {
        opts.signal.addEventListener('abort', () => reject(new Error('aborted')));
      });
    },
  });
  const inflight = abortPage.toggle(true);
  abortPage.apps[2].click(); // karing
  assert.ok(seenSignal && seenSignal.aborted, 'switching to karing must abort in-flight smart fetch');
  await inflight;

  // 4b. Changing country to DE aborts in-flight smart fetch.
  let countrySignal = null;
  const countryAbortPage = makePage({
    fetchImpl: async (_url, opts) => {
      countrySignal = opts.signal;
      return new Promise((_resolve, reject) => {
        opts.signal.addEventListener('abort', () => reject(new Error('aborted')));
      });
    },
  });
  const countryInflight = countryAbortPage.toggle(true);
  countryAbortPage.ids['ip-country'].value = 'DE';
  countryAbortPage.ids['ip-country'].change();
  assert.ok(countrySignal && countrySignal.aborted, 'changing country to DE must abort in-flight smart fetch');
  await countryInflight;

  // 5. Handoff mode preserves grouped profile URL when toggling mirror ON.
  const handoffPage = makePage({
    query: '?step=open&from=mirror&groups=ru',
    fetchImpl: async () => assert.fail('unexpected fetch in handoff'),
  });
  handoffPage.ids['ip-mirror'].checked = true;
  handoffPage.ids['ip-mirror'].change();
  assert.equal(
    handoffPage.address(),
    'https://cdn.jsdelivr.net/gh/DavidVoitenko/proxy-workbench@servers/servers/iphone.ru.json',
  );
})().catch(err => { console.error(err); process.exitCode = 1; });
""")

    def test_networks_and_report_work_without_abortsignal_timeout_and_null_first_row(self):
        networks_js = (DOCS / 'networks.js').read_text(encoding='utf-8')
        net_data = loads_own_texts((DOCS / '_data/networks.yml').read_bytes())['en']
        web.node_ok(f"""
const assert = require('node:assert/strict');
const i18n = {json.dumps(net_data)};
const run = async (status) => {{
  const nodes = {{}};
  const makeEl = (tag, id = '') => ({{
    tag, id, value: '', textContent: '', hidden: true, dataset: {{}}, children: [],
    classList: {{ _s: new Set(), add(c) {{ this._s.add(c); }}, remove(c) {{ this._s.delete(c); }} }},
    setAttribute() {{}}, append(...items) {{ this.children.push(...items); }},
    replaceChildren(...items) {{ this.children = [...items]; }}, addEventListener() {{}},
  }});
  const main = makeEl('main');
  main.dataset.lang = 'en';
  main.dataset.url = '/networks.json';
  nodes['networks-i18n'] = {{ textContent: JSON.stringify(i18n) }};
  const document = {{
    querySelector: sel => sel === 'main.networks' ? main : null,
    getElementById: id => nodes[id] ??= makeEl('div', id),
    createElement: tag => makeEl(tag),
  }};
  let seenOpts = null;
  const fetch = async (_url, opts) => {{
    seenOpts = opts;
    return new Response(JSON.stringify({{
      schema: 1, updated: '2026-12-23', minimum: 5, few: 20, window_weeks: 8,
      rows: [{{ country: 'kz', operator: 'kz-kcell', region: null, network: 'home', whitelist: 'off',
        method: 'hysteria2', works: 20, unstable: 0, fails: 0, latency: 'medium',
        first: '2026-W52', last: '2026-W52', last_works: '2026-W52' }}],
    }}), {{ status }});
  }};
  const fn = new Function('document', 'fetch', 'AbortSignal', 'AbortController', 'setTimeout', 'clearTimeout', 'Response', 'TransformStream', 'Intl', 'Date', {json.dumps(networks_js)});
  fn(document, fetch, {{}}, AbortController, setTimeout, clearTimeout, Response, TransformStream, Intl, Date);
  await new Promise(r => setTimeout(r, 30));
  return {{ nodes, seenOpts }};
}};
(async () => {{
  const okRes = await run(200);
  assert.equal(okRes.seenOpts.referrerPolicy, 'no-referrer', 'networks.js must set referrerPolicy: no-referrer');
  assert.equal(okRes.nodes['net-empty'].hidden, true, 'networks.js must work without AbortSignal.timeout');
  assert.equal(okRes.nodes['net-table-wrap'].hidden, false);
  assert.equal(okRes.nodes['net-rows'].children.length, 1);

  const partialRes = await run(206);
  assert.equal(partialRes.nodes['net-empty'].hidden, false, 'networks.js must reject HTTP 206');
}})().catch(err => {{ console.error(err); process.exitCode = 1; }});
""")

        report_js = (DOCS / 'report.js').read_text(encoding='utf-8')
        web.node_ok(f"""
const assert = require('node:assert/strict');
const run = async (status) => {{
  const nodes = {{}};
  const makeEl = () => ({{
    hidden: true, dataset: {{}}, textContent: '', children: [],
    parentElement: {{ hidden: true }},
    setAttribute() {{}}, append(...items) {{ this.children.push(...items); }},
    replaceWith() {{}}, replaceChildren() {{}},
    classList: {{ add() {{}}, remove() {{}} }},
  }});
  const document = {{
    documentElement: {{ lang: 'en' }},
    querySelector: sel => sel === '#report-link' ? null : (nodes[sel] ??= makeEl()),
    querySelectorAll: () => [],
    createElement: () => makeEl(),
    createElementNS: () => makeEl(),
  }};
  const nowMs = Date.parse('2026-12-25T12:00:00Z');
  const FakeDate = class extends Date {{
    constructor(...args) {{ super(...(args.length ? args : [nowMs])); }}
    static now() {{ return nowMs; }}
  }};
  const rows = [
    null,
    {{
      t: '2026-12-25T10:00:00Z', servers: 12,
      life: {{ sample: 10, over_3h: 8, over_24h: 4, over_72h: 2, median_h: 12 }},
    }},
  ];
  let seenOpts = null;
  const fetch = async (_url, opts) => {{
    seenOpts = opts;
    return new Response(JSON.stringify({{ schema: 1, rows }}), {{ status }});
  }};
  const fn = new Function('document', 'fetch', 'AbortSignal', 'AbortController', 'setTimeout', 'clearTimeout', 'Response', 'TransformStream', 'Intl', 'Date', {json.dumps(report_js)});
  fn(document, fetch, {{}}, AbortController, setTimeout, clearTimeout, Response, TransformStream, Intl, FakeDate);
  await new Promise(r => setTimeout(r, 30));
  return {{ nodes, seenOpts }};
}};
(async () => {{
  const okRes = await run(200);
  assert.equal(okRes.seenOpts.referrerPolicy, 'no-referrer', 'report.js must set referrerPolicy: no-referrer');
  assert.equal(okRes.nodes['#report-data'].hidden, false, 'report.js must work without AbortSignal.timeout and null first row');
  assert.equal(okRes.nodes['[data-count="servers"]'].textContent, '12');

  const partialRes = await run(206);
  assert.equal(partialRes.nodes['#report-data']?.hidden ?? true, true, 'report.js must reject HTTP 206');
}})().catch(err => {{ console.error(err); process.exitCode = 1; }});
""")

    def test_home_relative_time_reports_actual_minutes(self):
        script = (DOCS / 'home.js').read_text(encoding='utf-8')
        web.node_ok(f"""
const assert = require('node:assert/strict');

async function measure(minutesAgo) {{
  const nodes = {{}};
  const makeEl = (tag = 'div') => ({{
    tag, textContent: '', hidden: true, dataset: {{}}, className: '',
    width: 100, height: 100, clientWidth: 100,
    style: {{ setProperty() {{}} }},
    classList: {{ add() {{}}, remove() {{}}, toggle() {{}}, contains() {{ return false; }} }},
    setAttribute() {{}}, removeAttribute() {{}}, addEventListener() {{}},
    getBoundingClientRect() {{ return {{ top: 0, left: 0, right: 0, bottom: 0, width: 100, height: 100 }}; }},
    getContext() {{ return {{ createRadialGradient: () => ({{ addColorStop() {{}} }}), fillRect() {{}}, clearRect() {{}}, drawImage() {{}} }}; }},
    querySelector(sel) {{
      if (this._children && Object.hasOwn(this._children, sel)) return this._children[sel];
      return (this._children ??= {{}})[sel] = makeEl();
    }},
    querySelectorAll() {{ return []; }},
  }});
  const whenEl = makeEl('span');
  whenEl.dataset.word = 'updated';
  const liveEl = makeEl('p');
  liveEl._children = {{
    '[data-count="servers"]': makeEl('span'),
    '[data-count="countries"]': makeEl('span'),
    '.live-when': whenEl,
  }};
  const countsEl = makeEl('div');
  countsEl.dataset.sources = 'https://example.test/';
  const plateEl = makeEl('div');
  const canvasEl = makeEl('canvas');
  const listsEl = makeEl('section');
  listsEl._children = {{
    '.lists-plate': plateEl,
    '.wall canvas': canvasEl,
    '.counts': countsEl,
    '#lists-snapshot': null,
    '.live-now': liveEl,
  }};
  nodes['#lists'] = listsEl;

  const document = {{
    documentElement: {{ lang: 'en' }},
    readyState: 'complete',
    querySelector: sel => nodes[sel] || null,
    querySelectorAll: () => [],
    createElement: tag => makeEl(tag),
  }};
  const observers = [];
  class IntersectionObserver {{
    constructor(cb) {{ this.cb = cb; observers.push(this); }}
    observe(target) {{
      if (target === listsEl) {{
        queueMicrotask(() => this.cb([{{ isIntersecting: true, target }}], this));
      }}
    }}
    disconnect() {{}}
  }}
  class ResizeObserver {{ observe() {{}} }}
  const nowMs = Date.parse('2026-12-25T12:00:00Z');
  const checkedAt = new Date(nowMs - minutesAgo * 60 * 1000).toISOString();
  const FakeDate = class extends Date {{
    constructor(...args) {{ super(...(args.length ? args : [nowMs])); }}
    static now() {{ return nowMs; }}
  }};
  const fetch = async url => {{
    if (url.endsWith('proxies.json')) {{
      return Response.json({{ asked: 100, opened: 50, published: 20, checked_at: checkedAt }});
    }}
    if (url.endsWith('fresh.json')) {{
      return Response.json({{ published: 10, countries: {{ DE: 6, NL: 4 }} }});
    }}
    throw new Error('unexpected url: ' + url);
  }};
  const fn = new Function(
    'document', 'matchMedia', 'addEventListener', 'requestAnimationFrame',
    'IntersectionObserver', 'ResizeObserver', 'fetch', 'Date', 'navigator',
    'performance', 'setTimeout', 'clearTimeout', 'roll',
    'innerHeight', 'devicePixelRatio',
    {json.dumps(script)}
  );
  fn(
    document,
    () => ({{ matches: true, addEventListener() {{}} }}),
    () => {{}},
    cb => setTimeout(() => cb(0), 0),
    IntersectionObserver,
    ResizeObserver,
    fetch,
    FakeDate,
    {{ userAgent: 'Test' }},
    {{ now: () => 0 }},
    setTimeout,
    clearTimeout,
    () => {{}},
    800,
    1,
  );
  await new Promise(r => setTimeout(r, 30));
  return whenEl.textContent;
}}

(async () => {{
  const t25 = await measure(25);
  assert.match(t25, /25/, `expected 25 minutes in ${{JSON.stringify(t25)}}`);
  const t45 = await measure(45);
  assert.match(t45, /45/, `expected 45 minutes in ${{JSON.stringify(t45)}}`);
}})().catch(err => {{ console.error(err); process.exitCode = 1; }});
""")

    def test_proxies_country_and_lists_reject_http_206_and_set_no_referrer(self):
        for name in ('proxies-country.js', 'proxies-lists.js'):
            with self.subTest(name):
                script = (DOCS / name).read_text(encoding='utf-8')
                reader = web.js_slice('async function readJsonLimited', '  const els = {', script)
                web.node_ok(f"""
const assert = require('node:assert/strict');
const BASES = ['https://mirror0.test/', 'https://mirror1.test/'];
const MAX_BYTES = 1024 * 1024;
const validateProxyLists = v => v;
const seen = [];
let cleared = 0;
let active = 0;
const origSetTimeout = globalThis.setTimeout;
const origClearTimeout = globalThis.clearTimeout;
const fakeSetTimeout = (cb, ms) => {{
  active += 1;
  return origSetTimeout(() => {{ active -= 1; cb(); }}, ms);
}};
const fakeClearTimeout = id => {{
  cleared += 1;
  active -= 1;
  return origClearTimeout(id);
}};
const fetch = async (url, opts) => {{
  seen.push({{ url, opts }});
  if (url.startsWith(BASES[0])) return new Response(JSON.stringify({{ ok: false }}), {{ status: 206 }});
  return new Response(JSON.stringify({{ ok: true }}), {{ status: 200 }});
}};
const run = new Function(
  'BASES', 'MAX_BYTES', 'validateProxyLists', 'fetch', 'AbortSignal', 'AbortController',
  'setTimeout', 'clearTimeout', 'Response', 'TransformStream',
  {json.dumps(reader)} + '\\nreturn (typeof fetchLists === "function" ? fetchLists() : fetchWithFallback("fresh.json", v => v));'
);
(async () => {{
  const res = await run(BASES, MAX_BYTES, validateProxyLists, fetch, {{}}, AbortController, fakeSetTimeout, fakeClearTimeout, Response, TransformStream);
  assert.ok(res, 'expected fallback result from mirror 1');
  assert.equal((res.data ?? res).ok, true);
  assert.equal(seen.length, 2, 'HTTP 206 on mirror 0 must fall back to mirror 1');
  for (const call of seen) {{
    assert.equal(call.opts.credentials, 'omit');
    assert.equal(call.opts.referrerPolicy, 'no-referrer');
  }}
  assert.equal(cleared, 2, 'timeout timers must be cleared in finally');
}})().catch(err => {{ console.error(err); process.exitCode = 1; }});
""")

    def test_home_fetch_fallback_timeout_privacy_206_and_country_filter(self):
        script = (DOCS / 'home.js').read_text(encoding='utf-8')
        web.node_ok(f"""
const assert = require('node:assert/strict');

async function runScenario(mode) {{
  const nodes = {{}};
  const makeEl = (tag = 'div') => ({{
    tag, textContent: '', hidden: true, dataset: {{}}, className: '',
    width: 100, height: 100, clientWidth: 100,
    style: {{ setProperty() {{}} }},
    classList: {{ add() {{}}, remove() {{}}, toggle() {{}}, contains() {{ return false; }} }},
    setAttribute() {{}}, removeAttribute() {{}}, addEventListener() {{}},
    getBoundingClientRect() {{ return {{ top: 0, left: 0, right: 0, bottom: 0, width: 100, height: 100 }}; }},
    getContext() {{ return {{ createRadialGradient: () => ({{ addColorStop() {{}} }}), fillRect() {{}}, clearRect() {{}}, drawImage() {{}} }}; }},
    querySelector(sel) {{
      if (this._children && Object.hasOwn(this._children, sel)) return this._children[sel];
      return (this._children ??= {{}})[sel] = makeEl();
    }},
    querySelectorAll() {{ return []; }},
  }});
  const serversEl = makeEl('span');
  const countriesEl = makeEl('span');
  const whenEl = makeEl('span');
  whenEl.dataset.word = 'updated';
  const liveEl = makeEl('p');
  liveEl._children = {{
    '[data-count="servers"]': serversEl,
    '[data-count="countries"]': countriesEl,
    '.live-when': whenEl,
  }};
  const countsEl = makeEl('div');
  countsEl.dataset.sources = 'https://mirror0.test/ https://mirror1.test/';
  countsEl._children = {{
    '[data-count="asked"]': makeEl('span'),
    '[data-count="opened"]': makeEl('span'),
    '[data-count="published"]': makeEl('span'),
  }};
  const listsEl = makeEl('section');
  listsEl._children = {{
    '.lists-plate': makeEl('div'),
    '.wall canvas': makeEl('canvas'),
    '.counts': countsEl,
    '#lists-snapshot': null,
    '.live-now': liveEl,
  }};
  nodes['#lists'] = listsEl;
  const document = {{
    documentElement: {{ lang: 'en' }},
    readyState: 'complete',
    querySelector: sel => nodes[sel] || null,
    querySelectorAll: () => [],
    createElement: tag => makeEl(tag),
  }};
  class IntersectionObserver {{
    constructor(cb) {{ this.cb = cb; }}
    observe(target) {{
      if (target === listsEl) queueMicrotask(() => this.cb([{{ isIntersecting: true, target }}], this));
    }}
    disconnect() {{}}
  }}
  class ResizeObserver {{ observe() {{}} }}
  const nowMs = Date.parse('2026-12-25T12:00:00Z');
  const checkedAt = new Date(nowMs - 10 * 60 * 1000).toISOString();
  const FakeDate = class extends Date {{
    constructor(...args) {{ super(...(args.length ? args : [nowMs])); }}
    static now() {{ return nowMs; }}
  }};
  const calls = [];
  let stalledAborted = false;
  const origSetTimeout = globalThis.setTimeout;
  const fetch = async (url, opts) => {{
    calls.push({{ url, opts }});
    if (url.startsWith('https://mirror0.test/')) {{
      if (mode === '206') {{
        return new Response(JSON.stringify({{ asked: 1, opened: 1, published: 1, checked_at: checkedAt }}), {{ status: 206 }});
      }}
      if (mode === 'bad_json') {{
        return new Response(JSON.stringify({{ error: 'blocked' }}), {{ status: 200 }});
      }}
      if (mode === 'stall') {{
        return new Response(new ReadableStream({{
          start(controller) {{
            opts?.signal?.addEventListener('abort', () => {{
              stalledAborted = true;
              controller.error(new Error('aborted'));
            }});
          }},
        }}), {{ status: 200 }});
      }}
    }}
    if (url.endsWith('proxies.json')) {{
      return Response.json({{ asked: 100, opened: 50, published: 20, checked_at: checkedAt }});
    }}
    if (url.endsWith('fresh.json')) {{
      return Response.json({{ published: 10, countries: {{ DE: 6, NL: 4, XX: 2, ZZ: 1, FR: 0 }} }});
    }}
    throw new Error('unexpected url: ' + url);
  }};
  const fn = new Function(
    'document', 'matchMedia', 'addEventListener', 'requestAnimationFrame',
    'IntersectionObserver', 'ResizeObserver', 'fetch', 'Date', 'navigator',
    'performance', 'setTimeout', 'clearTimeout', 'roll',
    'innerHeight', 'devicePixelRatio', 'AbortController', 'TextDecoder',
    {json.dumps(script)}
  );
  fn(
    document,
    () => ({{ matches: true, addEventListener() {{}} }}),
    () => {{}},
    cb => origSetTimeout(() => cb(0), 0),
    IntersectionObserver,
    ResizeObserver,
    fetch,
    FakeDate,
    {{ userAgent: 'Test' }},
    {{ now: () => 0 }},
    (cb, ms) => origSetTimeout(cb, mode === 'stall' ? Math.min(ms, 25) : ms),
    globalThis.clearTimeout,
    () => {{}},
    800,
    1,
    AbortController,
    TextDecoder,
  );
  await new Promise(r => origSetTimeout(r, mode === 'stall' ? 120 : 40));
  return {{ calls, servers: serversEl.textContent, countries: countriesEl.textContent, stalledAborted }};
}}

(async () => {{
  for (const mode of ['206', 'bad_json', 'stall']) {{
    const res = await runScenario(mode);
    assert.ok(res.calls.some(c => c.url.startsWith('https://mirror1.test/proxies.json')), mode + ' must fall back for proxies.json');
    assert.ok(res.calls.some(c => c.url.startsWith('https://mirror1.test/fresh.json')), mode + ' must fall back for fresh.json');
    for (const c of res.calls) {{
      assert.equal(c.opts.credentials, 'omit', mode + ' must omit credentials');
      assert.equal(c.opts.referrerPolicy, 'no-referrer', mode + ' must set no-referrer');
    }}
    if (mode === 'stall') assert.equal(res.stalledAborted, true, 'stalled body must abort');
    assert.equal(res.servers, '10', mode + ' must apply fallback server count');
    assert.equal(res.countries, '2', mode + ' must exclude XX, ZZ, and 0 from country count');
  }}
}})().catch(err => {{ console.error(err); process.exitCode = 1; }});
""")


if __name__ == '__main__':
    unittest.main()
