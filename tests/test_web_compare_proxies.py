"""Exercise the comparison entry point against synthetic saved results, offline."""
import json
import unittest

from tests import web_support as ws


def run_compare(script):
    proxies = [f'http://192.0.2.{i}:8080' for i in range(1, 7)]
    rows = [dict(ws.measurement(proxy, now=2000), age_seconds=60, generation='snapshot-1')
            for proxy in proxies]
    ws.node_ok("""
const assert = require('node:assert/strict');
const rows = """ + json.dumps(rows) + """;
const proxies = rows.map(r => r.proxy);
const selectedProxies = new Set();
const resultState = {digest:'scope-1', selectionScope:'scope-1'};
const resultData = {rows, generation:rows[0].generation, profile:rows[0].profile_id};
const resultTargets = [{name:'A <script>'}, {name:'B'}];
let lang = 'en';
const fmt = String, ms = n => n + ' ms', t = key => key;
""" + ws.js_slice('const esc = value', 'const animatedNumbersMap') + """
const node = id => ({id, events:{}, addEventListener(name, fn) { this.events[name] = fn; },
                     setAttribute(name, value) { this[name] = value; }});
const document = node('document'), elements = new Map();
function $(id) {
  if (!elements.has(id)) elements.set(id, node(id));
  return elements.get(id);
}
const button = $('compare-selected'), dialog = $('compare-dialog'), scroll = $('compare-scroll');
dialog.showModal = () => { dialog.open = true; };
dialog.close = () => { dialog.open = false; dialog.events.close(); };
function select(list) {
  selectedProxies.clear();
  list.forEach(proxy => selectedProxies.add(proxy));
  document.events['pwb:selection']();
}
const calls = [];
let detail = i => rows[i];
function api(path, body) {
  assert.equal(body, undefined);
  const i = proxies.findIndex(proxy => path === '/api/result-detail?proxy=' + encodeURIComponent(proxy));
  assert.notEqual(i, -1);
  calls.push(i);
  return detail(i);
}
""" + ws.APP_JS.with_name('compare.js').read_text(encoding='utf-8') + """
(async () => {
""" + script + """
})().catch(err => { console.error(err); process.exitCode = 1; });
""")


class CompareProxiesTests(unittest.TestCase):
    def test_reference_switch_changes_signs_without_fetching_again(self):
        run_compare("""
Object.assign(rows[0], {successes:1,requests:3,latency_ms:0,jitter_ms:4.15,age_seconds:70,
  history:{passes:2,checks:4}, samples:[{target:0,ok:true,ms:28}]});
Object.assign(rows[1], {successes:2,requests:3,latency_ms:20.25,jitter_ms:1.05,age_seconds:60,
  history:{passes:4,checks:8}, samples:[{target:0,ok:true,ms:22}, {target:0,ok:false}]});
select([proxies[1], proxies[0]]);
await button.onclick();
const base = $('compare-baseline'), diff = $('compare-differences');
const original = scroll.innerHTML;
assert.equal(base.value, '');
assert.ok(!diff.checked);
assert.ok(base.innerHTML.includes(proxies[0]) && base.innerHTML.includes(proxies[1]));
assert.ok(!base.innerHTML.includes(proxies[2]));
base.value = proxies[0];
base.onchange();
const html = scroll.innerHTML;
assert.ok(html.includes(proxies[0] + '</bdi><small>Reference proxy</small>'));
assert.ok(html.includes('+20.25 ms') && html.includes('−3.1 ms'));
assert.ok(html.includes('−10 unit.sec'));
assert.ok(html.includes('+33.3 pp') && html.includes('−50 pp'));
assert.ok(html.includes('Passed +2 · Total +4') && html.includes('22 ms (−6 ms)'));
assert.doesNotMatch(html, /NaN|undefined|3[.]09999|−0 ms/);
base.value = proxies[1];
base.onchange();
assert.ok(scroll.innerHTML.includes('−20.25 ms') && scroll.innerHTML.includes('+3.1 ms'));
assert.ok(scroll.innerHTML.includes('−33.3 pp') && scroll.innerHTML.includes('+50 pp'));
assert.ok(scroll.innerHTML.includes('28 ms (+6 ms)'));
base.value = '';
base.onchange();
assert.equal(scroll.innerHTML, original);
assert.deepEqual(calls, [1,0]);
""")

    def test_differences_include_missing_data_and_service_medians_but_never_fake_deltas(self):
        run_compare("""
Object.assign(rows[0], {latency_ms:null, history:null, age_seconds:null,
  samples:[{target:0,ok:true,ms:0}, {target:1,ok:false}]});
Object.assign(rows[1], {latency_ms:0, history:{passes:0,checks:3}, age_seconds:0,
  samples:[{target:0,ok:true,ms:20}, {target:1,ok:false}]});
select(proxies.slice(0, 2));
await button.onclick();
const base = $('compare-baseline'), diff = $('compare-differences');
base.value = proxies[0];
base.onchange();
diff.checked = true;
diff.onchange();
const html = scroll.innerHTML;
assert.ok(html.includes('col.latency</th><td>—</td><td>0 ms</td>'));
assert.ok(html.includes('col.age</th><td>—</td><td>0 unit.sec</td>'));
assert.ok(html.includes('0/3 · 0%</td>'));
assert.ok(html.includes('20 ms (+20 ms)'));
assert.doesNotMatch(html, /col.jitter|2[.] B|Last check|NaN|undefined/);
lang = 'ru';
document.events['pwb:language']();
assert.equal(base.value, proxies[0]);
assert.ok(diff.checked && !scroll.innerHTML.includes('col.jitter'));
assert.match(scroll.innerHTML, /Опорный прокси|Успешные проверки/);
assert.match($('compare-status').textContent, /процентных пунктах/);
assert.equal($('compare-differences-label').textContent, 'Только различия');
assert.deepEqual(calls, [0,1]);
""")

    def test_no_differences_reversible_and_controls_bound_to_active_selection(self):
        run_compare("""
select(proxies.slice(0, 2));
await button.onclick();
const base = $('compare-baseline'), diff = $('compare-differences');
assert.ok(!document.hidden && !$('compare-controls').hidden);
base.value = proxies[0];
base.onchange();
diff.checked = true;
diff.onchange();
assert.ok(scroll.hidden && !scroll.innerHTML);
assert.match($('compare-status').textContent, /No differences/);
assert.ok(!$('compare-controls').hidden);
diff.checked = false;
diff.onchange();
assert.ok(!scroll.hidden && scroll.innerHTML.includes('col.latency'));
diff.checked = true;
diff.onchange();
resultState.digest = 'scope-2';
base.onchange();
assert.ok($('compare-controls').hidden && !base.innerHTML && !scroll.innerHTML);
assert.match($('compare-status').textContent, /changed/);
dialog.close();
resultState.selectionScope = 'scope-2';
select(proxies.slice(2,4));
await button.onclick();
assert.equal(base.value, '');
assert.ok(!diff.checked && !scroll.hidden && !base.innerHTML.includes(proxies[0]));
assert.deepEqual(calls, [0,1,2,3]);
""")

    def test_only_selected_rows_in_order_and_no_new_checks(self):
        run_compare("""
assert.ok(button.hidden);
for (const n of [0, 1, 6]) {
  select(proxies.slice(0, n));
  assert.ok(button.disabled);
  await button.onclick();
}
assert.deepEqual(calls, []);
select([proxies[4], proxies[2]]);
resultData.rows = rows.slice(0, 2);
select([proxies[4], proxies[2], proxies[1]]);
assert.ok(!button.hidden && !button.disabled);
await button.onclick();
assert.deepEqual(calls, [4,2,1]);
assert.ok(dialog.open);
const html = scroll.innerHTML;
assert.ok(html.includes(proxies[4]) && html.indexOf(proxies[4]) < html.indexOf(proxies[2]));
assert.ok(!html.includes(proxies[0]));
assert.match(html, /A &lt;script&gt;/);
assert.doesNotMatch(html, /<script>/);
lang = 'ru';
document.events['pwb:language']();
assert.match(button.textContent, /Сравнить/);
assert.match(scroll.innerHTML, /Успешные проверки/);
assert.deepEqual(calls, [4,2,1]);
$('compare-close').onclick();
assert.equal(scroll.innerHTML, '');
resultData.rows = rows;
select(proxies.slice(0, 5));
await button.onclick();
assert.deepEqual(calls.slice(3), [0,1,2,3,4]);
assert.equal((scroll.innerHTML.match(/<bdi>/g) || []).length, 5);
""")

    def test_observed_zero_missing_history_ties_and_per_service_stats(self):
        run_compare("""
Object.assign(rows[0], {latency_ms:0, jitter_ms:0, age_seconds:0, history:{passes:0, checks:4},
  samples:[{target:0,ok:true,ms:0}, {target:0,ok:false,ms:9000}, {target:1,ok:false}],
  recent_checks:[{passed:true,latency_ms:30}, {passed:true,latency_ms:50}, {passed:false,latency_ms:9000}]});
Object.assign(rows[1], {latency_ms:null, jitter_ms:0, age_seconds:null, history:{passes:5, checks:1},
  samples:[], recent_checks:[], requests:0, successes:0});
Object.assign(rows[2], {latency_ms:501, jitter_ms:null, time_state:'time_expired', history:{passes:1, checks:4}});
select(proxies.slice(0,3));
await button.onclick();
const html = scroll.innerHTML;
assert.doesNotMatch(html, /NaN|undefined|9000|0\\/0|5\\/1/);
assert.match(html, /<strong[^>]*>0 ms<\\/strong><\\/td><td>—<\\/td><td>501 ms/);
assert.match(html, /col.jitter<\\/th><td>0 ms<\\/td><td>0 ms<\\/td><td>—/);
assert.match(html, /0 unit.sec/);
assert.match(html, /view.stale/);
assert.ok(html.includes('0/4 · 0%') && html.includes('1/4 · 25%'));
assert.ok(html.includes('2/3 · 66.7%') && html.includes('40 ms'));
assert.ok(html.includes('1/2 · 50%') && html.includes('<small>0 ms</small>'));
assert.ok(html.includes('0/1 · 0%<small>—</small></td><td>—</td>'));
""")

    def test_stale_responses_cannot_replace_reopened_dialog_or_new_selection(self):
        run_compare("""
select(proxies.slice(0, 2));
let resolve;
detail = i => i === 0 ? new Promise(done => resolve = done) : rows[i];
const old = button.onclick();
dialog.close();
select(proxies.slice(2, 4));
await button.onclick();
const current = scroll.innerHTML;
assert.ok(current.includes(proxies[2]));
resolve(rows[0]);
await old;
assert.equal(scroll.innerHTML, current);
resultState.digest = 'next';
document.events['pwb:selection']();
assert.ok(scroll.hidden && !scroll.innerHTML);
dialog.close();
resultState.selectionScope = 'next';
select(proxies.slice(0, 2));
const pending = button.onclick();
select(proxies.slice(1, 3));
select(proxies.slice(0, 2));
resolve(rows[0]);
await pending;
assert.ok(scroll.hidden && !scroll.innerHTML);
""")

    def test_last_verdict_and_untried_service_after_early_stop(self):
        run_compare("""
Object.assign(rows[0], {history:{passes:2,checks:2,last_ok:rows[0].checked_at}, min_target_reliability:0.75});
Object.assign(rows[1], {aborted:true, history:{passes:0,checks:1,last_ok:null},
  successes:0, requests:1, samples:[{target:0,ok:false}], min_target_reliability:0});
Object.assign(rows[2], {history:{passes:1,checks:2}, recent_checks:[{checked_at:1700,passed:true}],
  requests:null, successes:null, reliability:0, min_target_reliability:null});
select(proxies.slice(0, 3));
await button.onclick();
const html = scroll.innerHTML;
assert.ok(html.includes('Last check</th><td>details.success</td><td>view.failed</td><td>—'));
assert.ok(html.includes('Lowest service success rate</th><td>75%</td><td>—</td><td>—'));
assert.ok(html.includes('0/1 · 0%</td><td>0%</td>'));
assert.ok(html.includes('Stopped early'));
""")

    def test_no_partial_data_on_mismatched_response_or_failed_read(self):
        run_compare("""
select(proxies.slice(0, 2));
for (const change of [{proxy:proxies[0]}, {generation:'snapshot-2'}, {checked_at:123},
                      {access_revision:3}, {network_id:'other'}]) {
  detail = i => i ? {...rows[i], ...change} : rows[i];
  await button.onclick();
  assert.ok(scroll.hidden && !scroll.innerHTML);
  assert.match($('compare-status').textContent, /changed/);
  dialog.close();
}
detail = i => i ? Promise.reject(new Error('private error')) : rows[i];
await button.onclick();
assert.ok(scroll.hidden && !scroll.innerHTML);
assert.doesNotMatch($('compare-status').textContent, /private error/);
dialog.close();
detail = i => rows[i];
rows[1].collection_id = 'unrelated';
select(proxies.slice(0, 2));
await button.onclick();
assert.ok(scroll.hidden && !scroll.innerHTML);
assert.match($('compare-status').textContent, /collection/);
""")
