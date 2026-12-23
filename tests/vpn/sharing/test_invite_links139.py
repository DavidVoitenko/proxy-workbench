"""Run the recipient's actual script with synthetic responses and a fake native URL handler."""
import json
import shutil
import unittest

from proxy_workbench.vpn.sharing import invite_page as page, server as vpn_subscription
from tests.support import web_support


DOM = r"""
const assert = require('node:assert/strict');
const vm = require('node:vm');
const {webcrypto, createHmac} = require('node:crypto');
const {ReadableStream} = require('node:stream/web');
const ticket = 'inv_' + 't'.repeat(43), token = 'pwg_' + 's'.repeat(43);
async function recipient(kind, override = {}) {
  const calls = [], handoffs = [], history = [], copied = [], elements = {};
  const time = {now: 10};
  function element(value) {
    return {value, hidden:false, disabled:false, textContent:'', events:{},
            addEventListener(name, fn) { this.events[name] = fn; },
            async click(trusted=true) { await this.events.click({isTrusted:trusted}); },
            change(value) { this.value = value; this.events.change(); }};
  }
  for (const id of ['language','platform','client','guide','status','format','steps',
                    'claim','actions','setup','copy','check','clear','open']) {
    elements[id] = element(id === 'client' ? 'auto' : '');
  }
  elements.actions.hidden = elements.open.hidden = true;
  const document = Object.assign(element(), {
    hidden:false, documentElement:{}, getElementById:id=>elements[id], querySelectorAll:()=>[]
  });
  const window = element();
  const origin = override.origin || 'https://127.0.0.1:8809';
  const address = origin + '/sub/' + token;
  const content = Buffer.from('{"sample":"profile"}\n');
  const profile = '"' + createHmac('sha256',token).update('pwb-subscription-etag-v1\0'+kind+'\0')
                    .update(content).digest('hex') + '"';
  const location = {
    protocol:'https:', origin, hostname:new URL(origin).hostname, port:new URL(origin).port,
    pathname:'/invite', hash:'#'+ticket, search:'',
    replace(uri) { if (override.block) throw Error('rejected'); handoffs.push(uri); }
  };
  const nav = {language:'en', userAgent:'android', userActivation:{isActive:true},
               clipboard:{async writeText(text) { copied.push(text); }}};
  const context = {
    document, window, location, navigator:nav, history:{replaceState(...args) { history.push(args); }},
    URL, AbortController, crypto:webcrypto, TextEncoder, setTimeout:()=>1, clearTimeout:()=>{}, Date:{now:()=>time.now},
    async fetch(path, opts) {
      assert.equal(opts.redirect,'error');
      assert.equal(opts.credentials,'omit');
      assert.equal(opts.mode,'same-origin');
      assert.equal(opts.cache,'no-store');
      if (path === '/invite/received') return {status:204};
      calls.push(opts.method);
      if (path === '/claim') {
        assert.equal(JSON.parse(opts.body).ticket,ticket);
        return {status:200, redirected:false, json:async()=>({kind, url:override.url || address, snapshot:{profile}})};
      }
      assert.equal(path,address);
      assert.equal(opts.referrerPolicy,'no-referrer');
      return {status:override.status || 200, redirected:!!override.redirected,
              url:override.finalURL || address, body:new ReadableStream({start(stream) {
                stream.enqueue(content.subarray(0, 3));
                stream.enqueue(content.subarray(3));
                stream.close();
              }}),
              headers:{get(name) {
                if (name==='Content-Length') return override.length || String(content.length);
                if (name==='ETag') return profile;
                if (name==='Content-Type') return override.mime || media[kind];
              }}};
    }
  };
  vm.runInNewContext(script,context);
  document.events.DOMContentLoaded();
  assert.deepEqual(history,[[null,'','/invite']]);
  assert.equal(calls.length,0);
  await elements.claim.click();
  function privatePage() {
    for (const value of [token,ticket,profile.slice(1,-1)]) {
      assert.ok(!JSON.stringify([elements, history, document.title]).includes(value));
    }
    assert.equal(copied.length,0);
    assert.deepEqual(history,[[null,'','/invite']]);
  }
  privatePage();
  assert.equal(handoffs.length,0);
  return {e:elements, nav, document, window, address, calls, handoffs, time, privatePage};
}
"""


@unittest.skipUnless(shutil.which('node'), 'node required for recipient JS')
class InviteLinks(unittest.TestCase):
    def run_js(self, checks):
        web_support.node_ok('const script=' + json.dumps(page.script().decode()) +
                            ';const media=' + json.dumps(vpn_subscription._TYPES) + ';\n' +
                            DOM + '\n(async()=>{\n' + checks + '\n})();')

    def test_exact_native_handoff_only_after_user_check_and_trusted_click(self):
        self.run_js(r"""
        for (const [kind,label,prefix,suffix] of [
          ['clash','Open in Clash','clash://install-config?url=',''],
          ['sing-box','Open in sing-box','sing-box://import-remote-profile?url=','#Proxy%20Workbench']
        ]) {
          const s = await recipient(kind);
          assert.deepEqual(s.calls,['POST']);
          assert.equal(s.e.open.textContent,label);
          assert.equal(s.e.open.disabled,true);
          await s.e.open.click();
          await s.e.check.click();
          assert.deepEqual(s.calls,['POST','GET']);
          assert.equal(s.e.open.disabled,false);
          s.e.language.change('ru');
          assert.equal(s.e.open.textContent,'Открыть в '+label.slice(8));
          await s.e.open.click(false);
          s.nav.userActivation.isActive=false;
          await s.e.open.click();
          s.nav.userActivation.isActive=true;
          s.e.client.change(kind==='clash' ? 'sing-box' : 'clash');
          assert.equal(s.e.open.hidden,true);
          await s.e.open.click();
          s.e.client.change(kind);
          assert.equal(s.handoffs.length,0);
          await s.e.open.click();
          assert.deepEqual(s.handoffs,[prefix+encodeURIComponent(s.address)+suffix]);
          assert.deepEqual(s.calls,['POST','GET']);
          s.privatePage();
          s.window.events.pagehide();
          await s.e.open.click();
          assert.equal(s.handoffs.length,1);
        }
        """)

    def test_failed_checks_invalid_origins_and_manual_only_formats(self):
        self.run_js(r"""
        for (const bad of [{mime:'application/json'}, {status:404}, {redirected:true},
                           {finalURL:'https://127.0.0.1:8810/'}, {length:'0'}]) {
          const s = await recipient('clash',bad);
          await s.e.check.click();
          await s.e.open.click();
          assert.equal(s.handoffs.length,0);
          assert.equal(s.e.open.disabled,true);
          s.privatePage();
        }
        for (const kind of ['links','base64']) {
          const s = await recipient(kind);
          await s.e.check.click();
          await s.e.open.click();
          assert.equal(s.e.open.hidden,true);
          assert.equal(s.handoffs.length,0);
        }
        for (const bad of [{url:'https://127.0.0.1:8080/sub/'+token},
                           {url:'https://127.0.0.1:8809/sub/'+token+'?x'},
                           {url:'https://127.0.0.1:8809/sub/'+token+'#x'},
                           {origin:'https://unrelated.invalid'}]) {
          const s = await recipient('sing-box',bad);
          await s.e.check.click();
          await s.e.open.click();
          assert.equal(s.e.actions.hidden,true);
          assert.equal(s.handoffs.length,0);
          assert.ok(!s.calls.includes('GET'));
        }
        """)

    def test_client_platform_expiry_clear_and_blocked_handoff(self):
        self.run_js(r"""
        const s = await recipient('clash');
        await s.e.check.click();
        s.e.platform.change('ios');
        await s.e.open.click();
        assert.equal(s.handoffs.length,0);
        const box = await recipient('sing-box');
        box.e.platform.change('ios');
        await box.e.check.click();
        box.time.now += 60000;
        await box.e.open.click();
        assert.equal(box.handoffs.length,0);
        assert.equal(box.e.actions.hidden,true);
        const denied = await recipient('sing-box',{block:true});
        await denied.e.check.click();
        await denied.e.open.click();
        assert.ok(denied.e.status.textContent.includes('Could not open'));
        await denied.e.clear.click();
        await denied.e.open.click();
        denied.privatePage();
        """)
