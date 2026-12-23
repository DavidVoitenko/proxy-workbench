"""Public controls for selective imports, superseded previews and safe file download."""
import shutil
import unittest

from tests.support import web_support as ws


HARNESS = r"""
const assert = require('node:assert/strict');
const fields={}, $=id=>fields[id]??={checked:false,value:'',hidden:false,disabled:false,
  innerHTML:'',textContent:'',focus(){this.focused=true;},
  addEventListener(name,fn){this[name+'Handler']=fn;}};
const panel=$('marks-preview'),picker=$('marks-file'),notes=$('marks-note'),replace=$('marks-replace');
const apply=$('marks-apply'),retry=$('marks-retry'),cancel=$('marks-cancel');
const options=$('marks-fields'),status=$('marks-status');
const fmt=String,esc=String,t=(key,values={})=>key+' '+Object.values(values).join(' ');
const calls=[],answers=[],saved=[],history=[];
let polls=0;
const api=(path,body)=>{calls.push({path,body});return answers.shift()();};
const saveAsFallback=async(blob,name)=>saved.push([JSON.parse(await blob.text()),name]);
const pushHistory=item=>history.push(item),currentTab='help',poll=()=>polls++;
panel.open=false;
panel.showModal=()=>{panel.open=true;};
panel.close=()=>{panel.open=false;panel.closeHandler();};
const document={querySelector:()=>panel.open?panel:null};
const data={kind:'proxy-workbench-annotations',version:1,
  entries:[{proxy:'http://192.0.2.1:8080',favorite:true,tags:['PRIVATE-tag'],note:'PRIVATE-note'}]};
const report=(token,n=1,replaced=0)=>({preview_token:token,
  counts:{total:1,changed:n,added:0,updated:n,unchanged:1-n,favorites_added:0,tags_added:0,
          notes_added:0,notes_kept:0,notes_replaced:replaced}});
function openFile(doc=data,size=256){
  picker.files=[{text:async()=>JSON.stringify(doc),size}];
  return picker.onchange();
}
const wait=()=>new Promise(setImmediate);
"""


@unittest.skipUnless(shutil.which('node'), 'node is required')
class AnnotationTransferBrowserTests(unittest.TestCase):
    def run_js(self, checks):
        ws.node_ok(HARNESS + ws.js_slice('function setupMarkTransfer()', 'async function exportTransferFile(')
                   + '\n(async()=>{\n' + checks + '\n})().catch(err=>{console.error(err);process.exitCode=1;});')

    def test_explicit_note_export_is_reset_after_download(self):
        self.run_js(r"""
const button=$('marks-export');
answers.push(async()=>({...data,entries:[]}));
await button.onclick();
assert.deepEqual(calls[0],{path:'/api/annotations/export',body:{include_notes:false}});
assert.equal(saved.length,0);
$('marks-with-notes').checked=true;
answers.push(async()=>data);
await button.onclick();
assert.equal(calls[1].body.include_notes,true);
assert.deepEqual(saved,[[data,'proxy-workbench-marks.json']]);
assert.equal($('marks-with-notes').checked,false);
assert.ok(!button.disabled);
""")

    def test_old_answer_cannot_reenable_wrong_mode_and_conflict_requires_preview(self):
        self.run_js(r"""
answers.push(async()=>report('a'));
await openFile();
assert.deepEqual(calls[0].body.fields,['favorite','tags']);
assert.ok(!notes.checked && replace.disabled);
assert.doesNotMatch($('marks-counts').innerHTML,/PRIVATE|192\.0/);
let release;
answers.push(()=>new Promise(resolve=>{release=resolve;}),async()=>report('c',1,1));
notes.checked=true;
const old=options.onchange();
assert.ok(apply.disabled);
replace.checked=true;
await options.onchange();
release(report('b',0));
await old;
assert.ok(!apply.disabled);
assert.match(apply.textContent,/confirmReplace 1/);
answers.push(async()=>{throw Object.assign(new Error('conflict'),{status:409});});
await apply.onclick();
assert.equal(calls[3].body.preview_token,'c');
assert.equal(calls[3].body.note_mode,'replace');
assert.ok(apply.disabled && !retry.hidden && panel.open);
answers.push(async()=>report('new',1,1));
await retry.onclick();
let commit;
answers.push(()=>new Promise(resolve=>{commit=resolve;}));
const saving=apply.onclick();
await apply.onclick();
assert.equal(calls.length,6);
assert.equal(calls[5].body.preview_token,'new');
assert.ok(cancel.disabled && options.disabled);
let prevented=false;
panel.cancelHandler({preventDefault(){prevented=true;}});
assert.ok(prevented);
commit({counts:{changed:1},history:{id:'imported'}});
await saving;
assert.ok(!panel.open);
assert.equal(polls,1);
assert.deepEqual(history,[{id:'imported'}]);
""")

    def test_cancel_reopen_and_unchanged_preview_cannot_commit(self):
        self.run_js(r"""
let late;
answers.push(()=>new Promise(resolve=>{late=resolve;}));
const old=openFile();
await wait();
cancel.onclick();
answers.push(async()=>report('same',0));
await openFile();
late(report('late'));
await old;
assert.ok(apply.disabled);
assert.match(status.textContent,/unchanged/);
await apply.onclick();
assert.equal(calls.length,2);
$('marks-favorite').checked=$('marks-tags').checked=false;
await options.onchange();
assert.match(status.textContent,/select/);
assert.equal(calls.length,2);
""")

    def test_wrong_document_and_large_files_never_go_to_the_server(self):
        self.run_js(r"""
await openFile({kind:'proxy-workbench-saved-views',views:[]});
assert.ok(apply.disabled && options.disabled);
assert.match(status.textContent,/invalid/);
cancel.onclick();
await openFile(data,32*1024*1024);
assert.ok(apply.disabled);
assert.match(status.textContent,/large/);
assert.deepEqual(calls,[]);
""")
