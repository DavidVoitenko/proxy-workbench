"""Exercise the collection browser with synthetic pages and manual response ordering."""

import shutil
import unittest

from tests.support import web_support as ws


HARNESS = r"""
const assert = require('node:assert/strict');
const document = {createElement: tag => ({tag})};
const fields = {};
for (const name of ['members', 'members-box', 'scope', 'browse', 'page', 'search', 'add', 'input',
                    'add-result', 'name', 'create', 'overlap', 'prev', 'next', 'first', 'last', 'reset']) {
  fields['collection-' + name] = {
    value: '', disabled: false, textContent: '', innerHTML: '',
    querySelector: () => null, querySelectorAll: () => [], appendChild() {},
    setAttribute(name, value) { this[name] = value; }, removeAttribute(name) { delete this[name]; },
  };
}
const $ = id => fields[id] || null;
const box = $('collection-members'), page = $('collection-page');
const prev = $('collection-prev'), next = $('collection-next');
const search = $('collection-search'), overlap = $('collection-overlap');
const browse = $('collection-browse'), scope = $('collection-scope');
const add = $('collection-add'), input = $('collection-input');
overlap.value = 'all';
scope.value = 'saved-scope';
const lang = 'en', fmt = String;
const alerts = [], toast = message => alerts.push(message);

// Fire the debounce callback explicitly so the tests never depend on wall time.
let timerId = 0;
const timers = new Map();
const setTimeout = fn => { timers.set(++timerId, fn); return timerId; };
const clearTimeout = id => timers.delete(id);
function flushSearch() {
  assert.equal(timers.size, 1);
  const [callback] = timers.values();
  timers.clear();
  callback();
}

const requests = [];
const api = (path, body) => new Promise((resolve, reject) => {
  requests.push({path, body, resolve, reject});
});
async function reply(path, body, response) {
  const call = requests.shift();
  assert.equal(call.path, path);
  assert.deepEqual(call.body, body);
  call.resolve(response);
  await new Promise(setImmediate);
}
function request(collection, offset = 0, q = '', overlap = 'all') {
  const call = requests.shift();
  assert.ok(call, 'expected a members request');
  assert.equal(call.body, undefined);
  const url = new URL(call.path, 'http://localhost');
  assert.equal(url.pathname, '/api/collections/members');
  for (const [key, value] of Object.entries({collection, limit: 50, offset, q, overlap})) {
    assert.equal(url.searchParams.get(key), String(value), key);
  }
  return {
    async answer(total, matched = total, actualOffset = offset, rows) {
      const members = rows ?? Array.from({length: Math.min(50, matched - actualOffset)}, (_, i) => ({
        proxy: '192.0.2.' + (actualOffset + i + 1) + ':8080', origin: 'sample', collections: [collection]
      }));
      call.resolve({collection, limit: 50, offset: actualOffset, members, total, matched});
      await new Promise(setImmediate);
    },
    reject: call.reject,
  };
}
function checkPage(start, end, matched, total = matched) {
  const range = t('col.range', {start, end, matched, total});
  assert.notEqual(range, 'col.range');
  assert.ok(page.textContent.includes(range), page.textContent);
  assert.equal(prev.disabled, start === 1);
  assert.equal(next.disabled, end === matched);
}
"""


@unittest.skipUnless(shutil.which("node"), "node is not installed")
class CollectionBrowserTests(unittest.TestCase):
    def run_js(self, checks):
        source = ws.APP_JS.read_text(encoding="utf-8")
        script = (HARNESS
                  + ws.js_slice("const messages = {", "const LANGS = [", source)
                  + ws.js_slice("function t(key, values={})", "const maintenanceErrorKeys", source)
                  + ws.js_slice("const esc = value", "const animatedNumbersMap", source)
                  + ws.js_slice("const collectionsState =", "// Service catalog:", source))
        self.assertEqual(ws.node_ok(script + """
(async () => {
  setupCollectionListeners();
""" + checks + """
  assert.equal(requests.length, 0, 'unexpected additional request');
  process.stdout.write('done');
})().catch(error => { console.error(error); process.exitCode = 1; });
"""), "done")

    def test_paging_uses_the_offset_returned_after_members_were_removed(self):
        self.run_js(r"""
loadCollectionMembers('mine');
await request('mine').answer(105);
checkPage(1, 50, 105);
assert.match(box.innerHTML, /192\.0\.2\.50:8080/);
next.onclick();
await request('mine', 50).answer(105);
checkPage(51, 100, 105);
assert.doesNotMatch(box.innerHTML, /192\.0\.2\.1:8080/);
next.onclick();
// The last page disappeared while this request was in flight.
await request('mine', 100).answer(93, 93, 50);
checkPage(51, 93, 93);
assert.match(box.innerHTML, /192\.0\.2\.93:8080/);
prev.onclick();
await request('mine').answer(93);
checkPage(1, 50, 93);
""")

    def test_last_page_uses_filtered_count_even_for_exact_multiples(self):
        self.run_js("""
loadCollectionMembers('mine');
await request('mine').answer(213);
overlap.value = 'unique';
overlap.onchange();
await request('mine', 0, '', 'unique').answer(213, 150);
const first = $('collection-first'), last = $('collection-last');
assert.ok(first.disabled && !last.disabled);
last.onclick();
await request('mine', 100, '', 'unique').answer(213, 150);
checkPage(101, 150, 150, 213);
assert.ok(!first.disabled && last.disabled);
first.onclick();
await request('mine', 0, '', 'unique').answer(213, 150);
checkPage(1, 50, 150, 213);
""")

    def test_debounced_search_overlap_and_reset_restart_paging(self):
        self.run_js(r"""
loadCollectionMembers('mine');
await request('mine').answer(180);
next.onclick();
await request('mine', 50).answer(180);
const term = 'тест + & #';
search.value = 'т';
search.oninput();
search.value = term;
search.oninput();
assert.equal(requests.length, 0);
flushSearch();
await request('mine', 0, term).answer(180, 90);
checkPage(1, 50, 90, 180);
next.onclick();
await request('mine', 50, term).answer(180, 90);
checkPage(51, 90, 90, 180);
overlap.value = 'shared';
overlap.onchange();
await request('mine', 0, term, 'shared').answer(180, 60);
checkPage(1, 50, 60, 180);
overlap.value = 'unique';
overlap.onchange();
await request('mine', 0, term, 'unique').answer(180, 30);
checkPage(1, 30, 30, 180);
$('collection-reset').onclick();
assert.equal(search.value, '');
assert.equal(overlap.value, 'all');
await request('mine').answer(180);
checkPage(1, 50, 180);
""")

    def test_switch_preserves_scope_and_ignores_late_page_and_error(self):
        self.run_js(r"""
const first = loadCollectionMembers('old');
const stale = request('old');
const second = loadCollectionMembers('older');
const error = request('older');
browse.value = 'current';
browse.onchange();
await request('current').answer(52);
checkPage(1, 50, 52);
const visible = () => [box.innerHTML, page.textContent, prev.disabled, next.disabled, browse.value];
const current = visible();
await stale.answer(1);
await first;
assert.deepEqual(visible(), current);
error.reject(new Error('old problem'));
await second;
assert.deepEqual(visible(), current);
assert.deepEqual(alerts, []);
assert.equal(scope.value, 'saved-scope');
next.onclick();
await request('current', 50).answer(52);
checkPage(51, 52, 52);
""")

    def test_no_matches_and_empty_collection_have_distinct_messages(self):
        self.run_js(r"""
loadCollectionMembers('mine');
await request('mine').answer(65);
overlap.value = 'shared';
overlap.onchange();
await request('mine', 0, '', 'shared').answer(65, 0);
assert.ok(box.innerHTML.includes(t('col.noMatches')));
assert.doesNotMatch(box.innerHTML, /data-collection-remove/);
assert.ok(prev.disabled && next.disabled);
$('collection-reset').onclick();
await request('mine').answer(0);
assert.ok(box.innerHTML.includes(t('col.membersEmpty')));
assert.ok(!box.innerHTML.includes(t('col.noMatches')));
assert.ok(prev.disabled && next.disabled);
""")

    def test_create_opens_only_the_new_list_without_changing_scan_scope(self):
        self.run_js("""
const view = {collections: [{id: 'mine'}, {id: 'saved-scope'}], selected: 'saved-scope'};
renderCollections(view);
browse.value = 'mine';
browse.onchange();
await request('mine').answer(80);
next.onclick();
await request('mine', 50).answer(80);
$('collection-name').value = 'New list';
const creating = $('collection-create').onclick();
await reply('/api/collections', {name: 'New list'}, {collection: 'fresh', name: 'New list'});
await reply('/api/collections', undefined, {
  ...view, collections: [...view.collections, {id: 'fresh', name: 'New list'}]
});
await request('fresh').answer(0);
await creating;
assert.equal($('collection-name').value, '');
assert.equal(browse.value, 'fresh');
assert.equal(scope.value, 'saved-scope');
assert.ok(box.innerHTML.includes(t('col.membersEmpty')));
""")

    def test_add_targets_the_browsed_collection_and_refreshes_current_page_once(self):
        self.run_js("""
const view = {collections: [{id: 'mine'}, {id: 'saved-scope'}], selected: 'saved-scope'};
renderCollections(view);
browse.value = 'mine';
browse.onchange();
await request('mine').answer(80);
next.onclick();
await request('mine', 50).answer(80);
input.value = '192.0.2.81:8080';
const adding = add.onclick();
assert.ok(add.disabled);
await reply('/api/collections/members', {collection: 'mine', proxies: input.value, include_members: false},
            {added: 1});
await reply('/api/collections', undefined, view);
await request('mine', 50).answer(81);
await adding;
checkPage(51, 81, 81);
assert.equal(scope.value, 'saved-scope');
assert.equal(browse.value, 'mine');
assert.equal(input.value, '');
assert.ok(!add.disabled);
assert.deepEqual(alerts, []);
""")

    def test_pending_add_does_not_clear_new_input_or_switch_the_list_back(self):
        self.run_js("""
const view = {collections: [{id: 'mine'}, {id: 'other'}, {id: 'saved-scope'}], selected: 'saved-scope'};
renderCollections(view);
loadCollectionMembers('mine');
await request('mine').answer(1);
const proxies = input.value = '192.0.2.2:8080';
const adding = add.onclick();
browse.value = 'other';
browse.onchange();
input.value = '192.0.2.3:8080';
await reply('/api/collections/members', {collection: 'mine', proxies, include_members: false}, {added: 1});
await request('other').answer(3);
await reply('/api/collections', undefined, view);
await request('other').answer(3);
await adding;
assert.equal(browse.value, 'other');
assert.equal(scope.value, 'saved-scope');
assert.equal(input.value, '192.0.2.3:8080');
assert.equal($('collection-add-result').innerHTML, '');
assert.ok(!add.disabled);
""")

    def test_member_fields_and_current_error_are_escaped(self):
        self.run_js(r"""
const id = 'x&"<group>';
const otherName = 'x&"<other>';
renderCollections({collections: [{id}, {id: 'other', name: otherName}]});
const row = {proxy: '192.0.2.1:8080"<proxy>', origin: '<origin>&', collections: [id, 'other']};
loadCollectionMembers(id);
await request(id).answer(1, 1, 0, [row]);
assert.ok(!box.innerHTML.includes(id));
for (const value of [row.proxy, row.origin, otherName]) {
  assert.ok(box.innerHTML.includes(esc(value)));
  assert.ok(!box.innerHTML.includes(value));
}
const pending = loadCollectionMembers(id);
request(id).reject(new Error('<problem>&'));
await pending;
assert.ok(box.innerHTML.includes('&lt;problem&gt;&amp;'));
assert.doesNotMatch(box.innerHTML, /<problem>|data-collection-remove/);
""")

    def test_pasted_addresses_stay_with_their_own_collection_until_submitted(self):
        self.run_js("""
loadCollectionMembers('mine');
await request('mine').answer(1);
input.value = '192.0.2.10:1080';
loadCollectionMembers('other');
await request('other').answer(2);
assert.equal(input.value, '');
input.value = '192.0.2.20:1080';
loadCollectionMembers('mine');
await request('mine').answer(1);
assert.equal(input.value, '192.0.2.10:1080');
loadCollectionMembers('other');
await request('other').answer(2);
assert.equal(input.value, '192.0.2.20:1080');
assert.equal(scope.value, 'saved-scope');
""")

    def test_open_compared_member_preserves_other_list_draft_and_scope(self):
        self.run_js("""
loadCollectionMembers('first');
await request('first').answer(2);
input.value = '192.0.2.10:1080';
overlap.value = 'unique';
const address='http://[2001:db8::1]:8000';
loadCollectionMembers('second',0,address);
await request('second',0,address).answer(54,1);
assert.equal(search.value,address);
assert.equal(overlap.value,'all');
assert.equal(input.value,'');
assert.equal(scope.value,'saved-scope');
loadCollectionMembers('first');
await request('first').answer(2);
assert.equal(input.value,'192.0.2.10:1080');
""")
