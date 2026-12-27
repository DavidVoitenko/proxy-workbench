(() => {
  'use strict';
  const root = document.getElementById('group-ports');
  if (!root) return;
  const path = '/api/group-ports';
  let data, timer, busy = false, editor, notice, emptyGroups, table, revision = 0;
  let addGroup, openerKey, exportButton, csvButton, lab, routerStatus;
  let labOpen = false, labSeen = false, labPending = false, labVersion = 0;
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
    if (restore) (openerKey === 'export' ? exportButton : openerKey === 'csv' ? csvButton :
      rowButtons.get(openerKey) || addGroup).focus();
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
    invalid_corporate_pac: uiLabel('group.corpPacInvalid'),
    pac_review_changed: uiLabel('group.corpPacChanged'),
    pac_backup_failed: uiLabel('group.corpPacBackupError'),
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

  function policyDecision(reply) {
    const reason = reply.reason === 'personal_only' ?
      uiLabel('trial.denied') + ' · ' + uiLabel('devExport.personal')
      : reply.rule ? uiLabel('group.policyRule', {n:reply.rule})
      : reply.reason === 'unrestricted' ? uiLabel('group.policyNone') : uiLabel('group.policyDefault');
    return uiLabel(reply.action === 'allow' ? 'group.policyAllow' : 'group.policyBlock') + ' · ' + reason;
  }

  async function editPolicy(group, pacResult) {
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
        result.textContent = policyDecision(reply);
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
        node('div', 'button-row', preview, save, apply, remove, close), result,
        ...(!group.running ? [corporatePac(group, send, current, pacResult)] : []),
        pacEditor(group, reply.policy, send, current));
      if (waiting && !pacResult && currentTab === 'gateway') (group.running ? target : code).focus();
    } catch (error) {
      if (current()) {
        closeEditor(document.activeElement === close);
        notice.textContent = [errorText(error.code), pacResult?.backup_sha256].filter(Boolean).join(' · ');
      }
    }
  }

  function corporatePac(group, send, current, saved) {
    const panel = node('details', '', node('summary', '', uiLabel('group.corpPacTitle')));
    const input = (max, accept) => {
      const field = node('input');
      field.autocomplete = 'off';
      field.spellcheck = false;
      if (accept) {
        field.type = 'file';
        field.accept = accept;
      } else field.maxLength = max;
      return field;
    };
    const source = input(null, '.pac,.dat,.txt,.js');
    const urls = input(null, '.txt');
    const pin = input(64);
    const proxy = input(512);
    proxy.placeholder = 'http://proxy.example:8080';
    const backup = input(64);
    const result = node('div');
    const status = node('p', 'hint');
    status.setAttribute('role', 'status');
    let version = 0;
    function reset() {
      version++;
      result.replaceChildren();
      status.textContent = '';
    }
    for (const control of [source, urls, proxy, pin]) {
      control.addEventListener(control.type === 'file' ? 'change' : 'input', reset);
    }
    const encode = async file => {
      if (!file?.size || file.size > 65536) throw {code:'invalid_corporate_pac'};
      const bytes = new Uint8Array(await file.arrayBuffer());
      let raw = '';
      for (const byte of bytes) raw += String.fromCharCode(byte);
      return btoa(raw);
    };
    async function change(action, fields) {
      reset();
      const reply = await request({action, id:group.id, ...fields});
      if (!current()) return;
      if (reply) await editPolicy(group, reply);
      else status.textContent = notice.textContent;
    }
    const preview = button(uiLabel('group.corpPacPreview'), async () => {
      reset();
      const seq = version;
      const live = () => seq === version && current() && currentTab === 'gateway' && panel.open;
      status.textContent = t('common.busy');
      try {
        const [pac_base64, urls_base64] = await Promise.all([encode(source.files[0]), encode(urls.files[0])]);
        if (!live()) return;
        const fields = {pac_base64, urls_base64, confirm_sha256:pin.value.trim(), approved_proxy:proxy.value.trim()};
        const review = await send('corp-pac-preview', fields);
        if (!live()) return;
        const counts = review.summary;
        status.textContent = uiLabel('group.corpPacSummary', {allowed:counts.newly_allowed,
          blocked:counts.newly_blocked, same:counts.unchanged});
        const list = node('ul');
        for (const row of review.rows) {
          list.append(node('li', '', uiLabel('group.corpPacRow', {line:row.input_line,
            pac:row.pac_rule_line ?? '—', before:policyDecision(row.previous), after:policyDecision(row)})));
        }
        const rules = node('textarea', 'mono-textarea');
        rules.readOnly = true;
        rules.rows = 5;
        rules.value = review.policy.rules.map(rule => rule.match).join('\n');
        const apply = button(uiLabel('group.corpPacApply'), () => {
          if (!live() || !confirm(uiLabel('group.corpPacConfirm', {name:group.name}))) return;
          return change('corp-pac-import', {...fields, confirm:review.confirm, expect_revision:review.current_revision});
        }, true);
        result.replaceChildren(list, field(uiLabel('group.corpPacRules', {count:review.rule_count}), rules),
          node('p', 'hint', uiLabel('group.corpPacScope')), node('div', 'button-row', apply));
      } catch (error) {
        if (live()) status.textContent = errorText(error.code);
      }
    });
    const restore = button(uiLabel('group.corpPacUndo'), () => {
      const digest = backup.value.trim().toLowerCase();
      if (!/^[a-f0-9]{64}$/.test(digest)) {
        status.textContent = uiLabel('group.corpPacBackupError');
        return;
      }
      if (current() && confirm(uiLabel('group.corpPacUndoConfirm', {name:group.name}))) {
        return change('corp-pac-restore', {confirm_backup_sha256:digest});
      }
    });
    panel.append(node('p', 'hint', uiLabel('group.corpPacIntro')),
      node('div', 'field-grid two', field(uiLabel('group.corpPacFile'), source),
        field(uiLabel('group.corpPacUrls'), urls), field(uiLabel('group.corpPacPin'), pin),
        field(uiLabel('group.corpPacProxy'), proxy)),
      node('div', 'button-row', preview), status, result,
      field(uiLabel('group.corpPacBackup'), backup), node('div', 'button-row', restore));
    if (saved) {
      panel.open = true;
      status.textContent = uiLabel(saved.restored ? 'group.corpPacRestored' : 'group.corpPacSaved');
      backup.value = saved.backup_sha256 || '';
      queueMicrotask(() => { if (current() && currentTab === 'gateway') backup.focus(); });
    }
    return panel;
  }

  const localPort = value => Number.isInteger(value) && value > 0 && value <= 65535;
  const stale = () => uiLabel('group.toolsStale');

  function pacEditor(group, saved, send, current) {
    // This is a separate client draft. Never feed direct routes into policy-set.
    const panel = node('details', '', node('summary', '', uiLabel('group.pacTitle')));
    const routeNames = new Map([
      ['block', uiLabel('group.pacBlock')], ['direct', uiLabel('group.pacDirect')],
      ['local-direct', uiLabel('group.pacLocal')]
    ]);
    const ports = new Map();
    for (const g of data.groups) {
      if (!g.running || g.host !== '127.0.0.1' || !localPort(g.port) || g.port === 9) continue;
      routeNames.set(g.id, g.name + ' · 127.0.0.1:' + g.port);
      ports.set(g.id, g.port);
    }
    const route = options(routeNames, 'block');
    const match = node('input');
    const target = node('input');
    for (const input of [match, target]) {
      input.autocomplete = 'off';
      input.spellcheck = false;
      input.addEventListener('input', reset);
    }
    match.maxLength = 256;
    target.maxLength = 4096;
    route.addEventListener('change', reset);
    const file = node('input');
    file.type = 'file';
    file.accept = '.json,application/json';
    const list = node('ol');
    const approvals = node('div');
    const result = node('p', 'hint');
    result.setAttribute('role', 'status');
    let rows = (saved?.rules || []).map(row => row.action === 'allow'
      ? {match:row.match, action:'group', group:group.id} : row);
    let version = 0, token = null;
    const checks = new Map();
    const policy = () => JSON.stringify({schema:1, rules:rows});
    const save = button(uiLabel('group.pacSave'), () => review(true), true);
    const start = button(uiLabel('group.routeStart'), () => review(true, true), true);
    const own = node('input');
    own.type = 'checkbox';
    own.autocomplete = 'off';
    own.addEventListener('change', reset);
    const direct = node('div');
    const pins = new Map();
    function reset() {
      ++version;
      token = null;
      save.disabled = start.disabled = true;
      result.textContent = '';
    }
    function live(seq) {
      return current() && currentTab === 'gateway' && version === seq && panel.open;
    }
    function drawRules() {
      reset();
      checks.clear();
      pins.clear();
      own.checked = false;
      direct.replaceChildren();
      approvals.replaceChildren();
      list.replaceChildren();
      if (!rows.length) list.append(node('li', 'hint', uiLabel('group.pacEmpty')));
      rows.forEach((row, i) => {
        const n = i + 1;
        const up = button(uiLabel('group.pacUp', {n}), () => {
          [rows[i - 1], rows[i]] = [rows[i], rows[i - 1]];
          drawRules();
        });
        up.disabled = !i;
        const remove = button(uiLabel('group.pacRemove', {n}), () => {
          rows.splice(i, 1);
          drawRules();
        });
        const label = routeNames.get(row.group || row.action);
        list.append(node('li', '', node('code', '', row.match), ' → ', label || uiLabel('group.pacStopped'),
          node('div', 'button-row', up, remove)));
        if (!label || row.action === 'block') return;
        const key = row.group ? 'approved_group' : row.action === 'direct' ? 'approved_direct' : 'approved_local';
        const value = row.group ? row.group + ':' + ports.get(row.group) : row.match;
        if (checks.has(value)) return;
        const check = node('input');
        check.type = 'checkbox';
        check.autocomplete = 'off';
        check.addEventListener('change', reset);
        checks.set(value, {check, key});
        if (!row.group) {
          if (!pins.size) direct.append(node('p', 'hint', uiLabel('group.routeDirect')));
          const pin = node('input');
          pin.autocomplete = 'off';
          pin.spellcheck = false;
          pin.maxLength = 21;
          pin.addEventListener('input', reset);
          direct.append(field(uiLabel('group.routePin', {name:value}), pin));
          pins.set(value, pin);
        }
        approvals.append(node('label', 'check-label', check, row.group ?
          uiLabel('group.pacApprove') + ' · ' + label : uiLabel('group.pacOwn') + ' · ' + value));
      });
    }
    async function validate(source, download = false) {
      reset();
      const seq = version;
      try {
        if (source.size > 131072) throw Error();
        const raw = typeof source === 'string' ? source :
          new TextDecoder('utf-8', {fatal:true}).decode(await source.arrayBuffer());
        if (!live(seq)) return;
        const reply = await send('pac-validate', {policy:raw});
        if (!live(seq)) return;
        if (download) {
          await saveAsFallback(new Blob([JSON.stringify(reply.policy, null, 2) + '\n'],
            {type:'application/json'}), 'workbench-routes.json');
        } else {
          rows = reply.policy.rules;
          match.value = '';
          route.value = 'block';
          drawRules();
        }
      } catch { if (live(seq)) result.textContent = uiLabel('group.pacInvalid'); }
    }
    const add = button(uiLabel('group.pacAdd'), () => {
      const row = {match:match.value.trim(), action:route.value};
      if (ports.has(route.value)) Object.assign(row, {action:'group', group:route.value});
      validate(JSON.stringify({schema:1, rules:[...rows, row]}));
    });
    file.addEventListener('change', () => {
      const chosen = file.files[0];
      file.value = '';
      if (chosen) validate(chosen);
    });
    async function review(exporting, routing = false) {
      const fields = {policy:policy(), target:target.value.trim(), approved_group:[],
        approved_direct:[], approved_local:[]};
      if (exporting) fields.confirm = token;
      reset();
      const seq = version;
      for (const [value, {check, key}] of checks) {
        if (!check.checked) {
          result.textContent = uiLabel('group.pacMissing');
          check.focus();
          return;
        }
        fields[key].push(value);
      }
      if (routing) {
        if (!own.checked) {
          result.textContent = uiLabel('group.pacMissing');
          own.focus();
          return;
        }
        fields.own_targets = true;
        fields.approved_address = Object.fromEntries(Array.from(pins, ([name, input]) => [name, input.value.trim()]));
      }
      result.textContent = t('common.busy');
      try {
        const action = routing ? (exporting ? 'router-start' : 'router-preview') :
          (exporting ? 'pac-export' : 'pac-preview');
        const reply = await send(action, fields);
        if (action === 'router-start') await request();
        if (!live(seq)) return;
        const d = reply.decision;
        const reason = d.rule ? uiLabel('group.policyRule', {n:d.rule}) : uiLabel('group.policyDefault');
        const via = d.group ? routeNames.get(d.group) + ' · ' + policyDecision(d.group_policy) :
          d.action === 'block' ? uiLabel('group.policyBlock') :
          uiLabel(d.reason === 'approved_local' ? 'group.pacLocal' : 'group.pacDirect');
        result.textContent = reason + ' · ' + via;
        if (d.reason === 'unapproved_port') result.textContent += ' · ' + uiLabel('group.routePortDenied');
        if (routing && exporting) {
          if (reply.confirm !== fields.confirm || !localPort(reply.router?.port)) throw Error();
          routerStatus.scrollIntoView({block:'nearest'});
        } else if (exporting) {
          if (reply.confirm !== fields.confirm || typeof reply.pac !== 'string') throw Error();
          await saveAsFallback(new Blob([reply.pac], {type:'application/x-ns-proxy-autoconfig'}),
            'workbench-routes.pac');
        } else {
          token = reply.confirm;
          if (routing) start.disabled = !token;
          else save.disabled = !token;
        }
      } catch (error) {
        if (live(seq)) result.textContent = uiLabel(error.code === 'address_approval_required'
          ? 'group.routePinError' : error.code === 'router_active' ? 'group.routeActive'
          : ['invalid_client_policy', 'invalid_target'].includes(error.code)
          ? 'group.pacInvalid' : 'group.pacChanged');
      }
    }
    panel.addEventListener('toggle', () => { if (!panel.open) reset(); });
    panel.append(node('p', 'hint', uiLabel('group.pacHint')), list,
      node('div', 'field-grid two', field(uiLabel('group.pacMatch'), match), field(uiLabel('group.pacRoute'), route)),
      node('div', 'button-row', add, button(uiLabel('group.pacJson'), () => validate(policy(), true))),
      field(uiLabel('group.pacImport'), file), node('p', 'hint', uiLabel('group.pacPrivacy')), approvals,
      field(uiLabel('group.pacTarget'), target), node('p', 'hint', uiLabel('group.pacSafety')),
      node('div', 'button-row', button(uiLabel('group.pacTest'), () => review(false)), save),
      node('h4', '', uiLabel('group.routeTitle')), node('p', 'hint', uiLabel('group.routeHint')),
      direct, node('label', 'check-label', own, uiLabel('group.routeOwn')),
      node('div', 'button-row', button(uiLabel('group.routePreview'), () => review(false, true)), start), result);
    drawRules();
    return panel;
  }

  // The writer accepts only ASCII cells without quotes, delimiters or newlines.
  // Re-read the actual download and compare each cell to the confirmed API rows.
  async function checkCsv(blob, fields, headings, separator, rows) {
    try {
      const text = await blob.text();
      if (text.length !== blob.size || !text.endsWith('\r\n')) return false;
      const lines = text.slice(0, -2).split('\r\n');
      const matches = (line, values) => {
        const cells = line.split(separator);
        return cells.length === values.length && cells.every((cell, i) => cell === values[i]);
      };
      if (headings && !matches(lines.shift(), headings)) return false;
      return lines.length === rows.length &&
        rows.every((row, i) => matches(lines[i], fields.map(key => String(row[key]))));
    } catch {
      return false;
    }
  }

  function csvSettings(refresh) {
    const names = ['host', 'port', 'scheme', 'name', 'country'];
    const choices = [['', uiLabel('group.csvOmit')], ...names.map(name => [name, name])];
    const columns = names.map((name, i) => options(choices, i < 3 ? name : ''));
    const delimiters = new Map([[',', ','], [';', ';'], ['|', '|'], ['\t', uiLabel('group.csvTab')]]);
    const delimiter = options(delimiters, ',');
    const header = node('input');
    header.type = 'checkbox';
    header.checked = true;
    const preview = node('pre');
    const sample = node('textarea', 'mono-textarea');
    sample.rows = 2;
    sample.spellcheck = false;
    sample.placeholder = 'Port;IP;Protocol';
    const file = node('input');
    file.type = 'file';
    file.accept = '.csv,.tsv,text/csv,text/tab-separated-values';
    let titles = new Map();
    let issue = '';
    const apply = button(uiLabel('group.csvApply'), () => {
      issue = applySample(sample.value);
      sample.value = '';
      refresh();
    });
    const reset = button(uiLabel('group.csvReset'), () => {
      titles.clear();
      sample.value = '';
      issue = '';
      refresh();
    });
    const template = node('details', '', node('summary', '', uiLabel('group.csvSample')),
      node('p', 'hint', uiLabel('group.csvSampleHint')), field(uiLabel('group.csvPaste'), sample),
      node('div', 'button-row', apply, reset), field(uiLabel('group.csvFile'), file));
    const panel = node('div', '', template, node('div', 'field-grid two',
      ...columns.map((select, i) => field(uiLabel('group.csvColumn', {n:i + 1}), select)),
      field(uiLabel('group.csvDelimiter'), delimiter)),
      node('label', 'check-label', header, uiLabel('group.csvHeader')), preview);
    for (const control of [...columns, delimiter, header, file, sample]) control.autocomplete = 'off';

    function validFields(fields) {
      return fields.includes('host') && fields.includes('port') && new Set(fields).size === fields.length &&
        fields.every(key => names.includes(key));
    }

    function applySample(text) {
      if (text.length > 1024 || new TextEncoder().encode(text).length > 1024) return uiLabel('group.csvSampleSize');
      const line = text.replace(/^\uFEFF/, '').replace(/\r?\n$/, '');
      if (!line || /[\r\n]/.test(line)) return uiLabel('group.csvSampleRows');
      const separators = [...delimiters.keys()].filter(key => line.includes(key));
      if (separators.length !== 1) return uiLabel('group.csvSampleDelimiter');
      // Only known column labels can be retained, even in quoted headers.
      const labels = line.split(separators[0]).map(cell => cell.replace(/^"([A-Za-z]+)"$/, '$1'));
      const fields = labels.map(label => {
        if (!/^[A-Za-z]+$/.test(label)) return '';
        const key = label.toLowerCase();
        return key === 'ip' ? 'host' : key === 'protocol' ? 'scheme' : key;
      });
      if (!validFields(fields)) return uiLabel('group.csvSampleFields');
      titles = new Map(fields.map((key, i) => [key, labels[i]]));
      columns.forEach((select, i) => { select.value = fields[i] || ''; });
      delimiter.value = separators[0];
      header.checked = true;
      return '';
    }

    sample.addEventListener('input', () => {
      issue = sample.value ? uiLabel('group.csvPending') : '';
      refresh();
    });
    file.addEventListener('change', async () => {
      const chosen = file.files[0];
      file.value = '';
      if (!chosen) return;
      panel.inert = true;
      sample.value = '';
      issue = t('common.busy');
      refresh();
      try {
        if (chosen.size > 1024) throw Error();
        const bytes = await chosen.arrayBuffer();
        const text = new TextDecoder('utf-8', {fatal:true, ignoreBOM:true}).decode(bytes);
        issue = applySample(text);
      } catch {
        issue = uiLabel('group.csvSampleSize');
      } finally {
        panel.inert = false;
        refresh();
      }
    });

    function prepare(picked, result) {
      preview.textContent = '';
      if (issue) {
        result.textContent = issue;
        return null;
      }
      const order = columns.map(select => select.value);
      const fields = order.filter(Boolean);
      const separator = delimiter.value;
      const headings = header.checked ? fields.map(key => titles.get(key) || key) : null;
      if (!delimiters.has(separator) || !validFields(fields) || fields.some((key, i) => key !== order[i])) {
        result.textContent = uiLabel('group.csvInvalid');
        return null;
      }
      if (headings) preview.textContent = headings.join(separator);
      if (fields.includes('country')) {
        const missing = picked.filter(item => !item.country);
        if (missing.length) {
          result.textContent = uiLabel('group.csvNoCountry', {ports:missing.map(item => item.selection.port).join(', ')});
          return null;
        }
      }
      result.textContent = uiLabel('group.csvCount', {n:picked.length});
      if (!picked.length || picked.length > 200) return null;
      // Only fixed ASCII tokens, numeric ports, generic aliases and two-letter
      // country codes can reach this writer. No free text or CSV metacharacters.
      const render = rows => {
        const lines = headings ? [headings.join(separator)] : [];
        for (const {port, country} of rows) {
          const values = {port, country, host:'127.0.0.1', scheme:'http', name:'Local ' + port};
          lines.push(fields.map(key => values[key]).join(separator));
        }
        return lines.join('\r\n') + '\r\n';
      };
      preview.textContent = render([{port:picked[0].selection.port, country:picked[0].country}]);
      return async rows => {
        if (rows.some((row, i) => row.country !== picked[i].country) ||
            new Set(rows.map(row => row.port)).size !== rows.length) throw Error();
        const blob = new Blob([render(rows)], {type:'text/csv;charset=utf-8'});
        return await checkCsv(blob, fields, headings, separator, rows) ? blob : null;
      };
    }
    return {panel, prepare};
  }

  async function exportGroups(csvMode = false) {
    const endpoint = '/api/browser-groups';
    const title = csvMode ? uiLabel('group.csvExport') : uiLabel('group.browserExport');
    const close = button(uiLabel('personal.close'), () => closeEditor());
    const result = node('p', 'hint', t('common.busy'));
    result.setAttribute('role', 'status');
    const view = node('section', '', node('h3', '', title), result, close);
    const current = () => currentTab === 'gateway' && editor.firstElementChild === view;
    showEditor(view, title, csvMode ? 'csv' : 'export');
    close.focus();
    try {
      const {groups} = await api(endpoint, {action:'list'});
      if (!current()) return;
      const checks = node('div', 'field-grid two');
      const list = csvMode ? node('div', '', checks) : checks;
      const items = [];
      const includeExit = node('input');
      includeExit.type = 'checkbox';
      includeExit.name = 'include_exit';
      includeExit.autocomplete = 'off';
      const csv = csvMode ? csvSettings(refresh) : null;
      const selected = () => items.filter(item => item.check.checked);
      const save = button(csv ? uiLabel('group.csvSave') : uiLabel('group.browserSave'), async () => {
        const picked = selected();
        if (!current() || !picked.length || save.disabled) return;
        const toCsv = csv?.prepare(picked, result);
        if (csv && !toCsv) return;
        const selection = picked.map(item => item.selection);
        save.disabled = list.inert = true;
        result.textContent = t('common.busy');
        try {
          const disclose = !csv && includeExit.checked;
          const payload = {action:'export', selection};
          if (disclose) payload.include_exit = true;
          const doc = await api(endpoint, payload);
          if (!current()) return;
          // Only the confirmed loopback rows may enter the downloaded file.
          if (doc.schema !== 'proxy-workbench-browser-groups/1' || Object.keys(doc).length !== 2 ||
              !Array.isArray(doc.groups) || doc.groups.length !== selection.length ||
              doc.groups.some((row, i) => row.id !== selection[i].id || row.port !== selection[i].port ||
                row.host !== '127.0.0.1' || row.name !== 'Local ' + row.port || (!disclose && row.exit_ip !== null) ||
                row.scheme !== 'http' || !/^(?:[A-Z]{2})?$/.test(row.country) || Object.keys(row).length !== 7)) {
            throw Error();
          }
          // Export only the fields displayed or derived from the selection.
          const groups = doc.groups.map(({id, name, country, host, port, scheme, exit_ip}) => {
            if (scheme !== 'http' || typeof country !== 'string' || !/^(?:[A-Z]{2})?$/.test(country)) throw Error();
            if (exit_ip !== null) {
              if (exit_ip.confirmed !== true || exit_ip.source !== 'local_measurement' ||
                  typeof exit_ip.address !== 'string' || !/^[0-9a-f:.]{2,45}$/i.test(exit_ip.address) ||
                  typeof exit_ip.measured_at !== 'string' ||
                  !/^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$/.test(exit_ip.measured_at) ||
                  !Number.isFinite(Date.parse(exit_ip.measured_at)) || Object.keys(exit_ip).length !== 4) throw Error();
            }
            return {id, name, country, host, port, scheme, exit_ip};
          });
          if (csv) {
            const blob = await toCsv(groups);
            if (!current()) return;
            if (!blob) {
              result.textContent = uiLabel('group.csvReadError');
              return;
            }
            await saveAsFallback(blob, 'workbench-group-ports.csv');
          } else {
            await saveAsFallback(new Blob([JSON.stringify({schema:doc.schema, groups}, null, 2) + '\n'],
              {type:'application/json'}), 'workbench-browser-groups.json');
          }
          if (current()) closeEditor();
        } catch {
          if (current()) result.textContent = stale();
        }
      }, true);
      save.disabled = true;
      for (const {id, port, revision, label} of groups) {
        const group = data.groups.find(g => g.id === id && g.port === port && g.host === '127.0.0.1');
        if (!group || group.name !== label || !localPort(port) || !/^[a-f0-9]{64}$/.test(revision)) throw Error();
        const check = node('input');
        check.type = 'checkbox';
        if (csv && (typeof group.country !== 'string' || !/^(?:[A-Z]{2})?$/.test(group.country))) throw Error();
        checks.append(node('label', 'check-label', check, group.name + ' · 127.0.0.1:' + port));
        items.push({check, country:group.country, selection:{id, port, revision}});
      }
      result.textContent = items.length ? uiLabel('group.browserHint') : uiLabel('group.browserNone');
      if (items.length && csv) {
        list.prepend(node('p', 'hint', uiLabel('group.csvHint')));
        list.append(csv.panel);
        csv.prepare([], result);
      } else if (items.length) {
        list.append(node('label', 'check-label', includeExit, uiLabel('group.browserExit')));
      }
      function refresh() {
        if (!current() || list.inert) return;
        save.disabled = csv ? !csv.prepare(selected(), result) : !selected().length;
      }
      list.addEventListener('change', refresh);
      const waiting = document.activeElement === close;
      view.replaceChildren(node('h3', '', title), ...(csv ? [list, result] : [result, list]),
        node('div', 'button-row', save, close));
      if (waiting) (items[0]?.check || close).focus();
    } catch {
      if (current()) result.textContent = stale();
    }
  }

  function networkLab() {
    const endpoint = '/api/group-network-lab';
    const profiles = new Map([
      ['3g', '3G'], ['poor-wifi', uiLabel('group.labWifi')],
      ['slow-response', uiLabel('group.labSlow')], ['mid-stream-drop', uiLabel('group.labDrop')],
      ['stream-stalls', uiLabel('group.labStreamStalls')],
      ['recover-after-failures', uiLabel('group.labRecover')], ['periodic-outage', uiLabel('group.labOutage')],
      ['custom', uiLabel('netPreset.custom')],
    ]);
    const info = node('p', 'hint');
    info.setAttribute('role', 'status');
    const group = node('select');
    const profile = options(profiles, '3g');
    const change = button(uiLabel('group.labStart'), () => run(false), true);
    const stop = button(uiLabel('group.labStop'), () => run(true));
    const preview = node('p', 'hint');
    const custom = node('div', 'field-grid two');
    const inputs = new Map();
    for (const [name, label, initial, max] of [
      ['delay_ms', uiLabel('netPreset.delay'), 80, 10000],
      ['shared_rate_kib_s', uiLabel('netPreset.rate'), 256, 1048576],
      ['loss_percent', uiLabel('netPreset.loss'), 10, 100],
      ['disconnect_after_bytes', uiLabel('netPreset.cut'), 0, Number.MAX_SAFE_INTEGER],
    ]) {
      const input = node('input');
      Object.assign(input, {name, type:'number', value:initial, required:true, min:0, max, step:1, autocomplete:'off'});
      input.addEventListener('input', enable);
      inputs.set(name, input);
      custom.append(field(label, input));
    }
    const udp = button(uiLabel('netPreset.udp'), checkUdp);
    const report = node('p', 'hint');
    report.setAttribute('role', 'status');
    const udpPanel = node('div', '', node('p', 'hint', uiLabel('netPreset.udpHint')), udp, report);
    const controls = node('section', '', node('p', 'hint', uiLabel('group.labHint')),
      node('div', 'field-grid two', field(uiLabel('group.group'), group), field(uiLabel('group.labProfile'), profile)),
      custom, preview, node('p', 'hint', uiLabel('netPreset.lossHint')),
      node('div', 'button-row', change, stop), udpPanel);
    controls.hidden = !labOpen;
    const toggle = button(uiLabel('group.lab'), () => {
      labSeen = true;
      labOpen = !labOpen;
      controls.hidden = !labOpen;
      toggle.setAttribute('aria-expanded', String(labOpen));
      if (labOpen) refresh();
    });
    toggle.setAttribute('aria-expanded', String(labOpen));
    let choices = [], session = null, ready = false, presets = new Map(), udpBusy = false;
    function customSettings() {
      return Object.fromEntries(Array.from(inputs, ([key, input]) => [key, input.valueAsNumber]));
    }
    function describe(s) {
      if (!s) return '';
      const items = [];
      if (s.delay_ms) items.push(uiLabel('netPreset.latency', {min:s.delay_ms, max:s.delay_ms + s.jitter_ms}));
      if (s.shared_rate_kib_s) items.push(uiLabel('netPreset.shared', {n:s.shared_rate_kib_s}));
      else if (s.rate_kib_s) items.push(uiLabel('netPreset.perDirection', {n:s.rate_kib_s}));
      if (s.loss_percent) items.push(uiLabel('netPreset.pauses', {n:s.loss_percent}));
      if (s.disconnect_after_bytes) items.push(s.disconnect_connections === 1
        ? uiLabel('netPreset.cutFirst', {n:s.disconnect_after_bytes})
        : uiLabel('netPreset.cutEvery', {n:s.disconnect_after_bytes}));
      if (s.fail_first_connections) items.push(uiLabel('netPreset.initial', {n:s.fail_first_connections}));
      if (s.outage_cycle && s.outage_cycle !== '0:0') {
        const [period, count] = s.outage_cycle.split(':');
        items.push(uiLabel('netPreset.cycle', {count, period}));
      }
      if (s.stall_ms) items.push(uiLabel('netPreset.stall', {ms:s.stall_ms, jitter:s.stream_jitter_ms}));
      return items.join(' · ');
    }
    function enable() {
      const allowed = ready && !labPending;
      group.disabled = profile.disabled = !allowed || !choices.length;
      stop.disabled = !allowed || !session;
      const manual = profile.value === 'custom';
      custom.hidden = !manual;
      for (const input of inputs.values()) input.disabled = !manual || profile.disabled;
      const values = customSettings();
      const valid = !manual || (Array.from(inputs.values()).every(input => input.validity.valid) &&
        Object.values(values).some(n => n > 0));
      const same = !!session && session.group_id === group.value && session.profile === profile.value &&
        (!manual || Object.entries(values).every(([key, n]) => session.settings[key] === n));
      preview.textContent = manual ? (valid ? uiLabel('netPreset.zero') : uiLabel('netPreset.invalid'))
        : same ? '' : describe(presets.get(profile.value));
      preview.hidden = !preview.textContent;
      change.disabled = group.disabled || !group.value || !valid || same;
      udpPanel.hidden = !session?.settings?.loss_percent;
      udp.disabled = !allowed || udpBusy || udpPanel.hidden;
    }
    group.addEventListener('change', enable);
    profile.addEventListener('change', enable);
    enable();
    function parse(reply) {
      const active = reply.session;
      if (!Array.isArray(reply.groups) || typeof reply.running !== 'boolean' || reply.running !== !!active ||
          (active && (active.host !== '127.0.0.1' || !localPort(active.listen_port) ||
            !localPort(active.group_port) || !/^[a-f0-9]{32}$/.test(active.binding) || !profiles.has(active.profile)))) {
        throw Error();
      }
      return {active, available:reply.groups.filter(g => g.running && g.selectable &&
        g.host === '127.0.0.1' && localPort(g.port) && /^[a-f0-9]{32}$/.test(g.binding))};
    }
    function display(reply) {
      const {active, available} = parse(reply);
      presets = new Map((reply.profiles || []).map(p => [p.id, p.settings]));
      const changed = active?.binding !== session?.binding;
      const selected = choices.find(g => g.id === group.value);
      if (changed) report.textContent = '';
      if (changed && active) profile.value = active.profile;
      if (changed && active?.profile === 'custom') {
        for (const [key, input] of inputs) input.value = active.settings[key];
      }
      if (changed || JSON.stringify(choices) !== JSON.stringify(available)) {
        group.replaceChildren(...available.map(g => new Option(g.name + ' · ' + g.port, g.id)));
        if (changed && active) group.value = active.group_id;
        else if (selected) {
          const same = available.some(g => g.id === selected.id && g.port === selected.port &&
            g.binding === selected.binding);
          // A poll must not silently retarget an action after a group restart.
          if (same) group.value = selected.id;
          else if (ready) group.selectedIndex = -1;
        }
      }
      session = active;
      choices = available;
      ready = true;
      change.textContent = active ? uiLabel('group.labSwitch') : uiLabel('group.labStart');
      const reason = reply.last_summary?.stop_reason;
      const status = active
        ? [uiLabel('group.on'), '127.0.0.1:' + active.listen_port, profiles.get(active.profile),
          uiLabel('group.group') + ' · ' + active.group_port]
        : [uiLabel('group.off'), reason && reason !== 'manual' && uiLabel('group.labStopped'),
          !choices.length && uiLabel('group.labNone')];
      if (active?.settings) {
        status.push(describe(active.settings));
        const counts = active.counters;
        if (counts) {
          status.push(uiLabel('netPreset.counters', {cut:counts.connections_cut_planned,
            reset:counts.connections_reset_planned}));
          if (active.settings.loss_percent) status.push(uiLabel('netPreset.total', {
            n:counts.tcp_recovery_pauses, ms:counts.tcp_recovery_ms}));
        }
      }
      if (active?.profile === 'stream-stalls') {
        const {stream_stalls:stalls, stream_stall_ms:pause, stream_jitter_ms:jitter} = active.counters || {};
        if ([stalls,pause,jitter].every(n => Number.isSafeInteger(n) && n >= 0)) {
          status.push(uiLabel('group.labStalls') + ' ' + stalls + ' (' + pause + ' ms)',
            uiLabel('group.labJitter') + ' ' + jitter + ' ms');
        }
      }
      const message = [uiLabel('group.lab'), ...status].filter(Boolean).join(' · ');
      if (info.textContent !== message) info.textContent = message;
      enable();
    }
    function fail() {
      info.textContent = stale();
      ready = false;
      enable();
    }
    const current = version => version === labVersion && currentTab === 'gateway' && root.contains(info);
    async function refresh() {
      if (!labSeen || labPending || currentTab !== 'gateway') return;
      const version = ++labVersion;
      if (!ready) info.textContent = t('common.busy');
      try {
        const reply = await api(endpoint, {action:'status'});
        if (current(version)) display(reply);
      } catch {
        if (current(version)) fail();
      }
    }
    async function checkUdp() {
      if (udp.disabled || !session || currentTab !== 'gateway') return;
      const binding = session.binding;
      const relevant = () => root.contains(info) && currentTab === 'gateway' && session?.binding === binding;
      udpBusy = true;
      report.textContent = t('common.busy');
      enable();
      try {
        const result = await api(endpoint, {action:'udp-check', expected_session:binding, expected_port:session.listen_port});
        if (relevant()) report.textContent = uiLabel('netPreset.result', {n:result.datagrams,
          lost:result.intentional_losses, planned:result.planned_losses,
          received:result.delivered, errors:result.unexpected_failures});
      } catch {
        if (relevant()) report.textContent = stale();
      } finally {
        udpBusy = false;
        if (session?.binding === binding && !relevant()) report.textContent = '';
        enable();
      }
    }
    async function run(stopping) {
      if (labPending || !ready || !root.contains(info) || currentTab !== 'gateway' ||
          (stopping ? stop.disabled : change.disabled)) return;
      const version = ++labVersion;
      const selected = choices.find(g => g.id === group.value);
      labPending = true;
      enable();
      try {
        // Recheck both identities. Never send a command for a replacement
        // listener or a different test that happened to reuse the same port.
        const {active, available} = parse(await api(endpoint, {action:'status'}));
        if (!current(version)) return;
        if (active?.binding !== session?.binding || active?.listen_port !== session?.listen_port) throw Error();
        const payload = {action:stopping ? 'stop' : active ? 'switch' : 'start'};
        if (active) payload.expected_session = active.binding;
        if (stopping) {
          payload.expected_port = active.listen_port;
        } else {
          const target = available.find(g => g.id === selected.id && g.port === selected.port &&
            g.binding === selected.binding);
          if (!target) throw Error();
          Object.assign(payload, {group_id:target.id, profile:profile.value,
            expected_port:target.port, expected_binding:target.binding});
          if (profile.value === 'custom') payload.settings = customSettings();
        }
        const reply = await api(endpoint, payload);
        if (current(version)) display(reply);
      } catch {
        if (current(version)) fail();
      } finally {
        labPending = false;
        if (current(version)) enable();
        else lab.refresh();
      }
    }
    return {toggle, info, controls, refresh};
  }

  // Keep the editor and its focus intact when the live readings expire.
  const targetSummaries = [];
  function clearTargetSummaries() {
    for (const summary of targetSummaries) summary.replaceChildren();
    targetSummaries.length = 0;
  }

  function trafficCell(group, budget) {
    if (currentTab !== 'gateway' || !group.running || !group.dns_diagnostics) return budget;
    const {hostname, ipv4, ipv6} = group.dns_diagnostics;
    if (![hostname, ipv4, ipv6].every(n => Number.isSafeInteger(n) && n >= 0)) return budget;
    const summary = node('div', 'hint', uiLabel('traffic.targetKind'), ' · ',
      uiLabel('traffic.hostnames') + ' ' + hostname, ' · IPv4 ' + ipv4, ' · IPv6 ' + ipv6);
    if (ipv4 || ipv6) summary.append(node('div', '', uiLabel('traffic.clientDns')));
    targetSummaries.push(summary);
    return node('div', '', budget, summary);
  }

  function drawRouter() {
    const active = data.router;
    if (!active || active.host !== '127.0.0.1' || !localPort(active.port) || !/^[a-f0-9]{32}$/.test(active.session)) {
      routerStatus.replaceChildren();
      routerStatus.hidden = true;
      delete routerStatus.dataset.session;
      return;
    }
    if (routerStatus.dataset.session === active.session) return;
    routerStatus.dataset.session = active.session;
    routerStatus.hidden = false;
    const stop = button(uiLabel('group.routeStop'), async () => {
      stop.disabled = true;
      try {
        await api(path, {action:'router-stop', session:active.session});
      } catch {
        notice.textContent = stale();
      } finally {
        stop.disabled = false;
        request();
      }
    });
    routerStatus.replaceChildren(node('code', '', '127.0.0.1:' + active.port), uiLabel('group.routeActive'), stop);
  }

  function draw() {
    drawRouter();
    addGroup.disabled = exportButton.disabled = csvButton.disabled = false;
    lab.refresh();
    const focused = table.contains(document.activeElement) && document.activeElement.dataset.groupAction;
    rowButtons.clear();
    targetSummaries.length = 0;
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
        filters.join(' · ') || uiLabel('group.currentExport'), available, trafficCell(group, traffic), actions]);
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
        clearTargetSummaries();
        notice.textContent = errorText();
        return;
      }
      data = next;
      if (['save','delete','policy-set','policy-clear'].includes(payload?.action)) closeEditor(false);
      draw();
      return next.pac_result;
    } catch (error) {
      if (id !== revision) return;
      clearTargetSummaries();
      notice.textContent = (payload?.action === 'save' && error.code === 'invalid_target')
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
      if (!document.hidden && id === revision && currentTab === 'gateway' && data?.groups.some(group => group.running)) {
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
    exportButton = button(uiLabel('group.browserExport'), () => exportGroups());
    csvButton = button(uiLabel('group.csvExport'), () => exportGroups(true));
    csvButton.disabled = !data;
    csvButton.setAttribute('aria-haspopup', 'dialog');
    exportButton.disabled = !data;
    exportButton.setAttribute('aria-haspopup', 'dialog');
    const antidetect = button(uiLabel('antidetect.open'), () => window.PWBAntidetect.open({source:'groups'}));
    antidetect.id = 'groups-antidetect';
    antidetect.setAttribute('aria-haspopup', 'dialog');
    openerKey = null;
    lab = networkLab();
    routerStatus = node('div', 'button-row');
    routerStatus.hidden = true;
    root.replaceChildren(node('div', 'card-title', node('h2', '', uiLabel('group.groupPorts')),
      addGroup,
      button(uiLabel('group.refresh'), async () => {
        notice.textContent = '';
        const view = editor.firstElementChild;
        await request();
        if (['export', 'csv'].includes(openerKey) && editor.firstElementChild === view && currentTab === 'gateway') {
          exportGroups(openerKey === 'csv');
        }
      })),
      node('p', 'hint', uiLabel('group.onlyFreshExportedProxiesAreEligibleAny')),
      routerStatus, editor, notice, emptyGroups, node('div', 'button-row', exportButton, csvButton, antidetect, lab.toggle),
      lab.info, lab.controls, table);
    if (data) draw();
    if (currentTab === 'gateway') request();
  }
  document.addEventListener('pwb:language', render);
  document.addEventListener('visibilitychange', () => {
    if (document.hidden) clearTimeout(timer);
    else if (currentTab === 'gateway' && data?.groups.some(group => group.running)) request();
  });
  document.addEventListener('pwb:tab', () => {
    clearTimeout(timer);
    if (currentTab === 'gateway') request();
    else {
      ++labVersion;
      clearTargetSummaries();
      if (['export', 'csv'].includes(openerKey)) closeEditor(false);
    }
  });
  render();
})();
