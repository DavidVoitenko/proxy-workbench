"""Private search transport, tag actions, and history controls on the Results tab."""
import shutil
import unittest

from tests.support import web_support as ws


@unittest.skipUnless(shutil.which('node'), 'node is required')
class PersonalBrowserTests(unittest.TestCase):
    def test_search_does_not_send_private_values_in_the_url_and_retries_the_correct_page(self):
        ws.node_ok("""
const assert = require('node:assert/strict');
const fields = {}, $ = id => fields[id] ??= {value:'',classList:{contains:()=>true},setAttribute(){}};
const activeQuickFilter=()=>'', resultHostingFilter=()=>'';
let offset=100, resultData=null, resultTargets=[], resultBusy=false, searchTimer;
const log = [];
const api = async (path, body) => {
  log.push([path, JSON.parse(JSON.stringify(body || {}))]);
  return {total:2,scope_digest:'one',rows:[]};
};
function syncSelectionScope(){}
function renderResults(){}
function renderViewTabs(){}
function toast(error){throw new Error(error);}
""" + ws.js_slice('const resultState =', 'function rememberColumns(')
     + ws.js_slice('let pendingLoadResults =', 'function renderCheckHistory(') + r"""
(async()=>{
  $('result-mark').value='tagged';
  $('result-tag').value=' team#A ';
  $('result-note-search').value=' LOCAL-NEEDLE ';
  await loadResults();
  assert.equal(log.length,2);
  assert.deepEqual(log.map(item=>item[0]),['/api/results/query','/api/results/query']);
  assert.deepEqual(log.map(item=>item[1].query.offset),[100,0]);
  for (const [,body] of log) {
    assert.equal(body.query.note_q,'LOCAL-NEEDLE');
    assert.equal(body.query.mark,'tagged');
    assert.equal(body.query.tag,'team#A');
  }
  $('result-mark').value=$('result-tag').value=$('result-note-search').value='';
  await loadResults();
  assert.match(log[2][0],/^\/api\/results[?]/);
  assert.doesNotMatch(log[2][0],/mark=|tag=|note_q=|LOCAL-NEEDLE/);
})().catch(err=>{console.error(err); process.exitCode=1;});
""")

    def test_clicking_a_tag_and_resetting_personal_filters_can_be_undone(self):
        ws.node_ok("""
const assert=require('node:assert/strict');
const fields={}, $=id=>fields[id]??={value:'',dataset:{},addEventListener(key,fn){this[key]=fn;}};
const activeQuickFilter=()=>'', activeResultChip=()=>'all', resultHostingFilter=()=>'';
const document={querySelectorAll:()=>[]};
const lang='en',fmt=String,t=(key,values)=>key+JSON.stringify(values||{});
const esc=s=>String(s).replaceAll('<','&lt;').replaceAll('"','&quot;');
let offset=50, resultData={total:10,generation:'g',profile:'p'},searchTimer;
let reads=0;
function loadResults(){reads++;}
function scheduleResults(){}
""" + ws.js_slice('const resultState =', 'function rememberColumns(')
     + ws.js_slice('function setupPersonalFilters()', 'function renderFreshFile(')
     + ws.js_slice('const resultFilterDefaults =', 'const regionBuckets =')
     + ws.js_slice('function renderRowMarks(row)', 'async function bulkAction(') + """
setupPersonalFilters();
$('result-collection').value='office';
$('result-search').value='8080';
$('result-country').value='FR';
$('result-mark').value='favorite';
$('result-note-search').value='HIDDEN TERM';
$('result-rows').click({target:{closest:()=>({dataset:{resultTag:'Team A'}})}});
assert.equal($('result-tag').value,'Team A');
assert.equal(offset,0);
assert.ok($('personal-filters').open);
const original = resultQuery();
renderResultFilters(resultData);
assert.doesNotMatch($('result-filter-summary').innerHTML,/HIDDEN TERM/);
$('result-marks-clear').onclick();
assert.equal(resultQuery().tag,undefined);
assert.equal(resultQuery().mark,undefined);
assert.equal(resultQuery().note_q,undefined);
assert.equal(resultQuery().collection,'office');
assert.equal(resultQuery().country,'FR');
assert.equal(resultQuery().q,'8080');
changeResultFilter('undo');
assert.deepEqual(resultQuery(),original);
assert.equal(reads,3);
updateTagSuggestions(['<evil>']);
assert.doesNotMatch($('result-tag-suggestions').innerHTML,/<evil>/);
assert.doesNotMatch(renderRowMarks({tags:['<evil>'],note:'<bad>'}),/<evil>|<bad>/);
""")

    def test_history_after_reload_undo_last_once_and_no_duplicate_entry(self):
        ws.node_ok("""
const assert=require('node:assert/strict');
const nodes={}, $=id=>nodes[id]??={querySelectorAll(){return [];},focus(){},showModal(){this.open=true;},close(){this.open=false;}};
const lang='en',wordsNow=()=>lang,t=(key,params)=>key+JSON.stringify(params||{}),fmt=String,esc=String;
let reloads=0;
const calls=[],api=async (path,body)=>{
  calls.push([path,body.id,body.preview_token]);
  if(path==='/api/history/undo-preview') return {id:body.id,allowed:true,reason:'ready',counts:{addresses:1},preview_token:'abc'};
  return {undone:body.id};
};
const toast=()=>{},loadResults=()=>reloads++;
""" + ws.js_slice('let historyBusy =', 'async function loadMatrix()') + """
(async()=>{
  const latest=$('history-undo-last');
  const item={id:'a',kind:'annotations',summary:'favorite: 1',count:1,recoverable:true};
  renderActionHistory([{...item,id:'old',undone:true},item]);
  pushHistory(item);
  assert.equal(($('history-list').innerHTML.match(/data-history-id="a"/g)||[]).length,1);
  const once=latest.onclick;
  await Promise.all([once(),once()]);
  assert.deepEqual(calls,[['/api/history/undo-preview','a',undefined]]);
  assert.equal(reloads,0);
  await Promise.all([confirmHistoryUndo(),confirmHistoryUndo()]);
  assert.deepEqual(calls[1],['/api/history/undo','a','abc']);
  assert.equal(calls.length,2);
  assert.equal(reloads,1);
  assert.ok(latest.disabled);
  assert.ok(!$('history-list').innerHTML.includes('data-undo='));
})().catch(err=>{console.error(err);process.exitCode=1;});
""")

    def test_external_undo_refreshes_once_when_the_window_returns(self):
        ws.node_ok("""
const assert=require('node:assert/strict');
let currentTab='results', lastFinished=null, lastResultPublication=null, lastLiveReload=0;
let resultsWhenVisible=false, calls=0, visible;
const document={hidden:true,addEventListener(key,fn){visible=fn;}};
function loadResults(){calls++;}
""" + ws.js_slice('function markHistoryKey(', 'const providerCell =') + """
const saved=[{id:'one',kind:'annotations',recoverable:true}];
const undone=[{...saved[0],undone:true}];
assert.notEqual(markHistoryKey(saved),markHistoryKey(undone));
const status={export:{generation:'A'},history:undone};
followPublishedResults(status,markHistoryKey(saved)!==markHistoryKey(undone));
assert.equal(calls,0);
document.hidden=false;
visible();
followPublishedResults(status,false);
visible();
assert.equal(calls,1);
""")
