(() => {
  'use strict';
  const root = document.getElementById('personal-proxies');
  if (!root) return;

  const post = (action, body) => api('/api/personal/' + action, body, {timeoutMs:120000});
  const statuses = {
    unchecked: 'personal.unchecked', passed: 'personal.working3',
    failed: 'personal.checkFailed', auth_failed: 'personal.wrongLoginOrPassword',
    auth_required: 'personal.loginRequired', dns_error: 'personal.domainNotResolved',
    unavailable: 'personal.unavailable', blocked: 'personal.blocked',
    expired: 'personal.expired', timeout: 'personal.timedOut',
    target_unavailable: 'personal.targetUnavailable', network_down: 'personal.networkDown',
    vault_locked: 'personal.passwordStoreLocked',
    delete_pending: 'personal.passwordDeletionPending',
    geo_unavailable: 'personal.localCountryDatabaseUnavailableExitCountry',
  };
  const reasons = {
    invalid_address: 'personal.invalidAddress',
    invalid_credentials: 'personal.invalidLoginOrPasswordFormat',
    unsupported_scheme: 'personal.unsupportedProtocol',
    duplicate: 'personal.duplicate', conflicting_password: 'personal.differentPasswordsForOneLogin',
    too_long: 'personal.lineTooLong',
  };
  const errors = {
    preview_expired: 'personal.previewExpiredPasteTheListOr',
    invalid_size: 'personal.chooseAFileUpTo2',
    too_many_rows: 'personal.importUpTo1000Lines',
    invalid_metadata: 'personal.checkTheProviderAndNoteDo',
    invalid_credentials: reasons.invalid_credentials,
    invalid_target: 'personal.enterAnHttpOrHttpsAddress',
    vault_unavailable: 'personal.passwordStoreUnavailable',
    busy: 'personal.waitForTheCurrentCheckTo',
    check_first: 'personal.checkThisProxyFirst',
    disconnect_first: 'personal.stopThePrivateGatewayFirst',
    provider_conflict: 'personal.disconnectTheProviderBeforeChangingManaged',
    vault_password: 'personal.use12To1024Characters',
    vault_unauthorized: 'personal.wrongPassphraseOrDamagedFile',
    vault_changed: 'personal.theFileChangedOnDiskReopen',
    vault_write: 'personal.unableToSaveCheckDiskSpace',
    vault_size: 'personal.theEncryptedFileExceeds64Mb',
    mixed_storage: 'personal.editEncryptedEntriesSeparately',
  };

  function node(tag, className = '', ...children) {
    const element = document.createElement(tag);
    if (className) element.className = className;
    element.append(...children);
    return element;
  }
  function button(label, action, kind = 'light') {
    const b = node('button', 'button ' + kind, label);
    b.type = 'button';
    b.addEventListener('click', action);
    return b;
  }
  function input(type) {
    const field = node('input');
    field.type = type;
    field.autocomplete = type === 'password' ? 'new-password' : 'off';
    return field;
  }
  const label = (title, field) => field.type === 'checkbox'
    ? node('label', 'check-label', field, node('span', '', title))
    : node('label', '', node('span', '', title), field);
  const hint = text => node('p', 'hint', text);
  const counter = (name, count) => node('span', 'imp-counter', name, node('b', '', String(count)));
  const providerTitle = () => uiLabel('personal.provider');
  const noteTitle = () => uiLabel('personal.note');
  const expiryTitle = () => uiLabel('personal.paidUntil');
  const limitTitle = () => uiLabel('personal.trafficLimitMb');
  const sessionTitle = () => uiLabel('personal.thisSessionOnly');
  const systemTitle = () => uiLabel('personal.systemPasswordStore');
  const fileTitle = () => uiLabel('personal.encryptedFile');
  const warning = () => uiLabel('personal.useOnlyTrustedProxiesTheOperator');

  function metadata(initial = {}) {
    const provider = input('text'), note = input('text'), expires = input('date'), limit = input('number');
    provider.value = initial.provider || '';
    provider.maxLength = 80;
    note.value = initial.note || '';
    note.maxLength = 500;
    expires.value = initial.expires || '';
    limit.min = '0';
    limit.max = '1000000000000';
    limit.step = '1';
    limit.value = initial.limit_mb || '';
    const fields = node('div', 'field-grid two', label(providerTitle(), provider), label(noteTitle(), note),
      label(expiryTitle(), expires), label(limitTitle(), limit));
    return {fields, values() {
      if (!expires.reportValidity() || !limit.reportValidity()) return null;
      return {provider:provider.value.trim(), note:note.value.trim(), expires:expires.value, limit_mb:Number(limit.value)};
    }};
  }

  // A new panel owns each visit. Late responses cannot repopulate a closed view.
  let panel, timer, ticket;
  function discard(token) {
    if (token) post('discard', {ticket:token}).catch(() => {});
  }
  function reset() {
    clearTimeout(timer);
    discard(ticket);
    ticket = null;
    panel = null;
    root.replaceChildren(node('div', 'button-row',
      button(uiLabel('personal.addMyProxies'), () => openPanel(add), 'primary'),
      button(uiLabel('personal.myProxies'), () => openPanel(list)),
      button(fileTitle(), () => openPanel(vault))));
  }
  function openPanel(build) {
    reset();
    const area = node('div'), status = node('p', 'hint');
    status.setAttribute('role', 'status');
    panel = area;
    root.append(node('div', 'card-title',
      node('h2', '', build === vault ? fileTitle() :
        build === add ? uiLabel('personal.addMyProxies') : uiLabel('personal.myProxies')),
      button(uiLabel('personal.close'), reset)), status, area);
    const active = () => panel === area;
    async function run(task, done) {
      if (!active() || area.inert) return;
      area.inert = true;
      status.textContent = uiLabel('personal.working');
      try {
        const data = await task();
        if (!active()) {
          if (build === add) discard(data?.ticket);
          return;
        }
        status.textContent = '';
        done(data);
      } catch (error) {
        if (active()) status.textContent = Object.hasOwn(errors, error?.code) ? uiLabel(errors[error.code]) : uiLabel('personal.actionFailedCheckTheInputAnd');
      } finally {
        area.inert = false;
      }
    }
    build(area, status, run, active);
  }

  function vault(area, status, run) {
    function render(data) {
      area.replaceChildren();
      if (!data.supported) {
        area.append(hint(uiLabel('personal.encryptedStorageRequiresThePackagedCryptography')));
        return;
      }
      if (data.unlocked) {
        area.append(hint(uiLabel('personal.unlockedForThisAppUntilLocked')),
          button(uiLabel('personal.lockFile'), () => run(() => post('vault-lock', {}), done)));
        return;
      }
      const password = input('password'), repeat = input('password');
      password.required = true;
      password.minLength = 12;
      password.maxLength = repeat.maxLength = 1024;
      area.append(hint(uiLabel('personal.personalPwvHoldsTheAddressesNotes')),
        label(uiLabel('personal.passphrase'), password));
      if (!data.exists) area.append(label(uiLabel('personal.repeatPassphrase'), repeat));
      area.append(button(data.exists ? uiLabel('personal.unlockFile') : uiLabel('personal.createEncryptedFile'), () => {
        if (!password.reportValidity()) return;
        if (!data.exists && password.value !== repeat.value) {
          status.textContent = uiLabel('personal.passphrasesDiffer');
          repeat.value = '';
          return;
        }
        const value = password.value;
        password.value = repeat.value = '';
        run(() => post(data.exists ? 'vault-unlock' : 'vault-create', {password:value, confirm:true}), done);
      }, 'primary'));
      password.focus();
    }
    function done(data) {
      document.dispatchEvent(new CustomEvent('pwb:vault-change'));
      render(data);
    }
    run(() => post('vault-status', {}), render);
  }

  function add(area, status, run, active) {
    const file = input('file'), preview = node('div'), paste = node('textarea', 'mono-textarea');
    file.accept = '.txt,.list,text/plain';
    paste.rows = 2;
    paste.autocomplete = 'off';
    paste.spellcheck = false;
    paste.addEventListener('beforeinput', event => event.preventDefault());
    paste.addEventListener('drop', event => event.preventDefault());
    paste.addEventListener('input', () => { paste.value = ''; });
    paste.placeholder = uiLabel('personal.pasteHereTheOriginalLinesStay');
    const details = metadata();
    area.append(hint(warning()), label(uiLabel('personal.pasteAList'), paste),
      label(uiLabel('personal.orChooseATextFile'), file), preview);
    function inspect(read) {
      if (area.inert) return;
      preview.replaceChildren();
      discard(ticket);
      ticket = null;
      run(async () => {
        const text = await read();
        if (active() && text.trim()) return post('preview', {text});
        throw new Error();
      }, showPreview);
    }
    paste.addEventListener('paste', event => {
      event.preventDefault();
      const text = event.clipboardData.getData('text/plain');
      inspect(() => text);
    });
    file.addEventListener('change', () => {
      const chosen = file.files[0];
      file.value = '';
      if (!chosen) return;
      if (chosen.size > 2 * 1024 * 1024) {
        preview.replaceChildren();
        discard(ticket);
        ticket = null;
        status.textContent = uiLabel(errors.invalid_size);
      } else inspect(() => chosen.text());
    });
    function showPreview(plan) {
      ticket = plan.ticket;
      preview.append(node('div', 'imp-counters',
        counter(uiLabel('personal.valid'), plan.valid), counter(uiLabel('personal.withPassword'), plan.authenticated),
        counter(uiLabel('personal.duplicates'), plan.duplicates), counter(uiLabel('personal.rejected'), plan.rejected)));
      if (plan.issues.length) {
        const problems = node('ul');
        for (const {line, code} of plan.issues) {
          const message = Object.hasOwn(reasons, code) ? uiLabel(reasons[code]) : uiLabel('personal.invalidLine');
          problems.append(node('li', '', (uiLabel('personal.line') + ' ') + Number(line) + ' — ' + message));
        }
        preview.append(node('details', 'advanced-accordion',
          node('summary', '', uiLabel('personal.reviewLines') + ' (' + plan.issues.length + ')'), problems));
      }
      if (!plan.valid || !plan.ticket) return;
      const storage = node('select');
      if (plan.system_available) storage.append(new Option(systemTitle(), 'system'));
      else {
        storage.append(new Option(uiLabel('personal.chooseStorage'), ''));
        preview.append(hint(uiLabel('personal.systemPasswordStoreUnavailable')));
      }
      storage.append(new Option(sessionTitle(), 'session'));
      if (plan.file_unlocked) storage.append(new Option(fileTitle(), 'file'));
      else preview.append(hint(uiLabel('personal.toSaveInAnEncryptedFile')));
      const save = button(uiLabel('personal.importValidLines'), () => {
        const fields = details.values();
        if (!fields || !storage.value) return;
        run(() => post('import', {ticket:plan.ticket, storage:storage.value, ...fields}), result => {
          ticket = null;
          preview.replaceChildren();
          status.textContent = (uiLabel('personal.added') + ' ') + result.added + (' ' + uiLabel('personal.skipped') + ' ') + result.skipped;
        });
      }, 'primary');
      save.disabled = !storage.value;
      storage.addEventListener('change', () => { save.disabled = !storage.value; });
      preview.append(label(uiLabel('personal.passwordStorage'), storage),
        hint(uiLabel('personal.sessionEntriesAndPasswordsAreLost')),
        details.fields, save);
    }
    paste.focus();
  }

  function list(area, status, run) {
    const selected = new Set(), target = input('url'), echo = input('checkbox');
    target.required = true;
    target.placeholder = 'https://example.org/';
    const refresh = () => run(() => post('list', {}), render);
    const stop = button(uiLabel('personal.stopCheck'), () => {
      clearTimeout(timer);
      run(() => post('stop', {}), () => { timer = setTimeout(refresh, 500); });
    });
    function render(data) {
      const {items, summary, running, progress} = data;
      const ids = items.map(item => item.id);
      const activeId = data.listener?.id;
      const checkable = items.filter(item => item.id !== activeId && !['expired', 'delete_pending'].includes(item.status)).map(item => item.id);
      for (const id of selected) if (!ids.includes(id)) selected.delete(id);
      area.replaceChildren(node('div', 'imp-counters',
        counter(uiLabel('personal.total'), summary.total), counter(uiLabel('personal.working2'), summary.passed),
        counter(uiLabel('personal.errors'), summary.errors),
        counter(uiLabel('personal.expiringIn3Days'), summary.expiring)));
      if (running) {
        status.textContent = uiLabel('personal.checkingProxies');
        timer = setTimeout(refresh, 1500);
      }
      if (progress?.total) {
        area.append(counter(uiLabel('personal.lastCheck'), progress.checked + ' / ' + progress.total));
        if (Object.hasOwn(statuses, progress.error)) area.append(hint(uiLabel(statuses[progress.error])));
      }
      if (data.listener && /^http:\/\/127\.0\.0\.1:\d{1,5}$/.test(data.listener.url)) {
        const url = data.listener.url;
        const copy = (title, text) => button(title, async () => {
          try {
            await navigator.clipboard.writeText(text);
            status.textContent = uiLabel('personal.copied');
          } catch { status.textContent = text; }
        });
        area.append(hint(uiLabel('personal.privateGatewayRunningUntilStoppedOr')),
          node('div', 'button-row', node('code', '', url),
            copy('Chrome', '--proxy-server=' + url),
            copy('Playwright', 'proxy={"server": "' + url + '"}'),
            copy('PAC', 'function FindProxyForURL(url, host) { return "PROXY ' + url.slice(7) + '"; }'),
            button(uiLabel('personal.stopPrivateGateway'),
              () => run(() => post('disconnect', {}), render), 'danger')));
      }
      if (data.failed?.length) {
        selected.clear();
        for (const id of data.failed) selected.add(id);
        status.textContent = (uiLabel('personal.couldNotApplyChangesTo') + ' ') + data.failed.length;
      } else if (data.changed) {
        status.textContent = (uiLabel('personal.passwordsChanged') + ' ') + data.changed.length;
      }
      if (!items.length) {
        area.append(hint(uiLabel('personal.yourListIsEmpty')));
        return;
      }
      const all = input('checkbox'), rows = node('tbody'), boxes = [];
      const head = node('tr', '', node('th', '', label(uiLabel('personal.all'), all)));
      for (const title of [uiLabel('personal.address'), providerTitle(), uiLabel('personal.exitCountry'), uiLabel('personal.status'),
        uiLabel('personal.latency'), uiLabel('personal.checked'), expiryTitle(),
        uiLabel('personal.gatewayUsageLimitMb'), noteTitle()]) {
        head.append(node('th', '', title));
      }
      items.forEach((item, index) => {
        const box = input('checkbox');
        boxes.push(box);
        box.checked = selected.has(item.id);
        box.addEventListener('change', () => {
          if (box.checked) selected.add(item.id);
          else selected.delete(item.id);
          sync();
        });
        const row = node('tr', '', node('td', '', label(String(index + 1), box)));
        const canonical = /^(?:https?|socks5h?):\/\/(?:[a-z0-9.-]+|\[[a-f0-9:]+\]):\d+$/i.test(item.proxy);
        const address = node('td', 'mono', canonical ? item.proxy : '—', ' ', node('span', 'badge subtle', uiLabel('personal.mine')));
        if (item.auth) address.append(node('div', 'hint', '•••• · ',
          item.storage === 'file' ? fileTitle() : item.storage === 'session' ? sessionTitle() : systemTitle()));
        if (item.managed) address.append(node('div', 'hint', 'Webshare · ', uiLabel('personal.endpoint'), ' ', item.provider_country || '—'));
        if (item.id === activeId) address.append(node('span', 'badge pass', uiLabel('personal.gateway')));
        const state = Object.hasOwn(statuses, item.status) ? item.status : 'unavailable';
        const badge = state === 'passed' ? 'pass' : state === 'unchecked' ? 'subtle' : 'fail';
        const date = item.checked_at ? new Date(item.checked_at * 1000).toLocaleString(lang) : '—';
        const delay = Number.isFinite(item.latency_ms) ? Math.round(item.latency_ms) + (' ' + uiLabel('personal.ms')) : '—';
        const expiry = node('td', '', item.expires || '—');
        if (item.expiring) expiry.append(node('span', 'badge warn', uiLabel('personal.dueSoon')));
        const usage = node('td', '', ((item.traffic_bytes || 0) / 1000000).toLocaleString(lang,
          {maximumFractionDigits:3}) + ' / ' + String(item.limit_mb || '—'));
        if (item.over_limit) usage.append(node('span', 'badge warn', uiLabel('personal.limitReached')));
        row.append(address, node('td', '', item.provider || '—'), node('td', '', item.country || '—'),
          node('td', '', node('span', 'badge ' + badge, uiLabel(statuses[state]))), node('td', '', delay),
          node('td', '', date), expiry, usage, node('td', '', item.note || '—'));
        rows.append(row);
      });
      all.addEventListener('change', () => {
        selected.clear();
        if (all.checked) for (const id of ids) selected.add(id);
        for (const box of boxes) box.checked = all.checked;
        sync();
      });
      const edit = node('div'), count = node('p', 'hint');
      const check = chosen => {
        if (!target.reportValidity()) return;
        const url = new URL(target.value);
        if (!['http:', 'https:'].includes(url.protocol) || url.username || url.password || url.hash) {
          status.textContent = uiLabel(errors.invalid_target);
          target.value = '';
          return;
        }
        if (echo.checked && url.protocol !== 'https:') {
          status.textContent = uiLabel('personal.exitLookupRequiresAnHttpsEcho');
          return;
        }
        run(() => post('check', {ids:chosen, target:target.value, ...(echo.checked ? {exit_lookup:true} : {})}), result => {
          if (!result.started) throw new Error();
          status.textContent = uiLabel('personal.checkingProxies');
          timer = setTimeout(refresh, 500);
          renderBusy();
        });
      };
      const checkAll = button(uiLabel('personal.checkAllNow'), () => check(checkable));
      const checkChosen = button(uiLabel('personal.checkSelected'),
        () => check(checkable.filter(id => selected.has(id))), 'primary');
      checkAll.disabled = !checkable.length;
      const save = (action, fields) => run(() => post(action, {ids:[...selected], ...fields}), render);
      const connect = button(uiLabel('personal.startPrivateGateway'), () => {
        if (confirm(uiLabel('personal.allowEveryAppOnThisComputer'))) {
          save('connect', {confirm:true});
        }
      });
      const change = button(uiLabel('personal.editDetails'), () => {
        const details = metadata(selected.size === 1 ? items.find(row => selected.has(row.id)) : {});
        edit.replaceChildren(details.fields, button(uiLabel('personal.saveChanges'), () => {
          const fields = details.values();
          if (!fields || (selected.size > 1 && !confirm(uiLabel('personal.replaceAllFourFieldsForEvery')))) return;
          save('update', fields);
        }, 'primary'));
      });
      const rotate = button(uiLabel('personal.changePassword'), () => {
        const password = input('password');
        password.required = true;
        edit.replaceChildren(label(uiLabel('personal.newPasswordForSelectedProxies'), password),
          button(uiLabel('personal.savePassword'), () => {
            if (!password.reportValidity()) return;
            const value = password.value;
            password.value = '';
            save('rotate', {password:value});
          }, 'primary'));
        password.focus();
      });
      const remove = button(uiLabel('personal.delete'), () => {
        if (confirm(uiLabel('personal.deleteSelectedProxiesAndTheirStored'))) {
          save('delete', {});
        }
      }, 'danger');
      const download = button(uiLabel('personal.export'), () => {
        const format = node('select'), include = input('checkbox');
        for (const [title, value] of [['TXT', 'txt'], ['Clash', 'clash'], ['sing-box', 'sing-box']]) {
          format.append(new Option(title, value));
        }
        const warn = uiLabel('personal.anyoneWithThisFileCanRead');
        edit.replaceChildren(label(uiLabel('personal.fileFormat'), format),
          label(uiLabel('personal.includePasswords'), include), hint(warn),
          button(uiLabel('personal.downloadFile'), () => {
            const secrets = include.checked;
            include.checked = false;
            if (secrets && !confirm(warn + (' ' + uiLabel('personal.downloadAnyway')))) return;
            run(() => post('export', {ids:[...selected], format:format.value, include_credentials:secrets, confirm:secrets}), result => {
              const link = node('a');
              link.href = URL.createObjectURL(new Blob([result.content], {type:'application/octet-stream'}));
              link.download = result.filename;
              try { link.click(); } finally { setTimeout(() => URL.revokeObjectURL(link.href), 1000); }
              status.textContent = (uiLabel('personal.skipped2') + ' ') + result.skipped;
            });
          }, 'primary'));
      });
      function sync() {
        edit.replaceChildren();
        count.textContent = (uiLabel('personal.selected') + ' ') + selected.size;
        all.checked = selected.size === items.length;
        all.indeterminate = !!selected.size && !all.checked;
        for (const b of [change, checkChosen, remove, download, rotate]) b.disabled = !selected.size;
        checkChosen.disabled = !checkable.some(id => selected.has(id));
        rotate.disabled ||= items.some(item => selected.has(item.id) && (!item.auth || item.managed || item.status === 'delete_pending'));
        const one = selected.size === 1 && items.find(item => selected.has(item.id));
        connect.disabled = !!activeId || !one || !one.auth || one.status !== 'passed';
        if (activeId && selected.has(activeId)) change.disabled = remove.disabled = rotate.disabled = true;
      }
      function renderBusy() {
        edit.replaceChildren(stop);
        for (const control of [all, ...boxes, target, echo, checkAll, checkChosen, change, rotate, download, remove, connect]) control.disabled = true;
      }
      if (ids.length !== checkable.length) area.append(hint(uiLabel('personal.checksSkipTheActiveGatewayExpired')));
      if (!data.listener) area.append(hint(uiLabel('personal.forChromePlaywrightOrPacSelect')), connect);
      area.append(hint(warning()), label(uiLabel('personal.siteToCheck'), target),
        node('div', 'button-row', checkAll, checkChosen), count, node('div', 'imp-counters', change, rotate, download, remove),
        edit, node('div', 'table-wrap', node('table', 'imp-table', node('thead', '', head), rows)),
        label(uiLabel('personal.useThisHttpsTargetAsAn'), echo),
        hint(uiLabel('personal.acceptsASinglePublicAddressOr')));
      sync();
      if (running) renderBusy();
    }
    refresh();
  }

  document.addEventListener('pwb:language', reset);
  document.addEventListener('pwb:provider-change', () => { if (panel) openPanel(list); });
  document.addEventListener('pwb:tab', () => { if (currentTab !== 'sources') reset(); });
  window.addEventListener('pagehide', reset);
  reset();
})();
