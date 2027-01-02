// "Is everything all right?": one press looks at the computer and the network and names what to repair first. Behind it
// stand the sign-in to the Wi-Fi of a hotel, a break of the connection that is tried out, and the programs past the VPN.
// Nothing here begins without a press. unblock.js hands every new state over through guard.js.
(() => {
  const panel = $('ob-health');
  if (!panel) return;
  const label = (key, values) => uiLabel('unblock.health.' + key, values);
  const FAULTS = ['not_running', 'busy', 'interrupted', 'program_not_found', 'system_proxy_failed'];       // The rest has one text.
  let view = null, report = null, wifi = null, broken = null, past = null;      // The state and the last four answers.
  let busy = '', failed = '', left = 0, looking = 0;

  function make(tag, cls = '', text = '') {
    const item = document.createElement(tag);
    if (cls) item.className = cls;
    if (text) item.textContent = text;
    return item;
  }
  function press(text, cls, run) {
    const button = make('button', cls, text);
    button.type = 'button';
    button.disabled = Boolean(busy);
    button.addEventListener('click', run);
    return button;
  }
  const pause = time => new Promise(done => setTimeout(done, time));
  const call = (action, fields = {}) => api('/api/unblock', {action, ...fields}, {timeoutMs: 60000});

  /** An action and, when it becomes a job, its end. */
  async function act(action, fields) {
    const reply = await call(action, fields);
    if (reply?.ok !== true || !reply.job) return reply;
    for (let turn = 0; turn < 300; turn += 1) {
      await pause(1000);
      const row = (await call('state'))?.jobs?.find(item => item.id === reply.job);
      if (!row || row.state !== 'running') return {...row?.result, ok: row?.state === 'done', code: row?.code};
    }
    return {ok: false, code: 'timeout'};
  }

  /** One thing at a time. The answer, or null when there was none: then the place says so. */
  async function work(name, action, fields) {
    if (busy) return null;
    busy = name;
    failed = '';
    draw();
    let reply = null;
    try { reply = await act(action, fields); } catch { /* No answer of the application. */ }
    busy = '';
    if (reply?.ok !== true) failed = name + ':' + (reply?.code || '');
    draw();
    return reply?.ok === true ? reply : null;
  }
  /** What to say about a failure at this place, or nothing. */
  function fault(name) {
    if (!failed.startsWith(name + ':')) return '';
    const code = failed.slice(name.length + 1);
    return label('err.' + (FAULTS.includes(code) ? code : 'other'));
  }

  // ---- Where things stand ---------------------------------------------------------

  /** The page of the connection opens its panels itself. Elsewhere it has to come first. */
  function go(id) {
    const target = $(id);
    if (!target) return;
    document.dispatchEvent(new CustomEvent('pwb:tool', {detail: {tab: 'unblock', target: target.querySelector(':scope > summary') || target}, cancelable: true}));
    if (currentTab !== 'unblock') showTab('unblock');
  }
  function goHome() {
    const way = press('', '', null);
    way.dataset.obOpen = 'home';                // No panel has this name, so the page shows its beginning.
    $('page-unblock').append(way);
    way.disabled = false;
    way.click();
    way.remove();
    $('ob-connect').focus();
  }
  const whole = () => $('ob-reach-open')?.click();       // The choice "Whole computer" says itself what it asks for.
  function elsewhere(tab, id) {
    showTab(tab);
    requestAnimationFrame(() => $(id)?.scrollIntoView({block: 'start'}));
  }
  const ways = {
    again: () => check(),
    check_network_consent: () => check(true),
    open_sign_in: () => { go('ob-wifi'); return signIn(); },
    open_clock: () => work('first', 'clock.open'),
    open_repair: () => go('ob-repair'),
    open_closed_net: () => go('ob-entry'),
    open_keys: () => go('ob-more-keys'),
    open_guard: () => go('ob-guard'),
    open_storage: () => elsewhere('help', 'help-storage'),
    open_updates: () => elsewhere('help', 'version-settings'),
    start_connection: goHome,
    refresh_lists: async () => { if (await work('first', 'public.collect', {consent: true})) await check(); },
    recover_settings: async () => { if (await work('first', 'recover')) await check(); },
  };

  // ---- The eight rows -------------------------------------------------------------

  async function check(agree = false) {
    const reply = await work('check', 'health.check', agree ? {agree: true} : {});
    if (!reply) return;
    report = reply;
    draw();
    $('ob-health-first').scrollIntoView({block: 'nearest'});
  }
  function drawCheck() {
    const run = $('ob-health-run'), first = $('ob-health-first'), going = busy === 'check';
    run.disabled = Boolean(busy);
    run.textContent = label(report ? 'again' : 'run');
    run.className = report ? 'ob-quiet' : 'ob-go';
    $('ob-health-busy').hidden = !going && !fault('check');
    $('ob-health-busy').textContent = going ? label('running') : fault('check');
    first.hidden = !report || going;
    $('ob-health-hidden').hidden = !report?.hidden || going;
    $('ob-health-agree').disabled = Boolean(busy);
    $('ob-health-report').hidden = !report || going;
    $('ob-health-rows').hidden = going;
    if (!report) return;
    const text = row => label(`msg.${row.item}.${row.code}`, row.extra), worst = report.first;
    first.dataset.level = report.level;
    first.replaceChildren(make('b', '', worst ? label('first', {item: label('item.' + worst.item)}) : label('fine')),
      make('p', '', worst ? text(worst) : label('fineNote')));
    if (worst?.action) first.append(press(label('btn.' + worst.action), 'ob-go', ways[worst.action]));
    if (busy === 'first' || fault('first')) first.append(make('p', 'hint', busy === 'first' ? label('running') : fault('first')));
    $('ob-health-rows').replaceChildren(...report.rows.map(row => {
      const item = make('li'), words = make('div');
      item.dataset.level = row.level;
      words.append(make('b', '', label('item.' + row.item)), make('span', 'pw-health-mark', label('level.' + row.level)), make('p', '', text(row)));
      item.append(make('i'), words);
      return item;
    }));
    $('ob-health-report-text').textContent = report.report;
  }

  // ---- The sign-in page of a network ------------------------------------------------

  async function signIn() {
    if (busy || wifi?.active) return;
    let reply = await work('wifi', 'sign_in.start');
    // The address is to stay hidden. The network sees this computer anyway, but that is for the person to say.
    if (failed === 'wifi:shows_address') {
      failed = '';
      draw();
      if (!window.confirm(label('wifi.confirm'))) return;
      reply = await work('wifi', 'sign_in.start', {agree: true});
    }
    if (!reply) return;
    wifi = reply;
    draw();
    watchSignIn();
  }
  async function watchSignIn() {
    const turn = looking += 1;
    while (wifi?.active && turn === looking) {
      await pause(1500);
      const reply = await call('sign_in.status').catch(() => null);
      if (turn !== looking) return;
      if (reply?.ok !== true) continue;
      wifi = reply;
      draw();
    }
    if (turn === looking && wifi?.state === 'signed_in' && wifi.goes_on) follow();
  }
  /** The search goes on without a press, but the page behind asks for news only while it knows of work or on a return to it. */
  async function follow() {
    for (let turn = 0; turn < 45 && !view?.auto?.running && !view?.session?.running; turn += 1) {
      document.dispatchEvent(new Event('visibilitychange'));
      await pause(2000);
    }
  }
  async function signInAnswer(action, fields) {
    const reply = await call(action, fields).catch(() => null);
    if (reply?.ok === true) wifi = reply;
    draw();
  }
  function drawSignIn() {
    const on = Boolean(wifi?.active), state = $('ob-wifi-state');
    const text = busy === 'wifi' ? label('wifi.opening') : fault('wifi') || (!wifi || wifi.state === 'idle' ? ''
      : on ? label(wifi.own ? 'wifi.own' : 'wifi.running', {minutes: Math.max(1, Math.ceil(wifi.left / 60))})
      : label('wifi.' + (wifi.state === 'signed_in' && !wifi.goes_on ? 'signed_in_only' : wifi.state)));
    state.hidden = !text;
    state.textContent = text;
    state.dataset.level = wifi?.state === 'signed_in' || wifi?.state === 'open' ? 'ok' : on || busy === 'wifi' ? '' : 'attention';
    $('ob-wifi-open').hidden = on;
    $('ob-wifi-open').disabled = Boolean(busy);
    $('ob-wifi-close').hidden = !on;
    $('ob-wifi-asked').hidden = !wifi?.asked?.length;
    $('ob-wifi-sites').replaceChildren(...(wifi?.asked || []).map(host =>
      press(host, 'button light compact', () => signInAnswer('sign_in.allow', {host}))));
  }

  // ---- A break --------------------------------------------------------------------

  async function breakIt() {
    const end = Date.now() + 10000, clock = setInterval(() => {
      left = Math.max(0, Math.ceil((end - Date.now()) / 1000));
      draw();
    }, 500);
    left = 10;
    const reply = await work('break', 'check.break', {confirm: true});
    clearInterval(clock);
    if (reply) broken = reply;
    draw();
  }
  function drawBreak() {
    const box = $('ob-break-state'), going = busy === 'break', wrong = fault('break');
    $('ob-break-run').disabled = Boolean(busy);
    box.hidden = !going && !wrong && !broken;
    if (going) box.replaceChildren(make('p', '', left ? label('break.going', {seconds: left}) : label('break.back')));
    else if (wrong) box.replaceChildren(make('p', '', wrong));
    else if (broken) {
      const rows = make('ul', 'pw-health-ways');
      for (const [name, state] of Object.entries(broken.channels)) {
        const row = make('li', '', `${label('break.way.' + name)}: ${label('break.state.' + state)}`);
        row.dataset.level = {leaked: 'problem', closed: 'ok'}[state] || '';
        rows.append(row);
      }
      box.replaceChildren(make('b', '', label('break.told.' + broken.status)), ...(rows.children.length ? [rows] : []),
        ...(typeof broken.browser === 'boolean' ? [make('p', '', label(broken.browser ? 'break.browserClosed' : 'break.browserOpen'))] : []),
        ...broken.fixes.map(name => press(label('break.fix.' + name), 'ob-quiet', name === 'device' ? whole : () => go('ob-kill'))),
        ...(broken.status === 'leaked' && !broken.fixes.length ? [make('p', '', label('break.noFix'))] : []),
        ...(broken.restored ? [] : [make('p', 'hint', label('break.notBack'))]));
    }
    box.dataset.level = going || wrong ? '' : {leaked: 'problem', later: 'attention', chosen: 'attention', closed: 'ok'}[broken?.status] || '';
  }

  // ---- Programs past the VPN ----------------------------------------------------------

  async function look() {
    const reply = await work('past', 'outside.check');
    if (reply) past = reply;
    draw();
  }
  async function change(row) {
    // The list as it is now: an older one would take back what the person has added meanwhile.
    const listed = (await call('state').catch(() => null))?.options?.direct_apps;
    if (!listed) return;
    const apps = row.rule === 'add' ? [...listed, row.path] : listed.filter(path => path !== row.path);
    if (await work('past', 'save_options', {direct_apps: apps})) await look();
  }
  function drawPast() {
    const box = $('ob-outside-state'), rows = past?.programs || [], wrong = fault('past');
    const text = busy === 'past' ? label('past.looking') : wrong || (!past ? '' : !past.on ? label('past.off')
      : rows.length ? label(past.device ? 'past.someWhole' : 'past.some') : label('past.none'));
    box.hidden = !text;
    box.textContent = text;
    box.dataset.level = busy === 'past' || wrong || !past?.on ? '' : rows.length ? 'attention' : 'ok';
    $('ob-outside-run').disabled = Boolean(busy);
    $('ob-outside-whole').hidden = !rows.length || past.device || !past.can_device;
    $('ob-outside-list').replaceChildren(...rows.map(row => {
      const item = make('li');
      item.append(make('b', '', row.name));
      if (row.rule) item.append(press(label('past.' + row.rule), 'button light compact', () => change(row)));
      return item;
    }));
  }

  // ---- Together ------------------------------------------------------------------------

  function drawDoor() {
    const wants = view?.session?.reason === 'sign_in_first' && view.session.phase !== 'connected';
    door.hidden = !wants;
    $('ob-again')?.classList.toggle('ob-go', !wants);        // Trying again before the sign-in is in vain.
    $('ob-again')?.classList.toggle('ob-quiet', wants);
  }
  function draw() {
    drawCheck();
    drawSignIn();
    drawBreak();
    drawPast();
    drawDoor();
  }

  // The panel and its tile stand beside the repair of the internet, before the page sorts its panels.
  $('ob-repair')?.before(panel);
  document.querySelector('#ob-ways [data-ob-open="why"]')?.before($('ob-health-tile'));
  $('ob-helps')?.append($('ob-help-health'));
  const door = press('', 'ob-go', ways.open_sign_in);
  door.id = 'ob-wifi-door';
  door.dataset.i18n = 'workspace.unblock.health.btn.open_sign_in';
  door.textContent = label('btn.open_sign_in');
  $('ob-again')?.before(door);
  // Without a service on this computer there is nothing to look at.
  if (document.querySelector('.nav[data-tab="unblock"]:not([data-unavailable])')) $('help-tree')?.before($('help-health'));
  $('help-health-open').addEventListener('click', () => { go('ob-health'); check(); });

  $('ob-health-run').addEventListener('click', () => check());
  $('ob-health-agree').addEventListener('click', () => check(true));
  $('ob-health-copy').addEventListener('click', async () => {
    try {
      await navigator.clipboard.writeText(report.report);
      toast(label('copied'));
    } catch {
      getSelection().selectAllChildren($('ob-health-report-text'));
      toast(label('select'), true);
    }
  });
  $('ob-wifi-open').addEventListener('click', signIn);
  $('ob-wifi-close').addEventListener('click', () => signInAnswer('sign_in.stop'));
  $('ob-break-run').addEventListener('click', breakIt);
  $('ob-outside-run').addEventListener('click', look);
  $('ob-outside-whole').addEventListener('click', whole);

  globalThis.pwbHealthState = now => {
    view = now;
    if ('auto' in view) panel.hidden = false;           // An older service does not know this page.
    drawDoor();         // The rest does not depend on the state, and a button that is drawn anew loses the focus of the keyboard.
  };
  // A window that was opened before this page was loaded. Nobody is asked before the person comes here.
  $('ob-wifi').addEventListener('toggle', async () => {
    if (!$('ob-wifi').open || wifi || busy) return;
    const reply = await call('sign_in.status').catch(() => null);
    if (reply?.ok !== true || wifi) return;
    wifi = reply;
    draw();
    watchSignIn();
  });
  document.addEventListener('pwb:language', draw);
  draw();
})();
