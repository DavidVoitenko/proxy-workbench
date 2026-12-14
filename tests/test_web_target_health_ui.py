"""Recorded service health, request privacy and UI consistency."""
import shutil
import unittest

from tests import web_support as ws


HARNESS = r"""
const assert=require('node:assert/strict');
const fields={}, lang='en', fmt=String, calls=[], replies=[], saved=[];
const t=(key,data={})=>[key,...Object.values(data)].join(' ');
const esc=value=>String(value).replaceAll('<','&lt;').replaceAll('"','&quot;');
const $=id=>fields[id]??={disabled:false,hidden:false,value:'',innerHTML:'',textContent:'',open:false,
  focus(){this.focused=true;},click(){return this.onclick();},showModal(){this.open=true;},
  close(){this.open=false;this.onclose();},addEventListener(key,fn){this['on'+key]=fn;}};
const panel=$('target-health-dialog'), mode=$('target-health-mode'), status=$('target-health-status');
const summary=$('target-health-summary'), services=$('target-health-services'), refresh=$('target-health-refresh');
const save=$('target-health-save'), note=$('target-health-note');
const api=(url,body)=>{calls.push({url,body});return replies.shift()();};
const saveAsFallback=async(blob,name)=>saved.push({text:await blob.text(),name});
const resultTargets=[{name:'Easy',url:'PRIVATE-URL'},{name:'<target>',url:'PRIVATE-URL'}];
const resultState={loading:false,digest:'scope1'};
const resultData={profile:'fixture'};
const selection=new Set(['kept']);
let resultRevision=1;
const loadResults=async()=>{panel.onresultschange();resultState.digest='scope2';++resultRevision;};
const resultQuery=()=>({offset:100,tag:'PRIVATE-tag',view:'fresh'});
const a={target:0,attempts:5,successes:5,passed_rows:5,mixed_rows:0,failed_rows:0,skipped_rows:1,
  missing_rows:0,comparable:1,isolated:0,signal:false,reasons:{}};
const b={...a,target:1,successes:1,passed_rows:1,failed_rows:4,comparable:5,isolated:4,signal:true,
  reasons:{http_5xx:3,timeout:1,'PRIVATE-error':1}};
const data={mode:'all',addresses:6,rows:6,aborted_rows:1,invalid_samples:0,targets:[a,b]};
const reply=value=>replies.push(()=>value);
const open=()=>$('open-target-health').click();
const delayed=()=>{let finish; replies.push(()=>new Promise(resolve=>finish=resolve));return value=>finish(value);};
"""


@unittest.skipUnless(shutil.which('node'), 'node is required')
class TargetHealthBrowserTests(unittest.TestCase):
    def run_js(self, checks):
        source = ws.js_slice('const healthReasons =', 'async function loadMatrix()')
        ws.node_ok(HARNESS + source + '\n(async()=>{setupTargetHealth();\n' + checks +
                   "\nassert.deepEqual([...selection],['kept']);" +
                   '\n})().catch(err=>{console.error(err);process.exitCode=1;});')

    def test_summary_uses_current_scope_omits_offset_and_prioritizes_isolated_failures(self):
        self.run_js(r"""
reply(data);
await open();
assert.ok(panel.open && !summary.hidden && !save.disabled);
assert.equal(status.textContent,'');
assert.deepEqual(calls,[{url:'/api/results/target-health',body:{query:{tag:'PRIVATE-tag',view:'fresh'},
  scope_digest:'scope1',mode:'all',thresholds:true}}]);
assert.equal(note.textContent,'targetHealth.signals 1');
assert.match(services.innerHTML,/data-service-index="1" open/);
assert.match(services.innerHTML,/&lt;target>/);
assert.match(services.innerHTML,/targetHealth.tip.http_5xx/);
assert.match(services.innerHTML,/targetHealth.ratio 4 5/);
assert.doesNotMatch(services.innerHTML,/PRIVATE|<target>/);
await save.click();
const file=saved[0];
assert.equal(file.name,'service-diagnostics.csv');
assert.doesNotMatch(file.text,/scope1|PRIVATE|Easy|target>|undefined/);
const [keys,first,second]=file.text.trim().split('\r\n').map(line=>line.split(','));
assert.equal(first[0],'1');
assert.equal(second[0],'2');
assert.equal(second[keys.indexOf('http_5xx')],'3');
assert.equal(second[keys.indexOf('isolated')],'4');
assert.equal(second[keys.indexOf('signal')],'1');
""")

    def test_mode_change_and_close_discard_late_results_and_do_not_export_old_selection(self):
        self.run_js("""
const finish=delayed();
const original=$('matrix-health').click();
mode.value='view';
reply({...data,mode:'view',targets:[a,{...b,signal:false,comparable:1,isolated:0}]});
await mode.onchange();
finish(data);
await original;
assert.match(note.textContent,/^targetHealth.limited/);
assert.equal(calls[1].body.mode,'view');
const late=delayed();
const pending=refresh.click();
assert.ok(save.disabled && summary.hidden);
panel.close();
late({...data,mode:'view'});
await pending;
await save.click();
assert.equal(saved.length,0);
assert.equal(services.innerHTML,'');
""")

    def test_stale_digest_is_refreshed_explicitly_before_a_new_summary(self):
        self.run_js("""
replies.push(()=>{throw Object.assign(new Error('PRIVATE'),{code:'scope_changed'});});
await open();
assert.equal(status.textContent,'targetHealth.changed');
assert.ok(save.disabled && !refresh.disabled);
reply(data);
await refresh.click();
assert.equal(calls[1].body.scope_digest,'scope2');
assert.ok(!summary.hidden);
panel.onresultschange();
assert.ok(summary.hidden && save.disabled);
assert.equal(note.textContent,'targetHealth.signals 1');
const done=delayed();
const pending=refresh.click();
await new Promise(setImmediate);
resultRevision++;
done(data);
await pending;
assert.equal(status.textContent,'targetHealth.changed');
assert.ok(save.disabled);
""")

    def test_unmeasured_and_unavailable_never_look_like_a_pass_or_a_failure(self):
        self.run_js("""
const unknown={...a,attempts:0,successes:0,comparable:0,missing_rows:5,passed_rows:0};
reply({...data,targets:[unknown,{...unknown,target:1}]});
await open();
assert.match(services.innerHTML,/targetHealth.notTested/);
assert.doesNotMatch(services.innerHTML,/NaN|targetHealth.success|targetHealth.signal/);
reply({...data,rows:0});
await refresh.click();
assert.equal(status.textContent,'targetHealth.empty');
for(const [code,key] of [['no_transfer','targetHealth.noTransfer'],['snapshot_unavailable','viewPair.noSnapshot']]){
  replies.push(()=>{throw Object.assign(new Error('PRIVATE'),{code});});
  await refresh.click();
  assert.equal(status.textContent,key);
  assert.ok(summary.hidden && save.disabled);
}
""")


@unittest.skipUnless(shutil.which('node'), 'node is required')
class ThresholdExplorerTests(unittest.TestCase):
    def run_js(self, checks):
        source=((ws.APP_JS.parent/'thresholds.js').read_text(encoding='utf-8')
                + ws.js_slice('const healthReasons =', 'async function loadMatrix()'))
        ws.node_ok(HARNESS + r"""
const window={};
const slider=$('threshold-range'),result=$('threshold-result'), controls=$('threshold-controls'),
      download=$('threshold-save'), links=$('threshold-levels'), explorer=$('threshold-explorer');
const cells=[0,1,2].map(n=>({textContent:String(n+1),button:{dataset:{threshold:String(n+1)}},
  querySelector(){return this.button;}}));
links.querySelectorAll=selector=>selector==='tbody th'?cells:cells.map(cell=>cell.button);
slider.setAttribute=(key,val)=>{slider[key]=val;};
const level=(required,passed,failed,unknown,gained=0,lost=0)=>({required,passed,failed,unknown,gained,lost,
  targets:[{target:0,passed,failed,unknown},{target:1,passed:6,failed:0,unknown:0}]});
const thresholds={attempts:3,required:2,complete:4,partial:2,empty:0,invalid:2,unnumbered:1,
  levels:[level(1,4,0,2,1),level(2,2,2,2),level(3,1,4,1,0,1)]};
""" + source + '\n(async()=>{setupTargetHealth();\n' + checks +
                   '\n})().catch(err=>{console.error(err);process.exitCode=1;});')

    def test_move_threshold_and_download_all_levels_without_reading_again_or_changing_scope(self):
        self.run_js(r"""
reply({...data,thresholds});
await open();
assert.equal(calls.length,1);
assert.ok(calls[0].body.thresholds);
assert.equal(slider.value,'2');
assert.equal(slider['aria-valuetext'],'limits.value 2 3');
assert.match(result.innerHTML,/limits.current/);
assert.match($('threshold-missing').textContent,/2 1/);
assert.doesNotMatch($('threshold-targets').innerHTML,/<target>|PRIVATE/);
$('threshold-up').click();
assert.match(result.innerHTML,/limits.lost 1 2 3/);
assert.ok($('threshold-up').disabled);
slider.value='1';
slider.oninput();
assert.match(result.innerHTML,/limits.gained 1 2 3/);
cells[2].button.onclick();
assert.equal(slider.value,'3');
$('threshold-reset').click();
assert.equal(slider.value,'2');
await download.click();
assert.equal(saved[0].name,'threshold-summary.csv');
assert.equal(saved[0].text.trim().split('\r\n').length,4);
assert.match(saved[0].text,/3,2,1,4,0,2,1,0/);
assert.doesNotMatch(saved[0].text,/PRIVATE|target>|scope1|Easy/);
assert.equal(calls.length,1);
assert.equal(resultState.digest,'scope1');
assert.deepEqual([...selection],['kept']);
""")

    def test_unknown_profile_and_changing_selection_drop_old_csv(self):
        self.run_js("""
reply({...data,thresholds});
await open();
panel.onresultschange();
assert.ok(explorer.hidden && download.disabled);
await download.click();
assert.equal(saved.length,0);
reply({...data,thresholds:null});
await refresh.click();
assert.ok(!explorer.hidden && controls.hidden && !$('threshold-unavailable').hidden);
assert.ok(!summary.hidden && !save.disabled);
panel.close();
assert.ok(explorer.hidden && download.disabled);
""")
