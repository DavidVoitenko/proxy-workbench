"""Results, sources and schedules on the pages: what a person sees after a click. The page's own code runs in Node."""
import shutil
import unittest

from proxy_workbench.integrations.telegram import profile
from tests.support import web_support as ws

UI = ws.APP_JS.parent
PRELUDE = r"""
const assert = require('node:assert/strict');
const nodes = {};
const $ = id => nodes[id] ??= {id, value: '', textContent: '', innerHTML: '', hidden: false, disabled: false, style: {}, children: [],
  classList: {add() {}, remove() {}, toggle() {}}, setAttribute() {}, querySelectorAll: () => [], querySelector: () => null};
const esc = text => String(text ?? '').replace(/[&<>"']/g, c => '&#' + c.charCodeAt() + ';');
const fmt = String;
const t = (key, values = {}) => key + Object.values(values).map(value => ' ' + value).join('');
const toasts = [], toast = (text, bad) => toasts.push([text, Boolean(bad)]);
let lang = 'en', state = {};
const requests = [];        // Each answer is given by hand, so that a slow one can come last.
let api = path => new Promise((resolve, reject) => requests.push({path, resolve, reject}));
const settled = () => new Promise(done => setImmediate(done));
"""


@unittest.skipUnless(shutil.which('node'), 'Node is needed')
class PageTests(unittest.TestCase):
    def run_page(self, *parts):
        return ws.node_ok(PRELUDE + '\n'.join(parts[:-1]) + '\n(async () => {' + parts[-1]
                          + '})().catch(error => { console.error(error); process.exitCode = 1; });')

    def test_the_table_of_countries_shows_a_flag_and_not_its_code(self):
        self.run_page(r"""
const getCountryName = code => 'Name of ' + code, getCountryFlag = () => '<span class="flag"><svg></svg></span>';
const resultState = {}, offset = 0;
""", ws.js_slice('const regionBuckets =', 'function regionCsv('), r"""
$('region-details').open = true;
$('region-order').value = 'total';
renderCountryDistribution({total: 3, regions: [{country: 'AA', total: 2}, {country: '', total: 1}]});
const html = $('region-table').innerHTML;
assert.match(html, /<span class="flag"><svg><\/svg><\/span> AA · Name of AA<\/button>/);
assert.match(html, /aria-label="regions.show AA · Name of AA"/);
""")

    def test_the_countries_of_a_check_reach_the_chips_of_the_results(self):
        self.run_page(r"""
const shown = [], countriesComboboxInstance = {syncFromInput: () => shown.push('check')};
const resultCountryComboboxInstance = {syncFromInput: () => shown.push('results ' + $('result-country').value)};
""", ws.js_slice('let isSyncingFilters = false;', "if ($('refresh-results')"), r"""
$('countries').value = 'DE, NL';
syncScanToResults('countries');
assert.deepEqual(shown, ['results DE, NL']);
""")

    def test_a_time_ahead_is_not_shown_as_just_now(self):
        self.run_page(ws.js_slice('function humanWhen(stamp)', "if ($('clear-data'))"), r"""
const now = Date.now();
Date.now = () => now;
const at = (seconds, code = 'en') => { lang = code; return humanWhen(now / 1000 + seconds).replace('keys.usedAgo ', ''); };
assert.deepEqual([at(5 * 3600 + 60), at(30 * 86400 - 60), at(-5 * 60), at(-2 * 86400), at(-3)],
  ['in 5 hr.', 'in 30 days', '5 min. ago', '2 days ago', 'now']);
assert.deepEqual([at(5 * 3600 + 60, 'ru'), at(-5 * 60, 'ru'), humanWhen(0)], ['через 5 ч', '5 мин. назад', '']);
""")

    def test_addresses_that_were_pasted_wait_for_their_list(self):
        self.run_page(r"""
const collectionsState = {items: [], detailId: null, offset: 0, matched: 0, memberLimit: 50, request: 0, drafts: new Map()};
api = async () => ({members: [], offset: 0, matched: 0, total: 0});
""", ws.js_slice('function setCollectionBusy(busy)', 'async function removeCollectionMember('), r"""
await loadCollectionMembers('mine');
$('collection-input').value = '198.51.100.1:8080';
await loadCollectionMembers('');
assert.equal($('collection-input').value, '');
await loadCollectionMembers('mine');
assert.equal($('collection-input').value, '198.51.100.1:8080');
""")

    def test_the_export_takes_the_list_on_the_screen(self):
        self.run_page(r"""
const sent = [], resultState = {countryRules: {}}, settings = {};
api = async (path, body) => { sent.push(body.settings.collection); return {id: 'job'}; };
const getSettings = () => ({collection: 'of-the-check'});
const activeQuickFilter = () => '', isAttemptFilter = () => false, resultHostingFilter = () => '', personalResultFilters = () => ({});
const setBusy = () => {}, poll = async () => {};
""", ws.js_slice('async function start(action, selection=null)', 'function setBusy(active)'), r"""
$('result-collection').value = 'mine';
await start('export');
$('result-collection').value = '';
await start('export');
assert.deepEqual(sent, ['mine', 'of-the-check']);
""")

    def test_an_empty_pool_is_still_named_after_the_options_were_read_again(self):
        self.run_page(r"""
let reply;
api = async path => path.endsWith('/config') ? reply : {bindings: {pool_id: 'team'}};
const poll = async () => {}, fillSelect = () => {}, Option = function () {};
state = {gateway: {}};
$('gwb-pool').add = () => {};
""", ws.js_slice('async function loadGatewayOptions()', '// API keys'), r"""
setupGatewayBindingListeners();
const note = async answer => { reply = answer; await $('gwb-apply').onclick(); return $('gwb-note').textContent; };
assert.equal(await note({applied: {rows: 0}, empty: true}), 'gwb.emptyNote');
assert.equal(await note({applied: {rows: 4}}), 'gwb.appliedNote 4');
assert.match(await note({applied: null, restarted: true}), /^gwb.applied/);
assert.deepEqual(toasts.filter(row => row[1]), []);
""")

    def test_a_list_that_was_refused_can_be_chosen_again(self):
        self.run_page(r"""
const window = {addEventListener() {}}, document = {querySelector: () => null}, updateCodeEditors = () => {};
""", ws.js_slice('async function loadListFile(file)', '// Global safeguards:'), r"""
const choose = async file => { const input = {files: [file], value: 'list.txt'}; await $('import-file').onchange({target: input}); return input.value; };
assert.equal(await choose({size: 20_000_001}), '');
assert.equal(await choose({size: 9, text: async () => { throw new Error('The disk is gone'); }}), '');
assert.deepEqual(toasts, [['error.fileTooLarge', true], ['The disk is gone', true]]);
await choose({size: 9, text: async () => 'a:1\nb:2\n'});
assert.equal($('proxies').value, 'a:1\nb:2\n');
""")
        for size in ('20 MB', '20 МБ'):
            self.assertRegex(ws.APP_JS.read_text(encoding='utf-8'), f"'error.fileTooLarge': '.* {size}")

    def test_the_link_for_telegram_carries_the_password_of_the_gateway(self):
        for address, host in (('127.0.0.1:8899', '127.0.0.1'), ('192.168.1.20:8899', '192.168.1.20')):
            link = self.run_page('const value = {gateway: {address: ' + repr(address) + ", username: 'workbench', password: 'a+b/c=d&1'}};",
                                 ws.js_slice("    const rawAddress = String(value.gateway.address || '');", "    if ($('telegram-gateway')) $('telegram-gateway').href"),
                                 'process.stdout.write(tgUrl);')
            entry = profile._socks_link(link)
            self.assertEqual((entry.endpoint.host, entry.endpoint.port), (host, 8899))
            self.assertEqual((entry.username, entry.password), ('workbench', 'a+b/c=d&1'))

    def test_a_slow_answer_does_not_replace_what_was_opened_after_it(self):
        text = (UI / 'pools.js').read_text(encoding='utf-8')
        self.run_page(r"""
const poolsState = {selected: null}, poolPhases = () => '', runPoolAction = () => {}, humanWhen = () => '';
""", ws.js_slice('async function selectPool(poolId)', 'async function runPoolAction(', text), r"""
const both = [selectPool('slow'), selectPool('quick')];
requests[1].resolve({status: {}, members: [{endpoint_id: 'of-quick'}]});
await settled();
requests[0].resolve({status: {}, members: [{endpoint_id: 'of-slow'}]});
await Promise.all(both);
assert.match($('pool-members').innerHTML, /of-quick/);
""")
        text = (UI / 'source-catalog.js').read_text(encoding='utf-8')
        self.run_page(r"""
let catalogDetailId = null;
const applyI18n = () => {}, relativeAge = String, safeCatalogUrl = String;
""", ws.js_slice('async function loadCatalogDetail(sourceId)', 'function previewHtml(row)', text), r"""
const both = [loadCatalogDetail('slow'), loadCatalogDetail('quick'), loadCatalogDetail('late')];
catalogDetailId = 'quick';
requests[1].resolve({name: 'Of quick'});
await settled();
requests[0].resolve({name: 'Of slow'});
requests[2].reject(new Error('Of late'));
await Promise.all(both);
assert.match($('catalog-detail').innerHTML, /Of quick/);
""")

    def test_a_source_that_rests_names_the_time_of_its_next_try(self):
        text = (UI / 'source-catalog.js').read_text(encoding='utf-8')
        self.run_page(ws.js_slice('function transportCell(runtime)', 'function safeCatalogUrl(', text), r"""
const until = Math.round(Date.now() / 1000) + 7200;
assert.ok(transportCell({last_attempt_at: 1, backoff_until: until}).includes('cat.backoff ' + new Date(until * 1000).toLocaleString('en')));
""")

    def test_the_arrow_keys_reach_every_column_of_the_results(self):
        page = (UI / 'index.html').read_text(encoding='utf-8')
        self.assertRegex(page, r'<div class="table-wrap" tabindex="0">\s*<table class="results-table" id="result-table"')

    def test_the_sources_follow_the_last_filter(self):
        self.run_page(r"""
let catalogTimer = null, catalogRevision = 0;
const shown = [], renderCatalog = view => shown.push(view), catalogQuery = () => '';
""", ws.js_slice('async function reloadCatalog()', 'function catalogToggle('), r"""
const both = [reloadCatalog(), reloadCatalog()];
requests[1].resolve('new filter');
await settled();
requests[0].resolve('old filter');
await Promise.all(both);
assert.deepEqual(shown, ['new filter']);
""")

    def test_the_export_of_chosen_rows_takes_the_list_on_the_screen(self):
        self.run_page(r"""
const sent = [], resultState = {digest: 'x'}, resultQuery = () => ({collection: 'mine'});
api = async (path, body) => { sent.push(body.settings.collection); return {count: 1}; };
const currentSettingsPayload = async () => ({collection: 'of-the-check'}), loadResults = () => {};
""", ws.js_slice('async function bulkAction(op, extra={})', '\n}\n') + '\n}', r"""
await bulkAction('export', {scope: 'selected', proxies: ['http://198.51.100.1:8080']});
assert.deepEqual(sent, ['mine']);
""")

    def test_telegram_after_the_quick_start_unfolds_its_button(self):
        text = (UI / 'quick-start.js').read_text(encoding='utf-8')
        self.run_page(r"""
const pressed = {}, shown = [], showTab = tab => shown.push(tab), downloadFile = () => shown.push('file'), job = {telegram: true};
$('quick-connect').addEventListener = (kind, call) => { pressed[kind] = call; };
const fold = {open: false, parentElement: {closest: () => null}}, document = {querySelector: () => null};
Object.assign($('gw-tg-link'), {hasAttribute: () => true, closest: () => fold, focus: () => shown.push('focus ' + fold.open), scrollIntoView() {}});
""", ws.js_slice("  $('quick-connect').addEventListener('click'", "  document.addEventListener('pwb:language', translate);", text), r"""
pressed.click();
assert.deepEqual(shown, ['gateway', 'focus true']);
""")

    def test_large_proxy_list_caps_editor_gutter_while_keeping_exact_line_count(self):
        self.run_page(r"""
const listeners = {};
const mk = id => {
  const node = $(id);
  node.addEventListener = (name, fn) => { listeners[id + ':' + name] = fn; };
  return node;
};
for (const id of ['sources', 'sources-gutter', 'sources-line-count', 'proxies', 'proxies-gutter', 'proxies-line-count']) mk(id);
const timers = [];
const setTimeout = fn => { timers.push(fn); return timers.length; };
const clearTimeout = () => {};
const updateSourceCount = () => {};
""", ws.js_slice('function bindCodeEditor(', 'if ($(\'request-profile\'))'), r"""
$('sources').value = 'https://example.invalid/a\nhttps://example.invalid/b';
$('sources-line-count').textContent = 'untouched';
$('proxies').value = Array.from({length: 100000}, (_, i) => `198.51.100.1:${i}`).join('\n');
$('proxies').oninput();
assert.equal($('proxies-line-count').textContent, '100000 sources.lines');
assert.equal($('sources-line-count').textContent, 'untouched');
while (timers.length) timers.shift()();
const breaks = ($('proxies-gutter').innerHTML.match(/<br>/g) || []).length;
assert.ok(breaks <= 5005, 'expected capped gutter, got <br> count=' + breaks);
assert.match($('proxies-gutter').innerHTML, /…$/);
assert.equal($('sources-gutter').innerHTML, '');
""")


if __name__ == '__main__':
    unittest.main()
