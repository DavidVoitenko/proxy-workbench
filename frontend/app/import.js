// ---------------------------------------------------------------------------
// Import with a preview
//
// The own-list box writes membership straight through the collections route,
// so a file never reached `importer.preview`/`importer.commit`: there was no
// preview, no refused line number, no column mapping, no merge/replace choice
// and no report.  This is the file path.  The preview is a POST that writes
// nothing; "Apply" posts the batch id the preview returned, so the numbers on
// screen and the numbers that land are the same computation, and a second
// click on Apply replays instead of duplicating.
// ---------------------------------------------------------------------------

let importState = {plan:null, source:null, mapping:null, busy:false, revision:0, committing:false,
  corrections:new Map(), editLine:null, issueSeq:0, issuePage:null, expired:false};

function emptyReplacement(plan) {
  return plan?.mode === 'replace' && !plan.counts.added && !plan.counts.unchanged;
}

function updateImportButtons() {
  const preview = $('import-preview');
  const apply = $('import-commit');
  const {plan, busy, committing, editLine, expired} = importState;
  const counts = plan?.counts || {};
  if (preview) preview.disabled = busy || !!editLine;
  if (apply) {
    apply.disabled = busy || !!editLine || expired || !plan || plan.needs_mapping ||
      (!counts.added && !counts.removed) || emptyReplacement(plan);
    apply.dataset.partial = counts.rejected ? '1' : '';
  }
  for (const id of ['import-source-file','import-text','import-collection','import-mode','import-format']) {
    if ($(id)) $(id).disabled = committing;
  }
  if ($('import-mapping-grid')) $('import-mapping-grid').inert = committing;
  for (const id of ['import-undo-fix','import-reset-fixes']) {
    if ($(id)) $(id).disabled = busy || !!editLine;
  }
  if ($('import-issues')) $('import-issues').inert = busy;
}

function setImportBusy(busy) {
  importState.busy = busy;
  updateImportButtons();
}

function invalidateImportPreview() {
  importState.revision += 1;
  importState.plan = null;
  importState.busy = false;
  importState.corrections = new Map();
  clearImportIssues();
  if ($('import-preview-body')) $('import-preview-body').innerHTML = '';
  if ($('imp-count')) $('imp-count').textContent = '0';
  updateImportButtons();
}

const pageControlIds = ['first', 'prev', 'next', 'last'];
const duplicateCodes = new Set(['E_IMPORT_DUPLICATE_IN_SOURCE', 'E_IMPORT_ALREADY_MEMBER']);

function clearImportIssues() {
  ++importState.issueSeq;
  importState.issuePage = null;
  importState.editLine = null;
  importState.expired = false;
  if ($('import-issues')) $('import-issues').hidden = true;
  if ($('issue-table')) $('issue-table').innerHTML = '';
  if ($('fix-address')) $('fix-address').value = '';
}

function showImportIssues(plan, page, reason) {
  const panel = $('import-issues');
  if (!panel) return;
  const counts = plan.counts || {};
  const corrected = plan.corrected_count || 0;
  panel.hidden = !corrected && !counts.rejected && !counts.duplicates;
  $('import-fixes').hidden = !corrected;
  $('import-corrected').textContent = t('fix.corrected', {count:fmt(corrected)});
  $('import-fix-editor').hidden = true;
  $('import-issue-list').hidden = !counts.rejected && !counts.duplicates;
  if ($('import-issue-list').hidden) return;
  const state = $('import-issue-state');
  state.value = counts.rejected ? 'rejected' : 'duplicate';
  state.querySelector('[value="rejected"]').disabled = !counts.rejected;
  state.querySelector('[value="duplicate"]').disabled = !counts.duplicates;
  $('import-location-hint').textContent = t(plan.format === 'json' ? 'fix.json' : 'fix.lines');
  fillIssueReasons();
  if (page && state.value === page.state && (!reason || plan.reasons?.[reason])) {
    $('import-issue-reason').value = reason || '';
    loadImportIssues(page.offset);
  } else loadImportIssues();
}

function fillIssueReasons() {
  const duplicates = $('import-issue-state').value === 'duplicate';
  const reasons = Object.entries(importState.plan.reasons || {}).filter(([code,count]) =>
    count > 0 && duplicateCodes.has(code) === duplicates);
  setIssueReasons($('import-issue-reason'), reasons);
}

function setIssueReasons(target, reasons, selected = '') {
  target.innerHTML = `<option value="">${esc(t('fix.any'))}</option>` + reasons.map(([code,count]) =>
    `<option value="${esc(code)}">${esc(importReasonText(code))} · ${fmt(count)}</option>`).join('');
  target.value = selected;
}

function displayPageRange(prefix, label, page, empty = 'fix.none') {
  label.textContent = !page ? '…' : !page.rows.length ? t(empty)
    : t('fix.range', {start:fmt(page.offset + 1), end:fmt(page.offset + page.rows.length), count:fmt(page.matched)});
  for (const id of pageControlIds) {
    $(prefix + id).disabled = !page || (['first','prev'].includes(id)
      ? !page.offset : page.offset + page.limit >= page.matched);
  }
}

function bindPageControls(prefix, current, load) {
  for (const id of pageControlIds) {
    const button = $(prefix + id);
    button.onclick = () => {
      const data = current();
      if (!data || button.disabled) return;
      const last = Math.floor(Math.max(0, data.matched - 1) / data.limit) * data.limit;
      return load({first:0, prev:data.offset - data.limit, next:data.offset + data.limit, last}[id]);
    };
  }
}

async function loadImportIssues(offset = 0) {
  const plan = importState.plan;
  if (!plan || importState.expired) return;
  const seq = ++importState.issueSeq;
  const table = $('issue-table');
  const label = $('issue-page');
  const state = $('import-issue-state').value;
  const reason = $('import-issue-reason').value;
  importState.issuePage = null;
  displayPageRange('issue-', label, null);
  table.innerHTML = '';
  try {
    const data = await api('/api/import/issues', {batch_id:plan.batch_id, preview_token:plan.preview_token,
      state, reason, offset, limit:25});
    if (seq !== importState.issueSeq || plan !== importState.plan) return;
    if (data.batch_id !== plan.batch_id || data.state !== state) throw new Error();
    importState.issuePage = data;
    const rows = data.rows;
    displayPageRange('issue-', label, data);
    const lines = rows.map(row => {
      const action = state === 'rejected' ? `<button type="button" class="button light chip"
        data-fix-line="${row.line}">${esc(t('fix.edit', {line:row.line}))}</button>`
        : row.duplicate_of ? esc(t('fix.first', {line:row.duplicate_of})) : '—';
      return `<tr><td>${fmt(row.line)}</td><td>${esc(importReasonText(row.reason))}</td><td>${action}</td></tr>`;
    }).join('');
    table.innerHTML = rows.length ? `<table class="imp-table"><thead><tr>
      <th>${esc(t('imp.rows'))}</th><th>${esc(t('imp.reason'))}</th>
      <th>${esc(t(state === 'rejected' ? 'fix.correction' : 'fix.original'))}</th>
      </tr></thead><tbody>${lines}</tbody></table>` : '';
    table.scrollTop = 0;
    table.querySelectorAll('[data-fix-line]').forEach(button => {
      button.onclick = () => {
        if (seq !== importState.issueSeq || importState.busy) return;
        importState.editLine = Number(button.dataset.fixLine);
        $('import-issue-list').hidden = true;
        $('import-fix-editor').hidden = false;
        $('fix-prompt').textContent = t('fix.prompt', {line:importState.editLine});
        $('fix-status').textContent = '';
        $('fix-address').value = '';
        updateImportButtons();
        $('fix-address').focus();
      };
    });
  } catch (error) {
    if (seq !== importState.issueSeq || plan !== importState.plan) return;
    importState.expired = previewOver(error);
    label.textContent = importState.expired ? t('fix.expired') : error.code === 'busy' ? error.message : t('fix.failed');
    updateImportButtons();
  }
}

/** A busy data folder is a conflict too, but the preview is still good: the same press works a moment later. */
const previewOver = error => error.status === 409 && error.code !== 'busy';

function setupIssueBrowser() {
  if (!$('import-issues')) return;
  $('import-issue-state').onchange = () => { fillIssueReasons(); return loadImportIssues(); };
  $('import-issue-reason').onchange = () => loadImportIssues();
  bindPageControls('issue-', () => importState.issuePage, loadImportIssues);
  $('fix-cancel').onclick = () => {
    if (importState.busy) return;
    const line = importState.editLine;
    importState.editLine = null;
    $('import-issue-list').hidden = false;
    $('import-fix-editor').hidden = true;
    $('fix-address').value = '';
    updateImportButtons();
    $('issue-table').querySelector(`[data-fix-line="${line}"]`)?.focus();
  };
  $('fix-recheck').onclick = () => {
    if (!importState.editLine || importState.busy) return;
    const replacement = $('fix-address').value.trim();
    if (!replacement) { $('fix-status').textContent = t('fix.required'); return; }
    const next = new Map(importState.corrections);
    next.set(importState.editLine, replacement);
    return previewChanges(next);
  };
  $('fix-address').onkeydown = event => {
    if (event.isComposing || !['Enter','Escape'].includes(event.key)) return;
    event.preventDefault();
    $(event.key === 'Enter' ? 'fix-recheck' : 'fix-cancel').click();
  };
  $('import-undo-fix').onclick = () => {
    if (importState.busy || !importState.corrections.size) return;
    const previous = new Map(importState.corrections);
    previous.delete([...previous.keys()].at(-1));
    return previewChanges(previous);
  };
  $('import-reset-fixes').onclick = () => previewChanges(new Map());
}

function importNote(text) {
  const node = $('import-note');
  if (node) node.textContent = text || '';
}

function fillSelect(select, values, {value, label, empty}) {
  if (!select) return;
  const previous = value === undefined ? select.value : value;
  const options = [];
  if (empty) options.push(new Option(empty, ''));
  (values || []).forEach(item => {
    const itemValue = typeof item === 'string' ? item : item.id;
    const itemLabel = typeof item === 'string' ? item : (label ? label(item) : item.name || item.id);
    options.push(new Option(itemLabel, itemValue));
  });
  select.innerHTML = '';
  options.forEach(option => select.add(option));
  if (previous && options.some(option => option.value === previous)) select.value = previous;
}

function currentImportSource() {
  if (importState.source) return importState.source;
  const text = $('import-text')?.value || '';
  if (!text.trim()) return null;
  return {text, name: 'pasted list', channel: 'clipboard'};
}

function renderImportMapping(suggestion, problem) {
  const box = $('import-mapping');
  const grid = $('import-mapping-grid');
  if (!box || !grid) return;
  // `Preview.to_dict` sends `mapping_problem` as {missing, ambiguous}; the
  // picker only needs the proposal and the names it has to warn about.
  const suggestionMap = (suggestion && suggestion.mapping) || {};
  const missing = (problem && problem.missing) || [];
  const ambiguous = (problem && problem.ambiguous) || [];
  if (!suggestion) { box.hidden = true; return; }
  const columns = Array.isArray(suggestion.columns) ? suggestion.columns
    : Object.values(suggestionMap).filter(value => value !== null && value !== undefined);
  if (!columns.length) { box.hidden = true; return; }
  const roles = ['host', 'port', 'scheme', 'country'];
  grid.innerHTML = roles.map(role => {
    const chosen = suggestionMap[role];
    const warn = missing.includes(role) || ambiguous.includes(role);
    const chosenIndex = chosen === null || chosen === undefined ? -1
      : typeof chosen === 'number' ? chosen
      : columns.findIndex(name => String(name) === String(chosen));
    const options = [`<option value="">${esc(t('imp.mappingNone'))}</option>`]
      .concat(columns.map((name, index) => {
        const repeated = columns.filter(other => String(other) === String(name)).length > 1;
        const label = repeated || !name ? `${name || '—'} (#${index + 1})` : name;
        return `<option value="${index}"${chosenIndex === index ? ' selected' : ''}>${esc(label)}</option>`;
      }))
      .join('');
    return `<label${warn ? ' class="field-warn"' : ''}>
        <span>${esc(t('imp.mapping' + role.charAt(0).toUpperCase() + role.slice(1)))}</span>
        <select data-mapping-role="${esc(role)}">${options}</select>
      </label>`;
  }).join('');
  box.hidden = false;
}

function renderImportPreview(plan) {
  const body = $('import-preview-body');
  const counts = plan.counts || {};
  if (body) {
    const summary = t(plan.mode === 'replace' ? 'imp.summaryReplace' : 'imp.summary', {
      valid: fmt(counts.valid || 0), duplicates: fmt(counts.duplicates || 0),
      rejected: fmt(counts.rejected || 0), removed: fmt(counts.removed || 0)
    });
    const groups = [
      ['imp.added', counts.added || 0],
      ['imp.unchanged', counts.unchanged || 0],
      ['imp.removed', counts.removed || 0],
      ['imp.rejectedLines', counts.rejected || 0]
    ];
    const head = `<div class="imp-summary">
        <p class="imp-summary-line">${esc(summary)}</p>
        <p class="hint">${esc(t('imp.nothingWritten'))}</p>
        <div class="imp-counters">${groups.map(([key, value]) =>
          `<span class="imp-counter"><b>${esc(fmt(value))}</b><span>${esc(t(key))}</span></span>`).join('')}</div>
        <p class="hint">${esc(t('imp.batch'))}: <code>${esc(plan.batch_id)}</code> ·
          ${esc(t('imp.digest'))}: <code>${esc(String(plan.source?.digest || plan.source_digest || '').slice(0, 16))}</code> ·
          ${esc(plan.format || 'txt')}</p>
      </div>`;
    body.innerHTML = head;
  }

  const hasChanges = counts.added || counts.removed;
  updateImportButtons();
  importNote(emptyReplacement(plan) ? t('fix.emptyReplace') : counts.rejected
    ? t('imp.partial', {count:fmt(counts.rejected)}) : hasChanges ? '' : t('imp.noChanges'));
}

function importReasonText(reason) {
  const map = {
    E_IMPORT_DUPLICATE_IN_SOURCE: 'imp.duplicateInSource',
    E_IMPORT_ALREADY_MEMBER: 'imp.alreadyMember',
    E_IMPORT_FORMAT: 'imp.formatError',
    E_IMPORT_CREDENTIALS: 'imp.credentials',
    E_IMPORT_HOSTNAME: 'imp.hostname',
    E_IMPORT_PRIVATE: 'imp.private',
    E_IMPORT_MISSING_FIELD: 'imp.missingField'
  };
  const key = map[reason];
  return key ? t(key) : (reason || '');
}

function mappingFromForm() {
  const grid = $('import-mapping-grid');
  if (!grid || grid.closest('#import-mapping').hidden) return null;
  const mapping = {};
  grid.querySelectorAll('[data-mapping-role]').forEach(node => {
    mapping[node.dataset.mappingRole] = node.value === '' ? null : Number(node.value);
  });
  return (mapping.host !== null && mapping.port !== null) ? mapping : null;
}

async function runImportPreview() {
  if (importState.editLine || importState.busy) return;
  return previewChanges(importState.corrections);
}

async function previewChanges(corrections) {
  if (importState.busy) return;
  const source = currentImportSource();
  if (!source) { invalidateImportPreview(); importNote(t('imp.needFile')); return; }
  const revision = ++importState.revision;
  const mapping = mappingFromForm() || importState.mapping;
  const editing = importState.editLine;
  const previous = importState.plan;
  const page = editing ? importState.issuePage : null;
  const reason = editing ? $('import-issue-reason').value : '';
  setImportBusy(true);
  try {
    const plan = await api('/api/import/preview', {
      collection: $('import-collection')?.value || '',
      format: $('import-format')?.value || null,
      mode: $('import-mode')?.value || 'merge',
      mapping, text:source.text, name:source.name, channel:source.channel, compact:true,
      previous_token:previous?.preview_token,
      corrections:Array.from(corrections, ([line,replacement]) => ({line,replacement}))
    });
    if (revision !== importState.revision) return;
    clearImportIssues();
    importState.plan = plan;
    importState.source = source;
    importState.mapping = mapping;
    importState.corrections = corrections;
    renderImportMapping(plan.mapping_suggestion, plan.mapping_problem);
    renderImportPreview(plan);
    showImportIssues(plan, page, reason);
    if (previous && plan.corrected_count) {
      $('import-corrected').textContent += ' · ' + t('fix.delta', {
        before:fmt(previous.counts.rejected), after:fmt(plan.counts.rejected)
      });
    }
    if ($('imp-count')) $('imp-count').textContent = fmt(plan.counts.total);
    if (plan.needs_mapping) importNote(t('imp.needMapping'));
    if (editing) $('import-corrected')?.scrollIntoView?.({block:'nearest'});
  } catch (error) {
    if (revision !== importState.revision) return;
    if (editing) {
      // A refused correction never replaces the last valid preview.
      $('fix-status').textContent = error.message || t('fix.failed');
    } else {
      importState.plan = null;
      clearImportIssues();
      if ($('import-preview-body')) $('import-preview-body').innerHTML = '';
      if ($('imp-count')) $('imp-count').textContent = '0';
      importNote(error.message || t('fix.failed'));
    }
  } finally {
    if (revision === importState.revision) setImportBusy(false);
  }
}

async function runImportCommit() {
  const plan = importState.plan;
  if (!plan || importState.busy || importState.expired || importState.editLine || $('import-commit')?.disabled) return;
  const target = $('import-collection')?.value;
  if (target && plan.collection_id !== target) {
    invalidateImportPreview();
    importNote(t('fix.expired'));
    return;
  }
  const counts = plan.counts;
  const warnings = [];
  if (counts.rejected) warnings.push(t('imp.partial', {count:fmt(counts.rejected)}));
  if (plan.mode === 'replace' && counts.removed) {
    const list = $('import-collection')?.selectedOptions?.[0]?.textContent || plan.collection_id;
    warnings.push(t('fix.removal', {count:fmt(counts.removed), list}));
  }
  if (warnings.length && !confirm(warnings.join('\n\n'))) return;
  importState.committing = true;
  setImportBusy(true);
  try {
    const report = await api('/api/import/commit', {
      compact:true, batch_id:plan.batch_id, preview_token:plan.preview_token,
      allow_partial:counts.rejected > 0, confirm_removed:counts.removed, include_members:false
    });
    const data = report.counts || {};
    const summary = t('imp.applied', {added:fmt(data.added || 0), removed:fmt(data.removed || 0),
      rejected:fmt(data.rejected || 0)});
    const reportBox = $('import-report');
    if (reportBox) {
      const shown = report.rejected_lines || [];
      reportBox.innerHTML = `<div class="imp-summary">
        <p class="imp-summary-line">${esc(summary)}</p>
        <p class="hint">${esc(report.replayed ? t('imp.replayed') : t('imp.batch') + ' · ' + report.batch_id)}</p>
        ${shown.length ? `<p class="hint">${esc(t('fix.skipped', {shown:fmt(shown.length), total:fmt(data.rejected)}))} · ${esc(shown.join(', '))}</p>` : ''}
        <div><button type="button" class="button light chip" data-import-batch="${esc(report.batch_id)}">${esc(t('imports.open'))}</button></div>
      </div>`;
    }
    toast(summary);
    importState.plan = null;
    clearImportIssues();
    if ($('import-preview-body')) $('import-preview-body').innerHTML = '';
    importNote('');
    await loadCollections();
  } catch (error) {
    if (previewOver(error)) importState.expired = true;
    importNote(importState.expired ? t('fix.expired') : error.message);
  } finally {
    importState.committing = false;
    setImportBusy(false);
  }
}

// Recovery only creates a separate collection. No addresses from the report
// or changes to the current import draft are needed in the browser.
function setupListRecovery(historyPanel, currentReport) {
  const panel = $('restore-list'), launch = $('imports-recover');
  if (!panel || !launch) return;
  const name = $('restore-list-name'), scope = $('restore-list-scope');
  const status = $('restore-list-status'), counts = $('restore-list-counts');
  const check = $('restore-list-preview'), create = $('restore-list-create');
  const close = $('restore-list-close'), view = $('restore-list-view');
  let session = null, plan = null, writing = false, seq = 0;

  function reset() {
    ++seq;
    plan = null;
    create.hidden = create.disabled = true;
    check.hidden = false;
    check.disabled = !name.value.trim();
    counts.innerHTML = '';
    status.textContent = t(check.disabled ? 'col.newName' : 'restoreList.review');
  }

  function showError(error, saving) {
    reset();
    const key = error.code === 'name_conflict' ? 'nameConflict'
      : error.status === 409 ? 'changed' : saving ? 'uncertain' : 'failed';
    status.textContent = t('restoreList.' + key);
  }

  async function preview() {
    if (!session || writing || session.created) return;
    reset();
    if (check.disabled) return;
    const request = seq;
    const input = {batch:session.batch, name:name.value.trim(), scope:scope.value};
    check.disabled = true;
    status.textContent = t('activity.loading');
    try {
      const result = await api('/api/import/history/recovery-preview', input);
      if (request !== seq || !panel.open) return;
      const n = result.counts;
      const keys = ['removed', 'returned', 'unavailable', 'missing', 'selected'];
      if (result.batch !== input.batch || result.name !== input.name || result.scope !== input.scope
          || keys.some(k => !Number.isSafeInteger(n[k]) || n[k] < 0)
          || n.removed !== n.returned + n.unavailable + n.missing
          || n.selected !== n.missing + (input.scope === 'all' ? n.returned : 0)
          || (n.selected && !result.preview_token)) throw new Error();
      counts.innerHTML = keys.map(k => `<div class="maint-row"><span>${esc(t('restoreList.' + k))}</span>
        <strong>${fmt(n[k])}</strong></div>`).join('');
      check.disabled = false;
      if (!n.selected) {
        status.textContent = t(n.returned ? 'restoreList.already' : 'restoreList.unavailableAll');
        return;
      }
      plan = {...input, preview_token:result.preview_token, confirm_count:n.selected};
      status.textContent = t('restoreList.ready', {name:input.name, count:fmt(n.selected)});
      create.textContent = t('restoreList.create');
      create.hidden = create.disabled = false;
    } catch (error) {
      if (request === seq && panel.open) showError(error, false);
    }
  }

  launch.onclick = () => {
    const data = currentReport();
    if (panel.open || writing || data?.batch?.state !== 'committed' ||
        data.mode !== 'replace' || !data.counts.removed) return;
    const row = data.batch;
    session = {batch:row.id};
    $('restore-list-fields').hidden = false;
    $('restore-list-source').textContent = [row.collection_name || row.collection_id, row.id].join(' · ');
    name.value = t('restoreList.defaultName', {id:row.id});
    scope.value = 'missing';
    view.hidden = true;
    panel.showModal();
    panel.scrollTop = 0;
    name.focus();
    return preview();
  };
  name.oninput = () => { if (!writing) reset(); };
  name.onkeydown = event => {
    if (event.key === 'Enter' && !event.isComposing && !check.disabled) {
      event.preventDefault();
      return preview();
    }
  };
  scope.onchange = check.onclick = preview;
  create.onclick = async () => {
    if (!panel.open || !plan || writing) return;
    if (plan.name !== name.value.trim() || plan.scope !== scope.value) { reset(); return; }
    const current = session, body = plan;
    plan = null;
    writing = close.disabled = create.disabled = check.disabled = scope.disabled = name.disabled = true;
    status.textContent = t('restoreList.saving');
    try {
      const result = await api('/api/import/history/recover', body);
      if (result.kind !== 'private' || !result.collection || result.name !== body.name ||
          result.members !== body.confirm_count) throw new Error();
      // Refresh all selectors even if the user left Sources while the write completed.
      await loadCollections();
      if (current !== session || !panel.open) return;
      current.created = result.collection;
      status.textContent = t('restoreList.done', {name:result.name, count:fmt(result.members)});
      $('restore-list-fields').hidden = check.hidden = create.hidden = true;
      view.hidden = false;
      view.focus();
    } catch (error) {
      if (current === session && panel.open) showError(error, true);
    } finally {
      writing = close.disabled = scope.disabled = name.disabled = false;
      create.disabled = true;
    }
  };
  view.onclick = async () => {
    const id = session?.created;
    if (!id || writing) return;
    panel.close();
    historyPanel.close();
    await loadCollections(id);
    const box = $('collection-members-box');
    if (box?.open && collectionsState.detailId === id) {
      $('collection-browse').focus({preventScroll:true});
      box.scrollIntoView({block:'start'});
    }
  };
  close.onclick = () => { if (!writing) panel.close(); };
  panel.addEventListener('cancel', event => { if (writing) event.preventDefault(); });
  panel.addEventListener('close', () => {
    if (panel.open) return;
    ++seq;
    plan = session = null;
    name.value = counts.innerHTML = status.textContent = $('restore-list-source').textContent = '';
  });
}

// The saved report is read-only. Browsing it never replaces the live import preview.
function setupImportHistory() {
  const panel = $('import-history');
  if (!panel) return;
  const search = $('imports-search'), state = $('imports-state'), collection = $('imports-list');
  const summary = $('imports-summary'), reason = $('imports-reason'), download = $('imports-download');
  const entries = $('imports-entries'), range = $('imports-range'), error = $('imports-error');
  let seq = 0, timer, batch = '', page = null, listOffset = 0;
  const active = request => request === seq && panel.open;
  setupListRecovery(panel, () => page);
  const batchTitle = row => [row.collection_name || row.collection_id, t('imports.' + row.state),
    row.created_at == null ? '—' : new Date(row.created_at * 1000).toLocaleString(lang)].join(' · ');
  const batchInfo = row => [row.id, t('imp.historyRevision') + ' ' + (row.revision ?? '—')].join(' · ');

  function renderReport(data, filter) {
    const {counts, available, mode, format} = data;
    const applied = data.batch.state === 'committed';
    $('imports-recover').hidden = !(applied && mode === 'replace' && counts.removed > 0);
    const result = applied ? t('imp.applied', {added:fmt(counts.added), removed:fmt(counts.removed),
      rejected:fmt(counts.rejected)}) : t('imports.rolledBack', {count:fmt(counts.rejected)});
    const meta = [format.toUpperCase(), t('imports.' + mode), t('imp.rows') + ' ' + fmt(counts.total),
      t('fix.duplicates') + ' ' + fmt(counts.duplicates)].join(' · ');
    summary.innerHTML = `<strong>${esc(batchTitle(data.batch))}</strong>
      <span class="hint">${esc(batchInfo(data.batch))}</span>
      <span class="hint">${esc(meta)}</span><span>${esc(result)}</span>
      ${available < counts.rejected ? `<span>${esc(t('imports.incomplete',
        {count:fmt(available), total:fmt(counts.rejected)}))}</span>` : ''}
      ${available ? `<span class="hint">${esc(t(format === 'json' ? 'fix.json' : 'fix.lines'))}</span>` : ''}`;
    summary.hidden = false;
    $('imports-diagnostics').hidden = !available;
    $('imports-pager').hidden = !available;
    if (!available) return;
    setIssueReasons(reason, Object.entries(data.reasons), filter);
    download.textContent = t('imports.download', {count:fmt(data.matched)});
    download.disabled = !data.matched;
    entries.innerHTML = !data.rows.length ? '' : `<table class="imp-table">
      <thead><tr><th>${esc(t('imp.rows'))}</th><th>${esc(t('imp.reason'))}</th></tr></thead>
      <tbody>${data.rows.map(row => `<tr><td>${fmt(row.line)}</td><td>${esc(importReasonText(row.reason))}</td></tr>`).join('')}</tbody></table>`;
  }

  function renderList(data, restore) {
    listOffset = data.offset;
    entries.innerHTML = data.rows.map((row,index) => `<div class="maint-row">
      <div class="imports-description"><strong>${esc(batchTitle(row))}</strong>
        <p class="hint">${esc(batchInfo(row))}</p></div>
      <button type="button" class="button light chip" data-report-index="${index}">${esc(t('imports.open'))}</button>
    </div>`).join('');
    entries.querySelectorAll('[data-report-index]').forEach(button => {
      const row = data.rows[Number(button.dataset.reportIndex)];
      button.onclick = () => openBatch(row.id);
      if (row.id === restore) button.focus();
    });
  }

  function invalidate() {
    clearTimeout(timer);
    ++seq;
    page = null;
    $('imports-recover').hidden = true;
    download.disabled = true;
    entries.innerHTML = '';
    error.textContent = '';
    displayPageRange('imports-', range, null);
  }

  async function load(offset = 0, restore = '') {
    invalidate();
    const request = seq;
    const filter = reason.value;
    const filters = {q:search.value.trim(), collection:collection.value, state:state.value};
    const params = new URLSearchParams(batch ? {batch, reason:filter} : filters);
    params.set('offset', offset);
    params.set('limit', 25);
    $('imports-pager').hidden = false;
    try {
      const data = await api('/api/import/history' + (batch ? '/report?' : '?') + params);
      if (!active(request)) return;
      if (batch && data.batch.id !== batch) throw new Error();
      displayPageRange('imports-', range, data, filters.q || filters.collection || filters.state !== 'all'
        || batch ? 'fix.none' : 'imp.historyEmpty');
      entries.scrollTop = 0;
      if (batch) renderReport(data, filter);
      else renderList(data, restore);
      page = data;
    } catch {
      if (!active(request)) return;
      summary.hidden = $('imports-diagnostics').hidden = $('imports-pager').hidden = true;
      error.textContent = t(batch ? 'imports.reportError' : 'imports.historyError');
    }
  }

  function openBatch(id) {
    const restore = batch;
    batch = id;
    $('imports-title').textContent = t(id ? 'imports.report' : 'imp.history');
    $('imports-filters').hidden = $('imports-clear').hidden = !!id;
    $('imports-back').hidden = !id;
    summary.hidden = $('imports-diagnostics').hidden = true;
    reason.value = '';
    panel.scrollTop = 0;
    (id ? $('imports-back') : search).focus();
    return load(id ? 0 : listOffset, restore);
  }

  function reset() {
    search.value = collection.value = '';
    state.value = 'all';
    listOffset = 0;
  }
  function open(id = '') {
    if (panel.open) return;
    fillSelect(collection, collectionsState.items, {empty:t('activity.any')});
    reset();
    panel.showModal();
    return openBatch(id);
  }

  $('imp-refresh').onclick = () => open();
  $('import-report').onclick = event => {
    const id = event.target.closest('[data-import-batch]')?.dataset.importBatch;
    if (id) return open(id);
  };
  $('imports-close').onclick = () => panel.close();
  panel.addEventListener('close', () => {
    if (panel.open) return;
    invalidate();
    batch = '';
    summary.innerHTML = '';
  });
  $('imports-back').onclick = () => openBatch('');
  $('imports-refresh').onclick = () => load(page?.offset || 0);
  $('imports-clear').onclick = () => { reset(); return load(); };
  search.oninput = () => { invalidate(); timer = setTimeout(() => load(), 220); };
  search.onkeydown = event => {
    if (event.key === 'Enter' && !event.isComposing) { event.preventDefault(); return load(); }
  };
  collection.onchange = state.onchange = reason.onchange = () => load();
  bindPageControls('imports-', () => page, load);
  download.onclick = async () => {
    if (!batch || !page?.matched || download.disabled) return;
    const request = seq;
    const params = new URLSearchParams({batch, reason:reason.value});
    download.disabled = true;
    error.textContent = '';
    try {
      const res = await api('/api/import/history/rejections.csv?' + params, undefined, {download:true});
      if (!res.ok || !res.headers.get('Content-Type')?.startsWith('text/csv')) throw new Error();
      const blob = await res.blob();
      if (active(request)) await saveAsFallback(blob, 'import-issues.csv');
    } catch {
      if (active(request)) error.textContent = t('imports.csvError');
    } finally {
      if (active(request)) download.disabled = false;
    }
  };
}

function setupImportListeners() {
  setupIssueBrowser();
  const file = $('import-source-file');
  if (file) file.onchange = async () => {
    const chosen = file.files?.[0];
    file.value = '';
    if (!chosen || importState.committing) return;
    resetImportSource();
    const revision = importState.revision;
    if (chosen.size > 20 * 1024 * 1024) { importNote(t('fix.size')); return; }
    setImportBusy(true);
    try {
      const text = await chosen.text();
      if (revision !== importState.revision) return;
      importState.source = {text, name:chosen.name, channel:'file'};
      if ($('import-paste-box')) $('import-paste-box').open = false;
      setImportBusy(false);
      return runImportPreview();
    } catch (error) {
      if (revision !== importState.revision) return;
      setImportBusy(false);
      importNote(error.message || t('fix.failed'));
    }
  };
  if ($('import-text')) $('import-text').oninput = resetImportSource;
  const mapping = $('import-mapping-grid');
  if (mapping) mapping.onchange = () => {
    importState.mapping = null;
    invalidateImportPreview();
  };
  if ($('import-preview')) $('import-preview').onclick = runImportPreview;
  if ($('import-commit')) $('import-commit').onclick = runImportCommit;
  for (const id of ['import-collection','import-mode','import-format']) {
    const node = $(id);
    if (!node) continue;
    node.onchange = () => {
      if (importState.committing) return;
      if (id === 'import-format') {
        importState.mapping = null;
        if ($('import-mapping')) $('import-mapping').hidden = true;
      }
      const corrections = importState.corrections;
      invalidateImportPreview();
      if (id === 'import-mode') {
        importState.corrections = corrections;
        const note = $('import-mode-note');
        if (note) note.textContent = t(note.dataset.i18n = node.value === 'replace' ? 'imp.modeReplace' : 'imp.modeMerge');
      }
      if (currentImportSource()) return runImportPreview();
    };
  }
}

function resetImportSource() {
  if (importState.committing) return;
  importState.source = null;
  importState.mapping = null;
  if ($('import-mapping')) $('import-mapping').hidden = true;
  if ($('import-report')) $('import-report').innerHTML = '';
  invalidateImportPreview();
  importNote('');
}
