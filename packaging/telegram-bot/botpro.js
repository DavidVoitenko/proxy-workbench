import {api, cache, fetch, InputFile, kv} from 'sdk';
import {APP_STORE, BOT, DIALOG, GITHUB, LINKS, LIST_BASE, countryName, flag, fuzzyMatches, handoff, matches,
        page, parseFresh, parseHistory, proxyList, proxyUrl, ranked, shareUrl} from './dialog.js';

const link = (text, url) => ({text, url});
const primary = b => ({...b, style: 'success'});
const startApp = BOT + '?startapp';
const welcome = 'https://proxyworkbench.com/assets/readme/ru/hero-light.webp';
const appUrl = s => typeof s === 'string' && /^https:\/\/app[a-z0-9-]{1,60}\.tgcloud\.ai\/$/.test(s);
const cardUrl = (base, done) => appUrl(base) ? base + (done ? 'done.jpg' : 'card.jpg') : welcome;
// The app opens a screen in the language chosen in the chat. A t.me link carries both in one word.
const appAddress = (base, view, code) => {
  const own = appUrl(base), parts = own ? [view && 'view=' + view, code && 'lang=' + code] : [view, code];
  const tail = parts.filter(Boolean).join(own ? '&' : '-');
  return (own ? base : startApp) + (tail && (own ? '?' : '=') + tail);
};
const MAIL = 'contact@proxyworkbench.com';
// Someone who cannot read the current language still finds the English word.
const languageLabel = u => u.language + (u.lang === 'en' ? '' : ' · Language');
const regionLabel = (u, cc) => flag(cc) + ' ' + countryName(u.lang, cc);
const ago = (u, age) => {
  const minutes = Math.max(1, Math.floor(age / 60000)), hours = minutes >= 60;
  return u.checked + ' ' + new Intl.RelativeTimeFormat(u.lang)
    .format(-(hours ? Math.floor(minutes / 60) : minutes), hours ? 'hour' : 'minute');
};
const commands = u => ({start: u.free, ...u.labels, status: u.statusCmd, fast: u.fast, tv: u.tv, check: u.check, share: u.share,
                       links: u.links, language: languageLabel(u)});
const commandList = u => Object.entries(commands(u)).map(([command, text]) =>
  ({command, description: direction(u, text)}));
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

// A greeting or a question is not a country that left the list.
const places = () => Array.from({length: 676}, (_, i) => String.fromCharCode(65 + i / 26, 65 + i % 26))
  .filter(cc => countryName('en', cc) !== cc);
const isPlace = (lang, text) => places().some(cc => matches(lang, cc, text) || fuzzyMatches(lang, cc, text));

function decode(update) {
  const routes = {...ACTIONS, start: 'home', home: 'home', check: 'check', share: 'share',
                  success: 'success', devices: 'devices', fix: 'fix', links: 'links', fast: 'fast', tv: 'tv',
                  language: 'language', status: 'status'};
  let query = '', typed = false;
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
      const allowed = ['home', 'iphone', 'android', 'desktop', 'country', 'proxy', 'help', 'share', 'check', 'devices', 'links',
                       'fast', 'tv', 'language', 'status'];
      update = {message: {...update.message, text: '/' + (allowed.includes(target) ? target : 'home')}};
    } else if (countryCmd) {
      const arg = (countryCmd[1] || '').trim().replace(/^[!?.,;:\s]+|[!?.,;:\s]+$/g, '');
      // A flag names one country. As letters to look for, it would also find others: IT is in "United".
      const argEmoji = flagCode(arg);
      if (!argEmoji) query = arg;
      update = {message: {...update.message, text: '/country' + (argEmoji && ' ' + argEmoji)}};
    } else if (emojiCC) {
      update = {message: {...update.message, text: '/country ' + emojiCC}};
    } else if (search && !trimmed.startsWith('/')) {
      query = cleaned;
      typed = true;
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
  return {...item, query, typed, hasPhoto: !!update.callback_query?.message?.photo?.length};
}

async function fetchJsonCached(path, parse, limit) {
  try {
    const saved = await cache.get(path).catch(() => null);
    const cached = saved && parse(saved);
    if (cached) return cached;
    const response = await fetch(LIST_BASE + path);
    if (response.status !== 200) return;
    const raw = await response.text();
    if (typeof raw !== 'string' || raw.length > limit) return;
    const body = JSON.parse(raw), value = parse(body);
    if (value) await cache.set(path, body, {ttl: 60}).catch(() => {});
    return value;
  } catch { return; }
}

async function list(proxy = false) {
  return fetchJsonCached(proxy ? 'proxies/telegram.json' : 'fresh.json', proxy ? proxyList : ranked, proxy ? 32768 : 262144);
}

function statusAgo(u, age) {
  const minutes = Math.floor(Math.max(0, age) / 60000);
  if (!minutes) return u.now || new Intl.RelativeTimeFormat(u.lang).format(0, 'second');
  const [unit, scale] = minutes >= 1440 ? ['day', 1440] : minutes >= 60 ? ['hour', 60] : ['minute', 1];
  return new Intl.RelativeTimeFormat(u.lang).format(-Math.floor(minutes / scale), unit);
}

function statusCard(u, data, hist) {
  const pageUrl = u.lang === 'ru' ? 'https://proxyworkbench.com/status.ru.html' : 'https://proxyworkbench.com/status.html';
  const median = hist?.median24 ?? null;
  let sentence, detail = '', top = [];
  if (!data) {
    sentence = u.statusUnknown;
    detail = u.statusOffline;
  } else if (data.age > 43200000) {
    sentence = u.statusUnknown;
    detail = u.statusOld.replace('{when}', statusAgo(u, data.age));
  } else {
    const low = median !== null && data.total < median / 2;
    const when = statusAgo(u, data.age);
    if (data.age < 18000000 && data.total > 0 && !low) {
      sentence = u.statusOk.replace('{n}', String(data.total)).replace('{when}', when);
    } else {
      sentence = u.statusWarn;
      detail = String(data.total) + ' · ' + when;
    }
    top = [...(data.allCountries || data.countries)].slice(0, 5);
  }
  const lines = [sentence];
  if (detail) lines.push(detail);
  if (top.length) {
    lines.push('', u.statusTop);
    for (const [cc, n] of top) lines.push(regionLabel(u, cc) + ' · ' + n);
  }
  return {title: u.statusTitle, body: lines.join('\n'),
    rows: [[button(u.trouble, 'help:0')], [link(u.statusPage, pageUrl)],
           [button(u.refresh_again, 'status')]]};
}

const total = (u, data) => data.stale ? u.stale :
  u.servers.replace('{n}', String(data.total)) + ' · ' + ago(u, data.age);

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
  if (data.stale) rows.push([button(u.refresh_again, 'country' + (pageNo && !query ? ':' + pageNo : ''))]);
  rows.push(nav);
  return {title: u.labels.country, body: u.countryHint + (data.stale ? '\n' + u.stale : ''), rows};
}

// A short dialogue. Every question has a yes and a no, and every way ends with a working VPN or a person to ask.
// The numbers stay in the buttons of old messages: do not give a number another meaning.
const TALK = {
  0: {text: 'askNet', yes: 1, no: 3},
  1: {text: 'askOn', yes: 2, no: 4, back: 0},
  2: {text: 'askSite', no: 5, back: 1},
  3: {text: 'tryNet', yes: 1, no: 6, back: 0},
  4: {text: 'tryOn', yes: 2, no: 5, back: 1},
  5: {text: 'tryCountry', no: 6, back: 2},
  6: {text: 'askHelp', back: 0},
  7: {text: 'tryProxy', no: 6, back: 0},
};

function talk(u, origin, n, {pick, guide, check}) {
  const proxy = origin === 4;
  // A proxy works inside Telegram only: after the network comes the next proxy, not the switch of a VPN.
  if (proxy && [1, 2, 4, 5].includes(n)) n = 7;
  const step = TALK[n] || TALK[0], route = i => 'fix:' + (origin * 10 + i);
  const answers = [button(u.yes, step.yes ? route(step.yes) : 'success'), button(u.no, route(step.no))];
  const rows = {
    1: [answers, [guide(['help', 'iphone', 'android', 'desktop', 'proxy'][origin])]],
    2: [answers, [check]],
    5: [[primary(origin > 1 ? guide('country') : pick)], answers],
    6: [[primary(guide(proxy ? 'proxy' : 'help'))], [button(u.reset, route(0))]],
    7: [[primary(button(u.labels.proxy, 'proxy:1'))], answers],
  }[n] || [answers, [guide('help')]];
  return {title: u.trouble, body: u[step.text] + (n === 6 ? '\n' + MAIL : ''), urls: n === 6 ? [MAIL] : [], rows,
    back: step.back === undefined ? '' : route(step.back)};
}

async function screen({ui: u, action, arg, query, typed, code: chosen}, base) {
  const parents = ['home', 'iphone', 'android', 'desktop', 'proxy'];
  const parent = action === 'country' ? 1 : Math.max(0, parents.indexOf(action));
  const help = button(u.trouble, 'help:' + parent), success = button(u.success, 'success');
  // The web version of Telegram switches off a button that opens the inline mode.
  const more = link(u.share, shareUrl(u)), pick = button(u.labels.country, 'country');
  const guide = key => link(u.guide, u.guides[key].url);
  const app = (text, view) => appUrl(base) ? {text, web_app: {url: appAddress(base, view, chosen)}} :
    link(text, appAddress(base, view, chosen));
  const devices = ['iphone', 'android', 'desktop'].map((key, i) => button(i ? u.labels[key] : 'iPhone', key));
  if (action === 'home') return {
    title: 'Proxy Workbench', body: u.intro,
    rows: [[primary(app(u.setup, 'connect'))], devices, [button(u.tv, 'tv')],
      [button(u.fast, 'fast'), button('🌐 ' + u.name, 'language')],
      [link(u.news, LINKS.channel), link(u.site, LINKS.site)]],
  };
  if (typed && !isPlace(u.lang, query)) return {title: 'Proxy Workbench', body: u.intro,
    rows: [[primary(app(u.setup, 'connect'))], devices, [button(u.tv, 'tv')],
      [button(u.trouble, 'help')]]};
  if (action === 'language') {
    const names = Object.values(DIALOG).map(({lang, name}) =>
      button((lang === u.lang ? '✓ ' : '') + name, 'language:' + lang.toUpperCase()));
    return {title: languageLabel(u), body: u.languageHint,
      rows: Array.from({length: 8}, (_, i) => names.slice(i * 3, i * 3 + 3))};
  }
  if (action === 'tv') {
    const to = (text, name) => link(text, page(u, 'start/' + name));
    return {title: u.tv, body: u.tvHint, rows: [
      [to('Android TV', 'android-tv'), to('Fire TV', 'fire-tv')],
      [to('Apple TV', 'apple-tv'), to('Samsung · LG', 'tv-samsung-lg')],
      [to(u.otherTV, 'tv-brands')],
      [to('PlayStation', 'playstation'), to('Xbox', 'xbox')],
      [to('Nintendo Switch', 'nintendo-switch'), to('Steam Deck', 'steam-deck')],
      // The guide for OpenWrt exists in English and Russian.
      [to(u.router, 'home-router'), ...(['en', 'ru'].includes(u.lang) ? [to('OpenWrt', 'openwrt-vpn')] : [])],
      [to(u.wholeHome, 'home-gateway')]]};
  }
  if (action === 'links') {
    const items = accounts(u), buttons = items.map(([text, url]) => link(text, url));
    return {title: u.links, body: items.map(([text, url]) => text + ': ' + url).join('\n'), urls: items.map(i => i[1]),
      rows: [0, 2, 4].map(i => buttons.slice(i, i + 2))};
  }
  if (action === 'devices') return {title: u.devices,
    rows: [devices, [button(u.tv, 'tv')], [button(u.labels.proxy, 'proxy')]]};
  if (action === 'android' || action === 'desktop') {
    return {title: u.free + ' · ' + u.labels[action], body: u[action + 'Step'], caution: true,
      rows: [[primary(link(u.download, page(u, 'download') + (action === 'android' ? '#android' : '')))],
             [guide(action), help], [success, more]]};
  }
  if (action === 'check') return {title: u.check, body: u.privacy, rows: [[primary(app(u.check, 'check'))]]};
  if (action === 'help' || action === 'fix') {
    const step = Number(arg) || 0, check = primary(app(u.check, 'check'));
    const origin = Math.min(parents.length - 1, Math.max(0, action === 'help' ? step : Math.floor(step / 10)));
    const view = talk(u, origin, action === 'help' ? 0 : step % 10, {pick, guide, check});
    return {...view, back: view.back || parents[origin]};
  }
  if (action === 'share' || action === 'success') {
    return {title: action === 'success' ? u.success : 'Proxy Workbench · ' + u.free,
      body: action === 'success' ? u.openSource : u.intro,
      rows: [action === 'success' ? [primary(more), link(u.news, LINKS.channel)] : [primary(more)],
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
  if (action === 'status') {
    const [data, hist] = await Promise.all([
      fetchJsonCached('fresh.json', parseFresh, 262144),
      fetchJsonCached('history.json', parseHistory, 524288),
    ]);
    return statusCard(u, data, hist);
  }
  const data = await list();
  if (action === 'fast') {
    const quick = data ? [...data.countries.keys()].filter(cc => data.latency[cc] > 0).slice(0, 5) : [];
    if (data && !quick.length) return countries(u, data, '', '');
    const ms = new Intl.NumberFormat(u.lang, {style: 'unit', unit: 'millisecond', useGrouping: false});
    return {title: u.fast, body: data ? u.fastHint + '\n\n' + total(u, data) : u.unavailable,
      // One name in a row: the order is the answer.
      rows: [...quick.map(cc => [button(regionLabel(u, cc) + ' · ' + ms.format(data.latency[cc]), 'country:' + cc)]),
             [button(u.refresh_again, 'fast'), pick], [guide('country')]]};
  }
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
  const status = total(u, single ? {...data, total: data.countries.get(cc)} : data);
  // The words about an old list name this button.
  const again = data.stale ? [[button(u.refresh_again, action + (single ? ':' + cc : ''))]] : [];
  const add = link((single ? '' : '2. ') + u.add, handoff(u, cc));
  if (action === 'qr') {
    const url = LIST_BASE + (single ? 'servers/' + cc + '.json' : 'iphone.json');
    return {title: u.qr + ' · ' + selected, body: url + '\n' + status, qr: importLink(url), caution: true,
      rows: [[add], ...again, [guide('iphone')]], back: single ? 'country:' + cc : 'iphone'};
  }
  return {title: u.labels.iphone + ' · ' + selected, body: (single ? '' :
    '1. ' + u.install + ' · sing-box\n2. ' + u.add + ' · Safari\n3. ') + u.open + '\n\n' + status, caution: true,
    rows: [...(single ? [] : [[link('1. ' + u.install, APP_STORE)]]), [primary(add)],
      ...again, [pick, button('QR', 'qr' + (single ? ':' + cc : ''))], [help, success], [more]],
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
  for (const url of view.urls || []) {
    caption_entities.push({type: url === MAIL ? 'email' : 'url', offset: caption.indexOf(url), length: url.length});
  }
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
function menu(u, done, base, code) {
  return {type: 'web_app', text: u.setup, web_app: {url: appAddress(base, done && 'connect', code)}};
}

// The address in the personal menu button also keeps the chosen language. There is no user database:
// the cache only saves a call when someone taps several times within a minute.
const marked = button => {
  const code = /[=-]([a-z]{2})$/.exec(button?.web_app?.url || '')?.[1];
  return code && Object.hasOwn(DIALOG, code) ? code : '';
};
async function remembered(id) {
  const saved = await cache.get('lang:' + id).catch(() => null);
  if (typeof saved === 'string') return {code: Object.hasOwn(DIALOG, saved) ? saved : ''};
  const previous = await api.getChatMenuButton({chat_id: id}).catch(() => null);
  if (!previous) return {code: ''};
  const code = marked(previous);
  await keep(id, code);
  return {code, previous};
}
const keep = (id, code) => cache.set('lang:' + id, code || 'auto', {ttl: 60}).catch(() => {});

// A personalized menu remembers a confirmed setup and the language without keeping a user database.
async function personalize(item, base) {
  const chat_id = item.id, success = item.action === 'success';
  const previous = item.previous || await api.getChatMenuButton({chat_id});
  const done = /=connect\b/.test(previous?.web_app?.url || '');
  if (success && (done || !await cache.add('thanks:' + chat_id, 1, {ttl: 60}))) return false;
  // The first reading may have failed. Only a new choice replaces the language of the button itself.
  const code = item.picked ? item.code : marked(previous);
  // When the address of the app cannot be read, the button keeps its own.
  const own = /^https:\/\/app[a-z0-9-]{1,60}\.tgcloud\.ai\//.exec(previous?.web_app?.url || '')?.[0];
  const next = menu(code ? dialog(code) : item.ui, success || done, appUrl(base) ? base : own, code);
  if (previous?.text !== next.text || previous?.web_app?.url !== next.web_app.url) {
    await api.setChatMenuButton({chat_id, menu_button: next});
  }
  if (item.picked) {
    const scope = {type: 'chat', chat_id};
    await Promise.all([keep(chat_id, item.code), (item.code ? api.setMyCommands({scope, commands: commandList(item.ui)}) :
      api.deleteMyCommands({scope})).catch(() => {})]);
  }
  return success && !done;
}

// The language of Telegram needs no mark. Choosing it again returns the chat to following Telegram.
function pickLanguage(item, telegram) {
  const code = item.arg.toLowerCase();
  if (item.action !== 'language' || !Object.hasOwn(DIALOG, code)) return;
  Object.assign(item, {code: code === telegram ? '' : code, ui: dialog(code), action: 'home', arg: '', picked: true});
}

export async function answer(update) {
  const item = decode(update);
  if (!item) return;
  const {id, callback} = item, telegram = item.ui.lang;
  const [n, known] = await Promise.all([cache.incr('minute:' + id, 1, {ttl: 60}).catch(() => 1), remembered(id)]);
  const limited = n > LIMIT;
  Object.assign(item, known, known.code && {ui: dialog(known.code)});
  if (!limited) pickLanguage(item, telegram);
  const {ui, action} = item;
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
      [LIST_BASE, ...Object.values(DIALOG).map(u => u.openSource)].some(mark => caption.slice(0, 1024).includes(mark));
    const base = await kv.get('app').catch(() => null);
    const [view, star] = await Promise.all([screen(item, base),
      action === 'home' || action === 'success' ? personalize(item, base).catch(e => {
        // A lost choice must not look like a kept one.
        if (item.picked) throw e;
        return false;
      }) : false]);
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

// The language chosen in the chat goes before the language of Telegram.
export async function language({id, language_code: code}) {
  const chosen = Number.isSafeInteger(id) && (await remembered(id)).code;
  return dialog(chosen || (typeof code === 'string' ? code.slice(0, 32).toLowerCase().split(/[-_]/)[0] : ''));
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
    api.setMyCommands({language_code, commands: commandList(u)}),
    api.setMyDescription({language_code, description: fit([u.intro, u.openSource, u.caution].join('\n\n'),
      ['\n\n' + u.site + ': ' + LINKS.site, '\n' + u.news + ': ' + LINKS.channel], 512)}),
    api.setMyShortDescription({language_code, short_description: fit(u.intro + ' ' + u.openSource,
      [' · ' + short(LINKS.site), ' · ' + short(LINKS.channel)], 120)}),
    !language_code && api.setChatMenuButton({menu_button: menu(u, false, url || await kv.get('app').catch(() => null))}),
  ]);
}
