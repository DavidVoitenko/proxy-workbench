"""Owner reachability panel with synthetic clock, messages, clipboard and API. Node only."""
import json
import shutil
import unittest

from tests.support import web_support as ws


LINK = 'https://127.0.0.1:8081/check#' + 'Ab_' * 14 + '-'
SCRIPT = ws.APP_JS.with_name('reachability.js')
DOM = r"""
const assert = require('node:assert/strict');
const window = new EventTarget(), document = new EventTarget();
let now = 1000000, next = 0, approve = true, disconnected;
Date.now = () => now;
const controls = new Map(), timers = new Map(), requests = [], replies = [], copied = [], prompts = [];
const setTimeout = (fn, delay) => { timers.set(++next, {fn, at:now+delay}); return next; };
const clearTimeout = key => timers.delete(key);
const flush = () => new Promise(resolve => setImmediate(resolve));
async function advance(ms) {
  now += ms;
  for (const [key, job] of Array.from(timers)) {
    if (timers.has(key) && job.at <= now) {
      timers.delete(key);
      job.fn();
    }
  }
  await flush();
}
class MutationObserver {
  constructor(callback) { disconnected = callback; }
  observe() {}
  disconnect() {}
}
class Element extends EventTarget {
  constructor(tag) {
    super();
    this.localName = tag;
    this.dataset = {};
    this.nodes = [];
    this.isConnected = true;
  }
  set id(value) { controls.set(value, this); }
  setAttribute(name, value) { this[name] = value; }
  set innerHTML(svg) {
    assert.equal(this.localName, 'template');
    assert.ok(svg.startsWith('<svg '));
    this.content = {firstElementChild:Object.assign(new Element('svg'), {svg})};
  }
  append(...items) { this.nodes.push(...items); }
  replaceChildren(...items) { this.nodes = items; }
  click() { if (!this.disabled && !this.hidden) this.dispatchEvent(new Event('click')); }
  remove() { this.isConnected = false; }
}
document.createElement = tag => new Element(tag);
const uiLabel = (key, values) => key + (values?.seconds ?? values?.ms ?? '');
const navigator = {clipboard:{async writeText(text) { copied.push(text); }}};
window.confirm = text => { prompts.push(text); return approve; };
const api = async (path, body) => {
  assert.equal(path, '/api/personal/vpn-preview');
  requests.push(body);
  assert.ok(replies.length);
  const reply = replies.shift();
  if (reply instanceof Error) throw reply;
  return reply;
};
const id = 'a'.repeat(32), other = 'b'.repeat(32);
const status = (state, seconds=0, fields={}) => ({state, seconds, id, rtt_ms:null, ...fields});
const issued = extra => ({id, url:link, seconds:300, state:'pending', ...extra});
const el = suffix => controls.get('reach-' + suffix);
const state = () => el('status').dataset.state;
const click = async suffix => { el(suffix).click(); await flush(); };
async function open(revision=null) {
  replies.push(status('idle',0,{id:null}));
  const panel = window.pwbReachability(revision);
  await flush();
  assert.equal(state(), 'idle');
  assert.deepEqual(requests.at(-1), {action:'reach-status'});
  return panel;
}
function noLink() {
  assert.equal(el('qr').nodes.length, 0);
  assert.equal(el('copy').hidden, true);
}
"""


@unittest.skipUnless(shutil.which('node'), 'node required for UI tests')
class ReachPanel(unittest.TestCase):
    def run_js(self, checks):
        encoder = ws.js_slice('function makeQR(', 'function snapshotTime(')
        return ws.node_ok(DOM + encoder + '\n' + SCRIPT.read_text(encoding='utf-8') +
                          '\nconst link = ' + json.dumps(LINK) + ';\n(async () => {\n' + checks +
                          '\n})().catch(err => {console.error(err); process.exitCode = 1;});')

    def test_explicit_issue_real_qr_and_confirmed_interval(self):
        svg = self.run_js(r"""
        const panel = await open('approval-revision');
        approve = false;
        await click('issue');
        assert.equal(requests.length, 1);
        noLink();
        approve = true;
        replies.push(issued());
        await click('issue');
        assert.deepEqual(requests.at(-1), {action:'reach-issue',confirm:true,delivery_revision:'approval-revision'});
        assert.equal(state(), 'pending');
        const svg = el('qr').nodes.at(-1).svg;
        for (const raw of [link, '127.0.0.1', id, 'approval-revision']) assert.ok(!JSON.stringify(panel).includes(raw));
        assert.deepEqual(copied, []);
        await click('copy');
        assert.deepEqual(copied, [link]);
        replies.push(status('pending',20));
        await advance(2000);
        assert.equal(el('status').textContent, 'reach.pending20');
        assert.deepEqual(requests.at(-1), {action:'reach-status'});
        replies.push(status('confirmed',0,{rtt_ms:0, note:'private-marker'}));
        await advance(2000);
        assert.equal(state(), 'confirmed');
        assert.match(el('status').textContent, /reach\.rtt0/);
        assert.ok(!JSON.stringify(panel).includes('private-marker'));
        noLink();
        assert.equal(timers.size, 0);
        process.stdout.write(svg);
        """)
        self.assertEqual(ws.decode_qr(svg), LINK)

    def test_reissue_ignores_old_poll_and_revoke_requires_its_own_confirmation(self):
        self.run_js(r"""
        await open();
        replies.push(issued());
        await click('issue');
        assert.deepEqual(requests.at(-1), {action:'reach-issue',confirm:true});
        let resolve;
        replies.push(new Promise(r => resolve = r));
        await advance(2000);
        const replacement = link.replace('127.0.0.1', '172.31.0.3');
        replies.push(issued({id:other,url:replacement}));
        await click('issue');
        resolve(status('confirmed',0,{rtt_ms:12}));
        await flush();
        await click('copy');
        assert.deepEqual(copied, [replacement]);
        approve = false;
        await click('revoke');
        assert.equal(state(), 'pending');
        approve = true;
        replies.push(status('revoked',0,{id:other}));
        await click('revoke');
        assert.deepEqual(requests.at(-1), {action:'reach-revoke',id:other,confirm:true});
        assert.equal(state(), 'revoked');
        noLink();
        assert.equal(timers.size, 0);
        """)

    def test_shorter_deadline_and_tab_change_invalidate_late_answers(self):
        self.run_js(r"""
        const panel = await open();
        replies.push(issued(), status('pending',20), status('pending',299));
        await click('issue');
        await advance(2000);
        await advance(2000);
        assert.equal(el('status').textContent, 'reach.pending18');
        let late;
        replies.push(new Promise(r => late = r));
        await advance(2000);
        await advance(16000);
        assert.equal(state(), 'expired');
        noLink();
        late(status('pending',200));
        await flush();
        assert.equal(state(), 'expired');
        let delayed;
        replies.push(new Promise(r => delayed = r));
        await click('issue');
        document.dispatchEvent(new Event('pwb:tab'));
        delayed(issued());
        await flush();
        noLink();
        assert.equal(timers.size, 0);
        replies.push(issued());
        await click('issue');
        panel.remove();
        disconnected();
        noLink();
        assert.equal(timers.size, 0);
        """)

    def test_untrusted_or_failed_replies_never_become_copyable(self):
        self.run_js(r"""
        const panel = await open();
        for (const url of [link+'?extra', link+'\n', link.slice(0,-1), link.replace('https:', 'http:'),
            link.replace('/check#', '/sub/'), link.replace('8081','65536'),
            ...['8.8.8.8', '172.32.0.1', '192.168.01.2','10.0.0.1@10.1.1.1',
                'private-marker.invalid'].map(host => link.replace('127.0.0.1', host))]) {
          replies.push(issued({url}));
          await click('issue');
          assert.equal(state(), 'unavailable');
          noLink();
        }
        for (const reply of [issued({id:'private-marker'}),issued({seconds:301}),issued({state:'private-marker'})]) {
          replies.push(reply);
          await click('issue');
          assert.equal(state(), 'unavailable');
        }
        replies.push(status('pending',30,{url:link}));
        await click('refresh');
        noLink();
        replies.push(issued());
        await click('issue');
        replies.push(new Error('private-marker'));
        await advance(2000);
        assert.equal(state(), 'unavailable');
        noLink();
        assert.ok(!JSON.stringify(panel).includes('private-marker'));
        assert.deepEqual(copied, []);
        """)
