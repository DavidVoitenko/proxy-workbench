// Two pages of "Internet": the whole of it to another computer, and everything away from this one. The service
// does the work (unblock/service_moving.py and service_undo.py); this file asks and draws. A tick appears only
// for a step that the service has looked at again. The last deletion happens after the application has closed:
// then this page waits for its one answer and says plainly when none comes.
(() => {
  'use strict';
  const el = id => document.getElementById('ob-' + id);
  const list = value => Array.isArray(value) ? value : [];
  const wait = time => new Promise(resolve => setTimeout(resolve, time));
  const LAST_LOOK_MS = 150000;
  let page = null, looked = null, saved = null, steps = [], running = false, heard = false, ended = false;
  const text = (key, values) => page.label(key, values);
  const lines = (box, rows) => box.replaceChildren(...rows.filter(Boolean).map(row => page.node('li', '', row)));

  // ---- To another computer ------------------------------------------------------

  function move(bridge) {
    page = bridge;
    forgetFile();
    lookInside();
  }
  function lookInside() {
    page.look('move', async () => {
      const found = await page.task('moving.look');
      lines(el('move-goes'), [text('move.servers', {count: found.servers}), found.subscriptions > 0 && text('move.subs', {count: found.subscriptions}),
        found.proxies > 0 && text('move.proxies', {count: found.proxies}), found.rented && text('move.rented'), text('move.choices')]);
      showLeft(found);
    });
  }
  const leftNames = new Set(['results', 'access_keys', 'guests', 'home_door', 'home_devices', 'home_exit', 'programs', 'ssh_key']);
  function showLeft(found) {
    lines(el('move-stays'), [found.proxies_locked && text('move.left.locked'),
      ...list(found.left).filter(name => leftNames.has(name)).map(name => text('move.left.' + name))]);
  }
  function forgetFile() {
    saved = null;
    el('move-result').hidden = true;
    el('move-result').replaceChildren();
  }
  function makeFile() {
    forgetFile();
    return page.work('move', async () => {
      saved = await page.task('moving.create');
      showLeft(saved);
      page.saveFile(saved.file);
      drawFile();
    });
  }
  function drawFile() {
    const {node, button} = page, box = node('div', 'ob-copy'), password = saved.password, file = saved.file;
    box.append(node('span', '', text('handoff.password')), node('code', '', password), button('copy', () => page.copy('move', password), 'button light compact'));
    el('move-result').replaceChildren(node('p', '', text('move.ready', {name: file.name})), box, node('div', 'ob-risk', text('move.password')),
      node('p', 'hint', text('move.next')), button('move.again', () => page.saveFile(file), 'button light compact'));
    el('move-result').hidden = false;
  }

  // ---- Away from this one ---------------------------------------------------------

  const NAMES = ['connection', 'sharing', 'dns', 'login'], EXTRA = ['helper', 'developer'];
  const reasons = {recovery_pending: 'recovery_pending', restore_failed: 'recovery_pending', system_proxy_failed: 'recovery_pending', profile: 'profile', port_map_failed: 'port_map_failed', login_other: 'login_other', session_busy: 'session_busy', administrator_required: 'administrator_required', developer: 'developer', helper_left: 'helper_left'};
  const why = (code, closed) => closed && code === 'profile' ? text('undo.f.profileAfter') : reasons[code] ? text('undo.f.' + reasons[code]) : page.why(code) || text('undo.f.other');

  function undo(bridge) {
    page = bridge;
    if (running) return;
    steps = NAMES.map(step => ({step, state: ''}));
    el('undo-agree').checked = false;
    drawUndo();
    page.look('undo', look);
  }
  async function look() {
    looked = await page.task('undo.look');
    // Only somebody who allowed the helper for the whole computer, or let the app write into the settings of git, pip or npm, sees these.
    for (const extra of EXTRA) {
      if (list(looked.steps).some(item => item.step === extra) && !steps.some(row => row.step === extra)) steps.push({step: extra, state: ''});
    }
    for (const row of steps) if (!row.state) row.now = list(looked.steps).find(item => item.step === row.step)?.state;
    drawUndo();
  }
  function drawUndo() {
    const {node} = page;
    el('undo-steps').replaceChildren(...steps.map(row => {
      const item = node('li', row.state && 'ob-is-' + row.state), copy = node('div');
      const state = {working: 'undo.working', done: row.was ? 'undo.done' : 'undo.none', '': row.now === undefined ? '' : row.now === 'off' ? 'undo.off' : 'undo.on'}[row.state];
      copy.append(node('b', '', text('undo.s.' + row.step)), node('small', '', state ? text(state) : state === undefined ? why(row.code) : ''));
      item.append(node('span', 'ob-mark'), copy);
      item.firstChild.setAttribute('aria-hidden', 'true');
      return item;
    }));
    const over = steps.every(row => row.state && row.state !== 'working'), good = over && steps.every(row => row.state === 'done');
    el('undo-end').textContent = over ? text(good ? 'undo.allDone' : 'undo.notAll') : heard ? text('undo.heard') : '';
    el('undo-run').hidden = good;
    el('undo-run').disabled = running;
    // Nothing is on: then "put everything back" is no question any more, and how the app itself goes away is the answer.
    const calm = Boolean(looked) && steps.every(row => !row.state && row.now === 'off');
    el('undo-run').textContent = text(over ? 'undo.again' : calm ? 'undo.verify' : 'undo.run');
    const blocked = steps.some(row => (row.step === 'connection' || row.step === 'helper') && row.state !== 'done');
    const settled = !blocked && over && looked;
    el('undo-data').hidden = !settled;
    el('undo-app').hidden = !settled && !calm;
    allowErase();
    if (calm) el('undo-app').replaceChildren(...lastWords());
    if (!settled) return;
    // Behind the lock nobody can count. "Servers: 0" would say that there is nothing to lose.
    el('undo-facts').textContent = text(looked.vault_locked ? 'undo.factsLocked' : 'undo.facts', {servers: looked.servers, passwords: looked.passwords, size: page.size(looked.size)});
    lines(el('undo-list'), list(looked.items).map(item => item.path));
    // What the app leaves alone never stands in the list of what goes.
    const kept = node('ul');
    lines(kept, list(looked.strange));
    el('undo-keep').replaceChildren(...(list(looked.strange).length ? [node('p', '', text('undo.strange')), kept] : []));
    el('undo-rented').hidden = !looked.rented;
    el('undo-rented').textContent = looked.rented ? text('undo.rented', {host: looked.rented}) : '';
    el('undo-app').replaceChildren(...lastWords(false, true));
  }
  const allowErase = () => { el('undo-erase').disabled = running || !el('undo-agree').checked; };
  function goBack() {
    if (running) return;
    // The first look takes seconds on a slow computer. The press waits for it, and the person sees at once that it was heard.
    running = heard = true;
    drawUndo();
    return page.work('undo', async () => {
      heard = false;
      try {
        for (const row of steps) {
          if (row.state === 'done') continue;
          const before = row.was;
          Object.assign(row, {state: 'working', code: ''});
          drawUndo();
          let found;
          try { found = await page.task('undo.step', {step: row.step}); } catch (error) { found = {state: 'failed', code: error.code}; }
          Object.assign(row, {state: ['done', 'waiting'].includes(found.state) ? found.state : 'failed', code: found.code, was: before || found.was === true});
          drawUndo();
        }
        await look();
      } finally {
        running = false;
        drawUndo();
      }
    }).finally(() => {
      if (heard) running = heard = false;     // It never got its turn, so the button is there again.
      drawUndo();
    });
  }

  const programs = new Set(['app', 'installed', 'folder', 'file', 'source']);
  /** How this copy itself is deleted, what no application can delete, and what goes on costing money. */
  function lastWords(closed = false, told = false) {
    const {node} = page, more = node('details'), cannot = node('ul'), parts = [];
    if (looked.rented && !told) parts.push(node('div', 'ob-risk', text('undo.rented', {host: looked.rented})));
    const how = 'undo.p.' + (programs.has(looked.program) ? looked.program : 'source');
    parts.push(node('h3', '', text('undo.app')), node('p', '', [!closed && looked.program !== 'installed' && text('undo.quit'), text(how)].filter(Boolean).join(' ')));
    lines(cannot, ['download', 'browser', 'provider', 'others', 'telegram', 'phone'].map(name => text('undo.c.' + name)));
    more.append(node('summary', '', text('undo.cannot')), cannot);
    return [...parts, more];
  }

  function erase() {
    if (!el('undo-agree').checked || running) return;
    return page.work('undo', async () => {
      running = true;
      drawUndo();
      try {
        const reply = await page.task('undo.erase', {agree: true});
        await farewell(reply);
      } finally {
        running = false;
        drawUndo();
      }
    });
  }
  /** The application is ending. Everything after this comes from what the page already knows and one last answer. */
  async function farewell(reply) {
    const {node} = page, screen = node('dialog', 'ob-bye'), title = node('h2', '', text('undo.closing')), body = node('div');
    if (typeof programClosed === 'object') programClosed.forget();          // Nothing of the program stays in the browser either.
    const folder = list(looked.items).map(item => item.path);
    title.setAttribute('role', 'status');
    title.tabIndex = -1;
    screen.append(title, body);
    screen.addEventListener('cancel', event => event.preventDefault());
    document.getElementById('page-unblock').append(screen);
    screen.showModal();
    title.focus();
    const result = await lastAnswer(reply.receipt);
    const paths = result ? list(result.left) : folder;
    title.textContent = text(result?.done ? 'undo.gone' : result ? 'undo.left' : 'undo.unknown');
    const left = node('ul'), strange = node('ul'), open = node('ul'), undone = list(reply.undone).filter(row => [...NAMES, ...EXTRA].includes(row?.step));
    // The tick means that nothing is left to do.
    screen.classList.toggle('ob-good', result?.done === true && !undone.length && !(reply.passwords_left > 0));
    lines(left, result?.done ? [] : paths);
    lines(open, undone.map(row => text('undo.s.' + row.step) + '. ' + why(row.code, true)));
    lines(strange, list(result?.strange));
    body.append(...[!result?.done && left, undone.length > 0 && node('div', 'ob-risk', text('undo.open')), undone.length > 0 && open, list(result?.strange).length && node('p', '', text('undo.strange')), list(result?.strange).length && strange,
      reply.passwords_left > 0 && node('div', 'ob-risk', text('undo.passwords', {count: reply.passwords_left})),
      ...lastWords(true), node('p', 'hint', text('undo.tab'))].filter(Boolean));
    title.focus();
    ended = true;
  }
  async function lastAnswer(receipt) {
    if (!/^\/removed\/[\w-]{20,}$/.test(receipt || '')) return null;
    for (const end = Date.now() + LAST_LOOK_MS; Date.now() < end; await wait(700)) {
      try {
        const reply = await fetch(receipt, {cache: 'no-store'}), found = reply.ok && await reply.json();
        if (typeof found?.done === 'boolean') return found;
      } catch { /* The application is closing now, its port answers again a moment later. */ }
    }
    return null;
  }

  el('move-run')?.addEventListener('click', makeFile);
  el('move-open')?.addEventListener('click', () => page.receive());
  el('undo-run')?.addEventListener('click', goBack);
  el('undo-agree')?.addEventListener('change', allowErase);
  el('undo-erase')?.addEventListener('click', erase);
  document.addEventListener('pwb:language', () => {
    if (!page || ended) return;
    if (el('move').open) {
      if (saved) drawFile();                // The password is only here: a change of language must not lose it.
      lookInside();
    }
    if (el('undo').open) drawUndo();
  });
  window.pwbLeave = {move, undo};
})();
