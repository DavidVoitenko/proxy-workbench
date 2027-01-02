"""The operator map page (docs/pages/networks*.html): parity, safety, empty state, and JS filtering."""
import json
from pathlib import Path
import re
import unittest

from proxy_workbench.unblock.diagnosis import field_report
from proxy_workbench.workspace.yaml import loads_own_texts, loads_yaml
from tests.support import web_support as web


ROOT = Path(__file__).resolve().parents[2]
DOCS = ROOT / 'docs'
OUTSIDE = re.compile(r'''(?:src|srcset|action)=["']\s*(?:https?:)?//|@import|url\((?!#|%23)|'''
                     r'''<link[^>]+rel=["'](?:stylesheet|preload|preconnect)[^>]+href=["']\s*(?:https?:)?//''', re.I)


def load(path):
    return loads_own_texts(path.read_bytes())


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


class NetworksPageTests(unittest.TestCase):
    def test_pages_data_parity_and_safety(self):
        data = load(DOCS / '_data' / 'networks.yml')
        self.assertEqual(set(data), {'en', 'ru'})
        self.assertEqual(shape(data['en']), shape(data['ru']))

        expected_ops = {k for k in field_report.OPERATORS if not k.endswith('-other')}
        for code, own in data.items():
            with self.subTest(lang=code):
                self.assertIn('Proxy Workbench', own['title'])
                self.assertLessEqual(len(own['title']), 85)
                self.assertTrue(20 <= len(own['description']) <= 175, len(own['description']))
                for trail, val in texts(own):
                    self.assertTrue(isinstance(val, str) and val.strip(), trail)
                    if trail != 'operators.kg-o':   # The operator is really called so.
                        self.assertNotIn('!', val, trail)
                    self.assertNotIn('—', val, trail)
                self.assertEqual(set(own['countries']), set(field_report.COUNTRIES))
                self.assertEqual(set(own['operators']), expected_ops)
                self.assertEqual(set(own['regions']), set(field_report.REGIONS))
                self.assertEqual(set(own['methods']), set(field_report.METHODS))
        for op_id, name in data['ru']['operators'].items():
            self.assertNotIn('(formerly ', name, op_id)

        for name, expected_lang in (('networks.html', 'en'), ('networks.ru.html', 'ru')):
            fields = front_matter(DOCS / 'pages' / name)
            self.assertEqual((fields['layout'], fields['lang'], fields['key']), ('networks', expected_lang, 'networks'))
            self.assertEqual(fields['scripts'], ['networks.js'])

        layout = (DOCS / '_layouts' / 'networks.html').read_text(encoding='utf-8')
        self.assertNotRegex(layout, OUTSIDE)
        for marker in ('networks.json', 'issues/new?template=where-it-works.yml', '<noscript>', 'networks-i18n',
                       'id="net-empty"', 'id="net-table-wrap"', 'id="net-rows"'):
            self.assertIn(marker, layout, marker)

        css = (DOCS / 'networks.css').read_text(encoding='utf-8')
        self.assertNotRegex(css, OUTSIDE)

        script = (DOCS / 'networks.js').read_text(encoding='utf-8')
        self.assertNotIn('innerHTML', script)
        self.assertIn('TransformStream', script)

        doc = json.loads((DOCS / 'networks.json').read_text(encoding='utf-8'))
        self.assertEqual(doc, {
            'schema': 1,
            'updated': None,
            'minimum': 5,
            'few': 20,
            'window_weeks': 8,
            'rows': [],
        })

    def test_the_table_of_the_laboratory_has_a_word_for_everything(self):
        table = json.loads((DOCS / '_data/closed_networks.json').read_text(encoding='utf-8'))
        include = (DOCS / '_includes/closed-networks.html').read_text(encoding='utf-8')
        self.assertIn('{% include closed-networks.html %}', (DOCS / '_layouts/networks.html').read_text(encoding='utf-8'))
        order = re.search(r'assign order = "([^"]+)"', include)[1].split(',')
        cases = re.search(r'assign cases = "([^"]+)"', include)[1].split(',')
        self.assertEqual(set(order), set(table['presses']))
        self.assertRegex(table['date'], r'^\d{4}-\d\d-\d\d$')
        for code, own in load(DOCS / '_data' / 'networks.yml').items():
            lab = own['lab']
            self.assertEqual(set(lab['networks']), set(order), code)
            self.assertEqual(set(lab['cases']), set(cases), code)
            kinds = {label.partition(' ')[0] for label in table['kinds']['open']}
            self.assertLessEqual(kinds, set(lab['kinds']), code)
            self.assertTrue('not in a real network' in lab['note'] or 'не в настоящей сети' in lab['note'])
        for name in order:                      # A press that has never been made would look like a closed network.
            for app in ('computer-with-core', 'phone'):
                self.assertLessEqual(set(cases), set(table['presses'][name][app]), (name, app))
        self.assertIn('all.opens != "no" and', include)
        self.assertNotIn('all.opens == "yes" and', include)

    def test_networks_js_empty_state(self):
        data = load(DOCS / '_data' / 'networks.yml')['en']
        script = (DOCS / 'networks.js').read_text(encoding='utf-8')
        web.node_ok(f"""
const assert = require('node:assert/strict');
const i18n = {json.dumps(data)};
const nodes = {{}};
const makeEl = (tag, id = '') => ({{
  tag, id, value: '', textContent: '', hidden: true, dataset: {{}}, children: [],
  attrs: {{}}, classList: {{ _s: new Set(), add(c) {{ this._s.add(c); }}, remove(c) {{ this._s.delete(c); }} }},
  setAttribute(k, v) {{ this.attrs[k] = String(v); }},
  append(...items) {{ this.children.push(...items); }},
  replaceChildren(...items) {{ this.children = [...items]; }},
  addEventListener() {{}},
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
const fetch = async () => new Response(JSON.stringify({{
  schema: 1, updated: null, minimum: 5, few: 20, window_weeks: 8, rows: []
}}));
""" + script + """
setTimeout(() => {
  assert.equal(document.getElementById('net-empty').hidden, false);
  assert.equal(document.getElementById('net-table-wrap').hidden, true);
  assert.equal(document.getElementById('net-totals').hidden, true);
  assert.equal(document.getElementById('net-status').textContent, i18n.empty_status);
}, 20);
""")

    def test_networks_js_validates_renders_filters_and_rejects_oversize(self):
        data = load(DOCS / '_data' / 'networks.yml')['en']
        script = (DOCS / 'networks.js').read_text(encoding='utf-8')
        web.node_ok(f"""
const assert = require('node:assert/strict');
const i18n = {json.dumps(data)};
const nodes = {{}};
const makeEl = (tag, id = '') => ({{
  tag, id, value: '', textContent: '', hidden: true, dataset: {{}}, children: [],
  attrs: {{}}, listeners: {{}},
  classList: {{ _s: new Set(), add(c) {{ this._s.add(c); }}, remove(c) {{ this._s.delete(c); }} }},
  setAttribute(k, v) {{ this.attrs[k] = String(v); }},
  append(...items) {{ this.children.push(...items); }},
  replaceChildren(...items) {{ this.children = [...items]; }},
  addEventListener(ev, fn) {{ (this.listeners[ev] ??= []).push(fn); }},
  dispatch(ev) {{ for (const fn of (this.listeners[ev] || [])) fn(); }},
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
const rows = [
  {{
    country: 'ru', operator: 'ru-mts', region: 'ru-volga', network: 'mobile', whitelist: 'off',
    method: 'reality_tcp', works: 6, unstable: 0, fails: 1, latency: 'fast',
    first: '2026-W50', last: '2026-W52', last_works: '2026-W50'
  }},
  {{
    country: 'kz', operator: 'kz-kcell', region: null, network: 'home', whitelist: 'off',
    method: 'hysteria2', works: 20, unstable: 0, fails: 0, latency: 'medium',
    first: '2026-W52', last: '2026-W52', last_works: '2026-W52'
  }},
  // Hostile/invalid rows that must be dropped silently:
  {{ country: 'ru', operator: 'ru-mts', region: null, network: 'mobile', whitelist: 'off',
     method: 'turn', works: 4, unstable: 0, fails: 0, latency: 'fast',
     first: '2026-W52', last: '2026-W52', last_works: '2026-W52' }},
  {{ country: '<script>', operator: null, region: null, network: 'mobile', whitelist: 'off',
     method: 'turn', works: 5, unstable: 0, fails: 0, latency: null,
     first: '2026-W52', last: '2026-W52', last_works: '2026-W52' }},
  {{ country: 'ru', operator: 'ir-irancell', region: null, network: 'mobile', whitelist: 'off',
     method: 'turn', works: 5, unstable: 0, fails: 0, latency: null,
     first: '2026-W52', last: '2026-W52', last_works: '2026-W52' }},
  {{ country: 'ru', operator: 'ru-mts', region: null, network: 'mobile', whitelist: 'off',
     method: 'turn', works: true, unstable: 0, fails: 5, latency: null,
     first: '2026-W52', last: '2026-W52', last_works: '2026-W52' }},
];
const fetch = async () => new Response(JSON.stringify({{
  schema: 1, updated: '2026-12-23', minimum: 5, few: 20, window_weeks: 8, rows
}}));
const collectText = node => [node.textContent || '', ...(node.children || []).map(collectText)].join(' ');
""" + script + """
setTimeout(() => {
  assert.equal(document.getElementById('net-empty').hidden, true);
  assert.equal(document.getElementById('net-table-wrap').hidden, false);
  assert.equal(document.getElementById('net-stat-rows').textContent, '2');
  const tbody = document.getElementById('net-rows');
  assert.equal(tbody.children.length, 2);
  const allText = collectText(tbody);
  assert.ok(!allText.includes('<script>'));
  assert.ok(allText.includes(i18n.few_badge));
  assert.ok(allText.includes('2026-W50'));

  // Filter by country = kz -> only 1 row (with 20 reports, no Few reports badge).
  const country = document.getElementById('net-country');
  country.value = 'kz';
  country.dispatch('change');
  assert.equal(tbody.children.length, 1);
  assert.ok(!collectText(tbody).includes(i18n.few_badge));

  // Search matching nothing -> empty message.
  const search = document.getElementById('net-search');
  search.value = 'nonexistent-xyz';
  search.dispatch('input');
  assert.equal(tbody.children.length, 0);
  assert.equal(document.getElementById('net-no-matches').hidden, false);

  // Clear restores both rows.
  document.getElementById('net-clear').dispatch('click');
  assert.equal(tbody.children.length, 2);
}, 20);
""")

        web.node_ok(f"""
const assert = require('node:assert/strict');
const i18n = {json.dumps(data)};
const nodes = {{}};
const makeEl = (tag, id = '') => ({{
  tag, id, value: '', textContent: '', hidden: true, dataset: {{}}, children: [],
  classList: {{ _s: new Set(), add(c) {{ this._s.add(c); }}, remove(c) {{ this._s.delete(c); }} }},
  setAttribute() {{}}, append() {{}}, replaceChildren() {{}}, addEventListener() {{}},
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
const big = JSON.stringify({{ schema: 1, pad: 'a'.repeat(2 * 1024 * 1024 + 64), rows: [] }});
const fetch = async () => new Response(big);
""" + script + """
setTimeout(() => {
  assert.equal(document.getElementById('net-empty').hidden, false);
  assert.equal(document.getElementById('net-table-wrap').hidden, true);
  assert.equal(document.getElementById('net-status').textContent, i18n.error);
}, 20);
""")


if __name__ == '__main__':
    unittest.main()
