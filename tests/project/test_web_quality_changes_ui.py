"""Drive the address-change dialog with synthetic data and asynchronous replies."""
import shutil
import unittest

from tests.support import web_support as ws


HARNESS = r"""
const assert = require('node:assert/strict');
const window={}, fields={}, lang='en', fmt=String, ms=n=>n+' ms', calls=[], replies=[], saved=[];
const t=(key,data={})=>[key,...Object.values(data)].join(' ');
const esc=value=>String(value).replaceAll('<','&lt;').replaceAll('"','&quot;');
const $=id=>fields[id]??={disabled:false,hidden:false,value:'',innerHTML:'',textContent:'',open:false,
  focus(){this.focused=true;},click(){return this.onclick();},showModal(){this.open=true;},
  close(){this.open=false;this.onclose();},addEventListener(key,fn){this['on'+key]=fn;}};
const panel=$('quality-changes'),period=$('change-days'),entries=$('change-entries'),group=$('change-group');
const status=$('change-status'), filter=$('change-reason'),threshold=$('change-threshold'), save=$('change-download');
const search=$('change-search'), range=$('change-range');
const api=(url,body)=>{calls.push({url,body});return replies.shift()();};
const saveAsFallback=async(blob,name)=>saved.push({text:await blob.text(),name});
const pass=(at,latency_ms)=>({at,latency_ms,passed:true,reason:null});
const fail=at=>({at,passed:false,latency_ms:null,reason:'timeout'});
const rows=Array.from({length:45},(_,i)=>({proxy:'http://192.0.2.1:'+(8000+i),
  group:i<24?'regressed':'steady_pass',previous:pass(100,30),current:i<24?fail(300):pass(300,30+i)}));
const data={days:7,start:200,previous_start:1,end:400,limited:false,rows,totals:
  {regressed:24,recovered:0,steady_pass:21,steady_fail:0,only_previous:0,only_current:0}};
const reply=value=>replies.push(()=>value);
$('result-collection').value='my-list';
"""


@unittest.skipUnless(shutil.which('node'), 'node is required')
class ChangesBrowserTests(unittest.TestCase):
    def run_js(self, checks):
        source=((ws.APP_JS.parent/'quality-changes.js').read_text(encoding='utf-8')
                + ws.js_slice('function setupQualityChanges()', 'function checkPeriod(')
                + ws.js_slice('const pageControlIds =', 'const duplicateCodes =')
                + ws.js_slice('function displayPageRange(', 'async function loadImportIssues('))
        ws.node_ok(HARNESS + source + '\n(async()=>{const open=setupQualityChanges();\n' + checks +
                   "\nassert.equal($('result-collection').value,'my-list');" +
                   '\n})().catch(err=>{console.error(err);process.exitCode=1;});')

    def test_paging_reason_latency_and_summary_export_are_local(self):
        self.run_js(r"""
reply(data);
await open(7);
assert.ok(panel.open);
assert.deepEqual(calls,[{url:'/api/quality/changes',body:{days:7,collection:'my-list'}}]);
assert.equal(range.textContent,'fix.range 1 20 45');
filter.value='timeout';
filter.onchange();
$('change-last').click();
assert.equal(range.textContent,'fix.range 21 24 24');
await save.click();
assert.match(saved[0].text,/regressed,24,0,0,0,0/);
assert.doesNotMatch(saved[0].text,/192[.]0|timeout|my-list/);
$('change-reset').click();
group.value='slower';
group.onchange();
assert.ok(!threshold.hidden && save.disabled);
threshold.value='40';
threshold.oninput();
assert.equal(range.textContent,'fix.range 1 5 5');
assert.match(entries.innerHTML,/\+40 ms/);
threshold.value='-5';
threshold.oninput();
assert.ok(save.disabled);
assert.equal(range.textContent,'movement.badThreshold');
$('change-reset').click();
search.value=':8044';
search.oninput();
assert.ok(save.disabled);
search.onkeydown({key:'Enter',preventDefault(){}});
assert.equal(range.textContent,'fix.range 1 1 1');
assert.equal(calls.length,1);
""")

    def test_late_period_and_closed_dialog_do_not_leak_old_address_lists(self):
        self.run_js(r"""
let late;
replies.push(()=>new Promise(resolve=>late=resolve));
const first=open(1);
period.value='30';
reply({...data,rows:[],limited:true});
await period.onchange();
late(data);
await first;
assert.match(status.textContent,/movement.limited/);
assert.match(status.textContent,/trend.empty/);
assert.ok($('change-body').hidden && save.disabled);
replies.push(()=>new Promise(resolve=>late=resolve));
const pending=$('change-refresh').click();
panel.close();
late(data);
await pending;
assert.equal(entries.innerHTML,'');
await save.click();
assert.equal(saved.length,0);
""")

    def test_failed_or_missing_snapshot_does_not_leave_old_results(self):
        self.run_js(r"""
reply(data);
await open(7);
replies.push(()=>{throw Object.assign(new Error('PRIVATE'),{code:'snapshot_unavailable'});});
$('change-collection').value='other';
await $('change-collection').onchange();
assert.equal(status.textContent,'viewPair.noSnapshot');
assert.ok($('change-body').hidden && save.disabled);
assert.equal(entries.innerHTML,'');
assert.equal(calls.at(-1).body.collection,'other');
""")
