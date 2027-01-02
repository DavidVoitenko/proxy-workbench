// The front page of the website. Without this file every text, picture and link is still there.
// Nothing here leaves the page except one question for the public numbers of the last check.
(() => {
  'use strict';

  const root = document.documentElement;
  const calm = matchMedia('(prefers-reduced-motion: reduce)');
  const wide = matchMedia('(min-width: 48.01rem)');
  const $ = (query, from = document) => from.querySelector(query);
  const $$ = (query, from = document) => [...from.querySelectorAll(query)];
  const clamp = (value, low = 0, high = 1) => Math.min(high, Math.max(low, value));
  const wait = time => new Promise(done => setTimeout(done, calm.matches ? 0 : time));
  const number = value => Number(value).toLocaleString(root.lang);

  // ---- The button of the app. Here it only shows what happens: the lamps, the display and the light of the glass.

  const hero = $('.hero'), orb = $('.orb');
  if (hero && orb) {
    const word = $('.orb-word', orb), state = $('.orb-state', hero), stages = $$('.stages li', hero);
    let run = 0, userToggled = false;
    // The lit glass and the two other screens come after the page itself, on a slow network only when somebody reaches for the button.
    const wake = () => hero.classList.add('is-awake');
    const wakeAfterLoad = () => {
      const net = navigator.connection;
      const slow = net ? net.saveData || net.effectiveType !== '4g' : performance.now() > 5000;
      if (!slow) wake();
    };
    if (document.readyState === 'complete') wakeAfterLoad();
    else addEventListener('load', wakeAfterLoad, { once: true });
    for (const name of ['pointerenter', 'focus']) orb.addEventListener(name, wake, { once: true });
    const face = (name, words, text) => {
      hero.dataset.state = name;
      word.textContent = words;
      state.textContent = text;
      orb.setAttribute('aria-pressed', String(name !== 'off'));
    };
    const switchOff = () => {
      run += 1;
      stages.forEach(item => item.className = '');
      face('off', orb.dataset.connect, orb.dataset.off);
    };
    const switchOn = async quick => {
      const mine = run += 1;
      wake();
      state.setAttribute('aria-live', quick ? 'off' : 'polite');       // Nobody hears of a connection that they did not ask for.
      face('search', orb.dataset.cancel || orb.dataset.server, orb.dataset.server);
      for (const [index, item] of stages.entries()) {
        item.className = 'is-now';
        await wait(quick ? 90 : [620, 1000, 700, 260][index]);
        if (mine !== run) return;
        item.className = 'is-done';
      }
      face('on', orb.dataset.disconnect, orb.dataset.on);
    };
    orb.addEventListener('click', () => {
      userToggled = true;
      hero.dataset.state === 'off' ? switchOn() : switchOff();
    });
    // On desktop, where button and display sit side by side, scrolling on still lights the preview.
    // On phones the orb scrolls off screen first, so it only changes when tapped.
    addEventListener('scroll', () => { if (wide.matches && !userToggled && hero.dataset.state === 'off' && scrollY > innerHeight * .3) switchOn(true); }, { passive: true });
  }

  // ---- #vpn: pinned scroll story on desktop, direct step buttons + auto-cycle on phones.

  const vpn = $('#vpn');
  if (vpn) {
    const pin = $('.pin', vpn), steps = Number(vpn.dataset.steps || 3);
    const lines = $$('[data-step]', vpn), buttons = $$('[data-go]', vpn);
    let current = 0, over = 0, asked = 0, inView = false, timer = 0, userPicked = false, lockUntil = 0;

    const setVpnStep = step => {
      const next = Math.min(steps, Math.max(1, step));
      if (next === current) return;
      current = next;
      vpn.dataset.now = next;
      for (const line of lines) line.classList.toggle('is-now', Number(line.dataset.step) === next);
      for (const button of buttons) {
        if (Number(button.dataset.go) === next) button.setAttribute('aria-current', 'step');
        else button.removeAttribute('aria-current');
      }
    };

    const stopCycle = () => { if (timer) { clearInterval(timer); timer = 0; } };
    const startCycle = () => {
      stopCycle();
      if (wide.matches || !inView || calm.matches || userPicked) return;
      timer = setInterval(() => setVpnStep((current % steps) + 1), 3200);
    };

    const follow = () => {
      asked = 0;
      if (!wide.matches || performance.now() < lockUntil) return;
      const box = vpn.getBoundingClientRect(), room = box.height - innerHeight - over;
      const way = room > 40 ? clamp((-box.top - over) / room) : clamp((innerHeight * .75 - box.top) / box.height);
      vpn.style.setProperty('--way', way.toFixed(4));
      setVpnStep(1 + Math.floor(way * steps * .999));
    };
    const later = () => { asked ||= requestAnimationFrame(follow); };
    const unlock = () => { lockUntil = 0; };
    const measure = () => {
      if (wide.matches) {
        vpn.style.setProperty('--tall', `${pin.offsetHeight}px`);
        over = Math.max(0, -parseFloat(getComputedStyle(pin).top) || 0);
        later();
      } else {
        vpn.style.removeProperty('--tall');
        over = 0;
      }
      startCycle();
    };

    setVpnStep(1);
    measure();
    addEventListener('scroll', later, { passive: true });
    addEventListener('scrollend', () => { lockUntil = 0; follow(); }, { passive: true });
    addEventListener('wheel', unlock, { passive: true });
    addEventListener('touchstart', unlock, { passive: true });
    addEventListener('resize', measure);
    wide.addEventListener('change', measure);
    calm.addEventListener('change', startCycle);
    new ResizeObserver(measure).observe(pin);
    new IntersectionObserver(([entry]) => { inView = entry.isIntersecting; startCycle(); }, { threshold: .2 }).observe(vpn);
    // The other two screens of the phone are fetched shortly before the first one is seen.
    new IntersectionObserver(([entry], watcher) => {
      if (!entry.isIntersecting) return;
      watcher.disconnect();
      vpn.classList.add('is-awake');
    }, { rootMargin: '25% 0px' }).observe(vpn);

    for (const button of buttons) {
      button.addEventListener('click', () => {
        const target = Number(button.dataset.go);
        if (wide.matches) {
          const room = vpn.offsetHeight - innerHeight - over;
          lockUntil = performance.now() + 750;
          setVpnStep(target);
          if (room > 40) scrollTo({ top: vpn.offsetTop + over + room * (target - .5) / steps, behavior: calm.matches ? 'auto' : 'smooth' });
        } else {
          userPicked = true;
          stopCycle();
          setVpnStep(target);
        }
      });
    }
  }

  // ---- A wall of lamps, one for every address of the last check. Scans automatically (~2 s) when seen.

  const lists = $('#lists');
  if (lists) {
    const plate = $('.lists-plate', lists), canvas = $('.wall canvas', lists), ink = canvas.getContext('2d');
    const dark = matchMedia('(prefers-color-scheme: dark)');
    const counts = $('.counts', lists), sources = counts.dataset.sources.split(' ');
    const snapNode = $('#lists-snapshot', lists);
    const fallback = snapNode ? JSON.parse(snapNode.textContent) : null;
    const SIDE = 100, BLOCK = 10, GAP = .9;       // 10 by 10 blocks of 10 by 10 lamps
    const SCAN_MS = 2000;
    // Every lamp has its place in the line of those that answer. It is the same on every visit.
    const order = [...Array(SIDE * SIDE).keys()].map(index => [Math.sin(index * 12.9898 + 4.1) * 43758.5453 % 1, index]).sort((a, b) => a[0] - b[0]);
    const rank = new Int32Array(SIDE * SIDE);
    order.forEach(([, index], place) => { rank[index] = place; });

    let data = fallback ? { asked: fallback.asked, opened: fallback.opened, published: fallback.published } : null;
    let asks = SIDE * SIDE, opened = 0, kept = 0;
    let lamps = null, scanStart = 0, scanDone = calm.matches, scanFrame = 0, plateSeen = false;

    const setShare = proxies => {
      if (!proxies) return;
      const share = Math.min(1, SIDE * SIDE / proxies.asked);
      asks = Math.round(proxies.asked * share);
      opened = Math.round(proxies.opened * share);
      kept = Math.round(proxies.published * share);
    };
    setShare(data);

    const applyServers = (servers, proxies) => {
      const live = $('.live-now', lists);
      if (!live || !servers) return;
      const serverCount = Number.isInteger(servers.servers) ? servers.servers : servers.published;
      const countryCount = servers.countries && typeof servers.countries === 'object' && !Array.isArray(servers.countries)
        ? Object.entries(servers.countries).filter(([code, n]) => /^[A-Z]{2}$/.test(code) && code !== 'XX' && code !== 'ZZ' && Number.isInteger(n) && n > 0).length
        : servers.countries;
      if (Number.isInteger(serverCount)) $('[data-count="servers"]', live).textContent = number(serverCount);
      if (Number.isInteger(countryCount)) $('[data-count="countries"]', live).textContent = number(countryCount);
      const when = $('.live-when', live);
      if (when && proxies && proxies.checked_at) {
        const minutes = Math.round((Date.now() - Date.parse(proxies.checked_at)) / 6e4);
        const hours = Math.round(minutes / 60);
        if (minutes >= 0 && hours < 200) {
          const words = new Intl.RelativeTimeFormat(root.lang, { numeric: 'auto' });
          when.textContent = `· ${when.dataset.word} ${minutes < 60 ? words.format(-Math.max(1, minutes), 'minute') : hours < 48 ? words.format(-hours, 'hour') : words.format(-Math.round(hours / 24), 'day')}`;
        }
      }
      live.hidden = false;
    };

    const setPlainCounts = proxies => {
      if (!proxies) return;
      for (const name of ['asked', 'opened', 'published']) {
        const field = $(`[data-count="${name}"]`, counts);
        if (field) field.textContent = number(proxies[name]);
      }
    };

    const rollCounts = () => {
      if (!data) return;
      for (const name of ['asked', 'opened', 'published']) {
        const field = $(`[data-count="${name}"]`, counts);
        if (field) roll(field, data[name]);
      }
    };

    // Format built-in snapshot numbers immediately in the visitor's locale (no flash of foreign grouping).
    if (data) setPlainCounts(data);
    if (fallback) applyServers(fallback, null);

    const makeLamps = size => {
      const cell = Math.max(3, Math.ceil(size)), make = (radius, stops) => {
        const sheet = document.createElement('canvas'), brush = sheet.getContext('2d'), middle = cell * radius;
        sheet.width = sheet.height = Math.ceil(middle * 2);
        const light = brush.createRadialGradient(middle * .9, middle * .85, 0, middle, middle, middle);
        for (const [place, color] of stops) light.addColorStop(place, color);
        brush.fillStyle = light;
        brush.fillRect(0, 0, sheet.width, sheet.height);
        return sheet;
      };
      const night = dark.matches;
      return {
        cell,
        off: make(.5, night ? [[0, '#626e68'], [.58, '#2b332f'], [.8, '#131716'], [.96, 'rgb(0 0 0 / 0)']] : [[0, '#6d7772'], [.55, '#2f3734'], [.8, '#20272480'], [.96, 'rgb(0 0 0 / 0)']]),
        now: make(1.1, [[0, '#fff7e2'], [.3, '#f0ad3c'], [.45, 'rgb(240 173 60 / .45)'], [1, 'rgb(240 173 60 / 0)']]),
        open: make(.95, [[0, '#c9ffe6'], [.38, '#23b67f'], [.52, 'rgb(35 182 127 / .35)'], [1, 'rgb(35 182 127 / 0)']]),
        kept: make(1.75, [[0, '#ffffff'], [.2, '#5bf0b2'], [.34, 'rgb(42 214 150 / .75)'], [1, 'rgb(42 214 150 / 0)']]),
      };
    };

    const draw = now => {
      scanFrame = 0;
      const scale = Math.min(devicePixelRatio || 1, 2), side = canvas.clientWidth * scale;
      if (!side) return;
      if (canvas.width !== Math.round(side)) { canvas.width = canvas.height = Math.round(side); lamps = null; }
      const size = side / (SIDE + GAP * (SIDE / BLOCK - 1));
      lamps ||= makeLamps(size);
      let front = 1.12;
      if (!calm.matches && !scanDone) {
        if (!scanStart) front = 0;
        else {
          const progress = clamp(((now || performance.now()) - scanStart) / SCAN_MS);
          front = progress * 1.12;
          if (progress >= 1) scanDone = true;
        }
      }
      ink.clearRect(0, 0, side, side);
      const put = (light, x, y) => ink.drawImage(light, Math.round(x - light.width / 2), Math.round(y - light.height / 2));
      const bright = [];
      for (let index = 0; index < SIDE * SIDE; index += 1) {
        const column = index % SIDE, line = (index - column) / SIDE;
        const x = (column + .5 + Math.floor(column / BLOCK) * GAP) * size, y = (line + .5 + Math.floor(line / BLOCK) * GAP) * size;
        const passed = front - column / SIDE - ((rank[index] % 13) / 13) * .045;
        if (index >= asks) continue;
        if (passed <= 0 || rank[index] >= opened) put(lamps.off, x, y);
        if (passed > 0 && passed < .035 && !scanDone) bright.push([lamps.now, x, y]);
        else if (passed > 0 && rank[index] < opened) bright.push([rank[index] < kept ? lamps.kept : lamps.open, x, y]);
      }
      for (const item of bright) put(...item);
      if (scanStart && !scanDone) scanFrame = requestAnimationFrame(draw);
    };
    const redraw = () => { if (!scanFrame) scanFrame = requestAnimationFrame(draw); };

    new ResizeObserver(redraw).observe(canvas);
    dark.addEventListener('change', () => { lamps = null; redraw(); });

    // Start the 2-second scan and roll all three counters as soon as the plate enters view.
    new IntersectionObserver(([entry], watcher) => {
      if (!entry.isIntersecting) return;
      watcher.disconnect();
      plateSeen = true;
      if (calm.matches) {
        scanDone = true;
        rollCounts();
        redraw();
      } else {
        scanStart = performance.now();
        rollCounts();
        redraw();
      }
    }, { threshold: .12 }).observe(plate);

    // Fetch live numbers early; if unavailable, the built-in real snapshot stays cleanly visible.
    const MAX_JSON_BYTES = 1024 * 1024;
    const validProxies = value => value && typeof value === 'object' && !Array.isArray(value) &&
      [value.asked, value.opened, value.published].every(n => Number.isInteger(n) && n > 0);
    const validServers = value => value && typeof value === 'object' && !Array.isArray(value) &&
      Number.isInteger(value.published) && value.published >= 0;
    const read = async (name, valid) => {
      for (const base of sources) {
        const controller = typeof AbortController === 'function' ? new AbortController() : null;
        const timer = controller ? setTimeout(() => controller.abort(), 8000) : null;
        try {
          const opts = { cache: 'no-store', credentials: 'omit', referrerPolicy: 'no-referrer' };
          if (controller) opts.signal = controller.signal;
          const answer = await fetch(base + name, opts);
          if (answer.status !== 200 || !answer.body) continue;
          let payload;
          if (typeof answer.body.getReader === 'function') {
            const reader = answer.body.getReader();
            const decoder = new TextDecoder('utf-8', { fatal: true });
            let total = 0;
            let text = '';
            try {
              while (true) {
                const { done, value } = await reader.read();
                if (done) break;
                total += value.byteLength;
                if (total > MAX_JSON_BYTES) {
                  reader.cancel().catch(() => {});
                  throw new Error('too_large');
                }
                text += decoder.decode(value, { stream: true });
              }
              text += decoder.decode();
            } finally {
              reader.releaseLock();
            }
            payload = JSON.parse(text);
          } else {
            payload = await answer.json();
          }
          if (!valid || valid(payload)) return payload;
        } catch { /* try next mirror */ }
        finally {
          if (timer !== null) clearTimeout(timer);
          if (controller) controller.abort();
        }
      }
      return null;
    };
    new IntersectionObserver(async ([entry], watcher) => {
      if (!entry.isIntersecting) return;
      watcher.disconnect();
      const [proxies, servers] = await Promise.all([read('proxies.json', validProxies), read('fresh.json', validServers)]);
      if (proxies) {
        data = proxies;
        setShare(proxies);
        if (plateSeen) rollCounts();
        else setPlainCounts(proxies);
        redraw();
      }
      if (servers) applyServers(servers, proxies);
    }, { rootMargin: '100% 0px' }).observe(lists);
  }

  // ---- Things that come in when they are seen (never stay invisible on fast scroll or anchor jump).

  const reveals = $$('.rise, .draw, .terminal');
  const seen = new IntersectionObserver(entries => {
    for (const entry of entries) {
      if (!entry.isIntersecting) continue;
      entry.target.classList.add('is-seen');
      seen.unobserve(entry.target);
    }
  }, { rootMargin: '120px 0px 120px 0px', threshold: 0 });
  for (const item of reveals) seen.observe(item);

  const revealInView = () => {
    const limit = innerHeight + 120;
    for (const item of reveals) {
      if (item.classList.contains('is-seen')) continue;
      if (item.getBoundingClientRect().top < limit) {
        item.classList.add('is-seen');
        seen.unobserve(item);
      }
    }
  };
  let revealTick = 0;
  const checkReveal = () => { revealTick ||= requestAnimationFrame(() => { revealTick = 0; revealInView(); }); };
  revealInView();
  addEventListener('scroll', checkReveal, { passive: true });
  addEventListener('hashchange', () => requestAnimationFrame(revealInView));
  addEventListener('load', revealInView);

  // ---- Who sees what: three ways to connect.

  const picker = $('.who');
  if (picker) {
    const tabs = $$('[role=tab]', picker), panels = $$('[role=tabpanel]', picker);
    const choose = (tab, focus) => {
      tabs.forEach(item => { const own = item === tab; item.setAttribute('aria-selected', own); item.tabIndex = own ? 0 : -1; });
      panels.forEach(panel => { panel.hidden = panel.id !== tab.getAttribute('aria-controls'); });
      picker.dataset.way = tab.dataset.way;
      if (focus) tab.focus();
    };
    tabs.forEach((tab, index) => {
      tab.addEventListener('click', () => choose(tab));
      tab.addEventListener('keydown', event => {
        if (event.key === 'Home') { event.preventDefault(); choose(tabs[0], true); return; }
        if (event.key === 'End') { event.preventDefault(); choose(tabs[tabs.length - 1], true); return; }
        const forward = getComputedStyle(picker).direction === 'rtl' ? 'ArrowLeft' : 'ArrowRight', back = forward === 'ArrowLeft' ? 'ArrowRight' : 'ArrowLeft';
        const move = { [forward]: 1, [back]: -1 }[event.key];
        if (!move) return;
        event.preventDefault();
        choose(tabs[(index + move + tabs.length) % tabs.length], true);
      });
    });
    choose(tabs[0]);
  }

  // ---- Mobile swipe indicators for screenshot carousels (.trio).

  for (const row of $$('.trio')) {
    const dotsBox = row.nextElementSibling;
    if (!dotsBox || !dotsBox.classList.contains('trio-dots')) continue;
    const items = $$('li', row), dots = $$('i', dotsBox);
    const syncDots = () => {
      const style = getComputedStyle(row);
      const isRtl = style.direction === 'rtl';
      const pad = parseFloat(style.paddingInlineStart) || 0;
      const box = row.getBoundingClientRect();
      const start = isRtl ? box.right - pad : box.left + pad;
      let best = 0, dist = Infinity;
      items.forEach((item, index) => {
        const rect = item.getBoundingClientRect();
        const edge = isRtl ? rect.right : rect.left;
        const delta = Math.abs(edge - start);
        if (delta < dist) { dist = delta; best = index; }
      });
      dots.forEach((dot, index) => dot.classList.toggle('is-on', index === best));
    };
    row.addEventListener('scroll', syncDots, { passive: true });
    addEventListener('resize', syncDots);
  }

  // ---- Every function: choose a theme or type a word (at most 6 items shown per group).

  const book = $('.book');
  if (book) {
    const chips = $$('.chip', book), parts = $$('.book-part', book), field = $('input', book), none = $('.book-none', book);
    const more = document.createElement('button');
    more.type = 'button';
    more.className = 'book-more station';
    none.after(more);
    const LIMIT = 6;
    const moreTemplate = book.dataset.more || 'Show {n} more';
    let chosen = chips[0].dataset.part, whole = false;
    const update = () => {
      const words = field.value.trim().toLocaleLowerCase(root.lang).split(/\s+/).filter(Boolean);
      let found = 0;
      for (const part of parts) {
        let own = 0;
        for (const line of $$('li', part)) {
          const fits = !words.length || words.every(word => line.textContent.toLocaleLowerCase(root.lang).includes(word));
          line.hidden = !fits || (!words.length && !whole && own >= LIMIT);
          own += fits;
        }
        part.hidden = words.length ? !own : part.dataset.part !== chosen;
        part.open = true;
        $('.count', part).textContent = words.length ? own : $$('li', part).length;
        found += part.hidden ? 0 : own;
      }
      for (const chip of chips) chip.setAttribute('aria-pressed', !words.length && chip.dataset.part === chosen);
      none.hidden = found > 0;
      const activePart = parts.find(part => !part.hidden);
      const rest = words.length || !activePart ? 0 : $$('li[hidden]', activePart).length;
      more.hidden = !rest;
      more.textContent = moreTemplate.replace('{n}', number(rest));
      book.classList.toggle('is-search', words.length > 0);
    };
    for (const chip of chips) chip.addEventListener('click', () => { chosen = chip.dataset.part; whole = false; field.value = ''; update(); });
    more.addEventListener('click', () => {
      const activePart = parts.find(part => !part.hidden);
      const next = activePart && $$('li[hidden]', activePart)[0];
      whole = true;
      update();
      (next && ($('a', next) || field) || field).focus({ preventScroll: true });
    });
    field.addEventListener('input', update);
    book.classList.add('is-live');
    update();
  }

  // ---- The commands: a copy with one press.

  for (const button of $$('[data-copy]')) {
    button.hidden = !navigator.clipboard;
    button.addEventListener('click', async () => {
      try {
        await navigator.clipboard.writeText($(button.dataset.copy).textContent.trim());
        button.classList.add('is-done');
        setTimeout(() => button.classList.remove('is-done'), 1600);
      } catch { /* the text can be selected by hand */ }
    });
  }

  // ---- On a phone the way to the file stays at hand between the first screen and the files.

  const bar = $('.get-bar'), first = $('.hero .actions'), files = $('#get');
  if (bar && first && files) {
    const near = new Map([[first, true], [files, false]]);
    const watch = new IntersectionObserver(entries => {
      for (const entry of entries) near.set(entry.target, entry.isIntersecting || (entry.target === files && entry.boundingClientRect.top < 0));
      const show = ![...near.values()].some(Boolean);
      bar.hidden = false;
      bar.classList.toggle('is-shown', show);
      bar.inert = !show;
    });
    for (const item of near.keys()) watch.observe(item);
  }

  // ---- The file for this device: its cartridge is green, and the cable goes into it.

  const agent = navigator.userAgent;
  const system = /iPhone|iPad|iPod/.test(agent) || (/Macintosh/.test(agent) && navigator.maxTouchPoints > 1) ? 'iphone'
    : /Android/.test(agent) ? 'android' : /Windows/.test(agent) ? 'windows' : /Macintosh/.test(agent) ? 'mac' : /Linux|X11/.test(agent) ? 'linux' : '';
  const own = system && $(`.cartridge[data-system="${system}"]`);
  if (own) {
    own.classList.add('is-here');
    own.closest('[data-cable-home]').dispatchEvent(new Event('cable'));
    for (const button of $$('.get')) {
      button.href = own.href;
      const words = $('span', button);
      if (system === 'iphone') {
        words.textContent = button.dataset.iphone;
        const sign = $('.button-sign', button);
        if (sign) sign.hidden = true;
      } else {
        const pattern = button.dataset.for;
        if (pattern && pattern.includes('{system}')) {
          words.textContent = pattern.replace('{system}', own.dataset.name);
        } else {
          const small = document.createElement('small');
          small.textContent = own.dataset.name;
          button.append(' ', small);
        }
      }
    }
  }
})();
