// Only the owner Desktop injects this panel. SSH key files stay on disk.
(() => {
  'use strict';
  const page = $('page-gateway');
  if (!page || $('ssh-port')) return;
  const label = (key, values) => uiLabel('sshPort.' + key, values);
  const shared = key => uiLabel('wireguardPort.' + key);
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
  panel.id = 'ssh-port';
  const controls = node('div', 'button-row'), load = button(() => request('list'));
  const savedHint = node('p', 'hint'), savedList = node('div'), warning = node('p', 'hint');
  savedList.id = 'ssh-saved-profiles';
  warning.setAttribute('role', 'alert');
  const field = node('label'), caption = node('span', 'hint'), select = node('select');
  select.id = 'ssh-port-profile';
  field.append(caption, select);
  const preview = button(() => request(personal ? 'save-preview' : 'preview'), true), refresh = button(() => request('status'));
  const stop = button(() => request('stop')), reveal = button(() => { visible = !visible; render(); });
  const verify = button(() => request('check')), result = node('p', 'hint');
  result.setAttribute('role', 'status');
  const password = node('code'), status = node('p', 'hint');
  status.setAttribute('role', 'status');
  controls.append(load, field, preview, refresh, stop, reveal, password);

  const option = node('label', 'check-label'), onOpen = node('input'), optionText = node('span');
  onOpen.id = 'ssh-check-on-open';
  onOpen.type = 'checkbox';
  onOpen.autocomplete = 'off';
  option.append(onOpen, optionText);
  const dialog = node('dialog'), heading = node('h2'), scope = node('p');
  heading.id = 'ssh-port-review';
  dialog.setAttribute('aria-labelledby', heading.id);
  const change = node('p', 'hint');
  dialog.append(heading, change);
  const facts = ['server', 'service', 'key'].map(key => {
    const caption = node('p', 'hint'), value = node('code', 'catalog-sample');
    dialog.append(caption, value);
    return {key, caption, value};
  });
  const approval = node('label', 'check-label'), check = node('input'), consent = node('span');
  check.type = 'checkbox';
  check.addEventListener('change', render);
  approval.append(check, consent);
  const actions = node('div', 'button-row'), cancel = button(dismiss), start = button(() => request('apply'), true);
  actions.append(cancel, start);
  dialog.append(scope, approval, actions);
  panel.append(title, intro, savedHint, warning, option, savedList, controls, status, verify, result, dialog);

  let personal = false, saved = [], storageError = false, reload = false;
  function place() {
    // Share one review, listener and temporary password across both entry points.
    personal = Boolean($('personal-proxies') && currentTab === 'sources');
    if (personal) $('personal-proxies').after(panel);
    else if ($('gateway-traffic')) $('gateway-traffic').before(panel);
    else page.append(panel);
  }
  place();

  let windows = false, busy = false, note = '', review, active, poll, expiry, secret = '', visible = false, epoch = 0;
  const lan = () => Boolean(state?.gateway?.lan);
  function dismiss() {
    clearTimeout(expiry);
    review = null;
    check.checked = onOpen.checked = false;
    if (dialog.open) dialog.close();
    for (const fact of facts) fact.value.textContent = '';
    heading.textContent = scope.textContent = '';
  }
  function forget() {
    active = null;
    secret = password.textContent = '';
    visible = false;
  }
  function measurement(row) {
    if (!row) return '';
    if (row.result === 'checking') return uiLabel('notice.checking');
    const key = {
      passed: 'attempt.state.passed', blocked: 'personal.blocked', timeout: 'personal.timedOut',
      target_unavailable: 'personal.targetUnavailable', auth_failed: 'personal.wrongLoginOrPassword',
      tls: 'attempt.kind.tls', size_rule: 'attempt.kind.size_rule'
    }[row.result] || 'personal.checkFailed';
    return [uiLabel('personal.myProxies'), 'HTTPS GET /', uiLabel(key),
      row.status && 'HTTP ' + row.status, row.ms + ' ' + uiLabel('personal.ms'),
      row.bytes + ' ' + uiLabel('traffic.bytes'), new Date(row.checked_at * 1000).toLocaleString()
    ].filter(Boolean).join(' · ');
  }
  function render() {
    title.textContent = label(personal ? 'savedTitle' : 'title');
    savedHint.hidden = savedList.hidden = !personal;
    savedHint.textContent = personal ? label('savedHint') : '';
    warning.hidden = !storageError;
    warning.textContent = storageError ? label('storage') : '';
    option.hidden = Boolean(active || (!select.value && !(personal && saved.length)));
    onOpen.disabled = Boolean(busy || active || lan());
    optionText.textContent = label('checkOnOpen');
    savedList.replaceChildren();
    if (personal && !lan()) for (const row of saved) {
      const group = node('div', 'button-row'), name = node('strong'), detail = node('span', 'hint');
      name.textContent = row.profile;
      const isOpen = active?.profile === row.profile && active.saved;
      // A previous pass belongs to the closed session, even on a reconnect
      // to the very same profile. Show only live measurements while open.
      const https = isOpen ? active.https : row.https;
      const outcome = https && !isOpen ? label('lastCheck') + ' · ' + measurement(https) : measurement(https);
      detail.textContent = [isOpen ? 'SOCKS5 · 127.0.0.1:' + active.port : label('closed'),
        row.changed ? label('changed') : outcome || uiLabel('personal.unchecked')].join(' · ');
      const connect = button(() => {
        select.replaceChildren(new Option(row.profile, row.profile));
        select.value = row.profile;
        request('save-preview');
      });
      const remove = button(() => {
        if (window.confirm(label('forget') + ' · ' + row.profile + '?')) request('forget', row.profile);
      });
      connect.textContent = label('preview');
      remove.textContent = label('forget');
      connect.disabled = remove.disabled = Boolean(busy || active);
      group.append(name, detail, connect, remove);
      savedList.append(group);
    }
    intro.textContent = label(windows ? 'windowsIntro' : 'intro');
    load.textContent = label('load');
    caption.textContent = label('profile');
    preview.textContent = label('preview');
    refresh.textContent = shared('refresh');
    stop.textContent = shared('stop');
    reveal.textContent = shared(visible ? 'hide' : 'show');
    password.textContent = visible && active ? secret : '';
    load.hidden = Boolean(active);
    field.hidden = preview.hidden = Boolean(active || !select.value);
    load.disabled = select.disabled = preview.disabled = Boolean(busy || active || lan());
    refresh.disabled = stop.disabled = busy;
    stop.hidden = !active;
    reveal.hidden = !active || !secret;
    verify.hidden = !active;
    verify.disabled = busy || !active || lan() || active.https?.result === 'checking';
    verify.textContent = uiLabel('notice.checkNow') + ' · HTTPS GET / → 200';
    result.textContent = measurement(active?.https);
    result.hidden = !result.textContent;
    if (active) {
      const time = new Date(active.expires * 1000).toLocaleString();
      const connection = active.https?.result === 'passed'
        ? [active.profile, 'SOCKS5', '127.0.0.1:' + active.port, 'workbench', uiLabel('vpn.expires') + ' ' + time].join(' · ')
        : label('open', {...active, time});
      status.textContent = connection + (secret ? '' : ' ' + shared('lost'));
    } else {
      status.textContent = busy ? shared('busy') : lan() ? shared('lan') :
        note ? uiLabel(note) : '';
    }
    if (!review) return;
    heading.textContent = label('heading', review);
    change.hidden = !review.changed;
    change.textContent = review.changed ? label('changed') : '';
    const values = [review.user + '@' + review.server + ':' + review.ssh_port, review.allow, review.fingerprint];
    facts.forEach(({caption, value, key}, index) => {
      caption.textContent = label(key);
      value.textContent = values[index];
    });
    scope.textContent = [label('scope', review), review.check_https && label('checkOnOpen')].filter(Boolean).join(' ');
    consent.textContent = label('approve');
    start.disabled = !check.checked || busy || lan();
    start.textContent = [label('start'), review.saving && label('save')].filter(Boolean).join(' · ');
    cancel.textContent = uiLabel('hostVpn.cancel');
  }
  async function request(action, profile) {
    if (busy) return;
    if (action === 'status' && personal && !lan()) action = 'saved';
    const generation = epoch, payload = {action}, previewing = action === 'preview' || action === 'save-preview';
    if (previewing) {
      payload.profile = select.value;
      if (onOpen.checked) payload.check_https = true;
    }
    if (action === 'forget') payload.profile = profile;
    if (action === 'apply') {
      if (!review || !dialog.open || !check.checked || lan() || review.profile !== select.value) return;
      Object.assign(payload, {confirmation: review.confirmation, confirm: true});
      if (review.check_https) payload.check_https = true;
    }
    if (action === 'check' && (!active || lan() || active.https?.result === 'checking')) return;
    if (action === 'stop' || action === 'check') payload.session = active.session;
    dismiss();
    clearTimeout(poll);
    busy = true;
    render();
    try {
      const row = await api('/api/ssh-port', payload, {timeoutMs: 65000});
      if (generation !== epoch) return;
      if (!row?.ok) throw Object.assign(new Error(), {code: row?.code});
      windows = row.windows === true;
      if (row.saved) {
        saved = row.saved;
        storageError = Boolean(row.storage_error);
      }
      if (personal && (action === 'apply' || action === 'stop')) reload = true;
      note = '';
      if (action === 'list') {
        select.replaceChildren(...row.profiles.map(name => new Option(name, name)));
        select.value = row.profiles[0] || '';
        if (!select.value) note = windows ? 'sshPort.windowsEmpty' : 'sshPort.empty';
      } else if (previewing) {
        if (reload || lan() || row.profile !== select.value || Boolean(row.saving) !== personal) return;
        if (row.check_https !== Boolean(payload.check_https)) throw new Error();
        review = row;
        render();
        dialog.showModal();
        cancel.focus();
        expiry = setTimeout(() => { dismiss(); note = 'wireguardPort.changed'; render(); }, row.expires_in * 1000);
      } else if (row.state === 'listening') {
        if (row.session !== active?.session) {
          visible = false;
          secret = row.password || '';
        }
        active = {session: row.session, profile: row.profile, port: row.port, expires: row.expires, https: row.https, saved: row.bookmarked};
      } else {
        if (active) note = 'wireguardPort.closed';
        forget();
      }
    } catch (error) {
      if (generation !== epoch) return;
      dismiss();
      forget();
      if (action === 'saved') saved = [];
      if (error.code === 'ssh_storage') note = 'sshPort.storage';
      else if (error.code === 'lan_enabled') note = 'wireguardPort.lan';
      else if (['stale_review', 'review_changed', 'review_expired'].includes(error.code)) note = 'wireguardPort.changed';
      else if (error.code === 'ssh_unavailable') note = 'sshPort.failed';
      else if (previewing || action === 'list') note = windows ? 'sshPort.windowsInvalid' : 'sshPort.invalid';
      else note = 'wireguardPort.unknown';
    } finally {
      if (generation === epoch) {
        busy = false;
        render();
        if (reload) { reload = false; request('status'); }
        else if (active) poll = setTimeout(() => request('status'), active.https?.result === 'checking' ? 500 : 3000);
      }
    }
  }
  select.addEventListener('change', () => { dismiss(); note = ''; render(); });
  dialog.addEventListener('cancel', dismiss);
  document.addEventListener('pwb:language', render);
  document.addEventListener('pwb:tab', () => {
    dismiss();
    visible = false;
    place();
    render();
    if (busy) reload = true;
    else if (personal || currentTab === 'gateway') request('status');
  });
  document.addEventListener('pwb:state', () => { if (lan()) dismiss(); render(); });
  window.addEventListener('pagehide', () => {
    epoch++;
    busy = false;
    dismiss();
    clearTimeout(poll);
    forget();
    select.replaceChildren();
    saved = [];
    render();
  });
  window.addEventListener('pageshow', event => { if (event.persisted) request('status'); });
  request('status');
})();
