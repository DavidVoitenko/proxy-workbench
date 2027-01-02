"""Render publication expiry from synthetic state. No browser, polling or network."""

import json
from runpy import run_path
import shutil
import unittest

from tests.support import web_support as ws


def expiry_catalog():
    catalogs = run_path(str(ws.APP_JS.parents[2] / 'packaging' / 'locale_coverage.py'))['catalogs']()
    return {code: {key: value for key, value in catalogs[code][0].items() if key.startswith('expiry.')}
            for code in ('en', 'ru', 'uk', 'pl')}


HARNESS = r"""
const assert = require('node:assert/strict');
process.env.TZ = 'Asia/Kathmandu';
let lang = 'en', focus, writes = 0, builds = 0, mounted = true;
const fmt = n => Number(n).toLocaleString(lang === 'ru' ? 'ru-RU' : 'en-US');
const fetch = () => assert.fail('Unexpected background work');
const setTimeout = fetch, setInterval = fetch;
const root = {
  nodes: {}, dataset: {}, hidden: false,
  querySelector(selector) { return this.nodes[selector] || null; },
  set innerHTML(markup) {
    builds++;
    this.nodes = {};
    for (const selector of ['details', 'summary', '.expiry-dates', '.expiry-forecast', '.expiry-scope']) {
      assert.ok(markup.includes(selector.replace(/^\./, '')));
      this.nodes[selector] = {
        focus() { focus = this; }, open:false,
        get textContent() { return this.text; },
        set textContent(value) { writes++; this.text = value; }
      };
    }
  }
};
const $ = id => mounted && id === 'publication-expiry' ? root : null;
const el = selector => root.querySelector(selector);
const read = selector => el(selector).textContent;
const start = Date.UTC(2026, 11, 14, 17, 19, 30) / 1000;
const freshness = {current:8, after_5m:6, after_15m:4, after_60m:2,
                   next_expiry:start, last_expiry:start + 7200};
const report = {published:true, generation:'CANARY', state:'partial', rows_total:10, available:8, freshness};
const empty = {...report, state:'empty', available:0, freshness:{
  current:0, after_5m:0, after_15m:0, after_60m:0, next_expiry:null, last_expiry:null
}};
"""


@unittest.skipUnless(shutil.which('node'), 'node is required for the UI tests')
class PublicationExpiryTests(unittest.TestCase):
    def run_js(self, checks):
        source = ws.js_slice('function renderPublicationExpiry(', 'function renderBreakdown(')
        words = ('const expiryWords = ' + json.dumps(expiry_catalog(), ensure_ascii=False) + ';\n'
                 'const t = (key, values={}) => String((expiryWords[lang] && expiryWords[lang][key]) || expiryWords.en[key] || key)'
                 '.replace(/\\{(\\w+)\\}/g, (m, name) => name in values ? values[name] : m);\n')
        ws.node_ok(HARNESS + words + source + '\n' + checks)

    def test_scope_forecast_and_local_dates_across_midnight(self):
        self.run_js("""
            renderPublicationExpiry(report);
            assert.equal(root.hidden, false);
            assert.equal(el('details').open, false);
            assert.match(read('summary'), /8 of 10/);
            assert.match(read('.expiry-forecast'), /5 min — 6.*15 min — 4.*60 min — 2/);
            assert.match(read('.expiry-scope'), /entire published snapshot.*filters.*no new checks.*cannot guarantee/);
            const dates = read('.expiry-dates');
            assert.match(dates, /Dec 14, 2026.*11:04:30.*PM.*Dec 15, 2026.*1:04:30.*AM/);
            assert.doesNotMatch(JSON.stringify(root), /CANARY/);
        """)

    def test_update_keeps_the_disclosure_and_focus_and_does_not_repeat_writes(self):
        self.run_js("""
            renderPublicationExpiry(report);
            const summary = el('summary');
            el('details').open = true;
            summary.focus();
            const first = writes;
            renderPublicationExpiry({...report});
            assert.equal(writes, first);
            lang = 'ru';
            renderPublicationExpiry({...report,state:'complete',rows_total:8});
            assert.match(read('summary'), /Актуальные замеры.*8 из 8/);
            assert.match(read('.expiry-scope'), /фильтров.*без новых проверок.*не гарантирует/);
            lang = 'uk';
            renderPublicationExpiry({...report,freshness:{...freshness,after_60m:1}});
            assert.match(read('.expiry-forecast'), /Через 60 хв — 1/);
            lang = 'pl';
            renderPublicationExpiry(report);
            assert.match(read('summary'), /Aktualne pomiary.*8 z 10/);
            lang = 'xx';
            renderPublicationExpiry(report);
            assert.match(read('summary'), /Current measurements.*8 of 10/);
            assert.equal(el('summary'), summary);
            assert.equal(focus, el('summary'));
            assert.equal(el('details').open, true);
            assert.equal(builds, 1);
        """)

    def test_stale_expired_and_failed_snapshots_are_distinct(self):
        self.run_js("""
            renderPublicationExpiry(report);
            for (const value of [{...empty,state:'stale'}, {...empty,state_detail:'all_expired'}]) {
              renderPublicationExpiry(value);
              assert.equal(root.hidden, false);
              assert.match(read('summary'), /Snapshot expired.*0 of 10/);
              assert.ok(el('.expiry-dates').hidden);
              assert.equal(read('.expiry-dates'), '');
            }
            renderPublicationExpiry({...empty, state:'stale', state_detail:'all_untrusted'});
            assert.doesNotMatch(read('summary'), /expired/);
            renderPublicationExpiry({...empty, stale:true, state_detail:'all_failed'});
            assert.match(read('summary'), /No current measurements/);
            assert.doesNotMatch(read('summary'), /expired/);
            assert.match(read('.expiry-forecast'), /5 min — 0.*15 min — 0.*60 min — 0/);
            renderPublicationExpiry(report);
            assert.equal(el('.expiry-dates').hidden, false);
        """)

    def test_unavailable_or_inconsistent_snapshot_is_hidden(self):
        self.run_js("""
            mounted = false;
            renderPublicationExpiry(report);
            assert.equal(builds, 0);
            mounted = true;
            const bad = [null, undefined, {}, {...report,published:false}, {...report,state:'error'},
                         {...report,state:'loading'}, {...report,available:7}, {...empty,rows_total:0},
                         {...report,rows_total:7}, {...report,rows_total:'10'}, {...report,freshness:null},
                         {...empty,freshness:{...empty.freshness,next_expiry:start}}];
            for (const change of [{current:-1}, {after_5m:10}, {after_15m:7}, {after_60m:5},
                                   {after_60m:1.5}, {after_5m:'6'}, {next_expiry:null},
                                   {next_expiry:'CANARY'}, {last_expiry:Infinity}, {last_expiry:0},
                                   {last_expiry:start-1}, {last_expiry:1e90}]) {
              bad.push({...report, freshness:{...freshness,...change}});
            }
            for (const value of bad) {
              renderPublicationExpiry(report);
              assert.equal(root.hidden, false);
              renderPublicationExpiry(value);
              assert.equal(root.hidden, true);
            }
            renderPublicationExpiry(report);
            assert.equal(root.hidden, false);
            assert.equal(builds, 1);
        """)

    def test_expiry_refreshes_open_results_but_forecast_changes_do_not(self):
        ws.node_ok("""
const assert = require('node:assert/strict');
let lastFinished=null, lastResultPublication=null, lastLiveReload=0, resultsWhenVisible=false;
let currentTab='results', reads=0, onVisible;
const document = {hidden:false, addEventListener(event, fn) {onVisible=fn;}};
function loadResults() {reads++;}
""" + ws.js_slice('function followPublishedResults(', 'const providerCell =') + """
const state = {job:{id:'saved'}, export:{generation:'a',available:4,expired_count:0, state:'complete'}};
followPublishedResults(state);
const initial = reads;
state.export.freshness = {after_5m:2};
followPublishedResults(state);
assert.equal(reads,initial);
state.export.available=3;
state.export.expired_count=1;
followPublishedResults(state);
assert.equal(reads,initial+1);
document.hidden=true;
state.export.available=1;
followPublishedResults(state);
state.export.available=0;
followPublishedResults(state);
assert.equal(reads,initial+1);
document.hidden=false;
onVisible();
onVisible();
assert.equal(reads,initial+2);
state.export.generation='b';
followPublishedResults(state);
assert.equal(reads,initial+3);
currentTab='sources';
state.export.generation='c';
followPublishedResults(state);
assert.equal(reads,initial+3);
""")

    def test_snapshot_banner_trusts_measured_deadlines_over_legacy_expiry(self):
        ws.node_ok("""
const assert = require('node:assert/strict');
const messages={en:{}}, t=key=>key;
""" + ws.js_slice('function snapshotView(report)', 'function snapshotNotes(') + """
const state = {valid_until:100, state:'partial', stale:false, freshness:{last_expiry:2000000000}};
const fresh = snapshotView(state);
assert.equal(fresh.stale,false);
assert.equal(fresh.validUntil,2000000000000);
assert.equal(snapshotView({...state,state:'stale'}).stale,true);
assert.equal(snapshotView({valid_until:100}).stale,true);
""")
