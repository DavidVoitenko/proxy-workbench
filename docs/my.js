(() => {
  'use strict';

  // The same public summaries and Cloudflare trace used by iphone.js and vpn-check.js.
  const isRegion = code => typeof code === 'string' && /^[A-Z]{2}$/.test(code) && !['XX', 'ZZ'].includes(code);
  const isCount = n => Number.isSafeInteger(n) && n >= 0 && n <= 1000000;
  const isTime = ms => Number.isSafeInteger(ms) && ms > 0 && ms <= Date.now() + 300000;

  function parseTrace(body) {
    if (typeof body !== 'string' || body.length > 16384) return null;
    const ips = body.match(/^ip=.*$/gm);
    const locations = body.match(/^loc=.*$/gm);
    if (ips?.length !== 1 || locations?.length !== 1) return null;
    const ip = ips[0].slice(3);
    const country = locations[0].slice(4).toUpperCase();
    if (!isRegion(country) || ip.length > 45 || !/^[0-9a-f:.]+$/i.test(ip)) return null;
    // The URL parser validates compressed IPv6 and canonicalizes it for comparison.
    try {
      if (ip.includes(':')) return { ip: new URL('https://[' + ip + ']/').hostname, country };
      if (/^(?:\d{1,3}\.){3}\d{1,3}$/.test(ip) && new URL('https://' + ip).hostname === ip) {
        return { ip, country };
      }
    } catch { /* Invalid address. */ }
    return null;
  }

  function summary(raw) {
    if (!isCount(raw?.published) || typeof raw.checked_at !== 'string'
        || !/^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$/.test(raw.checked_at)) return null;
    const time = Date.parse(raw.checked_at);
    if (!isTime(time) || new Date(time).toISOString().replace('.000Z', 'Z') !== raw.checked_at) return null;
    const profiles = raw.iphone_profiles;
    const singBox = isCount(profiles?.sing_box) ? profiles.sing_box : 0;
    const countries = {};
    if (singBox && Array.isArray(profiles.countries)) {
      for (const code of profiles.countries) {
        if (!isRegion(code)) continue;
        const count = raw.countries?.[code];
        if (isCount(count) && count > 0 && count <= raw.published) countries[code] = count;
      }
    }
    // Store only public counts for the countries with published profiles.
    return { published: raw.published, checked_at: raw.checked_at, countries,
      iphone_profiles: { sing_box: singBox, countries: Object.keys(countries) } };
  }

  function profile(base, code, list) {
    const all = code === 'ALL';
    if (!all && !(isRegion(code) && list?.countries[code])) return null;
    const url = base + (all ? 'iphone.json' : 'servers/' + code + '.json');
    const name = 'Proxy Workbench' + (all ? '' : ' ' + code);
    const href = 'sing-box://import-remote-profile?url=' + encodeURIComponent(url) + '#' + encodeURIComponent(name);
    return { url, href };
  }

  async function readText(url, bytes) {
    const controller = new AbortController();
    const stop = () => controller.abort();
    const timer = setTimeout(stop, 8000);
    window.addEventListener('pagehide', stop);
    try {
      const response = await fetch(url, {
        credentials: 'omit', cache: 'no-store', redirect: 'error',
        signal: controller.signal, referrerPolicy: 'no-referrer',
      });
      if (!response.ok || !response.body) throw new Error('No response');
      const reader = response.body.getReader();
      const decoder = new TextDecoder('utf-8', { fatal: true });
      let text = '';
      try {
        for (;;) {
          const { value, done } = await reader.read();
          if (done) return text + decoder.decode();
          bytes -= value.byteLength;
          if (bytes < 0) throw new Error('Too large');
          text += decoder.decode(value, { stream: true });
        }
      } finally {
        reader.releaseLock();
      }
    } finally {
      clearTimeout(timer);
      window.removeEventListener('pagehide', stop);
      controller.abort();
    }
  }

  const get = id => document.getElementById(id);
  const t = JSON.parse(get('my-text').textContent);
  const base = get('main').dataset.base;
  const lang = document.documentElement.lang;
  const dates = new Intl.DateTimeFormat(lang, { dateStyle: 'medium', timeStyle: 'short' });
  const names = Intl.DisplayNames && new Intl.DisplayNames([lang], { type: 'region' });
  const label = code => code === 'ALL' ? t.all : names?.of(code) || code;
  const choice = get('country');
  const save = get('save');
  const prefix = 'pw.my.';
  const snapshot = 'offline.' + lang;
  let list = null;
  let last = null;
  let previousIP = '';

  function read(key) {
    try { return localStorage.getItem(prefix + key); } catch { return null; }
  }

  function write(key, value) {
    try {
      if (value === null) localStorage.removeItem(prefix + key);
      else localStorage.setItem(prefix + key, value);
      return true;
    } catch {
      get('storage-error').hidden = false;
      return false;
    }
  }

  function remember() {
    if (save.checked && !save.disabled) write(snapshot, JSON.stringify({ last, list, profile: choice.value }));
  }

  function showResult() {
    if (!last) return;
    get('visible').hidden = false;
    get('status').textContent = label(last.country);
    get('observed').textContent = label(last.country);
    get('time').textContent = t.last.replace('{when}', dates.format(last.time));
  }

  function clearComparison() {
    get('compare').hidden = true;
    get('answer').textContent = '';
    for (const id of ['same', 'different']) get(id).setAttribute('aria-pressed', 'false');
  }

  for (const id of ['same', 'different']) {
    get(id).addEventListener('click', () => {
      for (const answer of ['same', 'different']) get(answer).setAttribute('aria-pressed', String(answer === id));
      get('answer').textContent = t[id];
    });
  }

  get('check').addEventListener('click', async () => {
    const button = get('check');
    button.disabled = true;
    button.textContent = t.checking;
    get('check-error').hidden = get('pending').hidden = true;
    clearComparison();
    try {
      const trace = parseTrace(await readText('https://www.cloudflare.com/cdn-cgi/trace', 16384));
      if (!trace) throw new Error('Bad trace');
      last = { country: trace.country, time: Date.now() };
      showResult();
      get('difference').textContent = previousIP ? (previousIP === trace.ip ? t.unchanged : t.changed) : '';
      previousIP = trace.ip;
      get('compare').hidden = false;
      remember();
      // If storage is unavailable we cannot honour a permanent dismissal.
      if (read('thanks') !== '1' && write('thanks', '1')) get('thanks').hidden = false;
    } catch {
      get('check-error').hidden = false;
    } finally {
      button.disabled = false;
      button.textContent = t.check;
    }
  });

  function selectProfile() {
    const code = choice.value;
    const selected = profile(base, code, list);
    get('country-name').textContent = label(code);
    get('address').textContent = selected?.url || t.missing;
    for (const link of document.querySelectorAll('.import')) {
      if (selected) link.href = selected.href;
      else link.removeAttribute('href');
      link.textContent = selected ? t.add + ' · ' + label(code) : t.missing;
    }
  }

  function showList(before = choice.value) {
    const codes = Object.keys(list.countries).sort((a, b) => label(a).localeCompare(label(b), lang));
    const options = [new Option(t.all, 'ALL')];
    for (const code of codes) options.push(new Option(label(code) + ' · ' + list.countries[code], code));
    // Never silently substitute the all-country subscription for a removed profile.
    if (isRegion(before) && !codes.includes(before)) options.push(new Option(label(before), before));
    choice.replaceChildren(...options);
    choice.value = before;
    choice.hidden = options.length === 1;
    get('list-note').hidden = codes.length > 0;
    get('list-note').textContent = t.no_countries;
    get('refresh').hidden = false;
    selectProfile();
    const checked = Date.parse(list.checked_at);
    get('count').textContent = t.stats.replace('{n}', list.published.toLocaleString(lang));
    get('checked').textContent = t.checked.replace('{when}', dates.format(checked));
    get('stale').hidden = Date.now() - checked < 86400000;
    get('stats').hidden = false;
  }

  choice.addEventListener('change', () => {
    selectProfile();
    remember();
  });
  async function load() {
    const button = get('refresh');
    button.disabled = true;
    button.textContent = t.updating;
    get('list-error').hidden = true;
    try {
      const fresh = summary(JSON.parse(await readText(base + 'fresh.json', 262144)));
      if (!fresh) throw new Error('Bad summary');
      list = fresh;
      showList();
      remember();
    } catch {
      get('list-note').hidden = !list || get('list-note').hidden;
      get('list-error').textContent = t.list_error;
      get('list-error').hidden = false;
    } finally {
      button.disabled = button.hidden = false;
      button.textContent = list ? t.refresh_again : t.refresh;
    }
  }
  get('refresh').addEventListener('click', load);

  // Opening the countries is the request for the list. The button is for another try and for an update.
  get('refresh').hidden = true;
  get('profiles').addEventListener('toggle', () => {
    if (get('profiles').open && !list && !get('refresh').disabled) load();
  });
  // A part that opens below the edge of a small screen would look as if nothing had happened.
  const still = matchMedia('(prefers-reduced-motion: reduce)');
  for (const part of document.querySelectorAll('details.panel')) {
    part.querySelector('summary').addEventListener('click', () => {
      if (!part.open) setTimeout(() => part.scrollIntoView({ behavior: still.matches ? 'auto' : 'smooth', block: 'start' }), 60);
    });
  }

  const power = get('power');
  const shortcut = get('use-shortcut');
  function setPower() {
    power.href = shortcut.checked ? power.dataset.run : '#setup';
    power.querySelector('span').textContent = shortcut.checked ? t.connect : t.setup;
  }
  shortcut.checked = read('shortcut') === '1';
  setPower();
  shortcut.addEventListener('change', () => {
    setPower();
    write('shortcut', shortcut.checked ? '1' : null);
    get('pending').hidden = true;
  });
  power.addEventListener('click', () => {
    if (!shortcut.checked) {
      get('setup').open = true;
      return;
    }
    clearComparison();
    get('pending').hidden = false;
  });
  document.querySelector('.to-home').addEventListener('click', () => { get('home').open = true; });
  get('dismiss').addEventListener('click', () => { get('thanks').hidden = true; });

  for (const button of document.querySelectorAll('.share')) {
    if (!navigator.share && navigator.clipboard) button.textContent = t.copy;
    button.addEventListener('click', async () => {
      const url = document.querySelector('link[rel=canonical]').href;
      const result = get('share-result');
      result.textContent = '';
      button.after(result);
      if (navigator.share) {
        try {
          await navigator.share({ title: 'Proxy Workbench', url });
          return;
        } catch (error) {
          if (error.name !== 'AbortError') result.textContent = url;
          return;
        }
      }
      try {
        await navigator.clipboard.writeText(url);
        result.textContent = t.copied;
      } catch {
        result.textContent = url;
      }
    });
  }

  function networkStatus() {
    get('offline').hidden = navigator.onLine;
    if (!navigator.onLine) clearComparison();
    if (list) get('stale').hidden = Date.now() - Date.parse(list.checked_at) < 86400000;
  }
  window.addEventListener('offline', networkStatus);
  window.addEventListener('online', networkStatus);
  document.addEventListener('visibilitychange', networkStatus);
  networkStatus();
  selectProfile();

  // An installed web app can have storage separate from Safari.
  const scope = new URL(lang === 'ru' ? 'my.ru.html' : 'my.html', location.href).href;
  const worker = new URL('my-sw.js', scope).href;
  const cachePrefix = 'pw-my-' + lang + '-';
  const saved = get('saved');
  async function registration() {
    const found = await navigator.serviceWorker.getRegistration(scope);
    return found?.scope === scope && found.active?.scriptURL === worker ? found : null;
  }

  async function restore() {
    save.disabled = true;
    try {
      save.checked = Boolean(await registration());
      if (!save.checked) return;
      saved.textContent = t.saved;
      const raw = read(snapshot);
      if (!raw || raw.length > 32768) return;
      const data = JSON.parse(raw);
      if (!last && isRegion(data?.last?.country) && isTime(data.last.time)) {
        last = { country: data.last.country, time: data.last.time };
        showResult();
      }
      const restored = summary(data?.list);
      if (!list && restored) {
        list = restored;
        showList(isRegion(data.profile) ? data.profile : 'ALL');
        get('refresh').textContent = t.refresh_again;
      }
    } catch {
      saved.textContent = t.save_error;
    } finally {
      save.disabled = false;
    }
  }

  async function installCopy() {
    const reg = await navigator.serviceWorker.register(worker, { scope });
    const current = reg.installing || reg.waiting || reg.active;
    if (!current) throw new Error('No offline copy');
    await new Promise((resolve, reject) => {
      const timer = setTimeout(() => finish(false), 20000);
      function finish(ok) {
        clearTimeout(timer);
        current.removeEventListener('statechange', update);
        if (ok) resolve();
        else reject(new Error('Install failed'));
      }
      function update() {
        if (current.state === 'activated') finish(true);
        if (current.state === 'redundant') finish(false);
      }
      current.addEventListener('statechange', update);
      update();
    });
  }

  save.addEventListener('change', async () => {
    save.disabled = true;
    saved.textContent = t.saving;
    try {
      if (save.checked) {
        await installCopy();
        saved.textContent = t.saved;
      } else {
        const reg = await registration();
        if (reg) await reg.unregister();
        write(snapshot, null);
        for (const name of await caches.keys()) {
          if (name.startsWith(cachePrefix)) await caches.delete(name);
        }
        saved.textContent = '';
      }
    } catch {
      save.checked = Boolean(await registration().catch(() => null));
      saved.textContent = t.save_error;
    } finally {
      save.disabled = false;
      remember();
    }
  });
  if ('serviceWorker' in navigator && 'caches' in window) restore();
  else {
    save.disabled = true;
    saved.textContent = t.save_error;
  }
})();
