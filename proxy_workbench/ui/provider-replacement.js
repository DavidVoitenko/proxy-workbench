(() => {
  'use strict';
  const label = (name, values) => uiLabel('replaceDesk.' + name, values);
  const providers = {webshare:'Webshare', proxycheap:'Proxy-Cheap', proxyseller:'Proxy-Seller'};
  const hint = key => node('p', 'hint', label(key));
  const field = (title, input) => node('label', '', node('span', '', title), input);
  const utc = at => new Date(at * 1000).toISOString().slice(0, 19).replace('T', ' ');

  function node(tag, className = '', ...children) {
    const element = document.createElement(tag);
    element.className = className;
    element.append(...children);
    return element;
  }
  function button(key, action) {
    const control = node('button', 'button light', label(key));
    control.type = 'button';
    control.addEventListener('click', action);
    return control;
  }
  function input(type) {
    const control = node('input');
    control.type = type;
    control.autocomplete = 'off';
    if (type !== 'checkbox') control.required = true;
    if (type === 'number') {
      control.min = '0';
      control.max = '1000000';
    }
    return control;
  }

  function errorKey(code, online) {
    switch (code) {
      case 'period_conflict': case 'outside_period': case 'invalid_policy': case 'duplicate_decision': return code;
      case 'literal_address_required': case 'duplicate_address': return 'address';
      case 'account_unavailable': case 'ownership_conflict': case 'vault_unavailable':
      case 'provider_denied': case 'inventory_conflict': return 'account';
      case 'revision_conflict': case 'not_eligible': case 'refusal_required': return 'stale';
      case 'plan_conflict': case 'provider_limit': return 'checkPlan';
      case 'provider_rate': case 'check_cooldown': return 'pause';
      default: return online ? 'unknown' : 'failed';
    }
  }

  function table(titles, body) {
    return node('div', 'table-wrap', node('table', 'imp-table',
      node('thead', '', node('tr', '', ...titles.map(title => node('th', '', title)))), body));
  }

  function showFollow(results, report, address) {
    const sync = report.last_sync == null ? '—' : utc(report.last_sync);
    results.append(node('p', '', label('followBudget', {...report, sync})),
      node('p', '', label('followCounts', report.counts)), hint('followNote'));
    if (!report.rows.length) return results.append(hint('noRecords'));
    const body = node('tbody');
    const titles = [address ? uiLabel('personal.address') : label('requestCode'),
      label('recordedAt'), label('result'), label('reason')];
    if (!address) titles.push(label('failures'), label('times'));
    for (const row of report.rows) {
      const identifier = address ? (row.item == null ? '—' : address(row.item)) : row.code;
      const line = node('tr', '', node('td', 'mono', identifier), node('td', '', utc(row.recorded_at)),
        node('td', '', label('follow.' + row.state)), node('td', '', label('reason.' + row.reason)));
      if (!address) line.append(node('td', '', String(row.failures)),
        node('td', '', utc(row.first_at) + ' – ' + utc(row.last_at)));
      body.append(line);
    }
    results.append(table(titles, body));
  }

  function archivePanel(area, status, run) {
    area.append(node('h3', '', label('archive')), hint('archiveHint'));
    run(() => api('/api/personal/provider-replacement', {action:'list-periods'}), ({periods}) => {
      if (!periods.length) return area.append(hint('archiveEmpty'));
      const select = node('select'), results = node('div');
      for (const period of periods) {
        select.append(new Option(providers[period.source] + ' · ' + period.period_start + ' – ' + period.period_end));
      }
      select.addEventListener('change', () => results.replaceChildren());
      const check = button('archiveOpen', () => {
        results.replaceChildren();
        const {source, period_start, period_end} = periods[select.selectedIndex];
        run(() => api('/api/personal/provider-replacement', {action:'archive', source, period_start, period_end}),
          report => showFollow(results, report));
      });
      area.append(field(label('archivePeriod'), select), check, results);
    });
  }

  function panel(area, status, run, active, openPanel) {
    area.append(node('h3', '', label('open')), hint('scope'), button('archive', () => openPanel(archivePanel)));
    run(() => api('/api/personal/list', {}), ({items}) => {
      const rows = items.filter(row => row.storage === 'system' &&
        !['unavailable', 'expired', 'delete_pending'].includes(row.status) &&
        /^(?:https?|socks5h?):\/\/(?:[a-z0-9.-]+|\[[a-f0-9:]+\]):\d+$/i.test(row.proxy));
      const source = node('select');
      for (const [id, name] of Object.entries(providers)) {
        if (rows.some(row => row.managed_by === name)) source.append(new Option(name, id));
      }
      const profiles = new Map();
      for (const row of rows) {
        for (const site of row.history?.sites || []) profiles.set(site.profile_id, site.origin);
      }
      if (!source.value || rows.length < 2 || !profiles.size) {
        area.append(hint('empty'));
        return;
      }
      const form = node('div');
      area.append(field(uiLabel('personal.provider'), source), form);
      source.addEventListener('change', build);
      build();

      function build() {
        status.textContent = '';
        const choices = node('div', 'field-grid two');
        const entries = rows.map(row => {
          const role = node('select');
          const roles = ['skip', 'control'];
          if (row.managed_by === providers[source.value]) roles.push('fixed', 'prior');
          for (const key of roles) role.append(new Option(label(key), key));
          choices.append(field(row.proxy, role));
          return {role, id:row.id, revision:row.revision, proxy:row.proxy};
        });
        const services = node('div', 'field-grid two');
        const checks = Array.from(profiles, ([id, origin]) => {
          const check = input('checkbox');
          services.append(node('label', 'check-label', check, node('span', '', origin + ' · ' + id.slice(0, 8))));
          return {check, id};
        });
        const start = input('date'), end = input('date'), limit = input('number'), used = input('number');
        used.value = '0';
        const policyFields = node('div', '', hint('rules'), node('h4', '', label('role')), choices,
          node('h4', '', label('profiles')), services, hint('period'),
          node('div', 'field-grid two', field(label('start'), start), field(label('end'), end),
            field(label('limit'), limit), field(label('used'), used)));
        const results = node('div');
        const message = node('p', 'hint');
        message.setAttribute('role', 'status');
        const addresses = new Map(entries.map(entry => [entry.id, entry.proxy]));
        function review(action) {
          if (![start, end, limit, used].every(control => control.reportValidity())) return;
          const refs = roles => entries.filter(entry => roles.includes(entry.role.value))
            .map(({id, revision}) => ({id, revision}));
          const policy = {schema:'provider-replacement-policy/1', source:source.value,
            static:refs(['fixed','prior']), controls:refs(['control']),
            owned_profiles:checks.filter(({check}) => check.checked).map(({id}) => id),
            period_start:start.value, period_end:end.value, limit:limit.valueAsNumber, prior_used:used.valueAsNumber,
            already_submitted:refs(['prior']).map(entry => entry.id)};
          return submit({action, policy});
        }
        const preview = button('preview', () => review('preview'));
        const follow = button('follow', () => review('follow-up'));
        form.replaceChildren(policyFields, hint('followHint'), preview, follow, message, results);
        let version = 0;
        function invalidate() {
          ++version;
          results.replaceChildren();
          message.textContent = '';
        }
        policyFields.addEventListener('input', invalidate);
        policyFields.addEventListener('change', invalidate);

        async function submit(request) {
          if (!active() || preview.disabled || !form.contains(preview)) return;
          invalidate();
          const ticket = version;
          const online = request.action === 'webshare-preview';
          preview.disabled = follow.disabled = true;
          policyFields.inert = source.disabled = true;
          message.textContent = uiLabel('personal.working');
          try {
            const report = await api('/api/personal/provider-replacement', request, {timeoutMs: online ? 45000 : 30000});
            if (!active() || version !== ticket || !form.contains(preview)) return;
            message.textContent = report.recorded ? label('saved') : '';
            if (report.recorded?.code) message.textContent += ' ' + label('savedCode', report.recorded);
            if (online) {
              const proxy = addresses.get(request.policy.static[request.item - 1].id);
              const outcome = report.state === 'validated' ? 'validated' : 'declined';
              message.textContent = label(outcome, {proxy, plan:request.plan_id}) +
                (report.cached ? ' ' + label('cached') : '');
              return;
            }
            if (request.action === 'follow-up') {
              return showFollow(results, report, item => addresses.get(request.policy.static[item - 1].id));
            }
            show(report, request.policy, ticket);
          } catch (error) {
            if (active() && version === ticket) message.textContent = label(errorKey(error?.code, online));
          } finally {
            preview.disabled = follow.disabled = policyFields.inert = source.disabled = false;
          }
        }

        function show(report, policy, ticket) {
          const body = node('tbody');
          const titles = [uiLabel('personal.address'), label('result'), label('failures'), label('times'), label('actions')];
          results.append(node('p', '', label('budget', report)), hint('evidence'));
          // Decimal text preserves Webshare IDs beyond Number.MAX_SAFE_INTEGER.
          const plan = input('text');
          plan.inputMode = 'numeric';
          if (policy.source === 'webshare' && report.rows.some(row => row.webshare_eligible)) {
            results.append(hint('onlineHint'), field(label('plan'), plan));
          }
          for (const row of report.rows) {
            const proxy = addresses.get(policy.static[row.item - 1].id);
            const actions = node('td');
            if (row.state === 'review') {
              if (policy.source === 'webshare' && row.webshare_eligible) {
                actions.append(button('online', () => {
                  if (!active() || ticket !== version) return;
                  const value = plan.value;
                  if (!/^[1-9][0-9]{0,18}$/.test(value) || (value.length === 19 && value > '9223372036854775807')) {
                    message.textContent = label('badPlan');
                    plan.focus();
                    return;
                  }
                  const revision = report.revision;
                  if (!confirm(label('approve', {proxy, plan:value, revision}))) return;
                  return submit({action:'webshare-preview', policy, plan_id:value, item:row.item, revision,
                    dry_run:true, confirm:true});
                }));
              }
              for (const decision of ['kept','submitted']) {
                actions.append(button(decision, () => {
                  if (!active() || ticket !== version ||
                      !confirm(label(decision === 'kept' ? 'confirmKept' : 'confirmSubmitted', {proxy}))) return;
                  return submit({action:'record', policy, decision, item:row.item, revision:report.revision, confirm:true});
                }));
              }
            }
            body.append(node('tr', '', node('td', 'mono', proxy), node('td', '', label('state.' + row.state)),
              node('td', '', String(row.failures)), node('td', '', row.first_at == null ? '—' :
                utc(row.first_at) + ' – ' + utc(row.last_at)), actions));
          }
          results.append(table(titles, body));
        }
      }
    });
  }

  window.pwbProviderReplacement = (toolbar, openPanel) => {
    toolbar.append(button('open', () => openPanel((...args) => panel(...args, openPanel))));
  };
})();
