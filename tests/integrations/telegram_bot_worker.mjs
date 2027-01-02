// Run the actual module Worker with a fake clock and no network.
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {webcrypto} from 'node:crypto';
if (!globalThis.crypto) globalThis.crypto = webcrypto;
const file = new URL('../../packaging/telegram-bot/worker.js', import.meta.url);
const worker = (await import('data:text/javascript;base64,' + readFileSync(file).toString('base64'))).default;
const langs = JSON.parse(readFileSync(0, 'utf8'));
const origin = 'https://work.example.org';
const env = {BOT_TOKEN: '123456:' + 'T'.repeat(35), WEBHOOK_SECRET: 's'.repeat(40), WORKER_URL: origin};
const header = 'X-Telegram-Bot-Api-Secret-Token';
const checked = '2026-12-26T08:00:00Z';
const summary = {published: 32, checked_at: checked, countries: {AA: 15, BB: 10, CC: 5, DD: 2},
                 iphone_profiles: {sing_box: 32, countries: ['AA', 'CC', '../escape']}};
let fresh = summary, current = Date.parse(checked) + 3600000, number = 0, downloads = 0;
const outputs = [], failures = [], waits = [], unexpected = [];
const base = 'https://raw.githubusercontent.com/DavidVoitenko/proxy-workbench/servers/';
Date.now = () => current;
const timer = globalThis.setTimeout;
globalThis.setTimeout = (f, delay) => {
  if (delay >= 6000) return timer(f, delay);
  waits.push(delay);
  current += delay;
  queueMicrotask(f);
};
globalThis.fetch = async (url, opts) => {
  if (!opts.signal || opts.redirect !== 'error') unexpected.push('missing HTTPS guards');
  if (url === base + 'fresh.json') {
    downloads++;
    if (typeof fresh === 'function') return fresh();
    return Response.json(fresh);
  }
  if (!url.startsWith('https://api.telegram.org/bot' + env.BOT_TOKEN + '/')) {
    unexpected.push('unexpected URL');
    throw Error();
  }
  const method = url.split('/').pop();
  let payload;
  if (opts.body instanceof FormData) {
    const form = opts.body;
    payload = {photo: form.get('photo'), chat_id: Number(form.get('chat_id')), caption: form.get('caption'),
               caption_entities: JSON.parse(form.get('caption_entities')),
               reply_markup: JSON.parse(form.get('reply_markup'))};
  } else payload = JSON.parse(opts.body);
  outputs.push({method, ...payload});
  if (failures.length) {
    const [status, seconds, description] = failures.shift();
    if (status === -1) throw Error();
    if (status !== 200) return Response.json({ok: false, error_code: status, description,
                                              parameters: {retry_after: seconds}}, {status});
  }
  return Response.json({ok: true, result: true});
};
function request(path, body, secret = env.WEBHOOK_SECRET, type = 'application/json') {
  return worker.fetch(new Request(origin + path, {method: 'POST', headers: {[header]: secret, 'Content-Type': type},
    body: typeof body === 'string' ? body : JSON.stringify(body)}), env);
}
function make(text, lang = 'ru-RU', id = 100) {
  const from = {id, is_bot: false, language_code: lang, first_name: '<unsafe-name>'};
  const message = {from, chat: {id, type: 'private'}, text, message_id: 735};
  return text.startsWith('/') ? {update_id: ++number, message} :
    {update_id: ++number, callback_query: {id: 'cb_' + number, from, message, data: text}};
}
const post = (body, ...args) => request('/telegram', body, ...args);
async function send(...args) {
  const before = outputs.length;
  const event = make(...args);
  assert.equal((await post(event)).status, 200);
  assert.equal(outputs.length, before + (event.callback_query ? 2 : 1));
  if (event.callback_query) assert.deepEqual(outputs.at(-2), {method: 'answerCallbackQuery', callback_query_id: event.callback_query.id});
  const result = outputs.at(-1);
  if (result.method !== 'sendPhoto') {
    assert.equal(result.method, event.callback_query ? 'editMessageText' : 'sendMessage');
    assert.equal(result.message_id, event.callback_query ? 735 : undefined);
    assert.equal(result.link_preview_options.is_disabled, true);
  } else {
    assert.match(args[0], /^qr(:[A-Z]{2})?!?$/);
    assert.equal(result.photo.type, 'image/png');
    assert.ok(result.caption.length <= 1024);
  }
  const title = (result.text ?? result.caption).split('\n')[0];
  assert.deepEqual((result.entities ?? result.caption_entities)[0], {type: 'bold', offset: 0, length: title.length});
  assert.ok(!JSON.stringify(result).includes('unsafe-name'));
  assert.ok(!result.parse_mode);
  return result;
}
const rows = item => item.reply_markup.inline_keyboard;
const buttons = item => rows(item).flat().filter(b => b.callback_data);
const links = item => rows(item).flat().filter(b => b.url).map(b => b.url);
const labels = item => rows(item).flat().map(b => b.text);
const hasStar = item => {
  const star = (item.entities ?? item.caption_entities).find(e => e.type === 'text_link');
  if (!star) return false;
  assert.equal(star.url, 'https://github.com/DavidVoitenko/proxy-workbench');
  assert.match((item.text ?? item.caption).slice(star.offset, star.offset + star.length), /GitHub\.$/);
  return true;
};

const start = make('/start');
assert.equal((await worker.fetch(new Request(origin + '/telegram'), env)).status, 405);
assert.equal((await post(start, '')).status, 403);
assert.equal((await post(start, 'x'.repeat(40))).status, 403);
assert.equal((await post(start, env.WEBHOOK_SECRET, 'text/plain')).status, 415);
assert.equal((await post('x'.repeat(65537))).status, 400);
assert.equal((await post('{')).status, 400);
assert.equal((await post([])).status, 400);
assert.equal((await post({update_id: true})).status, 400);
const group = make('/iphone');
group.message.chat.type = 'group';
const other = make('iphone');
other.callback_query.from = {id: 300, is_bot: false};
const robot = make('/iphone');
robot.message.from.is_bot = true;
for (const item of [group, other, robot, make('country:../'), make('/<a>'), make('/constructor'),
                    make('qr:../'), make('qr:12'), make('qr:DE/a'), make('/qr'), make('/qr DE'),
                    make('qr:DE!!'), make('country:../!'), make('/country DE!')]) await post(item);
assert.equal(outputs.length + downloads, 0);
assert.equal((await request('/enable', {}, 'no')).status, 403);
assert.equal((await worker.fetch(new Request('https://other.example.org/enable',
  {method: 'POST', headers: {[header]: env.WEBHOOK_SECRET}}), env)).status, 404);
assert.equal(outputs.length, 0);
assert.equal((await request('/enable?part=6', {})).status, 400);
assert.equal((await request('/enable?part=2', {}, 'no')).status, 403);
assert.equal((await request('/disable', {}, 'no')).status, 403);
assert.equal(outputs.length, 0);
let path = '/enable';
for (let part = 1; part <= 5; part++) {
  const before = outputs.length;
  const response = await request(path, {});
  assert.ok(outputs.length - before <= 50);
  if (part === 5) assert.equal(response.status, 200);
  else {
    assert.equal(response.status, 307);
    path = '/enable?part=' + (part + 1);
    assert.equal(response.headers.get('Location'), origin + path);
  }
}
assert.deepEqual(outputs.pop(), {method: 'setWebhook', url: origin + '/telegram', secret_token: env.WEBHOOK_SECRET,
                                allowed_updates: ['message', 'callback_query']});
assert.equal(outputs.length, 75);
const profiles = {};
for (const lang of ['', ...Object.keys(langs)]) {
  const [menu, long, short] = outputs.filter(o => o.language_code === lang);
  assert.deepEqual([menu.method, long.method, short.method], ['setMyCommands', 'setMyDescription', 'setMyShortDescription']);
  const dialog = langs[lang || 'en'];
  assert.deepEqual(menu.commands.map(c => c.command), Object.keys(dialog.guides));
  assert.ok(menu.commands.every(c => c.description.length > 0 && c.description.length <= 256));
  assert.ok(long.description.includes('Proxy Workbench') && long.description.includes(dialog.caution));
  assert.ok(long.description.length <= 512 && short.short_description.length <= 120);
  assert.ok(short.short_description.includes('Proxy Workbench'));
  if (lang === 'ru' || lang === 'en') profiles[lang] = {
    commands: menu.commands, description: long.description, about: short.short_description,
  };
  if (lang === 'ru') assert.equal(menu.commands.at(-1).description, 'Не подключается');
}
outputs.length = 0;
failures.push([429, 15]);
assert.equal((await request('/enable', {})).status, 503);
assert.equal(outputs.length, 1);
assert.equal(outputs.pop().method, 'setMyCommands');
current += 15000;
failures.push([429, 1], [502], [200], [400]);
assert.equal((await request('/enable', {})).status, 400);
assert.deepEqual(outputs.splice(0).map(o => o.method), ['setMyCommands', 'setMyCommands', 'setMyCommands', 'setMyDescription']);
assert.deepEqual(waits.slice(-2), [1000, 2000]);
assert.equal((await request('/disable', {})).status, 200);
assert.equal(outputs.pop().method, 'deleteWebhook');
await Promise.all([post(start), post(start)]);
await post(start);
assert.equal(downloads, 1);
assert.equal(outputs.length, 1);
const home = outputs[0];
assert.equal(home.method, 'sendMessage');
assert.equal(home.photo, undefined);
assert.equal(home.text.split('\n')[0], 'Proxy Workbench: бесплатный VPN на iPhone');
assert.match(home.text, /1\. .*sing-box.*App Store\.\n2\. .*Добавить наш VPN.*Safari.*\n3\. .*переключатель/);
assert.ok(home.text.includes('32 сервера') && home.text.includes('1 час назад'));
assert.ok(home.text.includes('незнакомые люди') && !home.text.includes('UTC') && !hasStar(home));
const appStore = 'https://apps.apple.com/app/id6785326793';
const russian = 'https://proxyworkbench.com/iphone.ru.html', english = 'https://proxyworkbench.com/iphone.html';
assert.deepEqual(links(home).slice(0, 2), [appStore, russian + '?app=sing-box&country=ALL']);
assert.deepEqual(labels(home), ['1. Установить приложение', '2. Добавить наш VPN', 'Выбрать страну',
  'Не подключается', 'Показать QR-код для другого телефона', 'Android', 'Компьютер',
  'Прокси для Telegram', 'Рассказать другу']);
let commonQR;
for (const {callback_data: command} of buttons(home)) {
  const response = await send(command);
  assert.ok(links(response).every(u => u.startsWith('https://proxyworkbench.com/')));
  if (command === 'country') {
    assert.deepEqual(buttons(response).filter(b => b.callback_data.startsWith('country:')).map(b => b.callback_data), ['country:AA']);
    assert.ok(!labels(response).join().includes('AA · 15'));
  } else if (command === 'qr') {
    commonQR = response;
    assert.ok(response.caption.includes(base + 'iphone.json') && response.caption.includes('На другом'));
    assert.ok(hasStar(response));
  } else {
    assert.ok(links(response)[0].endsWith(({android: 'phone-android', desktop: 'connect',
                                            proxy: 'free-telegram-proxy', help: 'it-does-not-work'})[command] + '.ru.html'));
    assert.equal(buttons(response).at(-1).callback_data, 'iphone');
    assert.ok(!hasStar(response));
  }
}
const chosen = await send('country:AA');
assert.ok(chosen.text.includes('15 серверов') && !hasStar(chosen));
assert.ok(links(chosen)[0].endsWith('country=AA'));
assert.equal(buttons(chosen)[1].callback_data, 'qr:AA');
for (const key of ['/country BB', '/country CC']) {
  const invalid = await send(key);
  assert.equal(invalid.method, 'sendMessage');
  assert.ok(!hasStar(invalid) && !links(invalid).some(link => link.includes('country=')));
}
const outputsBefore = outputs.length;
for (let i = 0; i < 6; i++) await post(make('/help'));
assert.equal(outputs.length - outputsBefore, 2);
await send('/help', 'en', 200);
current += 60000;
await send('/help');
const chosenQR = await send('qr:AA');
assert.ok(chosenQR.caption.includes(base + 'servers/AA.json') && !hasStar(chosenQR));
assert.ok(links(chosenQR)[0].endsWith('country=AA'));
assert.deepEqual((await send('iphone')).reply_markup, home.reply_markup);
assert.equal((await send('qr:BB')).photo, undefined);

const data = {published: 1763, checked_at: checked, countries: {FR: 20, DE: 100, NL: 36, CA: 9, US: 21},
              iphone_profiles: {sing_box: 48, countries: ['FR', 'DE', 'NL', 'CA', '../escape']}};
fresh = data;
current = Date.parse(checked) + 4 * 3600000;
const displays = {};
let id = 400;
for (const [lang, dialog] of Object.entries(langs)) {
  const language = lang.toUpperCase() + '-XX';
  const result = await send('/iphone', language, ++id);
  const code = lang === 'zh' ? 'zh-CN' : lang;
  const page = lang === 'en' ? english : 'https://proxyworkbench.com/iphone.' + code + '.html';
  assert.ok(result.text.includes(dialog.caution) && result.text.length < 1024);
  assert.deepEqual(links(result).slice(0, 2), [appStore, page + '?app=sing-box&country=ALL']);
  const share = new URL(links(result).at(-1));
  assert.equal(share.origin + share.pathname, 'https://t.me/share/url');
  assert.equal(share.searchParams.get('url'), page);
  assert.match(share.searchParams.get('text'), /Proxy Workbench/);
  assert.equal(share.searchParams.size, 2);
  assert.ok(!share.href.includes('country=') && !share.href.includes(base));
  const place = await send('country', language, id);
  assert.deepEqual(buttons(place).map(b => b.callback_data), ['country:DE', 'country:NL', 'country:FR', 'iphone']);
  const country = await send('country:DE', language, id);
  assert.equal(links(country)[0], page + '?app=sing-box&country=DE');
  assert.ok(hasStar(country));
  const qrAction = buttons(country).find(b => b.callback_data.startsWith('qr:')).callback_data;
  assert.equal(qrAction, 'qr:DE!');
  const qr = await send(qrAction, language, id);
  assert.ok(!hasStar(qr) && qr.caption.includes(base + 'servers/DE.json'));
  assert.ok(qr.caption.includes(dialog.caution) && qr.caption.length < 1024);
  assert.deepEqual(rows(qr)[1][0].url, dialog.guides.iphone.url);
  const guides = {};
  for (const command of ['help', 'android', 'desktop', 'proxy']) {
    const guide = await send(command, language, id);
    assert.deepEqual(links(guide), [dialog.guides[command].url]);
    assert.ok(guide.text.includes(dialog.caution) && !hasStar(guide));
    const label = dialog.menu.flat().find(b => b.callback_data === (command === 'help' ? 'iphone' : command)).text;
    assert.ok((command === 'help' ? labels(guide) : labels(result)).some(text => text.includes(label)));
    guides[command] = guide;
  }
  if (['ar', 'fa', 'ur'].includes(lang)) {
    assert.match(labels(place)[0], /^\u200f🇩🇪 .* · \u2066\p{Number}+\u2069$/u);
    assert.ok(country.text.startsWith('\u200f🇩🇪 ') && result.text.includes('\u200f' + dialog.caution));
    assert.ok(result.text.includes('Install the free sing-box app'));
    assert.ok(!result.text.includes('\u200f1. Install'));
    assert.match(labels(result)[0], /^\u200f1\. \p{Script=Arabic}/u);
    assert.ok(country.text.includes(new Intl.RelativeTimeFormat(lang).format(-4, 'hour')));
  }
  if (lang === 'ar') assert.ok(labels(place)[0].includes('ألمانيا') && country.text.includes('ألمانيا'));
  if (lang === 'ru' || lang === 'en') {
    const ru = lang === 'ru';
    const name = ru ? 'Германия' : 'Germany';
    assert.equal(labels(place)[0], '🇩🇪 ' + name + ' · 100');
    assert.ok(country.text.startsWith('🇩🇪 ' + name + (ru ? ': 100 серверов' : ': 100 servers')));
    assert.equal(labels(country)[0], ru ? 'Добавить наш VPN' : 'Add our VPN');
    assert.ok(result.text.includes(ru ? '1763 сервера. Проверено 4 часа назад' : '1763 servers online. Checked 4 hours ago'));
    assert.ok(share.searchParams.get('text').includes(ru ? 'три шага' : 'three steps'));
    const tips = guides.help.text.split('\n').filter(line => /^\d\. /.test(line));
    assert.equal(tips.length, 3);
    for (const [i, tip] of (ru ? ['Обновите профиль', 'другую страну', 'мобильную сеть'] :
                                ['Refresh the profile', 'another country', 'mobile data']).entries()) {
      assert.ok(tips[i].includes(tip));
    }
    assert.ok(tips[2].includes('Wi-Fi'));
    assert.deepEqual((await send('iphone', lang, id)).text, result.text);
    displays[lang] = {home: result, place, country, qr, ...guides, common: await send('qr', lang, ++id)};
  }
}
// A Worker without this chat in memory still recognises a previously shown invitation.
const nextCountry = await send('country!', 'ru', ++id);
assert.equal(buttons(nextCountry)[0].callback_data, 'country:DE!');
assert.ok(!hasStar(await send(buttons(nextCountry)[0].callback_data, 'ru', id)));
assert.ok(!hasStar(await send('qr:DE!', 'ru', ++id)));
for (const [lang, expected] of [['xx', 'en'], [null, 'en'], ['zh_Hant', 'zh']]) {
  const result = await send('/help', lang, ++id);
  assert.deepEqual(links(result), [langs[expected].guides.help.url]);
  assert.ok(result.text.includes(langs[expected].caution));
}
for (const [amount, expected] of [[1, '1 сервер.'], [2, '2 сервера.'], [11, '11 серверов.'], [21, '21 сервер.']]) {
  fresh = {...summary, published: amount};
  assert.ok((await send('/start', 'ru', ++id)).text.includes(expected));
}
for (const [age, expected] of [[0, 'только что'], [60, '1 минуту назад'], [300, '5 минут назад']]) {
  fresh = {...data, checked_at: new Date(current - age * 1000).toISOString().replace('.000Z', 'Z')};
  assert.ok((await send('/start', 'ru', ++id)).text.includes(expected));
}
current = Date.parse(checked) + 86400000;
fresh = data;
assert.doesNotMatch((await send('/start', 'ru', ++id)).text, /24 час/);
current += 1;
for (const lang of ['ru', 'en']) {
  const old = await send('/iphone', lang, ++id);
  assert.match(old.text, lang === 'ru' ? /старше 24 часов/ : /older than 24 hours/);
  assert.doesNotMatch(old.text, /Сейчас работает|online/);
  const oldCountry = await send('country:DE', lang, id);
  assert.ok(!hasStar(oldCountry) && oldCountry.text.includes('⚠'));
  assert.ok(!hasStar(await send('qr', lang, id)));
  // The words name a button, so it stands on every card that says them.
  for (const action of ['iphone', 'country', 'country:DE', 'qr', 'qr:DE']) {
    const names = buttons(await send(action, lang, ++id)).filter(b => b.callback_data === action).map(b => b.text);
    assert.deepEqual(names, [lang === 'ru' ? 'Обновить список' : 'Update list'], action);
  }
  displays[lang].old = old;
}
fresh = {...summary, countries: {}, iphone_profiles: {sing_box: 1, countries: []}, published: 150};
for (const c of 'ABCDEFGHIJKLMNO') { fresh.countries['A' + c] = 10; fresh.iphone_profiles.countries.push('A' + c); }
assert.ok(buttons(await send('/country')).some(b => b.callback_data === 'country:1'));
assert.ok(buttons(await send('country:1')).some(b => b.callback_data === 'country:AO'));
for (fresh of [{published: '<b>injected</b>', checked_at: checked}, {...summary, checked_at: '2026-02-31T00:00:00Z'},
               () => new Response('x'.repeat(262145)), () => new Response(null, {status: 503}), () => { throw Error(); }]) {
  const result = await send('/iphone', 'en', ++id);
  assert.ok(result.text.includes('List unavailable') && !result.text.includes('injected'));
  assert.ok(!result.text.includes('ago') && !hasStar(result));
  assert.equal(links(result)[1], english + '?app=sing-box&country=ALL');
}
current = Date.parse(checked) + 26 * 3600000;
const recent = {...data, checked_at: '2026-12-27T06:00:00Z'};
for (const lang of ['ru', 'en']) {
  fresh = () => { throw Error(); };
  const lost = await send('qr:DE', lang, ++id);
  assert.equal(lost.method, 'editMessageText');
  assert.ok(!hasStar(lost) && !links(lost).some(link => link.includes('country=')));
  displays[lang].offline = await send('/start', lang, id);
  displays[lang].lost = lost;
  const offlineQR = await send('qr', lang, id);
  assert.ok(!hasStar(offlineQR) && offlineQR.caption.includes(base + 'iphone.json'));
  displays[lang].offlineQR = offlineQR;
  fresh = {...recent, iphone_profiles: {sing_box: 0}};
  const empty = await send('/iphone', lang, id);
  assert.equal(empty.method, 'sendMessage');
  assert.ok(!hasStar(empty) && !buttons(empty).some(b => b.callback_data === 'qr'));
  assert.equal((await send('qr', lang, id)).photo, undefined);
  displays[lang].empty = empty;
  fresh = {...recent, iphone_profiles: {sing_box: 1, countries: []}};
  displays[lang].noChoices = await send('/country', lang, id);
  displays[lang].gone = await send('country:DE', lang, id);
  assert.ok(!hasStar(displays[lang].gone));
  assert.deepEqual(buttons(displays[lang].noChoices).map(b => b.callback_data), ['iphone']);
  fresh = recent;
  assert.ok(hasStar(await send('country:DE', lang, id)));
}
fresh = {checked_at: checked, published: 10, countries: {AA: 10}};
assert.ok((await send('qr')).caption.includes(base + 'iphone.json'));
assert.equal((await send('/country AA')).method, 'sendMessage');
fresh = recent;

// The same button can be tapped twice. A no-op edit needs no extra message.
failures.push([200], [400, 0, 'Bad Request: message is not modified']);
await send('help', 'ru', ++id);
failures.push([200], [400, 0, "Bad Request: message can't be edited"]);
const fallback = make('android', 'ru', ++id);
assert.equal((await post(fallback)).status, 200);
assert.deepEqual(outputs.slice(-3).map(o => o.method), ['answerCallbackQuery', 'editMessageText', 'sendMessage']);
assert.ok(!('message_id' in outputs.at(-1)));
assert.equal(outputs.at(-1).text, outputs.at(-2).text);
assert.deepEqual(outputs.at(-1).reply_markup, outputs.at(-2).reply_markup);
for (const message_id of [undefined, 0, -1, 2 ** 32, '9']) {
  const uneditable = make('desktop', 'ru', ++id);
  uneditable.callback_query.message.message_id = message_id;
  assert.equal((await post(uneditable)).status, 200);
  assert.equal(outputs.at(-1).method, 'sendMessage');
}
const failedEdit = make('country:DE', 'ru', ++id);
failures.push([200], [429, 15]);
assert.equal((await post(failedEdit)).status, 503);
assert.equal(outputs.at(-1).method, 'editMessageText');
assert.equal((await post(failedEdit)).status, 503);
current += 15000;
assert.equal((await post(failedEdit)).status, 200);
assert.ok(hasStar(outputs.at(-1)));
assert.ok(!hasStar(await send('qr:DE', 'ru', id)));
const offline = make('help', 'ru', ++id);
failures.push([200], [-1]);
assert.equal((await post(offline)).status, 503);
assert.equal(outputs.at(-1).method, 'editMessageText');
assert.equal((await post(offline)).status, 200);
const concurrent = ++id, offset = outputs.length;
await Promise.all([post(make('country:DE', 'en', concurrent)), post(make('qr', 'en', concurrent))]);
assert.equal(outputs.slice(offset).filter(item => item.reply_markup && hasStar(item)).length, 1);
current += 60000;
failures.push([429, 2], [502]);
const retried = make('/help');
const before = outputs.length;
assert.equal((await post(retried)).status, 200);
assert.deepEqual(waits.slice(-2), [2000, 2000]);
assert.equal(outputs.length - before, 3);
await post(retried);
assert.equal(outputs.length - before, 3);
failures.push([500], [503], [504]);
const down = make('/help');
assert.equal((await post(down)).status, 503);
assert.equal((await post(down)).status, 200);
failures.push([429, 15]);
const busy = make('/android');
assert.equal((await post(busy)).status, 503);
assert.equal((await post(busy)).status, 503);
current += 15000;
assert.equal((await post(busy)).status, 200);
failures.push([403]);
assert.equal((await post(make('/proxy'))).status, 200);
// Commands with leading, trailing, or repeated spaces should still be accepted.
const spacedStart = await send('/start ', 'ru', ++id);
assert.ok(spacedStart.text.includes('Proxy Workbench'));
const spacedHelpEvent = make('/help ', 'en', ++id);
spacedHelpEvent.message.text = ' /help ';
const spacedBefore = outputs.length;
assert.equal((await post(spacedHelpEvent)).status, 200);
assert.equal(outputs.length, spacedBefore + 1);
const spacedHelp = outputs.at(-1);
assert.deepEqual(links(spacedHelp), [langs.en.guides.help.url]);
const spacedCountry = await send('/country  DE ', 'en', ++id);
assert.equal(links(spacedCountry)[0], english + '?app=sing-box&country=DE');
assert.deepEqual(unexpected, []);
const png = async result => Buffer.from(await result.photo.arrayBuffer()).toString('base64');
process.stdout.write(JSON.stringify(process.argv.includes('--screens') ? {displays, profiles} :
  [await png(commonQR), await png(chosenQR)]));
