"""Client-side history filters, pagination, stale previews and explicit confirmation."""
import shutil
import unittest

from tests.support import web_support as ws


HARNESS = r"""
const assert = require('node:assert/strict');
const nodes = {}, $ = id => nodes[id] ??= {
  disabled:false,textContent:'',value:'',innerHTML:'',hidden:false,open:false,
  showModal(){this.open=true;},close(){this.open=false;this.closeHandler();},
  querySelectorAll(){return [];},focus(){this.focused=true;},
  addEventListener(name,fn){this[name+'Handler']=fn;}
};
const t=(key,params={})=>key+' '+Object.values(params).join(' '), fmt=String, esc=String, lang='en', wordsNow=()=>lang;
const requests=[],answers=[],notifications=[];
let reloads=0;
const toast=msg=>notifications.push(msg);
function loadResults(){reloads++;}
const api=(path,body)=>{requests.push({path,body});return answers.shift()();};
const dialog=$('activity-dialog'),list=$('activity-entries'),status=$('activity-status');
const confirm=$('activity-confirm'),count=$('activity-count');
const rows=Array.from({length:50},(_,i)=>({id:'id'+i,kind:'annotations',count:i+1,
  at:Date.now()/1000-i*3600*24,summary:(i%2?'note':'tag')+': '+(i+1),recoverable:true,undone:i===2}));
const ready=id=>({id,allowed:true,reason:'ready',counts:{addresses:4,notes_restored:2, tags_added:1},preview_token:'proof'});
"""


@unittest.skipUnless(shutil.which('node'), 'node is required')
class ActivityBrowserTests(unittest.TestCase):
    def run_js(self, checks):
        ws.node_ok(HARNESS + ws.js_slice('let historyBusy =', 'async function loadMatrix()') +
                   '\n(async()=>{setupActionLog();\n' + checks +
                   '\n})().catch(err=>{console.error(err);process.exitCode=1;});')

    def test_limit_filters_scope_time_sort_and_last_page_are_local(self):
        self.run_js("""
answers.push(async()=>({entries:rows}));
await $('activity-open').onclick();
assert.equal(requests[0].path,'/api/history?limit=50');
assert.equal((list.innerHTML.match(/<time>/g)||[]).length,8);
assert.ok($('activity-prev').disabled);
for(let i=0;i<6;i++) $('activity-next').onclick();
assert.match(count.textContent,/49 50 50 50/);
assert.ok($('activity-next').disabled);
$('activity-order').onclick();
assert.match(list.innerHTML,/results.note.*50/);
$('activity-category').value='tag';
$('activity-category').onchange();
assert.match(count.textContent,/1 8 25 50/);
$('activity-state').value='undone';
$('activity-state').onchange();
assert.match(count.textContent,/1 1 1 50/);
assert.doesNotMatch(list.innerHTML,/data-review=/);
$('activity-period').value='1';
$('activity-period').onchange();
assert.match(count.textContent,/activity.filtered/);
$('activity-clear').onclick();
$('activity-search').value='ReSuLtS.NoTe';
$('activity-search').oninput();
assert.match(count.textContent,/1 8 25 50/);
assert.equal(requests.length,1);
""")

    def test_cancelled_and_superseded_preview_cannot_confirm(self):
        self.run_js("""
let late;
answers.push(()=>new Promise(resolve=>late=resolve),async()=>ready('id1'));
const old=reviewUndo(rows[0]);
assert.ok(confirm.disabled);
$('activity-back').onclick();
await reviewUndo(rows[1]);
late(ready('id0'));
await old;
assert.equal(activity.review.item.id,'id1');
assert.ok(!confirm.disabled);
assert.match($('activity-effects').innerHTML,/activity.notes_restored/);
assert.doesNotMatch($('activity-effects').innerHTML,/proof|PRIVATE/);
$('activity-back').onclick();
await confirmHistoryUndo();
assert.equal(requests.length,2);
assert.equal(reloads,0);
""")

    def test_stale_token_requires_review_before_retry_and_preserves_filters(self):
        self.run_js("""
answers.push(async()=>({entries:rows}),async()=>ready('id0'),
             async()=>{throw Object.assign(new Error(),{status:409});});
await $('activity-open').onclick();
$('activity-category').value='tag';
$('activity-category').onchange();
await reviewUndo(rows[0],true);
await confirmHistoryUndo();
assert.match(status.textContent,/activity.changed/);
assert.ok(confirm.disabled);
assert.equal(reloads,0);
await confirmHistoryUndo();
assert.equal(requests.length,3);
answers.push(async()=>({...ready('id0'),preview_token:'new'}),async()=>({undone:'id0'}),
             async()=>({entries:rows.map(r=>({...r,undone:r.id==='id0'}))}));
await $('activity-retry').onclick();
await confirmHistoryUndo();
assert.deepEqual(requests[4].body,{id:'id0',preview_token:'new'});
assert.equal(reloads,1);
assert.ok(dialog.open && !$('activity-browse').hidden);
assert.equal($('activity-category').value,'tag');
assert.match(count.textContent,/1 8 25 50/);
""")

    def test_refused_or_unknown_actions_never_show_private_text_or_offer_undo(self):
        self.run_js("""
for(const reason of ['legacy','conflict','unavailable','undone']) {
  answers.push(async()=>({id:'id0',reason,allowed:false,preview_token:null}));
  await reviewUndo({...rows[0],summary:'PRIVATE-raw',secret:'PRIVATE-value'});
  assert.ok(confirm.disabled);
  assert.match(status.textContent,new RegExp('activity.'+reason));
  assert.doesNotMatch($('activity-target').textContent,/PRIVATE/);
  await confirmHistoryUndo();
  $('activity-back').onclick();
}
assert.equal(requests.length,4);
assert.ok(requests.every(r=>r.path==='/api/history/undo-preview'));
""")

    def test_failure_does_not_leave_rows_from_a_previous_request(self):
        self.run_js("""
answers.push(async()=>({entries:rows}),async()=>{throw new Error('PRIVATE');});
await $('activity-open').onclick();
assert.ok(list.innerHTML.length);
await $('activity-refresh').onclick();
assert.equal(list.innerHTML,'');
assert.match(count.textContent,/activity.failed/);
assert.doesNotMatch(count.textContent,/PRIVATE/);
assert.ok(!$('activity-refresh').disabled);
""")
