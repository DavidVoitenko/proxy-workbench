(() => {
  'use strict';
  const root = document.getElementById('personal-providers');
  if (!root) return;
  const errors = {
    provider_key: 'provider.checkYourApiKeyAndPlan',
    decodo_unavailable: 'provider.decodoUnavailable',
    decodo_exhausted: 'provider.decodoExhausted',
    provider_format: 'provider.theProviderSentAnIncompleteOr',
    provider_limit: 'provider.theListExceedsTheTimeSize',
    provider_rate: 'provider.theProviderRequestedAPauseTry',
    provider_reduced: 'provider.removalReview',
    provider_empty: 'provider.noValidEntriesThePreviousList',
    provider_conflict: 'provider.checkExistingAddressesOrDisconnectThe',
    vault_unavailable: 'provider.unlockThePasswordStore',
    busy: 'provider.waitForTheCurrentOperationTo',
    disconnect_first: 'provider.stopThePrivateGatewayBeforeUpdating',
    preview_expired: 'provider.theListChangedOrThePreview',
  };
  const names = {webshare:'Webshare', proxycheap:'Proxy-Cheap', proxyseller:'Proxy-Seller', decodo:'Decodo',
    iproyal:'IPRoyal Datacenter', iproyalresi:'IPRoyal Residential', oxylabs:'Oxylabs',
    websharededicated:'Webshare Dedicated'};
  const providerText = (key, source) => uiLabel(key).replace('Webshare', names[source]);
  const validDeadline = at => Number.isFinite(at) && at > 0 && at <= 253402300799;
  function errorText(code, source, retryAt) {
    if (source === 'iproyal') {
      if (code === 'provider_unavailable') return uiLabel('provider.iproyalMissing');
      if (code === 'provider_format') return uiLabel('provider.iproyalFormat');
      if (code === 'provider_reduced') return uiLabel('provider.iproyalReview');
    }
    if (source === 'oxylabs' && code === 'provider_key') return uiLabel('provider.oxyKey');
    if (source === 'iproyalresi' && code === 'provider_empty') return uiLabel('provider.iproyalResiEmpty');
    if (code === 'provider_reduced' && ['proxyseller','decodo','iproyalresi','oxylabs','websharededicated'].includes(source)) {
      return uiLabel('provider.reviewChanges');
    }
    if (code === 'provider_rate' && validDeadline(retryAt)) {
      return uiLabel('attempt.kind.rate_limit') + ' · ' + uiLabel('pause.earliest') + ' ' +
        new Date(retryAt * 1000).toLocaleString(lang);
    }
    return Object.hasOwn(errors, code) ? uiLabel(errors[code]) :
      providerText('provider.couldNotUpdateWebshareCheckThe', source);
  }
  function el(tag, text) {
    const n = document.createElement(tag);
    if (text !== undefined) n.textContent = text;
    return n;
  }
  function button(text, fn) {
    const b = el('button', text);
    b.type = 'button';
    b.className = 'button light';
    b.addEventListener('click', fn);
    return b;
  }
  function hint(text) {
    const p = el('p', text);
    p.className = 'hint';
    return p;
  }
  function label(title, input) {
    const box = el('label');
    box.className = 'check-label';
    box.append(input, el('span', title));
    return box;
  }
  const post = (name, args) => api('/api/personal/provider-' + name, args, {timeoutMs:120000});
  const supportsPages = (source, mode) => source === 'webshare' || (source === 'websharededicated' && mode === 'file');
  function pageProgress(progress, source, mode, onReset) {
    const box = el('div');
    if (progress.state === 'cancelling') {
      box.append(hint(t('phase.stopping')));
      return box;
    }
    const paused = progress.state === 'paused';
    const state = ['checking','paused'].includes(progress.state) ? progress.state : 'downloading';
    const parts = [uiLabel('providerResume.' + state, {page:progress.page})];
    if (progress.expected != null) {
      parts.push(uiLabel('providerResume.counts', {
        pages:progress.pages, records:progress.records, total:progress.expected
      }));
    }
    box.append(hint(parts.join(' · ')));
    if (paused) {
      box.append(hint(uiLabel(mode === 'file' ? 'providerResume.durable' : 'providerResume.temporary')),
        hint(uiLabel('providerResume.recheck')));
    }
    const stop = button(uiLabel(paused ? 'providerResume.reset' : 'providerResume.stop'), async () => {
      if (!confirm(uiLabel('providerResume.confirm'))) return;
      stop.disabled = true;
      try {
        await post('reset-pages', {storage:mode, source, progress_id:progress.progress_id, confirm:true});
        onReset(true);
      } catch {
        onReset(false);
      }
    });
    stop.disabled = paused && progress.can_discard === false;
    box.append(stop);
    return box;
  }
  let turn = 0, pending, pauseTimer, storage = 'session', selected = 'webshare';
  function discard() {
    clearTimeout(pauseTimer);
    if (pending) post('discard', pending).catch(() => {});
    pending = null;
  }
  function reset() {
    turn++;
    discard();
    root.replaceChildren(button([uiLabel('provider.providersWebshare'), ...Object.values(names).slice(1)].join(' · '), () => open()),
      button(uiLabel('provider.calendar'), calendar), button(uiLabel('provider.limits'), limits),
      button(uiLabel('allowance.title'), allowance), button(uiLabel('ledger.title'), ledger),
      button(uiLabel('invoice.title'), () => invoice()), button(uiLabel('invoice.counters'), () => invoice('session', '', true)),
      button(uiLabel('quotaWatch.title'), () => quotaWatch()));
  }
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
  function calendar() {
    const current = ++turn;
    discard();
    let sequence = 0, timer, batch, snapshot, retryOffer;
    const chosen = new Map();
    const retryNames = [];
    const bar = el('div'), status = hint(uiLabel('provider.loading')), progress = hint(''), area = el('div');
    const refresh = button(uiLabel('traffic.refresh'), () => load());
    const start = button(uiLabel('provider.refreshOverdue'), () => {
      if (confirm(uiLabel('provider.confirmOverdue'))) load('refresh-overdue', {confirm:true});
    });
    const subset = button(uiLabel('provider.refreshSelected'), () => {
      if (!chosen.size || !snapshot) return;
      const message = [uiLabel('provider.confirmUpdates'), ...chosen.values()].join('\n');
      if (confirm(message)) load('refresh-selected', {
        confirm:true, account_ids:[...chosen.keys()], selection_id:snapshot
      });
    });
    const retry = button(uiLabel('provider.retryFailed'), () => {
      if (chosen.size || !retryOffer || !retryNames.length) return;
      const message = [uiLabel('provider.confirmRetry'), ...retryNames].join('\n');
      if (confirm(message)) load('retry-failed', {
        confirm:true, run:retryOffer.run, retry_id:retryOffer.retry_id
      });
    });
    const cancel = button(uiLabel('provider.cancelOverdue'), () => load('cancel-overdue', {run:batch.run}));
    start.disabled = subset.disabled = cancel.hidden = retry.hidden = true;
    bar.className = 'card-title';
    const buttons = el('div');
    buttons.className = 'button-row';
    buttons.append(refresh, retry, subset, start, cancel, button(uiLabel('personal.close'), reset));
    bar.append(el('h2', uiLabel('provider.calendar')), buttons);
    status.setAttribute('role', 'status');
    progress.setAttribute('aria-live', 'polite');
    root.replaceChildren(bar, status, progress, area);
    const stores = {session:'provider.thisSession', file:'personal.encryptedFile', system:'provider.systemPasswordStore'};
    const date = at => Number.isFinite(at) && at > 0 && at <= 253402300799 ?
      new Date(at * 1000).toLocaleString(lang) : t('view.unknown');
    function render(data) {
      area.replaceChildren();
      area.inert = false;
      chosen.clear();
      snapshot = data.selection_id;
      batch = data.batch;
      const active = batch && ['running','cancelling'].includes(batch.state);
      retryOffer = data.retry;
      retryNames.length = 0;
      retry.hidden = true;
      retry.disabled = false;
      start.hidden = subset.hidden = !!active;
      subset.disabled = true;
      start.disabled = data.busy || !data.overdue;
      cancel.hidden = !active;
      cancel.disabled = batch?.state !== 'running';
      const phase = active ? uiLabel('provider.active') :
        batch?.state === 'cancelled' ? uiLabel('traffic.stopped') : '';
      progress.textContent = batch ? [phase, uiLabel('provider.batchProgress', batch)].filter(Boolean).join(' · ') : '';
      if (active || data.items.some(item => item.sync_progress && item.sync_progress.state !== 'paused')) {
        timer = setTimeout(() => load(), 1000);
      }
      const summary = [uiLabel('traffic.localTime') + ' ' + date(data.as_of),
        uiLabel('group.available') + ' ' + data.available_now, uiLabel('provider.overdue') + ' ' + data.overdue,
        uiLabel('attempt.kind.rate_limit') + ' ' + data.paused];
      if (data.next_sync) summary.push(t('sched.next') + ' ' + date(data.next_sync));
      status.textContent = summary.join(' · ');
      if (data.busy) area.append(hint(uiLabel('provider.waitForTheCurrentOperationTo')));
      if (data.file_locked) area.append(hint(uiLabel('provider.unlockTheEncryptedFileFirst')));
      if (!data.items.length) {
        area.append(hint(uiLabel('traffic.noEntriesYet')));
        return;
      }
      const wrap = el('div'), table = el('table');
      wrap.className = 'table-wrap';
      table.setAttribute('aria-label', uiLabel('provider.calendar'));
      const head = table.createTHead().insertRow();
      const selection = el('th', uiLabel('personal.selected'));
      head.append(selection);
      for (const text of [uiLabel('personal.provider'), uiLabel('provider.storage'), uiLabel('provider.manual'),
        uiLabel('provider.scheduled'), uiLabel('personal.lastOk'), t('cat.error')]) head.append(el('th', text));
      const body = table.createTBody();
      for (const item of data.items) {
        if (!Object.hasOwn(names, item.source) || !Object.hasOwn(stores, item.storage)) continue;
        const row = body.insertRow();
        const cell = row.insertCell();
        const name = names[item.source] + ' · ' + uiLabel(stores[item.storage]);
        if (item.connected && retryOffer?.account_ids.includes(item.account_id)) retryNames.push(name);
        if (snapshot && !data.busy && item.connected && item.automatic && item.overdue && item.account_id) {
          const box = el('input');
          box.type = 'checkbox';
          box.setAttribute('aria-label', name);
          box.onchange = () => {
            if (box.checked) chosen.set(item.account_id, name);
            else chosen.delete(item.account_id);
            selection.textContent = t('results.selectedCount', {count:chosen.size});
            subset.disabled = !chosen.size;
            retry.disabled = start.disabled = !!chosen.size;
          };
          cell.append(box);
        }
        row.insertCell().textContent = names[item.source] +
          (item.connected ? '' : ' · ' + uiLabel('provider.unsavedPreview'));
        row.insertCell().textContent = uiLabel(stores[item.storage]);
        row.insertCell().textContent = item.available_now ? uiLabel('group.available') :
          data.busy && !item.manual_at ? uiLabel('provider.queued') : date(item.manual_at);
        const timing = row.insertCell();
        timing.textContent = item.automatic ?
          (item.overdue ? uiLabel('provider.overdue') + ' · ' : '') + date(item.next_sync) : t('sched.disabled');
        if (item.connected) {
          const period = uiLabel('provider.intervalLabel', {minutes:item.interval_minutes ?? 60});
          const settings = button(period, () => {
            storage = item.storage;
            selected = item.source;
            open();
          });
          settings.setAttribute('aria-label', name + ' · ' + period);
          settings.disabled = data.busy;
          timing.append(' ', settings);
        }
        row.insertCell().textContent = item.connected ? date(item.last_sync) : '—';
        const reason = row.insertCell();
        reason.textContent = item.error === 'provider_rate' ? uiLabel('attempt.kind.rate_limit') :
          item.error ? errorText(item.error, item.source) : '—';
        if (supportsPages(item.source, item.storage) && item.sync_progress) {
          reason.append(pageProgress(item.sync_progress, item.source, item.storage, () => load()));
        }
      }
      retry.hidden = data.busy || !retryNames.length || retryNames.length !== retryOffer.account_ids.length;
      wrap.append(table);
      area.append(wrap);
    }
    async function load(action, body) {
      if (current !== turn) return;
      clearTimeout(timer);
      const id = ++sequence;
      if (action) area.inert = subset.disabled = start.disabled = retry.disabled = cancel.disabled = refresh.disabled = true;
      try {
        const previous = action ? await post(action, body) : batch;
        const data = await post('calendar', {});
        if (current !== turn || id !== sequence) return;
        render(data);
        if (previous && batch && (action || ['running','cancelling'].includes(previous.state)) &&
            !['running','cancelling'].includes(batch.state) && batch.updated) {
          document.dispatchEvent(new CustomEvent('pwb:provider-change'));
        }
      } catch (e) {
        if (current === turn && id === sequence) {
          status.textContent = e?.code === 'invalid_selection' ? uiLabel('provider.selectionChanged') :
            e?.code === 'busy' ? uiLabel('provider.waitForTheCurrentOperationTo') :
            uiLabel('personal.actionFailedCheckTheInputAnd');
        }
      } finally {
        if (current === turn && id === sequence) refresh.disabled = false;
      }
    }
    load();
  }
  // Decimal GB. Rounding a fractional byte up would authorize extra traffic.
  function bytes(raw) {
    const match = /^(\d{1,7})(?:[.,](\d{1,9}))?$/.exec(raw.trim());
    if (!match) return null;
    const n = Number(match[1] + (match[2] || '').padEnd(9, '0'));
    return Number.isSafeInteger(n) ? n : null;
  }
  function gb(n) {
    const digits = String(n).padStart(10,'0');
    return (digits.slice(0,-9) + '.' + digits.slice(-9)).replace(/0+$/, '').replace(/\.$/, '');
  }
  window.pwbCombinedQuota = function combinedQuota(area, status, run) {
    const text = key => uiLabel('combinedQuota.' + key);
    const stamp = at => new Date(at * 1000).toISOString().slice(0,19).replace('T',' ') + ' UTC';
    const amount = n => Number.isSafeInteger(n) ? gb(n) + ' GB' : '—';
    const refresh = button(uiLabel('traffic.refresh'), load);
    const header = el('div'), content = el('div');
    header.className = 'card-title';
    header.append(el('h3', text('title')), refresh);
    area.append(header, hint(text('scope')), hint(text('pace')), content);
    let timer, generation = 0;
    function invalidate() {
      generation++;
      clearTimeout(timer);
      content.replaceChildren();
      status.textContent = quotaText('changed');
    }
    function expireAt(seconds) {
      clearTimeout(timer);
      timer = setTimeout(invalidate, Math.max(0, seconds * 1000 - Date.now()));
    }
    function load() {
      invalidate();
      const id = generation;
      run(() => quotaRead({action:'combined-options'}), data => {
        if (id !== generation) return;
        if (data.schema !== 'combined-quota/1') throw new Error();
        expireAt(data.expires_at);
        display(data);
      });
    }
    function display(data) {
      const fields = el('div'), accounts = el('div'), report = el('div');
      fields.className = accounts.className = 'field-grid two';
      report.setAttribute('aria-live', 'polite');
      const checks = new Map(), titles = new Map();
      for (const storage of data.unavailable) {
        content.append(hint(uiLabel(quotaStores[storage]) + ' · ' + uiLabel('personal.unavailable')));
      }
      for (const row of data.accounts) {
        const box = el('input');
        box.type = 'checkbox';
        box.autocomplete = 'off';
        const title = [uiLabel(quotaStores[row.storage]), row.provider,
          names[row.source] || uiLabel('ledger.manual'), 'personal-' + row.entry_code, row.expires].filter(Boolean).join(' · ');
        checks.set(row.key, box);
        titles.set(row.key, title);
        accounts.append(label(title, box));
      }
      content.append(accounts);
      if (new Set(data.accounts.map(row => row.storage)).size < 2) {
        status.textContent = text('select');
        return;
      }
      const from = el('input'), until = el('input'), limit = el('input'), value = el('input'), mode = el('select');
      const date = new Date(data.issued_at * 1000);
      date.setUTCDate(1);
      date.setUTCHours(0,0,0,0);
      for (const input of [from, until]) {
        input.type = 'datetime-local';
        input.step = '1';
        input.required = true;
        input.value = date.toISOString().slice(0,19);
        date.setUTCMonth(date.getUTCMonth() + 1);
      }
      for (const input of [limit, value]) {
        input.type = 'text';
        input.inputMode = 'decimal';
        input.maxLength = 17;
        input.autocomplete = 'off';
        input.required = true;
      }
      mode.append(new Option(uiLabel('allowance.remaining'), 'remaining_bytes'),
        new Option(text('external'), 'external_bytes'));
      mode.onchange = () => { value.value = ''; clear(); };
      fields.append(label(uiLabel('meter.from'), from), label(uiLabel('meter.until'), until),
        label(uiLabel('allowance.limit'), limit), label(uiLabel('meter.title'), mode),
        label(uiLabel('invoice.amount') + ' (GB)', value));
      const calculate = button(uiLabel('allowance.forecast'), estimate);
      const selection = () => data.accounts.filter(row => checks.get(row.key).checked);
      content.append(hint(text('select')), fields, calculate, report);
      function clear() {
        report.replaceChildren();
        expireAt(data.expires_at);
        status.textContent = '';
        const chosen = selection();
        calculate.disabled = chosen.length > 128 || new Set(chosen.map(row => row.storage)).size < 2;
      }
      accounts.oninput = () => { value.value = ''; clear(); };
      fields.oninput = event => {
        if (event.target !== value) value.value = '';
        clear();
      };
      clear();
      function estimate() {
        clear();
        if (calculate.disabled || ![from, until, limit, value].every(field => field.reportValidity())) return;
        const start = from.valueAsNumber / 1000, reset_at = until.valueAsNumber / 1000;
        const now = Math.floor(Date.now()/1000);
        if (!(start < now && now < reset_at && reset_at - start <= 366*86400)) {
          status.textContent = text('period');
          return;
        }
        const limit_bytes = bytes(limit.value), reading = bytes(value.value);
        if (limit_bytes === null || reading === null) {
          status.textContent = uiLabel('allowance.invalid');
          return;
        }
        const id = generation;
        const payload = {action:'combined-forecast', issued_at:data.issued_at, start, reset_at, limit_bytes,
          accounts:selection().map(({storage, key}) => ({storage, key})), [mode.value]:reading};
        run(async () => {
          try { return await quotaRead(payload); }
          catch (error) {
            if (['invalid_selection','vault_locked'].includes(error?.code)) return null;
            throw error;
          }
        }, result => {
          if (id !== generation) return;
          if (!result || Date.now() >= Math.min(data.expires_at, reset_at) * 1000) { invalidate(); return; }
          if (result.schema !== data.schema || result.accounts.length !== payload.accounts.length ||
              result.accounts.some(row => !checks.get(row.key)?.checked)) throw new Error();
          expireAt(Math.min(data.expires_at, reset_at));
          const line = (key, n) => uiLabel(key) + ' · ' + amount(n);
          report.append(hint(uiLabel('runForecast.snapshot', {time:stamp(result.as_of)})));
          for (const row of result.accounts) {
            report.append(hint(titles.get(row.key) + ' · ' + amount(row.gateway_bytes) +
              ' · ' + uiLabel('meter.sessions') + ' ' + row.sessions));
          }
          for (const reason of result.reasons) {
            const message = ['unassigned','login_changed','history_gap'].includes(reason) ? uiLabel('invoice.' + reason) :
              ['conflict','duplicate'].includes(reason) ? text(reason) :
              reason === 'range' ? uiLabel('allowance.invalid') : uiLabel('meter.' + reason);
            report.append(hint(message));
          }
          const t = result.totals, f = result.forecast;
          if (t) {
            report.append(el('strong', line('allowance.remaining', t.remaining_bytes)),
              hint([line('ledger.activity', t.gateway_bytes), line('combinedQuota.external', t.external_bytes),
                line('allowance.used', t.used_bytes)].join(' · ')));
          }
          if (f) {
            report.append(hint([line('allowance.dailyUsage', f.daily_bytes), line('allowance.atReset', f.projected_bytes),
              line('allowance.excess', f.excess_bytes), uiLabel('allowance.resets') + ' ' + stamp(result.reset_at)].join(' · ')));
            const state = f.state === 'at_risk' ? 'predicted' : f.state;
            report.append(el('strong', quotaText(state) + (f.exhaust_at === null ? '' :
              ' · ' + uiLabel('allowance.runsOut') + ' ' + stamp(f.exhaust_at))));
          } else report.append(hint(uiLabel('allowance.uncertain')));
          report.append(hint(uiLabel('allowance.paymentUnknown')));
        });
      }
    }
    load();
    return () => { clearTimeout(timer); generation++; };
  };

  function invoice(initialStorage = 'session', initialProvider = '', counters = false) {
    const current = ++turn;
    discard();
    const text = (key, vars) => uiLabel('invoice.' + key, vars);
    const bar = el('div'), fields = el('div'), columns = el('div'), mapping = el('div'), output = el('div');
    const status = hint(''), file = el('input'), provider = el('input'), from = el('input'), until = el('input');
    const store = el('select'), delimiter = el('select'), unit = el('select'), decimal = el('select');
    const reference = el('select'), volume = el('select'), amount = el('select'), time = el('select');
    const currency = el('select'), match = button(text(counters ? 'loadCounters' : 'map'), mapAccounts);
    let rows = [], sequence = 0;
    const active = id => current === turn && id === sequence;
    const choices = (select, values) => values.forEach(v => select.add(new Option(v,v)));
    store.append(new Option(uiLabel('provider.thisSession'), 'session'),
      new Option(uiLabel('provider.systemPasswordStore'), 'system'),
      new Option(uiLabel('personal.encryptedFile'), 'file'));
    store.value = initialStorage;
    provider.value = initialProvider;
    provider.autocomplete = 'off';
    provider.maxLength = 80;
    provider.required = true;
    file.type = 'file';
    file.accept = '.csv,text/csv';
    delimiter.append(new Option(',', ','), new Option(';', ';'), new Option(text('tab'), '\t'));
    for (const [symbol, factor] of Object.entries({B:1,KB:1000,MB:1000000,GB:1000000000,
      KiB:1024,MiB:1048576,GiB:1073741824})) {
      unit.add(new Option(factor === 1 ? symbol : symbol + ' (' + factor.toLocaleString(lang) + ' B)', symbol));
    }
    choices(decimal, ['.',',']);
    choices(currency, ['USD','EUR','GBP','UAH','PLN','RUB','CAD','AUD','CNY','JPY','CHF']);
    const now = Date.now();
    for (const field of [from, until]) {
      field.type = 'datetime-local';
      field.step = '1';
      field.required = true;
      field.value = new Date(now - (field === from ? 7 * 86400000 : 0)).toISOString().slice(0,19);
    }
    bar.className = 'card-title';
    fields.className = columns.className = 'field-grid two';
    bar.append(el('h2', text(counters ? 'counters' : 'title')), button(uiLabel('personal.close'), reset));
    fields.append(label(uiLabel('provider.storage'), store), label(uiLabel('personal.provider'), provider),
      label(uiLabel('meter.from'), from), label(uiLabel('meter.until'), until));
    if (!counters) fields.append(label(text('file'), file), label(text('separator'), delimiter));
    columns.append(label(text('reference'), reference), label(text('usage'), volume),
      label(text('unit'), unit), label(text('decimal'), decimal), label(text('amount'), amount),
      label(text('currency'), currency), label(text('time'), time));
    status.setAttribute('role','status');
    if (counters) {
      fields.append(label(text('unit'), unit), label(text('decimal'), decimal), label(text('separator'), delimiter));
      root.replaceChildren(bar, hint(text('counterHelp')), fields, match, status, mapping, output);
    } else {
      root.replaceChildren(bar, hint(text('help')), fields, hint(text('timeHint')), columns, match, status, mapping, output);
    }
    function invalidate() {
      sequence++;
      status.textContent = '';
      mapping.replaceChildren();
      output.replaceChildren();
      match.disabled = !counters && !rows.length;
      currency.disabled = !amount.value;
    }
    function problem(code, line) {
      const known = ['invalid_file','invalid_mapping','invalid_number','invalid_time','empty_window',
        'counter_mapping','unit_mismatch','counter_reset','history_gap','login_changed','unassigned'];
      const message = code === 'vault_locked' ? uiLabel('provider.unlockThePasswordStore') :
        ['session_overlap','unfinished_session','unverified_session'].includes(code) ? uiLabel('meter.' + code) :
        text(known.includes(code) ? code : counters ? 'counterFailed' : 'failed');
      status.textContent = line ? text('row', {row:line}) + ' · ' + message : message;
    }
    // Keep files, headers and external references in the tab. Counter files need exact IDs and units.
    function parse(raw, sep) {
      if (raw.includes('\0')) throw new Error();
      const records = [];
      let row = [], value = '', quoted = false, closed = false;
      for (let i = 0; i <= raw.length; i++) {
        const c = raw[i];
        if (quoted) {
          if (c === undefined) throw new Error();
          if (c !== '"') value += c;
          else if (raw[i + 1] === '"') { value += '"'; i++; }
          else { quoted = false; closed = true; }
        } else if (c === sep || c === '\r' || c === '\n' || c === undefined) {
          if (c === '\r' && raw[i + 1] === '\n') i++;
          if (c !== sep && !row.length && !value && !closed) continue;
          row.push(counters ? value : value.trim());
          value = '';
          closed = false;
          if (row.length > 64) throw new Error();
          if (c !== sep) {
            if (records.length > 4096 || (records.length && row.length !== records[0].length)) throw new Error();
            records.push(row);
            row = [];
          }
        } else if (closed) throw new Error();
        else if (c === '"') {
          if (value) throw new Error();
          quoted = true;
        } else value += c;
      }
      if (records.length < 2 || records[0].length < 2 ||
          records[0].some(h => !h || h.length > 100 || /[\x00-\x1f]/.test(h))) throw new Error();
      return records;
    }
    async function read() {
      rows = [];
      invalidate();
      columns.hidden = true;
      const id = sequence, selectedFile = file.files[0];
      if (!selectedFile) return;
      try {
        if (selectedFile.size > 256 * 1024) throw new Error();
        const raw = new TextDecoder('utf-8', {fatal:true}).decode(await selectedFile.arrayBuffer());
        if (!active(id)) return;
        const table = parse(raw, delimiter.value);
        const header = table.shift();
        for (const select of [reference, volume, amount, time]) {
          select.replaceChildren(new Option('—', ''));
          for (const [i, title] of header.entries()) select.add(new Option((i + 1) + ' · ' + title, String(i)));
        }
        rows = table;
        columns.hidden = false;
        invalidate();
      } catch { if (active(id)) problem('invalid_file'); }
    }
    function accountName(item) {
      const name = item.entry_code ? 'personal-' + item.entry_code : uiLabel('ledger.archived');
      return '#' + item.number + ' · ' + name + ' · ' + item.account_id.slice(0,10);
    }
    async function request(body, id) {
      try {
        const result = await api('/api/provider-invoice', body);
        if (!active(id)) return;
        if (result.ok === true) return result;
        problem(result.code, counters ? null : result.row);
      } catch { if (active(id)) problem('failed'); }
    }
    async function mapAccounts() {
      invalidate();
      if ((!counters && !rows.length) || !provider.reportValidity()) return;
      const selected = [reference.value, volume.value, amount.value, time.value].filter(Boolean);
      if (!counters && (!reference.value || !volume.value || new Set(selected).size !== selected.length)) {
        problem('invalid_mapping');
        return;
      }
      const base = {provider:provider.value.trim(), storage:store.value,
        start:Date.parse(from.value + 'Z') / 1000, end:Date.parse(until.value + 'Z') / 1000};
      if (!Number.isSafeInteger(base.start) || !Number.isSafeInteger(base.end) || base.start >= base.end) {
        problem('invalid_time');
        return;
      }
      const id = sequence;
      status.textContent = uiLabel('provider.loading');
      match.disabled = true;
      const view = await request({...base, action:'accounts'}, id);
      if (!active(id)) return;
      match.disabled = false;
      if (!view) return;
      status.textContent = '';
      if (counters) return editCounters(view.accounts, base, id);
      const known = new Set(), aliases = new Map(), list = el('datalist');
      list.id = 'invoice-account-ids';
      for (const account of view.accounts) {
        known.add(account.account_id);
        list.append(new Option(accountName(account), account.account_id));
      }
      for (const [i, row] of rows.entries()) {
        const alias = row[reference.value];
        if (!alias) continue;
        if (!aliases.has(alias)) aliases.set(alias, {row:i + 2, count:0});
        aliases.get(alias).count++;
      }
      mapping.append(hint(text('mappingHint')), list);
      const links = el('div');
      links.className = 'field-grid two';
      for (const [alias, item] of aliases) {
        const input = item.input = el('input');
        input.autocomplete = 'off';
        input.setAttribute('list', list.id);
        input.maxLength = 32;
        if (known.has(alias)) input.value = alias;
        input.oninput = () => { output.replaceChildren(); status.textContent = ''; };
        links.append(label(text('referenceRows', item), input));
      }
      const compare = button(text('compare'), async () => {
        if (!active(id) || compare.disabled) return;
        output.replaceChildren();
        const projected = [];
        for (const [index, row] of rows.entries()) {
          const account = aliases.get(row[reference.value])?.input.value.trim() || null;
          if (account && !known.has(account)) { problem('invalid_mapping', index + 2); return; }
          const quantity = row[volume.value], cost = amount.value ? row[amount.value] || null : null;
          const when = time.value ? row[time.value] : null;
          if (![quantity, cost].every(v => v === null || /^[0-9]{1,16}(?:[.,][0-9]{1,12})?$/.test(v))) {
            problem('invalid_number', index + 2);
            return;
          }
          if (when !== null && !/^(?:[0-9]{1,12}|[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:Z|[+-][0-9]{2}:[0-9]{2}))$/.test(when)) {
            problem('invalid_time', index + 2);
            return;
          }
          projected.push([account, quantity, cost, when]);
        }
        status.textContent = uiLabel('provider.loading');
        compare.disabled = links.inert = true;
        const data = await request({...base, action:'compare', rows:projected, unit:unit.value,
          currency:amount.value ? currency.value : null, decimal:decimal.value, timed:!!time.value}, id);
        compare.disabled = links.inert = false;
        if (active(id) && data) show(data);
      });
      mapping.append(links, compare);
    }
    function editCounters(accounts, base, id) {
      if (!accounts.length || accounts.some(a => !a.entry_code)) return problem('counter_mapping');
      const inputs = new Map(), imports = el('div'), wrap = el('div'), table = el('table');
      const sides = ['start', 'end'];
      const clear = () => { output.replaceChildren(); status.textContent = ''; };
      const valid = value => /^[0-9]{1,16}(?:[.,][0-9]{1,12})?$/.test(value);
      wrap.className = 'table-wrap';
      imports.className = 'field-grid two';
      table.setAttribute('aria-label', text('loadCounters'));
      const head = table.createTHead().insertRow(), body = table.createTBody();
      head.append(el('th', uiLabel('ledger.account')), el('th', text('start')), el('th', text('end')));
      for (const account of accounts) {
        const row = body.insertRow(), cells = {};
        row.insertCell().textContent = '#' + account.number + ' · personal-' + account.entry_code + ' · ' + account.account_id;
        inputs.set(account.account_id, cells);
        for (const side of sides) {
          const input = cells[side] = el('input');
          input.autocomplete = 'off';
          input.inputMode = 'decimal';
          input.setAttribute('aria-label', text(side) + ' #' + account.number);
          input.oninput = clear;
          row.insertCell().append(input);
        }
      }
      for (const side of sides) {
        const picker = file.cloneNode();
        const at = String(base[side]), utc = new Date(base[side] * 1000).toISOString().replace('.000Z', 'Z');
        imports.append(label(text(side) + ' · CSV · ' + utc, picker));
        picker.onchange = async () => {
          if (!active(id) || !picker.files[0]) return;
          clear();
          mapping.inert = true;
          for (const pair of inputs.values()) pair[side].value = '';
          try {
            const source = picker.files[0];
            if (source.size > 256 * 1024) throw new Error();
            const raw = new TextDecoder('utf-8', {fatal:true}).decode(await source.arrayBuffer());
            if (!active(id)) return;
            const [header, ...rows] = parse(raw, delimiter.value);
            if (header.length !== 4 || header.join(',') !== 'account_id,at,unit,used') throw new Error();
            const values = new Map();
            for (const [i, [code, when, symbol, value]] of rows.entries()) {
              if (!inputs.has(code) || values.has(code)) return problem('counter_mapping', i + 2);
              if (when !== at && when !== utc) return problem('invalid_time', i + 2);
              if (symbol !== unit.value) return problem('unit_mismatch', i + 2);
              if (!valid(value)) return problem('invalid_number', i + 2);
              values.set(code, value);
            }
            if (values.size !== inputs.size) return problem('counter_mapping');
            for (const [code, value] of values) inputs.get(code)[side].value = value;
          } catch { if (active(id)) problem('invalid_file'); }
          finally { picker.value = ''; mapping.inert = false; }
        };
      }
      const compare = button(text('compare'), async () => {
        if (!active(id) || mapping.inert) return;
        clear();
        const rows = [];
        for (const [code, pair] of inputs) {
          for (const side of sides) {
            const input = pair[side];
            if (!valid(input.value)) {
              input.focus();
              return problem('invalid_number');
            }
            rows.push([code, String(base[side]), unit.value, input.value]);
          }
        }
        status.textContent = uiLabel('provider.loading');
        mapping.inert = true;
        const result = await request({...base, action:'readings', rows, unit:unit.value, decimal:decimal.value}, id);
        mapping.inert = false;
        if (active(id) && result) show(result);
      });
      wrap.append(table);
      mapping.append(hint(text('counterCsv')), imports, wrap, compare);
    }
    function show(data) {
      const report = data.report, sums = report.totals;
      const number = value => Number.isSafeInteger(value) ? value.toLocaleString(lang) : '—';
      const price = value => value == null ? '—' : value + ' ' + report.currency;
      const local = new Map(data.accounts.map(a => [a.number, accountName(a)]));
      const summary = counters ? ['different'] : ['rows','excluded','compared','different','missing_invoice','missing_history'];
      status.textContent = summary.map(k => text(k) + ' ' + number(k === 'rows' ? sums.lines : sums[k])).join(' · ');
      const wrap = el('div'), table = el('table');
      wrap.className = 'table-wrap';
      table.setAttribute('aria-label', text(counters ? 'counters' : 'title'));
      const headers = counters ? [uiLabel('ledger.account'), text('start') + ' (B)', text('end') + ' (B)',
        text('change'), text('measured'), text('difference'), uiLabel('meter.failedBytes'), uiLabel('meter.sessions')] :
        [uiLabel('ledger.account'), uiLabel('personal.status'), text('rows'), text('billed'),
        text('measured'), text('delta'), text('amount')];
      const head = table.createTHead().insertRow();
      for (const name of headers) head.append(el('th', name));
      const body = table.createTBody();
      for (const item of report.accounts) {
        const row = body.insertRow();
        if (counters) {
          row.insertCell().textContent = local.get(item.number);
          for (const value of [item.provider_start_bytes, item.provider_end_bytes, item.provider_change_bytes,
            item.gateway_bytes, item.provider_minus_gateway_bytes, item.failed_bytes, item.sessions])
            row.insertCell().textContent = number(value);
          continue;
        }
        const reasons = item.reasons.filter(r => ['history_start','no_sessions','session_overlap',
          'unfinished_session','unverified_session'].includes(r)).map(r => uiLabel('meter.' + r));
        const explanation = [text(item.state), ...reasons].join(' · ');
        for (const value of [local.get(item.number), explanation, number(item.lines), number(item.billed_bytes),
          number(item.measured_bytes), number(item.difference_bytes), price(item.amount)]) row.insertCell().textContent = value;
      }
      wrap.append(table);
      const lines = counters ? [text('change') + ' ' + number(sums.provider_change_bytes),
        text('measured') + ' ' + number(sums.gateway_bytes), text('difference') + ' ' + number(sums.provider_minus_gateway_bytes)] :
        [text('billed') + ' ' + number(sums.billed_bytes), text('measured') + ' ' + number(sums.measured_bytes),
        text('delta') + ' ' + number(sums.difference_bytes), text('unmatched') + ' ' + sums.unmatched_lines +
        ' (' + number(sums.unmatched_bytes) + ' B)', uiLabel('ledger.unassigned') + ' ' + number(sums.unassigned_bytes) + ' B'];
      if (report.currency) lines.push(text('amount') + ' ' + price(sums.amount), text('missingAmount') + ' ' + sums.missing_amounts);
      const download = button(text('download'), () => {
        if (turn !== current || !download.isConnected) return;
        const url = URL.createObjectURL(new Blob([JSON.stringify(report, null, 2)], {type:'application/json'}));
        const link = el('a');
        link.download = counters ? 'provider-readings.json' : 'provider-invoice.json';
        link.href = url;
        link.click();
        setTimeout(() => URL.revokeObjectURL(url), 1000);
      });
      output.replaceChildren(hint(lines.join(' · ')), wrap, hint(text(counters ? 'counterCaution' : 'caution')), download);
      if (counters) return;
      if (!report.complete) output.prepend(hint(text('incomplete')));
      if (report.unassigned_state !== 'no_data') output.prepend(hint(uiLabel('ledger.unassignedNote')));
    }
    columns.hidden = true;
    file.onchange = delimiter.onchange = counters ? invalidate : read;
    for (const field of [store,provider,from,until,reference,volume,amount,time,unit,decimal,currency]) {
      field.addEventListener('input', invalidate);
    }
    invalidate();
  }
  function ledger(preset) {
    const current = ++turn;
    discard();
    let target = preset?.account_id && Object.hasOwn(quotaStores, preset.storage) ? preset : null;
    const text = (key, values) => uiLabel('ledger.' + key, values);
    const request = body => api('/api/provider-ledger', body);
    const bar = el('div'), fields = el('div'), status = hint(''), report = el('div'), editor = el('div');
    const store = el('select'), provider = el('input'), list = el('datalist'), days = el('input');
    const refresh = button(uiLabel('traffic.refresh'), () => load(false));
    let sequence = 0, saving = false;
    const active = id => current === turn && sequence === id;
    const selection = () => ({storage:store.value, provider:provider.value.trim(), days:days.valueAsNumber});
    const stamp = at => Number.isSafeInteger(at) ? new Date(at * 1000).toISOString().slice(0,19) + ' UTC' : '—';
    const source = item => Object.hasOwn(names, item.source) ? names[item.source] +
      (item.source_account_id ? ' · ' + item.source_account_id.slice(0,10) : '') :
      item.source === 'manual' ? text('manual') : uiLabel('attempt.owner.unknown');
    store.append(new Option(uiLabel('provider.thisSession'), 'session'),
      new Option(uiLabel('provider.systemPasswordStore'), 'system'),
      new Option(uiLabel('personal.encryptedFile'), 'file'));
    if (target) store.value = target.storage;
    list.id = 'provider-ledger-labels';
    provider.setAttribute('list', list.id);
    provider.maxLength = 80;
    provider.required = true;
    provider.autocomplete = 'off';
    days.type = 'number';
    days.min = '1';
    days.max = '90';
    days.step = '1';
    days.required = true;
    days.value = '7';
    bar.className = 'card-title';
    bar.append(el('h2', text('title')), refresh,
      button(uiLabel('invoice.title'), () => invoice(store.value, provider.value.trim())),
      button(uiLabel('invoice.counters'), () => invoice(store.value, provider.value.trim(), true)),
      button(uiLabel('personal.close'), reset));
    fields.className = 'field-grid two';
    fields.append(label(uiLabel('provider.storage'), store), label(uiLabel('personal.provider'), provider),
      label(uiLabel('allowance.historyDays'), days), list);
    status.setAttribute('role','status');
    root.replaceChildren(bar, hint(text('scope')), fields, status, editor, report);
    function budgetLine(b, missing) {
      if (!b) return missing;
      return [humanBytes(b.used_bytes) + ' / ' + humanBytes(b.limit_bytes),
        uiLabel('allowance.remaining') + ' ' + humanBytes(b.remaining_bytes),
        uiLabel('allowance.resets') + ' ' + stamp(b.reset_at),
        b.unconfirmed ? uiLabel('personal.balanceHeld') : ''].filter(Boolean).join(' · ');
    }
    function usageLine(u) {
      if (u.state === 'no_data') return uiLabel('meter.no_data');
      return [humanBytes(u.gateway_bytes), uiLabel('meter.sessions') + ' ' + u.sessions,
        text('sent') + ' ' + humanBytes(u.uploaded_bytes), text('received') + ' ' + humanBytes(u.downloaded_bytes),
        uiLabel('meter.failedBytes') + ' ' + humanBytes(u.failed_bytes),
        u.state === 'partial' ? text('incomplete') : ''].filter(Boolean).join(' · ');
    }
    function edit(item, title) {
      if (saving || current !== turn || item.running) return;
      const form = el('form'), enabled = el('input'), limit = el('input'), period = el('select'), expiry = el('input');
      enabled.type = 'checkbox';
      enabled.checked = !!item.budget;
      limit.type = 'text';
      limit.required = true;
      limit.inputMode = 'decimal';
      limit.maxLength = 17;
      limit.value = item.budget ? gb(item.budget.limit_bytes) : '';
      period.append(new Option(uiLabel('group.dayUtc'), 'day'), new Option(uiLabel('group.monthUtc'), 'month'));
      period.value = item.budget?.period || 'month';
      expiry.type = 'date';
      expiry.value = item.expires;
      enabled.onchange = () => { limit.disabled = period.disabled = !enabled.checked; };
      enabled.onchange();
      form.append(el('h3', title), hint(text('periodHint')), label(text('enable'), enabled),
        label(uiLabel('allowance.period'), period), label(uiLabel('allowance.limit'), limit),
        label(text('expiry'), expiry), button(text('save'), () => form.requestSubmit()),
        button(uiLabel('personal.close'), () => editor.replaceChildren()));
      form.onsubmit = async event => {
        event.preventDefault();
        if (saving || current !== turn || !form.isConnected) return;
        const amount = enabled.checked ? bytes(limit.value) : null;
        if (enabled.checked && amount === null) {
          status.textContent = uiLabel('allowance.invalid');
          limit.focus();
          return;
        }
        const body = {...selection(), account_id:item.account_id, revision:item.revision,
          version:item.version, expires:expiry.value, limit_bytes:amount, period:period.value, confirm:true};
        const cost = enabled.checked ? gb(amount) + ' GB · ' + period.selectedOptions[0].textContent : text('missing');
        if (!confirm([text('confirm'), body.provider, store.selectedOptions[0].textContent, title, cost,
            text('expiry') + ' ' + (body.expires || '—')].join('\n'))) return;
        saving = fields.inert = form.inert = report.inert = refresh.disabled = true;
        const id = ++sequence;
        try {
          const result = await request(body);
          if (active(id)) {
            show(result);
            document.dispatchEvent(new CustomEvent('pwb:personal-change'));
          }
        } catch (e) {
          if (active(id)) failed(e);
        } finally {
          saving = fields.inert = form.inert = report.inert = refresh.disabled = false;
        }
      };
      editor.replaceChildren(form);
      enabled.focus();
    }
    function show(data) {
      if (data.schema !== 'provider-ledger/1' || data.storage !== store.value || data.days !== days.valueAsNumber)
        throw new Error();
      editor.replaceChildren();
      status.textContent = text('historyHint', {days:data.days}) + ' · ' + stamp(data.start) + ' – ' + stamp(data.end);
      report.replaceChildren(hint(text('activity') + ' · ' + usageLine(data.total)),
        hint(text('shared') + ' · ' + budgetLine(data.shared_budget, uiLabel('allowance.disabled'))),
        hint(uiLabel('allowance.paymentUnknown')));
      if (data.unassigned.state !== 'no_data') {
        report.append(hint(text('unassigned') + ' · ' + usageLine(data.unassigned)), hint(text('unassignedNote')));
      }
      for (const [index, item] of data.accounts.entries()) {
        const title = text('loginLabel', {number:index + 1}) + ' · personal-' + item.entry_code +
          ' · ' + item.account_id.slice(0,10);
        const row = el('details'), u = item.usage, f = item.forecast;
        row.append(el('summary', title + ' · ' + humanBytes(u.gateway_bytes) + ' · ' +
          (item.expired ? uiLabel('personal.expired') : item.expires || '—')));
        const origins = [...new Set([source(item), ...item.origins.map(source)])];
        row.append(hint(text('source') + ' · ' + origins.join(', ')), hint(usageLine(u)),
          hint(uiLabel('allowance.measuredPeriod') + ' · ' + stamp(u.first_at) + ' – ' + stamp(u.last_at)),
          hint(text('lifetime') + ' · ' + humanBytes(item.lifetime_bytes) +
            (item.lifetime_limit_mb ? ' / ' + item.lifetime_limit_mb + ' MB' : '') +
            (item.prior_hold ? ' · ' + uiLabel('personal.balanceHeld') : '')),
          hint(text('individual') + ' · ' + budgetLine(item.budget, text('missing'))),
          hint(text('expiry') + ' · ' + (item.expires || '—')));
        if (f.projected_bytes !== null) {
          row.append(hint(uiLabel('allowance.atReset') + ' ' + humanBytes(f.projected_bytes) + ' · ' +
            uiLabel('allowance.excess') + ' ' + humanBytes(f.excess_bytes) +
            (f.exhaust_at ? ' · ' + uiLabel('allowance.runsOut') + ' ' + stamp(f.exhaust_at) : '')));
        } else if (item.budget) row.append(hint(uiLabel('allowance.uncertain')));
        if (item.running) row.append(hint(uiLabel('provider.stopThePrivateGatewayBeforeUpdating')));
        else row.append(button(text('edit'), () => edit(item, title)));
        report.append(row);
        if (target?.account_id === item.account_id) {
          row.open = true;
          row.scrollIntoView({block:'center'});
          target = null;
        }
      }
      if (target) {
        status.textContent = quotaText('changed');
        target = null;
      }
      for (const item of data.archived) {
        report.append(hint(text('archived') + ' ' + item.account_id.slice(0,10) + ' · ' +
          item.origins.map(source).join(', ') + ' · ' + usageLine(item.usage)));
      }
    }
    function failed(e) {
      editor.replaceChildren();
      report.replaceChildren();
      status.textContent = e?.code === 'vault_locked' ? uiLabel('provider.unlockThePasswordStore') :
        Object.hasOwn(errors, e?.code) ? uiLabel(errors[e.code]) : text('failed');
    }
    function clear() {
      sequence++;
      status.textContent = '';
      editor.replaceChildren();
      report.replaceChildren();
    }
    async function load(labels) {
      if (saving || current !== turn) return;
      clear();
      const id = sequence;
      try {
        if (labels) {
          list.replaceChildren();
          provider.value = '';
          const data = await request({storage:store.value});
          if (!active(id)) return;
          for (const name of data.providers) list.append(new Option(name,name));
          provider.value = target?.provider || data.providers[0] || '';
          if (!provider.value) { status.textContent = uiLabel('provider.limitEmpty'); return; }
        }
        if (!provider.reportValidity() || !days.reportValidity()) return;
        status.textContent = uiLabel('provider.loading');
        const result = await request(selection());
        if (active(id)) show(result);
      } catch (e) { if (active(id)) failed(e); }
    }
    store.onchange = () => { target = null; load(true); };
    provider.oninput = days.oninput = clear;
    provider.onchange = days.onchange = () => load(false);
    load(true);
  }
  function allowance(preset) {
    const current = ++turn;
    discard();
    let target = preset?.provider && Object.hasOwn(quotaStores, preset.storage) ? preset : null;
    const text = (key, values) => uiLabel('allowance.' + key, values);
    const bar = el('div'), fields = el('div'), form = el('form');
    const storage = el('select'), provider = el('select'), period = el('select');
    const amount = el('input'), summary = el('div'), status = hint('');
    const forecast = el('div'), history = el('input'), outlook = el('div');
    const calculate = button(text('forecast'), estimate);
    const save = button(text('save'), () => form.requestSubmit());
    const remove = button(text('remove'), () => write(null));
    const refresh = button(uiLabel('traffic.refresh'), () => load(true));
    let sequence = 0, writing = false;
    const active = id => current === turn && id === sequence;
    const selected = () => ({storage:storage.value, provider:provider.value});
    const names = {session:'provider.thisSession', file:'personal.encryptedFile', system:'provider.systemPasswordStore'};
    for (const [key, name] of Object.entries(names)) storage.add(new Option(uiLabel(name), key));
    if (target) storage.value = target.storage;
    period.add(new Option(uiLabel('group.dayUtc'), 'day'));
    period.add(new Option(uiLabel('group.monthUtc'), 'month'));
    amount.type = 'text';
    amount.inputMode = 'decimal';
    amount.required = true;
    amount.maxLength = 17;
    amount.autocomplete = 'off';
    amount.name = 'provider-limit-gb';
    history.type = 'number';
    history.name = 'provider-forecast-days';
    history.min = '1';
    history.max = '90';
    history.step = '1';
    history.value = '7';
    history.required = true;
    history.addEventListener('input', () => outlook.replaceChildren());
    outlook.setAttribute('aria-live', 'polite');
    const forecastInputs = el('div');
    forecastInputs.className = 'button-row';
    forecastInputs.append(label(text('historyDays'), history), calculate);
    forecast.append(forecastInputs, outlook);
    status.setAttribute('role','status');
    bar.className = 'card-title';
    bar.append(el('h2', text('title')), refresh, button(uiLabel('personal.close'), reset));
    fields.className = 'field-grid two';
    fields.append(label(uiLabel('provider.storage'), storage), label(uiLabel('personal.provider'), provider));
    form.id = 'provider-budget-form';
    form.append(label(text('period'),period), label(text('limit'),amount), hint(text('hint')), save, remove);
    root.replaceChildren(bar,hint(text('scope')),fields,status,summary,forecast,form);

    function clear() {
      summary.replaceChildren();
      forecast.hidden = true;
      outlook.replaceChildren();
      calculate.disabled = history.disabled = false;
      amount.value = '';
      period.value = 'day';
      form.hidden = true;
      status.textContent = uiLabel('provider.loading');
    }
    function reportError(error) {
      form.hidden = true;
      summary.replaceChildren();
      const code = error?.code;
      status.textContent = code === 'unknown_provider' ? text('unknown') :
        code === 'vault_locked' ? uiLabel('provider.unlockThePasswordStore') :
        Object.hasOwn(errors,code) ? uiLabel(errors[code]) : text('failed');
    }
    function show(data) {
      if (data.storage !== storage.value || data.enabled !== Boolean(data.budget)) throw new Error();
      const b = data.budget;
      const parts = [];
      if (b) {
        if (![b.used_bytes, b.remaining_bytes, b.limit_bytes].every(n => Number.isSafeInteger(n) && n >= 0) ||
            !['day','month'].includes(b.period) || !Number.isFinite(b.reset_at)) throw new Error();
        period.value = b.period;
        amount.value = gb(b.limit_bytes);
        parts.push(text('used') + ' ' + humanBytes(b.used_bytes), text('remaining') + ' ' + humanBytes(b.remaining_bytes),
          text('resets') + ' ' + new Date(b.reset_at * 1000).toISOString().slice(0,10) + ' UTC');
        if (b.unconfirmed) parts.push(uiLabel('personal.balanceHeld'));
        if (b.exhausted) parts.push(uiLabel('personal.budgetExceeded'));
      } else {
        parts.push(text('disabled'));
      }
      summary.textContent = parts.join(' · ');
      status.textContent = data.running ? uiLabel('provider.stopThePrivateGatewayBeforeUpdating') : '';
      save.disabled = period.disabled = amount.disabled = data.running;
      remove.disabled = data.running || !b;
      forecast.hidden = false;
      form.hidden = false;
    }
    function showForecast(data) {
      const f = data.forecast, b = data.budget;
      if (data.storage !== storage.value || f?.schema !== 'provider-budget-forecast/1' ||
          f.days !== history.valueAsNumber || !Array.isArray(f.reasons)) throw new Error();
      const stamp = at => Number.isSafeInteger(at) ?
        new Date(at * 1000).toISOString().slice(0,19).replace('T',' ') + ' UTC' : '—';
      const terms = f.accounts;
      const lines = [
        text('forecastBasis', {days:f.days}),
        text('measured', {bytes:humanBytes(f.measured_bytes), sessions:f.sessions, days:f.measured_days ?? '—'}),
        text('measuredPeriod') + ' · ' + stamp(f.first_measurement_at) + ' – ' + stamp(f.last_measurement_at),
        text('accountTerms', terms) + (terms.next_expiry ? ' · ' + text('nextExpiry') + ' ' + terms.next_expiry : ''),
        text('paymentUnknown')
      ];
      if (f.missing_days) lines.push(text('missingDays', {days:f.missing_days}));
      for (const reason of f.reasons) {
        if (['history_start','no_sessions','session_overlap','unfinished_session','unverified_session'].includes(reason)) {
          lines.push(uiLabel('meter.' + reason));
        }
      }
      if (b?.unconfirmed) lines.push(uiLabel('personal.balanceHeld'));
      if (Number.isSafeInteger(f.daily_bytes)) lines.push(text('dailyUsage') + ' ' + humanBytes(f.daily_bytes));
      if (f.state === 'insufficient') lines.push(text('uncertain'));
      if (Number.isSafeInteger(f.projected_bytes)) {
        lines.push(text('atReset') + ' ' + humanBytes(f.projected_bytes) + ' · ' +
          text('excess') + ' ' + humanBytes(f.excess_bytes) + ' · ' + text('resets') + ' ' + stamp(f.reset_at));
        if (f.exhaust_at !== null) lines.push(text('runsOut') + ' ' + stamp(f.exhaust_at));
      }
      outlook.replaceChildren(...lines.map(hint));
      if (b && !data.running && !b.unconfirmed && b.limit_bytes > 0 &&
          Number.isSafeInteger(f.projected_bytes) && f.projected_bytes > b.limit_bytes) {
        outlook.append(button(text('fillForecast'), () => {
          if (current !== turn || writing || form.hidden || amount.disabled) return;
          period.value = b.period;
          amount.value = gb(f.projected_bytes);
          amount.focus();
        }));
      }
    }
    async function estimate() {
      if (writing || current !== turn || forecast.hidden || calculate.disabled || !history.reportValidity()) return;
      const id = ++sequence;
      calculate.disabled = history.disabled = true;
      outlook.replaceChildren(hint(uiLabel('provider.loading')));
      try {
        const data = await post('budget', {...selected(), forecast_days:history.valueAsNumber});
        if (active(id)) showForecast(data);
      } catch {
        if (active(id)) outlook.replaceChildren(hint(uiLabel('meter.failed')));
      } finally {
        if (active(id)) calculate.disabled = history.disabled = false;
      }
    }
    async function load(labels) {
      if (writing || current !== turn) return;
      const id = ++sequence, mode = storage.value;
      clear();
      try {
        if (labels) {
          const prior = target?.provider || provider.value;
          provider.replaceChildren();
          const listing = await post('budget',{storage:mode});
          if (!active(id)) return;
          if (listing.storage !== mode || !Array.isArray(listing.providers)) throw new Error();
          for (const name of listing.providers) provider.add(new Option(name,name));
          if (target && !listing.providers.includes(prior)) {
            target = null;
            provider.value = '';
            status.textContent = quotaText('changed');
            return;
          }
          target = null;
          if (listing.providers.includes(prior)) provider.value = prior;
          if (!provider.value) { status.textContent = uiLabel('provider.limitEmpty'); return; }
        }
        const data = await post('budget',selected());
        if (active(id)) show(data);
      } catch (error) { if (active(id)) reportError(error); }
    }
    async function write(limit) {
      if (writing || current !== turn || form.hidden || !provider.value ||
          (limit === null ? remove.disabled : save.disabled)) return;
      const body = {...selected(),limit_bytes:limit,confirm:true};
      if (limit !== null) body.period = period.value;
      const chosen = [storage.selectedOptions[0].textContent, provider.value];
      if (limit !== null) chosen.push(gb(limit) + ' GB', period.selectedOptions[0].textContent);
      if (!confirm(text(limit === null ? 'confirmRemove' : 'confirm') + '\n' + chosen.join(' · '))) return;
      const id = ++sequence;
      writing = fields.inert = form.inert = refresh.disabled = true;
      clear();
      try {
        const data = await post('budget',body);
        if (active(id)) show(data);
        quotaAlerts();
      } catch (error) { if (active(id)) reportError(error); }
      finally { writing = fields.inert = form.inert = refresh.disabled = false; }
    }
    storage.onchange = () => { target = null; provider.replaceChildren(); load(true); };
    provider.onchange = () => load(false);
    form.onsubmit = event => {
      event.preventDefault();
      const cap = bytes(amount.value);
      if (cap === null) { status.textContent = text('invalid'); amount.focus(); return; }
      write(cap);
    };
    load(true);
  }

  async function limits() {
    const current = ++turn;
    discard();
    const form = el('form'), message = hint('');
    message.setAttribute('role', 'status');
    const bar = el('div');
    bar.className = 'card-title';
    bar.append(el('h2', uiLabel('provider.limits')), button(uiLabel('traffic.refresh'), limits),
      button(uiLabel('personal.close'), reset));
    const info = hint(''), selector = el('div');
    let destination = 'session';
    root.replaceChildren(bar, selector, info, message, form);
    async function update(payload) {
      if (form.inert || turn !== current) return;
      form.inert = selector.inert = true;
      message.textContent = uiLabel('provider.loading');
      try {
        const state = await post('limits', payload);
        if (turn !== current) return;
        const hasFile = state.file_unlocked && (state.file_providers.length || state.file_limits_invalid);
        if (!hasFile) destination = 'session';
        selector.replaceChildren();
        if (hasFile) {
          const choice = el('select');
          choice.append(new Option(uiLabel('personal.thisSessionOnly'), 'session'),
            new Option(uiLabel('personal.encryptedFile'), 'file'));
          choice.setAttribute('aria-label', uiLabel('personal.passwordStorage'));
          choice.value = destination;
          choice.disabled = state.running;
          choice.addEventListener('change', () => {
            destination = choice.value;
            render(state, false);
          });
          selector.append(choice);
        }
        render(state, Boolean(payload.limits));
      } catch {
        if (turn === current) message.textContent = uiLabel('personal.actionFailedCheckTheInputAnd');
      } finally {
        form.inert = selector.inert = false;
      }
    }
    function render(state, saved) {
      const file = destination === 'file';
      const limits = file ? state.file_limits : (state.session_limits || state.limits);
      const names = file ? state.file_providers : state.providers;
      const invalid = file && state.file_limits_invalid;
      const reset = () => update({storage:destination, limits:{}});
      const resetButton = button(uiLabel(file ? 'provider.limitResetFile' : 'provider.limitReset'), reset);
      form.replaceChildren();
      form.onsubmit = null;
      info.textContent = uiLabel(file ? 'provider.limitPersistentHint' : 'provider.limitHint');
      message.textContent = saved ? uiLabel(file ? 'provider.limitStored' : 'provider.limitSaved') : '';
      if (invalid) {
        message.textContent = uiLabel('provider.limitDamaged');
        if (!state.running) form.append(resetButton);
        return;
      }
      if (!names.length) {
        message.textContent = uiLabel('provider.limitEmpty');
        return;
      }
      const fields = new Map(), rows = el('div');
      rows.className = 'field-grid two';
      for (const name of names) {
        const field = el('input');
        field.type = 'number';
        field.min = '1';
        field.max = String(state.global_limit);
        field.step = '1';
        field.disabled = state.running;
        field.autocomplete = 'off';
        field.placeholder = String(state.global_limit);
        field.value = Object.hasOwn(limits, name) ? limits[name] : '';
        field.setAttribute('aria-label', name);
        const row = el('label');
        row.append(el('span', name), field);
        if (state.file_unlocked) {
          const effective = Object.hasOwn(state.limits, name) ? state.limits[name] : state.global_limit;
          row.append(el('span', uiLabel('provider.limitEffective') + ' ' + effective));
        }
        if (state.running) {
          const count = counts => Object.hasOwn(counts, name) ? counts[name] : 0;
          row.append(el('span', uiLabel('provider.active') + ' ' + count(state.active) + ' · ' +
            uiLabel('provider.queued') + ' ' + count(state.queued)));
        }
        rows.append(row);
        fields.set(name, field);
      }
      form.append(rows);
      if (state.running) return;
      form.onsubmit = event => {
        event.preventDefault();
        if (!form.reportValidity()) return;
        const next = Object.create(null);
        for (const [name, field] of fields) if (field.value) next[name] = field.valueAsNumber;
        update({storage:destination, limits:next});
      };
      form.append(button(uiLabel(file ? 'provider.limitSaveFile' : 'provider.limitSave'), () => form.requestSubmit()),
        resetButton);
    }
    await update({});
  }
  function homeIP(saved = false) {
    const current = ++turn;
    discard();
    const text = (key, values) => uiLabel('bindIP.' + key, values);
    const verifyOnPoll = text('reconcile') + ' · ' + uiLabel('provider.autoSync');
    const bar = el('div'), area = el('div'), message = hint('');
    bar.className = 'card-title';
    bar.append(el('h2', text('title')), button(uiLabel('traffic.refresh'), homeIP),
      button(uiLabel('personal.close'), open));
    message.setAttribute('role', 'status');
    root.replaceChildren(bar, hint(text('setup')), message, area);
    if (saved === true) bar.after(hint(text('saved')));
    function reason(code, seconds) {
      if (['revoked','move_limit','stale_snapshot','paused','protected','inputs'].includes(code)) return text(code);
      if (code === 'poll_settings_changed') return text(code);
      if (code === 'rate_limited' || code === 'poll_wait') return text(code, {seconds});
      if (code === 'account_unavailable' || code === 'vault_unavailable') return text('account');
      if (code === 'sync_already_claimed' || code === 'invalid_home_state') return text('unknown');
      if (code === 'busy') return uiLabel('provider.waitForTheCurrentOperationTo');
      if (['add_unproven','add_not_observed'].includes(code)) return text(code) + ' ' + text('unknown');
      return text('review') + ' (' + code + ')';
    }
    async function request(payload, done) {
      if (current !== turn || area.inert) return;
      area.inert = true;
      message.textContent = uiLabel('provider.loading');
      try {
        const data = await post('allowlist', payload);
        if (current !== turn) return;
        message.textContent = '';
        if (!data.scope && data.error) {
          if (['reconcile','inspect_add'].includes(payload.action) &&
              !['rate_limited','account_unavailable','vault_unavailable','busy','revoked','stale_snapshot',
                'add_unproven','add_not_observed'].includes(data.error)) {
            message.textContent = text('unverified');
            return;
          }
          message.textContent = payload.action === 'status' && data.error !== 'protected' ? text('missing') : reason(data.error, data.wait_seconds);
        } else done(data);
      } catch {
        if (current === turn) message.textContent = text('failure');
      } finally {
        area.inert = false;
      }
    }
    function confirmPhrases(box, phrases, action, submit) {
      box.append(hint(text('type')));
      const inputs = phrases.map(phrase => {
        const input = el('input'), title = el('label');
        input.autocomplete = 'off';
        input.spellcheck = false;
        input.required = true;
        input.maxLength = 255;
        title.append(el('code', phrase), input);
        box.append(title);
        return input;
      });
      const mismatch = () => inputs.some((n,i) => n.value !== phrases[i]);
      const accept = button(text(action), () => {
        if (mismatch()) return;
        const values = inputs.map(n => n.value);
        box.replaceChildren();
        submit(...values);
      });
      accept.disabled = true;
      for (const input of inputs) input.addEventListener('input', () => {
        accept.disabled = mismatch();
      });
      box.append(accept);
    }
    function createPlan() {
      const fields = el('div'), box = el('div');
      area.replaceChildren(el('h3', text('create')), hint(text('instructions')), fields);
      function field(key, max) {
        const input = el(key === 'addresses' ? 'textarea' : 'input'), title = el('label');
        input.required = true;
        input.autocomplete = 'off';
        if (max) {
          input.type = 'number';
          input.min = '1';
          input.max = String(max);
        } else if (key === 'addresses') {
          input.rows = 4;
          input.maxLength = 256;
          input.spellcheck = false;
        } else {
          input.inputMode = 'numeric';
          input.pattern = '[1-9][0-9]{0,18}';
          input.maxLength = 19;
        }
        title.append(el('span', text(key)), input);
        fields.append(title);
        return input;
      }
      const plan = field('planID'), record = field('recordID'), ips = field('addresses');
      const hours = field('hours', 168), moves = field('moves', 16);
      fields.addEventListener('input', () => box.replaceChildren());
      const values = () => ({plan:plan.value, record:record.value, hours:hours.valueAsNumber,
        moves:moves.valueAsNumber, ips:ips.value.trim().split(/\r?\n/).map(s => s.trim())});
      area.append(hint(text('previewHint')), button(text('prepare'), () => {
        box.replaceChildren();
        if (![plan,record,ips,hours,moves].every(n => n.reportValidity())) return;
        const details = values();
        request({action:'prepare', confirm:true, ...details}, data => {
          box.append(hint(text('plan', data)), hint(text('revision', data)), hint(text('record', data)),
            hint(text('created', data)), hint(text('match', data)), hint(data.ips.join(' · ')),
            hint(text('saveRisk')), hint(text('saveHint')));
          confirmPhrases(box, data.phrases, 'save', (ips, save) => {
            if (JSON.stringify(details) !== JSON.stringify(values())) return;
            request({action:'save', ticket:data.ticket, sha256:data.sha256, ips, save, confirm:true},
              () => homeIP(true));
          });
        });
      }), box);
    }
    function readOptions(seconds = 300) {
      const retries = el('select'), interval = el('input');
      for (let n = 0; n <= 9; n++) retries.add(new Option(String(n), String(n)));
      interval.type = 'number';
      interval.min = '60';
      interval.max = '86400';
      interval.value = String(seconds);
      interval.required = true;
      return {retries, interval};
    }
    function verifyMove(data) {
      const {retries, interval} = readOptions();
      const network = el('select'), choice = el('div'), entry = el('input');
      network.add(new Option(text('destination'), ''));
      for (const ip of data.ips) network.add(new Option(ip, ip));
      entry.autocomplete = 'off';
      entry.spellcheck = false;
      entry.maxLength = 128;
      const phrase = () => data.switch_prefix + ' ' + network.value;
      const validate = () => { verify.disabled = !!network.value && entry.value !== phrase(); };
      function selectNetwork() {
        entry.value = '';
        choice.replaceChildren(hint(network.value ? text('switchHint', data) : text('pendingRemoval', data)));
        if (network.value) choice.append(label(phrase(), entry));
        validate();
      }
      network.addEventListener('change', selectNetwork);
      entry.addEventListener('input', validate);
      interval.disabled = true;
      retries.addEventListener('change', () => { interval.disabled = retries.value === '0'; });
      const verify = button(text('reconcile'), () => {
        const more = Number(retries.value);
        const payload = {action:'reconcile', scope:data.scope, removal:data.removal, confirm:true};
        let question = text('confirmReconcile', data);
        if (network.value) {
          if (entry.value !== phrase()) return;
          payload.after_switch = entry.value;
          question += '\n' + text('noAccess', {observed:network.value});
        }
        if (more) {
          if (!interval.reportValidity()) return;
          payload.retry_reads = more;
          payload.interval = interval.valueAsNumber;
          question += '\n' + text('retryTerms', {read_limit:more + 1, interval:payload.interval});
        }
        if (confirm(question)) {
          selectNetwork();
          request(payload, result => result.started ? homeIP() : render(result));
        }
      });
      selectNetwork();
      area.append(label(text('network'), network), choice, label(text('retryReads'), retries),
        label(text('retryInterval'), interval), hint(text('retryHint')), verify);
    }
    function inspectAddition(data) {
      const box = el('div');
      area.append(hint(text('previewHint')), button(text('inspectAdd'), () => {
        box.replaceChildren();
        if (!confirm(text('inspectAdd') + '\n' + text('previewHint'))) return;
        request({action:'inspect_add', scope:data.scope, addition:data.addition, confirm:true}, result => {
          box.append(hint(text('addMatch', result)));
        });
      }), box);
    }
    function render(data) {
      if (data.empty) return createPlan();
      const {scope} = data;
      area.replaceChildren(hint(text('plan', data)), hint(data.ips.join(' · ')));
      if (data.record) area.append(hint(text('record', data)));
      if (data.running && data.state === 'removal_unconfirmed') {
        area.append(hint(text(data.state)), hint(data.verify_only ? text('reconcile') : verifyOnPoll),
          hint(text('previewHint')));
      } else if (['add_unconfirmed','added_no_delete','removal_unconfirmed'].includes(data.state)) {
        area.append(hint(text(data.state)));
        if (!data.removal) area.append(hint(text('unknown')));
      } else if (data.state === 'verified') {
        area.append(hint(text('verified')));
        if (data.authorized_here === false) {
          area.append(hint(text('match', data)), hint(text('noAccess', data)));
          if (data.remaining) area.append(hint(text('paused')));
        }
      }
      if (data.read_limit && (data.running || data.read_attempt)) {
        area.append(hint(text('retryTerms', data)));
        if (data.read_attempt) area.append(hint(text('readProgress', data)));
        if (data.waiting && !data.stopping) area.append(hint(text('readWait', data)));
      }
      if (data.running) {
        if (data.stopping) area.append(hint(t('phase.stopping')));
        else if (!data.verify_only) area.append(hint(text('running', data)));
        if (!data.verify_only) area.append(hint(text('stableProgress', data)));
        if (data.state === 'pending' && data.required === 2) area.append(hint(text('pending')));
        if (!data.stopping) area.append(button(text(data.verify_only ? 'stopReads' : 'pause'), () => {
          request({action:'pause', scope, confirm:true}, render);
        }));
        setTimeout(() => {
          if (current === turn && !area.inert) request({action:'status'}, render);
        }, 3000);
      } else {
        const error = data.blocked || data.error;
        if (data.removal) {
          if (data.error && data.read_limit) area.append(hint(text('unverified')));
          verifyMove(data);
        } else if (data.addition) inspectAddition(data);
        else if (error) area.append(hint(reason(error, data.wait_seconds)));
        if (!data.blocked) review(scope, data.saved_polls);
      }
      if (!data.stopping && data.blocked !== 'revoked') {
        area.append(button(text('revoke'), () => {
          if (confirm(text('confirmRevoke', data))) request({action:'revoke', scope, confirm:true}, render);
        }));
      }
    }
    function review(scope, savedPolls) {
      const {interval, retries} = readOptions(savedPolls?.interval);
      const polls = el('select'), verify = el('input'), box = el('div');
      const resume = el('input');
      for (let n = 2; n <= 10; n++) polls.add(new Option(String(n), String(n)));
      if (savedPolls) {
        area.append(hint(text('savedPolls', savedPolls)));
        if (savedPolls.verify) area.append(hint(verifyOnPoll));
        if (savedPolls.retries) area.append(hint(text('savedRetries', savedPolls)));
        polls.value = String(savedPolls.required);
      }
      resume.type = 'checkbox';
      resume.disabled = polls.value === '2';
      resume.addEventListener('change', () => box.replaceChildren());
      polls.addEventListener('change', () => {
        box.replaceChildren();
        resume.disabled = polls.value === '2';
        if (resume.disabled) resume.checked = false;
      });
      verify.type = 'checkbox';
      retries.disabled = true;
      verify.addEventListener('change', () => {
        box.replaceChildren();
        retries.disabled = !verify.checked;
        if (!verify.checked) retries.value = '0';
      });
      retries.addEventListener('change', () => box.replaceChildren());
      interval.addEventListener('input', () => box.replaceChildren());
      area.append(label(text('interval'), interval), label(text('stablePolls'), polls), hint(text('stableHint')),
        label(text('resumePolls'), resume), label(verifyOnPoll, verify),
        label(text('retryReads'), retries), hint(text('retryHint')), hint(text('previewHint')),
        button(text('preview'), () => {
          box.replaceChildren();
          if (!interval.reportValidity()) return;
          const seconds = interval.valueAsNumber, verify_on_poll = verify.checked, required = Number(polls.value);
          const resumePolls = resume.checked, more = Number(retries.value);
          const preview = {action:'preview', scope, interval:seconds, verify_on_poll, confirm:true};
          if (required !== 2) preview.stable_polls = required;
          if (resumePolls) preview.resume_polls = true;
          if (more) preview.retry_reads = more;
          request(preview, data => {
            if (data.required !== required || resumePolls !== Number.isInteger(data.resume_count)) throw new Error();
            box.append(hint(text('match', data)),
              hint(text(required === 2 ? 'risk' : 'stableRisk', {interval:seconds, required})));
            if (resumePolls) box.append(hint(text('resumeRisk', {matches:data.resume_count})));
            if (more) box.append(hint(text('retryTerms', {read_limit:more + 1, interval:seconds})));
            confirmPhrases(box, data.phrases, 'apply', (ips, maintain) => {
              if (interval.valueAsNumber !== seconds || verify.checked !== verify_on_poll ||
                  resume.checked !== resumePolls || Number(polls.value) !== required ||
                  Number(retries.value) !== more) return;
              request({action:'apply', ticket:data.ticket, ips, maintain, confirm:true}, homeIP);
            });
          });
        }), box);
    }
    request({action:'status'}, render);
  }
  function open() {
    const current = ++turn, source = selected;
    discard();
    const area = el('div'), status = hint(''), select = el('select');
    const progressArea = el('div');
    let progressTurn = 0, lastProgress = '', refreshButton, refreshLabel, resume, resumeHold = false, intervalDraft;
    progressArea.setAttribute('aria-live', 'polite');
    function scheduledResume(account) {
      return storage === 'file' && account?.automatic && account.sync_progress &&
        validDeadline(account.next_sync) ? account.next_sync : 0;
    }
    function showProgress(progress, retryAt = 0, scheduled = 0) {
      resume = progress?.state === 'paused' && typeof progress.can_resume === 'boolean' ? progress : null;
      // A discarded checkpoint leaves the provider deadline in force.
      resumeHold = !!retryAt && (!!resume || resumeHold);
      if (refreshButton) {
        refreshButton.textContent = resume ? uiLabel('providerResume.resume', {page:resume.page}) : refreshLabel;
        refreshButton.disabled = resumeHold || (resume ? !resume.can_resume : !!progress && progress.state !== 'paused');
      }
      const signature = JSON.stringify([progress || null, retryAt, scheduled]);
      if (signature === lastProgress) return;
      lastProgress = signature;
      progressArea.replaceChildren();
      if (!supportsPages(source, storage) || !progress) return;
      progressArea.append(pageProgress(progress, source, storage, ok => {
        // A late stop response must not overwrite a completed refresh or a provider pause.
        if (current !== turn || lastProgress !== signature) return;
        progressTurn++;
        showProgress(null, retryAt);
        status.textContent = uiLabel(ok ? 'providerResume.discarded' : 'provider.theListChangedOrThePreview');
        readProgress(progressTurn, retryAt);
      }));
      if (resume) {
        if (scheduled) {
          progressArea.append(hint(uiLabel('webshareAutoResume', {
            date:new Date(Math.max(scheduled, retryAt) * 1000).toLocaleString(lang)
          })));
        }
        progressArea.append(button(uiLabel('providerResume.checkStatus'), () => {
          if (current === turn && !area.inert) readProgress(++progressTurn, retryAt, !!scheduled);
        }));
        if (!resume.can_resume && !retryAt) progressArea.append(hint(uiLabel('provider.waitForTheCurrentOperationTo')));
      }
    }
    function checkAfterPause(id, until, scheduled, now = Date.now() / 1000) {
      // The desktop timer owns automatic refresh. The panel only reads local state.
      clearTimeout(pauseTimer);
      const at = resumeHold && validDeadline(until) ? until : resume && scheduled;
      if (at) {
        const delay = Math.min(2147483647, Math.max(at === until ? 1000 : 3000, Math.ceil((at - now) * 1000)));
        pauseTimer = setTimeout(() => readProgress(id, until, !!scheduled), delay);
      }
    }
    async function readProgress(id, retryAt = 0, watching = false) {
      if (current !== turn || id !== progressTurn || !supportsPages(source, storage)) return;
      try {
        const data = await post('calendar', {});
        if (current !== turn || id !== progressTurn) return;
        const account = data.items.find(item => item.connected && item.source === source &&
          item.storage === storage);
        const progress = account?.sync_progress;
        if (retryAt && data.as_of >= retryAt) {
          retryAt = 0;
          status.textContent = '';
        }
        // A progress snapshot can fill in a missing deadline or extend the
        // displayed pause, but must never shorten the refresh response's hold.
        const until = account?.rate_limited_until;
        if (account?.error === 'provider_rate' && validDeadline(until) &&
            until > retryAt && until > (data.as_of ?? 0)) {
          retryAt = until;
        }
        if (retryAt) status.textContent = errorText('provider_rate', source, retryAt);
        else if (watching && progress) {
          status.textContent = progress.state === 'paused' && account.error ? errorText(account.error, source) : '';
        }
        const scheduled = scheduledResume(account);
        showProgress(progress, retryAt, scheduled);
        checkAfterPause(id, retryAt, scheduled, data.as_of);
        if (data.busy && progress && progress.state !== 'paused') {
          setTimeout(() => readProgress(id, retryAt, watching), 750);
        } else if (watching && !progress && !retryAt && !area.inert) {
          // Refresh the count and review action without losing an edited interval.
          const draft = intervalDraft?.();
          await run('status', {}, value => render(value, draft));
        }
      } catch {
        // A missing progress sample must not retry the provider request.
      }
    }
    select.append(new Option(uiLabel('provider.thisSession'), 'session'),
                  new Option(uiLabel('personal.encryptedFile'), 'file'),
                  new Option(uiLabel('provider.systemPasswordStore'), 'system'));
    select.value = storage;
    const picker = el('select');
    for (const [id, name] of Object.entries(names)) picker.append(new Option(name, id));
    picker.value = source;
    picker.addEventListener('change', () => { selected = picker.value; open(); });
    const bar = el('div');
    bar.className = 'button-row';
    bar.append(label(uiLabel('personal.provider'), picker), label(uiLabel('provider.storage'), select),
               button(uiLabel('personal.close'), reset));
    status.setAttribute('role', 'status');
    if (source === 'webshare') bar.append(button(uiLabel('bindIP.title'), homeIP));
    root.replaceChildren(bar, status, progressArea, area);
    select.addEventListener('change', () => { storage = select.value; open(); });
    const residential = source === 'iproyalresi';
    const local = source === 'iproyal';
    const oxy = source === 'oxylabs';
    const dedicated = source === 'websharededicated';
    const guard = uiLabel(dedicated ? 'provider.dedicatedGuard' : local ? 'provider.iproyalGuard' : oxy ? 'provider.oxyGuard' :
      'provider.syncReplacesOrRemovesProviderManaged');
    const exportFile = protocol => 'private-imports/iproyal-' + protocol + '.txt';
    function counts(plan) {
      return (uiLabel('provider.new') + ' ') + plan.added + (' ' + uiLabel('provider.changed') + ' ') + plan.changed +
        (' ' + uiLabel('provider.unchanged') + ' ') + plan.unchanged + (' ' + uiLabel('provider.removed') + ' ') + plan.removed +
        (' ' + uiLabel('provider.manualMatchesSkipped') + ' ') + plan.skipped;
    }
    function reviewLines(plan) {
      if (!plan.review_counts) return [counts(plan)];
      const values = {added:plan.added, removed:plan.removed, changed:plan.changed, skipped:plan.skipped,
        ...plan.review_counts};
      return [uiLabel('provider.reviewTotals', values), uiLabel('provider.reviewRemovals', values),
        uiLabel('provider.reviewChangesByType', values), uiLabel('provider.reviewKept', values)];
    }
    async function run(action, fields, done) {
      if (current !== turn || area.inert) return;
      const mode = storage;
      const id = ++progressTurn;
      if (action === 'refresh' && supportsPages(source, storage)) {
        showProgress(null);
        setTimeout(() => readProgress(id), 250);
      }
      picker.disabled = select.disabled = area.inert = true;
      status.textContent = uiLabel('provider.loading');
      try {
        const data = await post(action, {storage:mode, source, ...fields});
        if (current !== turn) {
          if (data.ticket) post('discard', {ticket:data.ticket, storage:mode, source}).catch(() => {});
          return;
        }
        progressTurn++;
        showProgress(null, data.rate_limited_until);
        status.textContent = data.cancelled ? uiLabel('providerResume.discarded') : '';
        if (data.cancelled) render(data);
        else done(data);
      } catch (e) {
        if (current === turn) {
          status.textContent = errorText(e?.code, source, e?.retryAt);
          if (action === 'refresh') readProgress(++progressTurn, e?.retryAt);
        }
      } finally { picker.disabled = select.disabled = area.inert = false; }
    }
    function changed(data) {
      pending = null;
      render(data);
      if (data.added !== undefined) status.textContent = counts(data);
      document.dispatchEvent(new CustomEvent('pwb:provider-change'));
    }
    function render(data, draft) {
      area.replaceChildren();
      refreshButton = intervalDraft = null;
      if (storage === 'file' && !data.file_unlocked) {
        area.append(hint(uiLabel('provider.unlockTheEncryptedFileFirst')));
        return;
      }
      if (data.pending_cleanup) {
        area.append(hint(uiLabel('provider.someCredentialsStillNeedDeletionUnlock')),
          button(uiLabel('provider.retryCleanup'), () => run('cleanup', {confirm:true}, render)));
      }
      if (!data.connected && storage === 'system' && !data.system_available) {
        area.append(hint(uiLabel('provider.systemVaultUnavailableSelectThisSession')));
        return;
      }
      const auto = el('input');
      auto.type = 'checkbox';
      auto.checked = !!data.automatic;
      const savedMinutes = data.interval_minutes ?? 60;
      const interval = el('input');
      interval.type = 'number';
      interval.required = true;
      interval.min = '15';
      interval.max = '1440';
      interval.step = '1';
      interval.value = draft ?? String(savedMinutes);
      intervalDraft = () => interval.valueAsNumber === savedMinutes ? null : interval.value;
      const schedule = el('div'), opt = label('', auto);
      schedule.className = 'field-grid two';
      schedule.append(opt, label(uiLabel('provider.intervalMinutes'), interval));
      const save = button(uiLabel('provider.saveSchedule'), () => {
        if (!interval.reportValidity() || (auto.checked && !confirmSchedule())) return;
        run('configure', {interval_minutes:interval.valueAsNumber, confirm:true}, render);
      });
      function confirmSchedule() {
        return confirm(uiLabel('provider.confirmSchedule', {minutes:interval.valueAsNumber}) + '\n' + guard);
      }
      function editInterval() {
        opt.querySelector('span').textContent = uiLabel(interval.valueAsNumber === 60 ?
          'provider.refreshEveryHourWhileWorkbenchRuns' : 'provider.autoSync');
        save.disabled = interval.valueAsNumber === savedMinutes;
      }
      interval.addEventListener('input', editInterval);
      editInterval();
      if (data.connected) {
        area.append(hint((uiLabel('provider.managedEntries') + ' ') + data.count +
          (' ' + uiLabel('provider.lastSuccessfulSync') + ' ') + new Date(data.last_sync * 1000).toLocaleString(lang)));
        if (local && ['http', 'socks5'].includes(data.protocol)) {
          area.append(el('code', exportFile(data.protocol)));
        }
        if (residential && data.gateway) {
          area.append(hint(uiLabel('provider.iproyalResiStatus', {gateway:data.gateway})),
            hint(uiLabel('provider.iproyalResiUse')));
        }
        if (source === 'decodo' && data.usage_gb) {
          const {used, limit} = data.usage_gb;
          if (Number.isFinite(used) && (limit === null || Number.isFinite(limit))) {
            area.append(hint(uiLabel('provider.decodoUsage', {used:String(used)}) + ' · ' +
              (limit === null ? uiLabel('provider.decodoNoLimit') : uiLabel('provider.decodoLimit', {limit:String(limit)}))));
          }
        }
        if (data.error && !data.cancelled) status.textContent = errorText(data.error, source, data.rate_limited_until);
        auto.addEventListener('change', () => {
          const enabled = auto.checked;
          auto.checked = !enabled;
          if (enabled && (!interval.reportValidity() || !confirmSchedule())) return;
          // A pause leaves both the previous period and its due date intact.
          const fields = {automatic:enabled, confirm:true};
          if (enabled) fields.interval_minutes = interval.valueAsNumber;
          run('configure', fields, render);
        });
        const review = el('div');
        function refresh() {
          const fields = resume ? {progress_id:resume.progress_id, confirm:true} : {};
          discard();
          review.replaceChildren();
          run('refresh', fields, result => {
            if (!result.review) return changed(result);
            pending = {ticket:result.ticket, storage, source};
            const details = reviewLines(result);
            review.append(hint(errorText('provider_reduced', source)), ...details.map(hint),
              button(uiLabel('provider.apply'), () => {
                if (confirm([names[source], ...details, guard].join('\n'))) {
                  run('apply', {ticket:result.ticket, confirm:true}, changed);
                }
              }), button(uiLabel('personal.close'), () => { discard(); review.replaceChildren(); }));
          });
        }
        refreshLabel = data.error === 'provider_reduced' ? uiLabel('provider.review') :
          providerText('provider.refreshWebshare', source);
        refreshButton = button(refreshLabel, refresh);
        const scheduled = scheduledResume(data);
        showProgress(data.sync_progress, data.rate_limited_until, scheduled);
        checkAfterPause(progressTurn, data.rate_limited_until, scheduled);
        if (data.sync_progress && data.sync_progress.state !== 'paused') {
          const id = ++progressTurn;
          setTimeout(() => readProgress(id, 0, !!scheduled), 750);
        }
        area.append(hint(guard), schedule, save, review, refreshButton,
          button(uiLabel('provider.disconnectAccount'), () => {
            const message = local ? 'provider.iproyalDisconnect' : oxy ? 'provider.oxyDisconnect' :
              'provider.removeTheApiKeyAndKeep';
            if (confirm(uiLabel(message))) run('disconnect', {confirm:true}, changed);
          }));
        return;
      }
      const input = el(local ? 'select' : 'input'), preview = el('div');
      input.required = true;
      if (local) {
        for (const protocol of ['http', 'socks5']) {
          input.append(new Option(protocol.toUpperCase() + ' · ' + exportFile(protocol), protocol));
        }
      } else {
        input.type = 'password';
        input.autocomplete = 'off';
        input.maxLength = 1024;
        input.spellcheck = false;
      }
      const title = el('label', local ? uiLabel('provider.iproyalProtocol') :
        residential ? uiLabel('provider.iproyalResiKey') : oxy ? uiLabel('provider.oxyUser') :
          providerText('provider.webshareApiKey', source));
      title.append(input);
      const login = source === 'decodo' ? input.cloneNode() : null;
      const secret = (source === 'proxycheap' || login) ? input.cloneNode() : null;
      const notice = {proxycheap:'provider.cheapHint', proxyseller:'provider.sellerHint',
        decodo:'provider.decodoHint', iproyal:'provider.iproyalHint', iproyalresi:'provider.iproyalResiHint',
        oxylabs:'provider.oxyHint', websharededicated:'provider.dedicatedHint', webshare:'provider.readTheDirectProxyListFrom'};
      area.append(hint(uiLabel(notice[source])), title);
      const extraInputs = {};
      if (dedicated) {
        input.maxLength = 1025;
        const field = input.cloneNode();
        field.inputMode = 'numeric';
        field.pattern = '[1-9][0-9]{0,18}';
        field.maxLength = 20;
        field.addEventListener('input', invalidate);
        extraInputs.plan_id = field;
        area.append(label(uiLabel('provider.dedicatedPlan'), field));
      }
      if (oxy) {
        // Leave room for overflow so a long paste cannot silently become a
        // different valid UUID, login or password before server validation.
        input.maxLength = 1025;
        for (const [key, name] of [['api_password', 'oxyPassword'], ['list_uuid', 'oxyList'],
          ['proxy_username', 'oxyProxyUser'], ['proxy_password', 'oxyProxyPassword']]) {
          const field = input.cloneNode(), title = el('label', uiLabel('provider.' + name));
          field.addEventListener('input', invalidate);
          extraInputs[key] = field;
          title.append(field);
          area.append(title);
        }
      }
      const protocol = residential ? el('select') : null;
      if (protocol) {
        protocol.required = true;
        protocol.append(new Option(uiLabel('provider.iproyalResiSelect'), ''),
          new Option('HTTP · geo.iproyal.com:12321', 'http'), new Option('SOCKS5 · geo.iproyal.com:32325', 'socks5'));
        protocol.addEventListener('change', invalidate);
        area.append(label(uiLabel('provider.iproyalResiProtocol'), protocol), hint(uiLabel('provider.iproyalResiUse')));
      }
      if (login) {
        login.maxLength = 255;
        const loginLabel = el('label', uiLabel('provider.decodoUser'));
        loginLabel.append(login);
        area.append(loginLabel);
      }
      if (secret) {
        const secretLabel = el('label', uiLabel(login ? 'provider.decodoPassword' : 'provider.secret'));
        secretLabel.append(secret);
        area.append(secretLabel);
      }
      function invalidate() {
        status.textContent = '';
        preview.replaceChildren();
        discard();
      }
      input.addEventListener(local ? 'change' : 'input', invalidate);
      login?.addEventListener('input', invalidate);
      secret?.addEventListener('input', invalidate);
      area.append(button(uiLabel('provider.previewList'), () => {
          if (!input.reportValidity() || (protocol && !protocol.reportValidity()) || (login && !login.reportValidity()) ||
              (secret && !secret.reportValidity()) || Object.values(extraInputs).some(field => !field.reportValidity())) return;
          const fields = local ? {protocol:input.value} : oxy ? {api_username:input.value} : {key:dedicated ? input.value : input.value.trim()};
          for (const [key, field] of Object.entries(extraInputs)) {
            fields[key] = field.value;
            field.value = '';
          }
          if (protocol) fields.protocol = protocol.value;
          if (login) {
            fields.username = login.value.trim();
            login.value = '';
          }
          if (secret) {
            fields.secret = login ? secret.value : secret.value.trim();
            secret.value = '';
          }
          if (!local) input.value = '';
          invalidate();
          run('preview', fields, result => {
            pending = {ticket:result.ticket, storage, source};
            if (result.residential) preview.append(hint(uiLabel('provider.iproyalResiPlan', result.residential)));
            preview.append(hint(counts(result)), hint(guard), schedule,
              button(uiLabel('provider.connectAndImport'), () => {
                if (!interval.reportValidity() || (auto.checked && !confirmSchedule())) return;
                run('connect', {ticket:result.ticket, automatic:auto.checked,
                  interval_minutes:interval.valueAsNumber, confirm:true}, changed);
              }));
          });
        }), preview);
    }
    run('status', {}, render);
  }
  document.addEventListener('pwb:language', reset);
  document.addEventListener('pwb:vault-change', reset);
  document.addEventListener('pwb:tab', () => { if (currentTab !== 'sources') reset(); });
  window.addEventListener('pagehide', reset);
  reset();
})();
