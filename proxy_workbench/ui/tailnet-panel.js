// Linux owner Desktop. No background requests or automatic route changes.
(() => {
  'use strict';
  const page = $('page-gateway');
  if (!page || $('tailnet-panel')) return;
  const label = key => uiLabel('tailnet.' + key);
  function element(tag, cls = '') {
    const el = document.createElement(tag);
    el.className = cls;
    return el;
  }
  function button(fn, cls = 'light') {
    const el = element('button', 'button ' + cls);
    el.type = 'button';
    el.addEventListener('click', fn);
    return el;
  }
  const panel = element('section', 'card');
  panel.id = 'tailnet-panel';
  const title = element('h2'), intro = element('p', 'hint');
  const bar = element('div', 'button-row'), select = element('select');
  const load = button(() => request('list'));
  const preview = button(() => request('preview'));
  const status = element('p', 'hint'), notice = element('p', 'hint');
  status.setAttribute('role', 'status');
  notice.setAttribute('role', 'status');
  const dialog = element('dialog'), heading = element('h2');
  heading.id = 'tailnet-confirm';
  dialog.setAttribute('aria-labelledby', heading.id);
  const target = element('code'), warning = element('p', 'hint');
  const controls = element('div', 'button-row');
  const cancel = button(dismiss), confirm = button(() => request('apply'), 'primary');
  controls.append(cancel, confirm);
  dialog.append(heading, target, warning, controls);
  bar.append(load, select, preview);
  panel.append(title, intro, bar, status, notice, dialog);
  const anchor = $('gateway-traffic');
  if (anchor) anchor.before(panel);
  else page.append(panel);

  let list, review, timer, readAt, busy = '', message = '', generation = 0;
  let lan = Boolean(state?.gateway?.lan);
  const describe = row => [row.name, row.id, label(row.online ? 'available' : 'offline')].filter(Boolean).join(' · ');
  function choice() {
    if (list?.managed_by_workbench && list.node) return {operation: 'clear', node: list.node.id};
    if (list?.state === 'none' && list.local_online && ['ok', 'stale', 'pending'].includes(list.ownership) &&
        list.nodes.some(row => row.id === select.value && row.online)) {
      return {operation: 'select', node: select.value};
    }
    return null;
  }
  function render() {
    title.textContent = label('title');
    intro.textContent = label('intro');
    load.textContent = label('refresh');
    load.disabled = Boolean(lan || busy);
    const previous = select.value;
    select.setAttribute('aria-label', label('choose'));
    select.replaceChildren(new Option(label('choose'), ''));
    list?.nodes.forEach(row => {
      const option = new Option(describe(row), row.id, false, row.id === previous && row.online);
      option.disabled = !row.online;
      select.add(option);
    });
    select.hidden = list?.state !== 'none' || !list.nodes.length;
    select.disabled = Boolean(busy || lan || !list?.local_online || !['ok', 'stale', 'pending'].includes(list.ownership));
    preview.hidden = !choice();
    preview.disabled = Boolean(busy || lan);
    preview.textContent = label(list?.managed_by_workbench ? 'reviewClear' : 'reviewSelect');
    const parts = [];
    if (list) {
      parts.push(readAt.toLocaleTimeString(), label(list.state));
      if (list.node) parts.push(describe(list.node), label(list.managed_by_workbench ? 'owned' : 'outside'));
      if (!list.local_online) parts.push(label('localOffline'));
      if (list.ownership !== 'ok') parts.push(label(list.ownership === 'busy' ? 'busy' : 'storage'));
      if (!list.nodes.length && list.state === 'none') parts.push(label('empty'));
    }
    status.textContent = parts.join(' · ');
    const hint = lan ? 'lan' : busy ? 'working' : message;
    notice.textContent = hint ? label(hint) : '';
    if (review) {
      const clear = review.operation === 'clear';
      heading.textContent = label(clear ? 'reviewClear' : 'reviewSelect');
      target.textContent = describe(review.node);
      warning.textContent = label(clear ? 'warnClear' : 'warnSelect');
      cancel.textContent = label('cancel');
      confirm.textContent = label(clear ? 'clear' : 'apply');
    }
  }
  function dismiss() {
    clearTimeout(timer);
    review = null;
    target.textContent = '';
    if (dialog.open) dialog.close();
  }
  const errors = new Map(Object.entries({
    disabled: 'disabled', lan_enabled: 'lan', permission_denied: 'denied', ordinary_user_required: 'denied',
    owner_required: 'owner', daemon_unavailable: 'daemon', not_running: 'daemon', unsafe_daemon: 'daemon',
    selection_conflict: 'conflict', not_owned: 'outside', busy: 'busy', pending: 'pending',
    invalid_receipt: 'storage', storage_unavailable: 'storage', state_changed: 'changed',
    review_required: 'changed', offline: 'changed', not_eligible: 'changed', invalid_state: 'unknown'
  }));
  async function request(action) {
    if (busy || lan) return;
    const payload = {action};
    if (action !== 'list') {
      const selected = choice();
      if (!selected) return;
      Object.assign(payload, selected);
      if (action === 'apply') {
        if (!dialog.open || review?.operation !== payload.operation || review.node.id !== payload.node) return;
        Object.assign(payload, {confirm: true, confirmation: review.confirmation});
      }
    }
    dismiss();
    const current = generation;
    busy = action;
    message = '';
    if (action !== 'preview') list = null;
    render();
    try {
      const result = await api('/api/tailnet-panel', payload, {timeoutMs: 90000});
      if (current !== generation) return;
      if (result?.ok !== true) throw Object.assign(new Error(), {code: result?.code});
      if (action === 'list') {
        list = result;
        readAt = new Date();
      } else if (action === 'preview') {
        if (result.operation !== payload.operation || result.node.id !== payload.node) throw new Error();
        review = result;
        render();
        dialog.showModal();
        cancel.focus();
        timer = setTimeout(() => {
          dismiss();
          list = null;
          message = 'changed';
          render();
        }, result.expires_in * 1000);
      } else if (payload.operation === 'clear') {
        message = 'cleared';
      } else {
        list = {...result, nodes: [], ownership: 'ok', local_online: true};
        readAt = new Date();
      }
    } catch (error) {
      if (current !== generation) return;
      dismiss();
      list = null;
      message = errors.get(error.code) || 'unknown';
    } finally {
      busy = '';
      render();
    }
  }
  select.addEventListener('change', render);
  dialog.addEventListener('cancel', dismiss);
  document.addEventListener('pwb:language', render);
  document.addEventListener('pwb:state', () => {
    const next = Boolean(state?.gateway?.lan);
    if (lan === next) return;
    lan = next;
    generation++;
    dismiss();
    list = null;
    message = busy === 'apply' ? 'unknown' : '';
    render();
  });
  render();
})();
