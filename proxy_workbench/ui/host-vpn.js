// Loaded only by the opted-in, loopback Desktop. No query on mount or poll.
(() => {
  'use strict';
  const page = $('page-gateway');
  if (!page || $('host-vpn')) return;
  const platform = document.currentScript?.dataset.hostVpnPlatform;
  const windows = platform === 'win32';
  let mac = platform === 'darwin';
  const macLabels = new Set([
    'title', 'intro', 'loading', 'applying', 'empty', 'owner', 'external', 'summary',
    'connectWarning', 'disconnectWarning', 'stale', 'notOwned', 'conflict', 'denied', 'disabled',
    'unavailable', 'uncertain', 'activation', 'identity', 'shared', 'resume', 'resumed', 'storage', 'changed'
  ]);
  const winLabels = new Set([
    'title', 'intro', 'loading', 'applying', 'empty', 'owner', 'external', 'summary',
    'connectWarning', 'disconnectWarning', 'notOwned', 'conflict', 'denied', 'disabled',
    'unavailable', 'uncertain', 'activation', 'identity', 'resume'
  ]);
  function label(key, values) {
    const prefix = windows && winLabels.has(key) ? 'winHost.' : mac && macLabels.has(key) ? 'macHost.' : 'hostVpn.';
    return uiLabel(prefix + key, values);
  }
  function node(tag, cls = '') {
    const element = document.createElement(tag);
    element.className = cls;
    return element;
  }
  function button(cls, handler) {
    const element = node('button', 'button ' + cls);
    element.type = 'button';
    element.addEventListener('click', handler);
    return element;
  }

  const panel = node('section', 'card');
  panel.id = 'host-vpn';
  panel.dataset.hostVpnPlatform = platform || '';
  const title = node('h2');
  const intro = node('p', 'hint');
  const bar = node('div', 'button-row');
  const reload = button('light', () => request('list'));
  const select = node('select');
  const preview = button('light', () => request('preview'));
  const summary = node('p', 'hint');
  const status = node('p', 'hint');
  status.setAttribute('role', 'status');
  bar.append(reload, select, preview);
  panel.append(title, intro, bar, summary, status);
  const anchor = $('gateway-traffic');
  if (anchor) anchor.before(panel);
  else page.append(panel);

  const dialog = node('dialog');
  const heading = node('h2');
  heading.id = 'host-vpn-review';
  dialog.setAttribute('aria-labelledby', heading.id);
  const target = node('code');
  const warning = node('p', 'hint');
  const controls = node('div', 'button-row');
  const cancel = button('light', () => dismiss());
  const confirmButton = button('primary', () => request('apply'));
  controls.append(cancel, confirmButton);
  dialog.append(heading, target, warning, controls);
  panel.append(dialog);

  let list = null, selected = null, loadedAt = null, busy = '', message = '', result = null;
  let lan = Boolean(state?.gateway?.lan), generation = 0, review = null, expiry = null;
  const errors = {
    disabled: 'disabled', unsupported_platform: 'disabled', lan_enabled: 'lan',
    unsupported_tools: 'tools', nmcli_unavailable: 'tools', busctl_unavailable: 'tools',
    ordinary_user_required: 'denied', permission_denied: 'denied',
    tunnel_conflict: 'conflict', already_active: 'conflict', not_owned: 'notOwned',
    session_ended: 'changed', manager_changed: 'changed', stale_review: 'changed',
    state_changed: 'changed', profile_unavailable: 'changed',
    credentials_required: 'profile', plugin_unavailable: 'profile', activation_failed: 'profile',
    temporary_profile: 'profile', ambiguous_profile: 'profile', base_connection_missing: 'base',
    storage_unavailable: 'storage', invalid_receipt: 'storage', busy: 'busy',
    disconnect_pending: 'pending', connect_pending: 'pending', receipt_rollback: 'rolledBack',
    receipt_lost: 'uncertain', outcome_unknown: 'uncertain',
    mac_activation: 'activation', mac_identity: 'identity', mac_shared: 'shared',
    mac_sleep: 'resume', mac_interrupted: 'resume', mac_unavailable: 'unavailable',
    mac_storage: 'storage', mac_profile: 'changed',
    win_profile: 'changed', win_activation: 'activation', win_identity: 'identity',
    win_unavailable: 'unavailable', win_channel: 'unavailable', win_stop: 'uncertain'
  };

  function describe(row) {
    const owner = row.state === 'inactive' ? '' : ' · ' + label(row.managed_by_workbench ? 'owner' : 'external');
    return [row.uuid, row.type, label(row.state)].join(' · ') + owner;
  }

  function operation() {
    if (!selected || !list || !['ok', 'stale'].includes(list.ownership)) return null;
    if (selected.managed_by_workbench && ['activated', 'activating'].includes(selected.state)) return 'disconnect';
    if (mac && list.profiles.some(row => row.state === 'unknown')) return null;
    if (selected.state === 'inactive' && !list.active_profiles && !list.other_tunnels) return 'connect';
    return null;
  }

  function render() {
    title.textContent = label('title');
    intro.textContent = label('intro');
    reload.textContent = label(list || result ? 'refresh' : 'load');
    reload.disabled = Boolean(busy || lan);
    select.setAttribute('aria-label', label('select'));
    select.replaceChildren(new Option(label('select'), ''));
    list?.profiles.forEach((row, i) => select.add(new Option(describe(row), String(i), false, row === selected)));
    select.hidden = !list?.profiles.length;
    select.disabled = Boolean(busy || lan);
    select.dataset.inactiveUuid = !lan && operation() === 'connect' ? selected.uuid : '';
    select.dispatchEvent(new Event('pwb:host-selection'));
    preview.hidden = !selected;
    preview.textContent = label(selected?.state === 'inactive' ? 'previewConnect' : 'previewDisconnect');
    preview.disabled = Boolean(busy || lan || !operation());
    summary.hidden = !list;
    summary.textContent = list ? label('summary', {
      time: loadedAt.toLocaleTimeString(), active: list.active_profiles, other: list.other_tunnels
    }) : '';
    let hint = message;
    if (lan) hint = 'lan';
    else if (busy) hint = busy === 'apply' ? 'applying' : 'loading';
    else if (list && !list.profiles.length) hint = 'empty';
    else if (list && list.ownership !== 'ok') hint = list.ownership === 'stale' ? 'stale' : errors[list.ownership] || 'storage';
    else if (selected && !operation()) {
      if (selected.state === 'inactive') hint = 'conflict';
      else hint = selected.managed_by_workbench ? 'pending' : 'notOwned';
    } else if (mac && list?.resumed) hint = 'resumed';
    status.textContent = hint ? label(hint) : result ? label('final', {
      uuid: result.uuid, state: label(result.state)
    }) : '';
    if (review) {
      const start = review.operation === 'connect';
      heading.textContent = label(start ? 'connectTitle' : 'disconnectTitle');
      target.textContent = [review.uuid, review.type, label(review.state)].join(' · ');
      warning.textContent = label(start ? 'connectWarning' : 'disconnectWarning');
      cancel.textContent = label('cancel');
      confirmButton.textContent = label(start ? 'confirmConnect' : 'confirmDisconnect');
    }
  }

  function dismiss() {
    clearTimeout(expiry);
    review = null;
    if (dialog.open) dialog.close();
    target.textContent = '';
  }
  dialog.addEventListener('cancel', dismiss);
  select.addEventListener('change', () => {
    selected = select.value === '' ? null : list?.profiles[Number(select.value)];
    render();
  });

  async function request(action) {
    if (busy || lan) return;
    const payload = {action};
    const changing = action === 'apply';
    if (action !== 'list') {
      if (!operation()) return;
      Object.assign(payload, {operation: operation(), uuid: selected.uuid});
      if (changing) {
        if (!dialog.open || review?.operation !== payload.operation || review.uuid !== payload.uuid) return;
        Object.assign(payload, {confirm: true, confirmation: review.confirmation});
      }
    }
    dismiss();
    const current = generation;
    busy = action;
    message = '';
    result = null;
    if (action !== 'preview') list = selected = null;
    render();
    try {
      const response = await api('/api/host-vpn', payload, {timeoutMs: 90000});
      if (current !== generation) return;
      if (response?.ok !== true) throw Object.assign(new Error(), {code: response?.code});
      mac = response.platform === 'darwin';
      if (action === 'list') {
        list = response;
        loadedAt = new Date();
      } else {
        if (response.uuid !== payload.uuid || response.operation !== payload.operation) throw new Error();
        if (changing) {
          result = response;
          document.dispatchEvent(new CustomEvent('pwb:host-vpn-applied', {detail: response}));
        } else {
          review = response;
          render();
          dialog.showModal();
          cancel.focus();
          expiry = setTimeout(() => {
            dismiss();
            message = 'changed';
            list = selected = null;
            render();
          }, response.expires_in * 1000);
        }
      }
    } catch (error) {
      if (current !== generation) return;
      dismiss();
      list = selected = null;
      message = errors[error.code] || (changing ? 'uncertain' : 'unavailable');
    } finally {
      busy = '';
      render();
    }
  }

  document.addEventListener('pwb:language', render);
  let clockOffset = Date.now() - performance.now();
  let wakeAt = state?.gateway_recovery?.at;
  function invalidateOnWake() {
    if (!mac && !windows) return;
    const now = Date.now() - performance.now();
    const recovery = state?.gateway_recovery;
    const woke = recovery?.code === 'wake' && recovery.at !== wakeAt;
    wakeAt = recovery?.at;
    const paused = Math.abs(now - clockOffset) > 2000;
    clockOffset = now;
    if (!(woke || paused) || !(list || result || review || busy)) return;
    generation++;
    dismiss();
    list = selected = result = null;
    message = busy === 'apply' ? 'uncertain' : 'resume';
    render();
  }
  document.addEventListener('visibilitychange', invalidateOnWake);
  window.addEventListener('focus', invalidateOnWake);
  document.addEventListener('pwb:state', () => {
    invalidateOnWake();
    const next = Boolean(state?.gateway?.lan);
    if (lan === next) return;
    lan = next;
    generation++;
    dismiss();
    list = selected = result = null;
    message = busy === 'apply' ? 'uncertain' : '';
    render();
  });
  render();
})();
