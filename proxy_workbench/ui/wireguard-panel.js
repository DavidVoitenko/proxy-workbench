// Opted-in Linux Desktop only. Never read a file in the browser or poll the host.
(() => {
  'use strict';
  const page = $('page-gateway');
  if (!page || $('wireguard-panel')) return;
  const wg = (key, values) => uiLabel('wireguard.' + key, values);
  const vpn = key => uiLabel('hostVpn.' + key);
  function node(tag, cls = '') {
    const el = document.createElement(tag);
    el.className = cls;
    return el;
  }
  function button(action, primary = false) {
    const el = node('button', primary ? 'button primary' : 'button light');
    el.type = 'button';
    el.addEventListener('click', action);
    return el;
  }
  function field(id) {
    const el = node('input');
    el.id = id;
    el.autocomplete = 'off';
    el.spellcheck = false;
    el.autocapitalize = 'none';
    return el;
  }
  const panel = node('section', 'card');
  panel.id = 'wireguard-panel';
  const title = node('h2'), intro = node('p', 'hint');
  const files = node('div', 'button-row'), controls = node('div', 'button-row');
  const path = field('wireguard-path'), uuid = field('wireguard-uuid');
  path.maxLength = 4096;
  uuid.maxLength = 36;
  const register = button(() => request('preview', 'register'));
  const refresh = button(() => request('status'));
  const change = button(() => request('preview', nextOperation()));
  const status = node('p', 'hint');
  status.setAttribute('role', 'status');
  files.append(path, register);
  controls.append(uuid, refresh, change);
  const dialog = node('dialog'), heading = node('h2'), target = node('code');
  heading.id = 'wireguard-review';
  dialog.setAttribute('aria-labelledby', heading.id);
  const details = node('p', 'hint'), warning = node('p', 'hint'), actions = node('div', 'button-row');
  const cancel = button(() => dismiss());
  const confirm = button(() => request('apply', review?.operation), true);
  actions.append(cancel, confirm);
  dialog.append(heading, target, details, warning, actions);
  panel.append(title, intro, files, controls, status, dialog);
  if ($('host-vpn')) $('host-vpn').after(panel);
  else page.append(panel);

  let busy = '', review = null, result = null, expiry, generation = 0, loadedAt;
  let lan = Boolean(state?.gateway?.lan);
  const errors = {
    disabled: 'disabled', lan_enabled: 'lan', stale_review: 'changed', preview_changed: 'changed',
    preview_expired: 'changed', confirmation_used: 'changed', state_changed: 'changed',
    manager_changed: 'changed', session_ended: 'changed', storage_unavailable: 'storage',
    invalid_receipt: 'storage', permission_denied: 'denied', ordinary_user_required: 'denied',
    busy: 'busy', nmcli_unavailable: 'tools', busctl_unavailable: 'tools', unsupported_tools: 'tools',
    already_active: 'notOwned', tunnel_conflict: 'conflict', disconnect_pending: 'pending',
    registration_unconfirmed: 'uncertain', rollback_unconfirmed: 'uncertain', outcome_unknown: 'uncertain'
  };
  function nextOperation() {
    if (!result?.ok || result.uuid !== uuid.value) return null;
    if (result.managed_by_workbench && ['activated', 'activating'].includes(result.state)) return 'disconnect';
    if (result.service_available || result.code === 'disconnected' ||
        (result.state === 'inactive' && !result.conflict)) return 'connect';
    return null;
  }
  function describe() {
    if (lan) return vpn('lan');
    if (busy) return vpn('applying');
    if (!result) return '';
    const {code, operation, state, managed_by_workbench: managed} = result;
    if (!result.ok) {
      if (errors[code]) return vpn(errors[code]);
      if (code === 'libnm_required') return wg('tools');
      if (code === 'activation_rolled_back') return wg('rolledBack');
      if (operation === 'register') return wg('file');
      if (code === 'invalid_uuid' || code === 'not_owned') return wg('missing');
      return vpn('unavailable');
    }
    if (code === 'profile_registered') return wg(result.service_available ? 'registered' : 'manual');
    if (code === 'disconnected') return wg('stopped');
    const owner = state === 'inactive' ? '' : ' · ' + vpn(managed ? 'owner' : 'external');
    return wg('status', {time: loadedAt.toLocaleTimeString(), state: vpn(state) + owner}) +
      (result.conflict && state === 'inactive' ? ' ' + vpn('conflict') : '');
  }
  function summary({summary: {route, dns}, warnings}) {
    return wg('routes', {v4: wg(route.ipv4), v6: wg(route.ipv6),
      servers: dns.servers_ipv4 + dns.servers_ipv6, domains: dns.search_domains}) +
      (route.includes_private_ranges ? ' ' + wg('private') : '') +
      (warnings.length ? ' ' + wg('warnings', {codes: warnings.join(', ')}) : '');
  }
  function render() {
    title.textContent = wg('title');
    intro.textContent = wg('intro');
    for (const [input, key] of [[path, 'path'], [uuid, 'uuid']]) {
      input.placeholder = wg(key);
      input.setAttribute('aria-label', input.placeholder);
      input.disabled = Boolean(lan || busy);
    }
    register.textContent = wg('review');
    register.disabled = path.disabled || !path.value;
    refresh.textContent = vpn('refresh');
    refresh.disabled = uuid.disabled || !uuid.value;
    change.hidden = !nextOperation();
    change.disabled = uuid.disabled || change.hidden;
    change.textContent = vpn(nextOperation() === 'connect' ? 'previewConnect' : 'previewDisconnect');
    status.textContent = describe();
    if (!review) return;
    const adding = review.operation === 'register', start = review.operation === 'connect';
    heading.textContent = adding ? wg('registerTitle') : vpn(start ? 'connectTitle' : 'disconnectTitle');
    target.textContent = review.uuid;
    details.textContent = adding ? summary(review) : vpn(review.state);
    warning.textContent = adding ? wg('consent') : vpn(start ? 'connectWarning' : 'disconnectWarning');
    cancel.textContent = vpn('cancel');
    confirm.textContent = adding ? wg('register') : vpn(start ? 'confirmConnect' : 'confirmDisconnect');
  }
  function dismiss() {
    clearTimeout(expiry);
    review = null;
    if (dialog.open) dialog.close();
    target.textContent = details.textContent = '';
  }
  async function request(action, operation) {
    if (busy || lan) return;
    const adding = operation === 'register', applying = action === 'apply';
    const payload = {action};
    if (action === 'status') payload.uuid = uuid.value.trim().toLowerCase();
    else {
      if (!adding && operation !== nextOperation()) return;
      payload.operation = operation;
      if (applying) {
        if (!dialog.open || !review || review.operation !== operation ||
            (adding ? review.path !== path.value : review.uuid !== uuid.value)) return;
        Object.assign(payload, {uuid: review.uuid, confirm: true, confirmation: review.confirmation});
        if (adding) {
          uuid.value = review.uuid; // Keep for inspection even if the reply is lost.
          path.value = '';
        }
      } else if (adding) payload.path = path.value;
      else payload.uuid = uuid.value;
    }
    dismiss();
    busy = action;
    const current = generation;
    render();
    try {
      const row = await api('/api/wireguard-panel', payload, {timeoutMs: 120000});
      if (current !== generation) return;
      if (!row?.ok) throw Object.assign(new Error(), {code: row?.code});
      if (row.operation !== (operation || 'status') || (payload.uuid && row.uuid !== payload.uuid)) throw new Error();
      if (action === 'preview') {
        review = {...row, path: payload.path};
        render();
        dialog.showModal();
        cancel.focus();
        expiry = setTimeout(() => {
          dismiss();
          result = {ok: false, code: 'stale_review'};
          render();
        }, row.expires_in * 1000);
      } else {
        uuid.value = row.uuid;
        result = row;
        loadedAt = new Date();
      }
    } catch (error) {
      if (current !== generation) return;
      dismiss();
      result = {ok: false, operation, code: error.code || (applying ? 'outcome_unknown' : 'unavailable')};
    } finally {
      busy = '';
      render();
    }
  }
  dialog.addEventListener('cancel', dismiss);
  path.addEventListener('input', render);
  uuid.addEventListener('input', () => { result = null; render(); });
  document.addEventListener('pwb:language', render);
  document.addEventListener('pwb:state', () => {
    const next = Boolean(state?.gateway?.lan);
    if (lan === next) return;
    lan = next;
    generation++;
    dismiss();
    result = null;
    render();
  });
  render();
})();
