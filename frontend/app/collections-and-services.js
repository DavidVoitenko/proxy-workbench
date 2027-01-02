// The program makes these two lists itself, and their names lie in the database in one language.
const OWN_COLLECTIONS = {'public-base': ['Публичная база', 'col.publicBase'], 'legacy-collected': ['Ранее собранные', 'col.collectedBefore']};
function withCollectionNames(items) {
  return (items || []).map(item => {
    const [name, key] = OWN_COLLECTIONS[item.id] || [];
    return key && item.name === name ? {...item, name: t(key)} : item;
  });
}

function updateCollectionNote() {
  const note = $('collection-note');
  if (!note) return;
  const id = $('collection-scope')?.value;
  const item = collectionsState.items.find(entry => entry.id === id);
  note.textContent = item ? t('col.scopeSet', {name: item.name}) : (id ? t('col.scopeUnknown') : '');
}

function renderCollectionScope(selection) {
  fillCollectionSelect('collection-scope', collectionsState.items, selection);
  updateCollectionNote();
}

function renderCollections(view, memberId = collectionsState.detailId) {
  collectionsState.items = withCollectionNames(view.collections);
  collectionsState.selected = view.selected || '';
  renderCollectionScope();
  fillCollectionSelect('result-collection', collectionsState.items);
  document.dispatchEvent?.(new Event('pwb:collection'));
  const count = $('col-count');
  if (count) count.textContent = fmt(collectionsState.items.length);
  const list = $('collection-list');
  if (list) {
    list.innerHTML = collectionsState.items.length
      ? collectionsState.items.map(item => `
        <div class="catalog-row collection-row" data-collection-id="${esc(item.id)}">
          <div class="catalog-cell catalog-cell-source">
            <strong>${esc(item.name)}</strong>
            <div class="catalog-id">${esc(item.id)}</div>
          </div>
          <div class="catalog-cell catalog-cell-state">
            <span class="badge subtle">${esc(item.kind === 'public' ? t('col.public') : t('col.private'))}</span>
            ${item.archived ? `<span class="badge warn">${esc(t('col.archived'))}</span>` : ''}
          </div>
          <div class="catalog-cell catalog-cell-data">
            <span class="badge ${item.members ? 'pass' : 'subtle'}">${esc(collectionSize(item.members || 0))}</span>
          </div>
          <div class="catalog-cell catalog-cell-choice">
            <div class="catalog-actions">
              <button class="button chip" data-collection-members="${esc(item.id)}" ${item.archived ? 'disabled' : ''}>${esc(t('col.membersTitle'))}</button>
              <button class="button chip" data-collection-use="${esc(item.id)}" ${item.archived ? 'disabled' : ''}>${esc(t('col.use'))}</button>
            </div>
          </div>
        </div>`).join('')
      : `<p class="hint">${esc(t('col.noDatabase'))}</p>`;
    list.querySelectorAll('[data-collection-use]').forEach(button => {
      button.onclick = () => useCollection(button.dataset.collectionUse);
    });
    list.querySelectorAll('[data-collection-members]').forEach(button => {
      button.onclick = () => {
        const box = $('collection-members-box');
        if (box) box.open = true;
        loadCollectionMembers(button.dataset.collectionMembers);
      };
    });
  }
  const active = collectionsState.items.filter(item => !item.archived);
  const target = memberId || $('collection-scope')?.value || '';
  const shown = active.some(item => item.id === target) ? target : '';
  fillCollectionSelect('collection-browse', active, shown);
  updatePairLists(active, shown);
  if (memberId || collectionsState.detailId || $('collection-members-box')?.open) loadCollectionMembers(shown);
}

async function loadCollections(memberId) {
  const request = ++collectionsState.listRequest;
  const opened = collectionsState.detailId;
  try {
    const view = await api('/api/collections');
    if (request !== collectionsState.listRequest) return;
    const show = opened === collectionsState.detailId ? memberId : undefined;
    renderCollections(view, show);
    if (show && $('collection-members-box')) $('collection-members-box').open = true;
    // The import card offers the same lists, so a file can be aimed at the
    // user's own list without leaving the page.
    if (typeof fillSelect === 'function') {
      const importSelect = $('import-collection');
      fillSelect(importSelect, collectionsState.items, {
        value: (importSelect || {}).value || view.selected || '',
        label: item => `${item.name} (${item.kind === 'public' ? t('col.public') : t('col.private')})`
      });
    }
  } catch (error) {
    if (request !== collectionsState.listRequest) return;
    const list = $('collection-list');
    if (list) list.innerHTML = `<p class="hint">${esc(error.message)}</p>`;
  }
}

function useCollection(id) {
  const select = $('collection-scope');
  if (!select) return;
  select.value = id;
  collectionsState.selected = id;
  updateCollectionNote();
  if (typeof updateSpeedBudget === 'function') updateSpeedBudget();
  const item = collectionsState.items.find(entry => entry.id === id);
  toast(t('col.scopeSet', {name: item ? item.name : id}));
}

function setCollectionBusy(busy) {
  const box = $('collection-members');
  if (box) box.setAttribute?.('aria-busy', String(busy));
  for (const id of ['first', 'prev', 'next', 'last']) {
    const button = $('collection-' + id);
    if (button) button.disabled = busy || (['first', 'prev'].includes(id)
      ? !collectionsState.offset : collectionsState.offset + collectionsState.memberLimit >= collectionsState.matched);
  }
}

async function loadCollectionMembers(collectionId, at = collectionsState.offset, address = '') {
  const box = $('collection-members');
  if (!box) return;
  const page = $('collection-page');
  const search = $('collection-search');
  const overlap = $('collection-overlap');
  const browse = $('collection-browse');
  const request = ++collectionsState.request;
  clearTimeout(collectionsState.timer);
  if (collectionsState.detailId !== collectionId) {
    // An unsent paste belongs to its own list, even if a different list is opened.
    const input = $('collection-input');
    const {detailId, drafts} = collectionsState;
    if (input && detailId && input.value) drafts.set(detailId, input.value);
    if (input && detailId !== null) input.value = drafts.get(collectionId) || '';
    drafts.delete(collectionId);
    if (search) search.value = '';
    if (overlap) overlap.value = 'all';
    if ($('collection-add-result')) $('collection-add-result').textContent = '';
    collectionsState.detailId = collectionId;
    at = 0;
  }
  if (address) {
    if (search) search.value = address;
    if (overlap) overlap.value = 'all';
  }
  if (browse) browse.value = collectionId || '';
  if ($('collection-input')) $('collection-input').disabled = !collectionId;
  if (page) page.textContent = collectionId ? '…' : t('col.chooseList');
  box.innerHTML = '';
  collectionsState.matched = 0;
  collectionsState.offset = 0;
  setCollectionBusy(Boolean(collectionId));
  if (!collectionId) return;
  const params = new URLSearchParams({
    collection: collectionId, offset: Math.max(0, at), limit: collectionsState.memberLimit,
    q: search?.value.trim() || '', overlap: overlap?.value || 'all'
  });
  try {
    const view = await api('/api/collections/members?' + params);
    if (request !== collectionsState.request) return;
    const shown = view.members || [];
    collectionsState.offset = view.offset;
    collectionsState.matched = view.matched;
    if (page) page.textContent = t('col.range', {
      start: fmt(shown.length ? view.offset + 1 : 0), end: fmt(view.offset + shown.length),
      matched: fmt(view.matched), total: fmt(view.total)
    });
    const names = new Map(collectionsState.items.map(item => [item.id, item.name]));
    box.innerHTML = shown.length ? shown.map((item, index) => {
      const others = (item.collections || []).filter(id => id !== collectionId)
        .map(id => names.get(id) || id).join(', ');
      return `<div class="collection-member">
        <code>${esc(item.proxy)}</code>
        <span class="badge subtle">${esc(item.origin)}</span>
        <span class="text-muted">${esc(others ? t('col.alsoIn', {names: others}) : t('col.unique'))}</span>
        <button type="button" class="button text chip" data-collection-remove="${index}">${esc(t('col.remove'))}</button>
      </div>`;
    }).join('') : `<p class="hint">${esc(t(view.total ? 'col.noMatches' : 'col.membersEmpty'))}</p>`;
    box.scrollTop = 0;
    box.querySelectorAll('[data-collection-remove]').forEach(button => {
      button.onclick = async () => {
        if (request !== collectionsState.request) return;
        button.disabled = true;
        await removeCollectionMember(collectionId, shown[button.dataset.collectionRemove].proxy);
        button.disabled = false;
      };
    });
  } catch (error) {
    if (request !== collectionsState.request) return;
    if (page) page.textContent = t('col.loadFailed');
    box.innerHTML = `<p class="catalog-err">${esc(error.message)}</p>`;
  } finally {
    if (request === collectionsState.request) setCollectionBusy(false);
  }
}

async function removeCollectionMember(collectionId, proxy) {
  try {
    await api('/api/collections/member-remove', {collection: collectionId, proxy, include_members: false});
    const item = collectionsState.items.find(entry => entry.id === collectionId);
    toast(t('col.removed', {name: item ? item.name : collectionId}));
    await loadCollections();
  } catch (error) {
    toast(t('col.removeFailed') + ': ' + error.message, true);
  }
}

function setupCollectionListeners() {
  setupCollectionComparison();
  const refresh = $('col-refresh');
  if (refresh) refresh.onclick = () => loadCollections();

  const scope = $('collection-scope');
  if (scope) scope.onchange = updateCollectionNote;
  const browse = $('collection-browse');
  if (browse) browse.onchange = () => loadCollectionMembers(browse.value);
  const panel = $('collection-members-box');
  if (panel) panel.ontoggle = () => {
    if (panel.open && collectionsState.detailId === null) {
      return loadCollectionMembers(browse?.value || scope?.value || '');
    }
  };
  const search = $('collection-search');
  const overlap = $('collection-overlap');
  const reset = $('collection-reset');
  const restart = () => loadCollectionMembers(collectionsState.detailId, 0);
  if (search) search.oninput = () => {
    clearTimeout(collectionsState.timer);
    ++collectionsState.request;
    setCollectionBusy(true);
    collectionsState.timer = setTimeout(restart, 200);
  };
  if (overlap) overlap.onchange = restart;
  if (reset) reset.onclick = () => {
    if (search) search.value = '';
    if (overlap) overlap.value = 'all';
    return restart();
  };
  for (const id of ['first', 'prev', 'next', 'last']) {
    const button = $('collection-' + id);
    if (!button) continue;
    button.onclick = () => {
      const {detailId, memberLimit, offset, matched} = collectionsState;
      if (button.disabled || !detailId) return;
      const last = Math.floor(Math.max(0, matched - 1) / memberLimit) * memberLimit;
      const at = {first: 0, prev: offset - memberLimit, next: offset + memberLimit, last};
      return loadCollectionMembers(detailId, at[id]);
    };
  }

  const create = $('collection-create');
  if (create) {
    create.onclick = async () => {
      const input = $('collection-name');
      const name = input ? input.value.trim() : '';
      if (!name) { toast(t('col.createFailed') + ': ' + t('col.newName'), true); return; }
      const previous = collectionsState.detailId;
      create.disabled = true;
      try {
        const view = await api('/api/collections', {name});
        if (input && input.value.trim() === name) input.value = '';
        toast(t('col.created', {name: view.name || name}));
        await loadCollections(previous === collectionsState.detailId ? view.collection : undefined);
      } catch (error) {
        toast(t('col.createFailed') + ': ' + error.message, true);
      } finally {
        create.disabled = false;
      }
    };
  }

  const add = $('collection-add');
  if (add) {
    add.onclick = async () => {
      const target = $('collection-browse')?.value;
      const input = $('collection-input');
      const result = $('collection-add-result');
      if (!target || target !== collectionsState.detailId) { toast(t('col.chooseList'), true); return; }
      const text = input?.value || '';
      add.disabled = true;
      try {
        const view = await api('/api/collections/members',
          {collection: target, proxies: text, include_members: false});
        const current = target === collectionsState.detailId;
        if (current && input && input.value === text) input.value = '';
        if (!current && collectionsState.drafts.get(target) === text) collectionsState.drafts.delete(target);
        if (current && result) result.innerHTML = `<p class="hint">${esc(t('col.added', {
          added: fmt(view.added || 0), known: fmt(view.already || 0), rejected: fmt(view.rejected_total || 0)}))}${
          view.dropped ? ` ${esc(t('col.dropped', {count: fmt(view.dropped)}))}` : ''}</p>`;
        await loadCollections();
      } catch (error) {
        if (result && target === collectionsState.detailId) result.innerHTML = `<p class="catalog-err">${esc(error.message)}</p>`;
        toast(t('col.addFailed') + ': ' + error.message, true);
      } finally {
        add.disabled = false;
      }
    };
  }

  const resultFilter = $('result-collection');
  if (resultFilter) {
    resultFilter.onchange = () => {
      offset = 0;
      loadResults();
    };
  }
}

// Service catalog: versioned definitions, sets, and the user's own set.
//
// A preset carries its probes and its pass condition, so the page never claims
// a service works because a request merely answered.  A set is a rule over
// presets; applying one writes the complete field inventory, which is why no
// judge or threshold of the previous set survives.
const serviceCatalogState = {view: null, selected: [], costs: new Map(), detail: null, timer: null, request: 0};
async function reloadServiceCatalog() {
  const list = $('svc-list');
  if (!list) return;
  const request = ++serviceCatalogState.request;
  const query = serviceCatalogQuery();
  try {
    const view = await api('/api/service-catalog?' + query);
    if (request === serviceCatalogState.request && query === serviceCatalogQuery()) renderServiceCatalog(view);
  } catch (error) {
    if (request === serviceCatalogState.request && query === serviceCatalogQuery()) {
      list.innerHTML = `<p class="catalog-err">${esc(error.message)}</p>`;
    }
  }
}

async function applyServiceSet(setId) {
  const view = serviceCatalogState.view;
  const serviceSet = view?.sets?.find(entry => entry.id === setId);
  // A named set is applied as it is; a set the user is building right now is
  // sent as a selection, so the same button works before it has a name.
  const body = serviceSet ? {set: serviceSet.id} : {
    set: 'selection', title: t('svc.selected', {count: fmt(serviceCatalogState.selected.length)}),
    preset_ids: serviceCatalogState.selected.slice(),
    combination: ($('svc-rule') || {}).value || 'any',
    min_passes: Number(($('svc-min-passes') || {}).value || 1)
  };
  try {
    const value = await api('/api/service-catalog/apply', body);
    if (value.settings) fill(value.settings, false);
    syncQuickServiceChips();
    const report = value.report || {};
    toast(t('svc.applied', {
      id: (value.set || {}).id || setId,
      targets: fmt((value.settings && value.settings.targets || []).length),
      fields: fmt((report.set || []).length + (report.cleared || []).length)
    }));
    await reloadServiceCatalog();
  } catch (error) {
    toast(t('svc.applyFailed') + ': ' + error.message, true);
  }
}

async function updateServiceSet(setId) {
  const detail = $('svc-detail');
  const review = serviceCatalogState.detail = {id:setId, kind:'update'};
  try {
    const value = await api('/api/service-catalog/update', {set: setId});
    if (serviceCatalogState.detail === review) renderServiceSetUpdate(detail, value, setId);
  } catch (error) {
    if (serviceCatalogState.detail === review) {
      serviceCatalogState.detail = null;
      toast(t('svc.updateFailed') + ': ' + error.message, true);
    }
  }
}

async function deleteServiceSet(setId) {
  try {
    await api('/api/service-catalog/delete', {set: setId});
    toast(t('common.delete') + ': ' + setId);
    await reloadServiceCatalog();
  } catch (error) {
    toast(t('svc.saveFailed') + ': ' + error.message, true);
  }
}

function setupServiceCatalogListeners() {
  const toggle = $('svc-toggle');
  const body = $('svc-body');
  if (toggle && body) {
    toggle.onclick = () => {
      body.hidden = !body.hidden;
      toggle.setAttribute('aria-expanded', body.hidden ? 'false' : 'true');
      toggle.textContent = body.hidden ? t('svc.open') : t('common.close');
      if (!body.hidden && !serviceCatalogState.view) reloadServiceCatalog();
    };
  }
  const search = $('svc-q');
  if (search) {
    search.oninput = () => {
      clearTimeout(serviceCatalogState.timer);
      serviceCatalogState.timer = setTimeout(reloadServiceCatalog, 250);
    };
  }
  for (const id of ['svc-category', 'svc-capability']) {
    const node = $(id);
    if (node) node.onchange = () => reloadServiceCatalog();
  }
  const apply = $('svc-apply');
  if (apply) apply.onclick = () => applyServiceSet('selection');
  const clear = $('svc-clear');
  if (clear) {
    clear.onclick = () => {
      serviceCatalogState.selected = [];
      serviceCatalogState.costs.clear();
      renderServiceSelection(serviceCatalogState.view);
      reloadServiceCatalog();
    };
  }
  const saveToggle = $('svc-save-toggle');
  const saveForm = $('svc-save-form');
  if (saveToggle && saveForm) {
    saveToggle.onclick = () => {
      saveForm.classList.toggle('hidden');
      if (!saveForm.classList.contains('hidden')) {
        const title = $('svc-set-title');
        if (title && !title.value) title.value = t('svc.setTitle');
      }
    };
  }
  const saveSubmit = $('svc-save-submit');
  if (saveSubmit) {
    saveSubmit.onclick = async () => {
      const body = {
        id: (($('svc-set-id') || {}).value || '').trim(),
        title: (($('svc-set-title') || {}).value || '').trim(),
        preset_ids: serviceCatalogState.selected.slice(),
        combination: ($('svc-rule') || {}).value || 'any',
        min_passes: Number(($('svc-min-passes') || {}).value || 1)
      };
      saveSubmit.disabled = true;
      try {
        const value = await api('/api/service-catalog/save', body);
        toast(t('svc.saved', {id: value.set.id, presets: fmt((value.set.required || []).length + (value.set.optional || []).length)}));
        const result = $('svc-save-result');
        if (result) result.innerHTML = `<p class="hint">${esc(t('svc.saved', {
          id: value.set.id, presets: fmt((value.set.required || []).length + (value.set.optional || []).length)}))}</p>`;
        await reloadServiceCatalog();
      } catch (error) {
        toast(t('svc.saveFailed') + ': ' + error.message, true);
      } finally {
        saveSubmit.disabled = false;
      }
    };
  }
}
