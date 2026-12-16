(() => {
  'use strict';
  const root = document.getElementById('issue-report');
  if (!root) return;
  const proposal = document.getElementById('source-proposal');
  let proposing = false;
  let proposalKind = '', sampleRead = 0;
  const sampleBox = element('label');
  sampleBox.hidden = true;
  const sampleTitle = element('span'), sampleNote = element('span', 'hint');
  const sampleFile = element('input');
  sampleFile.type = 'file';
  sampleFile.id = 'source-sample-report';
  sampleFile.accept = '.json,application/json';
  sampleBox.append(sampleTitle, sampleFile, sampleNote);


  function element(tag, classes) {
    const node = document.createElement(tag);
    if (classes) node.className = classes;
    if (tag === 'button') node.type = 'button';
    return node;
  }

  const opener = element('button', 'button light');
  const dialog = element('dialog');
  const liveSample = element('div');
  liveSample.hidden = true;
  let stopSampling = () => {};
  const heading = element('h2');
  const close = element('button', 'button light');
  const header = element('div', 'card-title');
  const label = element('label');
  const edit = element('textarea');
  const note = element('p', 'hint');
  const status = element('p', 'hint');
  const actions = element('div', 'button-row');
  const copy = element('button', 'button primary');
  const github = element('button', 'button light');
  opener.setAttribute('aria-haspopup', 'dialog');
  heading.id = 'issue-report-heading';
  dialog.setAttribute('aria-labelledby', heading.id);
  edit.id = label.htmlFor = 'issue-report-text';
  edit.rows = 15;
  edit.spellcheck = false;
  edit.autocomplete = 'off';
  note.id = 'issue-report-privacy';
  edit.setAttribute('aria-describedby', note.id);
  status.setAttribute('role', 'status');
  header.append(heading, close);
  actions.append(copy, github);
  dialog.append(header, note, liveSample, sampleBox, label, edit, status, actions);
  root.append(opener, dialog);

  const words = () => Object.fromEntries(
    ["title", "editor", "steps", "expected", "actual", "note", "copy", "github", "failed", "manual"].map(
      key => [key, uiLabel('issue.' + key)]));
  function translate() {
    const text = words();
    opener.textContent = text.title;
    heading.textContent = proposing ? proposalTitle() : text.title;
    close.textContent = t('common.close');
    note.textContent = proposing ? publicOnly() + ' ' + text.note : text.note;
    label.textContent = text.editor;
    copy.textContent = text.copy;
    github.textContent = text.github;
    sampleBox.hidden = !proposing;
    sampleTitle.textContent = uiLabel('suggestion.sampleFile');
    sampleNote.textContent = uiLabel('suggestion.sampleNote');
  }

  let sequence = 0;
  opener.addEventListener('click', async () => {
    if (dialog.open) return;
    proposing = false;
    root.append(dialog);
    translate();
    const request = ++sequence;
    edit.value = '';
    edit.disabled = copy.disabled = github.disabled = true;
    status.textContent = t('diag.loading');
    dialog.showModal();
    let summary;
    try {
      const result = await api('/api/issue-report', {}, {timeoutMs: 60000});
      if (typeof result?.summary === 'string') summary = result.summary;
    } catch { /* An exception can contain local paths or server text. */ }
    if (request !== sequence || !dialog.open) return;
    const text = words();
    edit.value = [text.steps, text.expected, text.actual].map(title => '## ' + title + '\n\n').join('\n')
      + (summary ? '\n```text\n' + summary + '\n```' : '');
    edit.disabled = copy.disabled = github.disabled = false;
    status.textContent = summary ? '' : text.failed;
    edit.focus();
    edit.setSelectionRange(text.steps.length + 4, text.steps.length + 4);
  });
  edit.addEventListener('input', () => {
    copy.disabled = !edit.value.trim();
    status.textContent = '';
  });
  copy.addEventListener('click', async () => {
    const request = sequence;
    const draft = edit.value;
    try {
      await navigator.clipboard.writeText(draft);
      if (dialog.open && request === sequence && edit.value === draft) status.textContent = t('results.copied');
    } catch {
      if (!dialog.open || request !== sequence) return;
      edit.focus();
      edit.select();
      status.textContent = words().manual;
    }
  });
  github.addEventListener('click', () => {
    window.open('https://github.com/DavidVoitenko/proxy-workbench/issues/new', '_blank', 'noopener,noreferrer');
  });
  close.addEventListener('click', () => dialog.close());
  dialog.addEventListener('close', () => {
    if (dialog.open) return;
    ++sequence;
    ++sampleRead;
    stopSampling();
    sampleFile.value = proposalKind = '';
    edit.value = status.textContent = '';
  });

  // Keep the local file in the browser. The reviewed draft can contain its counts.
  // Project only bounded integer counts, never strings from the uploaded file.
  function sampleSummary(data, kind) {
    const fields = ['requested', 'sampled', 'unique', 'known', 'new', 'passed', 'failed',
      'expired', 'no_result', 'inconclusive', 'unchecked', 'unknown'];
    if (data?.schema_version !== 1 || data.mode !== 'saved_sample' || data.source_format !== kind ||
        data.method !== 'sha256-bottom-k-v1' || Object.hasOwn(data, 'queued_members') ||
        !fields.every(k => Number.isSafeInteger(data[k]) && data[k] >= 0 && data[k] <= 30000)) throw new Error();
    const {sampled, unique, passed, failed, expired, no_result:missing, inconclusive:uncertain} = data;
    if (!sampled || data.requested > 50 || sampled !== Math.min(unique, data.requested) ||
        data.known + data.new !== sampled || data.new > missing || data.unchecked !== missing + uncertain ||
        data.unknown !== expired + data.unchecked || passed + failed + data.unknown !== sampled) throw new Error();
    return uiLabel('suggestion.sampleSummary', {sampled, unique, passed, failed, expired, missing, uncertain});
  }

  sampleFile.addEventListener('change', async () => {
    const file = sampleFile.files?.[0];
    if (!file || !proposing || !dialog.open || sampleFile.disabled) return;
    const generation = sequence, request = ++sampleRead, kind = proposalKind;
    sampleFile.value = '';
    const current = () => generation === sequence && request === sampleRead && proposing && dialog.open;
    try {
      if (!file.size || file.size > 8192) throw new Error();
      const summary = sampleSummary(JSON.parse(await file.text()), kind);
      if (!current()) return;
      edit.value += '\n\n' + summary;
      stopSampling();
      sampleFile.disabled = true;
      copy.disabled = false;
      status.textContent = uiLabel('suggestion.sampleAdded');
    } catch {
      if (current()) status.textContent = uiLabel('suggestion.sampleInvalid');
    }
  });

  function proposalTitle() {
    return uiLabel('suggestion.suggestASource');
  }
  function publicOnly() {
    return uiLabel('suggestion.addThePublicListLinkManuallyOmit');
  }
  function offerCheck(offer, kind) {
    stopSampling();
    if (!offer?.ticket || !offer.collections?.length || !offer.profiles?.length) return;
    const owner = sequence;
    const label = (name, args) => uiLabel('suggestion.' + name, args);
    const group = element('select'), profile = element('select');
    const review = element('button','button light'), start = element('button','button primary');
    const refresh = element('button','button light'), feedback = element('p','hint');
    const row = element('div','button-row'), note = element('p','hint');
    note.textContent = label('sampleScope');
    group.setAttribute('aria-label', t('col.scope'));
    profile.setAttribute('aria-label', t('gwb.profile'));
    feedback.setAttribute('role','status');
    offer.collections.forEach(item => group.append(new Option(item.name, item.id)));
    offer.profiles.forEach((item,index) => profile.append(new Option(item.id + ' · v' + item.revision, String(index))));
    review.textContent = label('samplePreview');
    start.textContent = label('runSample');
    refresh.textContent = label('sampleRetry');
    refresh.hidden = start.hidden = true;
    row.append(group, profile, review, start, refresh);
    liveSample.replaceChildren(note, row, feedback);
    liveSample.hidden = false;
    let timer, plan, epoch = 0, closed = false, started = false, waiting = false, queued = false;
    stopSampling = () => {
      closed = true;
      ++epoch;
      clearTimeout(timer);
      liveSample.replaceChildren();
      liveSample.hidden = true;
      stopSampling = () => {};
    };
    const current = request => !closed && dialog.open && owner === sequence && request === epoch;
    const post = (action, fields={}) => api('/api/proposal-sample', {action,ticket:offer.ticket,...fields});
    function invalidate() {
      ++epoch;
      feedback.textContent = '';
      review.disabled = false;
      plan = null;
      start.hidden = true;
    }
    group.onchange = profile.onchange = invalidate;
    review.onclick = async () => {
      if (started || review.disabled) return;
      invalidate();
      const request = epoch, selected = offer.profiles[Number(profile.value)];
      review.disabled = true;
      try {
        const response = await post('review', {collection:group.value, profile:selected.id, revision:selected.revision});
        if (!current(request)) return;
        plan = response;
        start.hidden = !(response.eligible > 0);
        feedback.textContent = start.hidden ? label('noMembers') :
          label('sampleEligible', {eligible:response.eligible,count:response.count});
      } catch {
        if (current(request)) feedback.textContent = label('notQueued');
      } finally {
        if (current(request)) review.disabled = false;
      }
    };
    async function progress() {
      if (!started || closed || waiting) return;
      clearTimeout(timer);
      const request = ++epoch;
      waiting = true;
      refresh.disabled = true;
      try {
        // Use the same approval for reconnects. A lost reply never creates a second job.
        const result = queued ? await post('progress') : await post('start', {approval:plan.approval, confirm:true});
        queued = true;
        if (!current(request)) return;
        if (result.sample) {
          const line = sampleSummary(result.sample, kind);
          edit.value += '\n\n' + line;
          copy.disabled = false;
          status.textContent = result.state === 'succeeded' ? label('sampleAdded') : label('sampleInterrupted');
          stopSampling();
          return;
        }
        feedback.textContent = label('sampleRunning', {done:result.done,total:result.total}) + ' · ' + label('samplePending');
        timer = setTimeout(progress, 2000);
      } catch {
        if (current(request)) feedback.textContent = t('jobs.readFailed');
      } finally {
        if (current(request)) {
          waiting = false;
          refresh.disabled = false;
        }
      }
    }
    start.onclick = () => {
      if (!plan || started || !confirm(label('runConfirm', {count:plan.eligible}))) return;
      ++sampleRead;
      started = true;
      start.hidden = review.hidden = true;
      profile.disabled = group.disabled = sampleFile.disabled = true;
      refresh.hidden = false;
      feedback.textContent = label('checking');
      progress();
    };
    refresh.onclick = progress;
  }

  function sourceDraft(result, kind, review) {
    const outcome = {
      available: uiLabel('suggestion.available'),
      empty: uiLabel('suggestion.emptyList'),
      partial: uiLabel('suggestion.readInPart'),
      limit_exceeded: uiLabel('suggestion.previewLimitReached'),
      rate_limited: uiLabel('suggestion.rateLimited'),
      timeout: uiLabel('suggestion.timedOut'),
      invalid_json: uiLabel('suggestion.invalidJson'),
      html_placeholder: uiLabel('suggestion.htmlInsteadOfAList'),
      unavailable: uiLabel('suggestion.unavailable'),
    };
    if (!result || !Object.hasOwn(outcome, result.outcome) || result.kind !== kind || !SOURCE_FORMATS.includes(kind)) {
      throw new Error();
    }
    const link = uiLabel('suggestion.publicListUrl') + ' — ';
    const lines = [link, '', uiLabel('suggestion.selectedFormat') + ' — ' + kind,
      uiLabel('suggestion.listPreview') + ' — ' + outcome[result.outcome]];
    const counters = {
      recognized: t('cat.recognized'), accepted: t('cat.accepted'), rejected: t('cat.rejected'),
      duplicate: uiLabel('suggestion.duplicates'), unique: uiLabel('suggestion.uniqueAddresses'),
    };
    for (const [field, title] of Object.entries(counters)) {
      const count = result[field];
      if (Number.isSafeInteger(count) && count >= 0 && count <= 1000000000) lines.push(title + ' — ' + count);
    }
    if (result.truncated === true) lines.push(uiLabel('suggestion.thePreviewCoversOnlyPartOfThe'));
    lines.push('', uiLabel('suggestion.theseCountsDescribeListEntriesTheProxies'));
    ++sequence;
    proposing = true;
    proposalKind = kind;
    sampleFile.disabled = false;
    proposal.append(dialog);
    translate();
    edit.value = lines.join('\n');
    status.textContent = '';
    edit.disabled = copy.disabled = github.disabled = false;
    dialog.showModal();
    edit.focus();
    edit.setSelectionRange(link.length, link.length);
    offerCheck(review, kind);
  }

  if (proposal) {
    const address = document.getElementById('catalog-add-url');
    const format = document.getElementById('catalog-add-kind');
    const local = document.getElementById('catalog-add-private');
    const title = element('h3');
    const hint = element('p', 'hint');
    const buttons = element('div', 'button-row');
    const lookup = element('button', 'button light');
    const prepare = element('button', 'button light');
    const feedback = element('p', 'hint');
    prepare.setAttribute('aria-haspopup', 'dialog');
    feedback.setAttribute('role', 'status');
    buttons.append(lookup, prepare);
    proposal.append(title, hint, buttons, feedback);
    let revision = 0;
    function invalidate() {
      ++revision;
      feedback.textContent = '';
    }
    function labels() {
      title.textContent = proposalTitle();
      hint.textContent = uiLabel('suggestion.theCatalogLookupIsLocalPreviewContacts');
      lookup.textContent = uiLabel('suggestion.checkCatalog');
      prepare.textContent = uiLabel('suggestion.previewAndDraftASuggestion');
    }
    const invalid = () => uiLabel('suggestion.useAPublicHttpSUrlWithout');
    async function check(action) {
      if (dialog.open || lookup.disabled) return;
      const url = address.value.trim(), kind = format.value;
      if (!url || local.checked || /[?#@]/.test(url)) {
        feedback.textContent = invalid();
        return;
      }
      const request = ++revision;
      lookup.disabled = prepare.disabled = true;
      feedback.textContent = uiLabel('suggestion.checking');
      try {
        const reply = await api('/api/source-proposal', {url, kind, action}, {timeoutMs: 90000});
        if (revision !== request || address.value.trim() !== url || format.value !== kind || local.checked) return;
        if (reply.duplicate_id !== null) {
          if (typeof reply.duplicate_id !== 'string' || !/^[a-z0-9][a-z0-9._-]{2,63}$/.test(reply.duplicate_id)) throw new Error();
          feedback.textContent = uiLabel('suggestion.alreadyInTheCatalogSearchForThis') + ' — ' + reply.duplicate_id;
        } else if (action === 'lookup') {
          feedback.textContent = uiLabel('suggestion.noMatchingAddressInTheCatalog');
        } else {
          feedback.textContent = '';
          sourceDraft(reply.preview, kind, reply.review);
        }
      } catch (error) {
        if (revision === request) feedback.textContent = error?.code === 'invalid_source' ? invalid()
          : uiLabel('suggestion.couldNotPrepareTheSuggestionCheckThe');
      } finally {
        lookup.disabled = prepare.disabled = false;
      }
    }
    for (const field of [address, format, local]) field.addEventListener('input', invalidate);
    for (const id of ['catalog-add-submit', 'catalog-add-toggle']) {
      document.getElementById(id)?.addEventListener('click', invalidate);
    }
    lookup.addEventListener('click', () => check('lookup'));
    prepare.addEventListener('click', () => check('preview'));
    document.addEventListener('pwb:language', () => { invalidate(); labels(); });
    document.addEventListener('pwb:tab', invalidate);
    labels();
  }
  document.addEventListener('pwb:language', translate);
  translate();
})();
