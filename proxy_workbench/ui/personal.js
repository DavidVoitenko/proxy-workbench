(() => {
  'use strict';
  const root = document.getElementById('personal-proxies');
  if (!root) return;

  const post = (action, body) => api('/api/personal/' + action, body, {timeoutMs:120000});
  const statuses = {
    unchecked: 'personal.unchecked', passed: 'personal.working3',
    failed: 'personal.checkFailed', auth_failed: 'personal.wrongLoginOrPassword',
    content_mismatch: 'personal.checkFailed', hash_mismatch: 'personal.checkFailed',
    auth_required: 'personal.loginRequired', dns_error: 'personal.domainNotResolved',
    unavailable: 'personal.unavailable', blocked: 'personal.blocked',
    expired: 'personal.expired', timeout: 'personal.timedOut',
    target_unavailable: 'personal.targetUnavailable', network_down: 'personal.networkDown',
    network_uncertain: 'resumeOwn.uncertain',
    vault_locked: 'personal.passwordStoreLocked',
    delete_pending: 'personal.passwordDeletionPending',
    geo_unavailable: 'personal.localCountryDatabaseUnavailableExitCountry',
  };
  const reasons = {
    ambiguous_columns: 'personal.ambiguousColumns', invalid_table: 'personal.invalidTable',
    invalid_address: 'personal.invalidAddress',
    invalid_credentials: 'personal.invalidLoginOrPasswordFormat',
    unsupported_scheme: 'personal.unsupportedProtocol',
    duplicate: 'personal.duplicate', conflicting_password: 'personal.differentPasswordsForOneLogin',
    too_long: 'personal.lineTooLong',
  };
  const errors = {
    via_invalid: 'viaPersonal.invalid',
    provider_format: 'provider.theProviderSentAnIncompleteOr',
    provider_empty: 'provider.noValidEntriesThePreviousList',
    provider_limit: 'provider.theListExceedsTheTimeSize',
    interval_active: 'personal.waitForCheck',
    check_selection_changed: 'resumeOwn.stale',
    scrapoxy_stale: 'scrapoxy.batchStale',
    check_profile_changed: 'resumeOwn.profile',
    check_cooldown: 'resumeOwn.cooldown',
    check_plan_exists: 'keepCheck.exists',
    plan_exists: 'scheduleOwn.exists',
    plan_limit: 'scheduleOwn.limit',
    check_plan_storage: 'keepCheck.storage',
    blocklist_changed: 'blocklist.changed',
    budget_exhausted: 'personal.budgetExceeded',
    udp_unavailable: 'personalUdp.failed',
    device_denied: 'personal.grantUnavailable',
    profile_limit: 'personal.profileLimit',
    pair_changed: 'integrityNow.defaultPaused',
    preview_expired: 'personal.previewExpiredPasteTheListOr',
    invalid_size: 'personal.chooseAFileUpTo2',
    too_many_rows: 'personal.importUpTo1000Lines',
    invalid_metadata: 'personal.checkTheProviderAndNoteDo',
    invalid_credentials: reasons.invalid_credentials,
    invalid_target: 'personal.enterAnHttpOrHttpsAddress',
    invalid_echo: 'personal.exitLookupRequiresAnHttpsEcho',
    invalid_family_pair: 'family.invalid',
    family_selection: 'family.selection',
    family_target: 'family.badCheck',
    family_site: 'family.siteInvalid',
    family_denied: 'trial.denied',
    family_stale: 'family.stale',
    family_recheck_changed: 'family.recheckChanged',
    family_export_changed: 'family.exportChanged',
    ipv6_history_changed: 'ipv6History.changed',
    telegram_page: 'telegramReceive.invalid',
    telegram_page_changed: 'telegramReceive.stale',
    telegram_checks: 'telegramDesk.invalid',
    telegram_files: 'telegramFiles.invalid',
    telegram_stale: 'telegramDesk.stale',
    telegram_locked: 'telegramDesk.locked',
    profile_not_found: 'telegramDesk.profile',
    qr_too_long: 'telegramDesk.long',
    duplicate_endpoint: 'telegramDesk.duplicate',
    invalid_denylist: 'blocklist.failed',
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
  const selectionLabel = (key, values) => uiLabel('selectOwn.' + key, values);
  const storeName = storage => storage === 'file' ? fileTitle() : storage === 'system' ? systemTitle() : sessionTitle();

  function saveText(content, filename) {
    const link = node('a');
    link.href = URL.createObjectURL(new Blob([content], {type:'application/octet-stream'}));
    link.download = filename;
    try { link.click(); } finally { setTimeout(() => URL.revokeObjectURL(link.href), 1000); }
  }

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
    return {fields, expires, values() {
      if (!expires.reportValidity() || !limit.reportValidity()) return null;
      return {provider:provider.value.trim(), note:note.value.trim(), expires:expires.value, limit_mb:Number(limit.value)};
    }};
  }

  // A new panel owns each visit. Late responses cannot repopulate a closed view.
  let clearQuota, clearTelegramRefresh;
  let panel, timer, ticket, usageTimer, udpHistoryTimer, telegramTimer, showingList = false;
  function discard(token) {
    if (token) post('discard', {ticket:token}).catch(() => {});
  }
  function reset() {
    clearQuota?.();
    clearQuota = null;
    clearTelegramRefresh?.();
    clearTelegramRefresh = null;
    clearTimeout(telegramTimer);
    clearTimeout(udpHistoryTimer);
    clearTimeout(usageTimer);
    clearTimeout(timer);
    discard(ticket);
    ticket = null;
    panel = null;
    showingList = false;
    root.replaceChildren(node('div', 'button-row',
      button(uiLabel('personal.addMyProxies'), () => openPanel(add), 'primary'),
      button(uiLabel('personal.myProxies'), () => openPanel(list)),
      button(fileTitle(), () => openPanel(vault)),
      button(uiLabel('telegramFiles.open'), () => openPanel(telegramFiles)),
      button(uiLabel('telegramRefresh.open'), () => openPanel(telegramRefresh)),
      button(uiLabel('telegramReceive.open'), () => openPanel(telegramReceive))));
    window.pwbProviderReplacement?.(root.firstElementChild, openPanel);
  }
  function openPanel(build) {
    reset();
    const area = node('div'), status = node('p', 'hint');
    status.setAttribute('role', 'status');
    panel = area;
    root.append(node('div', 'card-title',
      node('h2', '', build === telegramFiles ? uiLabel('telegramFiles.open') :
        build === telegramRefresh ? uiLabel('telegramRefresh.open') :
        build === telegramReceive ? uiLabel('telegramReceive.open') : build === vault ? fileTitle() :
        build === add ? uiLabel('personal.addMyProxies') : uiLabel('personal.myProxies')),
      button(uiLabel('personal.close'), reset)), status, area);
    const active = () => panel === area;
    async function run(task, done, feedback = status) {
      if (!active() || area.inert) return;
      area.inert = true;
      feedback.textContent = uiLabel('personal.working');
      try {
        const data = await task();
        if (!active()) {
          if (build === add) discard(data?.ticket);
          return;
        }
        feedback.textContent = '';
        done(data);
        if (data?.added !== undefined || data?.started) {
          document.dispatchEvent?.(new Event('pwb:personal-change'));
        }
      } catch (error) {
        if (active()) feedback.textContent = Object.hasOwn(errors, error?.code) ? uiLabel(errors[error.code]) : uiLabel('personal.actionFailedCheckTheInputAnd');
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

  function telegramFiles(area, status, run, active) {
    const fresh = input('text'), filter = input('text'), source = input('text'), checks = input('text');
    const links = input('checkbox'), allow = input('checkbox'), edit = node('div');
    const show = button(uiLabel('telegramFiles.show'), () => {
      if (show.disabled) return;
      const files = {fresh:fresh.value, socks_links:filter.value, source:source.value,
        checks:checks.value, links:links.checked};
      clearTimeout(telegramTimer);
      edit.replaceChildren();
      allow.checked = false;
      update();
      run(() => post('telegram-preview', {files, confirm:true}), plan =>
        telegramChoices(edit, status, run, active, plan));
    });
    function update() {
      show.disabled = !allow.checked || !(fresh.value || source.value) || (filter.value && !fresh.value) ||
        Boolean(source.value) !== Boolean(checks.value) || (links.checked && !source.value);
    }
    function changed() {
      clearTimeout(telegramTimer);
      edit.replaceChildren();
      status.textContent = '';
      allow.checked = false;
      update();
    }
    for (const path of [fresh, filter, source, checks]) {
      path.spellcheck = false;
      path.oninput = changed;
    }
    links.onchange = changed;
    allow.onchange = update;
    update();
    area.append(hint(uiLabel('telegramFiles.help')),
      node('div', 'field-grid two', label(uiLabel('telegramFiles.fresh'), fresh),
        label(uiLabel('telegramFiles.filter'), filter), label(uiLabel('telegramDesk.source'), source),
        label(uiLabel('telegramDesk.checks'), checks)),
      label(uiLabel('telegramDesk.links'), links), label(uiLabel('telegramFiles.allow'), allow), show, edit);
  }

  function telegramChoices(edit, status, run, active, {rows, mtproto, limit, seconds}, vault) {
    const preview = node('div'), owned = input('checkbox'), credentials = input('checkbox');
    const positions = new Map(vault?.items.map((item, i) => [item.id, i + 1]));
    if (vault) {
      preview.append(hint(uiLabel('telegramDesk.preview', {count:rows.length, total:vault.picked.length, limit, seconds})));
      if (mtproto.length) preview.append(hint(uiLabel('telegramDesk.mixed', {limit})));
      else preview.append(button(uiLabel('telegramDesk.add'), vault.addMTProto));
    } else {
      preview.append(hint(uiLabel('telegramFiles.choose', {limit, seconds})));
    }
    const all = input('checkbox');
    if (!vault && rows.length + mtproto.length <= limit) preview.append(label(uiLabel('personal.all'), all));
    const choices = [...rows, ...mtproto].map((row, i) => {
      const mt = i >= rows.length;
      const item = row.position ? vault.picked[row.position - 1] : null, box = input('checkbox');
      const until = new Date(row.valid_until * 1000).toLocaleTimeString(lang);
      const title = uiLabel('telegramDesk.row', {number:item ? positions.get(item.id) : row.file_row, delay:row.latency_ms, until});
      const protocol = mt ? 'MTProto' : 'SOCKS5';
      preview.append(label(item ? title + ' · ' + item.proxy : protocol + ' · ' + title, box));
      box.onchange = resetApproval;
      return {box, address:item ? item.proxy : protocol + row.file_row, token:row.token, mt};
    });
    all.onchange = () => {
      for (const choice of choices) choice.box.checked = all.checked;
      resetApproval();
    };
    function resetApproval() {
      owned.checked = credentials.checked = false;
      update();
    }
    const chosen = () => choices.filter(choice => choice.box.checked);
    const count = hint('');
    count.setAttribute('role', 'status');
    const save = button(uiLabel('telegramDesk.download'), () => {
      update();
      if (save.disabled) return;
      const select = chosen().map(choice => choice.token);
      clearTimeout(telegramTimer);
      edit.replaceChildren();
      run(() => post('telegram-export', {select, confirm:true, confirm_credentials:true}), result => {
        saveText(result.content, result.filename);
        status.textContent = uiLabel('telegramDesk.done', {count:result.count});
      });
    }, 'primary');
    function update() {
      const list = chosen(), unique = new Set(list.map(choice => choice.address)).size === list.length;
      all.checked = list.length === choices.length;
      all.indeterminate = list.length > 0 && !all.checked;
      count.textContent = unique ? uiLabel('family.exportCount', {count:list.length, total:choices.length}) :
        uiLabel('telegramDesk.duplicate');
      const complete = vault ? list.some(c => !c.mt) && (!mtproto.length || list.some(c => c.mt)) : list.length > 0;
      owned.disabled = credentials.disabled = !unique || !complete || list.length > limit;
      save.disabled = owned.disabled || !owned.checked || !credentials.checked;
    }
    owned.onchange = credentials.onchange = update;
    const ownership = !vault ? uiLabel('telegramFiles.own') :
      mtproto.length ? uiLabel('telegramDesk.mixedOwned') : uiLabel('telegramDesk.owned');
    const plaintext = !vault ? uiLabel('telegramFiles.plain') :
      mtproto.length ? uiLabel('telegramDesk.mixedCredentials') : uiLabel('telegramDesk.credentials');
    preview.append(count, label(ownership, owned), label(plaintext, credentials),
      hint(uiLabel('telegramDesk.privacy')), save);
    edit.append(preview);
    update();
    telegramTimer = setTimeout(() => {
      if (active() && edit.contains(preview)) edit.replaceChildren(hint(uiLabel('telegramDesk.stale')));
    }, seconds * 1000);
  }

  function telegramReceive(area, status, run, active) {
    const file = input('file'), preview = node('div');
    file.accept = '.html,text/html';
    area.append(hint(uiLabel('telegramReceive.help')), label(uiLabel('telegramReceive.file'), file), preview);
    file.addEventListener('change', () => {
      clearTimeout(telegramTimer);
      preview.replaceChildren();
      const selected = file.files[0];
      file.value = '';
      if (!selected) return;

      async function read() {
        try {
          if (!selected.size || selected.size > 65536) throw new Error();
          const page = new TextDecoder('utf-8', {fatal:true, ignoreBOM:true}).decode(await selected.arrayBuffer());
          if (active()) return page;
        } catch {
          throw {code:'telegram_page'};
        }
        throw new Error();
      }
      run(async () => post('telegram-read', {page:await read()}), plan => {
        preview.append(hint(uiLabel('telegramReceive.verified', {seconds:plan.seconds})));
        const choices = plan.rows.map((row, index) => {
          const box = input('checkbox');
          const name = row.protocol === 'socks5' ? 'SOCKS5' : 'MTProto';
          const auth = row.authenticated ? ' · ' + uiLabel('personal.withPassword') : '';
          preview.append(label((index + 1) + '. ' + name + ' · ' + row.address + auth, box));
          box.addEventListener('change', changed);
          return {row, box};
        });
        const storage = node('select');
        storage.append(new Option(sessionTitle(), 'session'));
        if (plan.file_unlocked) storage.append(new Option(fileTitle(), 'file'));
        storage.addEventListener('change', changed);
        const owned = input('checkbox'), allow = input('checkbox'), download = input('checkbox');
        const socks = node('div', '', hint(uiLabel('telegramReceive.socks')),
          label('SOCKS5 · ' + uiLabel('personal.passwordStorage'), storage),
          label(uiLabel('telegramReceive.allow'), allow));
        const mt = node('div', '', hint(uiLabel('telegramReceive.mt')), label(uiLabel('telegramReceive.download'), download));
        const submit = button(uiLabel('telegramReceive.import'), () => {
          if (submit.disabled) return;
          const select = choices.filter(c => c.box.checked).map(c => c.row.token);
          const body = {select, storage:socks.hidden ? null : storage.value,
            confirm:owned.checked, confirm_credentials:(socks.hidden || allow.checked) && (mt.hidden || download.checked)};
          clearTimeout(telegramTimer);
          preview.replaceChildren();
          run(async () => post('telegram-import', {...body, page:await read()}), result => {
            if (result.mtproto) saveText(result.content, 'telegram-mtproto.json');
            status.textContent = uiLabel('telegramReceive.done', result);
          });
        }, 'primary');
        function changed() {
          owned.checked = allow.checked = download.checked = false;
          socks.hidden = !choices.some(c => c.box.checked && c.row.protocol === 'socks5');
          mt.hidden = !choices.some(c => c.box.checked && c.row.protocol === 'mtproto');
          update();
        }
        function update() {
          submit.disabled = (socks.hidden && mt.hidden) || !owned.checked ||
            (!socks.hidden && !allow.checked) || (!mt.hidden && !download.checked);
        }
        for (const box of [owned, allow, download]) box.addEventListener('change', update);
        preview.append(label(uiLabel('telegramReceive.owned'), owned), socks, mt, submit);
        changed();
        telegramTimer = setTimeout(() => {
          if (active()) preview.replaceChildren(hint(uiLabel('telegramReceive.stale')));
        }, plan.seconds * 1000);
      });
    });
  }

  function add(area, status, run, active) {
    const file = input('file'), preview = node('div'), paste = node('textarea', 'mono-textarea');
    file.accept = '.txt,.list,.csv,.tsv,.json,text/plain,text/csv,text/tab-separated-values,application/json';
    let order;
    paste.rows = 2;
    paste.autocomplete = 'off';
    paste.spellcheck = false;
    paste.addEventListener('beforeinput', event => event.preventDefault());
    paste.addEventListener('drop', event => event.preventDefault());
    paste.addEventListener('input', () => { paste.value = ''; });
    paste.placeholder = uiLabel('personal.pasteHereTheOriginalLinesStay');
    const details = metadata();
    area.append(hint(warning()), hint(uiLabel('personal.mixedImportHint') + ' · JSON (Proxy-Seller, Proxy-Cheap)'), label(uiLabel('personal.pasteAList'), paste),
      label(uiLabel('personal.orChooseATextFile'), file), preview);
    function inspect(read, providerJson = false) {
      if (area.inert) return;
      const selectedOrder = order?.value;
      order = null;
      preview.replaceChildren();
      discard(ticket);
      ticket = null;
      run(async () => {
        const text = await read();
        if (active() && text.trim()) return post('preview', providerJson ? {text, format:'provider-json'} :
          selectedOrder ? {text, order:selectedOrder} : {text});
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
        order = null;
        preview.replaceChildren();
        discard(ticket);
        ticket = null;
        status.textContent = uiLabel(errors.invalid_size);
      } else inspect(() => chosen.text(), /\.json$/i.test(chosen.name));
    });
    function showPreview(plan) {
      ticket = plan.ticket;
      if (plan.provider) {
        preview.append(hint(uiLabel('personal.provider') + ' · ' + plan.provider));
      }
      preview.append(node('div', 'imp-counters',
        counter(uiLabel('personal.valid'), plan.valid), counter(uiLabel('personal.withPassword'), plan.authenticated),
        counter(uiLabel('personal.duplicates'), plan.duplicates), counter(uiLabel('personal.rejected'), plan.rejected)));
      if (plan.issues.length) {
        const problems = node('ul');
        for (const {line, code} of plan.issues) {
          const message = Object.hasOwn(reasons, code) ? uiLabel(reasons[code]) : uiLabel('personal.invalidLine');
          problems.append(node('li', '', (uiLabel('personal.line') + ' ') + Number(line) + ' — ' + message));
        }
        const issues = node('details', 'advanced-accordion',
          node('summary', '', node('span', 'badge warn', uiLabel('personal.reviewLines') + ' (' + plan.issues.length + ')')), problems);
        issues.open = true;
        preview.append(issues);
      }
      if (plan.ambiguous) {
        order = node('select');
        order.append(new Option(uiLabel('personal.autoDetect'), ''));
        for (const columns of ['host,port,user,password', 'host,port,password,user',
          'user,password,host,port', 'password,user,host,port', 'host,user,password', 'host,password,user']) {
          order.append(new Option(columns.replace('host,', columns.includes('port') ? 'host,' : 'host:port,'), columns));
        }
        preview.append(hint(uiLabel('personal.ambiguousColumns')), label(uiLabel('personal.columnOrder'), order));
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
        if (!fields.provider && plan.provider) fields.provider = plan.provider;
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

  function telegramRefresh(area, status, run, active) {
    const page = input('text'), fresh = input('text'), source = input('text'), checks = input('text');
    const vault = input('checkbox'), links = input('checkbox'), allow = input('checkbox'), review = node('div');
    const paths = [page, fresh, source, checks];
    let ticket, version = 0;
    function discardReview(token) {
      if (token) post('telegram-preview', {discard_refresh:token}).catch(() => {});
    }
    function clearReview() {
      version++;
      clearTimeout(telegramTimer);
      discardReview(ticket);
      ticket = null;
      review.replaceChildren();
      allow.checked = false;
      status.textContent = '';
      update();
    }
    function update() {
      fresh.disabled = vault.checked;
      show.disabled = !allow.checked || !page.value || !(fresh.value || vault.checked || source.value) ||
        Boolean(source.value) !== Boolean(checks.value) || (links.checked && !source.value);
    }
    const show = button(uiLabel('telegramRefresh.show'), () => {
      if (show.disabled) return;
      clearReview();
      const request = version;
      const refresh = {page:page.value, fresh:fresh.value, vault:vault.checked,
        source:source.value, checks:checks.value, links:links.checked};
      run(async () => {
        const plan = await post('telegram-preview', {refresh, confirm:true});
        if (!active() || request !== version) discardReview(plan.token);
        return plan;
      }, plan => {
        if (request !== version) return;
        ticket = plan.token;
        const {count, socks5, mtproto, seconds} = plan;
        const summary = uiLabel('telegramRefresh.summary', {count, socks5, mtproto, seconds, total:plan.rows.length});
        review.append(node('p', '', summary));
        for (const row of plan.rows) {
          const start = uiLabel('telegramRefresh.line', {page:row.page_row, source:row.file_row ?? '—'});
          const protocol = row.protocol === 'mtproto' ? 'MTProto' : 'SOCKS5';
          const result = row.status === 'current' ? uiLabel('telegramRefresh.current', {
            delay:row.latency_ms, until:new Date(row.valid_until * 1000).toLocaleTimeString(lang)
          }) : row.status === 'changed' ? uiLabel('telegramRefresh.changed') :
            row.status === 'stale' ? uiLabel('telegramRefresh.stale') : uiLabel('telegramRefresh.removed');
          review.append(node('p', '', protocol + ' · ' + start + ' · ', node('strong', '', result)));
        }
        telegramTimer = setTimeout(() => {
          if (active() && request === version) {
            clearReview();
            status.textContent = uiLabel('telegramReceive.stale');
          }
        }, plan.seconds * 1000);
        if (!ticket) {
          review.append(hint(uiLabel('telegramFiles.invalid')));
          return;
        }
        const own = input('checkbox'), plain = input('checkbox');
        const consent = refresh.vault && plan.socks5
          ? plan.mtproto ? uiLabel('telegramDesk.mixedCredentials') : uiLabel('telegramDesk.credentials')
          : uiLabel('telegramFiles.plain');
        const download = button(uiLabel('telegramDesk.download'), () => {
          if (download.disabled || request !== version || !ticket) return;
          const select = [ticket];
          ticket = null;
          clearTimeout(telegramTimer);
          review.replaceChildren();
          run(() => post('telegram-export', {refresh, select, confirm:true, confirm_credentials:true}), result => {
            if (request !== version) return;
            for (const field of paths) field.value = '';
            vault.checked = links.checked = false;
            clearReview();
            saveText(result.content, result.filename);
            status.textContent = uiLabel('telegramDesk.done', {count:result.count});
          });
        }, 'primary');
        download.disabled = true;
        own.onchange = plain.onchange = () => { download.disabled = !own.checked || !plain.checked; };
        review.append(label(uiLabel('telegramReceive.owned'), own), label(consent, plain),
          hint(uiLabel('telegramDesk.privacy')), download);
      });
    });
    for (const field of paths) {
      field.spellcheck = false;
      field.oninput = clearReview;
    }
    vault.onchange = () => {
      if (vault.checked) fresh.value = '';
      clearReview();
    };
    links.onchange = clearReview;
    allow.onchange = update;
    clearTelegramRefresh = clearReview;
    update();
    area.append(hint(uiLabel('telegramRefresh.help')),
      label(uiLabel('telegramRefresh.page') + ' (.html · ≤ 64 KiB · POSIX 0600/0400)', page),
      label(uiLabel('telegramRefresh.vault'), vault),
      label(uiLabel('telegramFiles.fresh'), fresh),
      node('div', 'field-grid two', label(uiLabel('telegramDesk.source'), source),
        label(uiLabel('telegramDesk.checks'), checks)),
      label(uiLabel('telegramDesk.links'), links), label(uiLabel('telegramFiles.allow'), allow), show, review);
  }

  const comparisons = {
    matched:'personal.referenceMatched', changed:'personal.referenceChanged', unverified:'personal.referenceUnverified',
  };
  function reachedFamily(site) {
    // The tab may have stayed open past the history window.
    const age = Date.now() / 1000 - site.checked_at;
    return site.status === 'passed' && Number.isFinite(site.checked_at) && age >= 0 && age <= 7 * 86400
      ? site.target_family : null;
  }
  function matchesIPv6(site, target, exit, windowName) {
    const now = Date.now() / 1000;
    const since = now - (windowName.endsWith('_24h') ? 1 : 7) * 86400;
    if (site.status !== 'passed' || !Number.isFinite(site.checked_at) ||
        site.checked_at < since || site.checked_at > now) return false;
    for (const [kind, required] of [['target', target], ['exit', exit]]) {
      if (!required) continue;
      if (site[kind + '_family'] !== 6) return false;
      if (windowName.startsWith('two_')) {
        const previous = site.ipv6?.['previous_' + kind + '_at'];
        if (!Number.isFinite(previous) || previous < since || previous >= site.checked_at) return false;
      }
    }
    return true;
  }
  function exitSeries(item, site, since, now) {
    const series = site?.exit_history;
    if (!series || item.history.revision !== item.revision || site.checked_at > now) return null;
    const recent = at => Number.isFinite(at) && at >= since && at <= now;
    if (!recent(series.last_ipv6_at)) return null;
    if (recent(series.last_ipv4_at)) return 'mixed';
    // No missing echo, failed attempt or discarded prefix can count as IPv6.
    const outside = at => at === null || (Number.isFinite(at) && at < since);
    if (recent(series.penultimate_ipv6_at) && series.penultimate_ipv6_at < series.last_ipv6_at &&
        outside(series.last_unknown_at) && outside(item.history.trimmed_at)) return 'only';
    return null;
  }
  function evidence(site) {
    const labels = [];
    if (site.reference_parts && Object.hasOwn(comparisons, site.reference_parts.text) &&
        Object.hasOwn(comparisons, site.reference_parts.js)) {
      labels.push('.txt · ' + uiLabel(comparisons[site.reference_parts.text]),
        '.js · ' + uiLabel(comparisons[site.reference_parts.js]));
    } else if (Object.hasOwn(comparisons, site.reference_status)) labels.push(uiLabel(comparisons[site.reference_status]));
    if (site.reference_encoding === 'gzip' || site.reference_encoding === 'deflate') {
      labels.push(site.reference_encoding);
    } else if (site.reference_encoding === 'unsupported') {
      labels.push(uiLabel('integrityNow.unsupported'));
    }
    if (site.reference_status === 'changed' && Number.isInteger(site.reference_expected_bytes) &&
        Number.isInteger(site.reference_received_bytes)) {
      labels.push(site.reference_expected_bytes === site.reference_received_bytes ?
        uiLabel('integrityNow.sameSize') : uiLabel('integrityNow.size', {
          expected:site.reference_expected_bytes, received:site.reference_received_bytes,
        }));
    }
    if (site.https_connect === true) labels.push(uiLabel('personal.httpsConnect'));
    const version = reachedFamily(site);
    if (version === 4 || version === 6) {
      labels.push(uiLabel('personal.targetFamily', {version}));
    } else if (site.target_family !== undefined) {
      labels.push(uiLabel('personal.targetUnknown'));
    }
    if (site.exit_family === 4 || site.exit_family === 6) {
      labels.push(uiLabel('personal.profileExitFamily', {version:site.exit_family}));
    }
    return labels.join(' · ');
  }
  function latestObservation(item) {
    const site = item.history?.sites?.[0];
    if (site && item.history.sites[1]?.checked_at === site.checked_at) return;
    if (site && site.checked_at === item.checked_at && site.reference_status === item.history.reference_status &&
        site.https_connect === item.history.https_connect) return site;
  }
  function scoreCell(h, profile) {
    const score = node('details');
    const stamp = at => at ? new Date(at * 1000).toLocaleString(lang) : '—';
    const ratio = (ok, total) => total ? ok + ' / ' + total : '—';
    score.append(node('summary', '', Number.isFinite(h?.score) ? h.score + ' / 100' : '—'));
    if (!h) return score;
    score.append(hint(uiLabel('personal.recentScore', {passed:h.recent_passed, count:h.recent_checks})),
      hint(uiLabel('personal.dayScore') + ' · ' + ratio(h.passed_24h, h.checks_24h)),
      hint(uiLabel('personal.weekScore') + ' · ' + ratio(h.passed_7d, h.checks_7d)),
      hint(uiLabel('comparison.latency') + ' · ' + (Number.isFinite(h.avg_latency_ms) ? Math.round(h.avg_latency_ms) : '—')),
      hint(uiLabel('personal.firstSeen') + ' · ' + stamp(h.first_seen)),
      hint(uiLabel('personal.lastOk') + ' · ' + stamp(h.last_ok)));
    if (h.truncated) score.append(hint(uiLabel('comparison.partial')));
    const week = h.stability_7d;
    if (week) {
      const seconds = value => Number.isFinite(value) ? Math.round(value).toLocaleString(lang) : '—';
      const line = (label, value) => score.append(hint(uiLabel(label) + ' · ' + value));
      score.append(node('strong', '', uiLabel('personal.history7')));
      line('personal.lastCheckAt', stamp(week.last_check_at));
      line('personal.lastDefiniteAt', stamp(week.last_definite_at));
      line('comparison.proxyErrors', week.access_failures);
      line('comparison.siteErrors', week.site_failures);
      line('personal.unknownResults', week.inconclusive);
      line('personal.medianSeconds', seconds(week.median_interval_s));
      line('personal.longestGap', seconds(week.max_gap_s));
      line('personal.hourGaps', week.gaps_over_1h);
      line('personal.failurePeriods', week.failure_period_count);
      if (week.failure_period_count) score.append(hint(uiLabel('personal.failNote')));
      for (const period of week.failure_periods) {
        const range = stamp(period.first_at) +
          (period.last_at === period.first_at ? '' : ' – ' + stamp(period.last_at));
        score.append(hint(range + ' · ' + uiLabel('comparison.proxyErrors') + ' ' + period.failures +
          ' · ' + uiLabel('personal.nextSuccess') + ' ' + stamp(period.next_success_at)));
      }
    }
    for (const site of h.sites || []) {
      if (profile && site.profile_id !== profile) continue;
      const observed = evidence(site);
      if (observed) score.append(hint(site.origin + ' · ' + site.profile_id.slice(0,8) + ' · ' +
        stamp(site.checked_at) + ' · ' + observed));
      if (site.ipv6) score.append(hint(uiLabel('personal.ipv6Counts', {
        exitDay:site.ipv6.exit_24h, exitWeek:site.ipv6.exit_7d,
        targetDay:site.ipv6.target_24h, targetWeek:site.ipv6.target_7d,
      })));
      if (site.last_ok) score.append(hint(site.origin + ' · ' + site.profile_id.slice(0,8) + ' · ' +
        uiLabel('personal.lastOk') + ' ' + stamp(site.last_ok)));
    }
    return score;
  }

  function ipv6History(edit, profiles, selection, positions, run, pick, refresh) {
    const text = (key, values) => uiLabel('ipv6History.' + key, values);
    const form = node('div'), output = node('div'), feedback = hint('');
    form.id = 'personal-ipv6-history';
    feedback.setAttribute('role', 'status');
    edit.replaceChildren(form);
    const choices = new Map();
    for (const entry of profiles) {
      if (!entry.ipv6_history) continue;
      if (!choices.has(entry.id)) choices.set(entry.id, new Set());
      choices.get(entry.id).add(entry.name);
    }
    const reload = button(t('results.refresh'), refresh);
    if (!choices.size) {
      form.append(hint(text('noProfiles')), reload);
      return;
    }
    const site = node('select'), echo = node('select'), period = node('select');
    site.append(new Option('—', ''));
    echo.append(new Option(text('same'), ''));
    for (const [id, names] of choices) {
      const title = [...names].join(' / ') + ' · ' + id.slice(0,8);
      site.append(new Option(title, id));
      echo.append(new Option(title, id));
    }
    period.append(new Option(uiLabel('personal.dayScore'), '24h'), new Option(uiLabel('personal.weekScore'), '7d'));
    const show = button(uiLabel('family.show'), () => load('all', display), 'primary');
    function clear() {
      feedback.textContent = '';
      output.replaceChildren();
      show.disabled = !site.value;
    }
    for (const control of [site, echo, period]) control.addEventListener('change', clear);
    clear();
    form.append(hint(text('help')), node('div', 'field-grid two',
      label(text('site'), site), label(text('echo'), echo)), node('div', 'button-row',
      label(uiLabel('personal.checked'), period), show, reload), feedback, output);

    function load(require, done) {
      clear();
      if (show.disabled) return;
      const body = {...selection, site_profile:site.value, echo_profile:echo.value || site.value,
        window:period.value, require};
      run(() => post('ipv6-history', body), report => {
        if (edit.contains(form)) done(report);
      }, feedback);
    }
    function display(report) {
      const stamp = at => new Date(at * 1000).toLocaleString(lang);
      const elapsed = new Intl.RelativeTimeFormat(lang, {style:'short'});
      const seconds = new Intl.NumberFormat(lang, {style:'unit', unit:'second', maximumFractionDigits:2});
      function attempt(side, success) {
        const title = side.result === 'stale' ? text('stale') :
          side.result === 'passed' ? success : uiLabel('family.' + side.result);
        const cell = node('td', '', title);
        if (side.result !== 'passed' && Object.hasOwn(statuses, side.status))
          cell.append(hint(uiLabel(statuses[side.status])));
        if (side.checked_at !== null) {
          const age = report.as_of - side.checked_at;
          const [unit, scale] = age >= 86400 ? ['day',86400] : age >= 3600 ? ['hour',3600] :
            age >= 60 ? ['minute',60] : ['second',1];
          cell.append(hint(stamp(side.checked_at) + ' · ' + elapsed.format(-Math.floor(age / scale), unit)));
        }
        return cell;
      }
      const labels = {
        all:uiLabel('personal.all'), both:uiLabel('family.site_both_ipv6'),
        site:uiLabel('family.site_target_ipv6'), exit:uiLabel('family.site_exit_ipv6'),
        ipv4:uiLabel('family.site_exit_ipv4'), 'site-unknown':text('siteUnknown'),
        'exit-unknown':uiLabel('family.noExit'), missing:text('missing'), apart:uiLabel('family.apart'),
      };
      const filter = node('select'), count = hint(''), table = node('div', 'table-wrap');
      count.setAttribute('role', 'status');
      for (const [key, title] of Object.entries(labels))
        filter.append(new Option(title + ' · ' + fmt(report.counts[key]), key));
      const matches = () => report.rows.filter(row => filter.value === 'all' || row.matches.includes(filter.value));
      function recheck(done) {
        const expected = matches();
        if (!expected.length) return;
        load(filter.value, latest => {
          // A check may have finished, aged out or replaced an earlier success since display.
          if (JSON.stringify(latest.rows) !== JSON.stringify(expected)) {
            feedback.textContent = text('changed');
            return;
          }
          done(latest);
        });
      }
      const mark = button(text('pick'), () => recheck(latest => {
        pick(latest.rows.map(row => selection.ids[row.position - 1]));
      }));
      const save = button(uiLabel('family.save'), () => recheck(latest => {
        const rows = latest.rows.map(row => ({...row, list_row:positions[row.position - 1]}));
        saveText(JSON.stringify({...latest, rows}, null, 2), 'ipv6-history.json');
        output.append(controls, count, table);
      }));
      const controls = node('div', 'button-row', label(uiLabel('family.siteFilter'), filter), mark, save);
      function renderRows() {
        const visible = matches(), skipped = selection.ids.length - report.counts.all;
        count.textContent = text('asOf', {time:stamp(report.as_of), shown:visible.length, total:report.counts.all});
        if (skipped) count.append(' · ' + text('skipped', {count:skipped}));
        mark.disabled = save.disabled = !visible.length;
        table.replaceChildren();
        if (!visible.length) {
          table.append(hint(t('cat.empty')));
          return;
        }
        const head = node('tr'), rows = node('tbody');
        for (const title of [uiLabel('family.rows'), uiLabel('family.siteTarget'), uiLabel('family.siteEcho'), text('gap')])
          head.append(node('th', '', title));
        for (const row of visible) {
          const exit = row.echo.exit_family === 6 ? labels.exit : row.echo.exit_family === 4 ? labels.ipv4 : labels['exit-unknown'];
          const result = node('td', '', row.gap_s === null ? '—' : seconds.format(row.gap_s));
          if (row.matches.includes('both')) result.append(node('div', 'badge pass', labels.both));
          if (row.matches.includes('apart')) result.append(node('div', 'badge warn', labels.apart));
          if (row.truncated) result.append(hint(uiLabel('family.truncated')));
          rows.append(node('tr', '', node('td', '', String(positions[row.position - 1])),
            attempt(row.site, labels.site), attempt(row.echo, exit), result));
        }
        table.append(node('table', 'imp-table', node('thead', '', head), rows));
      }
      filter.addEventListener('change', renderRows);
      output.append(controls, count, table);
      renderRows();
    }
  }

  function list(area, status, run, active, initialSelection = null) {
    showingList = true;
    const fromSubscription = !!initialSelection?.exits;
    const scheduleScope = initialSelection?.scheduleScope;
    const originals = store => scheduleScope.selection.filter(key => key.storage === store);
    const selected = new Set(), target = input('url'), echo = input('checkbox'), forgery = input('checkbox');
    const pinIPv6 = input('checkbox'), pinAddress = input('text');
    pinIPv6.id = 'personal-ipv6-pin';
    pinAddress.id = 'personal-ipv6-address';
    pinAddress.maxLength = 45;
    pinAddress.autocomplete = pinIPv6.autocomplete = 'off';
    pinAddress.spellcheck = false;
    const pinFields = node('div', '', label(uiLabel('personal.pinAddress'), pinAddress),
      hint(uiLabel('personal.pinHelp')));
    pinIPv6.addEventListener('change', () => {
      pinAddress.value = '';
      syncChecks();
      if (pinIPv6.checked) pinAddress.focus();
    });
    const expected = input('number'), contains = input('text'), interval = input('number');
    const hardLimit = input('checkbox'), name = input('text');
    name.maxLength = 80;
    name.required = true;
    hardLimit.checked = true;
    expected.min = 200;
    expected.max = 399;
    contains.maxLength = 256;
    interval.min = 0;
    interval.max = 10080;
    let onlyStable = false, profile = '', comparison = '', family = null, targetIPv6 = false;
    let profileExitIPv6 = false, ipv6Window = 'last_7d';
    let statusFilter = 'all', providerFilter = '';
    let networks = false, subnetCap = 0, observedRunning = false;
    const file = input('file'), notice = hint(''), fileNotice = hint('');
    file.accept = '.txt,.js,.mjs,text/plain,text/javascript,application/javascript';
    fileNotice.setAttribute('aria-live', 'polite');
    const clear = button(uiLabel('personal.referenceClear'), () => setReference());
    const referenceRow = node('div', 'button-row', notice, clear);
    const paired = input('checkbox'), textURL = input('url'), jsURL = input('url'), owner = input('text');
    textURL.required = jsURL.required = owner.required = true;
    textURL.maxLength = jsURL.maxLength = 2048;
    owner.maxLength = 253;
    const pairFields = node('div', '', hint(uiLabel('integrityNow.pairHelp')), node('div', 'field-grid',
      label('.txt · URL', textURL), label('.js · URL', jsURL), label(uiLabel('integrityNow.pairOwner'), owner)));
    const pairNotice = node('div', 'hint');
    pairNotice.setAttribute('role', 'status');
    const pairControls = node('div', '', label(uiLabel('integrityNow.pair'), paired), pairNotice, pairFields);
    let pinnedPair = null, pairDefaults = [], skipDefault = false;
    function matchingDefault() {
      if (!pairDefaults.length || !(savedEligible() || /^https?:\/\/[a-z\d.-]+(?::\d+)?\/?$/i.test(target.value))) return;
      try {
        const origin = new URL(target.value).origin;
        return pairDefaults.find(p => new URL(p.spec.target).origin === origin);
      } catch {}
    }
    function syncPair(ordinary) {
      const match = matchingDefault();
      const automatic = pinnedPair?.default_token;
      const eligible = ordinary && !pinIPv6.checked && !reference && !skipDefault && (!paired.checked || automatic);
      if (automatic && (!eligible || !match?.pair_active || automatic !== match.pair_default)) setPair();
      if (eligible && match?.pair_active && !paired.checked) {
        setPair({...match.spec.reference_pair, default_token:match.pair_default});
      }
      pairNotice.replaceChildren();
      if (pinnedPair?.default_token) {
        if (pairNotice.style) pairNotice.style.overflowWrap = 'anywhere';
        pairNotice.append('HTTP 200 · ' + uiLabel('integrityNow.defaultActive'),
          node('div', 'mono', pinnedPair.text), node('div', 'mono', pinnedPair.js));
      } else if (eligible && match && !match.pair_active) {
        pairNotice.append(uiLabel('integrityNow.defaultPaused'));
      }
      pairNotice.hidden = !pairNotice.textContent;
      pairFields.hidden = !paired.checked || !!pinnedPair?.default_token;
    }
    function setPair(pair) {
      pinnedPair = pair || null;
      paired.checked = !!pair;
      textURL.value = pair?.text || '';
      jsURL.value = pair?.js || '';
      owner.value = pair?.confirm_owner || '';
    }
    function pairSpec() {
      if (!textURL.reportValidity() || !jsURL.reportValidity() || !owner.reportValidity()) return null;
      try {
        const base = new URL(target.value), text = new URL(textURL.value), js = new URL(jsURL.value);
        if (!reference && !echo.checked && (!expected.value || Number(expected.value) === 200) &&
            text.origin === base.origin && js.origin === base.origin && owner.value.trim().toLowerCase() === base.hostname &&
            /[.]txt$/i.test(textURL.value) && /[.]js$/i.test(jsURL.value)) {
          return pinnedPair || {text:textURL.value, js:jsURL.value, confirm_owner:owner.value.trim()};
        }
      } catch {}
      status.textContent = uiLabel('integrityNow.pairError');
      return null;
    }
    let reference = null, syncChecks;
    function setReference(data = null, message = '') {
      reference = data || message ? {url:target.value, data, message} : null;
      syncChecks();
    }
    function referenceIssue() {
      if (!reference) return '';
      if (reference.url !== target.value) return 'personal.referenceReset';
      if (reference.message) return reference.message;
      return echo.checked || (expected.value && Number(expected.value) !== 200) ? 'personal.referenceRule' : '';
    }
    const savedNotice = hint('');
    savedNotice.setAttribute('role', 'status');
    const automatic = hint('');
    const chooseReference = button(uiLabel('integrityNow.choose'), () => file.click());
    const integrityControls = node('div', 'button-row', automatic, chooseReference);
    const inspectSaved = button(uiLabel('personal.referenceDefaultRefresh'), () => savedAction('status'));
    const saveDefault = button(uiLabel('personal.referenceDefaultSave'), () => savedAction('save'));
    const removeDefault = button(uiLabel('personal.referenceDefaultRemove'), () => savedAction('remove'));
    const savedControls = node('div', 'button-row', inspectSaved, saveDefault, removeDefault);
    let savedURL = '', savedState = null, savedBusy = false, savedRequest = 0;
    function savedEligible() {
      // Never send a query, fragment, userinfo, local filename or file bytes for a lookup.
      return target.value.length <= 2048 &&
        /^https?:\/\/[a-z\d.-]+(?::\d+)?(?:\/[a-z\d._~-]+)+$/i.test(target.value) &&
        !/\/\.{1,2}(?:\/|$)/.test(target.value) &&
        !/\/\.well-known\/proxy-workbench\/v1\/check\.(txt|js)$/.test(target.value);
    }
    function syncSaved() {
      if (savedURL !== target.value) {
        savedRequest++;
        savedURL = target.value;
        savedState = null;
        savedBusy = false;
        savedNotice.textContent = '';
      }
      const blocked = target.disabled || savedBusy || !savedEligible();
      inspectSaved.disabled = blocked;
      saveDefault.disabled = blocked || !savedState || !reference?.data || !!referenceIssue();
      removeDefault.disabled = blocked || !savedState?.configured;
      savedNotice.hidden = !savedNotice.textContent;
      const fixture = /^https?:\/\/[^/?#@]+\/\.well-known\/proxy-workbench\/v1\/check\.(txt|js)$/.test(target.value);
      const ordinary = !echo.checked && (!expected.value || Number(expected.value) === 200);
      const eligible = ordinary && !contains.value.trim();
      const configured = fixture || savedState?.configured;
      automatic.textContent = reference ? '' : configured ? uiLabel(eligible ?
        'integrityNow.active' : 'integrityNow.inactive') : uiLabel('integrityNow.help');
      chooseReference.hidden = !ordinary || !!reference;
      chooseReference.disabled = target.disabled;
      syncPair(ordinary);
      pairControls.inert = target.disabled;
      paired.disabled = !!reference || pinIPv6.checked;
      pinFields.hidden = !pinIPv6.checked;
      pinIPv6.disabled = target.disabled || (paired.checked && !pinnedPair?.default_token);
      pinAddress.disabled = target.disabled || !pinIPv6.checked;
      integrityControls.hidden = paired.checked || !target.value || !!reference || (!ordinary && !configured);
    }
    async function savedAction(action) {
      syncSaved();
      if (!active() || savedBusy || target.disabled || !savedEligible()) return;
      const url = target.value;
      const body = {action, target:url};
      if (action !== 'status') {
        const saving = action === 'save';
        if (!savedState || (saving ? saveDefault.disabled : removeDefault.disabled)) return;
        const question = saving ? 'personal.referenceDefaultConfirm' : 'personal.referenceDefaultDelete';
        if (!confirm(uiLabel(question) + '\n\n' + url)) return;
        Object.assign(body, {revision:savedState.revision, binding:savedState.binding, confirm:true});
        if (saving) body.reference = {sha256:reference.data.sha256, bytes:reference.data.bytes};
      }
      const request = ++savedRequest;
      const current = () => active() && request === savedRequest && target.value === url;
      savedBusy = true;
      savedNotice.textContent = uiLabel('personal.working');
      syncSaved();
      try {
        const result = await post('reference-store', body);
        if (!current()) return;
        if (typeof result?.configured !== 'boolean' || !Number.isSafeInteger(result.revision) ||
            result.revision < 0 || !/^[a-f0-9]{64}$/.test(result.binding)) throw new Error();
        savedState = result;
        savedNotice.textContent = uiLabel(result.configured ?
          'personal.referenceDefaultPresent' : 'personal.referenceDefaultAbsent');
        if (action !== 'status') savedNotice.textContent += ' ✓';
      } catch (error) {
        if (!current()) return;
        savedState = null;
        savedNotice.textContent = uiLabel(error?.code === 'revision_changed' ?
          'personal.referenceDefaultStale' : 'personal.referenceDefaultError');
      } finally {
        if (current()) {
          savedBusy = false;
          syncSaved();
        }
      }
    }
    paired.addEventListener('change', () => {
      skipDefault = true;
      if (pinnedPair?.default_token) setPair();
      pinnedPair = null;
      syncChecks();
    });
    for (const field of [textURL, jsURL, owner]) field.addEventListener('input', () => {
      pinnedPair = null;
    });
    target.addEventListener('change', () => {
      // Blur can fire between mouse down and up. A new hint must not move the pressed control.
      const version = savedRequest;
      function lookup() {
        if (!active() || version !== savedRequest) return;
        if (area.matches(':active')) requestAnimationFrame(lookup);
        else savedAction('status');
      }
      lookup();
    });
    target.addEventListener('input', () => {
      pinAddress.value = '';
      skipDefault = false;
      if (reference && reference.url !== target.value) setReference(null, 'personal.referenceReset');
      else syncChecks();
    });
    expected.addEventListener('input', () => syncChecks());
    contains.addEventListener('input', () => syncChecks());
    echo.addEventListener('change', () => syncChecks());
    file.addEventListener('change', async () => {
      const chosen = file.files[0];
      file.value = '';
      if (!chosen) return;
      if (!target.value) return setReference(null, 'personal.referenceRule');
      if (!chosen.size || chosen.size > 131072) return setReference(null, 'personal.referenceError');
      // Replacing a file, changing the URL or loading a profile invalidates even a pending read.
      setReference(null, 'personal.working');
      const pending = reference;
      try {
        const bytes = await chosen.arrayBuffer();
        if (bytes.byteLength !== chosen.size) throw new Error();
        const digest = await crypto.subtle.digest('SHA-256', bytes);
        if (!active() || pending !== reference) return;
        if (target.value !== pending.url) return setReference(null, 'personal.referenceReset');
        const sha256 = Array.from(new Uint8Array(digest), byte => byte.toString(16).padStart(2, '0')).join('');
        setReference({sha256, bytes:bytes.byteLength});
        if (!savedState && !savedBusy) savedAction('status');
      } catch {
        if (active() && pending === reference) setReference(null, 'personal.referenceError');
      }
    });
    function checkSpec() {
      if (referenceIssue() || !target.reportValidity() || !expected.reportValidity() || !interval.reportValidity()) return null;
      const request = {target:target.value};
      if (pinIPv6.checked) {
        const address = pinAddress.value.trim();
        try {
          const url = new URL(request.target);
          if (paired.checked || url.protocol !== 'https:' || url.username || url.password || url.hash ||
              !/^[a-z0-9.-]+\.[a-z][a-z0-9-]*$/i.test(url.hostname) ||
              !/^[23][a-f0-9]{3}:[a-f0-9:]+$/i.test(address)) throw new Error();
          new URL('https://[' + address + ']/');
        } catch {
          status.textContent = uiLabel('personal.pinInvalid');
          return null;
        }
        if (!confirm([uiLabel('personal.pinConfirm'), request.target, address].join('\n'))) return null;
        request.ipv6_pin = {address, confirm_owned:{target:request.target, address}};
      }
      if (paired.checked) {
        request.reference_pair = pairSpec();
        if (!request.reference_pair) return null;
      }
      if (reference) request.reference = reference.data;
      if (echo.checked) request.exit_lookup = true;
      if (forgery.checked) request.check_certificates = true;
      if (expected.value) request.expected_status = Number(expected.value);
      if (contains.value.trim()) request.contains = contains.value.trim();
      if (interval.value) request.interval_min = Number(interval.value);
      return request;
    }

    function siteFiles() {
      const paths = node('div', 'button-row');
      const download = button(uiLabel('personal.siteFiles'), async () => {
        let origin;
        try {
          const url = new URL(target.value);
          if (!['http:', 'https:'].includes(url.protocol) || url.username || url.password) throw new Error();
          origin = url.origin;
        } catch {
          status.textContent = uiLabel(errors.invalid_target);
          return;
        }
        paths.replaceChildren();
        download.disabled = true;
        try {
          const data = await post('integrity-site', {origin});
          if (!active() || !download.isConnected) return;
          if (!Array.isArray(data.paths) || data.paths.length !== 2 ||
              !data.paths.every(path => /^\/\.well-known\/proxy-workbench\/v1\/check\.(txt|js)$/.test(path)) ||
              typeof data.archive !== 'string' || data.archive.length > 16384) throw new Error();
          const bytes = Uint8Array.from(atob(data.archive), c => c.charCodeAt(0));
          await saveAsFallback(new Blob([bytes], {type:'application/zip'}), 'workbench-integrity.zip');
          if (!active() || !download.isConnected) return;
          for (const path of data.paths) {
            const url = origin + path;
            paths.append(button(url, () => {
              if (target.disabled) return;
              target.value = url;
              pinAddress.value = '';
              expected.value = '200';
              contains.value = '';
              echo.checked = false;
              setPair();
              setReference();
              target.focus();
            }));
          }
          status.textContent = '';
        } catch {
          if (active()) status.textContent = uiLabel('personal.actionFailedCheckTheInputAnd');
        } finally { download.disabled = false; }
      });
      return node('div', '', download, hint(uiLabel('personal.siteFilesHelp')), paths);
    }

    function profileRow(entry, onLoad) {
      return node('div', 'button-row', node('b', '', entry.name), node('code', '', entry.id.slice(0,8)),
        node('span', 'hint', storeName(entry.storage)), button(uiLabel('personal.profileUse'), onLoad));
    }

    function profileControls(data) {
      pairDefaults = (data.profiles || []).filter(p => p.pair_default);
      const box = node('details', 'advanced-accordion', node('summary', '', uiLabel('personal.overview')));
      const storage = node('select');
      storage.append(new Option(sessionTitle(), 'session'));
      storage.value = 'session';
      if (data.file_unlocked) storage.append(new Option(fileTitle(), 'file'));
      if (scheduleScope && !originals('session').length) storage.value = 'file';
      const save = button(uiLabel('personal.profileSave'), () => {
        if (!name.reportValidity()) return;
        const fields = checkSpec();
        if (!fields) return;
        run(() => post('profile-save', {...fields, name:name.value, storage:storage.value}), result => {
          render(result);
          status.textContent = uiLabel('personal.profileSave') + ' ✓';
        });
      });
      box.append(node('div', 'field-grid', label(uiLabel('personal.targetStatus'), expected),
        label(uiLabel('personal.targetRule'), contains), label(uiLabel('personal.targetMinInterval'), interval)),
        siteFiles(), label(uiLabel('personal.referenceFile'), file), fileNotice, hint(uiLabel('personal.referenceHelp')),
        hint(uiLabel('personal.referenceRule')), savedControls, hint(uiLabel('personal.profileHelp')),
        node('div', 'field-grid', label(uiLabel('personal.profileName'), name),
          label(uiLabel('personal.passwordStorage'), storage)), save);
      function load(entry) {
        const spec = entry.spec;
        name.value = entry.name;
        storage.value = entry.storage;
        target.value = spec.target;
        pinIPv6.checked = !!spec.ipv6_pin;
        pinAddress.value = spec.ipv6_pin?.address || '';
        echo.checked = !!spec.exit_lookup;
        forgery.checked = !!spec.check_certificates;
        interval.value = spec.interval_min || '';
        expected.value = spec.expected_status || '';
        contains.value = spec.contains || '';
        skipDefault = true;
        setPair(spec.reference_pair);
        setReference(spec.reference);
        savedAction('status');
        target.focus();
      }
      for (const entry of data.profiles || []) {
        const remove = button(uiLabel('personal.delete'), () => {
          if (!confirm(uiLabel('personal.profileDelete'))) return;
          run(() => post('profile-delete', {id:entry.id, storage:entry.storage, confirm:true}), render);
        });
        const row = profileRow(entry, () => load(entry));
        row.append(remove);
        box.append(row);
        const pair = entry.spec.reference_pair;
        if (pair) {
          const origin = new URL(entry.spec.target).origin;
          const token = entry.pair_default;
          const title = uiLabel(token ? 'integrityNow.defaultRemove' : 'integrityNow.defaultSave');
          const changeDefault = button(title, () => {
            const details = [title, entry.name, storeName(entry.storage), origin, ...['text', 'js'].map(kind =>
              pair[kind] + '\nSHA-256 ' + pair.references[kind].sha256)];
            if (!token) details.push('HTTP 200 · ' + uiLabel('integrityNow.defaultConfirm'));
            if (!confirm(details.join('\n\n'))) return;
            const body = {id:entry.id, storage:entry.storage, confirm:true, action:token ? 'remove' : 'save'};
            if (token) body.token = token;
            run(() => post('pair-default', body), result => {
              render(result);
              status.textContent = title + ' ✓';
            });
          });
          changeDefault.disabled = !token && pairDefaults.some(p => new URL(p.spec.target).origin === origin);
          row.append(changeDefault);
          if (token && !entry.pair_active) box.append(hint(uiLabel('integrityNow.defaultPaused')));
        }
      }
      box.inert = !!data.running;
      return {box, save, storage, load};
    }
    target.required = true;
    target.placeholder = 'https://example.org/';
    let pendingFamily;
    const refresh = () => run(async () => {
      const data = await post(networks ? 'network-inventory' : 'list', {});
      if (pendingFamily && !data.running) {
        const {selection, id, values, previous} = pendingFamily;
        pendingFamily = null;
        try {
          const history = await post('family-history', selection);
          const report = history.runs.find(entry => entry.run === id);
          if (report?.site_echo) Object.assign(report, {values, previous});
          data.familyResult = {selection, report};
        } catch {
          data.familyResult = {selection, stale:true};
        }
      }
      return data;
    }, render);
    // While a run is in progress, avoid rereading and rebuilding all private histories.
    // Keep Stop usable during a poll. Ignore any late response after leaving this panel.
    let pollVersion = 0;
    function nextProgress(delay) {
      clearTimeout(timer);
      const version = ++pollVersion;
      timer = setTimeout(async () => {
        if (!active() || version !== pollVersion) return;
        try {
          const state = await post('check-progress', {});
          if (!active() || version !== pollVersion) return;
          if (!state.running) {
            if (area.inert) nextProgress(500);
            else refresh();
            return;
          }
          const p = state.progress;
          status.textContent = uiLabel('resumeOwn.live', {done:p.checked, total:p.total, skipped:p.skipped});
          nextProgress(1500);
        } catch {
          if (!active() || version !== pollVersion) return;
          status.textContent = t('error.network');
          nextProgress(5000);
        }
      }, delay);
    }
    const stop = button(uiLabel('personal.stopCheck'), () => {
      clearTimeout(timer);
      ++pollVersion;
      run(() => post('stop', {}), () => {}).finally(() => { if (active()) nextProgress(500); });
    });
    let restoredInterval;
    function schedules(data, restore, editProfile) {
      const box = node('details', 'advanced-accordion', node('summary', '', t('sched.title')));
      const minutes = input('number'), plans = node('div');
      const createButtons = new Map();
      minutes.min = '15';
      minutes.max = '10080';
      minutes.step = '1';
      minutes.value = String(restoredInterval || (scheduleScope ? 15 : 60));
      box.open = !!restoredInterval || !!scheduleScope;
      restoredInterval = null;
      function clearReview(message) {
        for (const control of createButtons.values()) control.hidden = true;
        plans.replaceChildren(hint(message));
      }
      const scoped = async payload => {
        try {
          return await post('vpn-preview', {...scheduleScope, ...payload});
        } catch (error) {
          if (['not_active', 'preview_expired', 'unknown_grant', 'check_selection_changed'].includes(error?.code)) {
            clearReview(uiLabel('vpn.exitsChanged'));
            throw Object.assign(new Error(), {code:'check_selection_changed'});
          }
          throw error;
        }
      };
      const load = async () => {
        if (!scheduleScope) return post('schedule', {action:'list', saved:true});
        return scoped({action:'exit-schedule-review'});
      };
      let stopping = false;
      const change = (body, entry) => run(async () => {
        if (scheduleScope && entry) {
          const plan = body.saved ? {saved:body.saved} :
            {storage:body.storage, profile_id:body.profile_id, interval_min:body.interval_min};
          if (body.device_only) plan.device_only = true;
          await scoped({action:'exit-schedule-start',
            plan, spec:entry.spec, confirm:true});
        } else await post('schedule', body);
        if (scheduleScope) {
          // A successful write stands even if the following review is busy.
          // Retire its controls before asking for a fresh, authorized selection.
          const removed = body.action === 'delete';
          clearReview(removed ? t('sched.removed') : t('sched.title') + ' ✓');
          // Removing an in-flight plan signals Stop. The worker can still be
          // winding down, during which a device review must refuse admission.
          if (removed && (await post('check-progress', {})).running) {
            stopping = true;
            return null;
          }
        }
        return load();
      }, result => {
        if (stopping) nextProgress(500);
        else show(result);
      });
      const scopeNote = scheduleScope && uiLabel('vpn.watchScope', {device:scheduleScope.id.slice(-8)});
      function describe(entry, temporary) {
        return scheduleScope ? [temporary ? uiLabel('vpn.timerTitle') : scopeNote, ...originals(entry.storage).map(key =>
          key.id.slice(-10) + ' · r' + key.revision)] : [];
      }
      const timerNote = until => uiLabel('vpn.timerNote', {until: new Date(until * 1000).toLocaleString(lang)});
      const review = (entry, count, period, temporary = false) => {
        const {target, reference_pair:pair, ipv6_pin:pin} = entry.spec;
        return [entry.name + ' · ' + storeName(entry.storage), target,
          ...(pair ? [pair.text, pair.js, uiLabel('integrityNow.pairHelp')] : []),
          ...(pin ? [pin.address, uiLabel('personal.pinConfirm')] : []),
          uiLabel('personal.selected') + ' ' + count, t('sched.interval') + ' ' + period,
          ...(temporary ? [scheduleScope.id.slice(-8), timerNote(scheduleScope.expires_at)] :
            [entry.storage === 'file' ? uiLabel('scheduleOwn.remember') : sessionTitle()]),
          ...describe(entry, temporary)];
      };
      function savedPlans(rows) {
        if (!rows.length) return;
        plans.append(node('h3', '', uiLabel('scheduleOwn.saved')));
        const items = new Map(data.items.map(item => [item.id, item]));
        for (const plan of rows) {
          const entry = data.profiles.find(p => p.storage === 'file' && p.id === plan.profile_id);
          const title = [entry?.name || fileTitle(), plan.count ? uiLabel('personal.selected') + ' ' + plan.count : '',
            plan.interval_min ? t('sched.interval') + ' ' + plan.interval_min : ''].filter(Boolean).join(' · ');
          const forget = button(uiLabel('keepCheck.forget'), () => {
            if (confirm(title + '\n' + uiLabel('scheduleOwn.remove')))
              change({action:'delete', saved:plan.token, confirm:true});
          });
          const actions = node('div', 'button-row');
          plans.append(node('strong', '', title));
          if (!entry || plan.reason || !plan.ids?.length || plan.ids.some((id, i) => {
            const item = items.get(id);
            return item?.storage !== 'file' || item.revision !== plan.revisions[i];
          })) {
            const issue = plan.reason === 'profile_changed' ? 'resumeOwn.profile' :
              Object.hasOwn(statuses, plan.reason) ? statuses[plan.reason] : 'resumeOwn.stale';
            plans.append(hint(uiLabel(issue)));
          } else {
            const details = review(entry, plan.count, plan.interval_min);
            const info = [entry.spec.target];
            if (plan.pending) {
              info.push(t('progress.remaining', {count:fmt(plan.pending)}),
                uiLabel('personal.checked') + ' ' + plan.last.checked, uiLabel('personal.working2') + ' ' + plan.last.passed);
            }
            if (plan.backoff_until) info.push(uiLabel('scheduleOwn.wait', {
              time:new Date(plan.backoff_until * 1000).toLocaleString(lang)}));
            if (plan.restricted) info.push(uiLabel('scheduleOwn.network'));
            plans.append(hint(info.join(' · ')));
            const selection = node('details', '', node('summary', '', uiLabel('personal.selected') + ' ' + plan.count));
            const list = node('ol');
            for (const id of plan.ids) list.append(node('li', '', items.get(id).proxy + ' · ' + id.slice(-8)));
            selection.append(list);
            plans.append(selection);
            const select = button(selectionLabel('restore'), () => {
              if (!confirm(title + '\n' + selectionLabel('reset'))) return;
              run(load, result => {
                const current = result.saved.find(p => p.token === plan.token);
                if (!current?.ids || current.reason) {
                  show(result);
                  status.textContent = uiLabel('resumeOwn.stale');
                  return;
                }
                restoredInterval = current.interval_min;
                restore(current.ids);
              });
            });
            const resume = button(t('sched.resume'), () => {
              if (confirm([t('sched.resume') + '?', ...details, ...info.slice(1)].join('\n')))
                change({action:'create', saved:plan.token, confirm:true}, entry);
            }, 'primary');
            if (!scheduleScope) actions.append(select);
            actions.append(resume);
          }
          if (!scheduleScope) actions.append(forget);
          plans.append(actions);
        }
      }
      const show = result => {
        plans.replaceChildren();
        if (!result.plans.length && !result.saved.length) plans.append(hint(t('sched.empty')));
        for (const plan of result.plans) {
          const entry = data.profiles.find(p => p.storage === plan.storage && p.id === plan.profile_id);
          const next = Math.max(plan.next_at || 0, plan.backoff_until || 0);
          const when = plan.state === 'paused' ? t('sched.paused') : plan.running ? uiLabel('personal.working') : next ?
            new Date(next * 1000).toLocaleString(lang) : t('sched.noNext');
          const remove = button(t('sched.remove'), () => {
            if (plan.device_until || plan.storage !== 'file' || plan.reason === 'vault_locked' ||
                confirm(uiLabel('scheduleOwn.remove')))
              change({action:'delete', id:plan.id});
          });
          const planTitle = entry ? entry.name + (scheduleScope ? ' · ' + plan.id : '') : plan.id;
          plans.append(node('div', 'button-row', node('b', '', planTitle),
            node('span', '', uiLabel('personal.selected') + ' ' + plan.count + ' · ' + t('pool.nextAttempt') + ' ' + when),
            ...(!scheduleScope || plan.exact ? [remove] : [])));
          if (plan.device_until) plans.append(hint(timerNote(plan.device_until)));
          if (plan.pending > 0) plans.append(hint(t('progress.remaining', {count:fmt(plan.pending)})));
          if (plan.network_paused) plans.append(hint(uiLabel('scheduleOwn.network')));
          const last = plan.last;
          if (last?.at) {
            const details = [t('sched.last') + ' ' + new Date(last.at * 1000).toLocaleString(lang)];
            if (Number.isInteger(last.checked)) {
              details.push(uiLabel('personal.checked') + ' ' + last.checked,
                uiLabel('personal.working2') + ' ' + last.passed,
                uiLabel('personal.errors') + ' ' + last.failed, t('sched.skipped') + ' ' + last.skipped);
            }
            plans.append(hint(details.join(' · ')));
          }
          const reason = plan.reason || last?.error || last?.outcome;
          if (reason) {
            const message = Object.hasOwn(statuses, reason) ? uiLabel(statuses[reason]) :
              Object.hasOwn(errors, reason) ? uiLabel(errors[reason]) :
              ['profile_changed', 'revision_changed', 'selection_changed'].includes(reason) ?
                t('pickedList.stale') : uiLabel('personal.unavailable');
            plans.append(hint(t('sched.reason') + ' · ' + message));
          }
        }
        savedPlans(result.saved);
        if (scheduleScope) {
          for (const [profile, control] of createButtons) {
            control.hidden = result.plans.some(p => p.exact && p.profile_id === profile.id && p.storage === profile.storage) ||
              (profile.storage === 'file' && result.saved.some(p => p.profile_id === profile.id));
          }
        }
      };
      box.addEventListener('toggle', () => {
        if (scheduleScope && (data.running || stopping)) return;
        if (box.open) run(load, show);
        else plans.replaceChildren();
      });
      if (scheduleScope) {
        box.append(node('strong', '', scopeNote), hint(uiLabel('vpn.watchNote')));
        for (const store of ['session', 'file']) {
          const rows = originals(store);
          if (!rows.length) continue;
          box.append(node('div', 'button-row', node('b', '', storeName(store)),
            hint(rows.map(key => key.id.slice(-10) + ' · r' + key.revision).join(', ')),
            button(uiLabel('personal.profileSave'), () => editProfile(store))));
        }
      }
      box.append(hint((data.file_unlocked ? uiLabel('scheduleOwn.remember') : sessionTitle()) + ' · ' + t('sched.interval') + ' 15–10080'),
        label(t('sched.interval'), minutes), plans);
      for (const profile of data.profiles) {
        if (scheduleScope && !originals(profile.storage).length) continue;
        const title = profile.name + ' · ' + (profile.storage === 'file' ? fileTitle() : sessionTitle()) +
          (scheduleScope ? ' · ' + profile.spec.target + ' · ' + t('sched.interval') + ' ≥ ' +
            Math.max(profile.spec.interval_min || 0, 15) : '');
        const schedule = button(t('sched.create'), () => {
          const period = Number(minutes.value);
          const ids = scheduleScope ? originals(profile.storage).map(key => key.id) : [...selected];
          if (!Number.isInteger(period) || period < 15 || period > 10080 ||
            period < (profile.spec.interval_min || 0) || !ids.length || ids.length > 200 ||
            (!scheduleScope && data.items.some(x => selected.has(x.id) && x.storage !== profile.storage))) {
            status.textContent = t('error.input') + ' · ' + t('sched.interval') + ' 15–10080 · ' + uiLabel('personal.selected') + ' 1–200';
            return;
          }
          if (confirm(review(profile, ids.length, period).join('\n')))
            change({action:'create', confirm:true, ids, storage:profile.storage,
              profile_id:profile.id, interval_min:period}, profile);
        });
        if (scheduleScope) {
          const row = node('div', 'button-row', node('strong', '', title), schedule);
          if ((profile.spec.interval_min || 0) <= 10) {
            row.append(button(uiLabel('vpn.timerTitle'), () => {
              const ids = originals(profile.storage).map(key => key.id);
              if (confirm(review(profile, ids.length, 10, true).join('\n'))) {
                change({action:'create', confirm:true, device_only:true, ids, storage:profile.storage,
                  profile_id:profile.id, interval_min:10}, profile);
              }
            }));
          }
          row.hidden = true;
          createButtons.set(profile, row);
          box.append(row);
        } else box.append(node('div', 'button-row', node('strong', '', title), schedule));
      }
      return box;
    }
    // Filter changes reuse the listing. Consume mutation results just once.
    function render({failed, changed, ...data}) {
      clearTimeout(telegramTimer);
      clearTimeout(usageTimer);
      clearTimeout(udpHistoryTimer);
      ++pollVersion;
      const {summary, running, progress} = data;
      const exits = initialSelection?.exits;
      const requested = exits ? null : initialSelection;
      initialSelection = null;
      if (requested) {
        const found = data.items.filter(item => item.id === requested.id);
        const match = found[0];
        if (found.length !== 1 || match.storage !== requested.storage ||
            match.revision !== requested.revision ||
            (requested.replacement ? !match.managed || match.managed_by !== 'Webshare' ||
              ['expired', 'unavailable'].includes(match.status) :
              requested.line ? match.provider !== 'Scrapoxy' || !match.auth : match.expires !== requested.expires) ||
            match.status === 'delete_pending') {
          status.textContent = uiLabel(requested.line || requested.replacement ? 'provider.theListChangedOrThePreview' : 'renewDesk.stale');
          return;
        }
        selected.add(match.id);
        if (requested.line) status.textContent = uiLabel('scrapoxy.selected', {line:requested.line});
      }
      if (observedRunning && !running) document.dispatchEvent?.(new Event('pwb:check-settled'));
      observedRunning = Boolean(running);
      const tasks = new Map(), compared = new Set();
      for (const item of data.items) {
        for (const site of item.history?.sites || []) {
          tasks.set(site.profile_id, site.origin);
          if (Object.hasOwn(comparisons, site.reference_status)) compared.add(site.profile_id);
        }
      }
      if (profile && !tasks.has(profile)) {
        // If a selection ages out, keep the IPv6 filter empty until the user clears it.
        if (targetIPv6 || profileExitIPv6) tasks.set(profile, '—');
        else profile = comparison = '';
        selected.clear();
      }
      if (comparison) compared.add(profile);
      const siteFor = item => item.history?.sites?.find(site => site.profile_id === profile);
      function matches(item) {
        if (!profile) {
          if (!comparison) return true;
          const site = latestObservation(item);
          return site?.reference_status === comparison &&
            (comparison !== 'matched' || (site.status === 'passed' && item.status === 'passed'));
        }
        const site = siteFor(item);
        return !!site && (comparison === 'changed' || site.status === 'passed') &&
          (!(targetIPv6 || profileExitIPv6) || matchesIPv6(site, targetIPv6, profileExitIPv6, ipv6Window)) &&
          (!comparison || site.reference_status === comparison);
      }
      // A mutation may return a regular list. Never apply the previous
      // inventory's metadata to a replacement or silently widen a selection.
      if (networks && !data.network_inventory) {
        area.replaceChildren();
        selected.clear();
        clearTimeout(timer);
        timer = setTimeout(refresh, 0);
        return;
      }
      const providers = [...new Set(data.items.map(item => item.provider).filter(Boolean))]
        .sort((a, b) => a.localeCompare(b, lang));
      if (!providers.includes(providerFilter)) providerFilter = '';
      const matchesStatus = item => {
        if (statusFilter === 'passed') return item.status === 'passed';
        if (statusFilter === 'errors') return item.status !== 'passed' && item.status !== 'unchecked';
        if (statusFilter === 'unchecked') return item.status === 'unchecked';
        if (statusFilter === 'expiring') return item.expiring;
        return true;
      };
      const candidates = data.items.filter(item => (!providerFilter || item.provider === providerFilter) &&
        matchesStatus(item) && (!onlyStable || item.history?.stable) &&
        (!family || item.history?.exit_family === family) && matches(item));
      const perSubnet = new Map();
      const items = !subnetCap ? candidates : candidates.filter(item => {
        const prefix = item.network?.prefix;
        if (!prefix) return false;
        const count = perSubnet.get(prefix) || 0;
        if (count >= subnetCap) return false;
        perSubnet.set(prefix, count + 1);
        return true;
      });
      const ids = items.map(item => item.id);
      const visibleIds = new Set(ids);
      const activeId = data.listener?.id;
      const checkable = items.filter(item => item.id !== activeId && item.id !== data.listener?.via_exit_id && !['expired', 'delete_pending'].includes(item.status)).map(item => item.id);
      if (exits) {
        const members = new Map(exits.map(row => [row.id, row]));
        const matched = data.items.filter(row => members.has(row.id));
        const eligible = new Set(checkable);
        if (matched.length !== members.size || new Set(matched.map(row => row.id)).size !== members.size ||
            matched.some(row => !eligible.has(row.id) || row.status === 'unavailable' ||
              row.storage !== members.get(row.id).storage || row.revision !== members.get(row.id).revision)) {
          status.textContent = uiLabel('vpn.exitsChanged');
          return;
        }
        for (const id of members.keys()) selected.add(id);
        status.textContent = scheduleScope ? uiLabel('vpn.watchSetup') : uiLabel('vpn.exitsSelected', {count:members.size});
      }
      if (failed?.length) {
        selected.clear();
        for (const id of failed) selected.add(id);
        status.textContent = (uiLabel('personal.couldNotApplyChangesTo') + ' ') + failed.length;
      } else if (changed) {
        status.textContent = (uiLabel('personal.passwordsChanged') + ' ') + changed.length;
      }
      for (const id of selected) if (!visibleIds.has(id)) selected.delete(id);
      area.replaceChildren(node('div', 'imp-counters',
        counter(uiLabel('personal.total'), summary.total), counter(uiLabel('personal.working2'), summary.passed),
        counter(uiLabel('personal.errors'), summary.errors),
        counter(uiLabel('personal.expiringIn3Days'), summary.expiring)));
      const filters = node('div', 'button-row');
      const byStatus = node('select');
      for (const [value, title] of [
        ['all', 'ownDesk.allStates'], ['passed', 'personal.working2'], ['errors', 'personal.errors'],
        ['unchecked', 'personal.unchecked'], ['expiring', 'personal.expiringIn3Days']
      ]) byStatus.add(new Option(uiLabel(title), value));
      byStatus.value = statusFilter;
      byStatus.addEventListener('change', () => {
        statusFilter = byStatus.value;
        selected.clear();
        render(data);
      });
      filters.append(label(uiLabel('ownDesk.lastState'), byStatus));
      if (providers.length) {
        const byProvider = node('select');
        byProvider.add(new Option(uiLabel('ownDesk.allProviders'), ''));
        for (const name of providers) byProvider.add(new Option(name, name));
        byProvider.value = providerFilter;
        byProvider.addEventListener('change', () => {
          providerFilter = byProvider.value;
          selected.clear();
          render(data);
        });
        filters.append(label(providerTitle(), byProvider));
      }
      if (summary.expiring) {
        const due = button(uiLabel('ownDesk.due', {count:summary.expiring}), () => {
          statusFilter = 'expiring';
          profile = comparison = providerFilter = '';
          onlyStable = false;
          family = null;
          targetIPv6 = profileExitIPv6 = false;
          ipv6Window = 'last_7d';
          subnetCap = 0;
          selected.clear();
          render(data);
        });
        filters.append(due);
      }
      if (document.getElementById('renewal-panel')) {
        filters.append(button(uiLabel('renewDesk.review'),
          () => document.dispatchEvent(new Event('pwb:renewal-review'))));
      }
      const stable = button(uiLabel('personal.stableOnly'), () => {
        onlyStable = !onlyStable;
        selected.clear();
        render(data);
      }, onlyStable ? 'primary' : 'light');
      stable.setAttribute('aria-pressed', String(onlyStable));
      stable.title = uiLabel('personal.stableHint');
      stable.disabled = Boolean(running);
      filters.append(stable);
      const networkButton = button(uiLabel('personal.subnets'), () => {
        if (networks) {
          networks = false;
          subnetCap = 0;
          selected.clear();
          render(data);
          return;
        }
        run(() => post('network-inventory', {}), latest => {
          if (!latest.network_inventory) throw new Error();
          networks = true;
          selected.clear();
          render(latest);
        });
      }, networks ? 'primary' : 'light');
      networkButton.disabled = Boolean(running);
      networkButton.setAttribute('aria-pressed', String(networks));
      filters.append(networkButton);
      if (networks) {
        const limit = input('number');
        limit.min = '0';
        limit.max = '10000';
        limit.step = '1';
        limit.required = true;
        limit.value = String(subnetCap);
        const apply = button(t('viewEdit.apply'), () => {
          if (!limit.reportValidity()) return;
          subnetCap = limit.valueAsNumber;
          selected.clear();
          render(data);
        });
        limit.addEventListener('keydown', event => {
          if (event.key === 'Enter') { event.preventDefault(); apply.click(); }
        });
        filters.append(label(uiLabel('personal.subnetCap'), limit), apply);
      }
      if (family || data.items.some(row => row.history?.exit_family)) {
        for (const version of [4, 6]) {
          const toggle = button(uiLabel('personal.latestExitFamily', {version}), () => {
            family = family === version ? null : version;
            selected.clear();
            render(data);
          }, family === version ? 'primary' : 'light');
          toggle.setAttribute('aria-pressed', String(family === version));
          toggle.disabled = Boolean(running);
          filters.append(toggle);
        }
      }
      if (tasks.size || comparison) {
        const bySite = node('select');
        bySite.append(new Option(uiLabel('personal.allSites'), ''));
        if (compared.size) {
          bySite.append(new Option(uiLabel('integrityNow.honest'), ':matched'),
            new Option(uiLabel('integrityNow.changed'), ':changed'),
            new Option(uiLabel('integrityNow.skipped'), ':unverified'));
        }
        for (const [id, origin] of tasks) {
          const title = origin + ' · ' + id.slice(0,8);
          const passed = title + ' · ' + uiLabel(statuses.passed);
          bySite.append(new Option(compared.size ? passed : title, id));
          if (compared.has(id)) {
            bySite.append(new Option(passed + ' · ' + uiLabel(comparisons.matched), id + ':matched'),
              new Option(title + ' · ' + uiLabel(comparisons.changed), id + ':changed'));
          }
        }
        bySite.value = comparison ? profile + ':' + comparison : profile;
        bySite.disabled = Boolean(running);
        bySite.addEventListener('change', () => {
          [profile, comparison = ''] = bySite.value.split(':');
          targetIPv6 = profileExitIPv6 = false;
          ipv6Window = 'last_7d';
          selected.clear();
          render(data);
        });
        const v6 = button(uiLabel('personal.profileIPv6'), () => {
          targetIPv6 = !targetIPv6;
          selected.clear();
          render(data);
        }, targetIPv6 ? 'primary' : 'light');
        v6.setAttribute('aria-pressed', String(targetIPv6));
        v6.title = uiLabel(profile ? 'personal.ipv6Rules' : 'personal.profileIPv6Hint');
        v6.disabled = Boolean(running) || !profile;
        const exit6 = button(uiLabel('personal.profileIPv6Exit'), () => {
          profileExitIPv6 = !profileExitIPv6;
          selected.clear();
          render(data);
        }, profileExitIPv6 ? 'primary' : 'light');
        exit6.setAttribute('aria-pressed', String(profileExitIPv6));
        exit6.disabled = Boolean(running) || !profile;
        exit6.title = uiLabel('personal.ipv6Rules');
        filters.append(label(uiLabel(compared.size ? 'personal.referenceProfile' : 'personal.specificSite'), bySite), v6, exit6);
        if (targetIPv6 || profileExitIPv6) {
          const windowChoice = node('select');
          windowChoice.append(new Option(uiLabel('personal.ipv6LastWeek'), 'last_7d'),
            new Option(uiLabel('personal.ipv6LastDay'), 'last_24h'),
            new Option(uiLabel('personal.ipv6TwiceWeek'), 'two_7d'),
            new Option(uiLabel('personal.ipv6TwiceDay'), 'two_24h'));
          windowChoice.value = ipv6Window;
          windowChoice.disabled = Boolean(running);
          windowChoice.addEventListener('change', () => {
            ipv6Window = windowChoice.value;
            selected.clear();
            render(data);
          });
          filters.append(label(uiLabel('personal.ipv6Checks'), windowChoice));
        }
      }
      if (window.pwbCombinedQuota) filters.append(button(uiLabel('combinedQuota.title'), () =>
        openPanel((...args) => { clearQuota = window.pwbCombinedQuota(...args); })));
      area.append(filters);
      if (profile) area.append(hint(uiLabel(targetIPv6 || profileExitIPv6 ?
        'personal.ipv6Rules' : 'personal.profileIPv6Hint')));
      if (compared.size) area.append(hint(uiLabel('integrityNow.scope')));
      // Keep the existing actions next to the summary, even when gateway
      // options, history and provider controls occupy multiple screens.
      const management = node('div', 'maint-block');
      if (items.length) area.append(management);
      let batchReview;
      const savedLists = node('div');
      function restoreSelection(selection) {
        profile = comparison = providerFilter = '';
        statusFilter = 'all';
        subnetCap = 0;
        family = null;
        onlyStable = targetIPv6 = profileExitIPv6 = false;
        selected.clear();
        for (const id of selection) selected.add(id);
        render(data);
      }
      function showLists() {
        batchReview?.reset();
        savedLists.replaceChildren();
        for (const {storage, token, count} of data.check_lists || []) {
          const title = storeName(storage) + ' · ' + uiLabel('personal.selected') + ' ' + count;
          const restore = button(selectionLabel('restore'), () => {
            if (!confirm(title + '\n' + selectionLabel('reset'))) return;
            run(() => post('check-selection', {action:'restore', storage, token}), result => {
              const rows = new Map(data.items.map(row => [row.id, row]));
              if (result.ids.length !== count || result.ids.some((id, i) => {
                const row = rows.get(id);
                return !row || row.storage !== storage || row.revision !== result.expected_accesses[i][1];
              })) {
                status.textContent = uiLabel('resumeOwn.stale');
                return;
              }
              restoreSelection(result.ids);
            });
          });
          const forget = button(selectionLabel('forget'), () => {
            if (!confirm(title + '\n' + selectionLabel('forget') + '?')) return;
            run(() => post('check-selection', {action:'forget', storage, token, confirm:true}), result => {
              data.check_lists = result.check_lists;
              showLists();
            });
          });
          savedLists.append(node('div', 'button-row', node('strong', '', title), restore, forget));
        }
      }
      if (!running) {
        showLists();
        area.append(savedLists);
      }
      if (networks) {
        area.append(hint(uiLabel('personal.subnetHint')));
        if (subnetCap) area.append(hint(uiLabel('personal.subnetShown', {shown:items.length, total:candidates.length})));
        if (candidates.some(item => item.network.shared)) area.append(hint(uiLabel('personal.subnetWarning')));
      }
      if (Array.isArray(data.profiles)) {
        const box = schedules(data, restoreSelection, store => {
          controls.storage.value = store;
          controls.box.open = true;
          target.scrollIntoView({block:'center'});
          target.focus({preventScroll:true});
        });
        area.append(box);
        if (scheduleScope) requestAnimationFrame(() => {
          if (!active() || !area.contains(box)) return;
          box.scrollIntoView({block:'start', inline:'nearest'});
          box.firstElementChild.focus({preventScroll:true});
        });
      }
      if (running) {
        status.textContent = uiLabel('personal.checkingProxies');
        nextProgress(1500);
      }
      if (progress?.total || progress?.skipped || progress?.reference_skipped) {
        area.append(counter(uiLabel('personal.lastCheck'), progress.checked + ' / ' + progress.total));
        if (progress.family_deadline) area.append(hint(uiLabel('family.deadline')));
        if (progress.family_stopped) area.append(hint(uiLabel('family.stopped')));
        if (progress.reference_matched) area.append(counter(uiLabel('personal.referenceMatched'), progress.reference_matched));
        if (progress.reference_changed) area.append(counter(uiLabel('personal.referenceChanged'), progress.reference_changed));
        if (progress.reference_skipped) area.append(counter(uiLabel('personal.referenceSkipped'), progress.reference_skipped));
        if (progress.reference_skipped && progress.error === 'target_unavailable' && !progress.proxy_pause)
          area.append(hint(uiLabel('integrityNow.deferred')));
        if (progress.skipped) area.append(counter(uiLabel('personal.skipCount'), progress.skipped));
        if (progress.gateway_wait_skipped) area.append(counter(uiLabel('personal.skippedQuota'), progress.gateway_wait_skipped));
        if (progress.expired_skipped) area.append(counter(uiLabel('personal.skippedExpiry'), progress.expired_skipped));
        if (progress.proxy_pause && progress.error === 'target_unavailable')
          area.append(hint(uiLabel('resumeOwn.proxyPause', {code:progress.proxy_pause})));
        else if (progress.target_pause && progress.error === 'target_unavailable')
          area.append(hint(progress.repeated_status === progress.target_pause ?
            uiLabel('resumeOwn.repeatedStatus', {code:progress.target_pause}) :
            uiLabel('resumeOwn.targetPause', {code:progress.target_pause})));
        else if (progress.error === 'network_down' && progress.local_resource) {
          const local = {handles:'personal.localHandles', address:'personal.localAddress', memory:'personal.localMemory'};
          area.append(hint(uiLabel(Object.hasOwn(local, progress.local_resource) ?
            local[progress.local_resource] : statuses.network_down)));
        } else if (Object.hasOwn(statuses, progress.error)) area.append(hint(uiLabel(statuses[progress.error])));
        else if (progress.family_run && progress.error === 'local_denied') area.append(hint(uiLabel('trial.denied')));
        else if (progress.family_run && Object.hasOwn(errors, progress.error))
          area.append(hint(uiLabel(errors[progress.error])));
      }
      if (data.listener?.device_revoked) {
        area.append(hint(uiLabel('personal.grantStopped')),
          button(uiLabel('personal.stopPrivateGateway'), () => run(() => post('disconnect', {}), render), 'danger'));
      } else if (data.listener?.udp || (data.listener && /^http:\/\/127\.0\.0\.1:\d{1,5}$/.test(data.listener.url))) {
        const udp = data.listener.udp;
        const url = data.listener.url;
        const queue = data.listener.provider_queue;
        const autoUsage = udp || data.listener.provider_budget || data.listener.blocklist_active ||
          data.listener.asset_cache || data.listener.device_metered;
        if (queue?.limit != null || data.listener.save_traffic || autoUsage) {
          const usage = node('div', 'imp-counters');
          const notice = hint('');
          notice.setAttribute('role', 'status');
          const replayBinding = data.listener.asset_replay?.binding;
          const replay = button(uiLabel('assetCache.replay'), async () => {
            if (!visible() || replay.disabled || !confirm(uiLabel('assetCache.replayConfirm'))) return;
            clearTimeout(usageTimer);
            const id = ++sequence;
            replay.disabled = update.disabled = true;
            try {
              const result = await api('/api/personal/asset-replay',
                {binding:replayBinding, confirm:true}, {timeoutMs:5000});
              if (!visible() || sequence !== id) return;
              if (result.listener?.asset_replay?.binding !== replayBinding) return refresh();
              showUsage(result.listener);
              if (!result.listener.asset_replay.active) notice.textContent = uiLabel('assetCache.notReady');
            } catch {
              if (visible() && id === sequence) {
                notice.textContent = uiLabel('allowance.failed');
                readUsage(true);
              }
            } finally {
              if (visible()) {
                update.disabled = Boolean(running);
                if (id === sequence && !running) usageTimer = setTimeout(() => readUsage(false), 2500);
              }
            }
          });
          const renewal = udp?.binding && data.items.find(row => row.id === activeId);
          let updateRenewal, renewalControls;
          if (renewal) {
            const extra = input('number'), message = hint(''), progress = hint('');
            progress.setAttribute('role', 'status');
            Object.assign(extra, {required:true, min:'1', step:'1', max:String(udp.extra_seconds),
              value:String(Math.min(120, udp.extra_seconds))});
            const caption = node('span'), form = node('div', 'button-row');
            let current = udp, pending = false;
            const extend = button(uiLabel('personalUdp.extend'), async () => {
              if (!visible() || area.inert || pending || extend.disabled || !extra.reportValidity() ||
                  current.expires_at * 1000 <= Date.now()) return;
              const seconds = Number(extra.value), target = current.target;
              if (!confirm(uiLabel('personalUdp.extendConfirm', {proxy:renewal.proxy, url, target, seconds}))) return;
              pending = extend.disabled = true;
              progress.textContent = uiLabel('personalUdp.extending');
              try {
                await post('extend-udp', {ids:[activeId], expected_accesses:[[renewal.storage, renewal.revision]],
                  binding:current.binding, confirm:true, confirm_udp:true, udp_target:target, seconds});
                progress.textContent = '';
              } catch {
                progress.textContent = uiLabel('personalUdp.extendFailed');
              } finally {
                pending = false;
                // Keep Stop available while the probe is in flight. An old reply
                // cannot restore a stopped or replaced listener.
                if (visible() && !area.inert) readUsage(true);
              }
            });
            form.append(node('label', '', caption, extra), extend);
            renewalControls = node('div', '', message, form, progress);
            updateRenewal = measured => {
              current = measured;
              const max = measured?.extra_seconds;
              form.hidden = !max;
              extra.max = String(max || 0);
              caption.textContent = max ? uiLabel('personalUdp.extra', {max}) : '';
              extend.disabled = Boolean(!max || pending || running || measured.renewing || measured.cooldown);
              message.textContent = !measured || pending ? '' : !max ? uiLabel('personalUdp.atLimit') :
                measured.renewing ? uiLabel('personalUdp.extending') :
                measured.cooldown ? uiLabel('personalUdp.cooldown', {seconds:measured.cooldown}) :
                uiLabel('personalUdp.repeat');
            };
          }
          function showUsage(listener) {
            const value = listener.provider_queue, cap = listener.provider_budget;
            usage.replaceChildren();
            if (udp) {
              const measured = listener.udp;
              if (measured.state === 'passed' && measured.source === 'probe' &&
                  measured.expires_at * 1000 > Date.now() && /^socks5:\/\/127\.0\.0\.1:\d{1,5}$/.test(url)) {
                usage.append(hint(uiLabel('personalUdp.passed', {
                  time:new Date(measured.measured_at * 1000).toLocaleString(lang),
                  target:measured.target, end:new Date(measured.expires_at * 1000).toLocaleTimeString(lang)
                })), node('code', '', url), counter(uiLabel('personalUdp.used'), measured.bytes));
                if (measured.limit_at) usage.append(hint(uiLabel('personalUdp.remaining', {
                  seconds:Math.ceil(measured.expires_at - Date.now()/1000),
                  end:new Date(measured.limit_at * 1000).toLocaleTimeString(lang)
                })));
                updateRenewal?.(measured);
                for (const budget of [listener.budget, listener.account_budget]) {
                  if (budget) usage.append(counter(uiLabel('allowance.remaining'), humanBytes(budget.remaining_bytes)));
                }
              } else {
                updateRenewal?.(null);
                usage.append(hint(uiLabel(measured.state === 'checking' ? 'personalUdp.pending' : 'personalUdp.stopped')));
              }
            }
            if (value?.limit != null) {
              usage.append(counter(uiLabel('personal.connectionLimit'), value.limit),
                counter(uiLabel('personal.connectedClients'), value.active),
                counter(uiLabel('personal.sharedChecks'), value.checks),
                counter(uiLabel('personal.waitingClients'), value.queued),
                counter(uiLabel('personal.clientTimeouts'), value.timed_out));
            }
            if (listener.blocklist_active) {
              usage.append(hint(uiLabel('blocklist.active')), counter(uiLabel('blocklist.blocked'), listener.blocklist_blocked));
            }
            if (listener.device_metered) {
              usage.append(hint(uiLabel('personal.grantActive')));
              if (listener.device_budget) usage.append(
                counter(uiLabel('allowance.remaining'), humanBytes(listener.device_budget.remaining_bytes)));
            }
            if (listener.asset_cache) {
              const cache = listener.asset_cache;
              usage.append(counter(uiLabel('assetCache.hits'), cache.hits),
                counter(uiLabel('assetCache.misses'), cache.misses),
                counter(uiLabel('assetCache.files'), cache.entries),
                counter(uiLabel('assetCache.bytes'), humanBytes(cache.bytes)));
              const mode = listener.asset_replay;
              replay.hidden = !mode || mode.active;
              replay.disabled = Boolean(running || !cache.entries || replay.hidden);
              if (mode?.active) usage.append(hint(uiLabel('assetCache.offline')),
                counter(uiLabel('assetCache.offlineMisses'), mode.misses));
            }
            if (listener.save_traffic) {
              usage.append(hint(uiLabel('media.active')), counter(uiLabel('media.hosts'), listener.media_domain_count),
                counter(uiLabel('media.count'), listener.media_blocked));
            }
            if (cap) {
              usage.append(hint(uiLabel('allowance.title')), counter(uiLabel('allowance.remaining'), humanBytes(cap.remaining_bytes)));
            }
            const message = (cap?.exhausted || listener.budget?.exhausted) ? uiLabel('personal.budgetExceeded') : '';
            if (notice.textContent !== message) notice.textContent = message;
          }
          showUsage(data.listener);
          // Read the active listener only. Avoid loading the account list and
          // its history on every tick, and discard replies after a restart.
          const visible = () => panel === area && area.contains(usage);
          let sequence = 0;
          async function readUsage(manual) {
            clearTimeout(usageTimer);
            const id = ++sequence;
            try {
              if (!visible() || (!manual && (document.hidden || area.inert))) return;
              const latest = await api('/api/personal/listener-status', {}, {timeoutMs:5000});
              if (!visible() || sequence !== id || area.inert) return;
              if (latest.listener?.id !== activeId || latest.listener.url !== url ||
                  latest.listener.udp?.state !== udp?.state || latest.listener.asset_replay?.binding !== replayBinding) {
                refresh();
                return;
              }
              if (latest.listener.device_revoked) {
                render({...data, listener:latest.listener});
                return;
              }
              showUsage(latest.listener);
            } catch {
              if (visible() && sequence === id) {
                if (udp) {
                  usage.replaceChildren();
                  updateRenewal?.(null);
                }
                notice.textContent = uiLabel('allowance.failed');
              }
            } finally {
              if (visible() && sequence === id && (!running || udp) && autoUsage)
                usageTimer = setTimeout(() => readUsage(false), 2500);
            }
          }
          const update = button(uiLabel('traffic.refresh'), () => readUsage(true));
          update.disabled = Boolean(running);
          area.append(usage, notice, update);
          if (renewalControls) area.append(renewalControls);
          if (replayBinding) area.append(replay);
          if ((!running || udp) && autoUsage) usageTimer = setTimeout(() => readUsage(false), 2500);
        } else if (data.listener.budget?.exhausted) area.append(hint(uiLabel('personal.budgetExceeded')));
        const copy = (title, text) => button(title, async () => {
          try {
            await navigator.clipboard.writeText(text);
            status.textContent = uiLabel('personal.copied');
          } catch { status.textContent = text; }
        });
        const stopGateway = button(uiLabel('personal.stopPrivateGateway'),
          () => run(() => post('disconnect', {}), render), 'danger');
        if (data.listener.password_required) {
          area.append(hint(uiLabel('privatePort.started')), node('code', '', url),
            hint(uiLabel('privatePort.forgotten')), stopGateway);
        } else if (udp) area.append(hint(uiLabel('personalUdp.client')), stopGateway);
        else area.append(hint(uiLabel('personal.privateGatewayRunningUntilStoppedOr')),
          node('div', 'button-row', node('code', '', url),
            copy('Chrome', '--proxy-server=' + url),
            copy('Playwright', 'proxy={"server": "' + url + '"}'),
            copy('PAC', 'function FindProxyForURL(url, host) { return "PROXY ' + url.slice(7) + '"; }'),
            stopGateway));
      }
      const savedQueues = node('div');
      function matchedProfiles(listing, plan) {
        return (plan?.matching_profiles || []).map(index => listing.profiles[index]);
      }
      function restoreProfile(plan, entry) {
        // Positions belong to a single listing. Recheck the plan and the
        // visible profile before touching the form, even after a vault lock.
        run(() => post(networks ? 'network-inventory' : 'list', {}), latest => {
          const current = latest.saved_checks.find(p => p.token === plan.token);
          const match = matchedProfiles(latest, current).find(p =>
            p.storage === entry.storage && p.id === entry.id && p.name === entry.name);
          if (!match || latest.running) {
            render(latest);
            status.textContent = uiLabel('resumeOwn.stale');
            return;
          }
          controls.box.open = true;
          controls.load(match);
          requestAnimationFrame(() => {
            if (active() && area.contains(target)) target.focus();
          });
        });
      }
      function savedControls(onContinue) {
        if (running) return;
        for (const plan of data.saved_checks || []) {
          const storage = plan.storage === 'file' ? fileTitle() : systemTitle();
          const summary = uiLabel('keepCheck.pending', {...plan, storage});
          const actions = node('div', 'button-row');
          const box = node('div', 'maint-block', node('strong', '', summary),
            hint(uiLabel('keepCheck.match')));
          if (plan.retry_at) {
            const time = new Date(plan.retry_at * 1000).toLocaleString(lang);
            box.append(hint(uiLabel('keepCheck.wait', {time})));
          }
          if (onContinue) for (const entry of matchedProfiles(data, plan)) {
            box.append(profileRow(entry, () => restoreProfile(plan, entry)));
          }
          if (onContinue) actions.append(button(uiLabel('keepCheck.resume'), () => {
            if (plan.retry_at && Date.now() < plan.retry_at * 1000) {
              status.textContent = uiLabel('keepCheck.wait', {
                time:new Date(plan.retry_at * 1000).toLocaleString(lang)});
              return;
            }
            if (window.confirm(summary + '\n' + uiLabel('keepCheck.confirmResume'))) onContinue(plan);
          }, 'primary'));
          actions.append(button(uiLabel('keepCheck.forget'), () => {
            if (!window.confirm(summary + '\n' + uiLabel('keepCheck.confirmForget'))) return;
            run(() => post('check-forget', {token:plan.token, confirm:true}), () => {
              data.saved_checks = data.saved_checks.filter(entry => entry.token !== plan.token);
              box.remove();
              status.textContent = uiLabel('keepCheck.forgotten');
            });
          }));
          box.append(actions);
          savedQueues.append(box);
        }
        if (savedQueues.childElementCount) area.append(savedQueues);
      }
      if (!items.length) {
        savedControls(null);
        if (!subnetCap || !candidates.length)
          area.append(hint(uiLabel(data.items.length ? 'personal.freshOnly' : 'personal.yourListIsEmpty')));
        return;
      }
      const udpHistory = [];
      const all = input('checkbox'), rows = node('tbody'), boxes = [];
      const head = node('tr', '', node('th', '', label(uiLabel('personal.all'), all)));
      for (const title of [uiLabel('personal.address'), providerTitle(), uiLabel('personal.latestExit'), uiLabel('personal.status'),
        uiLabel('personal.stability'), uiLabel('personal.latency'), uiLabel('personal.checked'), expiryTitle(),
        uiLabel('personal.gatewayUsageLimitMb'), noteTitle()]) {
        head.append(node('th', '', title));
      }
      if (networks) {
        head.append(node('th', '', uiLabel('live.cidr')), node('th', '', 'ASN'),
          node('th', '', uiLabel('personal.subnetRate')));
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
        if (item.managed) address.append(node('div', 'hint', item.managed_by ? item.managed_by + ' · ' : '', uiLabel('personal.endpoint'), ' ', item.provider_country || '—'));
        if (item.id === activeId) address.append(data.listener.device_revoked
          ? node('span', 'badge warn', uiLabel('vpn.grant_revoked'))
          : node('span', 'badge pass', uiLabel('personal.gateway')));
        const site = profile ? siteFor(item) : null;
        const result = site || item;
        const current = item.status === 'expired' || item.status === 'delete_pending' ? item.status : result.status;
        const state = Object.hasOwn(statuses, current) ? current : 'unavailable';
        const badge = state === 'passed' ? 'pass' : state === 'unchecked' ? 'subtle' : 'fail';
        const date = result.checked_at ? new Date(result.checked_at * 1000).toLocaleString(lang) : '—';
        const delay = result.checked_at === item.checked_at && Number.isFinite(item.latency_ms)
          ? Math.round(item.latency_ms) + (' ' + uiLabel('personal.ms')) : '—';
        const verdict = node('td', '', node('span', 'badge ' + badge, uiLabel(statuses[state])));
        // The live panel tracks renewals. Historical dates never enable controls.
        if (item.udp_history_until * 1000 > Date.now() && !(item.id === activeId && data.listener?.udp)) {
          const notes = node('div', 'hint');
          for (const [stamp, key] of [[item.udp_refused_at, 'personalUdp.refused'],
                                     [item.udp_echo_at, 'personalUdp.lastEcho']]) {
            if (!Number.isFinite(stamp)) continue;
            const date = new Date(stamp * 1000);
            const time = node('time', '', date.toLocaleString(lang));
            time.dateTime = date.toISOString();
            notes.append(node('div', '', uiLabel(key), ' · ', time));
          }
          if (notes.childElementCount) {
            notes.append(uiLabel('personalUdp.scope'));
            verdict.append(notes);
            udpHistory.push({notes, until:item.udp_history_until * 1000});
          }
        }
        const observed = site || latestObservation(item);
        window.pwbPrivateAttempt?.(verdict, item, observed);
        if (observed?.reference_status === 'changed') {
          verdict.append(node('span', 'badge warn', uiLabel('integrityNow.changed')));
        }
        const certWarning = observed?.cert_warning || (!site && item.history?.cert_warning);
        if (certWarning === 'TLS_CERT_FORGED') {
          verdict.append(node('span', 'badge warn', uiLabel('failure.TLS_CERT_FORGED.title')));
        }
        const facts = observed && evidence(observed);
        if (facts) verdict.append(hint(observed.profile_id.slice(0,8) + ' · ' + facts));
        const expiry = node('td', '', item.expires || '—');
        if (item.expiring) expiry.append(node('span', 'badge warn', item.days_left === 0 ?
          uiLabel('renewDesk.today') : Number.isInteger(item.days_left) ?
            uiLabel('renewDesk.left', {days:item.days_left}) : uiLabel('personal.dueSoon')));
        const usage = node('td', '', ((item.traffic_bytes || 0) / 1000000).toLocaleString(lang,
          {maximumFractionDigits:3}) + ' / ' + String(item.limit_mb || '—'));
        if (item.reserved_bytes) usage.append(node('span', 'badge warn', uiLabel('personal.balanceHeld')));
        else if (item.over_limit) usage.append(node('span', 'badge warn', uiLabel('personal.limitReached')));
        if (item.history?.quarantined) address.append(node('div', 'badge warn', uiLabel('personal.quarantined')));
        const exit = [item.country, item.history?.exit_family && ('IPv' + item.history.exit_family)].filter(Boolean);
        const countryCell = node('td', '', exit.join(' · ') || '—');
        const geo = item.history?.country_evidence;
        if (geo && geo.status !== 'single') {
          const label = geo.status === 'confirmed' ? 'agreed' : geo.status === 'conflict' ? 'disputed' :
            geo.status === 'error' ? 'crosscheckUnavailable' : 'noConsensus';
          const code = value => typeof value === 'string' && /^[A-Z]{2}$/.test(value) ? value : '—';
          const pair = geo.status === 'confirmed' ? '' : ' · ' + code(geo.primary) + ' / ' + code(geo.secondary);
          countryCell.append(node('div', geo.status === 'confirmed' ? 'badge pass' : 'badge warn',
            uiLabel('purchase.' + label) + pair));
        }
        const quality = item.history?.exit_quality;
        if (quality && (!site || site.checked_at === item.checked_at)) {
          const type = ['mobile', 'hosting', 'residential', 'isp'].includes(quality.network)
            ? quality.network : 'unspecified';
          countryCell.append(node('div', 'hint', uiLabel('comparison.networkType') + ' · ' + uiLabel('comparison.' + type)));
          const listed = quality.denylist === 'listed';
          const verdict = listed ? 'trial.exitListed' : quality.denylist === 'not_listed'
            ? 'purchase.notListed' : 'comparison.unspecified';
          const badge = node('div', listed ? 'badge warn' : 'hint',
            (quality.denylist === 'unknown' ? uiLabel('purchase.denyTitle') + ' · ' : '') + uiLabel(verdict));
          badge.title = uiLabel('trial.exitScope');
          countryCell.append(badge);
        }
        row.append(address, node('td', '', item.provider || '—'), countryCell,
          verdict, node('td', '', scoreCell(item.history, profile)), node('td', '', delay),
          node('td', '', date), expiry, usage, node('td', '', item.note || '—'));
        if (networks) {
          const net = item.network;
          const prefix = node('td', 'mono', net.prefix || '—');
          if (net.shared) prefix.append(node('div', 'badge warn', uiLabel('comparison.shared')));
          const rate = net.checks > 0
            ? (net.passed / net.checks).toLocaleString(lang, {style:'percent', maximumFractionDigits:1}) +
              ' (' + net.passed + '/' + net.checks + ')' : '—';
          row.append(prefix, node('td', '', net.asn ? 'AS' + net.asn : '—'), node('td', '', rate));
        }
        rows.append(row);
      });
      // Drop expired dates without rebuilding the form or triggering a check.
      function expireUdpHistory() {
        const now = Date.now();
        while (udpHistory.length && udpHistory.at(-1).until <= now) udpHistory.pop().notes.remove();
        if (udpHistory.length) udpHistoryTimer = setTimeout(expireUdpHistory, udpHistory.at(-1).until - now);
      }
      udpHistory.sort((a, b) => b.until - a.until);
      expireUdpHistory();
      all.addEventListener('change', () => {
        selected.clear();
        if (all.checked) for (const id of ids) selected.add(id);
        for (const box of boxes) box.checked = all.checked;
        sync();
      });
      if (profile && !running && items.some(item => siteFor(item)?.exit_history)) {
        const series = node('details'), period = node('select');
        period.append(new Option(uiLabel('personal.weekScore'), '7d'),
          new Option(uiLabel('personal.dayScore'), '24h'));
        const mixed = button('', () => pick('mixed')), only = button('', () => pick('only'));
        const eligible = new Set(checkable);
        let shown;
        function choices() {
          const now = Date.now() / 1000;
          const since = now - (period.value === '24h' ? 1 : 7) * 86400;
          const groups = {mixed:[], only:[]};
          for (const item of items) {
            if (!eligible.has(item.id) || !matches(item)) continue;
            const kind = exitSeries(item, siteFor(item), since, now);
            if (kind) groups[kind].push(item.id);
          }
          mixed.textContent = uiLabel('personal.selectMixed', {count:groups.mixed.length});
          only.textContent = uiLabel('personal.selectV6Only', {count:groups.only.length});
          mixed.disabled = !groups.mixed.length;
          only.disabled = !groups.only.length;
          shown = groups;
        }
        function pick(kind) {
          const expected = shown[kind];
          choices();
          selected.clear();
          if (expected.length !== shown[kind].length || expected.some((id, i) => shown[kind][i] !== id)) {
            status.textContent = uiLabel('batchDesk.changed');
          } else {
            for (const id of expected) selected.add(id);
            status.textContent = '';
          }
          boxes.forEach((box, index) => { box.checked = selected.has(ids[index]); });
          sync();
        }
        period.addEventListener('change', choices);
        series.addEventListener('toggle', choices);
        choices();
        series.append(node('summary', '', uiLabel('personal.exitSeries')),
          hint(uiLabel('personal.exitSeriesHelp')), node('div', 'button-row',
            label(uiLabel('personal.checked'), period), mixed, only));
        filters.append(series);
      }
      const edit = node('div'), count = node('p', 'hint');
      const keep = input('checkbox');
      keep.id = 'personal-keep-check';
      keep.autocomplete = 'off';
      function started(result) {
        if (!result.started) throw new Error();
        observedRunning = true;
        status.textContent = uiLabel('personal.checkingProxies');
        nextProgress(500);
        if (resumeBox) resumeBox.remove();
        renderBusy();
      }
      const check = (chosen, manual = false, remaining = null) => {
        const fields = checkSpec();
        if (!fields) return;
        const url = new URL(target.value);
        if (!['http:', 'https:'].includes(url.protocol) || url.username || url.password || url.hash) {
          status.textContent = uiLabel(errors.invalid_target);
          target.value = '';
          syncChecks();
          return;
        }
        if (echo.checked && url.protocol !== 'https:') {
          status.textContent = uiLabel('personal.exitLookupRequiresAnHttpsEcho');
          return;
        }
        const request = remaining ? {...fields, token:remaining.token, confirm:true} : {ids:chosen, ...fields};
        if (!remaining && fromSubscription) {
          request.expected_accesses = chosen.map(id => [byId.get(id).storage, byId.get(id).revision]);
        }
        if (!remaining && keep.checked) {
          const batch = new Set(chosen);
          const stores = new Set(items.filter(item => batch.has(item.id)).map(item => item.storage));
          if (stores.size !== 1 || !(stores.has('file') || stores.has('system'))) {
            status.textContent = uiLabel('keepCheck.storage');
            return;
          }
          if (!window.confirm(uiLabel('keepCheck.confirmSave', {count:chosen.length}))) return;
          request.keep_remaining = true;
        }
        if (remaining?.retry) {
          if (!window.confirm(uiLabel('resumeOwn.quarantine'))) return;
          request.retry_quarantined = true;
        }
        if (manual && items.some(item => selected.has(item.id) && item.history?.quarantined)) {
          request.retry_quarantined = true;
        }
        run(() => post(remaining ? 'check-resume' : 'check', request), started);
      };
      let resumeBox;
      savedControls(plan => check(null, false, plan));
      if (!running && data.remaining?.pending > 0) {
        const remaining = data.remaining;
        const resume = button(uiLabel('resumeOwn.resume'), () => check(null, false, remaining), 'primary');
        const forget = button(uiLabel('resumeOwn.clear'), () =>
          run(() => post('check-forget', {token:remaining.token}), () => {
            data.remaining = null;
            resumeBox.remove();
          }));
        resumeBox = node('div', 'maint-block', node('strong', '', uiLabel('resumeOwn.pending', remaining)),
          hint(uiLabel('resumeOwn.help')));
        if (remaining.retry_at) {
          const time = new Date(remaining.retry_at * 1000).toLocaleString(lang);
          resumeBox.append(hint(uiLabel('resumeOwn.wait', {time})));
        }
        const actions = node('div', 'button-row', resume);
        if (remaining.save_storage) {
          const storage = remaining.save_storage === 'file' ? fileTitle() : systemTitle();
          actions.append(button(uiLabel('keepCheck.saveNow'), () => {
            if (!window.confirm(uiLabel('keepCheck.confirmNow', {storage, pending:remaining.pending}))) return;
            run(async () => {
              const plan = await post('check-save', {token:remaining.token, confirm:true});
              if (data.profiles?.length) return post(networks ? 'network-inventory' : 'list', {});
              return {...data, remaining:null, saved_checks:[...(data.saved_checks || []), plan]};
            }, latest => {
              render(latest);
              status.textContent = uiLabel('keepCheck.savedNow');
            });
          }));
        }
        actions.append(forget);
        resumeBox.append(actions);
        area.append(resumeBox);
      }
      const checkAll = button(uiLabel('personal.checkAllNow'), () => check(checkable));
      const checkChosen = button(uiLabel('personal.checkSelected'),
        () => check(checkable.filter(id => selected.has(id)), true), 'primary');
      const byId = new Map(items.map(item => [item.id, item]));
      batchReview = selectionReview();
      function selectionReview() {
        const text = selectionLabel;
        const mode = node('select'), age = input('number'), report = node('div');
        mode.add(new Option(text('due'), 'due'));
        mode.add(new Option(text('new'), 'new'));
        Object.assign(age, {min:'15', max:'10080', step:'1', value:'1440', required:true});
        const ageBox = label(text('age'), age);
        const feedback = hint('');
        feedback.setAttribute('role', 'status');
        const scope = () => {
          const ids = [...selected];
          const expected_accesses = ids.map(id => [byId.get(id).storage, byId.get(id).revision]);
          return {ids, storage:expected_accesses[0][0], expected_accesses};
        };
        const saveList = button(text('save'), () => {
          if (saveList.disabled) return;
          const chosen = scope();
          const previous = data.check_lists?.find(row => row.storage === chosen.storage);
          const title = storeName(chosen.storage) + ' · ' + uiLabel('personal.selected') + ' ' + selected.size;
          if (!confirm(title + '\n' + (previous ? text('replace') : text('save') + '?'))) return;
          run(() => post('check-selection', {...chosen, action:'save', token:previous?.token || '', confirm:true}),
            result => {
              data.check_lists = result.check_lists;
              showLists();
              feedback.textContent = title + ' ✓';
            }, feedback);
        });
        const preview = button(text('preview'), () => {
          report.replaceChildren();
          if (preview.disabled || (mode.value === 'due' && !age.reportValidity())) return;
          const spec = checkSpec();
          if (!spec) return;
          const chosen = scope();
          if (keep.checked && chosen.storage === 'session') {
            feedback.textContent = uiLabel('keepCheck.storage');
            return;
          }
          const body = {...chosen, spec, age_min:mode.value === 'due' ? Number(age.value) : null,
            keep_remaining:keep.checked};
          run(() => post('check-selection', {...body, action:'preview'}), result => {
            const reasons = {active:'personal.stopThePrivateGatewayFirst', limit:'personal.budgetExceeded',
              blocked:'trial.denied', quarantine:'personal.quarantined', future:'selectOwn.future',
              checked:'selectOwn.checked', recent:'selectOwn.recent', interval:'personal.waitForCheck',
              incomplete:'family.truncated'};
            const lines = node('ul');
            const positions = new Map(ids.map((id, index) => [id, index + 1]));
            for (const [i, row] of result.rows.entries()) {
              const id = body.ids[i];
              const reason = row.skipped ? uiLabel(reasons[row.skipped] || statuses[row.skipped]) : text('ready');
              const when = row.checked_at === null ? '' : ' · ' + new Date(row.checked_at * 1000).toLocaleString(lang);
              lines.append(node('li', '', uiLabel('family.rows') + ' ' + positions.get(id) + ' · ',
                node('code', '', byId.get(id).proxy), ' · ' + reason + when));
            }
            const summary = text('counts', {count:result.count, skipped:result.rows.length - result.count});
            const start = button(text('start'), () => {
              if (!result.token || !report.contains(start)) return;
              const current = checkSpec();
              if (!current || JSON.stringify(current) !== JSON.stringify(spec) ||
                  keep.checked !== body.keep_remaining || (mode.value === 'due' ? Number(age.value) : null) !== body.age_min ||
                  JSON.stringify([...selected]) !== JSON.stringify(body.ids)) {
                report.replaceChildren();
                feedback.textContent = uiLabel('resumeOwn.profile');
                return;
              }
              const prompt = [spec.target, summary, storeName(body.storage), warning()];
              if (body.keep_remaining) prompt.push(uiLabel('keepCheck.confirmSave', {count:result.count}));
              if (!confirm(prompt.join('\n'))) return;
              start.disabled = true;
              run(() => post('check-selection', {...body, action:'start', token:result.token, confirm:true}),
                started, feedback);
            }, 'primary');
            start.disabled = !result.token || !result.count;
            report.replaceChildren(node('div', 'button-row', node('strong', '', summary), start),
              node('div', 'table-wrap', lines));
          }, feedback);
        });
        const box = node('details', 'advanced-accordion', node('summary', '', text('title')),
          hint(text('help')), node('div', 'button-row', saveList, label(text('filter'), mode), ageBox, preview),
          feedback, report);
        box.id = 'personal-check-selection';
        function reset() {
          report.replaceChildren();
          feedback.textContent = '';
          ageBox.hidden = mode.value === 'new';
          const stores = new Set([...selected].map(id => byId.get(id).storage));
          saveList.disabled = stores.size !== 1 || selected.size > 1000;
          preview.disabled = saveList.disabled || !!referenceIssue();
          box.inert = !!running;
        }
        mode.onchange = keep.onchange = age.oninput = reset;
        // These fields are reused by the next render. Replace handlers instead
        // of retaining previous selections or reports in event closures.
        interval.oninput = pinAddress.oninput = textURL.oninput = jsURL.oninput = owner.oninput = reset;
        return {box, reset};
      }
      const controls = profileControls(data);
      // These controls survive a polling refresh. Release them when the worker finishes.
      for (const control of [target, echo, expected, contains, interval, hardLimit]) control.disabled = !!running;
      referenceRow.inert = !!running;
      syncChecks = () => {
        syncSaved();
        batchReview.reset();
        const issue = referenceIssue();
        file.disabled = running || !target.value || paired.checked;
        referenceRow.hidden = fileNotice.hidden = !reference;
        notice.textContent = fileNotice.textContent = !reference ? '' : issue ? uiLabel(issue) :
          uiLabel('personal.referenceReady') + ' · SHA-256 ' + reference.data.sha256.slice(0,16) + '…';
        controls.save.disabled = running || !!issue;
        checkAll.disabled = running || !!issue || !checkable.length;
        checkChosen.disabled = running || !!issue || !checkable.some(id => selected.has(id));
      };
      const save = (action, fields) => run(() => {
        const ids = [...selected];
        const body = {ids, ...fields};
        if (['rotate','delete','update'].includes(action)) {
          body.expected_accesses = ids.map(id => [byId.get(id).storage, byId.get(id).revision]);
        }
        return post(action, body);
      }, result => {
        render(result);
        if (['rotate','delete','update'].includes(action)) document.dispatchEvent(new Event('pwb:personal-change'));
      });
      const saver = input('checkbox'), domains = node('textarea');
      domains.rows = 3;
      domains.autocomplete = 'off';
      domains.spellcheck = false;
      domains.maxLength = 25600;
      const media = node('div', '', hint(uiLabel('media.explain')), label(uiLabel('media.domains'), domains),
        hint(uiLabel('media.format')));
      media.hidden = true;
      saver.onchange = () => {
        media.hidden = !saver.checked;
        if (!saver.checked) domains.value = '';
      };
      const useCache = input('checkbox'), origins = node('textarea');
      origins.rows = 2;
      origins.maxLength = 2200;
      origins.spellcheck = false;
      origins.autocomplete = 'off';
      const cacheOptions = node('div', '', label(uiLabel('assetCache.origins'), origins),
        hint(uiLabel('assetCache.format')), hint(uiLabel('assetCache.note')));
      cacheOptions.hidden = true;
      useCache.onchange = () => {
        cacheOptions.hidden = !useCache.checked;
        if (!useCache.checked) origins.value = '';
      };
      const listInfo = node('div'), applyList = input('checkbox');
      let reviewed = '';
      const review = button(uiLabel('blocklist.review'), () => {
        // Keep the user's choice if a review fails. A new snapshot is
        // confirmed explicitly with its fingerprint at connection time.
        reviewed = '';
        listInfo.replaceChildren();
        if (applyList.checked) listInfo.append(label(uiLabel('blocklist.use'), applyList));
        run(() => post('blocklist-review', {}), data => {
          if (data?.state !== 'ready' || !/^[a-f0-9]{64}$/.test(data.digest) ||
              !Number.isSafeInteger(data.blocked) || data.blocked < 0 ||
              !Number.isSafeInteger(data.exceptions) || data.exceptions < 0) {
            status.textContent = uiLabel(data?.state === 'disabled' ? 'blocklist.disabled' : 'blocklist.failed');
            return;
          }
          reviewed = data.digest;
          listInfo.replaceChildren(node('div', 'imp-counters', counter(uiLabel('blocklist.rules'), data.blocked),
            counter(uiLabel('blocklist.exceptions'), data.exceptions)),
            node('code', '', 'SHA-256 · ' + reviewed.slice(0, 16)), hint(uiLabel('blocklist.scope')),
            label(uiLabel('blocklist.use'), applyList));
        });
      });
      const metered = input('checkbox'), grant = node('select');
      grant.setAttribute('aria-label', uiLabel('personal.grantSelect'));
      const grantBox = node('div', 'button-row', label(uiLabel('personal.grantSelect'), grant),
        hint(uiLabel('personal.grantScope')));
      grantBox.hidden = true;
      const udpPanel = node('details', 'advanced-accordion', node('summary', '', uiLabel('personalUdp.title')));
      udpPanel.id = 'personal-udp';
      const destination = input('text'), seconds = input('number'), udpOwner = input('checkbox');
      destination.required = seconds.required = true;
      destination.maxLength = 21;
      destination.pattern = '(?:[0-9]{1,3}\\.){3}[0-9]{1,3}:[1-9][0-9]{3,4}';
      Object.assign(seconds, {min:'1', max:'900', step:'1', value:'120'});
      const startUdp = button(uiLabel('personalUdp.start'), () => {
        const item = byId.get(eligibleId);
        if (!item || startUdp.disabled || !udpOwner.checked ||
            !destination.reportValidity() || !seconds.reportValidity()) return;
        const target = destination.value;
        if (!confirm(uiLabel('personalUdp.confirm', {proxy:item.proxy, target, seconds:seconds.value}))) return;
        udpOwner.checked = false;
        updateMeter();
        run(async () => {
          status.textContent = uiLabel('personalUdp.pending');
          try {
            return await post('connect-udp', {ids:[item.id], expected_accesses:[[item.storage, item.revision]],
              confirm:true, confirm_udp:true, udp_target:target, seconds:Number(seconds.value)});
          } catch (error) {
            if (error?.code === 'udp_unavailable' && active()) {
              const latest = await post(networks ? 'network-inventory' : 'list', {});
              if (active()) render(latest);
            }
            throw error;
          }
        }, render);
      });
      if (data.udp_probe_ready) {
        udpPanel.append(hint(uiLabel('personalUdp.help')), node('code', '', 'python -m proxy_workbench.vpn_udp --serve-once'),
          node('div', 'field-grid two', label(uiLabel('personalUdp.target'), destination),
            label(uiLabel('personalUdp.seconds'), seconds)), label(uiLabel('personalUdp.owner'), udpOwner), startUdp);
      } else udpPanel.append(hint(uiLabel('personalUdp.setup')));
      for (const control of [udpOwner, saver, applyList, useCache]) control.addEventListener('change', updateMeter);
      let eligibleId = '';
      function updateMeter() {
        const one = selected.size === 1 ? items.find(row => selected.has(row.id)) : null;
        const id = one?.status === 'passed' && one.auth && !one.history?.quarantined ? one.id : '';
        if (id !== eligibleId) {
          eligibleId = id;
          udpOwner.checked = false;
          metered.checked = false;
          grant.replaceChildren();
          grantBox.hidden = true;
        }
        const usable = data.udp_probe_ready && !activeId && !running && id && one.storage === 'file' &&
          /^socks5h?:\/\//.test(one.proxy) && !one.over_limit && one.checked_at * 1000 > Date.now() - 900000 &&
          !saver.checked && !applyList.checked &&
          !useCache.checked && !metered.checked;
        udpOwner.disabled = !usable;
        startUdp.disabled = !usable || !udpOwner.checked;
        metered.disabled = running || !id;
        grantBox.hidden = !metered.checked;
        if (metered.checked) hardLimit.checked = true;
        hardLimit.disabled = running || metered.checked;
        connect.disabled = !!activeId || metered.disabled || (metered.checked && !grant.value);
      }
      grant.onchange = updateMeter;
      metered.onchange = () => {
        grant.replaceChildren();
        updateMeter();
        if (!metered.checked) return;
        const selectedRow = items.find(row => row.id === eligibleId);
        if (!selectedRow) return;
        const {id, storage, revision} = selectedRow;
        run(() => post('device-options', {id, storage, revision}), data => {
          if (eligibleId !== id || !metered.checked) return;
          grant.append(new Option(uiLabel('personal.grantSelect'), ''));
          for (const entry of data.grants) {
            if (/^grt_[a-f0-9]{24}$/.test(entry.id) && Number.isFinite(entry.expires_at)) {
              grant.append(new Option(entry.id.slice(-8) + ' · ' +
                new Date(entry.expires_at * 1000).toLocaleString(lang), entry.id));
            }
          }
          if (grant.options.length === 1) status.textContent = uiLabel('personal.grantUnavailable');
          updateMeter();
        });
      };
      const connect = button(uiLabel('personal.startPrivateGateway'), () => {
        const item = items.find(row => selected.has(row.id));
        const options = {confirm:true, ...(item?.limit_mb ? {hard_limit:hardLimit.checked} : {})};
        if (saver.checked) {
          const names = domains.value.split(/\r?\n/).map(line => line.trim()).filter(Boolean);
          const normalized = names.map(name => name.toLowerCase().replace(/\.$/, ''));
          if (names.length > 100 || new Set(normalized).size !== names.length ||
              names.some(name => /[^a-zA-Z0-9.-]/.test(name)) ||
              normalized.some(host => host.length > 253 || !host.includes('.') || /^[0-9.]+$/.test(host) ||
                host.split('.').some(part => !/^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$/.test(part)))) {
            status.textContent = uiLabel('media.format');
            domains.focus();
            return;
          }
          options.save_traffic = true;
          options.media_domains = normalized;
        }
        let confirmation = uiLabel('personal.allowEveryAppOnThisComputer');
        if (metered.checked) {
          if (!eligibleId || item?.id !== eligibleId || !/^grt_[a-f0-9]{24}$/.test(grant.value)) return;
          options.device_id = grant.value;
          options.hard_limit = true;
          confirmation += '\n' + uiLabel('personal.grantScope') + '\n' + grant.selectedOptions[0].textContent;
        }
        if (applyList.checked) {
          if (!reviewed) {
            status.textContent = uiLabel('blocklist.failed');
            review.focus();
            return;
          }
          options.blocklist_digest = reviewed;
          confirmation += '\n' + uiLabel('blocklist.use') + ' · SHA-256 ' + reviewed.slice(0, 16);
        }
        if (useCache.checked) {
          const sites = origins.value.split(/\r?\n/).map(line => line.trim()).filter(Boolean);
          const normalized = new Set();
          try {
            if (!sites.length || sites.length > 8) throw new Error();
            for (const site of sites) {
              if (!/^http:\/\/[!-~]+$/i.test(site) || /[\/?#@*\\%]/.test(site.slice(7))) throw new Error();
              const parsed = new URL(site);
              if (!parsed.hostname || parsed.port === '0' || site.endsWith(':')) throw new Error();
              normalized.add(parsed.origin);
            }
            if (normalized.size !== sites.length) throw new Error();
          } catch {
            status.textContent = uiLabel('assetCache.format');
            origins.focus();
            return;
          }
          options.asset_cache_origins = [...normalized];
          confirmation += '\n' + uiLabel('assetCache.confirm') + '\n' + options.asset_cache_origins.join('\n');
        }
        if (confirm(confirmation)) save('connect', options);
      });
      function editDetails() {
        const details = metadata(selected.size === 1 ? items.find(row => selected.has(row.id)) : {});
        edit.replaceChildren(details.fields, button(uiLabel('personal.saveChanges'), () => {
          const fields = details.values();
          if (!fields || (selected.size > 1 && !confirm(uiLabel('personal.replaceAllFourFieldsForEvery')))) return;
          save('update', fields);
        }, 'primary'));
        return details.expires;
      }
      const change = button(uiLabel('personal.editDetails'), editDetails);
      const rotate = button(uiLabel('personal.changePassword'), () => {
        const password = input('password');
        password.required = true;
        edit.replaceChildren(label(uiLabel('personal.newPasswordForSelectedProxies'), password),
          button(uiLabel('personal.savePassword'), () => {
            if (!password.reportValidity()) return;
            if (selected.size > 1 && !confirm(uiLabel('ownDesk.confirmRotate', {count:selected.size}))) {
              password.value = '';
              return;
            }
            const value = password.value;
            password.value = '';
            save('rotate', {password:value});
          }, 'primary'));
        password.focus();
      });
      const remove = button(uiLabel('personal.delete'), () => {
        if (confirm(selected.size > 1 ? uiLabel('ownDesk.confirmDelete', {count:selected.size}) :
            uiLabel('personal.deleteSelectedProxiesAndTheirStored'))) {
          save('delete', {});
        }
      }, 'danger');
      function familyExport(output, report, selection, picker, byPosition) {
        const panel = node('div');
        output.append(panel);
        const choices = report.rows.map(row => {
          const box = input('checkbox');
          box.setAttribute('aria-label', uiLabel('family.exportRow', {row:row.list_row}));
          byPosition.get(row.position).cells[0].prepend(box);
          return {box, row, item:byId.get(selection.ids[row.position - 1])};
        });
        function filter() {
          const require = {exit_ipv6:'exit', target_ipv6:'site', both_ipv6:'both',
            two_exit_ipv6:'two_exit', two_target_ipv6:'two_site', two_both_ipv6:'two_both',
            two_dual:'two_dual'}[picker.value];
          const eligible = [];
          for (const choice of choices) {
            const {box, row} = choice;
            box.checked = false;
            box.hidden = !require || !row.export_tokens?.[require];
            if (!box.hidden) eligible.push(choice);
          }
          if (!require) {
            panel.replaceChildren(...(report.site_echo ? [hint(uiLabel('family.exportHelp'))] : []));
            return;
          }
          const all = input('checkbox'), count = hint('');
          count.setAttribute('role', 'status');
          const download = button(uiLabel(report.site_echo ? 'family.exportDownload' : 'family.dualDownload'), () => {
            const chosen = eligible.filter(c => c.box.checked);
            if (!chosen.length) return;
            const credentials = chosen.some(c => c.item.auth);
            if (credentials && !confirm([uiLabel('family.site_' + picker.value),
                uiLabel('family.rows') + ' · ' + chosen.map(c => c.row.list_row).join(', '),
                uiLabel('personal.anyoneWithThisFileCanRead'), uiLabel('personal.downloadAnyway')].join('\n'))) return;
            const body = {...selection, run:report.run, require, confirm_credentials:credentials,
              select:chosen.map(c => c.row.export_tokens[require])};
            run(() => post('family-export', body), result => {
              saveText(result.content, result.filename);
              status.textContent = uiLabel('family.exportDone', {count:chosen.length});
            });
          }, 'primary');
          function update() {
            const n = eligible.filter(c => c.box.checked).length;
            all.checked = n > 0 && n === eligible.length;
            all.indeterminate = n > 0 && !all.checked;
            all.disabled = !eligible.length;
            download.disabled = !n;
            count.textContent = uiLabel('family.exportCount', {count:n, total:eligible.length});
          }
          all.onchange = () => {
            for (const {box} of eligible) box.checked = all.checked;
            update();
          };
          for (const {box} of eligible) box.onchange = update;
          panel.replaceChildren(node('div', 'button-row', label(uiLabel('family.exportAll'), all), count, download));
          const matches = picker.value.startsWith('two_')
            ? report.repeated_positions[picker.value.slice(4)] : report.matching_positions[picker.value];
          if (eligible.length < matches.length)
            panel.append(hint(uiLabel('family.exportBlocked')));
          update();
        }
        picker.addEventListener('change', filter);
        filter();
      }
      function missingSummary(plan) {
        const positions = familyPositions(plan.selection);
        return plan.missing.map(({position, side}) =>
          uiLabel('family.rows') + ' ' + positions[position - 1] + ' · ' +
          uiLabel(side === 'echo' ? 'family.siteEcho' : 'family.siteTarget')).join(' / ');
      }
      function resumeFamily(plan, report) {
        if (JSON.stringify(plan.selection) !== JSON.stringify(familySelection())) {
          status.textContent = uiLabel('family.stale');
          return;
        }
        familyForm(true, {run:plan.run, resume:plan.token, missing:plan.missing, summary:missingSummary(plan),
          values:report?.values, previous:report?.rows.map(row => [row.echo.checked_at, row.ipv6.checked_at])});
      }
      function familyRecheck(output, report, selection, picker, byPosition) {
        const plan = data.family_pending?.find(p => p.run === report.run &&
          JSON.stringify(p.selection) === JSON.stringify(selection));
        if (plan) {
          output.append(hint(missingSummary(plan)), button(uiLabel('family.resumeReview', {count:plan.missing.length}),
            () => resumeFamily(plan, report), 'primary'));
        }
        const choices = [];
        for (const row of report.rows) {
          for (const [side, offer] of Object.entries(row.recheck || {})) {
            const cell = byPosition.get(row.position).cells[side === 'echo' ? 1 : 2];
            const box = input('checkbox');
            const title = uiLabel(side === 'echo' ? 'family.recheckEcho' : 'family.recheckSite', {row:row.list_row});
            if (offer.status === 'network_unverified') cell.append(hint(uiLabel('family.recheckNetwork')));
            cell.append(label(title, box));
            choices.push({box, title, token:offer.token});
          }
        }
        if (!choices.length) return;
        const review = button(uiLabel('family.recheckReview'), () => {
          const chosen = choices.filter(c => c.box.checked);
          if (!chosen.length || JSON.stringify(selection) !== JSON.stringify(familySelection())) return;
          const previous = report.rows.map(row => [row.echo.checked_at, row.ipv6.checked_at]);
          familyForm(true, {run:report.run, values:report.values, previous, select:chosen.map(c => c.token),
            summary:chosen.map(c => c.title).join(' · ')});
        });
        review.disabled = true;
        for (const {box} of choices)
          box.onchange = () => { review.disabled = !choices.some(c => c.box.checked); };
        picker.addEventListener('change', () => {
          for (const {box} of choices) box.checked = false;
          review.disabled = true;
        });
        output.append(hint(uiLabel('family.recheckHelp')), review);
      }
      function familyTable(output, report, selection, ...controls) {
        const positions = familyPositions(selection);
        const separate = report.site_echo;
        function attempt(probe, version) {
          const exit = probe.exit_family
            ? uiLabel('personal.profileExitFamily', {version:probe.exit_family}) : uiLabel('family.noExit');
          const cell = node('td', '', probe.result === 'passed'
            ? (version ? uiLabel('personal.targetFamily', {version}) : exit) : uiLabel('family.' + probe.result));
          if (probe.checked_at !== null) cell.append(hint(new Date(probe.checked_at * 1000).toLocaleString(lang)));
          if (Number.isFinite(probe.ms)) cell.append(hint(Math.round(probe.ms) + ' ' + uiLabel('personal.ms')));
          if (probe.status === 'interrupted') cell.append(hint(uiLabel('family.interrupted')));
          else if (Object.hasOwn(statuses, probe.status) && probe.result !== 'passed')
            cell.append(hint(uiLabel(statuses[probe.status])));
          if (probe.result === 'passed' && !separate) cell.append(hint(exit));
          return cell;
        }
        const totals = node('div', 'imp-counters');
        if (separate) output.append(hint(uiLabel('family.siteNote')));
        else {
          for (const [result, count] of Object.entries(report.counts))
            totals.append(counter(uiLabel('family.' + result), count));
        }
        const rows = node('tbody');
        const byPosition = new Map();
        for (const row of report.rows) {
          row.list_row = positions[row.position - 1];
          const result = node('td');
          if (separate) {
            if (!row.fresh || row.network !== 'same') result.append(hint(uiLabel('family.siteUnverified')));
            else if (report.matching_positions.both_ipv6.includes(row.position))
              result.append(uiLabel('family.site_both_ipv6'));
            else result.append('—');
          } else result.append(uiLabel('family.' + row.verdict));
          if (row.truncated) result.append(hint(uiLabel('family.truncated')));
          if (row.comparison) {
            if (!row.comparison.fresh || row.comparison.network !== 'same')
              result.append(hint(uiLabel('family.echoUnknown')));
            else if (row.comparison.mismatches.length)
              result.append(hint(uiLabel('family.cross')));
          }
          const tr = node('tr', '', node('td', '', String(row.list_row)),
            separate ? attempt(row.echo, null) : attempt(row.ipv4, 4),
            attempt(row.ipv6, 6), result);
          if (separate && report.previous) {
            const prior = report.previous[row.position - 1];
            [row.echo, row.ipv6].forEach((probe, i) => {
              if (probe.checked_at !== null && prior[i] !== null)
                tr.cells[i + 1].append(hint(uiLabel(probe.checked_at === prior[i]
                  ? 'family.recheckKept' : 'family.recheckUpdated')));
            });
          }
          byPosition.set(row.position, tr);
          rows.append(tr);
        }
        const head = node('tr');
        const columns = separate ? [uiLabel('family.siteEcho'), uiLabel('family.siteTarget')] : ['IPv4', 'IPv6'];
        for (const title of [uiLabel('family.rows'), ...columns, uiLabel('personal.status')])
          head.append(node('th', '', title));
        if (!separate) output.append(totals, ...controls);
        if (report.matching_positions || report.repeated_positions) {
          const picker = node('select');
          picker.append(new Option(uiLabel('family.rows') + ' · ' + fmt(report.rows.length), ''));
          const cells = new Map();
          function optionFor(key, name, ids) {
            const option = new Option(name + ' · ' + fmt(ids.length), key);
            option.disabled = !ids.length;
            picker.append(option);
            cells.set(key, new Set(ids));
          }
          if (separate) {
            for (const key of ['exit_ipv6', 'target_ipv6', 'both_ipv6', 'exit_ipv4'])
              optionFor(key, uiLabel('family.site_' + key), report.matching_positions[key]);
          } else if (report.matching_positions) {
            for (const target of [4, 6]) for (const exit of [4, 6]) {
              const name = uiLabel('personal.targetFamily', {version:target}) + ' · ' +
                uiLabel('personal.profileExitFamily', {version:exit});
              optionFor(target + '-' + exit, name, report.matching_positions['target_ipv' + target]['exit_ipv' + exit]);
            }
          }
          if (report.repeated_positions) {
            for (const key of separate ? ['exit_ipv6', 'target_ipv6', 'both_ipv6'] : ['dual'])
              optionFor('two_' + key, uiLabel('family.site_two_' + key), report.repeated_positions[key]);
            const previous = [];
            for (const row of report.rows) {
              if (!row.previous_started) continue;
              const note = hint(uiLabel('family.previousRun',
                {time:new Date(row.previous_started * 1000).toLocaleString(lang)}));
              note.hidden = true;
              byPosition.get(row.position).cells[3].append(note);
              previous.push(note);
            }
            picker.addEventListener('change', () => {
              for (const note of previous) note.hidden = !picker.value.startsWith('two_');
            });
            output.append(hint(uiLabel(separate ? 'family.twoHelp' : 'family.dualHelp')));
          }
          picker.addEventListener('change', () => {
            const allowed = cells.get(picker.value);
            for (const [position, tr] of byPosition) tr.hidden = Boolean(allowed && !allowed.has(position));
          });
          output.append(label(uiLabel(separate ? 'family.siteFilter' : 'family.compare'), picker));
          if (separate || report.repeated_positions) familyExport(output, report, selection, picker, byPosition);
          if (separate) familyRecheck(output, report, selection, picker, byPosition);
        }
        output.append(node('div', 'table-wrap', node('table', 'imp-table', node('thead', '', head), rows)));
      }
      function familySelection() {
        const chosen = items.filter(item => selected.has(item.id));
        return {ids:chosen.map(item => item.id),
          expected_accesses:chosen.map(item => [item.storage, item.revision])};
      }
      function familyPositions(selection) {
        const positions = new Map(ids.map((key, index) => [key, index + 1]));
        return selection.ids.map(key => positions.get(key));
      }
      const compareHistory = button(uiLabel('ipv6History.open'), () => {
        const selection = familySelection();
        ipv6History(edit, data.profiles || [], selection, familyPositions(selection), run, matches => {
          selected.clear();
          for (const id of matches) selected.add(id);
          boxes.forEach((box, index) => { box.checked = selected.has(ids[index]); });
          sync();
        }, () => {
          selected.clear();
          for (const box of boxes) box.checked = false;
          sync();
          refresh();
        });
      });
      function familyChanges(output, selection, changes) {
        const positions = familyPositions(selection);
        const headings = {site:uiLabel('family.siteTarget'), exit:uiLabel('family.siteEcho')};
        const labels = {lost:'family.trendLost', restored:'family.trendRestored', stable:'family.trendStable',
          unknown:'family.uncertain', not_comparable:'personal.referenceUnverified'};
        const reasons = {missing:'family.trendMissing', times:'family.trendTimes', pause:'family.trendPause',
          unverified:'family.trendLink', network:'family.recheckNetwork', local_denied:'trial.denied',
          unavailable:'personal.unavailable', policy:'blocklist.failed'};
        const observations = {passed:'family.trendPassed', failed:'personal.checkFailed',
          echo_failed:'personal.checkFailed', family_unknown:'family.noExit', proxy_failure:'family.proxy_failure',
          inconclusive:'family.inconclusive', missing:'family.missing', interrupted:'family.interrupted'};
        const outcome = value => ({ipv4:'IPv4', ipv6:'IPv6'})[value] || uiLabel(observations[value]);
        const group = change => change.startsWith('stable_') ? 'stable' : change;
        const time = stamp => stamp ? new Date(stamp * 1000).toLocaleString(lang) : '—';
        const filter = node('select'), table = node('tbody');
        filter.append(new Option(uiLabel('family.rows') + ' · ' + fmt(changes.rows.length), ''));
        output.append(node('strong', '', uiLabel('family.trendTitle')), hint(uiLabel('family.trendHelp')));
        for (const [side, title] of Object.entries(headings)) {
          const totals = node('div', 'imp-counters');
          const counts = {};
          for (const [change, count] of Object.entries(changes.counts[side])) {
            const key = group(change);
            counts[key] = (counts[key] || 0) + count;
          }
          for (const [key, name] of Object.entries(labels)) {
            if (!counts[key]) continue;
            totals.append(counter(uiLabel(name), counts[key]));
            filter.append(new Option([title, uiLabel(name), fmt(counts[key])].join(' · '), side + '/' + key));
          }
          output.append(node('strong', '', title), totals);
        }
        const head = node('tr');
        for (const title of [uiLabel('family.rows'), uiLabel('family.trendStarts'), ...Object.values(headings)])
          head.append(node('th', '', title));
        function showRows() {
          table.replaceChildren();
          const [side, key] = filter.value.split('/');
          for (const row of changes.rows) {
            if (side && group(row[side].change) !== key) continue;
            const tr = node('tr', '', node('td', '', String(positions[row.position - 1])),
              node('td', '', time(row.previous_started), hint('→ ' + time(row.started))));
            for (const {change, previous, current, reason} of [row.site, row.exit]) {
              const detail = reason ? uiLabel(reasons[reason]) : outcome(previous) + ' → ' + outcome(current);
              tr.append(node('td', '', node('strong', '', uiLabel(labels[group(change)])), hint(detail)));
            }
            table.append(tr);
          }
        }
        filter.addEventListener('change', showRows);
        showRows();
        output.append(label(uiLabel('family.siteFilter'), filter),
          node('div', 'table-wrap', node('table', 'imp-table', node('thead', '', head), table)));
      }
      function familyHistory(selection, runs, changes) {
        const output = node('div'), picker = node('select');
        edit.replaceChildren(hint(uiLabel('family.historyHelp')), output);
        if (!runs.length) {
          output.append(hint(uiLabel('family.no_checks')));
          return;
        }
        for (const entry of runs)
          picker.append(new Option(new Date(entry.started * 1000).toLocaleString(lang) + ' · ' + entry.code +
            (entry.site_echo ? ' · ' + uiLabel('family.siteCheck') : ''), entry.run));
        const compare = button(uiLabel('family.trendTitle'), () => {
          picker.value = 'changes';
          show();
        });
        if (changes) picker.append(new Option(uiLabel('family.trendTitle'), 'changes'));
        function show() {
          output.replaceChildren();
          compare.hidden = picker.value === 'changes';
          if (compare.hidden) {
            familyChanges(output, selection, changes);
            return;
          }
          const report = runs.find(entry => entry.run === picker.value);
          if (!report.site_echo) output.append(hint(uiLabel('family.historyHelp')));
          familyTable(output, report, selection);
        }
        picker.addEventListener('change', show);
        edit.replaceChildren(label(uiLabel('family.history'), picker), ...(changes ? [compare] : []), output);
        show();
      }
      const checkFamilies = button(uiLabel('family.check'), () => familyForm(false));
      const checkSite = button(uiLabel('family.siteCheck'), () => familyForm(true));
      function familyForm(separate, retry) {
        if (selected.size > 20) {
          edit.replaceChildren(hint(uiLabel('family.selection')));
          return;
        }
        const selection = familySelection();
        const history = button(uiLabel('family.history'), () => run(() => post('family-history', selection),
          data => {
            if (JSON.stringify(selection) === JSON.stringify(familySelection()))
              familyHistory(selection, data.runs, data.changes);
          }));
        if (selection.ids.some(id => !checkable.includes(id))) {
          edit.replaceChildren(hint(uiLabel('family.selection')), history);
          return;
        }
        const url = input('url'), ipv4 = input('text'), ipv6 = input('text'), review = node('div');
        url.maxLength = 2048;
        ipv4.maxLength = 15;
        ipv6.maxLength = 45;
        const echoURL = input('url'), echoIP = input('text');
        echoURL.maxLength = 2048;
        echoIP.maxLength = 45;
        const fields = separate ? [url, ipv6, echoURL, echoIP] : [url, ipv4, ipv6];
        const echo = input('checkbox');
        echo.addEventListener('change', () => review.replaceChildren());
        for (const field of fields) {
          field.required = true;
          field.spellcheck = false;
          field.addEventListener('input', () => review.replaceChildren());
        }
        if (retry?.values) fields.forEach((field, i) => { field.value = retry.values[i]; });
        const preview = button(uiLabel(retry ? 'family.recheckPreview' : 'family.preview'), () => {
          review.replaceChildren();
          if (!fields.every(field => field.reportValidity())) return;
          const values = fields.map(field => field.value);
          const spec = separate
            ? {...selection, target:values[0], ipv6:values[1], echo:values[2], echo_ipv6:values[3]}
            : {...selection, target:values[0], ipv4:values[1], ipv6:values[2]};
          if (echo.checked) spec.target_echo = true;
          if (retry?.resume) Object.assign(spec, {run:retry.run, resume:retry.resume});
          else if (retry) Object.assign(spec, {run:retry.run, select:retry.select});
          run(() => post('family-check', {...spec, action:'preview'}), plan => {
            if (echo.checked !== Boolean(plan.target_echo) || echo.checked !== Boolean(spec.target_echo)) return;
            if (retry && (retry.run !== plan.run || JSON.stringify(retry.select) !== JSON.stringify(plan.select) ||
                retry.resume !== plan.resume || JSON.stringify(retry.missing) !== JSON.stringify(plan.missing))) return;
            const owned = input('checkbox'), duplicate = input('checkbox');
            const permitted = () => owned.checked && (!plan.unconfirmed || duplicate.checked);
            const start = button(uiLabel(retry?.resume ? 'family.resumeStart' : retry ? 'family.recheckStart' : 'family.start'), () => {
              if (!permitted() || !review.contains(start) || echo.checked !== Boolean(spec.target_echo) ||
                  fields.some((field, i) => field.value !== values[i])) return;
              review.replaceChildren();
              run(() => post('family-check', {...spec, action:'start', ticket:plan.ticket,
                confirm_owned:values, trust_proxies:true,
                ...(plan.unconfirmed ? {confirm_unconfirmed:duplicate.checked} : {})}), result => {
                if (!result.started) throw new Error();
                pendingFamily = {selection, id:result.run, values, previous:retry?.previous};
                observedRunning = true;
                status.textContent = uiLabel('personal.checkingProxies');
                nextProgress(500);
                renderBusy();
              });
            }, 'primary');
            start.disabled = true;
            for (const field of [owned, duplicate])
              field.addEventListener('change', () => { start.disabled = !permitted(); });
            const names = ['siteURL', 'siteIP', 'echoURL', 'echoIP'];
            const summary = node('div', 'mono', ...values.map((value, i) =>
              node('div', '', separate ? uiLabel('family.' + names[i]) + ' · ' + value : value)));
            if (summary.style) summary.style.overflowWrap = 'anywhere';
            review.replaceChildren(hint(uiLabel(separate ? 'family.siteReview' : 'family.review', {count:plan.requests})),
              hint((retry ? retry.summary : uiLabel('family.rows') + ' · ' + familyPositions(selection).join(', ')) +
                ' · ' + plan.code), summary, ...(spec.target_echo ? [hint(uiLabel('family.echoHint'))] : []),
              label(uiLabel(retry ? 'family.recheckOwned' : separate ? 'family.siteOwned' : 'family.owned'), owned),
              ...(plan.unconfirmed ? [label(uiLabel('family.recheckDuplicate'), duplicate)] : []), start);
          });
        });
        if (separate) {
          edit.replaceChildren(hint(uiLabel(retry ? 'family.recheckTargets' : 'family.siteHelp')),
            ...(retry ? [hint(retry.summary)] : []),
            node('div', 'field-grid two', label(uiLabel('family.siteURL'), url), label(uiLabel('family.siteIP'), ipv6),
              label(uiLabel('family.echoURL'), echoURL), label(uiLabel('family.echoIP'), echoIP)),
            node('div', 'button-row', preview, history), review);
          return;
        }
        edit.replaceChildren(hint(uiLabel('family.checkHelp')), label(uiLabel('family.targetHttpsUrl'), url),
          node('div', 'field-grid two', label(uiLabel('family.targetIpv4'), ipv4), label(uiLabel('family.targetIpv6'), ipv6)),
          label(uiLabel('family.echo'), echo), node('div', 'button-row', preview, history), review);
      }
      const compareFamilies = button(uiLabel('family.compare'), () => {
        const ipv4 = node('select'), ipv6 = node('select'), period = node('select'), output = node('div');
        // Keep the profile names, which can contain addresses, out of this panel.
        const keys = [...new Set((data.profiles || []).map(entry => entry.id))];
        for (const field of [ipv4, ipv6]) {
          field.append(new Option('—', ''));
          for (const key of keys) field.append(new Option(key.slice(0,8), key));
        }
        period.append(new Option(uiLabel('personal.ipv6LastDay'), '24h'),
          new Option(uiLabel('personal.ipv6LastWeek'), '7d'));
        const show = button(uiLabel('family.show'), () => compare(false));
        function clear() {
          output.replaceChildren();
          show.disabled = !ipv4.value || !ipv6.value || ipv4.value === ipv6.value;
        }
        for (const field of [ipv4, ipv6, period]) field.addEventListener('change', clear);
        clear();
        edit.replaceChildren(hint(uiLabel('family.help')), node('div', 'button-row',
          label('IPv4', ipv4), label('IPv6', ipv6), label(uiLabel('personal.checked'), period), show), output);
        function compare(save) {
          clear();
          if (show.disabled) return;
          const selection = familySelection();
          const body = {...selection, ipv4_profile:ipv4.value, ipv6_profile:ipv6.value, window:period.value};
          run(() => post('family-report', body), report => {
            if (!area.contains(output)) return;
            familyTable(output, report, selection, button(uiLabel('family.save'), () => compare(true)));
            if (save) saveText(JSON.stringify(report, null, 2), 'ipv4-ipv6.json');
          });
        }
      });
      const telegram = button(uiLabel('telegramDesk.open'), () => {
        clearTimeout(telegramTimer);
        edit.replaceChildren();
        if (!data.file_unlocked) {
          edit.append(hint(uiLabel('telegramDesk.locked')));
          return;
        }
        const picked = items.filter(item => selected.has(item.id));
        const body = {ids:picked.map(item => item.id),
          expected_accesses:picked.map(item => [item.storage, item.revision])};
        run(() => post('telegram-preview', body), showPreview);
        function addMTProto() {
          clearTimeout(telegramTimer);
          const source = input('text'), checks = input('text'), links = input('checkbox'), allow = input('checkbox');
          source.spellcheck = checks.spellcheck = false;
          const show = button(uiLabel('telegramDesk.combine'), () => {
            if (show.disabled) return;
            const mtproto = {source:source.value, checks:checks.value, links:links.checked, confirm:allow.checked};
            run(() => post('telegram-preview', {...body, mtproto}), showPreview);
          });
          function update() {
            show.disabled = !allow.checked || !source.value || !checks.value;
          }
          source.oninput = checks.oninput = links.onchange = () => {
            allow.checked = false;
            update();
          };
          allow.onchange = update;
          update();
          edit.replaceChildren(hint(uiLabel('telegramDesk.files')),
            node('div', 'field-grid two', label(uiLabel('telegramDesk.source'), source),
              label(uiLabel('telegramDesk.checks'), checks)),
            label(uiLabel('telegramDesk.links'), links), label(uiLabel('telegramDesk.allow'), allow), show);
        }
        function showPreview({rows, mtproto = [], limit, seconds}) {
          edit.replaceChildren();
          if (!rows.length) {
            edit.append(hint(uiLabel('telegramDesk.empty')), hint(uiLabel('telegramDesk.profile')));
            return;
          }
          telegramChoices(edit, status, run, active, {rows, mtproto, limit, seconds}, {items, picked, addMTProto});
        }
      });
      const download = button(uiLabel('personal.export'), () => {
        const format = node('select'), include = input('checkbox');
        const title = uiLabel('personal.exportTemplate');
        for (const [name, value] of [['TXT', 'txt'], ['Clash', 'clash'], ['sing-box', 'sing-box'], [title, 'template']]) {
          format.append(new Option(name, value));
        }
        // Match export_templates.py. Neither preview nor template file handling uses a selected record.
        const sample = {'{scheme}':'https', '{host}':'proxy.example', '{port}':'8443',
          '{username}':'demo', '{password}':'demo@123', '{country}':'DE', '{note}':'test note',
          '{change_url}':'https://provider.invalid/example'};
        function example(source) {
          if (typeof source !== 'string' || source.length > 128) return '';
          const parts = source.split(/([ :/@,;|]+)/);
          const fields = parts.filter((_, i) => i % 2 === 0);
          if (!fields.every(key => Object.hasOwn(sample, key)) || new Set(fields).size !== fields.length) return '';
          return parts.map((part, i) => i % 2 ? part : encodeURIComponent(sample[part])).join('');
        }
        function readPattern(source, json) {
          if (!json && example(source)) return source;  // Legacy TXT.
          try {
            const data = JSON.parse(source);
            if (data?.version !== 1 || !Object.hasOwn(data, 'version') || !Object.hasOwn(data, 'template') ||
                Object.keys(data).length !== 2 || !example(data.template)) return '';
            // V1 needs no escapes. Require literal JSON tokens, including both keys
            // exactly once (JSON.parse by itself silently discards duplicate keys).
            const compact = source.replace(/"[^"]*"|[ \t\r\n]+/g, token => token.startsWith('"') ? token : '');
            return compact === JSON.stringify(data) ? data.template : '';
          } catch { return ''; }
        }
        const pattern = input('text'), file = input('file'), preview = node('code');
        pattern.value = '{scheme}://{host}:{port}';
        pattern.spellcheck = false;
        file.accept = '.txt,.json';
        preview.setAttribute('aria-live', 'polite');
        const fields = node('div', 'button-row');
        for (const key of Object.keys(sample)) {
          fields.append(button(key, () => {
            const prefix = pattern.value.slice(0, pattern.selectionStart).endsWith('}') ? ':' : '';
            pattern.setRangeText(prefix + key, pattern.selectionStart, pattern.selectionEnd, 'end');
            pattern.focus();
            refresh();
          }));
        }
        const saveTemplate = button(uiLabel('personal.templateSave'), () => {
          if (example(pattern.value)) saveText(pattern.value, 'proxy-template.txt');
        });
        const share = button(uiLabel('personal.templateShare'), () => {
          if (example(pattern.value)) {
            saveText(JSON.stringify({version:1, template:pattern.value}), 'proxy-template.json');
          }
        });

        // Use the pattern itself as the title. No free text, sample values or
        // selected rows can enter the library, even when importing a file.
        const library = node('select'), notice = hint(''), libraryLimit = 32;
        notice.setAttribute('role', 'status');
        const showLibrary = button(uiLabel('personal.templateLibrary'), () => updateLibrary());
        const addPattern = button(uiLabel('personal.templateAdd'), () => updateLibrary('add'));
        const removePattern = button(uiLabel('personal.templateRemove'), () => updateLibrary('remove'));
        const picker = label(uiLabel('personal.templateChoose'), library);
        picker.hidden = true;
        let saved = [];
        function updateLibrary(action) {
          include.checked = false;
          if (action && !example(pattern.value)) return;
          const body = action ? {action, template:pattern.value} : {};
          run(() => post('export-templates', body).catch(error => ({error:error?.code})), result => {
            const entries = result?.templates;
            if (result?.version !== 1 || !Array.isArray(entries) || entries.length > libraryLimit ||
                !entries.every(example) || new Set(entries).size !== entries.length) {
              notice.textContent = result?.error === 'template_limit'
                ? uiLabel('personal.templateLibraryFull') : uiLabel('personal.templateStorageError');
              return;
            }
            saved = entries;
            library.replaceChildren(new Option(uiLabel('personal.templateChoose'), ''),
              ...saved.map(value => new Option(value, value)));
            picker.hidden = false;
            library.disabled = !saved.length;
            notice.textContent = saved.length === libraryLimit ? uiLabel('personal.templateLibraryFull')
              : uiLabel('personal.templateLibrary') + ' · ' + saved.length;
            refresh();
          });
        }
        library.addEventListener('change', () => {
          pattern.value = saved.includes(library.value) ? library.value : '';
          refresh();
        });
        // Values are per-export and never enter a request or a saved
        // pattern. Use the record revision, not the position in the file.
        const linkInputs = new Map(), links = node('div');
        function configureLinks(needed) {
          links.hidden = !needed;
          if (!needed) {
            for (const {field} of linkInputs.values()) field.value = '';
            linkInputs.clear();
            links.replaceChildren();
            return;
          }
          if (linkInputs.size) return;
          links.append(hint(uiLabel('personal.linkPrivacy')));
          for (const [index, item] of items.entries()) {
            if (!selected.has(item.id) || ['expired', 'delete_pending'].includes(item.status)) continue;
            const field = input('password');
            field.maxLength = 4096;
            field.spellcheck = false;
            field.addEventListener('paste', event => {
              if (/[\r\n]/.test(event.clipboardData?.getData('text/plain') || '')) {
                event.preventDefault();
                field.value = '';
                status.textContent = uiLabel('personal.linkInvalid');
              }
            });
            links.append(label(uiLabel('personal.linkField', {n:index + 1}) + ' · ' + item.proxy, field));
            linkInputs.set(item.id, {field, item});
          }
        }
        function currentLinks() {
          const values = new Map();
          for (const [id, {field, item}] of linkInputs) {
            const value = field.value;
            try {
              if (value) {
                if (value.length > 4096 || !/^https:\/\/[^/?#@]+(?:[/?]|$)/i.test(value) ||
                    /[\s\\#\u0000-\u001f\u007f-\u009f\u200b-\u200f\u202a-\u202e\u2066-\u2069]/u.test(value))
                  throw new Error();
                const url = new URL(value);
                if (url.protocol !== 'https:' || !url.hostname || url.username || url.password || url.port === '0')
                  throw new Error();
              }
              values.set(id, {item, encoded:encodeURIComponent(value).replace(/[!'()*]/g,
                char => '%' + char.charCodeAt(0).toString(16).toUpperCase())});
            } catch {
              status.textContent = uiLabel('personal.linkInvalid');
              field.focus();
              return null;
            }
          }
          return values;
        }
        function joinLocalLinks(result, values) {
          if (!Array.isArray(result.fragments) || result.fragments.length + result.skipped !== selected.size)
            throw new Error();
          return result.fragments.map(row => {
            const entry = values.get(row.id);
            if (!entry || !selected.has(row.id) || entry.item.storage !== row.storage ||
                entry.item.revision !== row.revision || typeof row.before !== 'string' ||
                typeof row.after !== 'string' || /[\r\n]/.test(row.before + row.after)) throw new Error();
            values.delete(row.id);
            return row.before + entry.encoded + row.after + '\n';
          }).join('');
        }
        const credentials = hint(uiLabel('personal.templateCredentials'));
        const builder = node('div', '', showLibrary, notice, picker,
          label(title, pattern), fields, hint(uiLabel('personal.templateExample')), preview,
          hint(uiLabel('personal.templateEncoding')), credentials, links,
          node('div', 'button-row', addPattern, removePattern, saveTemplate, share),
          label(uiLabel('personal.templateLoad'), file));
        function refresh() {
          include.checked = false;
          builder.hidden = format.value !== 'template';
          const text = example(pattern.value);
          configureLinks(!builder.hidden && !!text && pattern.value.includes('{change_url}'));
          preview.textContent = text || uiLabel('personal.templateInvalid');
          const exists = saved.includes(pattern.value);
          library.value = exists ? pattern.value : '';
          addPattern.disabled = !text || exists || saved.length === libraryLimit;
          removePattern.disabled = !exists;
          saveTemplate.disabled = share.disabled = !text;
          credentials.hidden = !text || !/\{(?:username|password)\}/.test(pattern.value);
          include.disabled = !builder.hidden && credentials.hidden;
        }
        format.addEventListener('change', refresh);
        pattern.addEventListener('input', refresh);
        pattern.addEventListener('paste', event => {
          // A single-line input would silently strip line breaks before validation.
          if (/[\r\n]/.test(event.clipboardData?.getData('text/plain') || '')) {
            event.preventDefault();
            pattern.value = '';
            refresh();
          }
        });
        file.addEventListener('change', () => {
          const chosen = file.files[0];
          file.value = '';
          if (!chosen) return;
          pattern.value = '';
          refresh();
          if (chosen.size > 1024) {
            preview.textContent = uiLabel('personal.templateFileError');
            return;
          }
          run(() => chosen.text(), source => {
            pattern.value = readPattern(source, /\.json$/i.test(chosen.name));
            refresh();
            if (!pattern.value) preview.textContent = uiLabel('personal.templateFileError');
          });
        });
        refresh();

        const warn = uiLabel('personal.anyoneWithThisFileCanRead');
        edit.replaceChildren(label(uiLabel('personal.fileFormat'), format), builder,
          label(uiLabel('personal.includePasswords'), include), hint(warn),
          button(uiLabel('personal.downloadFile'), () => {
            const secrets = include.checked && !include.disabled;
            include.checked = false;
            const body = {ids:[...selected], format:format.value, include_credentials:secrets, confirm:secrets};
            if (onlyStable) body.stable_only = true;
            if (family) body.exit_family = family;
            if (targetIPv6) body.target_family = 6;
            if (profileExitIPv6) body.profile_exit_family = 6;
            if ((targetIPv6 || profileExitIPv6) && ipv6Window !== 'last_7d') body.ipv6_window = ipv6Window;
            if (profileExitIPv6 || body.ipv6_window) {
              body.expected_accesses = body.ids.map(id => [byId.get(id).storage, byId.get(id).revision]);
            }
            if (profile) body.profile_id = profile;
            if (comparison && profile) body.reference_status = comparison;
            if (comparison && !profile) {
              body.latest_reference_status = comparison;
              body.expected_accesses = body.ids.map(id => [byId.get(id).storage, byId.get(id).revision]);
            }
            if (format.value === 'template') {
              if (!example(pattern.value)) { refresh(); return; }
              if (!credentials.hidden && !secrets) { include.focus(); return; }
              body.template = pattern.value;
            }
            let localLinks;
            if (body.template?.includes('{change_url}')) {
              localLinks = currentLinks();
              if (!localLinks) return;
              body.local_change_urls = body.confirm = true;
            }
            if ((secrets || localLinks) && !confirm((localLinks ? uiLabel('personal.linkPrivacy') + '\n' : '') +
                warn + ' ' + uiLabel('personal.downloadAnyway'))) return;
            if (localLinks) for (const {field} of linkInputs.values()) field.value = '';
            run(() => post('export', body), result => {
              saveText(localLinks ? joinLocalLinks(result, localLinks) : result.content, result.filename);
              status.textContent = (uiLabel('personal.skipped2') + ' ') + result.skipped;
            });
          }, 'primary'));
      });
      const bulkHint = hint('');
      const antidetect = button(uiLabel('antidetect.open'), () =>
        window.PWBAntidetect.open({source:'personal', ids:[...selected]}));
      antidetect.id = 'personal-antidetect';
      count.setAttribute('role','status');
      management.tabIndex = -1;
      const backToActions = button('', () => {
        management.scrollIntoView({block:'start'});
        management.focus({preventScroll:true});
      });
      function sync() {
        clearTimeout(telegramTimer);
        edit.replaceChildren();
        count.textContent = uiLabel('ownDesk.selection', {shown:items.length, total:data.items.length,
          count:selected.size});
        backToActions.textContent = uiLabel('ownDesk.return', {count:selected.size});
        backToActions.hidden = !selected.size || running;
        rotate.textContent = selected.size > 1 ? uiLabel('ownDesk.rotate', {count:selected.size}) :
          uiLabel('personal.changePassword');
        remove.textContent = selected.size > 1 ? uiLabel('ownDesk.delete', {count:selected.size}) :
          uiLabel('personal.delete');
        all.checked = selected.size === items.length;
        all.indeterminate = !!selected.size && !all.checked;
        for (const b of [change, remove, download, antidetect, telegram, checkFamilies, checkSite, compareFamilies, compareHistory, rotate]) b.disabled = !selected.size;
        syncChecks();
        rotate.disabled ||= items.some(item => selected.has(item.id) && (!item.auth || item.managed || item.status === 'delete_pending'));
        updateMeter();
        const stores = new Set([...selected].map(id => byId.get(id).storage));
        const mixed = stores.size > 1 && stores.has('file');
        const connected = activeId && selected.has(activeId);
        if (mixed || connected) change.disabled = remove.disabled = rotate.disabled = true;
        bulkHint.textContent = connected ? uiLabel('personal.stopThePrivateGatewayFirst') :
          mixed ? uiLabel('personal.editEncryptedEntriesSeparately') :
          selected.size && rotate.disabled ? uiLabel('ownDesk.rotateScope') : uiLabel('ownDesk.bulkHelp');
      }
      function renderBusy() {
        pairControls.inert = true;
        edit.replaceChildren(stop);
        keep.checked = false;
        keep.disabled = true;
        savedQueues.inert = true;
        savedLists.inert = batchReview.box.inert = true;
        controls.box.inert = true;
        referenceRow.inert = true;
        chooseReference.disabled = true;
        filters.inert = true;
        for (const control of [all, ...boxes, target, pinIPv6, pinAddress, echo, expected, contains, interval, hardLimit, checkAll,
          checkChosen, change, rotate, download, antidetect, telegram, checkFamilies, checkSite, compareFamilies, compareHistory, remove, saver, domains, review, applyList, useCache, origins, metered, grant, connect]) control.disabled = true;
      }
      if (ids.length !== checkable.length) area.append(hint(uiLabel('personal.checksSkipTheActiveGatewayExpired')));
      if (!data.listener) area.append(hint(uiLabel('personal.forChromePlaywrightOrPacSelect')),
        label(uiLabel('media.save'), saver), media, review, listInfo,
        label(uiLabel('assetCache.enable'), useCache), cacheOptions,
        label(uiLabel('personal.grantLink'), metered), grantBox, connect, udpPanel);
      if (!running && !data.listener && items.length > 1) {
        const via = (name, values) => uiLabel('viaPersonal.' + name, values);
        const entry = node('select'), exit = node('select'), service = input('text'), keep = input('checkbox');
        service.autocomplete = 'off';
        service.spellcheck = false;
        service.placeholder = 'service.example.org';
        service.maxLength = 253;
        const choices = items.filter(row => row.auth && row.proxy.startsWith('https://') && row.status === 'passed');
        const exits = items.filter(row => !row.auth && !row.managed && !row.limit_mb &&
          /^http:\/\/\d+\.\d+\.\d+\.\d+:\d+$/.test(row.proxy));
        const option = row => new Option(row.proxy + ' · ' + row.id.slice(-6), row.id);
        function selectEntry() {
          const first = byId.get(entry.value);
          exit.replaceChildren(...exits.filter(row => row.storage === first.storage).map(option));
          const site = latestObservation(first);
          service.value = site?.origin?.startsWith('https://') ? site.origin.slice(8) : '';
          start.disabled = !exit.value;
        }
        const start = button(via('run'), () => {
          const host = service.value.trim().toLowerCase();
          if (!host || !exit.value) { status.textContent = via('invalid'); return; }
          if (!confirm(via('consent', {host}) + '\n' + entry.selectedOptions[0].textContent + ' → ' +
              exit.selectedOptions[0].textContent + '\n' + via(keep.checked ? 'keep' : 'checkOnly'))) return;
          const ids = [entry.value, exit.value];
          const expected_accesses = ids.map(id => [byId.get(id).storage, byId.get(id).revision]);
          run(() => post('check-via', {ids, expected_accesses, confirm:true, confirm_owned:true,
            host, keep_open:keep.checked}), result => {
            if (!result.passed) {
              status.textContent = via(result.stage === 'entry' ? 'entryFailed' :
                result.stage === 'exit' ? 'exitFailed' : 'serviceFailed');
              return;
            }
            status.textContent = via('success', {code:result.http_status});
            if (!result.password) return;
            const stop = button(via('cancel'), () => run(() => post('disconnect', {}), render), 'danger');
            area.replaceChildren(node('code', '', 'http://127.0.0.1:' + result.port),
              hint(via('port', {host})), node('code', '', result.password), stop);
          });
        }, 'primary');
        if (choices.length && exits.length) {
          entry.append(...choices.map(option));
          entry.onchange = selectEntry;
          selectEntry();
          const panel = node('details', 'advanced-accordion', node('summary', '', via('title')),
            hint(via('scope')), label(via('entry'), entry), label(via('exit'), exit),
            label(via('service'), service), label(via('keep'), keep), start);
          panel.id = 'personal-check-via';
          area.append(panel);
        }
      }
      if (!running) for (const plan of data.family_pending || []) {
        const selection = plan.selection;
        if (!selection.ids.every(key => visibleIds.has(key))) continue;
        const show = button(uiLabel('family.resumeRestore'), () => {
          selected.clear();
          for (const id of selection.ids) selected.add(id);
          boxes.forEach((box, i) => { box.checked = selected.has(ids[i]); });
          sync();
          run(() => post('family-history', selection), result => {
            const report = result.runs.find(entry => entry.run === plan.run);
            if (report) familyHistory(selection, [report]);
            else resumeFamily(plan);
          });
        });
        const title = uiLabel('family.siteCheck') + ' · ' + plan.code + ' · ' +
          new Date(plan.started * 1000).toLocaleString(lang);
        const box = node('div', 'maint-block', node('strong', '', title), hint(missingSummary(plan)), show);
        if (plan.retry_at) box.append(hint(uiLabel('keepCheck.wait', {
          time:new Date(plan.retry_at * 1000).toLocaleString(lang)})));
        savedQueues.append(box);
      }
      if (savedQueues.childElementCount && !area.contains(savedQueues)) area.append(savedQueues);
      management.append(node('strong', '', uiLabel('ownDesk.manage')), count,
        node('div', 'button-row', change, rotate, download, antidetect, telegram, checkFamilies, checkSite, compareFamilies, compareHistory, remove), bulkHint, edit,
        hint(warning()), label(uiLabel('personal.siteToCheck'), target),
        label(uiLabel('personal.pinIPv6'), pinIPv6), pinFields, referenceRow, savedNotice, integrityControls, pairControls,
        label(uiLabel('keepCheck.enable'), keep), hint(uiLabel('keepCheck.help')),
        node('div', 'button-row', checkAll, checkChosen), batchReview.box);
      area.append(node('div', 'table-wrap', node('table', 'imp-table', node('thead', '', head), rows)), backToActions,
        label(uiLabel('personal.useThisHttpsTargetAsAn'), echo), label(uiLabel('personal.checkForgery'), forgery),
        hint(uiLabel('personal.echoHelp')), controls.box,
        label(uiLabel('personal.strictLimit'), hardLimit), hint(uiLabel('personal.capHint')));
      sync();
      if (running) renderBusy();
      else if (data.familyResult) {
        const {selection, report, stale} = data.familyResult;
        delete data.familyResult;
        if (stale || JSON.stringify(selection) !== JSON.stringify(familySelection()))
          edit.append(hint(uiLabel('family.stale')));
        else familyHistory(selection, report ? [report] : []);
      }
      if (exits && !scheduleScope) {
        requestAnimationFrame(() => {
          if (!active() || !area.contains(target)) return;
          target.scrollIntoView({block:'center', inline:'nearest'});
          target.focus({preventScroll:true});
        });
      }
      if (requested) {
        const checkbox = boxes[ids.indexOf(requested.id)];
        const canEdit = requested.edit && !running && !change.disabled;
        const destination = canEdit ? editDetails() : checkbox;
        if (requested.edit && !canEdit) status.textContent = uiLabel('renewDesk.editBlocked');
        requestAnimationFrame(() => {
          if (!active() || !area.contains(destination)) return;
          destination.scrollIntoView({block:'center', inline:'nearest'});
          destination.focus({preventScroll:true});
        });
      }
    }
    refresh();
  }

  for (const event of ['pwb:vault-change','pwb:personal-change','pwb:private-port-changed']) {
    document.addEventListener(event, () => { if (clearQuota || clearTelegramRefresh) reset(); });
  }
  document.addEventListener('pwb:language', reset);
  // The import card holds only an opaque receipt. Keep the one-time choice in
  // My proxies, separate from ordinary filters, saved selections and Check all.
  document.addEventListener('pwb:scrapoxy-batch', event => {
    const batch = event.detail?.batch;
    if (currentTab !== 'sources' || document.hidden || typeof batch !== 'string' ||
        !/^[a-f0-9]{64}$/.test(batch)) return;
    openPanel((area, status, run, active) => {
      const read = () => post('scrapoxy-selection', {batch});
      const refresh = () => run(read, render);
      function render(data) {
        area.replaceChildren();
        if (!data.lines) {
          const {running, checked, total, skipped, passed, error} = data;
          status.textContent = uiLabel('resumeOwn.live', {done:checked, total, skipped});
          area.append(node('strong', '', uiLabel('scrapoxy.batchResults')),
            node('div', 'imp-counters', counter(uiLabel('personal.working2'), passed),
              counter(uiLabel('personal.errors'), checked - passed),
              counter(uiLabel('personal.unchecked'), total + skipped - checked)));
          if (error) area.append(hint(uiLabel(Object.hasOwn(statuses, error) ? statuses[error] :
            'personal.actionFailedCheckTheInputAnd')));
          if (running) timer = setTimeout(refresh, 1000);
          else document.dispatchEvent(new Event('pwb:check-settled'));
          return;
        }
        const target = input('url'), rows = node('div', 'field-grid two'), count = hint('');
        const store = {session:sessionTitle, file:fileTitle, system:systemTitle}[data.storage]();
        const selected = new Set(data.lines);
        target.required = true;
        target.maxLength = 2048;
        target.placeholder = 'https://example.org/';
        const start = button(uiLabel('personal.checkSelected'), () => {
          if (!active() || !selected.size || !target.reportValidity()) return;
          const url = new URL(target.value);
          if (!['http:', 'https:'].includes(url.protocol) || url.username || url.password || url.hash) {
            status.textContent = uiLabel(errors.invalid_target);
            return;
          }
          if (!window.confirm([uiLabel('scrapoxy.batchConfirm', {count:selected.size}),
              store, target.value].join('\n'))) return;
          run(() => post('check', {scrapoxy_batch:batch, lines:[...selected], target:target.value,
            confirm:true}), result => {
            if (!result.started) throw new Error();
            area.replaceChildren();
            status.textContent = uiLabel('personal.checkingProxies');
            timer = setTimeout(refresh, 500);
          });
        }, 'primary');
        function update() {
          count.textContent = uiLabel('personal.selected') + ' ' + selected.size;
          start.disabled = !selected.size;
        }
        for (const line of data.lines) {
          const box = input('checkbox');
          box.checked = true;
          box.addEventListener('change', () => {
            if (box.checked) selected.add(line);
            else selected.delete(line);
            update();
          });
          rows.append(label(uiLabel('personal.line') + ' ' + line, box));
        }
        update();
        area.append(node('strong', '', 'Scrapoxy · ' + store),
          hint(uiLabel('scrapoxy.batchScope', {count:data.lines.length})), hint(warning()),
          label(uiLabel('personal.siteToCheck'), target), count, start, rows);
        requestAnimationFrame(() => {
          if (!active() || !area.contains(target)) return;
          target.scrollIntoView({block:'center'});
          target.focus({preventScroll:true});
        });
      }
      refresh();
    });
  });
  document.addEventListener('pwb:scrapoxy-open', event => {
    const item = event.detail;
    if (currentTab !== 'sources' || document.hidden || !item ||
        typeof item.id !== 'string' || !/^acc_[a-f0-9]{24}$/.test(item.id) ||
        !['session','system','file'].includes(item.storage) || !Number.isSafeInteger(item.revision) ||
        !Number.isSafeInteger(item.line) || item.line < 1) return;
    const {id, storage, revision, line} = item;
    openPanel((area, status, run, active) => list(area, status, run, active, {id, storage, revision, line}));
  });
  document.addEventListener('pwb:replacement-open', event => {
    const {id, revision} = event.detail || {};
    if (currentTab !== 'sources' || document.hidden || typeof id !== 'string' ||
        !/^acc_[a-f0-9]{24}$/.test(id) || !Number.isSafeInteger(revision) || revision < 1) return;
    openPanel((area, status, run, active) => list(area, status, run, active,
      {id, revision, storage:'system', replacement:true}));
  });
  function reviewSubscription(event) {
    const scope = event.type === 'pwb:schedule-vpn-exits' ? event.detail : null;
    if (scope && (typeof scope.id !== 'string' || !/^grt_[a-f0-9]{24}$/.test(scope.id) ||
        !Number.isSafeInteger(scope.renewals) || !Number.isSafeInteger(scope.expires_at))) return;
    const rows = scope ? scope.selection : event.detail;
    if (currentTab !== 'sources' || document.hidden || !Array.isArray(rows) || !rows.length || rows.length > 30 ||
        rows.some(row => typeof row?.id !== 'string' || !/^acc_[a-f0-9]{24}$/.test(row.id) ||
          !['session','system','file'].includes(row.storage) || !Number.isSafeInteger(row.revision) || row.revision < 1) ||
        new Set(rows.map(row => row.id)).size !== rows.length) return;
    const exits = rows.map(({id, revision, storage}) => ({id, revision, storage}));
    const scheduleScope = scope && {id:scope.id, expires_at:scope.expires_at, renewals:scope.renewals,
      delivery_revision:scope.delivery_revision, selection:exits};
    openPanel((area, status, run, active) => list(area, status, run, active, {exits, scheduleScope}));
  }
  document.addEventListener('pwb:review-vpn-exits', reviewSubscription);
  document.addEventListener('pwb:schedule-vpn-exits', reviewSubscription);
  document.addEventListener('pwb:renewal-open', event => {
    const item = event.detail;
    if (currentTab !== 'sources' || document.hidden || !item ||
        typeof item.id !== 'string' || !/^acc_[a-f0-9]{24}$/.test(item.id) ||
        !['session','system','file'].includes(item.storage) || !Number.isSafeInteger(item.revision) ||
        !/^\d{4}-\d{2}-\d{2}$/.test(item.expires) || typeof item.edit !== 'boolean') return;
    openPanel((area, status, run, active) => list(area, status, run, active, item));
  });
  // Replace the panel to invalidate every old listener poll and copy action.
  // Leave the import and vault forms alone.
  document.addEventListener('pwb:private-port-changed', () => { if (showingList) openPanel(list); });
  document.addEventListener('pwb:provider-change', () => { if (panel) openPanel(list); });
  document.addEventListener('pwb:tab', () => { if (currentTab !== 'sources') reset(); });
  window.addEventListener('pagehide', reset);
  reset();
})();
