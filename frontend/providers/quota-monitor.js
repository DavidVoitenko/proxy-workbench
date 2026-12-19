  const quotaText = (key, values) => uiLabel('quotaWatch.' + key, values);
  const quotaRead = payload => api('/api/provider-ledger', payload);
  const quotaStores = {session:'provider.thisSession', system:'provider.systemPasswordStore', file:'personal.encryptedFile'};
  const quotaBanner = el('div');
  quotaBanner.hidden = true;
  quotaBanner.setAttribute('aria-live', 'polite');
  (document.getElementById('personal-proxies') || root).before(quotaBanner);
  let noticeVersion = 0, noticeTimer, noticeSignature;
  function hideQuotaAlerts() {
    noticeVersion++;
    clearTimeout(noticeTimer);
    noticeSignature = null;
    quotaBanner.hidden = true;
    quotaBanner.replaceChildren();
  }
  async function quotaAlerts() {
    if (document.hidden || currentTab !== 'sources') { hideQuotaAlerts(); return; }
    const id = ++noticeVersion;
    clearTimeout(noticeTimer);
    try {
      const {alerts} = await quotaRead({action:'quota-alerts'});
      if (id !== noticeVersion || !Array.isArray(alerts)) return;
      const signature = JSON.stringify([lang, alerts]);
      if (signature === noticeSignature) return;
      noticeSignature = signature;
      quotaBanner.replaceChildren();
      for (const item of alerts) {
        if (!Object.hasOwn(quotaStores, item.storage) || !Number.isSafeInteger(item.count) || item.count <= 0) continue;
        const title = uiLabel(quotaStores[item.storage]) + ' · ' + quotaText('active', {count:item.count});
        quotaBanner.append(button(title, () => {
          quotaWatch(item.storage);
          root.scrollIntoView({block:'start'});
        }));
      }
      quotaBanner.hidden = !quotaBanner.childElementCount;
    } catch {
      if (id === noticeVersion) {
        quotaBanner.hidden = true;
        noticeSignature = null;
      }
    } finally {
      if (id === noticeVersion) noticeTimer = setTimeout(quotaAlerts, 60000);
    }
  }
  for (const event of ['pwb:tab','pwb:personal-change','pwb:provider-change','visibilitychange']) {
    document.addEventListener(event, quotaAlerts);
  }
  for (const event of ['pwb:vault-change','pwb:language']) {
    document.addEventListener(event, () => { hideQuotaAlerts(); quotaAlerts(); });
  }
  window.addEventListener('pagehide', hideQuotaAlerts);
  noticeTimer = setTimeout(quotaAlerts, 0);

  // Only a local comparison against one quota-watch snapshot. Changes
  // invalidate even a response still in flight. Never fetch while typing.
  let quotaRevision = 0;
  for (const event of ['pwb:personal-change','pwb:provider-change','pwb:private-port-changed']) {
    document.addEventListener(event, () => {
      quotaRevision++;
      root.querySelector('[name="quota-session-gb"]')?.dispatchEvent(new Event('input'));
    });
  }
  const quotaAmount = n => Number.isSafeInteger(n) && n >= 0 ? gb(n) + ' GB' : '—';

  function sessionPlan(data, revision) {
    const plan = el('section'), controls = el('div'), provider = el('select'), volume = el('input');
    const results = el('div'), note = hint('');
    controls.className = 'field-grid two';
    volume.name = 'quota-session-gb';
    volume.autocomplete = 'off';
    volume.inputMode = 'decimal';
    for (const group of data.groups) provider.add(new Option(group.provider));
    for (const [title, field] of [[uiLabel('personal.provider'), provider], [quotaText('sessionGB'), volume]]) {
      const row = el('label');
      row.append(el('span', title), field);
      controls.append(row);
    }
    results.setAttribute('aria-live', 'polite');
    plan.append(el('h3', quotaText('plan')), controls, note, results);

    // Expire at UTC or local midnight (window or access date change),
    // or after ten minutes, whichever comes first.
    const issued = data.as_of * 1000;
    const until = Math.min(issued + 600000, new Date(issued).setHours(24,0,0,0),
      new Date(issued).setUTCHours(24,0,0,0));
    function expire() {
      volume.disabled = provider.disabled = true;
      results.textContent = quotaText('planStale');
    }
    function confirmed(m) {
      return ['low','predicted','exhausted','within_limit','insufficient'].includes(m.state) &&
        [m.limit_bytes, m.used_bytes, m.remaining_bytes].every(n => Number.isSafeInteger(n) && n >= 0) &&
        m.remaining_bytes === Math.max(0, m.limit_bytes - m.used_bytes) &&
        (m.state === 'exhausted') === (m.remaining_bytes === 0) &&
        (m.scope === 'lifetime' ? m.period === 'total' && m.reset_at === null :
          ['shared','individual'].includes(m.scope) && ['day','month'].includes(m.period) &&
          validDeadline(m.reset_at) && m.reset_at * 1000 >= until);
    }
    const scopes = subset => subset.map(m => quotaText(m.scope)).join(' + ');
    function calculate() {
      const now = Date.now();
      if (revision !== quotaRevision || !(issued <= now && now < until)) return expire();
      const group = data.groups[provider.selectedIndex];
      const shared = group.shared;
      note.textContent = shared ? quotaText('planNote') : uiLabel('allowance.paymentUnknown');
      const requested = bytes(volume.value);
      volume.setAttribute('aria-invalid', String(!!volume.value && !requested));
      results.replaceChildren();
      if (!requested) {
        if (volume.value) results.textContent = quotaText('planInvalid');
        return;
      }
      const busy = shared && group.accounts.some(item => item.running);
      results.append(el('strong', shared ? quotaText('shared') + ' · ' +
        (confirmed(shared) ? quotaAmount(shared.remaining_bytes) : quotaText('unconfirmed')) :
        uiLabel('allowance.disabled')));
      const list = el('ul');
      for (const item of group.accounts) {
        const row = el('li');
        row.append(el('strong', 'personal-' + item.entry_code));
        const meters = shared ? [shared, ...item.meters] : item.meters;
        const pending = meters.filter(m => !confirmed(m));
        const detail = [];
        if (item.expired) detail.push(quotaText('expired') + ' ' + item.expires);
        if (pending.length) detail.push(quotaText('unconfirmed') + ' · ' + scopes(pending));
        if (busy || item.running) detail.push(quotaText('planBusy'));
        if (!meters.length) detail.push(quotaText('no_limit'));
        if (!detail.length) {
          const left = Math.min(...meters.map(m => m.remaining_bytes));
          const first = meters.filter(m => m.remaining_bytes === left);
          detail.push(quotaText('planFirst', {amount:quotaAmount(left)}), scopes(first),
            quotaText(left >= requested ? 'planFits' : 'planShort', {amount:quotaAmount(Math.abs(left - requested))}));
        }
        row.append(' · ' + detail.join(' · '));
        list.append(row);
      }
      results.append(list);
    }
    provider.onchange = volume.oninput = calculate;
    calculate();
    if (!volume.disabled) pauseTimer = setTimeout(expire, until - Date.now());
    return plan;
  }

  function quotaWatch(initial = 'session') {
    const current = ++turn;
    discard();
    const bar = el('div'), fields = el('form'), table = el('div'), status = hint('');
    const store = el('select'), enabled = el('input');
    let sequence = 0, writing = false;
    for (const [key, name] of Object.entries(quotaStores)) store.add(new Option(uiLabel(name),key));
    store.value = initial;
    enabled.type = 'checkbox';
    function number(max) {
      const input = el('input');
      input.type = 'number';
      input.min = input.step = '1';
      input.max = String(max);
      input.required = true;
      return input;
    }
    const percent = number(99), hours = number(744), days = number(90);
    const refresh = button(uiLabel('traffic.refresh'), () => load());
    bar.className = 'card-title';
    bar.append(el('h2', quotaText('title')), refresh, button(uiLabel('personal.close'), reset));
    status.setAttribute('role','status');
    fields.className = 'field-grid two';
    fields.append(label(quotaText('enabled'), enabled), label(quotaText('percent'), percent),
      label(quotaText('hours'), hours), label(uiLabel('allowance.historyDays'), days),
      button(quotaText('save'), () => fields.requestSubmit()));
    root.replaceChildren(bar, hint(quotaText('scope')), label(uiLabel('provider.storage'), store),
      fields, status, hint(quotaText('note')), table);
    const stamp = at => new Date(at * 1000).toISOString().slice(0,19).replace('T',' ') + ' UTC';
    const meter = (m, provider, item) => {
      const block = el('div');
      const title = quotaText(m.scope) + ' · ' + quotaText(m.state);
      block.append(el(m.alert ? 'strong' : 'span', title));
      const detail = [uiLabel('allowance.used') + ' ' + quotaAmount(m.used_bytes) + ' / ' + quotaAmount(m.limit_bytes),
        uiLabel('allowance.remaining') + ' ' + quotaAmount(m.remaining_bytes)];
      if (m.reset_at) detail.push(uiLabel('allowance.resets') + ' ' + stamp(m.reset_at));
      if (m.daily_bytes != null) detail.push(uiLabel('allowance.dailyUsage') + ' ' + quotaAmount(m.daily_bytes));
      if (m.projected_bytes != null) detail.push(uiLabel('allowance.atReset') + ' ' + quotaAmount(m.projected_bytes));
      if (m.excess_bytes) detail.push(uiLabel('allowance.excess') + ' ' + quotaAmount(m.excess_bytes));
      if (m.exhaust_at) detail.push(uiLabel('allowance.runsOut') + ' ' + stamp(m.exhaust_at));
      if (m.missing_days) detail.push(uiLabel('allowance.missingDays', {days:m.missing_days}));
      if (m.reasons.includes('unassigned')) detail.push(uiLabel('ledger.unassignedNote'));
      if (m.snoozed) detail.push(quotaText('muted'));
      block.append(hint(detail.join(' · ')));
      const target = {storage:store.value, provider};
      if (!item) block.append(button(quotaText('goShared'), () => allowance(target)));
      if (m.can_snooze || m.snoozed) {
        const key = m.snoozed ? 'restore' : m.reset_at ? 'snooze' : 'snoozeTotal';
        block.append(button(quotaText(key), () => {
          const until = m.reset_at && !m.snoozed ? ' · ' + stamp(m.reset_at) : '';
          const subject = item ? provider + ' · personal-' + item.entry_code : provider;
          if (confirm([subject, title, quotaText(key) + until].join('\n'))) {
            load('quota-snooze', {window_id:m.window_id, snooze:!m.snoozed, confirm:true});
          }
        }));
      }
      return block;
    };
    function show(data, revision) {
      if (data.schema !== 'provider-quota-watch/1' || data.storage !== store.value) throw new Error();
      const prefs = data.settings;
      enabled.checked = prefs.enabled;
      percent.value = String(prefs.percent);
      hours.value = String(prefs.hours);
      days.value = String(prefs.days);
      fields.hidden = false;
      status.textContent = quotaText('active', {count:data.alerts}) + ' · ' + stamp(data.as_of);
      if (!data.groups.length) table.append(hint(uiLabel('provider.limitEmpty')));
      else table.append(sessionPlan(data, revision));
      for (const group of data.groups) {
        const section = el('details');
        section.open = !!group.shared?.alert || group.accounts.some(a => a.meters.some(m => m.alert));
        section.append(el('summary', group.provider + ' · ' + group.accounts.length));
        if (group.shared) section.append(meter(group.shared, group.provider, null));
        for (const item of group.accounts) {
          const box = el('details');
          box.open = item.meters.some(m => m.alert);
          box.append(el('summary', 'personal-' + item.entry_code + ' · ' + quotaText(item.state)));
          box.append(hint(uiLabel('ledger.expiry') + ' · ' + (item.expires || '—')));
          if (item.first_at != null && item.last_at != null) {
            box.append(hint(uiLabel('allowance.measuredPeriod') + ' · ' + stamp(item.first_at) +
              ' – ' + stamp(item.last_at)));
          }
          for (const m of item.meters) box.append(meter(m, group.provider, item));
          box.append(button(quotaText('goAccount'), () => ledger({
            storage:store.value, provider:group.provider, account_id:item.account_id
          })));
          section.append(box);
        }
        table.append(section);
      }
      table.append(hint(uiLabel('allowance.paymentUnknown')));
    }
    async function load(action = 'quota-watch', args = {}) {
      if (current !== turn || writing) return;
      const id = ++sequence, revision = quotaRevision;
      clearTimeout(pauseTimer);
      writing = action !== 'quota-watch';
      store.disabled = refresh.disabled = writing;
      fields.hidden = true;
      table.replaceChildren();
      status.textContent = uiLabel('provider.loading');
      try {
        const data = await quotaRead({storage:store.value, action, ...args});
        if (id !== sequence || current !== turn) return;
        show(data, revision);
        if (writing) quotaAlerts();
      } catch (e) {
        if (id === sequence && current === turn) status.textContent =
          e?.code === 'vault_locked' ? uiLabel('provider.unlockThePasswordStore') :
          e?.code === 'busy' ? uiLabel('provider.waitForTheCurrentOperationTo') :
          e?.code === 'invalid_selection' ? quotaText('changed') : quotaText('failure');
      } finally {
        if (id === sequence) writing = store.disabled = refresh.disabled = false;
      }
    }
    fields.onsubmit = event => {
      event.preventDefault();
      if (fields.reportValidity() && confirm(uiLabel(quotaStores[store.value]) + '\n' + quotaText('confirm'))) {
        load('quota-settings', {enabled:enabled.checked, percent:percent.valueAsNumber,
          hours:hours.valueAsNumber, days:days.valueAsNumber, confirm:true});
      }
    };
    store.onchange = () => load();
    load();
  }
