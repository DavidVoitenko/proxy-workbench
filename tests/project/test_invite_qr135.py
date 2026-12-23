"""Owner invite controls with synthetic fragments, fake clipboard and isolated print targets."""
import json
import shutil
import unittest

from tests.support import web_support as ws


LINK = 'https://127.0.0.1:8123/invite#inv_' + 'Ab_' * 14 + '-'
SCRIPT = ws.APP_JS.with_name('device-invite.js')
DOM = r"""
const assert = require('node:assert/strict');
const window = new EventTarget();
let prints = 0, copied = [], printed = null, observer, timeout;
window.print = () => assert.fail('parent printed');
const navigator = {clipboard: {async writeText(value) { copied.push(value); }}};
const uiLabel = key => 'translated-' + key;
const setTimeout = (fn, delay) => (timeout = {fn, delay});
const clearTimeout = timer => { if (timeout === timer) timeout = null; };
class MutationObserver {
  constructor(callback) { observer = callback; }
  observe() {}
  disconnect() {}
}
class Element extends EventTarget {
  constructor(tag) {
    super();
    this.localName = tag;
    this.attrs = {};
    this.nodes = [];
    this.isConnected = true;
    if (tag === 'iframe') {
      this.contentDocument = makeDocument('unset');
      this.contentWindow = new EventTarget();
      this.contentWindow.print = () => { ++prints; printed = this; };
    }
  }
  set innerHTML(svg) {
    assert.equal(this.localName, 'template');
    assert.ok(svg.startsWith('<svg '));
    this.content = {firstElementChild: Object.assign(new Element('svg'), {svg})};
  }
  append(...nodes) { this.nodes.push(...nodes); }
  setAttribute(key, value) { this.attrs[key] = value; }
  replaceChildren(...nodes) { this.nodes = nodes; }
  remove() { this.isConnected = false; }
  closest() { return null; }
  click() { this.dispatchEvent(new Event('click')); }
}
function makeDocument(lang) {
  return Object.assign(new EventTarget(), {documentElement:{lang}, body:new Element('body'),
                                          createElement: tag => new Element(tag)});
}
const document = makeDocument('ru');
const root = document.body;
const last = () => root.nodes.at(-1);
const buttons = panel => panel.nodes.find(n => n.localName === 'div').nodes;
"""


@unittest.skipUnless(shutil.which('node'), 'node required for UI tests')
class InviteQR(unittest.TestCase):
    def run_js(self, checks):
        encoder = ws.js_slice('function makeQR(', 'function snapshotTime(')
        return ws.node_ok(DOM + encoder + '\n' + SCRIPT.read_text(encoding='utf-8') +
                          '\nconst link = ' + json.dumps(LINK) + ';\n' + checks)

    def test_strict_addresses_and_ttl_fail_without_rendering_or_echo(self):
        self.run_js(r"""
        for (const host of ['10.0.0.1', '172.16.0.5', '172.31.255.2', '192.168.10.1', '127.0.0.1']) {
          const close = window.pwbDeviceInvite(root, link.replace('127.0.0.1', host), 10);
          assert.equal(buttons(last()).length, 3);
          close();
        }
        let calls = 0;
        makeQR = () => { calls++; return ''; };
        for (const bad of [null, 42, link + '\n', link + '?x', link.slice(0, -1), link + 'x',
              link.replace('https:', 'http:'), link.replace('inv_', 'pwg_'),
              link.replace('/invite#', '/sub/'), link.replace('8123', '65536'),
              link.replace('8123', '0'), link.replace('8123', '08123'),
              ...['127.1', '127.0.0.2', '10.1.1.999', '10.0.00.1', 'localhost', '8.8.8.8',
                  '172.15.0.5', '172.32.0.5', '192.169.0.1', '192.168.1.1@10.0.0.1',
                  '192.168.1.1.invalid'].map(host => link.replace('127.0.0.1', host))]) {
          window.pwbDeviceInvite(root, bad, 1);
          assert.equal(last().textContent, uiLabel('vpn.inviteInvalid'));
          assert.equal(last().nodes.length, 0);
        }
        for (const ttl of [0, -1, 1.5, 11, '5', true, null, NaN]) {
          window.pwbDeviceInvite(root, link, ttl);
          assert.equal(last().textContent, uiLabel('vpn.inviteInvalid'));
        }
        assert.equal(calls, 0);
        assert.equal(prints, 0);
        assert.deepEqual(copied, []);
        """)

    def test_real_qr_and_manual_print_use_the_same_isolated_invitation(self):
        rendered = self.run_js(r"""
        const close = window.pwbDeviceInvite(root, link, 3);
        const panel = last(), [copy, print, hide] = buttons(panel);
        const qr = panel.nodes.find(n => n.localName === 'svg');
        assert.ok(Number(qr.attrs.width) >= 320);
        assert.ok(!JSON.stringify(panel).includes(link));
        assert.deepEqual(copied, []);
        assert.equal(prints, 0);
        copy.click();
        assert.deepEqual(copied, [link]);
        print.click();
        assert.equal(prints, 1);
        assert.equal(printed.attrs.sandbox, 'allow-same-origin allow-modals');
        const page = printed.contentDocument;
        assert.equal(page.documentElement.lang, 'ru');
        const elements = page.body.nodes;
        assert.deepEqual(elements.map(n => n.localName), ['h3', 'svg', 'p', 'p']);
        assert.equal(elements[1].svg, qr.svg);
        assert.equal(elements[2].textContent, uiLabel('vpn.inviteScan'));
        assert.ok(elements[3].textContent.includes('3'));
        assert.ok(!JSON.stringify(page).includes(link));
        printed.contentWindow.dispatchEvent(new Event('afterprint'));
        assert.equal(printed.isConnected, false);
        assert.equal(page.body.nodes.length, 0);
        hide.click();
        close();
        copy.click();
        print.click();
        assert.equal(prints, 1);
        assert.deepEqual(copied, [link]);
        assert.equal(panel.nodes.length, 0);
        assert.equal(timeout, null);
        process.stdout.write(qr.svg);
        """)
        self.assertEqual(ws.decode_qr(rendered), LINK)

    def test_delayed_display_and_suspended_timers_never_extend_the_invitation(self):
        self.run_js(r"""
        const issuedAt = 1700000000;
        let now = issuedAt * 1000 + 5000;
        Date.now = () => now;
        const show = expiresAt => window.pwbDeviceInvite(root, link, 1, {issuedAt, expiresAt});
        show(issuedAt + 30);
        assert.equal(timeout.delay, 25000);
        show(issuedAt + 120);
        assert.equal(timeout.delay, 55000);
        const [copy, print] = buttons(last());
        now += 55000;
        copy.click();
        print.click();
        assert.deepEqual(copied, []);
        assert.equal(prints, 0);
        assert.equal(last().nodes.length, 0);
        assert.equal(timeout, null);
        show(issuedAt + 120);
        assert.equal(last().nodes.length, 0);
        assert.equal(timeout, null);
        """)

    def test_expiry_replacement_detachment_and_tab_change_disable_old_controls(self):
        self.run_js(r"""
        let now = 1700000000000;
        Date.now = () => now;
        const show = () => window.pwbDeviceInvite(root, link, 1);
        const close = show(), first = last(), [copy] = buttons(first);
        show();
        close();
        copy.click();
        assert.deepEqual(copied, []);
        assert.equal(first.nodes.length, 0);
        assert.equal(timeout.delay, 60000);
        now += timeout.delay;
        timeout.fn();
        assert.equal(last().nodes.length, 0);
        show();
        document.dispatchEvent(new Event('pwb:tab'));
        assert.equal(last().isConnected, false);
        show();
        last().isConnected = false;
        observer();
        assert.equal(last().nodes.length, 0);
        show();
        window.dispatchEvent(new Event('pagehide'));
        assert.equal(last().nodes.length, 0);
        """)
