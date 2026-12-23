"""Unsaved drafts, version conflicts and single-row saves inside the details dialog."""
import shutil
import unittest

from tests.support import web_support as ws


HARNESS = r"""
const assert = require('node:assert/strict');
const fields = {}, $ = id => fields[id] ??= {value:'',checked:false,hidden:false,disabled:false,
  textContent:'',innerHTML:'',focus(){this.focused=true;}};
const fmt = String, t = key => key, esc = s => String(s).replaceAll('<','&lt;').replaceAll('"','&quot;');
const localStorage = {setItem(){throw new Error('draft persisted')}}, sessionStorage = localStorage;
const history=[], requests=[];
let refreshes=0;
function pushHistory(item){history.push(item);}
function loadResults(){refreshes++;}
const first = {proxy:'http://192.0.2.1:8080',favorite:false,tags:['A','B'],note:'old',
  detail_token:'selected-measurement',detailContext:{query:{min_success:1},targets:[]},
  annotation_versions:{favorite:'f1',tags:'t1',note:'n1'}};
const other = {...first,proxy:'http://192.0.2.2:8080',tags:[],note:''};
const newer = {...first,note:'their text',tags:['A','B','C'],favorite:true,
  annotation_versions:{favorite:'f2',tags:'t2',note:'n2'}};
let detailRow=first, api = async (path, body) => {requests.push({path,body});throw new Error('offline');};
const edit = text => {$('edit-note').value=text; $('edit-note').oninput();};
const pending = tag => {$('edit-tag').value=tag; $('edit-tag').oninput();};
const remove = index => $('edit-tags').onclick({target:{closest:()=>({dataset:{removeMark:index}})}});
"""


@unittest.skipUnless(shutil.which('node'), 'node is required')
class AnnotationEditorBrowserTests(unittest.TestCase):
    def run_js(self, checks):
        ws.node_ok(HARNESS + ws.js_slice('const markDrafts =', 'let detailsRequestSeq =') +
                   '\n(async()=>{setupMarkEditor();openMarkEditor(first);\n' + checks +
                   '\n})().catch(err=>{console.error(err);process.exitCode=1;});')

    def test_address_specific_draft_survives_close_and_can_be_discarded(self):
        self.run_js("""
assert.ok($('edit-save').disabled);
edit('new text');
pending('pending');
closeMarkEditor();
assert.equal($('edit-note').value,'');
openMarkEditor(other);
assert.equal($('edit-note').value,'');
assert.equal($('edit-tag').value,'');
closeMarkEditor();
openMarkEditor(first);
assert.equal($('edit-note').value,'new text');
assert.equal($('edit-tag').value,'pending');
assert.ok($('detail-editor').open);
assert.equal($('edit-status').textContent,'edit.restored');
$('edit-discard').onclick();
assert.equal($('edit-note').value,'old');
assert.equal($('edit-tag').value,'');
assert.equal(markDrafts.size,0);
assert.deepEqual(requests,[]);
""")

    def test_save_sends_only_changed_fields_includes_pending_tag_and_prevents_double_submit(self):
        self.run_js("""
let finish;
api=(path,body)=>new Promise(resolve=>{requests.push({path,body});finish=resolve;});
remove(0);
pending('  new  ');
edit('text');
const saving=saveMarks();
await saveMarks();
assert.equal(requests.length,1);
assert.deepEqual(requests[0],{path:'/api/annotations/edit',body:{
  proxy:first.proxy,changes:{tags:['B','new'],note:'text'},annotation_versions:first.annotation_versions}});
assert.ok($('edit-fields').disabled);
finish({...newer,tags:['B','new'],note:'text',history:{id:'saved'},changed:true});
await saving;
assert.equal(refreshes,1);
assert.deepEqual(history,[{id:'saved'}]);
assert.equal($('edit-favorite').checked,true);
assert.equal($('edit-note').value,'text');
assert.ok($('edit-save').disabled);
await saveMarks();
assert.equal(requests.length,1);
""")

    def test_conflict_requires_review_then_replays_only_user_tag_edits(self):
        self.run_js("""
remove(0);
pending('D');
edit('my text');
api=async(path,body)=>{
  requests.push({path,body});
  if(path==='/api/annotations/edit') throw Object.assign(new Error('changed'),{status:409});
  return newer;
};
await saveMarks();
assert.equal(requests.length,2);
assert.deepEqual(requests[1],{path:'/api/result-detail',body:{
  proxy:first.proxy,detail_token:first.detail_token,query:first.detailContext.query}});
assert.equal($('edit-note').value,'my text');
assert.match($('edit-latest').textContent,/their text/);
assert.ok(!$('edit-conflict').hidden && $('edit-save').disabled);
await saveMarks();
assert.equal(requests.length,2);
$('edit-keep').onclick();
assert.deepEqual(readMarkFields(),{note:'my text',tags:['B','C','D'],favorite:true});
assert.ok(!$('edit-save').disabled && $('edit-conflict').hidden);
assert.equal(requests.length,2);
api=async(path,body)=>{
  assert.deepEqual(body.annotation_versions,newer.annotation_versions);
  assert.deepEqual(body.changes,{tags:['B','C','D'],note:'my text'});
  return {...newer,...body.changes,changed:true};
};
await saveMarks();
assert.equal(refreshes,1);
assert.equal($('edit-status').textContent,'edit.saved');
""")

    def test_conflicting_draft_can_be_replaced_without_a_write(self):
        self.run_js("""
edit('draft');
closeMarkEditor();
openMarkEditor(newer);
assert.ok(!$('edit-conflict').hidden);
$('edit-use').onclick();
assert.equal($('edit-note').value,'their text');
assert.equal($('edit-favorite').checked,true);
assert.deepEqual(readMarkFields().tags,['A','B','C']);
assert.ok($('edit-save').disabled);
assert.equal(markDrafts.size,0);
assert.equal(requests.length,0);
""")

    def test_input_is_escaped_failed_save_keeps_draft_readonly_view_cannot_submit(self):
        self.run_js("""
pending('<b>test</b>');
$('edit-tag').onkeydown({key:'Enter',preventDefault(){}});
assert.doesNotMatch($('edit-tags').innerHTML,/<b>/);
assert.match($('edit-tags').innerHTML,/&lt;b>/);
edit('draft');
await saveMarks();
assert.equal($('edit-note').value,'draft');
assert.equal($('edit-status').textContent,'edit.failed');
closeMarkEditor();
openMarkEditor({...other,note:'<i>saved</i>',annotation_versions:null});
assert.ok($('edit-fields').hidden && $('edit-actions').hidden);
assert.match($('edit-readonly').textContent,/<i>saved/);
await saveMarks();
assert.equal(requests.length,1);
""")
