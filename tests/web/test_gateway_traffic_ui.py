"""Gateway tab lifecycle, bounded rendering and separation of the two listeners."""
from pathlib import Path
import shutil
import unittest

from tests.support.web_support import node_ok, panel_script


SCRIPT = Path(__file__).resolve().parents[2] / 'proxy_workbench' / 'ui' / 'gateway-traffic.js'
HARNESS = r"""
const assert = require('node:assert/strict');
let lang = 'en', currentTab = 'scan';
const calls = [], responses = [];
const api = (...args) => { calls.push(args); return responses.shift()(); };
const answer = data => responses.push(async () => data);
const humanBytes = n => n + ' B', fmt = String;
class Element {
  constructor(tag) {
    this.tag = tag; this.children = []; this.events = {}; this.attributes = {};
  }
  append(...children) {
    if (this.tag === 'select' && !this.children.length && children.length) this.value = children[0].value;
    this.children.push(...children);
  }
  replaceChildren(...children) { this.children = []; this.append(...children); }
  set textContent(value) { this.replaceChildren(value); }
  get textContent() { return this.children.map(child => child instanceof Element ? child.textContent : child).join(''); }
  get tree() { return [this, ...this.children.flatMap(child => child instanceof Element ? child.tree : [])]; }
  all(tag) { return this.tree.filter(child => child !== this && child.tag === tag); }
  button(title) { return this.all('button').find(button => button.textContent === title); }
  addEventListener(name, fn) { this.events[name] = fn; }
  setAttribute(name, value) { this.attributes[name] = value; }
  click() { if (!this.disabled) return this.events.click(); }
}
class Option extends Element {
  constructor(title, value) { super('option'); this.value = value; this.textContent = title; }
}
const root = new Element('section'), document = new Element('document'), window = new Element('window');
document.getElementById = id => id === 'gateway-traffic' ? root : null;
document.createElement = tag => new Element(tag);
function visit(tab) { currentTab = tab; return document.events['pwb:tab'](); }
const counts = (requests=0,errors=0,bytes_up=0,bytes_down=0) => ({requests,errors,bytes_up,bytes_down});
const buckets = (size,width) => Array.from({length:size}, (_,i) => ({at:1700000000 + width*i, ...counts()}));
const stats = () => ({total:counts(50,5,4,10),hour:buckets(60,60),day:buckets(24,3600),recent:[],proxies:[]});
"""


@unittest.skipUnless(shutil.which('node'), 'node is required')
class TrafficBrowserTest(unittest.TestCase):
    def run_js(self, checks):
        node_ok(HARNESS + panel_script(SCRIPT) + '\n(async()=>{\n' + checks +
                '\n})().catch(err=>{console.error(err);process.exitCode=1;});')

    def test_dns_diagnostics_are_aggregated_and_never_treat_an_ip_as_proof(self):
        self.run_js('''
const pool = stats();
pool.dns_diagnostics = {observed:4, hostname:2, ipv4:1, ipv6:1, ip_literal:2,
  by_protocol:{http:{hostname:1, ipv4:1, ipv6:0}, socks5:{hostname:1, ipv4:0, ipv6:1}},
  advice:'private-marker'};
answer({pool,private:null});
await visit('gateway');
assert.match(root.textContent, /IPv4 1 · IPv6 1/);
assert.match(root.textContent, /SOCKS5/);
assert.match(root.textContent, /does not prove a DNS leak/);
assert.ok(!root.textContent.includes('private-marker'));
pool.dns_diagnostics = {observed:2, hostname:2, ipv4:0, ipv6:0, ip_literal:0, by_protocol:{}};
answer({pool,private:null});
await root.button('Refresh').click();
assert.ok(!root.textContent.includes('socks5h'));
''')

    def test_only_active_tab_loads_and_old_responses_cannot_return(self):
        self.run_js("""
assert.equal(calls.length, 0);
document.hidden = true;
await visit('gateway');
assert.equal(calls.length, 0);
document.hidden = false;
let complete;
responses.push(()=>new Promise(resolve=>{complete=resolve;}));
const loading = document.events.visibilitychange();
await visit('gateway');
assert.deepEqual(calls, [['/api/gateway/traffic']]);
await visit('help');
assert.equal(root.textContent, '');
answer({pool:null, private:null});
await visit('gateway');
complete({pool:stats(), private:null});
await loading;
assert.match(root.textContent, /Both gateways are off/);
assert.equal(root.all('section').length,0);
responses.push(async()=>{ throw new Error('hidden-marker'); });
await root.button('Refresh').click();
assert.match(root.textContent,/Could not load/);
assert.ok(!root.textContent.includes('hidden-marker'));
document.hidden = true;
document.events.visibilitychange();
assert.equal(root.textContent,'');
assert.equal(calls.length,3);
""")

    def test_windows_and_lifetime_are_independent_and_details_are_opt_in(self):
        self.run_js("""
const pool = stats(), personal = stats();
Object.assign(pool.hour[0], counts(2,0,3,1));
Object.assign(pool.hour[59], counts(0,4,0,7));
Object.assign(pool.day[23], counts(12,4,8,7));
personal.total = counts(81,6,6,1);
answer({pool,private:personal});
await visit('gateway');
const [shared, own] = root.all('section');
assert.match(shared.textContent,/Last hourRequests2Errors4Sent3 BReceived8 BTotal traffic11 B/);
assert.match(shared.textContent,/Last 24 hoursRequests12Errors4/);
assert.match(shared.textContent,/Since startupRequests50Errors5/);
assert.match(own.textContent,/Since startupRequests81Errors6/);
assert.equal(root.all('table').length,0);
shared.button('Requests and errors').click();
assert.equal(shared.all('progress').length,120);
assert.equal(shared.all('progress')[1].max,4);
assert.equal(shared.all('progress')[1].value,4);
const choose = shared.all('select')[0];
choose.value = 'day';
choose.events.change();
assert.equal(shared.all('progress').length,48);
assert.equal(shared.all('progress')[0].value,12);
shared.button('Requests and errors').click();
assert.equal(root.all('table').length,0);
lang = 'ru';
document.events['pwb:language']();
assert.match(root.textContent,/Трафик шлюза/);
assert.match(root.textContent,/Личный шлюз/);
assert.equal(calls.length,1);
""")

    def test_public_top_is_sorted_paged_and_credential_free(self):
        self.run_js("""
const pool = stats();
pool.proxies = Array.from({length:2048}, (_,i) => ({proxy:'http://proxy-'+i+'.test:80', ...counts(3000-i,i,i,0)}));
pool.proxies.push({proxy:'other',...counts(5000,50,4000,0)});
pool.proxies[2046].proxy = 'http://user:hidden-marker@wrong.test:80';
answer({pool,private:null});
await visit('gateway');
assert.ok(!root.textContent.includes('proxy-'));
root.button('Top proxies').click();
const rows = () => root.all('tbody')[0].all('tr');
assert.equal(rows().length,20);
assert.match(rows()[0].textContent,/proxy-2047/);
assert.ok(!root.textContent.includes('hidden-marker'));
root.button('Next').click();
assert.match(rows()[0].textContent,/proxy-2027/);
const sort = root.all('select')[0];
sort.value = 'traffic';
sort.events.change();
assert.match(rows()[0].textContent,/Other proxies/);
assert.ok(root.button('Previous').disabled);
assert.equal(rows().length,20);
assert.equal(calls.length,1);
""")

    def test_history_whitelists_fields_and_never_renders_private_addresses(self):
        self.run_js("""
const personal = stats();
personal.proxies = [{proxy:'http://private.test:8000',...counts(1)}];
personal.recent = Array.from({length:200}, (_,i) => ({
  at:1700000000-i,kind:i?'tunnel':'private.test',outcome:i?'ok':'private.test',
  bytes_up:i,bytes_down:2,url:'http://private.test/',proxy:'http://private.test:8000'
}));
answer({pool:null, private:personal});
await visit('gateway');
assert.equal(root.button('Top proxies'),undefined);
root.button('Recent requests').click();
assert.equal(root.all('tbody')[0].all('tr').length,20);
assert.ok(!root.textContent.includes('private.test'));
for (let i=0;i<9;i++) root.button('Next').click();
assert.ok(root.button('Next').disabled);
assert.match(root.textContent,/199 B/);
assert.ok(!root.textContent.includes('private.test'));
await visit('scan');
assert.equal(root.textContent,'');
""")
