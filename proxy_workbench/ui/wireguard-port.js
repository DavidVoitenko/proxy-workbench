// Only the owner Desktop injects this panel. The tab never reads the profile.
(() => {
  'use strict';
  const page = $('page-gateway');
  if (!page || $('wireguard-port')) return;
  const label = (key, values) => uiLabel('wireguardPort.' + key, values);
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

  const panel = node('section', 'card'), title = node('h2'), intro = node('p', 'hint');
  panel.id = 'wireguard-port';
  const fields = node('div', 'button-row'), controls = node('div', 'button-row');
  const inputs = {}, captions = {};
  for (const key of ['path', 'target', 'seconds']) {
    const wrap = node('label'), input = inputs[key] = node('input');
    input.id = 'wireguard-port-' + key;
    input.autocomplete = 'off';
    input.autocapitalize = 'none';
    input.spellcheck = false;
    input.addEventListener('input', () => { dismiss(); render(); });
    wrap.append(captions[key] = node('span', 'hint'), input);
    fields.append(wrap);
  }
  const {path, target, seconds} = inputs;
  path.maxLength = 4096;
  target.maxLength = 280;
  target.placeholder = 'files.example.test=10.77.33.2:443';
  Object.assign(seconds, {type: 'number', min: '1', max: '86400', value: '600'});
  const preview = button(() => request('preview'), true);
  const refresh = button(() => request('status'));
  const stop = button(() => request('stop'));
  const reveal = button(() => { visible = !visible; render(); });
  const secret = node('code'), status = node('p', 'hint');
  status.setAttribute('role', 'status');
  controls.append(preview, refresh, stop, reveal, secret);

  const dialog = node('dialog'), heading = node('h2'), profile = node('p'), service = node('code');
  heading.id = 'wireguard-port-review';
  dialog.setAttribute('aria-labelledby', heading.id);
  const scope = node('p'), dns = node('p', 'hint'), actions = node('div', 'button-row');
  const cancel = button(dismiss), start = button(() => request('apply'), true);
  actions.append(cancel, start);
  dialog.append(heading, profile, service, scope, dns, actions);
  panel.append(title, intro, fields, status, controls, dialog);
  if ($('gateway-traffic')) $('gateway-traffic').before(panel);
  else page.append(panel);

  let busy = '', note = '', review, active, poll, expiry, password = '', visible = false;
  const lan = () => Boolean(state?.gateway?.lan);
  const selection = () => ({path: path.value, target: target.value, seconds: Number(seconds.value)});
  function dismiss() {
    clearTimeout(expiry);
    review = null;
    if (dialog.open) dialog.close();
    profile.textContent = service.textContent = '';
  }
  function render() {
    title.textContent = label('title');
    intro.textContent = label('intro');
    for (const key of Object.keys(inputs)) {
      captions[key].textContent = label(key);
      inputs[key].disabled = Boolean(busy || active || lan());
    }
    preview.textContent = label('preview');
    preview.disabled = path.disabled || !path.value || !target.value || !Number.isInteger(+seconds.value)
      || +seconds.value < 1 || +seconds.value > 86400;
    refresh.textContent = label('refresh');
    refresh.disabled = stop.disabled = Boolean(busy);
    stop.hidden = !active;
    stop.textContent = label('stop');
    reveal.hidden = !active || !password;
    reveal.textContent = label(visible ? 'hide' : 'show');
    secret.textContent = visible && active ? password : '';
    if (active) {
      status.textContent = label('open', {port: active.port, time: new Date(active.expires * 1000).toLocaleString()})
        + (password ? '' : ' ' + label('lost'));
    } else {
      status.textContent = busy ? label('busy') : note ? label(note) : lan() ? label('lan') : '';
    }
    if (!review) return;
    heading.textContent = label('heading');
    profile.textContent = review.path;
    service.textContent = review.target;
    scope.textContent = label('scope', review);
    dns.textContent = review.ignores_profile_dns ? label('dns') : '';
    cancel.textContent = uiLabel('hostVpn.cancel');
    start.textContent = label('start');
  }
  async function request(action) {
    if (busy) return;
    const payload = {action};
    if (action === 'preview') Object.assign(payload, selection());
    if (action === 'apply') {
      if (!review || !dialog.open || lan() ||
          Object.entries(selection()).some(([key, value]) => review[key] !== value)) return;
      Object.assign(payload, {confirmation: review.confirmation, confirm: true});
    }
    if (action === 'stop') payload.session = active.session;
    dismiss();
    clearTimeout(poll);
    busy = action;
    render();
    try {
      const row = await api('/api/wireguard-port', payload, {timeoutMs: 65000});
      if (!row?.ok) throw Object.assign(new Error(), {code: row?.code});
      note = '';
      if (action === 'preview') {
        if (lan() || Object.entries(selection()).some(([key, value]) => payload[key] !== value)) {
          note = 'changed';
          return;
        }
        review = {...payload, ...row};
        render();
        dialog.showModal();
        cancel.focus();
        expiry = setTimeout(() => { dismiss(); note = 'changed'; render(); }, row.expires_in * 1000);
      } else if (row.state === 'listening') {
        if (row.session !== active?.session) {
          visible = false;
          password = row.password || '';
        }
        active = {session: row.session, port: row.port, expires: row.expires};
        if (action === 'apply') path.value = target.value = '';
      } else {
        if (active) note = 'closed';
        active = null;
        visible = false;
        password = '';
      }
    } catch (error) {
      dismiss();
      active = null;
      visible = false;
      password = '';
      const code = error.code;
      if (code === 'lan_enabled') note = 'lan';
      else if (['not_installed', 'binary_mismatch'].includes(code)) note = 'core';
      else if (['stale_review', 'review_changed', 'review_expired'].includes(code)) note = 'changed';
      else note = action === 'preview' && code !== 'busy' && code ? 'invalid' : 'unknown';
    } finally {
      busy = '';
      render();
      if (active) poll = setTimeout(() => request('status'), 3000);
    }
  }
  dialog.addEventListener('cancel', dismiss);
  document.addEventListener('pwb:language', render);
  document.addEventListener('pwb:state', () => { if (lan()) dismiss(); render(); });
  window.addEventListener('pagehide', () => {
    dismiss();
    clearTimeout(poll);
    path.value = target.value = password = secret.textContent = '';
    visible = false;
  });
  window.addEventListener('pageshow', event => { if (event.persisted) request('status'); });
  request('status');
})();
