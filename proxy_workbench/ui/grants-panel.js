(() => {
  'use strict';
  const anchor = document.getElementById('vpn-preview');
  if (!anchor || document.getElementById('grants-panel')) return;
  const text = (key, values) => uiLabel('grantDesk.' + key, values);
  const post = data => api('/api/grants-panel', data, {timeoutMs:30000});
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
      const state = await post({action:'status'});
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

  panel.addEventListener('toggle', () => {
    clear();
    if (panel.open) load();
  });
  for (const name of ['pwb:language', 'pwb:tab', 'pwb:vault-change', 'pwb:provider-change', 'pwb:personal-change']) {
    document.addEventListener(name, event => {
      if (event.detail !== root) close();
    });
  }
  window.addEventListener('pagehide', close);
  clear();
})();
