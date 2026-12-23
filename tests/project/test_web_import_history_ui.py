"""Drive the actual saved-import browser without a live database or network."""
import shutil
import unittest

from tests.support import web_support as ws


HARNESS = r"""
const assert = require('node:assert/strict');
const fields={}, lang='en', fmt=String, calls=[], replies=[], saved=[];
const t=(key,data={})=>[key,...Object.values(data)].join(' ');
const esc=value=>String(value).replaceAll('<','&lt;').replaceAll('"','&quot;');
const collectionsState={items:[{id:'a',name:'First'}]};
class Option { constructor(label,value){this.value=value;this.label=label;} }
const $=id=>fields[id]??={disabled:false,hidden:false,value:'',innerHTML:'',textContent:'',open:false,
  add(){},focus(){this.focused=true;},click(){return this.onclick();},showModal(){this.open=true;},
  close(){this.open=false;this.onclose();},addEventListener(key,fn){this['on'+key]=fn;}};
const panel=$('import-history'), search=$('imports-search'), table=$('imports-entries'),
  reason=$('imports-reason'), download=$('imports-download'), error=$('imports-error');
const openButton={dataset:{reportIndex:'0'},focus(){this.focused=true;}};
table.querySelectorAll=()=>[openButton];
const api=(url,body,options={})=>{
  assert.equal(body,undefined);
  const target=new URL(url,'http://local.invalid');
  calls.push({path:target.pathname,query:Object.fromEntries(target.searchParams),options});
  return replies.shift()();
};
const saveAsFallback=async(blob,name)=>saved.push({blob,name});
const batch={id:'a&1',collection_name:'<list>',state:'committed',created_at:100,revision:3};
const list={matched:55,offset:0,limit:25,rows:[batch]};
const report={batch,mode:'replace',format:'csv',counts:{total:90,rejected:81,added:3,removed:2,duplicates:6},
  available:81,reasons:{E_IMPORT_FORMAT:62,E_IMPORT_CREDENTIALS:19},offset:0,matched:81,limit:25,
  rows:[{line:21,reason:'E_IMPORT_FORMAT',sample:'PRIVATE'}],source:{name:'PRIVATE-file'},note:'PRIVATE'};
const reply=value=>replies.push(async()=>value);
const direct=()=> $('import-report').onclick({target:{closest:()=>({dataset:{importBatch:batch.id}})}});
const file={ok:true,headers:{get:()=> 'text/csv; charset=utf-8'},blob:async()=> 'csv-bytes'};
"""


@unittest.skipUnless(shutil.which('node'), 'node is required')
class ImportHistoryBrowserTests(unittest.TestCase):
    def run_js(self, checks):
        source = ws.js_slice('let importState =', '// Pools and schedules')
        ws.node_ok(HARNESS + source + '\n(async()=>{setupImportHistory();\n' + checks +
                   '\n})().catch(err=>{console.error(err);process.exitCode=1;});')

    def test_literal_search_paging_back_and_preview_independence(self):
        self.run_js("""
importState.plan={preview_token:'still-live'};
importState.corrections.set(5,'demo');
reply(list);
await $('imp-refresh').click();
assert.ok(panel.open && search.focused);
assert.equal(calls[0].path,'/api/import/history');
assert.match(table.innerHTML,/&lt;list>/);
search.value='Name & %';
search.oninput();
$('imports-list').value='a';
$('imports-state').value='committed';
reply(list);
await $('imports-state').onchange();
assert.deepEqual(calls.at(-1).query,{q:'Name & %',collection:'a',state:'committed',offset:'0',limit:'25'});
reply({...list,offset:50});
await $('imports-last').click();
assert.equal(calls.at(-1).query.offset,'50');
assert.ok($('imports-next').disabled);
reply(report);
await openButton.onclick();
assert.equal(calls.at(-1).path,'/api/import/history/report');
assert.equal(calls.at(-1).query.batch,batch.id);
assert.doesNotMatch(table.innerHTML+$('imports-summary').innerHTML,/PRIVATE|<list>/);
reply({...list,offset:50});
await $('imports-back').click();
assert.equal(calls.at(-1).query.q,'Name & %');
assert.equal(calls.at(-1).query.offset,'50');
assert.ok(openButton.focused);
$('imports-close').click();
assert.equal(importState.plan.preview_token,'still-live');
assert.equal(importState.corrections.get(5),'demo');
""")

    def test_direct_report_exports_every_selected_row_without_page_arguments(self):
        self.run_js("""
reply(report);
await direct();
assert.equal(calls[0].query.batch,batch.id);
assert.match(reason.innerHTML,/62/);
reason.value='E_IMPORT_FORMAT';
reply({...report,matched:62});
await reason.onchange();
reply({...report,matched:62,offset:50});
await $('imports-last').click();
assert.equal(calls.at(-1).query.offset,'50');
assert.match(download.textContent,/62/);
reply(file);
await download.click();
assert.deepEqual(calls.at(-1),{path:'/api/import/history/rejections.csv',
  query:{batch:batch.id,reason:'E_IMPORT_FORMAT'},options:{download:true}});
assert.deepEqual(saved,[{blob:'csv-bytes',name:'import-issues.csv'}]);
reply({...file,ok:false});
await download.click();
assert.equal(error.textContent,'imports.csvError');
reply({...file,headers:{get:()=> 'application/json'}});
await download.click();
assert.equal(saved.length,1);
assert.ok(!download.disabled);
""")

    def test_old_rollback_and_unreadable_report_are_not_presented_as_success(self):
        self.run_js("""
reply({...report,batch:{...batch,state:'cancelled'},available:0,rows:[],matched:0,reasons:{}});
await direct();
assert.match($('imports-summary').innerHTML,/imports.rolledBack 81/);
assert.match($('imports-summary').innerHTML,/imports.incomplete 0 81/);
assert.doesNotMatch($('imports-summary').innerHTML,/imp.applied/);
assert.ok($('imports-diagnostics').hidden && download.disabled);
replies.push(async()=>{throw new Error('PRIVATE');});
await $('imports-refresh').click();
assert.ok($('imports-summary').hidden && $('imports-pager').hidden);
assert.equal(error.textContent,'imports.reportError');
reply(list);
await $('imports-back').click();
assert.ok(!$('imports-filters').hidden && !error.textContent);
""")

    def test_query_changes_and_close_discard_old_responses_and_downloads(self):
        self.run_js("""
let late;
replies.push(()=>new Promise(resolve=>late=resolve));
const first=$('imp-refresh').click();
search.value='new';
search.oninput();
late(list);
await first;
assert.equal(table.innerHTML,'');
reply({...list,matched:0,rows:[]});
table.querySelectorAll=()=>[];
await search.onkeydown({key:'Enter',preventDefault(){}});
assert.equal($('imports-range').textContent,'fix.none');
panel.close();
reply(report);
await direct();
replies.push(()=>new Promise(resolve=>late=resolve));
const pending=download.click();
panel.close();
late(file);
await pending;
assert.equal(saved.length,0);
assert.equal(table.innerHTML,'');
assert.equal($('imports-summary').innerHTML,'');
""")
