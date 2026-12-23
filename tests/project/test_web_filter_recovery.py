"""Filter recovery in Results, using the real query builder and no backend."""

import shutil
import unittest

from tests.support import web_support as ws


HARNESS = r"""
'use strict';
const assert = require('node:assert/strict');
const lang = 'en', fmt = String;
let resultData = null, offset = 50, searchTimer;
const selectedProxies = new Set(['selected-row']);
const loads = [], external = [];
function loadResults() { loads.push(resultQuery()); }
function api() { external.push('api'); }
const fetch = api;
const localStorage = {getItem: api, setItem: api, removeItem: api};
const settings = Object.freeze({min_success: 0.75});
const fields = {}, $ = id => fields[id] || null;
const scan = {min_success:'0.75', min_anonymity:'any', max_latency:'600', protocol:'http',
              countries:'IT', sort:'quality', top:'25', 'collection-scope':'scan-list'};
for (const [id, value] of Object.entries(scan)) fields[id] = Object.freeze({value});
const initial = {
  search:'host', country:'NL,DE', protocol:'socks5', hosting:'exclude', anon:'elite',
  'max-latency':'250', min:'1', sort:'speed', collection:'my-list', top:'10'
};
for (const [key, value] of Object.entries(initial)) {
  fields['result-' + key] = {
    _value: value,
    get value() { return this._value; },
    set value(next) { this._value = String(next); },
    get selectedOptions() { return [{textContent: this.value}]; },
  };
}
let countryChips = initial.country;
const resultCountryComboboxInstance = {syncFromInput() { countryChips = $('result-country').value; }};
const chips = ['all', 'clean', 'speed', 'http', 'socks5', 'fast', 'elite'].map(filter => {
  const button = {dataset:{filter}, active:filter === 'clean', textContent:filter};
  button.classList = {toggle(name, on) { if (name === 'active') button.active = on; }};
  return button;
});
const document = {
  querySelector() { return chips.find(button => button.active); },
  querySelectorAll(selector) { return selector.includes('.filter-chip') ? chips : []; },
};
function panel() {
  return {innerHTML:'', textContent:'', hidden:true, contains:() => true};
}
const summary = fields['result-filter-summary'] = panel();
const help = fields['result-filter-help'] = panel();
function hasButton(node, action) {
  return !node.hidden && node.innerHTML.includes('data-result-filter="' + action + '"');
}
function click(node, action) {
  assert.ok(hasButton(node, action), 'missing button: ' + action);
  const button = {dataset:{resultFilter:action}};
  node.onclick({target:{closest: selector => selector.includes('data-result-filter') ? button : null}});
}
function render(changes = {}) {
  const data = {
    total:100, profile:'example', generation:'one', collection:$('result-collection').value,
    counts:{all:100, fresh:100}, view:resultState.view, snapshot_state:'ok',
    filter_stats:{in_scope:100, hidden:{}, rejected:{}}, ...changes
  };
  resultData = data;
  renderResultFilters(data);
}
function expectHelp(key) {
  assert.equal(help.hidden, false);
  // Match a translated clause irrespective of markup or substituted counts.
  const phrase = t(key).split(/\{\w+\}/).sort((a,b) => b.length - a.length)[0];
  assert.notEqual(phrase, key);
  assert.ok((help.innerHTML + help.textContent).includes(esc(phrase)), key);
}
function checkLoad(query) {
  assert.deepEqual(loads.splice(0), [query]);
  assert.deepEqual(resultQuery(), query);
  assert.equal(countryChips, query.country);
}
"""


@unittest.skipUnless(shutil.which("node"), "node is not installed")
class FilterRecoveryTests(unittest.TestCase):
    def run_js(self, checks):
        source = ws.APP_JS.read_text(encoding="utf-8")
        script = (HARNESS
                  + ws.js_slice("const messages = {", "const LANGS = [", source)
                  + ws.js_slice("function t(key, values={})", "const maintenanceErrorKeys", source)
                  + ws.js_slice("const esc = value", "const animatedNumbersMap", source)
                  + ws.js_slice("function resultHostingFilter()", "async function start(action,", source)
                  + ws.js_slice("const resultState =", "function rememberColumns(", source)
                  + ws.js_slice("const resultFilterDefaults =", "const regionBuckets =", source))
        ws.node_ok(script + checks + """
assert.deepEqual(external, [], 'filter actions must stay in memory');
assert.deepEqual([...selectedProxies], ['selected-row']);
assert.equal($('result-top').value, initial.top);
assert.equal($('result-sort').value, initial.sort);
assert.deepEqual(loads, [], 'unexpected reload');
""")

    def test_removing_each_filter_and_undoing_it_only_changes_that_field(self):
        self.run_js("""
render();
const before = resultQuery();
for (const [key, cleared] of Object.entries({
  q:'', country:'', quick:'', protocol:'all', hosting:'', min_anonymity:'any', max_latency:0,
  min_success:'0'
})) {
  click(summary, key);
  checkLoad({...before, [key]:cleared, offset:0});
  render();
  assert.ok(!hasButton(summary, key), key);
  click(summary, 'undo');
  checkLoad(before);
  render();
  assert.ok(!hasButton(summary, 'undo'));
}
""")

    def test_reset_keeps_success_threshold_and_undo_restores_the_original_page(self):
        self.run_js("""
resultState.view = 'stale';
$('result-min').value = String(2/3);
render();
const before = resultQuery();
click(summary, 'reset');
checkLoad({...before, q:'', country:'', quick:'', protocol:'all', hosting:'',
           min_anonymity:'any', max_latency:0, offset:0});
render();
click(summary, 'undo');
checkLoad(before);
""")

    def test_preset_highlight_follows_its_filter_and_is_restored_on_undo(self):
        self.run_js("""
for (const [chip, action, field, value, cleared] of [
  ['fast', 'max_latency', 'result-max-latency', '300', 0],
  ['elite', 'min_anonymity', 'result-anon', 'elite', 'any'],
  ['socks5', 'protocol', 'result-protocol', 'socks5', 'all']
]) {
  for (const button of chips) button.active = button.dataset.filter === chip;
  $(field).value = value;
  render();
  const before = resultQuery();
  assert.ok(!hasButton(summary, 'quick'));
  click(summary, action);
  checkLoad({...before, [action]:cleared, offset:0});
  assert.equal(activeResultChip(), 'all');
  render();
  click(summary, 'undo');
  checkLoad(before);
  assert.equal(activeResultChip(), chip);
}
""")

    def test_stale_buttons_cannot_apply_changes_during_reload_or_after_an_error(self):
        self.run_js("""
render();
const before = resultQuery();
resultState.loading = true;
click(summary, 'reset');
assert.deepEqual(resultQuery(), before);
resultState.loading = false;
resultData = null;
click(summary, 'q');
assert.deepEqual(resultQuery(), before);
""")

    def test_undo_only_reverts_the_latest_action_and_restores_the_view(self):
        self.run_js("""
render();
const before = resultQuery();
changeResultFilter('q');
const withoutSearch = {...before, q:'', offset:0};
checkLoad(withoutSearch);
render({total:0, counts:{all:6, stale:6}, filter_stats:{in_scope:6, hidden:{}, rejected:{}}});
click(help, 'all_rows');
checkLoad({...withoutSearch, view:'all'});
render();
click(summary, 'undo');
checkLoad(withoutSearch);
render();
assert.ok(!hasButton(summary, 'undo'));
""")

    def test_undo_cannot_cross_collection_generation_profile_or_manual_edit(self):
        self.run_js("""
for (const changed of ['collection', 'generation', 'profile', 'country']) {
  $('result-search').value = 'host';
  render();
  changeResultFilter('q');
  assert.equal(loads.splice(0).length, 1);
  if (changed === 'country' || changed === 'collection') $('result-' + changed).value = 'other';
  const after = resultQuery();
  render(changed === 'country' ? {} : {[changed]:'other'});
  assert.ok(!hasButton(summary, 'undo'), changed);
  changeResultFilter('undo');
  assert.deepEqual(resultQuery(), after, changed);
  assert.deepEqual(loads, [], changed);
}
""")

    def test_no_profile_broken_snapshot_and_empty_scopes_have_distinct_help(self):
        self.run_js("""
const empty = {total:0, counts:{}, filter_stats:{in_scope:0, hidden:{}, rejected:{}}};
render({...empty, profile:null});
expectHelp('recovery.noData');
assert.ok(!hasButton(summary, 'reset'));
render({...empty, profile:null, snapshot_state:'broken'});
expectHelp('results.snapshotBroken');
assert.ok(!hasButton(summary, 'q'));
render(empty);
expectHelp('recovery.emptyCollection');
$('result-collection').value = '';
render(empty);
expectHelp('recovery.emptyScope');
assert.ok(!hasButton(help, 'all_rows'));
render();
assert.ok(help.hidden || !help.innerHTML);
""")

    def test_help_distinguishes_hidden_rows_from_rows_in_another_view(self):
        self.run_js("""
render({total:0, counts:{all:0}, filter_stats:{
  in_scope:27, hidden:{q:19, quick:5, country:3}, rejected:{}
}});
expectHelp('recovery.filters');
expectHelp('recovery.reasons');
assert.ok(help.innerHTML.includes('19'));
assert.ok(!hasButton(help, 'all_rows'));
render({total:0, counts:{all:29, rejected:18, failed:11}, filter_stats:{
  in_scope:29, hidden:{}, rejected:{max_latency:15, min_success:3}
}});
expectHelp('recovery.view');
expectHelp('recovery.status');
assert.ok(help.innerHTML.includes('15'));
assert.ok(help.innerHTML.includes('11'));
assert.ok(hasButton(help, 'all_rows'));
""")

    def test_search_text_is_escaped_in_the_summary_and_empty_state(self):
        self.run_js("""
const query = 'a"<tag>&';
$('result-search').value = query;
render({total:0, counts:{all:0}, filter_stats:{in_scope:3, hidden:{q:3}, rejected:{}}});
assert.ok(summary.innerHTML.includes(esc(query)));
assert.ok(!summary.innerHTML.includes('<tag>'));
assert.ok(!help.innerHTML.includes('<tag>'));
assert.ok(hasButton(summary, 'q'));
""")

    def test_rejected_view_shows_rule_counts_and_can_be_undone(self):
        self.run_js("""
const before = resultQuery();
const filter_stats = {in_scope:6, hidden:{}, rejected:{protocol:1, max_latency:3, other:2}};
render({total:0, counts:{all:6,rejected:6}, filter_stats});
click(help,'rejected');
checkLoad({...before, view:'rejected', offset:0});
render({total:6, counts:{all:6,rejected:6}, filter_stats});
expectHelp('recovery.whyRejected');
assert.ok(help.innerHTML.includes('Latency · 3'));
assert.ok(help.innerHTML.includes('Other rules · 2'));
click(summary,'undo');
checkLoad(before);
""")

    def test_bad_result_warning_distinguishes_empty_scope_and_preserves_filters(self):
        self.run_js("""
const notice=fields['result-read-warning']=panel(),message=fields['result-read-message']=panel();
const retry=fields['result-read-retry']=panel(),backups=fields['result-read-backups']=panel();
const visits=[],showTab=name=>visits.push(name);
fields['backup-list-heading']={focus(){visits.push('focus');},scrollIntoView(){visits.push('scroll');}};
const before=resultQuery();
render({skipped_invalid:3});
assert.ok(!notice.hidden && message.textContent.includes('3'));
assert.ok(help.hidden);
retry.onclick();
checkLoad(before);
backups.onclick();
assert.deepEqual(visits,['help','focus','scroll']);
assert.deepEqual(resultQuery(),before);
render({total:0,skipped_invalid:2,counts:{all:0},filter_stats:{in_scope:0,hidden:{},rejected:{}}});
expectHelp('recovery.unreadable');
assert.ok(!help.innerHTML.includes(t('recovery.emptyCollection')));
render({total:0,skipped_invalid:1,counts:{all:0},filter_stats:{in_scope:7,hidden:{q:7},rejected:{}}});
expectHelp('recovery.filters');
assert.ok(!notice.hidden);
render();
assert.ok(notice.hidden && !message.textContent && !retry.onclick && !backups.onclick);
render({skipped_invalid:'<PRIVATE>'});
assert.ok(notice.hidden && !message.textContent);
""")
