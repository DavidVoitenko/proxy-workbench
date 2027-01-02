import assert from 'node:assert/strict';
import {existsSync, readFileSync} from 'node:fs';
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
    assert.match(url, /^https:\/\/raw\.githubusercontent\.com\/DavidVoitenko\/proxy-workbench\/servers\/(fresh|history|proxies\/telegram)\.json$/);
    const value = url.endsWith('fresh.json') ? source : url.endsWith('history.json') ? {schema: 1, rows: []} : proxySource;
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
    if (method === 'getChatMenuButton') return menus.get(input.chat_id) || {type: 'default'};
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
const same = (actual, expected, note) => assert.equal(JSON.stringify(actual), JSON.stringify(expected),
  ...(note ? [note] : []));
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
const plain = text => text.replace(/[\u200e\u200f]/g, '');
// Reading the menu button is silent. A tap gets its answer before anything that the person sees.
const answered = () => calls.find(c => c.method !== 'getChatMenuButton');
const hasStar = m => m.caption_entities?.some(e => e.type === 'text_link');
async function send(value, lang = 'en', id = ++counter, caption = '') {
  calls.length = 0;
  const msg = payload(lang, id);
  const cb = !value.startsWith('/') && !value.startsWith('>');
  await invoke(() => cb ? callback({id:'cb', from: msg.from, message: {...msg, caption}, data: value}) :
    message({...msg, text: value.replace(/^>/, '')}));
  if (cb) assert.equal(answered()?.method, 'answerCallbackQuery', value);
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
  same(home.reply_markup.inline_keyboard.map(row => row.map(b => b.callback_data || 'link')),
    [['link'], ['iphone', 'android', 'desktop'], ['tv'], ['fast', 'language'], ['link', 'link']]);
  assert.equal(plain(buttons(home)[6].text), '🌐 ' + u.name);
  // One row under the choice of a device: the channel and the website, never the author or the bot itself.
  same(home.reply_markup.inline_keyboard.at(-1).map(b => [b.text.replace(/[\u200e\u200f]/g, ''), b.url]),
    [[u.news, channel], [u.site, site]]);
  assert.equal(buttons(home)[0].style, 'success');
  assert.equal(buttons(home)[0].web_app.url, rootUrl + '?view=connect');
  assert.equal(menus.get(counter).text, u.setup);
  for (const action of ['iphone','desktop','android','country','country:1','country:DE','proxy','proxy:1',
                         'check','devices','share','help','fix:1','fix:2','fix:3','fix:4','fix:5','fix:6','help:4','fix:47',
                         'fast','tv','language','qr','qr:DE','links']) {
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
    if (action === 'fast') {
      // The three measured countries, the quickest first, each one tap from the profile.
      same(buttons(m).slice(0, 3).map(b => b.callback_data), ['country:DE', 'country:NL', 'country:JP']);
      assert(buttons(m)[0].text.includes(new Intl.NumberFormat(lang).format(23)), lang);
      assert(m.caption.includes(u.fastHint) && m.caption.includes('840') && m.caption.includes(u.checked), lang);
    }
    if (action === 'tv') {
      const urls = buttons(m).filter(b => b.url).map(b => b.url);
      assert.equal(urls.length, ['en', 'ru'].includes(lang) ? 12 : 11);
      for (const url of urls) {
        const guide = url.replace('https://proxyworkbench.com/start/', '').replace(/\.html$/, '.md');
        assert(existsSync(new URL('../../docs/start/' + guide, import.meta.url)), url);
        assert.equal(guide.split('.').length, lang === 'en' ? 2 : 3, url);
      }
    }
    if (action === 'language') {
      const all = buttons(m).slice(0, -1);
      assert.equal(all.length, 24);
      same(all.map(b => b.callback_data).sort(), Object.keys(DIALOG).map(l => 'language:' + l.toUpperCase()).sort());
      same(all.filter(b => plain(b.text).startsWith('✓')).map(b => b.callback_data), ['language:' + lang.toUpperCase()]);
      assert(m.caption.split('\n')[0].includes('Language'));
    }
    if (action.startsWith('fix') && action !== 'fix:6' || action.startsWith('help')) {
      assert(buttons(m).some(b => plain(b.text) === u.yes) && buttons(m).some(b => plain(b.text) === u.no), lang + action);
      assert.match(plain(m.caption).split('\n\n')[1], /[?？؟]$|လား။$/, lang + action);
    }
    if (action === 'fix:6') {
      const at = m.caption_entities.find(e => e.type === 'email');
      assert.equal(m.caption.substr(at.offset, at.length), 'contact@proxyworkbench.com');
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

// Every question leads somewhere, and nobody is left on it: "yes" ends with success, "no" with people to ask.
const tap = (m, text) => buttons(m).find(b => plain(b.text) === text).callback_data;
async function walk(from, answers) {
  const seen = [from];
  for (const word of answers) seen.push(tap(await send(seen.at(-1)), DIALOG.en[word]));
  return seen;
}
same(await walk('help:1', ['yes', 'yes', 'yes']), ['help:1', 'fix:11', 'fix:12', 'success']);
same(await walk('help:2', ['no', 'yes', 'no', 'no', 'no']), ['help:2', 'fix:23', 'fix:21', 'fix:24', 'fix:25', 'fix:26']);
same(await walk('help:3', ['no', 'no']), ['help:3', 'fix:33', 'fix:36']);
same(await walk('fix:15', ['yes']), ['fix:15', 'success']);
// A proxy for Telegram has no switch of a VPN: the next address comes at once.
same(await walk('help:4', ['yes', 'no']), ['help:4', 'fix:41', 'fix:46']);
same(await walk('help:4', ['no', 'yes', 'yes']), ['help:4', 'fix:43', 'fix:41', 'success']);
// So do the buttons of messages that the bot sent before the dialogue.
for (const old of ['fix:41', 'fix:42', 'fix:47']) assert((await send(old)).caption.includes(DIALOG.en.tryProxy), old);
assert(buttons(await send('fix:47')).some(b => b.callback_data === 'proxy:1' && b.style === 'success'));
assert(buttons(await send('fix:15')).some(b => b.callback_data === 'country' && b.style === 'success'));
assert(buttons(await send('fix:25'))[0].url.endsWith('/start/choose-country.html'));
assert(buttons(await send('fix:12')).some(b => b.web_app?.url === rootUrl + '?view=check'));
assert.equal(tap(await send('fix:36'), DIALOG.en.reset), 'fix:30');
for (const odd of ['fix:9', 'fix:99', 'fix:0']) assert((await send(odd)).caption.includes(DIALOG.en.askNet), odd);

// The chosen language lives in the address of the menu button: the cache may be emptied at any moment.
{
  const id = ++counter, said = method => calls.filter(c => c.method === method);
  await send('/start', 'ru', id);
  assert.equal(menus.get(id).web_app.url, rootUrl);
  const home = await send('language:DE', 'ru', id);
  assert(home.caption.includes(DIALOG.de.intro));
  assert.equal(home.method, 'editMessageCaption');
  assert.equal(buttons(home)[0].web_app.url, rootUrl + '?view=connect&lang=de');
  assert.equal(menus.get(id).web_app.url, rootUrl + '?lang=de');
  assert.equal(menus.get(id).text, DIALOG.de.setup);
  same(said('setMyCommands').map(c => c.scope), [{type: 'chat', chat_id: id}]);
  assert(said('setMyCommands')[0].commands.some(c => c.command === 'language' && c.description === 'Sprache · Language'));
  for (const text of ['/help', 'fast', '>Italien', '/country de']) {
    sdk.cache.clear();
    const m = await send(text, 'ru', id);
    assert.equal(plain(buttons(m).at(-1).text), '‹ ' + DIALOG.de.back, text);
  }
  sdk.cache.clear();
  assert(hasStar(await send('success', 'ru', id)));
  assert.equal(menus.get(id).web_app.url, rootUrl + '?view=connect&lang=de');
  sdk.cache.clear();
  assert(!hasStar(await send('success', 'ru', id)), 'the star and the language share one address');
  await inline({id: 'inline', from: actor('ru', id)});
  assert(calls.at(-1).results[0].caption.includes(DIALOG.de.intro));
  await share({}, {initData: {user: actor('ru', id)}});
  assert(calls.at(-1).result.caption.includes(DIALOG.de.intro));
  // The card of success was written in German. Its picture still goes away after the change to Arabic.
  await send('language:AR', 'ru', id);
  assert.equal((await send('home', 'ru', id, DIALOG.de.openSource)).media, rootUrl + 'card.jpg');
  // The language of Telegram again: no mark, and the star is not asked for twice.
  await send('/language ru', 'ru', id);
  assert.equal(menus.get(id).web_app.url, rootUrl + '?view=connect');
  same(said('deleteMyCommands').map(c => c.scope), [{type: 'chat', chat_id: id}]);
  sdk.cache.clear();
  assert((await send('/start', 'ru', id)).caption.includes(DIALOG.ru.intro));
  // Within a minute the menu is read once, not at every tap.
  sdk.cache.clear();
  await send('help', 'ru', id);
  assert.equal(said('getChatMenuButton').length, 1);
  await send('help', 'ru', id);
  assert.equal(said('getChatMenuButton').length, 0);
  // A person with too many taps reads the answer in the chosen language too, and the choice waits.
  await send('language:FR', 'ru', id);
  for (let i = 0; i < 12; i++) await send('help', 'ru', id);
  assert.equal((await send('language:DE', 'ru', id)).text, DIALOG.fr.wait);
  assert.equal(menus.get(id).web_app.url, rootUrl + '?view=connect&lang=fr');
  // A choice that Telegram did not keep is never shown as kept.
  const other = ++counter;
  failures.set('setChatMenuButton', {code: 500});
  await assert.rejects(send('language:DE', 'ru', other));
  sdk.cache.clear();
  assert((await send('help', 'ru', other)).caption.includes(DIALOG.ru.askNet));
  // One failed reading of the menu may cost a card in the language of Telegram, never the choice itself.
  sdk.cache.clear();
  failures.set('getChatMenuButton', {code: 500});
  await send('/start', 'ru', id);
  assert.equal(menus.get(id).web_app.url, rootUrl + '?view=connect&lang=fr');
  assert.equal(menus.get(id).text, DIALOG.fr.setup);
  // No menu to read: the language of Telegram, not silence.
  failures.set('getChatMenuButton', {code: 500});
  assert((await send('/help', 'uk', ++counter)).caption.includes(DIALOG.uk.askNet));
  for (const odd of ['language:XX', 'language:5', '/language xx', '/start language']) {
    assert.equal(buttons(await send(odd, 'ru', ++counter)).length, 25, odd);
  }
  // Telegram in a language that the bot does not speak, then English by choice: nothing to keep.
  const third = ++counter;
  await send('language:EN', 'sv', third);
  assert(!/lang=/.test(menus.get(third)?.web_app?.url || ''));
  // Without the address of the app, the link carries the screen and the language in one word.
  const app = await sdk.kv.get('app'), fourth = ++counter;
  sdk.kv.clear();
  const linked = await send('language:DE', 'ru', fourth);
  assert.equal(buttons(linked)[0].url, 'https://t.me/ProxyWorkbenchBot?startapp=connect-de');
  assert.equal(menus.get(fourth).web_app.url, 'https://t.me/ProxyWorkbenchBot?startapp=de');
  sdk.cache.clear();
  assert((await send('/help', 'ru', fourth)).caption.includes(DIALOG.de.askNet));
  await sdk.kv.set('app', app);
}
for (const text of ['/fast', '/start fast', '/tv', '/start tv']) {
  const m = await send(text, 'ru');
  assert(m.caption.includes(text.includes('fast') ? DIALOG.ru.fastHint : DIALOG.ru.tvHint), text);
}
sdk.cache.clear();
source = {...fresh, checked_at: '2020-01-01T00:00:00Z'};
assert((await send('fast', 'ru')).caption.includes(DIALOG.ru.stale));
sdk.cache.clear();
source = {...fresh, median_ms: {}};
assert((await send('fast', 'ru')).caption.includes(DIALOG.ru.countryHint), 'without measurements the plain list opens');
sdk.cache.clear();
source = fresh;

assert.equal((await send('obsolete')).caption.includes(DIALOG.en.intro), true);
assert.equal(answered().text.includes('/start'), true);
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
  for (const cmd of ['country','proxy','country:DE','qr:DE','fast']) {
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
  assert.equal(answered().text.includes('/start'), true, legacy);
}
assert(buttons(await send('country:DE', 'en')).some(b => b.callback_data === 'help:1'));
assert((await send('qr:DE', 'ru')).caption.startsWith('QR · '));
sdk.cache.clear();
source = {...fresh, countries: {}, median_ms: {}, iphone_profiles: {sing_box: 20, countries: []}};
assert((await send('/country', 'ru')).caption.includes(DIALOG.ru.no_countries));
source = fresh;

// An old list names the button that stands below it, on every card that says so.
const again = m => buttons(m).filter(b => plain(b.text) === DIALOG.ru.refresh_again).map(b => b.callback_data);
for (const [stamp, expected] of [[fresh.checked_at, []], ['2020-01-01T00:00:00Z', null]]) {
  sdk.cache.clear();
  source = {...fresh, checked_at: stamp};
  for (const action of ['iphone', 'country', 'country:1', 'country:DE', 'qr', 'qr:DE']) {
    const m = await send(action, 'ru');
    assert.equal(m.caption.includes(DIALOG.ru.stale), !expected, action);
    same(again(m), expected || [action]);
  }
}
source = {...fresh, countries: {...fresh.countries}, median_ms: {DE: true, NL: '1e309', FR: 1e50, GB: 15.9, JP: 51}};
delete source.countries.IT;
sdk.cache.clear();
same(buttons(await send('fast')).filter(b => /^country:/.test(b.callback_data)).map(b => b.callback_data), ['country:JP']);
// The flag of Italy is not the letters inside of "United Kingdom".
for (const text of ['>🇮🇹', '/country 🇮🇹', '/country ' + 'x'.repeat(60)]) {
  const m = await send(text);
  assert(m.caption.includes(DIALOG.en.missing) && !buttons(m).some(b => /^country:/.test(b.callback_data)), text);
}
// A greeting or a complaint is not a country that left the list, even without a list.
for (const text of ['Привет', 'не работает', 'iPhone', 'спасибо!']) {
  const m = await send('>' + text, 'ru');
  assert(m.caption.includes(DIALOG.ru.intro) && buttons(m).some(b => b.callback_data === 'help'), text);
}
assert((await send('>Зимбабве', 'ru')).caption.includes(DIALOG.ru.missing));
source = 'offline';
sdk.cache.clear();
assert((await send('>привет', 'ru')).caption.includes(DIALOG.ru.intro));
assert((await send('>Германия', 'ru')).caption.includes(DIALOG.ru.unavailable));
source = fresh;
sdk.cache.clear();
// One tap from every card to the choice of a friend.
for (const action of ['iphone', 'country:DE', 'android', 'desktop']) {
  assert(buttons(await send(action)).some(b => b.text === DIALOG.en.share && b.url?.startsWith('https://t.me/share/url?')), action);
}
// An address of the app that cannot be read for a moment does not take the button out of the menu.
{
  const id = ++counter, get = sdk.kv.get;
  await send('language:DE', 'ru', id);
  sdk.kv.get = async () => { throw Error(); };
  await send('/start', 'ru', id);
  sdk.kv.get = get;
  assert.equal(menus.get(id).web_app.url, rootUrl + '?lang=de');
}

// Regression checks for spaced commands, invalid app origin, corrupt cache, and introduce retry.
{
  const spacedHelp = await send('/help ', 'en');
  assert.ok(spacedHelp.caption.includes(DIALOG.en.askNet), '/help with trailing space');
  const spacedFast = await send('> /fast ', 'ru');
  assert.ok(spacedFast.caption.includes(DIALOG.ru.fastHint), '/fast with surrounding spaces');
  const spacedLangId = ++counter;
  const spacedLang = await send('/language  de ', 'ru', spacedLangId);
  assert.ok(spacedLang.caption.includes(DIALOG.de.intro), '/language with extra spaces');
  assert.equal(menus.get(spacedLangId).web_app.url, rootUrl + '?lang=de');
  calls.length = 0;
  await message({...payload('en', ++counter), text: '/success '});
  assert.equal(calls.length, 0, '/success with trailing space must remain blocked');

  // Non-tgcloud kv.get('app') value must not replace an existing personal tgcloud menu origin.
  const badOriginId = ++counter, origGet = sdk.kv.get;
  await send('language:DE', 'ru', badOriginId);
  sdk.kv.get = async () => 'https://untrusted.example/';
  try {
    await send('/start', 'ru', badOriginId);
    await send('language:FR', 'ru', badOriginId);
  } finally {
    sdk.kv.get = origGet;
  }
  assert.equal(menus.get(badOriginId).web_app.url, rootUrl + '?lang=fr');

  // Corrupt cached list entries must not short-circuit list() before fetching fresh data.
  await sdk.cache.set('fresh.json', {broken: true});
  await sdk.cache.set('proxies/telegram.json', {schema: 99});
  const recoveredCountries = await send('country', 'en');
  assert.ok(recoveredCountries.caption.includes(DIALOG.en.countryHint), 'corrupt fresh cache should refetch');
  const recoveredProxy = await send('proxy', 'en');
  assert.ok(buttons(recoveredProxy)[0].url.startsWith('https://t.me/socks?'), 'corrupt proxy cache should refetch');
  sdk.cache.clear();

  // tasks/introduce must preserve url when retrying at=0 after 429, and omit url for at=1.
  queue.length = 0;
  failures.set('setMyName', {parameters: {retry_after: 5}});
  await introduce({url: rootUrl});
  const retryTask = queue.shift();
  assert.equal(retryTask.at, 0);
  assert.equal(retryTask.url, rootUrl, 'retry of at=0 must keep url');
  queue.length = 0;
  await introduce({url: rootUrl});
  const nextTask = queue.shift();
  assert.equal(nextTask.at, 1);
  assert.equal(nextTask.url, undefined, 'enqueue of at=1 must not carry url');
}

assert(slowest < 3000);
console.log('24 locales, SDK handlers, QR, errors, profile, sharing OK. Slowest mocked call:', Math.ceil(slowest), 'ms');
