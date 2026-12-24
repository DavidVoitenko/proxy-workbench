(() => {
  'use strict';

  const REPO = 'DavidVoitenko/proxy-workbench';
  const BRANCH = 'servers';
  const BASES = [
    `https://raw.githubusercontent.com/${REPO}/${BRANCH}/`,
    `https://cdn.jsdelivr.net/gh/${REPO}@${BRANCH}/`,
    `https://raw.githack.com/${REPO}/${BRANCH}/`,
  ];
  const RAW_BASE = BASES[0];
  const CDN_BASE = BASES[1];
  const SVG_NS = 'http://www.w3.org/2000/svg';

  const MAP_W = 96;
  const MAP_H = 44;
  const LON_MIN = -170;
  const LON_MAX = 180;
  const LAT_MAX = 74;
  const LAT_MIN = -50;
  const VIEW_W = 1000;
  const VIEW_H = 440;
  const PAD_X = 14;
  const PAD_Y = 14;

  // 96x44 equirectangular world land-mask bitmap (generated offline from continent/island polygons).
  const LAND_ROWS = [
    '00000003ff80000007fe0000', '3ffc0001ff000e00ffffffc0', '7ffffc01fc003ffffffffffe',
    '7fffff00f0007ffffffffffe', '7ffff800e000f7fffffffff8', '707ffc38000427fffffffc00',
    '003ffffc00067ffffffff800', '001ffffe0006fffffffff000', '000ffffe0003fffffffff800',
    '000ffffc0003ffe7fffff800', '000ffff0000f5e4fffffe400', '0007ffe0000e3fffffffc000',
    '0007ffc0000c03ffffff4800', '0003ffc00007c0ffffff1000', '0001ff00000ff8ffffff0000',
    '0000f800001fffffffff0000', '0000f000001fff79ffff0000', '00007000003ffffc3ffe0000',
    '00003600003fffbc3cf00000', '00000e00003ffff81c700000', '00000300003fffc018708000',
    '00000138001ffff818508000', '0000007e000ffff008008000', '0000007f0000fff000220000',
    '0000007f80007fe000460000', '0000007fc0007fc000260000', '000000fff0003fc000011c00',
    '0000007ff8003fc000080700', '0000007ff8003fc000000000', '0000007ff0003fc000001400',
    '0000003ff0003fd000007c00', '0000001ff0003f900001fe00', '0000001fe0003f100003ff00',
    '0000001fc0001f100003ff00', '0000001f80001e000003ff80', '0000001f80001e000003ff00',
    '0000001f0000080000031f00', '0000001e0000000000000702', '0000003c0000000000000002',
    '000000380000000000000204', '000000380000000000000008', '000000300000000000000000',
    '000000100000000000000000', '000000000000000000000000',
  ];

  // ISO 3166-1 alpha-2 approximate [lon, lat] centers.
  const COORDS = {
    AD:[1.5,42.5], AE:[54.4,24.4], AF:[66.0,33.9], AG:[-61.8,17.1], AL:[20.1,41.2],
    AM:[45.0,40.1], AO:[17.9,-11.2], AR:[-63.6,-38.4], AT:[14.5,47.5], AU:[133.8,-25.3],
    AZ:[47.6,40.1], BA:[17.7,43.9], BB:[-59.5,13.2], BD:[90.4,23.7], BE:[4.5,50.5],
    BF:[-1.6,12.2], BG:[25.5,42.7], BH:[50.6,26.0], BI:[29.9,-3.4], BJ:[2.3,9.3],
    BN:[114.7,4.5], BO:[-63.6,-16.3], BR:[-51.9,-14.2], BS:[-77.4,25.0], BT:[90.4,27.5],
    BW:[24.7,-22.3], BY:[27.9,53.7], BZ:[-88.5,17.2], CA:[-106.3,56.1], CD:[21.8,-4.0],
    CF:[20.9,6.6], CG:[15.8,-0.2], CH:[8.2,46.8], CI:[-5.5,7.5], CL:[-71.5,-35.7],
    CM:[12.4,7.4], CN:[104.2,35.9], CO:[-74.3,4.6], CR:[-83.8,9.7], CU:[-77.8,21.5],
    CV:[-23.6,15.1], CY:[33.4,35.1], CZ:[15.5,49.8], DE:[10.5,51.2], DJ:[42.6,11.8],
    DK:[9.5,56.3], DM:[-61.4,15.4], DO:[-70.2,18.7], DZ:[1.7,28.0], EC:[-78.2,-1.8],
    EE:[25.0,58.6], EG:[30.8,26.8], ER:[39.8,15.2], ES:[-3.7,40.5], ET:[40.5,9.1],
    FI:[25.7,61.9], FJ:[178.1,-17.7], FR:[2.2,46.2], GA:[11.6,-0.8], GB:[-3.4,55.4],
    GD:[-61.7,12.1], GE:[43.4,42.3], GH:[-1.0,7.9], GI:[-5.4,36.1], GL:[-42.6,71.7],
    GM:[-15.3,13.4], GN:[-9.7,9.9], GQ:[10.3,1.7], GR:[21.8,39.1], GT:[-90.2,15.8],
    GY:[-58.9,4.9], HK:[114.2,22.3], HN:[-86.2,15.2], HR:[15.2,45.1], HT:[-72.3,19.0],
    HU:[19.5,47.2], ID:[113.9,-0.8], IE:[-8.2,53.4], IL:[34.9,31.0], IM:[-4.5,54.2],
    IN:[78.9,20.6], IQ:[43.7,33.2], IR:[53.7,32.4], IS:[-19.0,64.9], IT:[12.6,41.9],
    JM:[-77.3,18.1], JO:[36.2,30.6], JP:[138.3,36.2], KE:[37.9,-0.0], KG:[74.8,41.2],
    KH:[105.0,12.6], KR:[127.8,35.9], KW:[47.5,29.3], KY:[-81.3,19.3], KZ:[66.9,48.0],
    LA:[102.5,19.9], LB:[35.9,33.9], LC:[-61.0,13.9], LI:[9.6,47.2], LK:[80.8,7.9],
    LR:[-9.4,6.4], LS:[28.2,-29.6], LT:[23.9,55.2], LU:[6.1,49.8], LV:[24.6,56.9],
    LY:[17.2,26.3], MA:[-7.1,31.8], MC:[7.4,43.7], MD:[28.4,47.4], ME:[19.4,42.7],
    MG:[46.9,-18.8], MK:[21.7,41.6], ML:[-4.0,17.6], MM:[95.9,21.9], MN:[103.8,46.9],
    MO:[113.5,22.2], MR:[-10.9,21.0], MT:[14.4,35.9], MU:[57.6,-20.3], MV:[73.2,3.2],
    MW:[34.3,-13.3], MX:[-102.6,23.6], MY:[102.0,4.2], MZ:[35.5,-18.7], NA:[18.5,-22.9],
    NC:[165.6,-20.9], NE:[8.1,17.6], NG:[8.7,9.1], NI:[-85.2,12.9], NL:[5.3,52.1],
    NO:[8.5,60.5], NP:[84.1,28.4], NZ:[174.9,-40.9], OM:[55.9,21.5], PA:[-80.8,8.5],
    PE:[-75.0,-9.2], PF:[-149.4,-17.7], PG:[143.9,-6.3], PH:[121.8,12.9], PK:[69.3,30.4],
    PL:[19.1,51.9], PR:[-66.6,18.2], PS:[35.2,31.9], PT:[-8.2,39.4], PY:[-58.4,-23.4],
    QA:[51.2,25.4], RE:[55.5,-21.1], RO:[25.0,45.9], RS:[21.0,44.0], RU:[60.0,60.0],
    RW:[29.9,-1.9], SA:[45.1,23.9], SC:[55.5,-4.7], SD:[30.2,12.9], SE:[18.6,60.1],
    SG:[103.8,1.4], SI:[15.0,46.2], SK:[19.7,48.7], SL:[-11.8,8.5], SM:[12.5,43.9],
    SN:[-14.5,14.5], SO:[46.2,5.2], SR:[-56.0,3.9], SS:[31.3,6.9], SV:[-88.9,13.8],
    SY:[39.0,34.8], SZ:[31.5,-26.5], TD:[18.7,15.5], TG:[0.8,8.6], TH:[101.0,15.9],
    TJ:[71.3,38.9], TL:[125.7,-8.9], TM:[59.6,39.0], TN:[9.5,33.9], TO:[-175.2,-21.2],
    TR:[35.2,38.9], TT:[-61.2,10.7], TW:[121.0,23.7], TZ:[34.9,-6.4], UA:[31.2,48.4],
    UG:[32.3,1.4], US:[-98.6,39.8], UY:[-55.8,-32.5], UZ:[64.6,41.4], VA:[12.5,41.9],
    VE:[-66.6,6.4], VG:[-64.6,18.4], VI:[-64.9,18.3], VN:[108.3,14.1], VU:[166.9,-15.4],
    WS:[-172.1,-13.8], YE:[48.5,15.6], ZA:[22.9,-30.6], ZM:[27.8,-13.1], ZW:[29.2,-19.0],
  };

  const main = document.querySelector('main.live-page');
  if (!main) return;

  const lang = main.dataset.lang || 'en';
  const i18nNode = document.getElementById('servers-i18n');
  let T = {};
  try { T = i18nNode ? JSON.parse(i18nNode.textContent) : {}; } catch { T = {}; }

  const fmt = (tpl, vars) => String(tpl || '').replace(/\{(\w+)\}/g, (_, k) => (k in vars ? String(vars[k]) : ''));
  const fmtNum = n => {
    try { return new Intl.NumberFormat(lang).format(n); } catch { return String(n); }
  };
  const flagOf = code => String.fromCodePoint(...[...code].map(ch => 0x1F1E6 + ch.charCodeAt(0) - 65));

  const makeDisplayNames = locale => {
    try { return new Intl.DisplayNames([locale], { type: 'region' }); } catch { return null; }
  };
  const dnLocal = makeDisplayNames(lang);
  const dnEn = makeDisplayNames('en');
  const dnRu = makeDisplayNames('ru');
  const countryName = (code, dn = dnLocal) => {
    try {
      const name = dn ? dn.of(code) : '';
      return name && name !== code ? name : code;
    } catch {
      return code;
    }
  };

  const el = (tag, attrs, text) => {
    const node = document.createElement(tag);
    if (attrs) {
      for (const [k, v] of Object.entries(attrs)) {
        if (v !== null && v !== undefined) node.setAttribute(k, String(v));
      }
    }
    if (text !== undefined) node.textContent = String(text);
    return node;
  };

  const svgEl = (tag, attrs) => {
    const node = document.createElementNS(SVG_NS, tag);
    if (attrs) {
      for (const [k, v] of Object.entries(attrs)) {
        if (v !== null && v !== undefined) node.setAttribute(k, String(v));
      }
    }
    return node;
  };

  const project = (lon, lat) => {
    const x = PAD_X + ((lon - LON_MIN) / (LON_MAX - LON_MIN)) * (VIEW_W - PAD_X * 2);
    const y = PAD_Y + ((LAT_MAX - lat) / (LAT_MAX - LAT_MIN)) * (VIEW_H - PAD_Y * 2);
    return [x, y];
  };

  const pluralRules = (() => {
    try { return new Intl.PluralRules(lang); } catch { return null; }
  })();

  const pluralKey = (n, base) => {
    if (!pluralRules) return n === 1 ? `${base}_one` : `${base}_many`;
    const cat = pluralRules.select(n);
    if (cat === 'one') return `${base}_one`;
    if (cat === 'two' || cat === 'few') return `${base}_few`;
    return `${base}_many`;
  };

  const relativeTime = iso => {
    const ts = Date.parse(iso || '');
    if (!Number.isFinite(ts)) return '';
    const diffSec = Math.max(0, Math.floor((Date.now() - ts) / 1000));
    if (diffSec < 60) return T.just_now || 'just now';
    const min = Math.floor(diffSec / 60);
    if (min < 60) return fmt(T[pluralKey(min, 'min')] || '{n} minutes ago', { n: fmtNum(min) });
    const hours = Math.floor(min / 60);
    if (hours < 24) return fmt(T[pluralKey(hours, 'hour')] || '{n} hours ago', { n: fmtNum(hours) });
    const days = Math.floor(hours / 24);
    return fmt(T[pluralKey(days, 'day')] || '{n} days ago', { n: fmtNum(days) });
  };

  const utcDateFormatter = (() => {
    try {
      return new Intl.DateTimeFormat(lang, {
        year: 'numeric',
        month: 'short',
        day: 'numeric',
        hour: '2-digit',
        minute: '2-digit',
        timeZone: 'UTC',
        timeZoneName: 'short',
      });
    } catch {
      return null;
    }
  })();

  const formatUtc = iso => {
    const ts = Date.parse(iso || '');
    if (!Number.isFinite(ts)) return '';
    const d = new Date(ts);
    if (utcDateFormatter) {
      try { return utcDateFormatter.format(d); } catch { /* fallback below */ }
    }
    const pad = v => String(v).padStart(2, '0');
    return `${d.getUTCFullYear()}-${pad(d.getUTCMonth() + 1)}-${pad(d.getUTCDate())} ${pad(d.getUTCHours())}:${pad(d.getUTCMinutes())} UTC`;
  };

  const fullDateFormatter = (() => {
    try { return new Intl.DateTimeFormat(lang, { year: 'numeric', month: 'short', day: 'numeric', timeZone: 'UTC' }); } catch { return null; }
  })();

  const formatDate = isoDate => {
    const ts = Date.parse(`${isoDate}T00:00:00Z`);
    if (!Number.isFinite(ts)) return isoDate;
    if (fullDateFormatter) {
      try { return fullDateFormatter.format(new Date(ts)); } catch { /* fallback below */ }
    }
    return isoDate;
  };

  const cleanCounts = obj => {
    const out = {};
    if (!obj || typeof obj !== 'object') return out;
    for (const [k, v] of Object.entries(obj)) {
      const code = String(k).trim().toUpperCase();
      if (/^[A-Z]{2}$/.test(code) && Number.isInteger(v) && v >= 0) {
        out[code] = v;
      }
    }
    return out;
  };

  const validateSummary = raw => {
    if (!raw || typeof raw !== 'object' || Array.isArray(raw)) return null;
    const countries = cleanCounts(raw.countries);
    const published = Number.isInteger(raw.published) && raw.published >= 0
      ? raw.published
      : Object.values(countries).reduce((a, b) => a + b, 0);
    const bestMs = cleanCounts(raw.best_ms);
    const kinds = raw.kinds && typeof raw.kinds === 'object' ? {
      http: Number.isInteger(raw.kinds.http) && raw.kinds.http >= 0 ? raw.kinds.http : 0,
      socks5: Number.isInteger(raw.kinds.socks5) && raw.kinds.socks5 >= 0 ? raw.kinds.socks5 : 0,
    } : null;
    return {
      checked_at: typeof raw.checked_at === 'string' ? raw.checked_at : '',
      published,
      countries,
      best_ms: bestMs,
      kinds,
      proxies: raw.proxies && typeof raw.proxies === 'object' ? validateSummary(raw.proxies) : null,
    };
  };

  const validateSurvival = raw => {
    if (!raw || typeof raw !== 'object' || Array.isArray(raw)) return null;
    const tested = raw.tested;
    const alive = raw.alive;
    if (!Number.isInteger(tested) || !Number.isInteger(alive)) return null;
    if (tested <= 0 || alive < 0 || alive > tested) return null;
    return { tested, alive, pct: Math.round((100 * alive) / tested) };
  };

  const validateHistory = raw => {
    if (!raw || typeof raw !== 'object' || Array.isArray(raw) || !Array.isArray(raw.rows)) return null;
    const byTs = new Map();
    for (const item of raw.rows) {
      if (!item || typeof item !== 'object' || Array.isArray(item)) continue;
      const t = typeof item.t === 'string' ? item.t : '';
      const ts = Date.parse(t);
      if (!Number.isFinite(ts)) continue;
      const servers = Number.isInteger(item.servers) && item.servers >= 0 ? item.servers : null;
      const countries = Number.isInteger(item.countries) && item.countries >= 0 ? item.countries : null;
      if (servers === null || countries === null) continue;
      const survival = validateSurvival(item.survival);
      byTs.set(ts, { t, ts, servers, countries, survival });
    }
    const rows = [...byTs.values()].sort((a, b) => a.ts - b.ts);
    return { rows };
  };

  const validPair = raw => {
    if (!Array.isArray(raw) || raw.length !== 2) return null;
    const [helped, total] = raw;
    if (!Number.isInteger(helped) || !Number.isInteger(total)) return null;
    if (total < 5 || helped < 0 || helped > total) return null;
    return [helped, total];
  };

  const validateWorks = raw => {
    if (!raw || typeof raw !== 'object' || Array.isArray(raw) || !Array.isArray(raw.rows)) return null;
    const allowedWays = new Set(['direct', 'server', 'tor']);
    const rows = [];
    for (const item of raw.rows) {
      if (!item || typeof item !== 'object' || Array.isArray(item)) continue;
      const country = typeof item.country === 'string' ? item.country.trim() : '';
      if (!country) continue;
      const mobile = validPair(item.mobile);
      const home = validPair(item.home);
      if (!mobile && !home) continue;
      const countryRu = typeof item.country_ru === 'string' && item.country_ru.trim() ? item.country_ru.trim() : country;
      const way = typeof item.way === 'string' && allowedWays.has(item.way) ? item.way : null;
      rows.push({ country, countryRu, mobile, home, way });
    }
    const updated = typeof raw.updated === 'string' && /^\d{4}-\d{2}-\d{2}$/.test(raw.updated) ? raw.updated : '';
    return { updated, rows };
  };

  async function fetchJsonWithFallback(filename, validator = validateSummary) {
    for (let i = 0; i < BASES.length; i += 1) {
      const url = BASES[i] + filename;
      try {
        const res = await fetch(url, { cache: 'no-store' });
        if (!res.ok) continue;
        const data = validator(await res.json());
        if (data) return { data, mirrorIndex: i };
      } catch {
        // Try the next mirror.
      }
    }
    return null;
  }

  async function fetchWorks() {
    const url = main.dataset.worksUrl || 'works.json';
    try {
      const res = await fetch(url, { cache: 'no-store' });
      if (!res.ok) return null;
      return validateWorks(await res.json());
    } catch {
      return null;
    }
  }

  async function copyText(text) {
    if (navigator.clipboard && navigator.clipboard.writeText) {
      try {
        await navigator.clipboard.writeText(text);
        return true;
      } catch {
        // Fall through to legacy copy.
      }
    }
    try {
      const area = el('textarea', { readonly: '', 'aria-hidden': 'true' });
      area.value = text;
      area.style.position = 'fixed';
      area.style.left = '-9999px';
      document.body.append(area);
      area.select();
      const ok = document.execCommand('copy');
      area.remove();
      return Boolean(ok);
    } catch {
      return false;
    }
  }

  function bindCopyButton(btn) {
    const original = btn.textContent;
    btn.hidden = false;
    btn.addEventListener('click', async () => {
      const url = btn.dataset.copyUrl || '';
      if (!url) return;
      const ok = await copyText(url);
      btn.textContent = ok ? (T.copied || 'Copied') : (T.copy_failed || 'Failed');
      btn.classList.toggle('is-copied', ok);
      clearTimeout(btn._copyTimer);
      btn._copyTimer = setTimeout(() => {
        btn.textContent = original;
        btn.classList.remove('is-copied');
      }, 2200);
    });
  }

  const state = {
    rows: [],
    maxServers: 1,
    maxProxies: 1,
    layer: 'all',
    selectedCountry: '',
    search: '',
    sort: 'servers',
  };

  const els = {
    status: document.getElementById('live-status'),
    stats: document.getElementById('live-stats'),
    statServers: document.getElementById('stat-servers'),
    statCountries: document.getElementById('stat-countries'),
    statProxies: document.getElementById('stat-proxies'),
    statProxiesSub: document.getElementById('stat-proxies-sub'),
    mapSection: document.getElementById('map-section'),
    map: document.getElementById('world-map'),
    mapTip: document.getElementById('map-tip'),
    countriesSection: document.getElementById('countries-section'),
    search: document.getElementById('country-search'),
    sort: document.getElementById('country-sort'),
    sortWrap: document.querySelector('.live-sort-wrap'),
    sortKeys: document.querySelector('.live-sort-keys'),
    clearFilter: document.getElementById('clear-country-filter'),
    mapFrame: document.querySelector('.live-map-frame'),
    found: document.getElementById('country-found'),
    rows: document.getElementById('country-rows'),
    empty: document.getElementById('country-empty'),
    copyMain: document.getElementById('copy-main-list'),
    historySection: document.getElementById('history-section'),
    historyRange: document.getElementById('history-range'),
    historyCharts: document.getElementById('history-charts'),
    historySrRows: document.getElementById('history-sr-rows'),
    worksEmpty: document.getElementById('works-empty'),
    worksIntro: document.getElementById('works-intro'),
    worksTable: document.getElementById('works-table'),
    worksRows: document.getElementById('works-rows'),
    worksMeta: document.getElementById('works-meta'),
  };

  // Wire static copy buttons right away so they work even if JSON fetch fails.
  if (els.copyMain) bindCopyButton(els.copyMain);
  for (const btn of document.querySelectorAll('.live-mini-copy[data-copy-url]')) {
    bindCopyButton(btn);
  }

  function metricFor(row) {
    if (state.layer === 'vpn') return row.servers;
    if (state.layer === 'proxies') return row.proxies;
    return row.servers > 0 ? row.servers : row.proxies * 0.4;
  }

  const setDrum = (node, value) => {
    if (!node) return;
    if (typeof globalThis.roll === 'function') globalThis.roll(node, value);
    else node.textContent = fmtNum(value);
  };

  let mapCentered = false;

  function showTip(row, markerX, markerY, pinned = false) {
    const tip = els.mapTip;
    if (!tip) return;
    tip.textContent = '';
    const title = el('strong', null, `${flagOf(row.code)} ${row.name} (${row.code})`);
    tip.append(title);
    if (row.servers > 0) {
      const text = fmt(T.map_tip_servers || '{n} VPN servers', { n: fmtNum(row.servers) });
      tip.append(el('span', null, text));
    }
    if (row.proxies > 0) {
      const text = fmt(T.map_tip_proxies || '{n} proxies', { n: fmtNum(row.proxies) });
      tip.append(el('span', null, text));
    }
    if (row.bestMs > 0) {
      tip.append(el('span', null, fmt(T.map_tip_best || 'best {ms} ms', { ms: fmtNum(row.bestMs) })));
    }
    if (row.servers === 0 && row.proxies === 0) {
      tip.append(el('span', null, T.map_tip_none || 'none'));
    }
    tip.classList.toggle('is-pinned', pinned);
    tip.hidden = false;

    if (window.matchMedia('(max-width: 48rem)').matches || pinned) {
      tip.style.left = '';
      tip.style.right = '';
      tip.style.top = '';
      tip.style.bottom = '';
      return;
    }
    const leftPct = (markerX / VIEW_W) * 100;
    const topPct = (markerY / VIEW_H) * 100;
    const placeRight = leftPct > 66;
    const placeAbove = topPct > 62;
    tip.style.left = placeRight ? 'auto' : `calc(${leftPct.toFixed(1)}% + 14px)`;
    tip.style.right = placeRight ? `calc(${(100 - leftPct).toFixed(1)}% + 14px)` : 'auto';
    tip.style.top = placeAbove ? 'auto' : `calc(${topPct.toFixed(1)}% + 12px)`;
    tip.style.bottom = placeAbove ? `calc(${(100 - topPct).toFixed(1)}% + 12px)` : 'auto';
  }

  function hideTip() {
    if (!els.mapTip) return;
    els.mapTip.hidden = true;
    els.mapTip.classList.remove('is-pinned');
  }

  function syncSelectedTip() {
    if (!state.selectedCountry) {
      hideTip();
      return;
    }
    const row = state.rows.find(r => r.code === state.selectedCountry);
    const coord = row && COORDS[row.code];
    if (!row || !coord) {
      hideTip();
      return;
    }
    const [x, y] = project(coord[0], coord[1]);
    showTip(row, x, y, true);
  }

  function buildMapDefs() {
    const defs = svgEl('defs');
    const makeRadial = (id, cx, cy, r, stops) => {
      const grad = svgEl('radialGradient', { id, cx, cy, r });
      for (const [offset, color, opacity] of stops) {
        const attrs = { offset, 'stop-color': color };
        if (opacity !== undefined) attrs['stop-opacity'] = opacity;
        grad.append(svgEl('stop', attrs));
      }
      return grad;
    };
    defs.append(
      makeRadial('map-lamp-off', '36%', '30%', '68%', [
        ['0%', 'var(--map-off-hi)'],
        ['52%', 'var(--map-off-mid)'],
        ['100%', 'var(--map-off-lo)'],
      ]),
      makeRadial('map-lamp-near', '38%', '32%', '68%', [
        ['0%', '#628577'],
        ['52%', '#284037'],
        ['100%', '#182420'],
      ]),
      makeRadial('map-lamp-on', '38%', '32%', '68%', [
        ['0%', '#eafff4'],
        ['36%', '#2ec98e'],
        ['76%', '#0a764f'],
        ['100%', '#05442e'],
      ]),
      makeRadial('map-lamp-amber', '38%', '32%', '68%', [
        ['0%', '#fff8e6'],
        ['38%', '#f1b44c'],
        ['78%', '#ad6708'],
        ['100%', '#6b3e03'],
      ]),
      makeRadial('map-glow-green', '50%', '50%', '50%', [
        ['0%', '#28c98a', '0.5'],
        ['45%', '#1ca873', '0.18'],
        ['100%', '#1ca873', '0'],
      ]),
      makeRadial('map-glow-amber', '50%', '50%', '50%', [
        ['0%', '#f4bc58', '0.65'],
        ['45%', '#e09822', '0.2'],
        ['100%', '#e09822', '0'],
      ]),
    );
    return defs;
  }

  // One stop of the Tab key for the whole map. The arrows lead from country to country.
  const STEPS = { ArrowRight: [1, 0], ArrowLeft: [-1, 0], ArrowDown: [0, 1], ArrowUp: [0, -1] };
  let mapCode = '';
  const mapPlace = active => active.some(item => item.row.code === mapCode) ? mapCode
    : active.reduce((best, item) => !best || item.value > best.value ? item : best, null)?.row.code;
  const goOnMap = (from, [stepX, stepY]) => {
    let next = null, least = Infinity;
    for (const item of els.map.querySelectorAll('.map-marker')) {
      const x = item.dataset.x - from.dataset.x, y = item.dataset.y - from.dataset.y, along = x * stepX + y * stepY, aside = Math.abs(x * stepY) + Math.abs(y * stepX);
      if (along > 0 && along + aside * 2.2 < least) { least = along + aside * 2.2; next = item; }
    }
    if (!next) return;
    from.setAttribute('tabindex', '-1');
    next.setAttribute('tabindex', '0');
    mapCode = next.dataset.code;
    next.focus({ preventScroll: true });
  };
  const clearCountry = code => {
    state.selectedCountry = '';
    if (els.clearFilter) els.clearFilter.hidden = true;
    renderMap();
    renderTable();
    syncSelectedTip();
    els.map.querySelector(`.map-marker[data-code="${code}"]`)?.focus({ preventScroll: true });
  };

  function renderMap() {
    const svg = els.map;
    if (!svg) return;
    while (svg.firstChild) svg.removeChild(svg.firstChild);
    svg.append(buildMapDefs());

    const active = state.rows
      .map(row => ({ row, value: metricFor(row), coord: COORDS[row.code] }))
      .filter(item => item.coord && item.value > 0);
    const maxVal = active.reduce((m, item) => Math.max(m, item.value), 1);

    const activePts = active.map(item => {
      const [x, y] = project(item.coord[0], item.coord[1]);
      return { x, y, t: Math.log1p(item.value) / Math.log1p(maxVal) };
    });

    const landGroup = svgEl('g', { 'aria-hidden': 'true' });
    for (let r = 0; r < MAP_H; r += 1) {
      const hex = LAND_ROWS[r];
      const lat = LAT_MAX - ((r + 0.5) * (LAT_MAX - LAT_MIN)) / MAP_H;
      for (let c = 0; c < MAP_W; c += 1) {
        const nibble = parseInt(hex[Math.floor(c / 4)], 16);
        const bit = (nibble >> (3 - (c % 4))) & 1;
        if (!bit) continue;
        const lon = LON_MIN + ((c + 0.5) * (LON_MAX - LON_MIN)) / MAP_W;
        const [x, y] = project(lon, lat);
        let near = 0;
        for (let k = 0; k < activePts.length; k += 1) {
          const dx = x - activePts[k].x;
          const dy = y - activePts[k].y;
          const distSq = dx * dx + dy * dy;
          if (distSq < 900) {
            const strength = (1 - distSq / 900) * activePts[k].t;
            if (strength > near) near = strength;
          }
        }
        const isNear = near > 0.28;
        const dot = svgEl('circle', {
          cx: x.toFixed(1),
          cy: y.toFixed(1),
          r: isNear ? '2.65' : '2.45',
          fill: isNear ? 'url(#map-lamp-near)' : 'url(#map-lamp-off)',
          class: isNear ? 'map-dot-near' : 'map-dot-land',
        });
        landGroup.append(dot);
      }
    }
    svg.append(landGroup);

    const glowGroup = svgEl('g', { 'aria-hidden': 'true' });
    const markerGroup = svgEl('g');
    const ordered = [...active].sort((a, b) => a.value - b.value);
    for (const item of ordered) {
      const { row, value, coord } = item;
      const [x, y] = project(coord[0], coord[1]);
      const t = Math.log1p(value) / Math.log1p(maxVal);
      const coreR = 3.1 + t * 3.7;
      const isSelected = state.selectedCountry === row.code;

      if (t > 0.22 || isSelected) {
        const glow = svgEl('circle', {
          cx: x.toFixed(1),
          cy: y.toFixed(1),
          r: (coreR * (2.3 + t * 1.4)).toFixed(1),
          fill: isSelected ? 'url(#map-glow-amber)' : 'url(#map-glow-green)',
          class: 'map-dot-halo',
          opacity: isSelected ? '0.85' : (0.22 + t * 0.55).toFixed(2),
        });
        glowGroup.append(glow);
      }

      const ariaParts = [`${row.name}:`];
      if (row.servers > 0) ariaParts.push(fmt(T.map_tip_servers || '{n} VPN servers', { n: fmtNum(row.servers) }));
      if (row.proxies > 0) ariaParts.push(fmt(T.map_tip_proxies || '{n} proxies', { n: fmtNum(row.proxies) }));
      if (row.bestMs > 0) ariaParts.push(fmt(T.map_tip_best || 'best {ms} ms', { ms: fmtNum(row.bestMs) }));

      const g = svgEl('g', {
        class: `map-marker${isSelected ? ' is-selected' : ''}${t > 0.78 ? ' is-top' : ''}`,
        tabindex: row.code === mapPlace(active) ? '0' : '-1',
        role: 'button',
        'data-x': x.toFixed(1),
        'data-y': y.toFixed(1),
        'aria-label': ariaParts.join(' '),
        'aria-pressed': isSelected ? 'true' : 'false',
        'data-code': row.code,
      });

      const socket = svgEl('circle', {
        cx: x.toFixed(1),
        cy: y.toFixed(1),
        r: (coreR + 0.9).toFixed(1),
        class: 'map-dot-socket',
      });
      const core = svgEl('circle', {
        cx: x.toFixed(1),
        cy: y.toFixed(1),
        r: coreR.toFixed(1),
        fill: isSelected ? 'url(#map-lamp-amber)' : 'url(#map-lamp-on)',
        class: 'map-dot-core',
        opacity: isSelected ? '1' : (0.78 + t * 0.22).toFixed(2),
      });
      const hit = svgEl('circle', {
        cx: x.toFixed(1),
        cy: y.toFixed(1),
        r: Math.max(12, coreR * 2).toFixed(1),
        fill: 'transparent',
      });
      g.append(socket, core, hit);

      const select = restoreFocus => {
        state.selectedCountry = state.selectedCountry === row.code ? '' : row.code;
        mapCode = row.code;
        if (els.clearFilter) els.clearFilter.hidden = !state.selectedCountry;
        renderMap();
        renderTable();
        syncSelectedTip();
        if (restoreFocus) {
          const next = svg.querySelector(`.map-marker[data-code="${row.code}"]`);
          if (next) next.focus({ preventScroll: true });
        }
      };
      g.addEventListener('mouseenter', () => showTip(row, x, y, isSelected));
      g.addEventListener('mouseleave', syncSelectedTip);
      g.addEventListener('focus', () => showTip(row, x, y, isSelected));
      g.addEventListener('blur', syncSelectedTip);
      g.addEventListener('click', () => select(false));
      g.addEventListener('keydown', ev => {
        if (ev.key === 'Enter' || ev.key === ' ') {
          ev.preventDefault();
          select(true);
        } else if (ev.key === 'Escape' && state.selectedCountry) {
          clearCountry(row.code);
        } else if (STEPS[ev.key]) {
          ev.preventDefault();
          goOnMap(g, STEPS[ev.key]);
        }
      });

      markerGroup.append(g);
    }
    svg.append(glowGroup, markerGroup);

    if (!mapCentered && els.mapFrame && window.matchMedia('(max-width: 48rem)').matches) {
      mapCentered = true;
      requestAnimationFrame(() => {
        if (els.mapFrame.scrollWidth > els.mapFrame.clientWidth) {
          els.mapFrame.scrollLeft = Math.round((els.mapFrame.scrollWidth - els.mapFrame.clientWidth) * 0.44);
        }
      });
    }
  }

  function filteredRows() {
    const rawQuery = state.search.trim();
    const query = rawQuery.toLowerCase();
    let list = state.rows;
    if (state.selectedCountry) {
      list = list.filter(r => r.code === state.selectedCountry);
    } else if (rawQuery) {
      const exactCode = /^[A-Z]{2}$/.test(rawQuery) && state.rows.some(r => r.code === rawQuery);
      if (exactCode) {
        list = list.filter(r => r.code === rawQuery);
      } else {
        const terms = query.split(/\s+/).filter(Boolean);
        list = list.filter(r => terms.every(term => r.haystack.includes(term)));
      }
    }
    const sorted = [...list];
    if (state.sort === 'name') {
      sorted.sort((a, b) => a.name.localeCompare(b.name, lang));
    } else if (state.sort === 'proxies') {
      sorted.sort((a, b) => b.proxies - a.proxies || b.servers - a.servers || a.name.localeCompare(b.name, lang));
    } else {
      sorted.sort((a, b) => b.servers - a.servers || (a.bestMs || 1e9) - (b.bestMs || 1e9) || b.proxies - a.proxies || a.name.localeCompare(b.name, lang));
    }
    if (!state.selectedCountry && query.length === 2) {
      sorted.sort((a, b) => Number(b.code.toLowerCase() === query) - Number(a.code.toLowerCase() === query));
    }
    return sorted;
  }

  function renderTable() {
    const tbody = els.rows;
    if (!tbody) return;
    const list = filteredRows();
    tbody.textContent = '';

    for (const row of list) {
      const tr = document.createElement('tr');

      const th = el('th', { scope: 'row' });
      const countryWrap = el('span', { class: 'live-country-cell' });
      countryWrap.append(
        el('span', { 'aria-hidden': 'true' }, flagOf(row.code)),
        el('span', null, row.name),
        el('span', { class: 'live-country-code' }, row.code),
      );
      th.append(countryWrap);

      const tdServers = el('td', { class: 'num', 'data-label': T.col_servers || 'VPN servers' });
      if (row.servers > 0) {
        const barWrap = el('span', { class: 'live-bar-wrap' });
        const bar = el('span', { class: 'live-bar', 'aria-hidden': 'true' });
        const lit = Math.max(1, Math.min(5, Math.ceil((row.servers / state.maxServers) * 5)));
        for (let i = 0; i < 5; i += 1) {
          bar.append(el('i', { class: `live-meter-lamp${i < lit ? ' is-on' : ''}` }));
        }
        barWrap.append(bar, document.createTextNode(fmtNum(row.servers)));
        tdServers.append(barWrap);
      } else {
        tdServers.textContent = '-';
      }

      const tdProxies = el('td', { class: 'num', 'data-label': T.col_proxies || 'Proxies' });
      tdProxies.textContent = row.proxies > 0 ? fmtNum(row.proxies) : '-';

      const tdBest = el('td', { class: 'num', 'data-label': T.col_best || 'Best answer' });
      tdBest.textContent = row.bestMs > 0 ? `${fmtNum(row.bestMs)} ms` : '-';

      const tdList = el('td', { 'data-label': T.col_list || 'List' });
      if (row.servers > 0) {
        const rel = `servers/${row.code}.txt`;
        const wrap = el('span', { class: 'live-row-links' });
        wrap.append(
          el('a', { href: RAW_BASE + rel }, T.link_raw || 'raw'),
          el('a', { href: CDN_BASE + rel }, T.link_mirror || 'mirror'),
        );
        const copyBtn = el('button', {
          type: 'button',
          class: 'live-mini-copy',
          'data-copy-url': RAW_BASE + rel,
        }, T.copy_url || 'Copy link');
        bindCopyButton(copyBtn);
        wrap.append(copyBtn);
        tdList.append(wrap);
      } else {
        tdList.textContent = '-';
      }

      tr.append(th, tdServers, tdProxies, tdBest, tdList);
      tbody.append(tr);
    }

    if (els.empty) els.empty.hidden = list.length > 0;
    if (els.found) {
      els.found.textContent = `${T.found_label || 'Countries shown:'} ${fmtNum(list.length)}`;
      els.found.hidden = false;
    }
  }

  function wireControls() {
    for (const chip of document.querySelectorAll('.live-layer-group .live-chip')) {
      chip.addEventListener('click', () => {
        state.layer = chip.dataset.layer || 'all';
        for (const other of document.querySelectorAll('.live-layer-group .live-chip')) {
          other.setAttribute('aria-pressed', other === chip ? 'true' : 'false');
        }
        renderMap();
        syncSelectedTip();
      });
    }
    if (els.search) {
      els.search.addEventListener('input', () => {
        state.selectedCountry = '';
        if (els.clearFilter) els.clearFilter.hidden = true;
        state.search = els.search.value;
        hideTip();
        renderMap();
        renderTable();
      });
    }
    const sortButtons = els.sortKeys ? [...els.sortKeys.querySelectorAll('[data-sort]')] : [];
    const syncSortButtons = value => {
      for (const btn of sortButtons) {
        btn.setAttribute('aria-pressed', btn.dataset.sort === value ? 'true' : 'false');
      }
    };
    if (sortButtons.length) {
      els.sortKeys.hidden = false;
      if (els.sortWrap) els.sortWrap.hidden = true;
      for (const btn of sortButtons) {
        btn.addEventListener('click', () => {
          state.sort = btn.dataset.sort || 'servers';
          if (els.sort) els.sort.value = state.sort;
          syncSortButtons(state.sort);
          renderTable();
        });
      }
    }
    if (els.sort) {
      els.sort.addEventListener('change', () => {
        state.sort = els.sort.value;
        syncSortButtons(state.sort);
        renderTable();
      });
    }
    if (els.clearFilter) {
      els.clearFilter.addEventListener('click', () => {
        state.selectedCountry = '';
        state.search = '';
        if (els.search) els.search.value = '';
        els.clearFilter.hidden = true;
        hideTip();
        renderMap();
        renderTable();
      });
    }
  }

  const shortDateFormatter = (() => {
    try { return new Intl.DateTimeFormat(lang, { month: 'short', day: 'numeric', timeZone: 'UTC' }); } catch { return null; }
  })();

  // A history of one or two days needs the time too, or two marks would have the same date.
  const shortTimeFormatter = (() => {
    try { return new Intl.DateTimeFormat(lang, { hour: '2-digit', minute: '2-digit', timeZone: 'UTC' }); } catch { return null; }
  })();

  const formatShortDate = ts => {
    const d = new Date(ts);
    if (shortDateFormatter) {
      try { return shortDateFormatter.format(d); } catch { /* fallback below */ }
    }
    const pad = v => String(v).padStart(2, '0');
    return `${pad(d.getUTCMonth() + 1)}-${pad(d.getUTCDate())}`;
  };

  function buildChartSvg({ id, points, suffix = '', minFixed = null, maxFixed = null, ariaLabel = '' }) {
    const w = 360;
    const h = 156;
    const padL = 44;
    const padR = 14;
    const padT = 14;
    const padB = 26;
    const plotW = w - padL - padR;
    const plotH = h - padT - padB;
    const baseY = padT + plotH;

    const svg = svgEl('svg', {
      class: 'live-chart-svg',
      viewBox: `0 0 ${w} ${h}`,
      role: 'img',
      'aria-label': ariaLabel,
      preserveAspectRatio: 'xMidYMid meet',
      'data-chart': id,
    });

    const values = points.map(p => p.v);
    let yMin = minFixed !== null ? minFixed : Math.min(...values);
    let yMax = maxFixed !== null ? maxFixed : Math.max(...values);
    if (yMin === yMax) {
      if (minFixed === null) yMin = Math.max(0, yMin - 1);
      if (maxFixed === null) yMax = yMax + 1;
      if (yMin === yMax) yMax = yMin + 1;
    } else if (minFixed === null || maxFixed === null) {
      const span = yMax - yMin;
      const pad = Math.max(1, Math.ceil(span * 0.12));
      if (minFixed === null) yMin = Math.max(0, yMin - pad);
      if (maxFixed === null) yMax = yMax + pad;
    }

    const xMin = points[0].ts;
    const xMax = points[points.length - 1].ts;
    const xOf = ts => {
      if (points.length === 1 || xMax <= xMin) return padL + plotW / 2;
      return padL + ((ts - xMin) / (xMax - xMin)) * plotW;
    };
    const yOf = v => baseY - ((v - yMin) / (yMax - yMin)) * plotH;

    svg.append(svgEl('rect', {
      x: padL,
      y: padT,
      width: plotW,
      height: plotH,
      class: 'chart-frame',
    }));

    for (let i = 1; i < 6; i += 1) {
      const gx = padL + (plotW * i) / 6;
      svg.append(svgEl('line', {
        x1: gx.toFixed(1),
        y1: padT,
        x2: gx.toFixed(1),
        y2: baseY,
        class: 'chart-grid',
      }));
    }

    for (let i = 0; i <= 4; i += 1) {
      const val = yMin + ((yMax - yMin) * i) / 4;
      const y = yOf(val);
      const isMajor = i === 0 || i === 2 || i === 4;
      svg.append(svgEl('line', {
        x1: padL,
        y1: y.toFixed(1),
        x2: padL + plotW,
        y2: y.toFixed(1),
        class: isMajor ? 'chart-grid chart-grid-major' : 'chart-grid',
      }));
      if (isMajor) {
        const lbl = svgEl('text', {
          x: padL - 7,
          y: (y + 3.5).toFixed(1),
          'text-anchor': 'end',
          class: 'chart-axis',
        });
        lbl.textContent = `${fmtNum(Math.round(val))}${suffix}`;
        svg.append(lbl);
      }
    }

    const coords = points.map(p => [xOf(p.ts), yOf(p.v)]);
    if (coords.length >= 2) {
      const linePath = coords.map(([x, y], idx) => `${idx === 0 ? 'M' : 'L'}${x.toFixed(1)} ${y.toFixed(1)}`).join(' ');
      svg.append(svgEl('path', { d: linePath, class: 'chart-line' }));
    }

    const last = coords[coords.length - 1];
    svg.append(svgEl('circle', {
      cx: last[0].toFixed(1),
      cy: last[1].toFixed(1),
      r: coords.length === 1 ? '5' : '3.5',
      class: 'chart-dot',
    }));

    const xTicks = points.length === 1
      ? [{ ts: xMin, anchor: 'middle', x: padL + plotW / 2 }]
      : points.length >= 3
        ? [
          { ts: xMin, anchor: 'start', x: padL },
          { ts: points[Math.floor((points.length - 1) / 2)].ts, anchor: 'middle', x: padL + plotW / 2 },
          { ts: xMax, anchor: 'end', x: padL + plotW },
        ]
        : [
          { ts: xMin, anchor: 'start', x: padL },
          { ts: xMax, anchor: 'end', x: padL + plotW },
        ];
    const dates = xTicks.map(tick => formatShortDate(tick.ts)), same = new Set(dates).size < dates.length;
    for (const [place, tick] of xTicks.entries()) {
      const lbl = svgEl('text', {
        x: tick.x.toFixed(1),
        y: h - 7,
        'text-anchor': tick.anchor,
        class: 'chart-axis',
      });
      lbl.textContent = same && shortTimeFormatter && dates[place] === dates[place - 1] ? shortTimeFormatter.format(new Date(tick.ts)) : dates[place];
      svg.append(lbl);
    }

    return svg;
  }

  function renderChartCard({ id, title, points, suffix = '', minFixed = null, maxFixed = null, ariaLabel = '' }) {
    const card = el('article', { class: 'paper live-chart-card' });
    const head = el('div', { class: 'live-chart-head' });
    head.append(el('h3', { class: 'live-chart-title' }, title));

    if (!points.length) {
      head.append(el('span', { class: 'live-chart-value' }, '-'));
      card.append(head);
      card.append(el('p', { class: 'small live-chart-empty' }, T.history_no_survival || 'No three-hour rechecks yet.'));
      return card;
    }

    const latest = points[points.length - 1].v;
    const minV = Math.min(...points.map(p => p.v));
    const maxV = Math.max(...points.map(p => p.v));
    head.append(el('span', { class: 'live-chart-value' }, `${fmtNum(latest)}${suffix}`));
    card.append(head);
    card.append(el('p', { class: 'small live-chart-meta' }, fmt(T.history_min_max || 'min {min} · max {max}', {
      min: `${fmtNum(minV)}${suffix}`,
      max: `${fmtNum(maxV)}${suffix}`,
    })));
    card.append(buildChartSvg({ id, points, suffix, minFixed, maxFixed, ariaLabel }));
    return card;
  }

  function renderHistory(history) {
    if (!els.historySection || !els.historyCharts || !els.historySrRows) return;
    if (!history || history.rows.length < 3) {
      els.historySection.hidden = true;
      return;
    }

    const rows = history.rows;
    const serverPts = rows.map(r => ({ ts: r.ts, v: r.servers }));
    const survivalPts = rows.filter(r => r.survival !== null).map(r => ({ ts: r.ts, v: r.survival.pct }));
    const countryPts = rows.map(r => ({ ts: r.ts, v: r.countries }));

    if (els.historyRange) {
      els.historyRange.textContent = fmt(T.history_range || '{n} checks · {from} to {to}', {
        n: fmtNum(rows.length),
        from: formatShortDate(rows[0].ts),
        to: formatShortDate(rows[rows.length - 1].ts),
      });
    }

    els.historyCharts.textContent = '';
    els.historyCharts.append(
      renderChartCard({
        id: 'servers',
        title: T.history_servers_title || 'Working servers',
        points: serverPts,
        ariaLabel: T.history_aria_servers || 'Working VPN servers over time',
      }),
      renderChartCard({
        id: 'survival',
        title: T.history_survival_title || 'Still work after 3 hours',
        points: survivalPts,
        suffix: '%',
        minFixed: 0,
        maxFixed: 100,
        ariaLabel: T.history_aria_survival || 'Share of servers still working after three hours',
      }),
      renderChartCard({
        id: 'countries',
        title: T.history_countries_title || 'Countries',
        points: countryPts,
        ariaLabel: T.history_aria_countries || 'Countries with working VPN servers over time',
      }),
    );

    els.historySrRows.textContent = '';
    for (const row of rows) {
      const tr = document.createElement('tr');
      tr.append(
        el('th', { scope: 'row' }, formatUtc(row.t) || row.t),
        el('td', null, fmtNum(row.servers)),
        el('td', null, row.survival !== null ? `${fmtNum(row.survival.pct)}%` : '-'),
        el('td', null, fmtNum(row.countries)),
      );
      els.historySrRows.append(tr);
    }

    els.historySection.hidden = false;
  }

  function renderWorks(works) {
    if (!els.worksTable || !els.worksRows || !els.worksEmpty) return;
    if (!works || works.rows.length === 0) {
      els.worksEmpty.hidden = false;
      if (els.worksIntro) els.worksIntro.hidden = true;
      els.worksTable.hidden = true;
      if (els.worksMeta) els.worksMeta.hidden = true;
      return;
    }

    const wayLabels = {
      direct: T.works_way_direct || 'Without a server',
      server: T.works_way_server || 'Server or proxy',
      tor: T.works_way_tor || 'Tor',
    };

    els.worksRows.textContent = '';
    for (const row of works.rows) {
      const tr = document.createElement('tr');
      const label = lang === 'ru' ? row.countryRu : row.country;
      tr.append(
        el('th', { scope: 'row' }, label),
        el('td', { class: 'num', 'data-label': T.works_col_mobile || 'Mobile internet' }, row.mobile ? `${fmtNum(row.mobile[0])} / ${fmtNum(row.mobile[1])}` : '-'),
        el('td', { class: 'num', 'data-label': T.works_col_home || 'Home internet' }, row.home ? `${fmtNum(row.home[0])} / ${fmtNum(row.home[1])}` : '-'),
        el('td', { 'data-label': T.works_col_way || 'What helped' }, row.way ? (wayLabels[row.way] || '-') : '-'),
      );
      els.worksRows.append(tr);
    }

    els.worksEmpty.hidden = true;
    if (els.worksIntro) els.worksIntro.hidden = false;
    els.worksTable.hidden = false;
    if (els.worksMeta) {
      if (works.updated) {
        els.worksMeta.textContent = fmt(T.works_updated || 'Updated {date}', { date: formatDate(works.updated) });
        els.worksMeta.hidden = false;
      } else {
        els.worksMeta.hidden = true;
      }
    }
  }

  async function init() {
    if (els.status) els.status.hidden = false;
    const [freshRes, proxiesRes, historyRes, works] = await Promise.all([
      fetchJsonWithFallback('fresh.json', validateSummary),
      fetchJsonWithFallback('proxies.json', validateSummary),
      fetchJsonWithFallback('history.json', validateHistory),
      fetchWorks(),
    ]);

    renderHistory(historyRes ? historyRes.data : null);
    renderWorks(works);

    const fresh = freshRes ? freshRes.data : null;
    const proxies = (proxiesRes ? proxiesRes.data : null) || (fresh ? fresh.proxies : null);
    const usedMirror = (freshRes && freshRes.mirrorIndex > 0) || (proxiesRes && proxiesRes.mirrorIndex > 0);

    if (!fresh && !proxies) {
      if (els.status) {
        els.status.textContent = T.error_load || 'Could not load the live summary right now.';
        els.status.classList.add('is-error');
      }
      return;
    }

    const serverCountries = fresh ? fresh.countries : {};
    const proxyCountries = proxies ? proxies.countries : {};
    const bestMs = fresh ? fresh.best_ms : {};
    const codes = new Set([...Object.keys(serverCountries), ...Object.keys(proxyCountries)]);

    state.rows = [...codes].map(code => {
      const name = countryName(code, dnLocal);
      const nameEn = countryName(code, dnEn);
      const nameRu = countryName(code, dnRu);
      return {
        code,
        name,
        servers: serverCountries[code] || 0,
        proxies: proxyCountries[code] || 0,
        bestMs: bestMs[code] || 0,
        haystack: `${code} ${name} ${nameEn} ${nameRu}`.toLowerCase(),
      };
    });
    state.maxServers = state.rows.reduce((m, r) => Math.max(m, r.servers), 1);
    state.maxProxies = state.rows.reduce((m, r) => Math.max(m, r.proxies), 1);

    const serverCountryCount = Object.values(serverCountries).filter(v => v > 0).length;
    if (els.stats) els.stats.hidden = false;
    setDrum(els.statServers, fresh ? fresh.published : 0);
    setDrum(els.statCountries, serverCountryCount || codes.size);
    setDrum(els.statProxies, proxies ? proxies.published : 0);
    if (els.statProxiesSub && proxies && proxies.kinds) {
      els.statProxiesSub.textContent = fmt(T.stat_proxies_sub || '{http} HTTP · {socks5} SOCKS5', {
        http: fmtNum(proxies.kinds.http),
        socks5: fmtNum(proxies.kinds.socks5),
      });
    }

    const statusParts = [];
    if (fresh && fresh.checked_at) {
      const rel = relativeTime(fresh.checked_at);
      const utc = formatUtc(fresh.checked_at);
      statusParts.push(`${T.checked_prefix || 'Checked'} ${rel}${utc ? ` (${utc})` : ''}`);
    }
    if (proxies && proxies.checked_at && (!fresh || proxies.checked_at !== fresh.checked_at)) {
      const pRel = relativeTime(proxies.checked_at);
      statusParts.push(`${T.checked_proxies_prefix || 'proxies'} ${pRel}`);
    }
    if (usedMirror && T.from_mirror) statusParts.push(T.from_mirror);
    if (els.status) {
      els.status.textContent = statusParts.join(' · ');
      els.status.classList.add('is-live');
    }

    if (els.mapSection) els.mapSection.hidden = false;
    if (els.countriesSection) els.countriesSection.hidden = false;
    wireControls();
    renderMap();
    renderTable();
    if (els.mapSection) els.mapSection.dispatchEvent(new Event('cable'));
  }

  init();
})();
