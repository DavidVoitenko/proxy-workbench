const resultFilterDefaults = {
  mark: '', tag: '', note_q: '',
  q: '', country: '', country_basis: '', country_unknown: '', quick: '', protocol: 'all', min_anonymity: 'any',
  max_latency: 0, hosting: '', network_type: '', stable_only: '', min_success: '0'
};
const resultFilterFields = {
  mark:'result-mark', tag:'result-tag', note_q:'result-note-search',
  q: 'result-search', country: 'result-country', protocol: 'result-protocol',
  min_anonymity: 'result-anon', max_latency: 'result-max-latency',
  hosting: 'result-hosting', network_type: 'result-network-type', stable_only: 'result-stable-only', min_success: 'result-min'
};
let previousResultFilters = null;

function filterContext(data) {
  // Undo belongs to one scope and the exact controls left by the action.
  return JSON.stringify([data?.generation, data?.profile, data?.collection, resultQuery(), activeResultChip()]);
}

const NON_COUNTRY_CODES = new Set(['XX', 'T1', 'AP', 'EU', 'UN', 'ZZ']);

function singleCountryCode(value) {
  const clean = String(value || '').trim().toUpperCase();
  return /^[A-Z]{2}$/.test(clean) && !NON_COUNTRY_CODES.has(clean) ? clean : '';
}

// The table of countries in unblock.js calls it too.
function openProxiesForCountry(code) {
  const country = singleCountryCode(code);
  if (!country) return;
  for (const [key, id] of Object.entries(resultFilterFields)) {
    if (key === 'min_success' || !$(id)) continue;
    if (key === 'country') $(id).value = country;
    else if (key === 'hosting') $(id).value = 'keep';
    else $(id).value = resultFilterDefaults[key] ?? '';
  }
  if ($('result-collection')) $('result-collection').value = '';
  resultCountryComboboxInstance?.syncFromInput();
  if (globalThis.pwbCheck?.narrowed?.()) globalThis.pwbCheck.reset();
  document.querySelectorAll('#results-filter-chips .filter-chip').forEach(button => {
    button.classList.toggle('active', button.dataset.filter === 'all');
  });
  setCountryRules('endpoint', 'exclude');
  resultState.view = 'fresh';
  document.querySelectorAll('#results-view-tabs .view-tab').forEach(button => {
    const active = button.dataset.view === 'fresh';
    button.classList.toggle('active', active);
    button.setAttribute('aria-pressed', String(active));
  });
  offset = 0;
  previousResultFilters = null;
  clearTimeout(searchTimer);
  if (currentTab === 'results') loadResults();
  else showTab('results');
}

function searchProxiesForCountry(code) {
  const country = singleCountryCode(code);
  if (!country) return;
  const quickField = $('quick-countries');
  if (quickField) {
    quickField.value = country;
    quickField.dispatchEvent(new Event('change'));
  }
  const scanField = $('countries');
  if (scanField) {
    scanField.value = country;
    if (typeof countriesComboboxInstance !== 'undefined' && countriesComboboxInstance) {
      countriesComboboxInstance.syncFromInput();
    }
  }
  showTab('scan');
  const layout = document.documentElement?.dataset?.shellLayout;
  const useAdvanced = layout ? layout === 'advanced' : document.documentElement?.dataset?.shellMode === 'advanced';
  const btn = $(useAdvanced ? 'start' : 'quick-run');
  if (btn && !btn.disabled && !state.running) btn.click();
  else if (!useAdvanced && state.running && $('stop')) $('stop').focus({preventScroll: true});
  else btn?.focus({preventScroll: true});
}

function changeResultFilter(action) {
  if (resultState.loading || !resultData) return;
  const before = resultQuery();
  const chip = activeResultChip();
  let next = {...before, offset:0};
  let nextChip = chip;
  if (action === 'undo') {
    if (!previousResultFilters || previousResultFilters.context !== filterContext(resultData)) return;
    next = previousResultFilters.query;
    nextChip = previousResultFilters.chip;
    previousResultFilters = null;
  } else {
    if (action === 'all_rows') next.view = 'all';
    else if (action === 'rejected') next.view = 'rejected';
    else if (action === 'clear_marks') Object.assign(next, {mark:'', tag:'', note_q:''});
    else if (action === 'reset') {
      next = {...next, ...resultFilterDefaults, min_success:before.min_success};
      nextChip = 'all';
    } else if (Object.hasOwn(resultFilterDefaults, action)) {
      next[action] = resultFilterDefaults[action];
      const chipKey = {fast:'max_latency', elite:'min_anonymity', socks5:'protocol'}[chip] || 'quick';
      if (chipKey === action) nextChip = 'all';
    } else return;
  }
  for (const [key, id] of Object.entries(resultFilterFields)) {
    if (before[key] === next[key] || !$(id)) continue;
    $(id).value = key === 'hosting' ? (next[key] === 'hide' ? 'exclude' : 'keep') : (next[key] ?? '');
  }
  if (before.country !== next.country) resultCountryComboboxInstance?.syncFromInput();
  if (nextChip !== chip) {
    document.querySelectorAll('#results-filter-chips .filter-chip').forEach(button => {
      button.classList.toggle('active', button.dataset.filter === nextChip);
    });
  }
  setCountryRules(next.country_basis, next.country_unknown);
  resultState.view = next.view;
  offset = next.offset;
  if (action !== 'undo') previousResultFilters = {query:before, chip, context:filterContext(resultData)};
  clearTimeout(searchTimer);
  loadResults();
}

function unreadableResultsOnly(data) {
  return data?.skipped_invalid > 0 && data.filter_stats?.in_scope === 0;
}

function renderReadWarning(data) {
  const panel = $('result-read-warning');
  if (!panel) return;
  const message = $('result-read-message'), retry = $('result-read-retry'), backups = $('result-read-backups');
  const count = data?.skipped_invalid;
  panel.hidden = !Number.isSafeInteger(count) || count < 1;
  message.textContent = panel.hidden ? '' : t('recovery.skippedInvalid',{count:fmt(count)});
  retry.onclick = panel.hidden ? null : () => {
    if (!resultState.loading) return loadResults();
  };
  backups.onclick = panel.hidden ? null : () => {
    const heading = $('backup-list-heading');
    if (!heading || resultState.loading) return;
    showTab('help');
    heading.focus({preventScroll:true});
    heading.scrollIntoView({block:'center'});
  };
}

function renderResultFilters(data) {
  renderReadWarning(data);
  const summary = $('result-filter-summary');
  const help = $('result-filter-help');
  if (!summary || !help) return;
  const query = resultQuery();
  const usable = data && data.snapshot_state !== 'broken' && data.profile;
  if (!usable || previousResultFilters?.context !== filterContext(data)) previousResultFilters = null;
  const button = (action, text) => `<button class="button light chip" type="button" data-result-filter="${action}">${esc(text)}</button>`;
  const selected = id => $(id)?.selectedOptions?.[0]?.textContent || $(id)?.value || '';
  const caption = {
    mark: t('personal.mark'), tag: t('personal.tag'), note_q: t('personal.note'),
    country_basis:t('viewEdit.basis'), country_unknown:t('viewEdit.unknown'),
    q: t('recovery.search'), country: t('col.country'), protocol: t('recovery.protocol'),
    quick: t('recovery.quick'), max_latency: t('col.latency'), min_anonymity: t('col.anonymity'),
    hosting: t('recovery.hosting'), network_type: t('workspace.comparison.endpointType'),
    stable_only: t('workspace.stability.title'), min_success: t('col.success')
  };
  const labels = {
    mark: selected('result-mark'), tag: query.tag || '', note_q: t('personal.active'),
    country_basis:t('viewEdit.' + query.country_basis), country_unknown:t('viewEdit.' + query.country_unknown),
    q: query.q.slice(0, 100), country: query.country, protocol: query.protocol.toUpperCase(),
    quick: query.quick && quickFilterLabel(query.quick, query.view),
    max_latency: query.max_latency > 0 ? t('recovery.latency', {value:fmt(query.max_latency)}) : '',
    min_anonymity: selected('result-anon'), hosting: selected('result-hosting'),
    network_type: selected('result-network-type'), stable_only: selected('result-stable-only'),
    min_success: selected('result-min')
  };
  const active = Object.keys(resultFilterDefaults).filter(key => key === 'min_success'
    ? Number(query[key]) > 0 : (query[key] ?? '') !== resultFilterDefaults[key]);
  const actions = active.map(key => button(key, key === 'min_success'
    ? t('recovery.threshold', {value:labels[key]}) : t('recovery.remove', {name:caption[key], value:labels[key]})));
  if (active.some(key => key !== 'min_success')) actions.push(button('reset', t('recovery.reset')));
  if (previousResultFilters) actions.push(button('undo', t('recovery.undo')));
  summary.innerHTML = usable && actions.length ? `<strong>${esc(t('recovery.active'))}</strong> ${actions.join(' ')}` : '';
  summary.hidden = !summary.innerHTML;
  const handle = event => {
    const target = event.target.closest('[data-result-filter]');
    if (target?.dataset.resultFilter === 'diagnostics') {
      showTab('help');
      const heading = $('diag-heading');
      heading.focus({preventScroll:true});
      heading.scrollIntoView({block:'center'});
    } else if (target?.dataset.resultFilter === 'reference-issues') {
      $('open-local-failures')?.dispatchEvent(new CustomEvent('pwb:reference-issues', {detail:query.quick}));
    } else if (target?.dataset.resultFilter === 'search_country') {
      searchProxiesForCountry(query.country);
    } else if (target) changeResultFilter(target.dataset.resultFilter);
  };
  summary.onclick = help.onclick = handle;
  const stats = data?.filter_stats;
  const counts = data?.counts || {};
  const messages = [];
  const byAttempt = query.quick && isAttemptFilter(query.quick);
  if (usable && byAttempt && query.quick.startsWith('reference_')) {
    messages.push(esc(uiLabel('verify.info')));
    if (data.published && query.quick !== 'reference_matched') {
      messages.push(esc(uiLabel('failures.hint')), button('reference-issues', uiLabel('failures.title')));
    }
  } else if (usable && byAttempt) {
    messages.push(esc(t(data.published ? 'filter.publishedAttempts' : 'filter.localAttempts')));
    messages.push(button('diagnostics', t('diag.inspect')));
  }
  if (data?.view === 'rejected' && data.total && stats) {
    const reasons = Object.entries(stats.rejected).filter(([, count]) => count > 0)
      .map(([key, count]) => (caption[key] || t('recovery.other')) + ' · ' + fmt(count));
    messages.push(esc(t('recovery.whyRejected', {reasons:reasons.join(', ')})));
  } else if (data && !data.total) {
    if (data.snapshot_state === 'broken') messages.push(esc(t('results.snapshotBroken')));
    else if (!data.profile) messages.push(esc(t('recovery.noData')));
    else if (unreadableResultsOnly(data)) messages.push(esc(t('recovery.unreadable')));
    else if (stats && !stats.in_scope) {
      messages.push(esc(t(data.collection ? 'recovery.emptyCollection' : 'recovery.emptyScope')));
    } else if (stats) {
      const byView = counts.all > 0;
      messages.push(esc(t(byView ? 'recovery.view' : 'recovery.filters', {count:fmt(stats.in_scope)})));
      const blockers = Object.entries({...stats.hidden, ...(data.view === 'fresh' ? stats.rejected : {})})
        .filter(([key, count]) => count > 0 && caption[key] && active.includes(key));
      if (blockers.length) {
        const parts = blockers.map(([key, count]) => caption[key] + ' · ' + fmt(count));
        messages.push(esc(t('recovery.reasons', {reasons:parts.join(', ')})));
      }
      if (byView) {
        const statuses = ['fresh','stale','failed','unknown','rejected'].filter(key => counts[key] > 0)
          .map(key => t(key === 'rejected' ? 'col.rejected' : 'view.' + key) + ' · ' + fmt(counts[key]));
        messages.push(esc(t('recovery.status', {statuses:statuses.join(', ')})));
        if (counts.rejected && data.view !== 'rejected') {
          messages.push(button('rejected', t('recovery.openRejected', {count:fmt(counts.rejected)})));
        }
        if (data.view !== 'all') messages.push(button('all_rows', t('recovery.showAll', {count:fmt(counts.all)})));
      }
    }
    const countryCode = data.snapshot_state !== 'broken' ? singleCountryCode(query.country) : '';
    if (countryCode && data.view !== 'rejected' && !counts.fresh) {
      const countryLabel = getCountryName(countryCode) || countryCode;
      messages.push(
        esc(t('shell.countryEmptyDesc', {country: countryLabel})) + ' ' +
        button('search_country', t('shell.countrySearchStart', {country: countryLabel}))
      );
    }
  }
  if (usable && !byAttempt && !data.total && !data.collection && data.view === 'fresh' && !counts.all &&
      !Object.values(stats?.hidden || {}).some(n => n > 0)) messages.push(button('diagnostics', t('diag.inspect')));
  help.innerHTML = messages.map(line => `<div>${line}</div>`).join('');
  help.hidden = !messages.length;
}

const regionBuckets = ['fresh', 'stale', 'failed', 'unknown', 'rejected'];

function renderCountryDistribution(data) {
  const card = $('country-distribution-card');
  if (!card) return;
  const rows = data?.regions || [];
  const total = data?.total || 0;
  card.classList.toggle('hidden', !rows.length || !total);
  if (!rows.length || !total) {
    $('region-table').innerHTML = $('country-distribution-bar').innerHTML = $('country-bar-stats').innerHTML = '';
    $('region-details').ontoggle = $('region-order').onchange = null;
    $('region-clear').onclick = $('region-table').onclick = $('region-save').onclick = null;
    return;
  }
  const percent = new Intl.NumberFormat(lang, {style: 'percent', maximumFractionDigits: 1});
  const share = count => percent.format(count / total);
  const title = code => code ? getCountryName(code) : t('regions.unlocated');
  const label = code => (code ? getCountryFlag(code) + ' ' : '') + esc(code || t('regions.unlocated'));
  const colors = ['#3b82f6', '#10b981', '#f59e0b', '#8b5cf6', '#ec4899', '#06b6d4', '#64748b'];
  const segments = rows.slice(0, 10);
  if (rows.length > segments.length) {
    segments.push({other: true, total: total - segments.reduce((sum, row) => sum + row.total, 0)});
  }
  const bar = $('country-distribution-bar');
  bar.innerHTML = segments.map(item => {
    const name = item.other ? t('regions.other') : title(item.country);
    return `<div class="country-bar-seg" title="${esc(name)} · ${fmt(item.total)} (${share(item.total)})"></div>`;
  }).join('');
  Array.from(bar.children).forEach((segment, index) => {
    segment.style.flex = String(segments[index].total);
    segment.style.background = colors[index % colors.length];
  });
  $('country-bar-stats').innerHTML = rows.slice(0, 5).map(row =>
    `<span class="country-stat-item" title="${esc(title(row.country))}"><b>${label(row.country)}</b> <em>${share(row.total)}</em></span>`
  ).join(' ');
  $('region-scope').textContent = t('regions.scope', {total:fmt(total)});
  const picker = $('result-country');
  const clear = $('region-clear');
  clear.disabled = !picker.value.trim();
  const selectCountry = code => {
    if (code && (resultState.countryRules?.country_basis || resultState.countryRules?.country_unknown)) {
      setCountryRules('endpoint', 'exclude');
    }
    picker.value = code;
    resultCountryComboboxInstance?.syncFromInput();
    offset = 0;
    loadResults();
  };
  clear.onclick = () => selectCountry('');
  const order = $('region-order');
  const details = $('region-details');
  const table = $('region-table');
  const sorted = () => [...rows].sort((a, b) => b[order.value] - a[order.value] || b.total - a.total);
  const render = () => {
    if (!details.open) return;
    const columns = ['col.country', 'regions.count', 'regions.share', 'view.fresh', 'view.stale',
                     'view.failed', 'view.unknown', 'col.rejected'];
    const headers = columns.map(key => `<th scope="col">${esc(t(key))}</th>`).join('');
    const lines = sorted().map(row => {
      const code = row.country;
      const name = code ? `${label(code)} · ${esc(title(code))}` : esc(title(code));      // With the picture of the flag.
      const button = code ? `<button type="button" class="button text chip" data-region="${esc(code)}"
        aria-label="${esc(t('regions.show', {country: `${code} · ${title(code)}`}))}">${name}</button>` : name;
      const cells = regionBuckets.map(key => `<td>${fmt(row[key])}</td>`).join('');
      return `<tr><th scope="row">${button}</th><td>${fmt(row.total)}</td><td>${share(row.total)}</td>${cells}</tr>`;
    }).join('');
    table.innerHTML = `<table class="matrix-table" aria-label="${esc(t('results.geoBarTitle'))}">
      <thead><tr>${headers}</tr></thead><tbody>${lines}</tbody></table>`;
  };
  table.onclick = event => {
    const code = event.target.closest('[data-region]')?.dataset.region;
    if (code && /^[A-Z]{2}$/.test(code)) selectCountry(code);
  };
  order.onchange = render;
  details.ontoggle = render;
  render();
  $('region-save').onclick = () => saveAsFallback(regionCsv(sorted()), 'country-summary.csv');
}

function regionCsv(rows) {
  // The download contains aggregate numbers and ISO codes only.
  const values = rows.map(row => {
    const code = /^[A-Z]{2}$/.test(row.country) ? row.country : '';
    const counts = ['total', ...regionBuckets].map(key => Number.isSafeInteger(row[key]) ? row[key] : 0);
    return [code, ...counts].join(',');
  });
  const lines = [['country', 'total', ...regionBuckets].join(','), ...values];
  return new Blob([lines.join('\r\n') + '\r\n'], {type:'text/csv;charset=utf-8'});
}

// Defect 23 / R18.  The quick test is a diagnostic probe: it states its volume
// and stores nothing, so the answer must not read as if the row were refreshed.
// The refresh is offered as its own action, with the server's own wording.
function offerFullRecheck(quickButton, proxy, result) {
  const scope = result && result.scope;
  if (!quickButton || !scope || scope.recheck_action !== 'recheck') return null;
  const row = quickButton.closest ? quickButton.closest('tr') : null;
  const group = (row && row.querySelector('.row-actions-group')) || quickButton.parentElement;
  if (!group) return null;
  if (group.querySelector('[data-recheck-proxy]')) return group.querySelector('[data-recheck-proxy]');
  const note = scope.recheck_note || t('quick.recheckNote');
  const button = document.createElement('button');
  button.type = 'button';
  button.className = 'button chip recheck-btn';
  button.dataset.recheckProxy = proxy;
  button.textContent = '⟳';
  button.title = `${t('quick.recheckFull')} — ${note}`;
  button.setAttribute('aria-label', `${t('quick.recheckFull')}: ${proxy}`);
  group.appendChild(button);
  return button;
}

// Pin only one numeric explanation, never the full result, samples or annotations.
let rankingPin = null;

function rankingEvidence(row) {
  const part = row?.recommendation;
  return part && part.score === row.recommended &&
    ['quality','checks','passes','families','known_sources','source_relative',
      'uptime_factor','rarity_factor','source_factor','score'].every(key => Number.isFinite(part[key]))
    ? part : null;
}

function rankingScoreButton(row, index) {
  const evidence = rankingEvidence(row);
  if (!evidence) return '';
  const label = t('ranking.score', {value:fmt(evidence.score)});
  return `<button type="button" class="ranking-score" data-ranking="${index}"
    title="${esc(t('ranking.title'))}" aria-label="${esc(label + ' · ' + t('ranking.title'))}">${esc(label)}</button>`;
}

function rankingReport(items) {
  const number = new Intl.NumberFormat(lang,{maximumFractionDigits:5});
  const percent = new Intl.NumberFormat(lang,{style:'percent',maximumFractionDigits:2});
  const factor = value => '× ' + number.format(value);
  function values(item) {
    const e = item.factors;
    const history = e.history_estimated ? t('ranking.estimated') : e.checks
      ? t('ranking.checks', {passes:fmt(e.passes), checks:fmt(e.checks)}) : t('ranking.noHistory');
    const rarity = e.families ? t('ranking.families', {count:fmt(e.families)}) : t('ranking.noFamilies');
    const sources = e.known_sources ? t('ranking.sources',
      {count:fmt(e.known_sources), ratio:percent.format(e.source_relative)}) : t('ranking.noSources');
    return [
      [number.format(e.quality)],
      [factor(e.uptime_factor),history],
      [factor(e.rarity_factor),rarity],
      [factor(e.source_factor),sources],
      [number.format(e.score)]
    ];
  }
  const columns = items.map(values);
  const rows = ['col.quality','ranking.uptime','ranking.rarity','ranking.source','ranking.total']
    .map((key,i) => `<tr><th scope="row">${esc(t(key))}</th>${columns.map(column => {
      const [value,detail] = column[i];
      return `<td><strong>${esc(value)}</strong>${detail ? `<small>${esc(detail)}</small>` : ''}</td>`;
    }).join('')}</tr>`).join('');
  const headers = items.map((item,index) => `<th scope="col">${index ? 'B' : 'A'} · №${fmt(item.position)}</th>`).join('');
  let delta = '';
  if (items.length === 2) {
    const gap = items[0].factors.score - items[1].factors.score;
    const text = gap === 0 ? t('ranking.tie') : t('ranking.gap',
      {side:gap > 0 ? 'A' : 'B', gap:number.format(Math.abs(gap))});
    delta = `<p class="hint">${esc(text)}</p>`;
  }
  return `<table class="imp-table"><thead><tr><th>${esc(t('ranking.factor'))}</th>${headers}</tr></thead>
    <tbody>${rows}</tbody></table>${delta}`;
}

function updateRankingTools(data) {
  const tools = $('ranking-tools');
  if (!tools) return;
  const panel = $('ranking-review');
  const scope = data?.scope_digest;
  if (!scope || rankingPin?.scope !== scope) rankingPin = null;
  if (panel.open && panel._scope !== scope) panel.close();
  tools.hidden = !data?.rows?.some(rankingEvidence);
  $('ranking-hint').textContent = rankingPin ? t('ranking.pinned', {value:rankingPin.snapshot.label})
    : t('ranking.hint');
}

function openRanking(data, index) {
  const panel = $('ranking-review');
  if (!panel || panel.open || resultState.loading || data !== resultData || !data?.scope_digest) return;
  const scope = data.scope_digest;
  const options = new Map();
  data.rows.forEach((row,i) => {
    const factors = rankingEvidence(row);
    if (!factors) return;
    const position = (data.offset || 0) + i + 1;
    const label = '№' + fmt(position) + ' · ' + row.proxy;
    options.set(String(i), {position, label, factors});
  });
  const first = $('ranking-first'), second = $('ranking-second'), clear = $('ranking-clear');
  const pin = $('ranking-pin'), report = $('ranking-report');
  const markup = Array.from(options, ([value, item]) =>
    `<option value="${value}">${esc(item.label)}</option>`).join('');
  first.innerHTML = markup;
  first.value = index == null ? options.keys().next().value : String(index);
  if (!options.has(first.value)) return;
  function choices() {
    const previous = second.value;
    const saved = rankingPin?.scope === scope ? rankingPin.snapshot : null;
    const label = saved ? t('ranking.pinned', {value:saved.label}) : '';
    $('ranking-pinned').textContent = label;
    clear.hidden = !saved;
    second.innerHTML = `<option value="">${esc(t('ranking.none'))}</option>` +
      (saved ? `<option value="pin">${esc(label)}</option>` : '') + markup;
    second.value = saved && saved.label !== options.get(first.value).label ? 'pin'
      : options.has(previous) && previous !== first.value ? previous : '';
    draw();
  }
  function draw() {
    const a = options.get(first.value);
    const saved = rankingPin?.scope === scope ? rankingPin.snapshot : null;
    for (const option of second.options) {
      option.disabled = option.value === first.value || (option.value === 'pin' && saved?.label === a.label);
    }
    const b = second.value === 'pin' ? saved : options.get(second.value);
    report.innerHTML = rankingReport(b && b !== a ? [a,b] : [a]);
  }
  first.onchange = choices;
  second.onchange = draw;
  pin.disabled = false;
  pin.onclick = () => {
    if (resultData?.scope_digest !== scope) return;
    rankingPin = {scope, snapshot:options.get(first.value)};
    choices();
    updateRankingTools(resultData);
  };
  clear.onclick = () => {
    rankingPin = null;
    choices();
    updateRankingTools(resultData);
  };
  $('ranking-close').onclick = () => panel.close();
  panel.onclose = () => {
    if (panel.open) return;
    first.onchange = second.onchange = pin.onclick = clear.onclick = null;
    first.innerHTML = second.innerHTML = report.innerHTML = $('ranking-pinned').textContent = '';
    panel._scope = null;
  };
  panel._scope = scope;
  $('ranking-method').open = false;
  choices();
  panel.showModal();
  panel.scrollTop = 0;
  first.focus();
}

function speedReading(speed, detail=false) {
  if (!speed || typeof speed !== 'object') return '—';
  const partial = speed.partial === true || (speed.state === 'error' && speed.bytes > 0);
  const confirmed = !partial && (!speed.state || speed.state === 'ok') && Number.isFinite(speed.mbps);
  const parts = [];
  if (confirmed) {
    parts.push(speed.mbps.toFixed(1) + (detail ? ' ' + t('col.mbps') : ''));
  } else if (partial) {
    parts.push(t('speed.partial'));
    if (Number.isFinite(speed.partial_mbps)) {
      parts.push('≈' + speed.partial_mbps.toFixed(1) + (detail ? ' ' + t('col.mbps') : ''));
    }
  } else if (speed.state === 'insufficient') parts.push(t('speed.insufficient'));
  else if (speed.state === 'error') parts.push(t('speed.failed'));
  else return '—';
  if (detail) {
    if (Number.isSafeInteger(speed.bytes) && speed.bytes >= 0) parts.push(t('speed.amount', {bytes:fmt(speed.bytes)}));
    if (Number.isSafeInteger(speed.max_bytes)) parts.push(t('speed.limit', {bytes:fmt(speed.max_bytes)}));
    if (['TIMEOUT', 'READ_TIMEOUT', 'WHOLE_PROBE_TIMEOUT'].includes(speed.code)) parts.push(t('speed.timeout'));
    if (typeof speed.code === 'string' && /^[A-Z0-9_]{1,48}$/.test(speed.code)) parts.push(speed.code);
  }
  return parts.join(' · ');
}

let rowCheckRunning = false;

function showPendingRechecks(queue) {
  const box = $('row-recheck-queue');
  if (!box) return;
  box.hidden = !queue;
  if (!queue) return;
  const status = $('row-recheck-status');
  const cancel = $('row-recheck-cancel');
  status.textContent = queue.active ? t('phase.scanning') : queue.waiting
    ? t('rowQueue.wait') + ' · ' + fmt(queue.waiting)
    : t('rowQueue.summary', {done:fmt(queue.done), skipped:fmt(queue.skipped)});
  if (queue.waiting || queue.skipped) status.textContent += ' ' + t('rowQueue.hint');
  cancel.hidden = !queue.waiting;
  cancel.onclick = async () => {
    cancel.disabled = true;
    try {
      await api('/api/results/recheck-queue', {op:'cancel', job:queue.job});
      await poll();
    } catch (error) {
      toast(error.message || t('toast.scopeChanged'), true);
    } finally { cancel.disabled = false; }
  };
}

async function syncRowDenylist() {
  const field = $('denylist');
  if (!field || !savedSettingsForm) return;
  const current = await currentSettingsPayload();
  if (typeof current?.denylist !== 'string') return;
  // Keep unsaved local edits when a row action or its undo changes the file.
  const lines = text => String(text || '').split(/\r?\n/);
  const before = new Set(lines(savedSettingsForm.denylist));
  const after = new Set(lines(current.denylist));
  const pending = lines(field.value).filter(line => !before.has(line) || after.has(line));
  for (const line of after) if (line && !before.has(line) && !pending.includes(line)) pending.push(line);
  field.value = field.value === savedSettingsForm.denylist ? current.denylist : pending.join('\n');
  savedSettingsForm.denylist = current.denylist;
  updateLineCounts();
}

// Only format the URI returned by the signed row action. Never use an
// address or a client command supplied in a label or by the clipboard.
function rowClientSettings(uri) {
  const scheme = uri.split('://', 1)[0];
  const value = JSON.stringify(uri);
  const clients = {curl:'--proxy ' + value};
  if (['http', 'https', 'socks4', 'socks5', 'socks5h'].includes(scheme)) {
    clients.Requests = 'proxies={"http": ' + value + ', "https": ' + value + '}';
  }
  if (scheme === 'http' || scheme === 'socks5') {
    clients.HTTPX = 'proxy=' + value;
    clients.Playwright = 'proxy={"server": ' + value + '}';
  }
  if (scheme === 'http') clients.Scrapy = 'meta={"proxy": ' + value + '}';
  return clients;
}

async function runRowAction(data, row, button) {
  const current = () => !resultState.loading && data === resultData && data?.scope_digest &&
    data.scope_digest === resultState.digest && row?.detail_token && data.rows.includes(row);
  if (!current() || !/^(?:https?|socks4|socks5h?):\/\/(?:\[[a-f\d:.]+\]|[a-z\d.-]+):\d{1,5}$/i.test(row.proxy)) {
    toast(t('toast.scopeChanged'), true);
    return;
  }
  const op = button.dataset.rowAction;
  const client = button.dataset.clientFormat;
  const body = {op, scope:'selected', proxies:[row.proxy], detail_token:row.detail_token,
    query:resultQuery(), scope_digest:data.scope_digest};
  if (op === 'copy') {
    if (row.freshness !== 'fresh' || state.export?.stale || state.export?.state === 'error') {
      toast(t('phase.stale'), true);
      return;
    }
    body.format = client ? 'uri' : button.dataset.copyProxy;
  } else {
    if (state.running && op === 'recheck' && state.job?.id && !state.job.stopping &&
        !state.pending_rechecks?.active && ['run', 'scan', 'collect', 'recheck', 'recheck_passing'].includes(state.job.action)) {
      button.disabled = true;
      button.setAttribute('aria-busy', 'true');
      try {
        const queued = await api('/api/results/recheck-queue', {...body, job:state.job.id});
        if (state.job?.id !== queued.job || !state.running) return;
        toast(queued.full ? t('rowQueue.full') : t('rowQueue.queued'), Boolean(queued.full));
        await poll();
      } catch (error) {
        toast(error.message || t('toast.scopeChanged'), true);
      } finally {
        button.disabled = false;
        button.removeAttribute('aria-busy');
      }
      return;
    }
    if (state.running || rowCheckRunning) { toast(t('common.busy'), true); return; }
    if (op === 'denylist' && !confirm(t('confirm.denylist', {count:1}) + '\n' + row.proxy)) return;
  }
  if (op === 'recheck') rowCheckRunning = true;
  button.disabled = true;
  button.setAttribute('aria-busy', 'true');
  try {
    const result = await api('/api/results/bulk', body, {timeoutMs:60000});
    if (op === 'copy') {
      const expected = body.format === 'uri' ? row.proxy : row.proxy.split('://')[1];
      if (!current() || row.freshness !== 'fresh' || state.export?.stale || state.export?.state === 'error' ||
          result.text !== expected || JSON.stringify(body.query) !== JSON.stringify(resultQuery())) {
        toast(t('toast.scopeChanged'), true);
        return;
      }
      try {
        const settings = client ? rowClientSettings(result.text) : null;
        if (client && !Object.hasOwn(settings, client)) throw new Error();
        await navigator.clipboard.writeText(client ? settings[client] : result.text);
        if (!client) markCopied(button, '✓');
        toast(t('results.copied'));
      } catch { toast(t('toast.copyFailed'), true); }
      return;
    }
    if (result.history) pushHistory(result.history);
    if (op === 'denylist') {
      await syncRowDenylist();
      toast(t('toast.banned', {count:fmt(result.count)}));
    } else {
      toast(t(!result.stored ? 'measure.unavailable' : result.passed ? 'toast.tested' : 'measure.failed'),
        !result.stored || !result.passed);
    }
    loadResults();
  } catch (error) {
    toast(error.message || t('toast.scopeChanged'), true);
  } finally {
    if (op === 'recheck') rowCheckRunning = false;
    button.disabled = false;
    button.removeAttribute('aria-busy');
  }
}
