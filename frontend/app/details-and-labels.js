function measurementHeader(row) {
  const number = row.access_revision;
  const stamp = row.checked_at;
  const checked = Number.isFinite(stamp) && stamp > 0 && stamp < 8640000000000
    ? new Date(stamp * 1000).toLocaleString(lang) : '—';
  const revision = Number.isSafeInteger(number) && number > 0
    ? t('measure.revision', {number:fmt(number)}) : '';
  const reason = /^E_[A-Z0-9_]{2,64}$/.test(row.admission_reason || '') ? row.admission_reason : '';
  const percent = new Intl.NumberFormat(lang,{style:'percent',maximumFractionDigits:2});
  const required = Number(row.detailContext?.query.min_success ?? 2/3);
  const actual = row.min_target_reliability;
  const explanation = reason === 'E_CONFLICT_ACCESS_REVISION' ? t('measure.revisionMismatch')
    : Number.isFinite(actual) && Number.isFinite(required) && required > 0
      ? t('measure.threshold', {actual:percent.format(actual), required:percent.format(required)}) : '';
  return `<div class="measurement-summary">
    ${renderFreshnessBadge(row)}
    <strong>${esc(checked)}</strong> ${esc(revision)}
    ${reason ? `<code>${esc(reason)}</code>` : ''}
  </div>${explanation ? `<p class="hint">${esc(explanation)}</p>` : ''}`;
}

function attemptDescription(sample, outcome) {
  if (outcome === 'passed') return t('details.success');
  const code = sample.error_code || sample.error;
  if (outcome === 'assertion' && code === 'CONTENT_MISMATCH') return t('measure.content');
  if (outcome === 'assertion' && code === 'HASH_MISMATCH') return t('measure.hash');
  return t('targetHealth.' + outcome);
}

function attemptCard(sample, outcome) {
  const ok = outcome === 'passed';
  const code = sample.status;
  const status = Number.isInteger(code) && code >= 100 && code <= 599 ? 'HTTP ' + code : t('measure.noStatus');
  const elapsed = sample.ms ?? sample.elapsed_ms ?? sample.latency_ms;
  const timing = Number.isFinite(elapsed) && elapsed >= 0;
  const bytes = Number.isSafeInteger(sample.bytes) && sample.bytes >= 0 ? fmt(sample.bytes) + ' B' : '—';
  const title = Number.isSafeInteger(sample.attempt) && sample.attempt > 0
    ? t('details.attemptNum', {number:fmt(sample.attempt)}) : t('measure.unnumbered');
  return `<div class="attempt-card ${ok ? 'attempt-ok' : 'attempt-fail'}">
    <div class="attempt-card-header">
      <span class="attempt-title">${esc(title)}</span>
      <span class="badge attempt-verdict ${ok ? 'pass' : 'fail'}">${esc(t(ok ? 'details.success' : 'measure.failed'))}</span>
    </div>
    <div class="status-code-pill ${ok ? 'code-2xx' : 'code-err'}">${esc(status)}</div>
    ${ok ? '' : `<div class="attempt-reason">${esc(attemptDescription(sample,outcome))}</div>`}
    <div class="attempt-metrics">
      <div class="attempt-metric">
        <span class="metric-label">${esc(t('details.time'))}</span>
        <span class="metric-value">${timing ? esc(ms(fmt(elapsed))) : '—'}</span>
      </div>
      <div class="attempt-metric">
        <span class="metric-label">${esc(t('details.bytes'))}</span>
        <span class="metric-value">${esc(bytes)}</span>
      </div>
    </div>
  </div>`;
}

function renderAttemptInspector(row) {
  const mode = $('attempt-view'), container = $('attempt-groups');
  const targets = row.detailContext.targets;
  const groups = targets.map(() => []);
  const context = row.detailContext, service = $('attempt-service');
  const chosen = Number.isInteger(context.service) && groups[context.service] ? context.service : null;
  const samples = Array.isArray(row.samples) ? row.samples : [];
  const counts = new Map();
  let passed = 0, invalid = row.samples != null && !Array.isArray(row.samples) ? 1 : 0;
  samples.forEach((sample, index) => {
    const outcome = row.attempt_outcomes?.[index];
    const target = sample?.target;
    if (!Number.isInteger(target) || !groups[target] || typeof sample?.ok !== 'boolean'
        || (sample.ok ? outcome !== 'passed' : !healthReasons.includes(outcome))) {
      ++invalid;
      return;
    }
    if (chosen !== null && target !== chosen) return;
    groups[target].push({sample, outcome});
    counts.set(outcome,(counts.get(outcome) || 0) + 1);
    if (sample.ok) ++passed;
  });
  service.innerHTML = `<option value="">${esc(t('measure.allServices'))}</option>` + targets.map((target,index) => {
    const name = target.name || target.url || t('details.targetService',{number:index+1});
    return `<option value="${index}">${fmt(index+1)} · ${esc(name)}</option>`;
  }).join('');
  service.value = chosen === null ? '' : String(chosen);
  service.disabled = targets.length < 2;
  service.onchange = () => {
    context.service = service.value === '' ? null : Number(service.value);
    context.filter = 'all';
    renderAttemptInspector(row);
  };
  const total = chosen === null ? samples.length - Math.min(samples.length, invalid) : groups[chosen].length;
  const filters = [['all', t('measure.all'), total], ['failed', t('measure.failures'), total-passed],
    ['passed', t('measure.successes'), passed]];
  for (const reason of healthReasons) {
    if (counts.has(reason)) filters.push([reason,t('targetHealth.' + reason),counts.get(reason)]);
  }
  mode.innerHTML = filters.map(([key,label,n]) =>
    `<option value="${key}">${esc(label)} · ${fmt(n)}</option>`).join('');
  mode.value = row.detailContext.filter || 'all';
  mode.disabled = !total;
  $('attempt-invalid').textContent = invalid ? t('measure.invalid', {count:fmt(invalid)}) : '';
  const draw = () => {
    const selected = row.detailContext.filter = mode.value;
    let shown = 0;
    container.innerHTML = groups.map((group,index) => {
      if (chosen !== null && index !== chosen) return '';
      const target = targets[index];
      const successful = group.filter(item => item.outcome === 'passed').length;
      const visible = group.filter(({outcome}) => selected === 'all' ||
        (selected === 'failed' ? outcome !== 'passed' : selected === outcome));
      if (!visible.length && selected !== 'all') return '';
      shown += visible.length;
      const label = group.length ? t('details.passedRatio', {passed:fmt(successful), total:fmt(group.length)})
        : t(row.aborted === true ? 'targetHealth.skipped_rows' : 'targetHealth.missing_rows');
      const tone = !group.length ? 'subtle' : successful === group.length ? 'pass-all' : successful ? 'pass-part' : 'pass-none';
      const svcSign = typeof pwbServiceSign === 'object' && (pwbServiceSign.id(target.url) || pwbServiceSign.id(target.name))
        ? pwbServiceSign.html(target.url || target.name, target.name, 'sm')
        : `<span class="target-num-badge">${index+1}</span>`;
      return `<section class="target-detail-section">
        <div class="target-detail-header">
          <div class="target-title-group">
            ${svcSign}
            <div class="target-title-texts">
              <h3 class="target-name">${esc(target.name || t('details.targetService', {number:index+1}))}</h3>
              <span class="target-url">${esc(target.url || '')}</span>
            </div>
          </div>
          <span class="badge target-ratio-badge ${tone}">${esc(label)}</span>
        </div>
        <div class="attempt-grid">${visible.map(({sample,outcome}) => attemptCard(sample,outcome)).join('')}</div>
      </section>`;
    }).join('');
    $('attempt-visible').textContent = t('measure.shown', {shown:fmt(shown), total:fmt(total)});
    if (!container.innerHTML) container.innerHTML = `<p class="hint">${esc(t('measure.empty'))}</p>`;
  };
  mode.onchange = draw;
  draw();
}

function renderDetails(row) {
  const titleEl = $('details-title');
  if (titleEl) titleEl.textContent = row.proxy;
  const verdict = row.reputation && typeof row.reputation === 'object' ? row.reputation : {};
  const repStatus = reputationStatus(row);
  const dnsblItems = Array.isArray(verdict.dnsbl) ? verdict.dnsbl : [];

  const dnsblBadges = dnsblItems.length ? dnsblItems.map(item => {
    const isListed = item.status === 'listed';
    const isClear = item.status === 'clear';
    const cls = isListed ? 'dnsbl-pill listed' : isClear ? 'dnsbl-pill clear' : 'dnsbl-pill unk';
    const label = t(isListed ? 'dnsbl.listed' : isClear ? 'dnsbl.clear' : 'dnsbl.noAnswer');
    return `<span class="${cls}"><span class="dnsbl-zone">${esc(item.zone)}</span> <span class="dnsbl-status">${esc(label)}</span></span>`;
  }).join(' ') : `<span class="detail-val-dim">${esc(t('dnsbl.notChecked'))}</span>`;

  const region = row.exit_timezone && row.exit_language
    ? `<strong>${esc(row.exit_country)}</strong> · <code>${esc(row.exit_timezone)}</code> · ${esc(t('details.regionLocale'))} <code>${esc(row.exit_language)}</code>
       <p class="hint">${esc(t(row.exit_timezone_basis === 'city' ? 'details.regionCity' : 'details.regionDefault'))}</p>`
    : esc(t('details.regionUnknown'));
  let html = measurementHeader(row) + `<div class="detail-reputation-card">
    <div class="rep-stat-col" data-exit-region>
      <span class="rep-stat-label">${esc(t('details.regionTitle'))}</span>
      <div>${region}</div>
    </div>
    <div class="reputation-card-grid">
      <div class="rep-stat-col">
        <span class="rep-stat-label">${esc(t('details.cleanliness'))}</span>
        <div class="rep-stat-val">${reputationBadge(row)}${certCheckBadge(row)}</div>
      </div>
      <div class="rep-stat-col">
        <span class="rep-stat-label">DNSBL / Denylist</span>
        <div class="dnsbl-pill-group">${dnsblBadges}</div>
      </div>
      ${verdict.local_rule ? `<div class="rep-stat-col"><span class="rep-stat-label">${esc(t('details.localRule'))}</span><code class="local-rule-code">${esc(verdict.local_rule)}</code></div>` : ''}
      ${row.speed ? `<div class="rep-stat-col"><span class="rep-stat-label">${esc(t('sort.bandwidth'))}</span>
        <div class="rep-stat-val">${esc(speedReading(row.speed, true))}</div></div>` : ''}
      <div class="rep-stat-col">
        <span class="rep-stat-label">${esc(t('col.anonymity'))}</span>
        <div class="rep-stat-val">${anonymityBadge(row)}${row.anonymity && row.anonymity.exit_ip ? ` <span class="exit-ip-badge">IP: ${esc(row.anonymity.exit_ip)}</span>` : ''}</div>
      </div>
    </div>
    ${row.aborted ? `<div class="detail-aborted-banner">${esc(t('details.aborted'))}</div>` : ''}
  </div>`;

  html += renderCheckHistory(row);
  html += `<div class="attempt-filter">
    <label><span>${esc(t('measure.service'))}</span><select id="attempt-service"></select></label>
    <label><span>${esc(t('measure.filter'))}</span><select id="attempt-view"></select></label>
    <span id="attempt-visible" class="hint" role="status"></span>
  </div>
  <p id="attempt-invalid" class="hint"></p>
  <div id="attempt-groups"></div>`;
  $('details-body').innerHTML = html;
  if ($('check-log-open')) $('check-log-open').onclick = () => openCheckLog(row);
  renderAttemptInspector(row);
  window.pwbAttemptReport?.(row);
}

// Unsaved changes live only in this tab, keyed by the address whose dialog was closed.
const markDrafts = new Map();
let markEditor = null;

function measurementChanged() {
  const error = new Error(t('measure.changed'));
  error.code = 'measurement_changed';
  return error;
}

async function readMeasurement(summary, context) {
  const {proxy, detail_token} = summary;
  if (!detail_token || !context) throw measurementChanged();
  const row = await api('/api/result-detail', {proxy, detail_token, query:context.query});
  if (row?.proxy !== proxy || row.detail_token !== detail_token) throw measurementChanged();
  return {...row, detailContext:context};
}


function markValues(row) {
  return {note: String(row.note || '').replace(/\r\n?/g, '\n'), favorite: !!row.favorite,
    tags: [...new Set(row.tags || [])].sort()};
}

function markChanges(base, values) {
  const changes = {};
  for (const key of ['note', 'favorite', 'tags']) {
    if (JSON.stringify(base[key]) !== JSON.stringify(values[key])) changes[key] = values[key];
  }
  return changes;
}

function readMarkFields() {
  return {note: $('edit-note').value, favorite: $('edit-favorite').checked, tags:[...markEditor.tags].sort()};
}

function writeMarkFields(values, pending = '') {
  $('edit-note').value = values.note;
  $('edit-favorite').checked = values.favorite;
  $('edit-tag').value = pending;
  markEditor.tags = new Set(values.tags);
  renderMarkTags();
}

function renderMarkTags() {
  markEditor.tagsDirty = markEditor.tags.size !== markEditor.base.tags.length ||
    markEditor.base.tags.some(tag => !markEditor.tags.has(tag));
  const tags = $('edit-tags');
  tags.innerHTML = Array.from(markEditor.tags, (tag, index) =>
    `<button type="button" class="button light chip" data-remove-mark="${index}"
      aria-label="${esc(t('edit.remove', {tag}))}">${esc(tag)} ×</button>`).join('');
}

function savedMarkText(row) {
  const lines = [row.favorite ? t('personal.favorite') : t('edit.notFavorite')];
  if (row.tags?.length) lines.push(row.tags.join(' · '));
  lines.push(row.note || t('edit.noNote'));
  return lines.join('\n');
}

function markStatus(key) {
  if (!markEditor) return;
  if (key !== undefined) markEditor.message = key;
  const {base, latest, saving, message, tags} = markEditor;
  const dirty = markEditor.tagsDirty || base.note !== $('edit-note').value ||
    base.favorite !== $('edit-favorite').checked || !!$('edit-tag').value.trim();
  const editable = !!markEditor.versions;
  const count = $('edit-note').value.length;
  $('edit-summary').textContent = [$('edit-favorite').checked ? '★' : '',
    tags.size ? t('edit.tags', {count:fmt(tags.size)}) : '', count ? t('results.note') : '',
    dirty ? t('edit.draft') : '' ].filter(Boolean).join(' · ');
  $('edit-length').textContent = fmt(count) + ' / ' + fmt(2000);
  $('edit-fields').disabled = !!saving || !editable;
  $('edit-fields').hidden = !editable;
  $('edit-actions').hidden = !editable || !!latest;
  $('edit-save').disabled = !dirty || !!saving || !!latest || !editable;
  $('edit-discard').disabled = !dirty || !!saving;
  $('edit-add').disabled = !$('edit-tag').value.trim() || !!saving;
  $('edit-conflict').hidden = !latest;
  $('edit-latest').textContent = latest ? savedMarkText(latest) : '';
  $('edit-status').textContent = saving ? t('edit.saving') : latest ? t('edit.review')
    : message ? t(message) : dirty ? t('edit.unsaved') : '';
}

function closeMarkEditor() {
  if (markEditor?.versions) {
    const {proxy, base, versions} = markEditor;
    const values = readMarkFields();
    const pending = $('edit-tag').value;
    if (Object.keys(markChanges(base, values)).length || pending.trim()) {
      markDrafts.set(proxy, {base, versions, values, pending});
    } else markDrafts.delete(proxy);
  }
  markEditor = null;
  const panel = $('detail-editor');
  if (panel) {
    panel.hidden = true;
    $('edit-note').value = $('edit-tag').value = '';
    $('edit-tags').textContent = $('edit-latest').textContent = $('edit-readonly').textContent = '';
  }
}

function openMarkEditor(row) {
  const panel = $('detail-editor');
  if (!panel) return;
  const base = markValues(row);
  const versions = row.annotation_versions;
  const draft = versions && markDrafts.get(row.proxy);
  markEditor = {proxy:row.proxy, detail_token:row.detail_token, context:row.detailContext,
    base, versions, message:'', saving:false, latest:null};
  panel.hidden = false;
  panel.open = !!draft || !!base.note;
  $('edit-readonly').hidden = !!versions;
  $('edit-readonly').textContent = versions ? '' : t('edit.readonly') + '\n' + savedMarkText(base);
  if (draft) {
    const changes = markChanges(draft.base, draft.values);
    if (Object.keys(changes).some(key => draft.versions[key] !== versions[key])) {
      markEditor.latest = row;
      markEditor.base = draft.base;
      markEditor.versions = draft.versions;
      writeMarkFields(draft.values, draft.pending);
    } else {
      writeMarkFields({...base, ...changes}, draft.pending);
    }
  } else writeMarkFields(base);
  markStatus(draft ? 'edit.restored' : '');
}

function addMarkTag() {
  const input = $('edit-tag');
  const tag = input.value.trim();
  if (!tag || !markEditor || markEditor.saving) return;
  markEditor.tags.add(tag);
  input.value = '';
  renderMarkTags();
  markStatus('');
}

function reconcileMarks(keep) {
  const current = markEditor?.latest;
  if (!current) return;
  const saved = markValues(current);
  const pending = $('edit-tag').value;
  const changes = markChanges(markEditor.base, readMarkFields());
  if (changes.tags) {
    // Replay only the user's additions and removals on the newly read list.
    const combined = new Set(saved.tags);
    for (const tag of markEditor.base.tags) if (!markEditor.tags.has(tag)) combined.delete(tag);
    for (const tag of changes.tags) if (!markEditor.base.tags.includes(tag)) combined.add(tag);
    changes.tags = [...combined].sort();
  }
  detailRow = current;
  markEditor.base = saved;
  markEditor.versions = current.annotation_versions;
  markEditor.latest = null;
  markDrafts.delete(current.proxy);
  writeMarkFields(keep ? {...saved, ...changes} : saved, keep ? pending : '');
  markStatus(keep ? 'edit.reviewSave' : '');
}

async function saveMarks() {
  const editor = markEditor;
  if (!editor?.versions || editor.saving || editor.latest) return;
  addMarkTag();
  const changes = markChanges(editor.base, readMarkFields());
  if (!Object.keys(changes).length) return;
  editor.saving = true;
  markStatus();
  try {
    const saved = await api('/api/annotations/edit', {
      proxy:editor.proxy, changes, annotation_versions:editor.versions
    });
    if (markEditor !== editor || saved.proxy !== editor.proxy) return;
    if (saved.history) pushHistory(saved.history);
    markDrafts.delete(editor.proxy);
    detailRow = {...detailRow, ...markValues(saved), annotation_versions:saved.annotation_versions};
    editor.base = markValues(saved);
    editor.versions = saved.annotation_versions;
    writeMarkFields(editor.base);
    editor.message = 'edit.saved';
    if (saved.changed) loadResults();
  } catch (error) {
    if (markEditor !== editor) return;
    editor.message = 'edit.failed';
    if (error.status === 409) {
      try {
        const latest = await readMeasurement(editor, editor.context);
        if (latest.proxy === editor.proxy && latest.annotation_versions) editor.latest = latest;
        else editor.message = 'edit.missing';
      } catch { editor.message = 'edit.missing'; }
    }
  } finally {
    editor.saving = false;
    if (markEditor === editor) markStatus();
  }
}

function setupMarkEditor() {
  const panel = $('detail-editor');
  if (!panel) return;
  $('edit-favorite').onchange = $('edit-note').oninput = $('edit-tag').oninput = () => markStatus('');
  $('edit-add').onclick = () => { addMarkTag(); $('edit-tag').focus(); };
  $('edit-tag').onkeydown = event => {
    if (event.key === 'Enter' && !event.isComposing) { event.preventDefault(); addMarkTag(); }
  };
  $('edit-tags').onclick = event => {
    const button = event.target.closest('[data-remove-mark]');
    if (!button || !markEditor || markEditor.saving) return;
    markEditor.tags.delete([...markEditor.tags][Number(button.dataset.removeMark)]);
    renderMarkTags();
    markStatus('');
    $('edit-tag').focus();
  };
  $('edit-save').onclick = saveMarks;
  $('edit-discard').onclick = () => {
    if (!markEditor || markEditor.saving) return;
    markDrafts.delete(markEditor.proxy);
    writeMarkFields(markEditor.base);
    markStatus('');
  };
  $('edit-use').onclick = () => reconcileMarks(false);
  $('edit-keep').onclick = () => reconcileMarks(true);
  $('edit-note').onkeydown = event => {
    if (event.key === 'Enter' && (event.ctrlKey || event.metaKey) && !event.isComposing) {
      event.preventDefault();
      saveMarks();
    }
  };
}

let detailsRequestSeq = 0;
async function details(summary, focusNote = false, context = null) {
  if (!summary?.proxy || markEditor?.saving) return;
  const dlg = $('details-dialog');
  if (!dlg) return;
  if (!context) {
    const {offset:_offset, ...query} = resultQuery();
    context = {query, targets:resultTargets.slice(), filter:'all'};
  }
  closeMarkEditor();
  detailRow = null;
  const seq = ++detailsRequestSeq;
  const body = $('details-body');
  body.innerHTML = '<div class="details-loading"><span class="spinner" aria-hidden="true"></span></div>';
  $('details-title').textContent = summary.proxy;
  if (!dlg.open) dlg.showModal();
  dlg.scrollTop = 0;
  try {
    const row = await readMeasurement(summary, context);
    if (seq !== detailsRequestSeq || !dlg.open) return;
    detailRow = row;
    renderDetails(row);
    openMarkEditor(row);
    if (focusNote || Number.isInteger(context.service)) $('shell-detail-more').open = true;
    if (Number.isInteger(context.service)) {
      const field = $('attempt-service');
      (field.disabled ? $('attempt-view') : field).focus({preventScroll:true});
      field.scrollIntoView({block:'center'});
    }
    if (focusNote && row.annotation_versions) {
      $('detail-editor').open = true;
      $('edit-note').focus();
    }
  } catch (error) {
    if (seq !== detailsRequestSeq || !dlg.open) return;
    const stale = error.code === 'measurement_changed' || error.status === 409;
    body.innerHTML = `<p class="hint" role="alert">${esc(t(stale ? 'measure.changed' : 'measure.unavailable'))}</p>
      <button type="button" class="button light" id="detail-retry">${esc(t(stale ? 'results.refresh' : 'results.retry'))}</button>`;
    $('detail-retry').onclick = () => {
      if (seq !== detailsRequestSeq || !dlg.open) return;
      if (!stale) return details(summary, focusNote, context);
      dlg.close();
      return loadResults();
    };
  }
}

const detailsDialog = $('details-dialog');
const closeDetailsBtn = $('close-details');
// Play the exit animation (b-interactions layer) before actually closing.
function closeDialogAnimated(dlg) {
  if (!dlg || typeof dlg.close !== 'function') return;
  if (dlg.classList.contains('dialog-closing')) return;
  dlg.classList.add('dialog-closing');
  setTimeout(() => {
    dlg.classList.remove('dialog-closing');
    try { dlg.close(); } catch {}
  }, 170);
}
function requestDetailsClose() {
  if (markEditor?.saving) return;
  closeDialogAnimated(detailsDialog);
}
if (closeDetailsBtn) {
  closeDetailsBtn.onclick = (e) => {
    if (e) e.preventDefault();
    requestDetailsClose();
  };
}

if (detailsDialog) {
  detailsDialog.addEventListener('click', event => {
    if (event.target === detailsDialog) {
      const rect = detailsDialog.getBoundingClientRect();
      const isInDialog = (
        rect.top <= event.clientY &&
        event.clientY <= rect.bottom &&
        rect.left <= event.clientX &&
        event.clientX <= rect.right
      );
      if (!isInDialog && typeof detailsDialog.close === 'function') {
        requestDetailsClose();
      }
    }
  });

  detailsDialog.addEventListener('cancel', event => {
    event.preventDefault();
    requestDetailsClose();
  });
  detailsDialog.addEventListener('close', () => {
    // A close event is queued. A new measurement may already own the dialog.
    if (detailsDialog.open) return;
    ++detailsRequestSeq;
    closeMarkEditor();
    detailRow = null;
    $('details-body').textContent = '';
    detailsDialog.removeAttribute('open');
  });
}

if ($('add-target')) $('add-target').onclick = () => addTarget();
if ($('save-settings')) $('save-settings').onclick = save;
if ($('save-sources')) $('save-sources').onclick = save;
if ($('start')) $('start').onclick = () => start('run');
if ($('resume')) $('resume').onclick = () => start('scan');
if ($('recheck')) $('recheck').onclick = () => start('recheck');
if ($('recheck-passing')) $('recheck-passing').onclick = () => start('recheck_passing');
if ($('collect')) $('collect').onclick = () => start('collect');
if ($('collect-report')) $('collect-report').onclick = () => $('source-report')?.scrollIntoView({behavior: 'smooth', block: 'start'});
if ($('export')) $('export').onclick = () => start('export');
if ($('stop')) {
  $('stop').onclick = async () => {
    try {
      $('stop').disabled = true;
      await api('/api/stop', {});
      toast(t('toast.stopping'));
      await poll();
    } catch (error) {
      toast(error.message, true);
    }
  };
}
