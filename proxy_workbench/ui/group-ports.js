(() => {
  'use strict';
  const root = document.getElementById('group-ports');
  if (!root) return;
  const path = '/api/group-ports';
  let data, timer, busy = false, editor, notice, emptyGroups, table, revision = 0;
  let addGroup, openerKey;
  const rowButtons = new Map();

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

  // Editors are inline and non-modal. A poll can replace their opening
  // button, so remember its group and action rather than a detached node.
  function showEditor(content, title, key) {
    openerKey = key;
    notice.textContent = '';
    editor.setAttribute('aria-label', title);
    editor.replaceChildren(content);
    editor.hidden = false;
  }
  function closeEditor(restore = true) {
    editor.hidden = true;
    editor.replaceChildren();
    if (restore) (rowButtons.get(openerKey) || addGroup).focus();
    openerKey = null;
  }
  const options = (values, value) => {
    const select = node('select');
    for (const [id, label] of values) select.append(new Option(label, id));
    select.value = value;
    return select;
  };
  const errorText = code => ({
    invalid_policy: uiLabel('group.policyInvalid'),
    invalid_target: uiLabel('group.policyInvalid'),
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

  function targets() {
    return new Map((data.targets || []).filter(t => typeof t?.id === 'string' &&
      /^[a-f0-9]{64}$/.test(t.id) && typeof t.label === 'string').map(t => [t.id, t.label]));
  }

  function edit(group = {}) {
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
    const choices = targets();
    if (group.target_id && !choices.has(group.target_id)) {
      choices.set(group.target_id, uiLabel('group.targetGone'));
    }
    const target = options([['', uiLabel('group.any')], ...choices], group.target_id || '');
    target.name = 'target_id';
    target.title = uiLabel('group.targetHelp');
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
      ...(choices.size ? [field(uiLabel('group.target'), target)] : []),
      field(uiLabel('group.endpointCountry'), country), field(uiLabel('group.maxLatencyMs'), latency),
      field(uiLabel('group.trafficLimitBytes'), limit), field(uiLabel('group.limitPeriod'), period)),
      node('p', 'hint', uiLabel('group.allFiltersApplyTogetherSavingLeavesThe')),
      node('div', 'button-row', submit, button(uiLabel('group.cancel'), () => closeEditor())));
    form.addEventListener('submit', event => {
      event.preventDefault();
      if (selection.value === 'selected' && !selected.length) {
        notice.textContent = errorText('invalid_selection');
        selection.focus();
        return;
      }
      const payload = {action:'save', name:name.value.trim(), port:Number(port.value), pool_id:pool.value,
        protocol:protocol.value, country:country.value, max_latency:Number(latency.value), tag:tag.value.trim(),
        limit_bytes:limit.value === '' ? null : Number(limit.value), period:period.value};
      if (choices.size) payload.target_id = target.value;
      if (group.id) payload.id = group.id;
      if (selection.value !== 'keep') payload.members = selection.value === 'selected' ? selected : null;
      request(payload);
    });
    showEditor(form, group.id ? uiLabel('group.edit') + ' · ' + group.name : uiLabel('group.addGroup'),
      group.id ? 'edit:' + group.id : null);
    name.focus();
  }

  async function editPolicy(group) {
    const view = node('section');
    const title = uiLabel('group.policyFor', {name:group.name});
    const close = button(uiLabel('personal.close'), () => closeEditor());
    view.append(node('p', 'hint', t('common.busy')), close);
    showEditor(view, title, 'policy:' + group.id);
    close.focus();
    const current = () => editor.firstElementChild === view && root.contains(view);
    const code = node('textarea', 'mono-textarea');
    code.rows = 7;
    code.spellcheck = false;
    code.autocomplete = 'off';
    code.maxLength = 131072;
    const target = node('input');
    target.autocomplete = 'off';
    target.spellcheck = false;
    target.maxLength = 254;
    const file = node('input');
    file.type = 'file';
    file.accept = '.json,application/json';
    const result = node('p', 'hint');
    result.setAttribute('role', 'status');
    const invalid = () => { result.textContent = uiLabel('group.policyInvalid'); };
    const send = (action, fields = {}) => api(path, {id:group.id, action, ...fields});
    let last = 0;
    function clear() { ++last; result.textContent = ''; }
    file.addEventListener('change', async () => {
      const chosen = file.files[0];
      file.value = '';
      if (!chosen) return;
      clear();
      const seq = last;
      if (chosen.size > 131072) return invalid();
      try {
        const raw = await chosen.text();
        if (seq === last && current()) code.value = raw;
      } catch { if (seq === last && current()) invalid(); }
    });
    code.addEventListener('input', clear);
    target.addEventListener('input', clear);
    const preview = button(uiLabel('group.policyTest'), async () => {
      clear();
      const seq = last;
      const fields = {target:target.value.trim()};
      if (code.value.trim()) fields.policy = code.value;
      try {
        const reply = await send('policy-test', fields);
        if (!current() || seq !== last) return;
        const reason = reply.rule ? uiLabel('group.policyRule', {n:reply.rule})
          : reply.reason === 'unrestricted' ? uiLabel('group.policyNone') : uiLabel('group.policyDefault');
        result.textContent = uiLabel(reply.action === 'allow' ? 'group.policyAllow' : 'group.policyBlock') + ' · ' + reason;
      } catch { if (current() && seq === last) invalid(); }
    });
    // Export only the server-validated policy. Never save arbitrary pasted text.
    const save = button(uiLabel('group.policyExport'), async () => {
      try {
        const reply = await send('policy-get');
        if (current() && reply.policy) {
          await saveAsFallback(new Blob([JSON.stringify(reply.policy, null, 2) + '\n'],
            {type:'application/json'}), 'workbench-access-rules.json');
        }
      } catch { if (current()) invalid(); }
    });
    const apply = button(uiLabel('group.policyApply'), () => {
      if (!code.value.trim()) return invalid();
      request({id:group.id, action:'policy-set', policy:code.value});
    }, true);
    const remove = button(uiLabel('group.policyClear'), () => {
      if (confirm(uiLabel('group.policyClearConfirm'))) request({id:group.id, action:'policy-clear'});
    });
    try {
      const reply = await send('policy-get');
      if (!current()) return;
      code.value = reply.policy ? JSON.stringify(reply.policy, null, 2) : '';
      code.placeholder = '{"schema":1,"rules":[{"match":"qa.example","action":"allow"}]}';
      apply.disabled = file.disabled = code.readOnly = group.running;
      remove.disabled = group.running || !reply.policy;
      save.disabled = !reply.policy;
      const waiting = document.activeElement === close;
      view.replaceChildren(node('h3', '', title),
        node('p', 'hint', uiLabel('group.policyHint')), field(uiLabel('group.policyInput'), code),
        field(uiLabel('group.policyImport'), file), field(uiLabel('group.policyMatch'), target),
        node('div', 'button-row', preview, save, apply, remove, close), result);
      if (waiting && currentTab === 'gateway') (group.running ? target : code).focus();
    } catch (error) {
      if (current()) {
        closeEditor(document.activeElement === close);
        notice.textContent = errorText(error.code);
      }
    }
  }

  function draw() {
    addGroup.disabled = false;
    const focused = table.contains(document.activeElement) && document.activeElement.dataset.groupAction;
    rowButtons.clear();
    const empty = data.groups.filter(g => g.running && g.available === 0)
      .map(g => g.name + ' (' + g.port + ')');
    const warning = empty.length ? uiLabel('live.emptyGroups') + ' · ' + empty.join(', ') : '';
    if (emptyGroups.textContent !== warning) emptyGroups.textContent = warning;
    const line = (tag, cells) => node('tr', '', ...cells.map(value => node(tag, '', value)));
    const checks = targets();
    const rows = data.groups.map(group => {
      function actionButton(action, text, run, primary = false) {
        const control = button(text, run, primary);
        const key = action + ':' + group.id;
        control.dataset.groupAction = key;
        control.setAttribute('aria-label', text + ' · ' + group.name + ' · ' + group.port);
        if (action === 'edit' || action === 'policy') control.setAttribute('aria-haspopup', 'dialog');
        rowButtons.set(key, control);
        return control;
      }
      const command = action => request({action, id:group.id});
      const actions = node('div', 'button-row');
      if (group.running) {
        actions.append(actionButton('power', uiLabel('group.stopPort'), () => command('stop')));
      } else {
        actions.append(actionButton('power', uiLabel('group.startPort'), () => command('start'), true),
          actionButton('edit', uiLabel('group.edit'), () => edit(group)),
          actionButton('delete', uiLabel('group.delete'), () => {
            if (confirm(uiLabel('group.deleteGroup') + ' “' + group.name + '”?')) command('delete');
          }));
      }
      actions.append(actionButton('policy', uiLabel('group.policy') +
        (Number.isInteger(group.rule_count) ? ' (' + group.rule_count + ')' : ''), () => editPolicy(group)));
      const filters = [group.target_id && (checks.get(group.target_id) || uiLabel('group.targetGone')),
        group.pool_id, group.tag && '#' + group.tag, group.country,
        group.protocol !== 'all' && group.protocol, group.max_latency && '≤ ' + group.max_latency + (' ' + uiLabel('group.ms')),
        group.member_count && uiLabel('group.selected') + ' ' + group.member_count].filter(Boolean);
      const state = group.running ? uiLabel('group.on') : uiLabel('group.off');
      const pause = group.quarantine_state ? publicPauseText(group) : '';
      const count = group.available || group.quarantined ? String(group.available) : uiLabel('group.0NoMatches');
      const available = pause ? node('span', '', count + ' · ' + pause) : count;
      if (pause) available.title = uiLabel('pause.note');
      const budget = group.budget;
      const traffic = budget?.unconfirmed ? uiLabel('personal.balanceHeld') :
        budget ? (budget.exhausted ? errorText('budget_exhausted') :
        humanBytes(budget.used_bytes) + ' / ' + humanBytes(budget.limit_bytes)) : '—';
      return line('td', [group.name, node('code', '', group.host + ':' + group.port), state,
        filters.join(' · ') || uiLabel('group.currentExport'), available, traffic, actions]);
    });
    const headings = [uiLabel('group.group'), uiLabel('group.address'), uiLabel('group.port'), uiLabel('group.filters'),
      uiLabel('group.available'), uiLabel('group.traffic'), uiLabel('group.actions')];
    table.replaceChildren(rows.length ? node('table', 'imp-table', node('thead', '', line('th', headings)),
      node('tbody', '', ...rows)) : node('p', 'hint', uiLabel('group.noGroupsSavedYet')));
    if (focused && !busy && currentTab === 'gateway') (rowButtons.get(focused) || addGroup).focus({preventScroll:true});
  }

  async function request(payload) {
    if (busy) return;
    clearTimeout(timer);
    const id = ++revision;
    const trigger = document.activeElement;
    const returnKey = editor.contains(trigger) ? openerKey : trigger?.dataset?.groupAction;
    if (payload) {
      busy = true;
      root.inert = true;
      notice.textContent = '';
    }
    try {
      const next = await api(path, payload);
      if (id !== revision) return;
      // A partial response must not replace the last usable snapshot, enable
      // the editor before its options exist or break the refresh timer.
      if (!Array.isArray(next?.groups) || !Array.isArray(next.pools) ||
          !Array.isArray(next.protocols) || next.groups.some(group => !group || typeof group.id !== 'string')) {
        notice.textContent = errorText();
        return;
      }
      data = next;
      if (['save','delete','policy-set','policy-clear'].includes(payload?.action)) closeEditor(false);
      draw();
    } catch (error) {
      if (id === revision) notice.textContent = (payload?.action === 'save' && error.code === 'invalid_target')
        ? uiLabel('group.targetInvalid') : errorText(error.code);
    } finally {
      if (payload) {
        busy = false;
        root.inert = false;
        if (id === revision && currentTab === 'gateway' && (document.activeElement === document.body || document.activeElement === trigger)) {
          const next = trigger?.isConnected ? trigger : rowButtons.get(returnKey) || addGroup;
          next.focus();
        }
      }
      if (id === revision && currentTab === 'gateway' && data?.groups.some(group => group.running)) {
        timer = setTimeout(() => request(), 5000);
      }
    }
  }

  function render() {
    editor = node('div');
    editor.hidden = true;
    editor.setAttribute('role', 'dialog');
    editor.setAttribute('aria-modal', 'false');
    editor.addEventListener('keydown', event => {
      if (event.key === 'Escape' && !event.isComposing && !busy) {
        event.preventDefault();
        closeEditor();
      }
    });
    table = node('div', 'table-wrap');
    notice = node('p', 'hint');
    notice.setAttribute('role', 'status');
    emptyGroups = node('p', 'hint');
    emptyGroups.setAttribute('role', 'status');
    addGroup = button(uiLabel('group.addGroup'), () => { if (data) edit(); });
    addGroup.disabled = !data;
    addGroup.setAttribute('aria-haspopup', 'dialog');
    root.replaceChildren(node('div', 'card-title', node('h2', '', uiLabel('group.groupPorts')),
      addGroup,
      button(uiLabel('group.refresh'), () => { notice.textContent = ''; request(); })),
      node('p', 'hint', uiLabel('group.onlyFreshExportedProxiesAreEligibleAny')),
      editor, notice, emptyGroups, table);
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
