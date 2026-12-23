"""Drive the unsaved service form and interactive example with no scanner or live data."""
import shutil
import unittest

from tests.support import web_support as ws


HARNESS = r"""
const assert=require('node:assert/strict');
const window={}, fields={}, calls=[], replies=[], fmt=String, esc=String;
const t=(key,data={})=>[key,...Object.values(data)].join(' ');
const $=id=>fields[id]??={disabled:false,hidden:false,textContent:'',value:'',checked:false,innerHTML:'',open:false,
  scrollIntoView(){this.visible=true;},focus(){this.focused=true;},click(){return this.onclick();},
  closest(){return null;},showModal(){this.open=true;},close(){this.open=false;this.onclose();},
  addEventListener(key,fn){this['on'+key]=fn;}};
const panel=$('check-plan'), open=$('open-check-plan'), progress=$('plan-progress'), issues=$('plan-issues');
const status=$('plan-status'),summary=$('plan-summary'),pass=$('plan-pass'),fail=$('plan-fail');
const edit={dataset:{planFix:'0'}};
issues.querySelectorAll=()=>issues.innerHTML?[edit]:[];
const services=[{name:'Private name',url:'service.invalid',method:'GET',protocol:'https://',
  headers:'{}',statuses:'200-299',contains:'',sha256:''},{name:'Second',url:'other.invalid',
  protocol:'https://',method:'HEAD',headers:'{}',statuses:'204',contains:'',sha256:''}];
$('targets').children=services.map((source,index)=>({querySelector(selector){
  const field=selector.match(/data-field="([^"]+)"/)[1];
  const el=$('service-'+index+'-'+field);
  el.value=source[field];
  return el;
}}));
for(const [id,value] of Object.entries({attempts:'3',min_success:'0.6666666666666666',max_bytes:'2000',
    timeout:'8',connect_timeout:'4',min_anonymity:'any','request-profile':'workbench'})) $(id).value=value;
$('fail_fast').checked=true;
for (const id of ['proxies','sources','denylist']) {
  Object.defineProperty($(id),'value',{get(){throw new Error('unexpected list read');}});
}
const api=(url,body)=>{calls.push({url,body});return replies.shift()();};
const plan={attempts:3,targets:2,required:2,allowed:1,fail_fast:true,minimum_requests:3,maximum_requests:6,
  timeout_s:8,connect_s:4,max_body_bytes:2000,issues:[]};
"""


@unittest.skipUnless(shutil.which('node'), 'node is required')
class PlanBrowserTests(unittest.TestCase):
    def run_js(self, checks):
        source=((ws.APP_JS.parent/'check-plan.js').read_text(encoding='utf-8')
                +ws.js_slice('function statuses(', 'function zones(')
                +ws.js_slice('function formTargets(', 'function updateIdentity()'))
        ws.node_ok(HARNESS+source+'\n(async()=>{setupCheckPlan();\n'+checks+
                   '\n})().catch(err=>{console.error(err);process.exitCode=1;});')

    def test_preview_reads_only_plan_fields_then_simulates_rewinds_and_resets_locally(self):
        self.run_js("""
replies.push(()=>plan);
await open.click();
assert.ok(panel.open && !$('plan-body').hidden);
assert.equal(calls[0].url,'/api/check-plan');
assert.deepEqual(Object.keys(calls[0].body).sort(),['anonymity','attempts','connect_timeout','fail_fast',
 'max_bytes','min_anonymity','min_success','request_profile','targets','timeout']);
assert.equal(calls[0].body.targets[0].statuses.length,100);
assert.equal(calls[0].body.targets[0].url,'https://service.invalid');
assert.doesNotMatch(issues.innerHTML+summary.innerHTML,/service.invalid|Private name/);
assert.match(progress.innerHTML,/plan.next 1 1/);
fail.click();
pass.click();
fail.click();
assert.ok(pass.disabled);
assert.match(progress.innerHTML,/plan.failed/);
assert.match(progress.innerHTML,/plan.stop 1 2 3/);
$('plan-undo').click();
assert.ok(!pass.disabled);
$('plan-fill').click();
assert.match(progress.innerHTML,/plan.passed/);
$('plan-undo').click();
assert.match(progress.innerHTML,/plan.next 1 2/);
$('plan-reset').click();
assert.equal(calls.length,1);
assert.ok($('plan-undo').disabled);
assert.match(progress.innerHTML,/plan.next 1 1/);
""")

    def test_repeated_codes_and_invalid_field_are_actionable_and_private(self):
        self.run_js("""
services[1].statuses='200, 200-204';
replies.push(()=>plan);
await open.click();
assert.deepEqual(calls[0].body.targets[1].statuses,[200,201,202,203,204]);
assert.match(issues.innerHTML,/plan.repeated_status/);
edit.onclick();
assert.ok(!panel.open && $('service-1-statuses').focused);
services[1].headers='{broken-PRIVATE';
await open.click();
assert.match(issues.innerHTML,/target.headers/);
assert.doesNotMatch(issues.innerHTML,/PRIVATE/);
assert.equal(calls.length,1);
edit.onclick();
assert.ok($('service-1-headers').focused);
services[1].headers='{}';
replies.push(()=>{throw Object.assign(new Error('PRIVATE'),{code:'invalid_plan',target:0,field:'url'});});
await open.click();
assert.ok($('plan-body').hidden);
assert.doesNotMatch(issues.innerHTML,/PRIVATE/);
edit.onclick();
assert.ok($('service-0-url').focused);
""")

    def test_close_cancels_pending_reply_and_later_session_keeps_its_own_warnings(self):
        self.run_js("""
let late;
replies.push(()=>new Promise(resolve=>late=resolve));
const first=open.click();
panel.close();
replies.push(()=>({...plan,issues:[{code:'head_body',target:1,related:null}]}));
await open.click();
late(plan);
await first;
assert.match(issues.innerHTML,/plan.head_body/);
assert.equal(calls.length,2);
edit.onclick();
assert.ok($('service-1-method').focused);
""")
