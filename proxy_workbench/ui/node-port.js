// Only the owner Desktop injects this panel. Node links stay in the local file.
(() => {
  'use strict';
  const page = $('page-gateway');
  if (!page || $('node-port')) return;
  const text = (key, values) => uiLabel('nodePort.' + key, values);
  const shared = key => uiLabel('wireguardPort.' + key);
  const el = (tag, cls, ...items) => {
    const node = document.createElement(tag);
    if (cls) node.className = cls;
    node.append(...items);
    return node;
  };
  const button = (fn, primary = false) => {
    const b = el('button', primary ? 'button primary' : 'button light');
    b.type = 'button';
    b.addEventListener('click', fn);
    return b;
  };
  const panel = el('section', 'card'), title = el('h2'), intro = el('p', 'hint');
  panel.id = 'node-port';
  const path = el('input'), target = el('input'), mode = el('select'), seconds = el('input');
  Object.assign(path, {maxLength:4096, placeholder:'/…/nodes.conf'});
  Object.assign(target, {maxLength:2031, placeholder:'status.example.test'});
  Object.assign(seconds, {type:'number', min:'1', max:'86400', value:'600'});
  for (let row = 0; row <= 8; row++) mode.add(new Option('', String(row)));
  const orderRows = el('input');
  Object.assign(orderRows, {placeholder:'2,1', maxLength:64});
  const orderMode = new Option('', 'ordered');
  mode.add(orderMode);
  const subscriptionMode = new Option('', 'subscription');
  mode.add(subscriptionMode);
  const checkMode = new Option('', 'subscription_check');
  mode.add(checkMode);
  const mixedMode = new Option('', 'mixed_check');
  mode.add(mixedMode);
  const firstRemote = el('input'), firstLabel = el('span');
  Object.assign(firstRemote, {type:'checkbox', autocomplete:'off'});
  firstRemote.addEventListener('change', reset);
  const firstKind = el('label', 'check-label', firstRemote, firstLabel);
  let mixedRow = 0;
  const publisher = el('input'), pin = el('input');
  Object.assign(publisher, {placeholder:'profiles.example.test', maxLength:253});
  pin.pattern = '[0-9a-f]{64}';
  const fields = [path, target, mode, publisher, pin, orderRows, seconds];
  const moreFiles = el('textarea'), filesLabel = el('span', 'hint'), filesHint = el('p', 'hint');
  Object.assign(moreFiles, {rows:2, autocomplete:'off', spellcheck:false, placeholder:'/…/lab.conf'});
  moreFiles.addEventListener('input', reset);
  moreFiles.addEventListener('change', reset);
  const fileField = el('label', '', filesLabel, moreFiles);
  const prepareNext = el('input'), prepareLabel = el('span');
  Object.assign(prepareNext, {type:'checkbox', autocomplete:'off'});
  prepareNext.addEventListener('change', reset);
  const prepareField = el('label', 'check-label', prepareNext, prepareLabel);
  const localCheck = () => mode.value === '0' && !moreFiles.value && !tun && !android;
  const additional = () => moreFiles.value ? {add_conf:moreFiles.value.replace(/\n$/, '').split('\n')} : {};
  const targetsHint = el('p', 'hint');
  const multiple = () => target.value.includes(',');
  const captions = fields.map(() => el('span', 'hint'));
  let tun = null, android = null;
  const ordered = () => !tun && !android && mode.value === 'ordered';
  const mixed = () => mode.value === 'mixed_check';
  const checkingLists = () => mixed() || mode.value === 'subscription_check';
  const subscription = () => checkingLists() || mode.value === 'subscription';
  const remoteLists = [], mixedLists = [], listFields = el('div'), listHint = el('p', 'hint');
  const lists = () => mixed() ? mixedLists : remoteLists;
  const listCount = () => Number(!mixed() || firstRemote.checked) + lists().filter(item => item.remote).length;
  function addSource(remote) {
    if (lists().length >= 7 || busy || running() || (remote ? listCount() >= 4 : !mixed())) return;
    const inputs = (remote ? [path, publisher, pin] : [path]).map(template => {
      const input = template.cloneNode();
      input.value = '';
      input.placeholder = remote && template === path ? '/…/source.conf' : template.placeholder;
      if (!remote) input.placeholder = '/…/nodes.conf';
      input.addEventListener('input', reset);
      input.addEventListener('change', reset);
      return input;
    });
    const labels = inputs.map(() => el('span', 'hint'));
    const group = el('div', 'field-grid two', ...inputs.map((input, i) => el('label', '', labels[i], input)));
    lists().push({inputs, labels, group, remote});
    listFields.append(group);
    reset();
    inputs[0].focus();
  }
  const addList = button(() => addSource(true));
  const addFile = button(() => addSource(false));
  const removeList = button(() => {
    if (!lists().length || busy || running()) return;
    lists().pop().group.remove();
    reset();
  });
  const subscriptions = el('div', '', listHint, listFields, el('div', 'button-row', addFile, addList, removeList));
  const androidRows = el('input');
  Object.assign(androidRows, {maxLength:15, autocomplete:'off', required:true, spellcheck:false});
  androidRows.addEventListener('input', reset);
  const encryptPool = el('input'), encryptLabel = el('span');
  Object.assign(encryptPool, {type:'checkbox', autocomplete:'off'});
  encryptPool.addEventListener('change', reset);
  const protectedPool = () => !!android && encryptPool.checked;
  function selection() {
    const extraLists = lists().map(list => list.inputs.map(f => f.value));
    const source = {target:target.value};
    if (mixed()) {
      const first = firstRemote.checked ? [path.value, publisher.value, pin.value] : [path.value];
      source.sources = [first, ...extraLists];
    } else {
      source.path = path.value;
      Object.assign(source, subscription() ? {subscription_host:publisher.value, fetch_sha256:pin.value} : additional());
      if (subscription() && extraLists.length) source.add_subscription = extraLists;
    }
    if (android) return {...source, ...android, rows:androidRows.value,
      ...(protectedPool() ? {encrypt_android_pool:true} : {})};
    if (tun) return {...source, ...tun, route_ip:address.value, platform:platform.value};
    if (localCheck() && prepareNext.checked) source.prepare_next = true;
    if (mixed()) return {...source, serve:mixedRow || 0, seconds:Number(seconds.value)};
    return {...source, serve:checkingLists() ? 0 : ordered() || subscription() ? orderRows.value : Number(mode.value), seconds:Number(seconds.value)};
  }
  const form = el('div', 'button-row', ...fields.map((field, i) => {
    field.autocomplete = 'off';
    field.spellcheck = false;
    field.required = true;
    field.addEventListener('input', reset);
    field.addEventListener('change', reset);
    return el('label', '', captions[i], field);
  }));
  const review = button(() => {
    mixedRow = 0;
    request(subscription() ? 'subscription_preview' : 'preview');
  }, true);
  const checkpoint = el('input'), checkpointLabel = el('span', 'hint'), checkpointHint = el('p', 'hint');
  Object.assign(checkpoint, {maxLength:32, autocomplete:'off', spellcheck:false, placeholder:'morning'});
  checkpoint.addEventListener('input', reset);
  checkpoint.addEventListener('change', reset);
  const restore = button(() => {
    mixedRow = 0;
    request(subscription() ? 'subscription_preview' : 'preview', true);
  });
  const checkpointFields = el('div', '', el('div', 'button-row',
    el('label', '', checkpointLabel, checkpoint), restore), checkpointHint);
  const refresh = button(() => request('status'));
  const retry = button(() => reviewSaved(null));
  const erase = button(() => request('clear'));
  const stop = button(() => request('stop'));
  const reveal = button(() => { visible = !visible; render(); });
  const password = el('code'), status = el('p', 'hint'), output = el('div', 'table-wrap');
  const consent = el('input'), agreement = el('span'), summary = el('p', 'mono');
  const address = el('input'), platform = el('select'), addressLabel = el('span'), platformLabel = el('span');
  Object.assign(address, {maxLength:127, autocomplete:'off', required:true, spellcheck:false});
  for (const name of ['Linux', 'macOS', 'Windows']) platform.add(new Option(name, name.toLowerCase()));
  for (const field of [address, platform]) {
    field.addEventListener('input', reset);
    field.addEventListener('change', reset);
  }
  const routeConsent = el('input'), keyConsent = el('input'), routeText = el('span'), keyText = el('span');
  const encryptionConsent = el('input'), encryptionText = el('span');
  const checks = [consent, routeConsent, keyConsent, encryptionConsent];
  for (const check of checks) Object.assign(check, {type:'checkbox', autocomplete:'off'});
  const extra = el('div', '', el('label', 'check-label', routeConsent, routeText),
    el('label', 'check-label', keyConsent, keyText));
  const tunTitle = el('h3'), scopeHint = el('p', 'hint');
  const previewTun = button(() => request('tun_preview'), true);
  const closeTun = button(() => { tun = null; reset(); });
  const tunFields = el('div', '', tunTitle, scopeHint, el('div', 'button-row',
    el('label', '', addressLabel, address), el('label', '', platformLabel, platform), previewTun, closeTun));
  const androidOpen = button(() => {
    if (busy || running() || !latest || latest.stale || !canAndroid()) return;
    const available = latest.rows.filter(androidCandidate);
    android = {batch:latest.batch};
    encryptPool.checked = false;
    tun = null;
    androidRows.placeholder = available.map(r => r.row).join(',');
    androidRows.value = mixed() && multiple() ? '' : androidRows.placeholder;
    reset();
    androidRows.focus();
  });
  const androidLabel = el('span'), androidHint = el('p', 'hint');
  const androidReview = button(() => request('android_preview'), true);
  const androidClose = button(() => { android = null; androidRows.value = ''; reset(); });
  const androidFields = el('div', '', el('label', 'check-label', encryptPool, encryptLabel), androidHint,
    el('div', 'button-row', el('label', '', androidLabel, androidRows), androidReview, androidClose));
  const exportConsent = () => (tun || android) && !current.fetch_only;
  const phrase = el('input'), repeat = el('input'), phraseLabel = el('span'), repeatLabel = el('span');
  const phraseError = el('p', 'hint');
  phraseError.setAttribute('aria-live', 'polite');
  const protection = el('div', '', el('label', 'check-label', encryptionConsent, encryptionText),
    el('div', 'field-grid two', el('label', '', phraseLabel, phrase), el('label', '', repeatLabel, repeat)), phraseError);
  const clearPhrase = () => { phrase.value = repeat.value = ''; };
  function validPhrase() {
    const value = phrase.value;
    if (value !== repeat.value || value.length > 256 || !value.trim()) return false;
    // Count Unicode code points and allow regular spaces, as in android_pool.py.
    const size = Array.from(value).length;
    return size >= 16 && size <= 128 && !/[\p{C}\p{Z}]/u.test(value.replaceAll(' ', ''));
  }
  const approved = () => consent.checked && (!exportConsent() || (routeConsent.checked && keyConsent.checked
    && (!protectedPool() || (encryptionConsent.checked && validPhrase()))));
  function updateApproval() {
    run.disabled = !token || !approved() || busy;
    phraseError.textContent = repeat.value && !validPhrase() ? text('invalidPhrase') : '';
  }
  for (const field of [phrase, repeat]) {
    Object.assign(field, {type:'password', autocomplete:'new-password', spellcheck:false, required:true});
    field.addEventListener('input', updateApproval);
  }
  const run = button(() => {
    if (current.fetch_only) return request('subscription_fetch');
    if (android) return request('android_download');
    if (tun) return request('tun_download');
    if (current.subscription) return request(current.check_only ? 'subscription_check' : 'subscription_open');
    return request('apply');
  }, true);
  const cancel = button(reset);
  let sortByTime = false, verifyPort = false;
  function choiceControls() {
    const sort = el('input'), verify = el('input');
    for (const field of [sort, verify]) Object.assign(field, {type:'checkbox', autocomplete:'off'});
    sort.addEventListener('change', () => { sortByTime = sort.checked; render(); });
    verify.addEventListener('change', () => { verifyPort = verify.checked; render(); });
    const orderLabel = el('span'), verifyLabel = el('span');
    const group = el('div', 'button-row', el('label', 'check-label', sort, orderLabel),
      el('label', 'check-label', verify, verifyLabel));
    return {group, update(show) {
      group.hidden = !show;
      sort.parentElement.hidden = latest?.rows.length < 2;
      sort.disabled = verify.disabled = busy;
      sort.checked = sortByTime;
      verify.checked = verifyPort;
      orderLabel.textContent = text('sortTime');
      verifyLabel.textContent = text('verifyPort');
    }};
  }
  const choices = choiceControls(), resultChoices = choiceControls();
  const orderSummary = el('p'), fileSummary = el('ol', 'mono');
  const subscriptionSummary = el('p', 'mono');
  const approval = el('div', '', fileSummary, summary, subscriptionSummary, orderSummary, el('label', 'check-label', consent, agreement),
    extra, el('div', 'button-row', run, cancel));
  status.setAttribute('role','status');
  panel.append(title, intro, targetsHint, form, subscriptions, fileField, filesHint, prepareField, checkpointFields, el('div', 'button-row', review, refresh, retry, stop, reveal, password, erase, androidOpen),
    approval, status, choices.group, output);
  if ($('gateway-traffic')) $('gateway-traffic').before(panel);
  else page.append(panel);
  let current = {}, busy = false, token = '', chosen = '', claim = '', secret = '', visible = false, poll, expired;
  const stages = new Map([
    ['open', 'checkOpen'], ['connect', 'checkConnect'], ['tls_setup', 'checkTrust'],
    ['tls', 'checkTls'], ['send_head', 'checkSend'], ['read_http', 'checkRead']
  ]);
  const hasStatus = item => Number.isInteger(item.http_status) && item.http_status >= 100 && item.http_status <= 599;
  function verdict(item) {
    if (item.result === 'node_unavailable') return text('orderDown');
    if (item.result === 'skipped') return text('orderSkipped');
    if (hasStatus(item)) return 'HTTP ' + item.http_status;
    if (item.stage === 'tls' && item.reason === 'certificate_unverified') return text('checkCertificate');
    if (item.stage === 'read_http') {
      if (item.reason === 'connection_closed') return text('checkClosed');
      if (item.reason === 'invalid_http') return text('checkInvalid');
    }
    const label = stages.get(item.stage);
    const timeout = item.result === 'timeout';
    if (!label) return timeout ? text('checkTimeout') : text('uncertain');
    return (timeout ? text('checkTimeout') : text('checkFailed')) + ' · ' + text(label);
  }
  function verdictLines(row) {
    if (!row.checks) return [verdict(row)];
    return row.checks.map((item, n) => text('service', {index:n + 1}) + ' · ' + verdict(item));
  }
  function completedRows(rows) {
    return text('listSkip', {rows:rows.map(row => row.result === 'passed' ? row.row :
      row.row + ' (' + verdictLines(row).at(-1) + ')').join(', ')});
  }
  function nodeProtocol(row) {
    const protocol = row.protocol === 'ss' ? 'Shadowsocks · AEAD' : row.protocol + ' · TLS';
    if (!row.source) return protocol;
    const origin = item => text('fileRow', {file:item.source, row:item.source_row});
    const copies = row.duplicates ? ' · ' + text('duplicates', {rows:row.duplicates.map(origin).join(', ')}) : '';
    return protocol + ' · ' + origin(row) + copies;
  }
  // A second tbody keeps private node rows outside the public selection,
  // sorting, numbering and download handlers. Only a user opt-in reveals it.
  const table = $('result-table');
  const privateRows = el('tbody'), include = el('input'), caption = el('span'), scope = el('p','hint');
  const toggle = el('div', 'button-row', el('label','check-label', include, caption), scope, resultChoices.group);
  include.type = 'checkbox';
  include.id = 'show-personal-nodes';
  include.autocomplete = 'off';
  privateRows.id = 'personal-node-rows';
  include.setAttribute('aria-controls', privateRows.id);
  if (table) {
    table.parentElement.before(toggle);
    table.querySelector('thead').after(privateRows);
  }
  let latest = null;
  // Keep the signed order and row identities intact for review, exports and
  // continuation. Only sort a copy for display, using the full service total.
  function displayRows() {
    if (!sortByTime || !latest?.rows) return latest?.rows;
    const time = row => row.result === 'passed' && Number.isFinite(row.elapsed_ms) ? row.elapsed_ms : Infinity;
    return [...latest.rows].sort((a, b) => time(a) - time(b) || a.row - b.row);
  }
  const canExport = () => latest?.can_select !== false && (latest?.subscription
    ? checkingLists() && !!latest.mixed === mixed() && (mixed() || !moreFiles.value) && (latest.files || 1) === 1 + lists().length
    : !subscription() && (latest?.files || 1) === 1 + (additional().add_conf?.length || 0));
  const androidCandidate = row => row.protocol === 'trojan' && row.result === 'passed' &&
    (row.checks?.length || 1) === target.value.split(',').length;
  const canAndroid = () => latest?.rows.some(androidCandidate) && (latest.mixed
    ? mixed() && latest.can_select
    : !subscription() && canExport());
  include.addEventListener('change', () => {
    renderResultsRows();
    if (include.checked && !busy) request('status');
  });
  const running = () => ['fetching','checking','listening','stopping'].includes(current.state);
  function discard() {
    if (token && (current.client === 'android' || current.named || current.subscription
        || current.selection === 'checked_row' || current.rows?.some(r => r.source)))
      api('/api/node-port', {action:'discard', confirmation:token}).catch(() => {});
  }
  function reset() {
    clearTimeout(expired);
    discard();
    token = chosen = '';
    mixedRow = 0;
    for (const check of checks) check.checked = false;
    summary.textContent = '';
    if (!running()) current = {};
    render();
  }
  function nextService(review) {
    return text('nextService', {row:review.partial.row, index:review.partial.next_service,
      time:new Date(review.expires_at * 1000).toLocaleTimeString(lang)});
  }
  function message() {
    if (current.state === 'android_exported') return text(current.encrypted ? 'encryptedDone' : 'androidDone');
    if (current.code === 'invalid_passphrase') return text('invalidPhrase');
    if (current.state === 'android_failed') return text('androidFailed');
    if (current.state === 'exported') return text('tunDone');
    if (current.state === 'tun_failed') return text('tunFailed');
    if (current.state === 'error') {
      if (current.code === 'checkpoint_exists') return text('checkpointExists');
      if (['checkpoint_missing','checkpoint_changed','invalid_checkpoint'].includes(current.code) ||
          checkpoint.value && ['resume_changed','confirmation_used','review_expired'].includes(current.code))
        return text('checkpointInvalid');
      if (current.code === 'resume_changed' && !subscription()) return shared('changed');
      if (['subscription_changed', 'resume_changed'].includes(current.code) ||
          subscription() && ['review_changed', 'profile_changed'].includes(current.code)) return text('listsChanged');
      if (['confirmation_used', 'row_not_passed'].includes(current.code)) return text('outdated');
      if (current.code === 'duplicate_node_file') return text('repeatFile');
      if (ordered() && ['invalid_row', 'single_target_required', 'quic_last_required'].includes(current.code))
        return text('orderHint');
      if (['invalid_android_selection', 'incompatible_android_pool'].includes(current.code))
        return text('androidInvalid');
      if (['invalid_destination','route_conflict','invalid_tun_selection'].includes(current.code)) return text(multiple() ? 'groupInvalid' : 'tunInvalid');
      if (current.code === 'lan_enabled') return shared('lan');
      if (['not_installed','binary_mismatch'].includes(current.code)) return shared('core');
      if (['stale_review','review_changed','review_expired','network_changed','profile_changed'].includes(current.code))
        return shared('changed');
      if (current.code === 'cleanup_unconfirmed') return shared('unknown');
      if (mixed()) return text('mixedInvalid');
      if (subscription() || current.code?.includes('subscription')) return text('subscriptionFailed');
      return text('invalid');
    }
    if (current.state === 'checked' && current.port_check)
      return text('portFailed', {result:verdict(current.port_check)});
    if (current.state === 'listening')
      return (current.active_row ? text('orderActive', {row:current.active_row}) + ' · ' : '') +
        text('ready', {port:current.port, time:new Date(current.expires * 1000).toLocaleTimeString(lang)}) +
        (current.port_check ? ' · ' + text('portPassed', {result:verdict(current.port_check)}) : '') +
        (secret ? '' : ' ' + shared('lost'));
    if (current.state === 'fetching') return text('subscriptionFetching');
    if (current.state === 'checking') return text('checking', {
      done:current.rows?.length || 0, total:current.total
    });
    if (current.state === 'stopping' || busy) return shared('busy');
    if (!token && latest?.stale) return text('outdated');
    if (!token && latest?.interrupted)
      return text('interrupted', {done:latest.rows.length, total:latest.total}) +
        (latest.partial ? ' · ' + nextService(latest) : '');
    if (current.state === 'restored') return text('checkpointRestored');
    if (current.state === 'closed') return text('closed');
    if (current.rows?.some(row => row.result === 'target_refused' && hasStatus(row))) return text('refused');
    if (current.state === 'checked' && current.selection === 'first_reachable') return text('orderFailed');
    return '';
  }
  function tunButton(row) {
    const batch = latest.batch;
    const open = button(() => {
      if (busy || running() || latest?.batch !== batch || latest.stale || !canExport()) return;
      if (typeof showTab === 'function') showTab('gateway');
      android = null;
      tun = {batch, row};
      address.value = '';
      reset();
      tunFields.scrollIntoView({block:'nearest'});
      address.focus();
    });
    open.classList.add('chip');
    open.textContent = text('tunOpen');
    open.disabled = busy || running();
    return open;
  }
  function reviewSaved(row) {
    if (busy || running() || !latest || latest.stale) return;
    if (typeof showTab === 'function') showTab('gateway');
    tun = android = null;
    if (latest.mixed) mode.value = 'mixed_check';
    else if (latest.subscription) {
      mode.value = row ? 'subscription' : 'subscription_check';
      if (row) orderRows.value = String(row);
    } else mode.value = String(row || 0);
    reset();
    if (latest.mixed && row) mixedRow = String(row);
    panel.scrollIntoView({block:'nearest'});
    // The browser must still supply the original path and domain. A different
    // tab never learns either one from a result or from the history action.
    request(row ? 'from_row' : 'resume');
  }
  function renderResultsRows() {
    if (!table) return;
    caption.textContent = text('results');
    toggle.hidden = !latest?.rows.length;
    scope.textContent = include.checked ? text(latest?.stale ? 'outdated' : 'resultsScope') : '';
    privateRows.replaceChildren();
    privateRows.hidden = toggle.hidden || !include.checked;
    resultChoices.update(!privateRows.hidden && !token && !running() && latest?.can_select);
    if (privateRows.hidden) return;
    for (const row of displayRows()) {
      const tr = el('tr');
      for (const column of table.querySelectorAll('thead th[data-col]')) {
        const name = column.dataset.col;
        const td = el('td', '', '—');
        td.dataset.col = name;
        td.classList.toggle('col-off', column.classList.contains('col-off'));
        if (name === 'col-check') td.textContent = '';
        if (name === 'col-num') td.textContent = fmt(row.row);
        if (name === 'col-proxy') td.replaceChildren(nodeProtocol(row), ...verdictLines(row).map(line => el('div', '', line)));
        if (name === 'col-latency' && Number.isFinite(row.elapsed_ms))
          td.textContent = fmt(row.elapsed_ms) + ' ' + uiLabel('personal.ms');
        if (name === 'col-age' && row.checked_at) td.textContent = new Date(row.checked_at * 1000).toLocaleTimeString(lang);
        if (name === 'col-actions' && row.result === 'passed' && !latest.stale && latest.can_select !== false) {
          const open = button(() => reviewSaved(row.row));
          open.classList.add('chip');
          open.textContent = text('openReview');
          open.disabled = busy || running();
          td.replaceChildren(open);
          if (canExport()) td.append(tunButton(row.row));
        }
        tr.append(td);
      }
      privateRows.append(tr);
    }
  }
  function render() {
    title.textContent = text('title');
    intro.textContent = text('intro');
    const orderedPort = current.active_row && current.selection === 'first_reachable';
    intro.hidden = subscription() || ordered() || !!orderedPort;
    const listHints = mixed() ? 'mixedTarget' : checkingLists() || current.selection === 'checked_row' ? 'checkListsHint' : 'subscriptionHint';
    targetsHint.textContent = text(subscription() ? listHints : ordered() || orderedPort ? 'orderHint' : 'targetsHint');
    for (const [i, name] of [shared('path'), text('target'), shared('mode'), text('subscriptionHost'),
      text('subscriptionPin'), text('orderRows'), shared('seconds')].entries())
      captions[i].textContent = name;
    for (let row = 0; row <= 8; row++)
      mode.options[row].textContent = row ? text('serve', {row}) : text('action');
    orderMode.textContent = text('ordered');
    subscriptionMode.textContent = text('subscription');
    checkMode.textContent = text('checkLists');
    mixedMode.textContent = text('mixedCheck');
    if (mixed()) {
      if (!firstKind.isConnected) form.before(firstKind);
      firstLabel.textContent = text('firstRemote');
      firstRemote.disabled = busy || running() || (!firstRemote.checked && listCount() >= 4);
    } else firstKind.remove();
    subscriptions.hidden = !subscription();
    listHint.textContent = text(mixed() ? 'mixedHint' : 'listsHint');
    addList.textContent = text('addList');
    addFile.textContent = text('addNodeFile');
    removeList.textContent = text(mixed() ? 'removeSource' : 'removeList');
    addList.hidden = listCount() >= 4 || lists().length >= 7;
    addFile.hidden = !mixed() || lists().length >= 7;
    removeList.hidden = !lists().length;
    addList.disabled = addFile.disabled = removeList.disabled = busy || running();
    if (listFields.firstElementChild !== (lists()[0]?.group || null))
      listFields.replaceChildren(...lists().map(item => item.group));
    lists().forEach(({inputs, labels, remote}, index) => {
      inputs.forEach((input, i) => {
        input.disabled = !subscription() || busy || running();
        const field = captions[[0,3,4][i]].textContent;
        labels[i].textContent = text(mixed() ? remote ? 'remoteField' : 'localField' : 'listField',
          {index:index + 2, field});
      });
    });
    if (mixed()) captions[0].textContent = text(firstRemote.checked ? 'remoteField' : 'localField',
      {index:1, field:shared('path')});
    form.className = subscription() ? 'field-grid two' : 'button-row';
    const primaryList = subscription() && (!mixed() || firstRemote.checked);
    path.placeholder = primaryList ? '/…/source.conf' : '/…/nodes.conf';
    for (const field of fields) field.disabled = busy || running();
    for (const field of [publisher, pin, orderRows]) {
      field.parentElement.hidden = field === orderRows ? !ordered() && (!subscription() || checkingLists()) : !primaryList;
      if (field.parentElement.hidden) field.disabled = true;
    }
    const exporting = !!(tun || android);
    const choosing = !exporting && !token && !running() && latest?.can_select;
    choices.update(choosing);
    const conflict = subscription() && !mixed() && !!moreFiles.value;
    fileField.hidden = subscription() && !conflict;
    moreFiles.disabled = busy || running();
    filesLabel.textContent = text('moreFiles');
    filesHint.hidden = fileField.hidden;
    filesHint.textContent = text(conflict ? 'singleFile' : 'filesHint');
    prepareField.hidden = !localCheck();
    prepareNext.disabled = prepareField.hidden || busy || running();
    if (prepareField.hidden) prepareNext.checked = false;
    prepareLabel.textContent = text('prepareNext');
    if (!token) fileSummary.replaceChildren();
    fileSummary.hidden = !fileSummary.childElementCount;
    androidOpen.hidden = exporting || !!token || running() || !latest || latest.stale || !canAndroid();
    androidOpen.textContent = text('androidOpen');
    androidOpen.disabled = busy;
    if (!android) androidFields.remove();
    else if (!androidFields.isConnected) approval.before(androidFields);
    androidLabel.textContent = text('androidRows');
    encryptLabel.textContent = text('encryptPool');
    encryptPool.disabled = busy || running();
    androidHint.textContent = text(protectedPool() ? 'encryptedHint' : 'androidHint');
    androidReview.textContent = text('androidReview');
    androidClose.textContent = t('common.cancel');
    androidClose.hidden = androidReview.hidden = !!token;
    androidRows.disabled = androidReview.disabled = androidClose.disabled = busy || running();
    if (!tun) tunFields.remove();
    else if (!tunFields.isConnected) approval.before(tunFields);
    mode.parentElement.hidden = exporting;
    seconds.parentElement.hidden = exporting || mode.value === '0' && !choosing;
    if (mode.value === '0' && !choosing && !seconds.validity.valid) seconds.value = '600';
    if (checkingLists() || mode.value === '0') captions[6].textContent = text('laterLifetime');
    tunTitle.textContent = tun ? text('tunRow', {row:tun.row}) : '';
    scopeHint.textContent = text(multiple() ? 'groupScope' : 'tunScope');
    addressLabel.textContent = text(multiple() ? 'groupAddress' : 'tunAddress');
    platformLabel.textContent = text('tunPlatform');
    previewTun.textContent = text('tunReview');
    closeTun.textContent = t('common.cancel');
    closeTun.hidden = previewTun.hidden = !!token;
    address.disabled = platform.disabled = previewTun.disabled = closeTun.disabled = busy || running();
    if (!canExport()) previewTun.disabled = true;
    if (!canAndroid()) androidReview.disabled = true;
    routeText.textContent = text(android ? 'androidScope' : multiple() ? 'groupRoute' : 'tunRoute');
    keyText.textContent = text(android && mixed() && !protectedPool() ? 'poolCredentials' : 'tunCredentials');
    if (token && protectedPool() && exportConsent()) {
      if (!protection.isConnected) extra.after(protection);
      encryptionText.textContent = text('encryptedConsent');
      phraseLabel.textContent = text('newPhrase');
      repeatLabel.textContent = text('repeatPhrase');
    } else {
      clearPhrase();
      protection.remove();
    }
    extra.hidden = !exportConsent();
    review.hidden = refresh.hidden = exporting;
    review.textContent = text(mixed() ? 'reviewSources' : subscription() ? 'subscriptionReview' : 'review');
    review.disabled = busy || running() || conflict ||
      (mixed() && (!listCount() || listCount() === lists().length + 1));
    checkpointFields.hidden = exporting || (mode.value !== '0' && !checkingLists());
    checkpoint.disabled = checkpointFields.hidden || busy || running();
    checkpointLabel.textContent = text('checkpointName');
    checkpointHint.textContent = text('checkpointHint');
    restore.textContent = text('checkpointRestore');
    restore.disabled = review.disabled || !checkpoint.value;
    if (!checkpointFields.hidden && checkpoint.value) review.textContent = text('checkpointSave');
    refresh.textContent = shared('refresh');
    refresh.disabled = busy;
    stop.textContent = ['checking','fetching'].includes(current.state) ? t('common.cancel') : shared('stop');
    retry.textContent = text('retry');
    retry.hidden = exporting || running() || !latest?.resume || Boolean(token);
    retry.disabled = busy;
    erase.textContent = text('clear');
    erase.hidden = exporting || !latest || running() || Boolean(token);
    erase.disabled = busy;
    stop.hidden = !running();
    stop.disabled = current.state === 'stopping' || busy;
    approval.hidden = !token;
    subscriptionSummary.hidden = !token || !current.subscription;
    subscriptionSummary.textContent = '';
    if (!subscriptionSummary.hidden) {
      const scope = [text('listGets', {count:current.direct_gets,
        time:new Date(current.expires_at * 1000).toLocaleTimeString(lang)})];
      if (current.pool_rows) scope.push(text('poolOrder', {filename:current.filename, order:current.pool_rows.join(' → ')}));
      else if (current.check_only || current.route) scope.push(text('checksOnly'));
      else scope.push(text(!current.mixed && current.direct_gets === 1 ? 'subscriptionScope' : 'listPort', {
        host:publisher.value, pin:pin.value, order:current.mixed ? current.selected_check.row : orderRows.value.split(',').join(' → '),
        seconds:seconds.value
      }));
      if (current.completed?.length) scope.push(completedRows(current.completed));
      if (current.selected_check) scope.push(text('listPassed', {row:current.selected_check.row}));
      subscriptionSummary.textContent = scope.join(' · ');
    }
    orderSummary.hidden = !token || current.selection !== 'first_reachable';
    orderSummary.textContent = orderSummary.hidden ? '' : text('orderReview', {
      order:current.rows.map(r => r.row).join(' → '), count:current.max_tcp_checks, seconds:current.seconds
    });
    const several = current.direct_gets > 1;
    const poolDownload = protectedPool() ? 'encryptedDownload' : 'androidDownload';
    if (current.subscription && current.fetch_only) {
      agreement.textContent = text(several ? 'listsConsent' : 'subscriptionConsent');
      run.textContent = text(several ? 'listsFetch' : 'subscriptionFetch');
    } else if (current.subscription && exporting) {
      agreement.textContent = text('listsCheckConsent');
      run.textContent = text(android ? poolDownload : 'tunDownload');
    } else if (current.subscription) {
      agreement.textContent = text(current.check_only ? 'listsCheckConsent' :
        several || multiple() ? 'listsPortConsent' : 'subscriptionPortConsent');
      run.textContent = text(current.check_only ? 'listsCheck' : 'subscriptionOpen');
    } else {
      agreement.textContent = text(multiple() ? 'groupConfirm' : 'confirm');
      run.textContent = android ? text(poolDownload) : tun ? text('tunDownload') : mode.selectedOptions[0].textContent;
    }
    cancel.textContent = t('common.cancel');
    for (const check of checks) check.disabled = busy;
    updateApproval();
    cancel.disabled = busy;
    reveal.hidden = !secret || current.state !== 'listening';
    reveal.textContent = shared(visible ? 'hide' : 'show');
    password.textContent = !reveal.hidden && visible ? secret : '';
    status.textContent = message();
    renderResultsRows();
    output.replaceChildren();
    const rows = current.untried
      ? current.rows.concat(current.untried.map(r => ({...r, result:'skipped'})))
      : token || running() ? current.rows : displayRows();
    if (!rows?.length) return;
    const table = el('table', 'imp-table'), body = el('tbody');
    table.append(el('thead', '', el('tr','', ...[uiLabel('family.rows'), t('filter.protocol'),
      uiLabel('personal.status'), uiLabel('personal.latency')].map(x => el('th', '', x)))), body);
    for (const row of rows) {
      const result = row.result ? verdictLines(row).map(line => el('div', '', line)) : ['—'];
      const latency = Number.isFinite(row.elapsed_ms) ? fmt(row.elapsed_ms) + ' ' + uiLabel('personal.ms') : '—';
      const tr = el('tr', '', el('td', '', row.row), el('td', '', nodeProtocol(row)),
        el('td', '', ...result), el('td', '', latency));
      if (!exporting && !token && !running() && row.result === 'passed' && latest && !latest.stale && canExport())
        tr.lastElementChild.append(' ', tunButton(row.row));
      if (choosing && row.result === 'passed') {
        const open = button(() => reviewSaved(row.row));
        open.textContent = text('openReview');
        open.disabled = busy;
        tr.lastElementChild.append(' ', open);
      }
      body.append(tr);
    }
    output.append(table);
  }
  const selectionKey = value => JSON.stringify([value, checkpoint.value]);
  async function request(action, restoring = false) {
    if (busy) return;
    if (moreFiles.value && subscription() && !mixed() && ['subscription_preview','from_row','resume'].includes(action)) return;
    if (action === 'tun_preview' && !canExport()) return;
    const selected = selection(), selectedKey = selectionKey(selected);
    const body = {action};
    if (action === 'android_preview' || action === 'tun_preview') {
      if ((action === 'android_preview' ? !android || !canAndroid() : !tun) || running()
          || ![path, target, android ? androidRows : address].every(f => f.reportValidity())
          || subscription() && (![publisher, pin].every(f => f.reportValidity())
            || !lists().every(list => list.inputs.every(f => f.reportValidity())))) return;
      Object.assign(body, selected);
    } else if (['preview','subscription_preview','from_row','resume'].includes(action)) {
      if (running() || !fields.every(f => f.reportValidity())
          || subscription() && !lists().every(list => list.inputs.every(f => f.reportValidity()))) return;
      Object.assign(body, selected);
      if (action === 'from_row' && verifyPort) body.verify_port = true;
      if (action === 'from_row' || action === 'resume') body.batch = latest.batch;
      else if (!checkpointFields.hidden && checkpoint.value)
        body[restoring ? 'resume' : 'checkpoint'] = checkpoint.value;
    } else if (action === 'clear') {
      if (!latest || running()) return;
      body.batch = latest.batch;
    } else if (['apply', 'subscription_fetch', 'subscription_open', 'subscription_check', 'tun_download', 'android_download'].includes(action)) {
      if (!token || !approved() || chosen !== selectedKey) return;
      if (current.subscription) body.confirm_credentials = true;
      if (action === 'android_download') {
        Object.assign(body, {confirm_device_pool:true, confirm_credentials:true});
        if (protectedPool()) Object.assign(body, {confirm_encryption:true, passphrase:phrase.value});
      }
      if (action === 'tun_download') Object.assign(body, {confirm_route:true, confirm_credentials:true});
      Object.assign(body, {confirmation:token, confirm:true});
    } else if (action === 'status' && claim) body.claim = claim;
    else if (action === 'stop') body.session = current.session;
    if (action === 'status' && current.state !== 'fetching') { discard(); tun = android = null; }
    busy = true;
    clearTimeout(poll);
    clearTimeout(expired);
    if (action === 'stop') { visible = false; secret = ''; }
    if (['from_row', 'preview', 'subscription_preview', 'resume', 'clear'].includes(action)) verifyPort = false;
    token = '';
    for (const check of checks) check.checked = false;
    render();
    try {
      const response = api('/api/node-port', body);
      delete body.passphrase;
      const result = await response;
      if (['tun_download','android_download'].includes(action) && result.ok) {
        const mobile = action === 'android_download';
        if (!(mobile ? android : tun) || chosen !== selectionKey(selection()) ||
            result.state !== (mobile ? 'android_exported' : 'exported')) throw new Error();
        const encrypted = mobile && protectedPool();
        let data = result.profile;
        if (encrypted) {
          if (result.encrypted !== true || 'profile' in result || !result.profile_base64) throw new Error();
          const binary = atob(result.profile_base64);
          if (!binary.startsWith('PWBPOOL\x01')) throw new Error();
          data = Uint8Array.from(binary, c => c.charCodeAt(0));
        } else if (result.encrypted || result.profile_base64 || !data) throw new Error();
        const file = new Blob([data], {type:'application/octet-stream'});
        delete result.profile;
        delete result.profile_base64;
        const link = el('a');
        link.download = encrypted ? 'pool.pwb' : mobile ? 'pool.txt' : 'personal-node.yaml';
        link.href = URL.createObjectURL(file);
        try { link.click(); } finally { URL.revokeObjectURL(link.href); }
        tun = android = null;
        androidRows.value = address.value = '';
      }
      if (action === 'clear' && result.ok) {
        latest = null;
        include.checked = false;
      }
      if (action === 'status' || action === 'apply' || action === 'subscription_open' || action === 'subscription_check'
          || (action === 'android_download' && selected.sources) || result.state === 'checked'
          || result.state === 'restored' || (action === 'tun_download' && latest?.subscription)
          || (latest?.named && ['android_download','tun_download'].includes(action))) {
        const snapshot = await api('/api/node-port', {action:'results'});
        latest = snapshot.results || null;
        if (action === 'android_download' && latest?.stale) android = null;
        if (action === 'tun_download' && latest?.stale) tun = null;
      }
      if (result.state === 'preview') {
        const wrongPool = android && (result.client !== 'android' || result.encrypted !== protectedPool()
          || result.filename !== (protectedPool() ? 'pool.pwb' : 'pool.txt'));
        const guarded = android || result.subscription || result.named || result.selection === 'checked_row' || selected.prepare_next;
        if (wrongPool || result.prepare_next !== selected.prepare_next || (guarded && selectedKey !== selectionKey(selection()))
            || (result.subscription && !result.fetch_only && chosen !== selectedKey)) {
          api('/api/node-port', {action:'discard', confirmation:result.confirmation}).catch(() => {});
          current = {state:'error', code:'stale_review'};
          claim = chosen = '';
          return;
        }
        claim = '';
        chosen = selectedKey;
        token = result.confirmation;
        delete result.confirmation;
        const routes = result.route?.split(',');
        const services = selected.target.split(',').map((name, n) =>
          name + ':443' + (routes ? ' → ' + routes[n] : ''));
        if (result.mixed) {
          for (const [file, host, digest] of selected.sources)
            fileSummary.append(el('li', '', el('bdi', '', file), host ? ' · ' + host + ' · SHA-256 ' + digest : ' · ' + text('localSource')));
        } else if (result.subscription && (result.check_only || result.route || selected.add_subscription)) {
          const sources = [[selected.path, selected.subscription_host, selected.fetch_sha256], ...(selected.add_subscription || [])];
          for (const [file, host, digest] of sources)
            fileSummary.append(el('li', '', el('bdi', '', file), ' · ' + host + ' · SHA-256 ' + digest));
        } else if (selected.add_conf) {
          for (const name of [selected.path, ...selected.add_conf])
            fileSummary.append(el('li', '', el('bdi', '', name)));
        } else services.unshift(selected.path);
        summary.textContent = [...services, 'Mihomo ' + result.core].join(' · ');
        if (result.route) summary.textContent += ' · TCP 443 · ' + result.platform;
        if (result.requests && result.selection !== 'first_reachable') summary.textContent += ' · ' + text('requests', {count:result.requests});
        if (result.prepare_next) summary.textContent += ' · ' + text('prepareSummary');
        if (result.selection === 'checked_row' && !result.subscription)
          summary.textContent += ' · ' + text('listPassed', {row:result.selected_check.row}) + ' · ' +
            text('listPort', {order:result.selected_check.row, seconds:result.seconds});
        if (result.verify_port)
          summary.textContent += ' · ' + text('portReview', {host:selected.target.split(',')[0]});
        if (result.partial) summary.textContent += ' · ' + nextService(result);
        if (result.named && !result.subscription) {
          if (result.completed?.length) summary.textContent += ' · ' + completedRows(result.completed);
          summary.textContent += ' · ' + text('checkpointDeadline', {time:new Date(result.expires_at * 1000).toLocaleTimeString(lang)});
        }
        expired = setTimeout(reset, result.expires_at ? Math.min(60000, result.expires_at * 1000 - Date.now()) : 60000);
      } else {
        summary.textContent = '';
        if (result.state !== 'fetching') chosen = '';
        if (result.session !== current.session || result.state !== 'listening') {
          visible = false;
          secret = '';
        }
        if (result.active_row) {
          mode.value = result.mixed ? 'mixed_check' : result.subscription ? 'subscription' :
            result.selection === 'checked_row' ? String(result.active_row) : 'ordered';
          orderRows.value = result.rows.concat(result.untried).map(r => r.row).join(',');
          seconds.value = String(result.seconds);
        }
        if (result.claim) {
          claim = result.claim;
          delete result.claim;
        }
        if (result.password) {
          secret = result.password;
          delete result.password;
          claim = '';
        }
        if (!result.session) claim = '';
      }
      current = result;
    } catch {
      visible = false;
      claim = secret = '';
      current = {state:'error', code:'cleanup_unconfirmed'};
    } finally {
      busy = false;
      render();
      if (running()) poll = setTimeout(() => request('status'), current.state === 'listening' ? 2000 : 500);
    }
  }
  for (const check of checks) check.addEventListener('change', render);
  document.addEventListener('pwb:language', render);
  document.addEventListener('visibilitychange', () => {
    if (document.hidden) { visible = false; clearPhrase(); render(); }
  });
  document.addEventListener('pwb:tab', () => { if (protection.isConnected) reset(); });
  window.addEventListener('pagehide', () => {
    clearTimeout(poll);
    clearTimeout(expired);
    discard();
    token = chosen = claim = secret = '';
    mixedRow = mixedLists.length = remoteLists.length = 0;
    firstRemote.checked = sortByTime = verifyPort = false;
    listFields.replaceChildren();
    checkpoint.value = publisher.value = pin.value = path.value = moreFiles.value = target.value = '';
    fileSummary.replaceChildren();
    summary.textContent = subscriptionSummary.textContent = '';
    approval.hidden = true;
    current = {};
    tun = android = null;
    clearPhrase();
    androidRows.value = orderRows.value = address.value = '';
    visible = false;
    latest = null;
    include.checked = false;
    renderResultsRows();
    password.textContent = '';
  });
  window.addEventListener('pageshow', event => { if (event.persisted) request('status'); });
  render();
  request('status');
})();
