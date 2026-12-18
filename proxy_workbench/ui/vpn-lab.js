(() => {
  'use strict';
  const page = document.getElementById('page-gateway');
  if (!page || document.getElementById('vpn-lab')) return;
  const label = (key, values) => uiLabel('vpnLab.' + key, values);
  const visible = () => currentTab === 'gateway' && !document.hidden;
  const transitions = {start:'starting', recover:'starting', apply:'applying', stop:'stopping'};
  const live = ['starting', 'active', 'applying', 'stopping', 'unverified', 'unavailable'];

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
  for (const action of ['start', 'recover', 'apply', 'arm', 'disarm', 'stop', 'refresh']) {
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
  const notices = {armed:'armed', restarting:'restarting', used:'used', failed:'failed', cancelled:'cancelled'};
  let recovery = null, automatic = null, diagnostic = '', expiry;
  let timer, deadline = 0, request = 0, reading = false, writing = false;
  function render() {
    title.textContent = label('name');
    hint.textContent = label('hint');
    status.dataset.state = phase;
    status.dataset.profile = profile;
    status.dataset.restored = String(restored);
    const parts = [label(diagnostic || phase)];
    if (profile) parts.push(label('profile', {profile}));
    if (recovery) parts.push(label('offer', {profile:recovery.profile}));
    if (automatic && Object.hasOwn(notices, automatic.state)) parts.push(label(notices[automatic.state]));
    if (restored) parts.push(label('restored'));
    status.textContent = parts.join(' · ');
    for (const [action, button] of Object.entries(buttons)) button.textContent = label(action);
    buttons.start.disabled = writing || !['off', 'error'].includes(phase);
    buttons.recover.hidden = !recovery;
    buttons.recover.disabled = writing || !recovery;
    buttons.arm.hidden = automatic?.state !== 'available' || !profile;
    buttons.arm.disabled = writing || buttons.arm.hidden;
    buttons.disarm.hidden = !['armed', 'restarting'].includes(automatic?.state);
    buttons.disarm.disabled = writing || buttons.disarm.hidden;
    buttons.apply.disabled = writing || phase !== 'active' || profile !== 'A';
    buttons.stop.disabled = writing || ['off', 'stopping'].includes(phase) || restored;
    buttons.refresh.disabled = writing || reading;
  }

  function reset(next) {
    clearTimeout(expiry);
    phase = next;
    profile = '';
    diagnostic = '';
    restored = false;
    recovery = automatic = null;
  }
  function accept(value, sent) {
    if (!['off', 'starting', 'active', 'applying', 'stopping', 'error'].includes(value?.state) ||
        !['A', 'B', null].includes(value.profile) || typeof value.verified !== 'boolean' ||
        typeof value.restored !== 'boolean') throw new Error();
    const previous = automatic?.state;
    reset(value.state);
    const auto = value.automatic;
    if (auto && (['used', 'failed', 'cancelled'].includes(auto.state) ||
        (['available', 'armed', 'restarting'].includes(auto.state) &&
         typeof auto.revision === 'string' && /^[a-f0-9]{32}$/.test(auto.revision)))) {
      automatic = auto;
      // A replacement gets a new lifetime, even if polling missed the restart.
      if (['restarting', 'used'].includes(auto.state) && previous !== auto.state) deadline = 0;
    }
    if (phase === 'active') {
      const elapsed = performance.now() - sent;
      if (!value.verified || !value.profile || !Number.isInteger(value.fresh_ms) ||
          value.fresh_ms > 7000 || value.fresh_ms <= elapsed) {
        phase = 'unverified';
      } else {
        profile = value.profile;
        expiry = setTimeout(() => {
          reset('unverified');
          render();
        }, value.fresh_ms - elapsed);
      }
    } else if (phase === 'error') {
      if (value.code === 'session_lost') {
        diagnostic = 'lost';
        if (['A', 'B'].includes(value.recovery?.profile) &&
            /^[a-f0-9]{32}$/.test(value.recovery.revision)) recovery = value.recovery;
      } else if (value.code === 'inputs_unavailable') diagnostic = 'inputs';
    } else if (phase === 'off') restored = value.restored;
  }
  function schedule() {
    clearTimeout(timer);
    if (!visible() || writing || (!recovery && !live.includes(phase))) return;
    if (recovery) deadline = 0;
    // The guest enforces 180 seconds. Leave a short window to observe restoration.
    if (!deadline) deadline = Date.now() + 190000;
    if (Date.now() >= deadline) {
      reset('unavailable');
      render();
      return;
    }
    timer = setTimeout(refresh, phase === 'active' || recovery || phase === 'unavailable' ? 2500 : 1000);
  }
  async function refresh() {
    if (!visible() || writing || reading) return;
    clearTimeout(timer);
    const id = ++request, sent = performance.now();
    reading = true;
    buttons.refresh.disabled = true;
    try {
      const result = await api('/api/vpn-lab', {action:'status'}, {timeoutMs:5000});
      if (id === request) accept(result, sent);
    } catch {
      if (id === request) reset('unavailable');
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
    if (action === 'arm' || action === 'disarm') {
      body.revision = automatic.revision;
      if (action === 'arm') {
        if (!window.confirm(label('confirmArm'))) return;
        body.confirm = true;
      }
    } else if (action !== 'stop') {
      const question = {start:'confirmStart', apply:'confirmApply', recover:'confirmRecover'}[action];
      if (!window.confirm(label(question, {profile:recovery?.profile}))) return;
      if (action === 'recover') body.revision = recovery.revision;
      body.confirm = true;
    }
    clearTimeout(timer);
    const id = ++request, sent = performance.now();
    reading = false;
    writing = true;
    if (phase === 'off' || phase === 'error') deadline = 0;
    if (transitions[action]) reset(transitions[action]);
    render();
    try {
      const result = await api('/api/vpn-lab', body);
      if (id === request) accept(result, sent);
    } catch {
      if (id === request) reset('unavailable');
    } finally {
      writing = false;
      render();
      if (id !== request) refresh();
      else schedule();
    }
  }
  function suspend() {
    ++request;
    clearTimeout(timer);
    reading = false;
    deadline = 0;
    reset('unavailable');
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
