// Speed, cleanliness and leaks. The page Internet shows them for the way that sites are opened now, the list of
// proxies as signs in its rows. Everything is measured by the service (unblock/service_check.py); this file asks and
// draws. A thing that nobody has measured is called "not checked". Names from the network are shown only as text.
(() => {
  'use strict';
  const label = (key, values) => uiLabel('unblock.check.' + key, values), shell = (key, values) => t('shell.' + key, values);
  const list = value => Array.isArray(value) ? value : [];
  const still = window.matchMedia('(prefers-reduced-motion: reduce)');
  const number = value => new Intl.NumberFormat(lang, {maximumFractionDigits: value < 10 ? 1 : 0}).format(value);
  const LOOK_MS = 350, FRESH = 600;       // Milliseconds between two looks, seconds until a result is no news.
  const wait = time => new Promise(resolve => setTimeout(resolve, time));

  async function ask(action, fields = {}) {
    const reply = await api('/api/unblock', {action, ...fields}, {timeoutMs: 20000});
    if (reply?.ok !== true) throw Object.assign(Error(reply?.code || 'unavailable'), {code: reply?.code});
    return reply;
  }
  function make(tag, cls = '', text = '') {
    const item = document.createElement(tag);
    if (cls) item.className = cls;
    if (text) item.textContent = text;
    return item;
  }
  const write = (item, text) => { if (item.textContent !== text) item.textContent = text; };

  // ---- What the browser itself tells about its address ----------------------------

  /** Addresses that any site could learn from this browser past the proxy, [] for none, null when it cannot be asked. */
  function browserAddresses() {
    if (typeof window.RTCPeerConnection !== 'function') return Promise.resolve([]);
    return new Promise(resolve => {
      const found = new Set();
      let peer, timer;
      const end = result => {
        clearTimeout(timer);
        if (peer) { peer.onicecandidate = null; peer.close(); }
        resolve(result);
      };
      timer = setTimeout(() => end([...found]), 3000);
      try {
        peer = new RTCPeerConnection({iceServers: [{urls: 'stun:stun.cloudflare.com:3478'}]});
        peer.onicecandidate = event => {
          if (!event.candidate) return end([...found]);
          const {address} = event.candidate;
          if (address && !/\.local$/i.test(address)) found.add(address);     // The service leaves private ones out.
        };
        peer.createDataChannel('check');
        peer.createOffer().then(offer => peer.setLocalDescription(offer)).catch(() => end(null));
      } catch { end(null); }
    });
  }

  // ---- The dial --------------------------------------------------------------------

  const SVG = 'http://www.w3.org/2000/svg', MARKS = [0, 5, 25, 100, 500];
  /** The share of the dial for a speed. Every mark is as far from the next one, so slow lines are not one point. */
  function share(mbps) {
    if (!(mbps > 0)) return 0;
    const next = MARKS.findIndex(mark => mbps < mark);
    if (next < 0) return 1;
    return (next - 1 + (mbps - MARKS[next - 1]) / (MARKS[next] - MARKS[next - 1])) / (MARKS.length - 1);
  }
  function shape(tag, attrs) {
    const item = document.createElementNS(SVG, tag);
    for (const [name, value] of Object.entries(attrs)) item.setAttribute(name, value);
    return item;
  }
  const at = (part, radius) => {
    const angle = (135 + 270 * part) * Math.PI / 180;
    return [120 + radius * Math.cos(angle), 120 + radius * Math.sin(angle)].map(value => value.toFixed(2));
  };
  function dial(host) {
    const svg = shape('svg', {viewBox: '0 0 240 214', 'aria-hidden': 'true'});
    const arc = `M${at(0, 98)} A98 98 0 1 1 ${at(1, 98)}`;
    const paint = shape('linearGradient', {id: 'ob-dial-paint', x1: 0, y1: 1, x2: 1, y2: 0});
    paint.append(shape('stop', {'stop-color': '#0f9d68'}), shape('stop', {offset: .55, 'stop-color': '#34e3a0'}), shape('stop', {offset: 1, 'stop-color': '#b6ffe1'}));
    const defs = shape('defs', {});
    defs.append(paint);
    const glow = shape('path', {d: arc, class: 'ob-dial-glow', pathLength: 1, 'stroke-dasharray': '0 2'});
    const line = shape('path', {d: arc, class: 'ob-dial-line', pathLength: 1, 'stroke-dasharray': '0 2'});
    const tip = shape('circle', {r: 7, class: 'ob-dial-tip'});
    svg.append(defs, shape('circle', {cx: 120, cy: 120, r: 80, class: 'ob-dial-glass'}), shape('path', {d: arc, class: 'ob-dial-track'}), glow, line);
    MARKS.forEach((mark, index) => {
      const [x, y] = at(index / (MARKS.length - 1), 74), text = shape('text', {x, y, class: 'ob-dial-mark'});
      text.textContent = mark;
      svg.append(text);
    });
    svg.append(tip);
    host.replaceChildren(svg);
    let shown = 0, wanted = 0, frame = 0, last = 0;
    function draw() {
      for (const item of [glow, line]) item.setAttribute('stroke-dasharray', shown > .002 ? `${shown.toFixed(4)} 2` : '0 2');
      const [x, y] = at(shown, 98);
      tip.setAttribute('cx', x);
      tip.setAttribute('cy', y);
      tip.style.opacity = shown > .002 ? 1 : 0;
    }
    function step(now) {
      const far = wanted - shown;
      shown = Math.abs(far) < .002 || still.matches ? wanted : shown + far * Math.min(1, (now - last) / 180);
      last = now;
      draw();
      frame = shown === wanted || !host.isConnected ? 0 : requestAnimationFrame(step);
    }
    draw();
    return mbps => {
      wanted = share(mbps);
      if (!frame) { last = performance.now(); frame = requestAnimationFrame(step); }
    };
  }

  // ---- The panel of the page Internet ------------------------------------------------

  const box = $('ob-check');
  let page = null, line = null, looking = false, starting = false, halted = false, switching = false, seenFor = '', failed = '', turn = null, offered = null;
  const el = id => $('ob-check-' + id);
  const place = () => JSON.stringify([page.state().on, page.state().id]);

  /** One line of facts: a name, a value and a tone. */
  function facts(target, rows) {
    target.replaceChildren(...rows.filter(Boolean).map(([name, value, tone]) => {
      const row = make('div');
      const text = make('dd', '', value);
      if (tone) text.dataset.tone = tone;
      row.append(make('dt', '', name), text);
      return row;
    }));
  }
  function card(name, state, tone, word, advice, action) {
    const item = el(name);
    item.dataset.state = state;
    item.dataset.tone = tone;
    item.setAttribute('aria-busy', String(state === 'running'));
    write(item.querySelector('.ob-check-word'), word);
    write(item.querySelector('.ob-check-advice'), advice || '');
    const button = item.querySelector('.ob-check-act');
    button.hidden = !action;
    if (action) {
      write(button, label(action));
      button.dataset.act = action;
    }
  }
  /** Words of a part without a result. False when there is one. */
  function empty(name, part, behind) {
    if (part.state === 'done') return false;
    const running = part.state === 'running';
    card(name, part.state, part.state === 'failed' ? 'warn' : '', label({running: 'running', failed: 'failed', stopped: 'none'}[part.state] || 'waiting'),
      part.state === 'failed' ? label(behind ? 'failedServer' : 'failedHint') : '', behind && part.state === 'failed' ? 'next' : '');
    return true;
  }
  const country = code => /^[A-Z]{2}$/.test(code || '') ? getCountryName(code) : '';

  function drawSpeed(part, behind) {
    const running = part.state === 'running';
    const now = running ? (part.part === 'up' ? part.now : part.now ?? 0) : part.down;
    turn(now || 0);
    write(el('now'), now == null ? '—' : (part.state === 'done' && part.down_least ? '> ' : '') + number(now));
    el('now').toggleAttribute('data-long', el('now').textContent.length > 5);
    write(el('phase'), running ? part.part ? label('part.' + part.part) : label('part.delay') : t('col.mbps'));
    const wanting = running || part.state === 'waiting' ? '…' : label('none');
    const mbps = (value, least) => value == null ? wanting : (least ? '> ' : '') + number(value) + ' ' + t('col.mbps');
    facts(el('speed-facts'), [[uiLabel('unblock.flow.down'), mbps(part.down, part.down_least)], [uiLabel('unblock.flow.up'), mbps(part.up, part.up_least)],
      [label('delay'), part.delay_ms == null ? wanting : ms(part.delay_ms)]]);
    if (empty('speed', part, behind)) return;
    const tone = {'4k': 'good', hd: 'good', web: 'warn', slow: 'bad'}[part.good];
    card('speed', 'done', tone, label('speed.' + part.good), label('speed.' + part.good + (part.good === 'slow' && line.way === 'none' ? 'Own' : 'Hint')), behind && tone !== 'good' ? 'next' : '');
  }

  /** On no list, and still no ordinary address: what sites take it for. Empty for an ordinary one. */
  const seenAs = part => list(part.signs).length ? label('address.seen', {name: label('sign.' + part.signs[0])}) : part.kind === 'hosting' ? label('address.seen', {name: label('kind.hosting')}) : '';
  function drawAddress(part, behind) {
    const asked = part.state === 'done';
    facts(el('address-facts'), asked ? [
      [label('ip'), part.address], [label('country'), country(part.country) || label('none')], [label('provider'), part.provider || label('none')],
      [label('kind'), label('kind.' + (part.kind || 'none'))],
      [label('knownAs'), list(part.signs).length ? list(part.signs).map(sign => label('sign.' + sign)).join(', ') : label(part.known ? 'sign.neither' : 'none'), list(part.signs).length ? 'warn' : ''],
      [label('lists'), list(part.lists).length ? list(part.lists).join(', ') : part.asked ? label('listsNone', {count: part.asked}) : label('none'), list(part.lists).length ? 'bad' : '']] : []);
    if (empty('address', part, behind)) return;
    const noted = seenAs(part);
    if (part.verdict === 'listed') card('address', 'done', 'bad', label('address.listed'), label(behind ? 'address.listedHint' : 'address.listedOwn'), behind ? 'next' : '');
    else if (part.verdict === 'clean') card('address', 'done', noted ? 'warn' : 'good', noted || label('address.clean'), label(noted ? 'address.noted' : part.known ? 'address.cleanPlain' : 'address.cleanOnly'));
    else card('address', 'done', 'warn', label('address.unknown'), label('address.unknownHint'));
  }

  function drawLeaks(part, behind) {
    const tones = {ok: 'good', none: 'good', leak: 'bad', open: '', unknown: 'warn'};
    const rows = part.rows || {}, names = list(part.resolvers).join(', ');
    const row = name => [label('leak.' + name), rows[name] === 'open' && name === 'dns' && names ? label('leak.dns.open', {names}) : label(`leak.${name}.${rows[name]}`, {names}), tones[rows[name]]];
    facts(el('leaks-facts'), part.state === 'done' ? ['address', 'dns', 'ipv6', 'webrtc'].map(row) : []);
    if (empty('leaks', part, behind)) return;
    const whole = page.state().canDevice && !part.device;       // One switch covers all programs, and the browser with them.
    if (part.verdict === 'open') card('leaks', 'done', '', label('leaks.open'), line.way === 'none' ? label('leaks.openHint') : '', line.way === 'none' ? 'connect' : '');
    else if (part.verdict === 'past') card('leaks', 'done', 'bad', label('leaks.past'), label('leaks.pastHint'), whole ? 'whole' : '');
    else if (part.verdict === 'leak') card('leaks', 'done', 'bad', label('leaks.leak'), label(rows.address !== 'leak' && whole ? 'leaks.wholeHint' : 'leaks.leakHint'), rows.address !== 'leak' && whole ? 'whole' : 'next');
    else card('leaks', 'done', part.verdict === 'ok' ? 'good' : 'warn', label('leaks.' + part.verdict), part.verdict === 'partly' ? label('leaks.partlyHint') : part.device ? label('leaks.okHint') : label('leaks.okBrowser'));
  }

  function draw() {
    if (!box || !page) return;
    turn ??= dial(el('dial'));
    const busy = starting || switching || Boolean(line?.running), none = {state: starting ? 'waiting' : 'stopped'};
    const now = line || {way: page.state().on ? 'server' : 'none', speed: none, address: none, leaks: none};
    const behind = now.way === 'server';
    write(el('what'), now.code ? '' : label('what.' + now.way));
    drawSpeed(now.speed, behind);
    drawAddress(now.address, behind);
    drawLeaks(now.leaks, behind);
    el('again').hidden = busy;
    // Before the first check: what it costs and who is asked. Nothing begins without a press.
    const asks = !busy && !line;
    box.toggleAttribute('data-asks', asks);
    if (asks !== offered) { offered = asks; el('who').open = asks; }
    el('again').className = asks ? 'ob-go' : 'ob-quiet';
    write(el('again-word'), line && !line.code ? label('again') : shell('checkRun'));
    write(el('again-size'), asks ? label('upTo') : '');
    el('stop').hidden = !busy || switching || halted;
    el('share').hidden = !shareable();
    if (el('write')) el('write').hidden = busy;
    for (const button of box.querySelectorAll('.ob-check-act')) button.disabled = busy;
    const moved = !busy && line && !line.code && (line.moved || seenFor !== place());
    write(el('note'), switching ? uiLabel('unblock.phase.starting') : failed || (moved ? label('moved') : !busy && !line && exposes() ? label('real') : ''));
  }

  /**
   * A result that is worth a picture: of a connection that works well and hides the person. Nothing else gets there,
   * and the country only when the address of the server was seen to be another one than that of the person. The words
   * beside the picture say "right now", so an old result is measured again first. What this page calls "seen as a VPN"
   * is no clean address in the picture either.
   */
  function shareable() {
    if (!window.pwbCard || !line || line.running || line.code || line.moved || starting || switching || seenFor !== place() || line.way !== 'server') return null;
    const {speed, address, leaks} = line;
    if (Date.now() / 1000 - line.at > FRESH || speed.state !== 'done' || speed.good === 'slow' || ['leak', 'past'].includes(leaks.verdict)) return null;
    return {down: speed.down, least: speed.down_least, share: share(speed.down), delay: speed.delay_ms, free: page.state().free,
      clean: address.state === 'done' && address.verdict === 'clean' && !seenAs(address), hidden: leaks.state === 'done' && leaks.verdict === 'ok',
      country: leaks.state === 'done' && leaks.rows?.address === 'ok' && address.state === 'done' ? address.country : null};
  }

  let job = '';
  /** The person always hides the address, and now there is nothing to hide behind. */
  const exposes = () => page.state().hides && !page.state().on;
  async function look() {
    if (looking) return;
    looking = true;
    let misses = 0;
    try {
      while (line?.running) {
        await wait(LOOK_MS);
        try {
          line = (await ask('check.now')).line;
          misses = 0;
        } catch (error) { if (++misses > 5) throw error; }      // One lost answer does not end a check.
        draw();
      }
    } catch { failed = label('failedHint'); line = null; } finally {
      looking = false;
      draw();
    }
  }
  /** What the service says about this very check. It begins a moment after the answer, and until then it tells the last one. */
  async function first() {
    for (let turns = 0; turns < 60 && !halted; turns++) {
      const {line: now} = await ask('check.now');
      if (now && (!now.job || now.job === job)) return now;
      await wait(150);
    }
    if (halted) return null;
    throw Error('unavailable');
  }
  async function start() {
    if (starting || switching || line?.running) return;
    starting = true;
    halted = false;
    failed = job = '';
    line = null;
    seenFor = place();
    draw();
    try {
      // The browser itself asks a server for its address, past the connection. So the question comes before everything else.
      const agree = exposes();
      if (agree && !window.confirm(uiLabel('unblock.err.showsAddress'))) throw Object.assign(Error('no'), {code: 'cancelled'});
      const browser = await browserAddresses();
      const wish = {...(browser && {browser}), ...(agree && {agree})};
      if (!halted) job = (await ask('check.line', wish).catch(error => {
        // The service knows of a wish that this page has not read yet.
        if (error.code !== 'shows_address') throw error;
        if (!window.confirm(uiLabel('unblock.err.showsAddress'))) throw Object.assign(Error('no'), {code: 'cancelled'});
        return ask('check.line', {...wish, agree: true});
      })).job;
      if (halted && job) await ask('cancel', {job});
      line = await first();
      if (line?.code) failed = label('notReady');
    } catch (error) {
      // After a reload of the page, or in a second window: the check that runs already is as good as a new one.
      const now = error.code === 'busy' && (await ask('check.now').catch(() => ({}))).line;
      if (now?.running) [line, job] = [now, now.job];
      else failed = error.code === 'cancelled' ? '' : label(error.code === 'busy' ? 'busy' : 'failedHint');
    } finally {
      starting = false;
      draw();
    }
    if (line?.running) look();
  }
  function stopLine() {
    halted = true;
    draw();
    if (job) ask('cancel', {job}).catch(() => {});
  }
  /** The panel is open: show the last result of this very connection, or ask whether to measure. */
  function open(bridge) {
    page = bridge;
    if (line?.running) return look();
    const old = !line || line.code || line.moved || seenFor !== place() || Date.now() / 1000 - line.at > FRESH;
    if (old && !starting) {
      line = null;
      failed = '';
    }
    draw();
  }
  /** The last result of this very connection in a few words, for the button on the page. */
  function summary(bridge) {
    page = bridge;
    if (!line || line.running || line.moved || seenFor !== place() || line.speed.state !== 'done') return '';
    const part = line.address, word = part.state === 'done' && {clean: seenAs(part) || label('address.clean'), listed: label('address.listed')}[part.verdict];
    return [number(line.speed.down) + ' ' + t('col.mbps'), word && word.charAt(0).toLocaleLowerCase(lang) + word.slice(1)].filter(Boolean).join(' · ');
  }
  if (box) {
    el('again').addEventListener('click', start);
    el('stop').addEventListener('click', stopLine);
    el('share').addEventListener('click', () => {
      const facts = shareable();
      if (!facts) return draw();
      pwbCard.open(() => pwbCard.line(facts));
    });
    el('write')?.addEventListener('click', () => {
      const codes = [];
      if (line?.code) codes.push(line.code);
      if (failed || line?.speed?.state === 'failed' || line?.address?.state === 'failed' || line?.leaks?.state === 'failed') codes.push('check_failed');
      if (line?.speed?.good === 'slow') codes.push('speed_slow');
      if (line?.address?.verdict === 'listed') codes.push('address_listed');
      if (line?.leaks?.verdict === 'leak') codes.push('leaks_leak');
      if (line?.leaks?.verdict === 'past') codes.push('leaks_past');
      reportProblem('check', ...codes, {pressed: 'check'});
    });
    box.addEventListener('click', async event => {
      const act = event.target.closest('.ob-check-act')?.dataset.act;
      if (!act || starting || switching || line?.running) return;
      if (act !== 'next') return page[act]();
      switching = true;
      failed = '';
      draw();
      const there = await page.next();
      switching = false;
      if (there === true) return start();
      failed = there === false ? label('nextFailed') : '';
      draw();
    });
  }

  // ---- Found proxies -----------------------------------------------------------------

  let known = {}, fast = 5, run = null, shown = [], asked = false;
  const order = {clean: false, fast: false, first: false}, watchers = new Set();
  const of = proxy => known[proxy];
  const isFast = row => Number(row?.mbps) >= fast, isClean = row => row?.clean === 'clean';
  const changed = () => { for (const tell of watchers) tell(); };
  /** The service asks only public proxies without a login: the results are kept under their addresses. */
  const can = proxy => /^(https?|socks4|socks5h?):\/\/(\[[\da-f:.]{2,45}\]|[a-z\d.-]{1,253}):\d{1,5}$/i.test(proxy) &&
    !/\/\/(10|127|192\.168|169\.254|172\.(1[6-9]|2\d|3[01]))\./.test(proxy);
  async function load() {
    try {
      const reply = await ask('check.known');
      known = reply.rows || {};
      fast = reply.fast || fast;
      const {proxies} = await ask('check.now');
      if (proxies?.state === 'running' && !run) follow(proxies.job, proxies.total);
      asked = true;
    } catch { asked = null; }           // Without the service there is nothing to press.
    changed();
  }
  async function follow(id, total) {
    run = {job: id, done: 0, total};
    changed();
    let end = null, misses = 0;
    try {
      while (!end) {
        await wait(700);
        const {proxies} = await ask('check.now').catch(() => ({}));
        if (proxies?.job !== id) { if (++misses > 8) break; continue; }
        misses = 0;
        known = {...known, ...proxies.rows};
        run = {job: id, done: proxies.done, total: proxies.total};
        if (proxies.state !== 'running') end = proxies;
        changed();
      }
    } catch {} finally {
      run = null;
      changed();
    }
    return end;
  }
  /** Measure these proxies. The answer is what the service says in the end, or null. */
  async function measure(proxies, parts = {}) {
    proxies = proxies.filter(can);
    if (run || !proxies.length) return null;
    run = {job: '', done: 0, total: proxies.length};
    changed();
    try {
      const {job: id} = await ask('check.proxies', {proxies: proxies.slice(0, 200), ...parts});
      const end = await follow(id, proxies.length);
      if (end && end.state !== 'failed') return end;
      toast(label('failedHint'), true);
      return null;
    } catch (error) {
      run = null;
      changed();
      toast(label(error.code === 'busy' ? 'busy' : 'failedHint'), true);
      return null;
    }
  }
  const stop = () => run?.job && ask('cancel', {job: run.job}).catch(() => {});

  /** The loaded rows in the order and with the filters of the person. */
  function arrange(rows) {
    const had = shown.length > 0;
    shown = rows.map(row => String(row.proxy)).filter(can);
    // The list may come after the answer about the checks. Then the bar above it has to appear now.
    if (had !== shown.length > 0) queueMicrotask(drawBar);
    let result = rows.filter(row => (!order.clean || isClean(of(row.proxy))) && (!order.fast || isFast(of(row.proxy))));
    if (order.first) result = [...result].sort((a, b) => (Number(of(b.proxy)?.mbps) || 0) - (Number(of(a.proxy)?.mbps) || 0));
    return result;
  }
  function speedText(row) {
    if (!row || !row.tried || row.silent) return '';
    return row.mbps == null ? shell('signSilent') : (row.least ? '> ' : '') + number(row.mbps) + ' ' + t('col.mbps');
  }
  const cleanText = row => shell(!row ? 'notChecked' : row.clean === 'clean' ? 'signClean' : row.clean === 'listed' ? 'signListed' : row.silent ? 'signDead' : row.clean ? 'signUnknown' : 'notChecked');
  /** The signs of one row. Nothing is said before the first check of the list, so that the list stays quiet. */
  function mark(item, row) {
    const seen = of(row.proxy);
    if (!asked || (!seen && !Object.keys(known).length)) return '';
    const signs = make('div', 'shell-signs');
    const speed = speedText(seen);
    if (speed) {
      const sign = make('span', 'shell-sign', speed);
      sign.dataset.tone = seen.mbps == null ? 'warn' : isFast(seen) ? 'good' : '';
      signs.append(sign);
    }
    const sign = make('span', 'shell-sign', cleanText(seen));
    sign.dataset.tone = seen?.silent ? 'warn' : {clean: 'good', listed: 'bad'}[seen?.clean] || '';
    if (list(seen?.lists).length) sign.title = seen.lists.join(', ');
    if (seen?.clean || !speed) signs.append(sign);         // Only the speed was asked: nothing is said about the lists.
    if (seen?.tor) signs.append(make('span', 'shell-sign', 'Tor'));
    item.append(signs);
    return [speed, (seen?.clean || !speed) && cleanText(seen)].filter(Boolean).join(' · ');
  }

  const bar = $('shell-check');
  function drawBar() {
    if (!bar) return;
    bar.hidden = !asked || !shown.length;
    const start = $('shell-check-run'), end = $('shell-check-stop');
    start.hidden = Boolean(run);
    end.hidden = !run;
    write($('shell-check-state'), run ? shell('checkedOf', {done: fmt(run.done), total: fmt(run.total)}) : shell('checkCost'));
    $('shell-check-bar').hidden = !run;
    $('shell-check-bar').max = run?.total || 1;
    $('shell-check-bar').value = run?.done || 0;
    bar.querySelector('.shell-check-chips').hidden = !Object.keys(known).length;      // Before the first check there is nothing to choose from.
    for (const name of Object.keys(order)) {
      const chip = $('shell-check-' + name);
      chip.setAttribute('aria-pressed', String(order[name]));
    }
  }
  if (bar) {
    watchers.add(drawBar);
    $('shell-check-run').addEventListener('click', () => measure(shown));
    $('shell-check-stop').addEventListener('click', stop);
    for (const name of Object.keys(order)) {
      $('shell-check-' + name).addEventListener('click', () => { order[name] = !order[name]; changed(); });
    }
    const boxes = [$('shell-need-fast'), $('shell-need-clean')];
    watchers.add(() => { $('shell-need').hidden = asked !== true; });
    for (const item of boxes) item.addEventListener('change', () => { $('shell-need-hint').hidden = !boxes.some(one => one.checked); });
    // The service belongs to the desktop application. Elsewhere there is nobody to ask, and nothing is shown.
    let place = '';
    const visited = () => {
      if (!state.line_check || !['results', 'scan'].includes(currentTab)) place = '';
      else if (place !== currentTab) { place = currentTab; load(); }
    };
    document.addEventListener('pwb:tab', visited);
    document.addEventListener('pwb:state', visited);
    visited();
  }
  /** What the person has ticked before a search, or null. */
  function need() {
    const wish = {fast: Boolean($('shell-need-fast')?.checked), clean: Boolean($('shell-need-clean')?.checked)};
    return asked && (wish.fast || wish.clean) ? wish : null;
  }
  document.addEventListener('pwb:language', () => { draw(); changed(); });

  /** After a search with "only fast" or "only clean": measure what was found and give back what fits, the fastest first. */
  async function sift(proxies, need, want, tell) {
    const say = () => run && tell(shell('sifting', {done: fmt(run.done), total: fmt(run.total)}));
    watchers.add(say);
    try {
      if (!await measure(proxies, {speed: need.fast, clean: need.clean})) return null;
    } finally { watchers.delete(say); }
    order.clean = need.clean;
    order.fast = need.fast;
    const fits = proxies.filter(name => (!need.clean || isClean(of(name))) && (!need.fast || isFast(of(name))));
    if (need.fast) fits.sort((a, b) => of(b).mbps - of(a).mbps);
    changed();
    return fits.slice(0, want);
  }

  window.pwbCheck = {open, draw, summary, need, arrange, mark, of, can, measure, stop, sift, speedText, cleanText, onChange: tell => watchers.add(tell),
    ready: () => asked === true, busy: () => Boolean(run), load, narrowed: () => order.clean || order.fast,
    reset: () => { order.clean = order.fast = false; changed(); }, limits: () => ({fast})};
})();
