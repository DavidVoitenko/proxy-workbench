(() => {
  'use strict';

  const REPO = 'DavidVoitenko/proxy-workbench';
  const BRANCH = 'servers';
  const BASES = [
    `https://raw.githubusercontent.com/${REPO}/${BRANCH}/`,
    `https://raw.githack.com/${REPO}/${BRANCH}/`,
  ];
  const FETCH_TIMEOUT_MS = 5000;
  const MAX_BYTES = 2 * 1024 * 1024;
  const HOUR_MS = 60 * 60 * 1000;
  const DAY_MS = 24 * HOUR_MS;
  const GREEN_MAX_AGE_MS = 5 * HOUR_MS;
  const WARN_MAX_AGE_MS = 12 * HOUR_MS;
  const OPENS_MAX_AGE_MS = 24 * HOUR_MS;
  const OPENS_MAX_SERVICES = 12;
  const MAX_COUNT = 1000000;
  const MIN_VALID_NOW_MS = Date.parse('2024-01-01T00:00:00Z');
  const FUTURE_SLACK_MS = 10 * 60 * 1000;
  const ISO_UTC_RE = /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$/;
  const SERVICE_ID_RE = /^[a-z0-9][a-z0-9._-]{0,63}$/;

  const main = document.querySelector('main.status-page');
  if (!main) return;

  const lang = main.dataset.lang || 'en';
  const i18nNode = document.getElementById('status-i18n');
  let T = {};
  try { T = i18nNode ? JSON.parse(i18nNode.textContent) : {}; } catch { T = {}; }

  const fmt = (tpl, vars) => String(tpl || '').replace(/\{(\w+)\}/g, (_, k) => (k in vars ? String(vars[k]) : ''));
  const fmtNum = n => {
    try { return new Intl.NumberFormat(lang).format(n); } catch { return String(n); }
  };
  const isPlainObj = v => Boolean(v) && typeof v === 'object' && !Array.isArray(v);
  const isCount = v => Number.isInteger(v) && v >= 0 && v <= MAX_COUNT;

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

  const pluralRules = (() => {
    try { return new Intl.PluralRules(lang); } catch { return null; }
  })();

  const pluralKey = (n, base) => {
    if (!pluralRules) return n === 1 ? `${base}_one` : `${base}_many`;
    const cat = pluralRules.select(n);
    if (cat === 'one') return `${base}_one`;
    if (cat === 'two') return T[`${base}_two`] ? `${base}_two` : `${base}_few`;
    if (cat === 'few') return `${base}_few`;
    return `${base}_many`;
  };

  const relativeTime = (ts, nowMs) => {
    if (!Number.isFinite(ts)) return '';
    const diffSec = Math.max(0, Math.floor((nowMs - ts) / 1000));
    if (diffSec < 60) return T.just_now || 'just now';
    const min = Math.floor(diffSec / 60);
    if (min < 60) return fmt(T[pluralKey(min, 'min')] || '{n} minutes ago', { n: fmtNum(min) });
    const hours = Math.floor(min / 60);
    if (hours < 24) return fmt(T[pluralKey(hours, 'hour')] || '{n} hours ago', { n: fmtNum(hours) });
    const days = Math.floor(hours / 24);
    return fmt(T[pluralKey(days, 'day')] || '{n} days ago', { n: fmtNum(days) });
  };

  const utcFormatter = (() => {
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

  const utcDayFormatter = (() => {
    try {
      return new Intl.DateTimeFormat(lang, { month: 'short', day: 'numeric', timeZone: 'UTC' });
    } catch {
      return null;
    }
  })();

  const formatUtc = ts => {
    if (!Number.isFinite(ts)) return '';
    const d = new Date(ts);
    if (utcFormatter) {
      try { return utcFormatter.format(d); } catch { /* fallback below */ }
    }
    const pad = v => String(v).padStart(2, '0');
    return `${d.getUTCFullYear()}-${pad(d.getUTCMonth() + 1)}-${pad(d.getUTCDate())} ${pad(d.getUTCHours())}:${pad(d.getUTCMinutes())} UTC`;
  };

  const formatUtcDay = ts => {
    if (!Number.isFinite(ts)) return '';
    const d = new Date(ts);
    if (utcDayFormatter) {
      try { return utcDayFormatter.format(d); } catch { /* fallback below */ }
    }
    const pad = v => String(v).padStart(2, '0');
    return `${pad(d.getUTCMonth() + 1)}-${pad(d.getUTCDate())}`;
  };

  const parseStrictIso = value => {
    if (typeof value !== 'string' || !ISO_UTC_RE.test(value)) return null;
    const ts = Date.parse(value);
    if (!Number.isFinite(ts)) return null;
    if (new Date(ts).toISOString() !== value.replace('Z', '.000Z')) return null;
    return ts;
  };

  const parseDateHeader = res => {
    try {
      const raw = res && res.headers && typeof res.headers.get === 'function' ? res.headers.get('date') : null;
      if (!raw) return null;
      const ts = Date.parse(raw);
      return Number.isFinite(ts) && ts >= MIN_VALID_NOW_MS ? ts : null;
    } catch {
      return null;
    }
  };

  const validateCountries = (obj, maxTotal) => {
    if (!isPlainObj(obj)) return {};
    const out = {};
    for (const [k, v] of Object.entries(obj)) {
      const code = String(k).trim().toUpperCase();
      if (!/^[A-Z]{2}$/.test(code) || code === 'XX' || code === 'ZZ') continue;
      if (!isCount(v) || v > maxTotal) continue;
      if (v > 0) out[code] = v;
    }
    return out;
  };

  const validateFresh = (raw, nowMs) => {
    if (!isPlainObj(raw)) return null;
    if (Object.prototype.hasOwnProperty.call(raw, 'schema') && raw.schema !== 1) return null;
    const ts = parseStrictIso(raw.checked_at);
    if (ts === null || ts > nowMs + FUTURE_SLACK_MS) return null;
    if (!isCount(raw.asked) || !isCount(raw.opened) || !isCount(raw.answered) || !isCount(raw.published)) return null;
    if (raw.opened > raw.asked || raw.answered > raw.opened || raw.published > raw.answered) return null;
    const countries = validateCountries(raw.countries, raw.published);
    const proxies = isPlainObj(raw.proxies) ? validateProxies(raw.proxies, nowMs) : null;
    return {
      checked_at: raw.checked_at,
      ts,
      asked: raw.asked,
      opened: raw.opened,
      answered: raw.answered,
      published: raw.published,
      countries,
      countryCount: Object.keys(countries).length,
      proxies,
    };
  };

  const validateProxies = (raw, nowMs) => {
    if (!isPlainObj(raw)) return null;
    const ts = parseStrictIso(raw.checked_at);
    if (ts === null || ts > nowMs + FUTURE_SLACK_MS) return null;
    if (!isCount(raw.asked) || !isCount(raw.opened) || !isCount(raw.answered) || !isCount(raw.published)) return null;
    if (raw.opened > raw.asked || raw.answered > raw.opened || raw.published > raw.answered) return null;
    return { checked_at: raw.checked_at, ts, published: raw.published };
  };

  const validateSurvival = raw => {
    if (!isPlainObj(raw)) return null;
    const { tested, alive } = raw;
    if (!isCount(tested) || !isCount(alive) || tested <= 0 || alive > tested) return null;
    return { tested, alive, pct: Math.round((100 * alive) / tested) };
  };

  const validateHistory = (raw, nowMs) => {
    if (!isPlainObj(raw)) return null;
    if (Object.prototype.hasOwnProperty.call(raw, 'schema') && raw.schema !== 1) return null;
    if (!Array.isArray(raw.rows)) return null;
    const byTs = new Map();
    for (const item of raw.rows) {
      if (!isPlainObj(item)) continue;
      const ts = parseStrictIso(item.t);
      if (ts === null || ts > nowMs + FUTURE_SLACK_MS) continue;
      if (!isCount(item.servers)) continue;
      const proxies = isCount(item.proxies) ? item.proxies : null;
      const survival = validateSurvival(item.survival);
      byTs.set(ts, { t: item.t, ts, servers: item.servers, proxies, survival });
    }
    const rows = [...byTs.values()].sort((a, b) => a.ts - b.ts);
    return rows.length ? { rows } : null;
  };

  const validateOpens = (raw, nowMs) => {
    if (!isPlainObj(raw)) return null;
    if (!Number.isInteger(raw.schema) || raw.schema !== 1) return null;
    const ts = parseStrictIso(raw.checked_at);
    if (ts === null || ts > nowMs + FUTURE_SLACK_MS || nowMs - ts >= OPENS_MAX_AGE_MS) return null;
    if (!Array.isArray(raw.services) || !isPlainObj(raw.countries)) return null;

    const services = [];
    const seen = new Set();
    for (const item of raw.services) {
      if (services.length >= OPENS_MAX_SERVICES) break;
      if (!isPlainObj(item)) continue;
      const id = typeof item.id === 'string' ? item.id : '';
      const name = typeof item.name === 'string' ? item.name.trim() : '';
      if (!SERVICE_ID_RE.test(id) || seen.has(id) || !name || name.length > 64) continue;
      seen.add(id);
      services.push({ id, name, openCodes: new Set(), refusedCodes: new Set() });
    }
    if (!services.length) return null;

    for (const [rawCode, stats] of Object.entries(raw.countries)) {
      const code = String(rawCode).trim().toUpperCase();
      if (!/^[A-Z]{2}$/.test(code) || code === 'XX' || code === 'ZZ' || !isPlainObj(stats)) continue;
      for (const svc of services) {
        if (!Object.prototype.hasOwnProperty.call(stats, svc.id)) continue;
        const cell = stats[svc.id];
        if (!isPlainObj(cell)) continue;
        const { asked, opened, refused } = cell;
        if (!isCount(asked) || !isCount(opened) || !isCount(refused)) continue;
        if (asked <= 0 || opened + refused > asked) continue;
        if (opened > 0) {
          svc.openCodes.add(code);
          svc.refusedCodes.delete(code);
        } else if (refused > 0 && !svc.openCodes.has(code)) {
          svc.refusedCodes.add(code);
        }
      }
    }

    const out = services
      .map(svc => {
        const openCount = svc.openCodes.size;
        const totalCount = openCount + svc.refusedCodes.size;
        return { id: svc.id, name: svc.name, openCount, totalCount };
      })
      .filter(svc => svc.totalCount > 0);
    return out.length ? { checked_at: raw.checked_at, ts, services: out } : null;
  };

  const medianOf = nums => {
    if (!nums.length) return null;
    const sorted = [...nums].sort((a, b) => a - b);
    const mid = Math.floor(sorted.length / 2);
    return sorted.length % 2 === 1 ? sorted[mid] : Math.round((sorted[mid - 1] + sorted[mid]) / 2);
  };

  async function fetchJsonWithTimeout(url, ms = FETCH_TIMEOUT_MS) {
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), ms);
    try {
      const res = await fetch(url, { cache: 'no-store', signal: controller.signal });
      if (!res.ok) throw new Error('bad_response');
      const serverNow = parseDateHeader(res);
      if (!res.body || typeof res.body.getReader !== 'function') {
        const rawText = await res.text();
        const byteLen = typeof TextEncoder === 'function' ? new TextEncoder().encode(rawText).byteLength : rawText.length;
        if (byteLen > MAX_BYTES) throw new Error('too_large');
        return { raw: JSON.parse(rawText), serverNow };
      }
      const reader = res.body.getReader();
      const decoder = new TextDecoder();
      let text = '';
      let left = MAX_BYTES;
      for (;;) {
        const { done, value } = await reader.read();
        if (done) return { raw: JSON.parse(text + decoder.decode()), serverNow };
        left -= value.byteLength;
        if (left < 0) throw new Error('too_large');
        text += decoder.decode(value, { stream: true });
      }
    } finally {
      clearTimeout(timer);
      controller.abort();
    }
  }

  async function fetchRawFromMirror(filename, index) {
    try {
      const { raw, serverNow } = await fetchJsonWithTimeout(BASES[index] + filename);
      return { raw, serverNow, mirrorIndex: index };
    } catch {
      return null;
    }
  }

  async function fetchRawWithFallback(filename) {
    for (let i = 0; i < BASES.length; i += 1) {
      const res = await fetchRawFromMirror(filename, i);
      if (res) return res;
    }
    return null;
  }

  async function validateOrFallback(filename, initial, validator, nowMs) {
    let cur = initial;
    if (cur) {
      const refNow = cur.serverNow ?? nowMs;
      const data = validator(cur.raw, refNow);
      if (data) return { data, serverNow: cur.serverNow };
      if (cur.mirrorIndex === 0 && BASES.length > 1) {
        cur = await fetchRawFromMirror(filename, 1);
        if (cur) {
          const data2 = validator(cur.raw, cur.serverNow ?? nowMs);
          if (data2) return { data: data2, serverNow: cur.serverNow };
        }
      }
    }
    return null;
  }

  const computeState = (fresh, hist, nowMs) => {
    const last24 = hist ? hist.rows.slice(-24).map(r => r.servers) : [];
    const median24 = medianOf(last24);
    if (!fresh) {
      return { state: 'unknown', reason: 'offline', median24, ageMs: null };
    }
    const ageMs = Math.max(0, nowMs - fresh.ts);
    if (ageMs > WARN_MAX_AGE_MS) {
      return { state: 'unknown', reason: 'stale', median24, ageMs };
    }
    const lowCount = median24 !== null && fresh.published < median24 / 2;
    if (ageMs < GREEN_MAX_AGE_MS && fresh.published > 0 && !lowCount) {
      return { state: 'ok', reason: 'ok', median24, ageMs };
    }
    if (ageMs >= GREEN_MAX_AGE_MS) {
      return { state: 'warn', reason: 'old', median24, ageMs };
    }
    return { state: 'warn', reason: 'low', median24, ageMs };
  };

  const setHidden = (node, hidden) => {
    if (node) node.hidden = Boolean(hidden);
  };

  const renderVerdict = (verdict, fresh, nowMs) => {
    const box = document.getElementById('st-verdict');
    const lamp = document.getElementById('st-lamp');
    const sentence = document.getElementById('st-sentence');
    const detail = document.getElementById('st-detail');
    if (box) {
      box.classList.remove('is-loading', 'is-ok', 'is-warn', 'is-unknown');
      box.classList.add(`is-${verdict.state}`);
    }
    if (lamp) {
      lamp.classList.remove('is-ok', 'is-warn');
      if (verdict.state === 'ok') lamp.classList.add('is-ok');
      else if (verdict.state === 'warn') lamp.classList.add('is-warn');
    }
    const when = fresh ? relativeTime(fresh.ts, nowMs) : '';
    const countText = fresh ? fmtNum(fresh.published) : '';
    if (verdict.state === 'ok') {
      if (sentence) sentence.textContent = fmt(T.state_ok || 'Free servers are working. {n} answered {when}', { n: countText, when });
      if (detail) {
        detail.textContent = '';
        setHidden(detail, true);
      }
    } else if (verdict.state === 'warn') {
      if (sentence) sentence.textContent = T.state_warn || 'Working, but fewer than usual today';
      if (detail) {
        if (verdict.reason === 'low' && verdict.median24 !== null) {
          detail.textContent = fmt(T.state_warn_low || '{n} answered {when}. Usual median: {median}.', {
            n: countText,
            when,
            median: fmtNum(verdict.median24),
          });
        } else if (verdict.reason === 'low') {
          detail.textContent = `${countText} · ${when}`;
        } else {
          detail.textContent = fmt(T.state_warn_old || '{n} answered {when}. No newer check has arrived yet.', {
            n: countText,
            when,
          });
        }
        setHidden(detail, false);
      }
    } else {
      if (sentence) sentence.textContent = T.state_unknown || 'No fresh data';
      if (detail) {
        if (verdict.reason === 'stale' && fresh) {
          detail.textContent = fmt(T.state_stale_note || 'The newest check we could read is from {when}.', { when });
        } else {
          detail.textContent = T.state_offline_note || 'GitHub may be blocked on your network. The app checks servers differently.';
        }
        setHidden(detail, false);
      }
    }
  };

  const renderNumbers = (fresh, proxies) => {
    const wrap = document.getElementById('st-numbers');
    if (!fresh && !proxies) {
      setHidden(wrap, true);
      return;
    }
    const serversEl = document.getElementById('st-stat-servers');
    const askedEl = document.getElementById('st-stat-asked');
    const countriesEl = document.getElementById('st-stat-countries');
    const proxiesEl = document.getElementById('st-stat-proxies');
    const checkedEl = document.getElementById('st-checked-time');
    const unavailable = T.stat_unavailable || 'No data';

    if (serversEl) serversEl.textContent = fresh ? fmtNum(fresh.published) : unavailable;
    if (askedEl) {
      if (fresh && fresh.asked > 0) {
        askedEl.textContent = fmt(T.stat_asked || 'of {asked} checked', { asked: fmtNum(fresh.asked) });
        setHidden(askedEl, false);
      } else {
        askedEl.textContent = '';
        setHidden(askedEl, true);
      }
    }
    if (countriesEl) countriesEl.textContent = fresh ? fmtNum(fresh.countryCount) : unavailable;
    if (proxiesEl) proxiesEl.textContent = proxies ? fmtNum(proxies.published) : unavailable;
    if (checkedEl) {
      if (fresh) {
        checkedEl.textContent = formatUtc(fresh.ts);
        checkedEl.setAttribute('datetime', fresh.checked_at);
      } else if (proxies) {
        checkedEl.textContent = formatUtc(proxies.ts);
        checkedEl.setAttribute('datetime', proxies.checked_at);
      } else {
        checkedEl.textContent = unavailable;
        checkedEl.removeAttribute('datetime');
      }
    }
    setHidden(wrap, false);
  };

  const renderHistory = (hist, median24, nowMs) => {
    const frame = document.getElementById('st-bars-frame');
    const list = document.getElementById('st-bars');
    const axisStart = document.getElementById('st-axis-start');
    const axisEnd = document.getElementById('st-axis-end');
    const summaryEl = document.getElementById('st-history-summary');
    const survivalEl = document.getElementById('st-history-survival');
    const emptyEl = document.getElementById('st-history-empty');

    const cutoff = nowMs - 7 * DAY_MS;
    const rows = hist ? hist.rows.filter(r => r.ts >= cutoff && r.ts <= nowMs + FUTURE_SLACK_MS) : [];
    if (!rows.length) {
      setHidden(frame, true);
      setHidden(summaryEl, true);
      setHidden(survivalEl, true);
      setHidden(emptyEl, false);
      return;
    }

    let maxServers = 1;
    let minServers = rows[0].servers;
    for (const row of rows) {
      if (row.servers > maxServers) maxServers = row.servers;
      if (row.servers < minServers) minServers = row.servers;
    }
    const threshold = median24 !== null ? median24 / 2 : 0;

    if (list) {
      const items = rows.map(row => {
        const pct = row.servers > 0 ? Math.max(6, Math.round((row.servers / maxServers) * 100)) : 4;
        const cls = row.servers === 0 ? 'st-bar is-empty' : (median24 !== null && row.servers < threshold ? 'st-bar is-warn' : 'st-bar');
        const label = row.proxies !== null
          ? fmt(T.history_bar_sr_proxies || '{time}: {servers} VPN servers, {proxies} proxies', {
            time: formatUtc(row.ts),
            servers: fmtNum(row.servers),
            proxies: fmtNum(row.proxies),
          })
          : fmt(T.history_bar_sr || '{time}: {servers} VPN servers', {
            time: formatUtc(row.ts),
            servers: fmtNum(row.servers),
          });
        const li = el('li', { class: cls, title: label });
        const fill = el('span', { class: 'st-bar-fill', 'aria-hidden': 'true' });
        fill.setAttribute('style', `height:${pct}%`);
        const sr = el('span', { class: 'site-hidden' }, label);
        li.append(fill, sr);
        return li;
      });
      list.replaceChildren(...items);
    }
    if (axisStart) axisStart.textContent = formatUtcDay(rows[0].ts);
    if (axisEnd) axisEnd.textContent = formatUtcDay(rows[rows.length - 1].ts);
    if (summaryEl) {
      summaryEl.textContent = fmt(T.history_summary || '{checks} checks in the last 7 days: from {min} to {max} VPN servers, usual median {median}', {
        checks: fmtNum(rows.length),
        min: fmtNum(minServers),
        max: fmtNum(maxServers),
        median: median24 !== null ? fmtNum(median24) : '-',
      });
      setHidden(summaryEl, false);
    }
    const lastSurvival = [...rows].reverse().find(r => r.survival);
    if (survivalEl) {
      if (lastSurvival && lastSurvival.survival) {
        survivalEl.textContent = fmt(T.history_survival || 'Survival after 3 hours: {alive} of {tested} ({pct}%)', {
          alive: fmtNum(lastSurvival.survival.alive),
          tested: fmtNum(lastSurvival.survival.tested),
          pct: fmtNum(lastSurvival.survival.pct),
        });
        setHidden(survivalEl, false);
      } else {
        setHidden(survivalEl, true);
      }
    }
    setHidden(emptyEl, true);
    setHidden(frame, false);
  };

  const renderOpens = opens => {
    const list = document.getElementById('st-services');
    const emptyEl = document.getElementById('st-opens-empty');
    if (!opens || !opens.services.length) {
      if (list) list.replaceChildren();
      setHidden(list, true);
      setHidden(emptyEl, false);
      return;
    }
    if (list) {
      const items = opens.services.map(svc => {
        const li = el('li', { class: svc.openCount > 0 ? 'st-service' : 'st-service is-none' });
        const head = el('div', { class: 'st-service-head' });
        head.append(el('span', { class: 'st-service-dot', 'aria-hidden': 'true' }), el('bdi', null, svc.name));
        const text = svc.openCount > 0
          ? fmt(T.opens_of || 'Opens in {open} of {total} countries', { open: fmtNum(svc.openCount), total: fmtNum(svc.totalCount) })
          : fmt(T.opens_zero || 'Did not open in {total} checked countries', { total: fmtNum(svc.totalCount) });
        const count = el('span', { class: 'st-service-count' });
        count.append(el('bdi', null, text));
        li.append(head, count);
        return li;
      });
      list.replaceChildren(...items);
    }
    setHidden(emptyEl, true);
    setHidden(list, false);
  };

  async function loadAll() {
    const btn = document.getElementById('st-refresh');
    if (btn) btn.disabled = true;
    const localNow = Date.now();
    let bestServerNow = null;

    try {
      const [freshRaw, histRaw, opensRaw, proxiesRaw] = await Promise.all([
        fetchRawWithFallback('fresh.json'),
        fetchRawWithFallback('history.json'),
        fetchRawWithFallback('opens.json'),
        fetchRawWithFallback('proxies.json'),
      ]);
      for (const res of [freshRaw, histRaw, opensRaw, proxiesRaw]) {
        if (res && res.serverNow !== null && (bestServerNow === null || res.serverNow > bestServerNow)) {
          bestServerNow = res.serverNow;
        }
      }
      const nowMs = bestServerNow ?? localNow;
      const validateOpensAllowStale = (raw, refNow) => {
        if (!isPlainObj(raw) || !Number.isInteger(raw.schema) || raw.schema !== 1) return null;
        const ts = parseStrictIso(raw.checked_at);
        if (ts === null || ts > refNow + FUTURE_SLACK_MS) return null;
        if (refNow - ts >= OPENS_MAX_AGE_MS) return { stale: true, ts, services: [] };
        return validateOpens(raw, refNow);
      };
      const [freshRes, histRes, opensRes, proxiesRes] = await Promise.all([
        validateOrFallback('fresh.json', freshRaw, validateFresh, nowMs),
        validateOrFallback('history.json', histRaw, validateHistory, nowMs),
        validateOrFallback('opens.json', opensRaw, validateOpensAllowStale, nowMs),
        validateOrFallback('proxies.json', proxiesRaw, validateProxies, nowMs),
      ]);
      const fresh = freshRes ? freshRes.data : null;
      const hist = histRes ? histRes.data : null;
      const opens = opensRes && !opensRes.data.stale && nowMs - opensRes.data.ts < OPENS_MAX_AGE_MS ? opensRes.data : null;
      const proxies = (proxiesRes ? proxiesRes.data : null) || (fresh ? fresh.proxies : null);

      const verdict = computeState(fresh, hist, nowMs);
      renderVerdict(verdict, fresh, nowMs);
      renderNumbers(fresh, proxies);
      renderHistory(hist, verdict.median24, nowMs);
      renderOpens(opens);
    } finally {
      if (btn) btn.disabled = false;
    }
  }

  const refreshBtn = document.getElementById('st-refresh');
  if (refreshBtn) refreshBtn.addEventListener('click', () => { loadAll(); });
  loadAll();
})();
