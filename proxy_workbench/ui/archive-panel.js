;[false, true].forEach(historyMode => {
  'use strict';
  const root = document.getElementById('archive-panel');
  if (!root) return;
  const historyLabels = new Set(['title', 'scope', 'active', 'limit', 'days', 'total', 'jobs', 'bytes',
    'eligible', 'projected', 'blockedHint', 'enable', 'change', 'undoHint', 'confirmEnable', 'confirmUndo',
    'confirmOnce', 'done_enable', 'done_disable', 'done_undo', 'empty', 'moved', 'event_undo', 'event_empty',
    'invalid_days', 'no_eligible_history', 'batch_too_small', 'job_history_unverified', 'unsupported_database_structure',
    'incomplete_job_selection', 'plaintext_credentials_present', 'sqlite_version_unsupported', 'saved', 'reusable']);
  const label = (key, values) => historyMode && historyLabels.has(key)
    ? uiLabel('retentionAuto.' + key, values) : uiLabel('archiveDesk.' + key, values);
  const node = (tag, cls, ...children) => {
    const el = document.createElement(tag);
    if (cls) el.className = cls;
    el.append(...children);
    return el;
  };
  const button = (key, handler, primary = false) => {
    const el = node('button', primary ? 'button primary compact' : 'button light compact', label(key));
    el.type = 'button';
    el.addEventListener('click', handler);
    return el;
  };
  const date = stamp => Number.isFinite(stamp) && stamp > 0
    ? new Date(stamp * 1000).toLocaleString(lang) : '—';
  const problems = new Set(['invalid_request', 'invalid_limit', 'confirmation_required', 'stale',
    'busy', 'clock', 'undo_blocked', 'missing', 'unavailable', 'invalid_days']);
  const details = node('details');
  const heading = node('summary');
  const body = node('div');
  const feedback = node('p', 'hint');
  feedback.setAttribute('role', 'status');
  feedback.setAttribute('aria-live', 'polite');
  const limit = node('input');
  Object.assign(limit, {id:'archive-weekly-limit', name:'limit', type:'number', min:'1',
    max:'10000', step:'1', required:true, value:'100', autocomplete:'off'});
  const days = node('input');
  if (historyMode) {
    limit.id = 'archive-history-limit';
    Object.assign(days, {id:'archive-days', name:'retention_days', type:'number', min:'90',
      max:'3650', step:'1', required:true, value:'90', autocomplete:'off'});
  }
  const valid = () => limit.reportValidity() && (!historyMode || days.reportValidity());
  const current = () => preview && preview.limit === limit.valueAsNumber &&
    (!historyMode || preview.retention_days === days.valueAsNumber);
  const calculation = node('div');
  const actions = node('div', 'button-row');
  details.append(heading, body, feedback);
  root.append(details);

  let busy = false, status = null, preview = null, notice = '', moved = 0;
  function reasons(codes) {
    return codes.map(code => label(code)).join(' ');
  }
  function row(title, value) {
    return node('tr', '', node('th', '', label(title)), node('td', '', value));
  }
  function renderPlan() {
    calculation.replaceChildren();
    if (!current()) return;
    const inventory = historyMode
      ? [row('total', fmt(preview.total)), row('jobs', fmt(preview.jobs)), row('bytes', fmt(preview.database_bytes))]
      : [row('public', fmt(preview.public)), row('archived', fmt(preview.archived)), row('sources', fmt(preview.verified_sources))];
    const table = node('table', 'imp-table', node('tbody', '',
      ...inventory, row('lastScan', date(preview.latest_verified_scan_at)),
      row('eligible', fmt(preview.eligible)), row('projected', fmt(preview.projected)),
      row('next', preview.next_run_at ? date(preview.next_run_at) : label('ready'))));
    calculation.append(node('h4', '', label('calculation')), node('div', 'table-wrap', table));
    if (preview.blockers.length) {
      calculation.append(node('p', 'hint', label('blockedHint') + ' ' + reasons(preview.blockers)));
    }
    if (preview.once_token && preview.projected > 0) {
      const once = button('event_archive', () => change('once'));
      once.textContent = t('sched.runNow') + ' · ' + fmt(preview.projected);
      calculation.append(once);
    }
    calculation.append(node('p', 'hint', label('future')),
      button(status.enabled ? 'change' : 'enable', () => change('enable'), true));
  }

  function render() {
    heading.textContent = label('title') + (status ? ' · ' + label(status.enabled ? 'on' : 'off') : '');
    body.replaceChildren(node('p', 'hint', label('scope')));
    const refresh = button('refresh', () => request('status'));
    actions.replaceChildren(refresh);
    body.append(actions);
    if (status) {
      if (status.enabled) {
        const next = status.due ? label('ready') : date(status.next_run_at);
        body.append(node('p', '', label('active', {n:fmt(status.limit), days:status.retention_days, next})));
        actions.append(button('disable', () => change('disable')));
      }
      if (status.undo_token && status.undo_count > 0) {
        actions.append(button('undo', () => change('undo')));
        body.append(node('p', 'hint', label('undoHint', {n:fmt(status.undo_count)})));
      }
      body.append(node('div', 'button-row',
        ...(historyMode ? [node('label', '', node('span', '', label('days')), days)] : []),
        node('label', '', node('span', '', label('limit')), limit),
        button('preview', () => { if (valid()) request('preview'); })), calculation);
      if (historyMode) {
        body.append(node('p', 'hint', label('bytes') + ' · ' + fmt(status.database_bytes)));
        if (status.compacted === false) body.append(node('p', 'hint', label('reusable')));
        if (status.compacted === true) body.append(node('p', 'hint', label('saved', {n:fmt(status.reclaimed_bytes)})));
      }
      renderPlan();
      body.append(node('h4', '', label('history')));
      if (status.history.length) {
        const headers = ['when', 'event', 'moved', 'reasons'].map(key => node('th', '', label(key)));
        const rows = status.history.map(item => node('tr', '',
          node('td', '', date(item.at)), node('td', '', label('event_' + item.action)),
          node('td', '', fmt(item.moved)), node('td', '', reasons(item.blockers) || '—')));
        body.append(node('div', 'table-wrap', node('table', 'imp-table',
          node('thead', '', node('tr', '', ...headers)), node('tbody', '', ...rows))));
      } else {
        body.append(node('p', 'hint', label('empty')));
      }
    }
    body.inert = busy;
    feedback.textContent = busy ? label('waiting') : notice === 'done_once'
      ? label('moved') + ' · ' + fmt(moved) : notice ? label(notice, {n:fmt(moved)}) : '';
  }

  function change(action) {
    if (busy || !status) return;
    const payload = {confirm:true};
    let prompt;
    if (action === 'once') {
      if (!preview?.once_token || !current() || !valid()) return;
      payload.token = preview.once_token;
      payload.limit = preview.limit;
      prompt = historyMode ? label('confirmOnce', {n:fmt(preview.projected), days:preview.retention_days})
        : t('sched.runNow') + '?\n' + label('projected') + ' · ' + fmt(preview.projected);
    } else if (action === 'enable') {
      if (!current() || !valid()) return;
      payload.token = preview.enable_token;
      payload.limit = preview.limit;
      prompt = label('confirmEnable', {n:fmt(preview.limit), days:preview.retention_days, count:fmt(preview.projected)});
    } else {
      payload.token = action === 'disable' ? status.disable_token : status.undo_token;
      prompt = action === 'disable' ? label('confirmDisable') : label('confirmUndo', {n:fmt(status.undo_count)});
    }
    if (payload.token && window.confirm(prompt)) request(action, payload);
  }

  async function request(action, payload = {}) {
    if (busy) return;
    if (action === 'preview') payload.limit = limit.valueAsNumber;
    if (historyMode && 'limit' in payload) payload.retention_days = days.valueAsNumber;
    const operation = historyMode ? 'history-' + action : action;
    busy = true;
    preview = null;
    notice = '';
    render();
    try {
      const result = await api('/api/archive-panel', {action:operation, ...payload}, {timeoutMs:120000});
      if (result?.ok !== true || result.action !== operation || result.deleted !== 0) {
        status = null;
        notice = problems.has(result?.code) ? result.code : 'unavailable';
      } else if (action === 'preview') {
        preview = result;
      } else {
        status = result;
        limit.value = String(status.limit ?? 100);
        if (historyMode) days.value = String(status.retention_days ?? 90);
        moved = status.moved;
        notice = action === 'status' ? '' : 'done_' + action;
      }
    } catch {
      // On an ambiguous response, fetch a new journal head before any retry.
      status = null;
      notice = 'unavailable';
    } finally {
      busy = false;
      render();
    }
  }

  for (const input of [limit, days]) input.addEventListener('input', () => {
    preview = null;
    renderPlan();
    feedback.textContent = '';
    notice = '';
  });
  details.addEventListener('toggle', () => {
    if (details.open) request('status');
  });
  document.addEventListener('pwb:language', render);
  render();
});
