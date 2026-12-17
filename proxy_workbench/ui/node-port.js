// Only the owner Desktop injects this panel. Node links stay in the local file.
(() => {
  'use strict';
  const page = $('page-gateway');
  if (!page || $('node-port')) return;
  const text = (key, values) => uiLabel('nodePort.' + key, values);
  const shared = key => uiLabel('wireguardPort.' + key);
  const el = (tag, cls, ...items) => {
    const node = document.createElement(tag);
    if (cls) node.className = cls;
    node.append(...items);
    return node;
  };
  const button = (fn, primary = false) => {
    const b = el('button', primary ? 'button primary' : 'button light');
    b.type = 'button';
    b.addEventListener('click', fn);
    return b;
  };
  const panel = el('section', 'card'), title = el('h2'), intro = el('p', 'hint');
  panel.id = 'node-port';
  const path = el('input'), target = el('input'), mode = el('select'), seconds = el('input');
  Object.assign(path, {maxLength:4096, placeholder:'/…/nodes.conf'});
  Object.assign(target, {maxLength:253, placeholder:'status.example.test'});
  Object.assign(seconds, {type:'number', min:'1', max:'86400', value:'600'});
  for (let row = 0; row <= 8; row++) mode.add(new Option('', String(row)));
  const fields = [path, target, mode, seconds];
  const captions = fields.map(() => el('span', 'hint'));
  const selection = () => ({path:path.value, target:target.value, serve:Number(mode.value), seconds:Number(seconds.value)});
  const form = el('div', 'button-row', ...fields.map((field, i) => {
    field.autocomplete = 'off';
    field.spellcheck = false;
    field.required = true;
    field.addEventListener('input', reset);
    field.addEventListener('change', reset);
    return el('label', '', captions[i], field);
  }));
  const review = button(() => request('preview'), true);
  const refresh = button(() => request('status'));
  const stop = button(() => request('stop'));
  const reveal = button(() => { visible = !visible; render(); });
  const password = el('code'), status = el('p', 'hint'), output = el('div', 'table-wrap');
  const consent = el('input'), agreement = el('span'), summary = el('p', 'mono');
  consent.type = 'checkbox';
  const run = button(() => request('apply'), true);
  const cancel = button(reset);
  const approval = el('div', '', summary, el('label', 'check-label', consent, agreement), el('div', 'button-row', run, cancel));
  status.setAttribute('role','status');
  panel.append(title, intro, form, el('div', 'button-row', review, refresh, stop, reveal, password), approval, status, output);
  if ($('gateway-traffic')) $('gateway-traffic').before(panel);
  else page.append(panel);
  let current = {}, busy = false, token = '', chosen = '', claim = '', secret = '', visible = false, poll, expired;
  const running = () => ['checking','listening','stopping'].includes(current.state);
  function reset() {
    clearTimeout(expired);
    token = chosen = '';
    consent.checked = false;
    summary.textContent = '';
    if (!running()) current = {};
    render();
  }
  function message() {
    if (current.state === 'error') {
      if (current.code === 'lan_enabled') return shared('lan');
      if (['not_installed','binary_mismatch'].includes(current.code)) return shared('core');
      if (['stale_review','review_changed','review_expired'].includes(current.code)) return shared('changed');
      if (current.code === 'cleanup_unconfirmed') return shared('unknown');
      return text('invalid');
    }
    if (current.state === 'listening')
      return text('ready', {port:current.port, time:new Date(current.expires * 1000).toLocaleTimeString(lang)}) +
        (secret ? '' : ' ' + shared('lost'));
    if (current.state === 'checking') return uiLabel('personal.checkingProxies');
    if (current.state === 'stopping' || busy) return shared('busy');
    if (current.state === 'closed') return text('closed');
    if (current.rows?.some(row => row.result === 'target_refused')) return text('refused');
    return '';
  }
  function render() {
    title.textContent = text('title');
    intro.textContent = text('intro');
    for (const [i, name] of [shared('path'), text('target'), shared('mode'), shared('seconds')].entries())
      captions[i].textContent = name;
    for (let row = 0; row <= 8; row++)
      mode.options[row].textContent = row ? text('serve', {row}) : text('action');
    for (const field of fields) field.disabled = busy || running();
    seconds.parentElement.hidden = mode.value === '0';
    if (mode.value === '0') seconds.value = '600';
    review.textContent = text('review');
    review.disabled = busy || running();
    refresh.textContent = shared('refresh');
    refresh.disabled = busy;
    stop.textContent = current.state === 'checking' ? t('common.cancel') : shared('stop');
    stop.hidden = !running();
    stop.disabled = current.state === 'stopping' || busy;
    approval.hidden = !token;
    agreement.textContent = text('confirm');
    run.textContent = mode.selectedOptions[0].textContent;
    cancel.textContent = t('common.cancel');
    consent.disabled = busy;
    run.disabled = !token || !consent.checked || busy;
    cancel.disabled = busy;
    reveal.hidden = !secret || current.state !== 'listening';
    reveal.textContent = shared(visible ? 'hide' : 'show');
    password.textContent = !reveal.hidden && visible ? secret : '';
    status.textContent = message();
    output.replaceChildren();
    if (!current.rows?.length) return;
    const table = el('table', 'imp-table'), body = el('tbody');
    table.append(el('thead', '', el('tr','', ...[uiLabel('family.rows'), 'TLS',
      uiLabel('personal.status'), uiLabel('personal.latency')].map(x => el('th', '', x)))), body);
    for (const row of current.rows) {
      const result = row.http_status ? 'HTTP ' + row.http_status : row.result ? text('uncertain') : '—';
      const latency = Number.isFinite(row.elapsed_ms) ? fmt(row.elapsed_ms) + ' ' + uiLabel('personal.ms') : '—';
      body.append(el('tr', '', ...[row.row, row.protocol, result, latency].map(x => el('td', '', String(x)))));
    }
    output.append(table);
  }
  async function request(action) {
    if (busy) return;
    const selected = selection();
    const body = {action};
    if (action === 'preview') {
      if (running() || !fields.every(f => f.reportValidity())) return;
      Object.assign(body, selected);
    } else if (action === 'apply') {
      if (!token || !consent.checked || chosen !== JSON.stringify(selected)) return;
      Object.assign(body, {confirmation:token, confirm:true});
    } else if (action === 'status' && claim) body.claim = claim;
    else if (action === 'stop') body.session = current.session;
    busy = true;
    clearTimeout(poll);
    clearTimeout(expired);
    if (action === 'stop') { visible = false; secret = ''; }
    token = '';
    consent.checked = false;
    render();
    try {
      const result = await api('/api/node-port', body);
      if (result.state === 'preview') {
        chosen = JSON.stringify(selected);
        token = result.confirmation;
        summary.textContent = [selected.path, selected.target + ':443', 'Mihomo ' + result.core].join(' · ');
        expired = setTimeout(reset, 60000);
      } else {
        summary.textContent = '';
        if (result.session !== current.session || result.state !== 'listening') {
          visible = false;
          secret = '';
        }
        if (result.claim) claim = result.claim;
        if (result.password) {
          secret = result.password;
          delete result.password;
          claim = '';
        }
        if (!result.session) claim = '';
      }
      current = result;
    } catch {
      visible = false;
      claim = secret = '';
      current = {state:'error', code:'cleanup_unconfirmed'};
    } finally {
      busy = false;
      render();
      if (running()) poll = setTimeout(() => request('status'), current.state === 'listening' ? 2000 : 500);
    }
  }
  consent.addEventListener('change', render);
  document.addEventListener('pwb:language', render);
  document.addEventListener('visibilitychange', () => { if (document.hidden) { visible = false; render(); } });
  window.addEventListener('pagehide', () => {
    clearTimeout(poll);
    clearTimeout(expired);
    token = claim = secret = '';
    visible = false;
    password.textContent = '';
  });
  window.addEventListener('pageshow', event => { if (event.persisted) request('status'); });
  render();
  request('status');
})();
