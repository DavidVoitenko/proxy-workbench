function statuses(raw, onRepeat) {
  const values = new Set();
  for (const part of raw.split(',')) {
    const match = part.trim().match(/^(\d{3})(?:\s*-\s*(\d{3}))?$/);
    if (!match) throw new Error(t('error.statusFormat'));
    const first = Number(match[1]);
    const last = Number(match[2] || match[1]);
    if (first < 100 || last > 599 || last < first) throw new Error(t('error.statusRange'));
    for (let code = first; code <= last; code += 1) {
      if (values.has(code)) onRepeat?.();
      values.add(code);
    }
  }
  return [...values];
}

function zones() {
  const el = $('dnsbl-zones');
  return el ? el.value.split(/[\s,]+/).map(value => value.trim()).filter(Boolean) : [];
}

function speedBudgetText(bytes, members, mayGrow, enabled, timeout, deadline) {
  if (!Number.isSafeInteger(bytes) || bytes < 10000 || bytes > 200000000) return t('speed.capRange');
  const known = Number.isSafeInteger(members) && members > 0;
  const lines = enabled ? [] : [t('speed.off')];
  lines.push(t('speed.volume', {bytes:fmt(bytes)}));
  // Neither the stop goal nor the previous run's candidate count is a queue
  // limit. Quote the current collection as a scenario, not a prediction.
  const count = known ? members : 100;
  const mb = Math.ceil(count * bytes / 1000) / 1000;
  lines.push(t(known ? 'speed.collection' : 'speed.example', {count:fmt(count), mb:fmt(mb)}));
  lines.push(t(known && !mayGrow ? 'speed.pending' : 'speed.unknown'));
  if (Number.isFinite(timeout) && timeout > 0) lines.push(t('speed.readTimeout', {seconds:fmt(timeout)}));
  if (Number.isFinite(deadline) && deadline > 0) lines.push(t('speed.deadline', {seconds:fmt(deadline)}));
  if (bytes < 1048576) lines.push(t('speed.tooSmall'));
  return lines.join(' ');
}

function updateSpeedBudget() {
  const note = $('speedtest-budget');
  if (!note) return;
  const selected = $('collection-scope')?.value;
  const item = collectionsState.items.find(entry => selected ? entry.id === selected : entry.kind === 'public');
  const mayGrow = $('use_sources')?.checked || Boolean($('proxies')?.value.trim());
  note.textContent = speedBudgetText(Number($('speedtest-bytes').value), item?.members, mayGrow,
                                    Boolean($('speedtest-url').value.trim()), Number($('timeout')?.value),
                                    Number($('speedtest-timeout')?.value));
}

function getSettings({collectOnly=false}={}) {
  const copy = {...settings};
  const val = (id, fallback='') => {
    const el = $(id);
    return el ? el.value : fallback;
  };
  const checked = id => {
    const el = $(id);
    return el ? el.checked : false;
  };

  for (const key of numeric) {
    const el = $(key);
    if (el) copy[key.replace('-', '_')] = Number(el.value);
  }
  copy.sort = val('sort', copy.sort || 'recommended');
  copy.use_sources = checked('use_sources');
  copy.detect_protocols = checked('detect_protocols');
  copy.exclude_hosting = checked('exclude_hosting');
  copy.sources = val('sources').split('\n').map(value => value.trim()).filter(Boolean);
  copy.sources_edited = JSON.stringify(copy.sources) !== JSON.stringify(settings.sources || []);
  copy.proxies = val('proxies');
  copy.denylist = val('denylist');
  copy.request_profile = val('request-profile', 'workbench');
  copy.anonymity = {judge_url: val('judge-url').trim()};
  copy.speedtest = {url: val('speedtest-url').trim(),
    max_bytes: Number(val('speedtest-bytes', settings.speedtest?.max_bytes ?? 5000000))};
  const speedTimeout = val('speedtest-timeout', settings.speedtest?.timeout_s ?? '');
  if (speedTimeout !== '') copy.speedtest.timeout_s = Number(speedTimeout);
  copy.min_anonymity = val('min_anonymity', 'any');
  copy.protocol = val('protocol', 'all');
  copy.countries = val('countries');
  copy.fail_fast = checked('fail_fast');
  copy.check_certificates = checked('check_certificates');
  // F02: the scope of a check is one collection id, empty for the public base.
  copy.collection = val('collection-scope', copy.collection || '');
  const zoneValues = zones();
  copy.reputation = {
    local_enabled: checked('local-denylist-enabled'),
    dnsbl_enabled: checked('dnsbl-enabled') && zoneValues.length > 0,
    dnsbl_zones: zoneValues,
    timeout: Number(val('reputation-timeout', 2.5)),
    strict: checked('strict-clean')
  };
  const targetsWrap = $('targets');
  copy.targets = collectOnly ? (settings.targets || []) : targetsWrap ? [...targetsWrap.children].map(node => {
    return readFormTarget(node);
  }) : [];
  return copy;
}

function formTargets(repeats = null) {
  const targets = $('targets');
  if (!targets) return [];
  return [...targets.children].map((node,index) => readFormTarget(node,index,repeats));
}

function readFormTarget(node, index = null, repeats = null) {
  const value = key => node.querySelector(`[data-field="${key}"]`)?.value.trim() || '';
  const invalid = (key,field) => Object.assign(new Error(t(key)),{code:'invalid_plan',target:index,field});
  let headers;
  try { headers = JSON.parse(value('headers') || '{}'); }
  catch { throw invalid('error.headersJson','headers'); }
  let url = value('url');
  if (!url) throw invalid('error.urlRequired','url');
  if (!/^https?:\/\//i.test(url)) url = (value('protocol') || 'https://') + url;
  let codes;
  try {
    codes = statuses(value('statuses'), () => repeats?.add(index));
  } catch (error) {
    throw Object.assign(error,{code:'invalid_plan',target:index,field:'statuses'});
  }
  return {name:value('name'),url,method:value('method') || 'GET',statuses:codes,
    contains:value('contains') || null,sha256:value('sha256') || null,headers};
}

// Read only controls that define a service check. Large pasted lists and
// private source settings need not even be copied to inspect a draft.
function checkPlanInput(repeats) {
  const input = {
    targets:formTargets(repeats),fail_fast:$('fail_fast').checked,
    request_profile:$('request-profile').value,min_anonymity:$('min_anonymity').value,
    anonymity:{judge_url:$('judge-url').value.trim()}
  };
  for (const key of ['attempts','min_success','timeout','connect_timeout','max_bytes']) {
    const value = $(key).value.trim();
    input[key] = value ? Number(value) : null;
  }
  return input;
}

function setupCheckPlan() {
  const dialog = $('check-plan');
  if (!dialog) return;
  const status = $('plan-status'), list = $('plan-issues'), body = $('plan-body');
  const retry = $('plan-retry'), summary = $('plan-summary'), services = $('plan-services');
  const fields = {head_body:'method',contains_limit:'contains',bodyless_status:'statuses',
    duplicate_target:'url',url_fragment:'url',repeated_status:'statuses',
    connect_capped:'connect_timeout',missing_judge:'anonymity'};
  const labels = {name:'target.name',url:'target.url',method:'target.method',statuses:'target.statuses',
    headers:'target.headers',contains:'target.contains',sha256:'target.sha256',targets:'targets.title',
    attempts:'check.attempts',min_success:'check.threshold',timeout:'check.timeout',
    connect_timeout:'check.connectTimeout',max_bytes:'check.maxBytes',fail_fast:'check.failFast',
    min_anonymity:'anon.min',anonymity:'plan.judge',request_profile:'identity.profile'};
  let seq = 0, plan = null, steps = '', undo = [];

  function edit(issue) {
    const field = issue.field;
    let control;
    if (Number.isInteger(issue.target)) {
      const row = $('targets').children[issue.target];
      const key = ['name','url','method','statuses','headers','contains','sha256'].includes(field) ? field : 'url';
      control = row?.querySelector(`[data-field="${key}"]`);
      if (control?.closest('.target-advanced-drawer.hidden')) row.querySelector('[data-toggle-advanced]').click();
    } else {
      const ids = {targets:'add-target',anonymity:'judge-url',request_profile:'identity.profile'};
      if (Object.hasOwn(labels,field)) control = $(ids[field] || field);
    }
    if (!control) return;
    dialog.close();
    for (let parent = control.closest('details'); parent; parent = parent.parentElement?.closest('details')) {
      parent.open = true;
    }
    control.scrollIntoView({block:'center'});
    control.focus({preventScroll:true});
  }

  function showIssues(issues) {
    list.innerHTML = issues.map((issue,index) => {
      const label = Number.isInteger(issue.target) ? t('targetHealth.service',{number:issue.target+1}) + ' · ' : '';
      const advice = issue.code ? t('plan.' + issue.code,{number:issue.related + 1})
        : t('plan.invalid',{field:t(labels[issue.field] || 'check.title')});
      const jump = Number.isInteger(issue.target) || Object.hasOwn(labels,issue.field);
      return `<div class="maint-row"><span>${esc(label + advice)}</span>
        ${jump ? `<button type="button" class="button light chip" data-plan-fix="${index}">${esc(t('plan.edit'))}</button>` : ''}
      </div>`;
    }).join('');
    list.scrollTop = 0;
    list.querySelectorAll('[data-plan-fix]').forEach(button => {
      button.onclick = () => edit(issues[Number(button.dataset.planFix)]);
    });
  }

  function simulate() {
    const series = Array.from({length:plan.targets},(_,target) => {
      let row = '';
      for (let n = 0; n < plan.attempts; n++) row += steps[n*plan.targets + target] || '?';
      return row;
    });
    const data = window.PWBCheckPlan.simulate(plan, series);
    const pointer = data.next || data.stop;
    const hint = pointer ? t(data.stop ? 'plan.stop' : 'plan.next',
      {number:pointer.target+1,attempt:pointer.attempt,count:fmt(data.skipped)}) : t('plan.end');
    $('plan-progress').innerHTML = `<strong>${esc(t('plan.' + data.state))} · ${fmt(data.processed)} / ${fmt(plan.maximum_requests)}</strong>
      <p class="hint">${esc(hint)}</p>`;
    services.innerHTML = data.rows.map((row,index) => {
      const name = t('targetHealth.service',{number:index+1});
      const outcome = t('plan.counts',{passed:row.passed,failed:row.failed,left:row.remaining});
      const state = row.state === 'pending' ? t('plan.needed',{count:row.needed}) : t('plan.' + row.state);
      const tone = row.state === 'passed' ? 'pass' : row.state === 'failed' ? 'fail' : 'subtle';
      return `<div class="maint-row"><strong>${data.next?.target === index ? '→ ' : ''}${esc(name)}</strong>
        <span>${esc(outcome)}</span><span class="badge ${tone}">${esc(state)}</span></div>`;
    }).join('');
    for (const id of ['plan-pass','plan-fail','plan-fill']) $(id).disabled = !data.next;
    $('plan-undo').disabled = $('plan-reset').disabled = !undo.length;
  }

  function advance(value) {
    if (!plan || !dialog.open || $('plan-pass').disabled) return;
    undo.push(steps.length);
    steps = value ? steps + value : steps.padEnd(plan.maximum_requests,'+');
    simulate();
  }

  function reset() {
    steps = '';
    undo = [];
    if (plan) simulate();
  }

  async function review() {
    const request = ++seq;
    plan = null;
    body.hidden = retry.hidden = true;
    list.innerHTML = '';
    status.textContent = t('activity.loading');
    dialog.scrollTop = 0;
    try {
      const repeats = new Set();
      const result = await api('/api/check-plan',checkPlanInput(repeats));
      if (!dialog.open || request !== seq) return;
      const issues = result.issues.map(issue => ({...issue,field:fields[issue.code]}));
      for (const target of repeats) {
        issues.push({code:'repeated_status',target,field:'statuses'});
      }
      showIssues(issues);
      status.textContent = issues.length ? t('plan.attention',{count:fmt(issues.length)}) : t('plan.clean');
      const lines = [
        t('plan.rules',{required:result.required,attempts:result.attempts,allowed:result.allowed}),
        t(result.fail_fast ? 'plan.early' : 'plan.full',{min:fmt(result.minimum_requests),max:fmt(result.maximum_requests)}),
        t('plan.limits',{timeout:fmt(result.timeout_s),connect:fmt(result.connect_s),bytes:fmt(result.max_body_bytes)})
      ];
      summary.innerHTML = lines.map(text => `<span>${esc(text)}</span>`).join('');
      plan = result;
      reset();
      body.hidden = false;
    } catch (error) {
      if (!dialog.open || request !== seq) return;
      plan = null;
      if (error.code === 'invalid_plan') {
        status.textContent = t('plan.incomplete');
        showIssues([{target:error.target,field:error.field}]);
      } else {
        status.textContent = t('plan.error');
        retry.hidden = false;
      }
    }
  }

  $('open-check-plan').onclick = () => {
    if (dialog.open) return;
    dialog.showModal();
    return review();
  };
  $('plan-close').onclick = () => dialog.close();
  retry.onclick = review;
  $('plan-pass').onclick = () => advance('+');
  $('plan-fail').onclick = () => advance('-');
  $('plan-fill').onclick = () => advance('');
  $('plan-undo').onclick = () => {
    if (!plan || !undo.length) return;
    steps = steps.slice(0,undo.pop());
    simulate();
  };
  $('plan-reset').onclick = reset;
  dialog.addEventListener('close', () => {
    if (dialog.open) return;
    ++seq;
    plan = null;
    reset();
    list.innerHTML = summary.innerHTML = services.innerHTML = '';
  });
}

function updateIdentity() {
  const reqProfile = $('request-profile');
  if (!reqProfile) return;
  const profile = reqProfile.value;
  const known = Boolean(messages.en['profile.' + profile]);
  const profSummary = $('profile-summary');
  if (profSummary) profSummary.textContent = known ? t('profile.' + profile) : t('profile.fallback');
  const profDesc = $('profile-description');
  if (profDesc) profDesc.textContent = known ? t('profileDesc.' + profile, {version:PRODUCT_VERSION}) : t('profileDesc.fallback');
  const dnsblPane = $('clean-pane-dnsbl');
  const dnsblFields = $('dnsbl-fields');
  const dnsblEnabled = $('dnsbl-enabled');
  if (dnsblEnabled) {
    if (dnsblPane) dnsblPane.classList.toggle('dnsbl-disabled', !dnsblEnabled.checked);
    if (dnsblFields) dnsblFields.classList.toggle('dnsbl-disabled', !dnsblEnabled.checked);
  }
}

function fill(value, saved = true) {
  const chosen = savedSettingsForm === null && currentTab === 'results' && $('result-country')?.value;
  settings = value;
  const reputation = {...(value.reputation || {local_enabled:true, dnsbl_enabled:false, dnsbl_zones:[], timeout:2.5, strict:false})};
  for (const key of numeric) {
    const element = $(key);
    if (!element) continue;
    if (element.tagName === 'SELECT' && ![...element.options].some(option => option.value === String(value[key.replace('-', '_')]))) {
      element.add(new Option(`${Math.round(value[key.replace('-', '_')] * 100)}%`, value[key.replace('-', '_')]));
    }
    element.value = key === 'reputation-timeout' ? reputation.timeout : value[key.replace('-', '_')];
  }
  if ($('sort')) $('sort').value = value.sort;
  if ($('use_sources')) $('use_sources').checked = Boolean(value.use_sources);
  if ($('detect_protocols')) $('detect_protocols').checked = Boolean(value.detect_protocols);
  if ($('exclude_hosting')) $('exclude_hosting').checked = Boolean(value.exclude_hosting);
  if ($('sources')) $('sources').value = (value.sources || []).join('\n');
  if ($('proxies')) $('proxies').value = value.proxies || '';
  if ($('denylist')) $('denylist').value = value.denylist || '';
  if ($('request-profile')) $('request-profile').value = value.request_profile || 'workbench';
  if ($('dnsbl-zones')) $('dnsbl-zones').value = (reputation.dnsbl_zones || []).join('\n');
  if ($('dnsbl-enabled')) $('dnsbl-enabled').checked = !!reputation.dnsbl_enabled && ($('dnsbl-zones') ? $('dnsbl-zones').value.trim().length > 0 : false);
  if ($('local-denylist-enabled')) $('local-denylist-enabled').checked = reputation.local_enabled !== false;
  if ($('strict-clean')) $('strict-clean').checked = !!reputation.strict;
  if ($('judge-url')) $('judge-url').value = (value.anonymity && value.anonymity.judge_url) || '';
  if ($('speedtest-url')) $('speedtest-url').value = (value.speedtest && value.speedtest.url) || '';
  if ($('speedtest-bytes')) $('speedtest-bytes').value = value.speedtest?.max_bytes ?? 5000000;
  if ($('speedtest-timeout')) $('speedtest-timeout').value = value.speedtest?.timeout_s ?? '';
  if ($('min_anonymity')) $('min_anonymity').value = value.min_anonymity || 'any';
  if ($('protocol')) $('protocol').value = value.protocol || 'all';
  if ($('countries')) $('countries').value = value.countries || '';
  if ($('fail_fast')) $('fail_fast').checked = value.fail_fast !== false;
  if ($('check_certificates')) $('check_certificates').checked = value.check_certificates !== false;
  renderCollectionScope(value.collection || '');
  updateSpeedBudget();
  if ($('targets')) {
    $('targets').replaceChildren();
    if (Array.isArray(value.targets)) value.targets.forEach(addTarget);
  }
  updateIdentity();
  syncResultControls();
  updateSourceCount();
  updateLineCounts();
  updateSegmentedGlider();
  syncAllPresetChips();
  if (countriesComboboxInstance) countriesComboboxInstance.syncFromInput();
  if (resultCountryComboboxInstance) resultCountryComboboxInstance.syncFromInput();
  if (typeof updateCodeEditors === 'function') updateCodeEditors();
  if (saved) savedSettingsForm = settingsFormSnapshot();
  if (chosen) openProxiesForCountry(chosen);      // Pressed on a slow computer before the first answer came.
}

function syncResultControls() {
  if ($('result-sort') && $('sort')) $('result-sort').value = $('sort').value;
  const minSuccess = $('min_success');
  const resultMin = $('result-min');
  if (minSuccess && resultMin) {
    const value = minSuccess.value;
    if (![...resultMin.options].some(option => option.value === value)) resultMin.add(new Option(`${Math.round(Number(value) * 100)}%`, value));
    resultMin.value = value;
  }
  if ($('result-anon') && $('min_anonymity')) $('result-anon').value = $('min_anonymity').value;
  if ($('result-protocol') && $('protocol')) $('result-protocol').value = $('protocol').value;
  if ($('result-max-latency') && $('max_latency')) $('result-max-latency').value = $('max_latency').value;
  if ($('result-country') && $('countries')) $('result-country').value = $('countries').value;
  if ($('result-top') && $('top')) $('result-top').value = $('top').value;
  syncAllPresetChips();
  if (countriesComboboxInstance) countriesComboboxInstance.syncFromInput();
  if (resultCountryComboboxInstance) resultCountryComboboxInstance.syncFromInput();
}

function updateSourceCount() {
  const sc = $('source-count');
  const us = $('use_sources');
  const src = $('sources');
  if (!sc || !us || !src) return;
  sc.textContent = us.checked ? fmt(new Set(src.value.split('\n').map(value => value.trim()).filter(Boolean)).size) : t('sources.off');
}

async function save() {
  const saveBtn = $('save-settings');
  try {
    settings = await api('/api/settings', getSettings());
    toast(t('toast.saved'));
    if (saveBtn) {
      saveBtn.classList.add('saved');
      setTimeout(() => saveBtn.classList.remove('saved'), 1600);
    }
    updateIdentity();
    updateSourceCount();
    syncResultControls();
  } catch (error) {
    toast(error.message, true);
  }
}

function resultHostingFilter() {
  return $('result-hosting') && $('result-hosting').value === 'exclude' ? 'hide' : '';
}

function activeResultChip() {
  const chip = document.querySelector('#results-filter-chips .filter-chip.active');
  return chip ? chip.dataset.filter : 'all';
}

function activeQuickFilter() {
  const value = activeResultChip();
  return ['clean', 'speed', 'http'].includes(value) || isAttemptFilter(value) ? value : '';
}

function isAttemptFilter(value) {
  return ['blocked', 'transport_error', 'proxy_auth', 'rate_limit', 'http_5xx', 'hash_mismatch',
    'reference_matched', 'reference_changed', 'reference_unverified'].includes(value);
}

function quickFilterLabel(chip, view) {
  if (chip === 'reference_matched' && view === 'fresh') return uiLabel('integrityNow.honest');
  if (chip === 'reference_unverified') return uiLabel('verify.uncertain');
  return t('filter.' + (chip === 'speed' ? 'withSpeed' : chip));
}

const collectFeedback = {pending: false, jobId: null, status: null, ignoreState: false};

function renderCollectStatus(value=null, error=null) {
  const node = $('collect-status');
  if (!node) return;
  if (error) {
    collectFeedback.ignoreState = true;
    collectFeedback.status = {key: 'collect.failed', values: {reason: error.message}, error: true};
  } else if (collectFeedback.pending && value) {
    collectFeedback.status = {key: 'collect.starting'};
  } else if (value && !collectFeedback.ignoreState) {
    const job = value.job || {};
    // A poll started before POST /start may still carry the previous job.
    if (job.action === 'collect' && (!collectFeedback.jobId || collectFeedback.jobId === job.id)) {
      collectFeedback.jobId = job.id;
      const progress = value.progress || {};
      const candidateCount = progress.candidates ?? (value.sources || {}).unique ?? 0;
      const count = fmt(candidateCount);
      const failed = progress.phase === 'error' || (job.exit_code != null && ![0, 130].includes(job.exit_code));
      if (failed) {
        collectFeedback.status = {key: 'collect.failed', values: {reason: progress.error ? serverText(progress.error, {api:true, code:progress.error_code}) : t('collect.workerError', {code: job.exit_code ?? progress.exit_code ?? '?'})}, error: true};
      } else if (value.running) {
        collectFeedback.status = progress.phase === 'starting'
          ? {key: 'collect.starting'}
          : {key: 'collect.live', values: {done: fmt(progress.sources_done || 0), total: fmt(progress.sources_total || 0), count}};
      } else if (['complete', 'stopped', 'interrupted'].includes(progress.phase) || job.finished_at) {
        const report = value.sources || {};
        const rows = progress.sources || report.sources || [];
        const failures = rows.filter(row => row.error || row.complete === false).length;
        const empty = rows.length ? rows.every(row => (row.accepted ?? ((row.rows || 0) - (row.invalid || 0) - (row.blocked || 0))) <= 0) : candidateCount === 0;
        const stopped = progress.phase === 'stopped' || progress.phase === 'interrupted' || job.exit_code === 130;
        collectFeedback.status = {key: stopped ? 'collect.stopped' : empty ? 'collect.empty' : 'collect.complete', values: {count}, failures, error: failures > 0 || Boolean(report.denylist_error)};
      }
    }
  }
  const status = collectFeedback.status;
  node.hidden = !status;
  node.textContent = status ? t(status.key, status.values || {}) + (status.failures ? t('collect.sourceErrors', {count: fmt(status.failures)}) : '') : '';
  node.classList.toggle('collect-status-error', Boolean(status && status.error));
  if ($('collect-report')) $('collect-report').hidden = !status || status.key === 'collect.starting';
}

function collectPollFailed(error) {
  if (collectFeedback.pending || (collectFeedback.jobId && !collectFeedback.status?.key?.match(/collect\.(complete|empty|stopped|failed)$/))) {
    collectFeedback.status = {key: 'collect.disconnected', values: {reason: error.message}, error: true};
    renderCollectStatus();
  }
}

async function start(action, selection=null) {
  if (action === 'collect') {
    collectFeedback.pending = true;
    collectFeedback.jobId = null;
    collectFeedback.ignoreState = false;
    collectFeedback.status = {key: 'collect.starting'};
    renderCollectStatus();
  }
  try {
    let value = getSettings({collectOnly: action === 'collect'});
    const request = {action, settings:value};
    if (action === 'run' && $('check-as-collected')) {
      request.check_as_collected = $('check-as-collected').checked;
    }
    if (action === 'export') {
      value.sort = $('result-sort') ? $('result-sort').value : 'recommended';
      value.min_success = Number($('result-min') ? $('result-min').value : 1);
      value.top = Number($('result-top') ? $('result-top').value : 0);
      value.min_anonymity = $('result-anon') ? $('result-anon').value : 'any';
      value.protocol = $('result-protocol') ? $('result-protocol').value : 'all';
      value.max_latency = Number($('result-max-latency') ? $('result-max-latency').value : 0) || 0;
      value.countries = $('result-country') ? $('result-country').value : '';
      if ($('result-collection')?.value) value.collection = $('result-collection').value;     // The list on the screen.
      if (value.countries) Object.assign(request, resultState.countryRules);
      request.q = $('result-search') ? $('result-search').value.trim() : '';
      request.quick = activeQuickFilter();
      request.hosting = resultHostingFilter();
      if (selection !== null) request.selection = selection;
      else if (Object.keys(personalResultFilters()).length || $('result-network-type')?.value ||
          $('result-stable-only')?.value || isAttemptFilter(request.quick)) {
        if (resultState.loading || !resultState.digest) { toast(t('toast.scopeChanged'), true); return; }
        request.result_query = resultQuery();
        request.scope_digest = resultState.digest;
      }
    } else {
      syncResultControls();
    }
    setBusy(true);
    const startedJob = await api('/api/start', request);
    if (action === 'collect') {
      collectFeedback.jobId = startedJob.id;
      collectFeedback.pending = false;
      // The state stream can deliver even a finished job before the POST response.
      if (state.job?.id === startedJob.id) renderCollectStatus(state);
    }
    if (action !== 'export') settings = value;
    toast(action === 'export' ? t('toast.exporting') : t('toast.started'));
    if (action === 'collect') showTab('sources');
    await poll();
  } catch (error) {
    if (action === 'collect') {
      collectFeedback.pending = false;
      renderCollectStatus(null, error);
    }
    toast(error.message, true);
    setBusy(Boolean(state.running));
  }
}

function setBusy(active) {
  if ($('check-as-collected')) $('check-as-collected').disabled = active;
  ['start', 'resume', 'recheck', 'recheck-passing', 'collect', 'export'].forEach(id => {
    const el = $(id);
    if (el) el.disabled = active;
  });
  if ($('action-export-selected')) $('action-export-selected').disabled = active;
  if ($('action-ban-selected')) $('action-ban-selected').disabled = active;
  const stopBtn = $('stop');
  if (stopBtn) {
    stopBtn.disabled = !active;
    stopBtn.classList.toggle('active', Boolean(active));
  }
}

function duration(seconds) {
  if (seconds == null) return '—';
  if (seconds < 60) return t('duration.lessThanMinute');
  if (seconds < 3600) return t('duration.minutes', {count:Math.ceil(seconds / 60)});
  return t('duration.hours', {count:(seconds / 3600).toLocaleString(lang, {minimumFractionDigits:1, maximumFractionDigits:1})});
}

function anonymityCounts(report) {
  const info = report.anonymity;
  if (!info || !info.enabled) return '';
  const counts = info.counts || {};
  return t('anon.counts', {elite:fmt(counts.elite || 0), anonymous:fmt(counts.anonymous || 0), transparent:fmt(counts.transparent || 0)});
}

function makeQR(dataStr) {
  if (!dataStr) return '';
  const bytes = new TextEncoder().encode(dataStr);
  // Reed-Solomon level M tables. Each item is [block count, total codewords,
  // data codewords] for one block shape. The mobile URL is deliberately kept
  // within versions 1..10; returning an empty QR is safer than a truncated
  // code that a phone cannot decode.
  const RS = [
    [[1, 26, 16]], [[1, 44, 28]], [[1, 70, 44]], [[2, 50, 32]],
    [[2, 67, 43]], [[4, 43, 27]], [[4, 49, 31]],
    [[2, 60, 38], [2, 61, 39]], [[3, 58, 36], [2, 59, 37]],
    [[4, 69, 43], [1, 70, 44]]
  ];
  const ALIGN = [[], [6, 18], [6, 22], [6, 26], [6, 30], [6, 34],
                 [6, 22, 38], [6, 24, 42], [6, 26, 46], [6, 28, 50]];
  const countBits = version => version < 10 ? 8 : 16;
  const dataCodewords = version => RS[version - 1].reduce((sum, block) => sum + block[0] * block[2], 0);
  let version = 0;
  for (let candidate = 1; candidate <= RS.length; candidate++) {
    if (4 + countBits(candidate) + bytes.length * 8 <= dataCodewords(candidate) * 8) {
      version = candidate;
      break;
    }
  }
  if (!version) return '';
  const size = version * 4 + 17;

  const bits = [];
  const addBits = (value, count) => {
    for (let i = count - 1; i >= 0; i--) bits.push((value >>> i) & 1);
  };
  addBits(4, 4);                         // byte mode
  addBits(bytes.length, countBits(version));
  bytes.forEach(byte => addBits(byte, 8));
  const capacityBits = dataCodewords(version) * 8;
  for (let i = 0; i < 4 && bits.length < capacityBits; i++) bits.push(0);
  while (bits.length % 8) bits.push(0);
  let pad = 0xec;
  while (bits.length < capacityBits) {
    addBits(pad, 8);
    pad = pad === 0xec ? 0x11 : 0xec;
  }
  const data = [];
  for (let i = 0; i < bits.length; i += 8) {
    let byte = 0;
    for (let j = 0; j < 8; j++) byte = (byte << 1) | bits[i + j];
    data.push(byte);
  }

  const exp = new Uint8Array(512);
  const log = new Uint8Array(256);
  let x = 1;
  for (let i = 0; i < 255; i++) {
    exp[i] = x;
    exp[i + 255] = x;
    log[x] = i;
    x = (x << 1) ^ (x >= 128 ? 0x11d : 0);
  }
  const gfMul = (a, b) => (a === 0 || b === 0) ? 0 : exp[log[a] + log[b]];
  const blocks = [];
  let offset = 0;
  for (const [count, total, dataCount] of RS[version - 1]) {
    for (let i = 0; i < count; i++) {
      const block = data.slice(offset, offset + dataCount);
      offset += dataCount;
      const errorLength = total - dataCount;
      let generator = [1];
      for (let root = 0; root < errorLength; root++) {
        const next = Array(generator.length + 1).fill(0);
        for (let j = 0; j < generator.length; j++) {
          next[j] ^= gfMul(generator[j], exp[root]);
          next[j + 1] ^= generator[j];
        }
        generator = next;
      }
      generator.reverse();
      const work = [...block, ...Array(errorLength).fill(0)];
      for (let i = 0; i < block.length; i++) {
        const factor = work[i];
        if (factor) {
          for (let j = 0; j < generator.length; j++) {
            work[i + j] ^= gfMul(generator[j], factor);
          }
        }
      }
      blocks.push({data: block, error: work.slice(block.length)});
    }
  }
  const codewords = [];
  const maxData = Math.max(...blocks.map(block => block.data.length));
  const maxError = Math.max(...blocks.map(block => block.error.length));
  for (let i = 0; i < maxData; i++) {
    for (const block of blocks) if (i < block.data.length) codewords.push(block.data[i]);
  }
  for (let i = 0; i < maxError; i++) {
    for (const block of blocks) if (i < block.error.length) codewords.push(block.error[i]);
  }

  const grid = Array.from({length: size}, () => Array(size).fill(null));
  const isFunction = Array.from({length: size}, () => Array(size).fill(false));
  const setFunction = (row, column, value) => {
    grid[row][column] = Boolean(value);
    isFunction[row][column] = true;
  };
  const setFinder = (row, column) => {
    for (let dr = -1; dr <= 7; dr++) {
      for (let dc = -1; dc <= 7; dc++) {
        const r = row + dr, c = column + dc;
        if (r < 0 || r >= size || c < 0 || c >= size) continue;
        const inBox = dr >= 0 && dr <= 6 && dc >= 0 && dc <= 6;
        const black = inBox && (dr === 0 || dr === 6 || dc === 0 || dc === 6 ||
                               (dr >= 2 && dr <= 4 && dc >= 2 && dc <= 4));
        setFunction(r, c, black);
      }
    }
  };
  setFinder(0, 0);
  setFinder(0, size - 7);
  setFinder(size - 7, 0);
  for (const row of ALIGN[version - 1]) {
    for (const column of ALIGN[version - 1]) {
      if (isFunction[row][column]) continue;
      for (let dr = -2; dr <= 2; dr++) {
        for (let dc = -2; dc <= 2; dc++) {
          setFunction(row + dr, column + dc, Math.max(Math.abs(dr), Math.abs(dc)) !== 1);
        }
      }
    }
  }
  for (let i = 8; i < size - 8; i++) {
    if (!isFunction[6][i]) setFunction(6, i, i % 2 === 0);
    if (!isFunction[i][6]) setFunction(i, 6, i % 2 === 0);
  }

  const bch = (value, polynomial, shift) => {
    const degree = number => {
      let result = 0;
      while (number) { result += 1; number >>>= 1; }
      return result;
    };
    let remainder = value << shift;
    while (degree(remainder) - degree(polynomial) >= 0) {
      remainder ^= polynomial << (degree(remainder) - degree(polynomial));
    }
    return (value << shift) | remainder;
  };
  // Error-correction level M (00), mask pattern 0.
  const format = bch(0, 0x537, 10) ^ 0x5412;
  for (let i = 0; i < 15; i++) {
    const bit = ((format >>> i) & 1) !== 0;
    if (i < 6) setFunction(i, 8, bit);
    else if (i < 8) setFunction(i + 1, 8, bit);
    else setFunction(size - 15 + i, 8, bit);
    if (i < 8) setFunction(8, size - i - 1, bit);
    else if (i < 9) setFunction(8, 15 - i, bit);
    else setFunction(8, 15 - i - 1, bit);
  }
  setFunction(size - 8, 8, true);
  if (version >= 7) {
    const versionBits = bch(version, 0x1f25, 12);
    for (let i = 0; i < 18; i++) {
      const bit = ((versionBits >>> i) & 1) !== 0;
      setFunction(Math.floor(i / 3), i % 3 + size - 11, bit);
      setFunction(i % 3 + size - 11, Math.floor(i / 3), bit);
    }
  }

  let bitIndex = 0;
  let upward = true;
  for (let right = size - 1; right > 0; right -= 2) {
    if (right === 6) right -= 1;
    for (let vertical = 0; vertical < size; vertical++) {
      const row = upward ? size - 1 - vertical : vertical;
      for (let column = right; column >= right - 1; column--) {
        if (isFunction[row][column]) continue;
        let dark = bitIndex < codewords.length * 8 &&
          ((codewords[bitIndex >> 3] >>> (7 - (bitIndex & 7))) & 1) !== 0;
        if ((row + column) % 2 === 0) dark = !dark; // mask 000
        grid[row][column] = dark;
        isFunction[row][column] = true;
        bitIndex++;
      }
    }
    upward = !upward;
  }

  const quiet = 3;
  const fullSize = size + quiet * 2;
  let paths = '';
  for (let row = 0; row < size; row++) {
    for (let column = 0; column < size; column++) {
      if (grid[row][column]) paths += `M${column + quiet},${row + quiet}h1v1h-1z `;
    }
  }
  return `<svg viewBox="0 0 ${fullSize} ${fullSize}" width="160" height="160" xmlns="http://www.w3.org/2000/svg" class="qr-svg"><rect width="${fullSize}" height="${fullSize}" fill="#ffffff" rx="10"/><path d="${paths}" fill="#0f172a"/></svg>`;
}

function snapshotTime(value) {
  let timestamp = Number(value);
  if (!Number.isFinite(timestamp) && typeof value === 'string') timestamp = Date.parse(value) / 1000;
  if (!Number.isFinite(timestamp)) return '—';
  const milliseconds = timestamp > 1e12 ? timestamp : timestamp * 1000;
  return new Date(milliseconds).toLocaleString(lang);
}
