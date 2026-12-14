"""Cross-page edits use a local draft and never silently expand to the full page."""
import shutil
import unittest

from tests import web_support as ws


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
        ws.node_ok(HARNESS + source + '\nsetupSelectionReview();page(data1);\n' + checks)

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
