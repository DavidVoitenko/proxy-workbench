"""Fresh-file controls are scoped to the current table and a single publication."""
import shutil
import unittest

from tests.support import web_support as ws


HARNESS = r"""
const assert = require('node:assert/strict');
const fields = {}, $ = id => fields[id] ??= {dataset:{}, hidden:false, textContent:''};
const fmt = String, t = (k,v={}) => k + ' ' + Object.values(v).join(' ');
const resultState = {digest:'scope',loading:false};
const report = {published:true, available:57, rows_total:60, generation:'a', stale:false};
const state = {export:report};
let resultRevision=1, loads=0, resultData={view:'fresh',scope_digest:'scope',generation:'a',
  fresh_file:{rows:54,limit:50000},published:true};
const query = {q:'8080', country:'DE', offset:50, view:'fresh', collection:'one'};
const resultQuery = () => query;
const messages=[], files=[], calls=[], loadResults = () => loads++;
const toast = (message,error=false) => messages.push({message,error});
const saveAsFallback = (blob,name) => files.push({blob,name});
const api = (path,body,options) => new Promise(resolve => calls.push({path,body,options,resolve}));
const response = {status:200,ok:true,headers:{get:()=> '54'}, blob:async()=>({size:900})};
const button = $('fresh-file-save'), format=$('fresh-file-format');
format.value='csv';
"""


@unittest.skipUnless(shutil.which('node'), 'node is required')
class FreshDownloadUITests(unittest.TestCase):
    def run_js(self, checks):
        ws.node_ok(HARNESS + ws.js_slice('function renderFreshFile(', 'const resultFilterDefaults =') +
                   '\n(async()=>{renderFreshFile(resultData, report);\n' + checks +
                   '\n})().catch(err=>{console.error(err); process.exitCode=1;});')

    def test_partial_warning_and_no_accidental_duplicate_download(self):
        self.run_js("""
for (const id of ['archive-warning','mobile-archive-warning','gateway-archive-warning']) {
  assert.match($(id).textContent, /freshFile.archive 3 60/);
}
assert.ok(!button.disabled);
const save = button.onclick();
assert.ok(button.disabled && format.disabled);
renderFreshFile(resultData, report);
await button.onclick();
assert.equal(calls.length,1);
const request = calls[0];
assert.equal(request.path, '/api/results/fresh-download');
assert.deepEqual(request.body, {scope_digest:'scope', format:'csv',exit_region:true,query});
request.resolve(response);
await save;
assert.deepEqual(files,[{blob:{size:900}, name:'fresh-results.csv'}]);
assert.equal(messages[0].error,false);
assert.ok(!button.disabled && !format.disabled);
for (const value of ['json', 'txt']) {
  format.value = value;
  const next = button.onclick();
  const last = calls.at(-1);
  assert.deepEqual(last.body, {scope_digest:'scope', format:value, exit_region:value === 'json', query});
  last.resolve(response);
  await next;
  assert.equal(files.at(-1).name, 'fresh-results.' + value);
}
renderFreshFile(resultData,{...report, available:60});
assert.ok($('archive-warning').hidden);
""")

    def test_scope_change_after_headers_prevents_saving_the_old_data(self):
        self.run_js("""
const save = button.onclick();
calls[0].resolve({...response,blob:async()=>{resultRevision++; return {size:900};}});
await save;
assert.deepEqual(files,[]);
assert.ok(messages[0].error);
assert.ok(!button.disabled);
""")

    def test_conflict_refreshes_once_and_does_not_save_an_error_document(self):
        self.run_js("""
const save = button.onclick();
calls[0].resolve({status:409,ok:false});
await save;
assert.equal(loads,1);
assert.deepEqual(files,[]);
assert.match(messages[0].message,/freshFile.changed/);
assert.ok(!button.disabled);
""")

    def test_expired_unknown_unpublished_or_oversize_lists_cannot_download(self):
        self.run_js("""
for (const [data,pub] of [
  [resultData,{...report,stale:true}], [resultData,{...report,generation:'other'}],
  [{...resultData,view:'all'},report], [{...resultData,published:false},report],
  [{...resultData,fresh_file:{rows:501,limit:500}},report],
  [{...resultData,fresh_file:{rows:0,limit:500}},report], [null,report]
]) {
  renderFreshFile(data,pub);
  assert.ok(button.disabled);
  await button.onclick();
}
assert.deepEqual(calls,[]);
""")
