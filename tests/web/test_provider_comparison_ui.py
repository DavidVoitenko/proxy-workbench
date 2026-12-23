"""Opt-in provider comparison over a synthetic seven-day history."""
from pathlib import Path
import shutil
import unittest

from tests.support.web_support import node_ok, panel_script


SCRIPT = Path(__file__).resolve().parents[2] / 'proxy_workbench' / 'ui' / 'provider-comparison.js'
HARNESS = r"""
const assert = require('node:assert/strict');
let lang = 'en', currentTab = 'sources', accepted = false;
const calls = [], responses = [], downloads = [], warnings = [];
const api = (...args) => { calls.push(args); return responses.shift()(); };
const answer = providers => responses.push(async () => ({providers}));
const confirm = message => { warnings.push(message); return accepted; };
const saveAsFallback = (blob, name) => downloads.push({blob, name});
const fmt = n => n.toLocaleString(lang);
class Element {
  constructor(tag) {
    this.tag = tag; this.children = []; this.events = {}; this.dataset = {}; this.value = ''; this.checked = false;
  }
  append(...children) {
    if (this.tag === 'select' && !this.children.length && children.length) this.value = children[0].value;
    this.children.push(...children);
  }
  replaceChildren(...children) { this.children = []; this.append(...children); }
  set textContent(value) { this.replaceChildren(value); }
  get textContent() { return this.children.map(x => x instanceof Element ? x.textContent : x).join(''); }
  get outerHTML() {
    const inner = this.children.map(x => x instanceof Element ? x.outerHTML :
      String(x).replaceAll('&', '&amp;').replaceAll('<', '&lt;').replaceAll('>', '&gt;')).join('');
    return '<' + this.tag + '>' + inner + '</' + this.tag + '>';
  }
  get tree() { return [this, ...this.children.flatMap(x => x instanceof Element ? x.tree : [])]; }
  querySelector(tag) { return this.tree.find(x => x.tag === tag); }
  get valueAsNumber() { return Number(this.value); }
  get validity() { return {valid:this.valueAsNumber >= Number(this.min)}; }
  reportValidity() { return this.validity.valid; }
  setAttribute() {}
  addEventListener(name, fn) { this.events[name] = fn; }
  click() { if (!this.disabled) return this.events.click(); }
}
class Option extends Element {
  constructor(text, value) { super('option'); this.value = value; this.append(text); }
}
const root = new Element('section'), document = new Element('document'), window = new Element('window');
document.getElementById = id => id === 'provider-comparison' ? root : null;
document.createElement = tag => new Element(tag);
const byTag = tag => root.tree.filter(x => x.tag === tag);
const byType = type => root.tree.filter(x => x.type === type);
const button = name => byTag('button').find(x => x.textContent === name);
const toggle = i => {
  const box = byType('checkbox')[i];
  if (!box.disabled) { box.checked = !box.checked; box.events.change(); }
};
const tariff = (i, value) => {
  const input = byType('number')[i]; input.value = value; input.events.input();
};
const cells = title => byTag('tr').find(x => x.children[0].textContent === title)
  ?.children.slice(1).map(x => x.textContent);
const row = (provider, overrides = {}) => ({provider, origin:'https://example.invalid',
  profile_id:'a'.repeat(24), accesses:2, checks:8, passed:6, unknown:1, success_rate:0.75,
  avg_latency_ms:83.25, traffic_bytes:300000, countries:['DE','PL'], ...overrides});
"""


@unittest.skipUnless(shutil.which('node'), 'node is required')
class ProviderComparisonTest(unittest.TestCase):
    def run_js(self, checks):
        node_ok(HARNESS + panel_script(SCRIPT) + '\n(async()=>{\n' + checks +
                '\n})().catch(err=>{console.error(err);process.exitCode=1;});')

    def test_explicit_load_only_and_stale_or_failed_responses_stay_private(self):
        self.run_js("""
assert.equal(calls.length, 0);
let finish;
responses.push(() => new Promise(resolve => {finish = resolve;}));
const loading = button('Load history').click();
assert.ok(button('Refresh').disabled);
currentTab = 'help';
document.events['pwb:tab']();
finish({providers:[row('hidden-marker'), row('B')]});
await loading;
assert.ok(!root.textContent.includes('hidden-marker'));
currentTab = 'sources';
document.events['pwb:tab']();
assert.deepEqual(calls, [['/api/personal/compare', {}]]);
responses.push(async () => { throw new Error('hidden-marker'); });
await button('Load history').click();
assert.match(root.textContent, /Could not load comparison data/);
assert.ok(!root.textContent.includes('hidden-marker'));
answer([row('A'), row('B',{profile_id:'b'.repeat(24)})]);
await button('Refresh').click();
assert.match(root.textContent, /No profile has checks for two providers/);
lang = 'ru';
document.events['pwb:language']();
assert.ok(button('Загрузить историю'));
assert.equal(calls.length, 3);
""")

    def test_vault_change_and_personal_edits_discard_local_report_and_late_data(self):
        self.run_js("""
lang = 'ru';
document.events['pwb:language']();
answer([row('hidden-marker'), row('B')]);
await button('Загрузить историю').click();
toggle(0); toggle(1);
assert.deepEqual(cells('Успешно / проверок'), ['6 / 8','6 / 8']);
assert.ok(button('Сохранить HTML'));
document.events['pwb:personal-change']();
assert.ok(!root.textContent.includes('hidden-marker'));
let finish;
responses.push(() => new Promise(resolve => {finish = resolve;}));
const loading = button('Загрузить историю').click();
document.events['pwb:vault-change']();
finish({providers:[row('hidden-marker'), row('B')]});
await loading;
assert.ok(!root.textContent.includes('hidden-marker'));
assert.equal(calls.length, 2);
""")

    def test_same_site_different_profiles_and_selection_bounds(self):
        self.run_js("""
const other = {profile_id:'b'.repeat(24)};
answer([...'ABCDEF'].map(name => row(name)).concat([row('G',other),row('H',other)]));
await button('Load history').click();
assert.equal(byTag('option').length, 2);
assert.equal(byType('checkbox').length, 6);
toggle(0);
assert.equal(byTag('table').length, 0);
assert.equal(button('Save HTML'), undefined);
for (let i=1; i<=4; i++) toggle(i);
assert.ok(byType('checkbox')[5].disabled);
assert.deepEqual(cells('Provider'), ['A','B','C','D','E']);
toggle(1); toggle(5);
assert.deepEqual(cells('Provider'), ['A','C','D','E','F']);
tariff(0,'3');
const select = byTag('select')[0];
select.value = byTag('option')[1].value;
select.events.change();
assert.equal(byTag('table').length, 0);
toggle(0); toggle(1);
assert.deepEqual(cells('Provider'), ['G','H']);
assert.equal(cells('Est. USD per success'), undefined);
assert.equal(calls.length, 1);
document.events['pwb:provider-change']();
assert.equal(byTag('table').length, 0);
assert.equal(byType('number').length, 0);
""")

    def test_inconclusive_results_and_cost_use_explicit_rates_and_decimal_gb(self):
        self.run_js("""
answer([row('A'),row('B',{checks:0, passed:0, unknown:4, success_rate:null, avg_latency_ms:null,
       countries:[], truncated:true}), row('C',{traffic_bytes:0})]);
await button('Load history').click();
toggle(0); toggle(1); toggle(2);
assert.deepEqual(cells('Passed / checks'), ['6 / 8','0 / 0','6 / 8']);
assert.deepEqual(cells('Inconclusive'), ['1','4','1']);
assert.deepEqual(cells('Success rate'), ['75%','—','75%']);
assert.deepEqual(cells('Mean latency, ms'), ['83.25','—','83.25']);
assert.deepEqual(cells('Exit countries'), ['DE, PL','—','DE, PL']);
assert.match(root.textContent, /saved history is incomplete/);
assert.deepEqual(cells('Provider'), ['A','B *','C']);
assert.equal(cells('Est. USD per success'), undefined);
tariff(0, '3');
assert.deepEqual(cells('Est. USD per success'), ['0.00015','—','—']);
tariff(1, '2'); tariff(2, '1.5');
assert.deepEqual(cells('Est. USD per success'), ['0.00015','—','—']);
tariff(0, '-1');
await button('Save HTML').click();
assert.equal(warnings.length, 0);
tariff(0, '0');
assert.deepEqual(cells('Est. USD per success'), ['0','—','—']);
toggle(0); toggle(0);
assert.deepEqual(cells('Est. USD per success'), ['—','—','—']);
""")

    def test_opt_in_html_contains_only_selected_data_and_no_active_markup(self):
        self.run_js(r"""
const privateFields = {proxy:'private-marker', note:'private-marker', countries:['PL','private-marker']};
const wrong = {origin:'https://hidden:private-marker@example.invalid/path?query'};
answer([row('<img onerror=alert(1)>',privateFields),row('B'),row('NotSelected'),
        row('wrong1',wrong),row('wrong2',wrong),row('user:private-marker@host')]);
await button('Load history').click();
assert.ok(!root.textContent.includes('private-marker'));
toggle(0); toggle(1); tariff(0,'3');
assert.equal(downloads.length, 0);
await button('Save HTML').click();
assert.match(warnings[0], /provider names/);
assert.equal(downloads.length, 0);
accepted = true;
await button('Save HTML').click();
assert.equal(downloads.length, 1);
const {blob,name} = downloads[0], html = await blob.text();
assert.equal(name, 'provider-comparison.html');
assert.equal(blob.type, 'text/html;charset=utf-8');
assert.match(html, /default-src 'none'/);
assert.match(html, /&lt;img onerror=alert\(1\)&gt;/);
assert.match(html, /0.00015/);
assert.doesNotMatch(html, /private-marker|NotSelected|<script|<input|<button|<iframe|<img|href=|src=/);
assert.deepEqual(calls, [['/api/personal/compare', {}]]);
window.events.pagehide();
assert.ok(!root.textContent.includes('example.invalid'));
""")
