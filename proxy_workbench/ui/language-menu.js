'use strict';

function flattenLangPack(raw, format) {
  const dict = Object.create(null);
  if (format === 'joined') {        // The two columns, each as one string.
    if (!Array.isArray(raw) || raw.length !== 2 || !raw.every(part => typeof part === 'string')) return null;
    return flattenLangPack(raw.map(part => part.split('\x7f')), 'columns');
  }
  if (format === 'columns') {
    if (!Array.isArray(raw) || raw.length !== 2 || !raw.every(Array.isArray)) return null;
    const [groups, texts] = raw;
    if (texts.length > 65536) return null;
    let at = 0;
    for (const group of groups) {
      if (typeof group !== 'string' || group.length > 65536 || !group.includes(' ')) return null;
      const [prefix, ...leaves] = group.split(' ');
      for (const leaf of leaves) {
        if (!leaf || prefix.length + leaf.length > 256) return null;
        const key = prefix ? prefix + '.' + leaf : leaf;
        if (key in dict || typeof texts[at] !== 'string') return null;
        dict[key] = texts[at++];
      }
    }
    return at === texts.length ? dict : null;
  }
  if (!raw || typeof raw !== 'object' || Array.isArray(raw)) return null;
  if (format === 'flat') {
    for (const [key, value] of Object.entries(raw)) {
      if (typeof value === 'string') dict[key] = value;
    }
    return dict;
  }
  if (format === 'grouped') {
    for (const [prefix, group] of Object.entries(raw)) {
      if (!group || typeof group !== 'object' || Array.isArray(group)) return null;
      for (const [leaf, value] of Object.entries(group)) {
        if (typeof value === 'string') dict[prefix ? prefix + '.' + leaf : leaf] = value;
      }
    }
    return dict;
  }
  return null;
}

function inflateLangData(data, asJson) {
  const binary = atob(data);
  const bytes = new Uint8Array(binary.length);
  for (let i = 0; i < binary.length; i++) bytes[i] = binary.charCodeAt(i);
  const reply = new Response(new Blob([bytes]).stream().pipeThrough(new DecompressionStream('deflate-raw')));
  return asJson ? reply.json() : reply.text();
}

// These packs carry their own keys. All others are compressed and share one column of keys, ui/i18n/keys.js,
// which loads once, with the first of them. A wrong name here costs one request, nothing else.
const PLAIN_LANG_PACKS = ['uk', 'de', 'es', 'fr', 'pt', 'it', 'pl', 'tr', 'zh', 'ja'];
const sharedLangKeys = Object.create(null);
let sharedLangKeysScript = null;

// With an id it asks past the cache for the keys of exactly that version.
function loadSharedLangKeys(id) {
  if (!id && sharedLangKeysScript) return sharedLangKeysScript;
  const loading = new Promise(resolve => {
    const el = document.createElement('script');
    el.src = '/i18n/keys.js' + (id ? '?' + id : '');
    el.dataset.langKeys = id || 'shared';
    el.addEventListener('load', () => resolve(), {once: true});
    el.addEventListener('error', () => { el.remove(); if (!id) sharedLangKeysScript = null; resolve(); }, {once: true});
    document.head.appendChild(el);
  });
  if (!id) sharedLangKeysScript = loading;
  return loading;
}

async function langKeyList(id) {
  if (!/^[0-9a-f]{16}$/.test(id)) return null;
  if (sharedLangKeys[id]) return sharedLangKeys[id];
  const registered = () => window.__PW_LANG_KEYS && window.__PW_LANG_KEYS[id];
  if (!registered() && typeof document !== 'undefined' && typeof document.createElement === 'function') {
    await loadSharedLangKeys();
    // The page stayed open during an update, or a cache kept the older file: ask once more, for these keys.
    if (!registered()) await loadSharedLangKeys(id);
  }
  const packed = registered();
  if (!packed || packed.v !== 1 || packed.enc !== 'deflate-raw+base64' || packed.id !== id || typeof packed.data !== 'string') {
    return null;
  }
  const keys = [];
  const seen = new Set();
  for (const group of (await inflateLangData(packed.data, false)).split('\x7f')) {
    if (group.length > 65536 || !group.includes(' ')) return null;
    const [prefix, ...leaves] = group.split(' ');
    for (const leaf of leaves) {
      const key = prefix ? prefix + '.' + leaf : leaf;
      if (!leaf || prefix.length + leaf.length > 256 || seen.has(key)) return null;
      seen.add(key);
      keys.push(key);
    }
  }
  if (keys.length > 65536) return null;
  sharedLangKeys[id] = keys;
  delete window.__PW_LANG_KEYS[id];
  return keys;
}

// Translations in the order of the shared keys, '' for a missing one, then the pack's own keys and texts.
function unshareLangPack(raw, keys) {
  if (!Array.isArray(keys) || !Array.isArray(raw) || raw.length !== 3 || !raw.every(part => typeof part === 'string')) return null;
  const texts = raw[0].split('\x7f');
  if (texts.length !== keys.length) return null;
  const dict = raw[1] ? flattenLangPack([raw[1], raw[2]], 'joined') : (raw[2] ? null : Object.create(null));
  if (!dict) return null;
  for (let i = 0; i < keys.length; i++) {
    if (!texts[i]) continue;
    if (keys[i] in dict) return null;
    dict[keys[i]] = texts[i];
  }
  return dict;
}

async function decodeLangPack(code) {
  const packed = window.__PW_LANGS_PACKED && window.__PW_LANGS_PACKED[code];
  if (!packed || packed.v !== 1 || packed.enc !== 'deflate-raw+base64' || typeof packed.data !== 'string') {
    return false;
  }
  if (typeof DecompressionStream !== 'function' || typeof atob !== 'function' || typeof Blob !== 'function' || typeof Response !== 'function') {
    return false;
  }
  try {
    const shared = packed.format === 'shared';
    const [raw, keys] = await Promise.all([inflateLangData(packed.data, true), shared ? langKeyList(packed.keys) : null]);
    const dict = shared ? unshareLangPack(raw, keys) : flattenLangPack(raw, packed.format || 'grouped');
    if (!dict) return false;
    (window.__PW_LANGS = window.__PW_LANGS || {})[code] = dict;
    delete window.__PW_LANGS_PACKED[code];
    return true;
  } catch {
    return false;
  }
}

function ensureLangPack(code) {
  return new Promise(resolve => {
    if (langDict(code)) { resolve(true); return; }
    if (window.__PW_LANGS_PACKED && window.__PW_LANGS_PACKED[code]) {
      decodeLangPack(code).then(ok => resolve(ok && Boolean(langDict(code))));
      return;
    }
    let el = document.querySelector('script[data-lang="' + code + '"]');
    if (!el) {
      // A compressed pack needs the shared keys too: ask for both at once instead of one after the other.
      if (!PLAIN_LANG_PACKS.includes(code)) loadSharedLangKeys();
      el = document.createElement('script');
      el.src = '/i18n/' + encodeURIComponent(code) + '.js';
      el.dataset.lang = code;
      document.head.appendChild(el);
    }
    el.addEventListener('load', () => {
      if (langDict(code)) { resolve(true); return; }
      if (window.__PW_LANGS_PACKED && window.__PW_LANGS_PACKED[code]) {
        decodeLangPack(code).then(ok => resolve(ok && Boolean(langDict(code))));
        return;
      }
      resolve(false);
    }, {once: true});
    el.addEventListener('error', () => resolve(false), {once: true});
  });
}

async function setLang(code) {
  if (!LANGS.some(l => l.code === code) || code === lang) { closeLangMenu(); return; }
  const ok = await ensureLangPack(code);
  closeLangMenu();
  if (!ok) { toast(t('error.langPack'), true); return; }
  lang = code;
  try { localStorage.setItem(LANG_KEY, lang); } catch {}
  repaintLanguage();
}

function buildLangMenu() {
  const menu = $('lang-menu');
  if (!menu) return;
  menu.innerHTML = '';
  for (const item of LANGS) {
    const btn = document.createElement('button');
    btn.type = 'button';
    btn.className = 'lang-menu-item' + (item.code === lang ? ' active' : '');
    btn.setAttribute('role', 'menuitemradio');
    btn.setAttribute('aria-checked', String(item.code === lang));
    btn.tabIndex = item.code === lang ? 0 : -1;
    btn.dataset.code = item.code;
    const name = document.createElement('span');
    name.className = 'lang-menu-name';
    name.lang = item.code;
    name.dir = item.dir || 'ltr';
    name.textContent = item.name;
    const code = document.createElement('span');
    code.className = 'lang-menu-code';
    code.dir = 'ltr';
    code.textContent = item.code.toUpperCase();
    btn.append(name, code);
    btn.onclick = () => setLang(item.code);
    menu.appendChild(btn);
  }
}

let languageOpener;
function openLangMenu(anchor) {
  const menu = $('lang-menu');
  if (!menu) return;
  languageOpener = anchor;
  anchor.setAttribute('aria-expanded', 'true');
  buildLangMenu();
  menu.classList.remove('hidden');
  const rect = anchor.getBoundingClientRect();
  const width = menu.offsetWidth || 220;
  const idealLeft = document.documentElement.dir === 'rtl' ? rect.right - width : rect.left;
  menu.style.left = Math.max(8, Math.min(idealLeft, window.innerWidth - width - 8)) + 'px';
  const height = menu.offsetHeight || 380;
  if (rect.bottom + height + 8 < window.innerHeight) menu.style.top = (rect.bottom + 6) + 'px';
  else menu.style.top = Math.max(8, rect.top - height - 6) + 'px';
  const first = menu.querySelector('.lang-menu-item.active') || menu.querySelector('.lang-menu-item');
  if (first) first.focus();
}

function closeLangMenu() {
  const menu = $('lang-menu');
  if (!menu || menu.classList.contains('hidden')) return;
  const restore = menu.contains(document.activeElement);
  menu.classList.add('hidden');
  languageOpener?.setAttribute('aria-expanded', 'false');
  if (restore) languageOpener?.focus();
  languageOpener = null;
}

function handleLanguageMenuKey(event) {
  if (event.key === 'Escape' || event.key === 'Tab') {
    if (event.key === 'Escape') event.preventDefault();
    closeLangMenu();
    return;
  }
  if (!['ArrowDown', 'ArrowUp', 'Home', 'End'].includes(event.key)) return;
  const items = [...event.currentTarget.querySelectorAll('.lang-menu-item')];
  const current = items.indexOf(document.activeElement);
  if (current < 0) return;
  event.preventDefault();
  const next = event.key === 'Home' ? 0 : event.key === 'End' ? items.length - 1
    : (current + (event.key === 'ArrowDown' ? 1 : -1) + items.length) % items.length;
  items[current].tabIndex = -1;
  items[next].tabIndex = 0;
  items[next].focus();
}
