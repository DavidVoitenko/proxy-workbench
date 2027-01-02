// Progressive enhancement for the "Your iPhone" guided picker.
// Without this script all five ways stay visible as an ordinary list with headings.
(() => {
  'use strict';

  const stage = document.querySelector('.iphone-stage');
  if (!stage) return;
  const picker = stage.querySelector('.iphone-picker');
  const ways = [...stage.querySelectorAll('.iphone-way')];
  if (!picker || !ways.length) return;

  const calm = matchMedia('(prefers-reduced-motion: reduce)');
  const docMain = document.querySelector('main.doc');
  const toc = document.querySelector('.doc-toc');
  if (toc) toc.hidden = true;
  if (docMain) docMain.classList.remove('has-contents');

  const d = stage.dataset;
  const wayIds = ways.map(item => item.id);
  const wayMap = new Map(ways.map(item => [item.id, item]));
  const wayTitles = new Map(ways.map(item => [item.id, item.dataset.short || item.querySelector('h2')?.textContent?.trim() || item.id]));

  const questions = {
    pc: picker.querySelector('[data-question="pc"]'),
    key: picker.querySelector('[data-question="key"]'),
    open: picker.querySelector('[data-question="open"]'),
  };
  const dots = [...picker.querySelectorAll('.iphone-dots .lamp')];
  const progressText = picker.querySelector('.iphone-progress-text');
  const resetBtn = picker.querySelector('.iphone-reset');
  const promptEl = picker.querySelector('.iphone-prompt');
  const live = stage.querySelector('.iphone-live');

  // Fallback chains keep only ways that fit the visitor's answers.
  const CHAINS = {
    'sing-box': ['sing-box', 'karing', 'hiddify', 'wifi', 'home-gateway', 'own-key'],
    'sing-box-nopc': ['sing-box', 'karing', 'hiddify'],
    hiddify: ['hiddify', 'karing', 'sing-box', 'wifi', 'home-gateway', 'own-key'],
    'hiddify-nopc': ['hiddify', 'karing', 'sing-box'],
    'karing-nopc': ['karing', 'hiddify', 'sing-box'],
    wifi: ['wifi', 'sing-box', 'hiddify', 'karing', 'home-gateway', 'own-key'],
    'home-gateway': ['home-gateway', 'wifi', 'sing-box', 'hiddify', 'karing', 'own-key'],
    'own-key-pc': ['own-key', 'wifi', 'home-gateway', 'sing-box', 'karing', 'hiddify'],
    'own-key-nopc': ['own-key', 'sing-box', 'karing', 'hiddify'],
  };

  // Direct hash entries pre-fill the matching canonical answers so sharing a link works cleanly.
  const HASH_PRESETS = {
    'sing-box': { pc: 'no', key: 'no', open: null, chain: 'sing-box-nopc', step: 0 },
    hiddify: { pc: 'no', key: 'no', open: null, chain: 'hiddify-nopc', step: 0 },
    karing: { pc: 'no', key: 'no', open: null, chain: 'karing-nopc', step: 0 },
    'own-key': { pc: 'no', key: 'yes', open: null, chain: 'own-key-nopc', step: 0 },
    wifi: { pc: 'yes', key: 'no', open: 'browser', chain: 'wifi', step: 0 },
    'home-gateway': { pc: 'yes', key: 'no', open: 'apps', chain: 'home-gateway', step: 0 },
  };

  const state = { pc: null, key: null, open: null, chainKey: null, step: 0 };

  const say = text => {
    if (!live) return;
    live.textContent = '';
    requestAnimationFrame(() => { live.textContent = text; });
  };

  const resolve = () => {
    if (!state.pc || !state.key) return { needOpen: false, way: null, chainKey: null };
    if (state.key === 'yes') {
      return { needOpen: false, way: 'own-key', chainKey: state.pc === 'yes' ? 'own-key-pc' : 'own-key-nopc' };
    }
    if (state.pc === 'no') return { needOpen: false, way: 'sing-box', chainKey: 'sing-box-nopc' };
    if (!state.open) return { needOpen: true, way: null, chainKey: null };
    if (state.open === 'browser') return { needOpen: true, way: 'wifi', chainKey: 'wifi' };
    return { needOpen: true, way: 'sing-box', chainKey: 'sing-box' };
  };

  const syncHash = id => {
    const target = id ? `#${id}` : location.pathname + location.search;
    if ((id && location.hash !== target) || (!id && HASH_PRESETS[location.hash.slice(1)])) {
      history.replaceState(null, '', target);
    }
  };

  const scrollToEl = el => {
    if (!el) return;
    const box = el.getBoundingClientRect();
    if (box.top < 0 || box.top > innerHeight * 0.78) {
      el.scrollIntoView({ block: 'start', behavior: calm.matches ? 'auto' : 'smooth' });
    }
  };

  const decorateWay = (way, chain, step) => {
    const bar = way.querySelector('.iphone-fallback');
    if (!bar) return;
    const nextBtn = bar.querySelector('.iphone-next');
    const prevBtn = bar.querySelector('.iphone-prev');
    const altLink = bar.querySelector('.iphone-alt-link');
    const nextId = chain[step + 1] || null;
    const prevId = step > 0 ? chain[step - 1] : null;
    if (nextBtn) {
      if (nextId) {
        const name = wayTitles.get(nextId) || nextId;
        nextBtn.textContent = (d.nextTpl || 'Try {way}').replace('{way}', name);
        nextBtn.dataset.go = nextId;
        nextBtn.hidden = false;
      } else {
        nextBtn.hidden = true;
      }
    }
    if (prevBtn) {
      if (prevId) {
        prevBtn.hidden = false;
      } else {
        prevBtn.hidden = true;
      }
    }
    if (altLink) {
      altLink.hidden = Boolean(nextId);
    }
    bar.hidden = false;
  };

  const render = ({ updateHash = true, focusWay = false, announce = false } = {}) => {
    const resolved = resolve();
    const hasAnswer = Boolean(state.pc || state.key || state.open);
    const activeChainKey = state.chainKey || resolved.chainKey;
    const activeChain = activeChainKey ? CHAINS[activeChainKey] : [];
    const activeWayId = activeChain.length ? activeChain[Math.min(state.step, activeChain.length - 1)] : null;

    if (questions.pc) {
      questions.pc.hidden = false;
      questions.pc.classList.toggle('is-answered', Boolean(state.pc));
    }
    if (questions.key) {
      questions.key.hidden = !state.pc;
      questions.key.classList.toggle('is-answered', Boolean(state.key));
    }
    if (questions.open) {
      questions.open.hidden = !resolved.needOpen;
      questions.open.classList.toggle('is-answered', Boolean(state.open));
    }

    const total = resolved.needOpen ? 3 : 2;
    const answered = (state.pc ? 1 : 0) + (state.key ? 1 : 0) + (resolved.needOpen && state.open ? 1 : 0);
    dots.forEach((lamp, index) => {
      const visible = index < total;
      lamp.hidden = !visible;
      lamp.classList.toggle('is-on', index < answered);
    });
    if (progressText) {
      const tpl = d.progressTpl || 'Question {done} of {total}';
      const done = activeWayId ? total : Math.min(total, answered + 1);
      progressText.textContent = (activeWayId ? (d.doneLabel || tpl) : tpl)
        .replace('{done}', String(done))
        .replace('{total}', String(total));
    }
    if (resetBtn) resetBtn.hidden = !hasAnswer && !activeWayId;
    if (promptEl) promptEl.hidden = Boolean(activeWayId);

    for (const [name, fieldset] of Object.entries(questions)) {
      if (!fieldset) continue;
      for (const btn of fieldset.querySelectorAll('button[data-value]')) {
        btn.setAttribute('aria-pressed', String(state[name] === btn.dataset.value));
      }
    }

    for (const way of ways) {
      const isActive = way.id === activeWayId;
      way.hidden = !isActive;
      if (isActive) decorateWay(way, activeChain, Math.min(state.step, activeChain.length - 1));
    }

    if (updateHash) syncHash(activeWayId);
    stage.dispatchEvent(new Event('cable'));

    if (activeWayId && announce) {
      const name = wayTitles.get(activeWayId) || activeWayId;
      say((d.announceTpl || 'Shown: {way}').replace('{way}', name));
    }
    if (activeWayId && focusWay) {
      const target = wayMap.get(activeWayId);
      const heading = target?.querySelector('h2');
      if (heading) {
        heading.setAttribute('tabindex', '-1');
        heading.focus({ preventScroll: true });
      }
      scrollToEl(target);
    }
  };

  // Wire up answer keys with RTL-aware arrow-key navigation.
  for (const [name, fieldset] of Object.entries(questions)) {
    if (!fieldset) continue;
    const buttons = [...fieldset.querySelectorAll('button[data-value]')];
    buttons.forEach((btn, index) => {
      btn.addEventListener('click', () => {
        state[name] = btn.dataset.value;
        if (name === 'pc' && state.pc === 'no') state.open = null;
        if (name === 'key' && state.key === 'yes') state.open = null;
        state.chainKey = null;
        state.step = 0;
        const resolved = resolve();
        render({ updateHash: true, focusWay: false, announce: Boolean(resolved.way) });
        if (resolved.way) {
          scrollToEl(wayMap.get(resolved.way));
        } else if (name === 'pc' && questions.key && !questions.key.hidden) {
          questions.key.querySelector('button[data-value]')?.focus({ preventScroll: true });
        } else if (name === 'key' && questions.open && !questions.open.hidden) {
          questions.open.querySelector('button[data-value]')?.focus({ preventScroll: true });
        }
      });
      btn.addEventListener('keydown', event => {
        const rtl = getComputedStyle(fieldset).direction === 'rtl';
        const step = event.key === 'ArrowDown' ? 1
          : event.key === 'ArrowUp' ? -1
          : event.key === (rtl ? 'ArrowLeft' : 'ArrowRight') ? 1
          : event.key === (rtl ? 'ArrowRight' : 'ArrowLeft') ? -1
          : 0;
        if (event.key === 'Home') {
          event.preventDefault();
          buttons[0].focus();
        } else if (event.key === 'End') {
          event.preventDefault();
          buttons[buttons.length - 1].focus();
        } else if (step) {
          event.preventDefault();
          buttons[(index + step + buttons.length) % buttons.length].focus();
        }
      });
    });
  }

  // Fallback bar buttons inside each way.
  for (const way of ways) {
    const bar = way.querySelector('.iphone-fallback');
    if (!bar) continue;
    const nextBtn = bar.querySelector('.iphone-next');
    const prevBtn = bar.querySelector('.iphone-prev');
    if (nextBtn) {
      nextBtn.addEventListener('click', () => {
        const resolved = resolve();
        const chainKey = state.chainKey || resolved.chainKey || (wayIds.includes(way.id) ? way.id : 'hiddify');
        state.chainKey = chainKey;
        const chain = CHAINS[chainKey] || CHAINS.hiddify;
        if (state.step + 1 < chain.length) {
          state.step += 1;
          render({ updateHash: true, focusWay: true, announce: true });
        }
      });
    }
    if (prevBtn) {
      prevBtn.addEventListener('click', () => {
        if (state.step > 0) {
          state.step -= 1;
          render({ updateHash: true, focusWay: true, announce: true });
        }
      });
    }
  }

  if (resetBtn) {
    resetBtn.addEventListener('click', () => {
      state.pc = null;
      state.key = null;
      state.open = null;
      state.chainKey = null;
      state.step = 0;
      render({ updateHash: true, focusWay: false, announce: false });
      questions.pc?.querySelector('button[data-value]')?.focus({ preventScroll: true });
      say(d.resetAnnounce || '');
    });
  }

  const applyHash = () => {
    const raw = location.hash.slice(1);
    const preset = HASH_PRESETS[raw];
    if (!preset) return false;
    state.pc = preset.pc;
    state.key = preset.key;
    state.open = preset.open;
    state.chainKey = preset.chain;
    state.step = preset.step;
    render({ updateHash: false, focusWay: false, announce: false });
    return true;
  };

  addEventListener('hashchange', () => {
    applyHash();
  });

  picker.hidden = false;
  if (!applyHash()) render({ updateHash: false, focusWay: false, announce: false });
})();

/* One-tap iPhone server page and Telegram Mini App bridge.
   No external Telegram script is loaded; launch identity data in location.hash is never read and is scrubbed immediately. */
(() => {
  'use strict';

  // -- iphone-miniapp helpers start --
  const LIST_BASE = 'https://raw.githubusercontent.com/DavidVoitenko/proxy-workbench/servers/';
  const MIRROR_BASE = 'https://cdn.jsdelivr.net/gh/DavidVoitenko/proxy-workbench@servers/';
  const PROFILE_NAME = 'Workbench';
  const MAX_FRESH_BYTES = 262144;
  const MAX_THEME_PARAM_LEN = 4096;
  const FETCH_TIMEOUT_MS = 8000;
  const STALE_HOURS = 24;
  const COUNTRY_RE = /^[A-Z]{2}$/;
  const HEX_COLOR_RE = /^#[0-9a-fA-F]{6}$/;
  const TG_KEY_RE = /^tgWebApp/;
  const ALLOWED_TG_EVENTS = new Set(['web_app_ready', 'web_app_open_link']);
  const TELEGRAM_WEB = /^https:\/\/web\.telegram\.org$/;
  const THEME_MAP = {
    bg_color: '--tg-bg',
    secondary_bg_color: '--tg-secondary-bg',
    section_bg_color: '--tg-surface',
    text_color: '--tg-text',
    hint_color: '--tg-hint',
    link_color: '--tg-link',
    button_color: '--tg-button',
    button_text_color: '--tg-button-text',
    section_separator_color: '--tg-section-sep',
  };

  const once = value => encodeURIComponent(value);
  // Schemes match proxy_workbench/unblock/sharing/share.py.
  const APPS = {
    'sing-box': {
      name: 'sing-box',
      store: '6785326793',
      format: 'sing-box',
      noteKey: 'app_singbox_note',
      link: (url, name = PROFILE_NAME) => `sing-box://import-remote-profile?url=${once(url)}#${once(name)}`,
    },
    karing: {
      name: 'Karing',
      store: '6472431552',
      format: 'sing-box',
      noteKey: 'app_karing_note',
      link: url => `karing://install-config?url=${once(once(url))}&name=${once(PROFILE_NAME)}`,
    },
    hiddify: {
      name: 'Hiddify',
      store: '6596777532',
      format: 'sing-box',
      noteKey: 'app_hiddify_note',
      link: url => `hiddify://import/${url}#${once(PROFILE_NAME)}`,
    },
    'clash-mi': {
      name: 'Clash Mi',
      store: '6744321968',
      format: 'clash',
      noteKey: 'app_clashmi_note',
      link: (url, name = PROFILE_NAME) => `clashmi://install-config?url=${once(once(url))}&name=${once(name)}`,
    },
    happ: {
      name: 'Happ',
      store: '6504287215',
      format: 'links',
      noteKey: 'app_happ_note',
      link: url => `happ://add/${url}`,
    },
  };

  const detectTelegram = (hash, win) => {
    if (/(?:^#|&)tgWebApp(?:Data|Version|Platform|ThemeParams)=/.test(String(hash || ''))) return true;
    return Boolean(win && win.TelegramWebviewProxy && typeof win.TelegramWebviewProxy.postEvent === 'function');
  };

  const isDarkHex = hex => {
    if (!HEX_COLOR_RE.test(hex)) return null;
    const r = parseInt(hex.slice(1, 3), 16);
    const g = parseInt(hex.slice(3, 5), 16);
    const b = parseInt(hex.slice(5, 7), 16);
    return (0.299 * r + 0.587 * g + 0.114 * b) < 140;
  };

  const sanitizeThemeObject = raw => {
    const vars = {};
    if (!raw || typeof raw !== 'object' || Array.isArray(raw)) return { vars, scheme: null };
    for (const [key, cssVar] of Object.entries(THEME_MAP)) {
      const value = raw[key];
      if (typeof value === 'string' && HEX_COLOR_RE.test(value)) {
        vars[cssVar] = value.toLowerCase();
      }
    }
    if (!vars['--tg-surface'] && vars['--tg-secondary-bg']) {
      vars['--tg-surface'] = vars['--tg-bg'] || vars['--tg-secondary-bg'];
    }
    const bgDark = vars['--tg-bg'] ? isDarkHex(vars['--tg-bg']) : null;
    const scheme = bgDark === null ? null : (bgDark ? 'dark' : 'light');
    return { vars, scheme };
  };

  const parseTelegramTheme = hash => {
    // Do not let URLSearchParams decode the account data alongside the theme.
    const field = /(?:^#?|&)(tgWebAppThemeParams=[^&]*)/.exec(hash || '');
    if (!field || field[1].length > MAX_THEME_PARAM_LEN * 3 + 20) return { vars: {}, scheme: null };
    const encoded = new URLSearchParams(field[1]).get('tgWebAppThemeParams');
    if (!encoded || encoded.length > MAX_THEME_PARAM_LEN) return { vars: {}, scheme: null };
    try {
      return sanitizeThemeObject(JSON.parse(encoded));
    } catch {
      return { vars: {}, scheme: null };
    }
  };

  const scrubTelegramHash = (loc, hist) => {
    const rawHash = String(loc && loc.hash || '').replace(/^#/, '');
    if (!rawHash) return false;
    const parts = rawHash.split('&').filter(Boolean);
    const kept = [];
    let removed = false;
    for (const part of parts) {
      const eq = part.indexOf('=');
      const rawKey = eq === -1 ? part : part.slice(0, eq);
      let key = rawKey;
      try { key = decodeURIComponent(rawKey); } catch { /* leave raw key */ }
      if (TG_KEY_RE.test(key)) {
        removed = true;
      } else {
        kept.push(part);
      }
    }
    if (!removed) return false;
    const path = (loc.pathname || '').replace(/^\/{2,}/, '/');
    const nextUrl = `${path}${loc.search || ''}${kept.length ? '#' + kept.join('&') : ''}`;
    if (hist && typeof hist.replaceState === 'function') {
      hist.replaceState(null, '', nextUrl);
    }
    return true;
  };

  const postTelegramEvent = (eventType, eventData, win) => {
    if (!ALLOWED_TG_EVENTS.has(eventType)) return null;
    let payload = {};
    if (eventType === 'web_app_open_link') {
      const candidate = eventData && typeof eventData.url === 'string' ? eventData.url : '';
      let parsed;
      try { parsed = new URL(candidate); } catch { return null; }
      if (parsed.protocol !== 'http:' && parsed.protocol !== 'https:') return null;
      payload = { url: parsed.href, try_instant_view: false };
    }
    const serialized = JSON.stringify(payload);
    if (win && win.TelegramWebviewProxy && typeof win.TelegramWebviewProxy.postEvent === 'function') {
      win.TelegramWebviewProxy.postEvent(eventType, serialized);
      return 'proxy';
    }
    if (win && win.external && typeof win.external.notify === 'function') {
      win.external.notify(JSON.stringify({ eventType, eventData: payload }));
      return 'external';
    }
    if (win && win.parent && win.parent !== win && typeof win.parent.postMessage === 'function') {
      let target = '*';
      if (eventType === 'web_app_open_link') {
        try { target = new URL(win.location?.ancestorOrigins?.[0] || win.document.referrer).origin; }
        catch { return null; }
        if (!TELEGRAM_WEB.test(target)) return null;
      }
      win.parent.postMessage(JSON.stringify({ eventType, eventData: payload }), target);
      return 'iframe';
    }
    return null;
  };

  const validCountry = code => typeof code === 'string' && COUNTRY_RE.test(code) && code !== 'XX' && code !== 'ZZ' ? code : 'ALL';
  const validApp = id => (id && Object.hasOwn(APPS, id)) ? id : 'sing-box';

  const listUrl = (base, country) => {
    const cleanBase = base.endsWith('/') ? base : `${base}/`;
    const safeCountry = validCountry(country);
    return safeCountry === 'ALL' ? `${cleanBase}fresh.txt` : `${cleanBase}servers/${safeCountry}.txt`;
  };

  const SMART_LANGS = 'ar az bn de en es fa fr hi id it ja kk ko my pl pt ru tr uk ur uz vi zh-CN'.split(' ');
  const profileLanguage = locale => {
    const code = String(locale || '').split('-')[0].toLowerCase();
    if (code === 'zh') return 'zh-CN';
    return SMART_LANGS.includes(code) ? code : 'en';
  };
  const profileUrl = (base, format, country, profileCountries, smartLang) => {
    const cleanBase = base.endsWith('/') ? base : `${base}/`;
    const safeCountry = validCountry(country);
    if (format === 'links') return listUrl(cleanBase, safeCountry);
    const ext = format === 'clash' ? 'yaml' : 'json';
    if (safeCountry === 'ALL' && smartLang) return `${cleanBase}servers/iphone.${profileLanguage(smartLang)}.${ext}`;
    const rootFile = `${cleanBase}iphone.${ext}`;
    if (safeCountry === 'ALL') return rootFile;
    if (Array.isArray(profileCountries) && !profileCountries.includes(safeCountry)) return rootFile;
    return `${cleanBase}servers/${safeCountry}.${ext}`;
  };

  const storeUrl = app => `https://apps.apple.com/app/id${APPS[validApp(app)].store}`;

  const buildHandoffUrl = (origin, pathname, app, country, fromMirror, smartLang) => {
    const params = new URLSearchParams({
      step: 'open',
      app: validApp(app),
      country: validCountry(country),
    });
    if (fromMirror) params.set('from', 'mirror');
    if (smartLang) params.set('groups', profileLanguage(smartLang));
    return `${origin}${pathname}?${params.toString()}`;
  };

  const parseFreshJson = text => {
    if (typeof text !== 'string' || !text || text.length > MAX_FRESH_BYTES) return null;
    let raw;
    try { raw = JSON.parse(text); } catch { return null; }
    if (!raw || typeof raw !== 'object' || Array.isArray(raw)) return null;
    const published = raw.published;
    if (!Number.isSafeInteger(published) || published < 0 || published > 1000000) return null;
    const checkedMs = typeof raw.checked_at === 'string' ? Date.parse(raw.checked_at) : NaN;
    if (!Number.isFinite(checkedMs) || !/^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$/.test(raw.checked_at) ||
        new Date(checkedMs).toISOString().replace('.000Z', 'Z') !== raw.checked_at ||
        checkedMs > Date.now() + 300000) return null;
    const countries = {};
    if (raw.countries && typeof raw.countries === 'object' && !Array.isArray(raw.countries)) {
      for (const [code, value] of Object.entries(raw.countries)) {
        if (COUNTRY_RE.test(code) && code !== 'XX' && code !== 'ZZ' &&
            Number.isSafeInteger(value) && value > 0 && value <= published) {
          countries[code] = value;
        }
      }
    }
    let iphoneProfiles = null;
    if (raw.iphone_profiles && typeof raw.iphone_profiles === 'object' && !Array.isArray(raw.iphone_profiles)) {
      const rp = raw.iphone_profiles;
      const singBox = Number.isSafeInteger(rp.sing_box) && rp.sing_box > 0 ? rp.sing_box : 0;
      const clash = Number.isSafeInteger(rp.clash) && rp.clash > 0 ? rp.clash : 0;
      const profCountries = Array.isArray(rp.countries)
        ? rp.countries.filter(code => typeof code === 'string' && COUNTRY_RE.test(code) && code !== 'XX' && code !== 'ZZ')
        : [];
      iphoneProfiles = { singBox, clash, countries: profCountries };
      if (Object.hasOwn(rp, 'by_format')) {
        iphoneProfiles.byFormat = {};
        for (const ext of ['json', 'yaml']) {
          const codes = rp.by_format?.[ext];
          const offered = new Set(Array.isArray(codes) && codes.length <= 676 ? codes : []);
          iphoneProfiles.byFormat[ext] = profCountries.filter(code => offered.has(code));
        }
      }
      if (rp.smart && typeof rp.smart === 'object') {
        iphoneProfiles.smart = ['json', 'yaml'].filter(ext => {
          const codes = rp.smart[ext]?.countries;
          return (ext === 'json' ? singBox : clash) > 0 && Array.isArray(codes) &&
            codes.length <= 676 && codes.every(code => typeof code === 'string' && COUNTRY_RE.test(code) && code !== 'XX' && code !== 'ZZ');
        });
      }
    }
    return { published, checkedAt: new Date(checkedMs), countries, iphoneProfiles };
  };

  const pickCountries = (counts, locale) => {
    let names = null;
    try { names = new Intl.DisplayNames([locale || 'en'], { type: 'region' }); } catch { /* code fallback */ }
    const labelOf = code => {
      try {
        const name = names && names.of(code);
        return name && name !== code ? name : code;
      } catch {
        return code;
      }
    };
    const entries = Object.entries(counts || {}).filter(([code, n]) => COUNTRY_RE.test(code) && code !== 'XX' && code !== 'ZZ' && Number.isSafeInteger(n) && n > 0);
    const filtered = entries.filter(([, n]) => n >= 10);
    const chosen = filtered.length ? filtered : entries;
    return chosen
      .map(([code, count]) => ({ code, count, name: labelOf(code) }))
      .sort((a, b) => a.name.localeCompare(b.name, locale || 'en'));
  };

  const readBoundedText = async (response, limit) => {
    if (!response.body || typeof response.body.getReader !== 'function') throw new Error('no_stream');
    const reader = response.body.getReader();
    const decoder = new TextDecoder('utf-8', { fatal: true });
    let total = 0;
    let out = '';
    try {
      while (true) {
        const { done, value } = await reader.read();
        if (done) break;
        total += value.byteLength;
        if (total > limit) {
          reader.cancel().catch(() => {});
          throw new Error('too_large');
        }
        out += decoder.decode(value, { stream: true });
      }
      out += decoder.decode();
      return out;
    } finally {
      reader.releaseLock();
    }
  };
  // -- iphone-miniapp helpers end --

  const main = document.querySelector('main.iphone-page');
  if (!main) return;

  const lang = main.dataset.lang || document.documentElement.lang || 'en';
  const i18nNode = document.getElementById('iphone-i18n');
  let T = {};
  try { T = i18nNode ? JSON.parse(i18nNode.textContent) : {}; } catch { T = {}; }

  const fmt = (tpl, vars) => String(tpl || '').replace(/\{(\w+)\}/g, (_, k) => (k in vars ? String(vars[k]) : ''));
  const fmtNum = n => {
    try { return new Intl.NumberFormat(lang).format(n); } catch { return String(n); }
  };
  const $ = id => document.getElementById(id);

  // Detect Telegram and read theme params ONLY, then immediately scrub tgWebApp* data from the URL hash.
  const inTelegram = detectTelegram(location.hash, window);
  const initialTheme = inTelegram ? parseTelegramTheme(location.hash) : { vars: {}, scheme: null };
  scrubTelegramHash(location, history);

  const applyTheme = theme => {
    const root = document.documentElement;
    for (const cssVar of Object.values(THEME_MAP)) {
      if (theme.vars[cssVar]) root.style.setProperty(cssVar, theme.vars[cssVar]);
    }
    const dark = theme.scheme
      ? theme.scheme === 'dark'
      : (window.matchMedia && window.matchMedia('(prefers-color-scheme: dark)').matches);
    root.classList.toggle('is-tg-dark', dark);
    root.classList.toggle('is-tg-light', !dark);
  };

  if (inTelegram) {
    document.documentElement.classList.add('is-telegram-miniapp');
    applyTheme(initialTheme);
    window.addEventListener('message', event => {
      if (event.source !== window.parent || !TELEGRAM_WEB.test(event.origin) ||
          typeof event.data !== 'string' || event.data.length > MAX_THEME_PARAM_LEN) return;
      let msg;
      try { msg = JSON.parse(event.data); } catch { return; }
      if (msg && msg.eventType === 'theme_changed' && msg.eventData && msg.eventData.theme_params) {
        applyTheme(sanitizeThemeObject(msg.eventData.theme_params));
      }
    });
    postTelegramEvent('web_app_ready', {}, window);
  }

  const query = new URLSearchParams(location.search);
  const state = {
    app: query.has('app') ? validApp(query.get('app')) : 'sing-box',
    country: validCountry(query.get('country')),
    fromMirror: false,
    base: LIST_BASE,
    step: query.get('step') === 'open' ? 'open' : 'full',
    profiles: null,
    hasProfiles: true,
    smartFormats: [],
    checking: false,
    unavailable: false,
    smart: query.get('step') === 'open' && SMART_LANGS.includes(query.get('groups')),
  };

  const options = $('ip-options');
  if (options && (inTelegram || state.app !== 'sing-box')) options.open = true;
  const appButtons = [...document.querySelectorAll('#ip-apps .iphone-app-btn')];
  const heading = $('ip-heading');
  const lead = $('ip-lead');
  const statusEl = $('ip-status');
  const fullSection = $('ip-full');
  const handoffSection = $('ip-handoff');
  const countrySelect = $('ip-country');
  const countryLabelEl = $('ip-country-label');
  const mirrorHint = $('ip-mirror-hint');
  const loadBtn = $('ip-load');
  const mirrorBox = $('ip-mirror-box');
  const mirror = $('ip-mirror');
  const appNote = $('ip-app-note');
  const installBtn = $('ip-install');
  const addBtn = $('ip-add');
  const profileNote = $('ip-profile-note');
  const smartBox = $('ip-smart-box');
  const smartCheck = $('ip-smart');
  const smartLanguage = state.smart ? query.get('groups') : profileLanguage(lang === 'en' ? navigator.language : lang);
  const canChooseGroups = () => state.hasProfiles && state.country === 'ALL' && ['sing-box', 'clash-mi'].includes(state.app);
  const hasGroups = () => state.smartFormats.includes(state.app === 'sing-box' ? 'json' : 'yaml');
  // Telegram checked the selected format before handing the link to Safari.
  const chosenLanguage = () => state.smart && !state.checking && canChooseGroups() &&
    (hasGroups() || state.step === 'open') ? smartLanguage : '';
  const addNote = $('ip-add-note');
  const importNote = $('ip-import-note');
  const firstNote = $('ip-first');
  const startNote = $('ip-start');
  const onDemandText = $('ip-ondemand-text');
  const handoffSteps = $('ip-handoff-steps');
  const missingHint = $('ip-missing-hint');
  const handoffOpen = $('ip-handoff-open');
  const handoffInstall = $('ip-handoff-install');
  const manualText = $('ip-manual-text');
  const addressEl = $('ip-address');
  const copyBtn = $('ip-copy');
  const rawWrap = $('ip-raw-wrap');
  const rawAddressEl = $('ip-raw-address');
  const copyRawBtn = $('ip-copy-raw');
  const copyStatus = $('ip-copy-status');

  const currentListUrl = () => listUrl(state.base, state.country);
  const profileCountries = () => state.profiles?.byFormat?.[APPS[state.app].format === 'clash' ? 'yaml' : 'json']
    ?? state.profiles?.countries;
  // The chosen client determines the format. A summary can never downgrade it to a raw list.
  const currentTargetUrl = () => profileUrl(state.base, APPS[state.app].format,
    state.country, profileCountries(), chosenLanguage());

  const render = () => {
    const app = APPS[state.app];
    const rawList = currentListUrl();
    const url = currentTargetUrl();
    const isProfile = app.format !== 'links';
    const store = storeUrl(state.app);
    const deeplink = app.link(url, chosenLanguage() ? 'Proxy Workbench · Groups' : PROFILE_NAME);
    const inHandoff = state.step === 'open';
    if (!canChooseGroups()) state.smart = state.unavailable = false;
    if (state.smart && !state.checking && !inHandoff && !hasGroups()) {
      state.smart = false;
      state.unavailable = true;
    }
    if (smartBox) smartBox.hidden = !canChooseGroups();
    const pending = state.checking && state.smart && canChooseGroups();
    const countries = profileCountries();
    const removed = isProfile && state.country !== 'ALL' && countries && !countries.includes(state.country);
    if (removed && loadBtn) loadBtn.hidden = false;
    if (smartCheck) smartCheck.checked = pending || Boolean(chosenLanguage());
    $('ip-smart-load').hidden = !smartCheck?.checked;
    $('ip-handoff-groups').hidden = !chosenLanguage();
    const result = $('ip-smart-result');
    result.hidden = !pending && !state.unavailable;
    result.textContent = pending ? T.smart_pending : state.unavailable ? T.smart_missing : '';
    if (copyBtn) copyBtn.disabled = Boolean(pending || removed);

    for (const btn of appButtons) {
      const selected = btn.dataset.app === state.app;
      btn.setAttribute('aria-checked', String(selected));
      btn.tabIndex = selected ? 0 : -1;
    }

    if (appNote) appNote.textContent = T[app.noteKey] || '';
    if (installBtn) {
      installBtn.href = store;
      installBtn.textContent = fmt(T.btn_install, { app: app.name });
    }
    if (addBtn) {
      addBtn.setAttribute('aria-disabled', String(Boolean(pending || removed)));
      if (pending || removed) addBtn.removeAttribute('href');
      else {
        addBtn.href = inTelegram
          ? buildHandoffUrl(location.origin, location.pathname, state.app, state.country, state.fromMirror, chosenLanguage())
          : deeplink;
      }
      addBtn.textContent = fmt(T.btn_add, { app: app.name });
      addBtn.target = inTelegram ? '_blank' : '';
      addBtn.rel = inTelegram ? 'noopener' : '';
    }
    if (profileNote) {
      profileNote.textContent = removed ? T.country_missing : chosenLanguage() ? T.smart_note : isProfile ? (T.profile_auto_note || '') : (T.profile_links_note || '');
    }
    if (addNote) {
      addNote.textContent = inTelegram ? (T.add_note_telegram || '') : fmt(T.add_note_browser, { app: app.name });
    }
    // The button names differ in every app. Only sing-box has its own steps here.
    const singBox = state.app === 'sing-box';
    if (importNote) importNote.hidden = !singBox || inTelegram;
    if (firstNote) firstNote.hidden = !singBox;
    if (startNote) startNote.textContent = (singBox ? T.singbox_start : T.step3_text) || '';
    if (onDemandText) onDemandText.textContent = (singBox ? T.singbox_ondemand : T.step3_ondemand_text) || '';
    if (handoffSteps) handoffSteps.hidden = !singBox;
    if (missingHint) missingHint.hidden = true;
    if (manualText) manualText.textContent = fmt(T.manual_text, { app: app.name });
    if (addressEl) addressEl.textContent = removed ? T.country_missing : pending ? T.smart_pending : url;
    if (rawWrap) rawWrap.hidden = !isProfile;
    if (rawAddressEl) rawAddressEl.textContent = rawList;

    if (handoffOpen) {
      if (pending || removed) handoffOpen.removeAttribute('href');
      else handoffOpen.href = deeplink;
      // The country picker is hidden on this screen. Show the choice before import.
      handoffOpen.textContent = fmt(T.handoff_open, { app: app.name }) +
        (state.country === 'ALL' ? '' : ' · ' + countryLabel());
    }
    if (handoffInstall) {
      handoffInstall.href = store;
      handoffInstall.textContent = fmt(T.handoff_install, { app: app.name });
    }

    if (fullSection) fullSection.hidden = inHandoff;
    if (handoffSection) handoffSection.hidden = !inHandoff;
    if (inHandoff) {
      if (heading) heading.textContent = fmt(T.handoff_heading, { app: app.name });
      if (lead) lead.textContent = fmt(T.handoff_lead, { app: app.name });
      if (statusEl) statusEl.hidden = true;
    } else {
      if (heading) heading.textContent = T.heading || '';
      if (lead) lead.textContent = T.lead || '';
    }
  };

  let verification;
  const selectApp = nextApp => {
    state.app = validApp(nextApp);
    state.unavailable = false;
    if (!canChooseGroups()) {
      verification?.abort();
      verification = null;
      state.checking = false;
      state.smart = false;
    }
    render();
  };

  appButtons.forEach((btn, index) => {
    btn.addEventListener('click', () => {
      selectApp(btn.dataset.app);
    });
    btn.addEventListener('keydown', event => {
      const rtl = getComputedStyle(btn.parentElement).direction === 'rtl';
      const step = event.key === 'ArrowDown' ? 1
        : event.key === 'ArrowUp' ? -1
        : event.key === (rtl ? 'ArrowLeft' : 'ArrowRight') ? 1
        : event.key === (rtl ? 'ArrowRight' : 'ArrowLeft') ? -1
        : 0;
      if (!step) return;
      event.preventDefault();
      const target = appButtons[(index + step + appButtons.length) % appButtons.length];
      selectApp(target.dataset.app);
      target.focus();
    });
  });

  if (smartCheck) {
    smartCheck.addEventListener('change', async () => {
      verification?.abort();
      verification = null;
      state.smart = smartCheck.checked && canChooseGroups();
      state.checking = state.smart;
      state.unavailable = false;
      render();
      if (!state.smart) return;
      const base = state.base;
      const attempt = new AbortController();
      verification = attempt;
      const data = await fetchFresh(base, attempt).catch(() => null);
      if (verification !== attempt) return;
      if (!data && base === state.base && mirrorBox) mirrorBox.hidden = false;
      verification = null;
      state.checking = false;
      state.smartFormats = base === state.base ? data?.iphoneProfiles?.smart || [] : [];
      if (state.smart && !hasGroups()) {
        state.smart = false;
        state.unavailable = true;
      }
      if (data && base === state.base) {
        const stale = Date.now() - data.checkedAt.getTime() > STALE_HOURS * 36e5;
        const staleNote = $('check-stale');
        if (staleNote) staleNote.hidden = !stale;
        if (stale) {
          statusEl.hidden = loadBtn.hidden = false;
          statusEl.classList.remove('is-live', 'is-error');
          statusEl.classList.add('is-warn');
          statusEl.textContent = T.status_stale;
          loadBtn.textContent = T.update_list;
        } else if (statusEl.classList.contains('is-warn') && countrySelect.disabled) {
          statusEl.classList.remove('is-warn');
          statusEl.hidden = true;
          loadBtn.textContent = T.country_load;
        }
      }
      render();
    });
  }
  if (countrySelect) {
    countrySelect.addEventListener('change', () => {
      state.country = validCountry(countrySelect.value);
      if (state.country !== 'ALL') {
        verification?.abort();
        verification = null;
        state.checking = false;
      }
      render();
    });
  }

  // Open links externally inside Telegram; in Safari, hint if the app is not installed yet.
  let hintTimer;
  const cancelHint = () => {
    if (hintTimer) clearTimeout(hintTimer);
    if (missingHint) missingHint.hidden = true;
  };
  document.addEventListener('visibilitychange', cancelHint);
  window.addEventListener('pagehide', cancelHint);
  for (const link of [addBtn, installBtn]) {
    if (!link) continue;
    link.addEventListener('click', event => {
      if (link.getAttribute('aria-disabled') === 'true') {
        event.preventDefault();
        return;
      }
      if (inTelegram) {
        const sent = postTelegramEvent('web_app_open_link', { url: link.href }, window);
        if (sent) event.preventDefault();
        return;
      }
      if (link === addBtn && missingHint) {
        const appName = APPS[state.app].name;
        cancelHint();
        hintTimer = setTimeout(() => {
          if (document.visibilityState !== 'visible') return;
          missingHint.textContent = fmt(T.app_missing_hint, { app: appName });
          missingHint.hidden = false;
        }, 1800);
      }
    });
  }

  if (copyBtn && addressEl && copyStatus) {
    copyBtn.addEventListener('click', async () => {
      if (copyBtn.disabled) return;
      const value = currentTargetUrl();
      try {
        await navigator.clipboard.writeText(value);
        copyStatus.textContent = T.copied_ok || 'Copied.';
      } catch {
        const sel = window.getSelection && window.getSelection();
        if (sel) sel.selectAllChildren(addressEl);
        copyStatus.textContent = T.copied_select || '';
      }
    });
  }

  if (copyRawBtn && rawAddressEl && copyStatus) {
    copyRawBtn.addEventListener('click', async () => {
      const value = currentListUrl();
      try {
        await navigator.clipboard.writeText(value);
        copyStatus.textContent = T.copied_ok || 'Copied.';
      } catch {
        const sel = window.getSelection && window.getSelection();
        if (sel) sel.selectAllChildren(rawAddressEl);
        copyStatus.textContent = T.copied_select || '';
      }
    });
  }

  const fetchFresh = async (base, controller = new AbortController()) => {
    const stop = () => controller.abort();
    const timer = setTimeout(stop, FETCH_TIMEOUT_MS);
    window.addEventListener('pagehide', stop);
    try {
      const response = await fetch(`${base}fresh.json`, {
        signal: controller.signal,
        cache: 'no-store',
        credentials: 'omit',
        referrerPolicy: 'no-referrer',
        redirect: 'error',
      });
      if (response.status !== 200) throw new Error(String(response.status));
      const text = await readBoundedText(response, MAX_FRESH_BYTES);
      const parsed = parseFreshJson(text);
      if (!parsed) throw new Error('bad_json');
      return parsed;
    } finally {
      clearTimeout(timer);
      window.removeEventListener('pagehide', stop);
      controller.abort();
    }
  };

  const countryLabel = () => {
    let name = state.country === 'ALL' ? T.country_default : state.country;
    if (state.country !== 'ALL') {
      try { name = new Intl.DisplayNames([lang], { type: 'region' }).of(state.country); } catch { /* code fallback */ }
    }
    return name;
  };
  const selectedCountry = () => new Option(countryLabel(), state.country);
  let primaryList;
  const showList = data => {
    const rows = pickCountries(data.countries, lang);
    state.profiles = data.iphoneProfiles;
    if (data.iphoneProfiles) {
      state.hasProfiles = data.iphoneProfiles.singBox > 0 || data.iphoneProfiles.clash > 0;
      state.smartFormats = data.iphoneProfiles.smart || [];
    } else {
      state.hasProfiles = false;
      state.smartFormats = [];
    }

    if (countrySelect) {
      const options = [new Option(fmt(T.country_all, { n: fmtNum(data.published) }), 'ALL')];
      for (const row of rows) {
        options.push(new Option(fmt(T.country_option, { name: row.name, n: fmtNum(row.count) }), row.code));
      }
      if (state.country !== 'ALL' && !rows.some(row => row.code === state.country)) {
        options.push(selectedCountry());
      }
      countrySelect.replaceChildren(...options);
      countrySelect.value = state.country;
      countrySelect.disabled = false;
      countrySelect.hidden = false;
      if (countryLabelEl) countryLabelEl.hidden = false;
    }

    const ageHours = (Date.now() - data.checkedAt.getTime()) / 36e5;
    let when;
    try {
      when = new Intl.DateTimeFormat(lang, { dateStyle: 'long', timeStyle: 'short' }).format(data.checkedAt);
    } catch {
      when = data.checkedAt.toISOString().slice(0, 16).replace('T', ' ') + ' UTC';
    }
    const parts = [fmt(T.status_ready, {
      servers: fmtNum(data.published),
      countries: fmtNum(Object.keys(data.countries).length),
      when,
    })];
    if (state.fromMirror) parts.push(T.status_mirror || '');
    const stale = ageHours > STALE_HOURS;
    if (stale) parts.push(T.status_stale || '');
    $('check-stale').hidden = !stale;

    if (statusEl) {
      statusEl.hidden = false;
      statusEl.classList.remove('is-error');
      statusEl.textContent = parts.filter(Boolean).join(' ');
      statusEl.classList.toggle('is-warn', stale);
      statusEl.classList.toggle('is-live', !stale);
    }
    loadBtn.hidden = !stale;
    loadBtn.disabled = false;
    loadBtn.textContent = T.update_list;
    render();
  };

  let loading;
  const loadList = async () => {
    const attempt = new AbortController();
    loading?.abort();
    loading = attempt;
    loadBtn.disabled = true;
    if (statusEl) {
      statusEl.hidden = false;
      statusEl.textContent = T.status_loading || '';
      statusEl.classList.remove('is-live', 'is-warn', 'is-error');
    }
    try {
      const data = await fetchFresh(state.base, attempt);
      if (loading !== attempt) return;
      if (!state.fromMirror) primaryList = data;
      showList(data);
      return;
    } catch {
      if (loading !== attempt) return;
      if (mirrorBox) mirrorBox.hidden = false;
    }

    if (statusEl) {
      loadBtn.textContent = T.country_load;
      statusEl.textContent = T.status_error || '';
      statusEl.classList.add('is-error');
    }
    loadBtn.disabled = false;
  };

  if (mirror && mirrorBox) {
    mirrorBox.hidden = query.get('from') !== 'mirror';
    if (state.step === 'open') {
      if (mirrorHint) {
        mirrorHint.hidden = mirrorBox.hidden;
        handoffOpen.before?.(mirrorHint, mirrorBox);
      } else {
        handoffOpen.before?.(mirrorBox);
      }
    }
    mirror.checked = false;
    mirror.addEventListener('change', () => {
      if (mirrorHint && state.step === 'open') mirrorHint.hidden = mirrorBox.hidden || mirror.checked;
      loading?.abort();
      verification?.abort();
      loading = verification = null;
      state.fromMirror = mirror.checked;
      state.base = state.fromMirror ? MIRROR_BASE : LIST_BASE;
      state.checking = state.unavailable = false;
      // Changing sources must not erase a known removal or carry over mirror counts.
      if (!state.fromMirror && primaryList) return showList(primaryList);
      state.profiles = null;
      state.hasProfiles = true;
      state.smartFormats = [];
      // Nobody has looked at the other source yet, so it must not be called incomplete.
      if (state.step === 'full') state.smart = false;
      statusEl.hidden = true;
      statusEl.classList.remove('is-live', 'is-warn', 'is-error');
      $('check-stale').hidden = true;
      countrySelect.replaceChildren(selectedCountry());
      countrySelect.value = state.country;
      countrySelect.disabled = true;
      const hideCountry = state.country === 'ALL';
      countrySelect.hidden = hideCountry;
      if (countryLabelEl) countryLabelEl.hidden = hideCountry;
      loadBtn.disabled = loadBtn.hidden = false;
      loadBtn.textContent = T.country_load;
      render();
    });
  }
  render();
  if (state.step === 'full' && loadBtn) {
    if (countrySelect && state.country !== 'ALL') {
      countrySelect.replaceChildren(selectedCountry());
      countrySelect.value = state.country;
      countrySelect.hidden = false;
      if (countryLabelEl) countryLabelEl.hidden = false;
    }
    loadBtn.hidden = false;
    loadBtn.addEventListener('click', loadList);
  }
})();

