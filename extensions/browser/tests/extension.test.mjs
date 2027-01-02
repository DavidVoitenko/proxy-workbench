// SPDX-License-Identifier: AGPL-3.0-only
import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import vm from 'node:vm';
import { createRequire } from 'node:module';
import { fileURLToPath } from 'node:url';

const require = createRequire(import.meta.url);
const EXT_ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const C = require('../shared/constants.js');
const L = require('../shared/list.js');
const P = require('../shared/pac.js');
const M = require('../shared/machine.js');
const countries = require('../shared/countries.js');

function evalPac(script, url, host) {
  const ctx = {};
  ctx.globalThis = ctx;
  vm.createContext(ctx);
  vm.runInContext(script, ctx);
  return ctx.FindProxyForURL(url, host);
}

test('list parsing accepts public http/socks5 proxies and rejects unsafe rows', () => {
  const text = [
    '# comment',
    'http://1.2.3.4:8080',
    'socks5://5.6.7.8:1080 # DE',
    'https://9.10.11.12:3128',
    'socks5h://13.14.15.16:9050 # nl',
    'http://1.2.3.4:8080', // duplicate
    'http://user:pass@20.21.22.23:8080', // credentials rejected
    'http://127.0.0.1:8899', // loopback rejected
    'http://10.0.0.5:8080', // private rejected
    'http://192.168.1.1:8080', // private rejected
    'http://172.16.0.1:8080', // private rejected
    'socks4://30.31.32.33:1080', // unsupported scheme
    'http://40.41.42.43:99999', // bad port
    'not-a-proxy',
  ].join('\n');

  const meta = L.parseMetadata({
    proxies: {
      checked_at: '2026-12-23T10:00:00Z',
      published: 4,
      kinds: { http: 2, socks5: 2 },
      countries: { DE: 1, NL: 1, US: 2 },
    },
  });

  const rows = L.parseProxyList(text, meta);
  assert.equal(rows.length, 4);
  assert.deepEqual(rows.map((r) => [r.kind, r.address, r.country]), [
    ['http', '1.2.3.4:8080', null],
    ['socks5', '5.6.7.8:1080', 'DE'],
    ['http', '9.10.11.12:3128', null],
    ['socks5', '13.14.15.16:9050', 'NL'],
  ]);
  assert.equal(meta.checkedAt, '2026-12-23T10:00:00Z');
  assert.deepEqual(meta.countries, { DE: 1, NL: 1, US: 2 });
});

test('list parsing supports proxies.json directly and per-entry country metadata', () => {
  const meta = L.parseMetadata({
    checked_at: '2026-12-23T12:00:00Z',
    published: 2,
    countries: { DE: 1, PL: 1 },
    entries: [
      { address: '1.2.3.4:8080', country: 'PL', delay: 240 },
      { address: '5.6.7.8:1080', country: 'DE', delay: 110 },
    ],
  });
  const rows = L.parseProxyList('http://1.2.3.4:8080\nsocks5://5.6.7.8:1080\n', meta);
  assert.equal(rows[0].country, 'PL');
  assert.equal(rows[0].delay, 240);
  assert.equal(rows[1].country, 'DE');
  assert.equal(rows[1].delay, 110);
});

test('chooseCandidates handles auto, tagged country, summary-only country, exclusion, and limit 12', () => {
  const tagged = Array.from({ length: 16 }, (_, i) => ({
    kind: 'http',
    host: `1.2.3.${i + 10}`,
    port: 8080,
    address: `1.2.3.${i + 10}:8080`,
    country: i % 2 === 0 ? 'DE' : 'PL',
    delay: (20 - i) * 10,
  }));

  const fastest = L.chooseCandidates(tagged, { country: 'auto', limit: 12 });
  assert.equal(fastest.candidates.length, 12);
  assert.equal(fastest.countryUnverified, false);

  const deOnly = L.chooseCandidates(tagged, {
    country: 'DE',
    limit: 12,
    exclude: ['1.2.3.24:8080'],
  });
  assert.equal(deOnly.countryUnverified, false);
  assert.equal(deOnly.candidates.every((c) => c.country === 'DE'), true);
  assert.equal(deOnly.candidates.some((c) => c.address === '1.2.3.24:8080'), false);
  assert.equal(deOnly.candidates[0].delay <= deOnly.candidates[1].delay, true);

  const plain = [
    { kind: 'http', host: '1.2.3.4', port: 8080, address: '1.2.3.4:8080', country: null, delay: null },
    { kind: 'http', host: '5.6.7.8', port: 8080, address: '5.6.7.8:8080', country: null, delay: null },
  ];
  const meta = L.parseMetadata({ countries: { DE: 1, NL: 1 } });
  const unverified = L.chooseCandidates(plain, { country: 'DE', metadata: meta });
  assert.equal(unverified.candidates.length, 2);
  assert.equal(unverified.countryUnverified, true);

  const absent = L.chooseCandidates(plain, { country: 'JP', metadata: meta });
  assert.equal(absent.candidates.length, 0);
  assert.equal(absent.countryUnverified, false);
});

test('own proxy parser handles scheme, credentials, host, port, and IPv6', () => {
  const parsed = L.parseOwnProxyLine('socks5://alice:s3cret@proxy.example:1080');
  assert.equal(parsed.kind, 'socks5');
  assert.equal(parsed.host, 'proxy.example');
  assert.equal(parsed.port, 1080);
  assert.equal(parsed.username, 'alice');
  assert.equal(parsed.password, 's3cret');

  const v6 = L.parseOwnProxyLine('http://[2001:db8::1]:8080');
  assert.equal(v6.host, '2001:db8::1');
  assert.equal(v6.address, '[2001:db8::1]:8080');

  assert.equal(L.parseOwnProxyLine('http://bad:99999'), null);
});

test('PAC script and decideRoute keep private hosts direct, block plain HTTP on stranger, and support modes', () => {
  const proxy = { kind: 'http', host: '45.10.20.30', port: 8080 };
  const script = P.buildPacScript({
    proxy,
    isStranger: true,
    mode: 'all',
    sites: [],
    bypass: ['mybank.example'],
    testUrl: C.DEFAULT_TEST_URL,
  });

  // Local and private always direct
  for (const [url, host] of [
    ['http://localhost:8080/', 'localhost'],
    ['http://127.0.0.1:8899/', '127.0.0.1'],
    ['http://10.20.30.40/', '10.20.30.40'],
    ['http://192.168.1.1/', '192.168.1.1'],
    ['http://172.16.5.4/', '172.16.5.4'],
    ['http://169.254.1.1/', '169.254.1.1'],
    ['http://100.64.0.1/', '100.64.0.1'],
    ['http://[::1]/', '::1'],
    ['http://[fc00::1]/', 'fc00::1'],
    ['http://router.local/', 'router.local'],
    ['http://intranet/', 'intranet'],
    ['https://app.mybank.example/login', 'app.mybank.example'],
  ]) {
    assert.equal(evalPac(script, url, host), 'DIRECT', url);
    assert.equal(P.decideRoute({ url, host, proxy, isStranger: true, mode: 'all', bypass: ['mybank.example'], testUrl: C.DEFAULT_TEST_URL }).action, 'direct', url);
  }

  // Plain HTTP to stranger proxy MUST be blocked, never sent to the proxy
  assert.equal(evalPac(script, 'http://example.org/', 'example.org'), P.BLOCK_DIRECTIVE);
  assert.equal(P.decideRoute({ url: 'http://example.org/', host: 'example.org', proxy, isStranger: true, mode: 'all', bypass: ['mybank.example'], testUrl: C.DEFAULT_TEST_URL }).action, 'block_http');

  // HTTPS goes through proxy
  assert.equal(evalPac(script, 'https://example.org/', 'example.org'), 'PROXY 45.10.20.30:8080');
  assert.equal(evalPac(script, 'wss://example.org/ws', 'example.org'), 'PROXY 45.10.20.30:8080');

  // Own proxy allows HTTP
  const ownScript = P.buildPacScript({
    proxy: { kind: 'socks5', host: '45.10.20.30', port: 1080 },
    isStranger: false,
    mode: 'all',
    sites: [],
    bypass: [],
    testUrl: C.DEFAULT_TEST_URL,
  });
  assert.equal(evalPac(ownScript, 'http://example.org/', 'example.org'), 'SOCKS5 45.10.20.30:1080');

  // Sites-only mode routes listed sites and probe URL through proxy, everything else direct
  const sitesScript = P.buildPacScript({
    proxy,
    isStranger: true,
    mode: 'sites',
    sites: ['youtube.com', 'chatgpt.com'],
    bypass: ['status.chatgpt.com'],
    testUrl: C.DEFAULT_TEST_URL,
  });
  assert.equal(evalPac(sitesScript, 'https://www.youtube.com/watch?v=1', 'www.youtube.com'), 'PROXY 45.10.20.30:8080');
  assert.equal(evalPac(sitesScript, 'http://www.youtube.com/', 'www.youtube.com'), P.BLOCK_DIRECTIVE);
  assert.equal(evalPac(sitesScript, 'https://status.chatgpt.com/', 'status.chatgpt.com'), 'DIRECT');
  assert.equal(evalPac(sitesScript, 'https://other.example/', 'other.example'), 'DIRECT');
  assert.equal(evalPac(sitesScript, C.DEFAULT_TEST_URL, 'www.gstatic.com'), 'PROXY 45.10.20.30:8080');
});

test('PAC builder rejects injection attempts in proxy host', () => {
  assert.throws(() => P.buildPacScript({ proxy: { kind: 'http', host: '1.2.3.4"); alert(1);//', port: 8080 } }));
  assert.throws(() => P.buildPacScript({ proxy: { kind: 'ftp', host: '1.2.3.4', port: 8080 } }));
});

test('state machine enforces consent, searches up to 12, reports progress, and switches off on exhaustion', async () => {
  const candidates = Array.from({ length: 15 }, (_, i) => ({
    kind: 'http',
    host: `1.2.3.${i + 1}`,
    port: 8080,
    address: `1.2.3.${i + 1}:8080`,
    country: 'DE',
    delay: 100 + i,
  }));

  const events = [];
  let cleared = 0;
  let webrtcStates = [];

  const machine = M.createMachine({
    timeoutMs: 200,
    onState: (s) => events.push({ status: s.status, attempt: s.attempt, total: s.total, errorCode: s.errorCode }),
    setBadge: () => {},
    loadList: async () => ({ entries: candidates, metadata: L.parseMetadata({ countries: { DE: 15 } }) }),
    applyProxy: async () => {},
    clearProxy: async () => { cleared += 1; },
    setWebRtcProtected: async (on) => { webrtcStates.push(on); return on; },
    probe: async () => false,
  });

  const baseSettings = C.cloneDefaultSettings();
  const denied = await machine.connect(baseSettings);
  assert.equal(denied.status, 'off');
  assert.equal(denied.errorCode, 'consent_required');

  const failed = await machine.connect({ ...baseSettings, consentAccepted: true });
  assert.equal(failed.status, 'failed');
  assert.equal(failed.errorCode, 'no_working_proxy');
  assert.equal(cleared >= 1, true);
  assert.equal(webrtcStates[webrtcStates.length - 1], false);

  const searchAttempts = events.filter((e) => e.status === 'searching' && e.total > 0);
  assert.equal(searchAttempts.length, 12);
  assert.equal(searchAttempts[0].attempt, 1);
  assert.equal(searchAttempts[2].attempt, 3);
  assert.equal(searchAttempts[2].total, 12);
  assert.equal(searchAttempts[11].attempt, 12);
});

test('state machine fails over on dead free proxy and honors timeout', async () => {
  const candidates = [
    { kind: 'http', host: '1.1.1.1', port: 8080, address: '1.1.1.1:8080', country: 'NL' },
    { kind: 'http', host: '2.2.2.2', port: 8080, address: '2.2.2.2:8080', country: 'DE' },
    { kind: 'http', host: '3.3.3.3', port: 8080, address: '3.3.3.3:8080', country: 'PL' },
  ];
  const alive = new Set(['2.2.2.2:8080', '3.3.3.3:8080']);
  const machine = M.createMachine({
    timeoutMs: 80,
    onState: () => {},
    setBadge: () => {},
    loadList: async () => ({ entries: candidates, metadata: L.parseMetadata(null) }),
    applyProxy: async () => {},
    clearProxy: async () => {},
    setWebRtcProtected: async (on) => on,
    probe: async (candidate) => {
      if (candidate.address === '1.1.1.1:8080') {
        await new Promise((r) => setTimeout(r, 250));
        return true;
      }
      return alive.has(candidate.address);
    },
  });

  const cfg = { ...C.cloneDefaultSettings(), consentAccepted: true };
  const first = await machine.connect(cfg);
  assert.equal(first.status, 'connected');
  assert.equal(first.currentProxy.address, '2.2.2.2:8080');
  assert.equal(first.attempt, 2);
  assert.equal(first.webrtcProtected, true);

  alive.delete('2.2.2.2:8080');
  const recovered = await machine.handleProxyFailure();
  assert.equal(recovered.status, 'connected');
  assert.equal(recovered.currentProxy.address, '3.3.3.3:8080');
});

test('own proxy never falls back to a stranger proxy when it dies', async () => {
  let loadedFree = false;
  let cleared = 0;
  const machine = M.createMachine({
    timeoutMs: 200,
    onState: () => {},
    setBadge: () => {},
    loadList: async () => { loadedFree = true; return { entries: [], metadata: null }; },
    applyProxy: async () => {},
    clearProxy: async () => { cleared += 1; },
    setWebRtcProtected: async (on) => on,
    probe: async () => !okFlag,
  });

  let okFlag = false;
  const cfg = {
    ...C.cloneDefaultSettings(),
    source: 'own',
    ownProxy: { scheme: 'http', host: 'proxy.example', port: 8080, username: '', password: '' },
  };
  const on = await machine.connect(cfg);
  assert.equal(on.status, 'connected');
  assert.equal(on.isStranger, false);

  okFlag = true;
  const off = await machine.handleProxyFailure();
  assert.equal(off.status, 'failed');
  assert.equal(off.errorCode, 'proxy_stopped');
  assert.equal(loadedFree, false);
  assert.equal(cleared, 1);
});

test('disconnect cancels an in-progress search cleanly', async () => {
  let resolveProbe;
  const machine = M.createMachine({
    timeoutMs: 2000,
    onState: () => {},
    setBadge: () => {},
    loadList: async () => ({
      entries: [{ kind: 'http', host: '8.8.4.4', port: 8080, address: '8.8.4.4:8080' }],
      metadata: null,
    }),
    applyProxy: async () => {},
    clearProxy: async () => {},
    isControllingProxy: async () => false,
    setWebRtcProtected: async () => false,
    probe: () => new Promise((r) => { resolveProbe = r; }),
  });

  const connecting = machine.connect({ ...C.cloneDefaultSettings(), consentAccepted: true });
  await new Promise((r) => setTimeout(r, 20));
  assert.equal(machine.getState().status, 'searching');
  await machine.disconnect();
  resolveProbe(true);
  await connecting;
  assert.equal(machine.getState().status, 'off');
});

test('PAC script and decideRoute catch canonical IPv4-mapped IPv6, NAT64, 6to4, and non-canonical loopback', () => {
  const proxy = { kind: 'http', host: '45.10.20.30', port: 8080 };
  const script = P.buildPacScript({
    proxy,
    isStranger: true,
    mode: 'all',
    sites: [],
    bypass: [],
    testUrl: C.DEFAULT_TEST_URL,
  });

  for (const [url, host] of [
    ['https://[::ffff:7f00:1]/', '::ffff:7f00:1'],
    ['https://[::ffff:c0a8:101]/', '::ffff:c0a8:101'],
    ['https://[::ffff:a00:1]/', '::ffff:a00:1'],
    ['https://[64:ff9b::7f00:1]/', '64:ff9b::7f00:1'],
    ['https://[64:ff9b::192.168.1.1]/', '64:ff9b::192.168.1.1'],
    ['https://[64:ff9b:1::1.1.1.1]/', '64:ff9b:1::1.1.1.1'],
    ['https://[2002:7f00:1::1]/', '2002:7f00:1::1'],
    ['https://[2002:c0a8:101::1]/', '2002:c0a8:101::1'],
    ['https://[0::1]/', '0::1'],
    ['https://[::0:1]/', '::0:1'],
  ]) {
    assert.equal(evalPac(script, url, host), 'DIRECT', url);
    assert.equal(P.decideRoute({ url, host, proxy, isStranger: true, mode: 'all', bypass: [], testUrl: C.DEFAULT_TEST_URL }).action, 'direct', url);
  }

  // Public IPv6 and mapped/NAT64 public IPv4 must still go through proxy
  for (const [url, host] of [
    ['https://[2606:4700:4700::1111]/', '2606:4700:4700::1111'],
    ['https://[::ffff:101:101]/', '::ffff:101:101'],
    ['https://[64:ff9b::101:101]/', '64:ff9b::101:101'],
  ]) {
    assert.equal(evalPac(script, url, host), 'PROXY 45.10.20.30:8080', url);
    assert.equal(P.decideRoute({ url, host, proxy, isStranger: true, mode: 'all', bypass: [], testUrl: C.DEFAULT_TEST_URL }).action, 'proxy', url);
  }
});

test('Chrome and Firefox adapters reject onMessage from foreign or tab senders', () => {
  const fs = require('node:fs');
  const path = require('node:path');
  const extRoot = path.resolve(path.dirname(require.resolve('../shared/constants.js')), '..');

  for (const [name, globalKey, file, exportName] of [
    ['chrome', 'chrome', 'chrome/adapter.js', 'PwbChromeAdapter'],
    ['firefox', 'browser', 'firefox/adapter.js', 'PwbFirefoxAdapter'],
  ]) {
    let listener = null;
    const apiStub = {
      runtime: {
        id: 'our-ext-id',
        getURL: (page) => 'chrome-extension://our-ext-id/' + page,
        onMessage: { addListener: (fn) => { listener = fn; } },
      },
      proxy: { settings: {}, onError: { addListener: () => {} } },
      privacy: { network: {} },
      storage: { local: {} },
      action: {},
      browserAction: {},
    };
    const ctx = {
      PwbConstants: C,
      PwbList: L,
      PwbPac: P,
      [globalKey]: apiStub,
    };
    ctx.globalThis = ctx;
    vm.createContext(ctx);
    vm.runInContext(fs.readFileSync(path.join(extRoot, file), 'utf8'), ctx);
    const adapter = ctx[exportName].createAdapter();
    const calls = [];
    adapter.onMessage((msg) => { calls.push(msg); return true; });

    assert.equal(listener({ op: 'x' }, null, () => {}), false, name + ' null sender');
    assert.equal(listener({ op: 'x' }, { id: 'evil-id' }, () => {}), false, name + ' foreign id');
    assert.equal(listener({ op: 'x' }, { id: 'our-ext-id', tab: { id: 1 } }, () => {}), false, name + ' tab sender');
    assert.equal(listener({ op: 'x' }, { id: 'our-ext-id', tab: { id: 1 }, url: 'https://evil.example/' }, () => {}), false, name + ' script in a web page');
    assert.equal(calls.length, 0, name + ' dropped unauthorized senders');

    assert.equal(listener({ op: 'ok' }, { id: 'our-ext-id' }, () => {}), true, name + ' own popup sender');
    assert.equal(calls.length, 1, name + ' forwarded authorized sender');
    assert.equal(listener({ op: 'ok' }, { id: 'our-ext-id', tab: { id: 2 }, url: 'chrome-extension://our-ext-id/popup.html' }, () => {}), true, name + ' own page in a tab');
  }
});

test('runtime fetchTextWithTimeout aborts oversized streams before reading remainder', async () => {
  const fs = require('node:fs');
  const path = require('node:path');
  const extRoot = path.resolve(path.dirname(require.resolve('../shared/constants.js')), '..');
  const chunk = new Uint8Array(Math.floor(C.MAX_LIST_BYTES / 2) + 1024);
  let pulls = 0;
  let cancelled = false;
  const fakeStream = {
    getReader() {
      return {
        async read() {
          pulls += 1;
          if (pulls > 10) return { done: true, value: undefined };
          return { done: false, value: chunk };
        },
        async cancel() {
          cancelled = true;
        },
      };
    },
  };
  const ctx = {
    PwbConstants: C,
    PwbList: L,
    PwbPac: P,
    PwbMachine: M, PwbCountries: countries,
    URL,
    TextDecoder,
    AbortController,
    setTimeout,
    clearTimeout,
    console,
    fetch: async (url) => {
      if (String(url).includes('/meta')) {
        return { ok: false, status: 404, headers: { get: () => null } };
      }
      return {
        ok: true,
        status: 200,
        headers: { get: () => null },
        body: fakeStream,
        text: async () => { throw new Error('must not buffer via response.text()'); },
      };
    },
    PwbAdapter: {},
  };
  ctx.globalThis = ctx;
  vm.createContext(ctx);
  vm.runInContext(fs.readFileSync(path.join(extRoot, 'shared/runtime.js'), 'utf8'), ctx);
  const adapter = {
    storageGet: async (key) => (key === C.STORAGE_KEYS.TEST_OVERRIDE
      ? { metaUrls: ['https://example.test/meta'], listUrls: ['https://example.test/list'] }
      : null),
    storageSet: async () => {},
    onMessage: () => {},
    onProxyError: () => {},
    setBadge: () => {},
    applyProxy: async () => {},
    clearProxy: async () => {},
    isControllingProxy: async () => false,
    setWebRtcProtected: async () => false,
  };
  const runtime = ctx.PwbRuntime.start(adapter);
  await runtime.ensureInit();
  const res = await runtime.handleMessage({ action: 'refreshList' });
  assert.equal(res.ok, false);
  assert.equal(res.error, 'list_too_large');
  assert.equal(cancelled, true);
  assert.equal(pulls, 2);
});

const EXPECTED_LANGS = [
  'en', 'ru', 'uk', 'pl', 'de', 'fr', 'es', 'pt_BR', 'it',
  'tr', 'ja', 'zh_CN', 'fa', 'ar', 'hi', 'id', 'vi', 'ko',
  'ur', 'bn', 'uz', 'kk', 'az', 'my',
];

function loadRuntime() {
  const ctx = {
    console,
    URL,
    AbortController,
    setTimeout,
    clearTimeout,
    fetch: () => { throw new Error('unexpected fetch'); },
  };
  ctx.globalThis = ctx;
  ctx.self = ctx;
  vm.createContext(ctx);
  for (const rel of ['shared/constants.js', 'shared/list.js', 'shared/pac.js', 'shared/countries.js', 'shared/machine.js', 'shared/runtime.js']) {
    const src = fs.readFileSync(path.join(EXT_ROOT, rel), 'utf8');
    vm.runInContext(src, ctx, { filename: rel });
  }
  return ctx.PwbRuntime;
}

test('country rules, proxy recovery and WebRTC messages follow every popup language', () => {
  const context = {};
  vm.runInNewContext(fs.readFileSync(path.join(EXT_ROOT, 'shared/country-text.js'), 'utf8'), context);
  const text = context.PwbCountryText;
  assert.deepEqual(Object.keys(text).sort(), [...EXPECTED_LANGS].sort());
  const popup = fs.readFileSync(path.join(EXT_ROOT, 'shared/popup.js'), 'utf8');
  const keys = [...new Set(popup.match(/extplus_\w+/g))].sort();
  for (const code of EXPECTED_LANGS) {
    assert.deepEqual(Object.keys(text[code]).sort(), keys, code);
    for (const key of keys) assert.ok(text[code][key].trim(), code + ' ' + key);
    assert.match(text[code].extplus_rtc, /WebRTC/);
    assert.match(text[code].extplus_tab_error, /20|۲۰|২০|၂၀/);
    const catalog = JSON.parse(fs.readFileSync(path.join(EXT_ROOT, '_locales', code, 'messages.json'), 'utf8'));
    assert.ok(text[code].extplus_retry.includes(catalog.disconnect.message), code);
  }
});

test('supported language metadata covers all 24 languages with unique native labels and RTL flags', () => {
  assert.deepEqual([...C.SUPPORTED_LANGS], EXPECTED_LANGS);
  assert.equal(C.LANG_OPTIONS.length, 24);
  assert.deepEqual(C.LANG_OPTIONS.map((o) => o.code), EXPECTED_LANGS);
  assert.equal(new Set(C.LANG_OPTIONS.map((o) => o.label)).size, 24);
  assert.deepEqual([...C.RTL_LANGS], ['fa', 'ar', 'ur']);
  assert.equal(C.isRtlLang('fa'), true);
  assert.equal(C.isRtlLang('ar'), true);
  assert.equal(C.isRtlLang('en'), false);
  assert.equal(C.isRtlLang('de'), false);
  assert.equal(C.toBcp47Lang('pt_BR'), 'pt-BR');
  assert.equal(C.toBcp47Lang('zh_CN'), 'zh-CN');
});

test('browser language detection and preference normalization follow exact rules', () => {
  // auto aliases and fallbacks
  assert.equal(C.matchBrowserLang('pt'), 'pt_BR');
  assert.equal(C.matchBrowserLang('pt-PT'), 'pt_BR');
  assert.equal(C.matchBrowserLang('pt-BR'), 'pt_BR');
  assert.equal(C.matchBrowserLang('pt_PT'), 'pt_BR');
  assert.equal(C.matchBrowserLang('zh'), 'zh_CN');
  assert.equal(C.matchBrowserLang('zh-Hans'), 'zh_CN');
  assert.equal(C.matchBrowserLang('zh-Hans-CN'), 'zh_CN');
  assert.equal(C.matchBrowserLang('zh-CN'), 'zh_CN');
  assert.equal(C.matchBrowserLang('zh_CN'), 'zh_CN');
  assert.equal(C.matchBrowserLang('zh-TW'), 'en');
  assert.equal(C.matchBrowserLang('zh-Hant'), 'en');
  assert.equal(C.matchBrowserLang('in'), 'id');
  assert.equal(C.matchBrowserLang('in-ID'), 'id');
  assert.equal(C.matchBrowserLang('id-ID'), 'id');
  assert.equal(C.matchBrowserLang('sv-SE'), 'en');
  assert.equal(C.matchBrowserLang('fi'), 'en');
  assert.equal(C.matchBrowserLang(''), 'en');
  assert.equal(C.matchBrowserLang(null), 'en');

  for (const code of EXPECTED_LANGS) {
    assert.equal(C.normalizeLangPref(code), code);
    assert.equal(C.resolveLang(code, 'sv-SE'), code);
    const bcp47 = code.replace('_', '-');
    assert.equal(C.matchBrowserLang(bcp47), code);
    assert.equal(C.resolveLang('auto', bcp47), code);
  }
  assert.equal(C.normalizeLangPref('auto'), 'auto');
  assert.equal(C.normalizeLangPref('xx'), 'auto');
  assert.equal(C.normalizeLangPref('en-US'), 'auto');
  assert.equal(C.normalizeLangPref('PT_BR'), 'auto');
  assert.equal(C.normalizeLangPref(''), 'auto');
  assert.equal(C.normalizeLangPref(undefined), 'auto');
  assert.equal(C.normalizeLangPref(42), 'auto');
});

test('runtime sanitizeSettings keeps auto and all 18 codes and turns invalid values into auto', () => {
  const runtime = loadRuntime();
  assert.equal(runtime.sanitizeSettings({ lang: 'auto' }).lang, 'auto');
  assert.equal(runtime.sanitizeSettings({ lang: 'en' }).lang, 'en');
  assert.equal(runtime.sanitizeSettings({ lang: 'ru' }).lang, 'ru');
  for (const code of EXPECTED_LANGS) {
    assert.equal(runtime.sanitizeSettings({ lang: code }).lang, code);
  }
  for (const bad of ['xx', 'en-US', 'fr-FR', 'PT_BR', '', null, 123, {}]) {
    assert.equal(runtime.sanitizeSettings({ lang: bad }).lang, 'auto');
  }
});

test('getCountryName uses Intl.DisplayNames per language with static table fallback', () => {
  const de = C.getCountryName('DE', 'de');
  const ja = C.getCountryName('DE', 'ja');
  const fa = C.getCountryName('DE', 'fa');
  const en = C.getCountryName('DE', 'en');
  const ru = C.getCountryName('DE', 'ru');
  const ptBR = C.getCountryName('DE', 'pt_BR');
  const zhCN = C.getCountryName('DE', 'zh_CN');
  assert.equal(en, 'Germany');
  assert.equal(de, 'Deutschland');
  assert.equal(ru, 'Германия');
  assert.notEqual(ja, en);
  assert.notEqual(fa, en);
  assert.ok(ptBR && ptBR !== 'DE');
  assert.ok(zhCN && zhCN !== 'DE');

  // Verify fallback when Intl.DisplayNames is missing
  const origDisplayNames = Intl.DisplayNames;
  try {
    Intl.DisplayNames = undefined;
    assert.equal(C.getCountryName('DE', 'en'), 'Germany');
    assert.equal(C.getCountryName('DE', 'ru'), 'Германия');
    assert.equal(C.getCountryName('DE', 'de'), 'Germany');
    assert.equal(C.getCountryName('ZZ', 'en'), 'ZZ');
  } finally {
    Intl.DisplayNames = origDisplayNames;
  }
});

test('formatNumber formats via Intl.NumberFormat per language with plain fallback', () => {
  assert.equal(C.formatNumber(1234, 'en'), new Intl.NumberFormat('en').format(1234));
  assert.equal(C.formatNumber(1234, 'de'), new Intl.NumberFormat('de').format(1234));
  assert.equal(C.formatNumber(1234, 'fa'), new Intl.NumberFormat('fa').format(1234));
  assert.equal(C.formatNumber(1234, 'ar'), new Intl.NumberFormat('ar').format(1234));
  assert.equal(C.formatNumber(1234, 'pt_BR'), new Intl.NumberFormat('pt-BR').format(1234));
  assert.equal(C.formatNumber(1234, 'zh_CN'), new Intl.NumberFormat('zh-CN').format(1234));

  const origNumberFormat = Intl.NumberFormat;
  try {
    Intl.NumberFormat = undefined;
    assert.equal(C.formatNumber(1234, 'de'), '1234');
  } finally {
    Intl.NumberFormat = origNumberFormat;
  }
});

test('manifests, locales, popup markup, and accessibility wiring are complete for 24 languages', () => {
  for (const manifestFile of ['manifest.chrome.json', 'manifest.firefox.json']) {
    const manifest = JSON.parse(fs.readFileSync(path.join(EXT_ROOT, manifestFile), 'utf8'));
    assert.equal(manifest.default_locale, 'en');
    assert.equal(manifest.name, '__MSG_ext_name__');
    assert.equal(manifest.description, '__MSG_ext_description__');
    const action = manifest.action || manifest.browser_action;
    assert.equal(action.default_title, '__MSG_ext_name__');
  }

  const localeDirs = fs.readdirSync(path.join(EXT_ROOT, '_locales')).sort();
  assert.deepEqual(localeDirs, [...EXPECTED_LANGS].sort());
  const enDoc = JSON.parse(fs.readFileSync(path.join(EXT_ROOT, '_locales/en/messages.json'), 'utf8'));
  for (const code of EXPECTED_LANGS) {
    const doc = JSON.parse(fs.readFileSync(path.join(EXT_ROOT, '_locales', code, 'messages.json'), 'utf8'));
    assert.deepEqual(Object.keys(doc).sort(), Object.keys(enDoc).sort());
  }

  const html = fs.readFileSync(path.join(EXT_ROOT, 'shared/popup.html'), 'utf8');
  assert.match(html, /id="lang-picker"/);
  assert.match(html, /id="lang-btn"[^>]*aria-haspopup="menu"[^>]*aria-expanded="false"[^>]*aria-controls="lang-menu"/);
  assert.match(html, /id="lang-menu"[^>]*role="menu"/);
  for (const ltrId of ['status-meta', 'own-paste', 'own-port', 'own-host', 'own-user', 'own-pass', 'gw-host', 'gw-port', 'gw-user', 'gw-pass', 'custom-sites', 'bypass-sites']) {
    assert.match(html, new RegExp(`id="${ltrId}"[^>]*dir="ltr"`), `${ltrId} should keep dir="ltr"`);
  }

  const js = fs.readFileSync(path.join(EXT_ROOT, 'shared/popup.js'), 'utf8');
  assert.match(js, /document\.documentElement\.dir = dir/);
  assert.match(js, /role', 'menuitemradio'/);
  assert.match(js, /C\.formatNumber/);
  assert.match(js, /ArrowDown/);
  assert.match(js, /ArrowUp/);
  assert.match(js, /Home/);
  assert.match(js, /End/);
  assert.match(js, /Escape/);
});

function extensionContext(files, globals = {}) {
  const ctx = vm.createContext({
    URL, TextDecoder, TextEncoder, AbortController, atob, setTimeout, clearTimeout,
    PwbConstants: C, PwbList: L, PwbPac: P, PwbMachine: M, PwbCountries: countries,
    fetch: () => { throw new Error('unexpected network request'); },
    ...globals,
  });
  if (globals.document) files = ['shared/country-text.js', ...files];
  for (const file of files) vm.runInContext(fs.readFileSync(path.join(EXT_ROOT, file), 'utf8'), ctx);
  return ctx;
}

test('Omega schema 2 preview preserves existing sites, marks unknown rules and never displays endpoints', () => {
  const rules = extensionContext(['shared/rules.js']).PwbRules;
  const rule = (pattern, profileName = 'remote') => ({
    condition: { conditionType: 'HostWildcardCondition', pattern }, profileName,
  });
  const backup = JSON.stringify({
    schemaVersion: 2,
    '+remote': {
      profileType: 'FixedProfile', fallbackProxy: { host: 'endpoint.example', port: 8888 },
      bypassList: [{ conditionType: 'BypassCondition', pattern: 'localbank.example' }],
    },
    '+switch': {
      profileType: 'SwitchProfile', defaultProfileName: 'direct',
      rules: [
        rule('*.video.example'), rule('news.example', 'direct'), rule('unknown.example', 'missing'),
        rule('previous.example', 'direct'), rule('*.invalid.example/path'), rule('a.bypass.example'),
        rule('child.previous.example', 'direct'), rule('parent.example', 'direct'),
      ],
    },
    '+list': { profileType: 'RuleListProfile', format: 'AutoProxy', ruleList: '||listed.example^',
      matchProfileName: 'remote', defaultProfileName: 'direct' },
    '+unsupported': { profileType: 'PacProfile', pacScript: 'throw 1' },
  });
  const before = ['previous.example', 'keep.parent.example'];
  const result = rules.preview(rules.parse(backup), before, ['bypass.example']);
  assert.deepEqual([...result.sites], ['video.example', 'listed.example']);
  assert.deepEqual([...result.bypass], ['localbank.example', 'news.example']);
  assert.deepEqual([...result.skipped].sort(), ['#1', '#2/3', '#2/4', '#2/5', '#2/6', '#2/7', '#2/8', '#4']);
  assert.deepEqual(before, ['previous.example', 'keep.parent.example']);
  assert.doesNotMatch(JSON.stringify(result), /endpoint|throw/);
});

test('AutoProxy text and base64 keep exceptions and line numbers, reject oversized and malformed inputs', async () => {
  const rules = extensionContext(['shared/rules.js']).PwbRules;
  const text = '[AutoProxy 0.2.9]\n! list\n||sample.example^\n@@||skip.sample.example^\n/unsupported/\n||127.0.0.1^\n||sample.example^';
  for (const source of [text, Buffer.from(text).toString('base64')]) {
    const file = new Blob([source]);
    const result = rules.preview(await rules.read(file), [], []);
    assert.deepEqual([...result.sites], ['sample.example']);
    assert.deepEqual([...result.bypass], ['skip.sample.example']);
    assert.deepEqual([...result.skipped], [5, 6]);
  }
  let opened = false;
  await assert.rejects(rules.read({ size: rules.MAX_BYTES + 1, arrayBuffer() { opened = true; } }));
  assert.equal(opened, false);
  await assert.rejects(rules.read(new Blob([new Uint8Array([0xff])])));
  for (const bad of [null, '{', '{"schemaVersion":3}', 'x'.repeat(rules.MAX_BYTES + 1),
    '||a.example^\n'.repeat(rules.MAX_RULES + 1), 'a\n'.repeat(17000)]) {
    assert.throws(() => rules.parse(bad));
  }
  const mixed = rules.preview(rules.parse('||foo.example^\n@@||foo.example^'), [], []);
  assert.deepEqual([...mixed.sites], ['foo.example']);
  assert.equal(mixed.bypass.length, 0);
  assert.equal(mixed.skipped.length, 1);
});

test('Chrome PAC sees the stripped HTTPS probe, supports grouped sites and rejects tab mode', () => {
  const proxy = { kind: 'http', host: 'proxy.example', port: 8080 };
  const sites = C.expandSiteDomains(['video', 'ai', 'social'], []);
  for (const name of ['youtube.com', 'chatgpt.com', 'instagram.com']) assert.ok(sites.includes(name));
  const script = P.buildPacScript({ mode: 'sites', sites, proxy, testUrl: C.DEFAULT_TEST_URL });
  assert.equal(evalPac(script, 'https://www.gstatic.com/', 'www.gstatic.com'), 'PROXY proxy.example:8080');
  assert.equal(evalPac(script, 'https://notyoutube.com/', 'notyoutube.com'), 'DIRECT');
  assert.throws(() => P.buildPacScript({ mode: 'tab', proxy }), /unsupported_scope/);
});

function event() {
  return {
    addListener(handler, filter, extra) { Object.assign(this, { handler, filter, extra }); },
    hasListener(handler) { return handler === this.handler; },
    removeListener(handler) { if (this.handler === handler) this.handler = null; },
  };
}

const ownSettings = { ...C.cloneDefaultSettings(), source: 'own',
  ownProxy: { scheme: 'http', host: 'proxy.example', port: 8080 } };

test('a proxy error during disconnect cannot install the old route again', async () => {
  const clearing = Promise.withResolvers();
  const release = Promise.withResolvers();
  let applied = 0;
  const machine = M.createMachine({
    applyProxy: async () => { applied++; },
    clearProxy: async () => { clearing.resolve(); await release.promise; },
    setWebRtcProtected: async (on) => on,
    probe: async () => true,
  });
  await machine.connect(ownSettings);
  const stop = machine.disconnect();
  await clearing.promise;
  const error = machine.handleProxyFailure();
  release.resolve();
  await Promise.all([stop, error]);
  assert.equal(machine.getState().status, 'off');
  assert.equal(applied, 1);
});

test('WebRTC protection covers the first proxy candidate, including the probe', async () => {
  let protectedNow = false;
  const policies = [];
  const machine = M.createMachine({
    applyProxy: async () => { policies.push(protectedNow); },
    clearProxy: async () => {},
    setWebRtcProtected: async (on) => { protectedNow = on; return on; },
    probe: async () => { policies.push(protectedNow); return true; },
  });
  await machine.connect(ownSettings);
  await machine.disconnect();
  await machine.connect({ ...ownSettings, protectWebRTC: false });
  await machine.disconnect();
  assert.deepEqual(policies, [true, true, false, false]);
  assert.equal(protectedNow, false);
});

test('closing a tab while its connection settings are saved cancels the pending route', async () => {
  const saving = Promise.withResolvers();
  const release = Promise.withResolvers();
  let removed;
  let applied = 0;
  const ctx = extensionContext(['shared/runtime.js'], { fetch: async () => ({ status: 204 }) });
  const runtime = ctx.PwbRuntime.start({
    isActiveTab: async () => true,
    onTabRemoved: (handler) => { removed = handler; },
    applyProxy: async () => { applied++; },
    clearProxy: async () => {},
    isControllingProxy: async () => false,
    setWebRtcProtected: async (on) => on,
    setBadge: () => {},
    storageGet: async () => null,
    storageSet: async (key) => {
      if (key === C.STORAGE_KEYS.SETTINGS) { saving.resolve(); await release.promise; }
    },
  });
  const start = runtime.handleMessage({ action: 'connect', settings: ownSettings, scope: { tabId: 7 } });
  await saving.promise;
  await removed(7);
  release.resolve();
  await start;
  assert.equal(runtime.machine.getState().status, 'off');
  assert.equal(applied, 0);
});

test('a late health check cannot send a direct probe or retry a new connection', async () => {
  const checks = [];
  let hold;
  let started;
  const ctx = extensionContext(['shared/runtime.js'], {
    fetch: async (_url, { signal }) => {
      checks.push(signal);
      if (hold) { started.resolve(); return hold.promise; }
      return { status: 204 };
    },
  });
  let reading;
  const runtime = ctx.PwbRuntime.start({
    applyProxy: async () => {}, clearProxy: async () => {},
    isControllingProxy: async () => false,
    setWebRtcProtected: async (on) => on,
    setBadge: () => {}, storageSet: async () => {},
    storageGet: async () => {
      if (reading) { started.resolve(); return reading.promise; }
      return null;
    },
  });
  const connect = () => runtime.handleMessage({ action: 'connect', settings: ownSettings });
  await connect();
  started = Promise.withResolvers();
  reading = Promise.withResolvers();
  const first = runtime.handleMessage({ action: 'checkHealth' });
  await started.promise;
  await runtime.handleMessage({ action: 'disconnect' });
  reading.resolve(null);
  await first;
  assert.equal(checks.length, 1);
  reading = null;
  await connect();
  started = Promise.withResolvers();
  hold = Promise.withResolvers();
  const second = runtime.handleMessage({ action: 'checkHealth' });
  await started.promise;
  await runtime.handleMessage({ action: 'disconnect' });
  const pending = hold;
  hold = null;
  await connect();
  pending.resolve({ status: 503 });
  await second;
  assert.equal(checks[2].aborted, true);
  assert.equal(checks.length, 4);
});

test('Firefox routes only the selected tab, follows navigation, stops on close and restores ordinary mode', async () => {
  const onRequest = event();
  const onRemoved = event();
  let policy;
  const browser = {
    runtime: { onMessage: event() }, proxy: { onRequest }, browserAction: {},
    tabs: { onRemoved, query: async () => [{ id: 8, url: 'https://tab.example/' }] },
    storage: { local: { get: async () => ({}), set: async () => {} } },
    privacy: { network: { webRTCIPHandlingPolicy: {
      set: async ({ value }) => { policy = value; }, get: async () => ({ value: policy }),
      clear: async () => { policy = null; },
    } } },
  };
  const ctx = extensionContext(['firefox/adapter.js', 'shared/runtime.js'], {
    browser, fetch: async () => ({ status: 204 }),
  });
  const adapter = ctx.PwbFirefoxAdapter.createAdapter();
  const runtime = ctx.PwbRuntime.start(adapter);
  const connect = (scope) => runtime.handleMessage({ action: 'connect', settings: ownSettings, scope });
  assert.equal((await connect({ tabId: 9 })).error, 'invalid_scope');
  const live = await connect({ tabId: 8 });
  assert.equal(live.settings.mode, 'all');
  assert.equal(live.state.route.tabId, 8);
  const route = (tabId, url = 'https://new.example/') => onRequest.handler({ tabId, url }).type;
  assert.equal(route(8), 'http');
  assert.equal(route(8, 'https://localhost/'), 'direct');
  assert.equal(route(9), 'direct');
  assert.equal(route(9, C.DEFAULT_TEST_URL), 'direct');
  assert.equal(route(-1, C.DEFAULT_TEST_URL), 'http');
  assert.equal(route(-1), 'direct');
  assert.equal(policy, 'disable_non_proxied_udp');
  await runtime.handleMessage({ action: 'changeWebRTC', enable: false });
  assert.equal(policy, null);
  assert.equal(runtime.machine.getState().webrtcProtected, false);
  await runtime.handleMessage({ action: 'changeWebRTC', enable: true });
  assert.equal(policy, 'disable_non_proxied_udp');
  onRemoved.handler(9);
  assert.equal(route(8), 'http');
  await onRemoved.handler(8);
  assert.equal(onRequest.handler, null);
  assert.equal(policy, null);
  assert.equal(runtime.machine.getState().status, 'off');
  await connect();
  assert.equal(route(9), 'http');
  await runtime.handleMessage({ action: 'disconnect' });
  assert.equal(onRequest.handler, null);
});

function chromeWorker(local, session, options = {}) {
  const onAuthRequired = event();
  const chrome = {
    runtime: { onMessage: event() }, action: {}, webRequest: { onAuthRequired },
    permissions: { contains: async () => options.granted !== false },
    proxy: { settings: {
      get: (_, reply) => reply({ levelOfControl: local.script ? 'controlled_by_this_extension' : 'controllable_by_this_extension' }),
      set: ({ value }, reply) => { local.script = value.pacScript.data; reply(); },
      clear: (_, reply) => { delete local.script; reply(); },
    } },
    storage: {
      local: {
        get: (key, reply) => reply({ [key]: local[key] }),
        set: (patch, reply) => { Object.assign(local, patch); reply(); },
      },
      session: {
        get: async (key) => ({ [key]: session[key] }),
        set: async (patch) => { Object.assign(session, patch); },
      },
    },
  };
  const ctx = extensionContext(['chrome/adapter.js', 'shared/runtime.js'], {
    chrome, fetch: async () => ({ status: 204 }),
    console: { log: assert.fail, warn: assert.fail, error: assert.fail },
  });
  const adapter = ctx.PwbChromeAdapter.createAdapter();
  const runtime = ctx.PwbRuntime.start(adapter);
  const challenge = (requestId, changes) => new Promise((reply) => onAuthRequired.handler({
    isProxy: true, requestId, challenger: { host: 'proxy.example', port: 8080 }, ...changes,
  }, reply));
  return { runtime, challenge, onAuthRequired };
}

test('Chrome worker answers only the active HTTP proxy once per request across cold wakes', async () => {
  const local = {};
  const session = {};
  const first = chromeWorker(local, session);
  const ownProxy = { ...ownSettings.ownProxy, username: 'fixture', password: 'synthetic-value' };
  const settings = { ...ownSettings, ownProxy, customSites: ['saved.example'], bypass: ['direct.example'] };
  const connect = (scope) => first.runtime.handleMessage({ action: 'connect', settings, scope });
  for (const scope of [{ tabId: 12 }, { site: 'localhost' }, { site: 'direct.example' }]) {
    assert.equal((await connect(scope)).error, 'invalid_scope');
    assert.equal(local.script, undefined);
  }
  const res = await connect({ site: 'one.example' });
  assert.equal(res.state.status, 'connected');
  assert.equal(res.settings.mode, 'all');
  assert.equal(res.settings.customSites[0], 'saved.example');
  assert.equal(res.state.currentProxy.password, undefined);
  assert.doesNotMatch(local.script, /synthetic-value|fixture/);
  const route = (host) => evalPac(local.script, 'https://' + host + '/', host);
  assert.equal(route('a.one.example'), 'PROXY proxy.example:8080');
  assert.equal(route('other.example'), 'DIRECT');
  local[C.STORAGE_KEYS.LIST_CACHE] = { metadata: { countries: {} }, entries: [] };
  const second = chromeWorker(local, session);
  assert.deepEqual([...second.onAuthRequired.extra], ['asyncBlocking']);
  const answers = await Promise.all([second.challenge('A'), second.challenge('A')]);
  assert.equal(answers[0].authCredentials.password, ownProxy.password);
  assert.equal(answers[1].cancel, true);
  assert.doesNotMatch(JSON.stringify(session), /synthetic-value|fixture/);
  const third = chromeWorker(local, session);
  assert.equal((await third.challenge('A')).cancel, true);
  assert.equal((await third.challenge('B', { isProxy: false })).authCredentials, undefined);
  assert.equal((await third.challenge('B', { challenger: { host: 'else.example', port: 8080 } })).authCredentials, undefined);
  assert.equal((await third.challenge('B', { challenger: { host: 'proxy.example', port: 80 } })).authCredentials, undefined);
  assert.equal((await third.challenge('B')).authCredentials.username, 'fixture');
  await third.runtime.machine.handleProxyFailure();
  assert.equal(route('other.example'), 'DIRECT');
  await third.runtime.handleMessage({ action: 'disconnect' });
  assert.equal(local.script, undefined);
  assert.equal((await third.challenge('C')).authCredentials, undefined);
  await third.runtime.handleMessage({ action: 'connect' });
  assert.equal(route('other.example'), 'PROXY proxy.example:8080');
  await third.runtime.handleMessage({ action: 'disconnect' });
});

test('Chrome refuses missing permission and password-protected SOCKS before installing a PAC', async () => {
  for (const scheme of ['http', 'socks5']) {
    const local = {};
    const { runtime } = chromeWorker(local, {}, { granted: scheme !== 'http' });
    const ownProxy = { ...ownSettings.ownProxy, scheme, username: 'fixture' };
    const res = await runtime.handleMessage({ action: 'connect', settings: { ...ownSettings, ownProxy } });
    assert.equal(res.state.errorCode, 'auth_required');
    assert.equal(local.script, undefined);
  }
});

test('visibility check is opt-in, bounds IP input and closes local ICE on completion or cancellation', async () => {
  let opened = 0;
  let closed = 0;
  let body = '2001:db8::1';
  let stalled = false;
  class Peer {
    constructor(options) {
      assert.equal(options.iceServers.length, 0);
      opened++;
    }
    createDataChannel() {}
    async createOffer() { return {}; }
    async setLocalDescription() {
      if (stalled) return;
      for (const address of ['192.168.1.1', 'anon.local', 'bogus']) this.onicecandidate({ candidate: { address } });
      this.onicecandidate({ candidate: null });
    }
    close() { closed++; }
  }
  const api = extensionContext(['shared/visibility.js'], {
    RTCPeerConnection: Peer,
    fetch: async (url, options) => {
      assert.equal(url, 'https://api64.ipify.org/');
      assert.equal(options.credentials, 'omit');
      assert.equal(options.redirect, 'error');
      return new Response(body);
    },
  }).PwbVisibility;
  assert.equal(opened, 0);
  const result = await api.check(new AbortController());
  assert.equal(result.ip, body);
  assert.deepEqual([...result.ice], ['192.168.1.1', 'anon.local']);
  for (body of ['invalid', ' '.repeat(65) + '1.2.3.4', '<html>', 'a:b:c:d']) {
    assert.equal((await api.check(new AbortController())).ip, '');
  }
  stalled = true;
  const cancel = new AbortController();
  const pending = api.check(cancel);
  cancel.abort();
  await pending;
  assert.equal(closed, opened);
});

test('popup shows scope warning, imports into a draft and requests login rights from a click only', async () => {
  const html = fs.readFileSync(path.join(EXT_ROOT, 'shared/popup.html'), 'utf8');
  const nodes = new Map();
  const ready = Promise.withResolvers();
  function element(id) {
    return {
      id, hidden: true, value: '', dataset: {}, style: {}, handlers: {}, options: [],
      appendChild(item) { this.options.push(item); },
      addEventListener(name, fn) { this.handlers[name] = fn; },
      setAttribute(name, value) { this[name] = value; }, removeAttribute(name) { delete this[name]; },
      click() { return this.handlers.click?.(); },
    };
  }
  for (const [, id] of html.matchAll(/ id="([^"]+)"/g)) nodes.set(id, element(id));
  const node = (id) => nodes.get(id);
  const document = {
    documentElement: element(), getElementById: node, createElement: () => element(),
    querySelectorAll: () => [], addEventListener() {},
  };
  const messages = JSON.parse(fs.readFileSync(path.join(EXT_ROOT, '_locales/ru/messages.json'), 'utf8'));
  let saved = C.cloneDefaultSettings();
  saved.customSites.push('existing.example');
  saved.gateway.scheme = 'socks5';
  let permission;
  let requests = 0;
  const browser = {
    tabs: { query: async () => [{ id: 43, url: 'https://demo.example/path' }] },
    proxy: { onRequest: event() },
    permissions: { request: async (p) => { permission = p; return true; } },
    runtime: {
      getURL: (url) => url,
      sendMessage: async (msg) => {
        if (msg.action === 'saveSettings') saved = structuredClone(msg.settings);
        else assert.equal(msg.action, 'getState');
        return { state: { status: 'off' }, settings: structuredClone(saved) };
      },
    },
  };
  const ctx = extensionContext(['shared/rules.js', 'shared/visibility.js'], {
    document, browser, navigator: { languages: ['ru'], language: 'ru' },
    fetch: async (url) => {
      requests++;
      assert.equal(url, '_locales/ru/messages.json');
      return { ok: true, json: async () => messages };
    },
    addEventListener: (name) => { if (name === 'pagehide') ready.resolve(); },
    setTimeout: (fn) => { fn(); },
  });
  ctx.window = ctx;
  vm.runInContext(fs.readFileSync(path.join(EXT_ROOT, 'shared/popup.js'), 'utf8'), ctx);
  await ready.promise;
  assert.match(node('only-site').textContent, /demo\.example/);
  assert.equal(node('only-tab').hidden, false);
  assert.equal(node('rtc-full').hidden, true);
  assert.equal(node('rtc-limited').hidden, true);
  assert.equal(node('rtc-unavailable').hidden, false);
  assert.match(node('rtc-unavailable').textContent, /WebRTC.*недоступн/);
  node('only-tab').click();
  assert.match(node('scope-note').textContent, /НЕ защищает/);
  node('only-tab').click();
  assert.equal(node('scope-note').hidden, true);
  assert.match(node('browser-info').textContent, /ru/);
  assert.ok(node('preset-grid').options.some((btn) => btn.textContent === 'Видео'));
  node('rules-file').files = [new Blob(['||add.example^\n@@||direct.example^\n/other/'])];
  await node('rules-file').handlers.change();
  assert.match(node('rule-changes').textContent, /add\.example/);
  assert.match(node('rule-changes').textContent, /Пропущено/);
  assert.equal(node('custom-sites').value, 'existing.example');
  node('cancel-rules').click();
  assert.equal(node('import-preview').hidden, true);
  await node('rules-file').handlers.change();
  node('add-rules').click();
  assert.equal(node('custom-sites').value, 'existing.example\nadd.example');
  assert.equal(node('bypass-sites').value, 'direct.example');
  assert.equal(saved.mode, 'all');
  await node('save-btn').click();
  assert.equal(saved.mode, 'sites');
  assert.equal(saved.gateway.scheme, 'socks5');
  assert.equal(node('site-countries-label').textContent, 'Страна для сайта');
  node('site-countries').value = 'a.example pl\nb.example NL';
  await node('save-btn').click();
  assert.deepEqual(saved.siteCountries, [
    { site: 'a.example', country: 'PL' }, { site: 'b.example', country: 'NL' },
  ]);
  node('site-countries').value = '';
  await node('save-btn').click();
  assert.deepEqual(saved.siteCountries, []);
  assert.equal(permission, undefined);
  await node('auth-perm-btn').click();
  assert.deepEqual([...permission.permissions], ['webRequest', 'webRequestBlocking']);
  assert.equal(permission.origins, undefined);
  assert.equal(requests, 1);
});

test('AutoProxy base64 tolerates trailing newline and rejects invalid base64 or JSON', async () => {
  const rules = extensionContext(['shared/rules.js']).PwbRules;
  const raw = '[AutoProxy 0.2.9]\n||b64.example^\n';
  const padded = Buffer.from(raw).toString('base64') + '\r\n';
  const parsed = await rules.read(new Blob([padded]));
  assert.deepEqual([...parsed.sites.keys()], ['b64.example']);
  const nonB64 = rules.parse('===bad===');
  assert.equal(nonB64.sites.size, 0);
  assert.equal(nonB64.bypass.size, 0);
  assert.deepEqual([...nonB64.skipped], [1]);
  const midPad = rules.parse('YWJj=ZGVm');
  assert.equal(midPad.sites.size, 0);
  assert.equal(midPad.bypass.size, 0);
  assert.deepEqual([...midPad.skipped], [1]);
  assert.throws(() => rules.parse('YWJjZA='), /invalid_rules/);
  assert.throws(() => rules.parse('YWJjZ==='), /invalid_rules/);
  assert.throws(() => rules.parse('{not json'), /invalid_rules/);
});

test('Chrome auth listener survives throwing callback, caps session attempts at 256, and clears on disconnect', async () => {
  const local = {};
  const session = { pwb_proxy_attempts: Array.from({ length: 260 }, (_, i) => `old-${i}`) };
  const onAuthRequired = event();
  let removed = false;
  const chrome = {
    runtime: { onMessage: event() }, action: {}, webRequest: { onAuthRequired },
    permissions: { contains: async () => true },
    proxy: { settings: {
      get: (_, reply) => reply({ levelOfControl: local.script ? 'controlled_by_this_extension' : 'controllable_by_this_extension' }),
      set: ({ value }, reply) => { local.script = value.pacScript.data; reply(); },
      clear: (_, reply) => { delete local.script; reply(); },
    } },
    storage: {
      local: {
        get: (key, reply) => reply({ [key]: local[key] }),
        set: (patch, reply) => { Object.assign(local, patch); reply(); },
      },
      session: {
        get: async (key) => ({ [key]: session[key] }),
        set: async (patch) => { Object.assign(session, patch); },
        remove: async (key) => { delete session[key]; removed = true; },
      },
    },
  };
  const ctx = extensionContext(['chrome/adapter.js', 'shared/runtime.js'], {
    chrome, fetch: async () => ({ status: 204 }),
  });
  const adapter = ctx.PwbChromeAdapter.createAdapter();
  const runtime = ctx.PwbRuntime.start(adapter);
  const ownProxy = { ...ownSettings.ownProxy, username: 'user1', password: 'pw1' };
  const res = await runtime.handleMessage({ action: 'connect', settings: { ...ownSettings, ownProxy } });
  assert.equal(res.state.status, 'connected');

  onAuthRequired.handler(
    { isProxy: true, requestId: 'boom-1', challenger: { host: 'proxy.example', port: 8080 } },
    () => { throw new Error('callback exploded'); },
  );
  const next = await new Promise((reply) => onAuthRequired.handler(
    { isProxy: true, requestId: 'after-boom', challenger: { host: 'proxy.example', port: 8080 } },
    reply,
  ));
  assert.equal(next.authCredentials.username, 'user1');
  assert.ok(session.pwb_proxy_attempts.length <= 256);
  await runtime.handleMessage({ action: 'disconnect' });
  assert.equal(removed, true);
  assert.equal(session.pwb_proxy_attempts, undefined);
});

test('Firefox refuses missing webRequest or passworded SOCKS5 before installing proxy and strips IPv6 brackets', async () => {
  for (const [scheme, hasWebRequest] of [['http', false], ['socks5', true]]) {
    const onRequest = event();
    const browser = {
      runtime: { onMessage: event() }, proxy: { onRequest }, browserAction: {},
      tabs: { onRemoved: event() },
      storage: { local: { get: async () => ({}), set: async () => {} } },
      ...(hasWebRequest ? { webRequest: { onAuthRequired: event(), onCompleted: event(), onErrorOccurred: event() } } : {}),
    };
    const ctx = extensionContext(['firefox/adapter.js', 'shared/runtime.js'], {
      browser, fetch: async () => ({ status: 204 }),
    });
    const runtime = ctx.PwbRuntime.start(ctx.PwbFirefoxAdapter.createAdapter());
    const ownProxy = { ...ownSettings.ownProxy, scheme, username: 'user1', password: 'pw1' };
    const res = await runtime.handleMessage({ action: 'connect', settings: { ...ownSettings, ownProxy } });
    assert.equal(res.state.errorCode, 'auth_required');
    assert.equal(onRequest.handler, undefined);
  }

  const onRequest = event();
  const onAuthRequired = event();
  const browser = {
    runtime: { onMessage: event() }, proxy: { onRequest }, browserAction: {},
    tabs: { onRemoved: event() },
    webRequest: { onAuthRequired, onCompleted: event(), onErrorOccurred: event() },
    storage: { local: { get: async () => ({}), set: async () => {} } },
  };
  const ctx = extensionContext(['firefox/adapter.js', 'shared/runtime.js'], {
    browser, fetch: async () => ({ status: 204 }),
  });
  const runtime = ctx.PwbRuntime.start(ctx.PwbFirefoxAdapter.createAdapter());
  const ownProxy = { scheme: 'http', host: '2001:db8::1', port: 8080, username: 'u', password: 'p' };
  const res = await runtime.handleMessage({ action: 'connect', settings: { ...ownSettings, ownProxy } });
  assert.equal(res.state.status, 'connected');
  const ans = onAuthRequired.handler({
    isProxy: true, requestId: 'v6-1', challenger: { host: '[2001:db8::1]', port: 8080 },
  });
  assert.equal(ans.authCredentials.username, 'u');
});

test('visibility handles SDP candidate fallback and non-OK or empty response body', async () => {
  class SdpOnlyPeer {
    createDataChannel() {}
    async createOffer() { return {}; }
    async setLocalDescription() {
      this.onicecandidate({ candidate: { candidate: 'candidate:1 1 UDP 2122252543 10.0.0.5 54321 typ host' } });
      this.onicecandidate({ candidate: { candidate: 'candidate:2 1 UDP 2122252543 abcd-1234.local 54322 typ host' } });
      this.onicecandidate({ candidate: null });
    }
    close() {}
  }
  const okApi = extensionContext(['shared/visibility.js'], {
    RTCPeerConnection: SdpOnlyPeer,
    fetch: async () => ({ ok: false, status: 503, body: null }),
  }).PwbVisibility;
  const r1 = await okApi.check(new AbortController());
  assert.equal(r1.ip, '');
  assert.deepEqual([...r1.ice], ['10.0.0.5', 'abcd-1234.local']);

  const nullBodyApi = extensionContext(['shared/visibility.js'], {
    RTCPeerConnection: SdpOnlyPeer,
    fetch: async () => ({ ok: true, status: 200, body: null }),
  }).PwbVisibility;
  const r2 = await nullBodyApi.check(new AbortController());
  assert.equal(r2.ip, '');
});

test('machine leaves route null when consent is required', async () => {
  const machine = M.createMachine({
    onState: () => {}, setBadge: () => {},
    loadList: async () => ({ entries: [], metadata: null }),
    applyProxy: async () => {}, clearProxy: async () => {},
    setWebRtcProtected: async () => false, probe: async () => false,
  });
  const st = await machine.connect(C.cloneDefaultSettings());
  assert.equal(st.status, 'off');
  assert.equal(st.errorCode, 'consent_required');
  assert.equal(st.route, null);
});

test('runtime prevents connect after disconnect during isActiveTab and keeps saved settings on invalid_scope', async () => {
  const gate = Promise.withResolvers();
  const activeTabStarted = Promise.withResolvers();
  const saved = { [C.STORAGE_KEYS.SETTINGS]: { ...ownSettings, customSites: ['kept.example'] } };
  let applied = 0;
  const adapter = {
    isActiveTab: () => {
      activeTabStarted.resolve();
      return gate.promise;
    },
    applyProxy: async () => { applied += 1; },
    clearProxy: async () => {},
    isControllingProxy: async () => false,
    setWebRtcProtected: async () => false,
    setBadge: () => {},
    storageGet: async (k) => saved[k] ?? null,
    storageSet: async (k, v) => { saved[k] = structuredClone(v); },
  };
  const ctx = extensionContext(['shared/runtime.js'], {
    fetch: async () => ({ status: 204 }),
  });
  const runtime = ctx.PwbRuntime.start(adapter);
  const bad = await runtime.handleMessage({
    action: 'connect',
    settings: { ...ownSettings, customSites: ['unsaved.example'] },
    scope: { site: 'localhost' },
  });
  assert.equal(bad.error, 'invalid_scope');
  assert.deepEqual(saved[C.STORAGE_KEYS.SETTINGS].customSites, ['kept.example']);

  const firstConnect = runtime.handleMessage({ action: 'connect', settings: ownSettings, scope: { tabId: 8 } });
  await activeTabStarted.promise;
  const secondConnect = runtime.handleMessage({ action: 'connect', settings: ownSettings, scope: { tabId: 8 } });
  await runtime.handleMessage({ action: 'disconnect' });
  gate.resolve(true);
  await Promise.all([firstConnect, secondConnect]);
  assert.equal(applied, 0);
  assert.equal(runtime.machine.getState().status, 'off');
});

test('runtime serializes WebRTC policy updates, preserves settings on storage failure and handles thrown policy errors', async () => {
  const enableGate = Promise.withResolvers();
  const enableStarted = Promise.withResolvers();
  let policy = false;
  let failSave = false;
  let throwPolicy = false;
  const saved = {};
  const adapter = {
    applyProxy: async () => {},
    clearProxy: async () => {},
    isControllingProxy: async () => false,
    setWebRtcProtected: async (enable) => {
      if (throwPolicy) throw new Error('blocked');
      if (enable) {
        enableStarted.resolve();
        await enableGate.promise;
        policy = true;
        return true;
      }
      policy = false;
      return false;
    },
    setBadge: () => {},
    storageGet: async (k) => saved[k] ?? null,
    storageSet: async (k, v) => {
      if (failSave && k === C.STORAGE_KEYS.SETTINGS) throw new Error('quota');
      saved[k] = structuredClone(v);
    },
  };
  const ctx = extensionContext(['shared/runtime.js'], {
    fetch: async () => ({ status: 204 }),
  });
  const runtime = ctx.PwbRuntime.start(adapter);
  const startConnect = runtime.handleMessage({ action: 'connect', settings: ownSettings });
  await enableStarted.promise;
  const stopPromise = runtime.handleMessage({ action: 'disconnect' });
  enableGate.resolve();
  await Promise.all([startConnect, stopPromise]);
  assert.equal(policy, false);
  assert.equal(runtime.machine.getState().status, 'off');

  failSave = true;
  await assert.rejects(runtime.handleMessage({ action: 'changeWebRTC', enable: false }), /quota/);
  assert.equal((await runtime.handleMessage({ action: 'getState' })).settings.protectWebRTC, true);

  failSave = false;
  await runtime.handleMessage({ action: 'connect', settings: ownSettings });
  throwPolicy = true;
  const res = await runtime.handleMessage({ action: 'changeWebRTC', enable: true });
  assert.equal(res.state.webrtcProtected, false);
});

test('Chrome auth does not write stale attempts after clearProxy, awaits session.remove, clears activeAuth on applyProxy failure and strips IPv6 brackets', async () => {
  const sessionGate = Promise.withResolvers();
  const sessionStarted = Promise.withResolvers();
  const removeGate = Promise.withResolvers();
  const session = {};
  let writesAfterClear = 0;
  let cleared = false;
  let controlling = true;
  let permissionThrows = false;
  const onAuthRequired = event();
  const chrome = {
    runtime: { onMessage: event() }, action: {}, webRequest: { onAuthRequired },
    permissions: { contains: async () => {
      if (permissionThrows) throw new Error('denied');
      return true;
    } },
    proxy: { settings: {
      get: (_, reply) => reply({ levelOfControl: controlling ? 'controlled_by_this_extension' : 'controllable_by_this_extension' }),
      set: (_, reply) => reply(),
      clear: (_, reply) => reply(),
    } },
    storage: {
      local: { get: (_, reply) => reply({}), set: (_, reply) => reply() },
      session: {
        get: async (key) => {
          sessionStarted.resolve();
          await sessionGate.promise;
          return { [key]: session[key] };
        },
        set: async (patch) => {
          if (cleared) writesAfterClear += 1;
          Object.assign(session, patch);
        },
        remove: async (key) => {
          await removeGate.promise;
          delete session[key];
        },
      },
    },
  };
  const ctx = extensionContext(['chrome/adapter.js'], { chrome });
  const adapter = ctx.PwbChromeAdapter.createAdapter();
  const plainProxy = { kind: 'http', host: 'proxy.example', port: 8080, username: 'u', password: 'p' };
  const v6Proxy = { kind: 'http', host: '[2001:db8::1]', port: 8080, username: 'u', password: 'p' };
  await adapter.applyProxy({ proxy: plainProxy, isStranger: false, mode: 'all', sites: [], bypass: [] });

  const pendingAuth = new Promise((reply) => onAuthRequired.handler({
    isProxy: true, requestId: 'stale-1', challenger: { host: 'proxy.example', port: 8080 },
  }, reply));
  await sessionStarted.promise;
  cleared = true;
  let clearDone = false;
  const clearPromise = adapter.clearProxy().then(() => { clearDone = true; });
  await Promise.resolve();
  assert.equal(clearDone, false);
  removeGate.resolve();
  await clearPromise;
  sessionGate.resolve();
  const authRes = await pendingAuth;
  assert.equal(authRes.authCredentials, undefined);
  assert.equal(writesAfterClear, 0);
  assert.equal(session.pwb_proxy_attempts, undefined);

  // Direct applyProxy failure must clear activeAuth so no credentials are sent.
  controlling = false;
  await assert.rejects(adapter.applyProxy({ proxy: plainProxy, isStranger: false, mode: 'all', sites: [], bypass: [] }), /proxy_stopped/);
  controlling = true;
  const afterFail = await new Promise((reply) => onAuthRequired.handler({
    isProxy: true, requestId: 'after-fail', challenger: { host: 'proxy.example', port: 8080 },
  }, reply));
  assert.equal(afterFail.authCredentials, undefined);

  // Bracketed IPv6 proxy.host must match challenger.host on restoreAuth.
  adapter.restoreAuth(v6Proxy, false);
  const v6Ans = await new Promise((reply) => onAuthRequired.handler({
    isProxy: true, requestId: 'v6-match', challenger: { host: '2001:db8::1', port: 8080 },
  }, reply));
  assert.equal(v6Ans.authCredentials.username, 'u');

  // Rejected permissions.contains must surface as auth_required.
  permissionThrows = true;
  await assert.rejects(adapter.applyProxy({ proxy: plainProxy, isStranger: false, mode: 'all', sites: [], bypass: [] }), /auth_required/);
});

test('Firefox rejects auth_required when blocking listener cannot be installed and cleans up partial listeners', async () => {
  const makeBrowser = (onAuthAdd, onCompletedAdd) => {
    const onRequest = event();
    const onAuthRequired = {
      handler: null,
      addListener(h) { onAuthAdd(this, h); },
      removeListener(h) { if (this.handler === h) this.handler = null; },
    };
    const onCompleted = {
      handler: null,
      addListener(h) { onCompletedAdd(this, h); },
      removeListener(h) { if (this.handler === h) this.handler = null; },
    };
    const onErrorOccurred = event();
    return {
      onRequest, onAuthRequired, onCompleted,
      browser: {
        runtime: { onMessage: event() }, proxy: { onRequest }, browserAction: {},
        tabs: { onRemoved: event() },
        webRequest: { onAuthRequired, onCompleted, onErrorOccurred },
        storage: { local: { get: async () => ({}), set: async () => {} } },
      },
    };
  };

  const f1 = makeBrowser(() => { throw new Error('missing webRequestBlocking'); }, (e, h) => { e.handler = h; });
  const a1 = extensionContext(['firefox/adapter.js'], { browser: f1.browser }).PwbFirefoxAdapter.createAdapter();
  await assert.rejects(
    a1.applyProxy({ proxy: { kind: 'http', host: 'proxy.example', port: 8080, username: 'u', password: 'p' }, isStranger: false, mode: 'all' }),
    /auth_required/
  );
  assert.equal(f1.onRequest.handler, undefined);

  const f2 = makeBrowser((e, h) => { e.handler = h; }, () => { throw new Error('boom'); });
  const a2 = extensionContext(['firefox/adapter.js'], { browser: f2.browser }).PwbFirefoxAdapter.createAdapter();
  await assert.rejects(
    a2.applyProxy({ proxy: { kind: 'http', host: 'proxy.example', port: 8080, username: 'u', password: 'p' }, isStranger: false, mode: 'all' }),
    /auth_required/
  );
  assert.equal(f2.onAuthRequired.handler, null);
  assert.equal(f2.onRequest.handler, undefined);

  const f3 = makeBrowser((e, h) => { e.handler = h; }, (e, h) => { e.handler = h; });
  const a3 = extensionContext(['firefox/adapter.js'], { browser: f3.browser }).PwbFirefoxAdapter.createAdapter();
  await a3.applyProxy({ proxy: { kind: 'http', host: 'proxy.example', port: 8080, username: 'u', password: 'p' }, isStranger: false, mode: 'all' });
  assert.doesNotThrow(() => f3.onCompleted.handler(null));
});

test('visibility handles already-aborted signal without hanging and avoids unhandled rejection on cancel', async () => {
  const offerGate = Promise.withResolvers();
  let closed = 0;
  let unhandled = 0;
  const onUnhandled = () => { unhandled += 1; };
  process.once('unhandledRejection', onUnhandled);
  try {
    class SlowPeer {
      createDataChannel() {}
      createOffer() { return offerGate.promise; }
      async setLocalDescription() {}
      close() { closed += 1; }
    }
    const api = extensionContext(['shared/visibility.js'], {
      RTCPeerConnection: SlowPeer,
      fetch: async (_url, opts) => {
        if (opts.signal.aborted) throw new Error('aborted');
        return new Response('1.2.3.4');
      },
    }).PwbVisibility;

    const alreadyAborted = new AbortController();
    alreadyAborted.abort();
    const res = await Promise.race([
      api.check(alreadyAborted),
      new Promise((_, reject) => setTimeout(() => reject(new Error('hung')), 150)),
    ]);
    assert.deepEqual([...res.ice], []);

    const live = new AbortController();
    const checkPromise = api.check(live);
    live.abort();
    await checkPromise;
    offerGate.reject(new Error('closed'));
    await new Promise((resolve) => setImmediate(resolve));
    assert.equal(unhandled, 0);
    assert.equal(closed, 1);
  } finally {
    process.removeListener('unhandledRejection', onUnhandled);
  }
});

test('popup discards stale rule preview when cancelled during an in-flight file read', async () => {
  const html = fs.readFileSync(path.join(EXT_ROOT, 'shared/popup.html'), 'utf8');
  const nodes = new Map();
  const ready = Promise.withResolvers();
  const readGate = Promise.withResolvers();
  function element(id) {
    return {
      id, hidden: true, value: '', dataset: {}, style: {}, handlers: {}, options: [],
      appendChild(item) { this.options.push(item); },
      addEventListener(name, fn) { this.handlers[name] = fn; },
      setAttribute(name, value) { this[name] = value; }, removeAttribute(name) { delete this[name]; },
      click() { return this.handlers.click?.(); },
    };
  }
  for (const [, id] of html.matchAll(/ id="([^"]+)"/g)) nodes.set(id, element(id));
  const node = (id) => nodes.get(id);
  const document = {
    documentElement: element(), getElementById: node, createElement: () => element(),
    querySelectorAll: () => [], addEventListener() {},
  };
  const browser = {
    tabs: { query: async () => [] },
    permissions: { request: async () => true },
    runtime: {
      getURL: (url) => url,
      sendMessage: async () => ({ state: { status: 'off' }, settings: C.cloneDefaultSettings() }),
    },
  };
  const ctx = extensionContext(['shared/visibility.js'], {
    document, browser, navigator: { languages: ['en'], language: 'en' },
    fetch: async () => ({ ok: false }),
    addEventListener: (name) => { if (name === 'pagehide') ready.resolve(); },
    setTimeout: (fn) => { fn(); },
  });
  ctx.PwbRules = {
    read: () => readGate.promise,
    preview: (parsed) => parsed,
  };
  ctx.window = ctx;
  vm.runInContext(fs.readFileSync(path.join(EXT_ROOT, 'shared/popup.js'), 'utf8'), ctx);
  await ready.promise;

  node('rules-file').files = [new Blob(['||stale.example^'])];
  const pendingRead = node('rules-file').handlers.change();
  node('cancel-rules').click();
  readGate.resolve({ sites: ['stale.example'], bypass: [], skipped: [] });
  await pendingRead;
  assert.equal(node('import-preview').hidden, true);
  assert.equal(node('rule-changes').textContent, '');
  assert.equal(node('import-btn').disabled, false);
});

test('PAC builder ignores malformed https testUrl instead of throwing', () => {
  const proxy = { kind: 'http', host: 'proxy.example', port: 8080 };
  const script = P.buildPacScript({ mode: 'sites', sites: ['example.org'], proxy, testUrl: 'https://' });
  assert.equal(evalPac(script, 'https://example.org/', 'example.org'), 'PROXY proxy.example:8080');
  assert.equal(evalPac(script, 'https://other.example/', 'other.example'), 'DIRECT');
});

const countryDoc = {
  schema: 1, checked_at: '2026-12-26T10:00:00Z',
  countries: {
    NL: [{ kind: 'http', address: '8.8.8.8:8080', ms: 10 }],
    PL: [{ kind: 'http', address: '1.1.1.1:8000', ms: 50 },
      { kind: 'socks5', address: '9.9.9.9:1080', ms: 20 }],
  },
};
const freeSettings = { ...C.cloneDefaultSettings(), consentAccepted: true };

test('country catalog accepts only checked endpoints and bounded validated cache data', () => {
  const valid = countries.readCatalog(countryDoc);
  assert.deepEqual(valid.entries.map((p) => p.delay), [10, 20, 50]);
  assert.deepEqual(valid.metadata.countries, { NL: 1, PL: 2 });
  for (const bad of [null, {}, { ...countryDoc, checked_at: '2026-02-31T01:02:03Z' },
    { ...countryDoc, countries: { NL: 1 } }, { ...countryDoc, schema: '1' }]) {
    assert.equal(countries.readCatalog(bad), null);
  }
  const row = countryDoc.countries.NL[0];
  const invalid = [{ address: '127.0.0.1:8899' }, { ms: true }, { ms: 60001 }, { kind: 'ftp' },
    { address: '192.168.1.1:1' }, { address: '1.2.3.4:5; DIRECT' }, { address: '8.8.8.8:80#NL' }];
  const mixed = { ...countryDoc, countries: { NL: [row, row, ...invalid.map((v) => ({ ...row, ...v }))] } };
  assert.deepEqual(countries.readCatalog(mixed).entries.map((p) => p.address), [row.address]);
  const cache = { ...valid, fetchedAt: Date.now() };
  assert.deepEqual(countries.readCache(cache).entries, valid.entries);
  assert.equal(countries.readCache({ ...cache, entries: new Array(1001).fill(row) }), null);
  assert.equal(countries.readCache({ ...cache, entries: [{ ...row, address: '127.0.0.1:8899' }] }), null);
  assert.deepEqual(Array.from(loadRuntime().sanitizeSettings({ country: 'pl' }).siteCountries), []);
  assert.equal(loadRuntime().sanitizeSettings({}).disableWebRTC, false);
});

test('PAC and Firefox agree on country chains, missing exits, explicit bypass and blocked traffic', () => {
  const { entries } = countries.readCatalog(countryDoc);
  const rules = countries.readLines('Example.org pl\napi.example.org NL\nmissing.example ZZ');
  assert.equal(rules[0].site, 'api.example.org');
  for (const bad of ['127.0.0.1 NL', 'a.local PL', 'example.org abc', 'example.org PL more',
    'www.gstatic.com PL', 'a.test PL\nA.test NL', 'https://a.test PL', 'a.test PL; DIRECT',
    Array.from({ length: 21 }, (_, i) => i + '.example PL').join('\n')]) {
    assert.equal(countries.readLines(bad), null, bad);
  }
  const cfg = { proxy: entries[0], countryRoutes: countries.routes(rules, entries),
    isStranger: true, mode: 'sites', sites: ['main.example'], bypass: ['direct.example.org'] };
  for (const [mode, main] of [[{}, 'PROXY 8.8.8.8:8080'], [{ probeOnly: true }, P.BLOCK_DIRECTIVE],
    [{ blocked: true, proxy: null }, P.BLOCK_DIRECTIVE]]) {
    const script = P.buildPacScript({ ...cfg, ...mode });
    for (const [url, expected] of [
      ['https://www.example.org/', 'SOCKS5 9.9.9.9:1080; PROXY 1.1.1.1:8000'],
      ['https://sub.api.example.org/', 'PROXY 8.8.8.8:8080'],
      ['https://direct.example.org/', 'DIRECT'], ['https://other.example/', 'DIRECT'],
      ['https://notexample.org/', 'DIRECT'], ['https://main.example/', main],
      ['http://example.org/', P.BLOCK_DIRECTIVE], ['wss://missing.example/', P.BLOCK_DIRECTIVE],
    ]) {
      const host = new URL(url).hostname;
      assert.equal(evalPac(script, url, host), expected, url);
      assert.equal(P.decideRoute({ ...cfg, ...mode, url, host }).directive, expected, url);
    }
  }
});

test('dead main route stays mandatory through each check, exhaustion, wake and automatic recovery', async () => {
  const local = { [C.STORAGE_KEYS.LIST_CACHE]: { ...countries.readCatalog(countryDoc), fetchedAt: Date.now() } };
  const session = {};
  const { runtime } = chromeWorker(local, session);
  const siteCountries = [{ site: 'docs.example', country: 'PL' }];
  const connected = await runtime.handleMessage({ action: 'connect', settings: { ...freeSettings,
    country: 'NL', siteCountries, bypass: ['direct.example'] } });
  assert.equal(connected.state.status, 'connected');
  await runtime.handleMessage({ action: 'saveSettings', settings: { bypass: ['private.example'], siteCountries: [] } });
  const held = await runtime.machine.handleProxyFailure();
  assert.equal(held.status, 'blocked');
  assert.equal(held.webrtcProtected, false); // Chrome mock has no privacy API.
  const check = (host) => evalPac(local.script, 'https://' + host + '/', host);
  assert.equal(check('private.example'), P.BLOCK_DIRECTIVE);
  assert.equal(check('direct.example'), 'DIRECT');
  assert.match(check('docs.example'), /^SOCKS5 /);
  const next = chromeWorker(local, session).runtime;
  assert.equal((await next.handleMessage({ action: 'getState' })).state.status, 'blocked');
  const recovered = await next.handleMessage({ action: 'checkHealth' });
  assert.equal(recovered.state.currentProxy.country, 'NL');
  assert.equal(check('private.example'), 'PROXY 8.8.8.8:8080');
  assert.equal(check('direct.example'), 'DIRECT');
  local[C.STORAGE_KEYS.STATE].status = 'searching';
  const woken = chromeWorker(local, session).runtime;
  assert.equal((await woken.handleMessage({ action: 'getState' })).state.status, 'blocked');
  assert.equal(check('private.example'), P.BLOCK_DIRECTIVE);
  await woken.handleMessage({ action: 'disconnect' });
  assert.equal(local.script, undefined);
});

test('the replacement sees only the probe until it answers, and late answers cannot reconnect', async () => {
  let clear = 0;
  let live;
  const start = Promise.withResolvers();
  const reply = Promise.withResolvers();
  const machine = M.createMachine({
    loadList: async () => countries.readCatalog(countryDoc),
    applyProxy: async (cfg) => { live = P.buildPacScript({ ...cfg, testUrl: C.DEFAULT_TEST_URL }); },
    clearProxy: async () => { live = null; clear++; },
    setWebRtcProtected: async (v) => v,
    probe: async (candidate) => {
      if (candidate.country === 'NL') return true;
      start.resolve();
      return reply.promise;
    },
  });
  await machine.connect(freeSettings);
  const replacement = machine.handleProxyFailure();
  await start.promise;
  assert.equal(evalPac(live, 'https://page.example/', 'page.example'), P.BLOCK_DIRECTIVE);
  assert.equal(evalPac(live, 'https://www.gstatic.com/', 'www.gstatic.com'), 'SOCKS5 9.9.9.9:1080');
  assert.equal(clear, 0);
  await machine.disconnect();
  reply.resolve(true);
  await replacement;
  assert.equal(clear, 1);
  assert.equal(live, null);
  assert.equal(machine.getState().status, 'off');
});

test('country counts alone cannot route a selected country and a one-site scope stays narrow', async () => {
  const entries = L.parseProxyList('8.8.8.8:8080');
  const machine = M.createMachine({
    loadList: async () => ({ entries, metadata: { countries: { PL: 1 } } }),
    setWebRtcProtected: async (v) => v, clearProxy: async () => {},
    applyProxy: async () => assert.fail('wrong country'),
  });
  assert.equal((await machine.connect({ ...freeSettings, country: 'PL' })).errorCode, 'no_country_candidates');
  const local = { [C.STORAGE_KEYS.LIST_CACHE]: { ...countries.readCatalog(countryDoc), fetchedAt: Date.now() } };
  const { runtime } = chromeWorker(local, {});
  const bad = await runtime.handleMessage({ action: 'saveSettings', settings: { siteCountries: [{}] } });
  assert.equal(bad.error, 'invalid_countries');
  const saved = { ...freeSettings, siteCountries: [{ site: 'other.example', country: 'NL' }] };
  await runtime.handleMessage({ action: 'connect', settings: saved, scope: { site: 'one.example' } });
  assert.equal(evalPac(local.script, 'https://other.example/', 'other.example'), 'DIRECT');
  await runtime.handleMessage({ action: 'disconnect' });
  await runtime.handleMessage({ action: 'connect', settings: { source: 'gateway' } });
  assert.equal(evalPac(local.script, 'https://other.example/', 'other.example'), 'PROXY 127.0.0.1:8899');
  await runtime.handleMessage({ action: 'disconnect' });
});

test('Firefox keeps the published MV2 identity and permissions, Chromium stays MV3', () => {
  const ff = JSON.parse(fs.readFileSync(path.join(EXT_ROOT, 'manifest.firefox.json')));
  assert.equal(ff.manifest_version, 2);
  assert.equal(ff.browser_specific_settings.gecko.strict_min_version, '109.0');
  assert.equal(ff.browser_specific_settings.gecko.id, 'browser-proxy@proxy-workbench.org');
  assert.equal(ff.browser_action.default_popup, 'shared/popup.html');
  assert.equal(ff.background.persistent, true);
  assert.ok(ff.permissions.includes('<all_urls>'));
  assert.deepEqual(ff.optional_permissions, ['webRequest', 'webRequestBlocking']);
  assert.equal(typeof ff.content_security_policy, 'string');
  assert.match(ff.content_security_policy, /script-src 'self';/);
  for (const key of ['action', 'host_permissions', 'optional_host_permissions']) assert.ok(!(key in ff));
  const chrome = JSON.parse(fs.readFileSync(path.join(EXT_ROOT, 'manifest.chrome.json')));
  assert.equal(chrome.manifest_version, 3);
  assert.equal(chrome.background.service_worker, 'background.js');
  assert.deepEqual(chrome.optional_host_permissions, ['<all_urls>']);
});

test('Firefox loads 4.5 storage without session storage or a site prompt, then fails over and releases STOP', async () => {
  // Captured from saveSettings + acceptConsent in the published 4.5.0 Firefox ZIP, with synthetic inputs.
  const local = JSON.parse(fs.readFileSync(path.join(EXT_ROOT, 'tests/firefox-storage-4.5.json')));
  const previous = structuredClone(local.pwb_ext_settings_v1);
  const manifest = JSON.parse(fs.readFileSync(path.join(EXT_ROOT, 'manifest.firefox.json')));
  const badges = new Map();
  let active = 9;
  let online = true;
  let probes = 0;
  const browser = {
    runtime: { onMessage: event() }, proxy: { onRequest: event() },
    tabs: { onRemoved: event(), query: async () => [{ id: active, url: 'https://same.example/' }] },
    browserAction: {
      setBadgeText: async ({ tabId, text }) => badges.set(tabId, text),
      setBadgeBackgroundColor() {}, setTitle() {},
    },
    permissions: { contains: async ({ origins }) => origins.every((url) => manifest.permissions.includes(url)) },
    storage: { local: {
      get: async (key) => ({ [key]: structuredClone(local[key]) }),
      set: async (patch) => Object.assign(local, structuredClone(patch)),
    } },
  };
  const ctx = vm.createContext({ URL, AbortController, setTimeout, clearTimeout, browser,
    fetch: async () => { probes++; return { status: online ? 204 : 503 }; } });
  ctx.self = ctx;
  for (const file of manifest.background.scripts) {
    vm.runInContext(fs.readFileSync(path.join(EXT_ROOT, file), 'utf8'), ctx);
  }
  const send = ctx.__pwbRuntime.handleMessage;
  const initial = await send({ action: 'getState' });
  const upgraded = { ...previous, disableWebRTC: false, siteCountries: [],
    gateway: { ...previous.gateway, username: '', password: '' } };
  assert.deepEqual(structuredClone(initial.settings), upgraded);
  assert.deepEqual(local.pwb_ext_settings_v1, previous);
  assert.equal(initial.state.status, 'off');
  assert.equal(probes, 0);
  assert.ok(!browser.proxy.onRequest.handler);
  await send({ action: 'saveSettings', settings: { theme: 'light' } });
  assert.deepEqual(local.pwb_ext_settings_v1, { ...upgraded, theme: 'light' });
  local.pwb_ext_list_cache_v1 = { ...countries.readCatalog(countryDoc), fetchedAt: Date.now() };
  const settings = { source: 'free', mode: 'all', country: 'auto',
    siteCountries: [{ site: 'same.example', country: 'PL' }] };
  const connected = await send({ action: 'connect', settings });
  assert.equal(connected.state.status, 'connected');
  assert.equal(badges.get(undefined), 'ON');
  const route = (tabId, url = 'https://same.example/') => browser.proxy.onRequest.handler({ tabId, url });
  assert.equal(route(9)[0].host, '9.9.9.9');
  for (const [tabId, country] of [[9, 'NL'], [10, 'PL']]) {
    active = tabId;
    assert.equal((await send({ action: 'tabCountry', tabId, country })).ok, true);
    assert.equal(badges.get(tabId), country);
  }
  assert.equal(route(9)[0].host, '8.8.8.8');
  assert.equal(route(10)[0].host, '9.9.9.9');
  await browser.tabs.onRemoved.handler(9);
  assert.equal(route(9)[0].host, '9.9.9.9');
  assert.equal(badges.get(9), null);
  await ctx.__pwbRuntime.machine.handleProxyFailure();
  assert.equal(route(11, 'https://other.example/')[0].host, '9.9.9.9');
  online = false;
  assert.equal((await send({ action: 'checkHealth' })).state.status, 'blocked');
  assert.equal(badges.get(undefined), 'STOP');
  assert.equal(route(11, 'https://other.example/')[0].port, 1);
  assert.equal(route(10)[0].host, '9.9.9.9');
  const off = await send({ action: 'disconnect' });
  assert.equal(off.tabCountries.length, 0);
  assert.equal(browser.proxy.onRequest.handler, null);
  assert.equal(badges.get(undefined), '');
  assert.equal(badges.get(10), null);
  assert.ok(!('pwb_ext_route_v1' in local));
});

test('Firefox MV2 keeps independent tab countries across wake, cleans up and restores WebRTC', async () => {
  const local = { [C.STORAGE_KEYS.LIST_CACHE]: { ...countries.readCatalog(countryDoc), fetchedAt: Date.now() } };
  const session = {};
  const badges = {};
  let tab = 9;
  let peer = true;
  let policy = 'default';
  const area = (data) => ({
    get: async (k) => ({ [k]: structuredClone(data[k]) }),
    set: async (patch) => Object.assign(data, structuredClone(patch)),
    remove: async (k) => { delete data[k]; },
  });
  function wake() {
    const browser = {
      runtime: { onMessage: event() }, proxy: { onRequest: event() },
      browserAction: { setBadgeText: async ({ text, tabId }) => { badges[tabId ?? 'all'] = text; },
        setBadgeBackgroundColor() {}, setTitle() {} },
      tabs: { onRemoved: event(), query: async () => [{ id: tab, url: 'https://same.example/' }] },
      storage: { local: area(local), session: area(session) },
      privacy: { network: {
        peerConnectionEnabled: { set: async ({ value }) => { peer = value; }, get: async () => ({ value: peer }),
          clear: async () => { peer = true; } },
        webRTCIPHandlingPolicy: { set: async ({ value }) => { policy = value; }, get: async () => ({ value: policy }),
          clear: async () => { policy = 'default'; } },
      } },
    };
    const ctx = extensionContext(['firefox/adapter.js', 'shared/runtime.js'], {
      browser, fetch: async () => ({ status: 204 }),
    });
    const runtime = ctx.PwbRuntime.start(ctx.PwbFirefoxAdapter.createAdapter());
    return {
      send: runtime.handleMessage, close: browser.tabs.onRemoved.handler,
      route: (tabId, url = 'https://same.example/') => browser.proxy.onRequest.handler({ tabId, url }),
    };
  }
  const first = wake();
  const settings = { ...freeSettings, country: 'NL', bypass: ['direct.example'],
    siteCountries: [{ site: 'same.example', country: 'PL' }] };
  await first.send({ action: 'connect', settings });
  assert.equal(badges.all, 'ON');
  assert.equal(peer, true);
  assert.equal(policy, 'disable_non_proxied_udp');
  const select = (country) => first.send({ action: 'tabCountry', tabId: tab, country });
  assert.equal((await select('NL')).ok, true);
  assert.equal(badges[9], 'NL');
  assert.equal(first.route(9)[0].host, '8.8.8.8');
  assert.equal(first.route(10)[0].host, '9.9.9.9');
  tab = 10;
  assert.equal((await first.send({ action: 'tabCountry', tabId: 9, country: 'PL' })).ok, false);
  assert.equal((await select('PL')).ok, true);
  assert.equal(first.route(10, 'https://direct.example/').type, 'direct');
  assert.equal(first.route(10, 'http://same.example/')[0].port, 1);
  const policyResult = await first.send({ action: 'changeWebRTC', enable: true, disable: true });
  assert.equal(peer, false);
  assert.equal(policyResult.state.webrtcDisabled, true);
  const next = wake();
  assert.equal((await next.route(9))[0].host, '8.8.8.8');
  const chain = next.route(10, 'https://changed.example/');
  assert.equal(chain.length, 3);
  assert.equal(chain[0].proxyDNS, true);
  assert.equal(chain[1].host, '1.1.1.1');
  assert.equal(chain[2], null);
  await next.close(9);
  assert.equal(next.route(9)[0].host, '9.9.9.9');
  assert.equal(badges[9], null);
  await next.send({ action: 'tabCountry', tabId: 10, country: 'auto' });
  assert.equal(next.route(10, 'https://changed.example/')[0].host, '8.8.8.8');
  assert.equal((await next.send({ action: 'getState' })).tabCountries.length, 0);
  await next.send({ action: 'disconnect' });
  assert.equal(peer, true);
  assert.equal(policy, 'default');
  assert.deepEqual(session, {});
  assert.equal(badges.all, '');
});

test('Chrome alarm rotates free proxies, holds STOP without clearing, then restores the previous settings', async () => {
  const local = {};
  const onAlarm = event();
  const onProxyError = event();
  const calls = [];
  let pac, badge, policy, scheduled, nextState;
  let answering = '8.8.8.8';
  let clears = 0;
  const chrome = {
    runtime: { onMessage: event() },
    action: {
      setBadgeText: ({ text }) => { badge = text; }, setBadgeBackgroundColor() {}, setTitle() {},
    },
    alarms: { onAlarm, create: (key) => { scheduled = key; }, clear: () => { scheduled = null; } },
    proxy: { onProxyError, settings: {
      get: (_, reply) => reply({ levelOfControl: pac ? 'controlled_by_this_extension' : 'controllable_by_this_extension' }),
      set: ({ value }, reply) => {
        assert.equal(value.pacScript.mandatory, true);
        pac = value.pacScript.data;
        reply();
      },
      clear: (_, reply) => { clears++; pac = null; reply(); },
    } },
    privacy: { network: { webRTCIPHandlingPolicy: {
      set: ({ value }, reply) => { policy = value; reply(); },
      get: (_, reply) => reply({ value: policy }),
      clear: (_, reply) => { policy = 'default'; reply(); },
    } } },
    storage: { local: {
      get: (key, reply) => reply({ [key]: local[key] }),
      set: (patch, reply) => {
        Object.assign(local, patch);
        const state = patch[C.STORAGE_KEYS.STATE];
        if (state && nextState?.status === state.status) nextState.resolve(state);
        reply();
      },
    } },
  };
  const ctx = extensionContext(['chrome/adapter.js', 'shared/runtime.js'], {
    chrome, fetch: async (url, opts) => {
      calls.push(url);
      assert.equal(opts.redirect, 'error');
      assert.equal(opts.credentials, 'omit');
      if (url === C.COUNTRY_URLS[0]) return { ok: true, text: async () => JSON.stringify(countryDoc) };
      assert.equal(url, C.DEFAULT_TEST_URL);
      const probe = evalPac(pac, 'https://www.gstatic.com/', 'www.gstatic.com');
      return { status: probe.includes(answering) ? 204 : 200 };
    },
  });
  const runtime = ctx.PwbRuntime.start(ctx.PwbChromeAdapter.createAdapter());
  await runtime.ensureInit();
  assert.equal(calls.length, 0);
  assert.equal(scheduled, null);
  const initialClears = clears;
  const siteCountries = [{ site: 'only.example', country: 'NL' }];
  await runtime.handleMessage({ action: 'connect', settings: { ...freeSettings, siteCountries } });
  assert.equal(badge, 'ON');
  assert.equal(scheduled, C.HEALTH_ALARM);
  assert.equal(calls[0], C.COUNTRY_URLS[0]);
  const tick = async (status, host) => {
    nextState = { ...Promise.withResolvers(), status };
    answering = host;
    onAlarm.handler({ name: scheduled });
    return nextState.promise;
  };
  const changed = await tick('connected', '1.1.1.1');
  assert.equal(changed.currentProxy.host, '1.1.1.1');
  assert.equal(evalPac(pac, 'https://only.example/', 'only.example'), P.BLOCK_DIRECTIVE);
  await tick('blocked', 'none');
  assert.equal(badge, 'STOP');
  assert.equal(policy, 'disable_non_proxied_udp');
  assert.equal(clears, initialClears);
  assert.equal(evalPac(pac, 'https://normal.example/', 'normal.example'), P.BLOCK_DIRECTIVE);
  await tick('connected', '8.8.8.8');
  assert.equal(badge, 'ON');
  assert.equal(clears, initialClears);
  await runtime.handleMessage({ action: 'disconnect' });
  assert.equal(policy, 'default');
  assert.equal(scheduled, null);
  assert.equal(badge, '');
  assert.equal(pac, null);
  assert.equal(clears, initialClears + 1);
});

test('legacy list loads without new requests and a cancelled refresh never advances to another mirror', async () => {
  const calls = [];
  const started = Promise.withResolvers();
  let signal;
  let refreshing = false;
  const ctx = extensionContext(['shared/runtime.js'], {
    fetch: async (url, options) => {
      calls.push(url);
      if (url === C.DEFAULT_TEST_URL) return { status: 204 };
      if (url === C.METADATA_URLS[0]) return { ok: true, text: async () => '{"schema":1,"proxies":{"countries":{"NL":1}}}' };
      if (url === C.PROXY_LIST_URLS[0]) return { ok: true, text: async () => '8.8.8.8:8080' };
      if (!refreshing) throw new Error('unexpected catalog request');
      signal = options.signal;
      started.resolve();
      return new Promise((_, reject) => signal.addEventListener('abort', () => reject(new Error('aborted'))));
    },
  });
  const runtime = ctx.PwbRuntime.start({
    storageGet: async () => null, storageSet: async () => {}, setBadge() {},
    isControllingProxy: async () => false, applyProxy: async () => {}, clearProxy: async () => {},
    setWebRtcProtected: async (enabled) => enabled,
  });
  const res = await runtime.handleMessage({ action: 'connect', settings: freeSettings });
  assert.equal(res.state.countries.NL, 1);
  assert.deepEqual(calls, [C.METADATA_URLS[0], C.PROXY_LIST_URLS[0], C.DEFAULT_TEST_URL]);
  refreshing = true;
  const refresh = runtime.handleMessage({ action: 'refreshList' });
  await started.promise;
  await runtime.handleMessage({ action: 'disconnect' });
  assert.equal((await refresh).ok, false);
  assert.equal(signal.aborted, true);
  assert.equal(calls.length, 4);
  assert.equal(calls.at(-1), C.COUNTRY_URLS[0]);
});

test('a sleeping worker advances past the first twelve failed replacements', async () => {
  const entries = Array.from({ length: 14 }, (_, i) => L.parseProxyLine('8.8.8.' + (i + 1) + ':8080'));
  const cache = { entries, metadata: { countries: {} }, fetchedAt: Date.now() };
  let saved;
  const attempts = [];
  function worker() {
    return M.createMachine({
      onState: (state) => { saved = structuredClone(state); },
      loadList: async () => cache, applyProxy: async () => {}, setWebRtcProtected: async (on) => on,
      clearProxy: async () => assert.fail('unexpected clear'),
      probe: async (candidate) => {
        attempts.push(candidate.host);
        return candidate === entries[0] || candidate === entries.at(-1);
      },
    });
  }
  const first = worker();
  await first.connect(freeSettings);
  assert.equal((await first.handleProxyFailure()).status, 'blocked');
  assert.equal(attempts.length, 13);
  const next = worker();
  next.restore(saved, freeSettings, cache);
  assert.equal((await next.retryBlocked()).currentProxy.host, entries.at(-1).host);
  assert.deepEqual(attempts, entries.map((row) => row.host));
});

test('a damaged stored country chain cannot insert a private address or change the country', () => {
  const rules = [{ site: 'docs.example', country: 'NL' }];
  const valid = countries.routes(rules, countries.readCatalog(countryDoc).entries);
  assert.deepEqual(countries.restoreRoutes(rules, valid), valid);
  for (const proxies of [null, [{}], [{ kind: 'http', address: '127.0.0.1:8080', country: 'NL' }],
    [{ kind: 'http', address: '1.1.1.1:80', country: 'PL' }]]) {
    const saved = [{ ...rules[0], proxies }];
    assert.deepEqual(countries.restoreRoutes(rules, saved), [{ ...rules[0], proxies: [] }]);
  }
});

function plainAdapter(changes = {}) {
  return {
    applyProxy: async () => {}, clearProxy: async () => {}, isControllingProxy: async () => false,
    setWebRtcProtected: async (on) => on, setBadge: () => {}, storageSet: async () => {},
    storageGet: async () => null, ...changes,
  };
}

test('an unreadable storage at the start of Firefox stops no page unless a route was open', async () => {
  for (const wasOpen of [false, true]) {
    let broken = true;
    const session = wasOpen ? { pwb_ext_route_v1: [] } : {};
    const onRequest = event();
    const browser = {
      runtime: { onMessage: event() }, proxy: { onRequest }, browserAction: {},
      tabs: { onRemoved: event(), query: async () => [] },
      storage: {
        local: {
          get: async () => { if (broken) throw new Error('An unexpected error occurred'); return {}; },
          set: async () => {},
        },
        session: {
          get: async () => session, set: async (patch) => { Object.assign(session, patch); },
          remove: async (key) => { delete session[key]; },
        },
      },
    };
    const ctx = extensionContext(['firefox/adapter.js', 'shared/runtime.js'], {
      browser, fetch: async () => ({ status: 204 }),
    });
    const runtime = ctx.PwbRuntime.start(ctx.PwbFirefoxAdapter.createAdapter());
    const page = await onRequest.handler({ tabId: 1, url: 'https://page.example/' });
    if (wasOpen) assert.equal(page[0].port, 1);
    else assert.equal(page, undefined);
    await assert.rejects(runtime.handleMessage({ action: 'getState' }), /unexpected/);
    broken = false;
    assert.equal((await runtime.handleMessage({ action: 'getState' })).state.status, 'off');
    assert.equal(onRequest.handler, null);
  }
});

test('a clock that was set back keeps the list for a paused route, but a new connection reads it again', async () => {
  const valid = { ...countries.readCatalog(countryDoc), fetchedAt: Date.now() + 3600_000 };
  const local = {
    script: 'paused',
    [C.STORAGE_KEYS.SETTINGS]: { ...freeSettings, country: 'NL' },
    [C.STORAGE_KEYS.LIST_CACHE]: valid,
    [C.STORAGE_KEYS.STATE]: {
      status: 'blocked', source: 'free', isStranger: true, currentProxy: null, errorCode: 'no_working_proxy',
      route: { source: 'free', country: 'NL', mode: 'all', presets: [], customSites: [], bypass: [], siteCountries: [] },
    },
  };
  const { runtime } = chromeWorker(local, {});
  const back = await runtime.handleMessage({ action: 'checkHealth' });
  assert.equal(back.state.status, 'connected');
  assert.equal(back.state.currentProxy.country, 'NL');

  let mirrors = 0;
  const ctx = extensionContext(['shared/runtime.js'], {
    fetch: async (url) => {
      if (url === C.DEFAULT_TEST_URL) return { status: 204 };
      mirrors += 1;
      return { ok: true, text: async () => JSON.stringify(countryDoc) };
    },
  });
  const fresh = ctx.PwbRuntime.start(plainAdapter({
    storageGet: async (key) => (key === C.STORAGE_KEYS.LIST_CACHE ? valid : null),
  }));
  await fresh.handleMessage({ action: 'connect', settings: { ...freeSettings, country: 'NL' } });
  assert.equal(mirrors, 1);
});

test('no room for the list cache stops neither a connection nor a new list', async () => {
  const ctx = extensionContext(['shared/runtime.js'], {
    fetch: async (url) => {
      if (url === C.DEFAULT_TEST_URL) return { status: 204 };
      if (url === C.COUNTRY_URLS[0]) return { ok: true, text: async () => JSON.stringify(countryDoc) };
      if (url === C.PROXY_LIST_URLS[0]) return { ok: true, text: async () => '8.8.8.8:8080' };
      return { ok: false, status: 404 };
    },
  });
  const runtime = ctx.PwbRuntime.start(plainAdapter({
    storageSet: async (key) => { if (key === C.STORAGE_KEYS.LIST_CACHE) throw new Error('QuotaExceededError'); },
  }));
  const live = await runtime.handleMessage({ action: 'connect', settings: freeSettings });
  assert.equal(live.state.status, 'connected');
  assert.equal((await runtime.handleMessage({ action: 'refreshList' })).ok, true);
});

test('a hanging check of the old connection neither hides nor stops the check of the new one', async () => {
  let answer = async () => ({ status: 204 });
  const ctx = extensionContext(['shared/runtime.js'], { fetch: (_url, options) => answer(options) });
  const runtime = ctx.PwbRuntime.start(plainAdapter());
  const connect = () => runtime.handleMessage({ action: 'connect', settings: ownSettings });
  await connect();
  const started = Promise.withResolvers();
  const late = Promise.withResolvers();
  answer = () => { started.resolve(); return late.promise; };
  const first = runtime.handleMessage({ action: 'checkHealth' });
  await started.promise;
  await runtime.handleMessage({ action: 'disconnect' });
  answer = async () => ({ status: 204 });
  await connect();
  answer = async () => ({ status: 503 });
  const second = await runtime.handleMessage({ action: 'checkHealth' });
  assert.equal(second.state.status, 'failed');
  late.resolve({ status: 503 });
  await first;
});

test('a proxy that hangs until the time is up counts as stopped', async () => {
  let hang = false;
  let answer = { status: 204 };
  const ctx = extensionContext(['shared/runtime.js'], {
    setTimeout: (fn) => setTimeout(fn, 5),
    fetch: (_url, { signal }) => {
      if (!hang) return Promise.resolve(answer);
      const stopped = new Promise((_, reject) => signal.addEventListener('abort', () => reject(new Error('aborted'))));
      // The second look of the machine gets an answer at once.
      hang = false;
      answer = { status: 503 };
      return stopped;
    },
  });
  const runtime = ctx.PwbRuntime.start(plainAdapter());
  await runtime.handleMessage({ action: 'connect', settings: ownSettings });
  hang = true;
  const after = await runtime.handleMessage({ action: 'checkHealth' });
  assert.equal(after.state.status, 'failed');
  assert.equal(after.state.errorCode, 'proxy_stopped');
});

test('a browser that refuses the route names the other extension, not a dead proxy', async () => {
  const machine = M.createMachine({
    applyProxy: async () => { throw new Error('proxy_stopped'); }, clearProxy: async () => {},
    setWebRtcProtected: async () => false, probe: async () => true,
  });
  assert.equal((await machine.connect(ownSettings)).errorCode, 'proxy_control');
});

test('IPv6 proxies are checked and recognized in every spelling when the login is asked for', async () => {
  for (const host of [':::', '1::2::3', '12345::1', '8.8.8.8:8080']) {
    assert.equal(L.parseOwnProxyInput({ scheme: 'http', host, port: 8080 }), null);
  }
  assert.equal(L.parseOwnProxyInput({ scheme: 'http', host: '2001:0DB8:0::1', port: 8080 }).host, '2001:db8::1');
  const proxy = { kind: 'http', host: '2001:0db8:0::1', port: 8080, username: 'user', password: 'secret' };
  const challenger = { host: '2001:db8::1', port: 8080 };

  const worker = chromeWorker({
    script: 'on', [C.STORAGE_KEYS.SETTINGS]: ownSettings,
    [C.STORAGE_KEYS.STATE]: { status: 'connected', source: 'own', isStranger: false, currentProxy: proxy },
  }, {});
  assert.equal((await worker.challenge('chrome-v6', { challenger })).authCredentials?.username, 'user');

  const onAuthRequired = event();
  const browser = {
    runtime: { onMessage: event() }, proxy: { onRequest: event() }, browserAction: {},
    webRequest: { onAuthRequired, onCompleted: event(), onErrorOccurred: event() },
    storage: { local: {} },
  };
  const adapter = extensionContext(['firefox/adapter.js'], { browser }).PwbFirefoxAdapter.createAdapter();
  await adapter.applyProxy({ proxy, isStranger: false, mode: 'all' });
  const ask = (requestId) => onAuthRequired.handler({ isProxy: true, requestId, challenger });
  for (let i = 0; i <= 512; i++) assert.equal(ask('open-' + i).authCredentials?.username, 'user');
  assert.equal(ask('open-512').cancel, true);
});

test('the gateway of the program gets the password that it asks for, after a sleep of the worker as well', async () => {
  const local = {}, challenger = { host: '127.0.0.1', port: 8899 };
  const settings = { ...C.cloneDefaultSettings(), source: 'gateway' };
  settings.gateway.password = 'from the program';
  const first = chromeWorker(local, {});
  const live = await first.runtime.handleMessage({ action: 'connect', settings });
  assert.equal(live.state.status, 'connected');
  assert.equal(live.state.currentProxy.password, undefined);
  for (const worker of [first, chromeWorker(local, {})]) {
    await worker.runtime.ensureInit();
    const { authCredentials } = await worker.challenge('gateway', { challenger });
    assert.deepEqual({ ...authCredentials }, { username: 'workbench', password: 'from the program' });
  }
  // Without a password nothing is asked and nothing is sent, as before.
  const open = chromeWorker({}, {}, { granted: false });
  const plain = await open.runtime.handleMessage({ action: 'connect', settings: { source: 'gateway' } });
  assert.equal(plain.state.status, 'connected');
  assert.equal((await open.challenge('plain', { challenger })).authCredentials, undefined);
});

test('domains in other letters are kept in the form the browser asks for', () => {
  assert.deepEqual(L.parseDomainList('https://Bücher.example/path, 例え.test:443\n*.приклад.example'),
    ['xn--bcher-kva.example', 'xn--r8jz45g.test', 'xn--80aikifvh.example']);
  assert.deepEqual(L.parseDomainList('ü@b.example ｌocalhost'), []);
  const script = P.buildPacScript({ proxy: L.parseProxyLine('8.8.8.8:80'), isStranger: true, mode: 'sites',
    sites: L.parseDomainList('bücher.example'), bypass: [] });
  assert.equal(evalPac(script, 'https://xn--bcher-kva.example/', 'xn--bcher-kva.example'), 'PROXY 8.8.8.8:80');
});

test('the popup does not replace an unreadable port or line with another proxy', async () => {
  const html = fs.readFileSync(path.join(EXT_ROOT, 'shared/popup.html'), 'utf8');
  const nodes = new Map();
  function element(id) {
    return {
      id, hidden: true, value: '', dataset: {}, style: {}, handlers: {},
      appendChild() {}, focus() { node.focused = id; }, addEventListener(name, fn) { this.handlers[name] = fn; },
      setAttribute(name, value) { this[name] = value; }, removeAttribute(name) { delete this[name]; },
      click() { return this.handlers.click?.(); },
    };
  }
  const node = (id) => nodes.get(id);
  for (const [, id] of html.matchAll(/ id="([^"]+)"/g)) nodes.set(id, element(id));
  const messages = JSON.parse(fs.readFileSync(path.join(EXT_ROOT, '_locales/en/messages.json'), 'utf8'));
  let settings = { ...C.cloneDefaultSettings(), source: 'own',
    ownProxy: { scheme: 'http', host: 'old.example', port: 3128, username: '', password: '' } };
  let state = { status: 'off' };
  let sent = [];
  const open = async () => {
    const ready = Promise.withResolvers();
    const ctx = extensionContext(['shared/rules.js', 'shared/visibility.js'], {
      document: {
        documentElement: element(), getElementById: node, createElement: () => element(),
        querySelectorAll: () => [], addEventListener() {},
      },
      browser: {
        tabs: { query: async () => [] },
        runtime: {
          getURL: (url) => url,
          sendMessage: async (msg) => {
            if (msg.action !== 'getState') sent.push(msg);
            return { state, settings: structuredClone(msg.settings || settings) };
          },
        },
      },
      navigator: { languages: ['en'], language: 'en' },
      fetch: async () => ({ ok: true, json: async () => messages }),
      addEventListener: (name) => { if (name === 'pagehide') ready.resolve(); },
      setTimeout: (fn) => { fn(); },
    });
    ctx.window = ctx;
    vm.runInContext(fs.readFileSync(path.join(EXT_ROOT, 'shared/popup.js'), 'utf8'), ctx);
    await ready.promise;
    return ctx;
  };
  const refused = async (button, field, text) => {
    sent = [];
    await node(button).click();
    assert.deepEqual(sent, []);
    assert.equal(node('error-banner').textContent, messages[text].message);
    assert.equal(node('error-banner').hidden, false);
    assert.equal(node.focused, field);
  };
  await open();
  assert.equal(node('own-port').value, '3128');
  node('own-port').value = '99999';
  await refused('connect-btn', 'own-port', 'err_invalid_own_proxy');
  await refused('save-btn', 'own-port', 'err_invalid_own_proxy');
  node('own-port').value = '3128';
  node('own-paste').value = 'socks4://new.example:1080';
  await refused('connect-btn', 'own-paste', 'err_invalid_own_proxy');
  node('own-paste').value = 'socks5://new.example:1080';
  await node('save-btn').click();
  assert.equal(sent[0].settings.ownProxy.host, 'new.example');
  assert.equal(sent[0].settings.ownProxy.port, 1080);
  assert.equal(node('error-banner').hidden, true);

  settings = { ...settings, source: 'gateway' };
  await open();
  node('gw-port').value = '0';
  await refused('connect-btn', 'gw-port', 'err_invalid_gateway');
  // An empty field stays the default that stands beside it.
  node('gw-port').value = node('gw-host').value = '';
  node('gw-pass').value = 'from the program';
  sent = [];
  await node('save-btn').click();
  assert.equal(sent[0].settings.gateway.password, 'from the program');
  assert.equal(sent[0].settings.gateway.host + ':' + sent[0].settings.gateway.port, '127.0.0.1:8899');

  state = { status: 'failed', errorCode: 'proxy_control' };
  const words = (await open()).PwbCountryText.en;
  assert.equal(node('error-banner').textContent, words.extplus_control);
});
