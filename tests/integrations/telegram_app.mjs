// Run the actual Mini App in a small page without a browser, a network or Telegram.
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {createContext, SourceTextModule} from 'node:vm';

const root = new URL('../../packaging/telegram-bot/serverless/static/', import.meta.url);

class Node {
  constructor(tag) { Object.assign(this, {tag, attributes: {}, children: [], dataset: {}, className: '', style: {setProperty() {}}}); }
  append(...items) { this.children.push(...items); }
  replaceChildren(...items) { this.children = items; }
  replaceWith(item) { main.children[main.children.indexOf(this)] = item; }
  cloneNode() { return this; }
  insertBefore(item, before) { this.children.splice(this.children.indexOf(before), 0, item); }
  setAttribute(name, value) { this.attributes[name] = value; }
  focus() {}
  animate() {}
  get text() { return this.children.map(c => c instanceof Node ? c.text : String(c)).join(' ').replace(/\s+/g, ' ').trim(); }
  all() { return [this, ...this.children.flatMap(c => c instanceof Node ? c.all() : [])]; }
}
const top = Object.fromEntries(['header', 'main', 'nav'].map(tag => [tag, new Node(tag)])), main = top.main;
const named = (text, from = main) => from.all().filter(n => n.tag === 'button' && (n.attributes['aria-label'] || n.text).includes(text));
const opened = [], timers = [], answers = [];
let shared;
const app = {
  platform: 'ios', colorScheme: 'light', initDataUnsafe: {user: {language_code: 'en'}},
  isVersionAtLeast: () => true, openLink: url => opened.push(url), openTelegramLink: url => opened.push(url),
  Serverless: {call: (_name, _input, reply) => { shared = reply; }}, shareMessage: id => opened.push(id),
};
const context = createContext({
  URL, URLSearchParams, TextDecoder, AbortController, Date, clearTimeout: id => { delete timers[id - 1]; },
  setTimeout: (fn, ms) => timers.push({fn, ms}),
  window: {Telegram: {WebApp: app}, addEventListener() {}, removeEventListener() {}}, location: {search: ''}, localStorage: {getItem: () => null},
  navigator: {onLine: true, language: 'en', userAgent: '', platform: ''}, matchMedia: () => ({matches: true}),
  scrollTo() {}, addEventListener() {},
  fetch: async () => new Response(answers.shift()),
  document: {
    documentElement: new Node('html'), createElement: tag => new Node(tag), createElementNS: (_, tag) => new Node(tag),
    querySelectorAll: () => [],
    querySelector: name => top[name] || (name === 'h1' && main.all().find(n => n.tag === 'h1')) || null,
  },
});
const modules = new Map();
const read = name => modules.get(name) || modules.set(name,
  new SourceTextModule(readFileSync(new URL(name, root), 'utf8'), {context, identifier: name})).get(name);
const start = read('app.js');
await start.link(name => read(name.replace('./', '')));
await start.evaluate();
const {DIALOG} = read('common.js').namespace, u = DIALOG.en;
const tab = text => named(text, top.nav)[0].onclick();
const settle = () => new Promise(resolve => setImmediate(resolve));

// No answer from Telegram: the link opens instead, and a late answer does not open a second window.
named(u.share, top.header)[0].onclick();
assert.deepEqual(opened, []);
timers.find(t => t?.ms === 5000).fn();
assert.match(opened[0], /^https:\/\/t\.me\/share\/url\?/);
shared(null, {id: 'late'});
assert.equal(opened.length, 1);
named(u.share, top.header)[0].onclick();
shared(null, {id: 'card'});
assert.equal(opened[1], 'card');

// Empty id, throwing shareMessage, and throwing Serverless.call all fall back cleanly.
named(u.share, top.header)[0].onclick();
shared(null, {id: ''});
assert.match(opened[2], /^https:\/\/t\.me\/share\/url\?/);
const origShareMessage = app.shareMessage;
app.shareMessage = () => { throw Error('shareMessage failed'); };
try {
  named(u.share, top.header)[0].onclick();
  shared(null, {id: 'boom'});
} finally {
  app.shareMessage = origShareMessage;
}
assert.match(opened[3], /^https:\/\/t\.me\/share\/url\?/);
const origCall = app.Serverless.call;
app.Serverless.call = () => { throw Error('call failed'); };
try {
  named(u.share, top.header)[0].onclick();
} finally {
  app.Serverless.call = origCall;
}
assert.match(opened[4], /^https:\/\/t\.me\/share\/url\?/);
// sharePending must have been cleared after the synchronous throw.
named(u.share, top.header)[0].onclick();
shared(null, {id: 'after-throw'});
assert.equal(opened[5], 'after-throw');

// The address with a VPN first, then the one without it: both stay, and the page compares them.
tab(u.test);
answers.push('ip=8.8.4.4\nloc=DE\n', 'ip=1.1.1.1\nloc=NL\n', 'ip=9.9.9.9\nloc=FR\n');
const look = async name => {
  named(u[name] + ' · ' + u.test)[0].onclick();
  for (let i = 0; i < 5; i++) await settle();
};
await look('after');
assert.match(main.text, /8\.8\.4\.4/);
assert(named(u.test + ' · ' + u.before).length, 'the green button asks for the address without a VPN');
await look('before');
assert.match(main.text, /1\.1\.1\.1.*8\.8\.4\.4/);
assert(main.text.includes(u.changed));
// A new look without a VPN begins a new comparison.
await look('before');
assert.match(main.text, /9\.9\.9\.9/);
assert.doesNotMatch(main.text, /8\.8\.4\.4/);

// The words about an old list name a button. It has to say the same.
answers.push(JSON.stringify({checked_at: '2020-01-01T00:00:00Z', published: 40, countries: {NL: 20, DE: 20},
  median_ms: {NL: 30, DE: 23}, iphone_profiles: {sing_box: 32, countries: ['NL', 'DE']}}));
tab(u.countries);
for (let i = 0; i < 5; i++) await settle();
assert(main.text.includes(u.stale));
assert(named(u.refresh_again).some(b => b.text.includes(u.refresh_again)));
console.log('Mini App: sharing, two addresses, an old list OK');
