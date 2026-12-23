"""Saved view comparison controls and private aggregate export in a local JS harness."""
import shutil
import unittest

from tests.support import web_support as ws


HARNESS = r"""
const assert = require('node:assert/strict');
const fields={}, lang='en', fmt=String, calls=[], replies=[], saved=[];
const t=(key,data={})=>[key,...Object.values(data)].join(' ');
const esc=value=>String(value).replaceAll('<','&lt;').replaceAll('"','&quot;');
const $=id=>fields[id]??={disabled:false,hidden:false,value:'',innerHTML:'',textContent:'',open:false,
  focus(){this.focused=true;},click(){return this.onclick();},showModal(){this.open=true;},
  close(){this.open=false;this.onclose();},addEventListener(key,fn){this['on'+key]=fn;}};
const panel=$('view-comparison'), status=$('view-pair-status'), left=$('view-pair-left'), right=$('view-pair-right');
const run=$('view-pair-run'), swap=$('view-pair-swap'), save=$('view-pair-save'), results=$('view-pair-results');
const table=$('view-pair-table'), overlap=$('view-pair-overlap'), diff=$('view-pair-diff');
const api=(url,body)=>{calls.push({url,body});return replies.shift()();};
const saveAsFallback=async(blob,name)=>saved.push({text:await blob.text(),name});
const COLUMN_LABELS={country:'col.country',proxy:'col.proxy'};
const a={id:'a',revision:'a1',name:'=PRIVATE <script>',query:{view:'fresh',country:'DE',tag:'PRIVATE'},columns:['proxy']};
const b={id:'b',revision:'b1',name:'Other',query:{view:'all',country:'PL'},columns:['proxy','country']};
const hidden={id:'x',revision:'x1',unavailable:true};
let rows=[a,hidden,b], loaded=0;
const page={as_of:1700000000,published:true,overlap:{left_only:7,shared:3,right_only:1,union:11},
  left:{addresses:10,rows:12,fresh:12,stale:0,unknown:0,rejected:0,failed:0,median_ms:0,p95_ms:22,latency_samples:11},
  right:{addresses:4,rows:4,fresh:1,stale:1,unknown:2,rejected:0,failed:0,median_ms:null,p95_ms:null,latency_samples:0}};
const reply=value=>replies.push(async()=>value);
const open=()=>$('view-compare').click();
const delayed=()=>{let finish; replies.push(()=>new Promise(resolve=>finish=resolve));return value=>finish(value);};
"""


@unittest.skipUnless(shutil.which('node'), 'node is required')
class ViewComparisonBrowserTests(unittest.TestCase):
    def run_js(self, checks):
        source = ws.js_slice('function savedViewRows(', 'function setupViewManager()')
        ws.node_ok(HARNESS + source + '\n(async()=>{setupViewComparison(()=>rows,()=>b,()=>++loaded);\n' +
                   checks + '\n})().catch(err=>{console.error(err);process.exitCode=1;});')

    def test_select_compare_reverse_and_export_only_counts_with_no_second_read(self):
        self.run_js(r"""
open();
assert.ok(panel.open && !run.disabled && results.hidden);
assert.deepEqual([left.value,right.value],['a','b']);
assert.doesNotMatch(left.innerHTML,/<script>|value="x"/);
assert.match(diff.innerHTML,/<th>A<\/th><th>B<\/th>/);
assert.match(diff.innerHTML,/DE/);
assert.match(diff.innerHTML,/PL/);
reply(page);
await run.click();
assert.deepEqual(calls,[{url:'/api/views/compare',body:{left:{id:'a',revision:'a1'},right:{id:'b',revision:'b1'}}}]);
assert.match(table.innerHTML,/<td>12<\/td><td>4<\/td><td>-8<\/td>/);
assert.match(table.innerHTML,/<td>0<\/td><td>—<\/td><td>—<\/td>/);
assert.match(overlap.textContent,/3 11 27.3%/);
assert.ok(!results.hidden && !save.hidden);
swap.click();
assert.deepEqual([left.value,right.value],['b','a']);
assert.match(table.innerHTML,/<td>4<\/td><td>12<\/td><td>\+8<\/td>/);
await save.click();
const file=saved[0];
assert.equal(file.name,'view-comparison.csv');
assert.match(file.text,/addresses,4,10,/);
assert.match(file.text,/left_only,,,1/);
assert.match(file.text,/right_only,,,7/);
assert.match(file.text,/median_ms,,0,/);
assert.doesNotMatch(file.text,/PRIVATE|a1|b1|Other|DE|PL|script/);
assert.equal(calls.length,1);
""")

    def test_insufficient_or_identical_options_and_empty_legacy(self):
        self.run_js(r"""
rows=[a,hidden];
open();
assert.ok(run.disabled && swap.disabled && results.hidden);
assert.equal(status.textContent,'viewPair.needTwo');
panel.close();
rows=[a,b];
$('view-compare-from').click();
assert.deepEqual([left.value,right.value],['b','a']);
right.value='b';
right.onchange();
assert.ok(run.disabled && save.hidden);
assert.equal(status.textContent,'viewPair.distinct');
right.value='a';
right.onchange();
const zero=Object.fromEntries(Object.keys(page.right).map(key=>[key,key.endsWith('_ms')?null:0]));
reply({...page,left:zero,right:zero,published:false,overlap:{union:0,shared:0,left_only:0,right_only:0}});
await run.click();
assert.match(status.textContent,/viewPair.legacy/);
assert.equal(overlap.textContent,'viewPair.empty');
assert.doesNotMatch(table.innerHTML,/NaN|undefined/);
""")

    def test_old_response_cannot_override_new_pair_or_reopen_closed_dialog(self):
        self.run_js(r"""
open();
const finish=delayed();
const first=run.click();
await run.click();
assert.equal(calls.length,1);
swap.click();
assert.ok(!run.disabled && results.hidden && save.hidden);
reply({...page,left:page.right,right:page.left});
await run.click();
const html=table.innerHTML;
finish(page);
await first;
assert.equal(table.innerHTML,html);
const done=delayed();
const pending=run.click();
panel.close();
done(page);
await pending;
await save.click();
assert.equal(saved.length,0);
assert.equal(table.innerHTML,'');
assert.equal(diff.innerHTML,'');
""")

    def test_conflict_requires_reload_and_missing_inputs_never_represent_zero_matches(self):
        self.run_js(r"""
open();
for(const [code,label] of [['collection_missing','viewPair.noCollection'],['snapshot_unavailable','viewPair.noSnapshot'],
                           ['view_changed','viewEdit.changed']]){
  replies.push(async()=>{throw Object.assign(new Error('PRIVATE'),{code});});
  await run.click();
  assert.equal(status.textContent,label);
  assert.ok(results.hidden && save.hidden);
}
assert.ok(run.disabled && swap.disabled && !$('view-pair-reload').hidden);
$('view-pair-reload').click();
assert.equal(loaded,1);
assert.ok(!panel.open);
""")
