// Many own proxies: an address that changes by itself, a separate address for each browser profile, and a check by
// the clock. The first two are drawn by the Internet page, which gives its tools; the check also stands on its own.
(() => {
  'use strict';
  const label = (key, values) => uiLabel('own.' + key, values);
  const key = name => 'workspace.own.' + name;
  const node = (tag, className = '', ...children) => {
    const item = document.createElement(tag);
    if (className) item.className = className;
    item.append(...children);
    return item;
  };
  const said = (tag, name, className = '') => {
    const item = node(tag, className, label(name));
    item.dataset.i18n = key(name);
    return item;
  };
  const write = (item, text) => { if (item.textContent !== text) item.textContent = text; };
  const button = (name, run, className = 'button light') => {
    const item = said('button', name, className);
    item.type = 'button';
    item.addEventListener('click', run);
    return item;
  };
  const number = (id, value, min, max) => {
    const item = node('input');
    Object.assign(item, {type: 'number', id, value: String(value), min: String(min), max: String(max), step: '1', required: true, autocomplete: 'off', inputMode: 'numeric'});
    return item;
  };
  const clock = at => new Intl.DateTimeFormat(lang, {hour: '2-digit', minute: '2-digit'}).format(new Date(at * 1000));
  const country = code => /^[A-Za-z]{2}$/.test(code || '') ? new Intl.DisplayNames([lang], {type: 'region'}).of(code.toUpperCase()) : '';

  // ---- A new address every N minutes -------------------------------------------

  const turnRoot = document.getElementById('ob-every');
  const turn = {};
  function buildTurn(kit) {
    turn.minutes = number('ob-every-minutes', 10, 1, 1440);
    turn.set = said('button', 'turnOn', 'button light');
    turn.off = button('turnOff', () => kit.work('ip', () => kit.act('address.every', {minutes: 0})));
    turn.now = node('p', 'hint');
    turn.now.setAttribute('role', 'status');
    const form = node('form', 'own-line', node('label', '', said('span', 'every'), turn.minutes, said('span', 'minutes')), turn.set, turn.off);
    form.addEventListener('submit', event => {
      event.preventDefault();
      kit.work('ip', async () => {
        await kit.act('address.every', {minutes: Number(turn.minutes.value)});
        turn.minutes.blur();
      });
    });
    turnRoot.replaceChildren(form, turn.now);
  }
  function renderTurn(kit) {
    const state = kit.view?.many?.turn;
    turnRoot.hidden = !state;
    if (!state) return;
    if (!turn.set) buildTurn(kit);
    const on = state.minutes > 0;
    if (on && document.activeElement !== turn.minutes && turn.seen !== state.minutes) turn.minutes.value = String(state.minutes);
    turn.seen = state.minutes;
    turn.off.hidden = !on;
    turn.set.hidden = on && Number(turn.minutes.value) === state.minutes;
    turn.set.dataset.i18n = key(on ? 'save' : 'turnOn');
    write(turn.set, label(on ? 'save' : 'turnOn'));
    turn.minutes.oninput = () => renderTurn(kit);
    write(turn.now, !on ? '' : state.why ? label('why.' + state.why) : state.at ? label('turnNext', {time: clock(state.at), count: state.among}) : label('turnLater'));
  }

  // ---- A separate address for a browser profile ----------------------------------

  const portsRoot = document.getElementById('ob-ports-body');
  const ports = {};
  function buildPorts(kit) {
    ports.server = node('select');
    ports.server.id = 'ob-ports-server';
    ports.add = said('button', 'portAdd', 'button primary');
    ports.form = node('form', 'ob-inline', node('label', '', said('span', 'portServer'), ports.server), ports.add);
    ports.none = said('p', 'portNone', 'hint');
    ports.list = node('ul', 'own-ports');
    ports.how = node('div', '', said('p', 'portHow', 'hint'), said('p', 'portCalls', 'hint'));
    ports.form.addEventListener('submit', event => {
      event.preventDefault();
      addPort(kit);
    });
    portsRoot.replaceChildren(said('p', 'portHint', 'hint'), ports.form, ports.none, ports.list, ports.how);
  }
  function addPort(kit) {
    const id = ports.server.value;
    return kit.work('ports', async () => {
      if (!await kit.needComponent([() => label('portAdd'), () => addPort(kit)])) return;
      await kit.act('port.add', {id});
    });
  }
  function portRow(kit, row, browser, own) {
    const line = node('li'), name = node('strong', '', row.name || label('portGone'));
    const words = row.state === 'on' ? row.ok === false ? 'portDead' : row.ok ? 'portWorks' : 'portReady' : {busy: 'portBusy', gone: 'portNoServer', invalid: 'portInvalid'}[row.state] || 'portStarting';
    const state = node('p', 'hint', [country(row.country), label(words)].filter(Boolean).join(' · '));
    if (row.state !== 'on' || row.ok === false) state.classList.add('own-bad');
    const address = node('code', '', row.address);
    address.dir = 'ltr';
    const actions = node('div', 'ob-actions');
    if (browser && row.state === 'on') actions.append(button('portOpen', () => kit.work('ports', () => kit.act('port.browser', {id: row.id}))));
    actions.append(button('portCopy', () => kit.work('ports', () => kit.copy('ports', row.address))));
    if (own.length || ports.moving === row.port) {
      const change = button('portMove', () => {
        ports.moving = ports.moving === row.port ? null : row.port;
        renderPorts(kit);
        portsRoot.querySelector(ports.moving ? '.own-move select' : `[data-port="${row.port}"] [aria-expanded]`)?.focus();
      });
      change.setAttribute('aria-expanded', String(ports.moving === row.port));
      actions.append(change);
    }
    actions.append(
      button('portRemove', () => {
        if (confirm(label('portRemoveAsk', {address: row.address}))) kit.work('ports', () => kit.act('port.remove', {id: row.id}));
      }));
    line.dataset.port = row.port;
    line.append(node('div', 'own-port', name, address), state, actions);
    if (ports.moving === row.port && own.length) {
      const server = node('select'), form = node('form', 'ob-inline own-move', node('label', '', said('span', 'portServer'), server), said('button', 'save', 'button primary'));
      server.append(...own.map(item => new Option(item.name, item.id)));
      form.addEventListener('submit', event => {
        event.preventDefault();
        const id = server.value;
        kit.work('ports', async () => {
          await kit.act('port.move', {port: row.port, id});
          ports.moving = null;
        });
      });
      line.append(said('p', 'portMoveHint', 'hint'), form);
    }
    return line;
  }
  function renderPorts(kit) {
    const state = kit.view?.many?.ports, section = document.getElementById('ob-ports');
    if (!state) return;
    if (!ports.list) buildPorts(kit);
    const taken = new Set(state.rows.map(row => row.id)), own = kit.nodes.filter(item => item.source === 'personal' && item.subscription !== undefined && !taken.has(item.id) && item.group !== 'found');
    const signature = lang + JSON.stringify([state, ports.moving, own.map(item => [item.id, item.name])]);
    if (section.dataset.signature === signature) return;
    section.dataset.signature = signature;
    const before = ports.server.value;
    ports.server.replaceChildren(...own.map(item => new Option(item.name, item.id)));
    if (own.some(item => item.id === before)) ports.server.value = before;
    const full = state.rows.length >= state.most;
    ports.form.hidden = !own.length || full;
    ports.none.hidden = own.length > 0 && !full;
    ports.none.dataset.i18n = key(full ? 'portFull' : state.rows.length ? 'portAll' : 'portNone');
    write(ports.none, label(full ? 'portFull' : state.rows.length ? 'portAll' : 'portNone', {count: state.most}));
    ports.how.hidden = !state.rows.length;
    ports.list.replaceChildren(...state.rows.map(row => portRow(kit, row, state.browser, own)));
  }

  window.renderOwnProxies = kit => {
    if (turnRoot) renderTurn(kit);
    if (portsRoot) renderPorts(kit);
  };

  // ---- A check by the clock ------------------------------------------------------

  function watchCard(root, title) {
    const id = root.id, every = number(id + '-minutes', 60, 10, 1440), least = number(id + '-least', 5, 1, 100000);
    const set = said('button', 'turnOn', 'button primary'), off = button('turnOff', () => send({action: 'watch.every', minutes: 0}));
    const now = node('p', 'own-now'), hint = said('p', 'watchHint', 'hint'), quiet = said('p', 'watchQuiet', 'hint');
    const form = node('form', 'own-line', node('label', '', said('span', 'watchEvery'), every, said('span', 'minutes')),
      node('label', '', said('span', 'watchLeast'), least), set, off);
    let state = null, timer, busy = false, touched = false, problem = '', asked = 0;
    now.setAttribute('role', 'status');
    root.replaceChildren(...(title ? [said('h2', 'watchTitle')] : []), form, now, hint, quiet);
    root.hidden = true;

    function draw() {
      if (!state) return;
      root.hidden = false;
      const on = state.minutes > 0, last = state.last, lines = [];
      if (on && !touched) [every.value, least.value] = [String(state.minutes), String(state.least)];
      off.hidden = !on;
      set.hidden = on && Number(every.value) === state.minutes && Number(least.value) === state.least;
      set.dataset.i18n = key(on ? 'save' : 'turnOn');
      write(set, label(on ? 'save' : 'turnOn'));
      set.disabled = off.disabled = busy;
      quiet.hidden = state.messages;
      if (problem) lines.push(problem);
      else if (on && state.running) lines.push(state.total ? label('watchRunning', {done: Math.min(state.done, state.total), total: state.total}) : label('watchStart'));
      else if (on && state.offline) lines.push(label('watchOffline', {time: clock(state.next)}));
      else if (on && last && !last.total) lines.push(label('watchNone'));
      else if (on && last) {
        lines.push(label('watchResult', {working: last.working, total: last.total, time: clock(last.at)}));
        if (state.next) lines.push(label('watchNext', {time: clock(state.next)}));
      }
      if (on && last?.skipped && !state.running) lines.push(label('watchSkipped', {count: last.skipped}));
      write(now, lines.join(' '));
      now.classList.toggle('own-bad', Boolean(problem || on && !state.running && !state.offline && last?.low));
    }
    async function ask(body) {
      const reply = await api('/api/unblock', body, {timeoutMs: 30000});
      if (reply?.ok !== true) throw reply;
      return reply;
    }
    async function send(body) {
      if (busy) return;
      busy = true;
      asked += 1;                               // An answer that is still on its way knows nothing of this press.
      problem = '';
      draw();
      try {
        await ask(body);
        touched = false;
      } catch {
        problem = label('failed');
      } finally {
        busy = false;
        await look();
      }
    }
    let seen = false;
    // A look in the background never takes a button away from the person.
    async function look() {
      clearTimeout(timer);
      const mine = ++asked;
      if (seen && !document.hidden) {
        try {
          const reply = await ask({action: 'many.state'});
          if (mine !== asked) return;
          state = reply.many.watch;
        } catch {}
      }
      if (mine !== asked) return;
      draw();
      if (seen && !document.hidden) timer = setTimeout(look, state?.running ? 1500 : 5000);
    }
    for (const item of [every, least]) item.addEventListener('input', () => { touched = true; draw(); });
    form.addEventListener('submit', event => {
      event.preventDefault();
      send({action: 'watch.every', minutes: Number(every.value), least: Number(least.value)});
    });
    document.addEventListener('pwb:language', draw);
    document.addEventListener('visibilitychange', () => {
      if (document.hidden) clearTimeout(timer);
      else if (seen) look();
    });
    // The card stands on a page and inside a panel that opens in its own way, so its place on the screen decides.
    new IntersectionObserver(rows => {
      seen = rows.at(-1).isIntersecting;
      look();
    }).observe(root.closest('details') || root.parentElement);
  }
  // Only the desktop application has the service that keeps the clock.
  if (document.querySelector('.nav[data-tab=unblock]:not([data-unavailable])')) {
    for (const [id, title] of [['own-watch', true], ['ob-watch-body', false]]) {
      const root = document.getElementById(id);
      if (root) watchCard(root, title);
    }
  }
})();
