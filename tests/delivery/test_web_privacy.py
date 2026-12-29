# SPDX-License-Identifier: GPL-3.0-only
"""Exercise the actual page handlers and Worker on local fixtures."""
from pathlib import Path
import unittest

from proxy_workbench.workspace.yaml import loads_own_texts
from tests.support import web_support as web

ROOT = Path(__file__).resolve().parents[2]
DOCS = ROOT / 'docs'
IPHONE = (DOCS / 'iphone.js').read_text(encoding='utf-8')
MY = (DOCS / 'my.js').read_text(encoding='utf-8')
CHECK = (DOCS / 'vpn-check.js').read_text(encoding='utf-8')
WORKER = (ROOT / 'packaging/telegram-bot/worker.js').read_text(encoding='utf-8')
ASSERT = "const assert = require('node:assert/strict');\n"
END = "\n})().then(() => console.log('done')).catch(e => { console.error(e); process.exitCode = 1; });"
PAGE = ASSERT + r"""
const window = new EventTarget();
function element() {
  return {dataset:{}, classList:{add(){},remove(){},toggle(){},contains(){return false;}},
    addEventListener(event, fn) { this[event] = fn; },
    setAttribute(k,v) {this[k]=v}, getAttribute(k) {return this[k]}, removeAttribute(k) {delete this[k]},
    replaceChildren(){}, querySelector(){return element()}, hidden:true, textContent:'{}'};
}
const nodes = {};
const find = id => nodes[id] ??= element();
const document = {...element(), documentElement:{lang:'en'}, getElementById:find, querySelectorAll:() => [],
  querySelector:key => key === '.iphone-stage' ? null : find(key)};
const Option = class {};
const history = {replaceState(){}};
const navigator = {language:'en'};
const matchMedia = () => ({matches:false});
"""


class Pages(unittest.TestCase):
    def run_js(self, prelude, source, check):
        self.assertEqual(web.node_ok(PAGE + prelude + source + '\n(async () => {\n' + check + END).strip(), 'done')

    def test_storage_and_mirror_choices_explain_what_is_retained_and_verified(self):
        home = (DOCS / '_layouts/my.html').read_text(encoding='utf-8')
        note = home.split('id="save"', 1)[1].split('id="saved"', 1)[0]
        texts = loads_own_texts((DOCS / '_data/my.yml').read_bytes())
        for key in ('offline_note', 'offline_thanks_note'):
            self.assertIn('{{ p.%s }}' % key, note)
            self.assertEqual([code for code, words in texts.items() if not words.get(key)], [], key)
        self.assertEqual(len(texts), 24)
        self.assertIn('после удаления копии', texts['ru']['offline_thanks_note'].lower())
        self.assertIn('after you remove the copy', texts['en']['offline_thanks_note'].lower())
        iphone = (DOCS / '_layouts/iphone.html').read_text(encoding='utf-8')
        note = iphone.split('id="ip-mirror"', 1)[1].split('</label>', 1)[0]
        self.assertIn('{{ p.mirror_note }}', note)
        texts = loads_own_texts((DOCS / '_data/iphone.yml').read_bytes())
        self.assertEqual([code for code, words in texts.items() if not words.get('mirror_note')], [])
        self.assertEqual(len(texts), 24)
        self.assertIn('не проверяет подпись', texts['ru']['mirror_note'])
        self.assertIn('does not verify the signature', texts['en']['mirror_note'])

    def test_summary_bounds(self):
        helpers = web.js_slice('// -- iphone-miniapp helpers start --', '// -- iphone-miniapp helpers end --', IPHONE)
        web.node_ok(ASSERT + helpers + r"""
const doc = {published:3, checked_at:'2025-01-01T00:00:00Z', countries:{DE:2, NL:4, XX:1, ZZ:1}};
assert.deepEqual(parseFreshJson(JSON.stringify(doc)).countries, {DE:2});
assert.equal(parseFreshJson(JSON.stringify({...doc,published:Number.MAX_SAFE_INTEGER})), null);
""")

    def test_handoff_cannot_navigate_off_site_or_change_the_subscription_source(self):
        self.run_js("""
const location = new URL('https://site.test//other.test/iphone.html?step=open&from=mirror');
find('ip-handoff-back').href='/iphone.html';
const fetch = () => assert.fail();
""", IPHONE, """
assert.equal(new URL(find('ip-handoff-back').href,location).origin,location.origin);
const target = () => new URL(find('ip-handoff-open').href).searchParams.get('url');
const original = target();
assert.equal(new URL(original).host, 'raw.githubusercontent.com');
find('ip-mirror').checked = true;
find('ip-mirror').change();
assert.equal(new URL(target()).host, 'cdn.jsdelivr.net');
find('ip-mirror').checked = false;
find('ip-mirror').change();
assert.equal(target(),original);
""")

    def test_list_failure_and_navigation_never_silently_switch_to_a_mirror(self):
        self.run_js("""
const location = new URL('https://site.test/iphone.html');
const calls = [];
const fetch = async url => { calls.push(url); throw Error('offline'); };
""", IPHONE, """
const original = find('ip-add').href;
await find('ip-load').click();
assert.equal(calls.length, 1);
assert.equal(find('ip-add').href, original);
assert.equal(find('ip-mirror-box').hidden, false);
find('ip-mirror').checked = true;
find('ip-mirror').change();
await find('ip-load').click();
assert.equal(calls.length, 2);
assert.equal(new URL(calls[1]).hostname,'cdn.jsdelivr.net');
find('ip-mirror').checked = false;
find('ip-mirror').change();
assert.equal(find('ip-add').href, original);
""")

    def test_frame_does_not_disclose_a_choice_to_an_arbitrary_parent(self):
        helpers = web.js_slice('// -- iphone-miniapp helpers start --', '// -- iphone-miniapp helpers end --', IPHONE)
        web.node_ok(ASSERT + helpers + """
const sent = [];
const frame = {parent:{postMessage(msg, origin){sent.push(origin)}}, document:{referrer:'https://other.test/'}};
const url = 'https://proxyworkbench.com/iphone.html?country=DE';
postTelegramEvent('web_app_open_link',{url},frame);
assert.deepEqual(sent, []);
frame.document.referrer = 'https://web.telegram.org/a/';
postTelegramEvent('web_app_open_link',{url},frame);
assert.deepEqual(sent, ['https://web.telegram.org']);
""")

    def test_handoff_shows_the_country_and_uses_only_the_project_sources(self):
        self.run_js("""
const location = new URL('https://site.test/iphone.html?step=open&country=DE&from=mirror');
find('main.iphone-page').dataset={rawBase:'https://other.test/',cdnBase:'https://other.test/'};
find('iphone-i18n').textContent='{"handoff_open":"Add to {app}"}';
const fetch = () => assert.fail();
""", IPHONE, """
const link = find('ip-handoff-open'), mirror = find('ip-mirror');
for (const enabled of [false,true,false]) {
  mirror.checked = enabled;
  mirror.change();
  const url = new URL(new URL(link.href).searchParams.get('url'));
  assert.equal(url.host,enabled ? 'cdn.jsdelivr.net' : 'raw.githubusercontent.com');
  assert.ok(url.pathname.endsWith('/servers/DE.json'));
  assert.ok(link.textContent.includes('Germany'));
}
""")

    def test_return_from_mirror_restores_primary_country_availability(self):
        self.run_js("""
const location = new URL('https://site.test/iphone.html?country=DE&from=mirror');
const calls = [];
const fetch = async url => {
  const mirror = new URL(url).hostname === 'cdn.jsdelivr.net';
  calls.push(mirror);
  return Response.json({published:3, checked_at:'2025-01-01T00:00:00Z', countries:{DE:3},
    iphone_profiles:{sing_box:3, countries:mirror ? ['DE'] : []}});
};
""", IPHONE, r"""
await find('ip-load').click();
assert.equal(find('ip-add').href,undefined);
const mirror = find('ip-mirror');
mirror.checked = true;
mirror.change();
await find('ip-load').click();
assert.match(find('ip-address').textContent,/^https:\/\/cdn\.jsdelivr\.net\/.*\/DE\.json$/);
mirror.checked = false;
mirror.change();
assert.equal(find('ip-add').href,undefined);
assert.equal(find('ip-handoff-open').href,undefined);
assert.equal(find('ip-copy').disabled,true);
assert.equal(find('ip-country').disabled,false);
assert.deepEqual(calls,[false,true]);
""")

    def test_country_with_only_a_clash_profile_never_offers_a_sing_box_import(self):
        self.run_js("""
const location = new URL('https://site.test/iphone.html?country=DE');
const copied=[];
navigator.clipboard = {writeText:async text=>copied.push(text)};
const apps = ['sing-box','clash-mi'].map(app=>({...element(),dataset:{app}}));
document.querySelectorAll = () => apps;
const fetch = async () => Response.json({published:3, checked_at:'2025-01-01T00:00:00Z',
  countries:{DE:2, PT:1},iphone_profiles:{sing_box:1,clash:3,countries:['DE','PT'],
    by_format:{json:['PT'],yaml:['DE','PT']}}});
""", IPHONE, """
await find('ip-load').click();
assert.equal(find('ip-add').href,undefined);
assert.equal(find('ip-copy').disabled,true);
await find('ip-copy').click();
assert.deepEqual(copied,[]);
apps[1].click();
assert.ok(find('ip-address').textContent.endsWith('/DE.yaml'));
await find('ip-copy').click();
assert.deepEqual(copied,[find('ip-address').textContent]);
assert.ok(find('ip-add').href.startsWith('clashmi://'));
apps[0].click();
assert.equal(find('ip-add').href,undefined);
find('ip-country').value='PT';
find('ip-country').change();
assert.ok(find('ip-address').textContent.endsWith('/PT.json'));
""")
        mine = web.js_slice('const isRegion =', 'async function readText', MY)
        web.node_ok(ASSERT + mine + """
const doc={published:3,checked_at:'2025-01-01T00:00:00Z',countries:{DE:2,PT:1,NL:1},
  iphone_profiles:{sing_box:1,countries:['DE','PT'],by_format:{json:['PT','NL'],yaml:['DE','PT']}}};
assert.deepEqual(summary(doc).countries,{PT:1});
assert.deepEqual(summary(summary(doc)).countries,{PT:1});
""")

    def test_summary_cannot_swap_a_profile_for_a_plain_list(self):
        self.run_js("""
const location = new URL('https://site.test/iphone.html');
let profiles;
const fetch = async () => Response.json({published:3, checked_at:'2025-01-01T00:00:00Z',
  countries:{DE:3}, iphone_profiles:profiles});
""", IPHONE, """
const original=find('ip-add').href;
for (profiles of [undefined, {}, {sing_box:0,clash:2,countries:['DE']}]) {
  await find('ip-load').click();
  assert.equal(find('ip-add').href,original);
  assert.ok(find('ip-address').textContent.endsWith('/iphone.json'));
  assert.ok(find('ip-raw-address').textContent.endsWith('/fresh.txt'));
}
profiles = {sing_box:1,clash:2,countries:[]};
find('ip-country').value='DE';
find('ip-country').change();
await find('ip-load').click();
assert.equal(find('ip-add').href,undefined);
assert.equal(find('ip-handoff-open').href,undefined);
assert.ok(find('ip-copy').disabled);
""")

    def test_comparison_does_not_write_storage_without_opt_in(self):
        self.run_js("""
const location = new URL('https://site.test/my.html');
document.getElementById = id => id === 'ip-check' ? null : find(id);
const localStorage = {getItem:()=>null,setItem(){writes++},removeItem(){writes++}};
let writes = 0;
find('country').value='ALL';
find('main').dataset.base='https://site.test/';
find('my-text').textContent='{"last":"{when}"}';
const fetch = async () => new Response('ip=203.0.113.1\\nloc=PT');
""", MY, """
await find('check').click();
find('different').click();
assert.equal(writes,0);
assert.equal(find('thanks').hidden,false);
find('dismiss').click();
find('different').click();
assert.equal(find('thanks').hidden,true);
""")

    def test_damaged_saved_copy_cannot_enable_storage_or_change_the_subscription(self):
        self.run_js("""
const location = new URL('https://site.test/my.html');
document.getElementById = id => id === 'ip-check' ? null : find(id);
let writes = 0;
const localStorage = {getItem:k=>k === 'pw.my.offline.en' ? 'null' : null, setItem(){writes++}};
window.caches = {};
navigator.serviceWorker = {getRegistration:async()=>({
  scope:location.href,active:{scriptURL:'https://site.test/my-sw.js'}
})};
find('country').value='ALL';
find('my-text').textContent='{"last":"{when}","save_error":"failed","saved":"saved"}';
find('main').dataset.base='https://other.test/';
const fetch = async () => new Response('ip=203.0.113.1\\nloc=PT');
""", MY, """
await new Promise(setImmediate);
await find('check').click();
assert.equal(writes,0);
assert.equal(find('saved').textContent,'failed');
assert.equal(new URL(find('address').textContent).hostname,'raw.githubusercontent.com');
""")

    def test_disabling_shortcut_elsewhere_restores_the_setup_button(self):
        self.run_js("""
const location = new URL('https://site.test/my.html');
document.getElementById = id => id === 'ip-check' ? null : find(id);
const prefs = new Map([['pw.my.shortcut','1']]);
const localStorage = {getItem:key=>prefs.get(key) ?? null};
find('country').value='ALL';
find('main').dataset.base='https://site.test/';
find('power').dataset.run='shortcuts://run-shortcut?name=Proxy%20Workbench';
const fetch = () => assert.fail();
""", MY, """
const power = find('power'), shortcut = find('use-shortcut');
assert.equal(power.href, power.dataset.run);
prefs.clear();
window.dispatchEvent(Object.assign(new Event('storage'), {key:'pw.my.shortcut',newValue:null}));
assert.equal(shortcut.checked,false);
assert.equal(power.href,'#setup');
assert.equal(find('pending').hidden,true);
power.click();
assert.equal(find('setup').open,true);
""")

    def test_check_rejects_conflicting_addresses_and_countries(self):
        helpers = web.js_slice('// -- helpers start --', '// -- helpers end --', CHECK)
        web.node_ok(ASSERT + helpers + r"""
for (const extra of ['ip=203.0.113.2','loc=NL','ip=','loc=']) {
  assert.equal(parseTrace(extra+'\nip=203.0.113.1\nloc=DE'),null);
}
""")

    def test_mapped_ipv4_is_the_same_address_on_the_home_screen(self):
        mine = web.js_slice('const isRegion =', 'function summary', MY)
        web.node_ok(ASSERT + mine + r"""
const trace = ip => parseTrace('ip=' + ip + '\nloc=PT');
for (const mapped of ['::ffff:203.0.113.1', '0:0:0:0:0:ffff:cb00:7101']) {
  assert.deepEqual(trace(mapped), trace('203.0.113.1'));
}
assert.notDeepEqual(trace('::ffff:203.0.113.2'), trace('203.0.113.1'));
""")

    def test_embedded_local_addresses_cannot_pass_either_vpn_check(self):
        for source in (web.js_slice('const isRegion =', 'function summary', MY),
                       web.js_slice('// -- helpers start --', '// -- helpers end --', CHECK)):
            web.node_ok(ASSERT + source + r"""
const trace = ip => parseTrace('ip=' + ip + '\nloc=PT');
for (const ip of ['::127.0.0.1','::a00:1','fec0::a','64:ff9b:1::1','64:ff9b::a00:1','64:ff9b::808',
                  '64:ff9b::192.168.10.1','2002:7f00:1::1','2002:c0a8:101::','2002::1']) {
  assert.equal(trace(ip), null, ip);
}
for (const ip of ['64:ff9b::808:808','2002:808:808::1','2606:4700:4700::1111']) assert.ok(trace(ip));
""")

    def test_invalid_utf8_cannot_produce_a_successful_vpn_check(self):
        self.run_js(r"""
const fetch = async () => new Response(new Uint8Array([
  ...new TextEncoder().encode('ip=203.0.113.1\nloc=PT\nother='), 255
]));
""", CHECK, """
await find('#vc-start').click();
assert.ok(find('#vc-results').hidden);
""")

    def test_partial_http_replies_cannot_claim_a_country_or_supply_links(self):
        prelude = r"""
const location = new URL('https://site.test/iphone.html');
find('tg-json').href='https://feed.test/telegram.json';
const localStorage = {getItem:()=>null};
document.getElementById = id => id === 'ip-check' ? null : find(id);
find('country').value='ALL';
find('main').dataset.base='https://site.test/';
find('my-text').textContent='{"last":"{when}"}';
const fetch = async url => new Response(url.endsWith('/trace') ? 'ip=203.0.113.8\nloc=PT\n' :
  JSON.stringify({schema:1,published:1,checked_at:'2025-01-01T00:00:00Z',countries:{PT:1},
    proxies:[{kind:'socks5',server:'45.1.1.1',port:80,first_ms:10,second_ms:12,latency_ms:12}]}),
  {status:206});
"""
        for source, check in [
            (CHECK, "await find('#vc-start').click(); assert.ok(find('#vc-results').hidden);"),
            (MY, "await find('check').click(); assert.ok(find('compare').hidden);"),
            (IPHONE, "await find('ip-load').click(); assert.equal(find('ip-mirror-box').hidden,false);"),
            ((DOCS / 'pages/telegram-proxy.js').read_text(),
             "await new Promise(setImmediate); assert.equal(find('tg-open').href,undefined);"),
        ]:
            with self.subTest(check=check):
                self.run_js(prelude, source, check)

    def test_failed_unregistration_never_restores_or_rewrites_the_snapshot(self):
        self.run_js("""
const location = new URL('https://site.test/my.html');
document.getElementById = id => id === 'ip-check' ? null : find(id);
const writes = [], removed = [];
const localStorage = {getItem:()=>null,setItem:key=>writes.push(key), removeItem:key=>removed.push(key)};
const caches = window.caches = {keys:async()=>['pw-my-en-2','pw-my-ru-2'],delete:async key=>removed.push(key)};
const reg = {scope:location.href,active:{scriptURL:'https://site.test/my-sw.js'},
  unregister:async()=>{throw Error('denied')}};
navigator.serviceWorker = {getRegistration:async()=>reg};
find('country').value='ALL';
find('main').dataset.base='https://site.test/';
find('my-text').textContent='{"last":"{when}","save_error":"failed"}';
const fetch = async () => new Response('ip=203.0.113.1\\nloc=PT');
""", MY, """
await new Promise(setImmediate);
const save = find('save');
assert.equal(save.checked, true);
save.checked = false;
await save.change();
await find('check').click();
assert.equal(find('saved').textContent,'failed');
assert.deepEqual(removed,['pw.my.offline.en','pw-my-en-2']);
assert.deepEqual(writes,[]);
""")

    def test_worker_does_not_activate_a_partial_or_redirected_offline_copy(self):
        self.run_js("""
const handlers = {}, scope = 'https://site.test/my.html';
let activated = 0, change = {};
const self = {registration:{scope}, addEventListener:(name,cb)=>handlers[name]=cb, skipWaiting(){activated++}};
const cache = {async addAll(requests) {
  assert.ok(requests.every(r=>r.credentials==='omit' && r.redirect==='error' && r.referrerPolicy==='no-referrer'));
}, async match(url) {
  return {url,status:200,type:'basic',redirected:false,...(url.endsWith('my.js') ? change : {})};
}};
const caches = {open:async()=>cache, delete:async()=>true};
""", (DOCS / 'my-sw.js').read_text(), """
function install() {
  let pending;
  handlers.install({waitUntil:p=>pending=p});
  return pending;
}
for (change of [{status:204},{url:'https://other.test/my.js'},{redirected:true},{type:'opaque'}]) {
  await assert.rejects(install());
}
assert.equal(activated,0);
change={};
await install();
assert.equal(activated,1);
""")

    def test_offline_shell_only_uses_cached_responses_from_the_exact_url(self):
        source = (DOCS / 'my-sw.js').read_text()
        self.run_js("""
const handlers = {}, scope = 'https://site.test/my.html';
const self = {registration:{scope}, addEventListener:(name,cb)=>handlers[name]=cb};
let cached;
const caches = {match:async()=>cached};
const fetch = async()=> 'network';
""", source, """
function load(){
  let promise;
  handlers.fetch({request:{url:scope,method:'GET',mode:'navigate'}, respondWith:p=>promise=p});
  return promise;
}
cached = {ok:true,status:200,url:scope,redirected:false,type:'basic'};
assert.equal(await load(), cached);
for (const change of [{url:''},{url:'https://other.test/my.html'},{redirected:true},{status:206}]) {
  cached = {ok:true,status:200,url:scope,redirected:false,type:'basic',...change};
  assert.equal(await load(), 'network');
}
""")

    def test_inflight_check_cannot_recreate_storage_before_the_other_tabs_event(self):
        self.run_js("""
const location = new URL('https://site.test/my.html');
document.getElementById = id => id === 'ip-check' ? null : find(id);
const stored = new Map([['pw.my.offline.en','{}']]);
const localStorage = {getItem:k=>stored.get(k) ?? null, setItem:(k,v)=>stored.set(k,v)};
window.caches = {};
navigator.serviceWorker = {getRegistration:async()=>({
  scope:location.href,active:{scriptURL:'https://site.test/my-sw.js'}
})};
find('country').value='ALL';
find('main').dataset.base='https://site.test/';
find('my-text').textContent='{"last":"{when}"}';
let finish;
const fetch = () => new Promise(resolve=>{finish=resolve;});
""", MY, r"""
await new Promise(setImmediate);
assert.ok(find('save').checked);
const done = find('check').click();
stored.clear();
finish(new Response('ip=203.0.113.1\nloc=PT'));
await done;
find('different').click();
assert.equal(stored.size,0);
assert.equal(find('save').checked,false);
""")

    def test_unavailable_offline_storage_does_not_break_online_navigation(self):
        self.run_js("""
const handlers = {}, scope = 'https://site.test/my.html';
const self = {registration:{scope}, addEventListener:(name,cb)=>handlers[name]=cb};
const caches = {match:async()=>{throw Error('cache unavailable')}};
const fetch = async request => request.url;
""", (DOCS / 'my-sw.js').read_text(), """
let answer;
handlers.fetch({request:{url:scope,method:'GET',mode:'navigate'}, respondWith:p=>answer=p});
assert.equal(await answer,scope);
""")

    def test_turning_off_while_another_tab_installs_cannot_restore_the_copy(self):
        self.run_js("""
const location = new URL('https://site.test/my.html');
document.getElementById = id => id === 'ip-check' ? null : find(id);
let writes = 0, unregistered = 0;
const localStorage = {getItem:()=>null,setItem(){writes++},removeItem(){}};
const caches = window.caches = {keys:async()=>[], delete:async()=>true};
const worker = new EventTarget();
worker.scriptURL = 'https://site.test/my-sw.js';
worker.state = 'installing';
const reg = {scope:location.href,installing:worker,unregister:async()=>{unregistered++;return true}};
navigator.serviceWorker = {getRegistration:async()=>reg,register:async()=>reg};
find('country').value='ALL';
find('main').dataset.base='https://site.test/';
""", MY, """
await new Promise(setImmediate);
const save = find('save');
save.checked = true;
const done = save.change();
await new Promise(setImmediate);
window.dispatchEvent(Object.assign(new Event('storage'), {key:'pw.my.offline.en',newValue:null}));
worker.state = 'activated';
reg.active = worker;
worker.dispatchEvent(new Event('statechange'));
await done;
assert.equal(unregistered, 1);
assert.equal(writes, 0);
assert.equal(save.checked,false);
""")

    def test_install_failure_does_not_leave_cached_files_or_a_pending_registration(self):
        self.run_js("""
const location = new URL('https://site.test/my.html');
document.getElementById = id => id === 'ip-check' ? null : find(id);
const localStorage = {getItem:()=>null,setItem(){assert.fail()},removeItem(){}};
const removed = [];
const caches = window.caches = {keys:async()=>['pw-my-en-4','pw-my-ru-4'],delete:async k=>removed.push(k)};
const worker = new EventTarget();
worker.scriptURL = 'https://site.test/my-sw.js';
worker.state = 'redundant';
const reg = {scope:location.href,installing:worker,unregister:async()=>{removed.push('worker');return true}};
navigator.serviceWorker = {getRegistration:async()=>undefined,register:async()=>reg};
find('country').value='ALL';
find('main').dataset.base='https://site.test/';
find('my-text').textContent='{"save_error":"failed"}';
""", MY, """
await new Promise(setImmediate);
const save = find('save');
save.checked = true;
await save.change();
assert.deepEqual(removed, ['worker','pw-my-en-4']);
assert.equal(save.checked,false);
assert.equal(find('saved').textContent,'failed');
""")

    def test_when_browser_denies_snapshot_storage_installation_is_undone(self):
        self.run_js("""
const location = new URL('https://site.test/my.html');
document.getElementById = id => id === 'ip-check' ? null : find(id);
const localStorage = {getItem:()=>null,setItem(){throw new Error('quota')}};
let removed = false;
const caches = window.caches = {keys:async()=>[],delete:async()=>true};
const worker = new EventTarget();
worker.scriptURL = 'https://site.test/my-sw.js';
worker.state = 'activated';
const reg = {scope:location.href,active:worker,unregister:async()=>{removed=true;return true}};
navigator.serviceWorker = {getRegistration:async()=>undefined,register:async()=>reg};
find('country').value='ALL';
find('main').dataset.base='https://site.test/';
find('my-text').textContent='{"save_error":"failed","saved":"saved"}';
""", MY, """
await new Promise(setImmediate);
const save = find('save');
save.checked = true;
await save.change();
assert.ok(removed);
assert.equal(save.checked,false);
assert.equal(find('saved').textContent,'failed');
assert.equal(find('storage-error').hidden,false);
""")

    def test_oversized_download_does_not_wait_for_stream_cancellation(self):
        prelude = """
const location = new URL('https://site.test/iphone.html');
document.getElementById = id => id === 'ip-check' ? null : find(id);
find('country').value='ALL';
find('main').dataset.base='https://site.test/';
const localStorage = {getItem:()=>null};
find('tg-json').href='https://feed.test/telegram.json';
let cancelled = false;
const fetch = async () => new Response(new ReadableStream({
  start(c){c.enqueue(new Uint8Array(262145));},
  cancel(){cancelled=true; return new Promise(()=>{});}
}));
"""
        for page, action, error in [(MY, 'find("refresh").click()', 'list-error'),
                                    (IPHONE, 'find("ip-load").click()', 'ip-mirror-box'),
                                    ((DOCS / 'pages/telegram-proxy.js').read_text(), '', 'tg-failed')]:
            with self.subTest(control=error):
                self.run_js(prelude, page, action + f"""
await new Promise(setImmediate);
assert.equal(cancelled,true);
assert.equal(find('{error}').hidden,false);
""")

    def test_leaving_telegram_picker_cancels_pending_list_request(self):
        source = (DOCS / 'pages/telegram-proxy.js').read_text()
        self.run_js("""
let signal;
find('tg-json').href='https://feed.test/telegram.json';
const fetch = async (url, opts) => {
  signal = opts.signal;
  return new Promise((resolve,reject) => signal.addEventListener('abort',()=>reject(Error('gone'))));
};
""", source, """
window.dispatchEvent(new Event('pagehide'));
assert.ok(signal.aborted);
await new Promise(setImmediate);
assert.equal(find('tg-open').href,undefined);
assert.equal(find('tg-failed').hidden,false);
""")

    def test_pagehide_closes_the_probe_and_cancels_the_download(self):
        self.run_js("""
let closed=false, signal, opts;
window.RTCPeerConnection=class {
  createDataChannel(){}
  createOffer(){return new Promise(()=>{});}
  close(){closed=true;}
};
const fetch = async (url,options) => {
  opts=options;
  signal=opts.signal;
  return new Promise((resolve,reject) => signal.addEventListener('abort',()=>reject(Error('gone'))));
};
""", CHECK, """
assert.equal(signal,undefined);
const done = find('#vc-start').click();
window.dispatchEvent(new Event('pagehide'));
assert.equal(signal.aborted,true);
assert.equal(closed,true);
assert.equal(opts.referrerPolicy,'no-referrer');
await done;
""")

    def test_rechecking_clears_previously_revealed_site_and_webrtc_addresses(self):
        self.run_js("""
window.RTCPeerConnection=class {
  createDataChannel(){}
  async createOffer(){}
  setLocalDescription(){
    this.onicecandidate({candidate:{address:'203.0.113.2'}});
    this.onicecandidate({candidate:null});
  }
  close(){}
};
const fetch=async () => new Response('ip=203.0.113.1\\nloc=DE');
""", CHECK, """
await find('#vc-start').click();
find('#vc-ip-toggle').click();
find('#vc-rtc-toggle').click();
assert.equal(find('#vc-ip').textContent,'203.0.113.1');
assert.equal(find('#vc-rtc-ip').textContent,'203.0.113.2');
const next=find('#vc-start').click();
assert.ok(!find('#vc-ip').textContent.includes('203.0.113.1'));
assert.ok(!find('#vc-rtc-ip').textContent.includes('203.0.113.2'));
await next;
""")

    def test_vpn_check_never_accepts_a_private_address_as_a_public_result(self):
        helpers = web.js_slice('// -- helpers start --', '// -- helpers end --', CHECK)
        mine = web.js_slice('const isRegion =', 'function summary', MY)
        for source in (helpers, mine):
            with self.subTest(page='check' if source == helpers else 'my'):
                web.node_ok(ASSERT + source + r"""
for (const ip of ['127.0.0.1','10.0.0.1','192.168.1.1','100.64.1.1','198.18.0.1','0.0.0.0',
                  '::1','::','fc00::1','fe80::1','::ffff:127.0.0.1','::ffff:7f00:1']) {
  assert.equal(parseTrace('ip='+ip+'\nloc=PT'),null);
}
assert.ok(parseTrace('ip=203.0.113.12\nloc=PT'));
assert.ok(parseTrace('ip=2001:db8::1\nloc=PT'));
""")


class Bot(unittest.TestCase):
    def worker(self, check):
        prelude = ASSERT + """
const fake = {WORKER_URL:'https://worker.test',WEBHOOK_SECRET:'a'.repeat(32),BOT_TOKEN:'12345:'+'x'.repeat(20)};
const calls = [];
const fetch = async (url, opts) => {
  assert.equal(opts.redirect,'error');
  calls.push(new URL(url).hostname);
  return Response.json({ok:true});
};
function request(id, origin=fake.WORKER_URL, secret=fake.WEBHOOK_SECRET) {
  return new Request(origin+'/telegram', {method:'POST',
    headers:{'content-type':'application/json','X-Telegram-Bot-Api-Secret-Token':secret},
    body:JSON.stringify({update_id:id,message:{text:'/help',chat:{id:3,type:'private'},from:{id:3,is_bot:false}}})});
}
"""
        js = WORKER.replace('export default {', 'const worker = {', 1)
        self.assertEqual(web.node_ok(prelude + js + '\n(async () => {\n' + check + END).strip(), 'done')

    def test_webhook_is_bound_to_the_configured_https_origin(self):
        self.worker("""
assert.equal((await worker.fetch(request(1,fake.WORKER_URL,'bad'),fake)).status,403);
for (const origin of ['http://worker.test','https://other.test']) {
  assert.equal((await worker.fetch(request(2,origin),fake)).status,404);
}
assert.equal(calls.length,0);
assert.equal((await worker.fetch(request(2),fake)).status,200);
assert.deepEqual(calls,['api.telegram.org']);
""")

    def test_concurrent_webhooks_are_bounded_before_allocating_request_buffers(self):
        self.worker("""
const input = request(1);
let reads = 0, release;
const pending = new Promise(resolve=>{release=resolve});
const read = readJson;
readJson = async (...args) => {
  if (args[0] instanceof Request) { reads++; await pending; }
  return read(...args);
};
const jobs = Array.from({length:65},(_,i)=>worker.fetch(request(i+1),fake));
const during = reads;
release();
const results = await Promise.all(jobs);
assert.equal(during,64);
assert.equal(results.at(-1).status,503);
assert.equal(calls.length,LIMIT);
assert.equal((await worker.fetch(input,fake)).status,200);
assert.equal(reads,65);
""")

    def test_throttled_updates_do_not_displace_accepted_updates(self):
        self.worker("""
await Promise.all([worker.fetch(request(1),fake),worker.fetch(request(1),fake)]);
assert.equal(calls.length,1);
for (let i=2;i<=LIMIT+1;i++) await worker.fetch(request(i),fake);
assert.equal(calls.length,LIMIT);
assert.equal(seen.size,LIMIT);
assert.ok(seen.has(1));
""")

    def test_limit_covers_a_full_minute_even_across_a_window_boundary(self):
        self.worker("""
let now = 100000;
Date.now = () => now;
await worker.fetch(request(1),fake);
now += 59999;
for (let i=2;i<=LIMIT;i++) await worker.fetch(request(i),fake);
now++;
await Promise.all([worker.fetch(request(100),fake), worker.fetch(request(101),fake)]);
assert.equal(calls.length,LIMIT+1);
now += 59999;
await worker.fetch(request(102),fake);
assert.equal(calls.length,LIMIT+2);
""")

    def test_duplicate_delivery_cannot_acknowledge_an_unfinished_reply(self):
        self.worker("""
let started, finish;
const pending = new Promise(resolve => {started=resolve;});
const send = reply;
reply = async () => { started(); return new Promise(resolve => {finish=resolve;}); };
const first = worker.fetch(request(1),fake);
await pending;
const duplicate = await worker.fetch(request(1),fake);
finish(503);
assert.equal((await first).status,503);
assert.equal(duplicate.status,503);
reply = send;
assert.equal((await worker.fetch(request(1),fake)).status,200);
assert.equal((await worker.fetch(request(1),fake)).status,200);
assert.deepEqual(calls,['api.telegram.org']);
""")

    def test_oversized_body_returns_even_when_cancellation_stalls(self):
        self.worker("""
const input = request(1);
let cancelled = false, status;
const body = new ReadableStream({
  start(c){c.enqueue(new Uint8Array(65537));},
  cancel(){cancelled=true; return new Promise(()=>{});}
});
worker.fetch({method:'POST',url:input.url,headers:input.headers,body},fake).then(r=>status=r.status);
await new Promise(setImmediate);
assert.equal(cancelled,true);
assert.equal(status,400);
assert.equal(body.locked,false);
assert.deepEqual(calls,[]);
""")

    def test_stalled_body_read_cannot_hold_the_webhook_open(self):
        self.worker("""
const input = request(1);
let expire, cancelled = false, status;
const body = new ReadableStream({
  start(c) { c.enqueue(encoder.encode('{"update_id":1}')); },
  cancel() { cancelled = true; return new Promise(() => {}); }
});
const setTimer = globalThis.setTimeout;
globalThis.setTimeout = fn => { expire = fn; };
worker.fetch({method:input.method,url:input.url,headers:input.headers,body},fake).then(r=>status=r.status);
await new Promise(setImmediate);
assert.equal(status, undefined);
expire();
globalThis.setTimeout = setTimer;
await new Promise(setImmediate);
assert.equal(status, 400);
assert.equal(cancelled, true);
assert.equal(body.locked, false);
assert.deepEqual(calls,[]);
""")

    def test_overlapping_rate_limits_keep_the_longer_wait(self):
        js = WORKER.replace('export default {', 'const worker = {', 1)
        self.assertEqual(web.node_ok(ASSERT + """
const pending = [];
const fetch = () => new Promise(resolve => pending.push(seconds =>
  resolve(Response.json({parameters:{retry_after:seconds}}, {status:429}))));
let now=100000;
Date.now = () => now;
""" + js + """
(async () => {
  const first = telegram({},'sendMessage',{}), second = telegram({},'sendMessage',{});
  pending[0](60);
  assert.equal(await first,503);
  pending[1](5);
  assert.equal(await second,503);
  now += 10000;
  assert.ok(retryAt > now);
""" + END).strip(), 'done')

    def test_forbidden_edit_cannot_trigger_another_send(self):
        js = WORKER.replace('export default {', 'const worker = {', 1)
        self.assertEqual(web.node_ok(ASSERT + """
const methods = [];
const fetch = async url => {
  methods.push(new URL(url).pathname.split('/').pop());
  return Response.json({ok:false,error_code:403},{status:403});
};
""" + js + """
(async () => {
  const item = {id:3, messageId:7, ui:dialog('en'), action:'help'};
  await reply({},item);
  assert.deepEqual(methods,['editMessageText']);
""" + END).strip(), 'done')

    def test_callback_flood_wait_does_not_start_a_list_download(self):
        js = WORKER.replace('export default {', 'const worker = {', 1)
        self.assertEqual(web.node_ok(ASSERT + """
const calls = [];
const fetch = async url => {
  calls.push(new URL(url).hostname);
  return Response.json({parameters:{retry_after:30}}, {status:429});
};
""" + js + """
(async () => {
  const req = new Request('https://worker.test/telegram', {method:'POST',
    headers:{'content-type':'application/json'},
    body:JSON.stringify({update_id:1,callback_query:{id:'b',data:'country',from:{id:3,is_bot:false},
      message:{chat:{id:3,type:'private'}}}})});
  assert.equal((await webhook(req,{})).status,503);
  assert.deepEqual(calls,['api.telegram.org']);
  assert.equal(seen.size,0);
""" + END).strip(), 'done')

    def test_worker_never_encodes_an_unpublished_country_format_in_a_qr(self):
        js = WORKER.replace('export default {', 'const worker = {', 1)
        self.assertEqual(web.node_ok(ASSERT + """
const fetch = async () => Response.json({published:3,checked_at:'2025-01-01T00:00:00Z',
  countries:{DE:2,PT:1},iphone_profiles:{sing_box:1,clash:3,countries:['DE','PT'],
    by_format:{json:['PT'],yaml:['DE','PT']}}});
""" + js + """
(async () => {
  const data = await fresh();
  assert.deepEqual([...data.countries], [['PT',1]]);
  assert.equal((await screen({action:'qr',arg:'DE',ui:dialog('en')})).photo,undefined);
  assert.ok((await screen({action:'qr',arg:'PT',ui:dialog('en')})).photo);
""" + END).strip(), 'done')

    def test_worker_uses_only_available_profile_countries_and_fresh_counts(self):
        js = WORKER.replace('export default {', 'const worker = {', 1)
        self.assertEqual(web.node_ok(ASSERT + """
const fetch = async (url, opts) => {
  assert.equal(opts.cache, 'no-store');
  return Response.json({published:50,checked_at:'2025-01-01T00:00:00Z',
    countries:{DE:12,XX:14,ZZ:11},iphone_profiles:{sing_box:1,countries:['DE','XX','ZZ']}});
};
""" + js + """
(async () => {
  const result = await fresh();
  assert.deepEqual([...result.countries], [['DE',12]]);
""" + END).strip(), 'done')
