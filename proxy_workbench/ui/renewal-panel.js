(() => {
  'use strict';
  const personal = document.getElementById('personal-proxies');
  if (!personal || document.getElementById('renewal-panel')) return;

  const label = (key, fields) => uiLabel('renewDesk.' + key, fields);
  const post = payload => api('/api/renewal-panel', payload, {timeoutMs:15000});
  const visible = () => currentTab === 'sources' && !document.hidden;
  const isCount = value => Number.isSafeInteger(value) && value >= 0;
  const views = ['active', 'snoozed', 'hidden'];

  function node(tag, name = '', ...children) {
    const element = document.createElement(tag);
    if (name) element.className = name;
    element.append(...children);
    return element;
  }
  function button(title, click) {
    const element = node('button', 'button light compact', title);
    element.type = 'button';
    element.addEventListener('click', click);
    return element;
  }
  function numberInput(min, max) {
    const input = node('input');
    input.type = 'number';
    input.min = String(min);
    input.max = String(max);
    input.step = '1';
    input.required = true;
    input.autocomplete = 'off';
    return input;
  }

  const banner = node('div', 'card');
  banner.id = 'renewal-banner';
  banner.hidden = true;
  const notice = node('span', 'hint');
  notice.setAttribute('role', 'status');
  const jump = button('', () => {
    if (currentTab !== 'sources') showTab('sources');
    open();
  });
  banner.append(node('div', 'button-row', notice, jump));
  document.querySelector('main > header')?.after(banner);
  const root = node('section', 'card');
  root.id = 'renewal-panel';
  personal.before(root);
  const title = node('h2');
  const toggle = button('', () => expanded ? reset() : open());
  const message = node('p', 'hint');
  message.setAttribute('role', 'status');
  const content = node('div');
  root.append(node('div', 'card-title', title, toggle), message, content);

  let version = 0, expanded = false, writing = false, timer;
  let view = 'active', offset = 0, delay = 1;

  function note(enabled, count, days) {
    if (typeof enabled !== 'boolean' || !isCount(count)) throw new Error();
    banner.hidden = !enabled || !count || document.hidden;
    notice.textContent = banner.hidden ? '' : days === 4 ?
      uiLabel('ownDesk.threeDays', {count}) : label('notice', {count});
    jump.textContent = label('review');
  }
  function schedule() {
    clearTimeout(timer);
    if (document.hidden) return;
    const day = 86400000;
    const toMidnight = day - Date.now() % day + 1000;
    timer = setTimeout(() => load(false), Math.min(15 * 60000, toMidnight));
  }
  function reset() {
    ++version;
    clearTimeout(timer);
    expanded = writing = false;
    view = 'active';
    offset = 0;
    content.inert = false;
    content.replaceChildren();
    title.textContent = label('title');
    toggle.textContent = label('review');
    toggle.setAttribute('aria-expanded', 'false');
    message.textContent = label('hint');
    note(false, 0);
    if (!document.hidden) timer = setTimeout(() => load(false), 80);
  }
  function open() {
    if (!visible()) return;
    expanded = true;
    view = 'active';
    offset = 0;
    toggle.textContent = label('close');
    toggle.setAttribute('aria-expanded', 'true');
    root.scrollIntoView({block:'start'});
    toggle.focus({preventScroll:true});
    load(true);
  }
  function failure(error) {
    const code = error?.code;
    message.textContent = label(code === 'stale_record' ? 'stale' :
      code === 'storage_failed' || code === 'too_many_reminders' ? 'saveFailed' : 'error');
  }
  async function load(manual, feedback = '') {
    clearTimeout(timer);
    if (document.hidden || writing) return;
    const detail = expanded && visible();
    const refreshTable = detail && (manual || !content.contains(document.activeElement));
    const seq = ++version;
    if (manual) message.textContent = label('loading');
    try {
      const result = await post(refreshTable ? {action:'list', view, offset} : {action:'status'});
      if (seq !== version || document.hidden) return;
      if (refreshTable) {
        if (!visible() || !expanded || result?.view !== view || !isCount(result.offset) ||
            !Array.isArray(result.items) || result.items.length > 50 ||
            !views.every(k => isCount(result.counts?.[k])) ||
            !Number.isInteger(result.days) || result.days < 1 || result.days > 366) throw new Error();
        note(result.enabled, result.counts.active, result.days);
        if (!manual && content.contains(document.activeElement)) return;
        offset = result.offset;
        draw(result);
        message.textContent = feedback || '';
      } else {
        note(result.enabled, result.active, result.days);
      }
    } catch (error) {
      if (seq !== version) return;
      note(false, 0);
      if (refreshTable) {
        content.replaceChildren(button(label('refresh'), () => load(true)));
        failure(error);
      } else if (visible()) failure(error);
    } finally {
      if (seq === version) schedule();
    }
  }
  async function request(payload, edit = false) {
    if (!visible() || !expanded || writing) return;
    clearTimeout(timer);
    const seq = ++version;
    writing = content.inert = true;
    message.textContent = label('loading');
    try {
      const result = await post(payload);
      if (seq !== version || !visible()) return;
      if (payload.action === 'open') {
        if (!/^acc_[a-f0-9]{24}$/.test(result?.id) || !['file','system','session'].includes(result.storage) ||
            !Number.isSafeInteger(result.revision) || !/^\d{4}-\d{2}-\d{2}$/.test(result.expires)) throw new Error();
        const detail = {id:result.id, storage:result.storage, revision:result.revision, expires:result.expires, edit};
        reset();
        document.dispatchEvent(new CustomEvent('pwb:renewal-open', {detail}));
        return;
      }
      if (result?.saved !== true) throw new Error();
      writing = content.inert = false;
      if (payload.action === 'settings') offset = 0;
      await load(true, label('saved'));
    } catch (error) {
      if (seq === version) failure(error);
    } finally {
      if (seq === version) {
        writing = content.inert = false;
        schedule();
      }
    }
  }
  function draw(data) {
    const enabled = node('input');
    enabled.type = 'checkbox';
    enabled.autocomplete = 'off';
    enabled.checked = data.enabled;
    const days = numberInput(1, 366);
    days.value = String(data.days);
    const save = button(label('save'), () => {
      if (days.reportValidity()) request({action:'settings', enabled:enabled.checked, days:days.valueAsNumber});
    });
    const settings = node('div', 'button-row',
      node('label', 'check-label', enabled, label('enable')),
      node('label', '', node('span', '', label('days')), days),
      save, button(label('refresh'), () => load(true)));
    const tabs = node('div', 'button-row');
    for (const name of views) {
      const tab = button(label(name) + ' · ' + data.counts[name], () => {
        view = name;
        offset = 0;
        load(true);
      });
      tab.setAttribute('aria-pressed', String(view === name));
      tabs.append(tab);
    }
    const interval = node('select');
    for (const days of [1, 3, 7]) interval.add(new Option(String(days), String(days)));
    interval.value = String(delay);
    interval.addEventListener('change', () => { delay = Number(interval.value); });
    const snooze = node('label', '', node('span', '', label('delay')), interval);
    snooze.hidden = view !== 'active';
    const rows = node('tbody');
    for (const item of data.items) {
      if (!/^[a-f0-9]{64}$/.test(item?.key) || !['session','system','file'].includes(item.storage) ||
          !/^\d{4}-\d{2}-\d{2}$/.test(item.expires) || !Number.isInteger(item.remaining) ||
          item.remaining < -7 || item.remaining >= data.days ||
          (view === 'snoozed' && !/^\d{4}-\d{2}-\d{2}$/.test(item.until))) throw new Error();
      const key = item.key;
      const timing = item.remaining === 0 ? label('today') : item.remaining > 0 ?
        label('left', {days:item.remaining}) : label('past', {days:-item.remaining});
      const actions = node('div', 'button-row',
        button(label('open'), () => request({action:'open', key})),
        button(label('edit'), () => request({action:'open', key}, true)));
      if (view === 'active') {
        if (item.remaining > -7) actions.append(button(label('snooze'), () => request({action:'snooze', key, days:delay})));
        actions.append(button(label('dismiss'), () => request({action:'dismiss', key})));
      } else {
        actions.append(button(label('restore'), () => request({action:'restore', key})));
      }
      const when = node('td', '', item.expires, node('div', 'hint', timing));
      if (view === 'snoozed') when.append(node('div', 'hint', label('until', {date:item.until})));
      rows.append(node('tr', '', node('td', '', label(item.storage), ' · ', String(offset + rows.children.length + 1)),
        when, node('td', '', actions)));
    }
    const header = node('tr');
    for (const name of ['entry', 'expiry', 'actions']) {
      const column = node('th', '', label(name));
      column.scope = 'col';
      header.append(column);
    }
    const result = data.items.length ?
      node('div', 'table-wrap', node('table', 'imp-table', node('thead', '', header), rows)) :
      node('p', 'hint', label('empty'));
    const pager = node('div', 'button-row');
    if (offset > 0) pager.append(button(label('previous'), () => { offset = Math.max(0, offset - 50); load(true); }));
    if (data.more) pager.append(button(label('next'), () => { offset += 50; load(true); }));
    content.replaceChildren(settings, node('p', 'hint', uiLabel('ownDesk.window')),
      node('p', 'hint', label('scope')), tabs, snooze, result, pager);
  }

  function recordsChanged() {
    if (!visible() || !expanded) return reset();
    ++version;
    clearTimeout(timer);
    writing = content.inert = false;
    content.replaceChildren();
    note(false, 0);
    load(true);
  }
  for (const event of ['pwb:personal-change','pwb:provider-change','pwb:vault-change','pwb:check-settled']) {
    document.addEventListener(event, recordsChanged);
  }
  for (const event of ['pwb:tab','pwb:language','visibilitychange']) document.addEventListener(event, reset);
  document.addEventListener('pwb:renewal-review', open);
  window.addEventListener('pagehide', () => { reset(); clearTimeout(timer); });
  reset();
})();
