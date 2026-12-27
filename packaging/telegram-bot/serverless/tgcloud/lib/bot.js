// Written by packaging/telegram-bot/serverless.py from worker.js. Change it there.
import { api, cache, fetch, InputFile } from 'sdk';
import { ACTIONS, APP_STORE, DIALOG, LIMIT, LIST_BASE, makeQR } from './dialog.js';

async function requestJson(url, _options, limit) {
  // One run has three seconds, so the list is asked for once a minute and not at every tap.
  const kept = await cache.get('list').catch(() => null);
  if (kept) return {status: 200, body: kept};
  const response = await fetch(url);
  const text = await response.text();
  let body = null;
  if (text.length <= limit) try { body = JSON.parse(text); } catch { /* An unreadable list is no list. */ }
  if (!object(body)) body = null;
  if (body && response.status === 200) await cache.set('list', body, {ttl: 60}).catch(() => {});
  return {status: response.status, body};
}

const object = value => value !== null && typeof value === 'object' && !Array.isArray(value);

const count = n => Number.isSafeInteger(n) && n >= 0 && n <= 1000000;

const country = s => typeof s === 'string' && /^[A-Z]{2}$/.test(s);

function dialog(lang) {
  return Object.hasOwn(DIALOG, lang) ? {...DIALOG.en, ...DIALOG[lang]} : DIALOG.en;
}

function event(update) {
  const cb = update.callback_query;
  if (cb !== undefined && !object(cb)) return;
  const msg = (cb || update).message;
  if (!object(msg) || msg.chat?.type !== 'private' || msg.sender_chat || msg.via_bot ||
      msg.forward_origin || msg.business_connection_id) return;
  const actor = (cb || msg).from, id = actor?.id;
  if (actor?.is_bot !== false || !Number.isSafeInteger(id) || id < 1 || id >= 2 ** 52 || msg.chat.id !== id) return;
  const value = cb ? cb.data : msg.text;
  if (typeof value !== 'string' || value.length > 128) return;
  if (cb && (typeof cb.id !== 'string' || !/^[A-Za-z0-9_-]{1,128}$/.test(cb.id))) return;
  const match = cb ? /^([a-z]{2,12})(?::([A-Z]{2}|\d{1,2}))?(!?)$/.exec(value)
                   : /^\/([a-z]{2,12})(?:@[A-Za-z0-9_]{5,32})?(?: ([a-zA-Z]{2}))?$/.exec(value);
  if (!match) return;
  const qr = cb && match[1] === 'qr' && (!match[2] || country(match[2]));
  if (!qr && !Object.hasOwn(ACTIONS, match[1])) return;
  const lang = typeof actor.language_code === 'string' ? actor.language_code.slice(0, 32).toLowerCase().split(/[-_]/)[0] : '';
  const messageId = cb && Number.isSafeInteger(msg.message_id) && msg.message_id > 0 && msg.message_id < 2 ** 31
    ? msg.message_id : null;
  return {id, callback: cb?.id, messageId, alreadyThanked: match[3] === '!', action: qr ? 'qr' : ACTIONS[match[1]],
          arg: (match[2] || '').toUpperCase(), ui: dialog(lang)};
}

async function fresh() {
  try {
    const {status, body} = await requestJson(LIST_BASE + 'fresh.json', {cache: 'no-store'}, 262144);
    if (status !== 200 || !body || !count(body.published)) return;
    const stamp = body.checked_at;
    if (typeof stamp !== 'string' || !/^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$/.test(stamp)) return;
    const time = Date.parse(stamp);
    if (new Date(time).toISOString() !== stamp.replace('Z', '.000Z') || time > Date.now() + 300000) return;
    const profiles = object(body.iphone_profiles) ? body.iphone_profiles : null;
    const available = new Set(Array.isArray(profiles?.countries) ? profiles.countries.filter(country) : []);
    if (profiles && Object.hasOwn(profiles, 'by_format')) {
      const codes = profiles.by_format?.json;
      const offered = new Set(Array.isArray(codes) && codes.length <= 676 ? codes : []);
      for (const cc of available) if (!offered.has(cc)) available.delete(cc);
    }
    const counts = object(body.countries) ? Object.entries(body.countries).filter(([cc, n]) =>
      country(cc) && cc !== 'XX' && cc !== 'ZZ' && count(n) && n > 0 && n <= body.published) : [];
    // Match the country picker in docs/iphone.js.
    const min = counts.some(([, n]) => n >= 10) ? 10 : 1;
    const countries = new Map(counts.filter(([cc, n]) => n >= min && available.has(cc))
      .sort(([a, x], [b, y]) => y - x || a.localeCompare(b)));
    const age = Math.max(0, Date.now() - time);
    return {total: body.published, countries, age, stale: age > 86400000,
            ready: body.published > 0 && (!profiles || (count(profiles.sing_box) && profiles.sing_box > 0))};
  } catch { return; }
}

const rtl = ui => ['ar', 'fa', 'ur'].includes(ui.lang);

const direction = (ui, line) => rtl(ui) && /\p{Script=Arabic}/u.test(line) ? '\u200f' + line : line;

const button = (text, callback_data) => ({text, callback_data});

const steps = (...lines) => lines.map((line, i) => (i + 1) + '. ' + line).join('\n');

function number(ui, n) {
  const value = n.toLocaleString(ui.lang, {useGrouping: false});
  return rtl(ui) ? '\u2066' + value + '\u2069' : value;
}

function servers(ui, n) {
  const value = number(ui, n);
  if (ui.lang === 'ru') {
    const form = new Intl.PluralRules('ru').select(n);
    return value + ' ' + ({one: 'сервер', few: 'сервера', many: 'серверов'})[form];
  }
  if (ui.lang === 'en') return value + (n === 1 ? ' server' : ' servers');
  return ui.servers.replace('{n}', value);
}

function checked(ui, data, total = false) {
  const minutes = Math.floor(data.age / 60000);
  const [unit, scale] = minutes >= 1440 ? ['day', 1440] : minutes >= 60 ? ['hour', 60] : ['minute', 1];
  const when = minutes ? new Intl.RelativeTimeFormat(ui.lang).format(-Math.floor(minutes / scale), unit) : ui.now;
  let prefix = '';
  if (total) {
    if (ui.lang === 'ru') prefix = (data.stale ? 'В списке ' : 'Сейчас работает ') + servers(ui, data.total) + '. ';
    else if (ui.lang === 'en') prefix = servers(ui, data.total) + (data.stale ? ' on the list. ' : ' online. ');
    else if (data.stale) prefix = servers(ui, data.total) + '\n';
    else prefix = ui.working + ' · ' + number(ui, data.total) + '\n';
  }
  return prefix + ui.checked + ' ' + when + '.' + (data.stale ? '\n⚠ ' + ui.stale : '');
}

function region(ui, cc) {
  const names = new Intl.DisplayNames(ui.lang, {type: 'region', fallback: 'none'});
  const name = names.of(cc);
  if (!name) return '🌐 ' + names.of('ZZ');
  const flag = String.fromCodePoint(...[...cc].map(c => 0x1f1e6 + c.charCodeAt(0) - 65));
  return flag + ' ' + name;
}

function choices(ui, data, page) {
  const codes = [...data.countries], perPage = 12;
  if (page * perPage >= codes.length) page = 0;
  const rows = codes.slice(page * perPage, (page + 1) * perPage).map(([cc, n]) =>
    [button(region(ui, cc) + ' · ' + number(ui, n), 'country:' + cc)]);
  const nav = [button(ui.all, 'iphone')];
  if (page) nav.unshift(button('‹', 'country:' + (page - 1)));
  if ((page + 1) * perPage < codes.length) nav.push(button('›', 'country:' + (page + 1)));
  return [...rows, nav];
}

function share(ui) {
  return {text: ui.share, url: 'https://t.me/share/url?url=' + encodeURIComponent(ui.page) +
    '&text=' + encodeURIComponent(ui.shareText)};
}

async function screen({action, arg, ui}) {
  const menu = key => button(ui.labels[key], key);
  const home = [menu('iphone')], choose = [menu('country')];
  if (['android', 'desktop', 'proxy', 'help'].includes(action)) {
    const body = action === 'help' ? steps(ui.tip1, ui.tip2, ui.tip3) : ui[action + 'Intro'];
    return {title: 'Proxy Workbench · ' + ui.labels[action], body,
            rows: [[{text: ui.guide, url: ui.guides[action].url}], choose, home]};
  }

  const data = await fresh();
  const cc = country(arg) ? arg : 'ALL';
  const single = cc !== 'ALL';
  const add = {text: ui.add, url: ui.page + '?app=sing-box&country=' + cc};
  const qr = button(ui.qr, single ? 'qr:' + cc : 'qr');
  const title = ui.title;
  if ((data && !data.ready) || (single && !data?.countries.has(cc)) || (!data && action === 'country')) {
    const reason = !data ? ui.unavailable : !data.ready ? ui.noProfile : ui.noCountry;
    const retry = data?.ready ? choose : [{text: 'Safari · ' + ui.all, url: ui.page}];
    return {title, body: reason + (data ? '\n' + checked(ui, data) : ''),
            rows: [retry, home, [{text: ui.guide, url: ui.guides.iphone.url}]]};
  }
  if (action === 'country' && !single) {
    const body = (data.countries.size ? ui.choose : ui.noChoices) + '\n' + checked(ui, data);
    return {title: ui.labels.country, body, rows: choices(ui, data, Number(arg))};
  }
  const selection = single ? region(ui, cc) + ': ' + servers(ui, data.countries.get(cc)) : ui.all;
  const status = data ? checked(ui, data, !single) : ui.unavailable;
  if (action === 'qr') {
    const link = LIST_BASE + (single ? 'servers/' + cc + '.json' : 'iphone.json');
    return {title: 'Proxy Workbench · ' + selection, body: ui.scan + '\n\n' + status + '\n' + link,
            rows: [[add], [ui.guides.iphone]], photo: await qrPNG(link), thanks: data && !data.stale};
  }
  if (single) {
    return {title: selection, body: ui.selected + '\n\n' + status,
            rows: [[add], choose, [qr], [menu('help')], home], thanks: !data.stale};
  }
  return {title, body: steps(ui.step1, ui.step2, ui.step3) + '\n\n' + status,
          rows: [[{text: '1. ' + ui.install, url: APP_STORE}], [{...add, text: '2. ' + ui.add}],
                 choose, [menu('help')], [qr], [menu('android'), menu('desktop')], [menu('proxy')], [share(ui)]]};
}

function u32(n) {
  return new Uint8Array([n >>> 24, n >>> 16, n >>> 8, n]);
}

function joined(parts) {
  const out = new Uint8Array(parts.reduce((sum, part) => sum + part.length, 0));
  let at = 0;
  for (const part of parts) { out.set(part, at); at += part.length; }
  return out;
}

function chunk(name, data) {
  const tag = Uint8Array.from(name, c => c.charCodeAt(0));
  let crc = -1;
  for (const b of joined([tag, data])) {
    crc ^= b;
    for (let i = 0; i < 8; i++) crc = (crc >>> 1) ^ ((crc & 1) ? 0xedb88320 : 0);
  }
  return joined([u32(data.length), tag, data, u32(~crc)]);
}

// The runtime has no CompressionStream. A picture of one bit a pixel is small enough without it.
function stored(data) {
  const parts = [new Uint8Array([0x78, 0x01])];
  for (let at = 0; at < data.length; at += 65535) {
    const part = data.subarray(at, at + 65535), n = part.length;
    parts.push(new Uint8Array([at + n >= data.length ? 1 : 0, n & 255, n >> 8, ~n & 255, (~n >> 8) & 255]), part);
  }
  let a = 1, b = 0;
  for (const x of data) { a = (a + x) % 65521; b = (b + a) % 65521; }
  return joined([...parts, u32(b * 65536 + a)]);
}

function qrPNG(link) {
  const grid = makeQR(link);
  if (!grid) throw Error('no code');
  const size = (grid.length + 8) * 8, stride = size / 8 + 1;
  const pixels = new Uint8Array(size * stride).fill(255);
  for (let y = 0; y < size; y++) {
    pixels[y * stride] = 0;
    const row = grid[(y >> 3) - 4];
    if (row) row.forEach((dark, x) => { if (dark) pixels[y * stride + 5 + x] = 0; });
  }
  return joined([new Uint8Array([137, 80, 78, 71, 13, 10, 26, 10]),
    chunk('IHDR', new Uint8Array([...u32(size), ...u32(size), 1, 0, 0, 0, 0])),
    chunk('IDAT', stored(pixels)), chunk('IEND', new Uint8Array(0))]);
}

async function deliver({id, messageId, ui, alreadyThanked}, view, star) {
  const keyboard = view.rows.map(row => row.map(b => {
    const text = direction(ui, b.text);
    return b.callback_data ? button(text, b.callback_data + (star || alreadyThanked ? '!' : '')) : {...b, text};
  }));
  const fields = {chat_id: id, reply_markup: {inline_keyboard: keyboard}};
  const title = direction(ui, view.title);
  const lines = [...view.body.split('\n'), ui.caution];
  if (star) lines.push('', ui.star);
  const text = title + '\n\n' + lines.map(line => direction(ui, line)).join('\n');
  // Telegram indexes entities in UTF-16 code units, including both halves of each flag.
  const entities = [{type: 'bold', offset: 0, length: title.length}];
  if (star) entities.push({type: 'text_link', offset: text.length - ui.star.length, length: ui.star.length,
                           url: 'https://github.com/DavidVoitenko/proxy-workbench'});
  if (view.photo) {
    return api.sendPhoto({...fields, caption: text, caption_entities: entities,
                          photo: new InputFile(view.photo, 'vpn.png', {type: 'image/png'})});
  }
  const payload = {...fields, text, entities, link_preview_options: {is_disabled: true}};
  if (messageId) {
    try {
      return await api.editMessageText({...payload, message_id: messageId});
    } catch (error) {
      if (error?.code !== 400) throw error;
      if (/message is not modified/i.test(error.description || '')) return;
    }
  }
  return api.sendMessage(payload);
}

// Telegram keeps the number of a person for one minute here, and for a day after the words of thanks. Nothing else stays.
export async function answer(update) {
  const item = event(update);
  if (!item || await cache.incr('minute:' + item.id, 1, {ttl: 60}) > LIMIT) return;
  if (item.callback) await api.answerCallbackQuery({callback_query_id: item.callback}).catch(() => {});
  const view = await screen(item);
  const star = Boolean(view.thanks) && !item.alreadyThanked && await cache.add('thanked:' + item.id, 1, {ttl: 86400});
  try {
    await deliver(item, view, star);
  } catch (error) {
    if (star) await cache.delete('thanked:' + item.id);
    if (error?.code !== 403) throw error;        // The person has closed the chat.
  }
}

// The commands and both descriptions in one language. An empty code is the language of everybody else.
export async function introduce(language_code) {
  const ui = dialog(language_code);
  const commands = Object.entries(ui.labels).map(([command, text]) => ({command, description: direction(ui, text)}));
  await Promise.all([
    api.setMyCommands({language_code, commands}),
    api.setMyDescription({language_code, description: ui.description + '\n\n' + direction(ui, ui.caution)}),
    api.setMyShortDescription({language_code, short_description: ui.about}),
  ]);
}

export const languages = ['', ...Object.keys(DIALOG)];
