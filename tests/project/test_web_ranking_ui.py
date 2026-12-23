"""Ranking explanations reuse displayed numeric evidence and stay in the current scope."""
import shutil
import unittest

from tests.support import web_support as ws


HARNESS = r"""
const assert=require('node:assert/strict');
const lang='en', fmt=String, t=(key,data={})=>[key,...Object.values(data)].join(' ');
const esc=value=>String(value).replaceAll('<','&lt;').replaceAll('"','&quot;');
const fields={}, $=id=>fields[id]??={disabled:false,hidden:false,textContent:'',value:'',open:false,
  options:[],focus(){this.focused=true;},click(){return this.onclick();},showModal(){this.open=true;},
  close(){this.open=false;this.onclose?.();},
  set innerHTML(html){this.html=html;this.options=[...html.matchAll(/<option value="([^"]*)"/g)].map(m=>({value:m[1]}));},
  get innerHTML(){return this.html||'';}};
const resultState={loading:false};
const panel=$('ranking-review'),first=$('ranking-first'),second=$('ranking-second'),report=$('ranking-report');
const item={quality:80,checks:10,passes:8,history_estimated:false,families:4,known_sources:2,
  source_relative:0.5,uptime_factor:0.9,rarity_factor:0.75,source_factor:0.75,score:40.5};
const row=(address,factors=item)=>({proxy:address,note:'PRIVATE',source_keys:['PRIVATE-list'],
  recommended:factors.score,recommendation:factors});
const other={...item,quality:84,checks:1,passes:1,history_estimated:true,families:0,known_sources:0,
              uptime_factor:1,rarity_factor:1,score:63};
let resultData={rows:[row('a<script>'),row('b',other)],scope_digest:'first',offset:0};
const change=(select,v)=>{select.value=v;select.onchange();};
"""


@unittest.skipUnless(shutil.which('node'), 'node is required')
class RankingBrowserTests(unittest.TestCase):
    def run_js(self, checks):
        source=ws.js_slice('let rankingPin = null;', 'function renderResults(')
        ws.node_ok(HARNESS + source + '\nupdateRankingTools(resultData);\n' + checks)

    def test_quality_rank_and_multipliers_are_distinct_and_no_private_text_appears(self):
        self.run_js("""
assert.ok(!$('ranking-tools').hidden);
assert.match(rankingScoreButton(resultData.rows[0],0),/ranking.score 40.5/);
openRanking(resultData,0);
assert.ok(panel.open);
assert.match(first.innerHTML,/a&lt;script>/);
assert.doesNotMatch(first.innerHTML+report.innerHTML,/PRIVATE|<script>/);
assert.match(report.innerHTML,/ranking.checks 8 10/);
assert.match(report.innerHTML,/ranking.families 4/);
assert.match(report.innerHTML,/ranking.sources 2 50%/);
assert.match(report.innerHTML,/× 0.9/);
assert.match(report.innerHTML,/>80</);
assert.match(report.innerHTML,/>40.5</);
change(second,'1');
for(const key of ['estimated','noSources','noFamilies','gap B 22.5']) assert.ok(report.innerHTML.includes('ranking.'+key));
change(first,'1');
assert.equal(second.value,'');
assert.doesNotMatch(report.innerHTML,/ranking.gap/);
""")

    def test_pin_survives_page_changes_and_expires_on_scope_change(self):
        self.run_js("""
openRanking(resultData,0);
$('ranking-pin').click();
assert.equal(rankingPin.snapshot.position,1);
assert.doesNotMatch(JSON.stringify(rankingPin),/PRIVATE/);
panel.close();
assert.equal(second.innerHTML,'');
const prior=resultData;
resultData={rows:[row('b',other)],offset:50,scope_digest:'first'};
updateRankingTools(resultData);
openRanking(prior,0);
assert.ok(!panel.open);
openRanking(resultData);
assert.equal(second.value,'pin');
assert.match(report.innerHTML,/A · №51/);
assert.match(report.innerHTML,/B · №1/);
assert.match(report.innerHTML,/ranking.gap A 22.5/);
$('ranking-clear').click();
assert.equal(second.value,'');
assert.equal(rankingPin,null);
$('ranking-pin').click();
updateRankingTools({...resultData,scope_digest:'second'});
assert.ok(!panel.open);
assert.equal(rankingPin,null);
""")

    def test_invalid_or_unrelated_rows_have_no_explanation_and_ties_are_explicit(self):
        self.run_js("""
for(const test of [null,{}, {recommended:1,recommendation:item},row('broken',{...item,quality:NaN})]) {
  assert.equal(rankingScoreButton(test,0),'');
}
resultData.rows[1]=row('second');
openRanking(resultData,1);
change(second,'0');
assert.match(report.innerHTML,/ranking.tie/);
updateRankingTools(null);
assert.ok(!panel.open && $('ranking-tools').hidden);
""")
