// The front page of the website. Without this file every text, picture and link is still there.
// Nothing here leaves the page except one question for the public numbers of the last check.
(() => {
  'use strict';

  const root = document.documentElement;
  const calm = matchMedia('(prefers-reduced-motion: reduce)');
  const $ = (query, from = document) => from.querySelector(query);
  const $$ = (query, from = document) => [...from.querySelectorAll(query)];
  const clamp = (value, low = 0, high = 1) => Math.min(high, Math.max(low, value));
  const wait = time => new Promise(done => setTimeout(done, calm.matches ? 0 : time));
  const number = value => Number(value).toLocaleString(root.lang);

  // ---- The button of the app. Here it only shows what happens: the lamps, the display and the light of the glass.

  const hero = $('.hero'), orb = $('.orb');
  if (hero && orb) {
    const word = $('.orb-word', orb), state = $('.orb-state', hero), stages = $$('.stages li', hero);
    let run = 0;
    const face = (name, words, text) => { hero.dataset.state = name; word.textContent = words; state.textContent = text; };
    const switchOff = () => {
      run += 1;
      stages.forEach(item => item.className = '');
      face('off', orb.dataset.connect, orb.dataset.off);
    };
    const switchOn = async quick => {
      const mine = run += 1;
      state.setAttribute('aria-live', quick ? 'off' : 'polite');       // Nobody hears of a connection that they did not ask for.
      face('search', orb.dataset.server, orb.dataset.server);
      for (const [index, item] of stages.entries()) {
        item.className = 'is-now';
        await wait(quick ? 90 : [620, 1000, 700, 260][index]);
        if (mine !== run) return;
        item.className = 'is-done';
      }
      face('on', orb.dataset.disconnect, orb.dataset.on);
    };
    orb.addEventListener('click', () => hero.dataset.state === 'off' ? switchOn() : switchOff());
    // Whoever scrolls on without a press still sees the light: the story goes on with the connection.
    addEventListener('scroll', () => { if (hero.dataset.state === 'off' && scrollY > innerHeight * .3) switchOn(true); }, { passive: true });
  }

  // ---- Parts that tell their story while the page is scrolled.

  const stories = $$('.story').map(part => ({ part, pin: $('.pin', part), steps: Number(part.dataset.steps || 1), lines: $$('[data-step]', part), last: -1, over: 0 }));
  let asked = 0;
  const follow = () => {
    asked = 0;
    for (const story of stories) {
      const box = story.part.getBoundingClientRect(), room = box.height - innerHeight - story.over;
      if (box.bottom < -200 || box.top > innerHeight + 200) continue;
      const way = room > 40 ? clamp((-box.top - story.over) / room) : clamp((innerHeight * .75 - box.top) / box.height);
      story.part.style.setProperty('--way', way.toFixed(4));
      const step = Math.min(story.steps, 1 + Math.floor(way * story.steps * .999));
      if (step === story.last) continue;
      story.last = step;
      story.part.dataset.now = step;
      for (const line of story.lines) line.classList.toggle('is-now', Number(line.dataset.step) === step);
      story.part.dispatchEvent(new CustomEvent('step', { detail: step }));
    }
  };
  const later = () => { asked ||= requestAnimationFrame(follow); };
  // Words that are higher than the screen pass first. The steps begin when their lower edge is there.
  const measure = () => {
    for (const story of stories) {
      story.part.style.setProperty('--tall', `${story.pin.offsetHeight}px`);
      story.over = Math.max(0, -parseFloat(getComputedStyle(story.pin).top) || 0);
    }
    later();
  };
  addEventListener('scroll', later, { passive: true });
  addEventListener('resize', measure);
  const sizes = new ResizeObserver(measure);
  for (const story of stories) sizes.observe(story.pin);
  measure();
  follow();
  for (const button of $$('.story [data-go]')) {
    button.addEventListener('click', () => {
      const { part, steps, over } = stories.find(story => story.part.contains(button)), room = part.offsetHeight - innerHeight - over;
      scrollTo({ top: part.offsetTop + over + room * (Number(button.dataset.go) - .5) / steps, behavior: calm.matches ? 'auto' : 'smooth' });
    });
  }

  // ---- A wall of lamps, one for every address of the last check. The test goes over it from left to right.

  const lists = $('#lists');
  if (lists) {
    const canvas = $('.wall canvas', lists), ink = canvas.getContext('2d'), dark = matchMedia('(prefers-color-scheme: dark)');
    const SIDE = 100, BLOCK = 10, GAP = .9;       // 10 by 10 blocks of 10 by 10 lamps
    // Every lamp has its place in the line of those that answer. It is the same on every visit.
    const order = [...Array(SIDE * SIDE).keys()].map(index => [Math.sin(index * 12.9898 + 4.1) * 43758.5453 % 1, index]).sort((a, b) => a[0] - b[0]);
    const rank = new Int32Array(SIDE * SIDE);
    order.forEach(([, index], place) => { rank[index] = place; });
    let asks = SIDE * SIDE, opened = 0, kept = 0, visible = false, waiting = 0, lamps = null;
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
        off: make(.5, night ? [[0, '#46504b'], [.62, '#1d2321'], [.8, '#0b0e0d'], [.96, 'rgb(0 0 0 / 0)']] : [[0, '#6d7772'], [.55, '#2f3734'], [.8, '#20272480'], [.96, 'rgb(0 0 0 / 0)']]),
        now: make(1.1, [[0, '#fff7e2'], [.3, '#f0ad3c'], [.45, 'rgb(240 173 60 / .45)'], [1, 'rgb(240 173 60 / 0)']]),
        open: make(.95, [[0, '#c9ffe6'], [.38, '#23b67f'], [.52, 'rgb(35 182 127 / .35)'], [1, 'rgb(35 182 127 / 0)']]),
        kept: make(1.75, [[0, '#ffffff'], [.2, '#5bf0b2'], [.34, 'rgb(42 214 150 / .75)'], [1, 'rgb(42 214 150 / 0)']]),
      };
    };
    const draw = () => {
      waiting = 0;
      const scale = Math.min(devicePixelRatio || 1, 2), side = canvas.clientWidth * scale;
      if (!side) return;
      if (canvas.width !== Math.round(side)) { canvas.width = canvas.height = Math.round(side); lamps = null; }
      const size = side / (SIDE + GAP * (SIDE / BLOCK - 1));
      lamps ||= makeLamps(size);
      const way = Number(lists.style.getPropertyValue('--way') || 0), front = calm.matches ? 2 : clamp((way - .1) / .72) * 1.12;
      ink.clearRect(0, 0, side, side);
      const put = (light, x, y) => ink.drawImage(light, Math.round(x - light.width / 2), Math.round(y - light.height / 2));
      const bright = [];
      for (let index = 0; index < SIDE * SIDE; index += 1) {
        const column = index % SIDE, line = (index - column) / SIDE;
        const x = (column + .5 + Math.floor(column / BLOCK) * GAP) * size, y = (line + .5 + Math.floor(line / BLOCK) * GAP) * size;
        // The edge of the test is a little uneven, as answers never come in a row.
        const passed = front - column / SIDE - ((rank[index] % 13) / 13) * .045;
        if (index >= asks) continue;
        if (passed <= 0 || rank[index] >= opened) put(lamps.off, x, y);
        if (passed > 0 && passed < .03) bright.push([lamps.now, x, y]);
        else if (passed > 0 && rank[index] < opened) bright.push([rank[index] < kept ? lamps.kept : lamps.open, x, y]);
      }
      for (const item of bright) put(...item);
    };
    const ask = () => { if (visible) waiting ||= requestAnimationFrame(draw); };
    new IntersectionObserver(([entry]) => { visible = entry.isIntersecting; ask(); }, { rootMargin: '30% 0px' }).observe(lists);
    new ResizeObserver(ask).observe(canvas);
    dark.addEventListener('change', () => { lamps = null; ask(); });
    addEventListener('scroll', ask, { passive: true });

    // The numbers of the last check. When they do not come, the sentences stand alone and the lamps stay dark.
    const counts = $('.counts', lists), sources = counts.dataset.sources.split(' ');
    const read = async name => {
      for (const base of sources) {
        try {
          const answer = await fetch(base + name, { cache: 'no-cache' });
          if (answer.ok) return await answer.json();
        } catch { /* the next copy */ }
      }
      return null;
    };
    let data = null, step = 0;
    const show = () => {
      if (!data) return;
      for (const [index, name] of ['asked', 'opened', 'published'].entries()) {
        const field = $(`[data-count="${name}"]`, counts);
        if (!field.dataset.shown) { field.dataset.shown = 'no'; roll(field, 0 * data[name] + 10 ** (String(data[name]).length - 1)); field.style.opacity = .35; }
        if (step > index && field.dataset.shown === 'no') { field.dataset.shown = 'yes'; field.style.opacity = ''; roll(field, data[name]); }
      }
    };
    lists.addEventListener('step', event => { step = event.detail; show(); });
    new IntersectionObserver(async ([entry], watcher) => {
      if (!entry.isIntersecting) return;
      watcher.disconnect();
      const [proxies, servers] = await Promise.all([read('proxies.json'), read('fresh.json')]);
      if (!proxies || ![proxies.asked, proxies.opened, proxies.published].every(value => Number.isInteger(value) && value > 0)) return;
      data = proxies;
      // As many lamps as addresses, or their share when there are more addresses than lamps.
      const share = Math.min(1, SIDE * SIDE / proxies.asked);
      asks = Math.round(proxies.asked * share);
      opened = Math.round(proxies.opened * share);
      kept = Math.round(proxies.published * share);
      counts.hidden = false;
      step = Number(lists.dataset.now || 0);
      show();
      ask();
      const live = $('.live-now', lists);
      if (live && servers && Number.isInteger(servers.published)) {
        $('[data-count="servers"]', live).textContent = number(servers.published);
        $('[data-count="countries"]', live).textContent = number(Object.keys(servers.countries || {}).length);
        const when = $('.live-when', live), hours = Math.round((Date.now() - Date.parse(proxies.checked_at)) / 36e5);
        if (hours >= 0 && hours < 200) {
          const words = new Intl.RelativeTimeFormat(root.lang, { numeric: 'auto' });
          when.textContent = `· ${when.dataset.word} ${hours < 1 ? words.format(-Math.max(1, Math.round(hours * 60)), 'minute') : hours < 48 ? words.format(-hours, 'hour') : words.format(-Math.round(hours / 24), 'day')}`;
        }
        live.hidden = false;
      }
    }, { rootMargin: '100% 0px' }).observe(lists);
  }

  // ---- Things that come in when they are seen.

  const seen = new IntersectionObserver(entries => {
    for (const entry of entries) if (entry.isIntersecting) { entry.target.classList.add('is-seen'); seen.unobserve(entry.target); }
  }, { rootMargin: '0px 0px -12% 0px', threshold: .12 });
  for (const item of $$('.rise, .draw, .terminal')) seen.observe(item);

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
        const forward = getComputedStyle(picker).direction === 'rtl' ? 'ArrowLeft' : 'ArrowRight', back = forward === 'ArrowLeft' ? 'ArrowRight' : 'ArrowLeft';
        const move = { [forward]: 1, [back]: -1 }[event.key];
        if (!move) return;
        event.preventDefault();
        choose(tabs[(index + move + tabs.length) % tabs.length], true);
      });
    });
    choose(tabs[0]);
  }

  // ---- Every function: choose a theme or type a word.

  const book = $('.book');
  if (book) {
    const chips = $$('.chip', book), parts = $$('.book-part', book), field = $('input', book), none = $('.book-none', book);
    // A long theme shows its first lines. The button names how many more there are.
    const narrow = matchMedia('(max-width: 48rem)'), more = document.createElement('button');
    more.type = 'button';
    more.className = 'book-more station';
    none.after(more);
    let chosen = chips[0].dataset.part, whole = false;
    const update = () => {
      const words = field.value.trim().toLocaleLowerCase(root.lang).split(/\s+/).filter(Boolean);
      let found = 0;
      for (const part of parts) {
        let own = 0;
        for (const line of $$('li', part)) {
          const fits = !words.length || words.every(word => line.textContent.toLocaleLowerCase(root.lang).includes(word));
          line.hidden = !fits || (!words.length && !whole && own >= (narrow.matches ? 6 : 10));
          own += fits;
        }
        part.hidden = words.length ? !own : part.dataset.part !== chosen;
        part.open = true;
        $('.count', part).textContent = words.length ? own : $$('li', part).length;
        found += part.hidden ? 0 : own;
      }
      for (const chip of chips) chip.setAttribute('aria-pressed', !words.length && chip.dataset.part === chosen);
      none.hidden = found > 0;
      const rest = words.length ? 0 : $$('li[hidden]', parts.find(part => !part.hidden)).length;
      more.hidden = !rest;
      more.textContent = `+${number(rest)}`;
      more.setAttribute('aria-label', `${book.dataset.all} (+${number(rest)})`);
      book.classList.toggle('is-search', words.length > 0);
    };
    for (const chip of chips) chip.addEventListener('click', () => { chosen = chip.dataset.part; whole = false; field.value = ''; update(); });
    more.addEventListener('click', () => {
      const next = $$('li[hidden]', parts.find(part => !part.hidden))[0];
      whole = true;
      update();
      ($('a', next) || field).focus({ preventScroll: true });       // The button is gone, the reader goes on with the first new line.
    });
    narrow.addEventListener('change', update);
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
      if (system === 'iphone') words.textContent = button.dataset.iphone;      // There is no app of ours to download, but there are three ways.
      else {
        const small = document.createElement('small');
        small.textContent = own.dataset.name;
        button.append(' ', small);
      }
    }
  }
})();
