(() => {
  'use strict';
  const root = document.getElementById('gateway-connections');
  if (!root) return;
  const path = '/api/gateway/connections';
  const text = key => uiLabel('live.' + key);
  const visible = () => currentTab === 'gateway' && !document.hidden;
  let revision = 0, timer, clearPreview;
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

  function decisionReason(decision) {
    if (!['allow', 'block'].includes(decision?.action)) return null;
    if (decision.rule === null) {
      if (decision.action === 'allow' && decision.reason === 'unrestricted') return uiLabel('group.policyNone');
      if (decision.action === 'block' && decision.reason === 'personal_only')
        return uiLabel('trial.denied') + ' · ' + uiLabel('devExport.personal');
      if (decision.action === 'block' && decision.reason === 'default_block') return uiLabel('group.policyDefault');
      return null;
    }
    if (decision.reason !== 'matched' || !Number.isInteger(decision.rule) || decision.rule < 1 ||
        !['exact', 'suffix', 'cidr'].includes(decision.kind)) return null;
    return uiLabel('group.policyRule', {n:decision.rule}) + ' · ' + text(decision.kind);
  }

  function reset() {
    ++revision;
    clearTimeout(timer);
    clearPreview?.();
    clearPreview = null;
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
    const apps = node('input');
    apps.type = 'checkbox';
    const refresh = button(uiLabel('traffic.refresh'), () => load(true));
    const form = node('form', 'button-row');
    const target = node('input');
    target.autocomplete = 'off';
    target.spellcheck = false;
    target.maxLength = 254;
    target.required = true;
    const preview = node('button', 'button compact light', uiLabel('group.policyTest'));
    preview.type = 'submit';
    const hint = node('p', 'hint');
    hint.id = 'live-route-hint';
    hint.setAttribute('aria-live', 'polite');
    target.setAttribute('aria-describedby', hint.id);
    const result = node('p', 'hint');
    result.id = 'live-route-decision';
    result.setAttribute('aria-live', 'polite');
    result.setAttribute('aria-atomic', 'true');
    form.append(node('label', '', node('span', '', uiLabel('group.policyMatch')), target), preview);
    form.hidden = true;
    root.replaceChildren(node('div', 'card-title', node('h2', '', text('title')),
      button(uiLabel('personal.close'), reset)),
      node('div', 'button-row', node('label', '', text('gateway'), select), refresh,
        node('label', 'check-label', apps, text('showApps')),
        node('label', 'check-label', auto, text('auto'))), hint, form, result, status, body);
    let loading = false;
    const chosen = () => ['pool','private'].includes(select.value) ?
      {gateway:select.value} : {gateway:'group', group_id:select.value};

    let binding = '', sequence = 0;
    function clear() {
      ++sequence;
      target.value = result.textContent = '';
      preview.disabled = false;
    }
    clearPreview = clear;
    function routePanel(current, changed = false) {
      if (binding !== current || !current) clear();
      binding = current;
      form.hidden = !binding;
      const message = changed ? text('routeChanged') : binding ? text('routeHint') : text('routeGroupsOnly');
      if (hint.textContent !== message) hint.textContent = message;
    }
    function lostPort() {
      routePanel('', true);
      body.replaceChildren();
      status.textContent = '';
      auto.checked = false;
      clearTimeout(timer);
    }
    target.addEventListener('input', () => {
      ++sequence;
      result.textContent = '';
      preview.disabled = false;
    });
    form.addEventListener('keydown', event => {
      if (event.key === 'Escape' && !event.isComposing) {
        event.preventDefault();
        clear();
        target.focus();
      }
    });
    form.addEventListener('submit', async event => {
      event.preventDefault();
      if (!active() || !binding || preview.disabled) return;
      const scope = chosen(), token = binding, address = target.value.trim();
      clear();
      const seq = sequence;
      const current = () => active() && sequence === seq && select.value === scope.group_id && binding === token;
      if (!address || /[\\/?#@\s]/.test(address)) {
        result.textContent = uiLabel('group.policyInvalid');
        return;
      }
      preview.disabled = true;
      result.textContent = uiLabel('provider.loading');
      try {
        const {decision} = await api(path, {action:'preview', ...scope, binding:token, target:address});
        if (!current()) return;
        if (decision === null) return lostPort();
        const reason = decisionReason(decision);
        if (!reason) {
          result.textContent = text('failed');
          return;
        }
        // A stop or restart can race an already computed response.
        const {groups} = await api(path, {action:'groups'});
        if (!current()) return;
        const match = groups.find(group => group.id === scope.group_id && group.binding === token);
        if (!match) return lostPort();
        const verdict = uiLabel(decision.action === 'allow' ? 'group.policyAllow' : 'group.policyBlock');
        result.textContent = verdict + ' · ' + match.name + ' (' + match.port + ') · ' + reason;
      } catch (error) {
        if (current()) result.textContent = error.status === 400 ? uiLabel('group.policyInvalid') : text('failed');
      } finally {
        if (current()) preview.disabled = false;
      }
    });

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
      if (apps.checked) header.unshift(text('application'));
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
          select.disabled = refresh.disabled = apps.disabled = true;
          let message = '';
          try {
            const result = await api(path, {...scope, action:'close', id:item.id, confirm:true});
            message = result.closed ? text('closed') : text('gone');
          } catch { message = text('failed'); }
          finally {
            loading = false;
            if (active()) {
              select.disabled = refresh.disabled = apps.disabled = false;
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
        const cells = [item.transport.toUpperCase(), destination, rule, item.exit || '—',
          fmt(Math.floor(item.duration_ms / 1000)), bytes(item.bytes_up), bytes(item.bytes_down), close];
        if (apps.checked) cells.unshift(item.application || '—');
        return row('td', cells);
      });
      body.replaceChildren(...(lines.length ? [node('table', 'imp-table',
        node('thead', '', row('th', header)), node('tbody', '', ...lines))] : []));
    }

    async function load(updateGroups, message = '') {
      if (!active() || loading) return;
      clearTimeout(timer);
      if (updateGroups) routePanel('');
      loading = true;
      select.disabled = refresh.disabled = apps.disabled = true;
      const previous = select.value;
      if (updateGroups || !auto.checked) body.replaceChildren();
      status.textContent = uiLabel('provider.loading');
      try {
        if (updateGroups) {
          const {groups} = await api(path, {action:'groups'});
          if (!active()) return;
          while (select.options.length > 2) select.remove(2);
          for (const group of groups) {
            const option = new Option(group.name + ' · ' + group.port, group.id);
            option.dataset.binding = group.binding;
            select.append(option);
          }
          select.value = previous;
          if (!select.value) {
            return lostPort();
          }
        }
        const scope = chosen();
        const {connections, binding:latest} = await api(path, {action:apps.checked ? 'applications' : 'list', ...scope});
        if (!active()) return;
        if (scope.gateway === 'group' && (!latest || latest !== select.selectedOptions[0]?.dataset.binding)) {
          return lostPort();
        }
        routePanel(scope.gateway === 'group' ? latest : '');
        render(connections, scope);
        const info = connections.length ? uiLabel('traffic.updated') + ' ' + new Date().toLocaleTimeString(lang) : text('empty');
        status.textContent = [message, info].filter(Boolean).join(' ');
      } catch {
        if (active()) {
          routePanel('');
          body.replaceChildren();
          status.textContent = text('failed');
          auto.checked = false;
        }
      } finally {
        loading = false;
        if (active()) {
          select.disabled = refresh.disabled = apps.disabled = false;
          schedule();
        }
      }
    }
    select.addEventListener('change', () => { routePanel(''); body.replaceChildren(); load(false); });
    apps.addEventListener('change', () => { body.replaceChildren(); load(false); });
    auto.addEventListener('change', schedule);
    await load(true);
  }

  document.addEventListener('pwb:tab', () => { if (!visible()) reset(); });
  document.addEventListener('pwb:language', reset);
  document.addEventListener('visibilitychange', () => { if (!visible()) reset(); });
  window.addEventListener('pagehide', reset);
  reset();
})();
