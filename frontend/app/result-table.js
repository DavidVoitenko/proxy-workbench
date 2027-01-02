function renderResults(data) {
  const page = data ? data.rows : [];
  const start = data ? data.offset : 0;
  const total = data ? data.total : 0;
  if ($('result-context')) {
    if (data && data.profile) {
      const targetsList = (data.targets || []).map(target => target.name ? `${target.name} (${target.url})` : target.url).filter(Boolean).join(' + ');
      if (targetsList) {
        $('result-context').textContent = t('results.context', {targets: targetsList, profile: profileLabel(data.request_profile || 'workbench')});
      } else {
        const prof = profileLabel(data.request_profile || 'workbench');
        $('result-context').textContent = lang === 'ru' ? `Профиль: ${prof}` : `Profile: ${prof}`;
      }
    } else {
      $('result-context').textContent = t('results.empty');
    }
  }
  if ($('result-total')) $('result-total').textContent = t('results.total', {count:fmt(total)});
  const curPage = Math.floor(start / resultPageSize) + 1;
  const totalPages = Math.max(1, Math.ceil(total / resultPageSize));
  const badge = $('page-number');
  if (badge) {
    badge.textContent = fmt(curPage) + ' / ' + fmt(totalPages);
    badge.setAttribute('aria-label', t('results.pageStatus',{page:fmt(curPage),pages:fmt(totalPages),total:fmt(total)}));
  }
  updateRankingTools(data);
  renderFreshFile(data, state.export);
  renderResultFilters(data);
  // Country distribution bar
  renderCountryDistribution(data);

  const rowsContainer = $('result-rows');
  if (!rowsContainer) return;

  renderResultRows(rowsContainer, data, page, start);

  // The rows were just rebuilt, so the hidden columns have to be hidden in the
  // new cells too; otherwise the cells slide under the wrong headers.
  applyColumns(resultState.columns);
}

// ---------------------------------------------------------------------------
// Open-network warning banner (#33): shown only when unreachable canary ports
// opened TCP connections during the check, never on a normal network.
// ---------------------------------------------------------------------------
function renderOpenNetworkWarning() {
  const host = $('result-notes');
  if (!host) return;
  let banner = $('open-network-warning');
  const info = (state?.progress?.open_network?.detected ? state.progress.open_network
    : (state?.export?.open_network?.detected ? state.export.open_network : null));
  if (!info) {
    if (banner) {
      banner.hidden = true;
      banner.textContent = '';
    }
    return;
  }
  if (!banner) {
    banner = document.createElement('p');
    banner.id = 'open-network-warning';
    banner.className = 'hint warn';
    banner.dir = 'auto';
    banner.setAttribute('role', 'alert');
    host.prepend(banner);
  }
  banner.textContent = t('openNetwork.warning', {opened: fmt(info.opened || 0), tested: fmt(info.tested || 0)}) +
    ' ' + t('openNetwork.advice');
  banner.hidden = false;
}

if (typeof document !== 'undefined') {
  document.addEventListener('pwb:state', renderOpenNetworkWarning);
  document.addEventListener('pwb:language', renderOpenNetworkWarning);
}

function setupQualityChanges() {
  const panel = $('quality-changes');
  if (!panel) return;
  const days = $('change-days'), collection = $('change-collection'), refresh = $('change-refresh');
  const status = $('change-status'), body = $('change-body'), list = $('change-entries');
  const search = $('change-search'), group = $('change-group'), order = $('change-order');
  const reason = $('change-reason'), threshold = $('change-threshold'), save = $('change-download');
  const range = $('change-range'), summary = $('change-summary');
  const groups = ['regressed','recovered','steady_fail','steady_pass','only_current','only_previous'];
  const size = 20;
  let request = 0, page = null, data = null, matches = [], timer;

  function filters() {
    search.value = reason.value = '';
    order.value = 'change';
    group.value = 'all';
    threshold.value = '100';
    $('change-threshold-box').hidden = true;
  }
  function time(at) {
    return Number.isFinite(at) && at > 0 && at < 8640000000000
      ? new Date(at * 1000).toLocaleString(lang) : '—';
  }
  function cell(check, label) {
    if (!check) return `<div class="change-window"><small>${esc(t(label))}</small>${esc(t('movement.absent'))}</div>`;
    const outcome = check.passed ? t('details.success') : t(checkFailureLabels[check.reason] || 'targetHealth.other');
    const latency = check.passed && Number.isFinite(check.latency_ms) ? ' · ' + ms(fmt(check.latency_ms)) : '';
    return `<div class="change-window"><small>${esc(t(label))}</small>
      ${esc(outcome + latency)}<small>${esc(time(check.at))}</small></div>`;
  }
  function draw(offset = 0) {
    const rows = matches.slice(offset,offset + size);
    page = {rows, limit:size, offset, matched:matches.length};
    displayPageRange('change-',range,page);
    list.innerHTML = rows.map(row => {
      const diff = window.PWBQualityChanges.delta(row);
      const shift = diff === null ? '' : ' · ' + (diff > 0 ? '+' : '') + ms(fmt(diff));
      const tone = row.group === 'regressed' ? 'fail' : row.group === 'recovered' ? 'pass' : 'subtle';
      return `<div class="maint-row"><div class="change-address">
        <code>${esc(row.proxy)}</code>
        <p class="hint"><span class="badge ${tone}">${esc(t('movement.' + row.group) + shift)}</span></p>
        </div>${cell(row.previous,'trend.before')}${cell(row.current,'trend.recent')}</div>`;
    }).join('');
    list.scrollTop = 0;
    save.disabled = !matches.length;
  }
  function apply() {
    clearTimeout(timer);
    if (!data) return;
    const needsLimit = ['slower','faster'].includes(group.value);
    $('change-threshold-box').hidden = !needsLimit;
    if (needsLimit && (!threshold.value || !Number.isFinite(Number(threshold.value)) || Number(threshold.value) < 0)) {
      matches = [];
      draw();
      range.textContent = t('movement.badThreshold');
      return;
    }
    matches = window.PWBQualityChanges.select(data.rows,{q:search.value.trim(),group:group.value,order:order.value,
      reason:reason.value,threshold:Number(threshold.value)});
    draw();
  }
  function render() {
    const {totals,rows} = data;
    const paired = totals.steady_pass + totals.steady_fail + totals.recovered + totals.regressed;
    const counts = groups.map(key => `<span class="imp-counter"><b>${fmt(totals[key])}</b>
      <span>${esc(t('movement.' + key))}</span></span>`).join('');
    summary.innerHTML = `<strong>${esc(t('movement.summary',{count:fmt(rows.length), paired:fmt(paired)}))}</strong>
      <span class="hint">${esc(time(data.previous_start))} → ${esc(time(data.start))} → ${esc(time(data.end))}</span>
      <div class="imp-counters">${counts}</div>`;
    const options = [['all',t('activity.any')], ...[...groups,'slower','faster'].map(key=>[key,t('movement.' + key)])];
    group.innerHTML = options.map(([key,label]) =>
      `<option value="${key}">${esc(label)}${Object.hasOwn(totals,key) ? ' · ' + fmt(totals[key]) : ''}</option>`).join('');
    const codes = new Set(rows.map(row => row.current?.reason || row.previous?.reason));
    reason.innerHTML = `<option value="">${esc(t('fix.any'))}</option>` +
      Object.entries(checkFailureLabels).filter(([key]) => codes.has(key)).map(([key,label]) =>
        `<option value="${key}">${esc(t(label))}</option>`).join('');
    filters();
    apply();
    body.hidden = false;
  }
  function clear() {
    ++request;
    clearTimeout(timer);
    data = page = null;
    matches = [];
    list.innerHTML = summary.innerHTML = '';
    body.hidden = save.disabled = true;
  }
  async function load() {
    clear();
    const seq = request;
    refresh.disabled = true;
    status.textContent = t('activity.loading');
    try {
      const next = await api('/api/quality/changes',{days:Number(days.value),collection:collection.value});
      if (request !== seq || !panel.open) return;
      data = next;
      status.textContent = [next.limited ? t('movement.limited') : '', !next.rows.length ? t('trend.empty') : '']
        .filter(Boolean).join(' ');
      if (next.rows.length) render();
    } catch (error) {
      if (request !== seq || !panel.open) return;
      status.textContent = t(error.code === 'snapshot_unavailable' ? 'viewPair.noSnapshot' : 'movement.failed');
    } finally { if (request === seq) refresh.disabled = false; }
  }

  bindPageControls('change-', () => page, draw);
  $('change-close').onclick = () => panel.close();
  panel.addEventListener('close', () => {
    if (panel.open) return;
    clear();
    search.value = collection.innerHTML = reason.innerHTML = status.textContent = '';
  });
  group.onchange = order.onchange = reason.onchange = threshold.oninput = apply;
  search.oninput = () => {
    clearTimeout(timer);
    page = null;
    list.innerHTML = '';
    save.disabled = true;
    displayPageRange('change-',range,null);
    timer = setTimeout(apply,160);
  };
  search.onkeydown = event => {
    if (event.key === 'Enter' && !event.isComposing) { event.preventDefault(); apply(); }
  };
  $('change-reset').onclick = () => { filters(); apply(); search.focus(); };
  refresh.onclick = days.onchange = collection.onchange = load;
  save.onclick = () => {
    if (panel.open && !save.disabled && matches.length) {
      return saveAsFallback(window.PWBQualityChanges.csv(matches),'quality-changes.csv');
    }
  };
  return period => {
    if (panel.open) return;
    const source = $('result-collection');
    collection.innerHTML = source.innerHTML;
    collection.value = source.value;
    days.value = String([1,7,30].includes(period) ? period : 7);
    panel.showModal();
    panel.scrollTop = 0;
    days.focus();
    return load();
  };
}

const checkFailureLabels = {
  timeout:'targetHealth.timeout', tcp:'targetHealth.connect', dns:'targetHealth.dns', tls:'targetHealth.tls',
  handshake:'diag.stage.handshake', auth:'diag.stage.auth', rate_limit:'targetHealth.rate_limit',
  http3:'targetHealth.http_3xx', http4:'targetHealth.http_4xx', http5:'targetHealth.http_5xx',
  assertion:'targetHealth.assertion', scope:'diag.stage.scope', device_network:'diag.stage.device_network',
  budget:'diag.stage.budget', content:'trend.content', other:'targetHealth.other'
};

function checkPeriod(checks) {
  const values = [], failures = {};
  let passed = 0, streak = 0, longest = 0;
  const change = checks.findIndex(check => check.passed !== checks[0].passed);
  const latest = change < 0 ? checks.length : change;
  for (const check of checks) {
    if (check.passed) {
      ++passed;
      streak = 0;
      if (Number.isFinite(check.latency_ms) && check.latency_ms >= 0) values.push(check.latency_ms);
    } else {
      failures[check.reason] = (failures[check.reason] || 0) + 1;
      longest = Math.max(longest, ++streak);
    }
  }
  values.sort((a,b) => a - b);
  const mid = Math.floor(values.length / 2);
  const median = !values.length ? null : values.length % 2 ? values[mid]
    : values[mid-1] + (values[mid]-values[mid-1])/2;
  return {passed, latest, longest, failures, samples:values.length, median,
    p95:values.length ? values[Math.ceil(values.length * 0.95)-1] : null};
}

function checkLogCsv(checks) {
  const lines = checks.map(row => {
    const reason = row.passed ? '' : Object.hasOwn(checkFailureLabels,row.reason) ? row.reason : 'other';
    const timing = row.passed && Number.isFinite(row.latency_ms) && row.latency_ms >= 0 ? row.latency_ms : '';
    return [new Date(row.checked_at * 1000).toISOString(), row.passed ? 1 : 0, timing, reason].join(',');
  });
  return new Blob([['checked_at_utc,passed,latency_ms,reason', ...lines, ''].join('\r\n')], {type:'text/csv;charset=utf-8'});
}

function checkLogComparison(checks, size) {
  if (!size || checks.length < 2 * size) return `<p class="hint">${esc(t('trend.short'))}</p>`;
  const period = (key, end) => {
    const date = i => new Date(checks[i].checked_at * 1000).toLocaleString(lang);
    return `<th scope="col">${esc(t(key))}<small>${esc(date(end-1))} – ${esc(date(end-size))}</small></th>`;
  };
  const previous = checkPeriod(checks.slice(size, 2 * size));
  const recent = checkPeriod(checks.slice(0, size));
  const percent = n => new Intl.NumberFormat(lang,{style:'percent',maximumFractionDigits:1}).format(n / size);
  const pointDelta = (recent.passed - previous.passed) * 100 / size;
  const signed = n => (n > 0 ? '+' : '') + fmt(n);
  const number = n => Number.isFinite(n) ? fmt(n) : '—';
  const line = (key, a, b, text = number, delta = signed) => {
    const diff = Number.isFinite(a) && Number.isFinite(b) ? delta(b-a) : '—';
    return `<tr><th scope="row">${esc(t(key))}</th><td>${esc(text(a))}</td><td>${esc(text(b))}</td><td>${esc(diff)}</td></tr>`;
  };
  const causes = Object.keys(checkFailureLabels).filter(key => previous.failures[key] || recent.failures[key]);
  const changes = causes.map(key => line(checkFailureLabels[key],previous.failures[key] || 0,recent.failures[key] || 0)).join('');
  return `<table class="imp-table"><thead><tr>
    <th>${esc(t('viewPair.metric'))}</th>${period('trend.before',size*2)}
    ${period('trend.recent',size)}<th>${esc(t('trend.change'))}</th>
    </tr></thead><tbody>
    ${line('trend.passRate',previous.passed,recent.passed,percent,() => t('trend.delta',{value:signed(pointDelta)}))}
    ${line('trend.passCount',previous.passed,recent.passed)}
    ${line('trend.measured',previous.samples,recent.samples)}
    ${line('viewPair.median',previous.median,recent.median)}
    ${line('viewPair.p95',previous.p95,recent.p95)}
    ${line('trend.longest',previous.longest,recent.longest)}
    ${changes ? `<tr><th colspan="4">${esc(t('trend.causes'))}</th></tr>${changes}` : ''}
    </tbody></table>`;
}

function setupCheckLog() {
  const panel = $('check-log');
  if (!panel) return;
  const status = $('check-log-status'), body = $('check-log-body'), retry = $('check-log-retry');
  const filter = $('check-log-filter'), size = $('check-log-window'), save = $('check-log-download');
  const table = $('check-log-entries'), prev = $('check-log-prev'), next = $('check-log-next');
  const pageSize = 10;
  let seq = 0, checks = [], page = 0, selected = null, matches = [];

  function drawPage() {
    const start = page * pageSize;
    const visible = matches.slice(start,start + pageSize);
    prev.disabled = page === 0;
    next.disabled = start + pageSize >= matches.length;
    $('check-log-range').textContent = visible.length ? t('fix.range',
      {start:fmt(start + 1),end:fmt(start + visible.length),count:fmt(matches.length)}) : t('fix.none');
    table.innerHTML = visible.length ? `<table class="imp-table"><thead><tr>
      <th>${esc(t('col.time'))}</th><th>${esc(t('col.result'))}</th><th>${esc(t('col.latency'))}</th>
      </tr></thead><tbody>${visible.map(row => `<tr>
      <td>${esc(new Date(row.checked_at * 1000).toLocaleString(lang))}</td>
      <td>${esc(t(row.passed ? 'details.success' : 'measure.failed'))}
        ${row.passed ? '' : `<small>${esc(t(checkFailureLabels[row.reason]))}</small>`}</td>
      <td>${row.latency_ms == null ? '—' : esc(ms(fmt(row.latency_ms)))}</td>
      </tr>`).join('')}</tbody></table>` : '';
    table.scrollTop = 0;
  }

  function applyFilter() {
    const value = filter.value;
    matches = value === 'all' ? checks : checks.filter(row =>
      value === 'passed' ? row.passed : value === 'failed' ? !row.passed : row.reason === value);
    page = 0;
    save.disabled = !matches.length;
    save.textContent = t('trend.download', {count:fmt(matches.length)});
    drawPage();
  }

  function compare() {
    $('check-log-compare').innerHTML = checkLogComparison(checks,Number(size.value));
  }

  function display(data) {
    checks = data.checks;
    const messages = [];
    if (!checks.length) messages.push(t('trend.empty'));
    if (data.has_more) messages.push(t('trend.more'));
    if (data.limited) messages.push(t('trend.limited'));
    status.textContent = messages.join(' ');
    if (!checks.length) return;
    const stats = checkPeriod(checks);
    const date = row => new Date(row.checked_at * 1000).toLocaleString(lang);
    const range = date(checks[checks.length-1]) + ' – ' + date(checks[0]);
    const total = t('details.passedRatio',{passed:fmt(stats.passed),total:fmt(checks.length)});
    const streak = t(checks[0].passed ? 'trend.successRun' : 'trend.failureRun', {count:fmt(stats.latest)});
    $('check-log-summary').innerHTML = `<strong>${esc(total)} · ${esc(streak)}</strong>
      <span class="hint">${esc(range)}</span>`;
    for (const option of size.options) option.disabled = Number(option.value) * 2 > checks.length;
    $('check-log-size').hidden = checks.length < 10;
    size.value = checks.length >= 20 ? '10' : '5';
    compare();
    const options = [['all',t('activity.any'),checks.length],['passed',t('details.success'),stats.passed],
      ['failed',t('measure.failed'),checks.length - stats.passed]];
    for (const [key,label] of Object.entries(checkFailureLabels)) {
      if (stats.failures[key]) options.push([key,t(label),stats.failures[key]]);
    }
    filter.innerHTML = options.map(([key,label,n]) =>
      `<option value="${key}">${esc(label)} · ${fmt(n)}</option>`).join('');
    filter.value = 'all';
    applyFilter();
    body.hidden = false;
  }

  async function load() {
    if (!selected || !panel.open) return;
    const request = ++seq;
    body.hidden = retry.hidden = save.disabled = true;
    checks = matches = [];
    status.textContent = t('activity.loading');
    try {
      const data = await api('/api/result-history',selected);
      if (request === seq && panel.open) display(data);
    } catch (error) {
      if (request !== seq || !panel.open) return;
      const stale = error.code === 'measurement_changed' || error.status === 409;
      status.textContent = t(stale ? 'measure.changed' : 'trend.failed');
      retry.hidden = stale;
    }
  }

  $('check-log-close').onclick = () => panel.close();
  retry.onclick = load;
  size.onchange = compare;
  filter.onchange = applyFilter;
  prev.onclick = () => { if (!prev.disabled) { --page; drawPage(); } };
  next.onclick = () => { if (!next.disabled) { ++page; drawPage(); } };
  save.onclick = () => {
    if (panel.open && !save.disabled && matches.length) return saveAsFallback(checkLogCsv(matches),'measurement-history.csv');
  };
  panel.addEventListener('close', () => {
    if (panel.open) return;
    ++seq;
    selected = null;
    checks = matches = [];
    body.hidden = true;
    $('check-log-address').textContent = status.textContent = table.innerHTML = filter.innerHTML = '';
    $('check-log-summary').innerHTML = $('check-log-compare').innerHTML = '';
  });
  return row => {
    if (panel.open || !row?.detail_token) return;
    selected = {proxy:row.proxy,detail_token:row.detail_token};
    $('check-log-address').textContent = row.proxy;
    panel.showModal();
    panel.scrollTop = 0;
    return load();
  };
}

let pendingLoadResults = false;
let resultRevision = 0;

const resultPageSize = 50;

function setupResultPages() {
  const jump = $('result-page-jump'), input = $('result-page-input'), error = $('result-page-error');
  if (!jump || !input || !error) return;

  function clearError() {
    input.setAttribute('aria-invalid','false');
    error.hidden = true;
    error.textContent = '';
  }
  function navigate(number) {
    if (resultState.loading || !resultData || !resultData.total) return;
    const pages = Math.ceil(resultData.total / resultPageSize);
    if (!Number.isSafeInteger(number) || number < 1 || number > pages) {
      input.setAttribute('aria-invalid','true');
      error.textContent = t('results.pageInvalid',{pages:fmt(pages)});
      error.hidden = false;
      input.focus();
      input.select();
      return;
    }
    clearError();
    input.value = '';
    const target = (number - 1) * resultPageSize;
    if (target === resultData.offset) return;
    offset = target;
    return loadResults({pageChange:true});
  }
  input.oninput = clearError;
  input.onkeydown = event => {
    if (event.key === 'Escape') {
      event.preventDefault();
      input.value = '';
      clearError();
    }
  };
  jump.onsubmit = event => {
    event.preventDefault();
    const text = input.value.trim();
    return navigate(/^\d+$/.test(text) ? Number(text) : NaN);
  };
  $('result-first').onclick = () => navigate(1);
  $('prev').onclick = () => navigate(Math.floor(offset / resultPageSize));
  $('next').onclick = () => navigate(Math.floor(offset / resultPageSize) + 2);
  $('result-last').onclick = () => navigate(Math.ceil((resultData?.total || 0) / resultPageSize));
}

function syncResultPages(loading) {
  const total = resultData?.total || 0;
  const start = resultData?.offset || 0;
  const single = total <= resultPageSize;
  for (const id of ['result-first','prev']) if ($(id)) $(id).disabled = loading || !start;
  for (const id of ['result-last','next']) if ($(id)) $(id).disabled = loading || start + resultPageSize >= total;
  if ($('result-page-go')) $('result-page-go').disabled = loading || single;
  const input = $('result-page-input');
  if (!input) return;
  input.disabled = loading || single;
  if (loading) return;
  $('result-page-jump').hidden = single;
  $('result-page-error').hidden = true;
  $('result-page-error').textContent = '';
  input.setAttribute('aria-invalid','false');
  input.value = '';
  input.placeholder = String(Math.floor(start / resultPageSize) + 1);
}

function setResultsLoading(loading) {
  resultState.loading = loading;
  if (loading && $('target-health-dialog')?.open) $('target-health-dialog').dispatchEvent(new Event('resultschange'));
  const table = $('result-table');
  if (table) {
    table.inert = loading;
    table.setAttribute('aria-busy', String(loading));
  }
  for (const id of ['selection-action-bar', 'copy-page', 'matrix-body', 'country-distribution-card',
                    'result-filter-summary', 'result-filter-help', 'result-read-warning', 'fresh-file', 'ranking-tools']) {
    if ($(id)) $(id).inert = loading || !resultData;
  }
  if ($('refresh-results')) $('refresh-results').disabled = loading;
  syncResultPages(loading);
}

function scheduleResults() {
  // A response for the old input can arrive during the debounce interval.
  ++resultRevision;
  pendingLoadResults = false;
  setResultsLoading(true);
  offset = 0;
  clearTimeout(searchTimer);
  searchTimer = setTimeout(loadResults, 150);
}

async function loadResults({pageChange = false} = {}) {
  clearTimeout(searchTimer);
  const revision = ++resultRevision;
  if (resultBusy) {
    pendingLoadResults = true;
    return;
  }
  resultBusy = true;
  pendingLoadResults = false;
  setResultsLoading(true);
  try {
    const params = {...resultQuery(), regions: '1', explain: '1', fresh_file: '1', detail_tokens:'1'};
    const matrix = $('matrix-panel');
    if (matrix && !matrix.classList.contains('hidden')) {
      params.matrix = '1';
      $('matrix-body').textContent = '…';
      $('matrix-note').textContent = '';
    }
    // Never place a note search or private tag in the URL or browser history.
    const requestPage = () => params.mark || params.tag || params.note_q
      ? api('/api/results/query', {query:params})
      : api('/api/results?' + new URLSearchParams(params));
    let data = await requestPage();
    if (revision !== resultRevision) return;
    if (params.offset && params.offset >= data.total) {
      // Only a current response may correct the page. A zero total needs no retry.
      params.offset = Math.max(0, Math.floor((data.total - 1) / resultPageSize) * resultPageSize);
      if (data.total > 0) {
        data = await requestPage();
        if (revision !== resultRevision) return;
      }
    }
    offset = data.total ? params.offset : 0;
    resultTargets = data.targets || [];
    const wrapper = $('result-table')?.parentElement;
    if (wrapper && resultData?.offset !== offset) wrapper.scrollTop = 0;
    const stableNotice = $('result-stability-notice');
    if (stableNotice) {
      stableNotice.hidden = !params.stable_only;
      stableNotice.textContent = !params.stable_only ? '' :
        t(data.published ? 'workspace.stability.criteria' : 'workspace.stability.publishedOnly');
    }
    const networkNotice = $('network-type-notice');
    if (networkNotice) {
      const state = data.network_facts?.state;
      networkNotice.hidden = !params.network_type || state === 'ready';
      networkNotice.textContent = networkNotice.hidden ? '' :
        uiLabel(state === 'error' ? 'comparison.badFacts' : 'comparison.filterNoFacts');
    }
    resultData = {...data, offset};
    resultState.digest = data.scope_digest || '';
    syncSelectionScope(resultState.digest);
    renderViewTabs(data);
    renderResults(resultData);
    if (pageChange && wrapper) wrapper.scrollIntoView({block:'nearest',inline:'nearest'});
    if (params.matrix && !matrix.classList.contains('hidden')) renderMatrix(resultData);
  } catch (error) {
    if (revision !== resultRevision) return;
    resultData = null;
    resultTargets = [];
    resultState.digest = '';
    renderCountryDistribution(null);
    for (const id of ['result-filter-summary','result-filter-help','fresh-file','network-type-notice','result-stability-notice']) {
      if ($(id)) $(id).hidden = true;
    }
    for (const id of ['result-total', 'page-number', 'result-context', 'matrix-note']) {
      if ($(id)) $(id).textContent = '';
    }
    toast(error.message, true);
    renderResultsError(error);
    if ($('matrix-body')) $('matrix-body').textContent = error.message;
  } finally {
    resultBusy = false;
    if (pendingLoadResults) loadResults();
    else if (revision === resultRevision) setResultsLoading(false);
  }
}

function renderCheckHistory(row) {
  const recent = row.recent_checks || [];
  const passed = recent.filter(check => check.passed);
  const times = passed.map(check => check.latency_ms).filter(Number.isFinite).sort((a, b) => a - b);
  const mid = Math.floor(times.length / 2);
  const median = !times.length ? null : times.length % 2 ? times[mid] : (times[mid - 1] + times[mid]) / 2;
  const time = stamp => Number.isFinite(stamp) && stamp > 0 && stamp < 8640000000000
    ? new Date(stamp * 1000).toLocaleString(lang) : '—';
  const last = row.history?.last_ok ?? passed[0]?.checked_at;
  const stat = (label, value) => `<div class="rep-stat-col">
    <span class="rep-stat-label">${esc(t(label))}</span><strong>${esc(value)}</strong></div>`;
  const stability = row.stability;
  const measured = (passed, checks) => Number.isSafeInteger(checks) && checks > 0 &&
    Number.isSafeInteger(passed) && passed >= 0 && passed <= checks ? fmt(passed) + ' / ' + fmt(checks) : '—';
  const average = (value, count) => Number.isFinite(value) && value >= 0 && Number.isSafeInteger(count) && count > 0
    ? t('workspace.stability.measured', {time:t('unit.ms', {value:fmt(value)}), count:fmt(count)}) : '—';
  const score = stability?.score;
  const confirmed = Number.isInteger(score) && score >= 0 && score <= 100;
  const summary = row.stability === undefined ? '' : `
    <h3>${esc(t('workspace.stability.title'))}</h3>
    ${confirmed ? `<div class="reputation-card-grid">
      ${stat('workspace.stability.day', measured(stability.passed_24h, stability.checks_24h))}
      ${stat('workspace.stability.week', measured(stability.passed_7d, stability.checks_7d))}
      ${stat('workspace.stability.averageDay', average(stability.avg_latency_ms_24h, stability.latency_samples_24h))}
      ${stat('workspace.stability.averageWeek', average(stability.avg_latency_ms_7d, stability.latency_samples_7d))}
      ${stat('workspace.personal.firstSeen', time(row.first_seen_in_collection))}
      ${stat('workspace.stability.first', time(stability.first_seen))}
      ${stat('workspace.stability.last', time(stability.last_ok))}
      ${stat('workspace.stability.streak', Number.isSafeInteger(stability.failure_streak) && stability.failure_streak >= 0
        ? fmt(stability.failure_streak) : '—')}
      ${stat('workspace.stability.score', fmt(score) + ' (' + measured(stability.recent_passed, stability.recent_checks) + ')')}
    </div>` : ''}
    <p class="hint">${esc(t(confirmed ? 'workspace.stability.hint' : 'workspace.stability.empty'))}</p>
    ${typeof stability?.stable === 'boolean' ? `<p class="hint">${esc(t(stability.stable
      ? 'workspace.stability.meetsFilter' : 'workspace.stability.belowFilter'))}</p>` : ''}
    ${stability?.limited ? `<p class="hint">${esc(t('workspace.stability.partial'))}</p>` : ''}`;
  const ratio = t('details.passedRatio', {passed:fmt(passed.length), total:fmt(recent.length)});
  const timeline = recent.slice().reverse().map(check =>
    `<span class="${check.passed ? 'is-pass' : 'is-fail'}">${check.passed ? '✓' : '×'}</span>`).join('');
  const checks = recent.map(check => `<tr>
    <td>${esc(time(check.checked_at))}</td>
    <td><span class="badge ${check.passed ? 'pass' : 'fail'}">${esc(t(check.passed ? 'details.success' : 'view.failed'))}</span></td>
    <td>${latencyBadge(check.latency_ms)}</td>
  </tr>`).join('');
  return `<section class="detail-reputation-card check-history">
    <div class="reputation-card-grid">
      ${stat('col.uptime', checkRatio(row.history))}
      ${stat('details.lastPass', time(last))}
    </div>
    ${summary}
    ${row.detail_token ? `<button type="button" class="button light chip" id="check-log-open">${esc(t('trend.open'))}</button>` : ''}
    ${recent.length ? `<details>
      <summary>${esc(t('details.recent'))} · ${esc(ratio)}
        <span class="check-history-strip" aria-hidden="true">${timeline}</span>
      </summary>
      ${median !== null ? stat('details.median', ms(fmt(median))) : ''}
      <p class="hint">${esc(t('details.timeline'))}</p>
      <div class="table-wrap"><table class="matrix-table" aria-label="${esc(t('details.recent'))}">
        <thead><tr><th scope="col">${esc(t('col.time'))}</th><th scope="col">${esc(t('col.result'))}</th>
          <th scope="col">${esc(t('col.latency'))}</th></tr></thead>
        <tbody>${checks}</tbody>
      </table></div>
    </details>` : `<p class="hint">${esc(t('cat.noHistory'))}</p>`}
  </section>`;
}
