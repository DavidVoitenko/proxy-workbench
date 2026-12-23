"""Client-side comparison periods, private downloads and stale replies."""
import shutil
import unittest

from tests.support import web_support as ws


HARNESS = r"""
const assert = require('node:assert/strict');
const fields={}, lang='en', fmt=String, ms=n=>n+' ms', calls=[], replies=[], saved=[];
const t=(key,data={})=>[key,...Object.values(data)].join(' ');
const esc=value=>String(value).replaceAll('<','&lt;').replaceAll('"','&quot;');
const $=id=>fields[id]??={disabled:false,hidden:false,value:'',innerHTML:'',textContent:'',open:false,
  focus(){this.focused=true;},click(){return this.onclick();},showModal(){this.open=true;},
  close(){this.open=false;this.onclose();},addEventListener(key,fn){this['on'+key]=fn;}};
const panel=$('check-log'), table=$('check-log-entries'), filter=$('check-log-filter'), size=$('check-log-window');
const save=$('check-log-download'), status=$('check-log-status'), summary=$('check-log-summary');
const compare=$('check-log-compare'), next=$('check-log-next'), retry=$('check-log-retry');
size.options=[5,10,20,50,100].map(value=>({value:String(value)}));
const api=(url,body)=>{calls.push({url,body});return replies.shift()();};
const saveAsFallback=async(blob,name)=>saved.push({text:await blob.text(),name});
const record={proxy:'http://192.0.2.1:8080',detail_token:'private-token',note:'PRIVATE'};
const check=(i,passed=true,ms=i)=>({passed,latency_ms:passed?ms:null,reason:passed?null:'timeout',
  checked_at:1700000000-i*60});
const checks=Array.from({length:50},(_,i)=>check(i,i>=16));
const data={checks,has_more:false,limited:false};
const reply=value=>replies.push(()=>value);
"""


@unittest.skipUnless(shutil.which('node'), 'node is required')
class HistoryDialogTests(unittest.TestCase):
    def run_js(self, checks):
        source=ws.js_slice('const checkFailureLabels =', 'let pendingLoadResults =')
        ws.node_ok(HARNESS + source + '\n(async()=>{const open=setupCheckLog();\n' + checks +
                   '\n})().catch(err=>{console.error(err);process.exitCode=1;});')

    def test_adjacent_windows_and_full_filtered_csv_reuse_one_read(self):
        self.run_js(r"""
reply(data);
await open(record);
assert.deepEqual(calls,[{url:'/api/result-history',body:{proxy:record.proxy,detail_token:record.detail_token}}]);
assert.match(summary.innerHTML,/trend.failureRun 16/);
assert.match(compare.innerHTML,/trend.delta -40/);
assert.match(compare.innerHTML,/targetHealth.timeout/);
assert.equal(size.value,'10');
assert.deepEqual(size.options.map(item=>item.disabled),[false,false,false,true,true]);
size.value='20';
size.onchange();
assert.match(compare.innerHTML,/trend.delta -80/);
const full=compare.innerHTML;
filter.value='timeout';
filter.onchange();
assert.match(save.textContent,/16/);
next.click();
assert.match($('check-log-range').textContent,/11 16 16/);
assert.equal(compare.innerHTML,full);
await save.click();
const file=saved[0];
assert.equal(file.name,'measurement-history.csv');
assert.equal(file.text.trim().split('\r\n').length,17);
assert.doesNotMatch(file.text,/PRIVATE|192\.0\.2|private-token/);
assert.match(file.text,/2023-11-14T22:13:20.000Z,0,,timeout/);
assert.equal(calls.length,1);
""")

    def test_zero_is_valid_failures_never_improve_median_and_no_partial_comparison(self):
        self.run_js("""
const rows=[check(0,true,0),check(1,true,200),check(2,false),check(3,true,null),check(4,false),
  check(5,false),check(6,false),check(7,true,100),check(8,true,300),check(9,true,500)];
const a=checkPeriod(rows.slice(0,5)), b=checkPeriod(rows.slice(5));
assert.deepEqual([a.median,a.p95,a.latest,a.longest,a.passed,a.samples],[100,200,2,1,3,2]);
assert.deepEqual([b.median,b.p95,b.latest,b.longest,b.passed,b.samples],[300,500,2,2,3,3]);
assert.equal(checkPeriod([check(0,false)]).median,null);
assert.equal(checkPeriod([check(0,false)]).p95,null);
reply({...data,checks:rows.slice(0,9),limited:true});
await open(record);
assert.match(status.textContent,/trend.limited/);
assert.ok($('check-log-size').hidden);
assert.match(compare.innerHTML,/trend.short/);
assert.doesNotMatch(compare.innerHTML,/NaN|<table/);
assert.match(table.innerHTML,/0 ms/);
assert.equal((await checkLogCsv([{...check(0,false),reason:'=PRIVATE'}]).text()).includes('PRIVATE'),false);
""")

    def test_empty_truncated_and_stale_are_distinct(self):
        self.run_js("""
reply({...data,checks:[]});
await open(record);
assert.ok($('check-log-body').hidden && save.disabled);
assert.equal(status.textContent,'trend.empty');
panel.close();
reply({...data,checks:Array.from({length:200},(_,i)=>check(i)),has_more:true});
await open(record);
assert.equal(status.textContent,'trend.more');
assert.ok(size.options.every(item=>!item.disabled));
panel.close();
replies.push(()=>{throw Object.assign(new Error('PRIVATE'),{status:409});});
await open(record);
assert.equal(status.textContent,'measure.changed');
assert.ok(retry.hidden && save.disabled);
assert.equal(table.innerHTML,'');
""")

    def test_reopening_keeps_only_the_selected_measurement(self):
        self.run_js("""
let late;
replies.push(()=>new Promise(resolve=>late=resolve));
const first=open(record);
panel.close();
replies.push(()=>{throw new Error('PRIVATE');});
await open({...record,detail_token:'next'});
assert.ok(!retry.hidden);
reply({...data,checks:[check(20)]});
await retry.click();
late(data);
await first;
assert.match(summary.innerHTML,/trend.successRun 1/);
assert.equal(calls[2].body.detail_token,'next');
panel.close();
await save.click();
assert.equal(saved.length,0);
assert.equal($('check-log-address').textContent,'');
assert.equal(compare.innerHTML,'');
""")
