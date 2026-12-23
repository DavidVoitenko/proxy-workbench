"""Navigation smoke for every shipped page and its first data load."""

import json
from pathlib import Path
import re
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from tests.support import web_support as ws


class TabNavigationTests(unittest.TestCase):
    def test_each_nav_opens_its_page_and_starts_its_data_load(self):
        html = ws.INDEX_HTML.read_text(encoding='utf-8')
        navs = re.findall(r'<button\b[^>]*\bdata-tab="([^"]+)"', html)
        pages = re.findall(r'<section\b[^>]*\bclass="page(?: [^"]*)?"[^>]*\bid="page-([^"]+)"', html)
        expected = ['unblock', 'scan', 'results', 'gateway', 'mobile', 'sources', 'tools', 'pools', 'keys', 'help']
        self.assertEqual(navs, expected)
        self.assertEqual(pages, expected)

        source = ws.js_slice('function showTab(name)', '// Final URLs only')
        script = r"""
let currentTab = 'scan';
const t = key => key;
const calls = [];
const savedStartTab = () => '';
const assert = require('node:assert/strict');
const pageNames = """ + json.dumps(expected) + r""";
const mkClassList = () => {
  const names = new Set();
  return {toggle(name, value) {if (value) names.add(name); else names.delete(name);},
    add(name) {names.add(name);}, remove(name) {names.delete(name);}, contains(name) {return names.has(name);}};
};
const pages = pageNames.map(name => ({id: 'page-' + name, classList: mkClassList(), offsetWidth: 1}));
const navs = pageNames.map(name => ({
  dataset: {tab: name}, classList: mkClassList(),
  setAttribute(key, value) {this[key] = value;}, removeAttribute(key) {delete this[key];}
}));
const label = {textContent: ''};
const document = {
  querySelectorAll(selector) {
    if (selector === '.page') return pages;
    if (selector === '.nav' || selector === '[data-tab]') return navs;
    if (selector === '[data-go]') return [];
    return [];
  },
  getElementById(id) {return id === 'page-label' ? label : pages.find(page => page.id === id);}
};
const $ = id => document.getElementById(id);
const listeners = {};
const entries = [''];
const window = {location: {hash: ''}, scrollTo() {}, addEventListener(key, fn) {listeners[key] = fn;}};
const history = {
  pushState(_state, _title, hash) {entries.push(hash); window.location.hash = hash;},
  replaceState(_state, _title, hash) {entries[entries.length - 1] = hash; window.location.hash = hash;}
};
function loadResults() {calls.push('results');}
function reloadCatalog() {calls.push('catalog');}
function loadPools() {calls.push('pools');}
function loadSchedules() {calls.push('schedules');}
function loadJobs() {calls.push('jobs');}
function loadGatewayOptions() {calls.push('gatewayOptions');}
function loadKeys() {calls.push('keys');}
function loadDiagnostics() {calls.push('diagnostics');}
function loadDesktop() {calls.push('desktop');}
""" + source + r"""
const results = [];
for (const nav of navs) {
  calls.length = 0;
  nav.onclick();
  assert.deepEqual(navs.filter(item => item['aria-current'] === 'page'), [nav]);
  results.push({tab: nav.dataset.tab, active: pages.filter(page => page.classList.contains('active')).map(page => page.id),
    label: label.textContent, hash: window.location.hash, loaders: [...calls]});
}
navs.at(-1).onclick();
// The first page is not the one that was open, so the start stays in the history.
assert.deepEqual(entries, ['', ...pageNames.map(name => '#' + name)]);
// The browser can emit both events for a single traversal.
calls.length = 0;
window.location.hash = '#results';
listeners.popstate();
listeners.hashchange();
assert.deepEqual(calls, ['results']);
assert.equal(currentTab, 'results');
window.location.hash = '';
listeners.popstate();
assert.equal(currentTab, 'scan');
window.location.hash = '#help';
listeners.hashchange();
assert.equal(currentTab, 'help');
window.location.hash = '#unknown';
listeners.hashchange();
assert.equal(currentTab, 'scan');
assert.equal(entries.length, pageNames.length + 1);
process.stdout.write(JSON.stringify(results));
"""
        results = json.loads(ws.node_ok(script))
        loaders = {'unblock': [], 'scan': [], 'results': ['results'], 'gateway': [], 'mobile': [],
                   'sources': ['catalog'], 'tools': [],
                   'pools': ['pools', 'schedules', 'jobs', 'gatewayOptions'],
                   'keys': ['keys'], 'help': ['diagnostics', 'desktop']}
        for row in results:
            name = row['tab']
            self.assertEqual(row['active'], ['page-' + name])
            self.assertEqual(row['label'], 'nav.' + name)
            self.assertEqual(row['hash'], '#' + name)
            self.assertEqual(row['loaders'], loaders[name])


class ToolFinderTests(unittest.TestCase):
    def test_russian_backup_search_matches_existing_section_and_action_labels(self):
        catalog = ws.js_slice('const messages = {', 'const LANGS = [')
        scoring = ws.js_slice('function toolSearchText', 'function findToolDestinations')
        ws.node_ok(catalog + scoring + r"""
const assert = require('node:assert/strict');
const lang = 'ru';
const label = key => messages.ru[key];
const entry = {title: label('maint.backupsTitle'), page: label('nav.help'), aliases: [label('maint.backupCreate')]};
const score = value => toolSearchScore(entry, toolSearchText(value).match(/[\p{L}\p{N}]+/gu));
assert.ok(score('резервная копия') > 0);
assert.ok(score(entry.title) > score('резервная копия'));
assert.equal(score('резервная копия вымышленный'), 0);
""")


if __name__ == '__main__':
    unittest.main()
