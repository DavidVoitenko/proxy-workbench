"""Exercise the local alerts UI's actual handlers with synthetic state only."""

import json
import shutil
import unittest

from proxy_workbench.base import admission as core
from proxy_workbench.proxies.export import service as exportsvc
from proxy_workbench.web import app as gui
from tests.support import web_support as ws


HARNESS = r"""
const assert = require('node:assert/strict');
const slots = {}, handlers = {}, storage = new Map(), toasts = [], popups = [];
const $ = id => slots[id];
function element(id) {
  slots[id] = {
    dataset: {},
    set innerHTML(html) {
      this.html = html;
      for (const match of html.matchAll(/ id="([^"]+)"/g)) element(match[1]);
    },
    get innerHTML() { return this.html; },
    setAttribute() {}, focus() { document.activeElement = this; }, scrollIntoView() {},
  };
}
element('local-alerts');
element('alerts-indicator');
let lang = 'en', state = {}, currentTab = 'scan';
const document = {addEventListener(key, callback) { handlers[key] = callback; }};
const window = {isSecureContext: true, addEventListener: document.addEventListener};
const localStorage = {
  getItem(key) { return storage.get(key); },
  setItem(key, value) { storage.set(key, value); }
};
const esc = value => String(value).replaceAll('<', '&lt;'), fmt = String;
const toast = (text, error) => toasts.push(text);
const showTab = name => { currentTab = name; handlers['pwb:tab'](); };
function saved() { return JSON.parse([...storage.values()][0]); }
function change(name, checked) {
  const box = $('alerts-' + name);
  assert(!box.disabled);
  box.checked = checked;
  box.onchange();
}
function choose(name, value) {
  const field = $('alerts-' + name);
  assert(!field.disabled);
  field.value = String(value);
  field.onchange();
}
function publish(value) {
  state = value;
  handlers['pwb:state']();
}
function scan(t, n, fields = {}) {
  const generation = 'secret-generation-' + t;
  return {
    running: false, log: 'secret-log', progress: {phase: 'complete', generation},
    job: {id: 'secret-id', action: 'scan', started_at: t - 2, finished_at: t, exit_code: 0},
    export: {
      generation, generated_at: t - 1, published: true, kind: 'published',
      state: n ? 'complete' : 'empty', published_state: n ? 'partial' : 'empty',
      comparison_key: 'a'.repeat(64), scope_candidates: 20, published_checked: 20,
      published_passed: n, checked: 1, available: 1, pending: 0, stop_reason: 'complete',
      ...fields,
    }
  };
}
function enable() {
  publish({running: false, job: {}});
  change('enabled', true);
}
"""


@unittest.skipUnless(shutil.which('node'), 'node is not installed')
class LocalAlertsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.script = ws.panel_script(ws.APP_JS.with_name('alerts.js'))

    def check_js(self, checks, before=''):
        ws.node_ok(HARNESS + before + '\n' + self.script + '\n(async () => {\n' + checks +
                   '\n})().catch(err => {console.error(err); process.exitCode = 1;});')

    def test_opt_in_and_new_completed_checks_only(self):
        self.check_js(r"""
assert.equal($('alerts-enabled').checked, false);
assert.equal($('local-alerts').dataset.enabled, 'false');
publish(scan(10, 5));
publish(scan(20, 6));
assert.equal(storage.size, 0);
change('enabled', true);
assert.equal($('local-alerts').dataset.enabled, 'true');
publish(scan(20, 6));
publish({...scan(30, 7), running: true});
assert.deepEqual(toasts, []);
publish(scan(30, 7));
publish(scan(30, 7));
publish(scan(20, 6));
assert.deepEqual(toasts, ['Check complete. Matching results: 7.']);
for (const action of ['collect', 'export']) {
  const job = scan(action === 'collect' ? 40 : 50, 0);
  job.job.action = action;
  publish(job);
}
const cancelled = scan(60, 0);
cancelled.job.exit_code = 130;
publish(cancelled);
const failed = scan(70, 0);
failed.job.exit_code = 2;
publish(failed);
publish(failed);
assert.deepEqual(saved().entries.map(e => e.kind), ['failed', 'match']);
assert(!JSON.stringify(saved()).includes('secret'));
assert(!JSON.stringify(toasts).includes('secret'));
change('enabled', false);
assert.equal($('local-alerts').dataset.enabled, 'false');
publish(scan(80, 1));
assert.equal(toasts.length, 2);
""")

    def test_threshold_uses_verified_sweep_not_current_availability(self):
        self.check_js(r"""
enable();
change('done', false);
$('alerts-min').value = '0';
$('alerts-min').onchange();
assert.equal(saved().min, 5);
$('alerts-min').value = '4';
$('alerts-min').onchange();
publish(scan(10, 4));
let t = 10;
for (const fields of [
  {pending: 1}, {published_checked: 2}, {published_passed: null}, {published_passed: '0'},
  {state: 'error'}, {stale: true}, {published: false}, {published_state: null},
  {kind: 'diagnostic'}, {stop_reason: 'want_reached'}, {stop_reason: 'recheck_passing'},
  {generated_at: 5}, {generation: 'wrong'}, {scope_candidates: 0, published_checked: 0}
]) publish(scan(t += 10, 0, fields));
assert.equal(saved().entries.length, 0);
publish(scan(t += 10, 0));
publish(scan(t += 10, 3));
publish(scan(t += 10, 8, {pending: 1}));
assert.equal(saved().entries.length, 1);
publish(scan(t += 10, 4));
publish(scan(t += 10, 5));
assert.deepEqual(saved().entries.map(e => [e.kind, e.n, e.min]), [['recovered', 4, 4], ['low', 0, 4]]);
publish(scan(t += 10, 3));
publish(scan(t += 10, 10, {comparison_key: 'b'.repeat(64)}));
assert.equal(saved().entries.length, 3);
""")

    def test_confirmed_totals_without_a_rule_identity_never_claim_recovery(self):
        self.check_js(r"""
enable();
let t = 0;
for (const key of [undefined, null, '', '  ', 'a'.repeat(63), 'z'.repeat(64), {}, 42]) {
  const fields = {comparison_key: key, scope_digest: 'c'.repeat(64)};
  publish(scan(t += 10, 0, fields));
  assert.equal(saved().entries[0].kind, 'low');
  publish(scan(t += 10, 9, fields));
  assert.equal(saved().entries[0].kind, 'match');
}
publish(scan(t += 10, 0));
publish(scan(t += 10, 10, {comparison_key: null}));
publish(scan(t += 10, 10));
assert(!toasts.some(text => text.includes('again')));
""")

    def test_different_scope_or_conditions_never_claim_recovery(self):
        self.check_js(r"""
enable();
let t = 0;
for (const fields of [
  {profile_id: 'secret-profile'}, {profile_revision: 2}, {profile: 'secret'},
  {collection_id: 'secret-list'}, {network_id: 'secret-network'}, {request_profile: 'secret'},
  {request_profile_digest: 'changed'},
  {min_success: .95}, {max_latency: 1200}, {min_anonymity: 'elite'}, {reputation: {strict: true}},
  {comparison_key: 'b'.repeat(64)}, {scope_digest: 'c'.repeat(64)},
]) {
  publish(scan(t += 10, 2));
  publish(scan(t += 10, 9, fields));
  assert.equal(saved().entries[0].kind, 'match');
}
assert(!JSON.stringify(saved()).includes('secret'));
assert(!JSON.stringify(saved()).includes('a'.repeat(64)));
""")

    def test_real_keys_include_policy_changes_omitted_from_scope_digest(self):
        scope = exportsvc.ExportScope(core.Scope('fixture', 'profile', 1))
        keys = [exportsvc._report_comparison_key(
            scope, core.Policy(), exportsvc.ExportOptions(), {}, {}, denylist,
        ) for denylist in ('first', 'second')]
        self.assertNotEqual(*keys)
        self.check_js(r"""
enable();
const first = {scope_digest: digest, comparison_key: keys[0]};
const second = {scope_digest: digest, comparison_key: keys[1]};
publish(scan(10, 2, first));
publish(scan(20, 7, second));
publish(scan(30, 2, second));
publish(scan(40, 7, second));
assert.deepEqual(saved().entries.map(e => e.kind), ['recovered', 'low', 'match', 'low']);
""", before='const [digest, keys] = ' + json.dumps([scope.digest(), keys]) + ';')

    def test_percent_of_all_checked_and_exact_boundary(self):
        self.check_js(r"""
enable();
choose('metric', 'rate');
assert.equal($('alerts-min').max, '100');
choose('min', 29);
const full = {scope_candidates: 100000, published_checked: 100000, checked: 1, top: 1, exported: 1};
publish(scan(10, 28999, full));
assert(toasts[0].includes('28.99%'));
publish(scan(20, 29000, full));
assert(toasts[1].includes('29%'));
publish(scan(30, 0));
publish(scan(40, 6));
assert(toasts[2].includes('0 of 20 matched (0%)'));
assert.deepEqual(saved().entries.map(e => [e.kind, e.checked, e.min]), [
  ['recovered', 20, 29], ['low', 20, 29], ['recovered', 100000, 29], ['low', 100000, 29]
]);
for (const input of ['0', '101', '30.5', '']) {
  choose('min', input);
  assert.equal(saved().minRate, 29);
  assert.equal(Number($('alerts-min').value), 29);
}
choose('min', 100);
publish(scan(50, 19));
publish(scan(60, 20));
assert.equal(saved().entries[0].kind, 'recovered');
assert(toasts.at(-1).includes('100%'));
publish(scan(70, 1, full));
assert(toasts.at(-1).includes('<0.01%'));
""")

    def test_partial_and_selected_results_never_become_percentages(self):
        self.check_js(r"""
enable();
choose('metric', 'rate');
publish(scan(10, 0));
let t = 10;
for (const fields of [
  {selection_requested: 1}, {selection_truncated: 2}, {pending: 2},
  {stop_reason: 'want_reached'}, {stop_reason: 'recheck_passing'},
  {published_checked: 10}, {scope_candidates: 0, published_checked: 0, published_passed: 0},
  {published_passed: 21}, {published_checked: null}, {published_passed: null}
]) {
  publish(scan(t += 10, 17, fields));
  assert.equal(saved().entries[0].kind, 'unknown');
  assert(!toasts.at(-1).includes('%'));
}
publish(scan(t += 10, 10));
assert.equal(saved().entries[0].kind, 'recovered');
""")

    def test_rule_changes_reset_baseline_and_preserve_old_preferences(self):
        self.check_js(r"""
publish({running: false, job: {}});
assert.equal($('alerts-metric').value, 'count');
assert.equal(Number($('alerts-min').value), 7);
assert($('alerts-list').innerHTML.includes('minimum 7.'));
publish(scan(10, 1));
choose('min', 8);
publish(scan(20, 9));
publish(scan(30, 1));
choose('metric', 'rate');
choose('min', 40);
publish(scan(40, 10));
publish(scan(50, 1));
choose('metric', 'count');
assert.equal(Number($('alerts-min').value), 8);
publish(scan(60, 9));
publish(scan(70, 1));
change('limits', false);
assert($('alerts-metric').disabled);
change('limits', true);
publish(scan(80, 9));
choose('metric', 'rate');
assert.equal(Number($('alerts-min').value), 40);
publish(scan(90, 1));
const key = [...storage.keys()][0];
storage.set(key, JSON.stringify({...saved(), minRate: 45}));
handlers.storage({key});
publish(scan(100, 10));
assert(!toasts.some(text => text.includes('again')));
assert($('alerts-list').innerHTML.includes('minimum 40%'));
assert($('alerts-list').innerHTML.includes('minimum 7.'));
lang = 'ru';
handlers['pwb:language']();
assert($('alerts-list').innerHTML.includes('при минимуме 40%'));
""", before=r"""
storage.set('proxy-workbench-alerts-v1', JSON.stringify({
  enabled: true, min: 7, entries: [{at: 4, kind: 'low', n: 1, min: 7}]
}));
""")

    def test_waiting_rounds_and_unknown_totals(self):
        self.check_js(r"""
enable();
const watch = scan(10, 12);
watch.running = true;
delete watch.job.finished_at;
delete watch.job.exit_code;
watch.progress = {phase: 'waiting', generated_at: 9, generation: watch.export.generation};
publish(watch);
publish(watch);
publish(scan(20, 0, {stop_reason: 'stopped', published_state: 'partial'}));
assert.deepEqual(saved().entries.map(e => e.kind), ['unknown', 'match']);
assert(!('n' in saved().entries[0]));
change('failed', false);
const failed = scan(30, 0);
failed.job.exit_code = 1;
publish(failed);
assert.equal(toasts.length, 2);
""")

    def test_published_empty_generation_from_the_real_state_reader(self):
        app = gui.App.__new__(gui.App)
        app._status_cache = (None, 0, None)
        snapshot = gui.Snapshot(gui.SNAPSHOT_OK, generation='secret-generation-10', status={
            'kind': 'published', 'profile': 'fixture', 'generated_at': 9,
            'state': 'empty', 'complete': False, 'stop_reason': 'complete',
            'scope_candidates': 12, 'checked': 12, 'passed': 0, 'pending': 0,
        })
        report = app.export_status(snapshot, now=10)
        self.assertEqual(report['checked'], 0)
        self.assertEqual(report['published_checked'], 12)
        self.check_js(r"""
enable();
publish({...scan(10, 0), export: report});
assert.equal(saved().entries[0].kind, 'low');
assert.equal(saved().entries[0].n, 0);
""", before='const report = ' + json.dumps(report) + ';')

    def test_history_language_and_header_navigation(self):
        self.check_js(r"""
enable();
assert($('alerts-system').disabled);
for (let i=0; i<25; i++) $('alerts-test').onclick();
assert.equal(saved().entries.length, 20);
assert.equal(saved().unread, 20);
$('open-local-alerts').onclick();
assert.equal(currentTab, 'pools');
assert.equal(saved().unread, 0);
assert($('alerts-history').open);
lang = 'ru';
handlers['pwb:language']();
assert($('alerts-list').innerHTML.includes('Тестовое оповещение'));
assert($('alerts-history').open);
assert($('alerts-enabled').checked);
$('alerts-clear').onclick();
assert.deepEqual(saved().entries, []);
assert($('alerts-clear').disabled);
""")

    def test_system_permission_requires_its_own_action_and_degrades(self):
        self.check_js(r"""
enable();
$('alerts-test').onclick();
assert.equal(requests, 0);
assert.equal(popups.length, 0);
await $('alerts-system').onclick();
assert.equal(requests, 1);
publish(scan(10, 6));
assert.equal(popups.length, 1);
assert(!JSON.stringify(popups).includes('secret'));
change('enabled', false);
change('enabled', true);
$('alerts-test').onclick();
assert.equal(popups.length, 1);
await $('alerts-system').onclick();
assert.equal(requests, 1);
broken = true;
$('alerts-test').onclick();
assert.equal(saved().system, false);
assert($('alerts-system').disabled);
assert.equal(toasts.length, 4);
""", before=r"""
let requests = 0, broken = false;
window.Notification = class {
  static permission = 'default';
  static async requestPermission() { requests++; return this.permission = 'granted'; }
  constructor(title, options) {
    if (broken) throw Error('unavailable');
    popups.push(options);
  }
};
""")

    def test_initial_state_cross_tab_dedup_and_denial(self):
        self.check_js(r"""
assert($('alerts-enabled').checked);
publish(scan(10, 0));
assert.equal(toasts.length, 0);
await $('alerts-system').onclick();
assert.equal(saved().system, false);
assert($('alerts-system').disabled);
const key = [...storage.keys()][0];
storage.set(key, JSON.stringify({...saved(), seen: 20}));
handlers.storage({key});
publish(scan(20, 8));
assert.equal(toasts.length, 0);
publish(scan(30, 9));
assert.equal(toasts.length, 1);
storage.clear();
handlers.storage({key: null});
assert.equal($('local-alerts').dataset.enabled, 'false');
""", before=r"""
state = scan(10, 0);
storage.set('proxy-workbench-alerts-v1', JSON.stringify({enabled:true}));
window.Notification = class {
  static permission = 'default';
  static async requestPermission() { return this.permission = 'denied'; }
};
""")

    def test_storage_denied_keeps_local_alerts_working(self):
        self.check_js(r"""
enable();
publish(scan(10, 10));
publish(scan(20, 1));
assert.equal(toasts.length, 2);
assert($('alerts-note').textContent.includes('storage'));
assert($('alerts-list').innerHTML.includes('Below minimum'));
""", before=r"""
localStorage.getItem = localStorage.setItem = () => { throw Error('denied'); };
""")

    def test_late_permission_grant_does_not_reenable_notifications(self):
        self.check_js(r"""
enable();
const attempt = $('alerts-system').onclick();
assert($('alerts-system').disabled);
change('enabled', false);
window.Notification.permission = 'granted';
resolvePermission('granted');
await attempt;
assert.equal(saved().system, false);
assert.equal(saved().enabled, false);
""", before=r"""
let resolvePermission;
window.Notification = class {
  static permission = 'default';
  static requestPermission() { return new Promise(resolve => resolvePermission = resolve); }
};
""")

    def test_invalid_history_and_missing_state_are_safe(self):
        self.check_js(r"""
assert(!$('alerts-list').innerHTML.includes('secret'));
publish({running: false, job: null, progress: null, export: null});
change('enabled', true);
publish({...scan(10, 4), export: null});
assert.equal(saved().entries[0].kind, 'unknown');
assert(!JSON.stringify(saved()).includes('secret'));
lang = 'fr';
handlers['pwb:language']();
assert($('alerts-list').innerHTML.includes('No confirmed total'));
""", before=r"""
storage.set('proxy-workbench-alerts-v1', JSON.stringify({
  enabled: 'yes', entries: [{at: 12, kind: 'secret'}, {at: 13, kind: 'match', n: 'secret'},
                           {at: 14, kind: 'test', log: 'secret'}]
}));
""")
