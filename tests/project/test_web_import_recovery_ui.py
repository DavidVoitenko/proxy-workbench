"""Exercise the recovery dialog, including stale replies and a second submit."""
import shutil
import unittest

from tests.support import web_support as ws


HARNESS = r"""
const assert=require('node:assert/strict');
const t=(key,data={})=>[key,...Object.values(data)].join(' '), fmt=String, esc=String;
const fields={}, calls=[], replies=[], loaded=[], collectionsState={detailId:null};
const $=id=>fields[id]??={disabled:false,hidden:false,value:'',innerHTML:'',textContent:'',open:false,
  focus(){this.focused=true;},click(){return this.onclick();},showModal(){this.open=true;},
  close(){this.open=false;this.onclose?.();},addEventListener(key,fn){this['on'+key]=fn;},
  scrollIntoView(){this.visible=true;}};
const historyPanel=$('import-history'), panel=$('restore-list'), launch=$('imports-recover');
const check=$('restore-list-preview'), create=$('restore-list-create'), name=$('restore-list-name');
const status=$('restore-list-status'), scope=$('restore-list-scope'), view=$('restore-list-view');
const api=(url,body)=>{calls.push({url,body});return replies.shift()(body);};
const loadCollections=async id=>{
  loaded.push(id);
  if (id) {collectionsState.detailId=id;$('collection-members-box').open=true;}
};
let report={batch:{id:'saved',collection_name:'<local>',state:'committed'},mode:'replace',counts:{removed:4}};
const result=body=>({...body,counts:{removed:4,returned:1,unavailable:1,missing:2,
  selected:body.scope==='all'?3:2},preview_token:'opaque-'+body.scope});
const conflict=code=>async()=>{throw Object.assign(new Error('PRIVATE'),{code,status:409});};
historyPanel.showModal();
"""


@unittest.skipUnless(shutil.which('node'), 'node is required')
class RecoveryDialogTests(unittest.TestCase):
    def run_js(self, checks):
        source = ws.js_slice('function setupListRecovery(', 'function setupImportHistory()')
        ws.node_ok(HARNESS + source + '\n(async()=>{setupListRecovery(historyPanel,()=>report);\n' +
                   checks + '\n})().catch(err=>{console.error(err);process.exitCode=1;});')

    def test_only_confirmed_new_name_and_scope_apply_once_and_open_explicitly(self):
        self.run_js("""
replies.push(result);
await launch.click();
assert.equal(calls[0].url,'/api/import/history/recovery-preview');
assert.equal(calls[0].body.scope,'missing');
assert.ok(panel.open && !create.disabled && !create.hidden);
assert.match($('restore-list-counts').innerHTML,/restoreList.unavailable/);
name.value='  Two <lists>  ';
name.oninput();
await create.click();
assert.equal(calls.length,1);
scope.value='all';
replies.push(result);
await scope.onchange();
assert.match(status.textContent,/Two <lists> 3/);
let complete;
replies.push(()=>new Promise(resolve=>complete=resolve));
const saving=create.click();
assert.ok(create.disabled && scope.disabled && name.disabled);
await create.click();
$('restore-list-close').click();
let blocked=false;
panel.oncancel({preventDefault(){blocked=true;}});
assert.ok(panel.open && blocked);
assert.equal(calls.length,3);
assert.deepEqual(calls.at(-1),{url:'/api/import/history/recover',
  body:{name:'Two <lists>',scope:'all',batch:'saved',preview_token:'opaque-all',confirm_count:3}});
complete({collection:'new',kind:'private',name:'Two <lists>',members:3});
await saving;
assert.ok(view.focused && !view.hidden && create.disabled);
assert.deepEqual(loaded,[undefined]);
assert.ok(historyPanel.open);
await view.click();
assert.ok(!panel.open && !historyPanel.open);
assert.deepEqual(loaded,[undefined,'new']);
assert.ok($('collection-members-box').visible);
""")

    def test_stale_preview_and_failed_apply_never_grant_a_second_attempt(self):
        self.run_js("""
let late;
replies.push(body=>new Promise(resolve=>late=()=>resolve(result(body))));
const opening=launch.click();
name.value='changed';
name.oninput();
late();
await opening;
assert.ok(create.hidden && create.disabled);
replies.push(conflict('name_conflict'));
await check.click();
assert.equal(status.textContent,'restoreList.nameConflict');
name.value='next';
name.oninput();
replies.push(result,conflict('preview_changed'));
await check.click();
await create.click();
assert.equal(status.textContent,'restoreList.changed');
assert.ok(create.hidden && create.disabled && !check.disabled && !name.disabled);
await create.click();
assert.equal(calls.length,4);
replies.push(result,async()=>{throw new Error('PRIVATE');});
await check.click();
await create.click();
assert.equal(status.textContent,'restoreList.uncertain');
assert.ok(create.disabled);
assert.deepEqual(loaded,[]);
""")

    def test_no_empty_collection_no_apply_with_inconsistent_numbers_or_late_data(self):
        self.run_js("""
replies.push(body=>({...body,counts:{removed:4,returned:3,unavailable:1,missing:0,selected:0},
  preview_token:null}));
await launch.click();
assert.equal(status.textContent,'restoreList.already');
assert.ok(create.disabled);
replies.push(body=>({...result(body),counts:{...result(body).counts,selected:4}}));
await check.click();
assert.ok(create.disabled);
assert.equal(status.textContent,'restoreList.failed');
let closeDuring;
replies.push(body=>new Promise(resolve=>closeDuring=()=>resolve(result(body))));
const active=check.click();
panel.close();
closeDuring();
await active;
assert.equal(status.textContent,'');
assert.equal(name.value,'');
assert.equal($('restore-list-counts').innerHTML,'');
assert.ok(historyPanel.open);
""")

    def test_never_offer_recovery_for_non_replacing_or_unsuccessful_imports(self):
        self.run_js("""
const original=report;
for (const other of [null,{...original,mode:'merge'},{...original,counts:{removed:0}},
                     {...original,batch:{state:'cancelled'}},{...original,batch:{state:'failed'}}]) {
  report=other;
  await launch.click();
  assert.ok(!panel.open);
}
assert.equal(calls.length,0);
""")
