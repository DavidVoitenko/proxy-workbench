// --- Source catalog -------------------------------------------------------
const CATALOG_PAGE = 50;
let catalogData = null;
let catalogLimit = CATALOG_PAGE;
let catalogDetailId = null;
let catalogTimer = null;
let catalogRevision = 0;

// The sets of the application have a name in every language. A set of the person keeps its own.
function catalogSetName(set) {
  const key = 'cat.setName.' + set?.id;
  return t(key) === key ? set?.name || set?.id || '' : t(key);
}

// The service names the reason with a code. Its own sentence stands in only for a code this page does not know.
function catalogReason(code, text) {
  const key = 'cat.reason.' + code;
  return code && t(key) !== key ? t(key) : text || '';
}

function safeCatalogUrl(value) {
  const text = String(value || '').trim();
  return /^https?:\/\/[^\s\\]+$/i.test(text) ? text : '';
}

function catalogRowHtml(row) {
  const runtime = row.runtime || {};
  const termsHref = safeCatalogUrl(row.terms_url);
  const stateLabel = t(`cat.state.${row.state}`);
  const stateClass = ['failed', 'quarantined'].includes(row.state) ? 'fail'
    : ['stale'].includes(row.state) ? 'warn'
    : ['last_good', 'has_data'].includes(row.state) ? 'pass' : 'subtle';
  const choiceClass = row.selection_state === 'selected' ? 'pass' : row.selection_state === 'disabled' ? 'warn' : 'subtle';
  const closed = catalogReason(row.access_blocked_code, row.access_blocked_reason);
  const unreadable = catalogReason(row.not_proxy_source, row.not_proxy_source_reason);
  const accessNote = closed || unreadable || row.access_note;
  const age = runtime.last_good_age_seconds;
  return `<div class="catalog-row" data-source-id="${esc(row.id)}">
    <div class="catalog-cell catalog-cell-source">
      <button class="catalog-link" data-catalog-details="${esc(row.id)}">${esc(row.name)}</button>
      <div class="catalog-id">${esc(row.id)}</div>
      <div class="catalog-publisher">${esc(row.publisher.name || row.publisher.id || '—')} · ${esc(row.category)}</div>
      ${row.custom ? `<span class="badge subtle">${esc(t('cat.state.custom'))}</span>` : ''}
      ${row.retired ? `<div class="text-muted-warn">${esc(t('cat.retiredNote'))}</div>` : ''}
      ${(row.sets || []).length ? `<div class="catalog-sets-inline">${row.sets.map(id => `<span class="badge subtle">${esc(catalogSetName(catalogData?.sets?.find(set => set.id === id) || {id}))}</span>`).join('')}</div>` : ''}
    </div>
    <div class="catalog-cell catalog-cell-format">
      <span class="badge subtle">${esc(row.adapter)}</span>
      <div>${(row.formats || []).map(value => `<span class="badge subtle">${esc(value)}</span>`).join(' ')}</div>
      <div class="text-muted">${(row.protocols || []).map(value => `<span class="badge subtle">${esc(value)}</span>`).join(' ')}</div>
      <div class="text-muted" title="${esc(accessNote || '')}">${esc(accessNote ? accessNote.slice(0, 60) : '')}</div>
    </div>
    <div class="catalog-cell catalog-cell-access">
      <div title="${esc(t('cat.termsLink'))}">${esc(t(`cat.group.${row.access_group}`))}</div>
      <div class="text-muted">${esc(row.access)}</div>
      ${row.checked_at ? `<div class="text-muted">${esc(row.checked_at.slice(0, 10))}</div>` : ''}
      ${termsHref ? `<a class="catalog-terms" href="${esc(termsHref)}" target="_blank" rel="noopener noreferrer">${esc(t('cat.termsLink'))}</a>` : ''}
    </div>
    <div class="catalog-cell catalog-cell-state">
      <span class="badge status-badge ${stateClass}" title="${esc(accessNote || '')}">${esc(stateLabel)}</span>
      <div>${supportBadge(row)}</div>
      <div class="text-muted">${esc(t('cat.age'))}: ${esc(age === null || age === undefined ? t('cat.ageNone') : relativeAge(age))}</div>
      ${Number.isInteger(row.unchanged_days) && row.unchanged_days > 0 ? `<div class="${row.abandoned ? 'text-muted-warn' : 'text-muted'}">${esc(t('cat.unchangedDays', {days: fmt(row.unchanged_days)}))}</div>` : ''}
      ${!row.collectable ? `<div class="text-muted-warn">${esc(unreadable || closed)}</div>` : ''}
    </div>
    <div class="catalog-cell catalog-cell-data">${runtimeCell(runtime)}<div class="text-muted">${transportCell(runtime)}</div></div>
    <div class="catalog-cell catalog-cell-choice">
      <span class="badge ${choiceClass}">${esc(t(`cat.choice.${row.selection_state}`))}</span>
      <div class="catalog-actions">
        ${row.collectable ? `<button class="button chip" data-catalog-check="${esc(row.id)}" title="${esc(t('cat.action.check'))}">${esc(t('cat.action.check'))}</button>` : ''}
        ${row.selected ? (row.download_disabled
          ? `<button class="button chip" data-catalog-resume="${esc(row.id)}" title="${esc(t('cat.action.resume'))}">${esc(t('cat.action.resume'))}</button>`
          : `<button class="button chip" data-catalog-toggle="${esc(row.id)}" title="${esc(t('cat.action.pause'))}">${esc(t('cat.action.pause'))}</button>`)
          : `<button class="button chip" data-catalog-select="${esc(row.id)}" title="${esc(t('cat.action.include'))}">${esc(t('cat.action.include'))}</button>`}
        ${row.selected ? `<button class="button chip" data-catalog-remove="${esc(row.id)}" title="${esc(t('cat.action.remove'))}">${esc(t('cat.action.remove'))}</button>` : ''}
        ${row.runtime && row.runtime.error ? `<button class="button chip" data-catalog-recover="${esc(row.id)}" title="${esc(t('cat.action.recover'))}">↻</button>` : ''}
      </div>
    </div>
  </div>`;
}

function renderAbandonedSummary(view) {
  const filters = document.querySelector('#catalog .catalog-filters');
  if (!filters || !filters.parentElement) return;
  let bar = $('catalog-abandoned-bar');
  const summary = view && view.abandoned_summary;
  const ids = Array.isArray(summary?.ids) ? summary.ids : [];
  if (!ids.length) {
    if (bar) bar.hidden = true;
    return;
  }
  if (!bar) {
    bar = document.createElement('div');
    bar.id = 'catalog-abandoned-bar';
    bar.className = 'button-row';
    filters.before(bar);
  }
  bar.hidden = false;
  bar.innerHTML = `<span class="hint" role="status" dir="auto">${esc(t('cat.abandonedSummary', {
    count: fmt(ids.length), days: fmt(summary.threshold_days || 30)
  }))}</span>` +
    `<button type="button" class="button light chip" id="catalog-show-abandoned">${esc(t('cat.showAbandoned'))}</button>` +
    `<button type="button" class="button light chip" id="catalog-disable-abandoned">${esc(t('cat.disableAbandoned'))}</button>`;
  $('catalog-show-abandoned').onclick = () => {
    $('catalog-state').value = 'abandoned';
    $('catalog-state').dispatchEvent(new Event('change'));
  };
  $('catalog-disable-abandoned').onclick = () => catalogAction('/api/sources/toggle', {ids, disabled: true}, null, 'toast.cat.abandonedDisabled');
}

function renderCatalog(view) {
  catalogData = view;
  const rev = $('catalog-revision');
  if (rev) rev.textContent = `${view.revision} · ${view.published_at ? String(view.published_at).slice(0, 10) : ''}`;
  renderCatalogFacets(view);
  renderCatalogSets(view);
  renderCatalogGroups(view);
  renderAbandonedSummary(view);
  const rows = view.sources || [];
  const list = $('catalog-list');
  if (list) {
    list.innerHTML = rows.length
      ? rows.map(catalogRowHtml).join('')
      : `<p class="hint">${esc(t('cat.empty'))}</p>`;
  }
  const count = $('catalog-count');
  if (count) count.textContent = t('cat.shown', {shown: fmt(rows.length), total: fmt(view.total)});
  const more = $('catalog-more');
  if (more) more.classList.toggle('hidden', rows.length >= view.total);
  bindCatalogRows();
  if (catalogDetailId) loadCatalogDetail(catalogDetailId);
  document.dispatchEvent?.(new Event('pwb:catalog'));
}

function bindCatalogRows() {
  const handlers = {
    'catalog-details': id => loadCatalogDetail(id),
    'catalog-check': id => previewSource(id),
    'catalog-toggle': id => catalogToggle(id, true),
    'catalog-resume': id => catalogToggle(id, false),
    'catalog-select': id => catalogSelect(id, true),
    'catalog-remove': id => catalogSelect(id, false),
    'catalog-recover': id => catalogAction('/api/sources/toggle', {id, disabled: false}, null, 'toast.cat.recovered'),
  };
  const list = $('catalog-list');
  if (!list) return;
  for (const [action, run] of Object.entries(handlers)) {
    list.querySelectorAll(`[data-${action}]`).forEach(button => {
      button.onclick = () => run(button.dataset[action.replace(/-([a-z])/g, (_, c) => c.toUpperCase())]);
    });
  }
}

async function reloadCatalog() {
  clearTimeout(catalogTimer);
  const revision = ++catalogRevision;
  try {
    const list = $('catalog-list');
    if (!list) return;
    const view = await api('/api/source-catalog?' + catalogQuery());
    if (revision === catalogRevision) renderCatalog(view);      // Else the filters have changed meanwhile.
  } catch (error) {
    if (revision !== catalogRevision) return;
    const list = $('catalog-list');
    if (list) list.innerHTML = `<p class="hint">${esc(error.message)}</p>`;
  }
}

function catalogToggle(id, disabled) {
  return catalogAction('/api/sources/toggle', {id, disabled}, null, disabled ? 'toast.cat.paused' : 'toast.cat.resumed');
}

function catalogSelect(id, selected) {
  return catalogAction('/api/sources/select', {id, selected}, null, selected ? 'toast.cat.saved' : 'toast.cat.removed');
}

async function catalogAction(path, body, message, toastKey) {
  try {
    const value = await api(path, body);
    if (value && value.settings) {
      settings = value.settings;
      if ($('sources')) $('sources').value = (settings.sources || []).join('\n');
      updateSourceCount();
      updateCodeEditors();
    }
    if (toastKey) toast(t(toastKey, {count: fmt((value && (value.members || value.ids || [1]).length) || 1)}));
    else if (message) toast(message(value));
    await reloadCatalog();
  } catch (error) {
    toast(error.message, true);
  }
}

function setupCatalogListeners() {
  const closeScope = $('close-scope');
  if (closeScope) closeScope.onclick = () => { const d = $('scope-dialog'); if (d) d.close(); };

  const refreshBtn = $('catalog-refresh');
  if (refreshBtn) {
    bindSourceRefresh(refreshBtn);
  }

  for (const id of ['catalog-q', 'catalog-state', 'catalog-category', 'catalog-protocol', 'catalog-format', 'catalog-access', 'catalog-support', 'catalog-set-filter']) {
    const node = $(id);
    if (!node) continue;
    node.oninput = () => { catalogLimit = CATALOG_PAGE; clearTimeout(catalogTimer); catalogTimer = setTimeout(reloadCatalog, 250); };
    node.onchange = () => { catalogLimit = CATALOG_PAGE; reloadCatalog(); };
  }

  const moreBtn = $('catalog-more');
  if (moreBtn) moreBtn.onclick = () => { catalogLimit += CATALOG_PAGE; reloadCatalog(); };

  const addToggle = $('catalog-add-toggle');
  if (addToggle) addToggle.onclick = () => { const f = $('catalog-add-form'); if (f) f.hidden = !f.hidden; };

  const addKind = $('catalog-add-kind');
  if (addKind) addKind.innerHTML = SOURCE_FORMATS.map(value => `<option value="${esc(value)}">${esc(value)}</option>`).join('');

  const addPreview = $('catalog-add-preview');
  if (addPreview) {
    addPreview.onclick = () => previewNewSource(addPreview);
  }

  const addSubmit = $('catalog-add-submit');
  if (addSubmit) {
    addSubmit.onclick = submitNewSource;
  }

  document.addEventListener?.('pwb:language', () => {
    if (catalogData) renderCatalog(catalogData);
  });
}

// Collections: the scope of a check and of the results view.
//
// A collection is a named list of addresses in the local database.  The public
// base, the migrated list and a personal list are different rows, so choosing
// one never shows another and nothing is copied between them.  The scope of the
// check is a saved setting; the results view filter is a view control, like the
// other filters of the table.
const collectionsState = {items: [], selected: '', detailId: null, memberLimit: 50,
  request: 0, listRequest: 0, timer: null, offset: 0, matched: 0, drafts: new Map()};

const comparisonState = {seq:0, timer:null, group:'all', offset:0, data:null, full:null};
const pairPages = ['first', 'prev', 'next', 'last'];

function pairCounts(counts) {
  const {left, shared, right} = counts;
  return {all:left+shared+right, left, shared, right, different:left+right, a:left+shared, b:right+shared};
}

function savePairCounts() {
  const data = comparisonState.data;
  if (!data) return;
  const total = pairCounts(data.counts);
  const filtered = pairCounts(data.filtered);
  // Only fixed column names and integers. Never write names, searches or addresses.
  const metrics = {a:'total_a', b:'total_b', left:'only_a', shared:'both', right:'only_b',
                   different:'differences', all:'unique_total'};
  const lines = Object.entries(metrics).map(([key, name]) =>
    [name, Number(total[key]), Number(filtered[key])].join(','));
  const csv = ['membership,all_addresses,search_matches', ...lines].join('\r\n') + '\r\n';
  return saveAsFallback(new Blob([csv], {type:'text/csv;charset=utf-8'}), 'collection-comparison.csv');
}

function renderPair(data, message = '') {
  comparisonState.data = data;
  const table = $('pair-table');
  const page = $('pair-page');
  const groups = $('pair-groups');
  const filtered = data && pairCounts(data.filtered);
  const total = data && pairCounts(data.counts);
  const left = $('pair-left').value, right = $('pair-right').value;
  $('pair-swap').disabled = !left || !right || left === right;
  $('pair-save').disabled = !data;
  for (const id of pairPages) {
    $('pair-' + id).disabled = !data || (['first', 'prev'].includes(id)
      ? data.offset === 0 : data.offset + data.limit >= data.matched);
  }
  groups.querySelectorAll('[data-pair-group]').forEach(button => {
    const group = button.dataset.pairGroup;
    const active = group === comparisonState.group;
    button.setAttribute('aria-pressed', String(active));
    button.disabled = !data;
    button.textContent = t('pair.' + group) + (data ? ' · ' + fmt(filtered[group]) : '');
  });
  const ratio = total?.all ? new Intl.NumberFormat(lang,{style:'percent',maximumFractionDigits:1})
    .format(total.shared / total.all) : '—';
  $('pair-summary').textContent = data ? t('pair.summary', {
    a:fmt(total.a), b:fmt(total.b), shared:fmt(total.shared), total:fmt(total.all), ratio
  }) : '';
  table.hidden = !data?.rows.length;
  table.innerHTML = '';
  if (!data || !data.rows.length) {
    page.textContent = message || t(!total.all ? 'pair.empty' : !filtered.all ? 'col.noMatches' : 'pair.emptyGroup');
    return;
  }
  page.textContent = t('pair.range', {start:fmt(data.offset + 1), end:fmt(data.offset + data.rows.length),
    matched:fmt(data.matched), total:fmt(filtered.all)});
  const time = new Intl.DateTimeFormat(lang, {dateStyle:'medium',timeStyle:'short'});
  const date = stamp => Number.isFinite(stamp) && stamp > 0 && stamp < 8640000000000
    ? time.format(stamp * 1000) : '—';
  const lines = data.rows.map((row,index) => {
    const open = side => row.proxy.length <= 128 ? `<button class="button text chip" type="button"
      data-open-side="${side}" data-open-index="${index}" aria-label="${esc(t('pair.open', {side, proxy:row.proxy}))}">${side}</button>` : '';
    return `<tr><td><code>${esc(row.proxy)}</code></td><td>${esc(t('pair.' + row.group))}</td>
      <td>${esc(date(row.left_added_at))}</td><td>${esc(date(row.right_added_at))}</td>
      <td>${row.group === 'right' ? '' : open('A')}${row.group === 'left' ? '' : open('B')}</td></tr>`;
  }).join('');
  const headers = ['col.proxy', 'col.overlap', 'pair.addedA', 'pair.addedB', 'pair.openIn'];
  table.innerHTML = `<table class="matrix-table" aria-label="${esc(t('pair.title'))}"><thead><tr>${
    headers.map(key => `<th scope="col">${esc(t(key))}</th>`).join('')
  }</tr></thead><tbody>${lines}</tbody></table>`;
  table.scrollTop = 0;
  table.querySelectorAll('[data-open-side]').forEach(button => {
    button.onclick = () => {
      if (data !== comparisonState.data) return;
      const row = data.rows[Number(button.dataset.openIndex)];
      const target = button.dataset.openSide === 'A' ? data.left : data.right;
      $('collection-members-box').open = true;
      loadCollectionMembers(target, 0, row.proxy);
      $('collection-search').focus();
    };
  });
}

async function loadPair(offset = 0, reuse = false) {
  const state = comparisonState;
  const seq = ++state.seq;
  clearTimeout(state.timer);
  const panel = $('collection-comparison');
  const left = $('pair-left').value, right = $('pair-right').value;
  const q = $('pair-search').value.trim();
  const limit = collectionsState.memberLimit;
  const group = state.group;
  if (!reuse) state.full = null;
  if (!panel.open) return;
  if (!left || !right || left === right) {
    renderPair(null, t(left && left === right ? 'pair.same' : 'pair.choose'));
    return;
  }
  const key = JSON.stringify([left, right, q]);
  // Once the complete comparison fits in one page, changing groups is local.
  if (state.full?.key === key) {
    const full = state.full.data;
    const rows = full.rows.filter(item => group === 'all' || (group === 'different'
      ? item.group !== 'shared' : item.group === group));
    state.offset = 0;
    renderPair({...full, group, rows, matched:rows.length, offset:0});
    return;
  }
  renderPair(null, '…');
  try {
    const params = new URLSearchParams({left, right, q, group, offset, limit});
    const data = await api('/api/collections/compare?' + params);
    if (seq !== state.seq || !panel.open) return;
    if (data.left !== left || data.right !== right || data.group !== group) throw new Error();
    state.offset = data.offset;
    if (group === 'all' && data.offset === 0 && data.rows.length === data.matched) state.full = {key, data};
    renderPair(data);
  } catch {
    if (seq === state.seq && panel.open) renderPair(null, t('pair.failed'));
  }
}

function updatePairLists(active, preferred) {
  const panel = $('collection-comparison');
  if (!panel) return;
  for (const id of ['pair-left', 'pair-right']) {
    const current = $(id).value || (id === 'pair-left' && !panel.open ? preferred : '');
    fillCollectionSelect(id, active, active.some(item => item.id === current) ? current : '');
  }
  if (panel.open) loadPair(comparisonState.offset);
}

function setupCollectionComparison() {
  const panel = $('collection-comparison');
  if (!panel) return;
  const left = $('pair-left'), right = $('pair-right'), search = $('pair-search');
  const state = comparisonState;
  const reset = () => {
    state.offset = 0;
    state.group = 'all';
    search.value = '';
    return loadPair();
  };
  panel.ontoggle = () => {
    if (!panel.open) {
      ++state.seq;
      clearTimeout(state.timer);
      state.full = state.data = null;
      $('pair-table').innerHTML = '';
      return;
    }
    return loadPair(state.offset);
  };
  left.onchange = right.onchange = reset;
  $('pair-reset').onclick = reset;
  $('pair-refresh').onclick = () => loadPair(state.offset);
  $('pair-save').onclick = savePairCounts;
  $('pair-swap').onclick = () => {
    [left.value, right.value] = [right.value, left.value];
    return loadPair();
  };
  search.oninput = () => {
    clearTimeout(state.timer);
    ++state.seq;
    state.full = null;
    renderPair(null, '…');
    state.timer = setTimeout(() => loadPair(), 200);
  };
  $('pair-groups').querySelectorAll('[data-pair-group]').forEach(button => {
    button.onclick = () => {
      if (button.disabled || state.group === button.dataset.pairGroup) return;
      state.group = button.dataset.pairGroup;
      return loadPair(0, true);
    };
  });
  for (const id of pairPages) {
    const button = $('pair-' + id);
    button.onclick = () => {
      const data = state.data;
      if (!data || button.disabled) return;
      const last = Math.floor(Math.max(0, data.matched-1) / data.limit) * data.limit;
      return loadPair({first:0, prev:data.offset-data.limit, next:data.offset+data.limit, last}[id]);
    };
  }
}

function collectionSize(count) {
  const forms = {ru: {one: 'адрес', few: 'адреса'}, uk: {one: 'адреса', few: 'адреси'}, en: {one: 'address'}};
  const noun = forms[lang]?.[new Intl.PluralRules(lang).select(count)] || t('col.members');
  return fmt(count) + ' ' + noun;
}

function collectionLabel(item) {
  const kind = item.kind === 'public' ? t('col.public') : t('col.private');
  return `${item.name} · ${kind} · ${collectionSize(item.members || 0)}`;
}

function fillCollectionSelect(selectId, items, selection) {
  const node = $(selectId);
  if (!node) return;
  const all = node.querySelector('option[value=""]');
  const current = selection ?? node.value;
  node.innerHTML = '';
  if (all) node.appendChild(all);
  else {
    const option = document.createElement('option');
    option.value = '';
    option.textContent = t('col.allCollections');
    node.appendChild(option);
  }
  for (const item of items) {
    const option = document.createElement('option');
    option.value = item.id;
    option.textContent = collectionLabel(item);
    node.appendChild(option);
  }
  // An id the database does not know is kept visible instead of dropped: the
  // server refuses a check against it, and a silent reset would hide that.
  if (current && !items.some(item => item.id === current)) {
    const option = document.createElement('option');
    option.value = current;
    option.textContent = `${current} · ${t('col.scopeUnknown')}`;
    node.appendChild(option);
  }
  node.value = current;
}
