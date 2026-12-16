(() => {
  'use strict';
  const page = document.getElementById('page-gateway');
  if (!page || document.getElementById('vpn-lab')) return;
  const label = (key, values) => uiLabel('vpnLab.' + key, values);
  const visible = () => currentTab === 'gateway' && !document.hidden;
  const transitions = {start:'starting', apply:'applying', stop:'stopping'};
  const live = ['starting', 'active', 'applying', 'stopping', 'unverified'];

  function node(tag, className = '') {
    const element = document.createElement(tag);
    element.className = className;
    return element;
  }
  const panel = node('section', 'card');
  panel.id = 'vpn-lab';
  const title = node('h2'), hint = node('p', 'hint'), status = node('p', 'hint');
  status.id = 'vpn-lab-status';
  status.setAttribute('role', 'status');
  const controls = node('div', 'button-row');
  const buttons = {};
  for (const action of ['start', 'apply', 'stop', 'refresh']) {
    const button = node('button', 'button light');
    button.id = 'vpn-lab-' + action;
    button.type = 'button';
    button.addEventListener('click', () => perform(action));
    controls.append(button);
    buttons[action] = button;
  }
  panel.append(title, hint, status, controls);
  page.querySelector('.page-heading').after(panel);

  let phase = 'unavailable', profile = '', restored = false;
  let timer, deadline = 0, request = 0, reading = false, writing = false;
  function render() {
    title.textContent = label('name');
    hint.textContent = label('hint');
    status.dataset.state = phase;
    status.dataset.profile = profile;
    status.dataset.restored = String(restored);
    const parts = [label(phase)];
    if (profile) parts.push(label('profile', {profile}));
    if (restored) parts.push(label('restored'));
    status.textContent = parts.join(' · ');
    for (const [action, button] of Object.entries(buttons)) button.textContent = label(action);
    buttons.start.disabled = writing || !['off', 'error'].includes(phase);
    buttons.apply.disabled = writing || phase !== 'active' || profile !== 'A';
    buttons.stop.disabled = writing || ['off', 'stopping'].includes(phase) || restored;
    buttons.refresh.disabled = writing || reading;
  }

  function accept(value) {
    if (!['off', 'starting', 'active', 'applying', 'stopping', 'error'].includes(value?.state) ||
        !['A', 'B', null].includes(value.profile) || typeof value.verified !== 'boolean' ||
        typeof value.restored !== 'boolean') throw new Error();
    phase = value.state === 'active' && !value.verified ? 'unverified' : value.state;
    profile = value.profile || '';
    restored = value.restored && (phase === 'off' || phase === 'error');
  }
  function unavailable() {
    phase = 'unavailable';
    profile = '';
    restored = false;
  }
  function schedule() {
    clearTimeout(timer);
    if (!visible() || writing || !live.includes(phase)) return;
    // The guest enforces 180 seconds. Leave a short window to observe restoration.
    if (!deadline) deadline = Date.now() + 190000;
    if (Date.now() >= deadline) {
      unavailable();
      render();
      return;
    }
    timer = setTimeout(refresh, phase === 'active' ? 2500 : 1000);
  }
  async function refresh() {
    if (!visible() || writing || reading) return;
    clearTimeout(timer);
    const id = ++request;
    reading = true;
    buttons.refresh.disabled = true;
    try {
      const result = await api('/api/vpn-lab', {action:'status'}, {timeoutMs:5000});
      if (id === request) accept(result);
    } catch {
      if (id === request) unavailable();
    } finally {
      if (id === request) {
        reading = false;
        render();
        schedule();
      }
    }
  }
  async function perform(action) {
    if (!visible() || buttons[action].disabled) return;
    if (action === 'refresh') {
      deadline = 0;
      return refresh();
    }
    const body = {action};
    if (action === 'start' || action === 'apply') {
      if (!window.confirm(label(action === 'start' ? 'confirmStart' : 'confirmApply'))) return;
      body.confirm = true;
    }
    clearTimeout(timer);
    ++request; // A late status response cannot undo this command.
    reading = false;
    writing = true;
    if (action === 'start') deadline = 0;
    phase = transitions[action];
    profile = '';
    restored = false;
    render();
    try {
      accept(await api('/api/vpn-lab', body));
    } catch {
      unavailable();
    } finally {
      writing = false;
      render();
      schedule();
    }
  }
  function suspend() {
    ++request;
    clearTimeout(timer);
    reading = false;
    deadline = 0;
    unavailable();
    render();
  }
  function follow() {
    suspend();
    if (visible()) refresh();
  }
  document.addEventListener('pwb:tab', follow);
  document.addEventListener('visibilitychange', follow);
  document.addEventListener('pwb:language', render);
  window.addEventListener('pagehide', suspend);
  window.addEventListener('pageshow', event => { if (event.persisted) follow(); });
  follow();
})();
