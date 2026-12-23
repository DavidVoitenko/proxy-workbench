"""Cross-check displayed attempts and the signed detail request on synthetic records."""
import shutil
import unittest

from proxy_workbench.web import app as gui
from proxy_workbench.proxies.health import summary as target_health
from tests.support import web_support as ws


class AttemptEvidenceTests(unittest.TestCase):
    def test_matrix_detail_and_summary_exclude_the_same_invalid_attempts(self):
        samples = [
            dict(target=0, attempt=1, ok=True, status=404),
            dict(target=1, attempt=1, ok=False, status=200, error='CONTENT_MISMATCH'),
            dict(target=0, attempt=2, ok=True),
            dict(target=1, attempt=2, ok='broken'),
            dict(target=0, attempt=2, ok=False),
            None,
            dict(target=1, ok=False, error='HASH_MISMATCH'),
        ]
        row = dict(proxy='http://192.0.2.1:8080', samples=samples)
        codes = target_health.attempt_outcomes(row, ws.PROFILE_CONFIG)
        self.assertEqual(codes, ['passed','assertion',None,None,None,None,'assertion'])
        summary=target_health.summarize([(row,None,None)],2,'all')
        self.assertEqual(summary['invalid_samples'],4)
        matrix = gui.App._matrix_rows([dict(row)],ws.PROFILE_CONFIG)[0]
        self.assertEqual([(c['target'],c['ok']) for c in matrix['cells']],[(0,True),(1,False),(1,False)])
        self.assertEqual(target_health.attempt_outcomes(row, dict(ws.PROFILE_CONFIG, mode='tcp')), [None]*7)

    def test_no_attempts_or_missing_profile_do_not_imply_success(self):
        for samples in (None, {}, []):
            self.assertEqual(target_health.attempt_outcomes(dict(samples=samples),ws.PROFILE_CONFIG),[])
        row = dict(samples=[dict(target=0,ok=True,status=200)])
        self.assertEqual(target_health.attempt_outcomes(row,{}),[None])


HARNESS = r"""
const assert = require('node:assert/strict');
const fields={}, lang='en', fmt=String, ms=n=>n+' ms';
const $=id=>fields[id]??={disabled:false,hidden:false,innerHTML:'',textContent:'',value:'',open:false,
  showModal(){this.open=true;},close(){this.open=false;},click(){return this.onclick();},focus(){this.focused=true;}};
const t=(key,data={})=>[key,...Object.values(data)].join(' ');
const esc=value=>String(value).replaceAll('<','&lt;').replaceAll('"','&quot;');
const renderFreshnessBadge=row=>row.freshness;
const markEditor=null, calls=[], replies=[], resultState={loading:false};
let resultData;
const closeMarkEditor=()=>{}, openMarkEditor=row=>{assert.equal(row,detailRow);};
let detailRow, loads=0, resultTargets=[{name:'One',url:'example.invalid'},{name:'<test>'},{name:'Three'}];
const loadResults=()=>loads++;
const resultQuery=()=>({max_latency:120,view:'rejected',offset:100,tag:'private-tag'});
const api=(url,body)=>{calls.push({url,body});return replies.shift()();};
const panel=$('details-dialog'), body=$('details-body'), selector=$('attempt-view'), groups=$('attempt-groups');
const item={proxy:'http://192.0.2.1:8080',detail_token:'selected'};
const data={...item,access_revision:3,checked_at:1700000000,aborted:true,freshness:'rejected',admission_reason:'E_STATE_LATENCY',
  samples:[{target:0,ok:false,status:200,attempt:1,error:'CONTENT_MISMATCH',latency_ms:0,bytes:0},
    {target:0,ok:true,status:404,attempt:2,ms:12},
    {target:1,ok:false,status:200,error:'HASH_MISMATCH'},
    {target:1,ok:false,error:'PRIVATE-text'},null,{target:1,ok:'true'}],
  attempt_outcomes:['assertion','passed','assertion','other',null,null]};
function renderDetails(row){body.innerHTML=measurementHeader(row);renderAttemptInspector(row);}
"""


@unittest.skipUnless(shutil.which('node'), 'node is required')
class MeasurementBrowserTests(unittest.TestCase):
    def run_js(self, checks):
        source = (ws.js_slice('const healthReasons =', 'const healthBuckets =')
                  + ws.js_slice('function measurementHeader(', 'function renderDetails(')
                  + ws.js_slice('function measurementChanged()', 'function markValues(')
                  + ws.js_slice('function renderMatrix(data)', 'function syncSelectionScope(')
                  + ws.js_slice('let detailsRequestSeq =', 'const detailsDialog ='))
        ws.node_ok(HARNESS + source + '\n(async()=>{\n' + checks +
                   '\n})().catch(err=>{console.error(err);process.exitCode=1;});')

    def test_pins_targets_at_selection_and_shows_actual_outcomes_regardless_of_status(self):
        self.run_js(r"""
let finish;
replies.push(()=>new Promise(resolve=>finish=resolve));
const pending=details(item);
resultTargets=[{name:'Later'}];
finish(data);
await pending;
assert.deepEqual(calls,[{url:'/api/result-detail',body:{...item,query:{max_latency:120,view:'rejected',tag:'private-tag'}}}]);
assert.match(body.innerHTML,/measure.revision 3/);
assert.match(body.innerHTML,/E_STATE_LATENCY/);
assert.match(groups.innerHTML,/code-err">HTTP 200/);
assert.match(groups.innerHTML,/code-2xx">HTTP 404/);
assert.match(groups.innerHTML,/measure.content/);
assert.match(groups.innerHTML,/measure.hash/);
assert.match(groups.innerHTML,/0 ms/);
assert.match(groups.innerHTML,/targetHealth.skipped_rows/);
assert.match(groups.innerHTML,/&lt;test>/);
assert.doesNotMatch(groups.innerHTML,/PRIVATE-text|<test>|Later|NaN|undefined|>OK</);
assert.match($('attempt-invalid').textContent,/measure.invalid 2/);
assert.equal($('attempt-visible').textContent,'measure.shown 4 4');
selector.value='assertion';
selector.onchange();
assert.equal($('attempt-visible').textContent,'measure.shown 2 4');
assert.doesNotMatch(groups.innerHTML,/HTTP 404|PRIVATE-text/);
selector.value='passed';
selector.onchange();
assert.match(groups.innerHTML,/HTTP 404/);
assert.doesNotMatch(groups.innerHTML,/HTTP 200/);
assert.equal(calls.length,1);
""")

    def test_replaced_or_missing_measurement_only_offers_refresh(self):
        self.run_js("""
for(const answer of [()=>({...data,detail_token:'other'}),()=>{throw Object.assign(new Error('PRIVATE'),{status:409});}]){
  replies.push(answer);
  await details(item);
  assert.match(body.innerHTML,/measure.changed/);
  assert.doesNotMatch(body.innerHTML,/PRIVATE/);
  assert.equal(detailRow,null);
  $('detail-retry').click();
  assert.ok(!panel.open);
}
assert.equal(loads,2);
assert.equal(calls.length,2);
await details({proxy:item.proxy});
assert.match(body.innerHTML,/measure.changed/);
assert.equal(calls.length,2);
""")

    def test_late_reply_cannot_override_a_newer_row_of_the_same_address(self):
        self.run_js("""
let late;
replies.push(()=>new Promise(resolve=>late=resolve),()=>data);
const old=details({...item,detail_token:'old'});
await details(item);
late({...data,detail_token:'old'});
await old;
assert.equal(detailRow.detail_token,'selected');
assert.equal(calls.length,2);
""")

    def test_matrix_click_opens_exact_service_even_after_hiding_a_duplicate_proxy(self):
        self.run_js(r"""
const complete={proxy:item.proxy,cells:[0,1,2].map(target=>({target,ok:true,ms:1}))};
const failed={proxy:item.proxy,cells:[{target:0,ok:true},{target:1,ok:false}]};
resultData={targets:resultTargets,rows:[{...item,detail_token:'other-private'},item],matrix:[complete,failed],offset:50};
const matrix=$('matrix-body'), service=$('attempt-service');
let moved=0;
service.scrollIntoView=()=>moved++;
$('matrix-issues').checked=true;
renderMatrix(resultData);
assert.match(matrix.innerHTML,/data-matrix-row="1" data-matrix-service="1"/);
assert.match(matrix.innerHTML,/data-matrix-row="1" data-matrix-service="2"/);
assert.doesNotMatch(matrix.innerHTML,/other-private|selected|data-matrix-row="0"|<test>/);
assert.equal($('matrix-note').textContent,'1 / 2');
matrix.contains=()=>true;
const open=target=>matrix.onclick({target:{closest:()=>({dataset:{matrixRow:'1',matrixService:target}})}});
replies.push(()=>data);
await open('1');
assert.equal(calls.length,1);
assert.equal(calls[0].body.detail_token,'selected');
assert.equal(calls[0].url,'/api/result-detail');
assert.ok(service.focused && moved===1);
assert.equal(service.value,'1');
assert.equal($('attempt-visible').textContent,'measure.shown 2 2');
assert.match(groups.innerHTML,/&lt;test>/);
assert.doesNotMatch(groups.innerHTML,/HTTP 404|PRIVATE-text|One|Three/);
selector.value='assertion';selector.onchange();
assert.equal($('attempt-visible').textContent,'measure.shown 1 2');
service.value='0';service.onchange();
assert.equal(selector.value,'all');
assert.match(groups.innerHTML,/HTTP 404/);
assert.match(groups.innerHTML,/One/);
assert.doesNotMatch(groups.innerHTML,/&lt;test>/);
service.value='';service.onchange();
assert.equal($('attempt-visible').textContent,'measure.shown 4 4');
assert.equal(calls.length,1);
replies.push(()=>data);
await open('2');
assert.equal(service.value,'2');
assert.match(groups.innerHTML,/Three/);
assert.match(groups.innerHTML,/targetHealth.skipped_rows/);
assert.equal($('attempt-visible').textContent,'measure.shown 0 0');
assert.ok(selector.disabled && !service.disabled);
""")

    def test_matrix_cannot_open_an_obsolete_result_or_expose_a_token(self):
        self.run_js("""
resultState.loading=true;
resultData={targets:[{name:'One'}],matrix:[{proxy:item.proxy,cells:[]}],rows:[item]};
const matrix=$('matrix-body');
matrix.contains=()=>true;
const click=()=>matrix.onclick({target:{closest:()=>({dataset:{matrixRow:'0',matrixService:'0'}})}});
renderMatrix(resultData);
assert.match(matrix.innerHTML,/data-matrix-row="0"/);
await click();
resultState.loading=false;
resultData={...resultData};
await click();
resultData.rows=[{...item,proxy:'different'}];
renderMatrix(resultData);
assert.doesNotMatch(matrix.innerHTML,/data-matrix-row|selected/);
await click();
assert.equal(calls.length,0);
assert.ok(!panel.open);
""")
