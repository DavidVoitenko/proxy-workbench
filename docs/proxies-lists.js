(() => {
  'use strict';

  // -- helpers start --
  const MAX_BYTES = 512 * 1024;
  const MAX_LISTS = 200;
  const MAX_LISTED = 1000000;
  const MAX_CHECKED = 10000;
  const REPO_RE = /^[A-Za-z0-9][A-Za-z0-9_.-]{0,38}\/[A-Za-z0-9][A-Za-z0-9_.-]{0,99}$/;
  const TIME_RE = /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$/;

  const isInt = (n, min, max) => Number.isInteger(n) && n >= min && n <= max;

  const validRepo = raw => {
    if (typeof raw !== 'string') return '';
    const repo = raw.trim();
    if (!repo || repo.includes('..') || repo.includes('\\') || !REPO_RE.test(repo)) return '';
    const [owner, name] = repo.split('/');
    if (owner === '.' || name === '.') return '';
    return repo;
  };

  const validUtc = value => {
    if (typeof value !== 'string' || !TIME_RE.test(value)) return NaN;
    const ms = Date.parse(value);
    return Number.isFinite(ms) && new Date(ms).toISOString() === value.replace('Z', '.000Z') ? ms : NaN;
  };

  const validateProxyLists = raw => {
    if (!raw || typeof raw !== 'object' || Array.isArray(raw)) return null;
    if (raw.schema !== 1 || !Number.isFinite(validUtc(raw.checked_at))) return null;
    if (!Array.isArray(raw.lists) || raw.lists.length > MAX_LISTS) return null;
    const byKey = new Map();
    for (const item of raw.lists) {
      if (!item || typeof item !== 'object' || Array.isArray(item)) continue;
      const repo = validRepo(item.repo);
      const ms = validUtc(item.checked_at);
      if (!repo || !Number.isFinite(ms)) continue;
      if (!isInt(item.listed, 0, MAX_LISTED)) continue;
      if (!isInt(item.checked, 0, MAX_CHECKED)) continue;
      if (!isInt(item.alive, 0, item.checked)) continue;
      if (!isInt(item.forged, 0, item.checked)) continue;
      if (item.alive + item.forged > item.checked) continue;
      const key = repo.toLowerCase();
      const prev = byKey.get(key);
      if (!prev || ms > prev.ts) {
        byKey.set(key, {
          repo,
          listed: item.listed,
          checked: item.checked,
          alive: item.alive,
          forged: item.forged,
          checked_at: item.checked_at,
          ts: ms,
        });
      }
    }
    const lists = [...byKey.values()];
    if (!lists.length) return null;
    return { checked_at: raw.checked_at, lists };
  };

  const filterAndSortLists = (lists, query, sortBy) => {
    const q = String(query || '').trim().toLowerCase();
    const filtered = q ? lists.filter(row => row.repo.toLowerCase().includes(q)) : [...lists];
    if (sortBy === 'forged') {
      filtered.sort((a, b) => b.forged - a.forged || b.checked - a.checked || a.repo.toLowerCase().localeCompare(b.repo.toLowerCase()));
    } else if (sortBy === 'checked') {
      filtered.sort((a, b) => b.checked - a.checked || b.alive - a.alive || a.repo.toLowerCase().localeCompare(b.repo.toLowerCase()));
    } else if (sortBy === 'repo') {
      filtered.sort((a, b) => a.repo.toLowerCase().localeCompare(b.repo.toLowerCase()));
    } else {
      filtered.sort((a, b) => b.alive - a.alive || a.forged - b.forged || a.repo.toLowerCase().localeCompare(b.repo.toLowerCase()));
    }
    return filtered;
  };
  // -- helpers end --

  const REPO = 'DavidVoitenko/proxy-workbench';
  const BRANCH = 'servers';
  const BASES = [
    `https://raw.githubusercontent.com/${REPO}/${BRANCH}/`,
    `https://cdn.jsdelivr.net/gh/${REPO}@${BRANCH}/`,
    `https://raw.githack.com/${REPO}/${BRANCH}/`,
  ];

  const main = document.querySelector('main.pxlists');
  if (!main) return;
  const lang = main.dataset.lang || document.documentElement.lang || 'en';
  const i18nEl = document.getElementById('proxies-lists-i18n');
  let T = {};
  try { T = i18nEl ? JSON.parse(i18nEl.textContent) : {}; } catch { T = {}; }

  const num = new Intl.NumberFormat(lang);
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
  const formatTime = iso => {
    const ms = validUtc(iso);
    if (!Number.isFinite(ms)) return iso;
    const node = document.createElement('time');
    node.dateTime = iso;
    try {
      node.textContent = new Date(ms).toLocaleString(lang, {
        dateStyle: 'medium',
        timeStyle: 'short',
        timeZone: 'UTC',
      }) + ' UTC';
    } catch {
      node.textContent = iso.replace('T', ' ').replace('Z', ' UTC');
    }
    return node;
  };

  async function readJsonLimited(url) {
    // AbortSignal.timeout is missing in Safari 15. A silent source would then keep the page from the next one.
    const controller = typeof AbortController === 'function' ? new AbortController() : null;
    const timer = controller ? setTimeout(() => controller.abort(), 8000) : null;
    try {
      const options = { cache: 'no-store', credentials: 'omit', referrerPolicy: 'no-referrer' };
      if (controller) options.signal = controller.signal;
      const response = await fetch(url, options);
      if (response.status !== 200 || !response.body) throw Error('bad_response');
      let remaining = MAX_BYTES;
      const limited = response.body.pipeThrough(new TransformStream({
        transform(chunk, streamController) {
          remaining -= chunk.byteLength;
          if (remaining < 0) {
            streamController.error(Error('too_large'));
            return;
          }
          streamController.enqueue(chunk);
        },
      }));
      return await new Response(limited).json();
    } finally {
      if (timer !== null) clearTimeout(timer);
      if (controller) controller.abort();
    }
  }

  async function fetchLists() {
    for (const base of BASES) {
      try {
        const raw = await readJsonLimited(base + 'proxy-lists.json');
        const parsed = validateProxyLists(raw);
        if (parsed) return parsed;
      } catch {
        // Try the next mirror.
      }
    }
    return null;
  }

  const els = {
    status: document.getElementById('pxlists-status'),
    summary: document.getElementById('pxlists-summary'),
    totalLists: document.getElementById('pxlists-total-lists'),
    totalChecked: document.getElementById('pxlists-total-checked'),
    totalAlive: document.getElementById('pxlists-total-alive'),
    totalForged: document.getElementById('pxlists-total-forged'),
    wrap: document.getElementById('pxlists-table-wrap'),
    search: document.getElementById('pxlists-search'),
    sort: document.getElementById('pxlists-sort'),
    found: document.getElementById('pxlists-found'),
    table: document.getElementById('pxlists-table'),
    rows: document.getElementById('pxlists-rows'),
    empty: document.getElementById('pxlists-empty'),
  };

  let allRows = [];

  function render() {
    const query = els.search ? els.search.value : '';
    const sortBy = els.sort ? els.sort.value : 'alive';
    const shown = filterAndSortLists(allRows, query, sortBy);
    if (els.rows) {
      els.rows.textContent = '';
      for (const row of shown) {
        const tr = document.createElement('tr');
        const th = el('th', { scope: 'row' });
        const link = el('a', {
          href: `https://github.com/${row.repo}`,
          rel: 'noopener noreferrer',
          dir: 'ltr',
        }, row.repo);
        th.append(link);
        const tdDate = el('td', { 'data-label': T.col_date || 'Checked (UTC)' });
        tdDate.append(formatTime(row.checked_at));
        tr.append(
          th,
          el('td', { class: 'num', 'data-label': T.col_listed || 'Listed' }, num.format(row.listed)),
          el('td', { class: 'num', 'data-label': T.col_checked || 'Probed' }, num.format(row.checked)),
          el('td', { class: 'num is-alive', 'data-label': T.col_alive || 'Alive' }, num.format(row.alive)),
          el('td', { class: 'num is-forged', 'data-label': T.col_forged || 'Forged' }, num.format(row.forged)),
          tdDate,
        );
        els.rows.append(tr);
      }
    }
    if (els.table) els.table.hidden = shown.length === 0;
    if (els.empty) els.empty.hidden = shown.length > 0;
    if (els.found) {
      els.found.textContent = `${T.found_label || 'Lists shown:'} ${num.format(shown.length)}`;
    }
  }

  async function init() {
    const data = await fetchLists();
    if (!data) {
      const files = document.getElementById('pxlists-files');
      if (files) files.hidden = true;
      if (els.status) els.status.textContent = els.status.dataset.error || T.error || 'Unavailable';
      return;
    }
    allRows = data.lists;
    const totalChecked = allRows.reduce((s, r) => s + r.checked, 0);
    const totalAlive = allRows.reduce((s, r) => s + r.alive, 0);
    const totalForged = allRows.reduce((s, r) => s + r.forged, 0);
    if (els.totalLists) els.totalLists.textContent = num.format(allRows.length);
    if (els.totalChecked) els.totalChecked.textContent = num.format(totalChecked);
    if (els.totalAlive) els.totalAlive.textContent = num.format(totalAlive);
    if (els.totalForged) els.totalForged.textContent = num.format(totalForged);
    if (els.summary) els.summary.hidden = false;
    if (els.wrap) els.wrap.hidden = false;
    if (els.status) {
      const lamp = el('i', { class: 'lamp is-on', 'aria-hidden': 'true' });
      els.status.replaceChildren(lamp, ' ' + (els.status.dataset.updated || T.updated || 'Updated') + ' ', formatTime(data.checked_at));
    }
    if (els.search) els.search.addEventListener('input', render);
    if (els.sort) els.sort.addEventListener('change', render);
    render();
  }

  init();
})();
