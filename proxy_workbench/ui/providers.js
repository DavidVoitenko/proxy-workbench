(() => {
  'use strict';
  const root = document.getElementById('personal-providers');
  if (!root) return;
  const errors = {
    provider_key: 'provider.checkYourApiKeyAndPlan',
    provider_format: 'provider.theProviderSentAnIncompleteOr',
    provider_limit: 'provider.theListExceedsTheTimeSize',
    provider_rate: 'provider.theProviderRequestedAPauseTry',
    provider_reduced: 'provider.fewer',
    provider_empty: 'provider.noValidEntriesThePreviousList',
    provider_conflict: 'provider.checkExistingAddressesOrDisconnectThe',
    vault_unavailable: 'provider.unlockThePasswordStore',
    busy: 'provider.waitForTheCurrentOperationTo',
    disconnect_first: 'provider.stopThePrivateGatewayBeforeUpdating',
    preview_expired: 'provider.theListChangedOrThePreview',
  };
  const names = {webshare:'Webshare', proxycheap:'Proxy-Cheap', proxyseller:'Proxy-Seller'};
  const providerText = (key, source) => uiLabel(key).replace('Webshare', names[source]);
  const errorText = (code, source) => Object.hasOwn(errors, code) ? uiLabel(errors[code]) :
    providerText('provider.couldNotUpdateWebshareCheckThe', source);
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
  let turn = 0, pending, storage = 'session', selected = 'webshare';
  function discard() {
    if (pending) post('discard', pending).catch(() => {});
    pending = null;
  }
  function reset() {
    turn++;
    discard();
    root.replaceChildren(button(uiLabel('provider.providersWebshare') + ' · Proxy-Cheap · Proxy-Seller', () => open()),
      button(uiLabel('provider.limits'), limits));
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
  function open() {
    const current = ++turn, source = selected;
    discard();
    const area = el('div'), status = hint(''), select = el('select');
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
    root.replaceChildren(bar, status, area);
    select.addEventListener('change', () => { storage = select.value; open(); });
    const guard = uiLabel('provider.syncReplacesOrRemovesProviderManaged');
    function counts(plan) {
      return (uiLabel('provider.new') + ' ') + plan.added + (' ' + uiLabel('provider.changed') + ' ') + plan.changed +
        (' ' + uiLabel('provider.unchanged') + ' ') + plan.unchanged + (' ' + uiLabel('provider.removed') + ' ') + plan.removed +
        (' ' + uiLabel('provider.manualMatchesSkipped') + ' ') + plan.skipped;
    }
    async function run(action, fields, done) {
      if (current !== turn || area.inert) return;
      const mode = storage;
      picker.disabled = select.disabled = area.inert = true;
      status.textContent = uiLabel('provider.loading');
      try {
        const data = await post(action, {storage:mode, source, ...fields});
        if (current !== turn) {
          if (data.ticket) post('discard', {ticket:data.ticket, storage:mode, source}).catch(() => {});
          return;
        }
        status.textContent = '';
        done(data);
      } catch (e) {
        if (current === turn) status.textContent = errorText(e?.code, source);
      } finally { picker.disabled = select.disabled = area.inert = false; }
    }
    function changed(data) {
      pending = null;
      render(data);
      if (data.added !== undefined) status.textContent = counts(data);
      document.dispatchEvent(new CustomEvent('pwb:provider-change'));
    }
    function render(data) {
      area.replaceChildren();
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
      const opt = label(uiLabel('provider.refreshEveryHourWhileWorkbenchRuns'), auto);
      if (data.connected) {
        area.append(hint((uiLabel('provider.managedEntries') + ' ') + data.count +
          (' ' + uiLabel('provider.lastSuccessfulSync') + ' ') + new Date(data.last_sync * 1000).toLocaleString(lang)));
        if (data.error) area.append(hint(errorText(data.error, source)));
        auto.addEventListener('change', () => {
          if (auto.checked && !confirm(guard)) { auto.checked = false; return; }
          const enabled = auto.checked;
          auto.checked = !enabled;
          run('configure', {automatic:enabled, confirm:true}, render);
        });
        const review = el('div');
        function refresh() {
          discard();
          review.replaceChildren();
          run('refresh', {}, result => {
            if (!result.review) return changed(result);
            pending = {ticket:result.ticket, storage, source};
            const details = counts(result);
            review.append(hint(uiLabel('provider.fewer')), hint(details),
              button(uiLabel('provider.apply'), () => {
                if (confirm(names[source] + '\n' + details + '\n' + guard)) {
                  run('apply', {ticket:result.ticket, confirm:true}, changed);
                }
              }), button(uiLabel('personal.close'), () => { discard(); review.replaceChildren(); }));
          });
        }
        area.append(hint(guard), opt, review,
          button(data.error === 'provider_reduced' ? uiLabel('provider.review') :
            providerText('provider.refreshWebshare', source), refresh),
          button(uiLabel('provider.disconnectAccount'), () => {
            if (confirm(uiLabel('provider.removeTheApiKeyAndKeep'))) run('disconnect', {confirm:true}, changed);
          }));
        return;
      }
      const input = el('input'), preview = el('div');
      input.type = 'password';
      input.autocomplete = 'off';
      input.maxLength = 1024;
      input.required = true;
      input.spellcheck = false;
      const title = el('label', providerText('provider.webshareApiKey', source));
      title.append(input);
      const secret = source === 'proxycheap' ? input.cloneNode() : null;
      const notice = {proxycheap:'provider.cheapHint', proxyseller:'provider.sellerHint',
        webshare:'provider.readTheDirectProxyListFrom'};
      area.append(hint(uiLabel(notice[source])), title);
      if (secret) {
        const secretLabel = el('label', uiLabel('provider.secret'));
        secretLabel.append(secret);
        area.append(secretLabel);
      }
      function invalidate() {
        preview.replaceChildren();
        discard();
      }
      input.addEventListener('input', invalidate);
      secret?.addEventListener('input', invalidate);
      area.append(button(uiLabel('provider.previewList'), () => {
          if (!input.reportValidity() || (secret && !secret.reportValidity())) return;
          const fields = {key:input.value.trim()};
          if (secret) {
            fields.secret = secret.value.trim();
            secret.value = '';
          }
          input.value = '';
          invalidate();
          run('preview', fields, result => {
            pending = {ticket:result.ticket, storage, source};
            preview.append(hint(counts(result)), hint(guard), opt,
              button(uiLabel('provider.connectAndImport'), () => {
                if (auto.checked && !confirm(guard)) return;
                run('connect', {ticket:result.ticket, automatic:auto.checked, confirm:true}, changed);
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
