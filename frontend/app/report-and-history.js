function humanBytes(value) {
  const bytes = Number(value || 0);
  if (!isFinite(bytes) || bytes <= 0) return '0 B';
  const units = ['B', 'KB', 'MB', 'GB', 'TB'];
  let index = 0;
  let size = bytes;
  while (size >= 1024 && index < units.length - 1) { size /= 1024; index += 1; }
  return (index ? size.toFixed(1) : String(Math.round(size))) + ' ' + units[index];
}

function humanWhen(stamp) {
  if (!stamp) return '';
  const at = Number(stamp) * 1000;
  if (!isFinite(at) || at <= 0) return '';
  // Ahead too: the next run of a schedule, the last day of a key.
  const away = at - Date.now(), size = Math.abs(away);
  const minute = 60000, hour = 3600000, day = 86400000;
  const [unit, length] = size >= day ? ['day', day] : size >= hour ? ['hour', hour] : ['minute', minute];
  const when = size < minute ? new Intl.RelativeTimeFormat(lang, {numeric: 'auto'}).format(0, 'second')
    : new Intl.RelativeTimeFormat(lang, {style: 'short'}).format(Math.round(away / length), unit);
  return t('keys.usedAgo', {when});
}

if ($('clear-data')) $('clear-data').onclick = clearLocalData;
document.querySelectorAll('[data-action="clear-data"]').forEach(button => { button.onclick = clearLocalData; });

if ($('cleanup-apply')) $('cleanup-apply').onclick = applyLocalCleanup;

if ($('cleanup-cancel')) $('cleanup-cancel').onclick = () => {
  const box = $('cleanup-preview-box');
  if (box) box.hidden = true;
  toast(t('maint.canceled'));
};

function retentionPolicy() {
  const days = $('retention-days');
  const keep = $('retention-keep');
  if (!days.reportValidity() || !keep.reportValidity()) return null;
  const protect = $('retention-protect').checked;
  return {
    include: protect ? ['observations'] : ['observations', 'results'],
    protect_history: protect,
    max_age_seconds: days.valueAsNumber > 0 ? days.valueAsNumber * 86400 : null,
    keep_newest: keep.valueAsNumber,
    expired_only: protect || $('retention-expired').checked,
    vacuum: $('retention-vacuum').checked
  };
}

function setupRetention() {
  const previewButton = $('retention-preview');
  const applyButton = $('retention-apply');
  const box = $('retention-preview-box');
  if (!previewButton || !applyButton || !box) return;
  let policy = null;
  let selection = null;

  function invalidate() {
    policy = null;
    selection = null;
    box.hidden = true;
    applyButton.disabled = true;
  }
  const updateProtection = () => { $('retention-expired').disabled = $('retention-protect').checked; };
  updateProtection();
  for (const id of ['retention-days', 'retention-keep', 'retention-protect', 'retention-expired', 'retention-vacuum']) {
    $(id).addEventListener('input', invalidate);
    $(id).addEventListener('change', () => { updateProtection(); invalidate(); });
  }

  previewButton.onclick = async () => {
    if (previewButton.disabled) return;
    invalidate();
    const request = retentionPolicy();
    if (!request) return;
    policy = request;
    previewButton.disabled = true;
    try {
      const preview = await api('/api/maintenance/retention-preview', request);
      if (request !== policy) return;
      if (request.protect_history && preview.protect_history !== true) throw new Error(t('error.unexpected'));
      const history = preview.source_history || {};
      const items = [
        ...preview.targets,
        {table: 'source_generation', rows: history.generations},
        {table: 'source_generation_entry', rows: history.entries},
        {table: 'source_observation', rows: history.observations}
      ].filter(item => item.rows > 0);
      const rows = items.reduce((sum, item) => sum + item.rows, 0);
      const label = table => t('maint.table.' + table);
      const list = $('retention-preview-list');
      const total = $('retention-preview-total');
      if (!preview.runnable) {
        list.textContent = '';
        total.textContent = preview.blocked.map(item => t('maint.retentionBlocked', {
          table: label(item.table), refs: item.by.map(label).join(', ')
        })).join(' ');
      } else {
        list.innerHTML = items.map(item => `<div class="maint-row">
          <span class="maint-name">${esc(label(item.table))}</span>
          <span class="maint-size">${esc(fmt(item.rows))}</span>
        </div>`).join('');
        total.textContent = rows
          ? t('maint.retentionTotal', {rows: fmt(rows)})
          : t('maint.retentionNothing');
        selection = {
          preview_now: preview.now,
          preview_counts: Object.fromEntries(items.map(item => [item.table, item.rows]))
        };
        applyButton.disabled = !rows;
      }
      box.hidden = false;
    } catch (error) {
      if (request === policy) {
        invalidate();
        toast(error.message, true);
      }
    } finally {
      previewButton.disabled = false;
    }
  };

  applyButton.onclick = async () => {
    if (applyButton.disabled || !policy) return;
    const request = policy;
    const plan = selection;
    invalidate();
    if (JSON.stringify(retentionPolicy()) !== JSON.stringify(request)) return;
    previewButton.disabled = true;
    try {
      const report = await api('/api/maintenance/retention', {...request, ...plan});
      const rows = Object.values(report.deleted).reduce((sum, value) => sum + value, 0);
      toast(t('maint.retentionDone', {
        rows: fmt(rows), before: humanBytes(report.database_bytes_before),
        after: humanBytes(report.database_bytes_after)
      }));
      await poll();
    } catch (error) {
      toast(error.message, true);
    } finally {
      previewButton.disabled = false;
    }
  };
}
setupRetention();

if ($('backup-create')) $('backup-create').onclick = () => loadBackups(true);
if ($('backup-refresh')) $('backup-refresh').onclick = () => loadBackups();
if ($('backup-compare')) $('backup-compare').onclick = () => loadBackups(false, true);
if ($('restore-backup')) $('restore-backup').onchange = selectRestoreBackup;

if ($('restore-source')) $('restore-source').oninput = editRestoreSource;
if ($('restore-target')) $('restore-target').oninput = invalidateRestorePreview;

if ($('restore-preview')) $('restore-preview').onclick = previewRestore;

if ($('restore-apply')) $('restore-apply').onclick = applyRestore;
if ($('restore-preview-box')) {
  $('restore-preview-box').insertAdjacentHTML('beforebegin', `
    <div class="maint-block" id="restore-check" hidden>
      <p class="hint" id="restore-check-help" data-i18n="maint.restoreCheckHelp"></p>
      <button type="button" class="button light" id="restore-verify" data-i18n="maint.verifyRestore"
              aria-describedby="restore-check-help" aria-controls="restore-check-result" disabled></button>
      <p class="hint" id="restore-check-result" role="status"></p>
    </div>`);
  $('restore-verify').onclick = verifyRestore;
}

if ($('move-target')) $('move-target').oninput = invalidateMovePreview;
if ($('move-preview')) $('move-preview').onclick = previewDataMove;

if ($('move-apply')) $('move-apply').onclick = applyDataMove;

let isSyncingFilters = false;

function syncScanToResults(sourceId) {
  if (isSyncingFilters) return;
  isSyncingFilters = true;
  try {
    if (sourceId === 'protocol' || !sourceId) {
      if ($('protocol') && $('result-protocol')) $('result-protocol').value = $('protocol').value;
    }
    if (sourceId === 'min_anonymity' || !sourceId) {
      if ($('min_anonymity') && $('result-anon')) $('result-anon').value = $('min_anonymity').value;
    }
    if (sourceId === 'max_latency' || !sourceId) {
      if ($('max_latency') && $('result-max-latency')) $('result-max-latency').value = $('max_latency').value;
    }
    if (sourceId === 'countries' || !sourceId) {
      if ($('countries') && $('result-country')) {
        $('result-country').value = $('countries').value;
        resultCountryComboboxInstance?.syncFromInput();
      }
    }
    if (sourceId === 'top' || !sourceId) {
      if ($('top') && $('result-top')) $('result-top').value = $('top').value;
    }
    if (sourceId === 'min_success' || !sourceId) {
      if ($('min_success') && $('result-min')) {
        const val = $('min_success').value;
        if (![...$('result-min').options].some(o => o.value === val)) {
          $('result-min').add(new Option(`${Math.round(Number(val) * 100)}%`, val));
        }
        $('result-min').value = val;
      }
    }
    if (sourceId === 'exclude_hosting' || !sourceId) {
      if ($('exclude_hosting') && $('result-hosting')) {
        $('result-hosting').value = $('exclude_hosting').checked ? 'exclude' : 'keep';
      }
    }
    if (sourceId === 'sort' || !sourceId) {
      if ($('sort') && $('result-sort')) $('result-sort').value = $('sort').value;
    }
  } finally {
    isSyncingFilters = false;
  }
}

if ($('refresh-results')) $('refresh-results').onclick = () => { offset = 0; loadResults(); };

$('report-comparison')?.addEventListener('toggle', event => {
  if (event.currentTarget.open) loadExportReports();
});
$('report-compare-refresh')?.addEventListener('click', loadExportReports);
$('report-compare-before')?.addEventListener('change', loadReportComparison);
$('report-compare-after')?.addEventListener('change', loadReportComparison);

// Results controls are view/export filters only; they never mutate the next scan.
['result-sort', 'result-min', 'result-anon', 'result-protocol', 'result-max-latency', 'result-hosting', 'result-network-type', 'result-stable-only', 'result-top'].forEach(id => {
  const el = $(id);
  if (el) el.onchange = () => {
    offset = 0;
    loadResults();
  };
});

// Scan tab filters: sync to Results
['protocol', 'min_anonymity', 'max_latency', 'top', 'min_success', 'sort'].forEach(id => {
  const el = $(id);
  if (el) el.onchange = () => {
    syncScanToResults(id);
    if (currentTab === 'results') { offset = 0; loadResults(); }
  };
});
if ($('exclude_hosting')) {
  $('exclude_hosting').onchange = () => {
    syncScanToResults('exclude_hosting');
    if (currentTab === 'results') { offset = 0; loadResults(); }
  };
}
if ($('countries')) {
  $('countries').oninput = () => {
    syncScanToResults('countries');
    if (currentTab === 'results') scheduleResults();
  };
}

let searchTimer;
if ($('result-search')) $('result-search').oninput = scheduleResults;
if ($('result-country')) $('result-country').oninput = scheduleResults;

function markCopied(button, html) {
  if (!button) return;
  button.classList.add('copied');
  button.classList.remove('copy-pop');
  void button.offsetWidth;
  button.classList.add('copy-pop');
  if (!button.dataset.origHtml) button.dataset.origHtml = button.innerHTML;

  const checkSvg = typeof pwIcon === 'function' ? pwIcon('check', 15) : '✓';
  const copiedLabel = t('results.copied') || 'Copied!';
  if (html) {
    button.innerHTML = html;
  } else {
    const textSpan = button.querySelector('.btn-text');
    const iconSpan = button.querySelector('.btn-icon');
    if (textSpan) {
      textSpan.textContent = copiedLabel;
      if (iconSpan) iconSpan.innerHTML = checkSvg;
    } else {
      button.innerHTML = `<span class="btn-icon">${checkSvg}</span> <span class="btn-text">${esc(copiedLabel)}</span>`;
    }
  }

  if (button._copyTimeout) clearTimeout(button._copyTimeout);
  button._copyTimeout = setTimeout(() => {
    button.classList.remove('copied');
    if (button.dataset.origHtml) {
      button.innerHTML = button.dataset.origHtml;
      delete button.dataset.origHtml;
    }
    delete button._copyTimeout;
  }, 1500);
}

function updateSegmentedGlider() {
  const control = document.querySelector('.segmented-control');
  if (!control) return;
  const active = control.querySelector('.segmented-btn.active');
  const glider = control.querySelector('.segmented-glider');
  if (!active || !glider) return;
  const cRect = control.getBoundingClientRect();
  const aRect = active.getBoundingClientRect();
  if (aRect.width === 0) return;
  const left = aRect.left - cRect.left;
  glider.style.width = `${aRect.width}px`;
  glider.style.transform = `translateX(${left}px)`;
  glider.style.opacity = '1';
}

function updateLineCounts() {
  const countLines = val => (val || '').split('\n').map(s => s.trim()).filter(s => s.length > 0 && !s.startsWith('#')).length;
  const pluralLines = c => {
    if (lang === 'ru') {
      const mod10 = c % 10;
      const mod100 = c % 100;
      if (mod100 >= 11 && mod100 <= 19) return `${c} строк`;
      if (mod10 === 1) return `${c} строка`;
      if (mod10 >= 2 && mod10 <= 4) return `${c} строки`;
      return `${c} строк`;
    }
    if (lang !== 'en') return `${c} ${t('sources.lines')}`;
    return c === 1 ? '1 line' : `${c} lines`;
  };
  const dZones = $('dnsbl-zones');
  const dCount = $('dnsbl-lines-count');
  if (dZones && dCount) {
    const c = countLines(dZones.value);
    dCount.textContent = pluralLines(c);
    dCount.classList.toggle('has-lines', c > 0);
  }
  const deny = $('denylist');
  const denyCount = $('denylist-lines-count');
  if (deny && denyCount) {
    const c = countLines(deny.value);
    denyCount.textContent = pluralLines(c);
    denyCount.classList.toggle('has-lines', c > 0);
  }
}

if ($('dnsbl-zones')) $('dnsbl-zones').addEventListener('input', updateLineCounts);
if ($('denylist')) $('denylist').addEventListener('input', updateLineCounts);
window.addEventListener('resize', updateSegmentedGlider);

document.querySelectorAll('[data-preset]').forEach(node => {
  if (!node) return;
  node.onclick = () => {
    const preset = presets[node.dataset.preset];
    if (!preset) return;
    for (const [key, value] of Object.entries(preset)) {
      const el = $(key);
      if (!el) continue;
      if (typeof value === 'boolean') el.checked = value; else el.value = value;
    }
    document.querySelectorAll('[data-preset]').forEach(b => b.classList.remove('active'));
    node.classList.add('active');
    updateSegmentedGlider();
    syncAllPresetChips();
    toast(t('preset.applied'));
  };
});

let lastGeoStatus = null;
function renderGeo(status) {
  lastGeoStatus = status;
  const statusEl = $('geo-status');
  if (!statusEl) return;
  if (status && status.available) {
    statusEl.className = 'badge success geo-ready-badge';
    statusEl.innerHTML = `<span class="status-dot green"></span> ` + esc(t('geo.ready', {count:fmt(status.ranges)}) + (status.providers ? t('geo.providers', {count:fmt(status.provider_ranges)}) : ''));
  } else {
    statusEl.className = 'badge subtle';
    statusEl.innerHTML = `<span class="status-dot gray"></span> ` + esc(t('geo.missing'));
  }
}
async function loadGeo() {
  try { renderGeo(await api('/api/geoip')); } catch {}
}
if ($('geo-update')) {
  $('geo-update').onclick = async () => {
    const btn = $('geo-update');
    const spinner = btn.querySelector('.btn-spinner');
    const label = btn.querySelector('.btn-label') || btn;
    btn.disabled = true;
    if (spinner) spinner.classList.remove('hidden');
    label.textContent = t('geo.downloading');
    toast(t('geo.downloading'));
    try {
      renderGeo(await api('/api/geoip/update', {}, {timeoutMs: 610000}));
      toast(t('geo.updated'));
      if (currentTab === 'results') loadResults();
    } catch (error) {
      toast(error.message, true);
    } finally {
      btn.disabled = false;
      if (spinner) spinner.classList.add('hidden');
      label.textContent = t('geo.download');
    }
  };
}
loadGeo();
if ($('copy-page')) {
  $('copy-page').onclick = async () => {
    if (resultState.loading) return;
    const proxies = ((resultData && resultData.rows) || []).map(row => row.proxy);
    if (!proxies.length) { toast(t('toast.copyEmpty'), true); return; }
    try {
      await navigator.clipboard.writeText(proxies.join('\n') + '\n');
      const checkSvg = typeof pwIcon === 'function' ? pwIcon('check', 15) : '✓';
      markCopied($('copy-page'), '<span class="btn-icon">' + checkSvg + '</span> <span>' + esc(t('results.copied')) + '</span>');
      toast(t('toast.copied', {count:fmt(proxies.length)}));
    } catch {
      toast(t('toast.copyFailed'), true);
    }
  };
}
