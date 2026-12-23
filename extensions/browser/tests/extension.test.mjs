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
    PwbMachine: M,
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
  for (const rel of ['shared/constants.js', 'shared/list.js', 'shared/pac.js', 'shared/machine.js', 'shared/runtime.js']) {
    const src = fs.readFileSync(path.join(EXT_ROOT, rel), 'utf8');
    vm.runInContext(src, ctx, { filename: rel });
  }
  return ctx.PwbRuntime;
}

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
  for (const ltrId of ['status-meta', 'own-paste', 'own-port', 'own-host', 'own-user', 'own-pass', 'gw-host', 'gw-port', 'custom-sites', 'bypass-sites']) {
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
