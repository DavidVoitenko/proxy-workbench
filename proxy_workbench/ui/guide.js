'use strict';
// Standalone offline guide reader. Builds every DOM node with textContent only.
// No session, no user data, no external requests.
(() => {
  const SITE = 'https://proxyworkbench.com';
  const LANG_KEY = 'proxy-workbench-lang';
  const THEME_KEY = 'proxy-workbench-theme';
  const RTL = new Set(['ar', 'fa', 'ur']);
  const ALIASES = Object.freeze({in: 'id', prs: 'fa', pes: 'fa', azb: 'az'});
  const LANGS = [
    ['en', 'English'], ['ru', 'Русский'], ['uk', 'Українська'], ['de', 'Deutsch'],
    ['es', 'Español'], ['fr', 'Français'], ['pt', 'Português'], ['it', 'Italiano'],
    ['pl', 'Polski'], ['tr', 'Türkçe'], ['zh', '中文'], ['ja', '日本語'],
    ['fa', 'فارسی'], ['ar', 'العربية'], ['hi', 'हिन्दी'], ['id', 'Bahasa Indonesia'],
    ['vi', 'Tiếng Việt'], ['ko', '한국어'], ['ur', 'اردو'], ['bn', 'বাংলা'],
    ['uz', 'Oʻzbekcha'], ['kk', 'Қазақша'], ['az', 'Azərbaycanca'], ['my', 'မြန်မာ'],
  ];
  const LANG_CODES = new Set(LANGS.map(entry => entry[0]));
  const NAME_RE = /^(?:program\/)?[a-z0-9-]{1,80}$/;
  const INTERNAL_HREF_RE = /^\/guide\/(?:(?:program\/)?[a-z0-9-]{1,80})?(?:\?lang=[a-z]{2})?(?:#[^"'<>\s\\]*)?$/;
  const UNSAFE_HREF_RE = /[\x00-\x1f\x7f\s"'<>\\]/;

  const WORDS = {
    en: {
      title: 'Offline guides',
      subtitle: 'These guides are built into Proxy Workbench and work without internet.',
      back: 'Back to app',
      all: 'All guides',
      search: 'Search titles and headings',
      print: 'Print',
      skip: 'Skip to content',
      empty: 'Nothing found. Try a shorter word.',
      pictures: 'Pictures are on the website.',
      openSite: 'Open on the website',
      fallback: 'This guide is not yet in your language. Showing English.',
      loadError: 'Could not load the guides. Try reloading the page.',
      missing: 'This guide is not included inside the program.',
      extTitle: 'Opens on the website',
      count: 'guides',
    },
    ru: {
      title: 'Инструкции без интернета',
      subtitle: 'Эти инструкции встроены в Proxy Workbench и работают без интернета.',
      back: 'В программу',
      all: 'Все инструкции',
      search: 'Поиск по названиям и заголовкам',
      print: 'Печать',
      skip: 'К содержанию',
      empty: 'Ничего не найдено. Попробуйте слово короче.',
      pictures: 'Картинки есть на сайте.',
      openSite: 'Открыть на сайте',
      fallback: 'Этой инструкции пока нет на вашем языке. Показан английский вариант.',
      loadError: 'Не удалось загрузить инструкции. Попробуйте обновить страницу.',
      missing: 'Этой инструкции нет внутри программы.',
      extTitle: 'Откроется на сайте',
      count: 'инструкций',
    },
    uk: {
      title: 'Інструкції без інтернету',
      subtitle: 'Ці інструкції вбудовано в Proxy Workbench, і вони працюють без інтернету.',
      back: 'До програми',
      all: 'Усі інструкції',
      search: 'Пошук за назвами та заголовками',
      print: 'Друк',
      skip: 'До змісту',
      empty: 'Нічого не знайдено.',
      pictures: 'Зображення є на сайті.',
      openSite: 'Відкрити на сайті',
      fallback: 'Цієї інструкції ще немає вашою мовою. Показано англійську версію.',
      loadError: 'Не вдалося завантажити інструкції.',
      missing: 'Цієї інструкції немає всередині програми.',
      extTitle: 'Відкриється на сайті',
      count: 'інструкцій',
    },
    de: {
      title: 'Anleitungen ohne Internet',
      subtitle: 'Diese Anleitungen sind in Proxy Workbench enthalten und funktionieren offline.',
      back: 'Zur App',
      all: 'Alle Anleitungen',
      search: 'Titel und Überschriften suchen',
      print: 'Drucken',
      skip: 'Zum Inhalt',
      empty: 'Nichts gefunden.',
      pictures: 'Bilder gibt es auf der Website.',
      openSite: 'Auf der Website öffnen',
      fallback: 'Diese Anleitung gibt es noch nicht in Ihrer Sprache. Englisch wird angezeigt.',
      loadError: 'Anleitungen konnten nicht geladen werden.',
      missing: 'Diese Anleitung ist nicht in der App enthalten.',
      extTitle: 'Öffnet auf der Website',
      count: 'Anleitungen',
    },
    ar: {
      title: 'أدلة دون إنترنت',
      subtitle: 'هذه الأدلة مدمجة داخل Proxy Workbench وتعمل دون إنترنت.',
      back: 'العودة إلى التطبيق',
      all: 'جميع الأدلة',
      search: 'البحث في العناوين',
      print: 'طباعة',
      skip: 'الانتقال إلى المحتوى',
      empty: 'لم يُعثر على شيء.',
      pictures: 'الصور موجودة على الموقع.',
      openSite: 'فتح على الموقع',
      fallback: 'هذا الدليل غير متوفر بلغتك بعد. يُعرض باللغة الإنجليزية.',
      loadError: 'تعذر تحميل الأدلة.',
      missing: 'هذا الدليل غير مضمّن داخل البرنامج.',
      extTitle: 'يُفتح على الموقع',
      count: 'أدلة',
    },
    fa: {
      title: 'راهنماهای آفلاین',
      subtitle: 'این راهنماها داخل Proxy Workbench هستند و بدون اینترنت کار می‌کنند.',
      back: 'بازگشت به برنامه',
      all: 'همه راهنماها',
      search: 'جستجو در عنوان‌ها',
      print: 'چاپ',
      skip: 'رفتن به محتوا',
      empty: 'چیزی پیدا نشد.',
      pictures: 'تصویرها در وب‌سایت هستند.',
      openSite: 'باز کردن در وب‌سایت',
      fallback: 'این راهنما هنوز به زبان شما نیست. نسخه انگلیسی نمایش داده می‌شود.',
      loadError: 'بارگذاری راهنماها ممکن نشد.',
      missing: 'این راهنما داخل برنامه نیست.',
      extTitle: 'در وب‌سایت باز می‌شود',
      count: 'راهنما',
    },
    ur: {
      title: 'انٹرنیٹ کے بغیر رہنما',
      subtitle: 'یہ رہنما Proxy Workbench کے اندر موجود ہیں اور انٹرنیٹ کے بغیر چلتے ہیں۔',
      back: 'ایپ پر واپس جائیں',
      all: 'تمام رہنما',
      search: 'عنوانات تلاش کریں',
      print: 'پرنٹ',
      skip: 'مواد پر جائیں',
      empty: 'کچھ نہیں ملا۔',
      pictures: 'تصاویر ویب سائٹ پر ہیں۔',
      openSite: 'ویب سائٹ پر کھولیں',
      fallback: 'یہ رہنما ابھی آپ کی زبان میں نہیں ہے۔ انگریزی دکھائی جا رہی ہے۔',
      loadError: 'رہنما لوڈ نہیں ہو سکے۔',
      missing: 'یہ رہنما پروگرام کے اندر موجود نہیں ہے۔',
      extTitle: 'ویب سائٹ پر کھلتا ہے',
      count: 'رہنما',
    },
  };

  function resolveLang(raw) {
    if (!raw) return '';
    const primary = String(raw).trim().toLowerCase().split(/[-_]/)[0];
    if (!primary) return '';
    const code = Object.prototype.hasOwnProperty.call(ALIASES, primary) ? ALIASES[primary] : primary;
    return LANG_CODES.has(code) ? code : '';
  }

  function detectLang() {
    const params = new URLSearchParams(location.search);
    const fromQuery = resolveLang(params.get('lang'));
    if (fromQuery) return fromQuery;
    try {
      const saved = resolveLang(localStorage.getItem(LANG_KEY));
      if (saved) return saved;
    } catch { /* storage blocked */ }
    for (const pref of navigator.languages || [navigator.language || 'en']) {
      const code = resolveLang(pref);
      if (code) return code;
    }
    return 'en';
  }

  function currentName() {
    const path = location.pathname;
    if (path === '/guide' || path === '/guide/') return '';
    if (!path.startsWith('/guide/')) return '';
    const raw = path.slice('/guide/'.length);
    return NAME_RE.test(raw) ? raw : '';
  }

  function siteCode(code) {
    return code === 'zh' ? 'zh-CN' : code;
  }

  function siteUrlFor(name, code, anchor) {
    const suffix = code === 'en' ? '' : '.' + siteCode(code);
    let path;
    if (!name) {
      path = '/guides' + suffix + '.html';
    } else if (name.startsWith('program/')) {
      path = '/' + name.slice('program/'.length) + suffix + '.html';
    } else {
      path = '/start/' + name + suffix + '.html';
    }
    const hash = anchor ? '#' + encodeURIComponent(anchor) : '';
    return SITE + path + hash;
  }

  function internalHref(name, code, anchor) {
    const base = '/guide/' + (name || '');
    const query = '?lang=' + encodeURIComponent(code);
    const hash = anchor ? '#' + encodeURIComponent(anchor) : '';
    return base + query + hash;
  }

  function safeHref(raw) {
    if (typeof raw !== 'string' || !raw || UNSAFE_HREF_RE.test(raw)) return '';
    if (raw.startsWith('#')) return raw;
    if (INTERNAL_HREF_RE.test(raw)) return raw;
    if (raw.startsWith('https://') || raw.startsWith('http://') || raw.startsWith('hiddify://') || raw.startsWith('sing-box://')) return raw;
    return '';
  }

  function el(tag, className, text) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined && text !== null) node.textContent = text;
    return node;
  }

  function wordsFor(code) {
    return WORDS[code] || WORDS.en;
  }

  function applyTheme() {
    try {
      const saved = localStorage.getItem(THEME_KEY);
      if (saved === 'light' || saved === 'dark') {
        document.documentElement.dataset.theme = saved;
        return;
      }
    } catch { /* ignore */ }
    delete document.documentElement.dataset.theme;
  }

  function applyDir(code) {
    document.documentElement.lang = code;
    document.documentElement.dir = RTL.has(code) ? 'rtl' : 'ltr';
  }

  const cache = new Map();
  let lang = detectLang();
  let guideName = currentName();
  let searchQuery = '';
  let renderSeq = 0;

  async function fetchPack(code) {
    if (cache.has(code)) return cache.get(code);
    const response = await fetch('/guide-data/' + encodeURIComponent(code), {
      credentials: 'omit',
      cache: 'no-cache',
    });
    if (!response.ok) throw new Error('pack_unavailable');
    const data = await response.json();
    if (!data || typeof data !== 'object' || Array.isArray(data)) throw new Error('pack_invalid');
    cache.set(code, data);
    return data;
  }

  function makeLink(node, targetHref, isExternal, labelWords) {
    const safe = safeHref(targetHref);
    if (!safe) {
      const plain = el('span');
      if (Array.isArray(node.in)) appendInlines(plain, node.in, labelWords);
      return plain;
    }
    const a = el('a', isExternal ? 'g-ext' : '');
    a.setAttribute('href', safe);
    if (isExternal) {
      a.target = '_blank';
      a.rel = 'noopener noreferrer';
      a.title = labelWords.extTitle;
    } else if (safe.startsWith('/guide/')) {
      a.addEventListener('click', event => {
        if (event.defaultPrevented || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey || event.button !== 0) {
          return;
        }
        event.preventDefault();
        navigate(safe);
      });
    }
    if (Array.isArray(node.in)) appendInlines(a, node.in, labelWords);
    if (isExternal) {
      a.append(' ', el('span', 'g-ext-mark', '↗'));
    }
    return a;
  }

  function appendInlines(parent, nodes, labelWords, activePack) {
    if (!Array.isArray(nodes)) return;
    for (const node of nodes) {
      if (!node || typeof node !== 'object') continue;
      const t = node.t;
      if (t === 'text') {
        parent.append(document.createTextNode(typeof node.v === 'string' ? node.v : ''));
      } else if (t === 'code') {
        parent.append(el('code', '', typeof node.v === 'string' ? node.v : ''));
      } else if (t === 'b') {
        const strong = el('strong');
        appendInlines(strong, node.in, labelWords, activePack);
        parent.append(strong);
      } else if (t === 'br') {
        parent.append(el('br'));
      } else if (t === 'anchor') {
        if (typeof node.id === 'string' && node.id && !UNSAFE_HREF_RE.test(node.id)) {
          const mark = el('span', 'g-anchor');
          mark.id = node.id;
          parent.append(mark);
        }
      } else if (t === 'link') {
        if (typeof node.guide === 'string' && NAME_RE.test(node.guide)) {
          const targetLang = resolveLang(node.lang) || lang;
          const anchor = typeof node.anchor === 'string' ? node.anchor : '';
          parent.append(makeLink(node, internalHref(node.guide, targetLang, anchor), false, labelWords));
        } else if (typeof node.href === 'string') {
          const isExt = Boolean(node.ext) || !node.href.startsWith('#');
          parent.append(makeLink(node, node.href, isExt, labelWords));
        } else {
          const plain = el('span');
          appendInlines(plain, node.in, labelWords, activePack);
          parent.append(plain);
        }
      }
    }
  }

  function renderBlocks(container, blocks, labelWords, docName, docLang) {
    if (!Array.isArray(blocks)) return;
    for (const blk of blocks) {
      if (!blk || typeof blk !== 'object') continue;
      const t = blk.t;
      if (t === 'h') {
        const level = Number.isInteger(blk.l) && blk.l >= 1 && blk.l <= 6 ? blk.l : 2;
        const h = el('h' + level);
        if (typeof blk.id === 'string' && blk.id && !UNSAFE_HREF_RE.test(blk.id)) h.id = blk.id;
        appendInlines(h, blk.in, labelWords);
        container.append(h);
      } else if (t === 'anchor') {
        if (typeof blk.id === 'string' && blk.id && !UNSAFE_HREF_RE.test(blk.id)) {
          const mark = el('span', 'g-anchor');
          mark.id = blk.id;
          container.append(mark);
        }
      } else if (t === 'p') {
        const p = el('p');
        appendInlines(p, blk.in, labelWords);
        container.append(p);
      } else if (t === 'list') {
        const listEl = el(blk.ordered ? 'ol' : 'ul');
        if (blk.ordered && Number.isInteger(blk.start) && blk.start > 1) listEl.start = blk.start;
        for (const item of Array.isArray(blk.items) ? blk.items : []) {
          if (!item || typeof item !== 'object') continue;
          const li = el('li');
          appendInlines(li, item.in, labelWords);
          if (Array.isArray(item.blocks) && item.blocks.length) {
            renderBlocks(li, item.blocks, labelWords, docName, docLang);
          }
          listEl.append(li);
        }
        container.append(listEl);
      } else if (t === 'table') {
        const wrap = el('div', 'g-table-wrap');
        const table = el('table');
        const thead = el('thead');
        const headRow = el('tr');
        for (const cell of Array.isArray(blk.head) ? blk.head : []) {
          const th = el('th');
          th.scope = 'col';
          appendInlines(th, cell, labelWords);
          headRow.append(th);
        }
        thead.append(headRow);
        table.append(thead);
        const tbody = el('tbody');
        for (const row of Array.isArray(blk.rows) ? blk.rows : []) {
          const tr = el('tr');
          for (const cell of Array.isArray(row) ? row : []) {
            const td = el('td');
            appendInlines(td, cell, labelWords);
            tr.append(td);
          }
          tbody.append(tr);
        }
        table.append(tbody);
        wrap.append(table);
        container.append(wrap);
      } else if (t === 'code') {
        const pre = el('pre');
        const code = el('code', '', typeof blk.text === 'string' ? blk.text : '');
        pre.append(code);
        container.append(pre);
      } else if (t === 'note') {
        const aside = el('aside', 'g-note');
        aside.setAttribute('role', 'note');
        renderBlocks(aside, blk.blocks, labelWords, docName, docLang);
        container.append(aside);
      } else if (t === 'details') {
        const det = el('details', 'g-details');
        const sum = el('summary');
        appendInlines(sum, blk.summary, labelWords);
        const body = el('div', 'g-details-body');
        renderBlocks(body, blk.blocks, labelWords, docName, docLang);
        det.append(sum, body);
        container.append(det);
      } else if (t === 'pictures') {
        const p = el('p', 'g-pictures');
        p.append(document.createTextNode(labelWords.pictures + ' '));
        const a = el('a', 'g-ext', labelWords.openSite);
        a.setAttribute('href', siteUrlFor(docName, docLang, ''));
        a.target = '_blank';
        a.rel = 'noopener noreferrer';
        a.append(' ', el('span', 'g-ext-mark', '↗'));
        p.append(a);
        container.append(p);
      }
    }
  }

  function inlinePlainText(nodes) {
    if (!Array.isArray(nodes)) return '';
    let out = '';
    for (const node of nodes) {
      if (!node || typeof node !== 'object') continue;
      if (node.t === 'text' || node.t === 'code') out += node.v || '';
      else if (node.t === 'b' || node.t === 'link') out += inlinePlainText(node.in);
      else if (node.t === 'br') out += ' ';
    }
    return out;
  }

  function collectHeadings(blocks, out = []) {
    if (!Array.isArray(blocks)) return out;
    for (const blk of blocks) {
      if (!blk || typeof blk !== 'object') continue;
      if (blk.t === 'h' && blk.l >= 2) {
        const text = inlinePlainText(blk.in).trim();
        if (text) out.push({text, id: typeof blk.id === 'string' ? blk.id : ''});
      }
      if (Array.isArray(blk.blocks)) collectHeadings(blk.blocks, out);
      if (Array.isArray(blk.items)) {
        for (const item of blk.items) {
          if (item && Array.isArray(item.blocks)) collectHeadings(item.blocks, out);
        }
      }
    }
    return out;
  }

  function renderHeader(labelWords) {
    const header = document.getElementById('guide-top');
    const skip = document.getElementById('guide-skip');
    if (skip) skip.textContent = labelWords.skip;
    if (!header) return;

    const inner = el('div', 'g-top-inner');
    const nav = el('nav', 'g-nav');
    const back = el('a', 'g-btn', labelWords.back);
    back.href = '/';
    const all = el('a', 'g-btn', labelWords.all);
    all.href = internalHref('', lang, '');
    all.addEventListener('click', event => {
      if (event.defaultPrevented || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey || event.button !== 0) {
        return;
      }
      event.preventDefault();
      navigate(internalHref('', lang, ''));
    });
    nav.append(back);
    if (guideName) nav.append(all);

    const actions = el('div', 'g-actions');
    const select = el('select', 'g-lang');
    select.id = 'guide-lang';
    select.setAttribute('aria-label', 'Language');
    for (const [code, label] of LANGS) {
      const opt = new Option(label, code, false, code === lang);
      select.append(opt);
    }
    select.addEventListener('change', () => {
      lang = resolveLang(select.value) || 'en';
      try { localStorage.setItem(LANG_KEY, lang); } catch { /* ignore */ }
      let hash = '';
      if (location.hash && location.hash.length > 1) {
        try { hash = decodeURIComponent(location.hash.slice(1)); } catch { hash = ''; }
      }
      navigate(internalHref(guideName, lang, hash));
    });

    const printBtn = el('button', 'g-btn', labelWords.print);
    printBtn.type = 'button';
    printBtn.id = 'guide-print';
    printBtn.addEventListener('click', () => window.print());

    actions.append(select, printBtn);
    inner.append(nav, actions);
    header.replaceChildren(inner);
  }

  function scrollToHash() {
    if (!location.hash || location.hash.length < 2) return;
    let id;
    try {
      id = decodeURIComponent(location.hash.slice(1));
    } catch {
      return;
    }
    const target = document.getElementById(id);
    if (!target) return;
    let parent = target.parentElement;
    while (parent) {
      if (parent.tagName === 'DETAILS') parent.open = true;
      parent = parent.parentElement;
    }
    target.scrollIntoView({block: 'start'});
  }

  function renderIndex(main, pack, labelWords) {
    document.title = labelWords.title + ' · Proxy Workbench';
    const wrap = el('section', 'g-index');
    wrap.append(el('h1', '', labelWords.title));
    wrap.append(el('p', 'g-lead', labelWords.subtitle));

    const searchWrap = el('div', 'g-search-wrap');
    const input = el('input', 'g-search');
    input.type = 'search';
    input.id = 'guide-search';
    input.placeholder = labelWords.search;
    input.setAttribute('aria-label', labelWords.search);
    input.autocomplete = 'off';
    input.value = searchQuery;
    searchWrap.append(input);
    wrap.append(searchWrap);

    const list = el('ul', 'g-list');
    list.id = 'guide-list';
    const entries = Object.keys(pack).sort((a, b) => {
      const ta = pack[a].title || a;
      const tb = pack[b].title || b;
      return ta.localeCompare(tb, lang);
    }).map(name => ({
      name,
      title: pack[name].title || name,
      headings: collectHeadings(pack[name].blocks),
    }));

    function normSearch(text) {
      return text.toLowerCase()
        .replace(/ё/g, 'е')
        .replace(/[\u064b-\u065f\u0670]/g, '')
        .replace(/[\u0622\u0623\u0625\u0671]/g, '\u0627')
        .replace(/\u0629/g, '\u0647')
        .replace(/[\u0649\u06cc]/g, '\u064a')
        .replace(/\u06a9/g, '\u0643');
    }

    function matchTerm(haystack, term) {
      if (haystack.includes(term)) return true;
      // Handle basic Russian word endings (e.g. "отель" matching "отеле", "отеля").
      if (term.length >= 4 && /^[\u0430-\u044f]+$/.test(term)) {
        const stem = term.replace(/(?:ь|я|е|и|ы|у|ю|а|о|ой|ей|ом|ем)$/, '');
        if (stem.length >= 3 && haystack.includes(stem)) return true;
      }
      return false;
    }

    function drawList() {
      const terms = normSearch(searchQuery).trim().split(/\s+/).filter(Boolean);
      const matches = [];
      for (const entry of entries) {
        if (!terms.length) {
          matches.push({entry, matchedHeadings: []});
          continue;
        }
        const titleLow = normSearch(entry.title);
        const headingHits = entry.headings.filter(h => {
          const low = normSearch(h.text);
          return terms.every(term => matchTerm(low, term));
        });
        const allText = normSearch(entry.title + ' ' + entry.name + ' ' + entry.headings.map(h => h.text).join(' '));
        if (terms.every(term => matchTerm(titleLow, term)) || headingHits.length || terms.every(term => matchTerm(allText, term))) {
          matches.push({entry, matchedHeadings: headingHits.slice(0, 4)});
        }
      }
      if (!matches.length) {
        list.replaceChildren(el('li', 'g-empty', labelWords.empty));
        return;
      }
      const frag = document.createDocumentFragment();
      for (const {entry, matchedHeadings} of matches) {
        const li = el('li', 'g-card');
        const link = el('a', 'g-card-link', entry.title);
        const href = internalHref(entry.name, lang, '');
        link.href = href;
        link.addEventListener('click', event => {
          if (event.defaultPrevented || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey || event.button !== 0) {
            return;
          }
          event.preventDefault();
          navigate(href);
        });
        li.append(link);
        if (matchedHeadings.length) {
          const sub = el('ul', 'g-subhits');
          for (const h of matchedHeadings) {
            const subLi = el('li');
            const subA = el('a', '', h.text);
            const subHref = internalHref(entry.name, lang, h.id);
            subA.href = subHref;
            subA.addEventListener('click', event => {
              if (event.defaultPrevented || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey || event.button !== 0) {
                return;
              }
              event.preventDefault();
              navigate(subHref);
            });
            subLi.append(subA);
            sub.append(subLi);
          }
          li.append(sub);
        }
        frag.append(li);
      }
      list.replaceChildren(frag);
    }

    input.addEventListener('input', () => {
      searchQuery = input.value;
      drawList();
    });
    drawList();
    wrap.append(list);
    main.replaceChildren(wrap);
    if (!location.hash) window.scrollTo(0, 0);
  }

  function renderArticle(main, doc, docName, docLang, isFallback, labelWords) {
    document.title = (doc.title || docName) + ' · Proxy Workbench';
    const article = el('article', 'g-article');
    if (isFallback) {
      article.append(el('p', 'g-fallback', labelWords.fallback));
    }
    const content = el('div', 'g-content');
    if (isFallback) {
      content.lang = docLang;
      content.dir = RTL.has(docLang) ? 'rtl' : 'ltr';
    }
    renderBlocks(content, doc.blocks, labelWords, docName, docLang);
    article.append(content);
    main.replaceChildren(article);
    if (location.hash) scrollToHash();
    else window.scrollTo(0, 0);
  }

  async function render() {
    const seq = ++renderSeq;
    applyTheme();
    applyDir(lang);
    const labelWords = wordsFor(lang);
    renderHeader(labelWords);
    const main = document.getElementById('guide-main');
    if (!main) return;

    let pack;
    try {
      pack = await fetchPack(lang);
    } catch {
      if (seq !== renderSeq) return;
      main.replaceChildren(el('p', 'g-note', labelWords.loadError));
      return;
    }
    if (seq !== renderSeq) return;

    if (!guideName) {
      renderIndex(main, pack, labelWords);
      return;
    }

    if (Object.prototype.hasOwnProperty.call(pack, guideName)) {
      renderArticle(main, pack[guideName], guideName, lang, false, labelWords);
      return;
    }

    // Missing in this language: fall back to English with one sentence.
    if (lang !== 'en') {
      try {
        const enPack = await fetchPack('en');
        if (seq !== renderSeq) return;
        if (Object.prototype.hasOwnProperty.call(enPack, guideName)) {
          renderArticle(main, enPack[guideName], guideName, 'en', true, labelWords);
          return;
        }
      } catch { /* fall through to missing message */ }
    }
    document.title = labelWords.title + ' · Proxy Workbench';
    main.replaceChildren(el('p', 'g-note', labelWords.missing));
  }

  function navigate(href) {
    history.pushState(null, '', href);
    lang = detectLang();
    guideName = currentName();
    render();
  }

  window.addEventListener('popstate', () => {
    lang = detectLang();
    guideName = currentName();
    render();
  });
  window.addEventListener('hashchange', scrollToHash);
  window.addEventListener('storage', event => {
    if (event.key === THEME_KEY) applyTheme();
  });
  window.addEventListener('beforeprint', () => {
    for (const det of document.querySelectorAll('details.g-details:not([open])')) {
      det.open = true;
      det.dataset.printOpened = '1';
    }
  });
  window.addEventListener('afterprint', () => {
    for (const det of document.querySelectorAll('details.g-details[data-print-opened="1"]')) {
      det.open = false;
      delete det.dataset.printOpened;
    }
  });
  render();
})();
