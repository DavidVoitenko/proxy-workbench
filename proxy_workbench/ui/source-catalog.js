'use strict';

const ACCESS_GROUPS = ['public_free', 'permanent_free_quota', 'free_with_key', 'trial', 'paid',
                       'own_infrastructure', 'snapshot_unavailable', 'unknown'];
// The five support statuses of a catalog record, in the words F13 uses.  A
// record is either readable as a proxy list, or it is not: `supported`,
// `needs-auth`, `needs-adapter`, `unsupported`, `experimental`.  Paid and
// trial providers are visible under `needs-auth` and are never collected.
const SUPPORT_STATUSES = ['supported', 'needs-auth', 'needs-adapter', 'unsupported', 'experimental'];
const SOURCE_FORMATS = ['http', 'https', 'socks4', 'socks5', 'socks5h', 'auto', 'text', 'geonode',
                        'http-fields', 'line', 'json-records', 'fields', 'page-json', 'html-table'];

const catalogFilters = () => ({
  q: $('catalog-q') ? $('catalog-q').value.trim() : '',
  state: $('catalog-state') ? $('catalog-state').value : '',
  category: $('catalog-category') ? $('catalog-category').value : '',
  protocol: $('catalog-protocol') ? $('catalog-protocol').value : '',
  format: $('catalog-format') ? $('catalog-format').value : '',
  access: $('catalog-access') ? $('catalog-access').value : '',
  support: $('catalog-support') ? $('catalog-support').value : '',
  set: $('catalog-set-filter') ? $('catalog-set-filter').value : ''
});

function catalogQuery(extra={}) {
  const params = new URLSearchParams();
  const filters = {...catalogFilters(), ...extra};
  for (const [key, value] of Object.entries(filters)) if (value) params.set(key, value);
  params.set('limit', String(catalogLimit));
  return params.toString();
}

function fillCatalogSelect(id, values, labelOf) {
  const node = $(id);
  if (!node || node.dataset.filled === String(values.length)) return;
  const current = node.value;
  const all = node.querySelector('option[value=""]');
  node.innerHTML = '';
  if (all) node.appendChild(all);
  for (const value of values) {
    const option = document.createElement('option');
    option.value = value;
    option.textContent = labelOf ? labelOf(value) : value;
    node.appendChild(option);
  }
  node.value = values.includes(current) ? current : '';
  node.dataset.filled = String(values.length);
}

function renderCatalogFacets(view) {
  const facet = value => Object.keys(value || {});
  fillCatalogSelect('catalog-category', facet((view && view.facets && view.facets.categories) || {}).sort());
  fillCatalogSelect('catalog-protocol', ['http', 'https', 'socks4', 'socks5']);
  fillCatalogSelect('catalog-format', facet((view && view.facets && view.facets.formats) || {}).sort());
  fillCatalogSelect('catalog-access', ACCESS_GROUPS.filter(group => (view && view.facets && view.facets.access_groups || {})[group]),
                    group => t(`cat.group.${group}`));
  fillCatalogSelect('catalog-set-filter', (view && view.sets || []).map(item => item.id), item => {
    const set = (view && view.sets || []).find(entry => entry.id === item);
    return set ? `${catalogSetName(set)} (${set.members})` : item;
  });
  // The support counts come from the server (`App.support_facets`) so the
  // number next to a status is the number of records that really carry it.
  fillCatalogSelect('catalog-support', SUPPORT_STATUSES.filter(
      status => (view && view.supports || {})[status]),
    status => `${t(`cat.support.${status}`)} (${(view && view.supports || {})[status]})`);
  const states = (view && view.facets && view.facets.states) || {};
  const node = $('catalog-state');
  if (!node) return;
  const wanted = Object.keys(states).filter(value => states[value]).sort();
  if (node.dataset.filled !== String(wanted.join(','))) {
    const current = node.value;
    const all = node.querySelector('option[value=""]');
    node.innerHTML = '';
    if (all) node.appendChild(all);
    for (const value of wanted) {
      const option = document.createElement('option');
      option.value = value;
      option.textContent = `${t(`cat.state.${value}`)} (${states[value]})`;
      node.appendChild(option);
    }
    // Not a state of its own: everything in the catalogue that the application only names and never collects.
    node.append(new Option(t('cat.state.unreadable'), 'unreadable'));
    node.value = [...wanted, 'unreadable'].includes(current) ? current : '';
    node.dataset.filled = String(wanted.join(','));
  }
}

function renderCatalogSets(view) {
  const container = $('catalog-sets');
  if (!container) return;
  container.innerHTML = (view.sets || []).map(item => `
    <div class="catalog-set${item.applied ? ' applied' : ''}">
      <div class="catalog-set-main">
        <strong title="${esc(item.id)}">${esc(catalogSetName(item))}</strong>
        <span class="badge subtle">${esc(t('cat.setMembers', {count: fmt(item.members)}))}</span>
        ${item.applied ? `<span class="badge success">${esc(t('cat.choice.selected'))}</span>` : ''}
      </div>
      <div class="catalog-set-meta">
        ${item.new_members && item.new_members.length ? `<span class="badge warn">${esc(t('cat.setNew', {count: fmt(item.new_members.length)}))}</span>` : ''}
        <button class="button light" data-catalog-set="${esc(item.id)}" data-i18n="cat.applySet">${esc(t('cat.applySet'))}</button>
      </div>
    </div>`).join('');
  container.querySelectorAll('[data-catalog-set]').forEach(button => {
    button.onclick = () => catalogAction('/api/sources/set', {set: button.dataset.catalogSet}, null, 'toast.cat.set');
  });
}

function renderCatalogGroups(view) {
  const container = $('catalog-groups');
  if (!container) return;
  container.innerHTML = (view.access_groups || []).map(group => `
    <button class="catalog-group" data-catalog-access="${esc(group.id)}" title="${esc(group.checked_at || '')}">
      <span class="catalog-group-name">${esc(t(`cat.group.${group.id}`))}</span>
      <span class="catalog-group-count">${fmt(group.count)}</span>
      ${group.checked_at ? `<span class="catalog-group-date">${esc(group.checked_at.slice(0, 10))}</span>` : ''}
    </button>`).join('');
  container.querySelectorAll('[data-catalog-access]').forEach(button => {
    button.onclick = () => {
      const accessSel = $('catalog-access');
      if (accessSel) {
        accessSel.value = accessSel.value === button.dataset.catalogAccess ? '' : button.dataset.catalogAccess;
        renderLang();
        reloadCatalog();
      }
    };
  });
}

function relativeAge(seconds) {
  if (seconds === null || seconds === undefined) return '';
  if (seconds < 60) return `${seconds} s`;
  if (seconds < 3600) return `${Math.floor(seconds / 60)} min`;
  if (seconds < 86400) return `${Math.floor(seconds / 3600)} h`;
  return `${Math.floor(seconds / 86400)} d`;
}

function supportBadge(row) {
  const status = String((row && row.support) || '').replace(/_/g, '-');
  const cls = status === 'supported' ? 'pass' : status === 'experimental' ? 'warn' : 'subtle';
  return `<span class="badge ${cls}" title="${esc(t('cat.supportHint'))}">${esc(t(`cat.support.${status}`))}</span>`;
}

function runtimeCell(runtime) {
  if (!runtime || !runtime.observed_at) {
    return runtime && runtime.error
      ? `<span class="catalog-err" title="${esc(runtime.error)}">${esc(runtime.error)}</span>`
      : '<span class="text-muted">—</span>';
  }
  const parts = [
    `<span title="${esc(t('cat.accepted'))}">${esc(t('cat.accepted'))} ${fmt(runtime.accepted)}</span>`,
    `<span title="${esc(t('cat.rejected'))}">${esc(t('cat.rejected'))} ${fmt(runtime.rejected)}</span>`,
    `<span title="${esc(t('cat.recognized'))}">${esc(t('cat.recognized'))} ${fmt(runtime.recognized)}</span>`
  ];
  const contribution = runtime.contribution;
  if (contribution && contribution.accepted) {
    parts.push(`<span class="text-muted" title="${esc(t('cat.newUnique'))}">${esc(t('cat.newUnique'))}: ${fmt(contribution.exclusive)}</span>`);
  }
  if (runtime.checked_by_app !== null && runtime.checked_by_app !== undefined) {
    parts.push(`<span class="text-muted" title="${esc(t('cat.checkedByApp'))}">${esc(t('cat.checkedByApp'))} ${fmt(runtime.checked_by_app)}, ${esc(t('cat.passedProfile'))} ${fmt(runtime.passed_profile)}</span>`);
  }
  if (runtime.cache_state && runtime.cache_state !== 'none') parts.push(`<span class="badge subtle">${esc(runtime.cache_state)}</span>`);
  if (runtime.error) parts.push(`<span class="catalog-err" title="${esc(t('cat.error'))}">${esc(runtime.error)}</span>`);
  if (runtime.quarantine_until) parts.push(`<span class="badge warn">${esc(t('cat.quarantineUntil'))} ${esc(new Date(runtime.quarantine_until * 1000).toLocaleString())}</span>`);
  return parts.join(' ');
}

// What the last download actually was: 200, 304, 429, partial, empty.  The
// four are not the same thing and a user reading "checked" alone cannot tell
// a 304 (a saved answer, nothing new) from a 429 (refused, try later) or from
// a partial read (kept what it got).  So the HTTP state, the validators the
// server sent and the last good body are each on their own line.
function transportCell(runtime) {
  if (!runtime || (!runtime.observed_at && !runtime.last_attempt_at)) {
    return '<span class="text-muted">—</span>';
  }
  const parts = [];
  const http = runtime.http_state || 'not_run';
  const status = runtime.status;
  // `source_management.FETCH_STATES` names the outcomes: a 2xx with a body is
  // the only one that produced data, a 304 kept the saved answer, and a 429 /
  // timeout / error / redirect block all refused without producing one.
  const tone = http === 'http_2xx_nonempty' ? 'pass'
    : ['http_429', 'timeout', 'http_error', 'blocked_destination', 'redirect_blocked'].includes(http) ? 'warn'
    : 'subtle';
  parts.push(`<span class="badge ${tone}">${esc(http)}${status ? ' ' + esc(status) : ''}</span>`);
  if (runtime.partial) parts.push(`<span class="badge warn">${esc(t('cat.partial'))}</span>`);
  if (runtime.outcome) parts.push(`<span class="text-muted">${esc(runtime.outcome)}</span>`);
  if (runtime.state_etag) parts.push(`<span class="text-muted" title="ETag">ETag ${esc(String(runtime.state_etag).slice(0, 18))}</span>`);
  if (runtime.state_last_modified) parts.push(`<span class="text-muted" title="Last-Modified">LM ${esc(String(runtime.state_last_modified).slice(0, 24))}</span>`);
  if (runtime.last_304_at) parts.push(`<span class="text-muted" title="${esc(t('cat.last304'))}">304 ${esc(humanWhen(runtime.last_304_at))}</span>`);
  if (runtime.last_good_at) {
    parts.push(`<span class="text-muted" title="${esc(t('cat.lastGoodHint'))}">${esc(t('cat.lastGood'))}: ${
      esc(fmt(runtime.last_good_records || 0))} · ${esc(humanWhen(runtime.last_good_at))}</span>`);
  }
  if (runtime.backoff_until && runtime.backoff_until > Date.now() / 1000) {
    parts.push(`<span class="badge subtle">${esc(t('cat.backoff'))} ${esc(new Date(runtime.backoff_until * 1000).toLocaleString(lang))}</span>`);
  }
  return parts.join(' ');
}

function safeCatalogUrl(value) {
  const text = String(value || '').trim();
  return /^https?:\/\/[^\s\\]+$/i.test(text) ? text : '';
}

async function loadCatalogDetail(sourceId) {
  catalogDetailId = sourceId;
  const node = $('catalog-detail');
  if (!node) return;
  node.hidden = false;
  try {
    const row = await api('/api/source-catalog/' + encodeURIComponent(sourceId));
    if (catalogDetailId !== sourceId) return;       // Closed, or another source was opened meanwhile.
    const runtime = row.runtime || {};
    const termsHref = safeCatalogUrl(row.terms_url);
    const evidence = Object.entries(row.evidence || {}).map(([key, value]) =>
      `<tr><td>${esc(key)}</td><td>${esc(value.state || '—')}</td><td>${esc(value.checked_at || '—')}</td></tr>`).join('');
    const history = (row.history || []).map(item => `<tr>
        <td>${esc(new Date((item.ended_at || item.started_at || 0) * 1000).toLocaleString())}</td>
        <td>${esc(item.http_state)}</td><td>${esc(item.parse_state)}</td><td>${esc(item.cache_state)}</td>
        <td>${fmt(item.accepted)} / ${fmt(item.rejected)}</td><td>${esc(item.error || '—')}</td></tr>`).join('');
    node.innerHTML = `
      <div class="dialog-heading">
        <h2>${esc(t('cat.detailTitle'))}: ${esc(row.name)}</h2>
        <button class="button light" aria-label="${esc(t('common.close'))}" data-catalog-close>${typeof pwIcon === 'function' ? pwIcon('x', 16) : '×'}</button>
      </div>
      <p class="hint">${esc(t('cat.noLiveness'))}</p>
      <div class="catalog-detail-grid">
        <div>
          <h3 data-i18n="cat.evidence">Research evidence</h3>
          <table><tbody>${evidence}</tbody></table>
          <h3 data-i18n="cat.rights">Terms and data license</h3>
          <p class="hint">${esc(t('cat.checkedOn'))}: ${esc((row.rights || {}).checked_at || row.checked_at || '—')}</p>
          <p class="hint">data_license: ${esc((row.rights || {}).data_license || 'unknown')} · code_license: ${esc((row.rights || {}).code_license || 'unknown')}</p>
          ${termsHref ? `<a class="catalog-terms" href="${esc(termsHref)}" target="_blank" rel="noopener noreferrer">${esc(t('cat.termsLink'))}</a>` : ''}
        </div>
        <div>
          <h3 data-i18n="cat.cache">Stored data</h3>
          <p class="hint">${esc(t('cat.cacheAge'))}: ${esc(runtime.last_good_age_seconds === null || runtime.last_good_age_seconds === undefined ? t('cat.ageNone') : relativeAge(runtime.last_good_age_seconds))}
             · ${esc(t('cat.cacheRecords'))}: ${fmt((row.cache || {}).last_good ? (row.cache.last_good.record_count || 0) : 0)}</p>
          <p class="hint">HTTP ${esc(runtime.http_state || '—')} · ${esc(runtime.parse_state || '—')} · ${esc(runtime.cache_state || '—')}</p>
          ${runtime.error ? `<p class="catalog-err">${esc(t('cat.error'))}: ${esc(runtime.error)}</p>` : ''}
          ${runtime.etag || runtime.last_modified ? `<p class="hint">ETag: ${esc(runtime.state_etag || '—')} · Last-Modified: ${esc(runtime.state_last_modified || '—')}</p>` : ''}
        </div>
      </div>
      <h3 data-i18n="cat.history">Last observations</h3>
      ${history ? `<table><thead><tr><th>${esc(t('cat.time'))}</th><th>HTTP</th><th>${esc(t('cat.col.format'))}</th><th>${esc(t('cat.cache'))}</th><th>${esc(t('cat.accepted'))} / ${esc(t('cat.rejected'))}</th><th>${esc(t('cat.error'))}</th></tr></thead><tbody>${history}</tbody></table>`
        : `<p class="hint">${esc(t('cat.noHistory'))}</p>`}`;
    const closeBtn = node.querySelector('[data-catalog-close]');
    if (closeBtn) closeBtn.onclick = () => { node.hidden = true; catalogDetailId = null; };
    applyI18n(node);
  } catch (error) {
    if (catalogDetailId === sourceId) node.innerHTML = `<p class="catalog-err">${esc(error.message)}</p>`;
  }
}

function previewHtml(row) {
  const reasons = Object.entries(row.reject_reasons || {}).map(([reason, count]) => `<span class="badge subtle">${esc(reason)}: ${fmt(count)}</span>`).join(' ');
  return `<div class="catalog-preview-inner">
    <strong>${esc(t('cat.previewTitle', {name: row.name || row.source_id}))}</strong>
    <p class="hint">${esc(t('cat.previewNote'))}</p>
    <p>${esc(t('cat.recognized'))}: <b>${fmt(row.recognized)}</b> · ${esc(t('cat.accepted'))}: <b>${fmt(row.accepted)}</b> · ${esc(t('cat.rejected'))}: <b>${fmt(row.rejected)}</b></p>
    ${reasons ? `<p>${esc(t('cat.reasons'))}: ${reasons}</p>` : ''}
    ${row.truncated ? `<p class="text-muted-warn">${esc(t('cat.previewTruncated', {bytes: fmt((row.limits || {}).max_bytes), records: fmt((row.limits || {}).max_candidates)}))}</p>` : ''}
    <p class="hint">HTTP ${esc(row.http_state)} · ${esc(row.parse_state)} · ${esc(row.cache_state)} · ${esc(row.format || '—')} · ${esc(t('cat.pages'))} ${fmt(row.pages)}${row.error ? ` · <span class="catalog-err">${esc(row.error)}</span>` : ''}</p>
    ${(row.sample || []).length ? `<pre class="catalog-sample">${esc(row.sample.join('\n'))}</pre>` : ''}
  </div>`;
}

async function previewSource(sourceId) {
  try {
    const row = await api('/api/sources/check', {id: sourceId});
    toast(t('cat.accepted') + ': ' + fmt(row.accepted));
    await loadCatalogDetail(sourceId);
    const detail = $('catalog-detail');
    if (detail) {
      const extra = document.createElement('div');
      extra.innerHTML = previewHtml(row);
      detail.prepend(extra);
      applyI18n(extra);
    }
  } catch (error) {
    toast(t('cat.previewFailed', {reason: error.message}), true);
  }
}

function bindSourceRefresh(refreshBtn) {
  const spinner = refreshBtn.querySelector('.btn-spinner');
  const label = refreshBtn.querySelector('.btn-label');
  const note = $('catalog-update-note');
  const key = 'workbench.catalog-refresh';
  let active = false;
  let reading = false;
  let timer = null;
  let failures = 0;
  let polls = 0;

  function mark(running) {
    active = running;
    refreshBtn.disabled = running;
    spinner?.classList.toggle('hidden', !running);
    if (label) label.textContent = t('cat.update');
    try {
      if (running) sessionStorage.setItem(key, 'pending');
      else sessionStorage.removeItem(key);
    } catch { /* Continue in this page when tab storage is unavailable. */ }
  }

  function show(message) {
    if (note) {
      note.hidden = false;
      note.textContent = message;
    }
  }

  function visible() {
    return currentTab === 'sources' && !document.hidden;
  }

  function schedule(delay) {
    clearTimeout(timer);
    timer = null;
    if (active && !reading && visible()) timer = setTimeout(poll, delay);
  }

  async function poll() {
    if (reading || !active || !visible()) return;
    reading = true;
    try {
      const job = await api('/api/sources/update-status');
      failures = 0;
      if (job.running) {
        polls++;
        if (polls >= 10) show(t('cat.updateStillRunning'));
        else if (['downloading', 'validating'].includes(job.stage)) show(t('cat.updateStage.' + job.stage));
        else show(t('cat.updating'));
        return;
      }
      if (job.stage === 'idle') {
        // A restarted Desktop has no record of the old request.
        if (note) note.hidden = true;
        await reloadCatalog();
        mark(false);
        return;
      }
      const count = value => fmt(Array.isArray(value) ? value.length : value);
      const message = job.error
        ? t('cat.updateFailed', {reason:serverText(job.error, {api:true, code:job.code})})
        : job.not_modified ? t('cat.updateNotModified') : t('cat.updateDone', {
            revision:job.revision, added:count(job.added), changed:count(job.changed), retired:count(job.retired)});
      show(message);
      if (visible()) toast(message, Boolean(job.error));
      await reloadCatalog();
      mark(false);
    } catch (error) {
      // Only status reads may be retried. Never repeat the user's refresh.
      if (++failures >= 3) {
        mark(false);
        show(error.message);
        if (visible()) toast(error.message, true);
      }
    } finally {
      reading = false;
      schedule(failures ? 1000 * failures : polls < 10 ? 400 : 2500);
    }
  }

  refreshBtn.onclick = async () => {
    if (reading || active) return;
    const requestId = Array.from(crypto.getRandomValues(new Uint8Array(16)),
                                 byte => byte.toString(16).padStart(2, '0')).join('');
    reading = true;
    polls = failures = 0;
    mark(true);
    show(t('cat.updating'));
    try {
      await api('/api/sources/refresh', {request_id:requestId});
    } catch (error) {
      // The update might have started even though the POST reply was lost.
      // Never attribute another tab's completed update to this click.
      const observed = await api('/api/sources/update-status').catch(() => null);
      if (observed?.request_id !== requestId) {
        mark(false);
        show(error.message);
        if (visible()) toast(error.message, true);
      }
    } finally {
      reading = false;
      schedule(0);
    }
  };
  document.addEventListener('visibilitychange', () => schedule(0));
  document.addEventListener('pwb:tab', () => schedule(0));
  window.addEventListener('pageshow', () => schedule(0));
  window.addEventListener('pagehide', () => clearTimeout(timer));
  try {
    if (sessionStorage.getItem(key) === 'pending') {
      mark(true);
      schedule(0);
    }
  } catch { /* No status retained by this tab. */ }
}

async function previewNewSource(addPreview) {
  addPreview.disabled = true;
  try {
    const payload = {
      url: $('catalog-add-url').value.trim(),
      kind: $('catalog-add-kind').value,
      allow_private: $('catalog-add-private').checked
    };
    const row = await api('/api/sources/preview', payload, {timeoutMs: 90000});
    const res = $('catalog-add-result');
    if (res) res.innerHTML = previewHtml(row);
  } catch (error) {
    const res = $('catalog-add-result');
    if (res) res.innerHTML = `<p class="catalog-err">${esc(t('cat.previewFailed', {reason: error.message}))}</p>`;
  } finally {
    addPreview.disabled = false;
  }
}

async function submitNewSource() {
  try {
    const payload = {
      url: $('catalog-add-url').value.trim(),
      kind: $('catalog-add-kind').value
    };
    const value = await api('/api/sources/add', payload);
    toast(t('cat.addDone', {id: value.id}));
    $('catalog-add-url').value = '';
    const res = $('catalog-add-result');
    if (res) res.innerHTML = '';
    await reloadCatalog();
  } catch (error) {
    toast(error.message, true);
  }
}

// ---------------------------------------------------------------------------
// Source scope exclusions
//
// The dialog existed in the markup since the first version and only ever had a
// close handler: nothing called showModal, so the four routes behind it were
// unreachable from the page.  It opens from the sources page now and shows
// what is really excluded.
// ---------------------------------------------------------------------------

function renderScopeList(view) {
  const body = $('scope-body');
  const rows = (view && view.proxies) || [];
  const count = $('scope-count');
  if (count) count.textContent = fmt(view ? view.count : 0);
  if (!body) return;
  const title = $('scope-title');
  if (title) title.textContent = t('cat.scopeListTitle');
  const sources = (view && view.sources) || [];
  body.innerHTML = `
    <p class="hint">${esc(t('cat.scopeHint'))}</p>
    <div class="dialog-tools">
      ${sources.map(source => `<button class="button light chip" data-scope-clear-source="${esc(source)}">${esc(t('cat.scopeClearSource'))}: ${esc(source)}</button>`).join('')}
      <button class="button danger chip" data-scope-clear-all="1">${esc(t('cat.scopeClearAll'))}</button>
    </div>
    ${rows.length ? `<table class="imp-table"><thead><tr>
        <th>${esc(t('cat.scopeProxy'))}</th><th>${esc(t('cat.scopeSource'))}</th>
        <th>${esc(t('cat.scopeWhen'))}</th>
      </tr></thead><tbody>${rows.slice(0, 500).map(row => `<tr>
        <td class="mono">${esc(row.proxy)}</td>
        <td class="mono">${esc(row.source || '—')}${row.shared ? ' · ' + esc(t('cat.scopeShared')) : ''}</td>
        <td>${esc(humanWhen(row.created_at))}</td>
      </tr>`).join('')}</tbody></table>
      ${(view.truncated ? `<p class="hint">${esc(fmt(view.count - 500))} …</p>` : '')}`
      : `<p class="hint">${esc(t('cat.scopeEmpty'))}</p>`}`;
  body.querySelectorAll('[data-scope-clear-source]').forEach(button => {
    button.onclick = () => clearScope({source: button.dataset.scopeClearSource});
  });
  const clearAll = body.querySelector('[data-scope-clear-all]');
  if (clearAll) clearAll.onclick = () => clearScope({});
}

async function clearScope(payload) {
  try {
    const result = await api('/api/sources/scope/clear', payload);
    toast(t('cat.scopeDone', {count: fmt(result.removed || 0)}));
    await refreshScope();
    await poll();
  } catch (error) {
    toast(error.message, true);
  }
}

async function openScopeDialog() {
  const dialog = $('scope-dialog');
  if (dialog && typeof dialog.showModal === 'function' && !dialog.open) {
    const body = $('scope-body');
    if (body) body.innerHTML = '<div class="details-loading"><span class="spinner" aria-hidden="true"></span></div>';
    dialog.showModal();
  }
  renderScopeList(await refreshScope());
}
