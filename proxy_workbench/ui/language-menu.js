'use strict';

function ensureLangPack(code) {
  return new Promise(resolve => {
    if (langDict(code)) { resolve(true); return; }
    let el = document.querySelector('script[data-lang="' + code + '"]');
    if (!el) {
      el = document.createElement('script');
      el.src = '/i18n/' + encodeURIComponent(code) + '.js';
      el.dataset.lang = code;
      document.head.appendChild(el);
    }
    el.addEventListener('load', () => resolve(Boolean(langDict(code))), {once: true});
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
    name.textContent = item.name;
    const code = document.createElement('span');
    code.className = 'lang-menu-code';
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
  const width = 200;
  menu.style.left = Math.max(8, Math.min(rect.left, window.innerWidth - width - 8)) + 'px';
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
