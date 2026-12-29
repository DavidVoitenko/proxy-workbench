# SPDX-License-Identifier: GPL-3.0-only
"""Source and Node.js helper checks for proxies-lists and proxies-country site pages."""
from __future__ import annotations

from pathlib import Path
import re
import unittest

from proxy_workbench.workspace.yaml import loads_own_texts
from tests.support import web_support as web

ROOT = Path(__file__).resolve().parents[2]
DOCS = ROOT / 'docs'
OUTSIDE = re.compile(
    r'''(?:src|srcset|action)=["']\s*(?:https?:)?//|@import|url\((?!#|%23)|'''
    r'''<link[^>]+rel=["'](?:stylesheet|preload|preconnect)[^>]+href=["']\s*(?:https?:)?//''',
    re.I,
)


def _shape(value):
    if isinstance(value, dict):
        return {k: _shape(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_shape(v) for v in value]
    return type(value).__name__


def _texts(value, trail=''):
    if isinstance(value, dict):
        for k, v in value.items():
            yield from _texts(v, f'{trail}.{k}'.lstrip('.'))
    elif isinstance(value, list):
        for i, v in enumerate(value):
            yield from _texts(v, f'{trail}[{i}]')
    else:
        yield trail, value


def _front_matter(path: Path) -> str:
    return path.read_text(encoding='utf-8').split('---\n')[1]


class ProxiesPagesTests(unittest.TestCase):
    def test_yaml_data_parity_and_style_rules(self):
        for name in ('proxies_lists.yml', 'proxies_country.yml'):
            data = loads_own_texts((DOCS / '_data' / name).read_bytes())
            self.assertEqual(set(data), {'en', 'ru'}, name)
            self.assertEqual(_shape(data['en']), _shape(data['ru']), name)
            for lang in ('en', 'ru'):
                own = data[lang]
                self.assertIn('Proxy Workbench', own['title'])
                self.assertLessEqual(len(own['title']), 85)
                self.assertTrue(20 <= len(own['description']) <= 175)
                for trail, value in _texts(own):
                    self.assertTrue(isinstance(value, str) and value.strip(), f'{name}:{lang}:{trail}')
                    self.assertNotIn('—', value, f'{name}:{lang}:{trail}')
                    self.assertNotIn('!', value, f'{name}:{lang}:{trail}')

        en_country = loads_own_texts((DOCS / '_data' / 'proxies_country.yml').read_bytes())['en']
        self.assertIn('country_proxies_copy', en_country)
        tr_country = loads_own_texts((DOCS / '_data' / 'translations' / 'proxies_country.yml').read_bytes())
        expected_22 = {'uk', 'de', 'pl', 'fr', 'es', 'pt', 'it', 'tr', 'ja', 'zh-CN', 'fa', 'ar', 'hi', 'id', 'vi', 'ko', 'ur', 'bn', 'uz', 'kk', 'az', 'my'}
        self.assertEqual(set(tr_country), expected_22)
        for lang, own in tr_country.items():
            value = own.get('country_proxies_copy', '')
            self.assertTrue(isinstance(value, str) and value.strip(), f'translations/proxies_country.yml:{lang}:country_proxies_copy')
            self.assertNotIn('—', value, f'translations/proxies_country.yml:{lang}:country_proxies_copy')
            self.assertNotIn('!', value, f'translations/proxies_country.yml:{lang}:country_proxies_copy')

    def test_pages_layouts_scripts_and_styles_follow_site_rules(self):
        for stem, layout_name, key, script_name, css_name in (
            ('proxies-lists', 'proxies-lists', 'proxies_lists', 'proxies-lists.js', 'proxies-lists.css'),
            ('proxies-country', 'proxies-country', 'proxies_country', 'proxies-country.js', 'proxies-country.css'),
        ):
            for suffix, lang in (('', 'en'), ('.ru', 'ru')):
                page_path = DOCS / 'pages' / f'{stem}{suffix}.html'
                head = _front_matter(page_path)
                self.assertIn(f'layout: {layout_name}', head)
                self.assertIn(f'lang: {lang}', head)
                self.assertIn(f'key: {key}', head)
                self.assertIn(f'- {script_name}', head)
                # base.html loads /<layout>.css automatically.
                self.assertNotIn('styles:', head)

            layout = (DOCS / '_layouts' / f'{layout_name}.html').read_text(encoding='utf-8')
            css = (DOCS / css_name).read_text(encoding='utf-8')
            js = (DOCS / script_name).read_text(encoding='utf-8')
            self.assertNotRegex(layout, OUTSIDE)
            self.assertNotRegex(css, OUTSIDE)
            self.assertNotIn('innerHTML', js)
            # Check Jekyll include syntax matches test_site.py constraint.
            value_re = r'''(?:"(?:[^"\\]|\\.)*"|'(?:[^'\\]|\\.)*'|[\w.-]+)'''
            tag_re = re.compile(rf'\{{%-?\s*include(?:_cached)?\s+[\w./-]+(?:\s+[\w-]+\s*=\s*{value_re})*\s*-?%\}}')
            for found in re.findall(r'\{%-?\s*include(?:_cached)?\s.*?%\}', layout):
                self.assertIsNotNone(tag_re.fullmatch(found), found)

        proxies_layout = (DOCS / '_layouts/proxies.html').read_text(encoding='utf-8')
        self.assertIn('path="proxies-lists"', proxies_layout)
        self.assertIn('path="proxies-country"', proxies_layout)
        country_js = (DOCS / 'proxies-country.js').read_text(encoding='utf-8')
        for marker in ('data-copy-proxies', 'pxc-card-copy', 'formatProxyAddresses'):
            self.assertIn(marker, country_js)

    def test_proxies_lists_js_helpers_validate_and_sort(self):
        js = (DOCS / 'proxies-lists.js').read_text(encoding='utf-8')
        helpers = web.js_slice('// -- helpers start --', '// -- helpers end --', js)
        web.node_ok(helpers + """
const assert = require('node:assert/strict');
assert.equal(validRepo('alice/proxies'), 'alice/proxies');
assert.equal(validRepo('../secret'), '');
assert.equal(validRepo('<script>/x'), '');
assert.equal(validRepo('alice/a..b'), '');
const now = '2026-12-26T10:00:00Z';
const parsed = validateProxyLists({
  schema: 1,
  checked_at: now,
  lists: [
    { repo: 'bob/list', listed: 100, checked: 20, alive: 5, forged: 2, checked_at: now },
    { repo: 'alice/list', listed: 50, checked: 30, alive: 10, forged: 0, checked_at: now },
    { repo: 'alice/LIST', listed: 60, checked: 30, alive: 12, forged: 0, checked_at: '2026-12-26T10:05:00Z' },
    { repo: '../evil', listed: 5, checked: 5, alive: 5, forged: 0, checked_at: now },
    { repo: 'carol/bad', listed: 5, checked: 5, alive: 4, forged: 2, checked_at: now },
    { repo: 'dave/bool', listed: true, checked: 5, alive: 1, forged: 0, checked_at: now },
  ],
});
assert.equal(parsed.lists.length, 2);
assert.equal(parsed.lists[0].alive, 5);
assert.equal(parsed.lists[1].alive, 12);
assert.deepEqual(filterAndSortLists(parsed.lists, '', 'alive').map(r => r.repo), ['alice/LIST', 'bob/list']);
assert.deepEqual(filterAndSortLists(parsed.lists, '', 'forged').map(r => r.repo), ['bob/list', 'alice/LIST']);
assert.deepEqual(filterAndSortLists(parsed.lists, 'bob', 'repo').map(r => r.repo), ['bob/list']);
assert.equal(validateProxyLists({ schema: 2, checked_at: now, lists: [] }), null);
""")

    def test_proxies_country_js_helpers_validate_and_merge(self):
        js = (DOCS / 'proxies-country.js').read_text(encoding='utf-8')
        helpers = web.js_slice('// -- helpers start --', '// -- helpers end --', js)
        web.node_ok(helpers + """
const assert = require('node:assert/strict');
assert.equal(validCountryCode('de'), 'DE');
assert.equal(validCountryCode('XX'), '');
assert.equal(validCountryCode('EU'), '');
assert.equal(validProxyAddress('45.10.1.1:8080'), '45.10.1.1:8080');
assert.equal(validProxyAddress('127.0.0.1:8080'), '');
assert.equal(validProxyAddress('192.168.1.2:8080'), '');
assert.equal(validProxyAddress('198.51.100.1:8080'), '');
assert.equal(validProxyAddress('45.10.1.1:0'), '');
assert.equal(validProxyAddress('45.10.1.1:99999'), '');
const now = '2026-12-26T10:00:00Z';
const fresh = validateFreshSummary({ checked_at: now, countries: { DE: 12, XX: 4 }, best_ms: { DE: 45 } });
const proxies = validateProxyCountries({
  schema: 1,
  checked_at: now,
  countries: {
    DE: [
      { kind: 'http', address: '45.10.1.1:8080', ms: 120 },
      { kind: 'socks5', address: '45.10.1.2:1080', ms: 80 },
      { kind: 'socks4', address: '45.10.1.3:1080', ms: 10 },
      { kind: 'http', address: '10.0.0.1:8080', ms: 10 },
    ],
    NL: [{ kind: 'http', address: '45.20.1.1:8080', ms: 90 }],
    '../bad': [{ kind: 'http', address: '45.20.1.2:8080', ms: 90 }],
  },
});
assert.deepEqual(Object.keys(proxies.countries), ['DE', 'NL']);
assert.equal(proxies.countries.DE.length, 2);
assert.equal(proxies.countries.DE[0].ms, 80);
const merged = mergeCountryRows(fresh, proxies);
assert.deepEqual(merged.map(r => r.code), ['DE', 'NL']);
assert.equal(merged[0].servers, 12);
assert.equal(merged[0].proxies.length, 2);
assert.equal(merged[1].servers, 0);
assert.equal(merged[1].proxies.length, 1);
assert.equal(
  formatProxyAddresses([
    { kind: 'socks5', address: '45.10.1.2:1080' },
    { kind: 'http', address: '45.10.1.1:8080' },
    { kind: 'socks4', address: '45.10.1.3:1080' },
    { kind: 'http', address: '127.0.0.1:8080' },
    null,
  ]),
  'socks5://45.10.1.2:1080\\nhttp://45.10.1.1:8080',
);
assert.equal(formatProxyAddresses([]), '');
""")


if __name__ == '__main__':
    unittest.main()
