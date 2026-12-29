import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {createContext, SourceTextModule, SyntheticModule} from 'node:vm';
import {inflateSync} from 'node:zlib';

const root = new URL('../../packaging/telegram-bot/serverless/tgcloud/', import.meta.url);
const context = createContext(typeof Uint8Array.fromBase64 === 'function' ? {} : {atob, btoa});
const calls = [], queue = [], failures = new Map(), menus = new Map();
const stamp = new Date().toISOString().replace(/\.\d+Z$/, 'Z');
const codes = 'NL DE FR GB KR BE FI SE IT PL ES JP'.split(' ');
const fresh = {checked_at: stamp, published: 840, countries: Object.fromEntries(codes.map((cc, i) => [cc, 20 + i])),
  median_ms: {NL: 30, DE: 23, JP: 51}, iphone_profiles: {sing_box: 32, countries: codes}};
const proxies = {schema: 1, checked_at: stamp, proxies: [
  {kind: 'socks5', server: '1.1.1.1', port: 1080, latency_ms: 37, first_ms: 37, second_ms: 31},
  {kind: 'mtproto', server: '8.8.8.8', port: 443, latency_ms: 40, first_ms: 32, second_ms: 40, secret: 'a'.repeat(32)}
]};
let source = fresh, proxySource = proxies, counter = 0, slowest = 0;
const storage = () => {
  const values = new Map();
  return {
    clear() { values.clear(); },
    async get(k) { return values.get(k) ?? null; },
    async set(k, value) { values.set(k, value); },
    async add(k, value) {
      if (values.has(k)) return false;
      values.set(k, value);
      return true;
    },
    async incr(k) {
      const n = (values.get(k) || 0) + 1;
      values.set(k, n);
      return n;
    },
    async delete(k) { return values.delete(k); }
  };
};
const sdk = {
  cache: storage(), kv: storage(),
  tasks: {async enqueue(name, input, options) {
    assert.equal(name, 'introduce');
    queue.push({...input, delay: options.delay});
  }},
  async fetch(url) {
    assert.match(url, /^https:\/\/raw\.githubusercontent\.com\/DavidVoitenko\/proxy-workbench\/servers\/(fresh|proxies\/telegram)\.json$/);
    const value = url.endsWith('fresh.json') ? source : proxySource;
    if (value === 'offline') throw Error();
    return {status: value === 'missing' ? 404 : 200,
      text: async () => typeof value === 'string' ? value : JSON.stringify(value)};
  },
  api: new Proxy({}, {get: (_, method) => async input => {
    calls.push({method, ...input});
    if (failures.has(method)) {
      const error = failures.get(method);
      failures.delete(method);
      throw error;
    }
    if (method === 'getChatMenuButton') return menus.get(input.chat_id);
    if (method === 'setChatMenuButton') menus.set(input.chat_id, input.menu_button);
    if (method === 'savePreparedInlineMessage') return {id: 'prepared'};
    return {message_id: input.message_id || 37};
  }}),
  InputFile: class { constructor(bytes) { this.bytes = bytes; } },
  EndpointError: class extends Error {}
};
const mock = new SyntheticModule(Object.keys(sdk), function () {
  for (const [k,v] of Object.entries(sdk)) this.setExport(k,v);
}, {context});
const modules = new Map();
function read(name, ref) {
  if (name === 'sdk') return mock;
  const url = new URL(name, ref?.identifier || root);
  assert(url.href.startsWith(root.href));
  if (!modules.has(url.href)) modules.set(url.href,
    new SourceTextModule(readFileSync(url, 'utf8'), {context, identifier: url.href}));
  return modules.get(url.href);
}
async function load(path) {
  const mod = read(path);
  if (mod.status === 'unlinked') await mod.link(read);
  await mod.evaluate();
  return mod.namespace;
}
const message = (await load('handlers/message.js')).default;
const callback = (await load('handlers/callback_query.js')).default;
const inline = (await load('handlers/inline_query.js')).default;
const share = (await load('endpoints/share.js')).default;
const introduce = (await load('tasks/introduce.js')).default;
const {DIALOG, ranked, proxyList} = await load('lib/dialog.js');
const rootUrl = 'https://app123.tgcloud.ai/';
const same = (actual, expected, note) => assert.equal(JSON.stringify(actual), JSON.stringify(expected), note);
const WEB = {github: 'https://github.com/DavidVoitenko/proxy-workbench', youtube: 'https://www.youtube.com/@ProxyWorkbench',
  tiktok: 'https://www.tiktok.com/@proxyworkbench', instagram: 'https://www.instagram.com/proxyworkbench/'};
assert.equal(Object.keys(DIALOG).length, 24);
const invoke = async fn => {
  const start = performance.now();
  await fn();
  slowest = Math.max(slowest, performance.now() - start);
};
await assert.rejects(() => introduce({url: 'https://app123.tgcloud.ai.evil.invalid/'}));
failures.set('setMyName', {parameters: {retry_after: 12}});
await introduce({url: rootUrl});
assert.equal(queue.shift().delay, 13);
calls.length = 0;
await invoke(() => introduce({url: rootUrl}));
while (queue.length) {
  const args = queue.shift();
  assert(args.at > 0 && args.at <= 24);
  await invoke(() => introduce(args));
}
for (const [method, key, max] of [['setMyName','name',64], ['setMyDescription','description',512],
                                  ['setMyShortDescription','short_description',120], ['setMyCommands','commands',100]]) {
  const group = calls.filter(c => c.method === method);
  assert.equal(group.length, 25);
  for (const c of group) {
    assert(c[key].length > 0 && c[key].length <= max, method + c.language_code);
    if (key === 'commands') for (const cmd of c.commands) assert(cmd.description.length <= 256);
  }
}
assert.equal(menus.get(undefined).web_app.url, rootUrl);
// The site and the channel go into every description while the text still fits.
const channel = 'https://t.me/ProxyWorkbench', site = 'https://proxyworkbench.com/';
const profile = Object.fromEntries(['setMyDescription', 'setMyShortDescription', 'setMyCommands'].map(method =>
  [method, new Map(calls.filter(c => c.method === method).map(c => [c.language_code, c]))]));
let withChannel = 0;
for (const lang of ['', ...Object.keys(DIALOG)]) {
  const u = DIALOG[lang || 'en'];
  const long = profile.setMyDescription.get(lang).description, short = profile.setMyShortDescription.get(lang).short_description;
  assert(long.includes(site) && long.includes(channel), 'description ' + lang);
  assert(short.includes('proxyworkbench.com'), 'short description ' + lang);
  if (short.includes('t.me/ProxyWorkbench')) withChannel++;
  assert(!/david1799/.test(long + short));
  const command = profile.setMyCommands.get(lang).commands.find(c => c.command === 'links');
  assert(command && command.description.replace(/[\u200e\u200f]/g, '') === u.links, 'command /links ' + lang);
}
assert(withChannel >= 12, 'the channel fits in the short description of ' + withChannel + ' languages');
const actor = (lang, id) => ({is_bot: false, language_code: lang, id});
const payload = (lang, id) => ({from: actor(lang, id), chat: {id, type: 'private'}, message_id: 37, photo: [{}]});
const buttons = m => m.reply_markup.inline_keyboard.flat();
const hasStar = m => m.caption_entities?.some(e => e.type === 'text_link');
async function send(value, lang = 'en', id = ++counter, caption = '') {
  calls.length = 0;
  const msg = payload(lang, id);
  const cb = !value.startsWith('/') && !value.startsWith('>');
  await invoke(() => cb ? callback({id:'cb', from: msg.from, message: {...msg, caption}, data: value}) :
    message({...msg, text: value.replace(/^>/, '')}));
  if (cb) assert.equal(calls[0]?.method, 'answerCallbackQuery', value);
  const answer = calls.at(-1), m = answer?.media ? {...answer, ...answer.media} : answer;
  if (!m?.reply_markup) return m;
  const text = m.caption || m.text;
  assert(text?.length > 0 && text.length <= (m.caption ? 1024 : 4096));
  assert.doesNotMatch(text, /undefined|\{\w+\}|\[object|NaN/);
  for (const b of buttons(m)) {
    assert(b.text && b.text.length <= 64 && !b.text.includes('undefined'), lang + ' ' + value);
    assert.equal([b.url, b.web_app, b.callback_data].filter(Boolean).length, 1);
    if (b.callback_data) assert(Buffer.byteLength(b.callback_data) <= 64);
    else assert.match(b.url || b.web_app.url, /^https:\/\//);
  }
  return m;
}
for (const [lang, u] of Object.entries(DIALOG)) {
  sdk.cache.clear();
  const home = await send('/start', lang);
  assert.equal(home.method, 'sendPhoto');
  assert.equal(home.photo, rootUrl + 'card.jpg');
  assert.equal(home.caption, home.caption.split('\n\n')[0] + '\n\n' + (['ar','fa','ur'].includes(lang) ? '\u200f' : '') + u.intro);
  assert.equal(buttons(home).length, 6);
  // One row under the choice of a device: the channel and the website, never the author or the bot itself.
  same(home.reply_markup.inline_keyboard.at(-1).map(b => [b.text.replace(/[\u200e\u200f]/g, ''), b.url]),
    [[u.news, channel], [u.site, site]]);
  assert.equal(buttons(home)[0].style, 'success');
  assert.equal(buttons(home)[0].web_app.url, rootUrl + '?view=connect');
  assert.equal(menus.get(counter).text, u.setup);
  for (const action of ['iphone','desktop','android','country','country:1','country:DE','proxy','proxy:1',
                         'check','devices','share','help','fix:1','fix:2','qr','qr:DE','links']) {
    const m = await send(action, lang);
    assert(m.caption && !hasStar(m), lang + ' ' + action);
    assert(buttons(m).at(-1).text.includes(u.back));
    if (action.startsWith('qr')) {
      assert.equal(m.method, 'editMessageMedia');
      const buf = Buffer.from(m.media.bytes);
      // Version 7 and larger. The shorter bare address does not import into sing-box.
      assert(buf.readUInt32BE(16) >= (45 + 8) * 8);
      assert.equal(buf.subarray(1, 4).toString(), 'PNG');
      assert(inflateSync(buf.subarray(41, 41 + buf.readUInt32BE(33))).length > 2000);
      assert(m.caption.includes(action === 'qr' ? 'iphone.json' : 'servers/DE.json'));
      assert.equal((await send('iphone', lang, ++counter, m.caption)).media, rootUrl + 'card.jpg');
    } else assert.equal(m.method, 'editMessageCaption');
    if (action === 'country') {
      assert.equal(buttons(m)[0].callback_data, 'country:DE');
      assert.equal(m.reply_markup.inline_keyboard[0].length, 2);
    }
    if (action === 'country:DE') assert(buttons(m)[0].url.endsWith('step=open&app=sing-box&country=DE'));
    if (action === 'links') {
      const urls = buttons(m).filter(b => b.url).map(b => b.url);
      same(urls, [channel, site, ...Object.values(WEB)]);
      for (const url of urls) assert(m.caption.includes(url), lang + ' ' + url);
      same(m.caption_entities.filter(e => e.type === 'url').map(e => m.caption.substr(e.offset, e.length)), urls);
      assert.equal(m.caption.split('\n')[0].replace(/[\u200e\u200f]/g, ''), u.links);
      same(m.reply_markup.inline_keyboard.slice(0, 3).map(r => r.length), [2, 2, 2]);
    }
    if (action === 'android' || action === 'desktop') assert(!m.caption.includes('sing-box'));
    if (action === 'proxy') assert.match(buttons(m)[0].url, /^https:\/\/t.me\/socks\?/);
    if (action === 'proxy:1') assert.match(buttons(m)[0].url, /^https:\/\/t.me\/proxy\?/);
  }
  const who = ++counter;
  assert(hasStar(await send('success', lang, who)));
  await send('/start', lang, who);
  sdk.cache.clear();
  assert(!hasStar(await send('success', lang, who)));
  await inline({id:'inline', from:actor(lang, who)});
  assert.equal(calls.at(-1).results[0].photo_url, rootUrl + 'card.jpg');
  const prepared = await share({user_id: -1}, {initData:{user:actor(lang, who)}});
  assert.equal(prepared.id, 'prepared');
  assert.equal(calls.at(-1).user_id, who);
  assert(!JSON.stringify(calls.at(-1).result).includes('country='));
}
await assert.rejects(share({}, {}));
assert(buttons(await send('share'))[0].url.startsWith('https://t.me/share/url'));
assert.equal(buttons(await send('help:2')).at(-1).callback_data, 'android');
assert.equal(buttons(await send('fix:22')).at(-1).callback_data, 'fix:21');
assert.equal(buttons(await send('help:3')).at(-1).callback_data, 'desktop');
assert.equal((await send('obsolete')).caption.includes(DIALOG.en.intro), true);
assert.equal(calls[0].text.includes('/start'), true);
assert((await send('/country zz')).caption.includes(DIALOG.en.missing));
assert.equal((await send('/start android')).caption.includes('Android'), true);
assert.equal((await send('/start', 'ru-RU')).caption.includes(DIALOG.ru.intro), true);
for (const text of ['/links', '/links@ProxyWorkbenchBot', '/start links']) {
  const m = await send(text, 'ru');
  assert(m.caption.includes('https://t.me/ProxyWorkbench') && m.caption.includes(DIALOG.ru.links), text);
}
const who = ++counter;
await send('/country', 'ru', who);
assert.equal((await send('>Германия', 'ru', who)).method, 'sendPhoto');
const done = await send('success');
same(done.reply_markup.inline_keyboard[0].map(b => b.url.split('?')[0]), ['https://t.me/share/url', channel]);
assert.equal(done.method + ' ' + done.media, 'editMessageMedia ' + rootUrl + 'done.jpg');
assert.equal((await send('home', 'en', ++counter, done.caption)).media, rootUrl + 'card.jpg');
assert.equal(buttons(await send('>Germany'))[0].callback_data, 'country:DE');
assert(buttons(await send('/country de'))[0].url.endsWith('country=DE'));
assert((await send('country:ZW')).caption.includes(DIALOG.en.missing));
assert.equal(ranked({...fresh, checked_at: 'impossible'}), undefined);
assert.equal(ranked({...fresh, iphone_profiles: {...fresh.iphone_profiles, by_format: {json: ['NL']}}}).countries.size, 1);
assert.equal(ranked({...fresh, iphone_profiles: null}), undefined);
assert.equal(ranked({...fresh, checked_at:'2020-01-01T00:00:00Z'}).stale, true);
const ee = Buffer.concat([Buffer.from([238]), Buffer.alloc(16), Buffer.from('test.invalid')]).toString('base64url');
assert(proxyList({...proxies, proxies: [{...proxies.proxies[1], secret: ee}]}));
assert(!proxyList({...proxies, proxies: [{...proxies.proxies[1], secret: ee + '?'}]}));
for (const bad of [{server: '127.0.0.1'}, {server:'evil.invalid'}, {server:'192.168.1.2'}, {port:99999},
                   {secret: 'bad'}, {latency_ms:-1}, {kind:'file'}]) {
  assert(!proxyList({...proxies, proxies: [{...proxies.proxies[0], ...bad}]}));
}
for (const value of ['offline', 'missing', 'x'.repeat(262145), '{', {}, null]) {
  sdk.cache.clear();
  source = proxySource = value;
  const fallback = await send('iphone');
  assert(buttons(fallback)[0].url.startsWith('https://apps.apple.com/'));
  for (const cmd of ['country','proxy','country:DE','qr:DE']) {
    const m = await send(cmd);
    assert(m.caption.includes(DIALOG.en.unavailable) && buttons(m).some(b => b.callback_data === 'home'));
  }
}
source = fresh;
proxySource = proxies;
sdk.cache.clear();
for (let i=0; i<12; i++) await send('help', 'en', 4567);
assert.equal((await send('help', 'en', 4567)).text, DIALOG.en.wait);
failures.set('editMessageCaption', {code:400, description:'message not found'});
assert.equal((await send('help')).method, 'sendPhoto');
failures.set('editMessageCaption', {code:400, description:'message is not modified'});
assert.equal((await send('help')).method, 'editMessageCaption');
failures.set('sendPhoto', {code:400, description:'invalid image'});
assert.equal((await send('/start')).method,'sendMessage');
for (const code of [403, 429]) {
  failures.set('sendPhoto', {code});
  const id = ++counter;
  await send('/start', 'en', id);
  assert.equal(calls.at(-1).method, 'sendPhoto');
  if (code === 429) assert.equal((await send('help', 'en', id)).text, DIALOG.en.wait);
}
calls.length = 0;
await message({...payload('en', 2), text: '/start', chat: {id:2, type:'group'}});
await message({...payload('en', 2), text: '/start', from: actor('en', 1)});
await message({...payload('en', 2), text: '/success'});
await message({...payload('en', 2), text: 'a'.repeat(129)});
assert.equal(calls.length, 0);

// Regression tests for search aliases, typos, flag emojis, deep links, non-text, legacy callbacks, and empty lists.
assert.equal(buttons(await send('>UK', 'en'))[0].callback_data, 'country:GB');
assert.equal(buttons(await send('>Германя', 'ru'))[0].callback_data, 'country:DE');
assert.equal(buttons(await send('>Gremany', 'en'))[0].callback_data, 'country:DE');
assert.equal(buttons(await send('>  Германия!  ', 'ru'))[0].callback_data, 'country:DE');
assert(buttons(await send('>🇩🇪', 'ru'))[0].url.endsWith('country=DE'));
assert.equal((await send('/start devices', 'ru')).caption.includes(DIALOG.ru.devices), true);
assert.equal((await send('/start unknown', 'ru')).caption.includes(DIALOG.ru.intro), true);
assert.equal((await send('/start@ProxyWorkbenchBot iphone', 'ru')).caption.includes('sing-box'), true);
assert.equal(buttons(await send('/country@ProxyWorkbenchBot Германия', 'ru'))[0].callback_data, 'country:DE');
for (const msgPatch of [
  {sticker: {file_id: 's1'}},
  {photo: [{file_id: 'p1'}]},
  {text: ''},
  {text: '/stop'},
  {text: 'a'.repeat(60)},
]) {
  calls.length = 0;
  const id = ++counter;
  await message({...payload('ru', id), ...msgPatch});
  assert.equal(calls.at(-1)?.caption?.includes(DIALOG.ru.intro), true, JSON.stringify(msgPatch));
}
for (const legacy of ['old_btn', 'old:1', 'thanks!', 'country:999']) {
  const res = await send(legacy, 'en');
  assert.equal(res.caption.includes(DIALOG.en.intro), true, legacy);
  assert.equal(calls[0].text.includes('/start'), true, legacy);
}
assert(buttons(await send('country:DE', 'en')).some(b => b.callback_data === 'help:1'));
assert((await send('qr:DE', 'ru')).caption.startsWith('QR · '));
sdk.cache.clear();
source = {...fresh, countries: {}, median_ms: {}, iphone_profiles: {sing_box: 20, countries: []}};
assert((await send('/country', 'ru')).caption.includes(DIALOG.ru.no_countries));
source = fresh;

assert(slowest < 3000);
console.log('24 locales, SDK handlers, QR, errors, profile, sharing OK. Slowest mocked call:', Math.ceil(slowest), 'ms');
