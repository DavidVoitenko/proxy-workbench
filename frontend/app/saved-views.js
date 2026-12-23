function setupTargetHealth() {
  const panel = $('target-health-dialog');
  if (!panel) return;
  const mode = $('target-health-mode'), status = $('target-health-status'), save = $('target-health-save');
  const summary = $('target-health-summary'), services = $('target-health-services'), refresh = $('target-health-refresh');
  const explorer = setupThresholdExplorer();
  const issues = setupTargetIssues(panel,services,invalidate);
  let seq = 0, report = null, outdated = false;

  function clear() {
    ++seq;
    report = null;
    issues.clear();
    explorer.clear();
    save.disabled = true;
    summary.hidden = true;
    services.innerHTML = '';
    status.textContent = '';
  }
  function invalidate() {
    clear();
    outdated = true;
    refresh.disabled = false;
    status.textContent = t('targetHealth.changed');
  }
  function render(data, targets) {
    if (!data.rows) {
      status.textContent = t('targetHealth.empty');
      return;
    }
    status.textContent = '';
    const signals = data.targets.filter(item => item.signal).length;
    const comparable = data.targets.some(item => item.comparable >= 5);
    $('target-health-note').textContent = t('targetHealth.' + (signals ? 'signals' : comparable ? 'quiet' : 'limited'),
      {count:fmt(signals)});
    $('target-health-scope').textContent = t('targetHealth.totals', {rows:fmt(data.rows), addresses:fmt(data.addresses),
      services:fmt(data.targets.length)});
    $('target-health-coverage').textContent = t('targetHealth.coverage', {aborted:fmt(data.aborted_rows),
      invalid:fmt(data.invalid_samples)});
    const sorted = data.targets.slice().sort((a,b) => Number(b.signal) - Number(a.signal) ||
      b.isolated - a.isolated || (b.attempts-b.successes) - (a.attempts-a.successes) || a.target - b.target);
    services.innerHTML = sorted.map((row,index) => targetHealthDetails(row, targets, index === 0)).join('');
    explorer.render(data,targets);
    summary.hidden = save.disabled = false;
    report = data;
  }
  async function load() {
    clear();
    if (resultState.loading || !resultState.digest || !resultData?.profile) {
      status.textContent = t(resultState.loading ? 'targetHealth.changed' : 'viewPair.noSnapshot');
      refresh.disabled = false;
      return;
    }
    const request = seq, digest = resultState.digest, revision = resultRevision;
    const {offset: _offset, ...query} = resultQuery();
    const targets = resultTargets;
    const choice = mode.value;
    status.textContent = t('activity.loading');
    refresh.disabled = true;
    try {
      const data = await api('/api/results/target-health', {mode:choice, scope_digest:digest, query, thresholds:true});
      if (request !== seq || !panel.open) return;
      if (revision !== resultRevision || digest !== resultState.digest) return invalidate();
      if (choice !== data.mode || data.targets.length !== targets.length) throw new Error();
      render(data, targets);
      if (report) issues.bind(report,{mode:choice,scope_digest:digest,query,revision,targets:targets.slice()});
    } catch (error) {
      if (request !== seq || !panel.open) return;
      if (error.code === 'scope_changed') return invalidate();
      status.textContent = t(error.code === 'snapshot_unavailable' ? 'viewPair.noSnapshot' : error.code === 'no_transfer' ? 'targetHealth.noTransfer' : 'targetHealth.failed');
    } finally {
      if (request === seq) refresh.disabled = false;
    }
  }
  function open() {
    if (panel.open) return;
    mode.value = 'all';
    outdated = false;
    $('threshold-explorer').open = $('threshold-comparison').open = false;
    $('target-health-method').open = false;
    panel.showModal();
    panel.scrollTop = 0;
    mode.focus();
    return load();
  }
  $('open-target-health').onclick = $('matrix-health').onclick = open;
  $('target-health-close').onclick = () => panel.close();
  panel.addEventListener('close', () => { if (!panel.open) clear(); });
  panel.addEventListener('resultschange', () => { if (panel.open) invalidate(); });
  mode.onchange = () => { if (!outdated) return load(); };
  refresh.onclick = async () => {
    if (refresh.disabled || !panel.open) return;
    if (outdated) {
      if (resultState.loading) return;
      refresh.disabled = true;
      await loadResults();
      if (!panel.open) return;
      outdated = false;
    }
    return load();
  };
  save.onclick = () => {
    if (report && panel.open && !save.disabled) return saveAsFallback(targetHealthCsv(report), 'service-diagnostics.csv');
  };
}

async function loadMatrix() {
  const panel = $('matrix-panel');
  if (!panel) return;
  panel.classList.remove('hidden');
  await loadResults();
  if (!panel.classList.contains('hidden')) panel.scrollIntoView({block: 'nearest'});
}

function renderMatrix(data) {
  const body = $('matrix-body');
  if (!body) return;
  const targets = data?.targets || [];
  const page = data?.matrix || [];
  const issuesOnly = $('matrix-issues')?.checked;
  const totals = targets.map(() => ({passed: 0, count: 0}));
  const lines = [];
  body.onclick = event => {
    const button = event.target.closest('[data-matrix-row]');
    if (!button || !body.contains(button) || data !== resultData || resultState.loading) return;
    const index = Number(button.dataset.matrixRow), service = Number(button.dataset.matrixService);
    const summary = data.rows?.[index];
    if (!summary?.detail_token || summary.proxy !== page[index]?.proxy || !targets[service]) return;
    const {offset:_offset, ...query} = resultQuery();
    return details(summary,false,{query, targets:targets.slice(), filter:'all', service});
  };
  for (const [index,row] of page.entries()) {
    const summary = data.rows?.[index];
    const inspect = (service,label,text) => {
      if (!summary?.detail_token || summary.proxy !== row.proxy) return text;
      const target = targets[service];
      const name = target.name || target.url || t('details.targetService',{number:service+1});
      const title = t('measure.inspectService',{name});
      const aria = `№${fmt((data.offset || 0)+index+1)} · ${row.proxy} · ${title} · ${label}`;
      return `<button type="button" class="matrix-inspect" data-matrix-row="${index}" data-matrix-service="${service}"
        aria-haspopup="dialog" aria-controls="details-dialog" title="${esc(title)}" aria-label="${esc(aria)}">${text}</button>`;
    };
    const groups = targets.map(() => []);
    for (const cell of row.cells) {
      if (Number.isInteger(cell.target) && groups[cell.target]) groups[cell.target].push(cell);
    }
    if (issuesOnly && groups.every(list => list.length && list.every(c => c.ok))) continue;
    const cells = groups.map((list, i) => {
      if (!list.length) return `<td class="matrix-cell unknown">${inspect(i,t(summary?.aborted ? 'targetHealth.skipped_rows' : 'targetHealth.missing_rows'),'—')}</td>`;
      const success = list.filter(c => c.ok);
      totals[i].passed += success.length;
      totals[i].count += list.length;
      const times = success.map(c => c.ms).filter(n => Number.isFinite(n) && n >= 0).sort((a,b) => a-b);
      const mid = Math.floor(times.length / 2);
      const median = times.length % 2 ? times[mid] : times.length ? (times[mid-1] + times[mid]) / 2 : null;
      const tone = success.length === list.length ? 'ok' : !success.length ? 'fail' : 'mixed';
      const ratio = fmt(success.length) + '/' + fmt(list.length);
      const label = t('details.passedRatio', {passed: fmt(success.length), total: fmt(list.length)});
      const delay = median == null ? '' : ' · ' + ms(fmt(median));
      return `<td class="matrix-cell ${tone}" title="${esc(label + delay)}">${inspect(i,label+delay,ratio+esc(delay))}</td>`;
    }).join('');
    const reliability = Number.isFinite(row.reliability) ? Math.round(row.reliability * 100) + '%' : '—';
    lines.push(`<tr><th scope="row" class="matrix-proxy">${esc(row.proxy)}</th>${cells}<td>${esc(reliability)}</td></tr>`);
  }
  const note = $('matrix-note');
  if (note) note.textContent = fmt(lines.length) + ' / ' + fmt(page.length);
  if (!targets.length || !lines.length) {
    const key = issuesOnly && page.length && targets.length ? 'results.matrixClear' : 'results.noneMatching';
    body.innerHTML = `<div class="matrix-empty">${esc(t(key))}</div>`;
    return;
  }
  const head = targets.map((target, i) => {
    const {passed, count} = totals[i];
    const label = count ? t('details.passedRatio', {passed: fmt(passed), total: fmt(count)}) : '—';
    const sign = typeof pwbServiceSign === 'object' && (pwbServiceSign.id(target.url) || pwbServiceSign.id(target.name))
      ? pwbServiceSign.html(target.url || target.name, target.name, 'xs') + ' '
      : '';
    return `<th scope="col" title="${esc(target.url)}"><span class="matrix-target-head">${sign}<span>${esc(target.name || target.url)}</span></span><br>${esc(label)}</th>`;
  }).join('');
  body.innerHTML = `<table class="matrix-table" aria-label="${esc(t('results.matrix'))}"><thead>
    <tr><th scope="col">${esc(t('col.proxy'))}</th>${head}<th scope="col">${esc(t('col.success'))}</th></tr>
    </thead><tbody>${lines.join('')}</tbody></table>`;
}

function syncSelectionScope(digest) {
  // An empty digest means the server did not report a scope this round;
  // treating it as a change would wipe the user's selection on a glitch.
  if (!digest) return;
  if (!resultState.selectionScope) { resultState.selectionScope = digest; return; }
  if (resultState.selectionScope !== digest && selectedProxies.size) {
    // F19: a selection never silently moves to another scope.
    selectedProxies.clear();
    document.querySelectorAll('.proxy-select-box').forEach(cb => { cb.checked = false; });
    if ($('select-all-proxies')) $('select-all-proxies').checked = false;
    updateSelectionUI();
    toast(t('results.selectionCleared'));
  }
  resultState.selectionScope = digest;
}

function applySavedView(view) {
  if (!view) return;
  const query = view.query || {};
  const value = (key, fallback = '') => {
    const saved = query[key];
    return String((Array.isArray(saved) ? saved[0] : saved) ?? fallback);
  };
  const minSuccess = value('min_success', 2 / 3);
  const minSelect = $('result-min');
  if (minSelect && !Array.from(minSelect.options).some(option => option.value === minSuccess)) {
    minSelect.add(new Option(`${Math.round(Number(minSuccess) * 100)}%`, minSuccess));
  }
  const collection = value('collection');
  const collectionSelect = $('result-collection');
  if (collection && collectionSelect && !Array.from(collectionSelect.options).some(option => option.value === collection)) {
    collectionSelect.add(new Option(`${collection} · ${t('col.scopeUnknown')}`, collection));
  }
  const controls = {
    'result-sort': value('sort', 'quality'),
    'result-min': minSuccess,
    'result-anon': value('min_anonymity', 'any'),
    'result-protocol': value('protocol', 'all'),
    'result-max-latency': value('max_latency', 0),
    'result-country': value('country'),
    'result-hosting': ['hide', 'exclude'].includes(value('hosting')) ? 'exclude' : 'keep',
    'result-network-type': value('network_type'),
    'result-stable-only': value('stable_only'),
    'result-collection': collection,
    'result-mark': value('mark'), 'result-tag': value('tag'), 'result-note-search': '',
    'result-search': value('q')
  };
  for (const [id, saved] of Object.entries(controls)) {
    const node = $(id);
    if (node) node.value = saved;
  }
  document.dispatchEvent?.(new Event('pwb:collection'));
  resultCountryComboboxInstance?.syncFromInput();
  if ($('personal-filters')) $('personal-filters').open = !!(value('mark') || value('tag'));
  const visualChip = value('filter_chip');
  const chip = value('quick') || (['fast', 'elite', 'socks5'].includes(visualChip) ? visualChip : 'all');
  document.querySelectorAll('#results-filter-chips .filter-chip').forEach(button => {
    button.classList.toggle('active', button.dataset.filter === chip);
  });
  setCountryRules(value('country_basis'), value('country_unknown'));
  resultState.view = value('view', 'fresh');
  if (Array.isArray(view.columns) && view.columns.length) applyColumns(view.columns);
  clearTimeout(searchTimer);
  offset = 0;
  loadResults();
  toast(t('results.viewApplied', {name: view.name}));
}

function renderSavedViews(views, selectedId) {
  const select = $('saved-views');
  if (!select) return;
  const current = selectedId ?? select.value;
  const incoming = Array.isArray(views) ? views : [];
  const previous = resultState.views;
  const label = t('results.views');
  // A state poll can change a query without changing any option labels.
  // Keep the new filters, but leave the native selector open and untouched.
  if (select._viewLabel !== label || previous.length !== incoming.length ||
      incoming.some((v, i) => previous[i].id !== v.id || previous[i].name !== v.name)) {
    select.innerHTML = `<option value="">${esc(label)}</option>` +
      incoming.map(view => `<option value="${esc(view.id)}">${esc(view.name)}</option>`).join('');
    select._viewLabel = label;
  }
  resultState.views = incoming;
  if (state) state.views = incoming;
  const chosen = incoming.some(view => view.id === current) ? current : '';
  if (select.value !== chosen) select.value = chosen;
}

function savedViewRows(view) {
  const q = view.query;
  const option = (id, value) => Array.from($(id)?.options || [])
    .find(item => item.value === String(value))?.textContent || String(value);
  const minimum = q.min_success ?? 2 / 3;
  const collection = q.collection && option('result-collection', q.collection);
  const mark = q.mark && option('result-mark', q.mark);
  const chip = q.quick || q.filter_chip;
  const columns = view.columns.map(key => t(COLUMN_LABELS[key])).join(', ');
  return [
    ['view.label', t(q.view === 'rejected' ? 'recovery.rejected' : 'view.' + (q.view || 'fresh'))],
    ['output.ranking', option('result-sort', q.sort || 'quality')],
    ['col.success', option('result-min', minimum) === String(minimum)
      ? fmt(Number(minimum) * 100) + '%' : option('result-min', minimum)],
    ['recovery.quick', chip && chip !== 'all' ? quickFilterLabel(chip, q.view || 'fresh') : ''],
    ['col.country', q.country],
    ['viewEdit.basis', q.country_basis && q.country_basis !== 'endpoint' ? t('viewEdit.' + q.country_basis) : ''],
    ['viewEdit.unknown', q.country_unknown && q.country_unknown !== 'exclude' ? t('viewEdit.' + q.country_unknown) : ''],
    ['filter.protocol', q.protocol && q.protocol !== 'all' ? q.protocol.toUpperCase() : ''],
    ['filter.maxLatency', Number(q.max_latency) > 0 ? fmt(q.max_latency) : ''],
    ['col.anonymity', q.min_anonymity && q.min_anonymity !== 'any' ? option('result-anon', q.min_anonymity) : ''],
    ['workspace.stability.title', q.stable_only === '1' ? t('workspace.personal.stableOnly') : ''],
    ['workspace.comparison.endpointType', q.network_type ? option('result-network-type', q.network_type) : ''],
    ['recovery.hosting', ['hide','exclude'].includes(q.hosting) ? t('filter.excludeHostingAction') : ''],
    ['imp.historyCollection', collection && collection !== q.collection ? collection + ' · ' + q.collection : q.collection],
    ['personal.mark', mark], ['personal.tag', q.tag], ['recovery.search', q.q],
    ['results.columns', columns]
  ];
}

function savedViewPreview(view, replacement, pair = false) {
  const before = savedViewRows(view);
  const after = replacement && savedViewRows(replacement);
  const rows = before.map(([label, old], index) => {
    const next = after?.[index][1];
    if (after ? (old || '') === (next || '') : !old) return '';
    return `<tr><th scope="row">${esc(t(label))}</th><td>${esc(old || '—')}</td>${
      after ? `<td>${esc(next || '—')}</td>` : ''}</tr>`;
  }).join('');
  if (!rows) return '';
  const headers = after ? `<thead><tr><th>${esc(t('viewEdit.field'))}</th>
    <th>${pair ? 'A' : esc(t('viewEdit.saved'))}</th><th>${pair ? 'B' : esc(t('viewEdit.current'))}</th></tr></thead>` : '';
  return `<table class="imp-table">${headers}<tbody>${rows}</tbody></table>`;
}

const viewMetrics = {
  addresses:'viewPair.addresses', rows:'viewPair.rows', fresh:'view.fresh', stale:'view.stale',
  rejected:'recovery.rejected', failed:'view.failed', unknown:'view.unknown',
  median_ms:'viewPair.median', p95_ms:'viewPair.p95', latency_samples:'viewPair.samples'
};

function viewComparisonCsv(data) {
  // Fixed codes and finite numbers only. No private filter text or view names.
  const lines = ['metric,A,B,combined'];
  const number = value => Number.isFinite(value) ? String(value) : '';
  for (const key of Object.keys(viewMetrics)) {
    lines.push([key, number(data.left[key]), number(data.right[key]), ''].join(','));
  }
  for (const key of ['left_only','shared','right_only','union']) {
    lines.push(key + ',,,' + number(data.overlap[key]));
  }
  lines.push('as_of_unix,,,' + number(data.as_of), 'published,,,' + (data.published ? 1 : 0));
  return new Blob([lines.join('\r\n') + '\r\n'], {type:'text/csv;charset=utf-8'});
}

function setupViewComparison(available, selected, reload) {
  const panel = $('view-comparison');
  if (!panel) return;
  const left = $('view-pair-left'), right = $('view-pair-right'), run = $('view-pair-run');
  const status = $('view-pair-status'), results = $('view-pair-results'), save = $('view-pair-save');
  const settings = $('view-pair-settings'), diff = $('view-pair-diff'), swap = $('view-pair-swap');
  const retry = $('view-pair-reload');
  let seq = 0, report = null, views = new Map(), stale = false;

  function reset() {
    ++seq;
    report = null;
    save.hidden = results.hidden = true;
    run.textContent = t('viewPair.run');
    const a = views.get(left.value), b = views.get(right.value);
    const same = !a || !b || a.id === b.id;
    run.disabled = stale || same;
    swap.disabled = stale || same;
    settings.hidden = same || stale;
    if (stale) return;
    status.textContent = views.size < 2 ? t('viewPair.needTwo') : same ? t('viewPair.distinct') : '';
    diff.innerHTML = same ? '' : savedViewPreview(a, b, true) || esc(t('viewPair.identical'));
  }

  function show(data) {
    const {overlap, as_of, published} = data;
    const time = new Date(as_of * 1000).toLocaleString(lang);
    status.textContent = t(published ? 'viewPair.published' : 'viewPair.legacy', {time});
    const {union, shared, left_only, right_only} = overlap;
    const ratio = union && new Intl.NumberFormat(lang, {style:'percent', maximumFractionDigits:1}).format(shared / union);
    $('view-pair-overlap').textContent = union
      ? t('viewPair.overlap', {shared:fmt(shared), total:fmt(union), ratio}) : t('viewPair.empty');
    $('view-pair-counts').innerHTML = [['left',left_only],['shared',shared],['right',right_only]]
      .map(([key, n]) => `<span class="imp-counter"><b>${fmt(n)}</b><span>${esc(t('pair.' + key))}</span></span>`).join('');
    const number = value => Number.isFinite(value) ? fmt(value) : '—';
    const rows = Object.entries(viewMetrics).map(([key,label]) => {
      const a = data.left[key], b = data.right[key];
      const delta = Number.isFinite(a) && Number.isFinite(b) ? b - a : null;
      const change = delta > 0 ? '+' + number(delta) : number(delta);
      return `<tr><th scope="row">${esc(t(label))}</th>
        <td>${number(a)}</td><td>${number(b)}</td><td>${change}</td></tr>`;
    }).join('');
    $('view-pair-table').innerHTML = `<table class="imp-table"><thead><tr>
      <th>${esc(t('viewPair.metric'))}</th><th>A</th><th>B</th><th>B − A</th>
      </tr></thead><tbody>${rows}</tbody></table>`;
    report = data;
    results.hidden = save.hidden = false;
    run.textContent = t('common.refresh');
  }

  function open(first) {
    if (panel.open) return;
    const items = available().filter(view => !view.unavailable);
    views = new Map(items.map(item => [item.id, item]));
    const a = views.has(first) ? first : items[0]?.id;
    const b = items.find(item => item.id !== a)?.id;
    const options = items.map(view => `<option value="${esc(view.id)}">${esc(view.name)}</option>`).join('');
    left.innerHTML = right.innerHTML = options;
    left.value = a || '';
    right.value = b || '';
    left.disabled = right.disabled = items.length < 2;
    settings.open = false;
    retry.hidden = true;
    stale = false;
    reset();
    panel.showModal();
    panel.scrollTop = 0;
    (run.disabled ? $('view-pair-close') : right).focus();
  }

  $('view-compare').onclick = () => open($('saved-views').value);
  $('view-compare-from').onclick = () => open(selected()?.id);
  $('view-pair-close').onclick = () => panel.close();
  panel.addEventListener('close', () => {
    if (panel.open) return;
    ++seq;
    views.clear();
    report = null;
    left.innerHTML = right.innerHTML = diff.innerHTML = $('view-pair-table').innerHTML = '';
  });
  left.onchange = right.onchange = reset;
  swap.onclick = () => {
    if (swap.disabled) return;
    const prior = report;
    [left.value, right.value] = [right.value, left.value];
    reset();
    if (prior) {
      const {left_only, right_only} = prior.overlap;
      show({...prior, left:prior.right, right:prior.left,
        overlap:{...prior.overlap, left_only:right_only, right_only:left_only}});
    }
  };
  run.onclick = async () => {
    if (run.disabled || !panel.open) return;
    reset();
    const request = seq;
    run.disabled = true;
    status.textContent = t('activity.loading');
    const reference = ({id, revision}) => ({id, revision});
    try {
      const data = await api('/api/views/compare', {
        left:reference(views.get(left.value)), right:reference(views.get(right.value))
      });
      if (request === seq && panel.open) show(data);
    } catch (error) {
      if (request !== seq || !panel.open) return;
      stale = error.code === 'view_changed';
      if (stale) {
        left.disabled = right.disabled = swap.disabled = settings.hidden = true;
        retry.hidden = false;
      }
      const key = stale ? 'viewEdit.changed' : error.code === 'snapshot_unavailable' ? 'viewPair.noSnapshot'
        : error.code === 'collection_missing' ? 'viewPair.noCollection' : 'viewPair.failed';
      status.textContent = t(key);
    } finally {
      if (request === seq) run.disabled = stale;
    }
  };
  retry.onclick = () => { panel.close(); return reload(); };
  save.onclick = () => {
    if (report && panel.open) return saveAsFallback(viewComparisonCsv(report), 'view-comparison.csv');
  };
}

function setupViewManager() {
  const dialog = $('view-manager'), select = $('saved-views');
  if (!dialog || !select) return;
  const search = $('view-search'), list = $('view-entries'), range = $('view-range');
  const message = $('view-message'), input = $('view-new-name'), submit = $('view-submit');
  const pageSize = 10;
  let rows = [], page = 0, request = 0, busy = false, current = null, operation = '', snapshot = null;
  setupViewComparison(() => rows.map(row => row.view), () => current, () => refresh(current?.id));
  const title = view => view.unavailable ? t('viewEdit.unavailable') + ' · ' + view.id : view.name;
  const showError = key => { message.textContent = t(key); };
  const editorKeys = {create:'results.viewSave', rename:'viewEdit.rename', duplicate:'viewEdit.duplicate',
    update:'viewEdit.update', delete:'common.delete'};

  function renderList(restore) {
    const words = search.value.trim().toLowerCase().split(/\s+/);
    const matches = rows.filter(row => words.every(word => row.search.includes(word)));
    page = Math.max(0, Math.min(page, Math.ceil(matches.length / pageSize) - 1));
    const start = page * pageSize, visible = matches.slice(start, start + pageSize);
    $('view-prev').disabled = page === 0;
    $('view-next').disabled = start + pageSize >= matches.length;
    range.textContent = !rows.length ? t('viewEdit.empty') : !visible.length ? t('fix.none')
      : t('fix.range', {start:fmt(start + 1), end:fmt(start + visible.length), count:fmt(matches.length)});
    list.innerHTML = visible.map(({view, description}, index) => `<div class="maint-row">
      <div class="view-description"><strong>${esc(title(view))}</strong>
        <p class="hint">${esc(description)}</p></div>
      <button type="button" class="button light chip" data-open-view="${index}">${esc(t('viewEdit.open'))}</button>
    </div>`).join('');
    list.scrollTop = 0;
    list.querySelectorAll('[data-open-view]').forEach(button => {
      const row = visible[Number(button.dataset.openView)];
      button.onclick = () => showDetails(row.view);
      if (row.view.id === restore) button.focus();
    });
  }

  function indexView(view, names) {
    const q = view.query || {};
    const collection = q.collection && names.get(q.collection);
    const description = view.unavailable ? '' : [
      t(q.view === 'rejected' ? 'recovery.rejected' : 'view.' + (q.view || 'fresh')), q.country,
      q.protocol && q.protocol !== 'all' ? q.protocol.toUpperCase() : '',
      collection || q.collection, q.tag && '#' + q.tag
    ].filter(Boolean).join(' · ');
    return {view, description, search:[title(view), description, q.collection, q.q].join(' ').toLowerCase()};
  }

  function browse() {
    const restore = current?.id;
    current = snapshot = null;
    operation = '';
    message.textContent = '';
    $('view-reload').hidden = $('view-details').hidden = true;
    $('view-list').hidden = false;
    $('view-title').textContent = t('results.views');
    search.focus();
    renderList(restore);
  }

  async function refresh(restore = '') {
    if (busy) return;
    const seq = ++request;
    rows = [];
    browse();
    range.textContent = t('activity.loading');
    $('view-compare').disabled = search.disabled = $('view-refresh').disabled = true;
    if ($('view-merge')) $('view-merge').disabled = true;
    try {
      const data = await api('/api/views/manage');
      if (!dialog.open || request !== seq) return;
      const names = new Map(Array.from($('result-collection')?.options || [], option => [option.value, option.textContent]));
      $('view-compare').disabled = false;
      rows = data.views.map(view => indexView(view, names));
      const target = rows.find(row => row.view.id === restore);
      if (target) showDetails(target.view);
      else {
        renderList();
        if (restore) showError('viewEdit.gone');
      }
    } catch {
      if (request === seq && dialog.open) {
        range.textContent = '';
        showError('views.fileUnavailable');
      }
    } finally {
      if (request === seq) {
        search.disabled = $('view-refresh').disabled = false;
        if ($('view-merge')) $('view-merge').disabled = false;
        if (dialog.open && !current) search.focus();
      }
    }
  }

  function showDetails(view, op = '') {
    if (busy) return;
    const writeFilters = op === 'create' || op === 'update';
    if (writeFilters && $('result-note-search')?.value.trim()) {
      if (dialog.open) showError('personal.private');
      else toast(t('personal.private'), true);
      return;
    }
    operation = op;
    current = view;
    snapshot = null;
    if (writeFilters) {
      const {offset: _offset, ...query} = resultQuery();
      query.filter_chip = activeResultChip();
      snapshot = {query, columns:[...(resultState.columns || compactColumns(Object.keys(COLUMN_LABELS)))]};
    }
    $('view-list').hidden = $('view-reload').hidden = true;
    $('view-details').hidden = false;
    $('view-title').textContent = t(editorKeys[op] || 'results.views');
    $('view-name').textContent = view ? title(view) : '';
    $('view-back').hidden = !!op;
    $('view-actions').hidden = !!op;
    for (const id of ['view-apply','view-update','view-rename','view-duplicate','view-compare-from']) $(id).hidden = !!view?.unavailable;
    const named = ['create','duplicate','rename'].includes(op);
    $('view-name-field').hidden = !named;
    input.value = op === 'rename' ? view.name : op === 'duplicate' ? t('viewEdit.copyName', {name:view.name}).slice(0,80) : '';
    const preview = $('view-preview');
    preview.innerHTML = view?.unavailable ? '' : savedViewPreview(view || snapshot, op === 'update' ? snapshot : null);
    preview.scrollTop = 0;
    const same = op === 'update' && !preview.innerHTML;
    const hint = op === 'delete' ? 'deleteHint' : view?.unavailable ? 'hidden' :
      same ? 'same' : op === 'update' ? 'updateHint' : op === 'create' ? 'createHint' : '';
    $('view-guidance').textContent = hint ? t('viewEdit.' + hint) : '';
    $('view-confirm').hidden = !op;
    submit.textContent = op === 'update' ? t('viewEdit.replace') : t(editorKeys[op]);
    submit.hidden = same;
    submit.disabled = same || (named && !input.value.trim());
    message.textContent = '';
    if (!dialog.open) dialog.showModal();
    dialog.scrollTop = 0;
    (named ? input : op ? $('view-cancel') : $('view-back')).focus();
  }

  function setBusy(value) {
    busy = value;
    for (const id of ['view-close','view-submit','view-cancel','view-new-name']) $(id).disabled = value;
  }

  async function save() {
    if (busy || !operation || submit.disabled || submit.hidden || !dialog.open) return;
    const body = {op:operation};
    if (current) Object.assign(body, {id:current.id, revision:current.revision});
    if (snapshot) Object.assign(body, snapshot);
    if (!$('view-name-field').hidden) {
      body.name = input.value.trim();
      if (!body.name) return;
    }
    setBusy(true);
    message.textContent = t('viewEdit.saving');
    let result;
    try {
      result = await api('/api/views/manage', body);
    } catch (error) {
      setBusy(false);
      if (!dialog.open) return;
      if (error.code === 'name_conflict') {
        showError('viewEdit.taken');
        input.focus();
      } else if (error.code === 'view_changed') {
        showError('viewEdit.changed');
        $('view-reload').hidden = false;
        submit.disabled = true;
      } else showError(error.code === 'unsafe_view' ? 'views.checkCredentials'
        : error.status === 400 ? 'viewEdit.invalid' : 'views.fileUnavailable');
      return;
    }
    setBusy(false);
    const saved = result.view;
    const views = resultState.views.slice();
    const at = views.findIndex(item => item.id === (result.removed || saved.id));
    if (result.removed) {
      if (at >= 0) views.splice(at, 1);
    } else if (at < 0) views.push(saved);
    else views[at] = saved;
    const updatesTable = body.op === 'create' || body.op === 'update';
    renderSavedViews(views, updatesTable ? saved.id : undefined);
    toast(result.removed ? t('results.viewDeleted') : t('results.viewSaved', {name:saved.name}));
    if (!dialog.open) return;
    if (body.op === 'create') { dialog.close(); return; }
    await refresh(result.removed || body.op === 'update' ? '' : saved.id);
    if (dialog.open && !message.textContent) message.textContent = t('viewEdit.savedChanges');
  }

  submit.onclick = save;
  select.onchange = () => applySavedView(resultState.views.find(item => item.id === select.value));
  $('save-view').onclick = () => showDetails(null, 'create');
  $('manage-views').onclick = () => {
    if (busy || dialog.open) return;
    search.value = '';
    page = 0;
    dialog.showModal();
    return refresh();
  };
  $('view-apply').onclick = () => {
    if (!current || current.unavailable) return;
    const view = current;
    const updated = resultState.views.slice();
    const at = updated.findIndex(item => item.id === view.id);
    if (at < 0) updated.push(view);
    else updated[at] = view;
    renderSavedViews(updated, view.id);
    dialog.close();
    applySavedView(view);
  };
  $('view-back').onclick = browse;
  for (const op of ['rename','duplicate','update','delete']) {
    $(op === 'delete' ? 'delete-view' : 'view-' + op).onclick = () => showDetails(current, op);
  }
  input.oninput = () => { if (!busy) submit.disabled = !$('view-reload').hidden || !input.value.trim(); };
  $('view-cancel').onclick = () => {
    if (current) showDetails(current);
    else dialog.close();
  };
  $('view-refresh').onclick = () => refresh();
  $('view-reload').onclick = () => refresh(current?.id);
  $('view-prev').onclick = () => { page--; renderList(); };
  $('view-next').onclick = () => { page++; renderList(); };
  search.oninput = () => { page = 0; renderList(); };
  $('view-close').onclick = () => { if (!busy) dialog.close(); };
  dialog.addEventListener('cancel', event => { if (busy) event.preventDefault(); });
  dialog.addEventListener('close', () => {
    if (dialog.open) return;
    ++request;
    rows = [];
    snapshot = current = null;
    search.value = input.value = list.innerHTML = $('view-preview').innerHTML = '';
    $('view-name').textContent = message.textContent = '';
    search.disabled = $('view-refresh').disabled = false;
    if ($('view-merge')) $('view-merge').disabled = false;
  });
}
