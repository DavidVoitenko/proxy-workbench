(() => {
  'use strict';
  const root = document.getElementById('group-ports');
  if (!root) return;
  const path = '/api/group-ports';
  let data, timer, busy = false, editor, notice, table, revision = 0;

  function node(tag, className = '', ...children) {
    const element = document.createElement(tag);
    if (className) element.className = className;
    element.append(...children);
    return element;
  }
  function button(text, fn, primary = false) {
    const control = node('button', primary ? 'button primary compact' : 'button light compact', text);
    control.type = 'button';
    control.addEventListener('click', fn);
    return control;
  }
  const field = (text, input) => node('label', '', node('span', '', text), input);
  const options = (values, value) => {
    const select = node('select');
    for (const [id, label] of values) select.append(new Option(label, id));
    select.value = value;
    return select;
  };
  const errorText = code => ({
    empty_group: uiLabel('group.noFreshProxiesMatchThisGroupCheck'),
    duplicate_port: uiLabel('group.anotherGroupAlreadyUsesThisPort'),
    port_unavailable: uiLabel('group.cannotOpenThisPortChooseAnotherNumber'),
    stop_first: uiLabel('group.stopThePortFirst'),
    budget_exhausted: uiLabel('group.trafficLimitReached'),
    invalid_selection: uiLabel('group.selectProxiesInResultsFirst'),
    invalid_group: uiLabel('group.checkTheNamePortCountryCodeAnd'),
    storage_failed: uiLabel('group.couldNotSaveGroupSettingsCheckThe'),
    invalid_config: uiLabel('group.checkGroupPortsJsonInTheData'),
  })[code] || uiLabel('group.couldNotCompleteTheRequestRefreshThe');

  function edit(group = {}) {
    notice.textContent = '';
    const form = node('form');
    form.id = 'group-ports-form';
    const input = (name, value, type = 'text') => {
      const field = node('input');
      field.name = name;
      field.value = value;
      field.type = type;
      field.autocomplete = 'off';
      return field;
    };
    const name = input('name', group.name || '');
    name.required = true;
    name.maxLength = 80;
    const port = input('port', group.port || '', 'number');
    port.placeholder = '8901';
    port.min = '1';
    port.max = '65535';
    port.required = true;
    const protocol = options(data.protocols.map(id => [id, id === 'all' ? uiLabel('group.any') : id]), group.protocol || 'all');
    const country = input('country', group.country || '');
    country.placeholder = 'US';
    country.maxLength = 2;
    country.pattern = '[A-Za-z]{2}';
    const latency = input('max_latency', group.max_latency || '', 'number');
    latency.min = '0';
    const tag = input('tag', group.tag || '');
    tag.maxLength = 40;
    const pools = Array.from(new Set([...data.pools, group.pool_id].filter(Boolean)));
    const pool = options([['', uiLabel('group.currentExport')], ...pools.map(id => [id, id])], group.pool_id || '');
    const selected = typeof selectedProxies === 'undefined' ? [] : Array.from(selectedProxies);
    const selection = options([
      ...(group.member_count ? [['keep', uiLabel('group.keepSavedSelection') + ' (' + group.member_count + ')']] : []),
      ['all', uiLabel('group.allMatchingResults')],
      ['selected', uiLabel('group.selectedInResults') + ' (' + selected.length + ')'],
    ], group.member_count ? 'keep' : 'all');
    const limit = input('limit_bytes', group.limit_bytes ?? '', 'number');
    limit.min = '0';
    limit.placeholder = uiLabel('group.unlimited');
    const period = options([['total', uiLabel('group.noReset')], ['day', uiLabel('group.dayUtc')],
      ['month', uiLabel('group.monthUtc')]], group.period || 'total');
    const submit = button(uiLabel('group.saveGroup'), () => {}, true);
    submit.type = 'submit';
    form.append(node('div', 'field-grid two',
      field(uiLabel('group.groupName'), name), field(uiLabel('group.localPort'), port),
      field(uiLabel('group.pool'), pool), field(uiLabel('group.addresses'), selection),
      field(uiLabel('group.tag'), tag), field(uiLabel('group.protocol'), protocol),
      field(uiLabel('group.endpointCountry'), country), field(uiLabel('group.maxLatencyMs'), latency),
      field(uiLabel('group.trafficLimitBytes'), limit), field(uiLabel('group.limitPeriod'), period)),
      node('p', 'hint', uiLabel('group.allFiltersApplyTogetherSavingLeavesThe')),
      node('div', 'button-row', submit, button(uiLabel('group.cancel'), () => editor.replaceChildren())));
    form.addEventListener('submit', event => {
      event.preventDefault();
      if (selection.value === 'selected' && !selected.length) {
        notice.textContent = errorText('invalid_selection');
        return;
      }
      const payload = {action:'save', name:name.value.trim(), port:Number(port.value), pool_id:pool.value,
        protocol:protocol.value, country:country.value, max_latency:Number(latency.value), tag:tag.value.trim(),
        limit_bytes:limit.value === '' ? null : Number(limit.value), period:period.value};
      if (group.id) payload.id = group.id;
      if (selection.value !== 'keep') payload.members = selection.value === 'selected' ? selected : null;
      request(payload);
    });
    editor.replaceChildren(form);
    name.focus();
  }

  function draw() {
    const line = (tag, cells) => node('tr', '', ...cells.map(value => node(tag, '', value)));
    const rows = data.groups.map(group => {
      const command = action => request({action, id:group.id});
      const actions = node('div', 'button-row');
      if (group.running) {
        actions.append(button(uiLabel('group.stopPort'), () => command('stop')));
      } else {
        actions.append(button(uiLabel('group.startPort'), () => command('start'), true),
          button(uiLabel('group.edit'), () => edit(group)),
          button(uiLabel('group.delete'), () => {
            if (confirm(uiLabel('group.deleteGroup') + ' “' + group.name + '”?')) command('delete');
          }));
      }
      const filters = [group.pool_id, group.tag && '#' + group.tag, group.country,
        group.protocol !== 'all' && group.protocol, group.max_latency && '≤ ' + group.max_latency + (' ' + uiLabel('group.ms')),
        group.member_count && uiLabel('group.selected') + ' ' + group.member_count].filter(Boolean);
      const state = group.running ? uiLabel('group.on') : uiLabel('group.off');
      const available = !group.available ? uiLabel('group.0NoMatches') : String(group.available);
      const budget = group.budget;
      const traffic = budget ? (budget.exhausted ? errorText('budget_exhausted') :
        humanBytes(budget.used_bytes) + ' / ' + humanBytes(budget.limit_bytes)) : '—';
      return line('td', [group.name, node('code', '', group.host + ':' + group.port), state,
        filters.join(' · ') || uiLabel('group.currentExport'), available, traffic, actions]);
    });
    const headings = [uiLabel('group.group'), uiLabel('group.address'), uiLabel('group.port'), uiLabel('group.filters'),
      uiLabel('group.available'), uiLabel('group.traffic'), uiLabel('group.actions')];
    table.replaceChildren(rows.length ? node('table', 'imp-table', node('thead', '', line('th', headings)),
      node('tbody', '', ...rows)) : node('p', 'hint', uiLabel('group.noGroupsSavedYet')));
  }

  async function request(payload) {
    if (busy) return;
    clearTimeout(timer);
    const id = ++revision;
    if (payload) {
      busy = true;
      root.inert = true;
      notice.textContent = '';
    }
    try {
      const next = await api(path, payload);
      if (id !== revision) return;
      data = next;
      if (payload?.action === 'save' || payload?.action === 'delete') editor.replaceChildren();
      draw();
    } catch (error) {
      if (id === revision) notice.textContent = errorText(error.code);
    } finally {
      if (payload) { busy = false; root.inert = false; }
      if (id === revision && currentTab === 'gateway' && data?.groups.some(group => group.running)) {
        timer = setTimeout(() => request(), 5000);
      }
    }
  }

  function render() {
    editor = node('div');
    table = node('div', 'table-wrap');
    notice = node('p', 'hint');
    notice.setAttribute('role', 'status');
    root.replaceChildren(node('div', 'card-title', node('h2', '', uiLabel('group.groupPorts')),
      button(uiLabel('group.addGroup'), () => { if (data) edit(); }),
      button(uiLabel('group.refresh'), () => { notice.textContent = ''; request(); })),
      node('p', 'hint', uiLabel('group.onlyFreshExportedProxiesAreEligibleAny')),
      editor, notice, table);
    if (data) draw();
    if (currentTab === 'gateway') request();
  }
  document.addEventListener('pwb:language', render);
  document.addEventListener('pwb:tab', () => {
    clearTimeout(timer);
    if (currentTab === 'gateway') request();
  });
  render();
})();
