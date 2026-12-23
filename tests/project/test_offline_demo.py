"""Check the self-contained Pages demo without installing browser packages."""
import ipaddress
import json
import re
import shutil
import subprocess
import unittest
from html.parser import HTMLParser
from pathlib import Path


DOCS = Path(__file__).resolve().parents[2] / 'docs'
HTML = (DOCS / 'demo.html').read_text(encoding='utf-8')
JS = (DOCS / 'demo.js').read_text(encoding='utf-8')
CSS = (DOCS / 'demo.css').read_text(encoding='utf-8')


class Page(HTMLParser):
    def __init__(self):
        super().__init__()
        self.tags = []
        self.defaults = {}
        self.feed(HTML)

    def handle_starttag(self, name, attrs):
        attrs = dict(attrs)
        self.tags.append((name, attrs))
        if name == 'select':
            self.select = attrs['id']
        if name == 'option':
            self.defaults.setdefault(self.select, attrs['value'])


class OfflineDemoTests(unittest.TestCase):
    def test_only_local_assets_and_explicit_download_navigation(self):
        page = Page()
        links = [(name, attrs.get('href') or attrs.get('src')) for name, attrs in page.tags
                 if 'href' in attrs or 'src' in attrs]
        self.assertCountEqual(links, [
            ('link', 'demo.css'), ('script', 'demo.js'),
            ('a', './'),    # the home page of the site, or the app that shows this file
            ('a', 'https://github.com/DavidVoitenko/proxy-workbench/releases/latest'),
        ])
        self.assertIn("connect-src 'none'", HTML)
        self.assertFalse(any(key.startswith('on') for _, attrs in page.tags for key in attrs))
        self.assertNotRegex(JS, r'\b(fetch|XMLHttpRequest|WebSocket|EventSource|sendBeacon|innerHTML)\b')
        self.assertNotRegex(CSS, r'@import|url\(')

    def test_addresses_are_reserved_for_documentation(self):
        networks = [ipaddress.ip_network(cidr) for cidr in
                    ('192.0.2.0/24', '198.51.100.0/24', '203.0.113.0/24')]
        addresses = re.findall(r'\b(?:\d{1,3}\.){3}\d{1,3}\b', JS)
        self.assertGreaterEqual(len(addresses), 10)
        for address in addresses:
            self.assertTrue(any(ipaddress.ip_address(address) in net for net in networks), address)

    @unittest.skipUnless(shutil.which('node'), 'Node.js is required for JavaScript checks')
    def test_analysis_history_language_and_reset(self):
        page = Page()
        ids = [attrs['id'] for _, attrs in page.tags if 'id' in attrs]
        self.assertEqual(len(ids), len(set(ids)))
        # A small DOM stub drives the listeners from demo.js, including the row disclosure button.
        prelude = """
const assert = require('node:assert/strict');
const location = {search: '?lang=ru'};
function node(id) {
  return {
    id, value: defaults[id] || '', cells: [], dataset: {},
    set selectedIndex(index) { assert.equal(index, 0); this.value = defaults[id]; },
    setAttribute(key, value) { this[key] = value; },
    addEventListener(event, callback) { this[event] = callback; },
    append(...items) { this.cells.push(...items); },
    insertCell() { const cell = node(); this.append(cell); return cell; },
    replaceChildren() { this.cells = []; },
    querySelector(selector) { return {textContent: selector}; }
  };
}
const nodes = Object.fromEntries(ids.map(id => [id, node(id)]));
nodes.results.tHead = {rows: [{cells: [{}, {}, nodes.difference, {}]}]};
const heading = {textContent: 'Results', dataset: {ru: 'Результаты'}};
const document = {
  documentElement: {}, createElement: node, getElementById: id => nodes[id],
  querySelectorAll: selector => [heading]
};
"""
        checks = r"""
assert.equal(document.documentElement.lang, 'ru');
assert.equal(heading.textContent, 'Результаты');
assert.equal(nodes.total.textContent, 12);
assert.equal(nodes.passed.textContent, 8);
assert.equal(nodes.failed.textContent, 4);
assert.match(nodes.median.textContent, /^159,5\sмс$/);
assert.equal(nodes.rows.cells.length, 24);
const button = nodes.rows.cells[0].cells[0].cells[0];
const detail = nodes.rows.cells[1];
assert.equal(button.textContent, '198.51.100.14:1080');
assert.equal(button['aria-controls'], detail.id);
assert.equal(detail.hidden, true);
button.click();
assert.equal(button['aria-expanded'], 'true');
assert.equal(detail.hidden, false);
const history = detail.cells[0].cells[0].cells;
assert.equal(history.length, 5);
assert.equal(history[3].cells[1].textContent, 'Тайм-аут');
button.click();
assert.equal(detail.hidden, true);

function choose(id, value) {
  nodes[id].value = value;
  nodes[id].change();
}
choose('language', 'en');
assert.equal(heading.textContent, 'Results');
assert.equal(nodes.changes.textContent, 'Recovered 2 · New failures 2');
choose('sort', 'slow');
assert.equal(nodes.rows.cells[0].cells[0].cells[0].textContent, '203.0.113.26:1080');
choose('status', 'recovered');
assert.equal(nodes.total.textContent, 2);
choose('baseline', '09:00');
assert.equal(nodes.total.textContent, 2);
choose('collection', 'office');
assert.equal(nodes.total.textContent, 1);
assert.match(nodes.median.textContent, /^205\sms$/);
choose('baseline', '09:45');
assert.equal(nodes.total.textContent, 0);
assert.equal(nodes.empty.hidden, false);
assert.equal(nodes.results.hidden, true);
choose('status', 'failed');
assert.equal(nodes.failed.textContent, 1);
assert.equal(nodes.median.textContent, '—');
nodes.search.value = ' socks5 ';
nodes.search.input();
assert.equal(nodes.total.textContent, 0);
choose('status', 'all');
assert.equal(nodes.total.textContent, 1);
nodes.search.value = '192.0.2.11';
nodes.search.input();
assert.equal(nodes.rows.cells[0].cells[0].cells[0].textContent, '192.0.2.11:8080');
nodes.reset.click();
assert.equal(nodes.total.textContent, 12);
assert.equal(nodes.search.value, '');
assert.equal(nodes.language.value, 'en');
assert.equal(nodes.results.hidden, false);
"""
        source = f'const ids = {json.dumps(ids)}, defaults = {json.dumps(page.defaults)};\n'
        result = subprocess.run(['node', '-'], input=source + prelude + JS + checks,
                                capture_output=True, text=True, timeout=15)
        self.assertEqual(result.returncode, 0, result.stderr)
