(() => {
  'use strict';
  const root = document.getElementById('personal-providers');
  if (!root) return;
  const errors = {
    provider_key: 'provider.checkYourApiKeyAndPlan',
    provider_format: 'provider.theProviderSentAnIncompleteOr',
    provider_limit: 'provider.theListExceedsTheTimeSize',
    provider_rate: 'provider.theProviderRequestedAPauseTry',
    provider_empty: 'provider.noValidEntriesThePreviousList',
    provider_conflict: 'provider.checkExistingAddressesOrDisconnectThe',
    vault_unavailable: 'provider.unlockThePasswordStore',
    busy: 'provider.waitForTheCurrentOperationTo',
    disconnect_first: 'provider.stopThePrivateGatewayBeforeUpdating',
    preview_expired: 'provider.theListChangedOrThePreview',
  };
  const errorText = code => Object.hasOwn(errors, code) ? uiLabel(errors[code]) :
    uiLabel('provider.couldNotUpdateWebshareCheckThe');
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
  let turn = 0, pending, storage = 'session';
  function discard() {
    if (pending) post('discard', pending).catch(() => {});
    pending = null;
  }
  function reset() {
    turn++;
    discard();
    root.replaceChildren(button(uiLabel('provider.providersWebshare'), () => open()));
  }
  function open() {
    const current = ++turn;
    discard();
    const area = el('div'), status = hint(''), select = el('select');
    select.append(new Option(uiLabel('provider.thisSession'), 'session'),
                  new Option(uiLabel('personal.encryptedFile'), 'file'),
                  new Option(uiLabel('provider.systemPasswordStore'), 'system'));
    select.value = storage;
    const bar = el('div');
    bar.className = 'button-row';
    bar.append(el('h2', 'Webshare'), label(uiLabel('provider.storage'), select),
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
      select.disabled = area.inert = true;
      status.textContent = uiLabel('provider.loading');
      try {
        const data = await post(action, {storage:mode, ...fields});
        if (current !== turn) {
          if (data.ticket) post('discard', {ticket:data.ticket, storage:mode}).catch(() => {});
          return;
        }
        status.textContent = '';
        done(data);
      } catch (e) {
        if (current === turn) status.textContent = errorText(e?.code);
      } finally { select.disabled = area.inert = false; }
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
        if (data.error) area.append(hint(errorText(data.error)));
        auto.addEventListener('change', () => {
          if (auto.checked && !confirm(guard)) { auto.checked = false; return; }
          const enabled = auto.checked;
          auto.checked = !enabled;
          run('configure', {automatic:enabled, confirm:true}, render);
        });
        area.append(hint(guard), opt,
          button(uiLabel('provider.refreshWebshare'), () => run('refresh', {}, changed)),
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
      const title = el('label', uiLabel('provider.webshareApiKey'));
      title.append(input);
      area.append(hint(uiLabel('provider.readTheDirectProxyListFrom')),
        title, button(uiLabel('provider.previewList'), () => {
          if (!input.reportValidity()) return;
          const key = input.value.trim();
          input.value = '';
          preview.replaceChildren();
          discard();
          run('preview', {key}, result => {
            pending = {ticket:result.ticket, storage};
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
