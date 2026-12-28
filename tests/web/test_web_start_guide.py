"""Exercise the first-run guide without a server or any real workbench data."""

import json
import re
import shutil
import unittest

from tests.support import web_support as ws


GUIDE = ws.APP_JS.with_name("start-guide.js")
HARNESS = r"""
const assert = require('node:assert/strict');
const vm = require('node:vm');
const key = 'proxy-workbench-start-guide-v1';
const saved = new Map();
const localStorage = {
  getItem(name) { assert.equal(name, key); return saved.get(name) ?? null; },
  setItem(name, text) { assert.equal(name, key); saved.set(name, text); },
};
function mount(options = {}) {
  const events = {}, tabs = [], focus = [], scroll = [];
  const root = {
    addEventListener(name, fn) { this[name] = fn; },
    setAttribute() {}, querySelector() { return null; },
  };
  const nodes = {'start-guide': root, 'guide-busy': {textContent: ''}};
  for (const id of ['quality-dashboard', 'summary', 'result-table', 'compare-selected', 'results-view-tabs',
      'failed', 'diagnostics-card', 'export', 'result-search', 'import-source-file', 'import-mode',
      'import-preview', 'export-settings', 'open-settings-import']) {
    nodes[id] = {
      id, matches() { return false; }, closest() { return this.hidden ? this : null; },
      querySelector(selector) {
        if (selector === 'summary' && id === 'quality-dashboard') return nodes.summary;
        if (selector === '[data-view="failed"]' && id === 'results-view-tabs') return nodes.failed;
        return null;
      },
      focus() { focus.push(id); }, scrollIntoView() { scroll.push(id); },
      click() { assert.fail('guide executed an action on ' + id); },
    };
  }
  const context = {
    lang: 'en', currentTab: 'scan', state: {}, localStorage, ...options,
    document: {getElementById: id => nodes[id], addEventListener(name, fn) { events[name] = fn; }},
    $: id => nodes[id], t: (key, values) => wordsIn(context.lang)(key, values), esc: text => text.replaceAll('<', '&lt;'),
    showTab(name) { tabs.push(name); context.currentTab = name; events['pwb:tab'](); },
    fetch() { assert.fail('guide made a request'); }, api() { assert.fail('guide called API'); },
  };
  vm.runInNewContext(source, context);
  function click(guide) {
    assert.ok(root.innerHTML.includes('data-guide="' + guide + '"'), guide + ' is missing');
    root.click({target: {closest() { return {dataset: {guide}}; }}});
  }
  function jump(id) {
    click('jump');
    assert.equal(focus.at(-1), id);
    assert.equal(scroll.at(-1), id);
  }
  return {nodes, root, events, context, tabs, click, jump};
}
"""


class GuideDestinationTests(unittest.TestCase):
    def test_controls_exist_on_the_named_pages(self):
        html = ws.INDEX_HTML.read_text(encoding="utf-8")
        self.assertLess(html.index('src="/app.js'), html.index('src="/start-guide.js'))
        self.assertLess(html.index('id="start-guide"'), html.index('id="page-scan"'))
        pages = re.split(r'<section class="page(?: active)?" id="page-([^"]+)">', html)
        sections = dict(zip(pages[1::2], pages[2::2]))
        for page, target in re.findall(r"\['(\w+)', '([\w-]+)', '\w+'\]", GUIDE.read_text(encoding="utf-8")):
            self.assertIn(f'id="{target}"', sections[page], target)
        self.assertIn('data-view="failed"', sections["results"])


@unittest.skipUnless(shutil.which("node"), "node is not installed")
class StartGuideTests(unittest.TestCase):
    def run_guide(self, checks):
        source = json.dumps(GUIDE.read_text(encoding="utf-8"), ensure_ascii=False)
        ws.node_ok(ws.words_js('guide.') + "const source = " + source + ";\n" + HARNESS + checks)

    def test_runs_only_with_host_and_resumes_after_reload_and_language_change(self):
        self.run_guide(r"""
vm.runInNewContext(source, {document: {getElementById() { return null; }}});
const first = mount({lang: 'ru'});
assert.match(first.root.innerHTML, /С чего начать/);
assert.match(first.root.innerHTML, /href="\/demo.html\?lang=ru"\s+target="_blank" rel="noopener noreferrer"/);
first.click('results');
first.click('next');
first.click('hide');
assert.deepEqual(first.tabs, []);
assert.deepEqual(JSON.parse(saved.get(key)), {route:'results', step:1, hidden:true});
const next = mount({lang: 'uk'});
assert.match(next.root.innerHTML, /Продовжити/);
next.click('resume');
assert.match(next.root.innerHTML, /2\/3/);
next.context.lang = 'fr';
next.events['pwb:language']();
assert.match(next.root.innerHTML, /Cochez de 2 à 5/);
next.context.lang = 'xx';
next.events['pwb:language']();
assert.match(next.root.innerHTML, /Tick 2 to 5/);
next.context.showTab('help');
assert.match(next.root.innerHTML, /Go to nav.results/);
next.jump('result-table');
assert.match(next.root.innerHTML, /Show here/);
next.click('back');
next.jump('summary');
next.click('next');
next.click('next');
next.nodes['compare-selected'].hidden = true;
next.jump('result-table');
next.nodes['compare-selected'].hidden = false;
next.jump('compare-selected');
assert.deepEqual(next.tabs, ['help', 'results']);
next.click('next');
assert.deepEqual(JSON.parse(saved.get(key)), {route:'', step:0, hidden:true});
assert.match(mount().root.innerHTML, /Getting started/);
""")

    def test_navigation_only_and_busy_export_fallback(self):
        self.run_guide(r"""
const {nodes, tabs, click, jump, context, events} = mount();
click('errors');
jump('failed');
click('next');
jump('diagnostics-card');
click('next');
nodes.export.disabled = context.state.running = true;
events['pwb:state']();
assert.equal(nodes['guide-busy'].textContent, 'results.exportRunning');
jump('result-search');
nodes.export.disabled = context.state.running = false;
events['pwb:state']();
assert.equal(nodes['guide-busy'].textContent, '');
jump('export');
click('change');
click('list');
jump('import-source-file');
click('next');
jump('import-mode');
click('next');
jump('import-preview');
click('change');
click('settings');
jump('export-settings');
click('next');
jump('open-settings-import');
assert.deepEqual(tabs, ['results', 'help', 'results', 'sources', 'help']);
""")

    def test_corrupt_or_unavailable_storage_does_not_break_the_guide(self):
        self.run_guide(r"""
for (const value of ['{', '{"route":"constructor","step":0}', '{"route":"list","step":-1}',
                     '{"route":"list","step":3}', '{"route":"errors","step":"0"}']) {
  saved.set(key, value);
  assert.match(mount().root.innerHTML, /What would you like to do/);
}
const blocked = () => { throw Error('unavailable'); };
const guide = mount({localStorage: {getItem:blocked, setItem:blocked}});
guide.click('list');
guide.click('hide');
guide.click('resume');
guide.jump('import-source-file');
""")
