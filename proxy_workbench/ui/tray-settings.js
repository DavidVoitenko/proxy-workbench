(() => {
  'use strict';
  const login = document.getElementById('desk-autostart');
  const apply = document.getElementById('desk-autostart-apply');
  const note = document.getElementById('desk-autostart-note');
  if (!login || !apply || !note) return;

  const endpoint = '/api/tray-settings';
  const panel = document.createElement('div');
  panel.id = 'desk-tray-settings';
  panel.hidden = true;
  const fields = document.createElement('div');
  fields.className = 'field-grid';
  function checkbox(id) {
    const label = document.createElement('label');
    label.className = 'check-label';
    const input = document.createElement('input');
    input.id = id;
    input.type = 'checkbox';
    const caption = document.createElement('span');
    label.append(input, caption);
    fields.append(label);
    return {input, caption};
  }
  const tray = checkbox('desk-tray-enabled');
  const gateway = checkbox('desk-login-gateway');
  const hint = document.createElement('p');
  hint.className = 'hint';
  const report = document.createElement('p');
  report.className = 'hint';
  report.setAttribute('role', 'status');
  panel.append(fields, hint, report);
  login.closest('.field-grid').before(panel);

  let state = null, busy = false, ticket = 0, timer, error = '';
  function message(code) {
    switch (code) {
      case 'off': return uiLabel('trayPrefs.off');
      case 'running': return uiLabel('trayPrefs.running');
      case 'starting': return uiLabel('trayPrefs.starting');
      case 'disabled': return uiLabel('trayPrefs.disabled');
      case 'display': return uiLabel('trayPrefs.display');
      case 'packages': return uiLabel('trayPrefs.packages');
      case 'explorer': return 'Windows Explorer · ' + uiLabel('trayPrefs.failed');
      case 'backend': return uiLabel('trayPrefs.backend');
      case 'icon': return uiLabel('trayPrefs.icon');
      case 'failed': return uiLabel('trayPrefs.failed');
      case 'desktop_required': return uiLabel('trayPrefs.desktopRequired');
      case 'login_unavailable': return uiLabel('trayPrefs.loginUnavailable');
      case 'save_failed': return uiLabel('trayPrefs.saveFailed');
      default: return uiLabel('trayPrefs.readFailed');
    }
  }

  function render() {
    tray.caption.textContent = uiLabel('trayPrefs.show');
    gateway.caption.textContent = uiLabel('trayPrefs.gateway');
    hint.textContent = uiLabel('trayPrefs.quiet');
    fields.hidden = hint.hidden = !state?.supported;
    panel.hidden = !state?.supported && !error;
    report.textContent = [error && message(error), state?.supported && message(state.status),
      state?.override && uiLabel('trayPrefs.override'),
      state?.supported && !state.login_supported && message('login_unavailable')].filter(Boolean).join(' ');
    tray.input.disabled = busy;
    gateway.input.disabled = busy || login.value !== 'on' || !state?.login_supported;
  }

  async function refresh(poll = false) {
    clearTimeout(timer);
    if (busy || document.hidden || currentTab !== 'help') return;
    const id = ++ticket;
    try {
      const next = await api(endpoint, {action:'status'});
      if (id !== ticket) return;
      if (!next.ok) throw Object.assign(new Error(), {code:next.code});
      error = '';
      // A menu click can change the login item while Help stays open.
      // Keep any unsaved edits as the shell disconnects and reconnects.
      const polling = poll && state?.supported;
      const cleanLogin = !polling || ((login.value === 'on') === state.autostart
        && gateway.input.checked === state.gateway);
      if (next.supported) {
        if (!polling || tray.input.checked === state.enabled) tray.input.checked = next.enabled;
        if (cleanLogin) {
          gateway.input.checked = next.gateway;
          login.value = next.autostart ? 'on' : 'off';
        }
      }
      state = next;
      if (state.status === 'starting') timer = setTimeout(() => refresh(true), 1000);
      else if (state.watch) timer = setTimeout(() => refresh(true), 5000);
    } catch (e) {
      if (id !== ticket) return;
      if (poll && state?.supported) timer = setTimeout(() => refresh(true), 5000);
      else state = null;
      error = e.code || 'read_failed';
    }
    render();
  }

  // The same Apply button commits all three decisions on Windows/Linux.
  // Other platforms retain the existing desktop login-item handler.
  apply.addEventListener('click', async event => {
    if (!state?.supported) return;
    event.stopImmediatePropagation();
    event.preventDefault();
    if (busy) return;
    const autostart = state.login_supported && login.value === 'on';
    const openGateway = autostart && gateway.input.checked;
    if (autostart && (!state.autostart || openGateway !== state.gateway)
        && !window.confirm(openGateway ? uiLabel('trayPrefs.confirmGateway')
          : uiLabel('trayPrefs.confirmLogin'))) return;
    clearTimeout(timer);
    ++ticket;
    busy = apply.disabled = login.disabled = true;
    render();
    let failure = '';
    try {
      const next = await api(endpoint, {action:'save', enabled:tray.input.checked,
        autostart, gateway:openGateway, confirmed:true});
      if (!next.ok) throw Object.assign(new Error(), {code:next.code});
      state = next;
      gateway.input.checked = next.gateway;
      toast(t('desk.autostartDone'));
    } catch (e) {
      failure = e.code || 'save_failed';
      toast(message(failure), true);
    } finally {
      await loadDesktop();
      busy = apply.disabled = false;
      login.disabled = !state.login_supported;
      await refresh();
      if (failure) error = failure;
      render();
    }
  }, true);
  login.addEventListener('change', render);
  document.getElementById('desk-refresh')?.addEventListener('click', () => refresh());
  document.addEventListener('pwb:tab', () => refresh());
  document.addEventListener('visibilitychange', () => {
    if (!document.hidden) return refresh(true);
    clearTimeout(timer);
    ++ticket;
  });
  document.addEventListener('pwb:language', render);
  refresh();
})();
