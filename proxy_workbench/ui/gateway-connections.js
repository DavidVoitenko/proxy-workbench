(() => {
  'use strict';
  const root = document.getElementById('gateway-connections');
  if (!root) return;
  const path = '/api/gateway/connections';
  const text = key => uiLabel('live.' + key);
  const visible = () => currentTab === 'gateway' && !document.hidden;
  let revision = 0, timer;
  function node(tag, name, ...parts) {
    const item = document.createElement(tag);
    if (name) item.className = name;
    item.append(...parts);
    return item;
  }
  function button(label, run, danger = false) {
    const el = node('button', 'button compact ' + (danger ? 'danger' : 'light'), label);
    el.type = 'button';
    el.addEventListener('click', run);
    return el;
  }

  function reset() {
    ++revision;
    clearTimeout(timer);
    root.replaceChildren(node('div', 'card-title', node('h2', '', text('title')), button(text('show'), open)),
      node('p', 'hint', text('intro')));
  }

  async function open() {
    if (!visible()) return;
    const id = ++revision;
    const active = () => id === revision && visible();
    const status = node('p', 'hint'), body = node('div', 'table-wrap');
    status.setAttribute('role', 'status');
    const select = node('select', 'compact-select');
    select.append(new Option(uiLabel('traffic.poolGateway'), 'pool'),
      new Option(uiLabel('traffic.privateGateway'), 'private'));
    const auto = node('input');
    auto.type = 'checkbox';
    const refresh = button(uiLabel('traffic.refresh'), () => load(true));
    root.replaceChildren(node('div', 'card-title', node('h2', '', text('title')),
      button(uiLabel('personal.close'), reset)),
      node('div', 'button-row', node('label', '', text('gateway'), select), refresh,
        node('label', 'check-label', auto, text('auto'))), status, body);
    let loading = false;
    const chosen = () => ['pool','private'].includes(select.value) ?
      {gateway:select.value} : {gateway:'group', group_id:select.value};

    function schedule() {
      clearTimeout(timer);
      if (active() && auto.checked) timer = setTimeout(() => {
        // Keep the focused action tied to the same connection.
        if (body.contains(document.activeElement)) schedule();
        else load(false);
      }, 5000);
    }
    function render(rows, scope) {
      const row = (tag, cells) => node('tr', '', ...cells.map(value => node(tag, '', value)));
      const header = [uiLabel('traffic.type'), text('destination'), text('rule'), text('exit'),
        text('duration'), uiLabel('traffic.sent'), uiLabel('traffic.received'), uiLabel('group.actions')];
      const lines = rows.map(item => {
        const host = item.host && item.host.includes(':') ? '[' + item.host + ']' : item.host;
        const destination = host ? host + ':' + item.port : '—';
        const rule = ['exact','suffix','cidr'].includes(item.rule) ? text(item.rule) : '—';
        const close = button(text('end'), async () => {
          if (!active() || loading || !body.contains(close) ||
              !confirm(text('confirm') + '\n' + destination)) return;
          clearTimeout(timer);
          close.disabled = true;
          loading = true;
          select.disabled = refresh.disabled = true;
          let message = '';
          try {
            const result = await api(path, {...scope, action:'close', id:item.id, confirm:true});
            message = result.closed ? text('closed') : text('gone');
          } catch { message = text('failed'); }
          finally {
            loading = false;
            if (active()) {
              select.disabled = refresh.disabled = false;
              await load(false, message);
              if (active()) refresh.focus();
            }
          }
        }, true);
        close.setAttribute('aria-label', text('end') + ' · ' + destination);
        const bytes = value => {
          const field = node('span', '', humanBytes(value));
          field.title = fmt(value) + ' ' + uiLabel('traffic.bytes');
          return field;
        };
        return row('td', [item.transport.toUpperCase(), destination, rule, item.exit || '—',
          fmt(Math.floor(item.duration_ms / 1000)), bytes(item.bytes_up), bytes(item.bytes_down), close]);
      });
      body.replaceChildren(...(lines.length ? [node('table', 'imp-table',
        node('thead', '', row('th', header)), node('tbody', '', ...lines))] : []));
    }

    async function load(updateGroups, message = '') {
      if (!active() || loading) return;
      clearTimeout(timer);
      loading = true;
      select.disabled = refresh.disabled = true;
      const previous = select.value;
      if (updateGroups || !auto.checked) body.replaceChildren();
      status.textContent = uiLabel('provider.loading');
      try {
        if (updateGroups) {
          const {groups} = await api(path, {action:'groups'});
          if (!active()) return;
          while (select.options.length > 2) select.remove(2);
          for (const group of groups) {
            select.append(new Option(group.name + ' · ' + group.port, group.id));
          }
          select.value = previous;
          if (!select.value) {
            body.replaceChildren();
            status.textContent = text('gone');
            auto.checked = false;
            return;
          }
        }
        const scope = chosen();
        const {connections} = await api(path, {action:'list', ...scope});
        if (!active()) return;
        render(connections, scope);
        const info = connections.length ? uiLabel('traffic.updated') + ' ' + new Date().toLocaleTimeString(lang) : text('empty');
        status.textContent = [message, info].filter(Boolean).join(' ');
      } catch {
        if (active()) {
          body.replaceChildren();
          status.textContent = text('failed');
          auto.checked = false;
        }
      } finally {
        loading = false;
        if (active()) {
          select.disabled = refresh.disabled = false;
          schedule();
        }
      }
    }
    select.addEventListener('change', () => { body.replaceChildren(); load(false); });
    auto.addEventListener('change', schedule);
    await load(true);
  }

  document.addEventListener('pwb:tab', () => { if (!visible()) reset(); });
  document.addEventListener('pwb:language', reset);
  document.addEventListener('visibilitychange', () => { if (!visible()) reset(); });
  window.addEventListener('pagehide', reset);
  reset();
})();
