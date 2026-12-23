"""Client preview for multi-address edits, including clearing, conflict and late responses."""
import shutil
import unittest

from tests.support import web_support as ws


HARNESS=r"""
const assert=require('node:assert/strict');
const fields={}, fmt=String, esc=String, t=(key,data={})=>[key,...Object.values(data)].join(' ');
const $=id=>fields[id]??={disabled:false,hidden:false,textContent:'',value:'',checked:false,innerHTML:'',open:false,
  focus(){this.focused=true;},click(){return this.onclick();},showModal(){this.open=true;},close(){this.open=false;this.onclose();}};
let offset=50,loads=0;
const resultState={scope:'all_matching',loading:false,digest:'current'};
const selectedProxies=new Set(['http://192.0.2.1:8000']);
const resultQuery=()=>({view:'all',offset});
const calls=[],replies=[],history=[],messages=[];
const loadResults=()=>loads++, pushHistory=entry=>history.push(entry), toast=text=>messages.push(text);
const api=(path,body)=>{calls.push({path,body});return replies.shift()();};
const counts={rows:76,addresses:75,changed:70,unchanged:5,created_notes:70,overwritten_notes:0,cleared_notes:0,protected_notes:5};
const reply=value=>replies.push(()=>value);
const panel=$('mark-batch'), apply=$('mark-batch-apply'), mode=$('mark-batch-mode');
const allow=$('mark-batch-authorize'), confirm=$('mark-batch-confirmation'), status=$('mark-batch-status');
const note=$('bulk-note-input');
note.value='<private>';
"""


@unittest.skipUnless(shutil.which('node'), 'node is required')
class BulkReviewTests(unittest.TestCase):
    def run_js(self, checks):
        source=ws.js_slice('let markReviewRequest =', 'async function currentSettingsPayload()')
        ws.node_ok(HARNESS + source + '\n(async()=>{\n' + checks +
                   '\n})().catch(err=>{console.error(err);process.exitCode=1;});')

    def test_fill_first_replacement_requires_explicit_confirmation_and_one_submit(self):
        self.run_js("""
reply({counts,preview_token:'first'});
await bulkAction('note');
assert.ok(panel.open && confirm.hidden && !apply.disabled);
assert.equal(calls[0].path,'/api/results/marks-preview');
assert.equal(calls[0].body.note_mode,'empty');
assert.equal($('mark-batch-value').textContent,'<private>');
assert.match($('mark-batch-counts').innerHTML,/protected_notes/);
mode.value='replace';
const replace={...counts,overwritten_notes:5,protected_notes:0,changed:75,unchanged:0};
reply({counts:replace,preview_token:'replacement'});
await mode.onchange();
assert.ok(!confirm.hidden && apply.disabled && !allow.checked);
await apply.click();
assert.equal(calls.length,2);
allow.checked=true;allow.onchange();
let finish;
replies.push(()=>new Promise(resolve=>finish=resolve));
const pending=apply.click();
await apply.click();
$('mark-batch-close').click();
assert.ok(panel.open && apply.disabled && mode.disabled);
assert.equal(calls.length,3);
assert.equal(calls[2].path,'/api/results/marks-apply');
assert.deepEqual(calls[2].body,{...calls[1].body,preview_token:'replacement'});
finish({counts:replace,history:{id:'single'}});
await pending;
assert.ok(!panel.open);
assert.equal(note.value,'');
assert.equal($('mark-batch-value').textContent,'');
assert.deepEqual(history,[{id:'single'}]);
assert.equal(loads,1);
assert.doesNotMatch(messages.join(','),/private/);
""")

    def test_clear_conflict_preserves_draft_and_demands_new_consent(self):
        self.run_js("""
note.value='';
const clearing={...counts,changed:5,unchanged:70,created_notes:0,protected_notes:0,cleared_notes:5};
reply({counts:clearing,preview_token:'clear'});
await bulkAction('note');
assert.ok($('mark-batch-options').hidden && apply.disabled && !confirm.hidden);
assert.match($('mark-batch-impact').textContent,/confirmClear 5/);
allow.checked=true;allow.onchange();
replies.push(()=>{throw Object.assign(new Error('PRIVATE'),{status:409});});
await apply.click();
assert.equal(status.textContent,'batchMarks.conflict');
assert.ok(apply.disabled && !allow.checked && panel.open);
reply({counts:clearing,preview_token:'new'});
await $('mark-batch-retry').click();
assert.ok(apply.disabled && !allow.checked);
$('mark-batch-cancel').click();
assert.equal(history.length,0);
assert.equal(loads,0);
""")

    def test_late_mode_and_closed_panel_cannot_restore_old_tokens(self):
        self.run_js("""
let late;
replies.push(()=>new Promise(resolve=>late=resolve));
const first=bulkAction('note');
mode.value='replace';
reply({counts:{...counts,changed:0,unchanged:75},preview_token:'newer'});
await mode.onchange();
late({counts,preview_token:'late'});
await first;
assert.ok(apply.disabled);
assert.equal(status.textContent,'batchMarks.noop');
$('mark-batch-cancel').click();
assert.equal(note.value,'<private>');
resultState.scope='page';
reply({counts,preview_token:'page'});
await bulkAction('note');
offset=0;
await apply.click();
assert.equal(status.textContent,'batchMarks.conflict');
assert.equal(calls.length,3);
assert.equal(loads,0);
""")
