'use strict';

const SERVICE_RULES = ['all', 'any', 'at_least', 'none'];
// The states of a manifest are machine values; each one has a text next to it,
// and an unknown value falls back to "unchanged" instead of showing a raw key.
const SERVICE_RULE_KEYS = {all: 'svc.rule.all', any: 'svc.rule.any', at_least: 'svc.rule.at_least',
                           none: 'svc.rule.none'};
const SERVICE_VERIFICATION_KEYS = {documented: 'svc.verified.documented',
                                   legacy_definition: 'svc.verified.legacy_definition',
                                   unverified_live: 'svc.verified.unverified_live'};
const SERVICE_CHANGE_KEYS = {updated: 'svc.state.updated', added: 'svc.state.added',
                             removed: 'svc.state.removed', deprecated: 'svc.state.deprecated',
                             undeprecated: 'svc.state.undeprecated', unchanged: 'svc.state.unchanged'};
const serviceRuleKey = combination => SERVICE_RULE_KEYS[combination] || SERVICE_RULE_KEYS.any;
const serviceVerificationKey = state => SERVICE_VERIFICATION_KEYS[state] || SERVICE_VERIFICATION_KEYS.unverified_live;
const serviceChangeKey = state => SERVICE_CHANGE_KEYS[state] || SERVICE_CHANGE_KEYS.unchanged;

function serviceCatalogQuery() {
  const params = new URLSearchParams();
  const value = id => {
    const node = $(id);
    return node ? node.value.trim() : '';
  };
  for (const [key, node] of [['q', 'svc-q'], ['category', 'svc-category'], ['capability', 'svc-capability']]) {
    const found = value(node);
    if (found) params.set(key, found);
  }
  return params.toString();
}

function serviceText(preset, key) {
  const suffix = lang === 'ru' ? 'ru' : 'en';
  return preset[key + '_' + suffix] || preset[key + '_en'] || preset[key + '_ru'];
}

function serviceCost(value) {
  return t('svc.selectionCost', {requests:fmt(value.requests_per_pass), bytes:fmt(value.max_bytes),
                                 weight:fmt(value.budget_weight)});
}

function serviceVerificationBadge(preset) {
  const state = preset.verification || 'unverified_live';
  const cls = state === 'documented' ? 'pass' : state === 'legacy_definition' ? 'warn' : 'subtle';
  return `<span class="badge ${cls}">${esc(t(serviceVerificationKey(state)))}</span>`;
}

function serviceRowHtml(preset) {
  const on = serviceCatalogState.selected.includes(preset.id);
  const probes = (preset.probes || []).length;
  const firstUrl = preset.probes && preset.probes[0] ? preset.probes[0].url : '';
  const sign = typeof pwbServiceSign === 'object' && (pwbServiceSign.id(preset.id) || pwbServiceSign.id(firstUrl) || pwbServiceSign.id(preset.title_en || preset.title_ru))
    ? pwbServiceSign.html(preset.id || firstUrl, preset.title_en || preset.title_ru, 'sm')
    : '';
  return `<label class="svc-row${on ? ' selected' : ''}">
    <input type="checkbox" class="svc-check" data-svc-check="${esc(preset.id)}" ${on ? 'checked' : ''}>
    ${sign}
    <span class="svc-row-main">
      <strong>${esc(serviceText(preset, 'title'))}</strong>
      <span class="catalog-id">${esc(preset.id)} v${fmt(preset.version)}</span>
      <span class="text-muted">${esc(preset.capability_title || preset.capability)} · ${fmt(probes)} ${esc(t('svc.probes'))}</span>
      ${serviceVerificationBadge(preset)}
      <span class="text-muted">${esc(serviceCost(preset.cost))}</span>
    </span>
    <button type="button" class="button text chip" data-svc-details="${esc(preset.id)}">${esc(t('svc.detailTitle'))}</button>
  </label>`;
}

function serviceSetHtml(item) {
  const rule = t(serviceRuleKey(item.combination));
  return `<div class="catalog-set${item.applied ? ' applied' : ''}">
    <div class="catalog-set-main">
      <strong>${esc(item.id)}</strong>
      <span class="catalog-set-name">${esc(item.title)}</span>
      <span class="badge subtle">${esc(t('svc.ruleLabel', {rule, min: fmt(item.min_passes || 0)}))}</span>
      <span class="badge subtle">${fmt(item.probes || 0)} ${esc(t('svc.probes'))}</span>
      ${item.origin === 'user' ? `<span class="badge subtle">${esc(t('svc.saveOwn'))}</span>` : ''}
      ${item.applied ? `<span class="badge success">${esc(t('svc.appliedBadge'))}</span>` : ''}
    </div>
    <div class="catalog-set-meta">
      <button class="button light" data-svc-set="${esc(item.id)}">${esc(t('cat.applySet'))}</button>
      <button class="button light" data-svc-set-details="${esc(item.id)}">${esc(t('svc.detailTitle'))}</button>
      <button class="button light" data-svc-set-update="${esc(item.id)}">${esc(t('svc.update'))}</button>
      ${item.origin === 'user' ? `<button class="button text" data-svc-set-delete="${esc(item.id)}">${esc(t('common.delete'))}</button>` : ''}
    </div>
  </div>`;
}

function renderServiceCatalog(view) {
  serviceCatalogState.view = view;
  const summary = view.catalog || {};
  const revision = $('svc-revision');
  if (revision) {
    revision.textContent = `v${fmt(summary.manifest_version || 0)} · ${(summary.generated_at || '').slice(0, 10)}`;
  }
  fillCatalogSelect('svc-category', (summary.categories || []).map(item => item.id),
                    id => (summary.categories || []).find(item => item.id === id)?.title_ru || id);
  fillCatalogSelect('svc-capability', (summary.capabilities || []).map(item => item.id),
                    id => (summary.capabilities || []).find(item => item.id === id)?.title_ru || id);
  const rules = $('svc-rule');
  if (rules && !rules.options.length) {
    for (const rule of SERVICE_RULES) {
      const option = document.createElement('option');
      option.value = rule;
      option.textContent = t(serviceRuleKey(rule));
      rules.appendChild(option);
    }
    rules.value = 'any';
  }
  const sets = $('svc-sets');
  if (sets) sets.innerHTML = (view.sets || []).map(serviceSetHtml).join('');
  const list = $('svc-list');
  if (list) {
    list.innerHTML = (view.presets || []).length
      ? view.presets.map(serviceRowHtml).join('')
      : `<p class="hint">${esc(t('svc.empty'))}</p>`;
  }
  const count = $('svc-count');
  if (count) count.textContent = t('cat.shown', {shown: fmt((view.presets || []).length), total: fmt(view.total || 0)});
  renderServiceSelection(view);
  bindServiceCatalogRows();
  const detail = serviceCatalogState.detail;
  if (detail && detail.kind !== 'update') loadServiceDetail(detail.id, detail.kind);
  if (detail?.kind === 'update' && detail.value) renderServiceSetUpdate($('svc-detail'), detail.value, detail.id);
}

function renderServiceSelection(view) {
  const selected = serviceCatalogState.selected;
  const count = $('svc-selected-count');
  if (count) count.textContent = t('svc.selected', {count: fmt(selected.length)});
  const cost = $('svc-selected-cost');
  if (cost) {
    // Keep selections from other search pages. See servicecatalog.estimated_cost.
    const costs = selected.map(id => serviceCatalogState.costs.get(id));
    cost.textContent = costs.length && costs.every(Boolean) ? serviceCost({
      requests_per_pass: costs.reduce((sum, item) => sum + item.requests_per_pass, 0),
      max_bytes: Math.max(...costs.map(item => item.max_bytes)),
      budget_weight: Number(costs.reduce((sum, item) => sum + item.budget_weight, 0).toFixed(3))
    }) : '';
  }
  const apply = $('svc-apply');
  if (apply) apply.disabled = selected.length === 0;
}

function bindServiceCatalogRows() {
  const list = $('svc-list');
  if (list) {
    list.querySelectorAll('[data-svc-check]').forEach(box => {
      box.onchange = () => {
        const id = box.dataset.svcCheck;
        const at = serviceCatalogState.selected.indexOf(id);
        if (box.checked && at < 0) {
          serviceCatalogState.selected.push(id);
          serviceCatalogState.costs.set(id, serviceCatalogState.view.presets.find(item => item.id === id).cost);
        }
        if (!box.checked && at >= 0) {
          serviceCatalogState.selected.splice(at, 1);
          serviceCatalogState.costs.delete(id);
        }
        box.closest('.svc-row')?.classList.toggle('selected', box.checked);
        renderServiceSelection(serviceCatalogState.view);
      };
    });
    list.querySelectorAll('[data-svc-details]').forEach(button => {
      button.onclick = event => { event.preventDefault(); loadServiceDetail(button.dataset.svcDetails, 'preset'); };
    });
  }
  const sets = $('svc-sets');
  if (!sets) return;
  sets.querySelectorAll('[data-svc-set]').forEach(button => {
    button.onclick = () => applyServiceSet(button.dataset.svcSet);
  });
  sets.querySelectorAll('[data-svc-set-details]').forEach(button => {
    button.onclick = () => loadServiceDetail(button.dataset.svcSetDetails);
  });
  sets.querySelectorAll('[data-svc-set-update]').forEach(button => {
    button.onclick = () => updateServiceSet(button.dataset.svcSetUpdate);
  });
  sets.querySelectorAll('[data-svc-set-delete]').forEach(button => {
    button.onclick = () => deleteServiceSet(button.dataset.svcSetDelete);
  });
}

function renderServiceSetUpdate(node, value, setId) {
  if (!node) return;
  const changes = value.changes || [];
  const changed = changes.filter(change => change.state !== 'unchanged');
  node.hidden = false;
  serviceCatalogState.detail = {id:setId, kind:'update', value};
  node.innerHTML = `
    <div class="dialog-heading">
      <h2>${esc(t('svc.update'))}: ${esc(setId)}</h2>
      <button class="button light" aria-label="${esc(t('common.close'))}" data-svc-close>${typeof pwIcon === 'function' ? pwIcon('x', 16) : '×'}</button>
    </div>
    <p class="hint">${esc(changed.length ? t('svc.updateChanges', {count: fmt(changed.length)})
                                    : t('svc.updatePreview'))}</p>
    ${changes.length ? `<table class="svc-diff"><thead><tr>
        <th>${esc(t('svc.detailTitle'))}</th><th>${esc(t('svc.update'))}</th>
        <th>${esc(t('svc.version'))}</th><th>${esc(t('svc.digest'))}</th></tr></thead>
      <tbody>${changes.map(change => `<tr>
        <td><code>${esc(change.preset_id)}</code></td>
        <td><span class="badge ${change.breaking ? 'fail' : 'subtle'}">${esc(t(serviceChangeKey(change.state)))}</span></td>
        <td>${esc(change.from_version)} → ${esc(change.to_version)}${change.breaking ? ` · <span class="badge fail">${esc(t('svc.breaking'))}</span>` : ''}</td>
        <td class="text-muted">${esc(String(change.from_digest || '').slice(0, 10))} → ${esc(String(change.to_digest || '').slice(0, 10))}</td>
      </tr>`).join('')}</tbody></table>` : ''}
    ${changed.length ? `<div class="button-row">
      <button class="button primary" data-svc-update-apply="${esc(setId)}">${esc(t('svc.updateApply'))}</button>
    </div>` : ''}`;
  const close = node.querySelector('[data-svc-close]');
  if (close) close.onclick = closeServiceDetail;
  const applyBtn = node.querySelector('[data-svc-update-apply]');
  if (applyBtn) {
    applyBtn.onclick = async () => {
      applyBtn.disabled = true;
      try {
        const done = await api('/api/service-catalog/update', {set: setId, apply: true});
        toast(t('svc.updateDone', {count: fmt(done.applied || 0)}));
        if (serviceCatalogState.detail?.value === value) closeServiceDetail();
        await reloadServiceCatalog();
      } catch (error) {
        toast(t('svc.updateFailed') + ': ' + error.message, true);
      } finally {
        applyBtn.disabled = false;
      }
    };
  }
}

function closeServiceDetail() {
  serviceCatalogState.detail = null;
  const node = $('svc-detail');
  node.hidden = true;
  node.replaceChildren();
}

async function loadServiceDetail(id, kind = 'set') {
  const node = $('svc-detail');
  if (!node) return;
  const selection = serviceCatalogState.detail = {id, kind};
  const single = kind === 'preset';
  const preset = single && serviceCatalogState.view.presets.find(item => item.id === id);
  if (single && !preset) return closeServiceDetail();
  node.hidden = false;
  node.textContent = t('svc.loading');
  try {
    const view = single ? {presets:[preset]} : await api('/api/service-catalog/set?set=' + encodeURIComponent(id));
    if (serviceCatalogState.detail !== selection) return;
    const item = view.set || {};
    const probes = (view.presets || []).map(preset => `
      <div class="svc-detail-preset">
        <strong>${esc(serviceText(preset, 'title'))}</strong>
        <span class="catalog-id">${esc(preset.id)} v${fmt(preset.version)}</span>
        ${serviceVerificationBadge(preset)}
        <div class="hint">${esc(t('svc.maintainer'))}: ${esc(preset.maintainer)}</div>
        <div class="hint">${esc(t('svc.definitionChecked'))}: ${esc(preset.definition_checked_on || '—')}
          · ${esc(t('svc.liveChecked'))}: ${esc(preset.live_checked_on || '—')}</div>
        <h4>${esc(t('svc.probes'))}</h4>
        ${(preset.probes || []).map(probe => `<div class="svc-probe">
          <code>${esc(probe.method)} ${esc(probe.url)}</code>
          <div class="hint">${esc(t('svc.passCondition'))}: ${esc(lang === 'ru' ? probe.pass_condition : probe.pass_condition_en || probe.pass_condition)}</div>
        </div>`).join('')}
        ${serviceText(preset, 'not_proved')?.length ? `<div class="hint"><b>${esc(t('svc.notProved'))}:</b> ${esc(serviceText(preset, 'not_proved').join('; '))}</div>` : ''}
        ${serviceText(preset, 'limitations')?.length ? `<div class="hint"><b>${esc(t('svc.limitations'))}:</b> ${esc(serviceText(preset, 'limitations').join('; '))}</div>` : ''}
        <div class="hint">${esc(serviceCost(preset.cost))} · ${esc(serviceText(preset.cost, 'rate_limit') || '')}</div>
      </div>`).join('');
    node.innerHTML = `
      <div class="dialog-heading">
        <h2>${esc(t('svc.detailTitle'))}: ${esc(item.title || id)}</h2>
        <button class="button light" aria-label="${esc(t('common.close'))}" data-svc-close>${typeof pwIcon === 'function' ? pwIcon('x', 16) : '×'}</button>
      </div>
      ${single ? (preset.in_sets?.length ? `<p class="hint">${esc(t('svc.setOf'))}: ${esc(preset.in_sets.join(', '))}</p>` : '') : `
      <p class="hint">${esc(item.description || '')}</p>
      <p class="hint">${esc(t('svc.ruleLabel', {rule: t(serviceRuleKey(item.combination)), min: fmt(item.min_passes || 0)}))}</p>
      <div class="catalog-detail-grid">
        <div><b>${esc(t('svc.required'))}</b><div>${esc((item.required || []).join(', ') || '—')}</div></div>
        <div><b>${esc(t('svc.optional'))}</b><div>${esc((item.optional || []).join(', ') || '—')}</div></div>
      </div>`}
      ${probes}`;
    const close = node.querySelector('[data-svc-close]');
    if (close) close.onclick = closeServiceDetail;
    applyI18n(node);
  } catch (error) {
    if (serviceCatalogState.detail === selection) {
      node.innerHTML = `<p class="catalog-err">${esc(error.message)}</p>
        <button type="button" class="button light" data-svc-close>${esc(t('common.close'))}</button>`;
      node.querySelector('[data-svc-close]').onclick = closeServiceDetail;
    }
  }
}
