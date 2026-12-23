"""One-shot browser exchange with in-memory fetch, timer and navigation doubles."""
from html.parser import HTMLParser
import json
import shutil
import unittest

from proxy_workbench.vpn.sharing import reach_page as page
from proxy_workbench.base.branding import PROJECT_URL
from tests.support import web_support


class Markup(HTMLParser):
    def __init__(self):
        super().__init__()
        self.tags = []

    def handle_starttag(self, tag, attrs):
        self.tags.append((tag, dict(attrs)))


class ReachAssets(unittest.TestCase):
    def test_only_local_assets_one_button_and_no_persistence(self):
        markup = Markup()
        markup.feed(page.page().decode())
        self.assertEqual([(tag, attrs[attr]) for tag, attrs in markup.tags for attr in ('src', 'href')
                          if attr in attrs and tag != 'a'], [('script', '/check.js'), ('link', '/check.css')])
        # The only link leads to the project. It loads nothing until somebody clicks it.
        self.assertIn([attrs['href'] for tag, attrs in markup.tags if tag == 'a'], ([], [PROJECT_URL]))
        button, = [attrs for tag, attrs in markup.tags if tag == 'button']
        self.assertEqual(button['id'], 'check')
        self.assertIn('disabled', button)
        self.assertIn(('meta', {'name': 'referrer', 'content': 'no-referrer'}), markup.tags)
        self.assertIn(b"connect-src 'self'", page.page())
        self.assertFalse(any(tag in ('form', 'input', 'textarea', 'iframe') for tag, _ in markup.tags))
        for marker in ('localStorage', 'sessionStorage', 'navigator.clipboard', 'document.cookie',
                       'innerHTML', 'console.', 'sendBeacon', 'pushState', '/api/', '/sub/'):
            self.assertNotIn(marker, page.script().decode())
        self.assertNotIn(b'url(', page.stylesheet())


HARNESS = r"""
const assert = require('node:assert/strict');
const vm = require('node:vm');
const ticket = 'x_-' + 'A'.repeat(40);
const challenge = 'y-_' + 'B'.repeat(40);
const origin = 'https://127.0.0.1:8123';
function session(opts={}) {
  const calls = [], replaced = [], elements = {};
  let timeout, cancelCount=0;
  function element() {
    return {events:{}, addEventListener(name, fn) { this.events[name] = fn; }};
  }
  for (const id of ['check','status','language','intro','title','scope']) elements[id]=element();
  const window=element(), document=Object.assign(element(), {
    hidden:false, documentElement:{}, getElementById:name=>elements[name]
  });
  const location={hash:'#'+ticket, origin, protocol:'https:', pathname:'/check', search:'', ...opts.location};
  const context = {
    URL, AbortController, window, document, location,
    navigator:{language:opts.language||'en',userActivation:{isActive:true}},
    history:{replaceState(...args) { replaced.push(args); location.hash=''; }},
    setTimeout(fn,delay) { assert.ok(delay>0 && delay<=15000); timeout=fn; return 42; },
    clearTimeout(id) { assert.equal(id,42); cancelCount++; },
    async fetch(url, req) {
      const index=calls.length;
      calls.push({url:url.href,req});
      if (opts.hold && opts.hold===index+1) await opts.wait;
      if (opts.reject===index+1) throw Error(ticket+challenge);
      const result=index===0 ? {challenge} : {confirmed:true};
      const response=opts.responses?.[index]||{};
      return {status:200, redirected:false, url:url.href, async json(){return result;}, ...response};
    }
  };
  vm.runInNewContext(script,context);
  assert.deepEqual(replaced,[[null,'','/check']]);
  assert.equal(location.hash,'');
  document.events.DOMContentLoaded();
  assert.equal(calls.length,0);
  const click=(isTrusted=true)=>elements.check.events.click({isTrusted});
  const lang=value=>{elements.language.value=value;elements.language.events.change();};
  function verify(count) {
    assert.equal(calls.length,count);
    assert.deepEqual(replaced,[[null,'','/check']]);
    for (const [index,{url,req}] of calls.entries()) {
      assert.equal(url,origin+(index===0?'/check/begin':'/check/finish'));
      assert.equal(req.method,'POST');
      assert.equal(req.mode,'cors');
      assert.equal(req.credentials,'omit');
      assert.equal(req.cache,'no-store');
      assert.equal(req.referrerPolicy,'no-referrer');
      assert.equal(req.redirect,'error');
      assert.deepEqual(Object.entries(req.headers),[['Content-Type','application/json']]);
      assert.deepEqual(JSON.parse(req.body),index===0?{ticket}:{challenge});
      assert.equal(req.signal,calls[0].req.signal);
    }
    const visible=JSON.stringify([elements,document.title,replaced]);
    assert.ok(!visible.includes(ticket) && !visible.includes(challenge));
  }
  return {calls,verify,click,lang,window,document,context,e:elements,
          expire:()=>timeout(),cancelled:()=>cancelCount};
}
"""


@unittest.skipUnless(shutil.which('node'), 'node required for browser logic')
class ReachScript(unittest.TestCase):
    def check_js(self, checks):
        web_support.node_ok('const script=' + json.dumps(page.script().decode()) + ';\n' +
                            HARNESS + '\n(async()=>{\n' + checks + '\n})();')

    def test_trusted_click_exact_order_no_repetition_and_language(self):
        self.check_js(r"""
        const s=session({language:'ru-RU'});
        assert.equal(s.e.check.textContent,'Проверить связь');
        assert.equal(s.e.check.disabled,false);
        await s.click(false);
        s.context.navigator.userActivation.isActive=false;
        await s.click();
        s.context.navigator.userActivation.isActive=true;
        s.lang('en');
        assert.equal(s.e.check.textContent,'Check connection');
        s.verify(0);
        const first=s.click();
        assert.equal(s.e.check.disabled,true);
        await s.click();
        await first;
        await s.click();
        s.verify(2);
        assert.equal(s.cancelled(),1);
        assert.equal(s.e.status.textContent,'Two-way HTTPS access confirmed.');
        s.lang('ru');
        assert.equal(s.e.status.textContent,'Двусторонняя связь по HTTPS подтверждена.');
        s.verify(2);
        """)

    def test_invalid_location_or_ticket_never_contacts_service(self):
        self.check_js(r"""
        for (const location of [{hash:''},{hash:'#'+ticket+'x'},{hash:'#'+ticket.slice(1)},
            {hash:'#'+ticket.slice(1)+'+'},{hash:'#'+ticket.slice(1)+'\n'},
            {search:'?q=1'},{pathname:'/invite'},{protocol:'http:'}]) {
          const s=session({location});
          await s.click();
          assert.equal(s.e.check.disabled,true);
          s.verify(0);
        }
        """)

    def test_malformed_redirected_failed_or_additional_fields_stop_exchange(self):
        self.check_js(r"""
        const json=value=>({async json(){return value;}});
        for (const first of [{status:403},{redirected:true},{url:origin+'/other'},
            json({challenge:ticket+'!'}),json({challenge:123}),json(null),json({challenge,extra:true}),
            json({challenge:ticket.slice(1)+'\n'}),json({message:ticket})]) {
          const s=session({responses:[first]});
          await s.click();
          await s.click();
          s.verify(1);
          assert.match(s.e.status.textContent,/Could not confirm/);
        }
        for (const last of [{status:404},{redirected:true},json({confirmed:'true'}),
            json({confirmed:1}),json({confirmed:true,token:ticket}),json({confirmed:false})]) {
          const s=session({responses:[null,last]});
          await s.click();
          s.verify(2);
          assert.match(s.e.status.textContent,/Could not confirm/);
        }
        for (const reject of [1,2]) {
          const s=session({reject});
          await s.click();
          s.verify(reject);
          assert.match(s.e.status.textContent,/Could not confirm/);
        }
        """)

    def test_expiry_and_pagehide_abort_late_replies(self):
        self.check_js(r"""
        for (const hold of [1,2]) {
          for (const hide of [false,true]) {
            let release;
            const wait=new Promise(resolve=>{release=resolve;});
            const s=session({hold,wait});
            const pending=s.click();
            await new Promise(resolve=>setImmediate(resolve));
            if (hide) s.window.events.pagehide(); else s.expire();
            assert.ok(s.calls[0].req.signal.aborted);
            release();
            await pending;
            await s.click();
            s.verify(hold);
            assert.match(s.e.status.textContent,/Could not confirm/);
          }
        }
        const s=session();
        s.window.events.pagehide();
        await s.click();
        s.verify(0);
        """)
