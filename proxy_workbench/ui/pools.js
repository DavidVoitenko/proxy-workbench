'use strict';

let poolsState = {pools: [], selected: null, collections: [], profiles: []};

function poolStateBadge(state) {
  const map = {
    ready: 'pass', empty: 'subtle', error: 'fail', paused: 'subtle', degraded: 'warn'
  };
  const cls = map[state] || 'muted';
  return `<span class="badge ${cls}">${esc(state || '—')}</span>`;
}

// `served` is what a client is actually served from and is the only number
// that may be compared with `desired`.  Everything else -- members resting,
// members waiting for a measurement, members out of service -- is a different
// thing and is shown as itself; adding them up once produced `served=7` next
// to `desired=3`, which reads as a pool three times too big.  The unit says
// what one of them is: five addresses in one pool, five distinct exit
// addresses in another, and the number alone cannot tell them apart.
const POOL_PHASES = ['active', 'reserve', 'probation', 'cooldown', 'prefiltered', 'blocked'];

// The three helpers below build a key and fall back to the raw value when the
// module names something this dictionary has not heard of, so a new phase or
// a new counting unit shows its own name instead of the key.
function poolUnit(row) {
  const key = `pool.unit.${(row && row.count_unit) || 'endpoint'}`;
  const label = t(key);
  return label === key ? String((row && row.count_unit) || 'endpoint') : label;
}

function poolPhases(row) {
  const counts = (row && row.counts) || {};
  return POOL_PHASES
    .filter(phase => counts[phase])
    .map(phase => {
      const key = `pool.phase.${phase}`;
      const label = t(key);
      const text = label === key ? phase : label;
      return `<span class="badge subtle" title="${esc(text)}">${esc(text)} ${fmt(counts[phase])}</span>`;
    })
    .join(' ');
}

function renderPools(view) {
  document.dispatchEvent?.(new Event('pwb:pools-updated'));
  poolsState.pools = view.pools || [];
  poolsState.collections = typeof withCollectionNames === 'function' ? withCollectionNames(view.collections) : view.collections || [];
  poolsState.profiles = view.profiles || [];
  const list = $('pool-list');
  fillSelect($('pool-collection'), poolsState.collections,
    {empty: t('pool.collection'), label: item => `${item.name} (${t(item.kind === 'public' ? 'col.public' : 'col.private')})`});
  if (list) {
    list.innerHTML = poolsState.pools.length ? poolsState.pools.map(row => `
      <div class="catalog-row pool-row" data-pool-id="${esc(row.id)}">
        <div class="catalog-cell catalog-cell-source">
          <strong>${esc(row.id)}</strong>
          <div class="catalog-id">${esc(row.collection_id)} · ${esc(row.profile_id)} r${esc(row.profile_revision)}</div>
        </div>
        <div class="catalog-cell catalog-cell-state">
          <span class="badge ${row.served >= row.desired ? 'pass' : (row.ready_for_clients ? 'warn' : 'fail')}">${
            esc(fmt(row.served))} / ${esc(fmt(row.desired))} ${esc(poolUnit(row))}</span>
          ${poolStateBadge(row.state)}
          ${row.ready_for_clients ? `<span class="badge pass">${esc(t('pool.ready'))}</span>` : ''}
          <div>${poolPhases(row)}</div>
        </div>
        <div class="catalog-cell catalog-cell-choice">
          <div class="catalog-actions">
          <button class="button chip" data-pool-select="${esc(row.id)}">${esc(t('pool.select'))}</button>
          </div>
        </div>
      </div>`).join('') : `<p class="hint">${esc(t('pool.empty'))}</p>`;
  }
  const count = $('pool-count');
  if (count) count.textContent = fmt(poolsState.pools.length);
  const nav = $('nav-pool-count');
  if (nav) nav.textContent = fmt(poolsState.pools.length);
  list && list.querySelectorAll('[data-pool-select]').forEach(button => {
    button.onclick = () => selectPool(button.dataset.poolSelect);
  });
  const schedPools = $('sched-pool');
  if (schedPools) {
    fillSelect(schedPools, poolsState.pools.map(row => row.id), {empty: '—'});
  }
  const gwPools = $('gwb-pool');
  if (gwPools) fillSelect(gwPools, poolsState.pools.map(row => row.id), {empty: t('gwb.unbound')});
}

async function selectPool(poolId) {
  poolsState.selected = poolId;
  const box = $('pool-detail-box');
  if (box) box.open = true;
  try {
    const view = await api('/api/pools?id=' + encodeURIComponent(poolId));
    if (poolsState.selected !== poolId) return;     // Another pool was opened meanwhile, and the buttons belong to it.
    const status = view.status || {};
    const targets = $('pool-targets');
    if (targets) {
      targets.innerHTML = `
        <label><span>${esc(t('pool.desired'))}</span>
          <input type="number" id="pool-target-desired" min="0" max="1000" value="${esc(status.desired || 0)}"></label>
        <label><span>${esc(t('pool.reserve'))}</span>
          <input type="number" id="pool-target-reserve" min="0" max="1000" value="${esc(status.reserve || 0)}"></label>
        <label><span>${esc(t('pool.minimum') || 'Minimum')}</span>
          <input type="number" id="pool-target-minimum" min="0" max="1000" value="${esc(status.minimum || 0)}"></label>`;
    }
    const actions = $('pool-actions');
    if (actions) {
      actions.innerHTML = `
        <button class="button primary" data-pool-action="start">${esc(t('pool.start'))}</button>
        <button class="button light" data-pool-action="refill">${esc(t('pool.refill'))}</button>
        <button class="button light" data-pool-action="recheck">${esc(t('pool.recheck'))}</button>
        <button class="button light" data-pool-action="pause">${esc(t('pool.pause'))}</button>
        <button class="button light" data-pool-action="target">${esc(t('pool.saveTarget'))}</button>`;
      actions.querySelectorAll('[data-pool-action]').forEach(button => {
        button.onclick = () => runPoolAction(poolId, button.dataset.poolAction, button);
      });
    }
    const members = $('pool-members');
    if (members) {
      const rows = view.members || [];
      members.innerHTML = rows.length ? rows.map(member => `
        <div class="catalog-row">
          <div class="catalog-cell catalog-cell-source">
            <strong class="mono">${esc(member.endpoint_id)}</strong>
            <div class="catalog-id">${esc(member.state)} · ${esc(humanWhen(member.admitted_at))}</div>
          </div>
          <div class="catalog-cell catalog-cell-choice">
            <div class="catalog-actions">
              <button class="button chip" data-pool-member="${esc(member.endpoint_id)}">${esc(t('pool.removeMember'))}</button>
            </div>
          </div>
        </div>`).join('') : `<p class="hint">${esc(t('pool.noMembers'))}</p>`;
      members.querySelectorAll('[data-pool-member]').forEach(button => {
        button.onclick = () => runPoolAction(poolId, 'member-remove', button, button.dataset.poolMember);
      });
    }
    // The counts a user compares with the target are: in service, in reserve,
    // on probation, resting.  A shortfall is a number and a reason, and the
    // reason is the actionable part, so it gets its own line per code.
    const reasons = $('pool-reasons');
    if (reasons) {
      const list = status.deficit_reasons || [];
      reasons.innerHTML = list.length
        ? list.map(item => `<div class="pool-reason"><span class="badge warn">${esc(item.code)}</span>
            <span>${esc(fmt(item.count))}</span>
            <span class="text-muted">${esc(t('pool.reasonAction'))}</span></div>`).join('')
        : `<p class="hint">${esc(t('pool.noDeficit'))}</p>`;
    }
    const counts = $('pool-counts');
    if (counts) counts.innerHTML = poolPhases(status);
    const note = $('pool-note');
    if (note) {
      const summary = (status.deficit_reasons || []).map(item => `${item.code} (${item.count})`).join(', ');
      note.textContent = [status.deficit_reason, summary].filter(Boolean).join(' · ')
        || t('pool.onTarget', {served: fmt(status.served || 0), desired: fmt(status.desired || 0)});
    }
  } catch (error) {
    toast(error.message, true);
  }
}

async function runPoolAction(poolId, action, button, endpointId) {
  if (button) button.disabled = true;
  try {
    const body = {id: poolId, action};
    if (action === 'target') {
      body.desired = Number(($('pool-target-desired') || {}).value || 0);
      body.reserve = Number(($('pool-target-reserve') || {}).value || 0);
      body.minimum = Number(($('pool-target-minimum') || {}).value || 0);
    }
    if (action === 'member-remove') body.endpoint_id = endpointId;
    const result = await api('/api/pools/action', body);
    const status = result.status || {};
    if (action === 'recheck') {
      toast(t('pool.rechecked', {count: fmt(result.items || 0)}));
    } else if (action === 'start') {
      toast(t('pool.started'));
    } else if (action === 'pause') {
      toast(t('pool.paused'));
    } else if (action === 'target') {
      toast(t('pool.targetSaved'));
    } else {
      toast(t('pool.refilled', {served: fmt(status.served || 0), desired: fmt(status.desired || 0)}));
    }
    await loadPools();
    if (poolsState.selected) await selectPool(poolsState.selected);
  } catch (error) {
    toast(error.message, true);
  } finally {
    if (button) button.disabled = false;
  }
}

async function loadPools() {
  try {
    const view = await api('/api/pools');
    renderPools(view);
    if (poolsState.selected && poolsState.pools.some(row => row.id === poolsState.selected)) {
      await selectPool(poolsState.selected);
    }
  } catch (error) {
    console.error(error);
  }
}

const createPoolFromForm = async () => {
  const button = $('pool-create');
  button.disabled = true;
  try {
    const result = await api('/api/pools/create', {
      id: (($('pool-name') || {}).value || '').trim(),
      collection_id: (($('pool-collection') || {}).value || '') || undefined,
      desired: Number(($('pool-desired') || {}).value || 1),
      minimum: Number(($('pool-minimum') || {}).value || 0),
      reserve: Number(($('pool-reserve') || {}).value || 0)
    });
    const note = $('pool-note');
    if (note) note.textContent = result.pool.id;
    if ($('pool-name')) $('pool-name').value = '';
    await loadPools();
    await selectPool(result.pool.id);
  } catch (error) {
    toast(error.message, true);
  } finally {
    button.disabled = false;
  }
};

function renderSchedules(view) {
  document.dispatchEvent?.(new Event('pwb:pools-updated'));
  const list = $('sched-list');
  const rows = view.schedules || [];
  if (list) {
    list.innerHTML = rows.length ? rows.map(row => `
      <div class="catalog-row">
        <div class="catalog-cell catalog-cell-source">
          <strong>${esc(row.id)}</strong>
          <div class="catalog-id">${esc(t('sched.interval'))}: ${esc(fmt(row.interval_minutes))} ·
            ${esc(row.timezone)}${row.pool_id ? ' · ' + esc(row.pool_id) : ''}</div>
          <div class="catalog-id">${esc(t('sched.next'))}: ${
            row.next_at ? esc(new Date(row.next_at * 1000).toLocaleString() + ' · ' + humanWhen(row.next_at))
                        : esc(t('sched.noNext'))} (${esc(row.next_reason || '')})</div>
          <div class="catalog-id">${esc(t('sched.runs'))}: ${esc(fmt(row.runs))} ·
            ${esc(t('sched.skipped'))}: ${esc(fmt(row.skipped))} ·
            ${esc(t('sched.last'))}: ${esc(row.last_run_at ? humanWhen(row.last_run_at) : t('keys.never'))}</div>
          <div class="catalog-id">${esc(schedCounters(row))}</div>
        </div>
        <div class="catalog-cell catalog-cell-state">
          <span class="badge ${row.enabled ? 'pass' : 'subtle'}">${esc(row.enabled ? t('sched.enabled') : t('sched.disabled'))}</span>
          ${row.paused ? `<span class="badge warn">${esc(t('sched.paused'))}</span>` : ''}
        </div>
        <div class="catalog-cell catalog-cell-choice">
          <div class="catalog-actions">
            <button class="button chip" data-sched-action="${row.enabled ? 'disable' : 'enable'}" data-sched-id="${esc(row.id)}">${esc(row.enabled ? t('sched.disable') : t('sched.enable'))}</button>
            <button class="button chip" data-sched-action="${row.paused ? 'resume' : 'pause'}" data-sched-id="${esc(row.id)}">${esc(row.paused ? t('sched.resume') : t('sched.pause'))}</button>
            <button class="button chip" data-sched-action="run-now" data-sched-id="${esc(row.id)}"${row.paused || !row.enabled ? ' disabled title="' + esc(t('sched.runBlocked')) + '"' : ''}>${esc(t('sched.runNow'))}</button>
            <button class="button danger chip" data-sched-action="remove" data-sched-id="${esc(row.id)}">${esc(t('sched.remove'))}</button>
          </div>
        </div>
      </div>`).join('') : `<p class="hint">${esc(t('sched.empty'))}</p>`;
    list.querySelectorAll('[data-sched-action]').forEach(button => {
      button.onclick = () => runScheduleAction(button.dataset.schedId, button.dataset.schedAction, button);
    });
  }
  const count = $('sched-count');
  if (count) count.textContent = fmt(rows.length);
  // A pause and a daily budget that vanish on the next launch are worse than
  // an absent limit: the user reads the counter and trusts it.  The store says
  // which of the two it can hold, and the page says so in words.
  const persistence = $('sched-persistence');
  if (persistence) {
    const kept = view.persistence || {};
    const lost = kept.lost_on_restart || [];
    persistence.textContent = lost.length
      ? t('sched.lostOnRestart', {names: lost.join(', ')})
      : t('sched.keepsRuntime');
  }
}

function schedCounters(row) {
  const counters = row.counters || {};
  const parts = Object.keys(counters)
    .filter(key => typeof counters[key] === 'number' && counters[key])
    .map(key => `${key} ${fmt(counters[key])}`);
  parts.push(`${t('sched.overdue')} ${fmt(row.overdue || 0)}`);
  const latest = row.recent?.[0]?.counters_json;
  if (typeof latest === 'string') {
    // Older, damaged and non-check run records need no history label.
    let saved;
    try { saved = JSON.parse(latest); } catch {}
    if (Number.isSafeInteger(saved?.quarantine_skipped) && saved.quarantine_skipped > 0) {
      parts.push(t('workspace.pause.skipped') + ' ' + fmt(saved.quarantine_skipped));
      const until = saved.quarantine_until;
      if (Number.isFinite(until) && until > Date.now() / 1000 && until < 8640000000000) {
        parts.push(t('workspace.pause.earliest') + ' ' + new Date(until * 1000).toLocaleString(lang));
      }
    }
  }
  if (row.pause_reason) parts.push(`${t('sched.pauseReason')}: ${row.pause_reason}`);
  return parts.join(' · ');
}

async function runScheduleAction(scheduleId, action, button) {
  if (action === 'remove' && !confirm(t('sched.remove') + ' ' + scheduleId + '?')) return;
  if (button) button.disabled = true;
  try {
    const result = await api('/api/schedules/action', {id: scheduleId, action});
    if (action === 'remove') toast(t('sched.removed'));
    else if (action === 'run-now') toast(t('sched.runQueued', {id: result.run_id || scheduleId}));
    else if (action === 'pause') toast(t('sched.pausedNow'));
    else if (action === 'resume') toast(t('sched.resumedNow'));
    await loadSchedules();
  } catch (error) {
    toast(error.message, true);
  } finally {
    if (button) button.disabled = false;
  }
}

async function loadSchedules() {
  try {
    renderSchedules(await api('/api/schedules'));
  } catch (error) {
    console.error(error);
  }
}

const createScheduleFromForm = async () => {
  const button = $('sched-create');
  button.disabled = true;
  try {
    const result = await api('/api/schedules/action', {
      action: 'add',
      id: (($('sched-name') || {}).value || '').trim(),
      interval_minutes: Number(($('sched-interval') || {}).value || 60),
      timezone: (($('sched-timezone') || {}).value || 'UTC').trim(),
      pool_id: (($('sched-pool') || {}).value || '') || null
    });
    const note = $('sched-note');
    if (note) note.textContent = result.id;
    if ($('sched-name')) $('sched-name').value = '';
    await loadSchedules();
  } catch (error) {
    toast(error.message, true);
  } finally {
    button.disabled = false;
  }
};
