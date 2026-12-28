"""Event-driven refresh of an open history panel without a separate polling loop."""
from unittest import TestCase

from tests.support import web_support as ws


class QualityLiveTests(TestCase):
    def run_js(self, checks):
        source = (ws.APP_JS.parent / 'quality.js').read_text(encoding='utf-8')
        ws.node_ok(ws.words_js('quality.') + r"""
const assert = require('node:assert/strict');
const nodes = {};
const $ = key => nodes[key] ??= {value:'', open:false, querySelector:$,
  addEventListener(event, callback) { this[event] = callback; }};
const document = $('document'), fmt = String, ms = String, esc = String;
const t = (key, values) => wordsIn(lang)(key, values);
let currentTab = 'results', lang = 'ru', now = 100000;
let state = {export:{generation:'first', published:true}, running:true,
  job:{id:'local'}, progress:{phase:'scanning',checked:0}};
Date.now = () => now;
const timers = new Map();
let ticket = 0;
const setTimeout = (fn, delay) => { timers.set(++ticket,{fn,at:now+delay}); return ticket; };
const clearTimeout = id => timers.delete(id);
const requests = [], reports = [];
const api = url => new Promise((resolve,reject) => requests.push({url,resolve,reject}));
const previewQualityHistory = data => reports.push(data);
const data = n => ({totals:{checks:n,passed:n,failed:0,unique:n,latency_count:n,median_ms:2,p95_ms:4},
  buckets:[], failures:{}, end:1700000000+n});
const update = () => document['pwb:state']();
const live = $('#quality-live'), panel = $('details'), preview = $('#quality-report-preview');
live.checked=true;
""" + source + """
(async()=>{
""" + checks + """
})().catch(err=>{console.error(err);process.exitCode=1;});
""")

    def test_scanning_is_coalesced_and_completion_never_gets_lost(self):
        self.run_js("""
update();
assert.equal(requests.length,0);
panel.open=true;
const first=panel.toggle();
requests[0].resolve(data(1));
await first;
for(let checked=1; checked<10; ++checked){
  now+=1200;
  state.progress.checked=checked;
  update();
}
assert.equal(requests.length,1);
assert.equal(timers.size,1);
const [timer]=timers.values();
assert.equal(timer.at,115000);
now=timer.at;
const next=timer.fn();
assert.equal(requests.length,2);
assert.equal(preview.disabled,true);
state.running=false;
state.progress.phase='complete';
state.job.finished_at=now;
state.export.generation='finished';
update();
assert.equal(requests.length,2);
requests[1].resolve(data(2));
await next;
assert.equal(requests.length,3);
requests[2].resolve(data(10));
await Promise.resolve();
assert.equal(preview.disabled,false);
preview.click();
assert.equal(reports[0].totals.checks,10);
for(let i=0;i<100;i++){state.log=i;update();}
assert.equal(requests.length,3);
assert.equal(timers.size,0);
""")

    def test_pause_hidden_tabs_and_return_to_current_scope(self):
        self.run_js("""
panel.open=true;
const first=panel.toggle();
requests[0].resolve(data(3));
await first;
live.checked=false;
state.export.generation='second';
update();
assert.match($('#quality-stamp').textContent,/Есть новые данные/);
assert.equal(requests.length,1);
preview.click();
assert.equal(reports[0].totals.checks,3);
document.hidden=true;
live.checked=true;
live.change();
currentTab='help';
document.hidden=false;
document.visibilitychange();
assert.equal(requests.length,1);
currentTab='results';
const next=document['pwb:tab']();
assert.equal(requests.length,2);
requests[1].resolve(data(4));
await next;
assert.doesNotMatch($('#quality-stamp').textContent,/Есть новые данные/);
state.progress.checked=8;
update();
assert.equal(timers.size,1);
panel.open=false;
panel.toggle();
assert.equal(timers.size,0);
state.export.generation='third';
update();
assert.equal(requests.length,2);
""")

    def test_expanded_diagnostics_and_scroll_positions_survive_refresh(self):
        self.run_js("""
panel.open=true;
const first=panel.toggle();
requests[0].resolve(data(3));
await first;
let focused=false;
const output=$('.quality-content');
const old={dataset:{reason:'dns'},open:true};
document.activeElement={closest:()=>old};
output.contains=node=>node===old;
const newer={dataset:{reason:'dns'},open:false,querySelector:()=>({focus:()=>{focused=true;}})};
const scroller={dataset:{scroll:'history'},scrollTop:112,scrollLeft:9};
const restored={dataset:{scroll:'history'},scrollTop:0,scrollLeft:0};
let changed=false;
Object.defineProperty(output,'innerHTML',{set(){changed=true;}});
output.querySelectorAll=sel=>sel==='details[open]'?[old]:sel==='details'?[newer]:
    sel==='[data-scroll]'?[changed?restored:scroller]:[];
state.export.generation='other';
const next=update();
requests[1].resolve(data(4));
await next;
assert.equal(newer.open,true);
assert.equal(focused,true);
assert.equal(restored.scrollLeft,9);
assert.equal(restored.scrollTop,112);
""")

    def test_failed_scope_refresh_cannot_export_old_data_and_retries_only_on_new_publication(self):
        self.run_js("""
panel.open=true;
const first=panel.toggle();
requests[0].resolve(data(2));
await first;
state.export.generation='next';
const retry=update();
requests[1].reject(new Error('private'));
await retry;
assert.equal(preview.disabled,true);
preview.click();
assert.equal(reports.length,0);
assert.equal($('.quality-content').innerHTML,'');
for(let i=0;i<10;i++){state.progress.checked=i;update();}
assert.equal(requests.length,2);
state.export.generation='fixed';
const fix=update();
requests[2].resolve(data(5));
await fix;
assert.equal(preview.disabled,false);
assert.equal(requests.length,3);
""")
