(() => {
  'use strict';

  const MAX_BYTES = 2 * 1024 * 1024;
  const MAX_ROWS = 5000;
  const MAX_COUNT = 100000;
  const MIN_REPORTS = 5;
  const NETWORKS = new Set(['mobile', 'home']);
  const WHITELISTS = new Set(['on', 'off', 'unknown']);
  const LATENCIES = new Set(['fast', 'medium', 'slow']);
  const DATE_RE = /^\d{4}-\d{2}-\d{2}$/;
  const WEEK_RE = /^(\d{4})-W(0[1-9]|[1-4]\d|5[0-3])$/;

  const main = document.querySelector('main.networks');
  if (!main) return;

  const lang = main.dataset.lang || 'en';
  const i18nNode = document.getElementById('networks-i18n');
  let T = {};
  try {
    T = i18nNode ? JSON.parse(i18nNode.textContent) : {};
  } catch {
    T = {};
  }

  const countriesMap = T.countries && typeof T.countries === 'object' ? T.countries : {};
  const operatorsMap = T.operators && typeof T.operators === 'object' ? T.operators : {};
  const regionsMap = T.regions && typeof T.regions === 'object' ? T.regions : {};
  const methodsMap = T.methods && typeof T.methods === 'object' ? T.methods : {};
  const countriesSet = new Set(Object.keys(countriesMap));
  const operatorsSet = new Set(Object.keys(operatorsMap));
  const regionsSet = new Set(Object.keys(regionsMap));
  const methodsSet = new Set(Object.keys(methodsMap));

  const fmt = (tpl, vars) => String(tpl || '').replace(/\{(\w+)\}/g, (_, k) => (k in vars ? String(vars[k]) : ''));
  const numFmt = new Intl.NumberFormat(lang);
  const fmtNum = n => numFmt.format(n);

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

  const els = {
    status: document.getElementById('net-status'),
    totals: document.getElementById('net-totals'),
    statCountries: document.getElementById('net-stat-countries'),
    statOperators: document.getElementById('net-stat-operators'),
    statRows: document.getElementById('net-stat-rows'),
    statUpdated: document.getElementById('net-stat-updated'),
    empty: document.getElementById('net-empty'),
    wrap: document.getElementById('net-table-wrap'),
    country: document.getElementById('net-country'),
    operator: document.getElementById('net-operator'),
    network: document.getElementById('net-network'),
    method: document.getElementById('net-method'),
    whitelist: document.getElementById('net-whitelist'),
    search: document.getElementById('net-search'),
    clear: document.getElementById('net-clear'),
    found: document.getElementById('net-found'),
    table: document.getElementById('net-table'),
    rows: document.getElementById('net-rows'),
    noMatches: document.getElementById('net-no-matches'),
  };

  const isPlainObj = v => Boolean(v) && typeof v === 'object' && !Array.isArray(v);
  const isInt = (v, min, max) => Number.isInteger(v) && v >= min && v <= max;

  const isValidDate = text => {
    if (typeof text !== 'string' || !DATE_RE.test(text)) return false;
    const ms = Date.parse(text + 'T00:00:00Z');
    return Number.isFinite(ms) && new Date(ms).toISOString().slice(0, 10) === text;
  };

  const weekKey = text => {
    if (typeof text !== 'string') return null;
    const match = WEEK_RE.exec(text);
    if (!match) return null;
    const year = Number(match[1]);
    const week = Number(match[2]);
    // Verify week 53 actually exists for this ISO year (Dec 28 is always in the last ISO week).
    const dec28 = new Date(Date.UTC(year, 11, 28));
    const dayNum = dec28.getUTCDay() || 7;
    const thu = new Date(dec28.getTime() + (4 - dayNum) * 86400000);
    const jan1 = new Date(Date.UTC(thu.getUTCFullYear(), 0, 1));
    const maxWeek = Math.ceil((((thu - jan1) / 86400000) + 1) / 7);
    if (week > maxWeek) return null;
    return year * 100 + week;
  };

  const computeStatus = (works, unstable, fails) => {
    const total = works + unstable + fails;
    if (total <= 0 || (works === 0 && unstable === 0)) return 'fails';
    if ((works + unstable) * 10 >= total * 7 && works * 2 >= total) return 'works';
    return 'unstable';
  };

  const formatDate = isoDate => {
    if (!isValidDate(isoDate)) return isoDate || '';
    try {
      return new Intl.DateTimeFormat(lang, { year: 'numeric', month: 'short', day: 'numeric', timeZone: 'UTC' })
        .format(new Date(isoDate + 'T00:00:00Z'));
    } catch {
      return isoDate;
    }
  };

  function validateNetworks(raw) {
    if (!isPlainObj(raw) || raw.schema !== 1 || !Array.isArray(raw.rows) || raw.rows.length > MAX_ROWS) {
      return null;
    }
    const min = isInt(raw.minimum, MIN_REPORTS, MAX_COUNT) ? Math.max(MIN_REPORTS, raw.minimum) : MIN_REPORTS;
    const few = isInt(raw.few, min, MAX_COUNT) ? raw.few : Math.max(min, 20);
    const seen = new Set();
    const rows = [];

    for (const item of raw.rows) {
      if (!isPlainObj(item)) continue;
      const country = item.country;
      const operator = item.operator === undefined ? null : item.operator;
      const region = item.region === undefined ? null : item.region;
      const network = item.network;
      const whitelist = item.whitelist;
      const method = item.method;
      const works = item.works;
      const unstable = item.unstable;
      const fails = item.fails;
      const latency = item.latency === undefined ? null : item.latency;
      const first = item.first;
      const last = item.last;
      const lastWorks = item.last_works === undefined ? null : item.last_works;

      if (typeof country !== 'string' || !countriesSet.has(country)) continue;
      if (operator !== null && (typeof operator !== 'string' || !operatorsSet.has(operator) || !operator.startsWith(country + '-'))) continue;
      if (region !== null && (operator === null || typeof region !== 'string' || !regionsSet.has(region) || !region.startsWith(country + '-'))) continue;
      if (typeof network !== 'string' || !NETWORKS.has(network)) continue;
      if (typeof whitelist !== 'string' || !WHITELISTS.has(whitelist)) continue;
      if (typeof method !== 'string' || !methodsSet.has(method)) continue;
      if (!isInt(works, 0, MAX_COUNT) || !isInt(unstable, 0, MAX_COUNT) || !isInt(fails, 0, MAX_COUNT)) continue;
      const reports = works + unstable + fails;
      if (reports < min) continue;
      if (latency !== null && (typeof latency !== 'string' || !LATENCIES.has(latency))) continue;

      const firstKey = weekKey(first);
      const lastKey = weekKey(last);
      if (firstKey === null || lastKey === null || firstKey > lastKey) continue;
      if ((lastWorks === null) !== (works === 0)) continue;
      let lwKey = null;
      if (lastWorks !== null) {
        lwKey = weekKey(lastWorks);
        if (lwKey === null || lwKey < firstKey || lwKey > lastKey) continue;
      }

      const place = [country, operator || '', region || '', network, whitelist, method].join('|');
      if (seen.has(place)) continue;
      seen.add(place);

      const countryName = String(countriesMap[country]);
      const operatorName = operator ? String(operatorsMap[operator]) : (T.country_wide || 'All operators');
      const regionName = region ? String(regionsMap[region]) : '';
      const methodName = String(methodsMap[method]);
      const status = computeStatus(works, unstable, fails);

      rows.push({
        country,
        countryName,
        operator,
        operatorName,
        region,
        regionName,
        network,
        whitelist,
        method,
        methodName,
        status,
        works,
        unstable,
        fails,
        reports,
        few: reports < few,
        latency,
        first,
        last,
        lastWorks,
        newerFailed: lwKey !== null && lwKey < lastKey,
        haystack: [country, countryName, operator || '', operatorName, regionName, method, methodName].join(' ').toLowerCase(),
      });
    }

    const updated = rows.length > 0 && isValidDate(raw.updated) ? raw.updated : null;
    return { updated, minimum: min, few, rows };
  }

  let allRows = [];

  function setOptions(select, pairs) {
    const prev = select.value;
    const allLabel = T.filter_all || 'All';
    const opts = [el('option', { value: '' }, allLabel)];
    for (const [value, label] of pairs) {
      opts.push(el('option', { value }, label));
    }
    select.replaceChildren(...opts);
    select.value = pairs.some(([value]) => value === prev) ? prev : '';
  }

  function populateOperators() {
    const selectedCountry = els.country.value;
    const map = new Map();
    for (const row of allRows) {
      if (selectedCountry && row.country !== selectedCountry) continue;
      if (row.operator) map.set(row.operator, row.operatorName);
    }
    const pairs = [...map.entries()].sort((a, b) => a[1].localeCompare(b[1], lang));
    setOptions(els.operator, pairs);
  }

  function populateFilters() {
    const countries = new Map();
    const methods = new Map();
    for (const row of allRows) {
      countries.set(row.country, row.countryName);
      methods.set(row.method, row.methodName);
    }
    setOptions(els.country, [...countries.entries()].sort((a, b) => a[1].localeCompare(b[1], lang)));
    setOptions(els.method, [...methods.entries()].sort((a, b) => a[1].localeCompare(b[1], lang)));
    populateOperators();
  }

  function renderRows() {
    const fCountry = els.country.value;
    const fOperator = els.operator.value;
    const fNetwork = els.network.value;
    const fMethod = els.method.value;
    const fWhitelist = els.whitelist.value;
    const fQuery = els.search.value.trim().toLowerCase();

    const filtered = allRows.filter(row => {
      if (fCountry && row.country !== fCountry) return false;
      if (fOperator && row.operator !== fOperator) return false;
      if (fNetwork && row.network !== fNetwork) return false;
      if (fMethod && row.method !== fMethod) return false;
      if (fWhitelist && row.whitelist !== fWhitelist) return false;
      if (fQuery && !row.haystack.includes(fQuery)) return false;
      return true;
    });

    const active = Boolean(fCountry || fOperator || fNetwork || fMethod || fWhitelist || fQuery);
    els.clear.hidden = !active;
    els.found.textContent = fmt(T.found_label || 'Rows shown: {shown} of {total}', {
      shown: fmtNum(filtered.length),
      total: fmtNum(allRows.length),
    });

    const statusLabels = {
      works: T.status_works || 'Works',
      unstable: T.status_unstable || 'Unstable',
      fails: T.status_fails || 'Does not work',
    };
    const netLabels = {
      mobile: T.network_mobile || 'Mobile',
      home: T.network_home || 'Home',
    };
    const wlLabels = {
      on: T.whitelist_on || 'Allowed sites only',
      off: T.whitelist_off || 'Ordinary network',
      unknown: T.whitelist_unknown || 'Not measured',
    };
    const latLabels = {
      fast: T.latency_fast || 'Fast',
      medium: T.latency_medium || 'Medium',
      slow: T.latency_slow || 'Slow',
    };

    const trs = filtered.map(row => {
      const tr = el('tr');

      const placeCell = el('th', { scope: 'row' });
      placeCell.append(el('span', null, `${row.countryName}: ${row.operatorName}`));
      if (row.regionName) placeCell.append(el('span', { class: 'net-sub' }, row.regionName));

      const netCell = el('td', { 'data-label': T.col_network || 'Network' });
      netCell.append(el('span', null, netLabels[row.network] || row.network));
      if (row.whitelist !== 'off') {
        netCell.append(el('span', { class: 'net-sub' }, wlLabels[row.whitelist] || row.whitelist));
      }

      const methodCell = el('td', { 'data-label': T.col_method || 'Way' }, row.methodName);

      const resultCell = el('td', { 'data-label': T.col_result || 'Result' });
      const badge = el('span', { class: `net-badge is-${row.status}` }, statusLabels[row.status]);
      resultCell.append(badge);
      resultCell.append(el('span', { class: 'net-sub' }, fmt(T.breakdown || '{works} works, {unstable} unstable, {fails} fails', {
        works: fmtNum(row.works),
        unstable: fmtNum(row.unstable),
        fails: fmtNum(row.fails),
      })));
      if (row.latency && latLabels[row.latency]) {
        resultCell.append(el('span', { class: 'net-sub' }, latLabels[row.latency]));
      }
      if (row.newerFailed) {
        resultCell.append(el('span', { class: 'net-warn-note' }, fmt(T.newer_failed || 'Last success was earlier ({last_works})', {
          last_works: row.lastWorks,
        })));
      }

      const reportsCell = el('td', { class: 'num', 'data-label': T.col_reports || 'Reports' });
      reportsCell.append(el('span', null, fmtNum(row.reports)));
      if (row.few) {
        reportsCell.append(el('br'));
        reportsCell.append(el('span', { class: 'net-few' }, T.few_badge || 'Few reports'));
      }

      const dateCell = el('td', { 'data-label': T.col_date || 'Date' });
      dateCell.append(el('span', null, row.last));
      if (row.first !== row.last) {
        dateCell.append(el('span', { class: 'net-sub' }, fmt(T.date_range || '{first} to {last}', {
          first: row.first,
          last: row.last,
        })));
      }

      tr.append(placeCell, netCell, methodCell, resultCell, reportsCell, dateCell);
      return tr;
    });

    els.rows.replaceChildren(...trs);
    els.table.hidden = filtered.length === 0;
    els.noMatches.hidden = filtered.length > 0;
  }

  function wireFilters() {
    els.country.addEventListener('change', () => {
      populateOperators();
      renderRows();
    });
    for (const control of [els.operator, els.network, els.method, els.whitelist]) {
      control.addEventListener('change', renderRows);
    }
    els.search.addEventListener('input', renderRows);
    els.clear.addEventListener('click', () => {
      els.country.value = '';
      populateOperators();
      els.operator.value = '';
      els.network.value = '';
      els.method.value = '';
      els.whitelist.value = '';
      els.search.value = '';
      renderRows();
    });
  }

  function showEmpty(message) {
    els.totals.hidden = true;
    els.wrap.hidden = true;
    els.empty.hidden = false;
    if (els.status && message) els.status.textContent = message;
  }

  async function load() {
    const url = main.dataset.url || '/networks.json';
    const controller = typeof AbortController === 'function' ? new AbortController() : null;
    const timer = controller ? setTimeout(() => controller.abort(), 8000) : null;
    try {
      const options = { cache: 'no-store', credentials: 'omit', referrerPolicy: 'no-referrer' };
      if (controller) options.signal = controller.signal;
      const response = await fetch(url, options);
      if (response.status !== 200 || !response.body) throw Error();
      let remaining = MAX_BYTES;
      const limited = response.body.pipeThrough(new TransformStream({
        transform(chunk, streamController) {
          remaining -= chunk.byteLength;
          if (remaining < 0) throw Error();
          streamController.enqueue(chunk);
        },
      }));
      const data = validateNetworks(await new Response(limited).json());
      if (!data) throw Error();
      allRows = data.rows;
      if (!allRows.length) {
        showEmpty(T.empty_status || 'No published rows yet.');
        return;
      }

      const countryCount = new Set(allRows.map(r => r.country)).size;
      const operatorCount = new Set(allRows.filter(r => r.operator).map(r => r.operator)).size;
      els.statCountries.textContent = fmtNum(countryCount);
      els.statOperators.textContent = fmtNum(operatorCount);
      els.statRows.textContent = fmtNum(allRows.length);
      els.statUpdated.textContent = data.updated ? formatDate(data.updated) : '-';
      els.totals.hidden = false;
      els.empty.hidden = true;
      els.wrap.hidden = false;
      if (els.status) {
        els.status.classList.remove('is-error');
        els.status.textContent = data.updated ? `${T.updated || 'Updated'} ${formatDate(data.updated)}` : '';
      }
      populateFilters();
      wireFilters();
      renderRows();
    } finally {
      if (timer !== null) clearTimeout(timer);
      if (controller) controller.abort();
    }
  }

  load().catch(() => {
    if (els.status) els.status.classList.add('is-error');
    showEmpty(T.error || 'The latest table is unavailable right now.');
  });
})();
