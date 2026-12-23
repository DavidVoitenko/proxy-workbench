"""Regression cases for table refresh, region drill-down and local summary downloads."""
import shutil
import unittest

from tests.support import web_support as ws


HARNESS = r"""
const assert = require('node:assert/strict');
const fields = {};
const $ = key => fields[key] ??= {
  value:'', textContent:'', innerHTML:'', children:[], setAttribute(name,val){this[name]=val;},
  classList:{toggle(name, on){this[name]=on;},contains(name){return !!this[name];}}
};
const esc = s => String(s).replaceAll('<', '&lt;');
const getCountryFlag = code => '', getCountryName = code => code === 'DE' ? 'Germany' : code;
const lang = 'en', fmt = String, t = (k, v={}) => k + ' ' + Object.values(v).join(' ');
let resultData = null, resultTargets = [], resultState = {}, resultBusy = false, offset = 0;
let saved = null, chip = '', search = '', searchTimer;
const resultCountryComboboxInstance = {syncFromInput(){chip = $('result-country').value;}};
const saveAsFallback = (blob, name) => {saved = {blob, name};};
const requests = [], successes = [], errors = [], selected = [], matrices = [];
const resultQuery = () => ({q:search, country:$('result-country').value,offset});
const api = url => new Promise((resolve,reject) => {
  requests.push({params:new URL(url,'http://localhost').searchParams,resolve,reject});
});
const setTimeout = fn => ({fn}), clearTimeout = timer => {if (timer) timer.fn = null;};
const toast = msg => errors.push(msg);
const syncSelectionScope = digest => selected.push(digest);
const renderViewTabs = () => {}, applyColumns = () => {}, renderResultsError = () => {};
const renderMatrix = data => matrices.push(data.scope_digest);
function renderResults(data) {
  successes.push(data.scope_digest);
  renderCountryDistribution(data);
}
function row(country,n) {
  return {country,total:n,fresh:n,stale:0,failed:0,unknown:0,rejected:0};
}
function response(digest,n=2) {
  return {rows:[],total:n,scope_digest:digest,targets:[digest],regions:n ? [row('DE',n)] : []};
}
const tick = () => new Promise(setImmediate);
$('region-order').value='total';
$('region-details').open=true;
"""


@unittest.skipUnless(shutil.which('node'), 'node is not installed')
class ResultsBrowserTests(unittest.TestCase):
    def run_js(self, checks):
        source = ws.APP_JS.read_text(encoding='utf-8')
        ws.node_ok(HARNESS + ws.js_slice('const regionBuckets =', '// Defect 23 / R18.', source)
                   + ws.js_slice('let pendingLoadResults =', 'function renderCheckHistory(', source)
                   + '\n(async()=>{\n' + checks + '\n})().catch(err=>{console.error(err);process.exitCode=1;});')

    def test_page_jump_requests_one_offset_and_preserves_filters_and_table_scroll_axis(self):
        self.run_js("""
setupResultPages();
search=':1';
let moves=0;
const wrapper=$('result-table').parentElement={scrollTop:127,scrollLeft:41,scrollIntoView(){moves++;}};
const input=$('result-page-input'),jump=$('result-page-jump');
resultData={total:11993,offset:0};
syncResultPages(false);
assert.ok(!jump.hidden && $('prev').disabled && $('result-first').disabled && !$('result-last').disabled);
input.value=' 199 ';
const pending=jump.onsubmit({preventDefault(){}});
assert.equal(requests.length,1);
assert.equal(requests[0].params.get('q'),':1');
assert.equal(requests[0].params.get('offset'),'9900');
assert.ok(input.disabled && $('next').disabled && $('result-first').disabled && $('result-last').disabled);
$('result-last').onclick();
assert.equal(requests.length,1);
requests[0].resolve(response('same',11993));
await pending;
assert.equal(wrapper.scrollLeft,41);
assert.equal(wrapper.scrollTop,0);
assert.equal(moves,1);
assert.equal(input.placeholder,'199');
assert.ok(!input.disabled && !input.value);
for (const [id,start] of [['result-last',11950],['prev',11900],['result-first',0],['next',50]]) {
  const request=$(id).onclick();
  assert.equal(requests.at(-1).params.get('offset'),String(start));
  requests.at(-1).resolve(response('same',11993));
  await request;
  assert.equal(resultData.offset,start);
  assert.equal($('next').disabled,start===11950);
  assert.equal($('result-first').disabled,start===0);
}
assert.equal(requests.length,5);
""")

    def test_page_input_validates_locally_and_clamps_after_dataset_shrinks(self):
        self.run_js("""
setupResultPages();
const input=$('result-page-input'),jump=$('result-page-jump'),error=$('result-page-error');
input.focus=input.select=()=>{};
resultData={total:101,offset:0};
syncResultPages(false);
const submit=value=>{input.value=value;return jump.onsubmit({preventDefault(){}});};
for(const value of ['','0','-1','1.5','2e0','+2','4','1abc','9999999999999999']) {
  submit(value);
  assert.ok(!error.hidden && input['aria-invalid']==='true');
  assert.match(error.textContent,/3/);
}
input.onkeydown({key:'Escape',preventDefault(){}});
assert.ok(!input.value && error.hidden);
submit('1');
assert.ok(!requests.length);
const pending=submit('3');
requests[0].resolve(response('changed',32));
await tick();
assert.equal(requests[1].params.get('offset'),'0');
requests[1].resolve(response('changed',32));
await pending;
assert.equal(resultData.offset,0);
assert.ok(input.disabled && jump.hidden && $('result-first').disabled && $('result-last').disabled);
assert.deepEqual(successes,['changed']);
""")

    def test_old_response_cannot_render_or_correct_new_offset_during_debounce(self):
        self.run_js("""
offset = 150;
const old = loadResults();
assert.equal(requests[0].params.get('regions'),'1');
assert.equal(requests[0].params.get('matrix'),'1');
search = 'new';
scheduleResults();
requests[0].resolve(response('stale',55));
await old;
assert.equal(requests.length,1);
assert.deepEqual(successes,[]);
assert.deepEqual(selected,[]);
assert.equal(offset,0);
assert.ok($('selection-action-bar').inert && $('result-table').inert);
const pending = searchTimer.fn();
assert.equal(requests[1].params.get('q'),'new');
requests[1].resolve(response('current'));
await pending;
assert.deepEqual(successes,['current']);
assert.deepEqual(matrices,['current']);
assert.deepEqual(selected,['current']);
assert.equal($('selection-action-bar').inert,false);
assert.equal($('result-table').inert,false);
""")

    def test_stale_page_correction_failure_is_ignored_and_refreshes_are_coalesced(self):
        self.run_js("""
offset=150;
const old=loadResults();
requests[0].resolve(response('old',87));
await tick();
assert.equal(requests[1].params.get('offset'),'50');
search='b';
offset=0;
loadResults();
search='c';
loadResults();
requests[1].reject(new Error('old error'));
await old;
assert.equal(requests.length,3);
assert.equal(requests[2].params.get('q'),'c');
assert.deepEqual(errors,[]);
requests[2].resolve(response('current'));
await tick();
assert.deepEqual(selected,['current']);
assert.equal(resultState.digest,'current');
assert.equal(offset,0);
""")

    def test_empty_filter_avoids_retry_and_a_failed_refresh_disables_old_data(self):
        self.run_js("""
offset=50;
let pending=loadResults();
requests[0].resolve(response('empty',0));
await pending;
assert.equal(requests.length,1);
assert.equal(offset,0);
assert.ok($('country-distribution-card').classList.hidden);
pending=loadResults();
requests[1].resolve(response('ok'));
await pending;
assert.ok($('region-save').onclick);
pending=loadResults();
requests[2].reject(new Error('retry'));
await pending;
assert.equal(resultState.digest,'');
assert.equal(resultData,null);
assert.deepEqual(resultTargets,[]);
assert.equal($('region-save').onclick,null);
assert.ok($('country-distribution-card').classList.hidden);
assert.ok($('copy-page').inert && $('selection-action-bar').inert);
assert.equal($('result-table').inert,false);
assert.equal($('refresh-results').disabled,false);
assert.deepEqual(errors,['retry']);
""")

    def test_all_pages_drilldown_preserves_search_and_csv_excludes_address_data(self):
        self.run_js(r"""
const rows = [row('DE',60),{...row('FR',3), fresh:1,failed:2},row(null,2)];
const data = {total:65,regions:rows,rows:[{country:'XX',proxy:'PRIVATE'}]};
const table=$('region-table');
renderCountryDistribution(data);
assert.match($('region-scope').textContent,/65/);
assert.match(table.innerHTML,/Germany/);
assert.match(table.innerHTML,/regions.unlocated/);
assert.doesNotMatch(table.innerHTML,/XX|PRIVATE|data-region="null"/);
$('region-order').value='failed';
$('region-order').onchange();
assert.ok(table.innerHTML.indexOf('data-region="FR"') < table.innerHTML.indexOf('data-region="DE"'));
$('region-save').onclick();
assert.equal(saved.name,'country-summary.csv');
assert.equal(await saved.blob.text(),'country,total,fresh,stale,failed,unknown,rejected\r\nFR,3,1,0,2,0,0\r\nDE,60,60,0,0,0,0\r\n,2,2,0,0,0,0\r\n');
assert.doesNotMatch(await regionCsv([{...row('=CMD',1),failed:'=formula'}]).text(),/=CMD|formula/);
assert.equal(requests.length,0);
search='preserved';
offset=50;
table.onclick({target:{closest:()=>({dataset:{region:'DE'}})}});
assert.equal(chip,'DE');
assert.equal(requests[0].params.get('country'),'DE');
assert.equal(requests[0].params.get('offset'),'0');
assert.equal(requests[0].params.get('q'),'preserved');
requests[0].resolve(response('ok',60));
await tick();
assert.equal($('region-clear').disabled,false);
$('region-clear').onclick();
assert.equal(chip,'');
assert.equal(requests[1].params.get('country'),'');
assert.equal(requests[1].params.get('q'),'preserved');
requests[1].resolve(data);
await tick();
assert.equal($('region-clear').disabled,true);
""")

    def test_bar_includes_remainder_and_closed_details_defer_large_table(self):
        self.run_js("""
$('region-details').open=false;
const segments = $('country-distribution-bar').children = Array.from({length:11}, () => ({style:{}}));
renderCountryDistribution({regions:Array.from('ABCDEFGHIJKLM', c=>row('A'+c,1)), total:13});
const html = $('country-distribution-bar').innerHTML;
assert.equal((html.match(/country-bar-seg/g)||[]).length,11);
assert.match(html,/regions.other/);
assert.equal(segments[10].style.flex,'3');
assert.equal($('region-table').innerHTML,'');
$('region-details').open=true;
$('region-details').ontoggle();
assert.equal(($('region-table').innerHTML.match(/data-region=/g)||[]).length,13);
""")
