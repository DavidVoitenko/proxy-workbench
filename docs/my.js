(() => {
  'use strict';

  // The same public summaries and Cloudflare trace used by iphone.js and vpn-check.js.
  const isRegion = code => typeof code === 'string' && /^[A-Z]{2}$/.test(code) && !['XX', 'ZZ'].includes(code);
  const isCount = n => Number.isSafeInteger(n) && n >= 0 && n <= 1000000;
  const isTime = ms => Number.isSafeInteger(ms) && ms > 0 && ms <= Date.now() + 300000;

  function publicV4(a, b) {
    return a > 0 && a < 224 && a !== 10 && a !== 127 &&
      !(a === 100 && b >= 64 && b < 128) && !(a === 169 && b === 254) &&
      !(a === 172 && b >= 16 && b < 32) && !(a === 192 && b === 168) &&
      !(a === 198 && (b === 18 || b === 19));
  }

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
      if (ip.includes(':')) {
        const host = new URL('https://[' + ip + ']/').hostname;
        const first = parseInt(host.slice(1).split(':')[0], 16);
        if ((first & 0xfe00) === 0xfc00 || (first & 0xff80) === 0xfe80 || (first & 0xff00) === 0xff00) return null;
        const mapped = /^\[::ffff:([a-f0-9]+):([a-f0-9]+)\]$/.exec(host);
        if (mapped) {
          const high = parseInt(mapped[1], 16);
          if (!publicV4(high >> 8, high & 255)) return null;
          const low = parseInt(mapped[2], 16);
          return { ip: [high >> 8, high & 255, low >> 8, low & 255].join('.'), country };
        }
        // Check the embedded IPv4 network in NAT64 and 6to4 addresses too.
        if (host.startsWith('[::') || host.startsWith('[64:ff9b:1:')) return null;
        const embedded = /^\[(?:64:ff9b::|2002:)([a-f0-9]*)(?=:)/.exec(host);
        if (host.startsWith('[64:ff9b::') && !embedded) return null;
        if (embedded) {
          const high = parseInt(embedded[1], 16);
          if (!publicV4(high >> 8, high & 255)) return null;
        }
        return { ip: host, country };
      }
      if (/^(?:\d{1,3}\.){3}\d{1,3}$/.test(ip) && new URL('https://' + ip).hostname === ip &&
          publicV4(...ip.split('.').map(Number))) {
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
      const codes = profiles.by_format?.json;
      const offered = Object.hasOwn(profiles, 'by_format')
        ? new Set(Array.isArray(codes) && codes.length <= 676 ? codes : []) : null;
      for (const code of profiles.countries) {
        if (!isRegion(code) || (offered && !offered.has(code))) continue;
        const count = raw.countries?.[code];
        if (isCount(count) && count > 0 && count <= raw.published) countries[code] = count;
      }
    }
    // Store only public counts for the countries with published profiles.
    return { published: raw.published, checked_at: raw.checked_at, countries,
      iphone_profiles: { sing_box: singBox, countries: Object.keys(countries) } };
  }

  function profileLanguage(locale) {
    const code = String(locale).split('-')[0].toLowerCase();
    if (code === 'zh') return 'zh-CN';
    return 'ar az bn de en es fa fr hi id it ja kk ko my pl pt ru tr uk ur uz vi'.split(' ').includes(code) ? code : 'en';
  }

  function profile(base, code, list, groups = '') {
    const all = code === 'ALL';
    if (!all && !(isRegion(code) && list?.countries[code])) return null;
    const file = groups && all ? 'servers/iphone.' + profileLanguage(groups) + '.json' : 'iphone.json';
    const url = base + (all ? file : 'servers/' + code + '.json');
    const name = 'Proxy Workbench' + (groups && all ? ' · Groups' : all ? '' : ' ' + code);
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
      if (response.status !== 200 || !response.body) throw new Error('No response');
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
        reader.cancel().catch(() => {});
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
  const panel = get('ip-check');
  const main = get('main');
  const base = 'https://raw.githubusercontent.com/DavidVoitenko/proxy-workbench/servers/';
  const lang = document.documentElement.lang;
  const dates = new Intl.DateTimeFormat(lang, { dateStyle: 'medium', timeStyle: 'short' });
  const names = Intl.DisplayNames && new Intl.DisplayNames([lang], { type: 'region' });
  const label = code => code === 'ALL' ? t.all : names?.of(code) || code;
  const choice = get('country');
  const save = get('save');
  const prefix = 'pw.my.';
  const snapshot = 'offline.' + lang;
  const smartLang = profileLanguage(lang === 'en' ? navigator.language : lang);
  let smart = false;
  let verifying = false;
  let unavailable = false;
  let loading = null;
  let list = null;
  let last = null;
  let previousIP = '';
  let thanked = false;
  let offlineEnabled = false;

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

  function forgetCopy() {
    offlineEnabled = save.checked = false;
    saved.textContent = '';
  }

  function remember(initial = false) {
    if (!offlineEnabled || !save.checked || (save.disabled && !initial)) return false;
    // A check may finish before the storage event from a tab that removed the copy.
    if (!initial && read(snapshot) === null) return forgetCopy();
    const ok = write(snapshot, JSON.stringify({ last, list, profile: choice.value }));
    if (ok && thanked) write('thanks', '1');
    return ok;
  }

  function showResult() {
    if (!last) return;
    get('observed').textContent = label(last.country);
    if (panel) return;
    get('visible').hidden = false;
    get('status').textContent = label(last.country);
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
      if (id === 'different' && !panel && !thanked && read('thanks') !== '1') {
        thanked = true;
        remember();
        get('thanks').hidden = false;
      }
      get('answer').textContent = t[id];
    });
  }

  // A return from another app never proves that the VPN started.
  let leaving = false;
  let away = false;
  document.addEventListener('click', event => {
    const link = event.target.closest('a[href]');
    leaving = Boolean(link && (link.matches('.import, #ip-add, #ip-handoff-open') ||
                       link.protocol === 'shortcuts:') && !/^https?:$/.test(link.protocol));
  }, true);
  function returned() {
    if (!leaving || !away || document.hidden) return;
    leaving = away = false;
    clearComparison();
    get('check-error').hidden = true;
    get('pending').hidden = false;
    showAge();
    const button = get('check');
    button.focus({ preventScroll: true });
    (panel || button.closest('section')).scrollIntoView({ block: 'center', behavior: 'instant' });
  }
  window.addEventListener('pagehide', () => { away = leaving; });
  window.addEventListener('pageshow', returned);
  document.addEventListener('visibilitychange', () => {
    if (document.hidden) away = leaving;
    else returned();
  });
  function showAge() {
    const stale = panel ? get('ip-status').classList.contains('is-warn')
      : list && Date.now() - Date.parse(list.checked_at) >= 86400000;
    get('check-stale').hidden = !stale || navigator.onLine === false;
  }
  get('check-refresh').addEventListener('click', () => {
    if (panel) get('ip-load').click();
    else {
      get('profiles').open = true;
      get('refresh').click();
    }
    (panel ? get('ip-status') : get('profiles')).scrollIntoView({ block: 'center' });
  });

  get('check').addEventListener('click', async () => {
    const button = get('check');
    button.disabled = true;
    showAge();
    button.textContent = t.checking;
    get('check-error').hidden = get('pending').hidden = true;
    clearComparison();
    try {
      if (navigator.onLine === false) throw new Error('Offline');
      const trace = parseTrace(await readText('https://www.cloudflare.com/cdn-cgi/trace', 16384));
      if (!trace) throw new Error('Bad trace');
      last = { country: trace.country, time: Date.now() };
      showResult();
      get('difference').textContent = previousIP ? (previousIP === trace.ip ? t.unchanged : t.changed) : '';
      previousIP = trace.ip;
      get('compare').hidden = false;
      if (panel) return;
      remember();
    } catch {
      get('check-error').textContent = navigator.onLine === false ? t.no_network : t.failed;
      get('check-error').hidden = false;
    } finally {
      button.disabled = false;
      button.textContent = t.check;
    }
  });

  if (panel) {
    if (new URLSearchParams(location.search).get('step') !== 'open') get('ip-check-position').append(panel);
    panel.hidden = false;
    return;
  }

  function selectProfile() {
    const code = choice.value;
    if (code !== 'ALL') smart = unavailable = false;
    const pending = smart && verifying;
    const selected = pending ? null : profile(base, code, list, smart ? smartLang : '');
    const title = smart ? main.dataset.smart : label(code);
    for (const box of document.querySelectorAll('.my-controls')) {
      box.hidden = code !== 'ALL';
      box.querySelector('.smart').checked = smart;
      box.querySelector('.smart-load').hidden = !smart;
      const result = box.querySelector('.smart-result');
      result.hidden = !pending && !unavailable;
      result.textContent = pending ? main.dataset.loading : unavailable ? main.dataset.missing : '';
    }
    get('country-name').textContent = title;
    get('address').textContent = pending ? main.dataset.loading : selected?.url || t.missing;
    for (const link of document.querySelectorAll('.import')) {
      if (selected) link.href = selected.href;
      else link.removeAttribute('href');
      link.textContent = pending ? t.updating : selected ? t.add + (code === 'ALL' ? '' : ' · ' + title) : t.missing;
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
    showAge();
  }

  choice.addEventListener('change', () => {
    selectProfile();
    remember();
  });
  for (const checkbox of document.querySelectorAll('.smart')) {
    checkbox.addEventListener('change', () => {
      smart = checkbox.checked && choice.value === 'ALL';
      unavailable = false;
      if (smart) load();
      selectProfile();
    });
  }
  get('setup-country').addEventListener('click', () => { get('profiles').open = true; });

  function load() {
    if (!loading) loading = loadList().finally(() => { loading = null; });
    return loading;
  }
  async function loadList() {
    verifying = true;
    selectProfile();
    const button = get('refresh');
    button.disabled = true;
    button.textContent = t.updating;
    get('list-error').hidden = true;
    try {
      const raw = JSON.parse(await readText(base + 'fresh.json', 262144));
      const fresh = summary(raw);
      if (!fresh) throw new Error('Bad summary');
      const codes = raw.iphone_profiles?.smart?.json?.countries;
      if (smart && (!fresh.iphone_profiles.sing_box || !Array.isArray(codes) ||
                    codes.length > 676 || !codes.every(isRegion))) {
        smart = false;
        unavailable = true;
      }
      list = fresh;
      showList();
      remember();
    } catch {
      if (smart) {
        smart = false;
        unavailable = true;
      }
      get('list-note').hidden = !list || get('list-note').hidden;
      get('list-error').textContent = t.list_error;
      get('list-error').hidden = false;
    } finally {
      verifying = false;
      selectProfile();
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
    showAge();
    if (list) get('stale').hidden = Date.now() - Date.parse(list.checked_at) < 86400000;
  }
  window.addEventListener('offline', networkStatus);
  window.addEventListener('online', networkStatus);
  document.addEventListener('visibilitychange', networkStatus);
  networkStatus();
  selectProfile();

  // An installed web app can have storage separate from Safari.
  const scope = new URL(lang === 'en' ? 'my.html' : 'my.' + profileLanguage(lang) + '.html', location.href).href;
  const worker = new URL('my-sw.js', scope).href;
  const cachePrefix = 'pw-my-' + lang + '-';
  const saved = get('saved');
  // Respect revocation in other tabs, including clearing site data.
  window.addEventListener('storage', event => {
    if (event.newValue !== null) return;
    if (event.key === null || event.key === prefix + snapshot) forgetCopy();
    if (event.key === null || event.key === prefix + 'shortcut') {
      shortcut.checked = false;
      setPower();
      get('pending').hidden = true;
    }
  });
  async function registration() {
    const found = await navigator.serviceWorker.getRegistration(scope);
    return found?.scope === scope && found.active?.scriptURL === worker ? found : null;
  }

  async function restore() {
    save.disabled = true;
    try {
      save.checked = Boolean(await registration());
      if (!save.checked) return;
      const raw = read(snapshot);
      if (!raw || raw.length > 32768) {
        saved.textContent = t.save_error;
        return;
      }
      const data = JSON.parse(raw);
      if (!data || typeof data !== 'object' || Array.isArray(data)) throw new Error('Bad offline copy');
      offlineEnabled = true;
      saved.textContent = t.saved;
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

  async function installCopy(reg) {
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

  async function removeCopy(reg) {
    try {
      reg ??= await registration();
      if (reg) await reg.unregister();
    } finally {
      for (const name of await caches.keys()) {
        if (name.startsWith(cachePrefix)) await caches.delete(name);
      }
    }
  }

  save.addEventListener('change', async () => {
    save.disabled = true;
    saved.textContent = t.saving;
    let installed = false, pending;
    try {
      if (save.checked) {
        pending = await navigator.serviceWorker.register(worker, { scope });
        await installCopy(pending);
        // A storage event can revoke consent while this tab waits for activation.
        if (!save.checked) return;
        offlineEnabled = true;
        installed = remember(true);
        saved.textContent = installed ? t.saved : t.save_error;
      } else {
        // Revoking storage must survive a failed unregister or an in-flight check.
        offlineEnabled = false;
        const removed = write(snapshot, null);
        await removeCopy();
        saved.textContent = removed ? '' : t.save_error;
      }
    } catch {
      save.checked = Boolean(await registration().catch(() => null));
      saved.textContent = t.save_error;
    } finally {
      if (pending && !installed) {
        offlineEnabled = false;
        try { await removeCopy(pending); save.checked = false; }
        catch { saved.textContent = t.save_error; }
      }
      save.disabled = false;
    }
  });
  if ('serviceWorker' in navigator && 'caches' in window) restore();
  else {
    save.disabled = true;
    saved.textContent = t.save_error;
  }
})();
