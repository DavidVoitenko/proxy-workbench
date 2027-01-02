'use strict';

let renderLogCache = null;

const phases = ['starting', 'collecting', 'scanning', 'exporting', 'waiting', 'complete', 'partial', 'stale', 'stopped', 'interrupted', 'error'];
const actions = ['run', 'scan', 'recheck', 'recheck_passing', 'collect', 'export'];

function formatLogTerminal(text) {
  if (!text) return '';
  const lines = String(text).split('\n');
  return lines.map(line => {
    let safe = esc(line);

    // 1. Success keywords (OK, PASS, SUCCESS, no errors, matching proxies)
    safe = safe.replace(/\b(ошибка\s+нет|no\s+errors|ошибка:\s*нет|error:\s*none)\b/gi, '<span class="log-ok">$1</span>');
    safe = safe.replace(/\b(OK|PASS|SUCCESS)\b|\[(OK|PASS)\]/g, match => `<span class="log-ok">${match}</span>`);
    safe = safe.replace(/\b(подходят\s+\d+|matching\s+\d+|сохранено\s+\d+|saved\s+\d+)\b/gi, match => `<span class="log-ok">${match}</span>`);

    // 2. Error and failure keywords (ERR, ERROR, FAIL, blocked items)
    safe = safe.replace(/\b(ERR|ERROR|FAIL|FAILED)\b|\[(ERR|ERROR|FAIL)\]/g, match => `<span class="log-err">${match}</span>`);
    safe = safe.replace(/\b(ошибка|error):\s*([^\s<]+)/gi, (match, prefix, val) => {
      if (val.toLowerCase() === 'нет' || val.toLowerCase() === 'none') {
        return `<span class="log-ok">${match}</span>`;
      }
      return `<span class="log-err">${match}</span>`;
    });
    safe = safe.replace(/\b(заблокировано\s+[1-9]\d*|blocked\s+[1-9]\d*)\b/gi, match => `<span class="log-err">${match}</span>`);

    // 3. Warning keywords (WARN, WARNING)
    safe = safe.replace(/\b(WARN|WARNING)\b|\[(WARN|WARNING)\]/g, match => `<span class="log-warn">${match}</span>`);

    // 4. Progress accent highlights
    safe = safe.replace(/\b(Проверено|Checked|Источник|Source)\b/g, match => `<span class="log-accent">${match}</span>`);

    return safe;
  }).join('\n');
}

function renderScanMonitor(value, progress, job, exportReport, snapshot) {
  const snapshotPhase = !value.running && exportReport.profile
    ? (snapshot.state === 'error' ? 'error' : snapshot.state === 'partial' ? 'partial' : snapshot.stale ? 'stale' : '')
    : '';
  const progressPhase = job.stopping && value.running ? 'stopping' : phases.includes(progress.phase) ? progress.phase : 'ready';
  const currentPhase = snapshotPhase || progressPhase;
  const phaseEl = $('phase');
  if (phaseEl) {
    const message = currentPhase === 'stopping' ? t('phase.stopping') : phases.includes(currentPhase) ? t('phase.' + currentPhase) : t('phase.ready');
    if (phaseEl.textContent !== message) phaseEl.textContent = message;
    phaseEl.dataset.phase = currentPhase;
  }
  const isScanning = value.running && (progress.phase === 'scanning' || progress.phase === 'starting' || progress.phase === 'collecting');
  const progBar = $('progress-bar');
  if (progBar) progBar.classList.toggle('scanning', isScanning);
  const monitorCard = document.querySelector('.monitor');
  if (monitorCard) {
    monitorCard.dataset.phase = currentPhase;
    monitorCard.classList.toggle('is-scanning', isScanning);
  }
  if (value.running && progress.phase === 'exporting') {
    const stopBtn = $('stop');
    if (stopBtn) {
      stopBtn.disabled = true;
      stopBtn.classList.remove('active');
    }
  }
  if ($('checked')) animateNumber($('checked'), progress.checked);
  // A finished check of saved addresses collected nothing. Its queue is the scope it measured.
  const candidates = progress.candidates || (value.running ? 0 : progress.scope_candidates) || 0;
  if ($('candidates')) $('candidates').textContent = fmt(candidates);
  const percent = candidates ? Math.min(100, 100 * (progress.checked || 0) / candidates) : 0;
  if ($('percent')) $('percent').textContent = percent.toFixed(1) + '%';
  if (progBar) progBar.style.width = percent + '%';

  // Radial speed gauge
  const radialFill = $('radial-progress-fill');
  if (radialFill) {
    const circumference = 314.16;
    const offsetCirc = circumference * (1 - percent / 100);
    radialFill.style.strokeDasharray = `${circumference}`;
    radialFill.style.strokeDashoffset = `${offsetCirc}`;
  }
  const gaugePercent = $('gauge-percent');
  if (gaugePercent) animateNumber(gaugePercent, percent, v => v.toFixed(1) + '%');
  const gaugeCaption = $('gauge-caption');
  if (gaugeCaption) {
    const pText = currentPhase === 'ready' ? t('phase.ready') : (t('phase.' + currentPhase) || currentPhase);
    gaugeCaption.textContent = pText.toUpperCase();
  }

  const tickerBadge = $('ticker-status-badge');
  if (tickerBadge) {
    const isLive = value.running && ['scanning', 'collecting'].includes(currentPhase);
    tickerBadge.textContent = isLive ? t('badge.live') : (currentPhase === 'ready' ? t('badge.ready') : (t('phase.' + currentPhase) || currentPhase).toUpperCase());
    if (isLive || currentPhase === 'ready') tickerBadge.dataset.i18n = isLive ? 'badge.live' : 'badge.ready';
    else delete tickerBadge.dataset.i18n;
    tickerBadge.classList.toggle('live', isLive);
  }

  if ($('speed')) $('speed').textContent = value.running && progress.phase === 'scanning' ? String(progress.speed ?? '—') : '—';
  if ($('eta')) $('eta').textContent = value.running && progress.phase === 'scanning' ? duration(progress.eta_seconds) : '—';
  if ($('progress-text')) $('progress-text').textContent = progress.phase === 'waiting' && progress.next_check_at ? t('progress.nextCheck', {time:new Date(progress.next_check_at * 1000).toLocaleTimeString()}) : progress.phase === 'collecting' ? t('progress.sources', {done:progress.sources_done || 0, total:progress.sources_total || 0}) : candidates ? t('progress.remaining', {count:fmt(Math.max(0, candidates - (progress.checked || 0)))}) : t('progress.allQueued');
  if ($('job-detail')) $('job-detail').textContent = job.id ? `${t('job.summary', {action:t(actions.includes(job.action) ? 'action.' + job.action : 'action.fallback'), count:job.targets?.length || 0})}${job.request_profile ? t('job.profile', {profile:profileLabel(job.request_profile)}) : ''}${progress.phase === 'error' ? t('job.seeLog') : ''}` : t('job.idle');
  const logEl = $('log');
  if (logEl) {
    const wasScrolledToBottom = logEl.scrollHeight - logEl.clientHeight <= logEl.scrollTop + 40;
    const rawLog = value.log ? serverLog(value.log) : t('log.empty');
    if (rawLog !== renderLogCache) {
      renderLogCache = rawLog;
      // Cap the work: a scan log can grow to thousands of lines; render the tail only.
      const lines = rawLog.split('\n');
      const visible = lines.length > 600 ? lines.slice(-600).join('\n') : rawLog;
      logEl.innerHTML = formatLogTerminal(visible);
    }
    if (value.running && wasScrolledToBottom) {
      logEl.scrollTop = logEl.scrollHeight;
    }
  }

  // Live ticker: real measurement events, never a regex over the log.
  // The log is an aggregate progress text; a line that happens to contain
  // "OK" says nothing about which proxy was measured.
  renderLiveFeed(value);

  const passedCount = progress.passed ?? exportReport.published_passed ?? exportReport.passed ?? exportReport.available ?? 0;
  if ($('nav-count')) {
    $('nav-count').textContent = fmt(passedCount);
    $('nav-count').classList.toggle('has-results', passedCount > 0);
  }
  if ($('live-passed')) {
    animateNumber($('live-passed'), passedCount);
  }
}

function renderSources(report, urls, keys=[], quality={}) {
  const sourceRows = report.sources || [];
  const doneCount = sourceRows.filter(row => row.complete).length;
  const statusEl = $('sources-status');
  if (report.denylist_error) {
    statusEl.className = 'badge fail';
    statusEl.textContent = t('report.denylistError');
  } else if (sourceRows.length) {
    statusEl.className = doneCount === sourceRows.length ? 'badge success' : 'badge subtle';
    statusEl.textContent = t('report.loaded', {done: doneCount, total: sourceRows.length});
  } else {
    statusEl.className = 'badge subtle';
    statusEl.textContent = t('report.none');
  }

  $('source-rows').innerHTML = sourceRows.length ? sourceRows.map(row => {
    const label = row.source ? urls[row.source - 1] || t('report.source', {number:row.source}) : t('report.ownList');
    const stats = quality[row.source ? keys[row.source - 1] : 'local'];
    const working = stats ? `<span class="text-teal font-semibold">${fmt(stats.passed)}</span> <span class="text-muted">/ ${fmt(stats.checked)}</span>` : '—';

    let statusBadge = '';
    if (row.complete) {
      if (row.rows === 0) {
        statusBadge = `<span class="badge status-badge subtle">${esc(t('report.statusEmpty'))}</span>`;
      } else if (row.rows === row.invalid) {
        statusBadge = `<span class="badge status-badge warn"><span class="badge-icon">!</span> ${esc(t('report.statusNoValid'))}</span>`;
      } else if (row.blocked && row.blocked >= row.rows) {
        statusBadge = `<span class="badge status-badge warn"><span class="badge-icon">⊘</span> ${esc(t('report.statusBlocked'))}</span>`;
      } else {
        statusBadge = `<span class="badge status-badge pass"><span class="badge-icon">${typeof pwIcon === 'function' ? pwIcon('check', 12) : '✓'}</span> ${esc(t('report.statusDone'))}</span>`;
      }
    } else {
      // The code is for a report, the reason in words is for the person. Half a code helps nobody.
      const reason = row.error ? serverCodeText(row.error) : '';
      statusBadge = `<span class="badge status-badge fail" title="${esc(row.error || '')}"><span class="badge-icon">${typeof pwIcon === 'function' ? pwIcon('x', 12) : '×'}</span> ${esc(t('report.statusError'))}</span>${
        reason ? `<small class="hint">${esc(reason)}</small>` : ''}`;
    }

    const blockedBadge = (row.blocked && row.blocked > 0)
      ? `<span class="badge status-badge warn">${fmt(row.blocked)}</span>`
      : `<span>0</span>`;

    const rejectedVal = row.invalid > 0
      ? `<span class="text-muted-warn">${fmt(row.invalid)}</span>`
      : `${fmt(0)}`;

    return `<tr>
      <td title="${esc(label)}" class="source-url-cell">${esc(label)}</td>
      <td>${fmt(row.rows)}</td>
      <td>${rejectedVal}</td>
      <td>${blockedBadge}</td>
      <td>${statusBadge}</td>
      <td>${working}</td>
    </tr>`;
  }).join('') : `<tr><td colspan="6" class="empty">${esc(t('report.empty'))}</td></tr>`;
}
