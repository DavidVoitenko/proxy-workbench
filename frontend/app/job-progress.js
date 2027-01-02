// ---------------------------------------------------------------------------
// Pools and schedules
// ---------------------------------------------------------------------------
// Bind the existing controls here. pools.js owns the requests and page state.

function setupPoolsListeners() {
  if ($('pool-refresh')) $('pool-refresh').onclick = loadPools;
  if ($('pool-create')) $('pool-create').onclick = createPoolFromForm;
}

function setupScheduleListeners() {
  if ($('sched-create')) $('sched-create').onclick = createScheduleFromForm;
}

// ---------------------------------------------------------------------------
// Jobs: the durable record of a run
// ---------------------------------------------------------------------------
//
// A button is enabled only from a state the action is legal from, so the page
// cannot offer "pause" to a finished job and then have to explain the refusal.
// The legality is the store's transition table, not a guess: `states` in the
// answer names the vocabularies, and the map below is the same one the CLI
// follows.

const JOB_ACTIONS = {
  pause:   {from: ['created', 'queued', 'running'], to: 'paused'},
  resume:  {from: ['paused'], to: 'queued'},
  cancel:  {from: ['created', 'queued', 'running', 'paused'], to: 'cancelled'},
  retry:   {from: ['partial', 'failed', 'cancelled', 'timed_out'], to: 'queued'}
};

const jobsState = {view: null, selected: '', compareRequest: 0, offset: 0, onlyPaused: false,
  eventRequest: 0, eventFilter: 'all', eventBusy: false,
  request: 0, summaryRequest: 0, paused: 0, timer: null};

function jobStateBadge(state) {
  const cls = ['succeeded'].includes(state) ? 'pass'
    : ['failed', 'timed_out', 'cancelled'].includes(state) ? 'fail'
    : ['partial', 'paused'].includes(state) ? 'warn'
    : ['running', 'queued'].includes(state) ? 'pass' : 'subtle';
  return `<span class="badge ${cls}">${esc(state || '—')}</span>`;
}

function applyProgressWidths(root) {
  root.querySelectorAll('[data-percent]').forEach(bar => {
    bar.style.width = Number(bar.dataset.percent) + '%';
  });
}

function jobDeferral(progress) {
  if (Number.isSafeInteger(progress.quarantine_skipped) && progress.quarantine_skipped > 0) {
    return t('workspace.jobs.skippedPause') + ' ' + fmt(progress.quarantine_skipped);
  }
  return progress.stop_reason === 'E_STATE_NO_OBSERVATION' ? t('workspace.jobs.emptyQueue') : '';
}

function jobProgressBar(progress) {
  if (!progress || !progress.total) return '';
  const done = progress.finished || 0;
  const pct = Math.max(0, Math.min(100, 100 * done / progress.total));
  // A real progressbar: the value is the count, the bounds are known and the
  // accessible name says what is being counted.
  return `<div class="job-progress" role="progressbar" aria-valuemin="0" aria-valuemax="${esc(progress.total)}"
    aria-valuenow="${esc(done)}" aria-label="${esc(t('jobs.progressLabel'))}">
    <div class="job-progress-fill" data-percent="${pct.toFixed(1)}"></div></div>`;
}

function jobActionButtons(row) {
  return Object.entries(JOB_ACTIONS).map(([action, rule]) => {
    const cli = row.cli_owned && (action === 'resume' || action === 'retry');
    const legal = !cli && rule.from.includes(row.state) &&
      (action !== 'resume' || Number.isInteger(row.progress?.last_seq)) &&
      (action !== 'retry' || (row.progress && row.progress.total > (row.progress.by_state?.done || 0)));
    const title = cli ? t('jobs.cliResume') :
      legal ? t(`jobs.action.${action}`) : t('jobs.actionBlocked', {state: row.state});
    return `<button class="button chip" data-job-action="${action}" data-job-id="${esc(row.id)}"${
      legal ? '' : ' disabled'} title="${esc(title)}">${esc(t(`jobs.action.${action}`))}</button>`;
  }).join('');
}

function renderJobs(view) {
  jobsState.view = view;
  const rows = view.jobs || [];
  const list = $('jobs-list');
  const compare = rows.filter(row => row.kind === 'run').length >= 2;
  if (list) {
    list.innerHTML = rows.length ? rows.map(row => {
      const progress = row.progress || {};
      const digest = row.collection_id === 'public-base'
        ? ['check','scan','quick_test','recheck','pool_recheck','run'].includes(row.kind) &&
          ['succeeded','partial','failed','cancelled','timed_out'].includes(row.state)
        : !row.cli_owned && ['paused','partial','succeeded'].includes(row.state) &&
          (['check','recheck'].includes(row.kind) || row.kind === 'run' && row.stored_run === true &&
            progress.total > 0 && progress.total <= 500);
      const byState = Object.entries(progress.by_state || {})
        .map(([key, value]) => `<span class="badge subtle">${esc(key)} ${fmt(value)}</span>`).join(' ');
      return `<div class="catalog-row job-row" data-job-id="${esc(row.id)}">
        <div class="catalog-cell catalog-cell-source">
          <strong>${esc(row.kind)}</strong>
          <div class="catalog-id">${esc(row.id)}</div>
          <div class="catalog-id">${esc(humanWhen(row.created_at))}</div>
          ${row.state === 'paused' ? `<div class="catalog-id">${esc(t('col.scope'))} · ${esc(row.collection_id)}</div>
            <div class="catalog-id">${esc(t('gwb.profile'))} · ${esc(row.profile_id)} (v${esc(row.profile_revision)})</div>` : ''}
        </div>
        <div class="catalog-cell catalog-cell-state">
          ${jobStateBadge(row.state)}
          ${row.state === 'paused' && progress.state_detail === 'crashed' ? `<span class="badge warn">${esc(t('jobs.crashed'))}</span>` : ''}
          <div class="text-muted">${esc(fmt(progress.finished || 0))} / ${esc(fmt(progress.total || 0))}</div>
          ${jobProgressBar(progress)}
          <div>${byState}</div>
          ${jobDeferral(progress) ? `<div class="catalog-id">${esc(jobDeferral(progress))}</div>` : ''}
        </div>
        <div class="catalog-cell catalog-cell-choice">
          <div class="catalog-actions">
            ${compare && row.kind === 'run' ? `<label class="check-label">
              <input type="checkbox" data-compare-run="${esc(row.id)}" aria-label="${esc(runLabel('pick') + ' ' + row.id)}">
              ${esc(runLabel('pick'))}</label>` : ''}
            <button class="button chip" data-job-select="${esc(row.id)}">${esc(t('jobs.detail'))}</button>
            ${digest ? `<button type="button" class="button chip" data-job-digest="${esc(row.id)}"
              aria-haspopup="dialog" aria-controls="https-digest-dialog">${esc(t('workspace.digest.open'))}</button>` : ''}
            ${jobActionButtons(row)}
          </div>
        </div>
      </div>`;
    }).join('') : `<p class="hint">${esc(t(jobsState.onlyPaused ? 'jobs.noPaused' : 'jobs.empty'))}</p>`;
    applyProgressWidths(list);
    setupForecastComparison(list);
    list.querySelectorAll('[data-job-select]').forEach(button => {
      button.onclick = () => selectJob(button.dataset.jobSelect);
    });
    list.querySelectorAll('[data-job-action]').forEach(button => {
      button.onclick = () => runJobAction(button.dataset.jobId, button.dataset.jobAction, button);
    });
  }
  const count = $('jobs-count');
  if (count) count.textContent = fmt(view.total);
  if ($('jobs-paused-only')) $('jobs-paused-only').checked = jobsState.onlyPaused;
  if ($('jobs-previous')) $('jobs-previous').disabled = !view.offset;
  if ($('jobs-next')) $('jobs-next').disabled = view.offset + rows.length >= view.total;
  if ($('jobs-list-status')) $('jobs-list-status').textContent = rows.length
    ? `${fmt(view.offset + 1)}–${fmt(view.offset + rows.length)} / ${fmt(view.total)}` : '';
  if (jobsState.selected && view.selected === jobsState.selected) renderJobDetail(view);
}

function renderJobDetail(view) {
  renderJobCounters(view);
  renderJobEvents(view?.timeline);
  followRunForecast(view);
}

function runLabel(name, values) {
  return t('workspace.runForecast.' + name, values);
}

function setupForecastComparison(list) {
  const choices = [...list.querySelectorAll('[data-compare-run]')];
  const controls = $('jobs-compare-controls');
  if (!controls) return;
  controls.hidden = !choices.length;
  const button = $('jobs-compare'), status = $('jobs-compare-status'), box = $('jobs-comparison');
  function select() {
    const revision = ++jobsState.compareRequest;
    box.replaceChildren();
    const ids = choices.filter(input => input.checked).map(input => input.dataset.compareRun);
    choices.forEach(input => { input.disabled = !input.checked && ids.length >= 8; });
    button.disabled = ids.length < 2;
    status.textContent = runLabel('selected', {count:ids.length});
    button.onclick = async () => {
      button.disabled = true;
      status.textContent = '…';
      box.replaceChildren();
      const query = new URLSearchParams(ids.map(id => ['ids', id]));
      try {
        const {items} = await api('/api/jobs/forecast?' + query, undefined, {timeoutMs:8000});
        if (revision !== jobsState.compareRequest) return;
        if (items.length !== ids.length || items.some((row,i) => row.id !== ids[i] || !row.forecast)) {
          throw new Error();
        }
        const rows = items.map(({id,forecast}) => {
          const section = document.createElement('section');
          const heading = document.createElement('h4');
          heading.textContent = id + ' · ' + forecast.state;
          section.append(heading, forecastGrid(forecast, true));
          return section;
        });
        box.replaceChildren(...rows);
        status.textContent = runLabel('snapshot', {time:new Date().toLocaleTimeString(lang)});
      } catch {
        if (revision === jobsState.compareRequest) status.textContent = t('jobs.readFailed');
      } finally {
        if (revision === jobsState.compareRequest) button.disabled = false;
      }
    };
  }
  choices.forEach(input => { input.onchange = select; });
  select();
}

function forecastGrid(data, compact=false) {
  const number = value => Number.isSafeInteger(value) && value >= 0 ? value.toLocaleString(lang) : '—';
  const measure = (value, options={}) => Number.isFinite(value) && value >= 0
    ? value.toLocaleString(lang, {maximumFractionDigits:3,
        ...(value > 0 && value < .001 ? {maximumSignificantDigits:2} : {}), ...options}) : '—';
  const seconds = value => measure(value, {style:'unit',unit:'second'});
  function estimate(value, reason, goal) {
    if (value === 0) {
      // Very high rates can round a nonempty tail to zero seconds.
      if ((goal ? data.remaining : data.pending) > 0) return '< ' + seconds(1);
      return runLabel(goal ? 'complete' : 'finished');
    }
    if (Number.isFinite(value) && value > 0) return value < 60 ? seconds(value) : duration(value);
    if (reason === 'paused' || reason === 'collecting') return runLabel(reason);
    if (reason === 'target_unreachable') return runLabel('unreachable');
    if (reason === 'no_matches') return runLabel('noMatches');
    return reason === 'not_running' ? '—' : runLabel('waiting');
  }
  const pairs = [];
  if (Number.isSafeInteger(data.requested) && data.requested > 0) {
    pairs.push([runLabel('found', {found:number(data.found),total:number(data.requested)}),
      estimate(data.eta_goal_s, data.eta_goal_reason, true)]);
  }
  pairs.push([runLabel('queue'), estimate(data.eta_queue_s, data.eta_queue_reason, false)]);
  if (!compact) {
    pairs.push([runLabel('new'), number(data.new_checks)], [runLabel('reused'), number(data.reused_checks)],
      [runLabel('rate'), measure(data.checks_per_s)], [runLabel('active'), seconds(data.active_s)]);
  }
  const result = document.createDocumentFragment();
  function grid(entries) {
    const summary = document.createElement('dl');
    summary.className = 'job-progress-grid';
    for (const [title,value,warning] of entries) {
      const row = document.createElement('div');
      const term = document.createElement('dt'), metric = document.createElement('dd');
      term.textContent = title;
      metric.className = warning ? 'mono badge warn' : 'mono';
      metric.textContent = value;
      row.append(term, metric);
      summary.append(row);
    }
    result.append(summary);
  }
  const read = data.staged;
  if (!compact || !read) grid(pairs);
  if (!read) return result;

  // A stopped reader may have met the check goal with unread files.
  const reasons = {
    paused:'paused', not_running:'inactive', read_stopped:'stopped', insufficient_byte_budget:'insufficient',
    budget_exhausted:'exhausted', awaiting_checkpoint:'unconfirmed', insufficient_samples:'waiting'
  };
  const readTime = read.eta_read_s === 0 && read.bytes_remaining === 0 ? runLabel('eof')
    : read.eta_read_s > 0 ? seconds(read.eta_read_s) : runLabel(reasons[read.eta_read_reason] || 'waiting');
  const fraction = (saved,total) => number(saved) + ' / ' + number(total);
  const position = part => [
    [runLabel('savedBytes'), fraction(part.bytes_saved,part.bytes_total)],
    [runLabel('leftBytes'), number(part.bytes_remaining)],
    [runLabel('savedRows'), fraction(part.candidates_saved,part.candidates_total)],
    [runLabel('leftRows'), number(part.candidates_remaining)]
  ];
  const budget = [
    [runLabel('read'), readTime],
    [runLabel('balance'), number(read.budget_bytes_remaining)],
    [runLabel('shortfall'), number(read.budget_shortfall_bytes), read.budget_shortfall_bytes > 0]
  ];
  if (compact) {
    grid([...pairs, ...budget]);
    grid(position(read));
    return result;
  }
  const heading = document.createElement('h4');
  heading.textContent = runLabel('txt');
  result.append(heading);
  grid([...budget, [runLabel('files'), fraction(read.inputs_done,read.inputs_total)]]);
  grid([[runLabel('active'), seconds(read.active_s)], [runLabel('byteRate'), measure(read.bytes_per_s)],
    [runLabel('rowRate'), measure(read.candidates_per_s)]]);
  grid(position(read));
  if (read.current) {
    const current = document.createElement('strong');
    current.textContent = runLabel('current', {index:number(read.current.index)});
    result.append(current);
    grid(position(read.current));
  }
  const note = document.createElement('p');
  note.className = 'hint';
  note.textContent = runLabel('hint');
  result.append(note);
  return result;
}

function renderRunForecast(data, stale=false) {
  const box = $('jobs-forecast');
  if (!box) return;
  box.hidden = !data;
  if (!data) {
    box.replaceChildren();
    return;
  }
  const heading = document.createElement('h3');
  heading.textContent = runLabel('title');
  box.replaceChildren(heading, forecastGrid(data));
  if (stale) {
    const note = document.createElement('p');
    note.className = 'hint';
    note.textContent = runLabel('stale');
    box.prepend(note);
  }
}

let forecastTimer, forecastRevision = 0;
function followRunForecast(view, immediate=false) {
  clearTimeout(forecastTimer);
  const sequence = ++forecastRevision;
  const selected = jobsState.selected;
  if (!view?.forecast || !selected || view.selected !== selected) return;
  const watching = () => sequence === forecastRevision && jobsState.view === view &&
    selected === jobsState.selected && $('jobs-detail-box')?.open &&
    currentTab === 'pools' && !document.hidden;
  if (!watching()) return;
  async function refresh() {
    if (!watching()) return;
    let delay = 2500;
    try {
      const row = await api('/api/jobs/forecast?id=' + encodeURIComponent(selected), undefined, {timeoutMs:8000});
      if (!watching() || row.id !== selected) return;
      const previous = view.detail?.state;
      view.detail = row.detail;
      view.forecast = row.forecast;
      renderJobCounters(view);
      // Keep the event cursor and scroll position stable between state transitions.
      if (previous !== row.detail?.state && !jobsState.eventBusy && !view.timeline?.newer) {
        await loadJobs();
        return;
      }
    } catch {
      if (!watching()) return;
      renderRunForecast(view.forecast, true);
      delay = 10000;
    }
    if (watching() && ['created','queued','running'].includes(view.forecast?.state)) {
      forecastTimer = setTimeout(refresh, delay);
    }
  }
  if (immediate || ['created','queued','running'].includes(view.forecast.state)) {
    forecastTimer = setTimeout(refresh, immediate ? 0 : 2500);
  }
}

function renderJobCounters(view) {
  const progress = (view && view.detail) || null;
  const box = $('jobs-progress');
  if (box) {
    if (!progress) {
      box.innerHTML = `<p class="hint">${esc(t('jobs.noSelection'))}</p>`;
    } else {
      const parts = [
        [t('jobs.state'), progress.state],
        [t('jobs.total'), fmt(progress.total)],
        [t('jobs.finished'), fmt(progress.finished)],
        [t('jobs.unfinished'), fmt(progress.unfinished)],
        [t('jobs.elapsed'), duration(progress.elapsed_s)],
        [runLabel('deadline'), progress.remaining_s === null || progress.remaining_s === undefined
          ? '—' : duration(progress.remaining_s)],
        [t('jobs.slept'), duration(progress.slept_s || 0)],
        [t('jobs.lastSeq'), fmt(progress.last_seq || 0)]
      ];
      if (progress.quarantine_skipped > 0) {
        parts.push([t('workspace.jobs.skippedPause'), fmt(progress.quarantine_skipped)]);
        const retry = progress.quarantine_until;
        if (Number.isFinite(retry) && retry > Date.now() / 1000 && retry < 8640000000000) {
          parts.push([t('workspace.pause.earliest'), new Date(retry * 1000).toLocaleString(lang)]);
        }
      } else if (progress.stop_reason === 'E_STATE_NO_OBSERVATION') {
        parts.push([t('jobs.state'), t('workspace.jobs.emptyQueue')]);
      }
      // A `label` around a read-only value announces nothing useful, so this
      // is a description list instead: the term is the counter's name and the
      // value is what it currently reads.
      box.innerHTML = `<dl class="job-progress-grid">${parts.map(([label, value]) => `
        <div><dt>${esc(label)}</dt><dd class="mono">${esc(value)}</dd></div>`).join('')}</dl>`
        + jobProgressBar(progress);
      applyProgressWidths(box);
    }
  }
  renderRunForecast(view?.forecast);
}

function renderJobEvents(page) {
  const box = $('jobs-events');
  const control = $('job-events-controls');
  if (!box || !control) return;
  control.hidden = !page;
  if (!page) {
    box.replaceChildren();
    return;
  }
  const rows = page.events || [];
  const count = $('job-events-range');
  const range = rows.length ? `#${rows[rows.length - 1].seq} – #${rows[0].seq}` : t('jobs.noMatchingEvents');
  count.textContent = jobsState.eventBusy ? '…' : range;
  $('job-events-job').textContent = jobsState.selected;
  $('job-events-filter').value = jobsState.eventFilter;
  $('job-events-older').disabled = jobsState.eventBusy || !page.older;
  $('job-events-newer').disabled = jobsState.eventBusy || !page.newer;
  $('job-events-first').disabled = jobsState.eventBusy || !page.older;
  $('job-events-latest').disabled = jobsState.eventBusy;
  const stamp = new Intl.DateTimeFormat(lang, {year:'numeric', month:'short', day:'numeric',
    hour:'2-digit', minute:'2-digit', second:'2-digit'});
  box.innerHTML = rows.map(event => {
    const when = Number.isFinite(event.at) ? stamp.format(event.at * 1000) : '—';
    const warning = ['failed', 'timed_out', 'blocked', 'unreachable', 'partial', 'cancelled'].includes(event.state);
    const code = event.code === 'UNKNOWN' ? t('breakdown.unknown') : event.code;
    const label = event.code === 'E_STATE_JOB_INTERRUPTED' ? t('jobs.crashed') :
      (event.code !== 'OK' && typeof codeLabel === 'function' ? codeLabel(code) : code);
    const explanation = label && label !== code ? code + ' · ' + label : code;
    return `<div class="job-event">
      <span class="badge ${warning ? 'warn' : 'subtle'} mono">#${esc(event.seq)}</span>
      <span class="mono">${esc(event.type)}</span>
      ${event.state ? jobStateBadge(event.state) : ''}
      ${event.code !== 'OK' ? `<span class="text-muted">${esc(explanation)}</span>` : ''}
      <span class="text-muted">${esc(when)}</span>
    </div>`;
  }).join('');
  box.scrollTop = 0;
}

async function loadJobEvents(direction) {
  const view = jobsState.view;
  const page = view?.timeline;
  if (!page || !jobsState.selected || jobsState.selected !== view.selected) return;
  const params = new URLSearchParams({id:jobsState.selected, timeline:'page', event_filter:jobsState.eventFilter});
  if (direction === 'older' && page.older) params.set('before', page.events[page.events.length - 1].seq);
  if (direction === 'newer' && page.newer) params.set('after', page.events[0].seq);
  if (direction === 'first') params.set('after', '0');
  const request = ++jobsState.eventRequest;
  jobsState.eventBusy = true;
  $('job-events-range').textContent = '…';
  for (const id of ['older','newer','first','latest']) $('job-events-' + id).disabled = true;
  try {
    const result = await api('/api/jobs?' + params);
    if (request !== jobsState.eventRequest || jobsState.view !== view) return;
    view.timeline = result;
    jobsState.eventBusy = false;
    renderJobEvents(result);
  } catch {
    if (request !== jobsState.eventRequest || jobsState.view !== view) return;
    jobsState.eventBusy = false;
    jobsState.eventFilter = page.filter;
    renderJobEvents(page);
    $('job-events-range').textContent = t('jobs.readFailed');
  }
}

function resetJobEvents() {
  jobsState.eventRequest++;
  jobsState.eventBusy = false;
  jobsState.eventFilter = 'all';
  renderJobEvents(null);
}

async function selectJob(jobId) {
  resetJobEvents();
  jobsState.selected = jobId;
  jobsState.view = null;
  if ($('jobs-progress')) $('jobs-progress').replaceChildren();
  renderRunForecast(null);
  followRunForecast(null);
  const box = $('jobs-detail-box');
  if (box) box.open = true;
  await loadJobs();
  if (box?.open && jobsState.selected === jobId) box.scrollIntoView({block:'start'});
}

function renderPausedNotice() {
  const button = $('jobs-review-paused');
  if (!button) return;
  button.hidden = !jobsState.paused;
  button.textContent = t('jobs.reviewPaused', {count: fmt(jobsState.paused)});
}

function updatePausedNotice(summary) {
  jobsState.paused = summary.paused || 0;
  renderPausedNotice();
  clearTimeout(jobsState.timer);
  // A stale heartbeat is recognised by the existing worker after its timeout.
  // Never recover, enqueue or start any work merely because the page opened.
  if (summary.running && !document.hidden) {
    jobsState.timer = setTimeout(refreshPausedNotice, 30000);
  }
}

async function refreshPausedNotice() {
  if (!$('jobs-review-paused') || document.hidden) return;
  const request = ++jobsState.summaryRequest;
  try {
    const summary = await api('/api/jobs?summary=paused');
    if (request === jobsState.summaryRequest) updatePausedNotice(summary);
  } catch {
    // A transient read failure must not imply that previously paused work is gone.
    if (request === jobsState.summaryRequest) {
      clearTimeout(jobsState.timer);
      jobsState.timer = setTimeout(refreshPausedNotice, 30000);
    }
  }
}

function changeJobPage(paused, offset=0) {
  jobsState.onlyPaused = paused;
  jobsState.offset = offset;
  jobsState.selected = '';
  resetJobEvents();
  jobsState.view = null;
  if ($('jobs-detail-box')) $('jobs-detail-box').open = false;
  if ($('jobs-progress')) $('jobs-progress').replaceChildren();
  renderRunForecast(null);
  followRunForecast(null);
}

async function loadJobs() {
  const request = ++jobsState.request;
  jobsState.compareRequest++;
  if ($('jobs-compare-controls')) $('jobs-compare-controls').hidden = true;
  const params = new URLSearchParams({timeline: 'recent'});
  if (jobsState.selected) {
    params.set('id', jobsState.selected);
    params.set('event_filter', jobsState.eventFilter);
  }
  jobsState.eventRequest++;
  jobsState.eventBusy = false;
  if (jobsState.selected) renderJobEvents(null);
  if (jobsState.onlyPaused) params.set('state', 'paused');
  if (jobsState.offset) params.set('offset', jobsState.offset);
  const title = $('jobs-list-status');
  if (title) title.textContent = '…';
  try {
    const view = await api('/api/jobs?' + params);
    if (request !== jobsState.request) return;
    jobsState.summaryRequest++;
    jobsState.offset = view.offset || 0;
    updatePausedNotice(view);
    renderJobs(view);
  } catch (error) {
    if (request !== jobsState.request) return;
    if (title) title.textContent = t('jobs.readFailed');
    if ($('jobs-list')) $('jobs-list').replaceChildren();
    renderJobDetail(null);
    jobsState.view = null;
    console.error(error);
  }
}

async function runJobAction(jobId, action, button) {
  const row = jobsState.view?.jobs.find(job => job.id === jobId);
  if (!row || !JOB_ACTIONS[action]?.from.includes(row.state)) return;
  if (row.cli_owned && (action === 'resume' || action === 'retry')) return;
  if (action === 'cancel' && !confirm(t('jobs.confirmCancel', {id: jobId}))) return;
  const command = {id: jobId, action};
  if (action === 'resume') {
    const p = row.progress;
    if (!p || !Number.isInteger(p.last_seq)) return;
    const counts = p.total ? t('jobs.resumeProgress', {finished: fmt(p.finished),
      total: fmt(p.total), left: fmt(p.unfinished)}) : '';
    if (!confirm(t('jobs.confirmResume', {id: jobId, counts}))) return;
    command.expected_seq = p.last_seq;
  }
  if (button) button.disabled = true;
  try {
    const result = await api('/api/jobs/action', command);
    toast(t(`jobs.done.${action}`, {id: result.id, state: result.state || '—'}));
    if (action === 'retry' || action === 'resume') {
      changeJobPage(false);
      jobsState.selected = result.id;
    }
  } catch (error) {
    toast(error.message === 'job changed since preview' ? t('jobs.changed') : error.message, true);
  } finally {
    await loadJobs();
    if (button) button.disabled = false;
  }
}

function setupJobsListeners() {
  const follow = () => followRunForecast(jobsState.view, true);
  $('jobs-detail-box')?.addEventListener('toggle', follow);
  document.addEventListener('visibilitychange', follow);
  document.addEventListener('pwb:tab', follow);
  const filter = $('job-events-filter');
  if (filter) filter.onchange = () => {
    jobsState.eventFilter = filter.value;
    return loadJobEvents('latest');
  };
  for (const direction of ['first', 'older', 'newer', 'latest']) {
    const button = $('job-events-' + direction);
    if (button) button.onclick = () => direction === 'latest' ? loadJobs() : loadJobEvents(direction);
  }
  if ($('jobs-refresh')) $('jobs-refresh').onclick = loadJobs;
  const review = $('jobs-review-paused');
  if (review) {
    review.onclick = () => {
      changeJobPage(true);
      showTab('pools');
      const card = $('jobs-card');
      card.focus({preventScroll: true});
      card.scrollIntoView({block: 'start'});
    };
    document.addEventListener('visibilitychange', refreshPausedNotice);
    document.addEventListener('pwb:language', () => {
      renderPausedNotice();
      if (jobsState.view) renderJobs(jobsState.view);
    });
    refreshPausedNotice();
  }
  if ($('jobs-paused-only')) $('jobs-paused-only').onchange = e => {
    changeJobPage(e.target.checked);
    loadJobs();
  };
  for (const [id, step] of [['jobs-previous', -1], ['jobs-next', 1]]) {
    if ($(id)) $(id).onclick = () => {
      if (!jobsState.view) return;
      changeJobPage(jobsState.onlyPaused, Math.max(0, jobsState.offset + step * jobsState.view.page_size));
      loadJobs();
    };
  }
  const recover = $('jobs-recover');
  if (recover) recover.onclick = async () => {
    recover.disabled = true;
    try {
      const result = await api('/api/jobs/action', {action: 'recover'});
      const found = result.recovery?.jobs?.length || 0;
      toast(t('jobs.recovered', {jobs: fmt(found), kept: fmt(result.recovery?.observations_kept || 0)}));
      if (found) changeJobPage(true);
      await loadJobs();
    } catch (error) {
      toast(error.message, true);
    } finally {
      recover.disabled = false;
    }
  };
}

async function loadGatewayOptions() {
  const note = $('gwb-note');
  try {
    const value = await api('/api/gateway/options');
    const bindings = value.bindings || {};
    const gwPools = $('gwb-pool');
    if (gwPools) {
      gwPools.innerHTML = '';
      gwPools.add(new Option(t('gwb.unbound'), ''));
      (value.pools || []).forEach(item => gwPools.add(new Option(item.id, item.id)));
      gwPools.value = bindings.pool_id && bindings.pool_id !== 'default' ? bindings.pool_id : '';
    }
    const profile = $('gwb-profile');
    if (profile) {
      fillSelect(profile, (value.profiles || []).map(item => item.id));
      profile.value = bindings.profile_id || value.active_profile || '';
    }
    if ($('gwb-revision')) $('gwb-revision').value = bindings.profile_revision || '';
    if ($('gwb-generation')) $('gwb-generation').value = bindings.generation || '';
    if (note) {
      const running = state && state.gateway;
      note.textContent = running
        ? (bindings.pool_id ? t('gwb.applied', {restarted: '', rows: ''}) : t('gwb.unbound'))
        : t('gwb.needsRestart');
    }
  } catch (error) {
    if (note) note.textContent = '';
  }
}

function setupGatewayBindingListeners() {
  if ($('gwb-apply')) $('gwb-apply').onclick = async () => {
    const button = $('gwb-apply');
    button.disabled = true;
    try {
      const result = await api('/api/gateway/config', {
        pool_id: ($('gwb-pool') || {}).value || '',
        profile_id: ($('gwb-profile') || {}).value || '',
        profile_revision: Number(($('gwb-revision') || {}).value || 0) || null,
        generation: ($('gwb-generation') || {}).value || ''
      });
      // The listener answered with how many rows the new binding can serve
      // right now.  "0" is a real answer -- the chosen pool is empty -- and it
      // is said as one instead of being a client that suddenly gets 502.
      const applied = result.applied || null;
      toast(t('gwb.applied', {
        restarted: result.restarted ? ' — ' + t('gateway.restarted') : '',
        rows: applied ? ' — ' + t('gwb.rows', {count: fmt(applied.rows)}) : ''
      }) + (result.empty ? ' — ' + t('gwb.empty') : ''));
      await poll();
      await loadGatewayOptions();
      const note = $('gwb-note');       // After the options: they write their own line there.
      if (note && applied) {
        note.textContent = result.empty ? t('gwb.emptyNote') : t('gwb.appliedNote', {rows: fmt(applied.rows)});
      }
    } catch (error) {
      toast(error.message, true);
    } finally {
      button.disabled = false;
    }
  };
}
