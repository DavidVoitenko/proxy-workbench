// "Change the exit automatically" on the rotating gateway page. The settings stay on this computer.
(() => {
  'use strict';
  const root = document.getElementById('exit-rotation');
  if (!root) return;
  const path = '/api/rotation';
  const text = (key, values) => uiLabel('exitRotate.' + key, values);
  const TIERS = {public: 'free', personal: 'own', paid: 'paid'};
  const ORDERS = ['personal', 'personal,public', 'personal,paid', 'public', 'public,personal', 'public,personal,paid', 'paid'];
  const ERRORS = {
    rotation_budget: 'errBudget', rotation_reason: 'errReason', rotation_loop: 'errLoop', rotation_link: 'errLink',
    rotation_interval: 'errCheck', rotation_invalid: 'errCheck', own_locked: 'errLocked', gateway_stopped: 'stopped',
  };
  let data = null, timer, busy = false, dirty = false, ticket = 0;

  function node(tag, className = '', ...children) {
    const item = document.createElement(tag);
    if (className) item.className = className;
    item.append(...children);
    return item;
  }
  function said(tag, key, className = '') {
    const item = node(tag, className);
    item.dataset.i18n = key;
    item.textContent = t(key);
    return item;
  }
  function button(key, run, kind = 'light') {
    const item = said('button', key, 'button ' + kind);
    item.type = 'button';
    item.addEventListener('click', run);
    return item;
  }
  function field(name, type) {
    const item = node('input');
    item.id = 'exit-rotation-' + name;
    item.type = type;
    item.autocomplete = 'off';
    item.spellcheck = false;
    return item;
  }
  function number(name, max) {
    const item = field(name, 'number');
    item.min = '0';
    item.max = String(max);
    item.step = '1';
    return item;
  }
  const own = key => 'workspace.exitRotate.' + key;
  const labelled = (key, item) => node('label', '', said('span', own(key)), item);
  const ticked = (key, item) => node('label', 'check-label', item, said('span', own(key)));

  const enabled = field('enabled', 'checkbox'), refusal = field('refusal', 'checkbox'), broken = field('broken', 'checkbox');
  const every = number('every', 86400), pause = number('pause', 86400), sites = field('sites', 'text');
  const order = node('select'), megabytes = number('megabytes', 10000000), requests = number('requests', 1000000000);
  order.id = 'exit-rotation-order';
  pause.min = '1';
  sites.placeholder = 'shop.example, *.example.org';
  const providers = node('div', 'button-row'), noProviders = said('p', own('noProviders'), 'hint');
  const paidBox = node('div', '', node('div', 'field-grid two', labelled('dailyMb', megabytes),
    labelled('dailyRequests', requests)), said('p', own('budgetHint'), 'hint'), said('p', own('paidFrom'), 'hint'),
    providers, noProviders);
  const save = button('common.saveSettings', () => {
    const settings = collect();
    // The app refuses both cases too. Here the person learns it without a failed request.
    const problem = settings.tiers.includes('paid') && !(settings.daily_megabytes || settings.daily_requests) ? 'errBudget' :
      settings.enabled && !(settings.on_refusal || settings.on_connect_error || settings.interval_seconds) ? 'errReason' : '';
    if (problem) notice.textContent = text(problem);
    else act({action: 'save', settings}, 'saved');
  }, 'primary');
  const now = button(own('now'), () => act({action: 'rotate'}));
  now.id = 'exit-rotation-now';
  save.id = 'exit-rotation-save';
  const notice = node('p', 'hint'), counters = node('p', 'hint'), state = node('p', 'hint');
  notice.setAttribute('role', 'status');
  counters.id = 'exit-rotation-counters';
  state.id = 'exit-rotation-state';

  const exit = node('select'), link = field('link', 'password'), rest = number('rest', 86400);
  exit.id = 'exit-rotation-exit';
  rest.value = '60';
  const saved = node('div');
  const keep = button(own('linkSave'), () => {
    const plain = /^http:/i.test(link.value.trim());
    if (plain && !confirm(text('linkHttp'))) return;
    act({action: 'link_save', id: exit.value, link: link.value.trim(), method: 'GET', interval: Number(rest.value),
      allow_http: plain}, 'saved').then(done => { if (done) link.value = ''; });
  });
  const mobile = node('details', 'advanced-accordion', said('summary', own('linkTitle')), said('p', own('linkHint'), 'hint'),
    node('div', 'field-grid two', labelled('linkExit', exit), labelled('linkUrl', link), labelled('linkPause', rest)),
    node('div', 'button-row', keep), saved);
  mobile.id = 'exit-rotation-mobile';
  root.replaceChildren(node('div', 'card-title', said('h2', own('title')), now), said('p', own('intro'), 'hint'),
    said('p', own('https'), 'hint'), said('p', own('session'), 'hint'), ticked('enabled', enabled), node('div', 'button-row', ticked('refusal', refusal),
      ticked('broken', broken)), node('div', 'field-grid two', labelled('every', every), labelled('pause', pause),
      labelled('sites', sites), labelled('order', order)), paidBox, node('div', 'button-row', save), notice, state, counters,
    mobile);

  function collect() {
    return {enabled: enabled.checked, on_refusal: refusal.checked, on_connect_error: broken.checked,
      interval_seconds: Number(every.value), cooldown: Number(pause.value),
      hosts: sites.value.split(/[\s,;]+/).filter(Boolean), tiers: order.value.split(','),
      paid_providers: [...providers.querySelectorAll('input:checked')].map(item => item.value),
      daily_megabytes: Number(megabytes.value), daily_requests: Number(requests.value)};
  }
  function chosen(settings) {
    enabled.checked = settings.enabled;
    refusal.checked = settings.on_refusal;
    broken.checked = settings.on_connect_error;
    every.value = settings.interval_seconds;
    pause.value = settings.cooldown;
    sites.value = settings.hosts.join(', ');
    megabytes.value = settings.daily_megabytes || '';
    requests.value = settings.daily_requests || '';
    drawOrder(settings.tiers.join(','));
    const paid = new Set(settings.paid_providers.map(name => name.toLowerCase()));
    const names = [...new Set([...data.own.providers, ...settings.paid_providers])];
    providers.replaceChildren(...names.map(name => {
      const box = node('input');
      box.type = 'checkbox';
      box.value = name;
      box.checked = paid.has(name.toLowerCase());
      return node('label', 'check-label', box, node('span', '', name));
    }));
    noProviders.hidden = names.length > 0;
  }
  function drawOrder(value) {
    const values = ORDERS.includes(value) ? ORDERS : [...ORDERS, value];
    order.replaceChildren(...values.map(item =>
      new Option(item.split(',').map(tier => text(TIERS[tier])).join(' → '), item)));
    order.value = value;
    paidBox.hidden = !value.split(',').includes('paid');
  }

  function draw() {
    if (!data?.settings) return;
    const settings = data.settings, live = data.state, lines = [];
    now.disabled = busy || !live;
    save.disabled = busy;
    if (data.error) lines.push(text(ERRORS[data.error] || 'failed'));
    if (data.chosen === false && settings.enabled) lines.push(text('ownFirst', {count: fmt(data.own.personal)}));
    if (!settings.enabled && data.own.personal) lines.push(text('ownOff'));
    if (settings.enabled && !data.running) lines.push(text('stopped'));
    if (live) for (const [name, tier] of Object.entries(live.tiers)) {
      if (tier.state === 'no_exits') lines.push(text('noExits', {tier: text(TIERS[name])}));
      if (tier.state === 'spent') lines.push(text('spent'));
    }
    if (settings.enabled && data.own.skipped) lines.push(text('skipped', {count: fmt(data.own.skipped)}));
    state.textContent = lines.join(' ');
    counters.textContent = live ? [text('counters', {switches: fmt(live.switches),
      refusals: fmt(Object.values(live.refusals).reduce((sum, count) => sum + count, 0)), resting: fmt(live.resting)}),
      ...Object.entries(live.tiers).map(([name, tier]) => text(TIERS[name]) + ': ' + fmt(tier.connections)),
      live.budget ? text('spentToday', {size: humanBytes(live.budget.used_bytes), count: fmt(live.budget.used_requests)}) : '',
    ].filter(Boolean).join(' · ') : '';
    const before = exit.value;
    exit.replaceChildren(...data.own.exits.map(item => new Option(item.proxy, item.id)));
    if (data.own.exits.some(item => item.id === before)) exit.value = before;
    keep.disabled = busy || !data.own.exits.length;
    saved.replaceChildren(...data.links.map(item => {
      const use = button(own('linkUse'), () => act({action: 'link_change', id: item.id}));
      const drop = button('common.delete', () => act({action: 'link_delete', id: item.id}));
      use.disabled = drop.disabled = busy;
      return node('div', 'button-row', node('code', '', item.proxy), use, drop);
    }));
  }

  function outcome(result) {
    if (!result) return '';
    if ('rotated' in result) return result.rotated || result.closed ? text('changed', {count: fmt(result.closed || 0)}) :
      text('nothing');
    return {changed: text('linkChanged', {address: result.new}), unchanged: text('linkSame'),
      unverified: text('linkUnverified'), wait: text('linkWait', {seconds: fmt(result.retry_after)}),
      busy: t('common.busy')}[result.state] || text('linkFailed');
  }

  async function act(payload, success) {
    if (busy) return false;
    busy = true;
    clearTimeout(timer);
    const id = ++ticket;
    notice.textContent = payload.action === 'status' ? notice.textContent : t('common.busy');
    draw();
    let done = false;
    try {
      const reply = await api(path, payload, {timeoutMs: payload.action === 'link_change' ? 240000 : 60000});
      if (id !== ticket) return false;
      data = reply;
      if (payload.action === 'save') dirty = false;
      if (!dirty) chosen(data.settings);
      if (payload.action !== 'status') notice.textContent = success ? text(success) : outcome(reply.result);
      done = true;
    } catch (error) {
      if (id === ticket) notice.textContent = text(ERRORS[error.code] || 'failed');
    } finally {
      if (id === ticket) {
        busy = false;
        draw();
        schedule();
      }
    }
    return done;
  }
  function schedule() {
    clearTimeout(timer);
    if (!document.hidden && currentTab === 'gateway' && data?.state) timer = setTimeout(() => {
      // A poll must not close an open list or move the focus while a person chooses.
      if (root.contains(document.activeElement) && document.activeElement !== now) schedule();
      else act({action: 'status'});
    }, 5000);
  }
  for (const item of [enabled, refusal, broken, every, pause, sites, order, megabytes, requests, providers]) {
    item.addEventListener('change', () => {
      dirty = true;
      drawOrder(order.value);
    });
  }
  document.addEventListener('pwb:tab', () => {
    clearTimeout(timer);
    if (currentTab === 'gateway') act({action: 'status'});
  });
  document.addEventListener('pwb:language', () => { if (data) { drawOrder(order.value); draw(); } });
  document.addEventListener('visibilitychange', () => {
    if (document.hidden) clearTimeout(timer);
    else if (currentTab === 'gateway' && data?.state) act({action: 'status'});
  });
  drawOrder('public');
  if (currentTab === 'gateway') act({action: 'status'});
})();
