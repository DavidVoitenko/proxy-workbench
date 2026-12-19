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
  // @include quota-monitor.js
  // @include calendar.js
  // @include usage-and-invoices.js
  // @include budget-and-limits.js
  // @include home-address.js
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
