"""Saved collection comparisons in the browser, isolated from the scan controls."""
import shutil
import unittest

from tests.support import web_support as ws


HARNESS = r"""
const assert = require('node:assert/strict');
const lang='en', fmt=String, esc=s=>String(s).replaceAll('<','&lt;').replaceAll('"','&quot;');
const t=(k,values={})=>k+' '+Object.values(values).join(' ');
const nodes={}, $=id=>nodes[id]??={disabled:false,value:'',dataset:{},open:false,hidden:false,
 textContent:'',innerHTML:'',focus(){this.focused=true;},
 setAttribute(name,val){this[name]=val;},querySelectorAll(){return [];}};
const panel=$('collection-comparison'),search=$('pair-search'),page=$('pair-page');
const left=$('pair-left'),right=$('pair-right'),table=$('pair-table');
const groups=Object.fromEntries(['all','left','shared','right','different'].map(k=>[k,{
 dataset:{pairGroup:k},setAttribute(name,val){this[name]=val;}
}]));
$('pair-groups').querySelectorAll=()=>Object.values(groups);
const openA={dataset:{openSide:'A',openIndex:'0'}};
table.querySelectorAll=()=>[openA];
const collectionsState={memberLimit:50};
const opened=[],requests=[],answers=[],saved=[];
function loadCollectionMembers(...args){opened.push(args);}
function fillCollectionSelect(id,items,selection){$(id).value=selection;}
const api=path=>{requests.push(new URL(path,'http://localhost').searchParams);return answers.shift()();};
const saveAsFallback=async(blob,name)=>saved.push({text:await blob.text(),name});
let timer;
const setTimeout=fn=>(timer=fn),clearTimeout=()=>{timer=null;};
const row=(group,proxy)=>({group,proxy,left_added_at:1000,right_added_at:null});
const complete={left:'listA',right:'listB',limit:50,offset:0,matched:3,group:'all',
 counts:{left:1,shared:1,right:1},filtered:{left:1,shared:1,right:1},
 rows:[row('shared','http://192.0.2.1:8080'),row('left','http://192.0.2.2:8080'),
       row('right','http://192.0.2.3:8080')]};
$('collection-scope').value='SCAN';
$('result-collection').value='RESULTS';
left.value='listA';
right.value='listB';
panel.open=true;
"""


@unittest.skipUnless(shutil.which('node'), 'node is required')
class PairBrowserTests(unittest.TestCase):
    def run_js(self, checks):
        source = ws.js_slice('const comparisonState =', 'function collectionSize(')
        ws.node_ok(HARNESS + source + '\n(async()=>{setupCollectionComparison();\n' + checks + """
assert.equal($('collection-scope').value,'SCAN');
assert.equal($('result-collection').value,'RESULTS');
assert.equal(answers.length,0);
})().catch(err=>{console.error(err);process.exitCode=1;});
""")

    def test_small_complete_page_supports_local_switches_and_aggregate_only_csv(self):
        self.run_js(r"""
answers.push(async()=>complete);
await panel.ontoggle();
assert.equal(requests.length,1);
assert.equal(requests[0].get('limit'),'50');
assert.match($('pair-summary').textContent,/2 2 1 3 33.3%/);
await groups.shared.onclick();
assert.match(table.innerHTML,/192.0.2.1:8080/);
assert.doesNotMatch(table.innerHTML,/192.0.2.2|192.0.2.3/);
openA.onclick();
assert.deepEqual(opened,[['listA',0,'http://192.0.2.1:8080']]);
assert.ok($('collection-members-box').open);
await groups.different.onclick();
assert.doesNotMatch(table.innerHTML,/192.0.2.1/);
assert.match(table.innerHTML,/192.0.2.2.*|192.0.2.3/);
assert.equal(groups.different['aria-pressed'],'true');
await $('pair-save').onclick();
assert.equal(saved[0].name,'collection-comparison.csv');
assert.match(saved[0].text,/unique_total,3,3\r\n/);
assert.match(saved[0].text,/both,1,1\r\n/);
assert.doesNotMatch(saved[0].text,/192[.]0|listA|listB/);
assert.equal(requests.length,1);
""")

    def test_identical_lists_keep_zero_difference_group_and_recover_with_swap(self):
        self.run_js("""
const same={...complete,rows:[complete.rows[0]],counts:{left:0,shared:1,right:0},
 filtered:{left:0,shared:1,right:0},matched:1};
answers.push(async()=>same,async()=>({...same,left:'listB',right:'listA',group:'different',matched:0,rows:[]}));
await panel.ontoggle();
await groups.different.onclick();
assert.ok(table.hidden && !groups.shared.disabled);
assert.match(page.textContent,/pair.emptyGroup/);
await $('pair-swap').onclick();
assert.equal(requests[1].get('left'),'listB');
assert.equal(requests[1].get('right'),'listA');
assert.equal(requests[1].get('group'),'different');
right.value=left.value;
await right.onchange();
assert.match(page.textContent,/pair.same/);
assert.ok($('pair-save').disabled && $('pair-swap').disabled);
assert.equal(requests.length,2);
""")

    def test_debouncing_invalidation_safe_search_and_no_export_during_load(self):
        self.run_js("""
let late;
answers.push(()=>new Promise(resolve=>late=resolve),
  async()=>({...complete,rows:[row('left','<img src=x>')],matched:1,filtered:{left:1,shared:0,right:0}}));
const old=panel.ontoggle();
search.value='x';
search.oninput();
search.value='  needle # &  ';
search.oninput();
await $('pair-save').onclick();
assert.equal(saved.length,0);
await timer();
late(complete);
await old;
assert.equal(requests.length,2);
assert.equal(requests[1].get('q'),'needle # &');
assert.match(table.innerHTML,/&lt;img/);
assert.doesNotMatch(table.innerHTML,/<img|192[.]0/);
await $('pair-save').onclick();
assert.doesNotMatch(saved[0].text,/needle|img/);
assert.match(saved[0].text,/unique_total,3,1/);
""")

    def test_large_pages_follow_server_offset_and_late_errors_cannot_replace_newer_data(self):
        self.run_js("""
const many={...complete,matched:111,filtered:{left:1,shared:109,right:1}};
let fail;
answers.push(async()=>many, async()=>({...many,matched:90,offset:50}),
 ()=>new Promise((resolve,reject)=>fail=reject),async()=>complete);
await panel.ontoggle();
await $('pair-last').onclick();
assert.equal(requests[1].get('offset'),'100');
assert.equal(comparisonState.offset,50);
assert.ok($('pair-next').disabled && !$('pair-prev').disabled);
const old=$('pair-prev').onclick();
await $('pair-refresh').onclick();
fail(new Error('PRIVATE'));
await old;
assert.match(page.textContent,/pair.range/);
assert.doesNotMatch(page.textContent,/PRIVATE|pair.failed/);
panel.open=false;
panel.ontoggle();
assert.equal(table.innerHTML,'');
assert.equal(comparisonState.data,null);
""")

    def test_refresh_and_archival_revoke_a_previous_pair(self):
        self.run_js("""
answers.push(async()=>complete,async()=>{throw new Error('PRIVATE');});
await panel.ontoggle();
await $('pair-refresh').onclick();
assert.match(page.textContent,/pair.failed/);
assert.ok(table.hidden && $('pair-save').disabled);
updatePairLists([{id:'listA'}],'listA');
assert.equal(right.value,'');
assert.match(page.textContent,/pair.choose/);
""")
