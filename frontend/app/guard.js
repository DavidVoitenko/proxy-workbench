// Protection from strangers' servers: what is measured now, what was stopped, and the question before strangers
// replace the person's own server. unblock.js hands every new state to `pwbGuardState`. A page that has a place for
// the rows calls `pwbGuardRows(box)`. Names of sites and servers reach the page only as text.
(() => {
  const label = (key, values) => uiLabel('unblock.guard.' + key, values);
  const sealLabel = (key, values) => uiLabel('unblock.seal.' + key, values);
  const quoted = name => '\u2068' + name + '\u2069';
  const time = stamp => new Date(stamp * 1000).toLocaleTimeString(lang, {hour: '2-digit', minute: '2-digit'});
  const boxes = new Map();                  // Place -> 'now', 'rows' or both.
  let state = null, busy = '', failed = '', always = false, dismissed = 0, drawn = '';

  function make(tag, cls = '', text = '') {
    const item = document.createElement(tag);
    if (cls) item.className = cls;
    if (text) item.textContent = text;
    return item;
  }
  function press(key, cls, run, values) {
    const item = make('button', cls, label(key, values));
    item.type = 'button';
    item.disabled = Boolean(busy);
    item.dataset.guard = key + (values?.site || '');
    item.addEventListener('click', run);
    return item;
  }
  async function send(name, fields = {}) {
    if (busy) return;
    busy = name;
    failed = '';
    draw();
    try {
      const reply = await api('/api/unblock', {action: name, ...fields}, {timeoutMs: 60000});
      if (reply?.ok !== true) failed = name;
      const now = await api('/api/unblock', {action: 'state'});
      if (now?.ok === true) state = now;
    } catch {
      failed = name;
    }
    busy = '';
    draw();
  }

  // ---- What is protected now ----------------------------------------------------

  const on = () => state?.session?.phase === 'connected';
  // Another program or the person can take the browser off the connection. What was measured is then not about him.
  const past = () => on() && state.session.sites === 'direct';
  const answers = {
    address: {yes: 'address.yes', no: 'address.no', unknown: 'address.unknown'},
    sites: {yes: 'sites.yes', no: 'sites.no', unknown: 'sites.unknown'},
    plain: {yes: 'plain.yes', no: 'plain.no', unknown: 'plain.no'},
    server: {yes: 'server.yes', no: 'server.no', unknown: 'server.no'}
  };
  const marks = {yes: 'm5 12.5 4.5 4.5L19 7.5', no: 'M12 6v8m0 4h.01', unknown: 'M7 12h10'};
  function mark(kind) {
    const item = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
    item.setAttribute('viewBox', '0 0 24 24');
    item.setAttribute('aria-hidden', 'true');
    const line = document.createElementNS('http://www.w3.org/2000/svg', 'path');
    line.setAttribute('d', marks[kind]);
    item.append(line);
    return item;
  }
  function now() {
    const card = make('section', 'pw-guard-now'), seen = state.guard?.seen || {};
    card.append(make('h3', '', label('now')));
    if (!on()) {
      card.append(make('p', '', label('off')));
      return card;
    }
    const list = make('ul');
    if (past()) {
      const item = make('li');
      item.dataset.kind = 'no';
      item.append(mark('no'), make('b', '', label('direct')));
      list.append(item);
      const fix = make('button', 'ob-go', uiLabel('unblock.reach.use'));
      fix.type = 'button';
      fix.dataset.obOpen = '';              // The sheet closes: what the system answers stands on the first page.
      fix.addEventListener('click', () => document.getElementById('ob-whole')?.click());
      card.append(list, fix);
      return card;
    }
    for (const name of Object.keys(answers)) {
      const row = seen[name];
      const quality = name === 'server' ? (row?.quality || state.guard?.server_quality || state.session?.current?.identity || '') : '';
      if (name === 'plain' && !state.guard?.guards || name === 'server' && !row && !quality) continue;
      const kind = name === 'server' && row?.ok === false ? 'no'
        : name === 'server' && quality ? (quality === 'checked' ? 'yes' : 'no')
        : !row || row.ok === null ? 'unknown' : row.ok ? 'yes' : 'no';
      // Traffic without encryption is refused by a rule. Until that was tried, nothing is promised.
      const key = name === 'plain' && !row ? 'plain.wait' : answers[name][kind];
      const textValue = name === 'server' && row?.ok === false ? label('server.no')
        : name === 'server' && ['checked', 'unverified', 'plain'].includes(quality) ? sealLabel('way.' + quality)
        : label(key);
      const item = make('li'), text = make('span');
      item.dataset.kind = kind;
      text.append(make('b', '', textValue));
      if (row) text.append(make('small', '', [row.sites?.length && quoted(row.sites.join(', ')), label('at', {time: time(row.at)})].filter(Boolean).join(' · ')));
      item.append(mark(kind), text);
      list.append(item);
    }
    card.append(list, press(busy === 'guard.look' ? 'looking' : 'look', 'ob-quiet', () => send('guard.look')));
    return card;
  }

  // ---- One row for each protection ------------------------------------------------

  function row(name, {values, more = [], toggle, says = name + '.text', heading, body} = {}) {
    const item = make('section', 'pw-guard-row'), text = make('div');
    const title = make('b', '', heading ?? label(name + '.title')), about = make('p', '', body ?? label(says, values));
    text.append(title, about, ...more);
    item.append(text);
    if (toggle) {
      const button = make('button', 'pw-switch');
      button.type = 'button';
      button.setAttribute('role', 'switch');
      button.setAttribute('aria-checked', String(toggle.on));
      button.setAttribute('aria-label', title.textContent);
      button.disabled = Boolean(busy);
      button.dataset.guard = name;
      const thumb = make('span', 'pw-switch-thumb');
      thumb.setAttribute('aria-hidden', 'true');
      button.append(thumb);
      button.addEventListener('click', toggle.run);
      item.append(button);
    }
    return item;
  }
  const small = (key, values) => make('small', '', label(key, values));
  function stopped() {
    const more = [], found = state.guard?.stopped, opened = state.guard?.opened || [];
    if (found?.total) more.push(small('pages.count', {count: found.total}));
    for (const {site} of found?.pages || []) {
      const line = make('div', 'pw-guard-line');
      line.append(make('span', '', quoted(site)), press('open', 'ob-quiet', () => send('guard.open', {site}), {site}));
      more.push(line);
    }
    if (opened.length) more.push(small('pages.opened', {sites: quoted(opened.join(', '))}));
    if (failed === 'guard.open') more.push(small('failed'));
    if (found?.kinds?.mail) more.push(small('pages.mail'));
    more.push(small('pages.ports'), small('pages.limit'));
    return row('pages', {more});
  }
  function rows() {
    const {session = {}, options = {}, guard = {}, capabilities = {}} = state, found = [];
    if (on() && session.way !== 'without_server' && !session.device && session.sites !== 'closed') {
      const more = capabilities.device ? [press('calls.run', 'ob-quiet', () => send('start', {device: true}))] : [];
      if (failed === 'start') more.push(small('failed'));
      // "Your address is hidden" is said only when that was measured, and only while the browser is on the connection.
      const hidden = session.sites === 'connection' && guard.seen?.address?.ok === true;
      found.push(row('calls', {more, says: hidden ? 'calls.text' : 'calls.part'}));
    }
    if (options.device && !options.kill_switch) {
      found.push(row('wifi', {toggle: {on: false, run: () => send(session.running ? 'start' : 'save_options', {kill_switch: true})}}));
    }
    found.push(stopped());
    found.push(row('forged', {more: [guard.forged && small('forged.count', {count: guard.forged}), small('forged.limit')].filter(Boolean)}));
    found.push(row('checkedOnly', {heading: sealLabel('checkedOnly.title'), body: sealLabel('checkedOnly.text'),
      toggle: {on: options.checked_only === true, run: () => send('save_options', {checked_only: options.checked_only !== true})}}));
    found.push(row('own', {toggle: {on: !guard.helpers, run: () => send('guard.save', {helpers: !guard.helpers})}}));
    return found;
  }

  // ---- The question and the news on the main page -----------------------------------

  // An own server that only does not open one site works on after the answer "stay", and nothing is left to ask.
  const asks = (found = state) => {
    const {why, waiting} = found?.guard?.silent || {why: 'sites', waiting: true};
    return !(why === 'sites' && waiting) && (!why || ['sites', 'address'].includes(why));
  };
  /** What has happened, for the large line of the page. The card below it only asks. */
  const happened = found => {
    if (!asks(found)) return '';
    const {why, waiting} = found.guard.silent;
    return label(why ? 'ask.' + why : waiting ? 'ask.waiting' : 'ask.title');
  };
  function question() {
    const guard = state?.guard, card = make('div', 'pw-guard-ask ob-glass');
    if (asks()) {
      const {name, waiting, why} = guard.silent, closed = state.session?.sites === 'closed';
      if (name && !why) card.append(make('b', '', quoted(name)));
      card.append(make('p', '', [closed && label('ask.closed'), label('ask.risk')].filter(Boolean).join(' ')));
      const agree = make('label', 'pw-guard-always'), box = make('input');
      box.type = 'checkbox';
      box.checked = always;
      box.addEventListener('change', () => { always = box.checked; });
      agree.append(box, make('span', '', label('ask.always')));
      const line = make('div', 'pw-guard-line');
      // The answer without a risk stands first and is the strong one. The way out is the same as from every closed internet, below.
      const answered = waiting || why === 'address';
      if (!answered) line.append(press(why === 'sites' ? 'ask.stay' : 'ask.wait', 'ob-go', () => send('guard.answer', {connect: false})));
      line.append(press('ask.connect', answered ? 'ob-go' : 'ob-go ob-second', () => send('guard.answer', {connect: true, always})));
      if (failed) card.append(small('failed'));
      card.append(line, agree);
      return card;
    }
    if (state?.session?.phase === 'blocked' && state.session.code === 'server_forged') {
      card.append(make('b', '', label('left.title')), make('p', '', label('left.text')));
      return card;                             // The way back to the internet stands below the picture, as always.
    }
    const last = on() && guard?.stopped?.pages?.[0];
    if (last && last.at > dismissed && Date.now() / 1000 - last.at < 300) {
      card.append(make('b', '', label('page.title', {site: quoted(last.site)})), make('p', '', label('page.text')));
      const line = make('div', 'pw-guard-line');
      line.append(press('open', 'ob-quiet', () => send('guard.open', {site: last.site})),
        press('page.close', 'ob-quiet', () => { dismissed = last.at; draw(); }));
      card.append(line);
      if (failed === 'guard.open') card.append(small('failed'));
      return card;
    }
    if (guard?.left && guard.left > dismissed && Date.now() / 1000 - guard.left < 600) {
      const line = make('div', 'pw-guard-line');
      line.append(press('page.close', 'ob-quiet', () => { dismissed = guard.left; draw(); }));
      card.append(make('b', '', label('left.title')), make('p', '', label('left.text')), line);
      return card;
    }
    return null;
  }

  function fill(box, parts) {
    const focused = box.contains(document.activeElement) ? document.activeElement.dataset.guard : null;
    box.replaceChildren(...parts);
    if (focused) [...box.querySelectorAll('[data-guard]')].find(item => item.dataset.guard === focused)?.focus({preventScroll: true});
  }
  function draw() {
    if (!state) return;
    const {session = {}, options = {}, guard, capabilities} = state;
    // Only a change is drawn. A poll must not take the focus or speak to a screen reader again.
    const key = JSON.stringify([wordsNow(), busy, failed, dismissed, guard, capabilities, session.phase, session.code, session.way, session.device,
      session.sites, session.running, session.current?.identity, options.device, options.kill_switch, options.checked_only, boxes.size, Math.floor(Date.now() / 60000)]);
    if (key === drawn) return;
    drawn = key;
    for (const [box, part] of boxes) {
      if (box.isConnected) fill(box, [...(part === 'rows' ? [] : [now()]), ...(part === 'now' ? [] : rows())]);
      else boxes.delete(box);
    }
    if (!$('ob-guard-ask')) return;
    const place = $('ob-guard-ask'), card = question();
    place.hidden = !card;
    $('ob-hero').toggleAttribute('data-guard-asks', asks());
    fill(place, card ? [card] : []);
  }

  globalThis.pwbGuardAsks = happened;
  globalThis.pwbGuardState = found => {
    state = found;
    draw();
  };
  globalThis.pwbGuardRows = (box, part = '') => {
    box.classList.add('pw-guard');
    if (!boxes.has(box)) drawn = '';
    boxes.set(box, part);
    draw();
  };
  document.addEventListener('pwb:language', draw);
  if ($('ob-guard-rows')) globalThis.pwbGuardRows($('ob-guard-rows'), 'now');
  if ($('ob-guard-details')) globalThis.pwbGuardRows($('ob-guard-details'), 'rows');
})();
