"""Browser review of import problems and safe transitions back to a corrected preview."""
import shutil
import unittest

from tests.support import web_support as ws


HARNESS = r"""
const assert = require('node:assert/strict');
const t=(key,data={})=>key+' '+Object.values(data).join(' '), fmt=String, esc=String;
const messages=[], calls=[], replies=[], prompts=[];
const toast=message=>messages.push(message);
let accept=false;
const confirm=message=>{prompts.push(message);return accept;};
const loadCollections=async()=>{};
const fields={};
const $=id=>fields[id]??={disabled:false,hidden:false,innerHTML:'',textContent:'',value:'',
  dataset:{},focus(){this.focused=true;},querySelector(){return {};},querySelectorAll(){return [];},
  closest(){return {hidden:true};},click(){return this.onclick();}};
const tick=()=>new Promise(setImmediate);
const api=(url,body)=>{calls.push({url,body});return replies.shift()();};
const apply=$('import-commit'),text=$('import-text'),file=$('import-source-file');
const button={dataset:{fixLine:'78'},focus(){this.focused=true;}};
$('issue-table').querySelector=()=>button;
$('issue-table').querySelectorAll=()=>[button];
$('import-collection').value='example';
$('import-mode').value='merge';
const plan={format:'txt',mode:'merge',batch_id:'batch',preview_token:'PREVIEW-TOKEN',
  source:{digest:'1234'},collection_id:'example',corrected_count:0,
  reasons:{E_IMPORT_FORMAT:82,E_IMPORT_DUPLICATE_IN_SOURCE:2},
  counts:{total:85,added:1,valid:1,rejected:82,duplicates:2,unchanged:0,removed:0}};
const page={batch_id:'batch',state:'rejected',matched:82,offset:75,limit:25,
 rows:[{line:78,state:'rejected',reason:'E_IMPORT_FORMAT',sample:'PRIVATE'}]};
const seed=async()=>{
  text.value='\n# comment\nbad\n';
  replies.push(async()=>plan,async()=>({...page,offset:0}));
  await runImportPreview();
  await tick();
};
"""


@unittest.skipUnless(shutil.which('node'), 'node is required')
class ImportIssueBrowserTests(unittest.TestCase):
    def run_js(self, checks):
        source=ws.js_slice('let importState =', '// Pools and schedules')
        ws.node_ok(HARNESS + source + '\n(async()=>{setupImportListeners();\n' + checks +
                   '\n})().catch(err=>{console.error(err);process.exitCode=1;});')

    def test_last_page_correction_keeps_line_number_filter_and_original_source(self):
        self.run_js(r"""
await seed();
assert.ok(calls[0].body.compact);
assert.equal(calls[0].body.text,'\n# comment\nbad\n');
assert.doesNotMatch($('issue-table').innerHTML,/PRIVATE/);
assert.match($('import-preview-body').innerHTML,/<b>1<\/b>/);
$('import-issue-reason').value='E_IMPORT_FORMAT';
replies.push(async()=>page);
await $('issue-last').onclick();
assert.equal(calls.at(-1).body.offset,75);
button.onclick();
assert.ok(apply.disabled);
$('fix-address').value='192.0.2.1:8080';
const corrected={...plan,preview_token:'new',batch_id:'fixed',corrected_count:1,
  counts:{...plan.counts,rejected:81,added:2}};
replies.push(async()=>corrected,async()=>({...page,batch_id:'fixed',matched:81}));
await $('fix-recheck').onclick();
await tick();
const preview=calls.at(-2).body;
assert.equal(preview.previous_token,'PREVIEW-TOKEN');
assert.deepEqual(preview.corrections,[{line:78,replacement:'192.0.2.1:8080'}]);
assert.equal(preview.text,text.value);
assert.equal(calls.at(-1).body.offset,75);
assert.equal(calls.at(-1).body.reason,'E_IMPORT_FORMAT');
assert.equal(calls.at(-1).body.preview_token,'new');
assert.equal(importState.editLine,null);
assert.equal(importState.corrections.size,1);
assert.ok(!apply.disabled);
assert.match($('import-corrected').textContent,/82 81/);
replies.push(async()=>plan,async()=>page);
await $('import-undo-fix').onclick();
assert.deepEqual(calls.at(-2).body.corrections,[]);
assert.equal(importState.corrections.size,0);
""")

    def test_bad_correction_stays_editable_and_never_grants_confirmation(self):
        self.run_js("""
await seed();
button.onclick();
$('fix-address').value='bad';
replies.push(async()=>{throw new Error('Rejected');});
await $('fix-recheck').onclick();
assert.equal($('fix-address').value,'bad');
assert.equal($('fix-status').textContent,'Rejected');
assert.equal(importState.corrections.size,0);
assert.ok(apply.disabled);
await runImportCommit();
assert.equal(calls.length,3);
$('fix-cancel').onclick();
assert.ok(!apply.disabled);
assert.equal(importState.plan,plan);
assert.ok(button.focused);
""")

    def test_partial_replace_has_one_explicit_confirmation_and_a_bounded_report(self):
        self.run_js("""
const replace={...plan,mode:'replace',counts:{...plan.counts,removed:3}};
text.value='list';
replies.push(async()=>replace,async()=>page);
await runImportPreview();
await runImportCommit();
assert.equal(calls.length,2);
assert.match(prompts[0],/imp.partial 82/);
assert.match(prompts[0],/fix.removal 3 example/);
accept=true;
let finish;
replies.push(()=>new Promise(resolve=>finish=resolve));
const pending=runImportCommit();
await runImportCommit();
assert.ok(text.disabled && file.disabled);
assert.equal(calls.length,3);
assert.equal(calls[2].body.confirm_removed,3);
assert.equal(calls[2].body.preview_token,plan.preview_token);
assert.equal(calls[2].body.allow_partial,true);
finish({batch_id:'batch',counts:replace.counts,rejected_lines:[7,14,87]});
await pending;
assert.ok(!text.disabled && !file.disabled && apply.disabled);
assert.match($('import-report').innerHTML,/7, 14, 87/);
assert.ok($('import-issues').hidden);
""")

    def test_invalid_empty_replace_and_expired_plan_remain_blocked(self):
        self.run_js("""
text.value='bad';
replies.push(async()=>({...plan,mode:'replace',counts:{...plan.counts,added:0,removed:2}}),async()=>page);
await runImportPreview();
assert.ok(apply.disabled);
assert.match($('import-note').textContent,/fix.emptyReplace/);
replies.push(async()=>plan,async()=>{throw Object.assign(new Error(),{status:409});});
await runImportPreview();
await tick();
assert.ok(apply.disabled);
assert.match($('issue-page').textContent,/fix.expired/);
""")

    def test_late_file_or_page_cannot_override_new_pasted_text(self):
        self.run_js("""
let read,resolve;
file.files=[{size:40,name:'old.txt',text:()=>new Promise(done=>read=done)}];
const old=file.onchange();
text.value='new paste';
text.oninput();
read('old content');
await old;
assert.equal(currentImportSource().text,'new paste');
assert.equal(calls.length,0);
replies.push(async()=>plan,()=>new Promise(done=>resolve=done));
await runImportPreview();
text.value='latest paste';
text.oninput();
resolve(page);
await tick();
assert.ok(apply.disabled);
assert.equal($('issue-table').innerHTML,'');
assert.equal(importState.plan,null);
""")
