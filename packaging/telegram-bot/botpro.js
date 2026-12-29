import {api, cache, fetch, InputFile, kv} from 'sdk';
import {APP_STORE, BOT, DIALOG, GITHUB, LINKS, LIST_BASE, countryName, flag, fuzzyMatches, handoff, matches,
        page, proxyList, proxyUrl, ranked, shareUrl} from './dialog.js';

const link = (text, url) => ({text, url});
const primary = b => ({...b, style: 'success'});
const startApp = BOT + '?startapp';
const welcome = 'https://proxyworkbench.com/assets/readme/ru/hero-light.webp';
const appUrl = s => typeof s === 'string' && /^https:\/\/app[a-z0-9-]{1,60}\.tgcloud\.ai\/$/.test(s);
const cardUrl = (base, done) => appUrl(base) ? base + (done ? 'done.jpg' : 'card.jpg') : welcome;
const regionLabel = (u, cc) => flag(cc) + ' ' + countryName(u.lang, cc);
const ago = (u, age) => {
  const minutes = Math.max(1, Math.floor(age / 60000)), hours = minutes >= 60;
  return u.checked + ' ' + new Intl.RelativeTimeFormat(u.lang)
    .format(-(hours ? Math.floor(minutes / 60) : minutes), hours ? 'hour' : 'minute');
};
const commands = u => ({start: u.free, ...u.labels, check: u.check, share: u.share, links: u.links});
// Every address that the bot and the app show. The labels are the same in the buttons and in /links.
const accounts = u => [[u.news, LINKS.channel], [u.site, LINKS.site], ['GitHub', LINKS.github],
  ['YouTube', LINKS.youtube], ['TikTok', LINKS.tiktok], ['Instagram', LINKS.instagram]];
const short = url => url.replace(/^https:\/\//, '').replace(/\/$/, '');
// Adds each piece to a description only while the whole text still fits.
const fit = (text, parts, max) => parts.reduce((out, part) => (out + part).length <= max ? out + part : out, text);

function flagCode(text) {
  const chars = [...text.trim()];
  if (chars.length !== 2) return '';
  const codes = chars.map(c => c.codePointAt(0));
  if (codes.some(n => n < 0x1f1e6 || n > 0x1f1ff)) return '';
  return String.fromCharCode(codes[0] - 0x1f1e6 + 65, codes[1] - 0x1f1e6 + 65);
}

function decode(update) {
  const routes = {...ACTIONS, start: 'home', home: 'home', check: 'check', share: 'share',
                  success: 'success', devices: 'devices', fix: 'fix', links: 'links'};
  let query = '';
  if (!update.callback_query && typeof update.message?.text === 'string') {
    const raw = update.message.text;
    if (raw.length > 128) return;
    const trimmed = raw.trim();
    const startLink = /^\/start(?:@[A-Za-z0-9_]{5,32})?(?:\s+([A-Za-z0-9_-]{1,64}))?$/.exec(trimmed);
    const countryCmd = /^\/country(?:@[A-Za-z0-9_]{5,32})?(?:\s+(.*))?$/u.exec(trimmed);
    const emojiCC = flagCode(trimmed);
    const cleaned = trimmed.replace(/^[!?.,;:\s]+|[!?.,;:\s]+$/g, '');
    const search = /^[\p{L}\p{M}][\p{L}\p{M} .'’-]{0,47}$/u.exec(cleaned);
    if (startLink) {
      const target = startLink[1];
      const allowed = ['home', 'iphone', 'android', 'desktop', 'country', 'proxy', 'help', 'share', 'check', 'devices', 'links'];
      update = {message: {...update.message, text: '/' + (allowed.includes(target) ? target : 'home')}};
    } else if (countryCmd) {
      const arg = (countryCmd[1] || '').trim().replace(/^[!?.,;:\s]+|[!?.,;:\s]+$/g, '');
      const argEmoji = flagCode(arg);
      query = argEmoji || (arg.length <= 48 ? arg : '');
      update = {message: {...update.message, text: '/country'}};
    } else if (emojiCC) {
      query = emojiCC;
      update = {message: {...update.message, text: '/country'}};
    } else if (search && !trimmed.startsWith('/')) {
      query = cleaned;
      update = {message: {...update.message, text: '/country'}};
    }
  }
  let item = event(update, routes);
  if (!item && typeof update.callback_query?.data === 'string' &&
      update.callback_query.data.length > 0 && update.callback_query.data.length <= 64) {
    item = event({callback_query: {...update.callback_query, data: 'home'}}, routes);
    if (item) item.obsolete = true;
  }
  if (!item && !update.callback_query && update.message) {
    const raw = update.message.text;
    const blocked = typeof raw === 'string' &&
      (raw.length > 128 || /^\/success(?:@[A-Za-z0-9_]{5,32})?$/.test(raw.trim()));
    if (!blocked) item = event({message: {...update.message, text: '/home'}}, routes);
  }
  if (!item || (item.action === 'success' && !item.callback)) return;
  return {...item, query, hasPhoto: !!update.callback_query?.message?.photo?.length};
}

async function list(proxy = false) {
  const path = proxy ? 'proxies/telegram.json' : 'fresh.json';
  const parse = proxy ? proxyList : ranked;
  try {
    const saved = await cache.get(path).catch(() => null);
    if (saved) return parse(saved);
    const response = await fetch(LIST_BASE + path);
    if (response.status !== 200) return;
    const raw = await response.text();
    if (typeof raw !== 'string' || raw.length > (proxy ? 32768 : 262144)) return;
    const body = JSON.parse(raw), value = parse(body);
    if (value) await cache.set(path, body, {ttl: 60}).catch(() => {});
    return value;
  } catch { return; }
}

function countries(u, data, arg, query) {
  if (!data.countries.size) return {title: u.countries, body: u.no_countries,
    rows: [[button(u.refresh, 'country')], [button(u.all, 'iphone')]]};
  const allCodes = [...data.countries.keys()];
  let codes = query ? allCodes.filter(cc => matches(u.lang, cc, query)) : allCodes;
  if (query && !codes.length) codes = allCodes.filter(cc => fuzzyMatches(u.lang, cc, query));
  if (!codes.length) return {title: u.countries, body: u.missing,
    rows: [[button(u.labels.country, 'country')], [button(u.all, 'iphone')]]};
  const pageNo = Math.min(Number(arg) || 0, Math.floor((codes.length - 1) / 10));
  const shown = codes.slice(pageNo * 10, pageNo * 10 + 10);
  // Two short names share a row. A long name keeps a whole row instead of turning into a code.
  const rows = [];
  let half;
  for (const cc of shown) {
    const choice = button(regionLabel(u, cc) + ' · ' + data.countries.get(cc), 'country:' + cc);
    if (choice.text.length > 23) rows.push([choice]);
    else if (half) half = void half.push(choice);
    else rows.push(half = [choice]);
  }
  const nav = [button(u.all, 'iphone')];
  if (!query && pageNo) nav.unshift(button('‹', 'country:' + (pageNo - 1)));
  if (!query && codes.length > (pageNo + 1) * 10) nav.push(button('›', 'country:' + (pageNo + 1)));
  if (query) rows.push([button(u.labels.country, 'country')]);
  rows.push(nav);
  return {title: u.labels.country, body: u.countryHint + (data.stale ? '\n' + u.stale : ''), rows};
}

async function screen({ui: u, action, arg, query}, base) {
  const parents = ['home', 'iphone', 'android', 'desktop', 'proxy'];
  const parent = action === 'country' ? 1 : Math.max(0, parents.indexOf(action));
  const help = button(u.trouble, 'help:' + parent), success = button(u.success, 'success');
  const more = button(u.share, 'share'), pick = button(u.labels.country, 'country');
  const guide = key => link(u.guide, u.guides[key].url);
  const app = (text, screen) => appUrl(base) ? {text, web_app: {url: base + '?view=' + screen}} :
    link(text, startApp + '=' + screen);
  const devices = ['iphone', 'android', 'desktop'].map((key, i) => button(i ? u.labels[key] : 'iPhone', key));
  if (action === 'home') return {
    title: 'Proxy Workbench', body: u.intro,
    rows: [[primary(app(u.setup, 'connect'))], devices, [link(u.news, LINKS.channel), link(u.site, LINKS.site)]],
  };
  if (action === 'links') {
    const items = accounts(u), buttons = items.map(([text, url]) => link(text, url));
    return {title: u.links, body: items.map(([text, url]) => text + ': ' + url).join('\n'), urls: items.map(i => i[1]),
      rows: [0, 2, 4].map(i => buttons.slice(i, i + 2))};
  }
  if (action === 'devices') return {title: u.devices, rows: [devices, [button(u.labels.proxy, 'proxy')]]};
  if (action === 'android' || action === 'desktop') {
    return {title: u.free + ' · ' + u.labels[action], body: u[action + 'Step'], caution: true,
      rows: [[primary(link(u.download, page(u, 'download') + (action === 'android' ? '#android' : '')))],
             [guide(action), help], [success, more]]};
  }
  if (action === 'check') return {title: u.check, body: u.privacy, rows: [[primary(app(u.check, 'check'))]]};
  if (action === 'help' || action === 'fix') {
    const step = Number(arg) || 0;
    const origin = Math.min(parents.length - 1, Math.max(0, action === 'help' ? step : Math.floor(step / 10)));
    const n = action === 'help' ? 0 : Math.min(step % 10, 2);
    const route = i => 'fix:' + (origin * 10 + i);
    return {title: u.trouble + ' · ' + (n + 1) + '/3', body: [u.switchNetwork, u.fix_country, u.pending][n],
      rows: [[primary(n === 2 ? app(u.check, 'check') : button(u.next, route(n + 1)))],
             [n === 1 ? (origin > 1 ? guide('country') : pick) : guide('help'), success]],
      back: n ? route(n - 1) : parents[origin] || 'home'};
  }
  if (action === 'share' || action === 'success') {
    // The web version of Telegram switches off a button that opens the inline mode.
    const send = link(u.share, shareUrl(u));
    return {title: action === 'success' ? u.success : 'Proxy Workbench · ' + u.free,
      body: action === 'success' ? u.openSource : u.intro,
      rows: [action === 'success' ? [primary(send), link(u.news, LINKS.channel)] : [primary(send)],
             [app(u.setup, 'connect')]]};
  }
  if (action === 'proxy') {
    const data = await list(true);
    if (!data) return {title: u.labels.proxy, body: u.unavailable,
      rows: [[button(u.refresh, 'proxy')], [link(u.guide, page(u, 'telegram-proxy'))]]};
    const i = (Number(arg) || 0) % data.rows.length, row = data.rows[i];
    const info = (row.kind === 'mtproto' ? 'MTProto' : 'SOCKS5') + ' · ' + row.server + ':' + row.port;
    return {title: u.labels.proxy + ' · ' + (i + 1) + '/' + data.rows.length,
      body: [info, u.proxyNote, data.stale && u.old].filter(Boolean).join('\n'),
      rows: [[primary(link(u.apply, proxyUrl(row)))],
        [data.rows.length > 1 ? button(u.next, 'proxy:' + ((i + 1) % data.rows.length)) : button(u.refresh, 'proxy'),
         guide('proxy')], [help, success]]};
  }
  const data = await list();
  const code = query.toUpperCase();
  const cc = country(arg) ? arg : (data && /^[a-z]{2}$/i.test(query) && data.countries.has(code)) ? code : 'ALL';
  if (!data && action === 'iphone') {
    return {title: u.labels.iphone, body: u.unavailable, caution: true,
      rows: [[link('1. ' + u.install, APP_STORE)], [primary(link('2. ' + u.add, u.page))],
             [button(u.refresh, 'iphone'), help]]};
  }
  if (!data || (cc !== 'ALL' && !data.countries.has(cc))) {
    return {title: u.labels.iphone, body: data ? u.missing : u.unavailable,
      rows: [[data ? pick : button(u.refresh, action + (arg ? ':' + arg : ''))], [link('Safari · ' + u.all, u.page)]]};
  }
  if (action === 'country' && cc === 'ALL') return {...countries(u, data, arg, query), back: 'iphone'};
  const single = cc !== 'ALL', selected = single ? regionLabel(u, cc) : u.all;
  const count = u.servers.replace('{n}', String(single ? data.countries.get(cc) : data.total));
  const status = data.stale ? u.stale : count + ' · ' + ago(u, data.age);
  const add = link((single ? '' : '2. ') + u.add, handoff(u, cc));
  if (action === 'qr') {
    const url = LIST_BASE + (single ? 'servers/' + cc + '.json' : 'iphone.json');
    return {title: u.qr + ' · ' + selected, body: url + '\n' + status, qr: importLink(url), caution: true,
      rows: [[add], [guide('iphone')]], back: single ? 'country:' + cc : 'iphone'};
  }
  return {title: u.labels.iphone + ' · ' + selected, body: (single ? '' :
    '1. ' + u.install + ' · sing-box\n2. ' + u.add + ' · Safari\n3. ') + u.open + '\n\n' + status, caution: true,
    rows: [...(single ? [] : [[link('1. ' + u.install, APP_STORE)]]), [primary(add)],
      [pick, button('QR', 'qr' + (single ? ':' + cc : ''))], [help, success], [more]],
    back: single ? 'country' : 'home'};
}

function markup(u, view, action, star) {
  const rows = [...view.rows];
  if (action !== 'home') rows.push([button((rtl(u) ? '› ' : '‹ ') + u.back, view.back || 'home')]);
  const title = direction(u, view.title);
  const caption = [title, view.body, view.caution && u.caution, star && u.star].filter(Boolean)
    .map((s, i) => i ? direction(u, s) : s).join('\n\n');
  const caption_entities = [{type: 'bold', offset: 0, length: title.length}];
  if (star) caption_entities.push({type: 'text_link', url: GITHUB, length: u.star.length,
                                  offset: caption.length - u.star.length});
  for (const url of view.urls || []) caption_entities.push({type: 'url', offset: caption.indexOf(url), length: url.length});
  return {caption, caption_entities, reply_markup: {inline_keyboard: rows.map(row =>
    row.map(b => ({...b, text: direction(u, b.text)})))}};
}

async function deliver(item, view, base, star) {
  const {id: chat_id, messageId, ui, action} = item;
  const {reply_markup, ...caption} = markup(ui, view, action, star);
  const photo = view.qr ? new InputFile(qrPNG(view.qr), 'vpn.png', {type: 'image/png'}) :
    cardUrl(base, action === 'success');
  const fields = {chat_id, reply_markup};
  if (messageId) {
    const edit = {...fields, message_id: messageId};
    try {
      if (item.hasPhoto && !view.qr && action !== 'success' && !item.otherPhoto) return await api.editMessageCaption({...edit, ...caption});
      return await api.editMessageMedia({...edit, media: {type: 'photo', media: photo, ...caption}});
    } catch (e) {
      if (e?.code !== 400) throw e;
      if (/not modified/i.test(e.description)) return;
    }
  }
  try {
    return await api.sendPhoto({...fields, ...caption, photo});
  } catch (e) {
    if (e?.code !== 400 || /chat not found/i.test(e.description)) throw e;
    return api.sendMessage({...fields, text: caption.caption, entities: caption.caption_entities,
      link_preview_options: {is_disabled: true}});
  }
}

// The menu opens the app by its own address. The web version of Telegram ignores a t.me link here.
function menu(u, done, base) {
  const url = appUrl(base) ? base + (done ? '?view=connect' : '') : startApp + (done ? '=connect' : '');
  return {type: 'web_app', text: u.setup, web_app: {url}};
}

// A personalized menu remembers a confirmed setup without keeping a user database.
async function personalize(item, base) {
  const chat_id = item.id, success = item.action === 'success';
  const previous = await api.getChatMenuButton({chat_id});
  const done = /=connect$/.test(previous?.web_app?.url || '');
  if (success && (done || !await cache.add('thanks:' + chat_id, 1, {ttl: 60}))) return false;
  const next = menu(item.ui, success || done, base);
  if (previous?.text !== next.text || previous?.web_app?.url !== next.web_app.url) {
    await api.setChatMenuButton({chat_id, menu_button: next});
  }
  return success && !done;
}

export async function answer(update) {
  const item = decode(update);
  if (!item) return;
  const {id, callback, ui, action} = item;
  const n = await cache.incr('minute:' + id, 1, {ttl: 60}).catch(() => 1);
  const limited = n > LIMIT;
  const notice = limited ? ui.wait : item.obsolete ? ui.refresh + ' · /start' : '';
  if (callback) await api.answerCallbackQuery({callback_query_id: callback, ...(notice ? {text: notice} : {})})
    .catch(() => {});
  try {
    if (limited) {
      if (!callback && n === LIMIT + 1) await api.sendMessage({chat_id: id, text: ui.wait});
      return;
    }
    const caption = update.callback_query?.message?.caption;
    // A code and the card of success have a picture of their own.
    item.otherPhoto = typeof caption === 'string' &&
      [LIST_BASE, ui.openSource].some(mark => caption.slice(0, 1024).includes(mark));
    const base = await kv.get('app').catch(() => null);
    const [view, star] = await Promise.all([screen(item, base),
      action === 'home' || action === 'success' ? personalize(item, base).catch(() => false) : false]);
    await deliver(item, view, base, star);
  } catch (e) {
    if (e?.code === 403 || (e?.code === 400 && /chat not found/i.test(e.description))) return;
    if (e?.code === 429) {
      // The API may reject all outgoing messages for the duration of a flood wait.
      const delay = e.parameters?.retry_after;
      await cache.set('minute:' + id, LIMIT, {ttl: Number.isInteger(delay) ? Math.min(60, Math.max(1, delay)) : 60})
        .catch(() => {});
      return;
    }
    throw e;
  }
}

export function language(code) {
  return dialog(typeof code === 'string' ? code.slice(0, 32).toLowerCase().split(/[-_]/)[0] : '');
}

export async function card(u) {
  const base = await kv.get('app').catch(() => null);
  const url = cardUrl(base);
  return {type: 'photo', id: 'vpn-' + u.lang, photo_url: url, thumbnail_url: url,
    title: 'Proxy Workbench · ' + u.free, caption: u.intro + '\n' + u.openSource + '\n' + BOT + '?start=home',
    reply_markup: {inline_keyboard: [[primary(link(u.setup, BOT + '?start=home'))]]}};
}

export const languages = ['', ...Object.keys(DIALOG)];

export async function introduce(language_code, url) {
  const u = dialog(language_code);
  if (!language_code && url !== undefined) {
    if (!appUrl(url)) throw Error('Expected https://app<id>.tgcloud.ai/');
    await kv.set('app', url);
  }
  await Promise.all([
    api.setMyName({language_code, name: 'Proxy Workbench · ' + u.free}),
    api.setMyCommands({language_code, commands: Object.entries(commands(u)).map(([command, text]) =>
      ({command, description: direction(u, text)}))}),
    api.setMyDescription({language_code, description: fit([u.intro, u.openSource, u.caution].join('\n\n'),
      ['\n\n' + u.site + ': ' + LINKS.site, '\n' + u.news + ': ' + LINKS.channel], 512)}),
    api.setMyShortDescription({language_code, short_description: fit(u.intro + ' ' + u.openSource,
      [' · ' + short(LINKS.site), ' · ' + short(LINKS.channel)], 120)}),
    !language_code && api.setChatMenuButton({menu_button: menu(u, false, url || await kv.get('app').catch(() => null))}),
  ]);
}
