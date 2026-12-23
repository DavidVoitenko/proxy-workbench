"""Keyboard checks for group editors, with synthetic responses and no listeners."""
import os
import shutil
import unittest

from tests.support import web_support as ws
from tests.support.offline_guard import offline_network


FIXTURE = r"""
let currentTab = 'gateway', lang = 'en';
const t = key => key, calls = [];
const data = {protocols:['all','http'],pools:[],groups:[
  {id:'one',name:'Alpha',port:8001,host:'127.0.0.1',running:false,protocol:'all',rule_count:1},
  {id:'two',name:'Beta',port:8002,host:'127.0.0.1',running:true,protocol:'all',rule_count:0}
]};
let resolvePolicy, waitForPolicy = false, rejectNext = false;
async function api(path, payload) {
  if (path === '/api/group-network-lab' && payload?.action === 'status') {
    calls.push('status');
    return {running:false,session:null,groups:[]};
  }
  const action = payload?.action || 'read';
  calls.push(action);
  if (path !== '/api/group-ports' || !['read','save','policy-get','policy-set'].includes(action)) throw Error('unexpected action');
  if (rejectNext) { rejectNext = false; throw {code:'invalid_group'}; }
  if (action === 'policy-get') {
    if (waitForPolicy) return new Promise(resolve => {resolvePolicy = resolve;});
    return {policy:{schema:1,rules:[]}};
  }
  return data;
}
"""


NODE = r"""
const assert = require('node:assert/strict');
let refresh;
const setTimeout = fn => { refresh = fn; };
const clearTimeout = () => { refresh = null; };
class Element {
  constructor(tag) { this.tag = tag; this.children = []; this.events = {}; this.dataset = {}; this.attrs = {}; }
  append(...children) { this.children.push(...children); }
  replaceChildren(...children) {
    if (this.contains(document.activeElement) && this !== document.activeElement) document.activeElement = document.body;
    this.children = children;
  }
  get tree() { return [this,...this.children.flatMap(el => el instanceof Element ? el.tree : [])]; }
  contains(el) { return this.tree.includes(el); }
  get firstElementChild() { return this.children[0]; }
  get isConnected() { return root.contains(this); }
  get text() { return this.children.filter(el=>typeof el==='string').join(''); }
  focus() { document.activeElement = this; }
  setAttribute(name, val) { this.attrs[name] = val; }
  addEventListener(name, fn) { this.events[name] = fn; }
  click() { this.focus(); return this.events.click(); }
}
class Option extends Element { constructor(title, value) { super('option'); this.value = value; } }
const root = new Element('section'), document = new Element('document');
document.getElementById = id => id === 'group-ports' ? root : null;
document.body = document.activeElement = new Element('body');
const node = tag => new Element(tag);
document.createElement = node;
const active = () => document.activeElement;
const dialog = () => root.tree.find(el=>el.attrs.role==='dialog');
const action = key => root.tree.find(el=>el.dataset.groupAction===key);
const button = text => root.tree.find(el=>el.tag==='button' && el.text===text);
const escape = () => dialog().events.keydown({key:'Escape',preventDefault(){}});
const tick = () => new Promise(setImmediate);
"""


def script():
    return FIXTURE + ws.panel_script(ws.APP_JS.parent / 'group-ports.js')


class GroupKeyboardTests(unittest.TestCase):
    def setUp(self):
        attempts = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, attempts, [])

    @unittest.skipUnless(shutil.which('node'), 'node is required')
    def test_idle_lab_without_group_selection_keeps_editor_available(self):
        ws.node_ok(NODE + script() + r"""
(async () => {
  await tick();
  const toggle = button('Unstable network test');
  toggle.click();
  await tick();
  assert.deepEqual(calls, ['read', 'status']);
  assert.equal(active(), toggle);
  assert.equal(button('Start test').disabled, true);
  assert.equal(button('Stop test').disabled, true);
  action('edit:one').click();
  assert.equal(active().name, 'name');
  escape();
  assert.equal(active(), action('edit:one'));
})().catch(err=>{console.error(err);process.exitCode=1;});
""")

    @unittest.skipUnless(shutil.which('node'), 'node is required')
    def test_table_refresh_and_delayed_rule_load_preserve_keyboard_context(self):
        ws.node_ok(NODE + script() + r"""
(async () => {
  assert.equal(button('Add group').disabled,true);
  await tick();
  assert.equal(button('Add group').disabled,false);
  const opener = action('edit:one');
  opener.focus();
  await refresh();
  assert.notEqual(active(),opener);
  assert.equal(active(),action('edit:one'));
  active().click();
  assert.equal(active().name,'name');
  assert.match(dialog().attrs['aria-label'],/Alpha/);
  assert.equal(dialog().attrs['aria-modal'],'false');
  await refresh();
  assert.equal(active().name,'name');
  button('Cancel').click();
  assert.equal(active(),action('edit:one'));
  waitForPolicy = true;
  const late = action('policy:one').click();
  assert.equal(active(),button('Close'));
  escape();
  assert.equal(active(),action('policy:one'));
  resolvePolicy({policy:null});
  await late;
  assert.ok(dialog().hidden);
  assert.equal(active(),action('policy:one'));
  const load = active().click();
  button('Refresh').focus();
  resolvePolicy({policy:null});
  await load;
  assert.equal(active(),button('Refresh'));
  waitForPolicy=false;
  rejectNext=true;
  await action('policy:two').click();
  assert.ok(dialog().hidden);
  assert.equal(active(),action('policy:two'));
  await active().click();
  assert.equal(active().tag,'input');
  assert.equal(dialog().tree.find(el=>el.tag==='textarea').readOnly,true);
  escape();
  assert.equal(active(),action('policy:two'));
  assert.ok(calls.every(action=>['read','policy-get'].includes(action)));
})().catch(err=>{console.error(err);process.exitCode=1;});
""")

    @unittest.skipUnless(shutil.which('node'), 'node is required')
    def test_incomplete_response_does_not_break_refresh_or_enable_an_empty_editor(self):
        broken = script().replace('return data;', 'return calls.length === 2 ? data : {};')
        ws.node_ok(NODE + broken + r"""
(async () => {
  await tick();
  assert.equal(button('Add group').disabled, true);
  button('Refresh').click();
  await tick();
  assert.equal(button('Add group').disabled, false);
  const first = action('edit:one');
  await refresh();
  assert.equal(action('edit:one'), first);
  assert.equal(typeof refresh, 'function');
})().catch(err=>{console.error(err);process.exitCode=1;});
""")

    @unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'opt-in local Chrome check')
    def test_real_tab_order_escape_and_return_after_save(self):
        from playwright.sync_api import sync_playwright

        pw = self.enterContext(sync_playwright())
        browser = pw.chromium.launch(channel='chrome', headless=True, args=[
            '--disable-background-networking', '--disable-component-update', '--disable-sync',
            '--host-resolver-rules=MAP * ~NOTFOUND', '--proxy-server=http://127.0.0.1:1'])
        self.addCleanup(browser.close)
        context = browser.new_context(service_workers='block', locale='en-US')
        self.addCleanup(context.close)
        denied = []

        def block(route):
            denied.append(route.request.resource_type)
            route.abort()

        context.route('**/*', block)
        page = context.new_page()
        page.set_default_timeout(2500)
        page.set_content('<section id="group-ports"></section><button>Outside</button>')
        page.add_script_tag(content=script())
        press = page.keyboard.press
        press('Tab')
        self.assertEqual(page.locator('button:focus').inner_text(), 'Add group')
        press('Enter')
        dialog = page.get_by_role('dialog', name='Add group')
        self.assertTrue(dialog.is_visible())
        self.assertEqual(dialog.locator('input:focus').get_attribute('name'), 'name')
        press('Tab')
        self.assertEqual(dialog.locator('input:focus').get_attribute('name'), 'port')
        press('Shift+Tab')
        press('Shift+Tab')
        self.assertEqual(page.locator('button:focus').inner_text(), 'Refresh')
        press('Tab')
        press('Escape')
        self.assertEqual(page.locator('button:focus').inner_text(), 'Add group')
        edit = page.get_by_role('button', name='Edit · Alpha · 8001')
        edit.press('Enter')
        self.assertEqual(page.get_by_role('dialog', name='Edit · Alpha').count(), 1)
        for role in ('textbox','spinbutton','combobox','button'):
            self.assertEqual(page.get_by_role(role, name='', exact=True).count(), 0)
        page.evaluate('rejectNext=true')
        page.get_by_role('button', name='Save group').press('Enter')
        page.wait_for_selector('button[type=submit]:focus')
        press('Enter')
        page.wait_for_selector('[data-group-action="edit:one"]:focus')
        press('Tab')
        press('Tab')
        self.assertEqual(page.locator('button:focus').get_attribute('data-group-action'), 'policy:one')
        press('Enter')
        policy = page.get_by_role('dialog', name='Access rules for Alpha')
        self.assertEqual(policy.locator('textarea:focus').count(), 1)
        press('Tab')
        self.assertEqual(policy.locator('input:focus').get_attribute('type'), 'file')
        press('Tab')
        self.assertTrue(policy.get_by_role('textbox', name='Domain or IP to check').evaluate(
            'el => document.activeElement===el'))
        press('Escape')
        page.wait_for_selector('[data-group-action="policy:one"]:focus')
        press('Enter')
        policy.get_by_role('button', name='Apply access rules').press('Enter')
        page.wait_for_selector('[data-group-action="policy:one"]:focus')
        self.assertEqual(page.evaluate("calls.filter(action=>action!=='read')"),
                         ['save','save','policy-get','policy-get','policy-set'])
        self.assertFalse(denied)
