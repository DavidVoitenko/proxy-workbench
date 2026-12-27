(() => {
  'use strict';

  const get = name => document.getElementById('tg-' + name);
  const status = get('status');
  const limit = 32 * 1024;

  function publicAddress(ip) {
    if (typeof ip !== 'string' || ip.length > 15) return false;
    const parts = ip.split('.');
    if (parts.length !== 4 || !parts.every(n => /^(0|[1-9]\d{0,2})$/.test(n) && +n <= 255)) return false;
    const [a, b, c] = parts.map(Number);
    return a > 0 && a < 224 && a !== 10 && a !== 127 &&
      !(a === 100 && b >= 64 && b < 128) && !(a === 169 && b === 254) &&
      !(a === 172 && b >= 16 && b < 32) && !(a === 192 && (b === 168 || (b === 0 && (c === 0 || c === 2)))) &&
      !(a === 198 && (b === 18 || b === 19 || (b === 51 && c === 100))) && !(a === 203 && b === 0 && c === 113);
  }

  function validSecret(value) {
    if (typeof value !== 'string') return false;
    if (/^(dd)?[0-9a-f]{32}$/.test(value)) return true;
    // The publisher uses unpadded Base64URL for the ee form.
    if (!/^[\w-]{24,266}$/.test(value)) return false;
    try {
      const encoded = value.replace(/-/g, '+').replace(/_/g, '/');
      const raw = atob(encoded);
      return raw.charCodeAt(0) === 238 && btoa(raw).replace(/=+$/, '') === encoded &&
        raw.slice(17).split('.').every(s => /^[a-z0-9_](?:[a-z0-9_-]{0,61}[a-z0-9_])?$/i.test(s));
    } catch {
      return false;
    }
  }

  function valid(row) {
    const ms = n => Number.isInteger(n) && n > 0 && n <= 60000;
    return row && publicAddress(row.server) && Number.isInteger(row.port) && row.port >= 1 && row.port <= 65535 &&
      ms(row.first_ms) && ms(row.second_ms) && row.latency_ms === Math.max(row.first_ms, row.second_ms) &&
      ((row.kind === 'socks5' && !('secret' in row)) || (row.kind === 'mtproto' && validSecret(row.secret)));
  }

  async function snapshot() {
    const controller = new AbortController();
    const stop = () => controller.abort();
    const timer = setTimeout(stop, 8000);
    window.addEventListener?.('pagehide', stop);
    try {
      const response = await fetch(get('json').href, {
        signal: controller.signal, credentials: 'omit', cache: 'no-store', redirect: 'error', referrerPolicy: 'no-referrer'
      });
      if (response.status !== 200 || !response.body) throw new Error('unavailable');
      const reader = response.body.getReader();
      const bytes = new Uint8Array(limit);
      let offset = 0;
      try {
        for (;;) {
          const {value, done} = await reader.read();
          if (done) break;
          if (offset + value.byteLength > limit) {
            reader.cancel().catch(() => {});
            throw new Error('too large');
          }
          bytes.set(value, offset);
          offset += value.byteLength;
        }
      } finally {
        reader.releaseLock();
      }
      const doc = JSON.parse(new TextDecoder('utf-8', {fatal: true}).decode(bytes.subarray(0, offset)));
      if (doc?.schema !== 1 || !Array.isArray(doc.proxies) || doc.proxies.length > 20 ||
          typeof doc.checked_at !== 'string' || !/^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$/.test(doc.checked_at) ||
          new Date(doc.checked_at).toISOString() !== doc.checked_at.replace('Z', '.000Z') ||
          Date.parse(doc.checked_at) > Date.now() + 300000) throw new Error('invalid list');
      const sorted = doc.proxies.filter(valid).sort((a, b) =>
        a.latency_ms - b.latency_ms || a.first_ms + a.second_ms - b.first_ms - b.second_ms);
      const rows = sorted.filter((row, index) => sorted.findIndex(p => p.server === row.server) === index);
      if (doc.proxies.length && !rows.length) throw new Error('invalid proxies');
      return {rows, time: new Date(doc.checked_at)};
    } finally {
      clearTimeout(timer);
      window.removeEventListener?.('pagehide', stop);
      controller.abort();
    }
  }

  function show(rows, index) {
    const row = rows[index];
    const mt = row.kind === 'mtproto';
    const query = new URLSearchParams({server: row.server, port: row.port});
    if (mt) query.set('secret', row.secret);
    const path = (mt ? 'proxy?' : 'socks?') + query;
    get('open').href = 'tg://' + path;
    get('web').href = 'https://t.me/' + path;
    get('kind').textContent = mt ? 'MTProto' : 'SOCKS5';
    get('promo').hidden = !mt;
    get('address').textContent = row.server + ':' + row.port;
    get('delay').textContent = row.latency_ms;
    get('count').textContent = (index + 1) + ' / ' + rows.length;
    get('more').hidden = rows.length < 2;
    get('next').onclick = () => show(rows, (index + 1) % rows.length);
    const best = Math.min(3, rows.length);
    get('best').hidden = best < 2 || index >= best;
    if (!get('best').hidden) {
      get('step').textContent = (index + 1) + ' / ' + best;
      get('add').onclick = () => {
        // Each handoff to the app needs a separate user gesture.
        window.location.assign('tg://' + path);
        if (index + 1 < best) show(rows, index + 1);
        else get('best').hidden = true;
      };
    }
    get('result').hidden = get('options').hidden = false;
  }

  async function load() {
    get('failed').hidden = get('check').hidden = get('old').hidden = true;
    status.textContent = status.dataset.loading;
    try {
      const {rows, time} = await snapshot();
      get('time').dateTime = time.toISOString();
      get('time').textContent = time.toLocaleString(document.documentElement.lang);
      get('check').hidden = false;
      get('old').hidden = Date.now() - time <= 6 * 3600000;
      if (rows.length) {
        show(rows, 0);
        status.hidden = true;
        return;
      }
      status.textContent = status.dataset.empty;
    } catch {
      status.textContent = status.dataset.error;
    }
    get('failed').hidden = false;
  }

  get('retry').onclick = load;
  load();
})();
