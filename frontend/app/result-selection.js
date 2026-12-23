const selectedProxies = new Set();
const selectedMeasurements = new Map();

function selectedMeasurement(proxy) {
  return selectedMeasurements.get(proxy) || null;
}

function useExplicitSelection() {
  resultState.scope = 'selected';
  if ($('results-scope-select')) $('results-scope-select').value = 'selected';
}

function selectMeasurements(data, checked, index = null) {
  if (resultState.loading || data !== resultData || !data?.scope_digest ||
      resultState.digest !== data.scope_digest || !data.rows.length) {
    updateSelectionUI();
    return;
  }
  const rows = index === null ? data.rows : [data.rows[index]];
  if (!rows[0]) return;
  if (window.PWBSelection.select(selectedProxies, selectedMeasurements,
      rows, (data.offset || 0) + (index ?? 0), checked)) {
    // Removing the final check must not expand the next action to the full page.
    useExplicitSelection();
  } else toast(t('picked.limit'),true);
  updateSelectionUI();
}

function updateSelectionUI() {
  const bar = $('selection-action-bar');
  const countBadge = $('selection-count');
  const selectAll = $('select-all-proxies');
  const count = selectedProxies.size;
  if (!count) selectedMeasurements.clear();
  const checkboxes = document.querySelectorAll('.proxy-select-box');
  let checked = 0;
  const here = new Set();
  for (const box of checkboxes) {
    const proxy = box.dataset.proxy;
    box.checked = selectedProxies.has(proxy);
    if (box.checked) {
      ++checked;
      here.add(proxy);
    }
  }
  if (selectAll) {
    selectAll.checked = checked > 0 && checked === checkboxes.length;
    selectAll.indeterminate = checked > 0 && checked < checkboxes.length;
  }
  if (bar) {
    const isVisible = count > 0 || (currentTab === 'results' && checkboxes.length > 0);
    bar.classList.toggle('hidden', !isVisible);
    bar.classList.toggle('active', isVisible);
    bar.classList.toggle('no-selection', count === 0);
    bar.setAttribute('aria-hidden', String(!isVisible));
    bar.setAttribute('data-bulk-scope',resultState.scope);
  }
  if (countBadge) {
    countBadge.textContent = t('picked.review', {count:fmt(count)});
    countBadge.disabled = !count;
    countBadge.title = t('picked.here', {here:fmt(here.size), other:fmt(count - here.size)});
  }
  document.dispatchEvent?.(new Event('pwb:selection'));
}

function setupSelectionCollection(parent, draft) {
  const panel = $('picked-collection');
  if (!panel) return;
  const launch = $('selection-to-collection'), close = $('picked-collection-close');
  const input = $('picked-collection-name'), status = $('picked-collection-status');
  const members = $('picked-collection-members'), check = $('picked-collection-check');
  const submit = $('picked-collection-create'), view = $('picked-collection-view');
  const target = $('picked-collection-target'), chooser = $('picked-collection-chooser');
  const field = $('picked-collection-field');
  let session = null, seq = 0, writing = false;

  function destinations(selected = '') {
    const active = collectionsState.items.filter(item => item.kind === 'private' && !item.archived);
    const names = new Set(), duplicates = new Set();
    for (const item of active) {
      if (names.has(item.name)) duplicates.add(item.name);
      names.add(item.name);
    }
    target.innerHTML = `<option value="">${esc(t('pickedList.new'))}</option>` + active.map(item => {
      const suffix = duplicates.has(item.name) ? ' · ' + item.id : '';
      return `<option value="${esc(item.id)}">${esc(collectionLabel(item) + suffix)}</option>`;
    }).join('');
    session.destinations = new Map(active.map(item => [item.id,item.name]));
    target.value = session.destinations.has(selected) ? selected : '';
    chooser.hidden = !active.length;
  }

  function showMembers(known) {
    const rows = items => items.map(item => `<code class="maint-row">${esc(item.proxy)}</code>`).join('');
    const {items} = session;
    if (known?.size) {
      const fresh = items.filter(item => !known.has(item.proxy));
      const kept = items.filter(item => known.has(item.proxy));
      const label = (key,n) => esc(t(key,{count:fmt(n)}));
      const added = fresh.length ? `<strong>${label('pickedList.fresh',fresh.length)}</strong>` : '';
      members.innerHTML = added + rows(fresh) +
        `<strong>${label('pickedList.known',kept.length)}</strong>` + rows(kept);
    } else {
      members.innerHTML = rows(items);
    }
    members.scrollTop = 0;
  }

  function reset() {
    ++seq;
    session.review = null;
    if (session.known) showMembers();
    session.known = null;
    submit.disabled = true;
    check.disabled = !target.value && !input.value.trim();
    field.hidden = !!target.value;
    submit.textContent = t(target.value ? 'pickedList.add' : 'restoreList.create');
    status.textContent = t(target.value ? 'pickedList.compare' : check.disabled ? 'col.newName' : 'pickedList.review');
  }

  function unchanged() {
    const current = draft();
    return current && current.length === session.items.length &&
      current.every((item,i) => item.detail_token === session.items[i].detail_token && item.proxy === session.items[i].proxy);
  }

  function showError(error, saving) {
    reset();
    if (error.code === 'selection_changed') {
      session.stale = true;
      target.disabled = input.disabled = check.disabled = true;
      status.textContent = t('pickedList.stale');
    } else if (error.code === 'collection_changed') {
      const request = seq, selected = target.value;
      status.textContent = t('pickedList.changed');
      loadCollections().then(() => {
        if (request !== seq || !panel.open) return;
        destinations(selected);
        reset();
        status.textContent = t('pickedList.changed');
      });
    } else if (error.code === 'name_conflict') {
      status.textContent = t('restoreList.nameConflict');
      input.focus();
    } else {
      status.textContent = t(saving ? 'pickedList.uncertain' : 'pickedList.failed');
    }
  }

  async function preview() {
    if (!session || session.saved || session.stale || writing || !panel.open) return;
    reset();
    if (check.disabled) return;
    if (!unchanged()) { showError({code:'selection_changed'}); return; }
    const request = seq;
    const destination = target.value ? {collection:target.value} : {name:input.value.trim()};
    const payload = {...destination,items:session.items};
    check.disabled = true;
    status.textContent = t('activity.loading');
    try {
      const data = await api('/api/collections/from-selection-preview',payload);
      if (request !== seq || !panel.open) return;
      if (!unchanged()) { showError({code:'selection_changed'}); return; }
      if (data.members !== payload.items.length) throw new Error();
      check.disabled = false;
      if (payload.collection) {
        if (data.kind !== 'private' || data.collection !== payload.collection || !data.name ||
            !Array.isArray(data.already)) throw new Error();
        if (session.destinations.get(payload.collection) !== data.name) {
          showError({code:'collection_changed'});
          return;
        }
        const known = new Set(data.already);
        if (known.size !== data.already.length || data.added !== data.members - known.size ||
            payload.items.filter(item => known.has(item.proxy)).length !== known.size) throw new Error();
        session.known = known;
        showMembers(known);
        status.textContent = t(data.added ? 'pickedList.ready' : 'pickedList.allKnown',
          {name:data.name,count:fmt(data.added),known:fmt(known.size)});
        if (!data.added) return;
      } else {
        if (data.name !== payload.name) throw new Error();
        status.textContent = t('restoreList.ready',{name:data.name,count:fmt(data.members)});
      }
      if (!data.preview_token) throw new Error();
      session.name = data.name;
      session.review = {...payload,confirm_count:payload.collection ? data.added : data.members,
                        preview_token:data.preview_token};
      submit.disabled = false;
      submit.focus();
    } catch (error) {
      if (request === seq && panel.open) showError(error,false);
    }
  }

  launch.onclick = () => {
    if (panel.open || writing || launch.disabled) return;
    const items = draft();
    if (!items?.length || items.some(item => !item.detail_token)) {
      toast(t('pickedList.stale'),true);
      return;
    }
    session = {items};
    input.value = '';
    input.disabled = target.disabled = false;
    view.hidden = true;
    submit.hidden = check.hidden = false;
    $('picked-collection-size').textContent = t('pickedList.count',{count:fmt(items.length)});
    destinations();
    showMembers();
    reset();
    panel.showModal();
    panel.scrollTop = 0;
    (chooser.hidden ? input : target).focus();
  };
  input.oninput = target.onchange = () => { if (session && !writing && !session.stale) reset(); };
  input.onkeydown = event => {
    if (event.key === 'Enter' && !event.isComposing && !check.disabled) {
      event.preventDefault();
      return preview();
    }
  };
  check.onclick = preview;
  submit.onclick = async () => {
    if (!session?.review || !panel.open || writing || submit.disabled) return;
    if (!unchanged()) { showError({code:'selection_changed'}); return; }
    const body = session.review;
    if ((body.collection || '') !== target.value || (!body.collection && body.name !== input.value.trim())) {
      reset();
      return;
    }
    const request = ++seq;
    session.review = null;
    writing = close.disabled = input.disabled = target.disabled = check.disabled = submit.disabled = true;
    status.textContent = t('restoreList.saving');
    try {
      const data = await api('/api/collections/from-selection',body);
      if (data.kind !== 'private' || !data.collection || data.name !== session.name ||
          data.members !== body.items.length || (body.collection &&
          (data.collection !== body.collection || data.added !== body.confirm_count))) throw new Error();
      await loadCollections();
      if (request !== seq || !panel.open) return;
      session.saved = data.collection;
      status.textContent = body.collection
        ? t('pickedList.done',{name:data.name,count:fmt(data.added),known:fmt(session.known.size)})
        : t('restoreList.done',{name:data.name,count:fmt(data.members)});
      chooser.hidden = field.hidden = submit.hidden = check.hidden = true;
      view.hidden = false;
      view.focus();
    } catch (error) {
      if (request === seq && panel.open) showError(error,true);
    } finally {
      writing = close.disabled = false;
      target.disabled = input.disabled = !!session?.stale;
    }
  };
  view.onclick = async () => {
    const id = session?.saved;
    if (!id || writing) return;
    panel.close();
    parent.close();
    showTab('sources');
    await loadCollections(id);
    const box = $('collection-members-box');
    if (currentTab === 'sources' && box?.open && collectionsState.detailId === id) {
      $('collection-browse').focus({preventScroll:true});
      box.scrollIntoView({block:'start'});
    }
  };
  close.onclick = () => { if (!writing) panel.close(); };
  panel.addEventListener('cancel', event => { if (writing) event.preventDefault(); });
  panel.addEventListener('close', () => {
    if (panel.open) return;
    ++seq;
    session = null;
    input.value = target.innerHTML = status.textContent = members.innerHTML = '';
  });
}

function setupSelectionReview() {
  const panel = $('selection-review'), opener = $('selection-count');
  if (!panel || !opener) return;
  const search = $('selection-search'), where = $('selection-location'), order = $('selection-order');
  const entries = $('selection-entries'), range = $('selection-range'), status = $('selection-status');
  const save = $('selection-save'), remove = $('selection-remove-matching'), keep = $('selection-keep-matching');
  const revert = $('selection-revert'), create = $('selection-to-collection');
  let current = null, page = null;
  const size = 15;

  setupSelectionCollection(panel, () => {
    if (!panel.open || !valid()) return null;
    return [...current.original.values()].filter(item => !current.removed.has(item.proxy))
      .map(({proxy,detail_token}) => ({proxy,detail_token}));
  });

  function valid() {
    return current && current.digest === resultState.digest && current.digest === resultState.selectionScope &&
      current.original.size === selectedMeasurements.size &&
      [...current.original].every(([proxy,row]) => selectedMeasurement(proxy) === row);
  }
  function invalidate() {
    current = page = null;
    entries.innerHTML = '';
    create.disabled = save.disabled = remove.disabled = keep.disabled = revert.disabled = true;
    search.disabled = where.disabled = order.disabled = true;
    displayPageRange('picked-',range,null);
    range.textContent = '';
    status.textContent = t('picked.changed');
  }
  function summarize() {
    const removed = current.removed;
    const left = current.original.size - removed.size;
    create.disabled = !left;
    status.textContent = t('picked.summary',{count:fmt(left),removed:fmt(removed.size)});
    save.textContent = t(left ? 'picked.saveCount' : 'results.clearSelection',{count:fmt(left)});
    revert.disabled = !removed.size;
    remove.disabled = !current.matches.some(item => !removed.has(item.proxy));
    keep.disabled = !current.matches.length || current.matches.length === current.original.size;
  }
  function draw(offset = 0) {
    if (!current) return;
    const rows = current.matches.slice(offset,offset+size);
    page = {rows, offset, matched:current.matches.length, limit:size};
    displayPageRange('picked-',range,page);
    entries.innerHTML = rows.map((row,index) => {
      const shown = current.visible.has(row.proxy);
      const info = [t(shown ? 'scope.page' : 'picked.other')];
      if (row.country) info.push(row.country);
      if (Number.isFinite(row.latency_ms) && row.latency_ms >= 0) info.push(ms(fmt(row.latency_ms)));
      if (Number.isSafeInteger(row.access_revision)) info.push(t('measure.revision',{number:fmt(row.access_revision)}));
      return `<label class="maint-row"><input type="checkbox" data-picked="${index}" ${current.removed.has(row.proxy) ? '' : 'checked'}>
        <span class="picked-label"><code>№${fmt(row.position)} · ${esc(row.proxy)}</code>
          <small>${esc(info.join(' · '))}</small></span></label>`;
    }).join('');
    entries.scrollTop = 0;
    entries.querySelectorAll('[data-picked]').forEach(box => {
      box.onchange = () => {
        if (!current || page?.rows !== rows) return;
        const proxy = rows[Number(box.dataset.picked)].proxy;
        if (box.checked) current.removed.delete(proxy);
        else current.removed.add(proxy);
        summarize();
      };
    });
    summarize();
  }
  function filter() {
    if (!current) return;
    current.matches = window.PWBSelection.filter(current.original,current.visible,
      {q:search.value.trim(),where:where.value,order:order.value});
    draw();
  }
  opener.onclick = () => {
    if (panel.open || resultState.loading || !resultState.digest || !selectedProxies.size) return;
    if (selectedProxies.size !== selectedMeasurements.size || resultState.digest !== resultState.selectionScope) {
      toast(t('picked.changed'),true);
      return;
    }
    current = {digest:resultState.digest,original:new Map(selectedMeasurements),removed:new Set(),
      visible:new Set(resultData.rows.map(row => row.proxy))};
    search.disabled = where.disabled = order.disabled = save.disabled = false;
    search.value = '';
    where.value = 'all';
    order.value = 'selected';
    filter();
    panel.showModal();
    panel.scrollTop = 0;
    search.focus();
  };
  search.oninput = where.onchange = order.onchange = filter;
  bindPageControls('picked-', () => page, draw);
  remove.onclick = () => {
    if (!current || remove.disabled) return;
    for (const item of current.matches) current.removed.add(item.proxy);
    draw(page.offset);
  };
  keep.onclick = () => {
    if (!current || keep.disabled) return;
    current.removed = new Set(current.original.keys());
    for (const item of current.matches) current.removed.delete(item.proxy);
    draw(page.offset);
  };
  revert.onclick = () => {
    if (!current) return;
    current.removed.clear();
    draw(page.offset);
  };
  save.onclick = () => {
    if (!panel.open || save.disabled) return;
    if (!valid()) { invalidate(); return; }
    if (resultState.loading) { status.textContent = t('picked.loading'); return; }
    for (const proxy of current.removed) {
      selectedProxies.delete(proxy);
      selectedMeasurements.delete(proxy);
    }
    useExplicitSelection();
    panel.close();
    updateSelectionUI();
  };
  $('selection-close').onclick = $('selection-cancel').onclick = () => panel.close();
  panel.addEventListener('close', () => {
    if (panel.open) return;
    current = page = null;
    entries.innerHTML = search.value = status.textContent = '';
  });
  document.addEventListener('pwb:selection', () => {
    if (panel.open && current && !valid()) invalidate();
  });
}

function telegramResultLink(proxy) {
  if (!proxy.startsWith('socks5://')) return '';
  const {host, port} = splitGatewayAddress(proxy.slice('socks5://'.length));
  if (!host || !/^\d{1,5}$/.test(port) || Number(port) < 1 || Number(port) > 65535) return '';
  return `tg://socks?server=${encodeURIComponent(host)}&port=${port}`;
}

function checkRatio(history) {
  const {checks, passes} = history || {};
  if (!Number.isSafeInteger(checks) || checks <= 0 ||
      !Number.isSafeInteger(passes) || passes < 0 || passes > checks) return '—';
  return `${fmt(passes)}/${fmt(checks)}`;
}

function renderResultsError(error) {
  renderReadWarning(null);
  updateRankingTools(null);
  const rowsContainer = $('result-rows');
  if (!rowsContainer) return;
  const ico = typeof pwIcon === 'function' ? pwIcon('alert', 24) : '!';
  rowsContainer.innerHTML = `<tr><td colspan="16" class="empty"><div class="empty-table-state is-error">` +
    `<div class="empty-table-icon" aria-hidden="true">${ico}</div>` +
    `<div class="empty-table-title">${esc(error && error.message ? error.message : t('error.app'))}</div>` +
    `<button type="button" class="button light chip" id="results-retry">${esc(t('results.retry'))}</button></div></td></tr>`;
  const retry = $('results-retry');
  if (retry) retry.onclick = () => loadResults();
}

function setupPersonalFilters() {
  const panel = $('personal-filters');
  if (!panel) return;
  $('result-mark').onchange = () => { offset = 0; loadResults(); };
  $('result-tag').oninput = scheduleResults;
  $('result-note-search').oninput = scheduleResults;
  $('result-marks-clear').onclick = () => changeResultFilter('clear_marks');
  $('result-rows').addEventListener('click', event => {
    const button = event.target.closest('[data-result-tag]');
    if (!button || resultState.loading) return;
    $('result-tag').value = button.dataset.resultTag;
    panel.open = true;
    offset = 0;
    loadResults();
  });
}

function updateTagSuggestions(tags) {
  const list = $('result-tag-suggestions');
  if (!list) return;
  const items = Array.isArray(tags) ? tags : [];
  const key = JSON.stringify(items);
  if (list.dataset.values === key) return;
  list.dataset.values = key;
  list.innerHTML = items.map(tag => `<option value="${esc(tag)}"></option>`).join('');
}

function renderFreshFile(data, report) {
  const box = $('fresh-file');
  if (!box) return;
  const total = report?.rows_total || 0;
  const partial = report?.published && report.available > 0 && report.available < total;
  for (const id of ['archive-warning', 'mobile-archive-warning', 'gateway-archive-warning']) {
    const warning = $(id);
    if (!warning) continue;
    warning.hidden = !partial;
    warning.textContent = partial ? t('freshFile.archive', {
      count: fmt(total - report.available), total: fmt(total)
    }) : '';
  }
  const info = data?.fresh_file;
  box.hidden = !info || data.view !== 'fresh' || !data.published || !data.scope_digest;
  const button = $('fresh-file-save');
  const choices = $('fresh-file-format');
  const busy = button.dataset.saving === '1';
  const unavailable = box.hidden || !report?.published || report.stale || report.generation !== data?.generation;
  const ready = !unavailable && info.rows > 0 && info.rows <= info.limit;
  button.disabled = busy || !ready;
  choices.disabled = button.disabled;
  if (box.hidden) return;
  button.textContent = busy ? t('freshFile.saving') : t('freshFile.save', {count:fmt(info.rows)});
  const hint = unavailable || !info.rows ? 'freshFile.none'
    : info.rows > info.limit ? 'freshFile.limit' : 'freshFile.scope';
  $('fresh-file-hint').textContent = t(hint, {limit:fmt(info.limit)});
  button.onclick = async () => {
    if (button.disabled || resultState.loading || data.scope_digest !== resultState.digest) return;
    const fmtKey = choices.value;
    const query = resultQuery();
    const scope = data.scope_digest;
    const revision = resultRevision;
    const changed = () => revision !== resultRevision || resultState.loading || scope !== resultState.digest ||
      state.export?.generation !== data.generation || !state.export?.published || state.export.stale;
    button.dataset.saving = '1';
    renderFreshFile(data, state.export);
    try {
      const response = await api('/api/results/fresh-download',
        {query, scope_digest:scope, format:fmtKey, exit_region:fmtKey !== 'txt'}, {download:true});
      if (response.status === 409 || changed()) {
        if (revision === resultRevision) loadResults();
        toast(t('freshFile.changed'), true);
        return;
      }
      if (!response.ok) throw new Error(t('freshFile.failed'));
      const blob = await response.blob();
      const count = Number(response.headers.get('X-Result-Count'));
      if (changed()) { toast(t('freshFile.changed'), true); return; }
      if (!blob.size || !Number.isSafeInteger(count) || count < 1) throw new Error(t('freshFile.failed'));
      await saveAsFallback(blob, 'fresh-results.' + fmtKey);
      toast(t('freshFile.saved', {count:fmt(count)}));
    } catch (error) {
      toast(error.message || t('freshFile.failed'), true);
    } finally {
      delete button.dataset.saving;
      renderFreshFile(resultData, state.export);
    }
  };
}
