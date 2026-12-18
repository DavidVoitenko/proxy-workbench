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
  Object.assign(target, {maxLength:2031, placeholder:'status.example.test'});
  Object.assign(seconds, {type:'number', min:'1', max:'86400', value:'600'});
  for (let row = 0; row <= 8; row++) mode.add(new Option('', String(row)));
  const fields = [path, target, mode, seconds];
  const targetsHint = el('p', 'hint');
  const multiple = () => target.value.includes(',');
  const captions = fields.map(() => el('span', 'hint'));
  let tun = null;
  const selection = () => tun ? {path:path.value, target:target.value, ...tun,
    route_ip:address.value, platform:platform.value} : ({path:path.value, target:target.value, serve:Number(mode.value), seconds:Number(seconds.value)});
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
  const retry = button(() => reviewSaved(null));
  const erase = button(() => request('clear'));
  const stop = button(() => request('stop'));
  const reveal = button(() => { visible = !visible; render(); });
  const password = el('code'), status = el('p', 'hint'), output = el('div', 'table-wrap');
  const consent = el('input'), agreement = el('span'), summary = el('p', 'mono');
  const address = el('input'), platform = el('select'), addressLabel = el('span'), platformLabel = el('span');
  Object.assign(address, {maxLength:127, autocomplete:'off', required:true, spellcheck:false});
  for (const name of ['Linux', 'macOS', 'Windows']) platform.add(new Option(name, name.toLowerCase()));
  for (const field of [address, platform]) {
    field.addEventListener('input', reset);
    field.addEventListener('change', reset);
  }
  const routeConsent = el('input'), keyConsent = el('input'), routeText = el('span'), keyText = el('span');
  const checks = [consent, routeConsent, keyConsent];
  for (const check of checks) Object.assign(check, {type:'checkbox', autocomplete:'off'});
  const extra = el('div', '', el('label', 'check-label', routeConsent, routeText),
    el('label', 'check-label', keyConsent, keyText));
  const tunTitle = el('h3'), scopeHint = el('p', 'hint');
  const previewTun = button(() => request('tun_preview'), true);
  const closeTun = button(() => { tun = null; reset(); });
  const tunFields = el('div', '', tunTitle, scopeHint, el('div', 'button-row',
    el('label', '', addressLabel, address), el('label', '', platformLabel, platform), previewTun, closeTun));
  const approved = () => consent.checked && (!tun || (routeConsent.checked && keyConsent.checked));
  const run = button(() => request(tun ? 'tun_download' : 'apply'), true);
  const cancel = button(reset);
  const approval = el('div', '', summary, el('label', 'check-label', consent, agreement), extra, el('div', 'button-row', run, cancel));
  status.setAttribute('role','status');
  panel.append(title, intro, targetsHint, form, el('div', 'button-row', review, refresh, retry, stop, reveal, password, erase),
    approval, status, output);
  if ($('gateway-traffic')) $('gateway-traffic').before(panel);
  else page.append(panel);
  let current = {}, busy = false, token = '', chosen = '', claim = '', secret = '', visible = false, poll, expired;
  function verdict(row) {
    const status = item => item.http_status ? 'HTTP ' + item.http_status : text('uncertain');
    if (!row.checks) return status(row);
    return row.checks.map((item, n) => text('service', {index:n + 1}) + ' · ' + status(item)).join(' / ');
  }
  const nodeProtocol = row => row.protocol === 'ss' ? 'Shadowsocks · AEAD' : row.protocol + ' · TLS';
  // A second tbody keeps private node rows outside the public selection,
  // sorting, numbering and download handlers. Only a user opt-in reveals it.
  const table = $('result-table');
  const privateRows = el('tbody'), include = el('input'), caption = el('span'), scope = el('p','hint');
  const toggle = el('div', 'button-row', el('label','check-label', include, caption), scope);
  include.type = 'checkbox';
  include.id = 'show-personal-nodes';
  include.autocomplete = 'off';
  privateRows.id = 'personal-node-rows';
  include.setAttribute('aria-controls', privateRows.id);
  if (table) {
    table.parentElement.before(toggle);
    table.querySelector('thead').after(privateRows);
  }
  let latest = null;
  include.addEventListener('change', () => {
    renderResultsRows();
    if (include.checked && !busy) request('status');
  });
  const running = () => ['checking','listening','stopping'].includes(current.state);
  function reset() {
    clearTimeout(expired);
    token = chosen = '';
    for (const check of checks) check.checked = false;
    summary.textContent = '';
    if (!running()) current = {};
    render();
  }
  function message() {
    if (current.state === 'exported') return text('tunDone');
    if (current.state === 'tun_failed') return text('tunFailed');
    if (current.state === 'error') {
      if (['invalid_destination','route_conflict'].includes(current.code)) return text(multiple() ? 'groupInvalid' : 'tunInvalid');
      if (current.code === 'lan_enabled') return shared('lan');
      if (['not_installed','binary_mismatch'].includes(current.code)) return shared('core');
      if (['stale_review','review_changed','review_expired'].includes(current.code)) return shared('changed');
      if (current.code === 'cleanup_unconfirmed') return shared('unknown');
      return text('invalid');
    }
    if (current.state === 'listening')
      return text('ready', {port:current.port, time:new Date(current.expires * 1000).toLocaleTimeString(lang)}) +
        (secret ? '' : ' ' + shared('lost'));
    if (current.state === 'checking') return text('checking', {
      done:current.rows?.length || 0, total:current.total
    });
    if (current.state === 'stopping' || busy) return shared('busy');
    if (!token && latest?.stale) return text('outdated');
    if (!token && latest?.interrupted)
      return text('interrupted', {done:latest.rows.length, total:latest.total});
    if (current.state === 'closed') return text('closed');
    if (current.rows?.some(row => row.result === 'target_refused')) return text('refused');
    return '';
  }
  function tunButton(row) {
    const batch = latest.batch;
    const open = button(() => {
      if (busy || running() || latest?.batch !== batch || latest.stale) return;
      if (typeof showTab === 'function') showTab('gateway');
      tun = {batch, row};
      address.value = '';
      reset();
      tunFields.scrollIntoView({block:'nearest'});
      address.focus();
    });
    open.classList.add('chip');
    open.textContent = text('tunOpen');
    open.disabled = busy || running();
    return open;
  }
  function reviewSaved(row) {
    if (busy || running() || !latest || latest.stale) return;
    if (typeof showTab === 'function') showTab('gateway');
    tun = null;
    mode.value = String(row || 0);
    reset();
    panel.scrollIntoView({block:'nearest'});
    // The browser must still supply the original path and domain. A different
    // tab never learns either one from a result or from the history action.
    request(row ? 'from_row' : 'resume');
  }
  function renderResultsRows() {
    if (!table) return;
    caption.textContent = text('results');
    toggle.hidden = !latest?.rows.length;
    scope.textContent = include.checked ? text(latest?.stale ? 'outdated' : 'resultsScope') : '';
    privateRows.replaceChildren();
    privateRows.hidden = toggle.hidden || !include.checked;
    if (privateRows.hidden) return;
    for (const row of latest.rows) {
      const tr = el('tr');
      const code = verdict(row);
      for (const column of table.querySelectorAll('thead th[data-col]')) {
        const name = column.dataset.col;
        const td = el('td', '', '—');
        td.dataset.col = name;
        td.classList.toggle('col-off', column.classList.contains('col-off'));
        if (name === 'col-check') td.textContent = '';
        if (name === 'col-num') td.textContent = fmt(row.row);
        if (name === 'col-proxy') td.textContent = nodeProtocol(row) + ' · ' + code;
        if (name === 'col-latency' && Number.isFinite(row.elapsed_ms))
          td.textContent = fmt(row.elapsed_ms) + ' ' + uiLabel('personal.ms');
        if (name === 'col-age') td.textContent = new Date(row.checked_at * 1000).toLocaleTimeString(lang);
        if (name === 'col-actions' && row.result === 'passed' && !latest.stale) {
          const open = button(() => reviewSaved(row.row));
          open.classList.add('chip');
          open.textContent = text('openReview');
          open.disabled = busy || running();
          td.replaceChildren(open, tunButton(row.row));
        }
        tr.append(td);
      }
      privateRows.append(tr);
    }
  }
  function render() {
    title.textContent = text('title');
    intro.textContent = text('intro');
    targetsHint.textContent = text('targetsHint');
    for (const [i, name] of [shared('path'), text('target'), shared('mode'), shared('seconds')].entries())
      captions[i].textContent = name;
    for (let row = 0; row <= 8; row++)
      mode.options[row].textContent = row ? text('serve', {row}) : text('action');
    for (const field of fields) field.disabled = busy || running();
    if (!tun) tunFields.remove();
    else if (!tunFields.isConnected) approval.before(tunFields);
    mode.parentElement.hidden = !!tun;
    seconds.parentElement.hidden = !!tun || mode.value === '0';
    tunTitle.textContent = tun ? text('tunRow', {row:tun.row}) : '';
    scopeHint.textContent = text(multiple() ? 'groupScope' : 'tunScope');
    addressLabel.textContent = text(multiple() ? 'groupAddress' : 'tunAddress');
    platformLabel.textContent = text('tunPlatform');
    previewTun.textContent = text('tunReview');
    closeTun.textContent = t('common.cancel');
    closeTun.hidden = previewTun.hidden = !!token;
    address.disabled = platform.disabled = previewTun.disabled = closeTun.disabled = busy || running();
    routeText.textContent = text(multiple() ? 'groupRoute' : 'tunRoute');
    keyText.textContent = text('tunCredentials');
    extra.hidden = !tun;
    review.hidden = refresh.hidden = !!tun;
    if (mode.value === '0') seconds.value = '600';
    review.textContent = text('review');
    review.disabled = busy || running();
    refresh.textContent = shared('refresh');
    refresh.disabled = busy;
    stop.textContent = current.state === 'checking' ? t('common.cancel') : shared('stop');
    retry.textContent = text('retry');
    retry.hidden = !!tun || running() || !latest?.resume || Boolean(token);
    retry.disabled = busy;
    erase.textContent = text('clear');
    erase.hidden = !!tun || !latest || running() || Boolean(token);
    erase.disabled = busy;
    stop.hidden = !running();
    stop.disabled = current.state === 'stopping' || busy;
    approval.hidden = !token;
    agreement.textContent = text(multiple() ? 'groupConfirm' : 'confirm');
    run.textContent = tun ? text('tunDownload') : mode.selectedOptions[0].textContent;
    cancel.textContent = t('common.cancel');
    for (const check of checks) check.disabled = busy;
    run.disabled = !token || !approved() || busy;
    cancel.disabled = busy;
    reveal.hidden = !secret || current.state !== 'listening';
    reveal.textContent = shared(visible ? 'hide' : 'show');
    password.textContent = !reveal.hidden && visible ? secret : '';
    status.textContent = message();
    renderResultsRows();
    output.replaceChildren();
    const rows = token || running() ? current.rows : latest?.rows;
    if (!rows?.length) return;
    const table = el('table', 'imp-table'), body = el('tbody');
    table.append(el('thead', '', el('tr','', ...[uiLabel('family.rows'), t('filter.protocol'),
      uiLabel('personal.status'), uiLabel('personal.latency')].map(x => el('th', '', x)))), body);
    for (const row of rows) {
      const result = row.result ? verdict(row) : '—';
      const latency = Number.isFinite(row.elapsed_ms) ? fmt(row.elapsed_ms) + ' ' + uiLabel('personal.ms') : '—';
      const tr = el('tr', '', ...[row.row, nodeProtocol(row), result, latency].map(x => el('td', '', String(x))));
      if (!tun && !token && !running() && row.result === 'passed' && latest && !latest.stale)
        tr.lastElementChild.append(' ', tunButton(row.row));
      body.append(tr);
    }
    output.append(table);
  }
  async function request(action) {
    if (busy) return;
    const selected = selection();
    const body = {action};
    if (action === 'tun_preview') {
      if (!tun || running() || ![path, target, address].every(f => f.reportValidity())) return;
      Object.assign(body, selected);
    } else if (['preview','from_row','resume'].includes(action)) {
      if (running() || !fields.every(f => f.reportValidity())) return;
      Object.assign(body, selected);
      if (action !== 'preview') body.batch = latest.batch;
    } else if (action === 'clear') {
      if (!latest || running()) return;
      body.batch = latest.batch;
    } else if (action === 'apply' || action === 'tun_download') {
      if (!token || !approved() || chosen !== JSON.stringify(selected)) return;
      if (action === 'tun_download') Object.assign(body, {confirm_route:true, confirm_credentials:true});
      Object.assign(body, {confirmation:token, confirm:true});
    } else if (action === 'status' && claim) body.claim = claim;
    else if (action === 'stop') body.session = current.session;
    if (action === 'status') tun = null;
    busy = true;
    clearTimeout(poll);
    clearTimeout(expired);
    if (action === 'stop') { visible = false; secret = ''; }
    token = '';
    for (const check of checks) check.checked = false;
    render();
    try {
      const result = await api('/api/node-port', body);
      if (action === 'tun_download' && result.ok) {
        if (!tun || chosen !== JSON.stringify(selection()) || !result.profile) throw new Error();
        const file = new Blob([result.profile], {type:'application/octet-stream'});
        delete result.profile;
        const link = el('a');
        link.download = 'personal-node.yaml';
        link.href = URL.createObjectURL(file);
        try { link.click(); } finally { URL.revokeObjectURL(link.href); }
        tun = null;
        address.value = '';
      }
      if (action === 'clear' && result.ok) {
        latest = null;
        include.checked = false;
      }
      if (action === 'status' || action === 'apply' || result.state === 'checked') {
        const snapshot = await api('/api/node-port', {action:'results'});
        latest = snapshot.results || null;
      }
      if (result.state === 'preview') {
        chosen = JSON.stringify(selected);
        token = result.confirmation;
        const routes = result.route?.split(',');
        const services = selected.target.split(',').map((name, n) =>
          name + ':443' + (routes ? ' → ' + routes[n] : ''));
        summary.textContent = [selected.path, ...services, 'Mihomo ' + result.core].join(' · ');
        if (result.route) summary.textContent += ' · TCP 443 · ' + result.platform;
        if (result.requests) summary.textContent += ' · ' + text('requests', {count:result.requests});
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
  for (const check of checks) check.addEventListener('change', render);
  document.addEventListener('pwb:language', render);
  document.addEventListener('visibilitychange', () => { if (document.hidden) { visible = false; render(); } });
  window.addEventListener('pagehide', () => {
    clearTimeout(poll);
    clearTimeout(expired);
    token = chosen = claim = secret = '';
    tun = null;
    address.value = '';
    visible = false;
    latest = null;
    include.checked = false;
    renderResultsRows();
    password.textContent = '';
  });
  window.addEventListener('pageshow', event => { if (event.persisted) request('status'); });
  render();
  request('status');
})();
