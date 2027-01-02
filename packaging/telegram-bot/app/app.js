import {DIALOG, APP_STORE, LINKS, LIST_BASE, countryName, flag, fuzzyMatches, handoff, matches, page,
        proxyList, proxyUrl, ranked, shareUrl} from './common.js';
import {parseTrace, readText} from './trace.js';

const $ = selector => document.querySelector(selector);
const root = document.documentElement;
const icons = {
  connect: 'M12 2v10 M6.5 5.5a9 9 0 1 0 11 0',
  countries: 'M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0M2 12h20M12 2c-6 5-6 15 0 20 6-5 6-15 0-20',
  proxy: 'M3 11 21 3l-4 18-6-5-3 3v-6l9-6-7 7 1 2',
  check: 'M3 18a10 10 0 1 1 18 0M12 15l5-6M5 10l1 1M12 5v2M11 16a1 1 0 1 0 2 0 1 1 0 1 0-2 0',
  help: 'M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0M9 9a3 3 0 1 1 5 2.25Q12 12 12 14M12 17v.15',
  share: 'M5 10H3v11h18V10h-2M12 15V2m-5 5 5-5 5 5',
  search: 'M17 10a7 7 0 1 1-14 0 7 7 0 1 1 14 0M15 15l6 6',
  back: 'M15 5l-7 7 7 7', arrow: 'M9 5l7 7-7 7',
  external: 'M5 19 19 5M6 5h13v13', tick: 'M5 12l5 5L20 6',
  star: 'm12 2 3.1 6.4 7 1-5.1 5 1.2 7-6.2-3.3-6.2 3.3 1.2-7-5.1-5 7-1z',
  reload: 'M21 11a9 9 0 1 0-2 7M21 4v7h-7',
  lock: 'M5 10h14v11H5zM8 10V7a4 4 0 0 1 8 0v3M12 14v3',
  info: 'M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0M12 11v6M12 7v.2',
  expand: 'M4 10V4h6M14 4h6v6M20 14v6h-6M10 20H4v-6',
  home: 'M2 11 12 2l10 9M5 9v12h14V9M10 21v-7h4v7',
  download: 'M12 2v13M6 9l6 6 6-6M4 17v4h16v-4',
  channel: 'M3 9v6h4l8 5V4L7 9zM18.5 8.5a5 5 0 0 1 0 7',
  site: 'M3 5h18v14H3zM3 9h18M6 7h.1M9 7h.1',
  github: 'M8 7l-5 5 5 5M16 7l5 5-5 5M14 4l-4 16',
  youtube: 'M3 8a3 3 0 0 1 3-3h12a3 3 0 0 1 3 3v8a3 3 0 0 1-3 3H6a3 3 0 0 1-3-3zM10 9v6l5-3z',
  tiktok: 'M14 3v12.5a3.5 3.5 0 1 1-3.5-3.5M14 3c.3 3 2.2 4.8 5 5',
  instagram: 'M7 3h10a4 4 0 0 1 4 4v10a4 4 0 0 1-4 4H7a4 4 0 0 1-4-4V7a4 4 0 0 1 4-4zM16 12a4 4 0 1 1-8 0 4 4 0 0 1 8 0M17.5 6.5v.1',
};
function icon(key) {
  const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
  const path = document.createElementNS(svg.namespaceURI, 'path');
  svg.setAttribute('viewBox', '0 0 24 24');
  svg.setAttribute('aria-hidden', 'true');
  svg.setAttribute('class', key);
  path.setAttribute('d', icons[key]);
  svg.append(path);
  return svg;
}
function el(tag, cls, ...children) {
  const node = document.createElement(tag);
  node.className = cls;
  node.append(...children.filter(c => c !== null && c !== undefined && c !== false));
  return node;
}
function btn(cls, action, ...children) {
  const node = el('button', cls, ...children);
  node.onclick = action;
  return node;
}
function named(node, title) {
  node.setAttribute('aria-label', title);
  return node;
}
function toggle(node, active) {
  node.setAttribute('aria-pressed', String(active));
  return node;
}
const note = text => el('p', 'note', icon('info'), el('span', '', text));
const external = (label, url, key = 'external') => btn('row', () => open(url), icon(key), label, icon('external'));
const account = (label, handle, url, key) => btn('row', () => open(url), icon(key),
  el('span', '', el('strong', '', label), el('small', '', el('bdi', '', handle))), icon('external'));
const status = text => {
  const node = el('p', 'status', text);
  node.setAttribute('role', 'status');
  return node;
};

const views = ['connect', 'countries', 'proxy', 'check', 'help'];
const main = $('main');
const query = new URLSearchParams(location.search);
const supported = version => tg?.isVersionAtLeast?.(version);
const touch = () => { if (supported('6.1')) tg.HapticFeedback?.selectionChanged(); };
let tg, u, view, device, selected = 'ALL', proxyIndex = 0, filter = '', favoritesOnly = false;
let before, after, checking = false, failed = false, sharePending = false, interacted = false;
const historyStack = [];
const marks = {iphone: new Set(), android: new Set(), desktop: new Set()};
const feeds = {countries: {}, proxy: {}};
const favorites = new Set();
try {
  const raw = localStorage.getItem('pw.favorites') || '[]';
  const list = raw.length < 4096 && JSON.parse(raw);
  if (Array.isArray(list)) for (const cc of list) if (typeof cc === 'string' && /^[A-Z]{2}$/.test(cc)) favorites.add(cc);
} catch { /* Device storage may be unavailable. */ }

function open(url) {
  if (url.startsWith('https://t.me/') && supported('6.1') && tg.openTelegramLink) tg.openTelegramLink(url);
  else if (tg?.openLink) tg.openLink(url);
  else window.open(url, '_blank', 'noopener,noreferrer');
}

function share() {
  if (sharePending) return;
  if (!supported('8.0') || !tg.Serverless?.call || !tg.shareMessage) return open(shareUrl(u));
  const fallback = () => {
    if (sharePending !== timer) return;
    clearTimeout(timer);
    sharePending = false;
    open(shareUrl(u));
  };
  const timer = setTimeout(fallback, 5000);
  sharePending = timer;
  try {
    tg.Serverless.call('share', {}, (error, data) => {
      if (sharePending !== timer) return;
      clearTimeout(timer);
      sharePending = false;
      if (error || !data?.id || typeof data.id !== 'string' || data.id.length > 256) open(shareUrl(u));
      else try { tg.shareMessage(data.id); } catch { open(shareUrl(u)); }
    });
  } catch { fallback(); }
}

function theme() {
  const dark = tg?.colorScheme ? tg.colorScheme === 'dark' : matchMedia('(prefers-color-scheme: dark)').matches;
  root.dataset.theme = dark ? 'dark' : 'light';
  const color = dark ? '#141b18' : '#ece8e0';
  if (supported('6.9')) tg.setHeaderColor?.(color);
  if (supported('6.1')) tg.setBackgroundColor?.(color);
  for (const edge of ['top', 'left', 'right', 'bottom']) {
    const n = (tg?.safeAreaInset?.[edge] || 0) + (tg?.contentSafeAreaInset?.[edge] || 0);
    root.style.setProperty('--' + edge, 'max(env(safe-area-inset-' + edge + ', 0px),' + n + 'px)');
  }
  const orb = $('.orb img');
  if (orb) orb.src = dark ? 'button-off-dark.webp' : 'button-off.webp';
}

function go(target, back = false) {
  interacted = true;
  if (target === view && !back) return;
  if (!back && target !== 'connect') {
    if (historyStack.length === 8) historyStack.shift();
    historyStack.push(view);
  }
  if (target === 'connect') historyStack.length = 0;
  touch();
  view = target;
  filter = '';
  favoritesOnly = false;
  render(true);
}
function previous() { go(historyStack.pop() || 'connect', true); }
function countryLabel(cc) {
  return cc === 'ALL' ? u.all : flag(cc) + ' ' + countryName(u.lang, cc);
}
function steps() {
  if (device === 'iphone') return [
    [u.install, 'sing-box · App Store', () => open(APP_STORE)],
    [u.add, 'Safari · sing-box', () => {
      if (selected !== 'ALL' && !feeds.countries.value?.countries.has(selected)) return go('countries');
      open(handoff(u, selected));
    }],
    [u.enable, 'sing-box', () => go('check')],
  ];
  const android = device === 'android';
  return [[u.download, android ? 'Workbench VPN · Android' : 'Windows · macOS · Linux',
           () => open(page(u, 'download') + (android ? '#android' : ''))],
          [u.install, android ? 'Workbench VPN' : 'Proxy Workbench', () => open(u.guides[device].url)],
          [u.connect, android ? u.androidStep : u.desktopStep, () => go('check')]];
}

function connect() {
  const controls = el('div', 'devices');
  for (const [id, label] of [['iphone', 'iPhone'], ['android', 'Android'], ['desktop', u.labels.desktop]]) {
    controls.append(toggle(btn('', () => {
      interacted = true;
      device = id;
      touch();
      render();
      $('.devices [aria-pressed=true]').focus({preventScroll: true});
    }, label), id === device));
  }
  const tasks = steps(), done = marks[device];
  const next = tasks.findIndex((_, i) => !done.has(i));
  const [label, , act] = tasks[next] || [u.check, '', () => go('check')];
  const image = el('img', '');
  image.alt = '';
  image.width = image.height = 880;
  image.src = root.dataset.theme === 'dark' ? 'button-off-dark.webp' : 'button-off.webp';
  const orbText = next >= 0 ? `${next + 1} / ${tasks.length}` : (u.setup.length > 10 ? 'VPN' : u.setup);
  const orb = named(btn('orb', act, image, el('strong', '', orbText)), label);
  const plate = el('div', 'plate checklist');
  if (device === 'iphone') {
    plate.append(btn('row pick', () => go('countries'), icon('countries'), countryLabel(selected), icon('arrow')));
  }
  tasks.forEach(([title, detail, action], i) => {
    const key = named(toggle(btn('mark', () => {
      if (done.has(i)) done.delete(i); else done.add(i);
      touch();
      render();
      document.querySelectorAll('.mark')[i].focus({preventScroll: true});
    }, el('span', '', done.has(i) ? icon('tick') : String(i + 1))), done.has(i)), u.done + ' · ' + title);
    plate.append(el('div', 'step' + (i === next ? ' current' : ''), key,
      btn('row', action, el('span', '', el('strong', '', title), el('small', '', detail)),
        icon(i === 2 ? 'check' : 'external'))));
  });
  const markHint = el('p', 'hint', u.markHint || (u.lang === 'ru'
    ? 'После шага нажмите на его номер, чтобы перейти к следующему.'
    : 'After a step, tap its number to move to the next one.'));
  if (device === 'iphone' && selected !== 'ALL' && feeds.countries.value && !feeds.countries.value.countries.has(selected)) {
    main.append(controls, status(u.missing), el('div', 'switch', orb), plate, markHint, note(u.caution));
  } else {
    main.append(controls, el('div', 'switch', orb), plate, markHint, note(u.caution));
  }
}

async function load(id) {
  const feed = feeds[id];
  if (feed.busy) return;
  feed.busy = true;
  feed.error = false;
  if (view === id) render();
  try {
    const proxy = id === 'proxy';
    const raw = await readText(LIST_BASE + (proxy ? 'proxies/telegram.json' : 'fresh.json'), proxy ? 32768 : 262144);
    const value = (proxy ? proxyList : ranked)(JSON.parse(raw));
    if (!value) throw Error();
    feed.value = value;
    feed.at = Date.now();
    if (proxy) proxyIndex = 0;
  } catch { feed.error = true; }
  finally {
    feed.busy = false;
    if (view === id) render();
  }
}

function feedView(id) {
  const feed = feeds[id];
  if ((!feed.at || Date.now() - feed.at > 300000) && !feed.busy && !feed.error) {
    load(id);
    return;
  }
  if (!feed.value) {
    if (feed.busy) main.append(status(u.updating), named(el('div', 'skeleton'), u.updating));
    else main.append(status(u.unavailable), btn('primary', () => load(id), icon('reload'), u.refresh),
      external(u.guide, id === 'proxy' ? page(u, 'telegram-proxy') : u.page, 'help'));
    return;
  }
  if (feed.error) main.append(status(u.unavailable));
  const data = feed.value;
  const refresh = named(btn('mini', () => load(id), icon('reload')), u.refresh_again);
  refresh.disabled = !!feed.busy;
  const title = $('h1');
  title.replaceWith(el('div', 'heading', title.cloneNode(true), refresh));
  if (data.stale) main.append(status(id === 'proxy' ? u.old : u.stale),
    btn('row', () => load(id), icon('reload'), u.refresh_again));
  if (id === 'countries') countries(data);
  else proxy(data);
}

function countries(data) {
  const search = named(el('input', ''), u.search);
  search.type = 'search';
  search.maxLength = 48;
  search.placeholder = u.search;
  search.value = filter;
  const list = el('div', 'plate list');
  const favorite = named(toggle(btn('fav', () => {
    favoritesOnly = !favoritesOnly;
    favorite.setAttribute('aria-pressed', String(favoritesOnly));
    fill();
  }, icon('star')), favoritesOnly), u.favorites);
  const choose = cc => {
    selected = cc;
    marks.iphone.delete(1);
    marks.iphone.delete(2);
    go('connect');
  };
  function fill() {
    list.replaceChildren();
    if (!favoritesOnly && !filter && device === 'iphone') {
      list.append(btn('row pick', () => choose('ALL'), icon('countries'), u.all,
        selected === 'ALL' ? icon('tick') : icon('arrow')));
    }
    const entries = [...data.countries].filter(([cc]) => !favoritesOnly || favorites.has(cc));
    let shown = filter.trim() ? entries.filter(([cc]) => matches(u.lang, cc, filter)) : entries;
    if (filter.trim() && !shown.length) shown = entries.filter(([cc]) => fuzzyMatches(u.lang, cc, filter));
    let formatMs = value => Math.round(value) + ' ms';
    try {
      const nf = new Intl.NumberFormat(u.lang, {style: 'unit', unit: 'millisecond', useGrouping: false});
      formatMs = value => nf.format(value);
    } catch { /* Older iOS WebViews reject style: 'unit'. */ }
    for (const [cc, n] of shown) {
      const title = countryName(u.lang, cc);
      const star = named(toggle(btn('fav', () => {
        if (favorites.has(cc)) favorites.delete(cc); else favorites.add(cc);
        try {
          if (favorites.size) localStorage.setItem('pw.favorites', JSON.stringify([...favorites]));
          else localStorage.removeItem('pw.favorites');
        } catch { /* Session-only favorites. */ }
        touch();
        fill();
        (list.querySelector('[data-cc="' + cc + '"]') || favorite).focus({preventScroll: true});
      }, icon('star')), favorites.has(cc)), u.favorites + ' · ' + title);
      star.dataset.cc = cc;
      const ms = data.latency?.[cc] > 0 ? formatMs(data.latency[cc]) : '';
      const count = [u.servers.replace('{n}', String(n)), ms].filter(Boolean).join(' · ');
      const titleNode = el('span', '', el('strong', '', title), el('small', '', count));
      const flagNode = el('span', 'flag', flag(cc));
      const row = device === 'iphone' ?
        btn('row', () => choose(cc), flagNode, titleNode, selected === cc && icon('tick')) :
        el('div', 'row', flagNode, titleNode);
      list.append(el('div', 'country', row, star));
    }
    if (!data.countries.size && !filter.trim() && !favoritesOnly) {
      list.append(status(u.no_countries));
    } else if (!shown.length) {
      list.append(status(favoritesOnly ? u.favorites + ' · 0' : u.missing));
    }
  }
  search.oninput = () => { filter = search.value; fill(); };
  main.append(el('div', 'tools', el('label', 'search', icon('search'), search), favorite),
    el('p', 'hint', u.countryHint), list);
  if (device !== 'iphone') main.insertBefore(external(u.labels.country + ' · ' + (device === 'android' ? 'Android' : u.labels.desktop), u.guides.country.url, 'countries'), list);
  if (data.countries.size && selected !== 'ALL' && !data.countries.has(selected)) main.insertBefore(status(u.missing), list);
  fill();
}

function proxy(data) {
  const row = data.rows[proxyIndex];
  const next = () => { proxyIndex = (proxyIndex + 1) % data.rows.length; touch(); render(); $('.next')?.focus(); };
  const apply = () => open(proxyUrl(row));
  const server = el('bdi', 'address', row.server + ':' + row.port);
  server.dir = 'ltr';
  main.append(el('div', 'plate station',
    el('div', 'tag', icon('proxy'), row.kind === 'mtproto' ? 'MTProto' : 'SOCKS5',
       el('bdi', '', (proxyIndex + 1) + ' / ' + data.rows.length)),
    server, el('small', '', u.checked + ' · ' + new Date(data.time).toLocaleString(u.lang,
      {day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit'}) + ' · ',
      el('bdi', '', formatMs(row.latency_ms))),
    btn('primary', apply, icon('proxy'), u.apply),
    data.rows.length > 1 && btn('quiet next', next, u.next, icon('arrow'))),
    note(u.proxyNote), el('div', 'plate links', external(u.guide, u.guides.proxy.url, 'help'),
      btn('row', () => go('help'), icon('info'), u.trouble, icon('arrow'))));
}

async function checkAddress(stage) {
  if (checking) return;
  checking = true;
  failed = false;
  render();
  try {
    const value = parseTrace(await readText('https://www.cloudflare.com/cdn-cgi/trace', 16384));
    if (!value) throw Error();
    // The first look without a VPN may come second. A new one begins a new comparison.
    if (stage === 'after') after = value;
    else { if (before) after = undefined; before = value; }
  } catch { failed = true; }
  finally {
    checking = false;
    if (view === 'check') {
      render();
      $('.' + stage)?.focus({preventScroll: true});
    }
  }
}

function check() {
  const stage = before ? 'after' : 'before';
  const measure = key => {
    const value = key === 'before' ? before : after;
    const caption = u[key];
    const button = named(btn('result ' + key, () => checkAddress(key),
      el('span', 'badge', icon(key === 'before' ? 'countries' : 'connect')),
      el('span', '', el('small', '', value ? caption : u.countryLabel + ' · IP'),
        el('strong', '', value ? countryLabel(value.country) : caption),
        value && el('bdi', '', value.ip)), icon(value ? 'reload' : 'arrow')), caption + ' · ' + u.test);
    button.disabled = checking;
    return button;
  };
  const measureNext = btn('primary measure', () => checkAddress(stage), icon('check'),
    checking ? u.checking : u.test + ' · ' + u[stage]);
  measureNext.disabled = checking;
  main.append(el('p', 'hint', u.privacy), el('div', 'plate station',
    measure('before'), measure('after'), before && !after && el('p', 'hint', u.pending), measureNext));
  if (failed) main.append(status(u.checkFail));
  if (before && after) main.append(status(before.ip === after.ip ? u.unchanged : u.changed));
  if (!checking && (before || after)) main.append(btn('row', () => {
    before = after = undefined;
    failed = false;
    render();
  }, icon('reload'), u.reset));
  main.append(el('div', 'plate links', btn('row', () => go('connect'), icon('connect'), u.setupVpn, icon('arrow')),
    external(u.advanced, page(u, 'my'), 'help')));
}

function help() {
  const tips = el('div', 'plate');
  for (const [i, tip] of [u.switchNetwork, u.fix_country, u.pending].entries()) {
    const row = el('div', 'tip', el('b', '', String(i + 1)), el('span', '', tip));
    if (i) row.append(named(btn('mini', () => go(i === 1 ? 'countries' : 'check'), icon('arrow')),
      i === 1 ? u.countries : u.check));
    tips.append(row);
  }
  const links = el('div', 'plate links', external(u.guide, u.guides[device].url, 'help'),
    external(u.policy, 'https://proxyworkbench.com/privacy' + (u.lang === 'ru' ? '.ru' : '') + '.html', 'lock'));
  if (supported('8.0') && tg.requestFullscreen && tg.exitFullscreen) {
    links.append(btn('row', () => tg.isFullscreen ? tg.exitFullscreen() : tg.requestFullscreen(),
      icon('expand'), tg.isFullscreen ? u.shrink : u.expand));
  }
  if (supported('8.0') && tg.addToHomeScreen) links.append(btn('row', () => tg.addToHomeScreen(), icon('home'), u.home));
  links.append(btn('row', share, icon('share'), u.share));
  main.append(el('h2', '', u.trouble), tips, links, el('h2', '', u.online), el('div', 'plate links',
    account(u.news, '@ProxyWorkbench', LINKS.channel, 'channel'),
    account(u.site, 'proxyworkbench.com', LINKS.site, 'site'),
    account('GitHub', u.openSource, LINKS.github, 'github'),
    account('YouTube', '@ProxyWorkbench', LINKS.youtube, 'youtube'),
    account('TikTok', '@proxyworkbench', LINKS.tiktok, 'tiktok'),
    account('Instagram', '@proxyworkbench', LINKS.instagram, 'instagram')));
}

function render(moved = false) {
  const labels = ['VPN', u.countries, u.proxy, u.test, u.help];
  const heading = el('h1', '', [u.free, u.countries, u.labels.proxy, u.check, u.help][views.indexOf(view)]);
  heading.tabIndex = -1;
  $('header').replaceChildren(view !== 'connect' ? named(btn('mini', previous, icon('back')), u.back) : icon('connect'),
    el('bdi', '', 'Proxy Workbench'), named(btn('mini', share, icon('share')), u.share));
  $('nav').replaceChildren(...views.map((id, i) => {
    const tab = named(btn('', () => go(id), icon(id), el('span', '', labels[i])), i ? labels[i] : u.connect);
    if (id === view) tab.setAttribute('aria-current', 'page');
    return tab;
  }));
  main.replaceChildren(heading);
  if (!navigator.onLine) main.append(status(view === 'check' ? u.no_network : u.offline));
  if (supported('6.1')) tg.BackButton?.[view === 'connect' ? 'hide' : 'show']();
  if (view === 'connect') connect();
  else if (view === 'check') check();
  else if (view === 'help') help();
  else feedView(view);
  if (moved) {
    scrollTo(0, 0);
    $('h1').focus({preventScroll: true});
    if (!matchMedia('(prefers-reduced-motion: reduce)').matches)
      main.animate([{opacity: .65, transform: 'translateY(5px)'}, {opacity: 1, transform: 'none'}], 150);
  }
}

function boot() {
  tg = window.Telegram?.WebApp;
  const info = tg?.initDataUnsafe;
  const start = String(info?.start_param || query.get('tgWebAppStartParam') || query.get('view')).split('-');
  // The chat adds the language that a person chose in the bot. Without it the app follows Telegram.
  const code = [query.get('lang'), start.at(-1),
    String(info?.user?.language_code || navigator.language).toLowerCase().split(/[-_]/)[0]]
    .find(c => Object.hasOwn(DIALOG, c));
  u = DIALOG[code || 'en'];
  root.lang = u.lang;
  root.dir = ['ar', 'fa', 'ur'].includes(u.lang) ? 'rtl' : 'ltr';
  if (!interacted) {
    view = views.includes(start[0]) ? start[0] : 'connect';
    device = tg?.platform === 'ios' || /iPhone|iPad|iPod/.test(navigator.userAgent) ||
      (/Mac/.test(navigator.platform) && navigator.maxTouchPoints > 1) ? 'iphone' :
      (tg?.platform?.startsWith('android') || /Android/.test(navigator.userAgent)) ? 'android' : 'desktop';
  }
  theme();
  render();
  tg?.onEvent?.('themeChanged', theme);
  tg?.onEvent?.('fullscreenChanged', () => { theme(); if (view === 'help') render(); });
  tg?.onEvent?.('safeAreaChanged', theme);
  tg?.onEvent?.('contentSafeAreaChanged', theme);
  if (supported('6.1')) tg.BackButton?.onClick(previous);
  tg?.ready?.();
}
boot();
if (!tg) $('script[src^="https:"]').addEventListener('load', boot, {once: true});
addEventListener('online', () => {
  if ((view === 'countries' || view === 'proxy') && feeds[view].error && !feeds[view].value) load(view);
  else render();
});
addEventListener('offline', () => render());
