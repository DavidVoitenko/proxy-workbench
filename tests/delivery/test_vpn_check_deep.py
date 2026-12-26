"""Tests for the 'Check deeper' block on vpn-check (DNS leak via bash.ws + WebRTC)."""
import json
from pathlib import Path
import re
import unittest

from proxy_workbench.workspace.yaml import loads_own_texts
from tests.support import web_support as web


ROOT = Path(__file__).resolve().parents[2]
DOCS = ROOT / 'docs'
DATA_FILE = DOCS / '_data' / 'vpn_check_deep.yml'
LAYOUT_FILE = DOCS / '_layouts' / 'vpn-check.html'
CSS_FILE = DOCS / 'vpn-check.css'
JS_FILE = DOCS / 'vpn-check.js'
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
        for index, item in enumerate(value):
            yield from texts(item, f'{trail}[{index}]')
    else:
        yield trail, value


class VpnCheckDeepTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = loads_own_texts(DATA_FILE.read_bytes())
        cls.layout = LAYOUT_FILE.read_text(encoding='utf-8')
        cls.css = CSS_FILE.read_text(encoding='utf-8')
        cls.js = JS_FILE.read_text(encoding='utf-8')

    def test_data_has_only_en_and_ru_with_clean_copy(self):
        self.assertEqual(set(self.data), {'en', 'ru'})
        self.assertEqual(shape(self.data['en']), shape(self.data['ru']))
        for code in ('en', 'ru'):
            own = self.data[code]
            with self.subTest(lang=code):
                for trail, value in texts(own):
                    self.assertTrue(isinstance(value, str) and value.strip(), trail)
                    self.assertNotIn('—', value, trail)
                    self.assertNotIn('!', value, trail)
                    self.assertNotIn('you are protected', value.lower(), trail)
                    self.assertNotIn('вы защищены', value.lower(), trail)
                privacy = own['privacy_note']
                for host in ('bash.ws', 'stun.cloudflare.com', 'www.cloudflare.com',
                             '1.1.1.1', '2606:4700:4700::1111'):
                    self.assertIn(host, privacy, host)
                self.assertIn('bash.ws', own['noscript_text'])
                self.assertIn('bash.ws', own['noscript_link'])

    def test_layout_css_and_js_boundaries_and_safety(self):
        # Missing translation omits the entire block and its JSON payload.
        self.assertIn('{%- assign deep = site.data.vpn_check_deep[lang] -%}', self.layout)
        self.assertIn('{%- if deep %}', self.layout)
        self.assertIn('id="vc-deep"', self.layout)
        self.assertIn('id="vc-deep-i18n"', self.layout)
        self.assertEqual(self.layout.count('<h1'), 1)
        self.assertIn('<h2 id="vc-deep-heading">', self.layout)
        self.assertIn('https://bash.ws/dnsleak', self.layout)
        self.assertIn('path="trust-and-checks"', self.layout)

        # Every Liquid include obeys the strict attribute grammar Jekyll accepts.
        value_re = r'''(?:"(?:[^"\\]|\\.)*"|'(?:[^'\\]|\\.)*'|[\w.-]+)'''
        tag_re = re.compile(rf'\{{%-?\s*include(?:_cached)?\s+[\w./-]+(?:\s+[\w-]+\s*=\s*{value_re})*\s*-?%\}}')
        for found in re.findall(r'\{%-?\s*include(?:_cached)?\s.*?%\}', self.layout):
            self.assertIsNotNone(tag_re.fullmatch(found), found)

        # Privacy note naming bash.ws appears before the results area.
        self.assertLess(self.layout.index('id="vc-deep-privacy"'), self.layout.index('id="vc-deep-results"'))
        self.assertNotRegex(self.css, OUTSIDE)
        self.assertNotIn('innerHTML', self.js)
        for storage_api in ('localStorage', 'sessionStorage', 'document.cookie', 'indexedDB'):
            self.assertNotIn(storage_api, self.js, storage_api)

    def test_deep_helpers_parse_and_classify_hostile_and_normal_inputs(self):
        base_helpers = web.js_slice('// -- helpers start --', '// -- helpers end --', self.js)
        kind_helpers = web.js_slice('const kindOf =', 'function formatUtcOffset', self.js)
        deep_helpers = web.js_slice('// -- deep helpers start --', '// -- deep helpers end --', self.js)
        web.node_ok(base_helpers + kind_helpers + deep_helpers + """
const assert = require('node:assert/strict');

// parseBashWsId
assert.equal(parseBashWsId('a1b2c3d4e5f60718\\n'), 'a1b2c3d4e5f60718');
assert.equal(parseBashWsId('short'), null);
assert.equal(parseBashWsId('zzzzzzzz'), null);
assert.equal(parseBashWsId('a'.repeat(65)), null);
assert.equal(parseBashWsId('../etc/passwd'), null);
assert.equal(parseBashWsId(null), null);

// cleanLabel strips control characters and caps length
assert.equal(cleanLabel('  Example\\u0000\\n\\tNet  '), 'Example Net');
assert.equal(cleanLabel('x'.repeat(120), 80).length, 80);
assert.equal(cleanLabel(123), '');

// parseBashWsRows: retryable error object
assert.deepEqual(
  parseBashWsRows('{"error":"No DNS servers found. Try again..."}'),
  { retryable: true, exit: null, resolvers: [] }
);

// parseBashWsRows: hostile/malformed
assert.equal(parseBashWsRows(''), null);
assert.equal(parseBashWsRows('{bad'), null);
assert.equal(parseBashWsRows('"hello"'), null);
assert.equal(parseBashWsRows('[]'.padEnd(65537, ' ')), null);

// parseBashWsRows: deduplication, IP validation, caps
const sample = JSON.stringify([
  { ip: '198.51.100.10', country: 'de', org: 'Exit Net', type: 'ip' },
  { ip: '203.0.113.1', country: 'de', asn: 'AS64500 Resolver One', org: 'Resolver One', type: 'dns' },
  { ip: '::ffff:203.0.113.1', country: 'de', org: 'Duplicate Mapped', type: 'dns' },
  { ip: 'not-an-ip', country: 'de', org: 'Bad IP', type: 'dns' },
  { ip: '2001:db8::2', country: 'INVALID', asn: 'AS64501 Second\\tDNS', org: '', type: 'dns' },
  { ip: 'DNS is not leaking.', type: 'conclusion' },
]);
const parsed = parseBashWsRows(sample);
assert.equal(parsed.retryable, false);
assert.deepEqual(parsed.exit, { ip: '198.51.100.10', country: 'DE', org: 'Exit Net' });
assert.equal(parsed.resolvers.length, 2);
assert.deepEqual(parsed.resolvers[0], { ip: '203.0.113.1', country: 'DE', org: 'Resolver One' });
assert.deepEqual(parsed.resolvers[1], { ip: '2001:db8::2', country: '', org: 'AS64501 Second DNS' });

// Cap at 24 unique resolvers across max 64 rows
const many = Array.from({ length: 80 }, (_, idx) => ({
  ip: `203.0.113.${idx + 1}`,
  country: 'de',
  org: `R${idx}`,
  type: 'dns',
}));
assert.equal(parseBashWsRows(JSON.stringify(many)).resolvers.length, 24);

// classifyDns
assert.equal(classifyDns([], 'DE'), 'empty');
assert.equal(classifyDns([{ ip: '203.0.113.1', country: 'DE' }], 'DE'), 'match');
assert.equal(classifyDns([{ ip: '203.0.113.1', country: 'DE' }, { ip: '203.0.113.2', country: 'PL' }], 'DE'), 'mismatch');
assert.equal(classifyDns([{ ip: '203.0.113.1', country: '' }], 'DE'), 'check');
assert.equal(classifyDns([{ ip: '203.0.113.1', country: 'DE' }], ''), 'check');

// classifyDeepRtc
assert.equal(classifyDeepRtc({ status: 'unavailable', ips: [] }, new Set(['198.51.100.10'])), 'unavailable');
assert.equal(classifyDeepRtc({ status: 'ok', ips: [] }, new Set(['198.51.100.10'])), 'none');
assert.equal(classifyDeepRtc({ status: 'ok', ips: ['203.0.113.5'] }, new Set()), 'uncompared');
assert.equal(classifyDeepRtc({ status: 'ok', ips: ['198.51.100.10'] }, new Set(['198.51.100.10'])), 'same');
assert.equal(classifyDeepRtc({ status: 'ok', ips: ['203.0.113.5'] }, new Set(['198.51.100.10'])), 'leak');
""")

    def test_partial_webrtc_does_not_clear_a_timeout_or_hide_an_extra_address(self):
        helpers = web.js_slice('// -- helpers start --', '// -- helpers end --', self.js)
        kind = web.js_slice('const kindOf =', 'function formatUtcOffset', self.js)
        deep = web.js_slice('// -- deep helpers start --', '// -- deep helpers end --', self.js)
        web.node_ok(helpers + kind + deep + """
const assert = require('node:assert/strict');
const seen = new Set(['203.0.113.1']);
const partial = {status: 'unavailable', ips: ['203.0.113.1']};
assert.equal(classifyDeepRtc(partial, seen), 'unavailable');
partial.ips.push('203.0.113.2');
assert.equal(classifyDeepRtc(partial, seen), 'leak');
""")

    def test_dns_read_requires_a_bounded_stream(self):
        helpers = web.js_slice('async function readLimitedText', 'async function fetchBashWsText', self.js)
        web.node_ok(helpers + """
const assert = require('node:assert/strict');
let read = false;
const body = {text: async () => { read = true; return 'x'; }};
assert.rejects(readLimitedText(body, 1, 'invalid')).then(() => assert.equal(read, false));
""")

    def test_deep_interactive_flows_privacy_errors_and_toggles(self):
        en_deep = json.dumps(self.data['en'], ensure_ascii=False)
        script = self.js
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

function createEnv(fetchImpl, rtcImpl, withDeep = true) {{
  const nodes = {{
    '#vc-i18n': makeNode(JSON.stringify({{ err_bad_reply: 'bad', err_network: 'net', err_timeout: 'timeout' }})),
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
  }};
  if (withDeep) {{
    Object.assign(nodes, {{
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
    }});
    nodes['#vc-deep-results'].hidden = true;
  }}
  const calls = [];
  let rtcConstructed = 0;
  let rtcClosed = 0;
  const window = {{
    RTCPeerConnection: class {{
      constructor() {{ rtcConstructed += 1; this.onicecandidate = null; }}
      createDataChannel() {{}}
      createOffer() {{ return Promise.resolve({{}}); }}
      setLocalDescription() {{ return rtcImpl(this); }}
      close() {{ rtcClosed += 1; }}
    }},
  }};
  const document = {{
    documentElement: {{ lang: 'en' }},
    querySelector: sel => nodes[sel] || null,
    createElement: () => makeNode(),
  }};
  const fetch = (url, opts) => {{ calls.push({{ url, opts }}); return fetchImpl(url, opts); }};
  const fn = new Function('window', 'document', 'fetch', 'setTimeout', 'clearTimeout', 'Response', 'ReadableStream', 'TransformStream', 'AbortController', 'Intl', 'Date', {json.dumps(script)});
  const origSetTimeout = globalThis.setTimeout;
  const fastTimeout = (cb, ms) => origSetTimeout(cb, Math.min(ms, 20));
  fn(window, document, fetch, fastTimeout, globalThis.clearTimeout, Response, ReadableStream, TransformStream, AbortController, Intl, Date);
  return {{ nodes, calls, getRtc: () => ({{ rtcConstructed, rtcClosed }}) }};
}}

(async () => {{
  // 1. Non-en/ru page without #vc-deep-i18n initializes cleanly with zero requests.
  const noDeep = createEnv(async () => {{ throw new Error('unexpected'); }}, () => Promise.resolve(), false);
  assert.equal(noDeep.calls.length, 0);
  assert.equal(noDeep.getRtc().rtcConstructed, 0);

  // 2. Normal flow: retry once on {{"error":...}}, mismatch DNS + WebRTC leak + mask/reveal toggles.
  let pollCount = 0;
  const env1 = createEnv(async (url, opts) => {{
    assert.equal(opts.cache, 'no-store');
    assert.equal(opts.credentials, 'omit');
    assert.equal(opts.redirect, 'error');
    if (url === 'https://bash.ws/id') return new Response('0123456789abcdef\\n');
    if (url.endsWith('.0123456789abcdef.bash.ws/')) {{
      assert.equal(opts.mode, 'no-cors');
      throw new TypeError('cert mismatch');
    }}
    if (url === 'https://bash.ws/dnsleak/test/0123456789abcdef?json') {{
      pollCount += 1;
      if (pollCount === 1) return new Response(JSON.stringify({{ error: 'No DNS servers found' }}));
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
    queueMicrotask(() => {{
      peer.onicecandidate({{ candidate: {{ address: '203.0.113.55', candidate: 'candidate:1 1 udp 1 203.0.113.55 50000 typ srflx' }} }});
      peer.onicecandidate({{ candidate: null }});
    }});
    return Promise.resolve();
  }});

  // Zero network or WebRTC before button press.
  assert.equal(env1.calls.length, 0);
  assert.equal(env1.getRtc().rtcConstructed, 0);

  await env1.nodes['#vc-deep-start'].listeners.click();
  assert.equal(pollCount, 2, 'should retry once when bash.ws returns error object');
  const probeCalls = env1.calls.filter(c => c.url.endsWith('.0123456789abcdef.bash.ws/'));
  assert.equal(probeCalls.length, 6);
  assert.equal(env1.nodes['#vc-deep-results'].hidden, false);
  assert.equal(env1.nodes['#vc-dns-verdict'].textContent, 'DNS servers are in another country');
  assert.equal(env1.nodes['#vc-dns-advice'].hidden, false);
  assert.equal(env1.nodes['#vc-dns-list'].children.length, 1);
  // Masked by default
  assert.equal(env1.nodes['#vc-dns-list'].children[0].children[1].textContent, '203.0.•••.•••');
  env1.nodes['#vc-dns-toggle'].listeners.click();
  assert.equal(env1.nodes['#vc-dns-list'].children[0].children[1].textContent, '203.0.113.11');
  // WebRTC leak masked by default
  assert.equal(env1.nodes['#vc-deep-rtc-verdict'].textContent, 'WebRTC showed another public address');
  assert.equal(env1.nodes['#vc-deep-rtc-ip'].textContent, '203.0.•••.•••');
  assert.equal(env1.nodes['#vc-deep-rtc-action'].hidden, false);
  env1.nodes['#vc-deep-rtc-toggle'].listeners.click();
  assert.equal(env1.nodes['#vc-deep-rtc-ip'].textContent, '203.0.113.55');
  assert.equal(env1.getRtc().rtcClosed, 1);

  // 3. Oversized bash.ws JSON (> 64 KiB) cancels stream immediately; WebRTC still renders.
  let cancelled = false;
  let reads = 0;
  const env2 = createEnv(async url => {{
    if (url === 'https://bash.ws/id') return new Response('abcdef0123456789');
    if (url.endsWith('.abcdef0123456789.bash.ws/')) return new Response('');
    if (url === 'https://bash.ws/dnsleak/test/abcdef0123456789?json') {{
      return new Response(new ReadableStream({{
        pull(controller) {{
          if (++reads > 6) controller.close();
          else controller.enqueue(new Uint8Array(20000));
        }},
        cancel() {{ cancelled = true; }},
      }}));
    }}
    if (url === 'https://www.cloudflare.com/cdn-cgi/trace') return new Response('ip=198.51.100.77\\nloc=DE\\n');
    throw new Error('unexpected url: ' + url);
  }}, peer => {{
    queueMicrotask(() => peer.onicecandidate({{ candidate: null }}));
    return Promise.resolve();
  }});

  await env2.nodes['#vc-deep-start'].listeners.click();
  assert.equal(cancelled, true, 'oversize bash.ws stream must be cancelled');
  assert.equal(env2.nodes['#vc-dns-verdict'].textContent, 'bash.ws returned an unexpected answer. Try again.');
  assert.equal(env2.nodes['#vc-deep-rtc-verdict'].textContent, 'No public address appeared via WebRTC');
  assert.equal(env2.nodes['#vc-deep-status'].classList.contains('is-ok'), false);

  // 4. Cloudflare fails + bash.ws succeeds: exit IP/country comes from bash.ws; HTTP 503 check next.
  const env3 = createEnv(async url => {{
    if (url === 'https://bash.ws/id') return new Response('1111222233334444');
    if (url.endsWith('.1111222233334444.bash.ws/')) return new Response('');
    if (url === 'https://bash.ws/dnsleak/test/1111222233334444?json') {{
      return new Response(JSON.stringify([
        {{ ip: '198.51.100.20', country: 'nl', org: 'VPN Exit', type: 'ip' }},
        {{ ip: '198.51.100.21', country: 'nl', org: 'VPN DNS', type: 'dns' }},
      ]));
    }}
    throw new TypeError('cf unreachable');
  }}, peer => {{
    queueMicrotask(() => {{
      peer.onicecandidate({{ candidate: {{ address: '198.51.100.20', candidate: 'candidate:1 1 udp 1 198.51.100.20 50000 typ srflx' }} }});
      peer.onicecandidate({{ candidate: null }});
    }});
    return Promise.resolve();
  }});

  await env3.nodes['#vc-deep-start'].listeners.click();
  assert.equal(env3.nodes['#vc-dns-verdict'].textContent, 'DNS servers match the country sites see');
  assert.equal(env3.nodes['#vc-deep-rtc-verdict'].textContent, 'WebRTC showed only the address sites already see');
  assert.equal(env3.nodes['#vc-dns-advice'].hidden, true);
  assert.equal(env3.nodes['#vc-deep-rtc-action'].hidden, true);

  // 5. HTTP 503 from bash.ws and hanging WebRTC closes peer cleanly.
  const env4 = createEnv(async url => {{
    if (url === 'https://bash.ws/id') return new Response('refused', {{ status: 503 }});
    throw new TypeError('cf unreachable');
  }}, () => new Promise(() => {{}}));

  await env4.nodes['#vc-deep-start'].listeners.click();
  assert.match(env4.nodes['#vc-dns-verdict'].textContent, /503/);
  assert.equal(env4.nodes['#vc-deep-rtc-verdict'].textContent, 'WebRTC is disabled or unavailable');
  assert.equal(env4.getRtc().rtcClosed, 1);
  assert.equal(env4.nodes['#vc-deep-status'].classList.contains('is-error'), true);
}})().catch(err => {{ console.error(err); process.exit(1); }});
"""
        web.node_ok(node_test)


if __name__ == '__main__':
    unittest.main()
