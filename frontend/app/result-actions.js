// ---------------------------------------------------------------------------
// Result list: views, scopes, bulk actions, tags, saved views, matrix
// ---------------------------------------------------------------------------
const COLUMN_LABELS = {
  check: 'col.check', num: 'col.num', proxy: 'col.proxy', score: 'col.quality', latency: 'col.latency',
  jitter: 'col.jitter', speed: 'col.mbps', success: 'col.success', uptime: 'col.uptime',
  cleanliness: 'col.cleanliness', anonymity: 'col.anonymity', country: 'col.country',
  provider: 'col.provider', network_type: 'workspace.comparison.endpointType', age: 'col.age', actions: 'col.actions'
};
const COLUMNS_KEY = 'proxy-workbench-columns';
const resultState = {view: 'fresh', scope: 'page', digest: '', columns: null, views: [], selectionScope: ''};

function savedCountryRules(basis, unknown) {
  const rules = {};
  if (['exit','either'].includes(basis)) rules.country_basis = basis;
  if (['include_unverified','require_measurement'].includes(unknown)) rules.country_unknown = unknown;
  return rules;
}

function setCountryRules(basis, unknown) {
  const rules = resultState.countryRules = savedCountryRules(basis, unknown);
  const source = $('result-country-basis'), missing = $('result-country-unknown');
  if (source) source.value = rules.country_basis || 'endpoint';
  if (missing) missing.value = rules.country_unknown || 'exclude';
  if ($('country-rule-defaults')) $('country-rule-defaults').disabled = !Object.keys(rules).length;
}

function setupCountryRules() {
  const source = $('result-country-basis'), missing = $('result-country-unknown');
  if (!source || !missing) return;
  const apply = (basis, unknown) => {
    setCountryRules(basis, unknown);
    clearTimeout(searchTimer);
    offset = 0;
    return loadResults();
  };
  source.onchange = missing.onchange = () => apply(source.value, missing.value);
  $('country-rule-defaults').onclick = () => apply('endpoint', 'exclude');
  setCountryRules('endpoint', 'exclude');
}

function countryMatchLabel(row) {
  const key = row.country_match;
  if (!['endpoint','exit','both','unverified','needs_measurement'].includes(key)) return '';
  const uncertain = key === 'unverified' || key === 'needs_measurement';
  return `<span class="country-match${uncertain ? ' unverified' : ''}">${esc(t('countryRule.match.' + key))}</span>`;
}

function personalResultFilters() {
  const personal = {};
  const mark = $('result-mark')?.value || '';
  const tag = $('result-tag')?.value.trim() || '';
  const note = $('result-note-search')?.value.trim() || '';
  if (mark) personal.mark = mark;
  if (tag) personal.tag = tag;
  if (note) personal.note_q = note;
  return personal;
}

function resultQuery() {
  return {
    ...resultState.countryRules,
    ...personalResultFilters(),
    ...($('result-stable-only')?.value ? {stable_only:'1'} : {}),
    ...($('result-network-type')?.value ? {network_type:$('result-network-type').value} : {}),
    sort: $('result-sort') ? $('result-sort').value : 'recommended',
    min_success: $('result-min') ? $('result-min').value : '1',
    min_anonymity: $('result-anon') ? $('result-anon').value : 'any',
    quick: activeQuickFilter(),
    protocol: $('result-protocol') ? $('result-protocol').value : 'all',
    max_latency: Number($('result-max-latency') ? $('result-max-latency').value : 0) || 0,
    country: $('result-country') ? $('result-country').value.trim() : '',
    hosting: resultHostingFilter(),
    // F02: the table can be about one collection; an empty value is every
    // collection the active profile measured.
    collection: $('result-collection') ? $('result-collection').value : '',
    q: $('result-search') ? $('result-search').value.trim() : '',
    view: resultState.view,
    offset
  };
}

function rememberColumns(list) {
  resultState.columns = list;
  try { localStorage.setItem(COLUMNS_KEY, JSON.stringify(list)); } catch {}
}

function loadColumns() {
  let stored = null;
  try { stored = JSON.parse(localStorage.getItem(COLUMNS_KEY) || 'null'); } catch {}
  resultState.columns = Array.isArray(stored) && stored.length ? stored : null;
  if (!resultState.columns) {
    const server = (state && state.all_columns) ? state.all_columns : [];
    resultState.columns = server.length ? compactColumns(server) : null;
  }
}

// The compact set is the default of the user's table: quality, latency,
// success, cleanliness and country, everything else is one click away.
function compactColumns(allColumns) {
  const compact = ['check', 'num', 'proxy', 'score', 'latency', 'success', 'cleanliness', 'country', 'actions'];
  return allColumns.filter(name => compact.includes(name));
}

function applyColumns(list) {
  const all = (state && state.all_columns && state.all_columns.length) ? state.all_columns : Object.keys(COLUMN_LABELS);
  const active = new Set((list && list.length) ? list : compactColumns(all));
  all.forEach(name => {
    const key = 'col-' + name;
    document.querySelectorAll(`#result-table [data-col="${key}"]`).forEach(node => {
      node.classList.toggle('col-off', !active.has(name));
    });
  });
  document.querySelectorAll('#columns-menu [data-column]').forEach(node => {
    node.checked = active.has(node.dataset.column);
  });
  rememberColumns(Array.from(active));
}

function renderColumnsMenu() {
  const menu = $('columns-menu');
  if (!menu) return;
  const all = (state && state.all_columns && state.all_columns.length) ? state.all_columns : Object.keys(COLUMN_LABELS);
  const active = resultState.columns || compactColumns(all);
  menu.innerHTML = all.map(name => `<label class="column-option">
    <input type="checkbox" data-column="${esc(name)}" ${active.includes(name) ? 'checked' : ''}>
    <span data-i18n="${esc(COLUMN_LABELS[name])}">${esc(t(COLUMN_LABELS[name]))}</span>
  </label>`).join('');
  menu.querySelectorAll('input[data-column]').forEach(box => {
    box.onchange = () => {
      const chosen = Array.from(menu.querySelectorAll('input[data-column]:checked')).map(node => node.dataset.column);
      applyColumns(chosen);
      toast(t('results.columnsSaved'));
    };
  });
}

function renderViewTabs(data) {
  const matched = document.querySelector('#results-filter-chips [data-filter="reference_matched"]');
  if (matched) {
    // Switching to a diagnostic view removes the fresh admission requirement.
    matched.dataset.i18n = matched.classList.contains('active') && resultState.view !== 'fresh'
      ? 'filter.reference_matched' : 'workspace.integrityNow.honest';
    matched.textContent = t(matched.dataset.i18n);
  }
  const counts = (data && data.counts) || {};
  document.querySelectorAll('#results-view-tabs [data-view]').forEach(button => {
    const view = button.dataset.view;
    const badge = button.querySelector('.view-count');
    if (badge) badge.textContent = fmt(counts[view] !== undefined ? counts[view] : 0);
    button.classList.toggle('active', view === resultState.view);
    button.setAttribute('aria-pressed', view === resultState.view ? 'true' : 'false');
  });
  const hint = $('results-view-hint');
  if (hint) {
    // Defect 3: an expired member and a set that simply matched nothing are
    // different reasons, and the page says which one it is instead of showing
    // an empty table with no explanation.
    const broken = Boolean(data && data.snapshot_state === 'broken');
    const detailId = data ? String(data.state_detail || '') : '';
    // Prefer the UI-language label for a known state_detail id; fall back to
    // the server-provided label (single language) for engine-new reasons.
    const reason = detailId && messages.en['results.detail.' + detailId]
      ? t('results.detail.' + detailId)
      : (data ? (data.state_detail_label || '') : '');
    const explained = !broken && reason && String(data.state_detail) !== 'ok';
    hint.textContent = broken ? t('results.snapshotBroken')
      : (explained ? t('results.snapshotReason', {reason}) : t('results.selectionScopeHint'));
    hint.classList.toggle('warn', broken || explained);
  }
}

// Why the last check of this address failed. A code without a text is shown as it is.
function failedReason(row) {
  const code = String(row.error || row.error_code || row.code || '');
  if (!/^[A-Za-z][A-Za-z0-9_]{1,63}$/.test(code) || code === 'OK') return t('view.failed');
  return failureText(code) || (/^HTTP_\d{3}$/.test(code) ? code.replace('_', ' ') : code);
}

function renderFreshnessBadge(row) {
  const fresh = String(row.freshness || 'fresh');
  const rule = {
    E_SCOPE_PROTOCOL:'recovery.protocol', E_SCOPE_HOSTING:'recovery.hosting', E_SCOPE_COUNTRY:'col.country',
    E_STATE_ANONYMITY:'col.anonymity', E_STATE_LATENCY:'col.latency',
    E_STATE_MIN_SUCCESS:'col.success'
  };
  const label = fresh === 'rejected'
    ? t('col.rejected') + ' · ' + t(rule[row.admission_reason] || 'recovery.other')
    : fresh === 'failed' ? failedReason(row) : t('view.' + fresh);
  return `<span class="freshness-badge freshness-${esc(fresh)}" title="${esc(t('code.title') + ': ' + (row.admission_reason || 'OK'))}">${esc(label)}</span>`;
}

function renderRowMarks(row) {
  const bits = [];
  if (row.favorite) bits.push(`<span class="row-mark mark-favorite" title="${esc(t('personal.favorite'))}">${typeof pwIcon === 'function' ? pwIcon('star', 13) : '★'}</span>`);
  const tags = Array.isArray(row.tags) ? row.tags : [];
  for (const tag of tags) {
    bits.push(`<button type="button" class="button text chip row-mark mark-tags" data-result-tag="${esc(tag)}"
      aria-label="${esc(t('personal.byTag', {tag}))}">${esc(tag)}</button>`);
  }
  if (row.note) bits.push(`<button type="button" class="button text chip row-mark mark-note" data-edit-marks
    aria-label="${esc(t('edit.open', {proxy:row.proxy}))}" title="${esc(String(row.note))}">${typeof pwIcon === 'function' ? pwIcon('edit', 13) : '✎'}</button>`);
  return bits.join('');
}

let markReviewRequest = 0;

async function reviewBulkMarks(body) {
  const panel = $('mark-batch');
  if (panel.open) return;
  const mode = $('mark-batch-mode'), status = $('mark-batch-status'), summary = $('mark-batch-counts');
  const confirm = $('mark-batch-confirmation'), allow = $('mark-batch-authorize');
  const apply = $('mark-batch-apply'), retry = $('mark-batch-retry'), refresh = $('mark-batch-refresh');
  const close = $('mark-batch-close'), cancel = $('mark-batch-cancel');
  const note = body.op === 'note', tag = ['tag','untag'].includes(body.op);
  const input = note ? $('bulk-note-input') : tag ? $('bulk-tag-input') : null;
  const original = input?.value;
  const scope = body.scope === 'all_matching' ? 'scope.allMatching' : 'scope.' + body.scope;
  const action = note && !body.note ? 'batchMarks.clear' : 'results.' + body.op;
  let plan = null, saving = false;
  const active = request => request === markReviewRequest && panel.open;
  const sameScope = () => resultState.digest === body.scope_digest && resultState.scope === body.scope &&
    (body.scope !== 'page' || offset === body.query.offset) &&
    (body.scope !== 'selected' || (selectedProxies.size === body.proxies.length &&
      body.proxies.every(proxy => selectedProxies.has(proxy))));

  function reset() {
    plan = null;
    allow.checked = false;
    apply.textContent = t('batchMarks.apply');
    apply.disabled = confirm.hidden = retry.hidden = refresh.hidden = true;
    summary.innerHTML = '';
    $('mark-batch-impact').textContent = '';
  }
  function failed(error) {
    reset();
    const stale = error.status === 409;
    const same = sameScope();
    retry.hidden = !same;
    refresh.hidden = !stale && error.status === 400;
    status.textContent = t(stale ? 'batchMarks.conflict' : error.status === 400 ? 'batchMarks.invalid' : 'batchMarks.failed');
  }

  async function preview() {
    if (saving || !panel.open) return;
    const request = ++markReviewRequest;
    reset();
    if (!sameScope()) { failed({status:409}); return; }
    status.textContent = t('activity.loading');
    const proposed = note ? {...body,note_mode:body.note ? mode.value : 'replace'} : body;
    try {
      const result = await api('/api/results/marks-preview',proposed);
      if (!active(request)) return;
      if (!sameScope()) { failed({status:409}); return; }
      const c = result.counts;
      if (!result.preview_token || !Number.isSafeInteger(c.changed) || c.changed < 0 ||
          c.changed + c.unchanged !== c.addresses || c.addresses > c.rows) throw new Error();
      const names = ['rows','addresses','changed','unchanged'];
      if (note) names.push('created_notes','overwritten_notes','cleared_notes','protected_notes');
      summary.innerHTML = names.filter(key => !key.endsWith('_notes') || c[key] > 0).map(key =>
        `<div class="maint-row"><span>${esc(t('batchMarks.' + key))}</span><strong>${fmt(c[key])}</strong></div>`).join('');
      status.textContent = t(c.changed ? 'batchMarks.ready' : 'batchMarks.noop');
      if (!c.changed) return;
      if (note && (c.overwritten_notes || c.cleared_notes)) {
        confirm.hidden = false;
        $('mark-batch-impact').textContent = t(c.cleared_notes ? 'batchMarks.confirmClear' : 'batchMarks.confirmReplace',
          {count:fmt(c.cleared_notes || c.overwritten_notes)});
      }
      plan = {...proposed,preview_token:result.preview_token};
      apply.textContent = t('batchMarks.applyCount',{count:fmt(c.changed)});
      apply.disabled = !confirm.hidden;
    } catch (error) {
      if (active(request)) failed(error);
    }
  }

  async function submit() {
    if (!plan || saving || !panel.open || apply.disabled || (!confirm.hidden && !allow.checked)) return;
    if (!sameScope()) { failed({status:409}); return; }
    const request = ++markReviewRequest;
    const confirmed = plan;
    plan = null;
    saving = close.disabled = cancel.disabled = apply.disabled = mode.disabled = allow.disabled = true;
    status.textContent = t('batchMarks.saving');
    try {
      const result = await api('/api/results/marks-apply',confirmed);
      if (result.history) pushHistory(result.history);
      if (input && input.value === original) input.value = '';
      if (active(request)) panel.close();
      toast(t('batchMarks.done',{count:fmt(result.counts.changed)}));
      loadResults();
    } catch (error) {
      if (active(request)) failed(error);
    } finally {
      saving = close.disabled = cancel.disabled = mode.disabled = allow.disabled = false;
    }
  }

  $('mark-batch-scope').textContent = t(action) + ' · ' + t(scope);
  $('mark-batch-content').hidden = !(tag || (note && body.note));
  $('mark-batch-caption').textContent = t(note ? 'batchMarks.newNote' : 'results.tagInput');
  $('mark-batch-value').textContent = body.note || body.tag || '';
  $('mark-batch-options').hidden = !note || !body.note;
  mode.value = 'empty';
  mode.onchange = retry.onclick = preview;
  allow.onchange = () => { apply.disabled = saving || !plan || (!confirm.hidden && !allow.checked); };
  apply.onclick = submit;
  close.onclick = cancel.onclick = () => { if (!saving) panel.close(); };
  refresh.onclick = () => { if (!saving) { panel.close(); return loadResults(); } };
  panel.oncancel = event => { if (saving) event.preventDefault(); };
  panel.onclose = () => {
    if (panel.open) return;
    ++markReviewRequest;
    reset();
    mode.onchange = allow.onchange = apply.onclick = retry.onclick = null;
    refresh.onclick = close.onclick = cancel.onclick = panel.oncancel = panel.onclose = null;
    $('mark-batch-value').textContent = status.textContent = '';
  };
  panel.showModal();
  panel.scrollTop = 0;
  cancel.focus();
  return preview();
}

async function recheckResults(scope, query, button) {
  const page = resultData;
  if (state.running || rowCheckRunning) { toast(t('common.busy'), true); return; }
  if (!page || resultState.loading || !page.scope_digest || page.scope_digest !== resultState.digest) {
    toast(t('toast.scopeChanged'), true);
    return;
  }
  const selected = scope === 'selected';
  const all = scope === 'all_matching';
  const count = selected ? selectedProxies.size : all ? page.total : page.rows.length;
  const label = t('results.bulkRecheck');
  const limits = '≤ ' + fmt(resultPageSize) + ' ' + t('pool.unit.endpoint') + ' · ≤ 45 ' + t('unit.sec');
  if (count > resultPageSize) { toast(label + ' · ' + limits, true); return; }
  const rows = selected ? Array.from(selectedProxies, selectedMeasurement) : page.rows;
  if (!count || count !== rows.length || (selected && resultState.selectionScope !== page.scope_digest)
      || rows.some(row => !row?.detail_token || !row.proxy || row.proxy.includes('@'))
      || new Set(rows.map(row => row.proxy)).size !== count) {
    toast(t('picked.changed'), true);
    return;
  }
  const where = t(all ? 'scope.allMatching' : 'scope.' + scope);
  if (!confirm(label + ' · ' + where + ' · ' + fmt(count) + '\n' + limits)) return;
  const body = {op:'recheck', scope, query, scope_digest:page.scope_digest,
    proxies:rows.map(row => row.proxy), detail_tokens:rows.map(row => row.detail_token)};
  rowCheckRunning = true;
  if (button) button.disabled = true;
  try {
    // The scan's 45-second deadline leaves time to settle the job and reply.
    const result = await api('/api/results/bulk', body, {timeoutMs:90000});
    const completed = fmt(result.checked) + ' / ' + fmt(result.count);
    const suffix = result.stored ? '' : ' · ' + t('cat.partial');
    toast(t('results.bulkDone', {op:label, count:completed}) + suffix, !result.stored);
    if (result.history) pushHistory(result.history);
    loadResults();
  } catch (error) {
    toast(error.message || t('toast.scopeChanged'), true);
  } finally {
    rowCheckRunning = false;
    if (button) button.disabled = false;
  }
}

async function bulkAction(op, extra={}) {
  if (resultState.loading || !resultState.digest) return;
  const query = resultQuery();
  const scope = extra.scope || resultState.scope;
  if (op === 'recheck' && !extra.proxies) return recheckResults(scope, query, extra.button);
  const body = {op, scope, query};
  // The server's bulk export reads these at the top level (export flags).
  if (op === 'export' || op === 'recheck') {
    body.q = query.q || '';
    body.quick = query.quick || '';
    body.hosting = query.hosting || '';
  }
  if (Array.isArray(extra.proxies) && extra.proxies.length) body.proxies = extra.proxies;
  else if (scope === 'selected') body.proxies = Array.from(selectedProxies);
  // The digest makes a stale selection or a changed filter visible instead of
  // silently moving the action to another scope.
  if (resultState.digest) body.scope_digest = resultState.digest;
  if (op === 'tag' || op === 'untag') body.tag = (extra.tag !== undefined ? extra.tag : ($('bulk-tag-input') || {}).value || '').trim();
  if (op === 'note') body.note = (extra.note !== undefined ? extra.note : ($('bulk-note-input') || {}).value || '').trim();
  if (op === 'export' || op === 'recheck') {
    body.settings = await currentSettingsPayload();
    if (!body.settings) {
      // Sending settings: undefined would only produce a server-side validation
      // error far from the cause; fail here with a clear message instead.
      toast(t('error.app'), true);
      return;
    }
  }
  if (scope === 'selected' && !body.proxies?.length) {
    toast(t('results.scope') + ': ' + t('scope.selected'), true);
    return;
  }
  if (['tag','untag','note','favorite','unfavorite'].includes(op)) {
    if ((op === 'tag' || op === 'untag') && !body.tag) {
      $('bulk-tag-input')?.focus();
      toast(t('results.tagInput'),true);
      return;
    }
    return reviewBulkMarks(body);
  }
  const busyBtn = extra.button || null;
  if (busyBtn) busyBtn.disabled = true;
  try {
    const res = await api('/api/results/bulk', body);
    if (op === 'copy') {
      await navigator.clipboard.writeText(res.text || '');
      toast(t('toast.copied', {count: fmt(res.count || 0)}));
    } else {
      toast(t('results.bulkDone', {op: op, count: fmt(res.count || 0)}));
    }
    if (res.history) pushHistory(res.history);
    if (op === 'copy') return true;
    loadResults();
  } catch (error) {
    toast(error.message || t('toast.scopeChanged'), true);
  } finally {
    if (busyBtn) busyBtn.disabled = false;
  }
}

// ---------------------------------------------------------------------------
// "For another program" export menu (keeps existing download buttons intact;
// Command execution after export is deliberately excluded per #17).
// ---------------------------------------------------------------------------
const programExportState = {formats: [], meta: null, selected: '', generation: '', request: 0};

function programExportAvailable() {
  const exp = state && state.export;
  if (!exp || !exp.published || exp.state === 'error') return false;
  const emptyAtPublish = exp.empty_export === true && Number(exp.exported) === 0;
  return !exp.stale || emptyAtPublish;
}

function renderProgramExportNote() {
  const note = $('program-export-note');
  if (!note) return;
  const meta = programExportState.meta;
  if (!programExportState.selected || !meta) {
    note.textContent = '';
    note.hidden = true;
    note.classList.remove('warn');
    return;
  }
  const reasons = meta.skipped_reasons || {};
  const byProto = meta.skipped_by_protocol || {};
  const protoText = Object.entries(byProto).sort().map(([name, count]) => `${name} × ${fmt(count)}`).join(', ');
  const parts = [t('programExport.counts', {included: fmt(meta.included || 0), total: fmt(meta.total || 0), skipped: fmt(meta.skipped || 0)})];
  if (Number(meta.skipped) > 0) {
    const details = [];
    if (reasons.unsupported_protocol) {
      details.push(t('programExport.skipProtocol', {count: fmt(reasons.unsupported_protocol)}) + (protoText ? ` (${protoText})` : ''));
    }
    if (reasons.invalid_address) details.push(t('programExport.skipInvalid', {count: fmt(reasons.invalid_address)}));
    if (reasons.duplicate) details.push(t('programExport.skipDuplicate', {count: fmt(reasons.duplicate)}));
    if (reasons.limit) details.push(t('programExport.skipLimit', {count: fmt(reasons.limit)}));
    if (details.length) parts.push(details.join('; ') + '.');
  }
  if (meta.fail_closed) parts.push(t('programExport.failClosed'));
  if (meta.verification === 'form_only') parts.push(t('programExport.formOnly'));
  note.textContent = parts.join(' ');
  note.hidden = false;
  note.classList.toggle('warn', Boolean(meta.fail_closed));
}

function syncProgramExportControls() {
  const select = $('program-export-select');
  const button = $('program-export-download');
  const label = $('program-export-label');
  if (!select || !button) return;
  if (label) label.textContent = t('programExport.label');
  button.textContent = t('programExport.download');
  const placeholder = select.querySelector('option[value=""]');
  if (placeholder) placeholder.textContent = t('programExport.choose');
  const ready = programExportAvailable();
  const busy = Boolean(state && state.running && state.progress?.phase === 'exporting');
  select.disabled = !ready || busy;
  button.disabled = !ready || busy || !select.value || Boolean(button.dataset.downloadBusy);
  renderProgramExportNote();
}

async function refreshProgramExportPreview() {
  const select = $('program-export-select');
  const note = $('program-export-note');
  if (!select) return;
  const key = select.value;
  const generation = state?.export?.generation || '';
  programExportState.selected = key;
  programExportState.generation = generation;
  programExportState.meta = null;
  const seq = ++programExportState.request;
  syncProgramExportControls();
  if (!key || !programExportAvailable()) return;
  try {
    const data = await api('/api/export-program?format=' + encodeURIComponent(key));
    if (seq !== programExportState.request || select.value !== key) return;
    programExportState.generation = state?.export?.generation || generation;
    programExportState.meta = data;
    renderProgramExportNote();
  } catch (error) {
    if (seq !== programExportState.request) return;
    if (note) {
      note.textContent = error.message || t('error.fileNotReady');
      note.hidden = false;
      note.classList.add('warn');
    }
  }
}

async function downloadProgramExport() {
  const select = $('program-export-select');
  const button = $('program-export-download');
  if (!select || !button || !select.value || !programExportAvailable()) return;
  const key = select.value;
  const filename = programExportState.formats.find(item => item.key === key)?.filename || `${key}.txt`;
  button.dataset.downloadBusy = '1';
  button.disabled = true;
  try {
    const response = await guiFetch('/api/download/program/' + encodeURIComponent(key));
    if (!response.ok) {
      let detail = '';
      try { const err = await response.json(); if (err && err.error) detail = serverText(err.error, {api:true, code:err.code}); } catch {}
      throw new Error(detail || t('error.fileNotReady'));
    }
    await saveAsFallback(await response.blob(), filename);
  } catch (error) {
    toast(error.message || t('error.fileNotReady'), true);
  } finally {
    delete button.dataset.downloadBusy;
    syncProgramExportControls();
  }
}

async function loadProgramExportCatalog() {
  const select = $('program-export-select');
  if (!select || programExportState.formats.length) return;
  try {
    const data = await api('/api/export-program');
    const items = Array.isArray(data?.formats) ? data.formats : [];
    programExportState.formats = items;
    const current = select.value;
    select.innerHTML = `<option value="">${esc(t('programExport.choose'))}</option>` +
      items.map(item => `<option value="${esc(item.key)}">${esc(item.title)}</option>`).join('');
    if (current && items.some(item => item.key === current)) select.value = current;
  } catch {}
  syncProgramExportControls();
}

function setupProgramExportMenu() {
  const host = document.querySelector('.results-tb-downloads');
  if (!host || $('program-export-select')) return;
  const wrap = document.createElement('span');
  wrap.id = 'program-export-wrap';
  wrap.className = 'tb-mini-field';
  wrap.innerHTML = `<span id="program-export-label">${esc(t('programExport.label'))}</span>` +
    `<select class="compact-select" id="program-export-select" aria-describedby="program-export-note">` +
    `<option value="">${esc(t('programExport.choose'))}</option></select>` +
    `<button type="button" class="button light chip" id="program-export-download" disabled>${esc(t('programExport.download'))}</button>`;
  host.appendChild(wrap);
  const note = document.createElement('p');
  note.id = 'program-export-note';
  note.className = 'hint';
  note.dir = 'auto';
  note.setAttribute('role', 'status');
  note.hidden = true;
  host.parentElement?.appendChild(note);
  $('program-export-select').onchange = refreshProgramExportPreview;
  $('program-export-download').onclick = downloadProgramExport;
  document.addEventListener('pwb:state', () => {
    syncProgramExportControls();
    if (!programExportState.formats.length) loadProgramExportCatalog();
    if (programExportState.selected && programExportAvailable() &&
        (state?.export?.generation || '') !== programExportState.generation) {
      refreshProgramExportPreview();
    }
  });
  document.addEventListener('pwb:language', syncProgramExportControls);
  loadProgramExportCatalog();
}

if (typeof document !== 'undefined') setupProgramExportMenu();
