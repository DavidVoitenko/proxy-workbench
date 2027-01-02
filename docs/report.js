(() => {
  'use strict';

  const link = document.querySelector('#report-link');
  const status = document.querySelector('#report-status');
  const lang = document.documentElement.lang;
  const number = new Intl.NumberFormat(lang);
  const day = 86400000;
  const count = (n, max = 1000000) => Number.isInteger(n) && n >= 0 && n <= max;
  const timestamp = t => {
    if (typeof t !== 'string' || !/^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$/.test(t)) return NaN;
    const ms = Date.parse(t);
    return Number.isFinite(ms) && new Date(ms).toISOString() === t.replace('Z', '.000Z') ? ms : NaN;
  };
  const time = (t, dateOnly = false) => {
    const node = document.createElement('time');
    node.dateTime = t;
    const opts = dateOnly
      ? { dateStyle: 'medium', timeZone: 'UTC' }
      : { dateStyle: 'medium', timeStyle: 'short', timeZone: 'UTC' };
    node.textContent = new Date(dateOnly ? t + 'T00:00:00Z' : t).toLocaleString(lang, opts) + ' UTC';
    return node;
  };
  const isoDate = d => {
    if (typeof d !== 'string' || !/^\d{4}-\d\d-\d\d$/.test(d)) return NaN;
    const ms = Date.parse(d + 'T00:00:00Z');
    return Number.isFinite(ms) && new Date(ms).toISOString().slice(0, 10) === d ? ms : NaN;
  };
  const parseDownloads = (raw, now) => {
    if (!raw || typeof raw !== 'object' || Array.isArray(raw)) return null;
    const countKeys = ['count', 'per_day', 'daily', 'today', 'day', 'value', 'total'];
    const dateKeys = ['date', 'day', 'checked_at', 'updated_at', 'at', 't'];
    let value;
    for (const k of countKeys) {
      if (Object.hasOwn(raw, k) && count(raw[k], 10000000)) { value = raw[k]; break; }
    }
    if (value === undefined) return null;
    const floor = Date.UTC(2020, 0, 1);
    const ceil = now + day;
    for (const k of dateKeys) {
      if (!Object.hasOwn(raw, k) || typeof raw[k] !== 'string') continue;
      const d = raw[k];
      const msDay = isoDate(d);
      if (Number.isFinite(msDay) && msDay >= floor && msDay <= ceil) {
        return { value, stamp: d, dateOnly: true };
      }
      const msTs = timestamp(d);
      if (Number.isFinite(msTs) && msTs >= floor && msTs <= ceil) {
        return { value, stamp: d, dateOnly: false };
      }
    }
    return null;
  };
  // fresh_report.py attaches the list count to each completed UTC day.
  const listDownloads = (rows, ts) => {
    const today = Math.floor(ts / day) * day;
    let latest = today - 400 * day;
    let result = null;
    for (const row of rows) {
      const at = timestamp(row?.t);
      const value = row?.jsdelivr?.downloads;
      if (at > latest && at < today && count(value, 1000000000)) {
        latest = at;
        result = { value, stamp: row.t.slice(0, 10), dateOnly: true };
      }
    }
    return result;
  };
  const put = (field, n) => {
    const node = document.querySelector(`[data-count="${field}"]`);
    node.textContent = number.format(n);
    node.parentElement.hidden = false;
  };
  const draw = (svg, tag, attrs, text) => {
    const node = document.createElementNS('http://www.w3.org/2000/svg', tag);
    for (const [k, v] of Object.entries(attrs)) node.setAttribute(k, v);
    if (text !== undefined) node.textContent = text;
    svg.append(node);
  };
  const label = (svg, x, y, text, anchor = 'middle') => draw(svg, 'text', { x, y, 'text-anchor': anchor }, text);

  // `watched`: hours since the first row. Nobody can be seen to live longer than the robot has looked.
  function lifeChart(life, watched) {
    if (!life || !count(life.sample, 12000) || !life.sample ||
        !Number.isFinite(life.median_h) || life.median_h < 0 || life.median_h > 300000) return;
    const hours = [3, 24, 72].filter(h => h < watched || life[`over_${h}h`]);
    const sizes = hours.map(h => life[`over_${h}h`]);
    if (!sizes.length || !sizes.every((n, i) => count(n, i ? sizes[i - 1] : life.sample))) return;
    const svg = document.querySelector('#life svg');
    svg.setAttribute('viewBox', `0 0 360 ${22 + 50 * sizes.length}`);
    const words = sizes.map((n, i) => {
      const y = 24 + i * 50;
      const title = `${svg.dataset.prefix} ${hours[i]} ${svg.dataset.unit}`;
      label(svg, 16, y + 17, title, 'start');
      label(svg, 344, y + 17, number.format(n), 'end');
      draw(svg, 'rect', { x: 113, y, width: 166, height: 24, rx: 5, class: 'track' });
      draw(svg, 'rect', { x: 113, y, width: 166 * n / life.sample, height: 24, rx: 5 });
      return title + ': ' + number.format(n);
    });
    svg.setAttribute('aria-label', words.join(', '));
    put('sample', life.sample);
    put('median_h', life.median_h);
    svg.parentElement.hidden = false;
  }

  function dailyChart(rows, now) {
    const byDate = new Map();
    for (const row of rows) {
      if (timestamp(row?.t) <= now && count(row.tested) && row.tested && count(row.forged, row.tested)) {
        byDate.set(row.t.slice(0, 10), row.forged);
      }
    }
    const dates = Array.from({ length: 7 }, (_, i) => new Date(now - (6 - i) * day));
    const sizes = dates.map(date => byDate.get(date.toISOString().slice(0, 10)));
    if (sizes.every(n => n === undefined)) return;
    const max = Math.max(1, ...sizes.filter(n => n !== undefined));
    const svg = document.querySelector('#forgeries svg');
    const words = sizes.map((n, i) => {
      const x = 30 + 50 * i;
      const date = dates[i].toLocaleDateString(lang, { month: '2-digit', day: '2-digit', timeZone: 'UTC' });
      label(svg, x, 154, date);
      if (n === undefined) {
        label(svg, x, 123, '·');
        return date + ': ' + svg.dataset.missing;
      }
      const height = 94 * n / max;
      draw(svg, 'rect', { x: x - 14, y: 130 - height, width: 28, height, rx: 4 });
      label(svg, x, 121 - height, String(n));
      return date + ': ' + number.format(n);
    });
    svg.setAttribute('aria-label', words.join(', '));
    svg.parentElement.hidden = false;
  }

  async function load() {
    const controller = typeof AbortController === 'function' ? new AbortController() : null;
    const timer = controller ? setTimeout(() => controller.abort(), 8000) : null;
    let report;
    try {
      const options = { cache: 'no-store', credentials: 'omit', referrerPolicy: 'no-referrer' };
      if (controller) options.signal = controller.signal;
      const response = await fetch(link ? link.dataset.file : document.querySelector('#report-file').href, options);
      if (response.status !== 200 || !response.body) throw Error();
      // Apply the publisher's size limit to the decoded stream, including chunked replies.
      let remaining = 1000000;
      const limited = response.body.pipeThrough(new TransformStream({
        transform(chunk, streamController) {
          remaining -= chunk.byteLength;
          if (remaining < 0) throw Error();
          streamController.enqueue(chunk);
        },
      }));
      report = await new Response(limited).json();
    } finally {
      if (timer !== null) clearTimeout(timer);
      if (controller) controller.abort();
    }
    if (report?.schema !== 1 || !Array.isArray(report.rows) || report.rows.length > 400) throw Error();
    const row = report.rows.at(-1);
    const ts = timestamp(row?.t);
    const now = Date.now();
    if (!(ts <= now + 300000 && ts > now - day)) throw Error();
    const today = row.t.slice(0, 10) === new Date(now).toISOString().slice(0, 10);
    const batch = today && count(row.tested) && row.tested > 0 && count(row.forged, row.tested);
    if (link) {
      if (batch) link.textContent = link.dataset.dropped + ' · ' + number.format(row.forged);
      return;
    }

    for (const key of ['servers', 'proxies']) {
      if (count(row[key], 12000)) put(key, row[key]);
    }
    if (batch) {
      put('tested', row.tested);
      put('forged', row.forged);
    }
    document.querySelector('.report-totals').hidden = !document.querySelector('.report-totals div:not([hidden])');
    let firstTs = NaN;
    for (const item of report.rows) {
      const at = timestamp(item?.t);
      if (Number.isFinite(at)) { firstTs = at; break; }
    }
    lifeChart(row.life, Number.isFinite(firstTs) ? (ts - firstTs) / 3600000 : 0);
    dailyChart(report.rows, now);
    for (const service of ['chatgpt', 'claude', 'gemini', 'copilot', 'instagram', 'reddit', 'google_search']) {
      if (count(row.opens?.[service], 250)) {
        put(service, row.opens[service]);
        document.querySelector('#services').hidden = false;
      }
    }
    const check = row.connect;
    if (check && count(check.total) && check.total && count(check.opened_any, check.total) &&
        count(check.per_100, 100) && timestamp(check.checked_at) <= ts && timestamp(check.checked_at) > now - 2 * day) {
      for (const key of ['per_100', 'opened_any', 'total']) put(key, check[key]);
      document.querySelector('#connect time').replaceWith(time(check.checked_at));
      document.querySelector('#connect').hidden = false;
    }
    const list = listDownloads(report.rows, ts);
    const dl = list ?? parseDownloads(row.downloads ?? report.downloads, now);
    if (dl) {
      put('downloads', dl.value);
      document.querySelector(list ? '#list-downloads' : '#release-downloads').hidden = false;
      document.querySelector('#downloads time').replaceWith(time(dl.stamp, dl.dateOnly));
      document.querySelector('#downloads').hidden = false;
    }
    const cards = [...document.querySelectorAll('.report-grid > .card')];
    for (const card of cards) card.classList.remove('is-wide');
    const visibleCards = cards.filter(card => !card.hidden);
    if (visibleCards.length % 2 === 1) visibleCards.at(-1).classList.add('is-wide');
    if (!document.querySelector('#report-data > dl:not([hidden]), .report-grid section:not([hidden])')) throw Error();
    const lamp = document.createElement('i');
    lamp.className = 'lamp is-on';
    lamp.setAttribute('aria-hidden', 'true');
    status.replaceChildren(lamp, status.dataset.updated + ' ', time(row.t));
    document.querySelector('#report-data').hidden = false;
  }

  load().catch(() => {
    if (status) status.textContent = status.dataset.error;
  });
})();
