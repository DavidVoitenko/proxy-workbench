"""Both real panel scripts in one synthetic tab, with no browser or network."""
from pathlib import Path
import shutil
import unittest

from tests.support.web_support import node_ok


UI = Path(__file__).resolve().parents[2] / 'proxy_workbench' / 'ui'
DOM = r"""
const assert = require('node:assert/strict');
class Element {
  constructor(tag) {
    this.tag = tag; this.children = []; this.events = {}; this.files = [];
    this.dataset = {}; this.value = ''; this.isConnected = false;
  }
  append(...items) { this.children.push(...items); }
  add(item) { this.append(item); }
  before(item) { item.isConnected = true; }
  after(item) { item.isConnected = true; }
  replaceWith(item) { this.isConnected = false; item.isConnected = true; }
  replaceChildren(...items) { this.children = items; }
  set textContent(value) { this.replaceChildren(value); }
  get textContent() { return this.children.map(x => x instanceof Element ? x.textContent : x).join(''); }
  get tree() { return [this, ...this.children.flatMap(x => x instanceof Element ? x.tree : [])]; }
  querySelector(tag) { return this.tree.find(x => x.tag === tag); }
  setAttribute() {}
  addEventListener(name, fn) { (this.events[name] ||= []).push(fn); }
  dispatchEvent(event) { for (const fn of this.events[event.type] || []) fn(event); }
  close() { this.open = false; }
  showModal() { this.open = true; }
  focus() {}
}
class Option { constructor(text, value) { this.value = value; } }
class CustomEvent { constructor(type, data) { this.type = type; this.detail = data.detail; } }
const window = new Element('window'), document = new Element('document'), state = {};
document.documentElement = {lang:'en'};
const elements = [], $ = id => elements.find(el => el.id === id);
document.createElement = tag => { const el = new Element(tag); elements.push(el); return el; };
document.getElementById = $;
for (const id of ['page-gateway', 'vpn-preview']) document.createElement('section').id = id;
const uiLabel = key => key, requests = [], consents = [], samples = [], timers = new Map();
let serial = 0;
const setTimeout = (fn, delay) => { timers.set(++serial, {fn, delay}); return serial; };
const clearTimeout = id => timers.delete(id);
const uuid = '00000000-0000-0000-0000-000000000001', origin = 'https://owner.example.com';
window.confirm = msg => { consents.push(msg); return true; };
const tab = {ipv4:0, ipv6:0, state:'partial', comparison:{ipv4:'rtcUnknown', ipv6:'rtcUnknown'}};
window.pwbRtcPair = () => ({clear(){}, async capture(phase){samples.push(phase); return tab;}});
const api = async (path, data) => {
  requests.push(data.action);
  if (path === '/api/host-vpn') {
    if (data.action === 'list') return {ok:true, ownership:'ok', active_profiles:0, other_tunnels:0,
      profiles:[{uuid, type:'vpn', state:'inactive'}]};
    return {ok:true, operation:'connect', uuid, type:'vpn', state:data.action === 'apply' ? 'activated' : 'inactive',
      confirmation:'local', expires_in:60, managed_by_workbench:data.action === 'apply'};
  }
  assert.equal(path, '/api/observe-panel');
  if (data.action === 'pair-review') return {ok:true, ticket:'temporary', until:Date.now()/1000 + 120};
  if (data.action === 'pair-before') {
    assert.equal(data.confirm_pair, true); assert.equal(data.origin, origin); assert.equal(data.uuid, uuid);
    return {ok:true, measured:[], tab};
  }
  if (data.action === 'pair-after') {
    const checks = Object.fromEntries(['ipv4','ipv6','dns','webrtc'].map(key => [key, {}]));
    return {ok:true, report:{verdict:'incomplete', checks, tab_webrtc:{before:tab,after:tab}}};
  }
  return {ok:true};
};
"""

CHECKS = r"""
(async () => {
  const panel = $('observe-panel'), host = $('host-vpn'), select = host.querySelector('select');
  const flush = () => new Promise(resolve => setImmediate(resolve));
  async function click(root, label) {
    const item = root.tree.find(el => el.tag === 'button' && el.textContent === label);
    assert.ok(item && !item.disabled && !item.hidden, label);
    item.dispatchEvent({type:'click', isTrusted:true});
    await flush();
  }
  function toggle(index) {
    const box = panel.tree.filter(el => el.type === 'checkbox')[index];
    assert.ok(!box.disabled);
    box.checked = true; box.dispatchEvent({type:'change'});
  }
  assert.deepEqual(requests, []);
  panel.querySelector('details').open = true;
  panel.tree.find(el => el.type === 'text').value = origin;
  panel.tree.find(el => el.type === 'file').files = [{size:2, arrayBuffer:async () => Buffer.from('{}')}];
  toggle(0);
  await click(host, 'hostVpn.load');
  select.value = '0'; select.dispatchEvent({type:'change'});
  await click(panel, 'observeDesk.review');
  toggle(1);
  await click(panel, 'observeDesk.pairStart');
  assert.equal(consents.length, 1);
  assert.ok(consents[0].includes(origin) && consents[0].includes(uuid));
  assert.deepEqual(requests, ['list','pair-review','pair-before']);
  assert.deepEqual(samples, ['before']);
  assert.equal(host.inert, false);
  await click(host, 'hostVpn.previewConnect');
  await click(host, 'hostVpn.confirmConnect');
  const tick = () => [...timers.values()].find(t => t.delay === 1100);
  assert.ok(tick());
  if (cancel) {
    document.hidden = true; document.dispatchEvent({type:'visibilitychange'});
    assert.ok(!tick()); assert.equal(requests.at(-1), 'reset');
    assert.deepEqual(samples, ['before']);
  } else {
    await tick().fn(); await flush();
    assert.deepEqual(requests.slice(3), ['preview','apply','pair-ready','pair-after']);
    assert.deepEqual(samples, ['before', 'after']);
    assert.equal(consents.length, 1);
    assert.match(panel.textContent, /observeDesk.incomplete/);
    assert.equal(host.inert, false);
  }
})().catch(err => {console.error(err); process.exitCode = 1;});
"""


@unittest.skipUnless(shutil.which('node'), 'node is required')
class PairControls(unittest.TestCase):
    def test_owner_action_and_hide_cancellation(self):
        scripts = '\n'.join((UI / name).read_text(encoding='utf-8')
                            for name in ('host-vpn.js', 'observe-panel.js'))
        for cancel in ('true', 'false'):
            with self.subTest(cancel=cancel):
                node_ok(DOM + scripts + '\nconst cancel = ' + cancel + ';\n' + CHECKS)
