(() => {
  'use strict';
  const anchor = document.getElementById('grants-panel') || document.getElementById('vpn-preview');
  if (!anchor || document.getElementById('device-replacement')) return;
  const label = (key, values) => uiLabel('replaceDevice.' + key, values);
  const validID = id => typeof id === 'string' && /^grt_[0-9a-f]{24}$/.test(id);
  const stamp = seconds => new Date(seconds * 1000).toISOString().slice(0, 19).replace('T', ' ') + ' UTC';
  const short = id => id.slice(-8);
  function node(tag, name, ...children) {
    const element = document.createElement(tag);
    if (name) element.className = name;
    element.append(...children);
    return element;
  }
  const hint = text => node('p', 'hint', text);
  function button(key, action, values) {
    const control = node('button', 'button light', label(key, values));
    control.type = 'button';
    control.addEventListener('click', action);
    return control;
  }
  const title = node('summary'), form = node('div'), review = node('div'), message = hint('');
  const output = node('div');
  message.setAttribute('role', 'status');
  const panel = node('details', 'advanced-accordion', title, form, review, message, output);
  const root = node('section', 'card', panel);
  root.id = 'device-replacement';
  anchor.after(root);
  let epoch = 0, pending = false, timer, dispose, plan = null;
  const current = tag => epoch === tag && panel.open && root.isConnected;
  const reasons = new Set(['busy', 'not_active', 'expires_soon', 'credentials_exposed', 'unclaimed',
    'access_changed', 'unsupported_meter', 'session_open', 'budget_exhausted', 'time_exhausted',
    'invalid_hours', 'invalid_policy', 'clock_rollback', 'too_many_devices', 'replacement_revoked']);
  function failure(error, writing = false) {
    const code = error?.code;
    if (reasons.has(code)) return label(code);
    if (['plan_changed', 'preview_expired', 'confirmation_required'].includes(code)) return label('stale');
    if (['share_unavailable', 'invalid_share_settings'].includes(code)) return label('share');
    return label(writing ? 'uncertain' : 'error');
  }
  async function post(data) {
    const result = await api('/api/device-replacement', data, {timeoutMs:30000});
    if (result?.ok !== true) throw Object.assign(new Error(), {code:result?.code});
    return result;
  }
  function clearPlan() {
    clearTimeout(timer);
    plan = null;
    review.replaceChildren();
  }
  function reset() {
    ++epoch;
    clearPlan();
    dispose?.();
    dispose = null;
    pending = form.inert = review.inert = false;
    form.replaceChildren();
    output.replaceChildren();
    title.textContent = label('title');
    message.textContent = '';
  }
  function busy(value) {
    pending = form.inert = review.inert = value;
    message.textContent = value ? label('working') : '';
  }
  async function load() {
    if (pending || !panel.open) return;
    reset();
    const tag = epoch;
    const refresh = button('refresh', load);
    busy(true);
    try {
      const state = await post({action:'status'});
      if (!current(tag)) return;
      busy(false);
      if (!state.ready || typeof window.pwbDeviceInvite !== 'function') {
        form.replaceChildren(hint(label('share')), refresh);
        return;
      }
      if (!state.rows.length) {
        form.replaceChildren(hint(label('empty')), refresh);
        return;
      }
      const select = node('select');
      select.autocomplete = 'off';
      select.append(new Option(label('choose'), ''));
      for (const row of state.rows) {
        if (!validID(row.id) || !['clash', 'sing-box', 'base64', 'links'].includes(row.kind)) throw new Error();
        const parts = [short(row.id), row.kind, stamp(row.expires_at)];
        if (row.pending) parts.push(label('pending'));
        select.append(new Option(parts.join(' · '), row.id));
      }
      const preview = button('preview', () => prepare(select.value));
      preview.disabled = true;
      select.addEventListener('change', () => {
        clearPlan();
        preview.disabled = !select.value;
        message.textContent = '';
      });
      form.replaceChildren(hint(label('scope')), node('label', '', label('device'), select),
        node('div', 'button-row', refresh, preview));
    } catch (error) {
      if (!current(tag)) return;
      busy(false);
      form.replaceChildren(refresh);
      message.textContent = failure(error);
    }
  }
  async function prepare(id) {
    if (pending || !validID(id)) return;
    const tag = epoch, started = performance.now();
    clearPlan();
    busy(true);
    try {
      const value = await post({action:'preview', id});
      if (!current(tag)) return;
      if (value.id !== id || !/^[0-9a-f]{64}$/.test(value.review) ||
          !Number.isInteger(value.valid_seconds) || value.valid_seconds < 1 || value.valid_seconds > 120) {
        throw new Error();
      }
      const deadline = started + value.valid_seconds * 1000;
      const accept = node('input');
      Object.assign(accept, {type:'checkbox', autocomplete:'off'});
      const submit = button('replace', () => apply(value, deadline, accept));
      submit.className = 'button danger';
      submit.disabled = true;
      accept.addEventListener('change', () => { submit.disabled = !accept.checked; });
      const rows = [
        ['profile', short(id) + ' · ' + value.kind],
        ['accesses', String(value.accesses)],
        ['expiry', stamp(value.expires_at)],
        ['rules', label(value.country_routed ? 'country' : value.restricted ? 'restricted' : 'same')],
        ['traffic', !value.metered ? label('unmetered') : value.remaining_bytes === null ?
          label('unlimited') : label('total', {n:value.remaining_bytes.toLocaleString(lang)})],
        ['hours', value.minutes_per_window === null ? label('noHours') :
          label('cap', {n:value.minutes_per_window})]
      ];
      const body = node('tbody');
      for (const [key, detail] of rows) body.append(node('tr', '', node('th', '', label(key)), node('td', '', detail)));
      review.replaceChildren(node('h3', '', label('plan')), node('table', 'imp-table', body),
        hint(label('limits')), hint(label('warning')), hint(label('lifetime')),
        node('label', 'check-label', accept, label('consent')),
        node('div', 'button-row', submit, button('cancel', clearPlan)));
      plan = value;
      timer = setTimeout(() => {
        if (plan !== value) return;
        clearPlan();
        message.textContent = label('stale');
      }, Math.max(0, deadline - performance.now()));
      busy(false);
    } catch (error) {
      if (!current(tag)) return;
      busy(false);
      message.textContent = failure(error);
    }
  }
  function checkDelivery(id, tag) {
    // Refresh the new grant by full ID without reloading the one-time invitation.
    const report = node('div');
    report.setAttribute('role', 'status');
    const check = button('checkFile', async () => {
      if (!current(tag) || check.disabled) return;
      check.disabled = true;
      report.replaceChildren(label('working'));
      try {
        const status = await api('/api/personal/vpn-preview', {action:'status'}, {timeoutMs:30000});
        if (!current(tag)) return;
        if (status.devices.store !== 'ok') throw new Error();
        const device = status.devices.served.find(item => item.grant.id === id);
        if (!device) report.replaceChildren(label('not_active'));
        else if (device.invitation === 'pending') report.replaceChildren(label('pending'));
        else if (device.invitation === 'claimed' && device.handoff) {
          report.replaceChildren(window.pwbDeviceHandoff(short(id), device.handoff),
            hint(window.pwbInviteDelivery(device.delivery)));
        } else report.replaceChildren(label('error'));
      } catch (error) {
        if (current(tag)) report.replaceChildren(failure(error));
      } finally {
        check.disabled = false;
      }
    }, {device:short(id)});
    form.append(check, report);
  }
  async function apply(value, deadline, accept) {
    if (pending || value !== plan || !accept.checked || !panel.open) return;
    if (!window.confirm(label('confirm', {id:short(value.id)}))) return;
    if (performance.now() >= deadline) {
      clearPlan();
      message.textContent = label('stale');
      return;
    }
    const tag = epoch;
    busy(true);
    clearPlan();
    let result, shown = false;
    try {
      result = await post({action:'apply', id:value.id, review:value.review, confirm:true, confirm_share:true});
      document.dispatchEvent(new CustomEvent('pwb:personal-change', {detail:root}));
      if (!current(tag)) return;
      if (!validID(result.id) || result.id === value.id || result.replaced !== value.id ||
          result.kind !== value.kind || result.expires_at !== value.expires_at) throw new Error();
      const fresh = await post({action:'status'});
      if (!current(tag)) return;
      if (!fresh.rows.some(row => row.id === result.id && row.pending && row.kind === result.kind &&
          row.expires_at === result.expires_at) || fresh.rows.some(row => row.id === value.id)) throw new Error();
      form.replaceChildren(button('refresh', load));
      dispose = window.pwbDeviceInvite(output, result.invitation, result.minutes,
        {format:result.kind, expiresAt:result.expires_at, credentials:false});
      shown = true;
      checkDelivery(result.id, tag);
      busy(false);
      message.textContent = label('done', {old:short(value.id), device:short(result.id)});
    } catch (error) {
      if (current(tag)) {
        busy(false);
        form.replaceChildren(button('refresh', load));
        message.textContent = failure(error, true);
      }
    } finally {
      if (!shown && validID(result?.id) && result.id !== value.id && result.replaced === value.id) {
        await api('/api/personal/vpn-preview', {action:'revoke', id:result.id, confirm:true}).catch(() => {});
      }
    }
  }
  function close() {
    panel.open = false;
    reset();
  }
  panel.addEventListener('toggle', () => panel.open ? load() : reset());
  for (const event of ['pwb:language', 'pwb:tab', 'pwb:vault-change', 'pwb:provider-change', 'pwb:personal-change']) {
    document.addEventListener(event, e => { if (e.detail !== root) close(); });
  }
  window.addEventListener('pagehide', close);
  reset();
})();
