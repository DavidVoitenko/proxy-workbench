"""Offline browser redirect-review backend, 127.0.0.1 HTTP handler, labels and UI tests."""
from __future__ import annotations

import builtins
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import threading
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench import redirect_report as rr
from tests.offline_guard import offline_network
from tests.test_redirect_report import SECRETS, SITE, entry, har
from tests.web_support import node_ok


ROOT = Path(__file__).resolve().parents[1]
UI_SCRIPT = ROOT / 'proxy_workbench' / 'ui' / 'redirect-review.js'
LABELS_JSON = ROOT / 'tests' / 'redirect-review-labels.json'


def _har_text(*entries, version='1.2'):
    return json.dumps(har(*entries, version=version))


class RedirectReviewBackendTests(unittest.TestCase):
    def setUp(self):
        self.attempts = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, self.attempts, [])

    def test_desktop_two_regions_diff_order_codes_and_privacy(self):
        de = _har_text(
            entry(f'{SITE}/private-path?token=fixture-secret', 302, location='/de/'),
            entry(f'{SITE}/de/', 200),
        )
        fr = _har_text(
            entry(f'{SITE}/private-path?token=fixture-secret', 301, location='https://fr.own-site.invalid/x'),
            entry('https://fr.own-site.invalid/x', 302, location='/y'),
            entry('https://fr.own-site.invalid/y', 200),
        )
        report = rr.desktop({
            'domains': ['Own-Site.Invalid.', 'own-site.invalid'],
            'regions': [{'label': 'de', 'har': de}, {'label': 'fr', 'har': fr}],
            'max_steps': 10,
        })
        self.assertEqual(report['kind'], 'redirect_compare')
        self.assertFalse(report['host_names_shown'])
        self.assertEqual(report['allowed_domains'], 1)
        self.assertEqual(report['baseline'], 'de')
        [start] = report['starts']
        self.assertEqual((start['id'], start['method'], start['result']), ('s1', 'GET', 'different'))
        self.assertEqual(start['regions']['de']['signature'], '302>200')
        self.assertEqual(start['regions']['fr']['signature'], '301>302>200')
        self.assertEqual(start['regions']['de']['final_host'], {'id': 'h1', 'relation': 'start_host'})
        self.assertEqual(start['regions']['fr']['final_host'], {'id': 'h2', 'relation': 'allowed_other'})
        self.assertNotIn('name', start['regions']['de']['final_host'])
        self.assertNotIn('name', start['regions']['fr']['final_host'])
        self.assertEqual(start['step_diff'], [
            {'step': 1, 'regions': {'de': 302, 'fr': 301}, 'same': False},
            {'step': 2, 'regions': {'de': None, 'fr': 302}, 'same': False},
            {'step': 'final', 'regions': {'de': 200, 'fr': 200}, 'same': True},
        ])
        serialized = json.dumps(report)
        for secret in SECRETS:
            self.assertNotIn(secret, serialized.lower())

    def test_desktop_twelve_regions_baseline_and_problems(self):
        regions = []
        for idx in range(12):
            label = f'reg-{idx + 1}'
            if idx == 0:
                doc = _har_text(
                    entry(f'{SITE}/a', 302, location='/b'),
                    entry(f'{SITE}/b', 200),
                    entry(f'{SITE}/loop', 302, location='/loop'),
                    entry(f'{SITE}/downgrade', 301, location='http://shop.own-site.invalid/ok'),
                    entry('http://shop.own-site.invalid/ok', 200),
                )
            elif idx == 11:
                doc = _har_text(
                    entry(f'{SITE}/a', 200),
                    entry(f'{SITE}/loop', 302, location='/missing-next'),
                    entry(f'{SITE}/downgrade', 307, method='POST', location='/form2'),
                    entry(f'{SITE}/form2', 502, method='GET'),
                )
            else:
                doc = _har_text(
                    entry(f'{SITE}/a', 302, location=f'/r/{idx}'),
                    entry(f'{SITE}/r/{idx}', 200),
                )
            regions.append({'label': label, 'har': doc})

        report = rr.desktop({
            'domains': ['own-site.invalid', 'cdn.example.invalid'],
            'regions': regions,
            'baseline': 'reg-12',
            'max_steps': 5,
        })
        self.assertEqual(report['totals']['regions'], 12)
        self.assertEqual(report['baseline'], 'reg-12')
        self.assertEqual(report['max_steps'], 5)
        self.assertEqual(report['allowed_domains'], 2)
        by_id = {row['id']: row for row in report['starts']}
        self.assertEqual(by_id['s1']['regions']['reg-12']['steps'], 0)
        self.assertEqual(by_id['s2']['regions']['reg-1']['break'], 'loop')
        self.assertEqual(by_id['s2']['regions']['reg-12']['break'], 'target_not_observed')
        self.assertEqual(by_id['s3']['regions']['reg-1']['issues'], ['https_downgrade'])
        self.assertEqual(by_id['s3']['regions']['reg-12']['status'], 'not_recorded')
        self.assertEqual(by_id['s4']['method'], 'POST')
        self.assertEqual(by_id['s4']['regions']['reg-12']['issues'], ['method_not_preserved', 'final_error_status'])

    def test_desktop_never_touches_filesystem(self):
        de = _har_text(entry(f'{SITE}/a', 301, location='/b'), entry(f'{SITE}/b', 200))
        fr = _har_text(entry(f'{SITE}/a', 302, location='/b'), entry(f'{SITE}/b', 200))
        payload = {'domains': ['own-site.invalid'], 'regions': [{'label': 'de', 'har': de}, {'label': 'fr', 'har': fr}]}

        def deny(*_args, **_kwargs):
            raise AssertionError('filesystem access is forbidden in desktop()')

        with (
            patch.object(builtins, 'open', deny),
            patch.object(os, 'open', deny),
            patch.object(tempfile, 'mkstemp', deny),
            patch.object(tempfile, 'TemporaryFile', deny),
        ):
            report = rr.desktop(payload)
        self.assertEqual(report['totals']['starts'], 1)

    def test_desktop_rejects_invalid_inputs_with_fixed_codes_and_no_leaks(self):
        de = _har_text(entry(f'{SITE}/a', 301, location='/b'), entry(f'{SITE}/b', 200))
        fr = _har_text(entry(f'{SITE}/a', 302, location='/b'), entry(f'{SITE}/b', 200))
        temp_dir = Path(self.enterContext(tempfile.TemporaryDirectory()))
        secret_file = temp_dir / 'secret.har'
        secret_file.write_text(de, encoding='utf-8')

        base = {'domains': ['own-site.invalid'], 'regions': [{'label': 'de', 'har': de}, {'label': 'fr', 'har': fr}]}

        cases = [
            ('invalid_request', 'not-a-dict'),
            ('invalid_request', {**base, 'show_hosts': True}),
            ('invalid_request', {**base, 'path': str(secret_file)}),
            ('invalid_request', {**base, 'output': str(temp_dir / 'out.json')}),
            ('invalid_request', {'domains': ['own-site.invalid'], 'regions': [{'label': 'de', 'path': str(secret_file)}, {'label': 'fr', 'har': fr}]}),
            ('invalid_request', {'domains': ['own-site.invalid'], 'regions': [{'label': 'de', 'har': de, 'filename': 'secret.har'}, {'label': 'fr', 'har': fr}]}),
            ('invalid_domain', {**base, 'domains': []}),
            ('invalid_domain', {**base, 'domains': ['https://own-site.invalid']}),
            ('invalid_domain', {**base, 'domains': ['192.0.2.1']}),
            ('invalid_domain', {**base, 'domains': [f'd{i}.own-site.invalid' for i in range(17)]}),
            ('invalid_region_count', {**base, 'regions': [{'label': 'de', 'har': de}]}),
            ('invalid_region_count', {**base, 'regions': [{'label': f'r{i}', 'har': _har_text(entry(f'{SITE}/{i}', 200))} for i in range(13)]}),
            ('invalid_region_label', {**base, 'regions': [{'label': 'bad label!', 'har': de}, {'label': 'fr', 'har': fr}]}),
            ('duplicate_region_label', {**base, 'regions': [{'label': 'de', 'har': de}, {'label': 'DE', 'har': fr}]}),
            ('duplicate_har_content', {**base, 'regions': [{'label': 'de', 'har': de}, {'label': 'fr', 'har': de}]}),
            ('invalid_baseline', {**base, 'baseline': 'unknown-region'}),
            ('invalid_baseline', {**base, 'baseline': ''}),
            ('invalid_max_steps', {**base, 'max_steps': 0}),
            ('invalid_max_steps', {**base, 'max_steps': 51}),
            ('invalid_max_steps', {**base, 'max_steps': True}),
            ('invalid_har', {**base, 'regions': [{'label': 'de', 'har': str(secret_file)}, {'label': 'fr', 'har': fr}]}),
            ('invalid_har', {**base, 'regions': [{'label': 'de', 'har': '   '}, {'label': 'fr', 'har': fr}]}),
            ('invalid_har', {**base, 'regions': [{'label': 'de', 'har': '{"log": NaN}'}, {'label': 'fr', 'har': fr}]}),
            ('invalid_har', {**base, 'regions': [{'label': 'de', 'har': json.dumps(har(version='0.9'))}, {'label': 'fr', 'har': fr}]}),
            ('invalid_har', {**base, 'regions': [{'label': 'de', 'har': '[]'}, {'label': 'fr', 'har': fr}]}),
            ('invalid_har', {**base, 'regions': [{'label': 'de', 'har': 123}, {'label': 'fr', 'har': fr}]}),
        ]

        for expected, payload in cases:
            with self.subTest(expected=expected, payload=type(payload).__name__):
                with self.assertRaises(ValueError) as ctx:
                    rr.desktop(payload)
                self.assertIs(type(ctx.exception), ValueError)
                code = str(ctx.exception)
                self.assertEqual(code, expected)
                self.assertIn(code, rr.DESKTOP_ERRORS)
                self.assertNotIn(str(temp_dir), code)
                for secret in SECRETS:
                    self.assertNotIn(secret, code.lower())

        # Deep nesting -> invalid_har
        deep = '[' * 1500 + ']' * 1500
        with self.assertRaises(ValueError) as ctx:
            rr.desktop({**base, 'regions': [{'label': 'de', 'har': deep}, {'label': 'fr', 'har': fr}]})
        self.assertEqual(str(ctx.exception), 'invalid_har')

        # Size limits (single HAR and total) -> har_too_large
        with patch.object(rr, 'DESKTOP_MAX_HAR_BYTES', 200):
            with self.assertRaises(ValueError) as ctx:
                rr.desktop(base)
            self.assertEqual(str(ctx.exception), 'har_too_large')
        with patch.object(rr, 'DESKTOP_MAX_TOTAL_BYTES', len(de.encode('utf-8')) + 5):
            with self.assertRaises(ValueError) as ctx:
                rr.desktop(base)
            self.assertEqual(str(ctx.exception), 'har_too_large')

        # Entry count limits (single HAR and total) -> har_too_large
        with patch.object(rr, 'DESKTOP_MAX_ENTRIES', 1):
            with self.assertRaises(ValueError) as ctx:
                rr.desktop(base)
            self.assertEqual(str(ctx.exception), 'har_too_large')
        with patch.object(rr, 'DESKTOP_MAX_TOTAL_ENTRIES', 3):
            with self.assertRaises(ValueError) as ctx:
                rr.desktop(base)
            self.assertEqual(str(ctx.exception), 'har_too_large')

        # Too many starts -> too_many_starts
        many_de = _har_text(
            entry(f'{SITE}/1', 301, location='/a'), entry(f'{SITE}/a', 200),
            entry(f'{SITE}/2', 301, location='/b'), entry(f'{SITE}/b', 200),
        )
        many_fr = _har_text(
            entry(f'{SITE}/3', 301, location='/c'), entry(f'{SITE}/c', 200),
        )
        with patch.object(rr, 'DESKTOP_MAX_STARTS', 2):
            with self.assertRaises(ValueError) as ctx:
                rr.desktop({
                    'domains': ['own-site.invalid'],
                    'regions': [{'label': 'de', 'har': many_de}, {'label': 'fr', 'har': many_fr}],
                })
            self.assertEqual(str(ctx.exception), 'too_many_starts')


class RedirectReviewLocalServerTests(unittest.TestCase):
    def setUp(self):
        self.attempts = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, self.attempts, [])

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *_args):
                pass

            def _send_json(self, status, data):
                body = json.dumps(data, ensure_ascii=False).encode('utf-8')
                self.send_response(status)
                self.send_header('Content-Type', 'application/json')
                self.send_header('Content-Length', str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def do_POST(self):
                if self.path != '/api/redirect-review':
                    return self._send_json(404, {'error': 'Not found.', 'code': 'not_found'})

                def unique_object(pairs):
                    obj = dict(pairs)
                    if len(obj) != len(pairs):
                        raise ValueError('invalid_request')
                    return obj

                try:
                    length = int(self.headers.get('Content-Length', '0'))
                    if length <= 0 or length > 32 * 1024 * 1024:
                        return self._send_json(413, {'error': 'Request too large.', 'code': 'too_large'})
                    payload = json.loads(self.rfile.read(length), object_pairs_hook=unique_object)
                    result = rr.desktop(payload)
                except ValueError as exc:
                    code = str(exc) if str(exc) in rr.DESKTOP_ERRORS else 'invalid_request'
                    return self._send_json(400, {'error': 'Invalid redirect review request.', 'code': code})
                return self._send_json(200, result)

        self.server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.addCleanup(self._stop_server)
        self.base_url = f'http://127.0.0.1:{self.server.server_address[1]}'

    def _stop_server(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=5)

    def test_loopback_post_succeeds_and_returns_fixed_errors(self):
        de = _har_text(entry(f'{SITE}/private-path?token=fixture-secret', 302, location='/de/'), entry(f'{SITE}/de/', 200))
        fr = _har_text(entry(f'{SITE}/private-path?token=fixture-secret', 301, location='/fr/'), entry(f'{SITE}/fr/', 200))
        with httpx.Client(trust_env=False) as client:
            ok = client.post(
                f'{self.base_url}/api/redirect-review',
                json={'domains': ['own-site.invalid'], 'regions': [{'label': 'de', 'har': de}, {'label': 'fr', 'har': fr}]},
            )
            self.assertEqual(ok.status_code, 200)
            body = ok.json()
            self.assertEqual(body['totals']['different'], 1)
            self.assertFalse(body['host_names_shown'])
            for secret in SECRETS:
                self.assertNotIn(secret, ok.text.lower())

            dup_keys = client.post(
                f'{self.base_url}/api/redirect-review',
                content=b'{"domains":["own-site.invalid"],"domains":["own-site.invalid"],"regions":[]}',
                headers={'Content-Type': 'application/json'},
            )
            self.assertEqual(dup_keys.status_code, 400)
            self.assertEqual(dup_keys.json()['code'], 'invalid_request')

            bad_har = client.post(
                f'{self.base_url}/api/redirect-review',
                json={'domains': ['own-site.invalid'], 'regions': [{'label': 'de', 'har': '/tmp/secret.har'}, {'label': 'fr', 'har': fr}]},
            )
            self.assertEqual(bad_har.status_code, 400)
            self.assertEqual(bad_har.json()['code'], 'invalid_har')
            self.assertNotIn('/tmp/secret.har', bad_har.text)


class RedirectReviewLabelsAndUiTests(unittest.TestCase):
    def test_labels_dictionary_parity_and_complete_ui_coverage(self):
        data = json.loads(LABELS_JSON.read_text(encoding='utf-8'))
        self.assertEqual(set(data), {'en', 'ru'})
        en_keys = set(data['en'])
        ru_keys = set(data['ru'])
        self.assertEqual(en_keys, ru_keys)
        self.assertTrue(all(k.startswith('workspace.redirectReview.') for k in en_keys))
        placeholders = re.compile(r'\{(\w+)\}')
        for key in en_keys:
            en_val = data['en'][key]
            ru_val = data['ru'][key]
            self.assertIsInstance(en_val, str)
            self.assertIsInstance(ru_val, str)
            self.assertTrue(en_val.strip(), key)
            self.assertTrue(ru_val.strip(), key)
            self.assertEqual(set(placeholders.findall(en_val)), set(placeholders.findall(ru_val)), key)

        script = UI_SCRIPT.read_text(encoding='utf-8')
        referenced = {key for key in re.findall(r"label\('([A-Za-z0-9_]+)'", script) if not key.endswith('_')}
        referenced.update(f'result_{k}' for k in ('same', 'different', 'incomplete', 'ambiguous'))
        referenced.update(f'outcome_{k}' for k in rr.OUTCOMES)
        referenced.update(f'issue_{k}' for k in rr.ISSUES)
        referenced.update(f'field_{k}' for k in (
            'steps', 'hop_status', 'hop_route', 'outcome', 'final_status', 'final_host', 'final_resource', 'issues'
        ))
        referenced.update(f'loc_{k}' for k in ('relative', 'scheme_relative', 'absolute'))
        referenced.update(f'host_{k}' for k in ('same', 'start_host', 'allowed_other', 'outside'))
        referenced.update(f'scheme_{k}' for k in ('same', 'upgrade', 'downgrade'))
        referenced.update(f'error_{k}' for k in (*rr.DESKTOP_ERRORS, 'failed'))
        referenced.update({'filterAll', 'filterProblems', 'filterDifferent', 'filterBroken',
                           'filterIssues', 'filterIncomplete', 'filterAmbiguous', 'filterSame',
                           'verdictClean', 'verdictProblems', 'matchYes', 'matchNo', 'noInScope', 'noStarts'})
        expected_full = {f'workspace.redirectReview.{k}' for k in referenced}
        self.assertEqual(en_keys, expected_full)

    @unittest.skipUnless(shutil.which('node'), 'node is required')
    def test_ui_script_passes_node_syntax_check(self):
        result = subprocess.run(['node', '--check', str(UI_SCRIPT)], capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode, 0, result.stderr)

    @unittest.skipUnless(shutil.which('node'), 'node is required')
    def test_ui_behavior_compare_download_errors_and_tab_reset(self):
        labels_literal = json.dumps(json.loads(LABELS_JSON.read_text(encoding='utf-8')))
        sample_report = rr.desktop({
            'domains': ['own-site.invalid'],
            'regions': [
                {'label': 'de', 'har': _har_text(
                    entry(f'{SITE}/private-path?token=fixture-secret', 302, location='/de/'),
                    entry(f'{SITE}/de/', 200),
                )},
                {'label': 'fr', 'har': _har_text(
                    entry(f'{SITE}/private-path?token=fixture-secret', 301, location='http://fr.own-site.invalid/x'),
                    entry('http://fr.own-site.invalid/x', 0),
                )},
            ],
        })
        report_literal = json.dumps(sample_report)

        harness = f"""
const assert = require('node:assert/strict');
const labels = {labels_literal};
const expectedReport = {report_literal};
let lang = 'en';
let currentTab = 'sources';
const apiCalls = [];
const apiQueue = [];
const downloads = [];
const api = (path, body) => {{
  apiCalls.push([path, body]);
  return apiQueue.shift()();
}};
const fmt = String;
const uiLabel = (key, values={{}}) => {{
  let text = (labels[lang] || labels.en)['workspace.' + key];
  assert.ok(text, 'Missing label: ' + key);
  return text.replace(/\\{{(\\w+)\\}}/g, (_, name) => name in values ? String(values[name]) : _);
}};
const saveAsFallback = async (blob, name) => {{
  const text = blob._parts.join('');
  downloads.push({{name, text, type: blob.type}});
}};
class Blob {{
  constructor(parts, opts={{}}) {{ this._parts = parts; this.type = opts.type || ''; }}
}}
class Element {{
  constructor(tag) {{
    this.tag = tag;
    this.children = [];
    this.events = {{}};
    this.attributes = {{}};
    this.parentNode = null;
    this.value = '';
    this.files = [];
    this.disabled = false;
    this.className = '';
    this.id = '';
  }}
  append(...items) {{
    for (const item of items) {{
      if (item instanceof Element) item.parentNode = this;
      this.children.push(item);
    }}
    if (this.tag === 'select' && this.children.length && !this.value) {{
      this.value = this.children[0].value || '';
    }}
  }}
  replaceChildren(...items) {{
    this.children = [];
    this.append(...items);
  }}
  remove() {{
    if (!this.parentNode) return;
    this.parentNode.children = this.parentNode.children.filter(c => c !== this);
    this.parentNode = null;
  }}
  set textContent(v) {{ this.replaceChildren(String(v)); }}
  get textContent() {{ return this.children.map(c => c instanceof Element ? c.textContent : c).join(''); }}
  addEventListener(name, fn) {{ (this.events[name] ||= []).push(fn); }}
  dispatch(name) {{
    const list = this.events[name] || [];
    return Promise.all(list.map(fn => fn({{target: this}})));
  }}
  setAttribute(k, v) {{ this.attributes[k] = v; }}
  getAttribute(k) {{ return this.attributes[k]; }}
  closest(selector) {{
    if (selector === '[id^="page-"]') {{
      let cur = this;
      while (cur) {{
        if (typeof cur.id === 'string' && cur.id.startsWith('page-')) return cur;
        cur = cur.parentNode;
      }}
    }}
    return null;
  }}
  tree() {{ return [this, ...this.children.flatMap(c => c instanceof Element ? c.tree() : [])]; }}
  all(tag) {{ return this.tree().filter(c => c !== this && c.tag === tag); }}
  click() {{ if (!this.disabled) return this.dispatch('click'); }}
}}
const page = new Element('section');
page.id = 'page-sources';
const root = new Element('section');
root.id = 'redirect-review';
page.append(root);
const document = new Element('document');
const window = new Element('window');
document.getElementById = id => id === 'redirect-review' ? root : null;
document.createElement = tag => new Element(tag);
function makeFile(text, name='private-filename.har') {{
  const buf = Buffer.from(text, 'utf-8');
  return {{
    name,
    size: buf.byteLength,
    arrayBuffer: async () => buf,
  }};
}}
"""
        checks = """
(async () => {
  const inputs = () => root.all('input');
  const buttons = () => root.all('button');
  const btn = text => buttons().find(b => b.textContent === text);

  // Starts with 2 region rows and cannot remove below 2.
  assert.equal(root.all('input').filter(i => i.type === 'file').length, 2);
  assert.equal(buttons().filter(b => b.textContent === 'Remove').every(b => b.disabled), true);

  // Add up to 12 regions, then addRegion disables; remove back to 2.
  for (let i = 2; i < 12; i++) await btn('Add region').click();
  assert.equal(root.all('input').filter(i => i.type === 'file').length, 12);
  assert.equal(btn('Add region').disabled, true);
  for (let i = 12; i > 2; i--) await btn('Remove').click();
  assert.equal(root.all('input').filter(i => i.type === 'file').length, 2);

  // Client-side validation rejects empty domain without calling api().
  await btn('Compare redirects').click();
  assert.equal(apiCalls.length, 0);
  assert.match(root.textContent, /1–16 valid bare domain names/);

  // Populate inputs + synthetic HAR files; ensure private file names are not sent.
  const textInputs = inputs().filter(i => i.type === 'text');
  const fileInputs = inputs().filter(i => i.type === 'file');
  textInputs[0].value = 'own-site.invalid';
  textInputs[1].value = 'de';
  await textInputs[1].dispatch('input');
  textInputs[2].value = 'fr';
  await textInputs[2].dispatch('input');
  fileInputs[0].files = [makeFile('{"log":{"version":"1.2","entries":[]}}', 'secret-de-path.har')];
  fileInputs[1].files = [makeFile('{"log":{"version":"1.2","entries":[]}}', 'secret-fr-path.har')];

  apiQueue.push(async () => expectedReport);
  await btn('Compare redirects').click();

  assert.equal(apiCalls.length, 1);
  assert.equal(apiCalls[0][0], '/api/redirect-review');
  assert.deepEqual(Object.keys(apiCalls[0][1]).sort(), ['domains', 'max_steps', 'regions']);
  assert.deepEqual(apiCalls[0][1].regions.map(r => Object.keys(r).sort()), [['har', 'label'], ['har', 'label']]);
  assert.ok(!JSON.stringify(apiCalls[0][1]).includes('secret-de-path.har'));
  assert.ok(!JSON.stringify(apiCalls[0][1]).includes('secret-fr-path.har'));

  // Summary, region counts, step codes and break/issue details are rendered.
  assert.match(root.textContent, /302>200/);
  assert.match(root.textContent, /301>no_response/);
  assert.match(root.textContent, /HTTPS downgrade/);
  assert.match(root.textContent, /No response/);

  // Filter to "Same" -> empty filtered state, then back to "All starts".
  const filterSelect = root.all('select')[1];
  filterSelect.value = 'same';
  await filterSelect.dispatch('change');
  assert.match(root.textContent, /No starts match the selected filter/);
  filterSelect.value = 'all';
  await filterSelect.dispatch('change');
  assert.match(root.textContent, /302>200/);

  // Private JSON download invokes saveAsFallback cleanly without secrets.
  await btn('Download private JSON').click();
  assert.equal(downloads.length, 1);
  assert.equal(downloads[0].name, 'redirect-review.json');
  assert.equal(downloads[0].type, 'application/json');
  assert.ok(!downloads[0].text.includes('private-path'));

  // Server fixed error code maps to localized message and leaks nothing raw.
  apiQueue.push(async () => {{ const err = new Error('raw-hidden-text'); err.code = 'duplicate_har_content'; throw err; }});
  await btn('Compare redirects').click();
  assert.match(root.textContent, /identical recorded HAR entries/);
  assert.ok(!root.textContent.includes('raw-hidden-text'));

  // Tab switch away from host tab clears inputs, files and results.
  currentTab = 'help';
  await document.dispatch('pwb:tab');
  assert.ok(!root.textContent.includes('302>200'));
  assert.equal(root.all('input').filter(i => i.type === 'text')[0].value, '');
  assert.equal(root.all('input').filter(i => i.type === 'file')[0].files.length, 0);

  // Language switch to Russian updates UI labels.
  lang = 'ru';
  await document.dispatch('pwb:language');
  assert.match(root.textContent, /Сравнение редиректов по регионам/);
  await window.dispatch('pagehide');
})().catch(err => {{ console.error(err); process.exitCode = 1; }});
"""
        node_ok(harness + UI_SCRIPT.read_text(encoding='utf-8') + checks)


if __name__ == '__main__':
    unittest.main()
