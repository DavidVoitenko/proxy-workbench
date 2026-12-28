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

async function decodeLangPack(code) {
  const packed = window.__PW_LANGS_PACKED && window.__PW_LANGS_PACKED[code];
  if (!packed || packed.v !== 1 || packed.enc !== 'deflate-raw+base64' || typeof packed.data !== 'string') {
    return false;
  }
  if (typeof DecompressionStream !== 'function' || typeof atob !== 'function' || typeof Blob !== 'function' || typeof Response !== 'function') {
    return false;
  }
  try {
    const binary = atob(packed.data);
    const bytes = new Uint8Array(binary.length);
    for (let i = 0; i < binary.length; i++) bytes[i] = binary.charCodeAt(i);
    const stream = new Blob([bytes]).stream().pipeThrough(new DecompressionStream('deflate-raw'));
    const raw = await new Response(stream).json();
    const dict = flattenLangPack(raw, packed.format || 'grouped');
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
