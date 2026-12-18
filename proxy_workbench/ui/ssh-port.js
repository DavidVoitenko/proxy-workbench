// Only the owner Desktop injects this panel. SSH key files stay on disk.
(() => {
  'use strict';
  const page = $('page-gateway');
  if (!page || $('ssh-port')) return;
  const label = (key, values) => uiLabel('sshPort.' + key, values);
  const shared = key => uiLabel('wireguardPort.' + key);
  function node(tag, cls = '') {
    const el = document.createElement(tag);
    el.className = cls;
    return el;
  }
  function button(action, primary = false) {
    const el = node('button', primary ? 'button primary' : 'button light');
    el.type = 'button';
    el.addEventListener('click', action);
    return el;
  }
  const panel = node('section', 'card'), title = node('h2'), intro = node('p', 'hint');
  panel.id = 'ssh-port';
  const controls = node('div', 'button-row'), load = button(() => request('list'));
  const savedHint = node('p', 'hint'), savedList = node('div'), warning = node('p', 'hint');
  savedList.id = 'ssh-saved-profiles';
  warning.setAttribute('role', 'alert');
  const field = node('label'), caption = node('span', 'hint'), select = node('select');
  select.id = 'ssh-port-profile';
  field.append(caption, select);
  const preview = button(() => request(personal ? 'save-preview' : 'preview'), true), refresh = button(() => request('status'));
  const stop = button(() => request('stop')), reveal = button(() => { visible = !visible; render(); });
  const verify = button(() => request('check')), result = node('p', 'hint');
  result.setAttribute('role', 'status');
  const password = node('code'), status = node('p', 'hint');
  status.setAttribute('role', 'status');
  controls.append(load, field, preview, refresh, stop, reveal, password);

  const option = node('label', 'check-label'), onOpen = node('input'), optionText = node('span');
  onOpen.id = 'ssh-check-on-open';
  onOpen.type = 'checkbox';
  onOpen.autocomplete = 'off';
  option.append(onOpen, optionText);
  const selected = new Set(), batchControls = node('div', 'button-row'), batchHint = node('p', 'hint');
  const limit = node('label'), limitText = node('span'), deadline = node('input');
  deadline.id = 'ssh-batch-deadline';
  deadline.type = 'number';
  deadline.min = '1';
  deadline.max = '180';
  deadline.value = '60';
  deadline.addEventListener('input', updateSelection);
  limit.append(limitText, deadline);
  const modeField = node('label'), modeText = node('span'), mode = node('select');
  mode.id = 'ssh-batch-mode';
  mode.autocomplete = 'off';
  const modes = ['', 'checkpoint', 'resume'].map(value => new Option('', value));
  mode.append(...modes);
  mode.addEventListener('change', updateSelection);
  modeField.append(modeText, mode);
  const nameField = node('label'), nameText = node('span'), batchName = node('input');
  batchName.id = 'ssh-batch-name';
  batchName.autocomplete = 'off';
  batchName.spellcheck = false;
  batchName.addEventListener('input', updateSelection);
  nameField.append(nameText, batchName);
  const quoteField = node('label'), quoteText = node('span'), quote = node('input');
  quote.id = 'ssh-batch-quote';
  quote.type = 'file';
  quote.accept = '.json,application/json';
  quote.autocomplete = 'off';
  quoteField.append(quoteText, quote);
  const clearQuote = button(() => { quote.value = ''; quoteChanged(); });
  const quoteHint = node('p', 'hint');
  quoteHint.id = 'ssh-quote-hint';
  quote.setAttribute('aria-describedby', quoteHint.id);
  quote.addEventListener('change', quoteChanged);
  function quoteChanged() {
    dismiss();
    if (batch?.code === 'incomplete_quote') batch = null;
    note = '';
    render();
  }
  const progressHint = node('p', 'hint'), order = node('p', 'hint');
  progressHint.id = 'ssh-batch-hint';
  batchName.setAttribute('aria-describedby', progressHint.id);
  const batchReview = button(() => request('batch-preview')), batchStop = button(() => request('batch-stop'));
  batchReview.id = 'ssh-batch-review';
  batchStop.id = 'ssh-batch-stop';
  batchControls.append(limit, modeField, nameField, quoteField, clearQuote, batchReview, batchStop);
  const batchReport = node('div'), batchFacts = node('div');
  batchReport.id = 'ssh-batch-report';
  batchReport.setAttribute('role', 'status');
  const retries = new Set(), retryReview = button(() => request('batch-retry-preview'));
  retryReview.id = 'ssh-batch-retry';
  let batch, retrySession;
  const running = () => batch?.state === 'running' || batch?.state === 'stopping';
  const dialog = node('dialog'), heading = node('h2'), scope = node('p');
  heading.id = 'ssh-port-review';
  dialog.setAttribute('aria-labelledby', heading.id);
  const change = node('p', 'hint');
  dialog.append(heading, change);
  const facts = ['server', 'service', 'key'].map(key => {
    const caption = node('p', 'hint'), value = node('code', 'catalog-sample');
    dialog.append(caption, value);
    return {key, caption, value};
  });
  const approval = node('label', 'check-label'), check = node('input'), consent = node('span');
  check.type = 'checkbox';
  check.addEventListener('change', render);
  approval.append(check, consent);
  const actions = node('div', 'button-row'), cancel = button(dismiss), start = button(() => request(review?.profiles ? 'batch-apply' : 'apply'), true);
  actions.append(cancel, start);
  dialog.append(batchFacts, scope, approval, actions);
  panel.append(title, intro, savedHint, warning, option, batchHint, savedList, batchControls,
    quoteHint, progressHint, order, batchReport, controls, status, verify, result, dialog);

  let personal = false, saved = [], storageError = false, reload = false;
  function place() {
    // Share one review, listener and temporary password across both entry points.
    personal = Boolean($('personal-proxies') && currentTab === 'sources');
    if (personal) $('personal-proxies').after(panel);
    else if ($('gateway-traffic')) $('gateway-traffic').before(panel);
    else page.append(panel);
  }
  place();

  let windows = false, busy = false, note = '', review, active, poll, expiry, secret = '', visible = false, epoch = 0;
  const lan = () => Boolean(state?.gateway?.lan);
  function dismiss() {
    clearTimeout(expiry);
    review = null;
    batchFacts.replaceChildren();
    check.checked = onOpen.checked = false;
    if (dialog.open) dialog.close();
    for (const fact of facts) fact.value.textContent = '';
    heading.textContent = scope.textContent = '';
  }
  function forget() {
    active = null;
    secret = password.textContent = '';
    visible = false;
  }
  function measurement(row) {
    if (!row) return '';
    if (row.result === 'checking') return uiLabel('notice.checking');
    const key = {
      connect_timeout: 'sshPort.connectTimeout', passed: 'attempt.state.passed', blocked: 'personal.blocked', timeout: 'personal.timedOut',
      target_unavailable: 'personal.targetUnavailable', auth_failed: 'personal.wrongLoginOrPassword',
      tls: 'attempt.kind.tls', size_rule: 'attempt.kind.size_rule'
    }[row.result] || 'personal.checkFailed';
    return [uiLabel('personal.myProxies'), 'HTTPS GET /', uiLabel(key),
      row.status && 'HTTP ' + row.status, row.ms + ' ' + uiLabel('personal.ms'),
      row.bytes + ' ' + uiLabel('traffic.bytes'), new Date(row.checked_at * 1000).toLocaleString()
    ].filter(Boolean).join(' · ');
  }
  const earlier = row => label('progressEarlier', {
    time: new Date(row.checked_at * 1000).toLocaleString(document.documentElement.lang || undefined)
  });
  function retryProfiles() {
    return (batch?.retryable || []).filter(name => retries.has(name));
  }
  function updateRetry() {
    const count = retryProfiles().length;
    retryReview.textContent = label('retryReview', {count});
    retryReview.disabled = Boolean(busy || running() || active || lan() || !count);
  }
  function matchesSelection(row) {
    if (row.retry_session) {
      const names = retryProfiles();
      return batch?.session === row.retry_session && names.length > 0 && names.length === row.profiles.length &&
        row.profiles.every((r, i) => r.profile === names[i]);
    }
    const names = [...selected];
    return Boolean(row.monthly_cost) === Boolean(quote.files.length) &&
      row.deadline === Number(deadline.value) && row.profiles.length === names.length &&
      row.profiles.every((r, i) => r.profile === names[i]) &&
      row.checkpoint === (mode.value === 'checkpoint' ? batchName.value : undefined) &&
      row.resume === (mode.value === 'resume' ? batchName.value : undefined);
  }
  function updateSelection() {
    nameField.hidden = progressHint.hidden = batchControls.hidden || running() || !mode.value;
    order.hidden = progressHint.hidden || !selected.size;
    order.textContent = order.hidden ? '' : label('progressOrder', {order: [...selected].join(' → ')});
    batchReview.textContent = label('batchReview', {count: selected.size});
    const seconds = Number(deadline.value);
    batchReview.disabled = busy || running() || active || lan() || selected.size < 2 || selected.size > 8 ||
      (mode.value && !/^[a-z][a-z0-9_-]{0,31}$/.test(batchName.value)) ||
      !Number.isInteger(seconds) || seconds < 1 || seconds > 180;
  }
  function reviewSaved(name, action) {
    select.replaceChildren(new Option(name, name));
    request(action);
  }
  function renderBatch() {
    const live = running();
    batchHint.hidden = !personal || lan() || saved.length < 2 || live;
    batchHint.textContent = label('batchHint');
    batchControls.hidden = lan() || (!live && (!personal || saved.length < 2));
    limit.hidden = modeField.hidden = batchReview.hidden = quoteField.hidden = live;
    clearQuote.hidden = live || !quote.files.length;
    quoteHint.hidden = batchControls.hidden || live;
    quoteText.textContent = label('quoteFile');
    quoteHint.textContent = label('quoteHint');
    clearQuote.textContent = label('quoteClear');
    quote.disabled = clearQuote.disabled = Boolean(busy || live || active);
    modeText.textContent = label('progressMode');
    modes[0].textContent = label('progressOff');
    modes[1].textContent = label('progressSave');
    modes[2].textContent = label('progressResume');
    nameText.textContent = label('progressName');
    progressHint.textContent = label('progressHint');
    limitText.textContent = label('batchDeadline');
    mode.disabled = batchName.disabled = deadline.disabled = Boolean(busy || live || active);
    updateSelection();
    batchStop.hidden = !live;
    batchStop.disabled = busy || batch?.state === 'stopping';
    batchStop.textContent = label('batchStop');
    batchReport.replaceChildren();
    if (retrySession !== batch?.session) {
      retries.clear();
      retrySession = batch?.session;
    }
    batchReport.hidden = (!personal && !live) || lan() || !batch;
    if (batchReport.hidden) return;
    if (batch.code === 'incomplete_quote') {
      showQuote(batchReport, batch.monthly_cost);
      return;
    }
    const {state, results, total} = batch;
    const heading = node('p');
    const key = {running: 'batchRunning', stopping: 'batchStopping', refused: 'batchRefused', finished: 'batchFinished'};
    heading.textContent = label(key[state], {total, done: results.length, passed: results.filter(r => ['passed', 'previously_passed'].includes(r.result)).length});
    batchReport.append(heading);
    if (!personal) return;
    if (batch.checkpoint || batch.resume) {
      const info = node('p', 'hint');
      const message = batch.code === 'ssh_storage' ? 'progressStorage' :
        batch.code === 'cleanup_unconfirmed' ? 'batchCleanup' : !live && batch.resumable ? 'progressReady' : '';
      info.textContent = [label('progressName'), batch.checkpoint || batch.resume, message && label(message)].filter(Boolean).join(' · ');
      batchReport.append(info);
    }
    const allowRetry = state === 'finished' && batch.retryable?.length &&
      results.every(row => saved.some(item => item.profile === row.profile && !item.changed));
    if (allowRetry) {
      const hint = node('p', 'hint');
      hint.textContent = label('retryHint');
      batchReport.append(hint);
    }
    for (const row of results) {
      const line = node('p', 'hint');
      const issue = {cleanup_unconfirmed: 'batchCleanup', deadline: 'batchDeadlineReached',
        cancelled: 'batchCancelled', not_started: 'batchNotStarted', review_changed: 'changed',
        ssh_storage: 'storage', ssh_unavailable: 'failed'}[row.result];
      const detail = row.result === 'previously_passed' ? earlier(row) : issue ? label(issue) :
        row.checked_at ? measurement(row) : label(windows ? 'windowsInvalid' : 'invalid');
      line.textContent = [row.profile, detail, row.checked_at && !issue ? '' : row.result, row.cause].filter(Boolean).join(' · ');
      if (batch.retried?.length && !batch.retried.includes(row.profile) && row.result !== 'previously_passed') {
        line.append(' · ' + label('retryEarlier'));
      }
      if (allowRetry && batch.retryable.includes(row.profile)) {
        const choice = node('label', 'check-label'), choose = node('input');
        choose.type = 'checkbox';
        choose.value = row.profile;
        choose.checked = retries.has(row.profile);
        choose.disabled = Boolean(busy || active);
        choose.addEventListener('change', () => {
          if (choose.checked) retries.add(row.profile);
          else retries.delete(row.profile);
          updateRetry();
        });
        choice.append(choose, label('retrySelect', row));
        line.append(' ', choice);
      }
      if (state === 'finished' && batch.connectable?.includes(row.profile)) {
        const connect = button(() => reviewSaved(row.profile, 'batch-connect-preview'));
        connect.textContent = label('batchConnect', row);
        connect.disabled = Boolean(busy || active || !saved.some(r => r.profile === row.profile && !r.changed));
        line.append(' ', connect);
      }
      batchReport.append(line);
    }
    if (allowRetry) {
      updateRetry();
      batchReport.append(retryReview);
    }
  }
  function showQuote(container, cost) {
    const heading = node('p');
    heading.textContent = label(cost.complete ? 'quoteTitle' : 'quoteIncomplete');
    container.append(heading);
    for (const item of cost.items) {
      const title = node('strong'), detail = node('p', 'hint');
      title.textContent = [item.provider, item.profiles.join(', '), item.count + ' × VPS',
        item.monthly_total === null ? '—' : item.monthly_total + ' ' + item.currency].join(' · ');
      if (item.missing.length) {
        detail.textContent = label('quoteMissing', {fields: item.missing.join(', ')});
      } else {
        detail.textContent = [
          label('quoteUnit', {...item.per_vps, currency: item.currency}),
          item.monthly && label('quoteMonthly', item),
          item.hourly && label('quoteHourly', item),
          label('quoteUsage', item),
          item.extra_per_gb && label('quoteOverage', item)
        ].filter(Boolean).join(' · ');
      }
      container.append(title, detail);
    }
    const total = node('p');
    total.textContent = label('quoteTotal', {count: cost.count, totals: Object.entries(cost.monthly_by_currency)
      .map(([currency, amount]) => (amount ?? '—') + ' ' + currency).join(' · ')});
    container.append(total);
  }
  function renderReview() {
    const many = Boolean(review.profiles);
    heading.textContent = many ? label(review.retry_session ? 'retryHeading' : 'batchHeading', {count: review.profiles.length}) : label('heading', review);
    change.hidden = !review.changed;
    change.textContent = review.changed ? label('changed') : '';
    batchFacts.replaceChildren();
    for (const {caption, value} of facts) caption.hidden = value.hidden = many;
    if (many) {
      const lifetime = new Intl.NumberFormat(document.documentElement.lang || undefined, {style: 'unit', unit: 'second'});
      for (const row of review.profiles) {
        const name = node('strong'), detail = node('pre', 'catalog-sample');
        name.textContent = [row.profile, row.action === 'previously_passed' ? earlier(row) :
          row.action === 'check' ? label('progressPending') : ''].filter(Boolean).join(' · ');
        detail.textContent = [row.user + '@' + row.server + ':' + row.ssh_port + ' · ' + lifetime.format(row.seconds),
          row.allow, 'Ed25519 · ' + row.fingerprint, row.estimate && label('batchEstimate', row.estimate)].filter(Boolean).join('\n');
        batchFacts.append(name, detail);
      }
      if (review.monthly_cost) showQuote(batchFacts, review.monthly_cost);
      const progress = review.resume || review.checkpoint;
      scope.textContent = [progress && label(review.resume ? 'progressResume' : 'progressSave'), progress,
        label(review.resume && !review.retry_session ? 'progressScope' : 'batchScope', {seconds: review.deadline})].filter(Boolean).join(' · ');
    } else {
      const values = [review.user + '@' + review.server + ':' + review.ssh_port, review.allow, review.fingerprint];
      facts.forEach(({caption, value, key}, index) => {
        caption.textContent = label(key);
        value.textContent = values[index];
      });
      if (review.receipt) {
        const receipt = review.receipt, summary = node('p', 'hint');
        const time = new Date(receipt.checked_at * 1000).toLocaleString(document.documentElement.lang || undefined);
        summary.textContent = [receipt.name, receipt.result === 'previously_passed' ? earlier(receipt) :
          label('batchReceipt', {time}),
          receipt.estimate && label('batchEstimate', receipt.estimate)].filter(Boolean).join(' · ');
        batchFacts.append(summary);
      }
      scope.textContent = [label('scope', review), review.check_https && label('checkOnOpen')].filter(Boolean).join(' ');
    }
    consent.textContent = label(many ? 'batchApprove' : 'approve') +
      (review.monthly_cost ? ' ' + label('quoteApprove') : '');
    start.disabled = !check.checked || busy || lan();
    start.textContent = many ? label('batchStart') : [label('start'), review.saving && !review.receipt && label('save')].filter(Boolean).join(' · ');
    cancel.textContent = uiLabel('hostVpn.cancel');
  }
  function render() {
    title.textContent = label(personal ? 'savedTitle' : 'title');
    savedHint.hidden = savedList.hidden = !personal;
    savedHint.textContent = personal ? label('savedHint') : '';
    warning.hidden = !storageError;
    warning.textContent = storageError ? label('storage') : '';
    option.hidden = Boolean(active || (!select.value && !(personal && saved.length)));
    onOpen.disabled = Boolean(busy || running() || active || lan());
    optionText.textContent = label('checkOnOpen');
    renderBatch();
    savedList.replaceChildren();
    if (personal && !lan()) for (const row of saved) {
      const group = node('div', 'button-row'), name = node('strong'), detail = node('span', 'hint');
      name.textContent = row.profile;
      const isOpen = active?.profile === row.profile && active.saved;
      // A previous pass belongs to the closed session, even on a reconnect
      // to the very same profile. Show only live measurements while open.
      const https = isOpen ? active.https : row.https;
      const outcome = https && !isOpen ? label('lastCheck') + ' · ' + measurement(https) : measurement(https);
      detail.textContent = [isOpen ? 'SOCKS5 · 127.0.0.1:' + active.port : label('closed'),
        row.changed ? label('changed') : outcome || uiLabel('personal.unchecked')].join(' · ');
      const connect = button(() => reviewSaved(row.profile, 'save-preview'));
      const remove = button(() => {
        if (window.confirm(label('forget') + ' · ' + row.profile + '?')) request('forget', row.profile);
      });
      connect.textContent = label('preview');
      remove.textContent = label('forget');
      connect.disabled = remove.disabled = Boolean(busy || running() || active);
      if (saved.length >= 2) {
        const choose = node('input');
        choose.type = 'checkbox';
        choose.checked = selected.has(row.profile);
        choose.disabled = connect.disabled || row.changed || (!choose.checked && selected.size >= 8);
        choose.value = row.profile;
        choose.setAttribute('aria-label', label('batchSelect', row));
        choose.addEventListener('change', () => {
          if (choose.checked) selected.add(row.profile);
          else selected.delete(row.profile);
          if (selected.size === 8 || selected.size === 7) render();
          else updateSelection();
        });
        const choice = node('label', 'check-label');
        choice.append(choose, name);
        group.append(choice);
      } else group.append(name);
      group.append(detail, connect, remove);
      savedList.append(group);
    }
    intro.textContent = label(windows ? 'windowsIntro' : 'intro');
    load.textContent = label('load');
    caption.textContent = label('profile');
    preview.textContent = label('preview');
    refresh.textContent = shared('refresh');
    stop.textContent = shared('stop');
    reveal.textContent = shared(visible ? 'hide' : 'show');
    password.textContent = visible && active ? secret : '';
    load.hidden = Boolean(active);
    field.hidden = preview.hidden = Boolean(active || !select.value);
    load.disabled = select.disabled = preview.disabled = Boolean(busy || running() || active || lan());
    refresh.disabled = stop.disabled = busy;
    stop.hidden = !active;
    reveal.hidden = !active || !secret;
    verify.hidden = !active;
    verify.disabled = busy || !active || lan() || active.https?.result === 'checking';
    verify.textContent = uiLabel('notice.checkNow') + ' · HTTPS GET / → 200';
    result.textContent = measurement(active?.https);
    result.hidden = !result.textContent;
    if (active) {
      const time = new Date(active.expires * 1000).toLocaleString();
      const connection = active.https?.result === 'passed'
        ? [active.profile, 'SOCKS5', '127.0.0.1:' + active.port, 'workbench', uiLabel('vpn.expires') + ' ' + time].join(' · ')
        : label('open', {...active, time});
      status.textContent = connection + (secret ? '' : ' ' + shared('lost'));
    } else {
      status.textContent = busy ? shared('busy') : lan() ? shared('lan') :
        note ? uiLabel(note) : '';
    }
    if (review) renderReview();
  }
  async function readQuote(file) {
    // Read again on approval. An unreadable selection must invalidate the
    // pending handle, never fall back to a review without a quote.
    if (!file.size || file.size > 65536) return '';
    try {
      const data = new Uint8Array(await file.arrayBuffer());
      if (data.length !== file.size) return '';
      let binary = '';
      for (let offset = 0; offset < data.length; offset += 8192) {
        binary += String.fromCharCode(...data.subarray(offset, offset + 8192));
      }
      return btoa(binary);
    } catch { return ''; }
  }
  async function request(action, profile) {
    if (busy) return;
    if (action === 'batch-poll') action = 'status';
    else if (action === 'status' && personal && !lan()) action = 'saved';
    const fromBatch = action === 'batch-connect-preview';
    const retryPreview = action === 'batch-retry-preview';
    const retryApply = action === 'batch-apply' && review?.retry_session;
    if (retryPreview && (!personal || retryReview.disabled || !retryProfiles().length)) return;
    const generation = epoch, payload = {action}, previewing = fromBatch || action === 'preview' || action === 'save-preview';
    if (retryPreview) Object.assign(payload, {session: batch.session, profiles: retryProfiles()});
    if (fromBatch) {
      if (!personal || !batch?.can_connect || running() || active || lan()) return;
      payload.session = batch.session;
    }
    if (action === 'batch-preview') {
      if (!personal || batchReview.disabled) return;
      Object.assign(payload, {profiles: [...selected], deadline: Number(deadline.value)});
      if (mode.value) payload[mode.value] = batchName.value;
    }
    if (action === 'batch-apply') {
      if (!personal || !review?.profiles || !dialog.open || !check.checked || lan() ||
          !matchesSelection(review)) return;
      Object.assign(payload, {confirmation: review.confirmation, confirm: true});
    }
    if (action === 'batch-stop') payload.session = batch.session;
    if (previewing) {
      payload.profile = select.value;
      if (onOpen.checked) payload.check_https = true;
    }
    if (action === 'forget') payload.profile = profile;
    if (action === 'apply') {
      if (!review || !dialog.open || !check.checked || lan() || review.profile !== select.value) return;
      Object.assign(payload, {confirmation: review.confirmation, confirm: true});
      if (review.check_https) payload.check_https = true;
      if (review.receipt) batch = null;
    }
    if (action === 'check' && (!active || lan() || active.https?.result === 'checking')) return;
    if (action === 'stop' || action === 'check') payload.session = active.session;
    dismiss();
    clearTimeout(poll);
    busy = true;
    render();
    try {
      if (action === 'batch-preview' || (action === 'batch-apply' && !retryApply)) {
        batch = null;
        const file = quote.files[0];
        if (file) payload.quote_base64 = await readQuote(file);
        if (generation !== epoch || reload || !personal || lan() || file !== quote.files[0]) return;
      }
      const row = await api('/api/ssh-port', payload, {timeoutMs: 65000});
      if (generation !== epoch) return;
      if (row?.state === 'refused') {
        batch = row;
        note = '';
        return;
      }
      if (!row?.ok) throw Object.assign(new Error(), {code: row?.code});
      windows = row.windows === true;
      if (row.batch || ['status', 'saved', 'forget', 'batch-preview', 'save-preview', 'preview'].includes(action)) {
        batch = row.batch;
      }
      if (action === 'batch-apply' && !retryApply) { selected.clear(); quote.value = ''; }
      if (row.saved) {
        saved = row.saved;
        for (const name of selected) if (!saved.some(r => r.profile === name && !r.changed)) selected.delete(name);
        storageError = Boolean(row.storage_error);
      }
      if (personal && (action === 'apply' || action === 'stop')) reload = true;
      note = '';
      if (action === 'list') {
        select.replaceChildren(...row.profiles.map(name => new Option(name, name)));
        select.value = row.profiles[0] || '';
        if (!select.value) note = windows ? 'sshPort.windowsEmpty' : 'sshPort.empty';
      } else if (previewing || action === 'batch-preview' || retryPreview) {
        if (reload || lan()) return;
        if (previewing) {
          if (row.profile !== select.value || Boolean(row.saving) !== personal) return;
          if (row.check_https !== Boolean(payload.check_https) || Boolean(row.receipt) !== fromBatch) throw new Error();
        } else if (!personal || Boolean(row.retry_session) !== retryPreview || !matchesSelection(row)) return;
        review = row;
        render();
        dialog.showModal();
        cancel.focus();
        expiry = setTimeout(() => { dismiss(); note = 'wireguardPort.changed'; render(); }, row.expires_in * 1000);
      } else if (row.state === 'listening') {
        if (row.session !== active?.session) {
          visible = false;
          secret = row.password || '';
        }
        active = {session: row.session, profile: row.profile, port: row.port, expires: row.expires, https: row.https, saved: row.bookmarked};
      } else {
        if (active) note = 'wireguardPort.closed';
        forget();
      }
    } catch (error) {
      if (generation !== epoch) return;
      dismiss();
      forget();
      if (action === 'saved') saved = [];
      const progressError = {invalid_quote: 'quoteInvalid', quote_profiles: 'quoteProfiles',
        checkpoint_changed: 'progressChanged', checkpoint_complete: 'progressComplete',
        checkpoint_exists: 'progressExists', checkpoint_missing: 'progressMissing', checkpoint_busy: 'batchBusy',
        cleanup_unconfirmed: 'batchCleanup'}[error.code];
      if (progressError) note = 'sshPort.' + progressError;
      else if (error.code === 'ssh_storage') note = action.startsWith('batch-') && mode.value ? 'sshPort.progressStorage' : 'sshPort.storage';
      else if (error.code === 'lan_enabled') note = 'wireguardPort.lan';
      else if (['stale_review', 'review_changed', 'review_expired'].includes(error.code)) note = 'wireguardPort.changed';
      else if (error.code === 'ssh_unavailable') note = 'sshPort.failed';
      else if (error.code === 'busy') note = 'sshPort.batchBusy';
      else if ((!fromBatch && action.startsWith('batch-')) || running()) note = 'sshPort.batchUnknown';
      else if (previewing || action === 'list') note = windows ? 'sshPort.windowsInvalid' : 'sshPort.invalid';
      else note = 'wireguardPort.unknown';
    } finally {
      if (generation === epoch) {
        busy = false;
        render();
        if (reload) { reload = false; request('status'); }
        else if (running() && !note && !lan() && (personal || currentTab === 'gateway')) {
          poll = setTimeout(() => request('batch-poll'), 750);
        } else if (active) poll = setTimeout(() => request('status'), active.https?.result === 'checking' ? 500 : 3000);
      }
    }
  }
  select.addEventListener('change', () => { dismiss(); note = ''; render(); });
  dialog.addEventListener('cancel', dismiss);
  document.addEventListener('pwb:language', render);
  document.addEventListener('pwb:tab', () => {
    dismiss();
    visible = false;
    place();
    render();
    if (busy) reload = true;
    else if (personal || currentTab === 'gateway') request('status');
  });
  document.addEventListener('pwb:state', () => { if (lan()) dismiss(); render(); });
  window.addEventListener('pagehide', () => {
    epoch++;
    busy = false;
    dismiss();
    clearTimeout(poll);
    forget();
    select.replaceChildren();
    saved = [];
    selected.clear();
    mode.value = batchName.value = quote.value = '';
    batch = null;
    render();
  });
  window.addEventListener('pageshow', event => { if (event.persisted) request('status'); });
  request('status');
})();
