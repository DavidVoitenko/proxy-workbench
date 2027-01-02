(() => {
  'use strict';

  // -- helpers start --
  const MAX_BYTES = 1024 * 1024;
  const MAX_MS = 60000;
  const BAD_CODES = new Set(['XX', 'T1', 'AP', 'EU', 'UN', 'ZZ']);
  const TIME_RE = /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$/;

  const validCountryCode = value => {
    if (typeof value !== 'string') return '';
    const code = value.trim().toUpperCase();
    return /^[A-Z]{2}$/.test(code) && !BAD_CODES.has(code) ? code : '';
  };

  const validUtc = value => {
    if (typeof value !== 'string' || !TIME_RE.test(value)) return NaN;
    const ms = Date.parse(value);
    return Number.isFinite(ms) && new Date(ms).toISOString() === value.replace('Z', '.000Z') ? ms : NaN;
  };

  const isPublicIpv4 = host => {
    if (typeof host !== 'string') return false;
    const match = /^(\d{1,3})\.(\d{1,3})\.(\d{1,3})\.(\d{1,3})$/.exec(host);
    if (!match) return false;
    const parts = match.slice(1).map(part => {
      if (part.length > 1 && part.startsWith('0')) return -1;
      return Number(part);
    });
    if (parts.some(n => n < 0 || n > 255)) return false;
    const [a, b, c] = parts;
    if (a === 0 || a === 10 || a === 127 || a >= 224) return false;
    if (a === 100 && b >= 64 && b <= 127) return false;
    if (a === 169 && b === 254) return false;
    if (a === 172 && b >= 16 && b <= 31) return false;
    if (a === 192 && (b === 0 && (c === 0 || c === 2) || b === 168)) return false;
    if (a === 198 && (b === 18 || b === 19 || (b === 51 && c === 100))) return false;
    if (a === 203 && b === 0 && c === 113) return false;
    return true;
  };

  const validProxyAddress = value => {
    if (typeof value !== 'string') return '';
    const trimmed = value.trim();
    const match = /^(\d{1,3}(?:\.\d{1,3}){3}):(\d{1,5})$/.exec(trimmed);
    if (!match) return '';
    const [, host, portText] = match;
    if (!isPublicIpv4(host)) return '';
    if (portText.length > 1 && portText.startsWith('0')) return '';
    const port = Number(portText);
    if (!Number.isInteger(port) || port < 1 || port > 65535) return '';
    return `${host}:${port}`;
  };

  const validateFreshSummary = raw => {
    if (!raw || typeof raw !== 'object' || Array.isArray(raw)) return null;
    if (!Number.isFinite(validUtc(raw.checked_at))) return null;
    const countries = {};
    const bestMs = {};
    if (raw.countries && typeof raw.countries === 'object' && !Array.isArray(raw.countries)) {
      for (const [k, v] of Object.entries(raw.countries)) {
        const code = validCountryCode(k);
        if (code && Number.isInteger(v) && v > 0 && v <= 10000) countries[code] = v;
      }
    }
    if (raw.best_ms && typeof raw.best_ms === 'object' && !Array.isArray(raw.best_ms)) {
      for (const [k, v] of Object.entries(raw.best_ms)) {
        const code = validCountryCode(k);
        if (code && Number.isInteger(v) && v > 0 && v <= MAX_MS) bestMs[code] = v;
      }
    }
    return {
      checked_at: raw.checked_at,
      countries,
      best_ms: bestMs,
    };
  };

  const validateProxyCountries = raw => {
    if (!raw || typeof raw !== 'object' || Array.isArray(raw)) return null;
    if (raw.schema !== 1 || !Number.isFinite(validUtc(raw.checked_at))) return null;
    if (!raw.countries || typeof raw.countries !== 'object' || Array.isArray(raw.countries)) return null;
    const countries = {};
    for (const [k, items] of Object.entries(raw.countries)) {
      const code = validCountryCode(k);
      if (!code || !Array.isArray(items)) continue;
      const seen = new Set();
      const rows = [];
      for (const item of items) {
        if (!item || typeof item !== 'object' || Array.isArray(item)) continue;
        const kind = item.kind === 'http' || item.kind === 'socks5' ? item.kind : '';
        const address = validProxyAddress(item.address);
        const ms = item.ms;
        if (!kind || !address || !Number.isInteger(ms) || ms < 1 || ms > MAX_MS) continue;
        if (seen.has(address)) continue;
        seen.add(address);
        rows.push({ kind, address, ms });
        if (rows.length >= 30) break;
      }
      rows.sort((a, b) => a.ms - b.ms || (a.kind !== 'socks5' ? 1 : 0) - (b.kind !== 'socks5' ? 1 : 0));
      if (rows.length) countries[code] = rows;
    }
    return { checked_at: raw.checked_at, countries };
  };

  const mergeCountryRows = (fresh, proxyCountries) => {
    const serverCountries = fresh ? fresh.countries : {};
    const bestMs = fresh ? fresh.best_ms : {};
    const prxCountries = proxyCountries ? proxyCountries.countries : {};
    const codes = new Set([...Object.keys(serverCountries), ...Object.keys(prxCountries)]);
    return [...codes].sort().map(code => ({
      code,
      servers: serverCountries[code] || 0,
      bestMs: bestMs[code] || 0,
      proxies: prxCountries[code] || [],
    }));
  };
  const formatProxyAddresses = items => (Array.isArray(items) ? items : [])
    .filter(p => p && (p.kind === 'http' || p.kind === 'socks5') && validProxyAddress(p.address))
    .map(p => `${p.kind}://${validProxyAddress(p.address)}`)
    .join('\n');
  // -- helpers end --

  const REPO = 'DavidVoitenko/proxy-workbench';
  const BRANCH = 'servers';
  const BASES = [
    `https://raw.githubusercontent.com/${REPO}/${BRANCH}/`,
    `https://cdn.jsdelivr.net/gh/${REPO}@${BRANCH}/`,
    `https://raw.githack.com/${REPO}/${BRANCH}/`,
  ];
  const RAW_BASE = BASES[0];
  const CDN_BASE = BASES[1];
  const HIDDIFY = 'hiddify://import/';

  const main = document.querySelector('main.pxcountry');
  if (!main) return;
  const lang = main.dataset.lang || document.documentElement.lang || 'en';
  const i18nEl = document.getElementById('proxies-country-i18n');
  let T = {};
  try { T = i18nEl ? JSON.parse(i18nEl.textContent) : {}; } catch { T = {}; }

  const num = new Intl.NumberFormat(lang);
  const makeNames = locale => {
    try { return new Intl.DisplayNames([locale], { type: 'region' }); } catch { return null; }
  };
  const dnLocal = makeNames(lang);
  const dnEn = makeNames('en');
  const dnRu = makeNames('ru');
  const countryName = (code, dn = dnLocal) => {
    try {
      const value = dn ? dn.of(code) : '';
      return value && value !== code ? value : code;
    } catch {
      return code;
    }
  };
  const flagOf = code => String.fromCodePoint(...[...code].map(ch => 0x1F1E6 + ch.charCodeAt(0) - 65));
  const fmt = (tpl, vars) => String(tpl || '').replace(/\{(\w+)\}/g, (_, k) => (k in vars ? String(vars[k]) : ''));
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
    if (!Number.isFinite(ms)) return '';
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

  async function fetchWithFallback(path, validator) {
    for (let i = 0; i < BASES.length; i += 1) {
      try {
        const raw = await readJsonLimited(BASES[i] + path);
        const parsed = validator(raw);
        if (parsed) return { data: parsed, base: BASES[i] };
      } catch {
        // Try the next mirror.
      }
    }
    return null;
  }

  const els = {
    status: document.getElementById('pxc-status'),
    announce: document.getElementById('pxc-announce'),
    controls: document.getElementById('pxc-controls'),
    search: document.getElementById('pxc-search'),
    allBtn: document.getElementById('pxc-all-btn'),
    detail: document.getElementById('pxc-detail'),
    countryTitle: document.getElementById('pxc-country-title'),
    vpnBody: document.getElementById('pxc-vpn-body'),
    prxBody: document.getElementById('pxc-prx-body'),
    gridWrap: document.getElementById('pxc-grid-wrap'),
    grid: document.getElementById('pxc-grid'),
    empty: document.getElementById('pxc-empty'),
  };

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

  function makeCopyButton(label, getText, className = 'button quiet pxc-copy-btn', ariaLabel = '') {
    const attrs = { type: 'button', class: className };
    if (ariaLabel) attrs['aria-label'] = ariaLabel;
    const btn = el('button', attrs, label);
    btn.addEventListener('click', async () => {
      const text = getText();
      const ok = text ? await copyText(text) : false;
      btn.textContent = ok ? (T.copied || 'Copied') : (T.copy_failed || 'Copy failed');
      if (els.announce) els.announce.textContent = btn.textContent;
      clearTimeout(btn._timer);
      btn._timer = setTimeout(() => { btn.textContent = label; }, 1800);
    });
    return btn;
  }

  const state = {
    rows: [],
    selected: '',
    kindFilter: 'all',
    search: '',
    activeBase: RAW_BASE,
  };

  function setUrlCountry(code) {
    try {
      const url = new URL(window.location.href);
      if (code) url.searchParams.set('country', code);
      else url.searchParams.delete('country');
      window.history.replaceState(null, '', url.pathname + url.search + url.hash);
    } catch {
      // Ignore history API restrictions.
    }
  }

  function renderDetail(row) {
    if (!els.detail || !els.vpnBody || !els.prxBody || !els.countryTitle) return;
    els.countryTitle.textContent = `${flagOf(row.code)} ${row.name} (${row.code})`;

    els.vpnBody.textContent = '';
    if (row.servers > 0) {
      const rel = `servers/${row.code}.txt`;
      const list = el('dl', { class: 'pxc-meta' });
      list.append(
        el('dt', null, T.vpn_count || 'Working servers:'),
        el('dd', null, num.format(row.servers)),
      );
      if (row.bestMs > 0) {
        list.append(
          el('dt', null, T.vpn_best || 'Fastest response:'),
          el('dd', null, fmt(T.unit_ms || '{ms} ms', { ms: num.format(row.bestMs) })),
        );
      }
      const actions = el('p', { class: 'actions pxc-actions' });
      actions.append(
        makeCopyButton(T.vpn_copy_link || 'Copy server list link', () => state.activeBase + rel),
        el('a', { class: 'button', href: HIDDIFY + RAW_BASE + rel }, T.vpn_hiddify || 'Add to Hiddify'),
      );
      const links = el('p', { class: 'small pxc-file-links' });
      links.append(
        el('a', { href: RAW_BASE + rel, rel: 'noopener noreferrer' }, T.vpn_raw || 'Raw file'),
        ' · ',
        el('a', { href: CDN_BASE + rel, rel: 'noopener noreferrer' }, T.vpn_mirror || 'Mirror'),
      );
      els.vpnBody.append(list, actions, links);
    } else {
      els.vpnBody.append(el('p', { class: 'small pxc-none' }, T.vpn_none || 'No checked VPN servers.'));
    }

    els.prxBody.textContent = '';
    if (row.proxies.length > 0) {
      const rel = `proxies/${row.code}.txt`;
      const shown = state.kindFilter === 'all'
        ? row.proxies
        : row.proxies.filter(p => p.kind === state.kindFilter);
      const httpCount = row.proxies.filter(p => p.kind === 'http').length;
      const socksCount = row.proxies.filter(p => p.kind === 'socks5').length;
      const meta = el('p', { class: 'pxc-meta-line' });
      meta.append(
        el('strong', null, `${T.proxies_count || 'Working proxies:'} ${num.format(row.proxies.length)}`),
        ' ',
        el('span', { class: 'small pxc-sub', dir: 'ltr' }, `(${num.format(httpCount)} HTTP · ${num.format(socksCount)} SOCKS5)`),
      );
      const actions = el('p', { class: 'actions pxc-actions' });
      actions.append(
        makeCopyButton(T.proxies_copy_link || 'Copy proxy list link', () => state.activeBase + rel),
        makeCopyButton(
          T.proxies_copy_all || 'Copy all addresses',
          () => formatProxyAddresses(shown),
        ),
      );
      const links = el('p', { class: 'small pxc-file-links' });
      links.append(
        el('a', { href: RAW_BASE + rel, rel: 'noopener noreferrer' }, T.proxies_raw || 'Raw file'),
        ' · ',
        el('a', { href: CDN_BASE + rel, rel: 'noopener noreferrer' }, T.proxies_mirror || 'Mirror'),
      );
      const filters = el('div', { class: 'pxc-filters well', role: 'group', 'aria-label': T.filter_label || 'Protocol' });
      for (const [key, label] of [
        ['all', T.filter_all || 'All'],
        ['http', T.filter_http || 'HTTP'],
        ['socks5', T.filter_socks5 || 'SOCKS5'],
      ]) {
        const chip = el('button', {
          type: 'button',
          class: 'station',
          'aria-pressed': state.kindFilter === key ? 'true' : 'false',
        }, label);
        chip.addEventListener('click', () => {
          state.kindFilter = key;
          renderDetail(row);
        });
        filters.append(chip);
      }
      const table = el('table', { class: 'stacking pxc-table' });
      const thead = document.createElement('thead');
      const headRow = document.createElement('tr');
      headRow.append(
        el('th', { scope: 'col' }, T.col_kind || 'Protocol'),
        el('th', { scope: 'col' }, T.col_address || 'Address'),
        el('th', { scope: 'col', class: 'num' }, T.col_ms || 'Response'),
        el('th', { scope: 'col' }, T.col_copy || 'Copy'),
      );
      thead.append(headRow);
      const tbody = document.createElement('tbody');
      for (const item of shown) {
        const tr = document.createElement('tr');
        const tdAddr = el('td', { 'data-label': T.col_address || 'Address' });
        tdAddr.append(el('code', { dir: 'ltr' }, item.address));
        const tdCopy = el('td', { 'data-label': T.col_copy || 'Copy' });
        tdCopy.append(makeCopyButton(T.copy_btn || 'Copy', () => `${item.kind}://${item.address}`, 'station pxc-row-copy'));
        tr.append(
          el('td', { 'data-label': T.col_kind || 'Protocol' }, item.kind.toUpperCase()),
          tdAddr,
          el('td', { class: 'num', 'data-label': T.col_ms || 'Response' }, fmt(T.unit_ms || '{ms} ms', { ms: num.format(item.ms) })),
          tdCopy,
        );
        tbody.append(tr);
      }
      table.append(thead, tbody);
      const sample = shown[0] || row.proxies[0];
      const scheme = sample.kind === 'socks5' ? 'socks5h' : 'http';
      const curlNote = el('p', { class: 'small pxc-curl-note' }, T.curl_hint || 'Test one line with curl:');
      const curlPre = el('pre', { dir: 'ltr', class: 'pxc-curl', tabindex: '0' });
      curlPre.append(el('code', null, `curl -x ${scheme}://${sample.address} https://example.com/`));
      els.prxBody.append(meta, actions, links, filters, table, curlNote, curlPre);
    } else {
      els.prxBody.append(el('p', { class: 'small pxc-none' }, T.proxies_none || 'No checked proxies.'));
    }

    els.detail.hidden = false;
  }

  function renderGrid() {
    if (!els.grid || !els.gridWrap) return;
    const raw = state.search.trim().toLowerCase();
    const list = raw ? state.rows.filter(r => r.haystack.includes(raw)) : state.rows;
    els.grid.textContent = '';
    for (const row of list) {
      const card = el('div', {
        class: 'plate pxc-card',
        'data-code': row.code,
      });
      const openBtn = el('button', {
        type: 'button',
        class: 'pxc-card-open',
        'data-code': row.code,
      });
      openBtn.append(
        el('span', { class: 'pxc-card-name' }, `${flagOf(row.code)} ${row.name} (${row.code})`),
        el('span', { class: 'small pxc-card-counts' }, [
          fmt(T.country_count_vpn || '{n} VPN', { n: num.format(row.servers) }),
          fmt(T.country_count_proxies || '{n} proxies', { n: num.format(row.proxies.length) }),
        ].join(' · ')),
      );
      openBtn.addEventListener('click', () => {
        state.selected = row.code;
        state.kindFilter = 'all';
        setUrlCountry(row.code);
        render();
      });
      card.append(openBtn);
      if (row.proxies.length > 0) {
        const copyLabel = T.country_proxies_copy || 'Proxies of this country';
        const copyBtn = makeCopyButton(
          copyLabel,
          () => formatProxyAddresses(row.proxies),
          'station pxc-card-copy',
          `${copyLabel}: ${row.name} (${row.code})`,
        );
        copyBtn.setAttribute('data-copy-proxies', row.code);
        card.append(copyBtn);
      }
      els.grid.append(card);
    }
    if (els.empty) els.empty.hidden = list.length > 0;
    els.gridWrap.hidden = false;
  }

  function render() {
    const picked = state.selected ? state.rows.find(r => r.code === state.selected) : null;
    if (picked) {
      if (els.allBtn) els.allBtn.hidden = false;
      if (els.gridWrap) els.gridWrap.hidden = true;
      renderDetail(picked);
    } else {
      if (els.allBtn) els.allBtn.hidden = true;
      if (els.detail) els.detail.hidden = true;
      renderGrid();
    }
  }

  async function init() {
    const [freshRes, proxyRes] = await Promise.all([
      fetchWithFallback('fresh.json', validateFreshSummary),
      fetchWithFallback('proxies/countries.json', validateProxyCountries),
    ]);
    if (!freshRes && !proxyRes) {
      if (els.status) els.status.textContent = els.status.dataset.error || T.error || 'Unavailable';
      return;
    }
    state.activeBase = (proxyRes && proxyRes.base) || (freshRes && freshRes.base) || RAW_BASE;
    const merged = mergeCountryRows(freshRes ? freshRes.data : null, proxyRes ? proxyRes.data : null);
    state.rows = merged.map(row => {
      const name = countryName(row.code, dnLocal);
      const nameEn = countryName(row.code, dnEn);
      const nameRu = countryName(row.code, dnRu);
      return {
        ...row,
        name,
        haystack: `${row.code} ${name} ${nameEn} ${nameRu}`.toLowerCase(),
      };
    }).sort((a, b) => (b.proxies.length - a.proxies.length) || (b.servers - a.servers) || a.name.localeCompare(b.name, lang));

    const stamp = (proxyRes && proxyRes.data.checked_at) || (freshRes && freshRes.data.checked_at) || '';
    if (els.status) {
      const lamp = el('i', { class: 'lamp is-on', 'aria-hidden': 'true' });
      const timeNode = stamp ? formatTime(stamp) : '';
      els.status.replaceChildren(lamp, ' ' + (els.status.dataset.updated || T.updated || 'Updated') + (timeNode ? ' ' : ''), timeNode);
    }
    if (els.controls) els.controls.hidden = false;

    const initialCode = (() => {
      try {
        return validCountryCode(new URLSearchParams(window.location.search).get('country') || '');
      } catch {
        return '';
      }
    })();
    if (initialCode && state.rows.some(r => r.code === initialCode)) {
      state.selected = initialCode;
    }
    if (els.search) {
      els.search.addEventListener('input', () => {
        state.search = els.search.value;
        state.selected = '';
        setUrlCountry('');
        render();
      });
    }
    if (els.allBtn) {
      els.allBtn.addEventListener('click', () => {
        state.selected = '';
        state.kindFilter = 'all';
        setUrlCountry('');
        render();
      });
    }
    render();
  }

  init();
})();
