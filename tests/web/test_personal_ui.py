"""Personal list browser behavior with synthetic data and a stubbed local API."""
from pathlib import Path
import shutil
import unittest

from tests.support.web_support import node_ok, panel_script


SCRIPT = Path(__file__).resolve().parents[2] / 'proxy_workbench' / 'ui' / 'personal.js'
HARNESS = r"""
const assert = require('node:assert/strict');
let lang = 'en', currentTab = 'sources', accepted = false;
const calls = [], responses = [], timers = [], downloads = [];
const api = (path, body) => {
  calls.push([path, body]);
  return responses.shift()();
};
const confirm = () => accepted;
const setTimeout = fn => { timers.push(fn); return fn; };
const clearTimeout = fn => { const i = timers.indexOf(fn); if (i !== -1) timers.splice(i, 1); };
URL.createObjectURL = blob => { downloads.push(blob); return 'blob:example'; };
URL.revokeObjectURL = () => {};
class Element {
  constructor(tag) {
    this.tag = tag; this.children = []; this.events = {}; this.value = ''; this.checked = false;
  }
  add(option) { this.append(option); }
  get childElementCount() { return this.children.filter(child => child instanceof Element).length; }
  remove() {
    const parent = root.tree.find(el => el.children.includes(this));
    if (parent) parent.children.splice(parent.children.indexOf(this), 1);
  }
  append(...children) {
    if (this.tag === 'select' && children.length && !this.children.length) this.value = children[0].value;
    this.children.push(...children);
  }
  replaceChildren(...children) { this.children = []; this.append(...children); }
  set textContent(value) { this.replaceChildren(value); }
  get textContent() { return this.children.map(child => child instanceof Element ? child.textContent : child).join(''); }
  get tree() { return [this, ...this.children.flatMap(child => child instanceof Element ? child.tree : [])]; }
  contains(node) { return this.tree.includes(node); }
  addEventListener(name, fn) { this.events[name] = fn; }
  dispatchEvent(event) { this.events[event.type]?.(event); }
  setAttribute() {}
  focus() { document.activeElement = this; }
  scrollIntoView() {}
  reportValidity() { return !this.required || !!this.value; }
  click() { if (!this.disabled) this.events.click?.(); }
}
class Option extends Element {
  constructor(title, value) { super('option'); this.value = value; this.textContent = title; }
}
const root = new Element('section'), document = new Element('document'), window = new Element('window');
window.confirm = confirm;
const requestAnimationFrame = fn => setImmediate(fn);
document.getElementById = id => id === 'personal-proxies' ? root : null;
document.createElement = tag => new Element(tag);
const byTag = tag => root.tree.filter(el => el.tag === tag);
const byType = type => root.tree.filter(el => el.type === type);
const accountBox = index => byTag('tbody')[0].tree.filter(el => el.type === 'checkbox')[index];
const button = name => byTag('button').find(el => el.textContent === name);
const tick = () => new Promise(setImmediate);
const click = async name => { button(name).click(); await tick(); };
const answer = data => responses.push(async () => data);
const select = box => { box.checked = true; box.events.change(); };
const address = 'socks5h://proxy.example:1080';
const item = {proxy:address, auth:true, storage:'session', provider:'Test', note:'', expires:'', limit_mb:0};
const data = {items:[{...item,id:'a',revision:2,status:'auth_failed'}, {...item,id:'b',revision:3,status:'passed'}],
              summary:{total:2,passed:1,errors:1,expiring:0},running:false};
const hidden = 'private-test-marker';
"""


@unittest.skipUnless(shutil.which('node'), 'node is required')
class PersonalBrowserTest(unittest.TestCase):
    def run_js(self, checks):
        node_ok(HARNESS + panel_script(SCRIPT) + '\n(async()=>{\n' + checks +
                '\n})().catch(err=>{console.error(err);process.exitCode=1;});')

    def test_paste_is_never_displayed_and_session_requires_a_choice(self):
        self.run_js(r"""
assert.equal(calls.length, 0);
await click('Add my proxies');
assert.equal(calls.length, 0);
const raw = 'proxy.example:1080:user:' + hidden;
answer({ticket:'opaque-ticket',valid:1,authenticated:1,duplicates:0,rejected:1,
        issues:[{line:2,code:'invalid_address',sample:hidden}],system_available:false});
let cancelled = false;
const paste = byTag('textarea')[0];
paste.events.paste({preventDefault(){cancelled=true;},clipboardData:{getData:()=>raw}});
await tick();
assert.ok(cancelled);
assert.equal(paste.value, '');
assert.deepEqual(calls[0],['/api/personal/preview',{text:raw}]);
assert.match(root.textContent,/Invalid address/);
assert.ok(!root.textContent.includes(hidden) && !root.textContent.includes('opaque-ticket'));
assert.ok(button('Import valid lines').disabled);
const storage = byTag('select')[0];
storage.value = 'session';
storage.events.change();
answer({...data,added:1,skipped:0});
await click('Import valid lines');
assert.deepEqual(calls[1],['/api/personal/import',{ticket:'opaque-ticket',storage:'session',
  provider:'',note:'',expires:'',limit_mb:0}]);
assert.ok(!root.textContent.includes(address));
""")

    def test_file_preview_is_discarded_on_leaving_sources(self):
        self.run_js(r"""
await click('Add my proxies');
answer({ticket:'test-ticket',valid:1,authenticated:1,duplicates:0,rejected:0,issues:[],system_available:true});
const file = byType('file')[0];
file.files = [{size:100,text:async()=>hidden}];
file.events.change();
await tick();
assert.equal(byTag('select')[0].value,'system');
assert.ok(!root.textContent.includes(hidden));
answer({});
currentTab = 'scan';
document.events['pwb:tab']();
assert.deepEqual(calls.at(-1),['/api/personal/discard',{ticket:'test-ticket'}]);
assert.equal(byType('file').length,0);
""")

    def test_private_gateway_only_for_one_passed_access_and_explicit_confirmation(self):
        self.run_js(r"""
answer(data);
await click('My proxies');
assert.ok(button('Start private gateway').disabled);
select(accountBox(1));
assert.ok(!button('Start private gateway').disabled);
await click('Start private gateway');
assert.equal(calls.length, 1);
accepted = true;
answer({...data,listener:{id:'b',url:'http://127.0.0.1:12345'}});
await click('Start private gateway');
assert.deepEqual(calls.at(-1),['/api/personal/connect',{ids:['b'],confirm:true}]);
assert.ok(button('Delete').disabled);
assert.match(root.textContent,/127\.0\.0\.1:12345/);
answer(data);
await click('Stop private gateway');
assert.deepEqual(calls.at(-1),['/api/personal/disconnect',{}]);
""")

    def test_shared_queue_refresh_preserves_selection_and_explains_skipped_checks(self):
        self.run_js(r"""
const listener = {id:'b',url:'http://127.0.0.1:12345',
  provider_queue:{limit:3,active:2,checks:1,queued:4,timed_out:0}};
answer({...data, listener, progress:{checked:0,total:0,skipped:3,gateway_wait_skipped:2,expired_skipped:1}});
await click('My proxies');
assert.match(root.textContent,/Provider connection limit3/);
assert.match(root.textContent,/Gateway clients waiting4/);
assert.match(root.textContent,/Checks skipped after waiting for a provider slot2/);
assert.match(root.textContent,/Checks skipped because access expired while waiting1/);
const box = accountBox(0);
select(box);
answer({listener:{...listener,provider_queue:{...listener.provider_queue,queued:0,timed_out:2}}});
await click('Refresh');
assert.deepEqual(calls.at(-1),['/api/personal/listener-status',{}]);
assert.match(root.textContent,/Gateway clients waiting0/);
assert.match(root.textContent,/Gateway requests that timed out in the queue2/);
assert.equal(accountBox(0), box);
assert.ok(box.checked);
""")

    def test_original_provider_is_independent_of_the_display_label(self):
        self.run_js(r"""
answer({...data, items:[{...data.items[1],provider:'My label',managed:true,
                         managed_by:'Proxy-Cheap',provider_country:'DE'}]});
await click('My proxies');
assert.match(root.textContent,/Proxy-Cheap · /);
assert.match(root.textContent,/My label/);
assert.doesNotMatch(root.textContent,/Webshare/);
""")

    def test_independent_selection_password_reset_and_confirmed_blob_only(self):
        self.run_js(r"""
answer(data);
await click('My proxies');
assert.deepEqual(calls[0],['/api/personal/list',{}]);
assert.match(root.textContent,/Wrong login or password/);
assert.match(root.textContent,/••••/);
select(accountBox(1));
await click('Export');
const include = byTag('label').find(el => el.textContent === 'Include passwords').children[0];
assert.ok(!include.checked);
include.checked = true;
await click('Download file');
assert.equal(calls.length,1);
assert.ok(!include.checked);
include.checked = true;
accepted = true;
answer({content:hidden,filename:'test.txt',skipped:0});
await click('Download file');
assert.deepEqual(calls.at(-1),['/api/personal/export',{ids:['b'],format:'txt',include_credentials:true,confirm:true}]);
assert.equal(await downloads[0].text(), hidden);
assert.ok(!include.checked && !root.textContent.includes(hidden));
select(byTag('thead')[0].tree.find(el => el.type === 'checkbox'));
assert.ok(button('Delete 2 entries'));
await click('Change password for 2 entries');
const field = byType('password')[0];
field.value = hidden;
responses.push(async()=>{throw new Error(hidden);});
await click('Save password');
assert.deepEqual(calls.at(-1),['/api/personal/rotate',{ids:['a','b'],password:hidden,
  expected_accesses:[['session',2],['session',3]]}]);
assert.equal(field.value,'');
assert.ok(!root.textContent.includes(hidden));
field.value = hidden;
answer({...data,failed:['b'],changed:['a']});
await click('Save password');
assert.ok(!accountBox(0).checked && accountBox(1).checked);
assert.match(root.textContent,/Could not apply/);
const filter = byTag('select').find(el => el.children.some(option => option.value === 'errors'));
filter.value = 'errors';
filter.events.change();
assert.match(root.textContent,/Showing 1 of 2 · selected 0/);
assert.ok(!accountBox(0).checked && button('Delete').disabled && button('Export').disabled);
assert.doesNotMatch(root.textContent,/Action failed/);
""")

    def test_check_polls_and_late_reply_cannot_reopen_list(self):
        self.run_js(r"""
answer(data);
await click('My proxies');
select(accountBox(0));
const target = 'https://service.example/';
byType('url')[0].value = target;
answer({started:true});
await click('Check selected');
assert.deepEqual(calls.at(-1),['/api/personal/check',{ids:['a'],target}]);
answer({running:true,progress:{checked:0,total:1,skipped:0}});
await timers.shift()();
assert.deepEqual(calls.at(-1),['/api/personal/check-progress',{}]);
assert.match(root.textContent,/Checked 0 of 1. Skipped 0/);
assert.ok(accountBox(0).checked && accountBox(0).disabled);
answer({});
await click('Stop check');
assert.deepEqual(calls.at(-1),['/api/personal/stop',{}]);
let resolve;
responses.push(()=>new Promise(done=>{resolve=done;}));
const pending = timers.shift()();
await click('Close');
resolve({running:true,progress:{checked:0,total:1,skipped:0}});
await pending;
assert.ok(!root.textContent.includes(address));
assert.equal(calls.length,5);
assert.equal(timers.length,0);
lang='ru';
document.events['pwb:language']();
assert.ok(button('Мои прокси'));
""")

    def test_late_list_refresh_cannot_reopen_after_finished_check(self):
        self.run_js(r"""
answer({...data,running:true});
await click('My proxies');
answer({running:false,progress:{checked:1,total:1,skipped:0}});
let resolve;
responses.push(()=>new Promise(done=>{resolve=done;}));
await timers.shift()();
assert.deepEqual(calls.at(-1),['/api/personal/list',{}]);
await click('Close');
resolve({...data,running:true});
await tick();
assert.ok(!root.textContent.includes(address));
assert.equal(timers.length,0);
""")

    def test_poll_refresh_and_resume_only_unfinished_work(self):
        self.run_js(r"""
answer(data);
await click('My proxies');
select(accountBox(1));
const target = 'https://service.example/';
byType('url')[0].value = target;
answer({started:true});
await click('Check selected');
answer({running:false,progress:{checked:0,total:1,skipped:0}});
answer({...data,remaining:{pending:1,total:1,token:'unfinished',retry:true}});
await timers.shift()();
await tick();
assert.deepEqual(calls.slice(-2),[['/api/personal/check-progress',{}],['/api/personal/list',{}]]);
assert.equal(timers.length,0);
assert.ok(accountBox(1).checked && !accountBox(1).disabled && !accountBox(0).checked);
assert.equal(byType('url')[0].value,target);
await click('Continue unfinished checks');
assert.equal(calls.length,4);
accepted = true;
answer({started:true});
await click('Continue unfinished checks');
assert.deepEqual(calls.at(-1),['/api/personal/check-resume',
  {target,token:'unfinished',confirm:true,retry_quarantined:true}]);
assert.ok(!button('Continue unfinished checks') && button('Stop check'));
await click('Close');
assert.equal(timers.length,0);
""")

    def test_forgotten_plans_stay_removed_after_filtering(self):
        self.run_js(r"""
answer({...data,remaining:{pending:1,total:1,token:'session'},
  saved_checks:[{storage:'system',pending:1,total:2,token:'saved'}]});
await click('My proxies');
await click('Delete saved plan');
assert.equal(calls.length,1);
accepted = true;
answer({forgotten:true});
await click('Delete saved plan');
assert.deepEqual(calls.at(-1),['/api/personal/check-forget',{token:'saved',confirm:true}]);
answer({forgotten:true});
await click('Forget unfinished list');
assert.deepEqual(calls.at(-1),['/api/personal/check-forget',{token:'session'}]);
const filter = byTag('select').find(el => el.children.some(option => option.value === 'passed'));
filter.value = 'passed';
filter.events.change();
assert.ok(!button('Continue saved check') && !button('Continue unfinished checks'));
assert.equal(calls.length,3);
""")

    def test_renewal_edit_rechecks_record_before_focusing_expiry(self):
        self.run_js(r"""
const detail = {id:'acc_'+'a'.repeat(24),storage:'session',revision:2,expires:'2030-01-03',edit:true};
const open = async revision => {
  answer({...data,items:[{...item,id:detail.id,expires:detail.expires,revision},data.items[1]]});
  document.dispatchEvent({type:'pwb:renewal-open',detail});
  await tick();
  await tick();
};
await open(3);
assert.ok(!button('Save changes') && !root.textContent.includes(address));
assert.ok(root.textContent.includes(uiLabel('renewDesk.stale')));
await open(2);
assert.ok(accountBox(0).checked && !accountBox(1).checked);
assert.ok(button('Save changes'));
assert.equal(document.activeElement,byType('date')[0]);
assert.equal(document.activeElement.value,detail.expires);
assert.deepEqual(calls,[['/api/personal/list',{}],['/api/personal/list',{}]]);
""")

    def test_metadata_update_and_delete_only_apply_to_selected_access(self):
        self.run_js(r"""
answer(data);
await click('My proxies');
select(accountBox(0));
let changes = 0;
document.addEventListener('pwb:personal-change', () => changes++);
await click('Edit details');
byType('text')[1].value = 'Test note';
byType('date')[0].value = '2030-01-03';
byType('number')[0].value = '100';
answer(data);
await click('Save changes');
assert.deepEqual(calls.at(-1),['/api/personal/update',{ids:['a'],provider:'Test',note:'Test note',
  expires:'2030-01-03',limit_mb:100,expected_accesses:[['session',2]]}]);
assert.equal(changes,1);
assert.ok(accountBox(0).checked && !accountBox(1).checked);
await click('Delete');
assert.equal(calls.length,2);
accepted = true;
answer({...data,items:[data.items[1]],failed:[]});
await click('Delete');
assert.deepEqual(calls.at(-1),['/api/personal/delete',{ids:['a'],expected_accesses:[['session',2]]}]);
assert.equal(changes,2);
assert.ok(button('Delete').disabled);
""")

    def test_check_all_omits_expired_access_and_rejects_embedded_userinfo(self):
        self.run_js(r"""
answer({...data,items:[{...data.items[0],status:'expired'},data.items[1]]});
await click('My proxies');
const target = byType('url')[0];
target.value = 'https://test:' + hidden + '@service.example/';
await click('Check all now');
assert.equal(calls.length,1);
assert.equal(target.value,'');
target.value = 'https://service.example/';
answer({started:true});
await click('Check all now');
assert.deepEqual(calls.at(-1),['/api/personal/check',{ids:['b'],target:target.value}]);
await click('Close');
assert.equal(timers.length,0);
""")
