"""Cross-page edits use a local draft and never silently expand to the full page."""
import shutil
import unittest

from tests.support import web_support as ws


HARNESS = r"""
const assert=require('node:assert/strict');
const fields={}, window={}, fmt=String, ms=n=>n+' ms', currentTab='results', messages=[];
const t=(key,data={})=>[key,...Object.values(data)].join(' ');
const esc=value=>String(value).replaceAll('<','&lt;').replaceAll('"','&quot;');
const toast=value=>messages.push(value);
const $=id=>fields[id]??={disabled:false,hidden:false,textContent:'',value:'',checked:false,innerHTML:'',open:false,
  classList:{toggle(){}},setAttribute(){},focus(){this.focused=true;},
  click(){return this.onclick();},showModal(){this.open=true;},close(){this.open=false;this.onclose();},
  addEventListener(key,fn){this['on'+key]=fn;}};
const collectionsState={items:[]},collectionLabel=item=>item.name;
const resultState={loading:false,digest:'scope',selectionScope:'scope',scope:'page'};
const sample=(n,revision=1)=>({proxy:'http://192.0.2.1:'+(8000+n),detail_token:'PRIVATE-'+n+'-'+revision,
  access_revision:revision,note:'PRIVATE-note',latency_ms:n,freshness:'fresh',country:'DE'});
const data1={scope_digest:'scope',offset:0,rows:[sample(0),sample(0,2),sample(1)]};
const data2={scope_digest:'scope',offset:50,rows:Array.from({length:26},(_,i)=>sample(i+2))};
let resultData, boxes, labels=[];
const listeners={};
const document={
 querySelectorAll: selector=>selector==='.proxy-select-box'?boxes:[],
 addEventListener:(key,fn)=>listeners[key]=fn,dispatchEvent:event=>listeners[event.type]?.()
};
const panel=$('selection-review'), opener=$('selection-count'), master=$('select-all-proxies'),
  records=$('selection-entries'), search=$('selection-search'), where=$('selection-location'),
  save=$('selection-save'), scope=$('results-scope-select');
records.querySelectorAll=()=>labels=Array.from(records.innerHTML.matchAll(/data-picked="(\d+)"/g),m=>({dataset:{picked:m[1]}}));
function page(data){
 resultData=data;
 boxes=data.rows.map(item=>({dataset:{proxy:item.proxy},checked:false}));
 updateSelectionUI();
}
"""


@unittest.skipUnless(shutil.which('node'), 'node is required')
class SelectionReviewTests(unittest.TestCase):
    def run_js(self, checks):
        source=((ws.APP_JS.parent/'selection.js').read_text(encoding='utf-8')
                +ws.js_slice('const selectedProxies =', 'function telegramResultLink(')
                +ws.js_slice('const pageControlIds =', 'const duplicateCodes =')
                +ws.js_slice('function displayPageRange(', 'async function loadImportIssues(')
                +ws.js_slice('function syncSelectionScope(', 'function applySavedView('))
        ws.node_ok('\n(async()=>{\n' + HARNESS + source + '\nsetupSelectionReview();page(data1);\n' +
                   checks + '\n})().catch(err=>{console.error(err);process.exitCode=1;});')

    def test_selecting_a_revision_updates_its_siblings_and_the_scope(self):
        self.run_js("""
selectMeasurements(data1,true,1);
assert.deepEqual(boxes.map(box=>box.checked),[true,true,false]);
assert.equal(selectedProxies.size,1);
assert.equal(selectedMeasurement(sample(0).proxy).detail_token,'PRIVATE-0-2');
assert.equal(scope.value,'selected');
assert.equal(resultState.scope,'selected');
assert.ok(master.indeterminate && !master.checked);
selectMeasurements(data1,true);
assert.equal(selectedMeasurement(sample(0).proxy).access_revision,2);
assert.ok(master.checked && !master.indeterminate);
selectMeasurements(data1,false);
assert.ok(!master.checked && !master.indeterminate);
assert.equal(selectedProxies.size,0);
assert.ok(opener.disabled);
assert.equal(resultState.scope,'selected');
""")

    def test_cross_page_search_and_pending_removals_only_commit_on_save(self):
        self.run_js("""
selectMeasurements(data1,true);
page(data2);
selectMeasurements(data2,true);
opener.click();
assert.match($('selection-range').textContent,/1 15 28/);
assert.equal(labels.length,15);
assert.doesNotMatch(records.innerHTML,/PRIVATE/);
$('picked-last').click();
assert.equal(labels.length,13);
where.value='elsewhere';where.onchange();
assert.equal(labels.length,2);
$('selection-remove-matching').click();
assert.match($('selection-status').textContent,/26 2/);
assert.equal(selectedProxies.size,28);
$('selection-cancel').click();
assert.equal(selectedProxies.size,28);
opener.click();
search.value=':8000';search.oninput();
$('selection-keep-matching').click();
assert.match($('selection-status').textContent,/1 27/);
$('selection-revert').click();
assert.match($('selection-status').textContent,/28 0/);
$('selection-keep-matching').click();
save.click();
assert.deepEqual([...selectedProxies],[sample(0).proxy]);
assert.ok(!panel.open && !master.checked);
assert.equal(records.innerHTML,'');
page(data1);
assert.deepEqual(boxes.map(box=>box.checked),[true,true,false]);
""")

    def test_scope_change_invalidates_open_draft_and_discards_measurements(self):
        self.run_js("""
selectMeasurements(data1,true);
opener.click();
labels[0].checked=false;
labels[0].onchange();
assert.equal(selectedProxies.size,2);
resultState.digest='new';
syncSelectionScope('new');
assert.equal(selectedProxies.size,0);
assert.equal(selectedMeasurements.size,0);
assert.ok(save.disabled);
assert.equal(records.innerHTML,'');
assert.equal($('selection-status').textContent,'picked.changed');
save.click();
assert.equal(selectedProxies.size,0);
""")

    def test_stale_input_and_exceeding_limit_do_not_select_any_partial_page(self):
        self.run_js("""
resultState.loading=true;
selectMeasurements(data1,true,1);
assert.equal(selectedProxies.size,0);
resultState.loading=false;
page(data2);
selectMeasurements(data1,true);
assert.equal(selectedProxies.size,0);
for(let n=100;n<1099;n++)selectedProxies.add(sample(n).proxy);
selectMeasurements(data2,true);
assert.equal(selectedProxies.size,999);
assert.equal(messages.at(-1),'picked.limit');
assert.ok(boxes.every(box=>!box.checked));
""")

    def test_collection_contains_entire_draft_across_pages_excluding_unchecked_addresses(self):
        self.run_js("""
const calls=[], refreshed=[];
let activeTab='results';
const loadCollections=async id=>{refreshed.push(id);};
const showTab=tab=>{activeTab=tab;};
const api=async(url,body)=>{
  calls.push({url,body});
  if(url.endsWith('-preview'))return {name:body.name,members:body.items.length,preview_token:'session-preview'};
  return {name:body.name,members:body.items.length,collection:'copy',kind:'private'};
};
selectMeasurements(data1,true,1);
selectMeasurements(data1,true,2);
page(data2);
selectMeasurements(data2,true,0);
opener.click();
labels[1].checked=false;
labels[1].onchange();
where.value='here';where.onchange();
$('selection-to-collection').click();
const target=$('picked-collection'), input=$('picked-collection-name');
const preview=$('picked-collection-check'),create=$('picked-collection-create');
assert.ok(target.open && input.focused && create.disabled);
assert.match($('picked-collection-size').textContent,/count 2/);
assert.doesNotMatch($('picked-collection-members').innerHTML,/PRIVATE|8001/);
input.value='  Snapshot  ';input.oninput();
await preview.click();
assert.deepEqual(calls[0],{url:'/api/collections/from-selection-preview',body:{
  name:'Snapshot',items:[{proxy:sample(0).proxy,detail_token:'PRIVATE-0-2'},{proxy:sample(2).proxy,detail_token:'PRIVATE-2-1'}]}});
assert.ok(!create.disabled);
input.value='Different';input.oninput();
await create.click();
assert.equal(calls.length,1);
await preview.click();
const saving=create.click();
await create.click();
await saving;
assert.equal(calls.length,3);
assert.deepEqual(calls[2],{url:'/api/collections/from-selection',body:{
  ...calls[1].body,confirm_count:2,preview_token:'session-preview'}});
assert.deepEqual(refreshed,[undefined]);
assert.equal(activeTab,'results');
assert.ok(!$('picked-collection-view').hidden);
assert.equal(selectedProxies.size,3);
await $('picked-collection-view').click();
assert.equal(activeTab,'sources');
assert.deepEqual(refreshed,[undefined,'copy']);
assert.ok(!target.open && !panel.open);
assert.equal($('picked-collection-members').innerHTML,'');
assert.equal(input.value,'');
""")

    def test_collection_rejects_stale_preview_and_rechecks_after_name_conflict(self):
        self.run_js("""
const replies=[];
const api=()=>replies.shift()();
selectMeasurements(data1,true);
opener.click();
$('selection-to-collection').click();
const input=$('picked-collection-name'),message=$('picked-collection-status');
const preview=$('picked-collection-check'),create=$('picked-collection-create');
input.value='New';input.oninput();
let late;
replies.push(()=>new Promise(resolve=>late=resolve));
const first=preview.click();
input.value='Edit';input.oninput();
late({name:'New',members:2,preview_token:'superseded'});
await first;
assert.ok(create.disabled && !preview.disabled);
replies.push(async()=>{throw Object.assign(new Error('PRIVATE'),{code:'name_conflict'});});
await preview.click();
assert.equal(message.textContent,'restoreList.nameConflict');
assert.ok(!input.disabled && !preview.disabled && create.disabled);
input.value='Safe';input.oninput();
replies.push(async()=>({name:'Safe',members:2,preview_token:'valid'}));
await preview.click();
replies.push(async()=>{throw Object.assign(new Error('PRIVATE'),{code:'selection_changed'});});
await create.click();
assert.equal(message.textContent,'pickedList.stale');
assert.ok(input.disabled && preview.disabled && create.disabled);
$('picked-collection-close').click();
assert.ok(panel.open && !$('picked-collection').open);
assert.equal(selectedProxies.size,2);
""")

    def test_cannot_save_an_empty_draft_or_an_obsolete_result_scope(self):
        self.run_js("""
selectMeasurements(data1,true);
opener.click();
$('selection-remove-matching').click();
assert.ok($('selection-to-collection').disabled);
$('selection-revert').click();
$('selection-to-collection').click();
const api=()=>{throw new Error('must not fetch stale selection');};
const input=$('picked-collection-name');
input.value='New';input.oninput();
resultState.digest='next';
syncSelectionScope('next');
await $('picked-collection-check').click();
assert.equal($('picked-collection-status').textContent,'pickedList.stale');
assert.ok($('picked-collection-create').disabled && $('selection-to-collection').disabled);
""")

    def test_existing_destination_displays_overlaps_and_adds_only_missing_addresses(self):
        self.run_js("""
collectionsState.items=[
  {id:'private',name:'A',kind:'private'}, {id:'two',name:'A',kind:'private'},
  {id:'archive',name:'old',kind:'private',archived:true}, {id:'pub',name:'Public',kind:'public'}
];
const calls=[],refreshed=[],loadCollections=async id=>{refreshed.push(id);};
const api=async(url,body)=>{
  calls.push({url,body});
  const result={collection:'private',kind:'private',name:'A',members:2,already:[sample(0).proxy],added:1};
  return url.endsWith('-preview')?{...result,preview_token:'go'}:result;
};
selectMeasurements(data1,true);
opener.click();
$('selection-to-collection').click();
const target=$('picked-collection-target'),check=$('picked-collection-check'),submit=$('picked-collection-create');
const members=$('picked-collection-members'),status=$('picked-collection-status');
assert.ok(target.focused && !$('picked-collection-chooser').hidden);
assert.match(target.innerHTML,/A · private/);
assert.match(target.innerHTML,/A · two/);
assert.doesNotMatch(target.innerHTML,/archive|Public/);
target.value='private';target.onchange();
assert.ok($('picked-collection-field').hidden && submit.disabled && !check.disabled);
await check.click();
assert.match(members.innerHTML,/pickedList.fresh 1.*8001.*pickedList.known 1.*8000/);
assert.doesNotMatch(members.innerHTML,/PRIVATE/);
assert.equal(status.textContent,'pickedList.ready A 1 1');
assert.ok(!submit.disabled);
const saveInFlight=submit.click();
assert.ok(target.disabled && submit.disabled);
await submit.click();
await saveInFlight;
assert.equal(status.textContent,'pickedList.done A 1 1');
assert.ok(!$('picked-collection-view').hidden && $('picked-collection-chooser').hidden);
assert.equal(calls.length,2);
assert.deepEqual(calls[0].body,{collection:'private',items:[0,1].map(n=>({
  proxy:sample(n).proxy,detail_token:sample(n).detail_token}))});
assert.deepEqual(calls[1].body,{...calls[0].body,confirm_count:1,preview_token:'go'});
assert.deepEqual(refreshed,[undefined]);
assert.equal(selectedProxies.size,2);
""")

    def test_switching_destination_ignores_late_reply_and_noop_cannot_be_submitted(self):
        self.run_js("""
collectionsState.items=['A','B'].map(id=>({id,name:id,kind:'private'}));
const replies=[],api=()=>replies.shift()();
selectMeasurements(data1,true);
opener.click();
$('selection-to-collection').click();
const target=$('picked-collection-target'),check=$('picked-collection-check'),submit=$('picked-collection-create');
const status=$('picked-collection-status');
target.value='A';target.onchange();
let release;
const preview={collection:'A',name:'A',kind:'private',members:2,already:[],added:2,preview_token:'go'};
replies.push(()=>new Promise(resolve=>release=resolve));
const first=check.click();
target.value='B';target.onchange();
replies.push(async()=>({...preview,collection:'B',name:'B',added:0,
  already:[sample(0).proxy,sample(1).proxy],preview_token:''}));
await check.click();
release(preview);
await first;
assert.match(status.textContent,/pickedList.allKnown B/);
assert.ok(submit.disabled);
await submit.click();
assert.match(status.textContent,/pickedList.allKnown B/);
target.value='A';target.onchange();
replies.push(async()=>preview);
await check.click();
assert.ok(!submit.disabled);
target.value='';target.onchange();
assert.ok(submit.disabled && !$('picked-collection-field').hidden);
assert.doesNotMatch($('picked-collection-members').innerHTML,/pickedList.known/);
""")

    def test_list_change_during_confirmation_revokes_preview_and_refreshes_destinations(self):
        self.run_js("""
collectionsState.items=[{id:'p',name:'A',kind:'private'}];
const loadCollections=async()=>{collectionsState.items=[{id:'p',name:'B',kind:'private'}];};
const api=async(url,body)=>{
  if(url.endsWith('-preview'))return {collection:'p',kind:'private',name:'A',members:2,already:[],added:2,preview_token:'go'};
  throw Object.assign(new Error('PRIVATE'),{code:'collection_changed'});
};
selectMeasurements(data1,true);
opener.click();
$('selection-to-collection').click();
const target=$('picked-collection-target'),check=$('picked-collection-check'),submit=$('picked-collection-create');
target.value='p';target.onchange();
await check.click();
await submit.click();
assert.ok(submit.disabled && !target.disabled && !check.disabled);
assert.equal(target.value,'p');
assert.match(target.innerHTML,/>B</);
assert.equal($('picked-collection-status').textContent,'pickedList.changed');
await check.click();
assert.ok(submit.disabled);
assert.equal($('picked-collection-status').textContent,'pickedList.changed');
""")
