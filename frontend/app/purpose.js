// "What for" under the country, the line about a faster server, the trial call and the apps for calls.
// Everything is drawn from the state of the service. Here is kept only what was pressed and has no answer yet.
(() => {
  const PURPOSES = ['everything', 'video', 'calls', 'games', 'ai'];
  const APPS = ['all', 'telegram', 'whatsapp', 'discord', 'zoom'];
  const FAILED = {
    'calls.trial': {not_running: 'trial.notRunning', invalid_mode: 'trial.listed', cancelled: 'cancelled', busy: 'again'},
    'calls.server': {not_running: 'trial.notRunning', no_calls_server: 'trial.noOther', shield_on: 'trial.noOther', cancelled: 'cancelled', busy: 'again'},
    'calls.check': {not_running: 'apps.notRunning', cancelled: 'cancelled', busy: 'again'},
    'purpose.apply': {cancelled: '', busy: 'again'},
    'faster.switch': {no_working_node: 'faster.gone', busy: 'again'},
  };
  const at = id => $('ob-' + id);
  const label = (key, values) => t('purpose.' + key, values);
  const number = (value, digits = 0) => new Intl.NumberFormat(lang, {maximumFractionDigits: digits}).format(value);
  const milliseconds = value => t('workspace.netUi.video.ms', {value: number(value)});
  const megabytes = bytes => new Intl.NumberFormat(lang, {style: 'unit', unit: 'megabyte', maximumFractionDigits: 1}).format(bytes / 1e6);
  const whole = text => text.replace(/(\d) (?=\S+\/)/g, '$1\u00a0').replace(/\/(?=\S)/g, '\u2060/\u2060');     // "10 Mbit/s" stays in one line.
  const speed = kbps => number(kbps / 1000, kbps < 10000 ? 1 : 0);
  const write = (node, text) => {
    if (node.textContent !== text) node.textContent = text;
    node.hidden = !text;
  };

  let view = null, refresh = null, timer = null, app = 'all', server = '';
  const jobs = {};        // Action -> the job that this page has started, until its answer was drawn.
  const answers = {};     // Action -> {code} or {result} of the last one.

  const state = () => view?.truth || {};
  const live = () => view?.session?.phase === 'connected';
  const running = action => jobs[action] === true || (view?.jobs || []).some(job => job.action === action && job.state === 'running');

  async function press(action, fields = {}) {
    if (running(action)) return;
    jobs[action] = true;
    delete answers[action];
    draw();
    let reply = null;
    try { reply = await api('/api/unblock', {action, ...fields}, {timeoutMs: 20000}); } catch { /* No answer is an answer too. */ }
    delete jobs[action];
    if (reply?.ok && reply.job) jobs[action] = String(reply.job);
    else if (!reply?.ok) answers[action] = {code: reply?.code || 'unavailable'};
    await refresh?.();
    draw();
    follow();
  }

  // A job that runs is looked at twice a second, while the page is open.
  function follow() {
    clearTimeout(timer);
    if (!Object.keys(jobs).length || (typeof currentTab !== 'undefined' && currentTab !== 'unblock')) return;
    timer = setTimeout(async () => {
      await refresh?.();
      follow();
    }, 500);
  }

  function collect() {
    for (const [action, ident] of Object.entries(jobs)) {
      if (ident === true) continue;
      const job = (view?.jobs || []).find(row => row.id === ident);
      if (job?.state === 'running') continue;
      delete jobs[action];        // Also when the service has forgotten it, or nobody could press anything again.
      answers[action] = job?.state === 'done' ? {result: job.result} : {code: job?.code || 'unavailable'};
    }
  }

  const failure = action => {
    const code = answers[action]?.code;
    return code ? FAILED[action][code] ?? 'failed' : '';
  };

  function choose(group, name, value, busy) {
    for (const button of group.querySelectorAll('[role="radio"]')) {
      const on = button.dataset[name] === value;
      button.setAttribute('aria-checked', String(on));
      button.tabIndex = on ? 0 : -1;
      button.disabled = busy;
    }
  }

  // As in every group of radio buttons: one stop of the Tab key, and the arrows go on from there.
  function arrows(group, name, chosen) {
    group.addEventListener('click', event => {
      const button = event.target.closest('[role="radio"]');
      if (button) chosen(button.dataset[name]);
    });
    group.addEventListener('keydown', event => {
      const step = {ArrowRight: 1, ArrowDown: 1, ArrowLeft: -1, ArrowUp: -1}[event.key];
      const buttons = [...group.querySelectorAll('[role="radio"]')], here = buttons.indexOf(document.activeElement);
      if (!step || here < 0) return;
      event.preventDefault();
      const back = getComputedStyle(group).direction === 'rtl' && event.key.startsWith('Arrow') && /Left|Right/.test(event.key) ? -1 : 1;
      buttons[(here + step * back + buttons.length) % buttons.length].focus();
    });
  }

  function purposeNote(row) {
    if (running('purpose.apply') || row.busy) return label('busy.' + row.purpose);
    if (failure('purpose.apply') || failure('purpose.set')) return label(failure('purpose.apply') || failure('purpose.set'));
    if (row.purpose === 'everything') return '';
    if (!live()) return label('later');
    const found = row.numbers || {};
    if (row.matched === true) {
      if (row.purpose === 'video') return whole(label('fits.video', {mbps: speed(found.kbps || 0)}));
      if (row.purpose === 'ai') return label('fits.ai', {opened: number(found.opened || 0), asked: number(found.asked || 0)});
      return label(found.loss_pct > 0 ? 'fits.lossy' : 'fits.talk', {ms: number(found.udp_ms || 0), loss: number(found.loss_pct || 0)});
    }
    return ['fallback', 'another', 'held', 'metered', 'listed', 'talking'].includes(row.note) ? label('note.' + row.note) : '';
  }

  function drawPurpose() {
    const row = state().purpose || {purpose: 'everything'};
    choose(at('purpose-group'), 'purpose', PURPOSES.includes(row.purpose) ? row.purpose : 'everything', running('purpose.apply'));
    write(at('purpose-note'), purposeNote(row));
    at('purpose-note').dataset.tone = row.matched === true && !running('purpose.apply') ? 'good' : '';
    at('faster-auto').checked = row.faster_auto === true;
  }

  function drawFaster() {
    const offer = live() ? state().faster : null, busy = running('faster.switch'), failed = live() ? failure('faster.switch') : '';
    at('faster-bar').hidden = !offer && !failed;
    at('faster-switch').hidden = !offer;
    at('faster-switch').disabled = busy;
    if (offer) write(at('faster-text'), whole(label('faster.offer', {name: offer.name, mbps: speed(offer.spare_kbps), now: speed(offer.current_kbps)})));
    else if (failed) write(at('faster-text'), label(failed));
  }

  function facts(target, rows) {
    target.replaceChildren(...rows.filter(Boolean).flatMap(([name, value]) => {
      const term = document.createElement('dt'), told = document.createElement('dd'), inner = document.createElement('bdi');
      term.textContent = name;
      inner.textContent = value;
      told.append(inner);
      return [term, told];
    }));
  }

  function drawTrial() {
    const busy = running('calls.trial'), moving = running('calls.server');
    const found = busy || moving || answers['calls.trial']?.code ? null : state().test_call;
    const failed = failure('calls.trial') || failure('calls.server'), moved = answers['calls.server']?.result && !found;
    at('trial-call-run').disabled = busy || moving;
    at('trial-call-cancel').hidden = !busy;
    at('trial-call-progress').hidden = !busy;
    if (busy) {
      const job = (view?.jobs || []).find(row => row.action === 'calls.trial' && row.state === 'running');
      at('trial-call-bar').max = job?.total || 100;
      at('trial-call-bar').value = Math.min(job?.done || 0, job?.total || 100);
    }
    const verdict = at('trial-call-verdict'), word = ['clean', 'rough', 'broken'].includes(found?.verdict) ? found.verdict : '';
    verdict.dataset.tone = failed ? 'warn' : {clean: 'good', rough: 'warn', broken: 'bad'}[word] || '';
    write(verdict, busy ? label('trial.running') : moving ? label('trial.moving') : failed ? label(failed)
      : word ? label('trial.' + word) : moved ? label('trial.moved') : '');
    const silent = found && found.mode === 'short' && !found.closed;
    write(at('trial-call-note'), found ? [found.closed && label('trial.closed'), silent && label('trial.silent'), label('trial.honest')].filter(Boolean).join(' ') : '');
    at('trial-call-other').hidden = !found?.offer_other;
    at('trial-call-details').hidden = !found || silent;
    facts(at('trial-call-facts'), found && !silent ? [
      [label('trial.loss'), number(found.loss_pct, 1) + '%'],
      [label('trial.delay'), milliseconds(found.delay_ms)],
      found.jitter_ms === null ? null : [label('trial.jitter'), milliseconds(found.jitter_ms)],
      [label('trial.far'), label('trial.far.' + ({two_servers: 'other', one_server: 'same'}[found.mode] || 'short'))],
      found.bytes_total ? [label('trial.traffic'), megabytes(found.bytes_total)] : null,
    ] : []);
  }

  function drawApps() {
    const busy = running('calls.check'), found = busy ? null : answers['calls.check']?.result, failed = failure('calls.check');
    choose(at('call-apps-pick'), 'app', app, busy);
    at('call-apps-run').disabled = busy;
    at('call-apps-cancel').hidden = !busy;
    const verdict = at('call-apps-status');
    verdict.dataset.tone = failed ? 'warn' : found ? (found.ok ? 'good' : 'warn') : '';
    write(verdict, busy ? label('apps.busy') : failed ? label(failed) : found ? label(found.changed ? 'apps.moved' : found.ok ? 'apps.ok' : 'apps.bad') : '');
    at('call-apps-device').hidden = !found?.needs_device;
    const list = at('call-apps-list'), rows = found?.changed ? [] : found?.apps || [];
    list.hidden = !rows.length;
    list.replaceChildren(...rows.map(row => {
      const item = document.createElement('li'), name = document.createElement('b'), told = document.createElement('small');
      item.dataset.state = row.ok ? 'ok' : 'bad';
      name.textContent = row.name;
      told.textContent = row.ok ? label('apps.answers', {ms: milliseconds(row.udp_ms)}) : label(row.code === 'udp_blocked' ? 'apps.noCalls' : 'apps.silent');
      item.append(name, told);
      return item;
    }));
    const other = at('call-apps-switch');
    other.hidden = !found?.suggested || found.changed;
    if (found?.suggested) other.textContent = label('apps.switchTo', {name: found.suggested.name});
  }

  function draw() {
    if (!at('purpose-bar')) return;
    drawPurpose();
    drawFaster();
    drawTrial();
    drawApps();
  }

  // The main page belongs to others, so the two lines look for their place under the country by themselves.
  function place() {
    const column = at('hero')?.querySelector('.ob-hero-text'), bar = at('purpose-bar'), line = at('faster-bar');
    if (!column || !$('page-unblock').classList.contains('ob-ready')) return;
    const above = [at('place'), at('tile-country')].find(node => node?.parentNode === column && !node.hidden);
    if (!above) return bar.parentNode === column || column.append(bar, line);
    if (bar.previousElementSibling !== above || line.previousElementSibling !== bar) above.after(bar, line);
  }

  let begun = false;
  function begin() {
    if (begun || !at('purpose-bar') || !at('net-checks')) return begun;
    at('net-checks').append(at('trial-call-card'), at('call-apps-card'), at('faster-auto-card'));
    arrows(at('purpose-group'), 'purpose', value => press('purpose.apply', {purpose: value}));
    arrows(at('call-apps-pick'), 'app', value => { if (APPS.includes(value)) { app = value; drawApps(); } });
    at('faster-switch').addEventListener('click', () => press('faster.switch'));
    at('faster-dismiss').addEventListener('click', () => { delete answers['faster.switch']; press('faster.dismiss'); });
    at('faster-auto').addEventListener('change', event => press('faster.auto', {enabled: event.target.checked}));
    at('trial-call-run').addEventListener('click', () => { delete answers['calls.server']; press('calls.trial'); });
    at('trial-call-other').addEventListener('click', () => { delete answers['calls.trial']; press('calls.server'); });
    at('call-apps-run').addEventListener('click', () => press('calls.check', {app}));
    at('call-apps-switch').addEventListener('click', () => press('calls.check', {app, switch: true}));
    for (const [button, action] of [['trial-call-cancel', 'calls.trial'], ['call-apps-cancel', 'calls.check']]) {
      at(button).addEventListener('click', () => {
        const job = (view?.jobs || []).find(row => row.action === action && row.state === 'running');
        if (job) api('/api/unblock', {action: 'cancel', job: job.id}).catch(() => {});
      });
    }
    document.addEventListener('pwb:language', draw);
    return begun = true;
  }

  window.applyPurposeState = (next, again) => {
    view = next;
    refresh = again || refresh;
    if (!begin()) return;
    place();
    queueMicrotask(place);          // The page shows or hides the country after this call.
    const now = view?.session?.current?.id || '';
    if (now !== server) {           // What was found belongs to the server that was in use.
      if (server && !jobs['calls.check'] && !answers['calls.check']?.result?.changed) delete answers['calls.check'];
      delete answers['calls.trial'];
      delete answers['purpose.apply'];
      server = now;
    }
    collect();
    draw();
  };
})();
