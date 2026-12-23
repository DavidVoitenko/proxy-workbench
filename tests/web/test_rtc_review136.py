"""Synthetic browser events only. No browser, real WebRTC, DNS or network access."""
from pathlib import Path
import shutil
import unittest

from tests.support.offline_guard import offline_network
from tests.support.web_support import node_ok


SCRIPT = Path(__file__).resolve().parents[2] / 'proxy_workbench' / 'ui' / 'rtc-review.js'
HARNESS = r"""
const assert = require('node:assert/strict');
const tick = () => new Promise(setImmediate);
const forbidden = () => { throw Error('unexpected external operation'); };
global.fetch = global.api = forbidden;
global.localStorage = global.sessionStorage = new Proxy({}, {get:forbidden, set:forbidden});
const uiLabel = key => key, timers = new Map(), peers = [];
let attached = true, observer = null;
const setTimeout = (fn, delay) => { timers.set(fn, delay); return fn; };
const clearTimeout = fn => timers.delete(fn);
function fire(delay) {
  const match = [...timers.entries()].find(([, ms]) => ms === delay);
  assert.ok(match);
  match[0]();
}
class Element {
  constructor(tag) { this.tag = tag; this.children = []; this.events = {}; this.open = false; }
  addEventListener(name, fn) { this.events[name] = fn; }
  removeEventListener(name, fn) { if (this.events[name] === fn) delete this.events[name]; }
  append(...children) { this.children.push(...children); }
  replaceChildren(...children) { this.children = children; }
  setAttribute(name, value) { this[name] = value; }
  get isConnected() { return attached; }
  get text() { return this.children.map(child => typeof child === 'string' ? child : child.text).join(' '); }
  get tree() { return [this, ...this.children.flatMap(child => child instanceof Element ? child.tree : [])]; }
  click() { this.events.click(); }
}
class MutationObserver {
  constructor(fn) { this.callback = fn; }
  observe() { observer = this; }
  disconnect() { observer = null; }
}
const document = {createElement: tag => new Element(tag)};
const window = new Element('window');
class Peer {
  constructor(options) {
    this.options = options;
    this.closed = false;
    peers.push(this);
  }
  createDataChannel(name) { this.channel = name; }
  async createOffer() { return {type:'offer', sdp:'secret-sdp'}; }
  async setLocalDescription(offer) { this.offer = offer; }
  close() { this.closed = true; }
  emit(address, type='host') {
    this.onicecandidate({candidate:{type, address, foundation:'secret-token', candidate:'secret-candidate'}});
  }
  done() { this.onicecandidate({candidate:null}); }
}
window.RTCPeerConnection = Peer;
"""
SETUP = r"""
const panel = window.pwbRtcReview();
panel.open = true;
const check = panel.tree.find(n => n.tag === 'input');
const [before, after, clear] = panel.tree.filter(n => n.tag === 'button');
const status = panel.tree.find(n => n.role === 'status');
const consent = value => { check.checked = value; check.events.change(); };
async function start(button) {
  const count = peers.length;
  button.click();
  await tick();
  assert.equal(peers.length, count + 1);
  const peer = peers.at(-1);
  assert.deepEqual(peer.options, {iceServers:[], iceCandidatePoolSize:0});
  assert.equal(peer.offer.type, 'offer');
  assert.ok(peer.channel);
  return peer;
}
function privateResult() {
  assert.doesNotMatch(panel.text, /secret-|\.local|44\.207|2605:|192\.|2001:|fe80:|fixture/);
  assert.ok(peers.every(p => p.closed));
  assert.equal(timers.size, 0);
  assert.equal(observer, null);
  assert.equal(check.checked, false);
  assert.equal(before.disabled, true);
  assert.equal(after.disabled, true);
}
"""


@unittest.skipUnless(shutil.which('node'), 'node is required')
class RtcReviewTests(unittest.TestCase):
    def run_panel(self, body):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        node_ok(HARNESS + SCRIPT.read_text(encoding='utf-8') + SETUP +
                '\n(async () => {\n' + body + '\n})().catch(err => {console.error(err); process.exitCode = 1;});')

    def test_explicit_pair_canonical_addresses_ignored_candidates_and_reset(self):
        self.run_panel(r"""
before.click(); after.click();
assert.equal(peers.length, 0);
consent(true);
after.click();
assert.equal(peers.length, 0);
const first = await start(before);
after.click(); before.click();
assert.equal(peers.length, 1);
first.emit('44.207.31.22');
first.emit('::ffff:44.207.31.22');
first.emit('2605:ABCD:9876:0:0:0:0:11');
first.emit('2605:abcd:9876::11');
first.emit('44.207.31.25', 'srflx');
first.emit('44.207.31.26', 'relay');
first.done();
assert.ok(first.closed);
assert.match(status.text, /IPv4 1 · IPv6 1/);
assert.equal(after.disabled, false);
const last = await start(after);
last.emit('44.207.31.23');
last.emit('2605:abcd:9876::11');
last.iceGatheringState = 'complete';
last.onicegatheringstatechange();
assert.match(status.text, /IPv4 · vpn.rtcChanged/);
assert.match(status.text, /IPv6 · vpn.rtcSame/);
privateResult();
clear.click();
assert.equal(status.text, '');
""")

    def test_hidden_missing_and_local_candidates_are_not_evidence_of_a_change(self):
        self.run_panel(r"""
for (const hidden of [true, false]) {
  consent(true);
  const first = await start(before);
  for (const address of ['10.0.0.5','100.64.0.1','169.254.0.1','192.0.2.1','198.51.100.4',
                         '203.0.113.1','192.168.3.8','127.0.0.1','::1','::ffff:192.168.1.1','fe80::1',
                         '2001:db8::1','2002::1','3fff:123::1','fc00::1','ff00::1']) first.emit(address);
  if (hidden) first.emit('fixture-hidden.local.');
  first.done();
  assert.match(status.text, /IPv4 0 · IPv6 0/);
  assert.equal(status.text.includes('vpn.rtcHidden'), hidden);
  const last = await start(after);
  last.emit('44.207.31.22'); last.emit('2605:abcd:9876::12');
  last.done();
  assert.equal(status.text.includes('vpn.rtcHidden'), hidden);
  assert.doesNotMatch(status.text, /rtcChanged|rtcSame/);
  assert.match(status.text, /IPv4 · vpn.rtcUnknown.*IPv6 · vpn.rtcUnknown/);
  privateResult();
}
""")

    def test_negative_evidence_requires_usable_readings_in_both_families(self):
        self.run_panel(r"""
for (const extra of ['fixture.local', null, '44.207.999.1', '2605::::', undefined]) {
  consent(true);
  const first = await start(before);
  first.emit('44.207.31.22');
  first.emit('2605:abcd:9876::11');
  if (extra !== undefined) first.emit(extra);
  first.done();
  const last = await start(after);
  last.emit('44.207.31.22');
  last.emit('2605:abcd:9876::12');
  last.done();
  if (extra === undefined) {
    assert.match(status.text, /IPv4 · vpn.rtcSame.*IPv6 · vpn.rtcChanged/);
  } else assert.doesNotMatch(status.text, /rtcSame|rtcChanged/);
  privateResult();
}
""")

    def test_cancel_timeout_expiry_detach_and_late_events(self):
        self.run_panel(r"""
for (const action of ['reset','withdraw','close','timeout','pagehide','detach','error','expire']) {
  attached = panel.open = true;
  consent(true);
  const first = await start(before);
  first.emit('44.207.31.22');
  first.done();
  if (action === 'expire') fire(300000);
  else {
    const peer = await start(after);
    const late = peer.onicecandidate;
    if (action === 'reset') clear.click();
    if (action === 'withdraw') consent(false);
    if (action === 'close') { panel.open = false; panel.events.toggle(); }
    if (action === 'timeout') fire(5000);
    if (action === 'pagehide') window.events.pagehide();
    if (action === 'detach') { attached = false; observer.callback(); }
    if (action === 'error') peer.onicecandidateerror({errorText:'secret-failure'});
    late({candidate:null});
  }
  assert.equal(status.text, ['timeout','error'].includes(action) ? 'vpn.rtcFailed' : '');
  privateResult();
}
""")

    def test_unsupported_and_failed_setup_do_not_expose_exception_details(self):
        self.run_panel(r"""
window.RTCPeerConnection = undefined;
consent(true);
before.click();
assert.equal(status.text, 'vpn.rtcUnavailable');
privateResult();
window.RTCPeerConnection = class extends Peer {
  async setLocalDescription() { throw Error('secret-failure'); }
};
consent(true);
before.click();
await tick();
assert.equal(status.text, 'vpn.rtcFailed');
privateResult();
""")
