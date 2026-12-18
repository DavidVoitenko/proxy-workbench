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
  const mode = node('select'), modeLabel = node('label'), modeCaption = node('span', 'hint');
  mode.id = 'wireguard-port-count';
  const options = Array.from({length: 8}, (_, i) => new Option('', String(i + 1)));
  for (const option of options) mode.add(option);
  mode.value = '1';
  modeLabel.append(modeCaption, mode);
  fields.append(modeLabel);
  const scheduleHint = node('p', 'hint'), scheduleFields = node('div');
  function change() { dismiss(); note = ''; render(); }
  mode.addEventListener('change', change);
  function field(row, key, maxLength) {
    const wrap = node('label'), input = node('input'), caption = node('span', 'hint');
    input.id = 'wireguard-port-' + key;
    input.autocomplete = 'off';
    input.autocapitalize = 'none';
    input.spellcheck = false;
    input.maxLength = maxLength;
    input.addEventListener('input', change);
    wrap.append(caption, input);
    row.append(wrap);
    return {wrap, input, caption};
  }
  const profiles = options.map((_, i) => {
    const row = node('div', 'button-row');
    const file = field(row, i ? 'path-' + (i + 1) : 'path', 4096);
    const start = field(row, 'at-' + (i + 1), 8);
    start.input.placeholder = '00:00:00';
    scheduleFields.append(row);
    return {row, file, start};
  });
  const serviceField = field(fields, 'target', 280), duration = field(fields, 'seconds', 5);
  const target = serviceField.input, seconds = duration.input;
  target.placeholder = 'files.example.test=10.77.33.2:443';
  Object.assign(seconds, {type: 'number', min: '1', max: '86400', value: '600'});
  const preview = button(() => request('preview'), true);
  const refresh = button(() => request('status'));
  const stop = button(() => request('stop'));
  const reveal = button(() => { visible = !visible; render(); });
  const secret = node('code'), status = node('p', 'hint');
  status.setAttribute('role', 'status');
  controls.append(preview, refresh, stop, reveal, secret);

  const dialog = node('dialog'), heading = node('h2'), profile = node('div'), service = node('code', 'catalog-sample');
  heading.id = 'wireguard-port-review';
  dialog.setAttribute('aria-labelledby', heading.id);
  const scope = node('p'), dns = node('p', 'hint'), actions = node('div', 'button-row');
  const reviewHint = node('p');
  const cancel = button(dismiss), start = button(() => request('apply'), true);
  actions.append(cancel, start);
  dialog.append(heading, service, scope, dns, reviewHint, profile, actions);
  panel.append(title, intro, fields, scheduleHint, scheduleFields, status, controls, dialog);
  if ($('gateway-traffic')) $('gateway-traffic').before(panel);
  else page.append(panel);

  let busy = '', note = '', review, active, poll, expiry, password = '', visible = false;
  const lan = () => Boolean(state?.gateway?.lan);
  function selection() {
    const data = {target: target.value, seconds: Number(seconds.value)};
    if (+mode.value === 1) data.path = profiles[0].file.input.value;
    else data.schedule = profiles.slice(0, +mode.value).map(({file, start}) => ({
      path: file.input.value, at: start.input.value
    }));
    return data;
  }
  function validSchedule(rows) {
    let previous = '';
    for (const {at} of rows) {
      if (!/^([01][0-9]|2[0-3]):[0-5][0-9](:[0-5][0-9])?$/.test(at)) return false;
      const time = at.length === 5 ? at + ':00' : at;
      if (time <= previous) return false;
      previous = time;
    }
    return new Set(rows.map(row => row.path)).size === rows.length;
  }
  function clearFields() {
    target.value = '';
    for (const {file, start} of profiles) file.input.value = start.input.value = '';
  }
  function reviewFiles(data) {
    if (!data.schedule) {
      const text = node('code', 'catalog-sample');
      text.textContent = data.path;
      profile.append(text);
      return [];
    }
    return data.schedule.map(({at, path}, i) => {
      const row = node('p'), wrap = node('label', 'check-label'), box = node('input'), text = node('code', 'catalog-sample');
      box.type = 'checkbox';
      box.addEventListener('change', render);
      text.textContent = (i + 1) + ' · ' + at + ' UTC · ' + path;
      wrap.append(box, text);
      row.append(wrap);
      profile.append(row);
      return box;
    });
  }
  function dismiss() {
    clearTimeout(expiry);
    review = null;
    if (dialog.open) dialog.close();
    profile.textContent = service.textContent = '';
  }
  function render() {
    title.textContent = label('title');
    intro.textContent = label('intro');
    modeCaption.textContent = label('mode');
    options.forEach((option, i) => {
      option.textContent = i ? label('scheduled', {count: i + 1}) : label('single');
    });
    const data = selection(), count = +mode.value;
    const locked = Boolean(busy || active || lan());
    mode.disabled = target.disabled = seconds.disabled = locked;
    serviceField.caption.textContent = label('target');
    duration.caption.textContent = label('seconds');
    fields.hidden = scheduleFields.hidden = Boolean(active);
    scheduleHint.hidden = Boolean(active) || count === 1;
    scheduleHint.textContent = label('scheduleHint');
    profiles.forEach(({row, file, start}, i) => {
      row.hidden = i >= count;
      file.caption.textContent = count === 1 ? label('path') : label('profile', {number: i + 1});
      file.input.disabled = locked || row.hidden;
      start.wrap.hidden = count === 1;
      start.caption.textContent = label('at', {number: i + 1});
      start.input.disabled = file.input.disabled || count === 1;
    });
    const complete = data.schedule ? data.schedule.every(row => row.at && row.path) : data.path;
    const invalid = Boolean(data.schedule && complete && !validSchedule(data.schedule));
    preview.textContent = label('preview');
    preview.disabled = locked || !complete || invalid || !target.value || !Number.isInteger(+seconds.value)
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
        + (active.current ? ' ' + label('current', {number: active.current, count: active.profiles}) : '')
        + (password ? '' : ' ' + label('lost'));
    } else {
      status.textContent = busy ? label('busy') : note ? label(note) :
        lan() ? label('lan') : invalid ? label('invalidSchedule') : '';
    }
    if (!review) return;
    heading.textContent = label('heading');
    start.disabled = review.checks.some(box => !box.checked);
    reviewHint.hidden = !review.schedule;
    reviewHint.textContent = review.schedule ? label('reviewSchedule', {number: review.current}) : '';
    service.textContent = review.target;
    scope.textContent = label(review.schedule ? 'scopeScheduled' : 'scope', review);
    dns.textContent = review.ignores_profile_dns ? label('dns') : '';
    cancel.textContent = uiLabel('hostVpn.cancel');
    start.textContent = label('start');
  }
  async function request(action) {
    if (busy) return;
    const payload = {action};
    const data = selection(), snapshot = JSON.stringify(data);
    if (action === 'preview') Object.assign(payload, data);
    if (action === 'apply') {
      if (!review || !dialog.open || lan() || review.snapshot !== snapshot ||
          review.checks.some(box => !box.checked)) return;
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
        if (lan() || JSON.stringify(selection()) !== snapshot) {
          note = 'changed';
          return;
        }
        review = {...payload, ...row, snapshot, checks: reviewFiles(payload)};
        render();
        dialog.showModal();
        cancel.focus();
        expiry = setTimeout(() => { dismiss(); note = 'changed'; render(); }, row.expires_in * 1000);
      } else if (row.state === 'listening') {
        if (row.session !== active?.session) {
          visible = false;
          password = row.password || '';
        }
        active = {session: row.session, port: row.port, expires: row.expires,
          current: row.current, profiles: row.profiles};
        if (action === 'apply') clearFields();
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
      else if (['invalid_schedule', 'duplicate_profile'].includes(code)) note = 'invalidSchedule';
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
    clearFields();
    password = secret.textContent = '';
    visible = false;
  });
  window.addEventListener('pageshow', event => { if (event.persisted) request('status'); });
  request('status');
})();
