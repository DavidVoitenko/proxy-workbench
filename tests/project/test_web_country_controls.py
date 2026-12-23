"""Country basis in the browser must not mutate the check profile."""
import shutil
import unittest

from tests.support import web_support as ws


@unittest.skipUnless(shutil.which('node'), 'node is required')
class CountryControlsTests(unittest.TestCase):
    def run_js(self, checks):
        ws.node_ok(r"""
const assert=require('node:assert/strict');
const fields={}, $=id=>fields[id]??={value:'',options:[],add(opt){this.options.push(opt);}};
const esc=String, t=key=>key, calls=[];
const activeQuickFilter=()=>'', resultHostingFilter=()=>'';
let offset=50, searchTimer, resultCountryComboboxInstance=null;
const loadResults=()=>calls.push(resultQuery());
const document={dispatchEvent(){},querySelectorAll(){return [];}};
const toast=()=>{},applyColumns=()=>{};
globalThis.Option=function(text,value){this.value=value;this.text=text;};
$('result-country').value='NL';
$('countries').value='PL';
const basis=$('result-country-basis'), unknown=$('result-country-unknown');
const defaults=$('country-rule-defaults');
""" + ws.js_slice('const resultState =', 'function rememberColumns(')
     + ws.js_slice('function applySavedView(', 'function renderSavedViews(')
     + """
setupCountryRules();
""" + checks + """
assert.equal($('countries').value,'PL');
assert.equal($('result-country').value,'NL');
""")

    def test_manual_choices_and_reset_preserve_current_country_and_scan_settings(self):
        self.run_js("""
assert.ok(defaults.disabled);
assert.ok(!('country_basis' in resultQuery()));
basis.value='exit';
basis.onchange();
assert.equal(offset,0);
assert.equal(calls[0].country_basis,'exit');
assert.ok(!defaults.disabled);
unknown.value='require_measurement';
unknown.onchange();
assert.equal(calls[1].country_unknown,'require_measurement');
assert.equal(calls[1].country_basis,'exit');
defaults.onclick();
assert.ok(defaults.disabled);
assert.equal(basis.value,'endpoint');
assert.equal(unknown.value,'exclude');
assert.equal(calls.length,3);
assert.ok(!('country_basis' in calls[2] || 'country_unknown' in calls[2]));
""")

    def test_saved_view_updates_both_selectors_and_match_labels_are_allowlisted(self):
        self.run_js("""
applySavedView({name:'A',query:{country:'NL',country_basis:'either',country_unknown:'include_unverified'}});
assert.equal(basis.value,'either');
assert.equal(unknown.value,'include_unverified');
assert.equal(calls[0].country_basis,'either');
assert.equal(calls[0].country_unknown,'include_unverified');
for(const country_match of ['endpoint','exit','both','unverified','needs_measurement']){
  assert.ok(countryMatchLabel({country_match}).includes('countryRule.match.'+country_match));
}
assert.equal(countryMatchLabel({country_match:'<private>'}),'');
applySavedView({name:'B',query:{country:'NL'}});
assert.ok(defaults.disabled);
assert.equal(basis.value,'endpoint');
assert.equal(unknown.value,'exclude');
""")
