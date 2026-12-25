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

  // @include vault-and-import.js

  // @include telegram-refresh.js

  // @include measurements.js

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
    // @include check-settings.js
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
      // @include selection.js
      // @include saved-lists-and-queues.js
      // @include checks-and-schedules.js
      // @include port-settings.js
      // @include address-families.js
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
