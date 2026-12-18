(() => {
  'use strict';
  const anchor = document.getElementById('vpn-preview');
  if (!anchor || document.getElementById('grants-panel')) return;
  const text = (key, values) => uiLabel('grantDesk.' + key, values);
  const post = data => api('/api/grants-panel', data, {timeoutMs:30000});
  const readStatus = window.pwbReadDeviceStatus;
  function node(tag, name, ...children) {
    const el = document.createElement(tag);
    if (name) el.className = name;
    el.append(...children);
    return el;
  }
  function button(key, action) {
    const el = node('button', 'button light', text(key));
    el.type = 'button';
    el.addEventListener('click', action);
    return el;
  }
  const hint = value => node('p', 'hint', value);
  const date = stamp => new Date(stamp * 1000).toISOString().slice(0, 19).replace('T', ' ') + ' UTC';
  const short = id => id.slice(-8);
  const title = node('summary'), message = hint(''), form = node('div'), review = node('div');
  const result = node('div');
  message.setAttribute('role', 'status');
  result.setAttribute('aria-live', 'polite');
  const panel = node('details', 'advanced-accordion', title, message, result, form, review);
  const root = node('section', 'card', panel);
  root.id = 'grants-panel';
  anchor.after(root);
  let epoch = 0, pending = false, timer, plan = null;
  const current = generation => epoch === generation && panel.open && root.isConnected;

  function invalidate() {
    clearTimeout(timer);
    plan = null;
    review.replaceChildren();
  }
  function clear() {
    ++epoch;
    pending = form.inert = review.inert = false;
    title.textContent = text('title');
    message.textContent = '';
    form.replaceChildren();
    result.replaceChildren();
    invalidate();
  }
  function close() {
    panel.open = false;
    clear();
  }
  function busy(value) {
    pending = form.inert = review.inert = value;
    message.textContent = value ? text('working') : '';
  }
  function errorKey(error) {
    if (error?.code === 'busy') return 'busy';
    if (error?.code === 'invalid_lifetime') return 'invalidTime';
    if (error?.code === 'clock_rollback') return 'clock';
    if (['plan_changed', 'preview_expired', 'not_active'].includes(error?.code)) return 'stale';
    return 'unavailable';
  }
  async function load(keepResult = false) {
    if (pending || !panel.open) return;
    const generation = ++epoch;
    invalidate();
    if (!keepResult) result.replaceChildren();
    form.replaceChildren();
    busy(true);
    try {
      const state = await readStatus('status', () => current(generation));
      if (!current(generation)) return;
      draw(state);
      busy(false);
    } catch (error) {
      if (!current(generation)) return;
      busy(false);
      message.textContent = text(errorKey(error));
      form.replaceChildren(button('refresh', () => load()));
    }
  }

  function effects(rows, status) {
    const heading = node('tr', '', ...['device', 'current', 'after'].map(key => node('th', '', text(key))));
    const body = node('tbody');
    for (const row of rows) {
      const after = row.after === null ? text(status ? 'revoked' : 'revoke') : date(row.after);
      body.append(node('tr', '', node('th', '', short(row.id)), node('td', '', date(row.before)),
        node('td', '', status && row.after !== null ? text('shortened') + ' · ' + after : after)));
    }
    return node('div', 'table-wrap', node('table', 'imp-table', node('thead', '', heading), body));
  }

  async function apply(accepted) {
    if (pending || plan !== accepted || !panel.open) return;
    const selected = accepted.rows;
    const count = selected.length;
    const warning = accepted.operation === 'shorten' ? 'confirmShorten' : 'confirmRevoke';
    if (!window.confirm(text(warning, {count}))) return;
    if (plan !== accepted || performance.now() >= accepted.deadline) {
      invalidate();
      message.textContent = text('stale');
      return;
    }
    const generation = epoch;
    busy(true);
    invalidate();
    try {
      const response = await post({action:'apply', ticket:accepted.ticket, confirm:true});
      if (!response.applied || response.results.length !== count ||
          !response.results.every((row, i) => row.id === selected[i].id &&
            row.before === selected[i].expires_at && row.after === accepted.until)) throw new Error();
      // Discard any subscription link still displayed in the original VPN card.
      document.dispatchEvent(new CustomEvent('pwb:personal-change', {detail:root}));
      if (!current(generation)) return;
      result.replaceChildren(node('h3', '', text('done', {count})), effects(response.results, true));
    } catch (error) {
      if (!current(generation)) return;
      const key = errorKey(error);
      const problem = text(key === 'unavailable' ? 'uncertain' : key);
      result.replaceChildren(hint(problem), node('p', 'hint',
        text('device') + ' · ' + selected.map(row => short(row.id)).join(', ')));
    } finally {
      if (current(generation)) {
        busy(false);
        await load(true);
      }
    }
  }

  async function preview(request) {
    if (pending || !panel.open) return;
    const generation = epoch;
    const began = performance.now();
    invalidate();
    result.replaceChildren();
    busy(true);
    try {
      const value = await post(request);
      if (!current(generation)) return;
      const ids = [...request.ids].sort();
      if (value.operation !== request.operation || value.reason !== request.reason ||
          value.until !== (request.until ?? null) || value.rows.length !== ids.length ||
          !value.rows.every((row, i) => row.id === ids[i]) ||
          !/^[0-9a-f]{64}$/.test(value.ticket) || !Number.isInteger(value.valid_seconds) ||
          value.valid_seconds < 1 || value.valid_seconds > 120) throw new Error();
      const remaining = began + value.valid_seconds * 1000 - performance.now();
      if (remaining <= 0) throw Object.assign(new Error(), {code:'preview_expired'});
      const next = Object.assign(value, {deadline:began + value.valid_seconds * 1000});
      const changes = value.rows.map(row => ({id:row.id, before:row.expires_at, after:value.until}));
      const commit = button(value.until === null ? 'applyRevoke' : 'applyShorten', () => apply(next));
      commit.className = 'button ' + (value.until === null ? 'danger' : 'primary');
      review.replaceChildren(node('h3', '', text('review', {count:ids.length})),
        hint(text('reason') + ' · ' + text(value.reason)), effects(changes, false),
        hint(text(value.until === null ? 'revokeEffect' : 'shortenEffect')),
        hint(text('expires', {time:date(value.expires_at)})),
        node('div', 'button-row', commit, button('cancel', invalidate)));
      plan = next;
      timer = setTimeout(() => {
        if (plan !== next) return;
        invalidate();
        message.textContent = text('stale');
      }, remaining);
      busy(false);
      commit.focus();
    } catch (error) {
      if (!current(generation)) return;
      busy(false);
      invalidate();
      message.textContent = text(errorKey(error));
    }
  }

  function draw(state) {
    const refresh = button('refresh', () => load());
    if (!state.rows.length) {
      form.replaceChildren(hint(text('empty')), refresh);
      return;
    }
    const choices = new Map(), list = node('div'), count = hint('');
    const operation = node('select'), reason = node('select');
    operation.append(new Option(text('shorten'), 'shorten'), new Option(text('revoke'), 'revoke-batch'));
    for (const key of ['owner', 'retired', 'lost', 'expiry']) reason.append(new Option(text(key), key));
    const deadline = node('input');
    Object.assign(deadline, {type:'datetime-local', required:true, step:'1', autocomplete:'off'});
    deadline.value = new Date((state.now + 300) * 1000).toISOString().slice(0, 19);
    const when = node('label', '', node('span', '', text('until')), deadline);
    const ids = () => [...choices].filter(([, box]) => box.checked).map(([id]) => id);
    const prepare = button('preview', () => {
      const selected = ids();
      if (!selected.length) return;
      const request = {action:'preview', ids:selected, operation:operation.value, reason:reason.value};
      if (operation.value === 'shorten') {
        if (!deadline.reportValidity()) return;
        request.until = Date.parse(deadline.value + 'Z') / 1000;
        if (!Number.isSafeInteger(request.until) || request.until < state.now + 60 ||
            state.rows.some(row => choices.get(row.id).checked && row.expires_at <= request.until)) {
          message.textContent = text('invalidTime');
          return;
        }
      }
      preview(request);
    });
    const changed = () => {
      invalidate();
      result.replaceChildren();
      message.textContent = '';
      when.hidden = deadline.disabled = operation.value !== 'shorten';
      count.textContent = text('selected', {count:ids().length, total:state.rows.length});
      prepare.disabled = !ids().length;
    };
    for (const row of state.rows) {
      const box = node('input');
      box.type = 'checkbox';
      box.autocomplete = 'off';
      box.addEventListener('change', changed);
      choices.set(row.id, box);
      const parts = [short(row.id), row.kind, date(row.expires_at), text('uses', {count:row.uses})];
      if (row.restricted) parts.push(text('restricted'));
      if (row.invitation) parts.push(text(row.invitation === 'claimed' ? 'claimed' : 'pending'));
      list.append(node('label', 'check-label', box, node('span', '', parts.join(' · '))));
    }
    for (const control of [operation, reason, deadline]) control.addEventListener('input', changed);
    function choose(predicate) {
      for (const row of state.rows) choices.get(row.id).checked = predicate(row);
      changed();
    }
    const toolbar = node('div', 'button-row', refresh, button('all', () => choose(() => true)),
      button('soon', () => choose(row => row.expires_at <= state.now + 86400)),
      button('none', () => choose(() => false)));
    const limits = hint(text('limits'));
    operation.addEventListener('change', () => { limits.hidden = operation.value !== 'shorten'; });
    form.replaceChildren(hint(text('scope')), toolbar, list, count,
      node('div', 'field-grid two', node('label', '', node('span', '', text('operation')), operation),
        node('label', '', node('span', '', text('reason')), reason), when),
      limits, prepare);
    when.hidden = deadline.disabled = false;
    count.textContent = text('selected', {count:0, total:state.rows.length});
    prepare.disabled = true;
  }

  let revokeId = null;
  function showPanel() {
    const id = revokeId;
    revokeId = null;
    clear();
    if (!panel.open) return;
    if (id) {
      form.append(button('refresh', () => load()));
      preview({action:'preview', ids:[id], operation:'revoke-batch', reason:'owner'});
    } else load();
  }
  panel.addEventListener('toggle', showPanel);
  for (const name of ['pwb:language', 'pwb:tab', 'pwb:vault-change', 'pwb:provider-change', 'pwb:personal-change']) {
    document.addEventListener(name, event => {
      if (event.detail !== root) close();
    });
  }
  document.addEventListener('visibilitychange', () => { if (document.hidden) close(); });
  window.addEventListener('pagehide', close);
  clear();

  // Keep the owner editor separate from the phone and from batch revocation.
  const updates = (key, values) => uiLabel('deviceRefresh.' + key, values);
  const refreshTitle = node('summary'), devices = node('div'), updateMessage = hint('');
  const subscriptions = node('details', 'advanced-accordion', refreshTitle, devices, updateMessage);
  subscriptions.id = 'device-refresh';
  updateMessage.setAttribute('role', 'status');
  root.append(subscriptions);
  let generation = 0, updating = false, pinTimer;
  function clearUpdates() {
    clearTimeout(pinTimer);
    generation++;
    devices.inert = updating = false;
    devices.replaceChildren();
    refreshTitle.textContent = updates('title');
    updateMessage.textContent = '';
  }
  function clientEditor(row) {
    const core = row.client;
    const label = updates('core', {program:core.program});
    const editor = node('details', '', node('summary', '', label + ' · ' + updates('core_' + core.status)));
    const enable = Object.assign(node('input'), {type:'checkbox', checked:core.status !== 'off'});
    enable.disabled = row.pinned;
    const field = value => Object.assign(node('input'), {type:'text', autocomplete:'off', maxLength:11,
      value:value || '', placeholder:'X.Y.Z', pattern:'(?:0|[1-9][0-9]{0,2})(?:\\.(?:0|[1-9][0-9]{0,2})){2}'});
    const minimum = field(core.minimum), version = field(core.version);
    minimum.required = true;
    const fields = node('div', 'field-grid two',
      node('label', '', node('span', '', updates('coreMinimum')), minimum),
      node('label', '', node('span', '', updates('coreVersion')), version));
    const save = node('button', 'button primary', updates('coreSave'));
    save.type = 'button';
    function toggle() {
      minimum.disabled = version.disabled = !enable.checked;
      save.disabled = !enable.checked && core.status === 'off';
    }
    toggle();
    enable.addEventListener('change', toggle);
    save.addEventListener('click', () => {
      if (!save.isConnected || updating || !minimum.reportValidity() || !version.reportValidity()) return;
      const client = enable.checked ?
        {program:core.program, minimum:minimum.value, version:version.value || null} : 'off';
      const review = enable.checked ? [updates('coreMinimum') + ' ' + minimum.value,
        updates('coreVersion') + ' ' + (version.value || '—'), updates('coreHint')] : [updates('coreRemove')];
      if (window.confirm([short(row.id) + ' · ' + label, ...review].join('\n\n'))) {
        loadUpdates({action:'client-save', id:row.id, revision:row.revision, confirm:true, client}, row);
      }
    });
    const limits = core.maximum_verified_version ?
      core.profile_minimum_version + ' – ' + core.maximum_verified_version : '≥ ' + core.profile_minimum_version;
    editor.append(node('label', 'check-label', enable, updates('coreEnable')),
      hint(core.program + ' ' + limits), fields, hint(updates('coreHint')), save);
    return editor;
  }
  const programName = kind => kind === 'sing-box' ? 'sing-box' : 'Mihomo';
  const pinLabel = (key, kind) => updates(key, {program:programName(kind)});
  function showPinReview(reply, change, row) {
    const plan = reply.plan;
    if (plan.id !== change.id || plan.revision !== change.revision || plan.kind !== row.kind ||
        !['clash', 'sing-box'].includes(plan.kind) || plan.program !== row.client.program ||
        (plan.kind === 'sing-box' && (plan.version !== row.sing_release.version ||
          plan.sha256 !== row.sing_release.sha256)) || plan.credentials !== row.credentials ||
        !/^[a-f0-9]{64}$/.test(plan.sha256) || !/^[a-f0-9]{64}$/.test(reply.ticket) ||
        !plan.members.length || plan.minimum !== plan.previous_minimum) throw new Error();
    const apply = node('button', 'button primary', updates('pinApply'));
    apply.type = 'button';
    apply.addEventListener('click', () => {
      if (apply.isConnected && !updating) loadUpdates({action:'pin-apply', id:plan.id,
        revision:plan.revision, ticket:reply.ticket, confirm:true}, plan);
    });
    const cancel = button('cancel', () => loadUpdates());
    const info = node('fieldset', '', node('legend', '', pinLabel('pinPreview', plan.kind) + ' · ' + short(plan.id)),
      hint(plan.id + ' · ' + date(plan.expires_at)),
      hint(updates('coreVersion') + ' · ' + (reply.declared || '—') + ' → ' + plan.version),
      node('strong', '', programName(plan.kind) + ' ' + plan.version + ' · ' + updates('coreMinimum') + ' ' + plan.minimum),
      hint('SHA-256 · ' + plan.sha256), hint(updates('limit') + ' · ' + plan.members.join(', ')),
      hint(pinLabel('pinScope', plan.kind)),
      node('strong', '', plan.credentials ? pinLabel('pinSecrets', plan.kind) : updates('pinPublic')),
      hint(updates('pinFixed')), node('div', 'button-row', cancel, apply));
    devices.replaceChildren(info);
    info.scrollIntoView({block:'nearest'});
    updateMessage.textContent = '';
    pinTimer = setTimeout(() => {
      if (!info.isConnected) return;
      devices.replaceChildren(button('refresh', () => loadUpdates()));
      updateMessage.textContent = text('stale');
    }, reply.valid_seconds * 1000);
  }
  function showAttempt(group, row) {
    const attempt = row.attempt;
    if (!attempt) {
      group.append(hint(updates('none')));
      return;
    }
    const parts = [updates('request', {number:attempt.number})];
    if (attempt.at) parts.push(date(attempt.at));
    if (attempt.http) parts.push('HTTP ' + attempt.http);
    group.append(hint(parts.join(' · ')), node('strong', '', updates(attempt.reason)));
    if (attempt.minimum) group.append(hint(updates('declared', {
      version:attempt.version || '—', minimum:attempt.minimum
    })));
    if (attempt.rollback_from) group.append(hint(updates('rollback', {version:attempt.rollback_from})));
    if (row.revision !== undefined && attempt.revision !== row.revision) group.append(hint(updates('previous')));
  }
  function reviewRevoke(row) {
    const start = node('button', 'button light', updates('reviewRevoke'));
    start.type = 'button';
    start.addEventListener('click', () => {
      if (!start.isConnected || pending || updating) return;
      revokeId = row.id;
      if (panel.open) showPanel();
      else panel.open = true;
      panel.scrollIntoView({block:'nearest'});
    });
    return start;
  }
  function historyRow(row) {
    const state = row.state === 'revoked' ? text('revoked') : row.state === 'active' ? '' : updates(row.state);
    const label = [short(row.id), row.kind, state].filter(Boolean).join(' · ');
    const group = node('fieldset', '', node('legend', '', label));
    showAttempt(group, row);
    if (row.state === 'active') group.append(hint(updates('no_core')), reviewRevoke(row));
    return group;
  }
  function deviceForm(row) {
    const identity = [short(row.id), row.kind, date(row.expires_at)];
    if (row.restricted) identity.push(text('restricted'));
    if (row.credentials) identity.push(updates('credentials'));
    const group = node('fieldset', '', node('legend', '', identity.join(' · ')));
    showAttempt(group, row);
    if (row.checked_at) group.append(hint(updates('lastCheck') + ' · ' +
      date(row.checked_at) + ' · ' + row.last_members.join(', ')));
    group.append(hint(updates('lastFile') + ' · ' + (row.sent_at ? date(row.sent_at) : '—')));
    if (row.client) group.append(clientEditor(row));
    else group.append(hint(updates('no_core')));
    if (row.pinned) group.append(node('strong', '', pinLabel('pinBound', row.kind)), hint(updates('pinFixed')));
    if (row.can_pin) {
      if (row.sing_release) {
        const {target, version, sha256} = row.sing_release;
        group.append(hint(updates('singInstall', {version, target})), hint('SHA-256 · ' + sha256));
      }
      const verify = node('button', 'button light', pinLabel('pinPreview', row.kind));
      verify.type = 'button';
      verify.addEventListener('click', () => {
        if (verify.isConnected) loadUpdates({action:'pin-preview', id:row.id, revision:row.revision}, row);
      });
      group.append(verify);
    }
    if (row.pending) group.append(hint(updates('pending')));
    const editor = node('details', '', node('summary', '', updates('edit', {count:row.limit, hours:row.hours})));
    const inputs = row.members.map((label, index) => {
      const box = Object.assign(node('input'), {type:'checkbox', autocomplete:'off',
        checked:row.positions.includes(index + 1), disabled:row.country_routed});
      editor.append(node('label', 'check-label', box, label));
      return box;
    });
    const selected = () => inputs.flatMap((box, i) => box.checked ? [i + 1] : []);
    const number = (value, max) => Object.assign(node('input'), {type:'number', value:String(value),
      min:'1', max:String(max), step:'1', required:true, autocomplete:'off'});
    const limit = number(row.limit, row.positions.length), interval = number(row.hours, 24);
    limit.disabled = row.country_routed;
    const save = node('button', 'button primary', updates('save'));
    save.type = 'button';
    for (const box of inputs) box.addEventListener('change', () => {
      const total = selected().length;
      if (limit.value === limit.max || limit.valueAsNumber > total) limit.value = String(total || 1);
      limit.max = String(total || 1);
      save.disabled = total === 0;
    });
    save.addEventListener('click', () => {
      if (!save.isConnected || updating || !limit.reportValidity() || !interval.reportValidity()) return;
      const positions = selected();
      const chosen = positions.map(n => row.members[n - 1]).join(', ');
      const summary = updates('confirm', {id:short(row.id), count:limit.value, hours:interval.value});
      const scope = row.pinned ? updates('pinFixed') : updates('scope');
      if (positions.length && window.confirm([summary, chosen, scope].join('\n\n'))) {
        loadUpdates({action:'refresh-save', id:row.id, revision:row.revision, confirm:true,
          positions, limit:limit.valueAsNumber, hours:interval.valueAsNumber}, row);
      }
    });
    editor.append(node('div', 'field-grid two',
      node('label', '', node('span', '', updates('limit')), limit),
      node('label', '', node('span', '', updates('interval')), interval)),
      hint(updates(row.country_routed ? 'country' : 'rank')), hint(updates('scope')), save);
    group.append(editor, reviewRevoke(row));
    return group;
  }
  function matchesChange(row, change) {
    if (row.id !== change.id) return false;
    if (change.action === 'pin-apply') return row.pinned === true;
    if (change.action === 'client-save') {
      const saved = row.client;
      return change.client === 'off' ? saved.status === 'off' : saved.status !== 'off' &&
        saved.minimum === change.client.minimum && saved.version === change.client.version &&
        saved.program === change.client.program;
    }
    return row.hours === change.hours && row.limit === change.limit &&
      row.positions.length === change.positions.length &&
      row.positions.every((n, i) => n === change.positions[i]);
  }
  async function loadUpdates(change, before) {
    if (updating || !subscriptions.open || document.hidden) return;
    clearTimeout(pinTimer);
    const pinning = change?.action === 'pin-apply';
    const view = ++generation;
    const currentView = () => view === generation && subscriptions.open && root.isConnected && !document.hidden;
    const refresh = button('refresh', () => loadUpdates());
    devices.inert = updating = true;
    updateMessage.textContent = text('working');
    let revision;
    try {
      if (change) {
        const reply = await post(change);
        if (!currentView()) return;
        if (reply.ok !== true) throw new Error();
        if (change.action === 'pin-preview') return showPinReview(reply, change, before);
        if (pinning) {
          revision = reply.revision;
          if (reply.checked !== true || reply.id !== change.id || revision !== change.revision + 1 ||
              reply.client.program !== before.program || reply.client.version !== before.version ||
              reply.client.minimum !== before.minimum || reply.client.status !== 'compatible')
            throw new Error();
        } else {
          // A no-op keeps its revision. Confirm both the echo and the fresh
          // snapshot before reporting success, even after a busy read.
          revision = reply.row.revision;
          const expected = matchesChange(before, change) ? change.revision : change.revision + 1;
          if (revision !== expected || !matchesChange(reply.row, change)) throw new Error();
        }
      }
      const state = await readStatus('refresh-status', currentView);
      if (!currentView()) return;
      const current = change && state.rows.find(r => r.id === change.id);
      if (current && (current.revision !== revision || !matchesChange(current, change)))
        throw Object.assign(new Error(), {code:'plan_changed'});
      devices.replaceChildren(hint(updates('hint')), refresh, hint(updates('asOf') + ' · ' + date(state.now)));
      if (state.rate_limited) devices.append(hint(updates('limited')));
      if (!state.rows.length && !state.history.length) devices.append(hint(updates('empty')));
      if (state.rows.length) devices.append(hint(updates('retry')));
      for (const row of state.rows) devices.append(deviceForm(row));
      for (const row of state.history) devices.append(historyRow(row));
      updateMessage.textContent = !change ? '' : !current ? updates('ended') : pinning ? pinLabel('pinBound', current.kind) :
        change.action === 'client-save' ? updates('core_' + current.client.status) : updates('saved');
    } catch (error) {
      if (!currentView()) return;
      if (change?.action === 'client-save' && revision === undefined && error.code === 'invalid_client_minimum') {
        updateMessage.textContent = updates('coreInvalid');
        return;
      }
      devices.replaceChildren(refresh);
      updateMessage.textContent = revision !== undefined && errorKey(error) !== 'stale' ? text('uncertain') :
        (pinning || change?.action === 'pin-preview') && error.code && errorKey(error) === 'unavailable' ?
          pinLabel(['incompatible_target', 'invalid_config', 'version_mismatch'].includes(error.code) ?
            'pinIncompatible' : 'pinFailed', before.kind) :
        error.code === 'incomparable_checks' ? updates('incomparable') :
        error.code === 'selection_changed' ? updates('changed') :
          text(change && errorKey(error) === 'unavailable' ? 'uncertain' : errorKey(error));
    } finally {
      if (view === generation) devices.inert = updating = false;
    }
  }
  subscriptions.addEventListener('toggle', () => {
    clearUpdates();
    if (subscriptions.open) loadUpdates();
  });
  for (const name of ['pwb:language', 'pwb:tab', 'pwb:vault-change', 'pwb:provider-change', 'pwb:personal-change']) {
    document.addEventListener(name, () => {
      subscriptions.open = false;
      clearUpdates();
    });
  }
  document.addEventListener('visibilitychange', () => {
    if (document.hidden) clearUpdates();
    else if (subscriptions.open) loadUpdates();
  });
  window.addEventListener('pagehide', clearUpdates);
  clearUpdates();

  // Schedules belong to persisted device grants. Keep them separate from
  // the live subscription list and never retain the owner's preview in storage.
  const hours = (key, values) => uiLabel('grantHours.' + key, values);
  const days = ['mon', 'tue', 'wed', 'thu', 'fri', 'sat', 'sun'];
  const heading = node('summary'), notices = node('div', 'hint'), balances = node('div');
  const editor = node('div'), hoursReview = node('div'), feedback = hint('');
  const box = node('details', 'advanced-accordion', heading, balances, editor, hoursReview, feedback);
  box.id = 'grant-hours';
  notices.setAttribute('role', 'alert');
  notices.hidden = true;
  feedback.setAttribute('role', 'status');
  root.append(notices, box);

  let rows = [], alerts = new Set(), editing = '', version = -1, changes = null;
  let serial = 0, loading = false, writing = false, refreshTimer, expiryTimer;
  function action(key, handler) {
    const control = node('button', 'button light', hours(key));
    control.type = 'button';
    control.addEventListener('click', handler);
    return control;
  }
  function discard() {
    changes = null;
    clearTimeout(expiryTimer);
    hoursReview.replaceChildren();
  }
  function timing(rule) {
    if (!rule) return hours('unrestricted');
    const names = rule.days.map(day => hours(day)).join(', ');
    return [names, rule.window, rule.timezone, hours('minutes', {n:rule.minutes})].join(' · ');
  }
  function timeRemaining(row) {
    const reading = row.time_budget;
    if (['session_open', 'no_open_session'].includes(reading.state)) {
      return hours('timeLeft', {n:reading.remaining_seconds.toLocaleString(lang)});
    }
    return hours(reading.state);
  }
  function trafficRemaining(row) {
    const reading = row.traffic;
    if (reading.state !== 'measured') return hours(reading.state);
    return hours(reading.live ? 'liveBytes' : 'bytesLeft', {n:reading.remaining_bytes.toLocaleString(lang)});
  }
  function announce() {
    const active = new Set(), messages = [], fresh = [];
    for (const row of rows) {
      for (const kind of row.alerts) {
        const key = row.id + '-' + kind + (kind === 'time' ? '-' + row.revision : '');
        const line = hours(kind === 'time' ? 'timeAlert' : 'trafficAlert', {id:short(row.id)});
        messages.push(line);
        active.add(key);
        if (!alerts.has(key)) fresh.push(line);
      }
    }
    alerts = active;
    const value = messages.join(' · ');
    if (notices.textContent !== value) notices.textContent = value;
    notices.hidden = messages.length === 0;
    if (fresh.length && typeof toast === 'function') toast(fresh.join(' · '), true);
  }
  function listHours() {
    if (!rows.length) {
      balances.replaceChildren(hint(hours('empty')), action('refresh', refreshHours));
      return;
    }
    const body = node('tbody');
    for (const row of rows) {
      const choose = action('edit', () => edit(row));
      choose.setAttribute('aria-label', hours('edit') + ' · ' + short(row.id));
      choose.disabled = writing;
      const status = row.alerts.map(kind => hours(kind === 'time' ? 'time_exhausted' : 'exhausted'));
      body.append(node('tr', '', node('th', '', short(row.id)), node('td', '', timing(row.hours)),
        node('td', '', timeRemaining(row)), node('td', '', trafficRemaining(row)),
        node('td', '', node('strong', '', status.join(' · ')), choose)));
    }
    const head = node('tr', '', ...['device', 'schedule', 'time', 'traffic', 'actions']
      .map(key => node('th', '', hours(key))));
    balances.replaceChildren(hint(hours('scope')), action('refresh', refreshHours),
      node('div', 'table-wrap', node('table', 'imp-table', node('thead', '', head), body)),
      hint(hours('basis')));
  }
  function field(key, control) {
    return node('label', '', node('span', '', hours(key)), control);
  }
  function input(type, value) {
    return Object.assign(node('input'), {type, value, autocomplete:'off', required:true});
  }
  function edit(row) {
    if (writing) return;
    discard();
    editing = row.id;
    version = row.revision;
    feedback.textContent = '';
    const rule = row.hours;
    const zone = input('text', rule?.timezone || Intl.DateTimeFormat().resolvedOptions().timeZone || 'UTC');
    zone.maxLength = 96;
    const zones = node('datalist');
    zones.id = 'grant-hours-zones';
    zone.setAttribute('list', zones.id);
    let systemZones = [];
    try { systemZones = Intl.supportedValuesOf('timeZone'); } catch {}
    for (const name of new Set(['UTC', zone.value, ...systemZones])) zones.append(new Option(name, name));
    const week = node('fieldset', '', node('legend', '', hours('week')));
    const checks = days.map(day => {
      const check = node('input');
      Object.assign(check, {type:'checkbox', autocomplete:'off', checked:!rule || rule.days.includes(day)});
      week.append(node('label', 'check-label', check, hours(day)));
      return check;
    });
    const [opening, closing] = (rule?.window || '08:00-20:00').split('-');
    const start = input('time', opening);
    const end = input('time', closing === '24:00' ? '00:00' : closing);
    const midnight = node('input');
    Object.assign(midnight, {type:'checkbox', checked:closing === '24:00', autocomplete:'off'});
    end.disabled = midnight.checked;
    const minutes = input('number', String(rule?.minutes ?? 60));
    Object.assign(minutes, {min:'1', max:'1440', step:'1'});
    const inputs = node('div', 'field-grid two', field('zone', zone), zones, field('limit', minutes),
      field('start', start), field('end', end), node('label', 'check-label', midnight, hours('midnight')));
    const draft = node('div', '', week, inputs);
    draft.addEventListener('input', () => {
      end.disabled = midnight.checked;
      discard();
      feedback.textContent = '';
    });
    const prepare = action('preview', () => {
      if (![zone, start, end, minutes].every(control => control.reportValidity())) return;
      const selected = days.filter((day, i) => checks[i].checked);
      if (!selected.length) {
        feedback.textContent = hours('invalid');
        return;
      }
      const range = start.value + '-' + (midnight.checked ? '24:00' : end.value);
      reviewHours({hours:{timezone:zone.value.trim(), days:selected, window:range, minutes:minutes.valueAsNumber}});
    });
    const remove = action('clear', () => reviewHours({clear:true}));
    remove.disabled = !rule;
    editor.replaceChildren(node('h3', '', hours('editing', {id:short(row.id)})), draft,
      hint(hours('overnight')), node('div', 'button-row', prepare, remove));
  }
  function waitForHours(value) {
    writing = balances.inert = editor.inert = hoursReview.inert = value;
  }
  async function reviewHours(fields) {
    if (!box.open || writing || !editing) return;
    const owner = ++serial;
    loading = false;
    discard();
    waitForHours(true);
    feedback.textContent = hours('working');
    try {
      const proposal = await post({action:'hours-preview', id:editing, revision:version, ...fields});
      if (owner !== serial || !box.open) return;
      if (proposal.id !== editing || proposal.revision !== version || proposal.applied !== false ||
          !Number.isSafeInteger(proposal.review_expires_at) ||
          !/^[0-9]{1,12}\.[a-f0-9]{64}$/.test(proposal.confirmation) ||
          (proposal.proposed === null) !== Boolean(fields.clear)) throw new Error();
      const remaining = proposal.review_expires_at * 1000 - Date.now();
      if (remaining <= 0) throw Object.assign(new Error(), {code:'preview_expired'});
      const commit = action('confirm', () => commitHours(proposal));
      commit.className = 'button ' + (fields.clear ? 'danger' : 'primary');
      hoursReview.replaceChildren(node('strong', '', hours('editing', {id:short(editing)})),
        hint(hours('before') + ' · ' + timing(proposal.current)),
        hint(hours('after') + ' · ' + timing(proposal.proposed)),
        hint(hours('effect')), hint(hours('valid', {time:date(proposal.review_expires_at)})),
        node('div', 'button-row', commit, action('cancel', discard)));
      feedback.textContent = '';
      changes = proposal;
      expiryTimer = setTimeout(() => {
        if (changes !== proposal) return;
        discard();
        feedback.textContent = hours('stale');
      }, Math.min(120000, remaining));
    } catch (error) {
      if (owner === serial) {
        feedback.textContent = hours(error.code === 'invalid_hours' ? 'invalid' :
          error.code === 'unchanged' ? 'unchanged' : errorKey(error) === 'stale' ? 'stale' : 'error');
      }
    } finally {
      if (owner === serial) {
        waitForHours(false);
        scheduleHours();
      }
    }
  }
  async function commitHours(proposal) {
    if (writing || changes !== proposal || !box.open) return;
    if (!window.confirm(hours(proposal.proposed ? 'confirmSet' : 'confirmClear', {id:short(editing)}))) return;
    const owner = ++serial;
    loading = false;
    discard();
    waitForHours(true);
    feedback.textContent = hours('working');
    try {
      const reply = await post({action:'hours-apply', id:editing, confirmation:proposal.confirmation, confirm:true});
      if (owner !== serial || !box.open) return;
      if (!reply.applied || reply.id !== editing || reply.revision !== version + 1) throw new Error();
      feedback.textContent = hours(reply.current ? 'saved' : 'cleared');
      invalidate();
      editor.replaceChildren();
      editing = '';
    } catch (error) {
      if (owner === serial) feedback.textContent = hours(errorKey(error) === 'stale' ? 'stale' : 'uncertain');
    } finally {
      if (owner === serial) {
        waitForHours(false);
        refreshHours();
      }
    }
  }
  function scheduleHours() {
    clearTimeout(refreshTimer);
    if (!document.hidden && root.isConnected) refreshTimer = setTimeout(refreshHours, box.open ? 10000 : 30000);
  }
  async function refreshHours() {
    if (loading || writing || document.hidden || !root.isConnected) return;
    loading = true;
    const owner = serial;
    try {
      const state = await readStatus('hours-status', () => owner === serial && root.isConnected);
      if (owner !== serial || document.hidden) return;
      rows = state.rows;
      announce();
      if (box.open) {
        listHours();
        if (editing && !rows.some(row => row.id === editing && row.revision === version)) {
          discard();
          editor.replaceChildren();
          editing = '';
          feedback.textContent = hours('stale');
        }
      }
    } catch (error) {
      if (owner !== serial) return;
      discard();
      editing = '';
      editor.replaceChildren();
      notices.hidden = true;
      notices.replaceChildren();
      if (box.open) balances.replaceChildren(hint(error.code === 'busy' ? text('busy') : hours('error')),
        action('refresh', refreshHours));
    } finally {
      if (owner === serial) {
        loading = false;
        scheduleHours();
      }
    }
  }
  function resetHours() {
    ++serial;
    loading = false;
    waitForHours(false);
    discard();
    editing = '';
    rows = [];
    notices.hidden = true;
    notices.replaceChildren();
    editor.replaceChildren();
    balances.replaceChildren();
    feedback.textContent = '';
    heading.textContent = hours('title');
    clearTimeout(refreshTimer);
  }
  box.addEventListener('toggle', () => {
    resetHours();
    refreshHours();
  });
  for (const name of ['pwb:language', 'pwb:vault-change', 'pwb:personal-change']) {
    document.addEventListener(name, () => {
      resetHours();
      refreshHours();
    });
  }
  document.addEventListener('pwb:tab', () => {
    if (currentTab !== 'sources') box.open = false;
    else refreshHours();
  });
  document.addEventListener('visibilitychange', () => {
    if (document.hidden) resetHours();
    else refreshHours();
  });
  window.addEventListener('pagehide', resetHours);
  window.addEventListener('pageshow', refreshHours);
  resetHours();
  refreshHours();
})();
