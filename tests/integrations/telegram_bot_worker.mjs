// Run the actual module Worker with a fake clock and no network.
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {webcrypto} from 'node:crypto';
if (!globalThis.crypto) globalThis.crypto = webcrypto;
const file = new URL('../../packaging/telegram-bot/worker.js', import.meta.url);
const worker = (await import('data:text/javascript;base64,' + readFileSync(file).toString('base64'))).default;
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
               reply_markup: JSON.parse(form.get('reply_markup'))};
  } else payload = JSON.parse(opts.body);
  outputs.push({method, ...payload});
  if (failures.length) {
    const [status, seconds] = failures.shift();
    return Response.json({ok: false, error_code: status, parameters: {retry_after: seconds}}, {status});
  }
  return Response.json({ok: true, result: true});
};
function request(path, body, secret = env.WEBHOOK_SECRET, type = 'application/json') {
  return worker.fetch(new Request(origin + path, {method: 'POST', headers: {[header]: secret, 'Content-Type': type},
    body: typeof body === 'string' ? body : JSON.stringify(body)}), env);
}
function make(text, lang = 'ru-RU', id = 100) {
  const from = {id, is_bot: false, language_code: lang, first_name: '<unsafe-name>'};
  const message = {from, chat: {id, type: 'private'}, text};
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
  assert.ok(!JSON.stringify(result).includes('unsafe-name'));
  assert.ok(!result.parse_mode);
  return result;
}
const rows = item => item.reply_markup.inline_keyboard;
const buttons = item => rows(item).flat().filter(b => b.callback_data);
const links = item => rows(item).flat().filter(b => b.url).map(b => b.url);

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
for (const item of [group, other, robot, make('country:../'), make('/<a>'), make('/constructor')]) await post(item);
assert.equal(outputs.length + downloads, 0);
assert.equal((await request('/enable', {}, 'no')).status, 403);
assert.equal((await worker.fetch(new Request('https://other.example.org/enable',
  {method: 'POST', headers: {[header]: env.WEBHOOK_SECRET}}), env)).status, 404);
assert.equal(outputs.length, 0);
assert.equal((await request('/enable', {})).status, 200);
assert.deepEqual(outputs.pop(), {method: 'setWebhook', url: origin + '/telegram', secret_token: env.WEBHOOK_SECRET,
                                allowed_updates: ['message', 'callback_query']});
assert.equal((await request('/disable', {})).status, 200);
assert.equal(outputs.pop().method, 'deleteWebhook');
await Promise.all([post(start), post(start)]);
await post(start);
assert.equal(downloads, 1);
assert.equal(outputs.length, 1);
const home = outputs[0];
assert.equal(home.method, 'sendPhoto');
assert.equal(home.photo.type, 'image/png');
assert.ok(home.caption.includes('32') && home.caption.includes('2026-12-26 08:00 UTC'));
assert.ok(home.caption.includes('незнакомые люди') && home.caption.includes(base + 'iphone.json'));
assert.equal(links(home)[0], 'https://proxyworkbench.com/iphone.ru.html?app=sing-box&country=ALL');
assert.deepEqual(buttons(home).map(b => b.text),
  ['VPN на iPhone', 'Android', 'Компьютер', 'Сменить страну', 'Прокси для Telegram', 'Не работает']);
for (const {callback_data: command} of buttons(home)) {
  const response = await send(command);
  assert.ok(links(response).every(u => u.startsWith('https://proxyworkbench.com/')));
  if (command === 'country') {
    assert.deepEqual(buttons(response).filter(b => b.callback_data.startsWith('country:')).map(b => b.callback_data), ['country:AA']);
  } else if (command === 'iphone') assert.equal(response.method, 'sendPhoto');
  else assert.ok(links(response)[0].endsWith(({android: 'phone-android', desktop: 'connect',
                                              proxy: 'free-telegram-proxy', help: 'it-does-not-work'})[command] + '.ru.html'));
}
const chosen = await send('country:AA');
assert.ok(chosen.caption.includes('AA · 15') && chosen.caption.includes(base + 'servers/AA.json'));
assert.ok(links(chosen)[0].endsWith('country=AA'));
assert.equal((await send('/country BB')).method, 'sendMessage');
assert.equal((await send('/country CC')).method, 'sendMessage');
const outputsBefore = outputs.length;
for (let i = 0; i < 6; i++) await post(make('/help'));
assert.equal(outputs.length - outputsBefore, 2);
await send('/help', 'en', 200);
current += 60000;
await send('/help');
const langs = JSON.parse(readFileSync(0, 'utf8'));
let id = 400;
for (const [lang, dialog] of Object.entries(langs)) {
  const result = await send('/iphone', lang.toUpperCase() + '-XX', ++id);
  assert.deepEqual(rows(result).slice(-4), dialog.menu);
  assert.deepEqual(rows(result)[1][0], dialog.guides.iphone);
  assert.ok(result.caption.includes(dialog.caution) && result.caption.length < 1024);
}
assert.deepEqual(rows(await send('/help', 'xx')).slice(-4), langs.en.menu);
assert.deepEqual(rows(await send('/help', null)).slice(-4), langs.en.menu);
assert.deepEqual(rows(await send('/help', 'zh_Hant')).slice(-4), langs.zh.menu);
current += 86400000;
assert.ok((await send('/iphone', 'en')).caption.includes('older than 24 hours'));
fresh = {...summary, countries: {}, iphone_profiles: {sing_box: 1, countries: []}, published: 150};
for (const c of 'ABCDEFGHIJKLMNO') { fresh.countries['A' + c] = 10; fresh.iphone_profiles.countries.push('A' + c); }
assert.ok(buttons(await send('/country')).some(b => b.callback_data === 'country:1'));
assert.ok(buttons(await send('country:1')).some(b => b.callback_data === 'country:AO'));
for (fresh of [{published: '<b>injected</b>', checked_at: checked}, {...summary, checked_at: '2026-02-31T00:00:00Z'},
               () => new Response('x'.repeat(262145)), () => { throw Error(); }]) {
  const result = await send('/iphone', 'en');
  assert.ok(result.caption.includes('List unavailable') && !result.caption.includes('injected'));
}
fresh = {...summary, iphone_profiles: {sing_box: 0}};
assert.equal((await send('/iphone')).method, 'sendMessage');
fresh = {checked_at: checked, published: 10, countries: {AA: 10}};
assert.ok((await send('/iphone')).caption.includes(base + 'iphone.json'));
assert.equal((await send('/country AA')).method, 'sendMessage');
fresh = summary;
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
assert.deepEqual(unexpected, []);
const png = async result => Buffer.from(await result.photo.arrayBuffer()).toString('base64');
process.stdout.write(JSON.stringify([await png(home), await png(chosen)]));
