// SPDX-License-Identifier: GPL-3.0-only
import test from 'node:test';
import assert from 'node:assert/strict';
import vm from 'node:vm';
import { createRequire } from 'node:module';

const require = createRequire(import.meta.url);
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
