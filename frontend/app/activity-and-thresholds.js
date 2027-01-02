async function currentSettingsPayload() {
  try {
    return await api('/api/settings');
  } catch {
    return undefined;
  }
}

let historyBusy = false;
let recentActions = [];
const activity = {rows:[], page:0, reverse:false, seq:0, loading:false, review:null};
const activityFilters = ['activity-search','activity-category','activity-state','activity-period'];

function actionInfo(item) {
  const operation = String(item.summary || '').split(':', 1)[0];
  const options = {
    import:['activity.import','import'], edit:['activity.edit','edit'],
    favorite:['results.favorite','star'], unfavorite:['results.unfavorite','star'],
    note:['results.note','note'], tag:['results.tag','tag'], untag:['results.untag','tag'],
    exclude:['results.exclude','exclusion'], include:['results.include','exclusion'],
    denylist:['identity.denylist','exclusion'], recheck:['action.recheck','job'], export:['action.export','job']
  };
  const [label, category] = Object.hasOwn(options, operation) ? options[operation] : ['activity.other','other'];
  const count = Number.isSafeInteger(item.count) ? ' · ' + fmt(item.count) : '';
  const status = item.undone ? 'undone' : item.recoverable ? 'review' : 'record';
  const date = Number.isFinite(item.at) && item.at > 0 && item.at < 8640000000000
    ? new Date(item.at * 1000).toLocaleString(lang) : '—';
  return {title:t(label) + count, category, status, date};
}

function renderActionHistory(items) {
  const list = $('history-list');
  const last = $('history-undo-last');
  if (!list || !last) return;
  recentActions = (items || []).filter(item => item && item.id).slice(0, 10);
  const signature = JSON.stringify([wordsNow(), historyBusy, recentActions]);
  if (list._historySignature === signature) return;
  list._historySignature = signature;
  const latest = recentActions.find(item => item.recoverable && !item.undone);
  last.disabled = historyBusy || !latest;
  last.onclick = latest ? () => reviewUndo(latest) : null;
  const markup = recentActions.map(item => {
    const {title, status, date} = actionInfo(item);
    const text = item.undone ? t('results.undone', {summary:title}) : title;
    const undo = status === 'review' ? `<button type="button" class="button text chip history-undo"
      data-undo="${esc(item.id)}" ${historyBusy ? 'disabled' : ''}>${esc(t('activity.preview'))}</button>` : '';
    return `<div class="history-item" data-history-id="${esc(item.id)}" title="${esc(date)}"><span>${esc(text)}</span>${undo}</div>`;
  }).join('');
  list.innerHTML = markup;
  list.querySelectorAll('[data-undo]').forEach(button => {
    button.onclick = () => reviewUndo(recentActions.find(item => item.id === button.dataset.undo));
  });
}

function pushHistory(entry) {
  if (entry) renderActionHistory([entry, ...recentActions.filter(item => item.id !== entry.id)]);
}

function renderActivityPage() {
  const list = $('activity-entries');
  const words = $('activity-search').value.trim().toLocaleLowerCase().split(/\s+/);
  const category = $('activity-category').value, status = $('activity-state').value;
  const days = Number($('activity-period').value);
  const now = Date.now() / 1000;
  const rows = activity.rows.filter(row => {
    const info = row.info;
    if (category && info.category !== category || status && info.status !== status) return false;
    if (days && !(row.item.at <= now && row.item.at >= now - days * 86400)) return false;
    const haystack = [info.title, info.date, t('activity.' + info.status)].join(' ').toLocaleLowerCase();
    return words.every(word => haystack.includes(word));
  });
  if (activity.reverse) rows.reverse();
  const size = 8;
  activity.page = Math.min(Math.max(0, activity.page), Math.max(0, Math.ceil(rows.length / size) - 1));
  const start = activity.page * size;
  const page = rows.slice(start, start + size);
  $('activity-prev').disabled = start === 0;
  $('activity-next').disabled = start + size >= rows.length;
  $('activity-order').textContent = t(activity.reverse ? 'activity.oldest' : 'activity.newest');
  $('activity-count').textContent = activity.loading ? t('activity.loading')
    : activity.error ? t('activity.failed')
    : !rows.length ? t(activity.rows.length ? 'activity.filtered' : 'activity.empty')
    : t('activity.range', {start:fmt(start + 1), end:fmt(start + page.length),
        count:fmt(rows.length), total:fmt(activity.rows.length)});
  list.innerHTML = page.map(({info}, index) =>
    `<div class="maint-row"><div class="activity-description"><strong>${esc(info.title)}</strong>
      <time>${esc(info.date)}</time></div><span class="hint">${esc(t('activity.' + info.status))}</span>
      ${info.status === 'review' ? `<button type="button" class="button light chip" data-review="${index}">${esc(t('activity.preview'))}</button>` : ''}
    </div>`).join('');
  list.scrollTop = 0;
  list.querySelectorAll('[data-review]').forEach(button => {
    button.onclick = () => reviewUndo(page[Number(button.dataset.review)].item, true);
  });
}

async function loadActivityPage() {
  const seq = ++activity.seq;
  activity.review = null;
  activity.loading = true;
  activity.rows = [];
  $('activity-feedback').hidden = true;
  $('activity-preview').hidden = true;
  $('activity-browse').hidden = false;
  $('activity-refresh').disabled = true;
  $('activity-title').textContent = t('activity.title');
  renderActivityPage();
  try {
    const data = await api('/api/history?limit=50');
    if (seq !== activity.seq) return;
    activity.rows = data.entries.map(item => ({item, info:actionInfo(item)}));
    activity.error = false;
  } catch {
    if (seq === activity.seq) activity.error = true;
  } finally {
    if (seq === activity.seq) {
      activity.loading = false;
      $('activity-refresh').disabled = false;
      renderActivityPage();
    }
  }
}

function showUndoPhase(key, effects = null) {
  const ready = key === 'ready';
  $('activity-confirm').disabled = !ready;
  $('activity-confirm').hidden = !ready;
  $('activity-close').disabled = $('activity-back').disabled = historyBusy;
  $('activity-retry').hidden = !['conflict','changed','failed'].includes(key);
  $('activity-status').textContent = t('activity.' + key);
  $('activity-effects').innerHTML = !effects ? '' : [
    'addresses','favorites_added','favorites_removed','tags_added','tags_removed',
    'notes_restored','notes_cleared','exclusions_added','exclusions_removed','denylist_removed'
  ].filter(k => Number.isSafeInteger(effects[k]) && effects[k] > 0).map(k =>
    `<div class="maint-row"><span>${esc(t('activity.' + k))}</span><strong>${fmt(effects[k])}</strong></div>`
  ).join('');
}

async function reviewUndo(item, fromList = false) {
  if (!item || historyBusy || !item.recoverable || item.undone || activity.review?.busy) return;
  const dialog = $('activity-dialog');
  const current = activity.review = {item, fromList, busy:true, token:null};
  const seq = ++activity.seq;
  const info = actionInfo(item);
  $('activity-title').textContent = t('activity.previewTitle');
  $('activity-browse').hidden = true;
  $('activity-preview').hidden = false;
  $('activity-target').textContent = info.title + ' · ' + info.date;
  $('activity-back').textContent = t(fromList ? 'activity.back' : 'common.cancel');
  showUndoPhase('loading');
  if (!dialog.open) dialog.showModal();
  $('activity-back').focus();
  try {
    const response = await api('/api/history/undo-preview', {id:item.id});
    if (seq !== activity.seq || !dialog.open) return;
    if (response.id === item.id && response.allowed && response.reason === 'ready' && response.preview_token) {
      current.token = response.preview_token;
      showUndoPhase('ready', response.counts);
    } else {
      showUndoPhase(['conflict','legacy','unavailable','undone'].includes(response.reason) ? response.reason : 'failed');
    }
  } catch {
    if (seq === activity.seq) showUndoPhase('failed');
  } finally { current.busy = false; }
}

async function confirmHistoryUndo() {
  const current = activity.review;
  if (!current?.token || current.busy || historyBusy || !$('activity-dialog').open) return;
  const {item, token, fromList} = current;
  current.token = null;
  historyBusy = true;
  showUndoPhase('saving');
  renderActionHistory(recentActions);
  try {
    const result = await api('/api/history/undo', {id:item.id, preview_token:token});
    if (result.undone !== item.id) throw new Error();
    if (result.kind === 'denylist') await syncRowDenylist();
    recentActions = recentActions.map(entry => entry.id === item.id ? {...entry, undone:true} : entry);
    const message = t('results.undone', {summary:actionInfo(item).title});
    loadResults();
    if (fromList) {
      await loadActivityPage();
      $('activity-feedback').textContent = message;
      $('activity-feedback').hidden = false;
      $('activity-search').focus();
    } else {
      $('activity-dialog').close();
      toast(message);
    }
  } catch (error) {
    showUndoPhase(error.status === 409 ? 'changed' : 'failed');
  } finally {
    historyBusy = false;
    $('activity-close').disabled = $('activity-back').disabled = false;
    renderActionHistory(recentActions);
  }
}

function setupActionLog() {
  const dialog = $('activity-dialog');
  if (!dialog) return;
  const reset = () => {
    for (const id of activityFilters) $(id).value = '';
    activity.page = 0;
    activity.reverse = false;
  };
  $('activity-open').onclick = () => {
    if (dialog.open) return;
    reset();
    const pending = loadActivityPage();
    dialog.showModal();
    $('activity-search').focus();
    return pending;
  };
  $('activity-refresh').onclick = loadActivityPage;
  $('activity-close').onclick = () => { if (!historyBusy) dialog.close(); };
  $('activity-back').onclick = () => {
    if (historyBusy) return;
    if (!activity.review?.fromList) { dialog.close(); return; }
    ++activity.seq;
    activity.review = null;
    $('activity-preview').hidden = true;
    $('activity-browse').hidden = false;
    $('activity-search').focus();
  };
  $('activity-retry').onclick = () => reviewUndo(activity.review?.item, activity.review?.fromList);
  $('activity-confirm').onclick = confirmHistoryUndo;
  $('activity-clear').onclick = () => { reset(); renderActivityPage(); };
  $('activity-order').onclick = () => { activity.reverse = !activity.reverse; activity.page = 0; renderActivityPage(); };
  $('activity-prev').onclick = () => { activity.page--; renderActivityPage(); };
  $('activity-next').onclick = () => { activity.page++; renderActivityPage(); };
  for (const id of activityFilters) {
    $(id)[id === 'activity-search' ? 'oninput' : 'onchange'] = () => { activity.page = 0; renderActivityPage(); };
  }
  dialog.addEventListener('cancel', event => { if (historyBusy) event.preventDefault(); });
  dialog.addEventListener('close', () => {
    if (dialog.open) return;
    ++activity.seq;
    activity.review = null;
    activity.rows = [];
    $('activity-effects').innerHTML = $('activity-entries').innerHTML = '';
  });
}

const healthReasons = ['rate_limit','proxy_auth','http_5xx','http_4xx','http_3xx','timeout','dns','tls','connect','assertion','response_limit','other'];
const healthBuckets = ['passed_rows','mixed_rows','failed_rows','skipped_rows','missing_rows'];

function targetHealthCsv(data) {
  // Stable service numbers are enough to correlate with the local report.
  // Never include names, URLs, query text or individual error messages.
  const metrics = ['attempts','successes',...healthBuckets,'comparable','isolated'];
  const header = ['service','mode','rows','addresses','aborted_rows','invalid_samples',...metrics,'signal',...healthReasons];
  const count = value => Number.isSafeInteger(value) && value >= 0 ? value : '';
  const lines = data.targets.map(row => [
    count(row.target + 1), data.mode === 'all' ? 'all' : 'view', count(data.rows), count(data.addresses),
    count(data.aborted_rows), count(data.invalid_samples), ...metrics.map(key => count(row[key])),
    row.signal ? 1 : 0, ...healthReasons.map(key => count(row.reasons[key] ?? 0))
  ].join(','));
  return new Blob([[header.join(','),...lines,''].join('\r\n')], {type:'text/csv;charset=utf-8'});
}

function targetHealthDetails(row, targets, expanded) {
  const name = targets[row.target]?.name;
  const label = t('targetHealth.service', {number:fmt(row.target + 1)}) + (name ? ' · ' + name : '');
  const ratio = (count, total) => t('targetHealth.ratio', {count:fmt(count), total:fmt(total)});
  const success = row.attempts ? t('targetHealth.requests', {ratio:ratio(row.successes, row.attempts),
    percent:new Intl.NumberFormat(lang,{style:'percent',maximumFractionDigits:1}).format(row.successes / row.attempts)})
    : t('targetHealth.unmeasured');
  const message = row.signal ? 'signal' : !row.attempts ? 'notTested'
    : row.successes === row.attempts ? 'success' : row.comparable < 5 ? 'notEnough' : 'review';
  const descriptor = row.comparable ? t('targetHealth.isolated', {ratio:ratio(row.isolated, row.comparable)})
    : t('targetHealth.noPeers');
  const line = (key,n) => `<div class="maint-row"><button type="button" aria-haspopup="dialog"
      data-issues-target="${row.target}" data-issues-reason="${key}">${esc(t('targetHealth.' + key))}</button>
      <strong>${fmt(n)}</strong></div>`;
  const hasIssues = row.failed_rows || row.mixed_rows || row.missing_rows || row.skipped_rows;
  const reasons = healthReasons.filter(k => row.reasons[k] > 0).sort((a,b) => row.reasons[b] - row.reasons[a]);
  const top = reasons[0];
  const advice = top && (['rate_limit','proxy_auth','http_5xx','assertion','response_limit','tls','dns'].includes(top) ? top
    : ['http_4xx','http_3xx'].includes(top) ? 'status' : 'transport');
  return `<details data-service-index="${row.target}" ${expanded ? 'open' : ''}>
    <summary><strong>${esc(label)}</strong>
      <span class="badge ${row.signal ? 'warn' : 'subtle'}">${esc(t('targetHealth.' + message))}</span>
      <span class="hint">${esc(success)}</span></summary>
    <p>${esc(descriptor)}</p>
    <div class="imp-counters">${healthBuckets.map(key =>
      `<span class="imp-counter"><b>${fmt(row[key])}</b><span>${esc(t('targetHealth.' + key))}</span></span>`).join('')}</div>
    ${top ? `<p class="hint">${esc(t('targetHealth.reasons'))}</p>
      <div class="maint-list">${reasons.map(key => line(key,row.reasons[key])).join('')}</div>
      <p class="hint">${esc(t('targetHealth.tip.' + advice))}</p>` : ''}
    ${hasIssues ? `<button type="button" class="button light chip" data-issues-target="${row.target}"
      aria-haspopup="dialog" aria-controls="target-issues-dialog">${esc(t('targetIssues.open'))}</button>` : ''}
    </details>`;
}

function setupThresholdExplorer() {
  const panel = $('threshold-explorer'), slider = $('threshold-range'), save = $('threshold-save');
  const down = $('threshold-down'), up = $('threshold-up'), reset = $('threshold-reset');
  const levels = $('threshold-levels'), table = $('threshold-targets');
  let sample = null, services = [];

  function clear() {
    sample = null;
    services = [];
    panel.hidden = save.disabled = true;
    levels.innerHTML = table.innerHTML = $('threshold-result').innerHTML = '';
  }

  function tableOf(rows, label, caption) {
    const headers = [caption,'limits.passed','limits.failed','limits.unknown'];
    return `<table class="imp-table"><thead><tr>${headers.map(key =>
      `<th scope="col">${esc(t(key))}</th>`).join('')}</tr></thead><tbody>${rows.map(item =>
      `<tr><th scope="row">${esc(label(item))}</th><td>${fmt(item.passed)}</td>
        <td>${fmt(item.failed)}</td><td>${fmt(item.unknown)}</td></tr>`).join('')}</tbody></table>`;
  }

  function select(value) {
    if (!sample) return;
    const k = Math.max(1,Math.min(sample.attempts,value));
    const level = sample.levels[k-1];
    slider.value = String(k);
    slider.disabled = sample.attempts === 1;
    down.disabled = k === 1;
    up.disabled = k === sample.attempts;
    reset.disabled = k === sample.required;
    const threshold = t('limits.value',{k:fmt(k),n:fmt(sample.attempts)});
    $('threshold-value').textContent = threshold;
    slider.setAttribute('aria-valuetext',threshold);
    const counts = ['passed','failed','unknown'].map(key =>
      `<span class="imp-counter"><b>${fmt(level[key])}</b><span>${esc(t('limits.'+key))}</span></span>`).join('');
    const change = k === sample.required ? t('limits.current')
      : t(k < sample.required ? 'limits.gained' : 'limits.lost',
        {count:fmt(k < sample.required ? level.gained : level.lost),base:fmt(sample.required),n:fmt(sample.attempts)});
    $('threshold-result').innerHTML = `<div class="imp-counters">${counts}</div><strong>${esc(change)}</strong>`;
    table.innerHTML = tableOf(window.PWBThresholds.bottlenecks(level), item => {
      const label = services[item.target]?.name;
      return t('targetHealth.service',{number:item.target+1}) + (label ? ' · ' + label : '');
    },'limits.service');
    levels.querySelectorAll('[data-threshold]').forEach(button => {
      button.disabled = Number(button.dataset.threshold) === k;
    });
  }

  function render(data, targets) {
    const review = data.thresholds;
    panel.hidden = false;
    $('threshold-unavailable').hidden = !!review;
    $('threshold-controls').hidden = !review;
    if (!review) return;
    const relevant = window.PWBThresholds.transitions(review);
    sample = review;
    services = targets;
    slider.max = String(review.attempts);
    $('threshold-evidence').textContent = t('limits.evidence',{complete:fmt(review.complete),
      partial:fmt(review.partial),empty:fmt(review.empty)});
    $('threshold-missing').textContent = review.invalid || review.unnumbered
      ? t('limits.omitted',{invalid:fmt(review.invalid),unnumbered:fmt(review.unnumbered)}) : '';
    levels.innerHTML = tableOf(relevant, item => t('limits.short',{k:item.required,n:review.attempts}),'limits.required');
    const cells = levels.querySelectorAll('tbody th');
    cells.forEach((cell,index) => {
      const value = relevant[index].required;
      cell.innerHTML = `<button type="button" class="button light chip" data-threshold="${value}">${esc(cell.textContent)}</button>`;
      cell.querySelector('button').onclick = () => select(value);
    });
    levels.scrollTop = 0;
    save.disabled = false;
    select(review.required);
  }

  slider.oninput = () => select(Number(slider.value));
  down.onclick = () => select(Number(slider.value) - 1);
  up.onclick = () => select(Number(slider.value) + 1);
  reset.onclick = () => { if (sample) select(sample.required); };
  save.onclick = () => {
    if (!sample || save.disabled) return;
    return saveAsFallback(window.PWBThresholds.csv(sample),'threshold-summary.csv');
  };
  return {clear,render};
}

function setupTargetIssues(parent, services, invalidate) {
  const panel = $('target-issues-dialog');
  const kind = $('target-issues-kind'), reason = $('target-issues-reason');
  const range = $('target-issues-range'), status = $('target-issues-status');
  const entries = $('target-issues-entries'), refresh = $('target-issues-refresh');
  const limit = 20;
  let context = null, page = null, seq = 0;

  function reset() {
    ++seq;
    page = null;
    entries.innerHTML = range.textContent = status.textContent = '';
    $('target-issues-service').textContent = reason.innerHTML = '';
  }
  function clear() {
    context = null;
    services.onclick = null;
    if (panel.open) panel.close();
    reset();
  }
  function current() {
    return context && parent.open && !resultState.loading && resultState.digest === context.scope_digest &&
      resultRevision === context.revision;
  }
  function card(row, index) {
    const labels = [t('targetHealth.' + row.kind + '_rows')];
    if (row.attempts) labels.push(t('details.passedRatio',{passed:fmt(row.successes),total:fmt(row.attempts)}));
    if (Number.isSafeInteger(row.access_revision)) labels.push(t('measure.revision',{number:fmt(row.access_revision)}));
    const causes = healthReasons.filter(key => row.reasons[key] > 0)
      .map(key => t('targetHealth.' + key) + ' × ' + fmt(row.reasons[key]));
    return `<div class="maint-row"><div>
      <code>${esc(row.proxy)}</code>
      <small>${esc(labels.join(' · '))}</small>
      ${causes.length ? `<small>${esc(causes.join(' · '))}</small>` : ''}
      </div><button type="button" class="button light chip" data-issue-detail="${index}" aria-haspopup="dialog"
        aria-label="${esc(t('results.details') + ' · ' + row.proxy + ' · ' + labels.join(' · '))}">${esc(t('results.details'))}</button></div>`;
  }
  async function load(offset = 0, allowCorrection = true) {
    if (!panel.open) return;
    if (!current()) return invalidate();
    const request = ++seq;
    page = null;
    entries.innerHTML = '';
    displayPageRange('target-issues-',range,null);
    refresh.disabled = true;
    const {mode,scope_digest,query,target} = context;
    reason.disabled = kind.value === 'missing' || kind.value === 'skipped';
    if (reason.disabled) reason.value = '';
    const payload = {mode,scope_digest,query,target,kind:kind.value,reason:reason.value,offset,limit};
    status.textContent = t('activity.loading');
    try {
      const result = await api('/api/results/target-issues',payload);
      if (request !== seq || !panel.open) return;
      if (!current()) return invalidate();
      if (result.mode !== mode || result.target !== target || result.kind !== payload.kind ||
          result.reason !== payload.reason || result.offset !== offset || result.limit !== limit ||
          !Number.isSafeInteger(result.total) || result.total < 0 || !Array.isArray(result.rows) ||
          result.rows.length !== Math.max(0,Math.min(limit,result.total-offset))) throw new Error();
      if (offset >= result.total && result.total && allowCorrection) {
        return load(Math.floor((result.total-1)/limit)*limit,false);
      }
      const html = result.rows.map(card).join('');
      page = {...result,matched:result.total};
      entries.innerHTML = html;
      entries.scrollTop = 0;
      displayPageRange('target-issues-',range,page,'targetIssues.empty');
      status.textContent = '';
    } catch (error) {
      if (request !== seq || !panel.open) return;
      if (!current() || error.code === 'scope_changed') return invalidate();
      range.textContent = '';
      status.textContent = t(error.code === 'snapshot_unavailable' ? 'viewPair.noSnapshot' : 'targetHealth.failed');
    } finally {
      if (request === seq) refresh.disabled = false;
    }
  }

  function bind(summary, ticket) {
    services.onclick = event => {
      const opener = event.target.closest('[data-issues-target]');
      if (!opener || panel.open || !parent.open || !services.contains(opener)) return;
      const target = Number(opener.dataset.issuesTarget);
      const item = summary.targets.find(row => row.target === target);
      if (!item) return;
      context = {...ticket,target};
      if (!current()) return invalidate();
      const name = context.targets[target]?.name;
      $('target-issues-service').textContent = [t('targetHealth.service',{number:fmt(target+1)}),name,
        t('targetHealth.' + context.mode)].filter(Boolean).join(' · ');
      kind.value = item.failed_rows + item.mixed_rows ? 'issues' : item.missing_rows ? 'missing' : 'skipped';
      const reasons = healthReasons.filter(key => item.reasons[key] > 0);
      reason.innerHTML = `<option value="">${esc(t('targetIssues.any'))}</option>` + reasons.map(key =>
        `<option value="${key}">${esc(t('targetHealth.'+key))}</option>`).join('');
      reason.value = reasons.includes(opener.dataset.issuesReason) ? opener.dataset.issuesReason : '';
      bindPageControls('target-issues-', () => page, load);
      panel.showModal();
      panel.scrollTop = 0;
      kind.focus();
      return load();
    };
  }
  entries.onclick = event => {
    const button = event.target.closest('[data-issue-detail]');
    if (!button || !entries.contains(button) || !panel.open || !page) return;
    if (!current()) return invalidate();
    const row = page.rows[Number(button.dataset.issueDetail)];
    if (!row?.detail_token) return;
    return details(row,false,{query:context.query,targets:context.targets,service:context.target,filter:page.reason || 'all'});
  };
  kind.onchange = reason.onchange = () => load();
  refresh.onclick = () => { if (!refresh.disabled) return load(page?.offset || 0); };
  $('target-issues-close').onclick = () => panel.close();
  panel.addEventListener('close', () => { if (!panel.open) { context = null; reset(); } });
  return {bind,clear};
}
