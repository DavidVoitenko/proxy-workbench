// ---------------------------------------------------------------------------
// Diagnostics: the funnel, the one reason, and the local bundle
// ---------------------------------------------------------------------------

let diagState = {view: null, bundleText: '', request:0};

const STAGE_ORDER = ['source', 'download', 'parser', 'scope', 'freshness', 'reputation', 'target',
                     'measurement', 'budget', 'export'];

function stageLabel(stage) {
  const key = `diag.stage.${stage}`;
  const label = t(key);
  return label === key ? String(stage) : label;
}

function renderDiagnosticScope(view) {
  const box = $('diag-coverage');
  if (!box) return;
  const scope = view.diagnostic_scope;
  const sampled = view.sampled || 0, total = view.rows_total || 0;
  const lines = [];
  if (scope === 'broken' || scope === 'ambiguous') {
    lines.push(t('diag.' + scope));
  } else if (scope === 'published' || scope === 'local') {
    lines.push(t('diag.' + scope));
    lines.push(t('diag.sample',{count:fmt(sampled),total:fmt(total)}));
    const {checked,passed,exported} = view.totals || {};
    if (Number.isSafeInteger(checked)) {
      const counts = [['checked',checked],['passed',passed],['exported',exported]]
        .filter(([,n]) => Number.isSafeInteger(n) && n >= 0);
      lines.push(counts.map(([key,n]) => t('diag.' + key,{count:fmt(n)})).join(' · '));
    }
    if (view.truncated) lines.push(t('diag.truncated',{count:fmt(sampled + (view.skipped_invalid || 0))}));
    if (view.skipped_invalid) lines.push(t('diag.skipped',{count:fmt(view.skipped_invalid)}));
  }
  box.textContent = lines.join(' ');
  box.hidden = !lines.length;
}

function renderFunnel(view) {
  renderDiagnosticScope(view);
  const list = $('diag-funnel');
  const stages = (view.stages || []).slice().sort((a, b) => {
    const ia = STAGE_ORDER.indexOf(a.stage), ib = STAGE_ORDER.indexOf(b.stage);
    return (ia < 0 ? 99 : ia) - (ib < 0 ? 99 : ib);
  });
  if (list) {
    list.innerHTML = stages.length ? stages.map(item => {
      const known = item.entered > 0 && item.lost <= item.entered;
      const kept = known ? item.entered - item.lost : 0;
      const pct = item.entered ? Math.max(0, Math.min(100, 100 * kept / item.entered)) : 0;
      return `<div class="catalog-row funnel-row" role="row">
        <div class="catalog-cell catalog-cell-source" role="rowheader">
          <strong>${esc(stageLabel(item.stage))}</strong>
          <div class="catalog-id">${known ? `${esc(t('diag.entered'))} · ${fmt(item.entered)} · ` : ''}
            ${esc(t('diag.lostAt'))} · ${fmt(item.lost)}${known ? ` · ${esc(t('diag.kept'))} · ${fmt(kept)}` : ''}</div>
        </div>
        <div class="catalog-cell catalog-cell-state" role="cell">
          ${known ? `<div class="funnel-bar" role="img" aria-label="${esc(t('diag.keptOf', {kept: fmt(kept), entered: fmt(item.entered)}))}">
            <div class="funnel-bar-fill" data-percent="${pct.toFixed(1)}"></div></div>` : ''}
        </div>
        <div class="catalog-cell catalog-cell-choice" role="cell">
          ${Object.entries(item.reasons || {}).slice(0, 3).map(([code, count]) =>
            `<span class="badge subtle" title="${esc(t('diag.codeHint'))}">${esc(code)} ${fmt(count)}</span>`).join(' ')}
        </div>
      </div>`;
    }).join('') : `<p class="hint">${esc(t(view.diagnostic_scope === 'none' ? 'diag.noRun' : 'diag.noRows'))}</p>`;
    applyProgressWidths(list);
  }

  const zeroBox = $('diag-zero');
  if (zeroBox) {
    const zero = view.zero;
    zeroBox.hidden = !zero;
    if (zero) {
      const code = $('diag-zero-code');
      const summary = $('diag-zero-summary');
      const action = $('diag-zero-action');
      if (code) code.textContent = zero.code;
      if (summary) summary.textContent = failureDescription(zero.code);
      if (action) action.textContent = failureDescription(zero.code, true);
    }
  }

  const losses = $('diag-losses');
  if (losses) {
    const rows = view.losses || [];
    losses.innerHTML = rows.length ? rows.map(item => `
      <div class="diag-loss">
        <div class="diag-loss-head">
          <span class="badge ${item.count ? 'warn' : 'subtle'}">${esc(item.code)}</span>
          <span class="text-muted">${esc(stageLabel(item.stage))}</span>
          <strong>${fmt(item.count)}</strong>
        </div>
        <p class="hint">${esc(failureDescription(item.code))}</p>
        <p class="diag-action">${esc(failureDescription(item.code, true))}</p>
      </div>`).join('') : `<p class="hint">${esc(t(view.sampled ? 'diag.noLosses' : 'diag.noRows'))}</p>`;
  }

  const health = $('diag-health');
  if (health) {
    const checks = (view.health && view.health.checks) || [];
    const healthNames = new Set(['version','schema','scope','job','freshness','limits','control']);
    const healthLabel = name => healthNames.has(name) ? uiLabel('helpErrors.health_' + name) : t('diag.healthTitle');
    const healthDetail = check => {
      if (!check.ok) return failureDescription(check.code);
      if (typeof check.detail === 'string' &&
          /^(?:(?:user_version|max_age_seconds|control_requests)=)?[0-9][0-9a-z.]{0,30}$/.test(check.detail))
        return check.detail;
      return t('diag.ok');
    };
    const sourceLabel = entry => {
      if (!entry || !entry.source) return t('diag.sourceNone');
      const names = {
        github: 'GitHub',
        github_raw: 'GitHub raw',
        jsdelivr: entry.host || 'jsDelivr',
        proxyworkbench: 'proxyworkbench.com',
        custom: t('diag.sourceCustom'),
        mirror: t('diag.sourceMirror'),
      };
      const base = names[entry.source] || t('diag.sourceMirror');
      const extra = [];
      if (entry.version) extra.push('v' + entry.version);
      if (entry.verified) extra.push(entry.verified);
      return extra.length ? base + ' · ' + extra.join(' · ') : base;
    };
    const sourceRows = [];
    if (view.download_sources) {
      const ds = view.download_sources;
      sourceRows.push(
        {label: t('diag.sourcesLists'), entry: ds.lists},
        {label: t('diag.sourcesUpdates'), entry: ds.updates},
      );
    }
    const healthHtml = checks.map(check => `
      <div class="diag-health-row">
        <span class="badge ${check.ok ? 'pass' : 'fail'}">${esc(check.ok ? t('diag.ok') : t('diag.failing'))}</span>
        <div><strong>${esc(healthLabel(check.name))}</strong>
          <div class="text-muted">${esc(healthDetail(check))}</div>
          ${check.ok ? '' : `<div class="diag-action">${esc(failureDescription(check.code, true))}</div>`}</div>
      </div>`).join('');
    const sourcesHtml = sourceRows.map(item => {
      const hasSource = Boolean(item.entry && item.entry.source);
      return `
      <div class="diag-health-row" data-download-source="${esc(hasSource ? item.entry.source : 'none')}">
        <span class="badge ${hasSource ? 'pass' : 'subtle'}">${esc(hasSource ? t('diag.ok') : '—')}</span>
        <div><strong>${esc(item.label)}</strong>
          <div class="text-muted">${esc(sourceLabel(item.entry))}</div></div>
      </div>`;
    }).join('');
    health.innerHTML = (checks.length ? healthHtml : `<p class="hint">${esc(t('diag.noRun'))}</p>`) + sourcesHtml;
  }
}

async function loadDiagnostics() {
  const request = ++diagState.request;
  try {
    const view = await api('/api/diagnostics?lang=' + encodeURIComponent(lang));
    if (request !== diagState.request) return;
    diagState.view = view;
    renderFunnel(view);
  } catch (error) {
    if (request !== diagState.request) return;
    diagState.view = null;
    renderFunnel({});
    $('diag-funnel').textContent = t('diag.readFailed');
  }
}

async function previewBundle() {
  const button = $('diag-bundle');
  const box = $('diag-bundle-box');
  const note = $('diag-bundle-note');
  button.disabled = true;
  $('diag-bundle-save').disabled = true;
  diagState.bundleText = '';
  try {
    const view = await api('/api/diagnostics/bundle', {action: 'preview'}, {timeoutMs: 60000});
    diagState.bundleText = view.text || '';
    if (box) box.hidden = false;
    const text = $('diag-bundle-text');
    if (text) text.value = diagState.bundleText;
    if (note) {
      note.textContent = t('diag.bundleReady', {
        sample: fmt(view.sample || 0), total: fmt(view.total || 0),
        redactions: fmt((view.redactions || []).length), canary: fmt(view.canary_checked || 0)
      });
    }
    const save = $('diag-bundle-save');
    if (save) save.disabled = false;
  } catch (error) {
    if (note) note.textContent = serverText(error.message);
    toast(serverText(error.message), true);
  } finally {
    button.disabled = false;
  }
}

function setupDiagnosticsListeners() {
  if ($('diag-refresh')) $('diag-refresh').onclick = loadDiagnostics;
  if ($('diag-bundle')) $('diag-bundle').onclick = previewBundle;
  const edit = $('diag-bundle-edit');
  if (edit) edit.onchange = () => {
    const text = $('diag-bundle-text');
    const label = $('diag-bundle-text-label');
    if (text) text.hidden = !edit.checked;
    // The label is hidden with the field, so the textarea never becomes an
    // unlabelled one the moment the box is ticked.
    if (label) label.hidden = !edit.checked;
  };
  if ($('diag-bundle-save')) $('diag-bundle-save').onclick = async () => {
    const button = $('diag-bundle-save');
    const note = $('diag-bundle-note');
    button.disabled = true;
    try {
      const edited = ($('diag-bundle-edit') || {}).checked;
      const result = await api('/api/diagnostics/bundle', {
        action: 'save',
        name: (($('diag-bundle-name') || {}).value || 'diagnostic.json').trim(),
        text: edited ? $('diag-bundle-text').value : diagState.bundleText
      });
      if (note) note.textContent = t('diag.bundleSaved', {name: result.name, path: result.path});
      toast(t('diag.bundleSavedShort', {name: result.name}));
    } catch (error) {
      const message = serverText(error.message);
      if (note) note.textContent = message;
      toast(message, true);
    } finally {
      button.disabled = false;
    }
  };
}
