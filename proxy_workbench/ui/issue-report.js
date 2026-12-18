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
  const include = element('button', 'button light');
  const prefill = element('button', 'button primary');
  const project = 'https://github.com/DavidVoitenko/proxy-workbench';
  const repoBox = element('label'), repoTitle = element('span'), repoError = element('span', 'hint');
  const repoInput = element('input');
  repoInput.id = 'source-issue-repository';
  repoInput.type = 'url';
  repoInput.autocomplete = 'off';
  repoInput.spellcheck = false;
  repoInput.maxLength = 512;
  repoInput.placeholder = project;
  repoError.setAttribute('role', 'status');
  repoBox.append(repoTitle, repoInput, repoError);

  // Only the person reviewing the draft chooses a different repository.
  // Nothing from the list, sample or catalog can select a destination.
  function repository() {
    const value = proposing ? repoInput.value : '';
    if (!value) return project;
    if (value.length > 512 || !/^https:\/\/[a-z0-9.-]+(?::[0-9]{1,5})?\/[a-z0-9][a-z0-9_.-]{0,99}\/[a-z0-9][a-z0-9_.-]{0,99}\/?$/i.test(value)) return null;
    try {
      const target = new URL(value);
      const host = target.hostname;
      if (host.length > 253 || !host.includes('.') || !/[a-z]$/i.test(host) || target.port === '0' ||
          host.split('.').some(part => !/^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$/.test(part))) return null;
      return target.href.replace(/\/$/, '');
    } catch { return null; }
  }
  function repositoryName(repo) {
    return !repo ? 'GitHub / Gitea' : repo === project ? 'GitHub' : repo.slice(8);
  }
  repoInput.addEventListener('input', refreshActions);
  // A diagnostic report, private note or manually changed draft must never be
  // serialized into an issue URL. Retain the generated source projection only.
  let proposedURL = '', generated = '', placeholder = '', previewCaption = '';
  function refreshActions() {
    const repo = repository();
    const values = {repository:repositoryName(repo)};
    repoBox.hidden = include.hidden = prefill.hidden = !proposing;
    repoTitle.textContent = uiLabel('suggestion.repository');
    repoError.textContent = repo ? '' : uiLabel('suggestion.invalidRepo');
    repoInput.setAttribute('aria-invalid', String(!repo));
    if (proposing) {
      note.textContent = uiLabel('suggestion.privacy', values);
      github.textContent = uiLabel('issue.github', values);
      github.disabled = !repo;
    }
    prefill.textContent = uiLabel('suggestion.prefill', values);
    include.disabled = !proposing || !proposedURL || edit.value !== generated ||
      !generated.startsWith(placeholder + '\n');
    prefill.disabled = !proposing || !repo || !proposedURL || edit.value !== generated ||
      !generated.startsWith(placeholder + proposedURL + '\n');
  }
  function addSummary(summary) {
    const unchanged = edit.value === generated;
    const caption = uiLabel('suggestion.previewOnly');
    let body = edit.value;
    if (unchanged && previewCaption) body = body.replace(previewCaption, caption);
    edit.value = body + '\n\n' + summary;
    if (unchanged) generated = edit.value;
    refreshActions();
  }
  include.onclick = () => {
    if (!dialog.open || include.disabled || !proposing || edit.value !== generated) return;
    generated = placeholder + proposedURL + generated.slice(placeholder.length);
    edit.value = generated;
    edit.focus();
    edit.setSelectionRange(placeholder.length, placeholder.length + proposedURL.length);
    refreshActions();
  };
  prefill.onclick = () => {
    if (!dialog.open || !proposing || prefill.disabled || edit.value !== generated) return;
    const repo = repository();
    if (!repo) return;
    const destination = new URL(repo + '/issues/new');
    destination.searchParams.set('title', proposalTitle() + ' · ' + new URL(proposedURL).hostname);
    destination.searchParams.set('body', generated);
    if (destination.href.length > 7800) {
      status.textContent = uiLabel('suggestion.manualShare');
      return;
    }
    if (window.confirm(uiLabel('suggestion.sharePrompt', {repository:repositoryName(repo)}) + '\n\n' + generated)) {
      window.open(destination.href, '_blank', 'noopener,noreferrer');
    }
  };
  actions.append(include, prefill, copy, github);
  dialog.append(header, note, liveSample, sampleBox, label, edit, repoBox, status, actions);
  root.append(opener, dialog);

  const words = () => Object.fromEntries(
    ["title", "editor", "steps", "expected", "actual", "note", "copy", "github", "failed", "manual"].map(
      key => [key, uiLabel('issue.' + key, {repository:'GitHub'})]));
  function translate() {
    const text = words();
    opener.textContent = text.title;
    heading.textContent = proposing ? proposalTitle() : text.title;
    close.textContent = t('common.close');
    if (!proposing) note.textContent = text.note;
    include.textContent = uiLabel('suggestion.reviewLink');
    label.textContent = text.editor;
    copy.textContent = text.copy;
    if (!proposing) github.textContent = text.github;
    refreshActions();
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
    status.textContent = proposing && edit.value !== generated ? uiLabel('suggestion.manualShare') : '';
    refreshActions();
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
    const repo = repository();
    if (repo) window.open(repo + '/issues/new', '_blank', 'noopener,noreferrer');
  });
  close.addEventListener('click', () => dialog.close());
  dialog.addEventListener('close', () => {
    if (dialog.open) return;
    ++sequence;
    ++sampleRead;
    stopSampling();
    repoInput.value = sampleFile.value = proposalKind = '';
    proposedURL = generated = placeholder = previewCaption = '';
    refreshActions();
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
      addSummary(summary);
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
  function offerCheck(offer, kind) {
    stopSampling();
    if (!offer?.ticket || !offer.collections?.length || !offer.profiles?.length) return;
    const owner = sequence;
    const label = (name, args) => uiLabel('suggestion.' + name, args);
    const group = element('select'), profile = element('select');
    const review = element('button','button light'), start = element('button','button primary');
    const refresh = element('button','button light'), feedback = element('p','hint');
    const restore = element('button','button light'), resume = element('button','button primary');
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
    resume.textContent = uiLabel('keepCheck.resume');
    refresh.hidden = start.hidden = restore.hidden = resume.hidden = true;
    row.append(group, profile, review, start, restore, resume, refresh);
    liveSample.replaceChildren(note, row, feedback);
    liveSample.hidden = false;
    let timer, plan, paused, epoch = 0, closed = false, started = false, waiting = false;
    let operation = 'start', attached = false;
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
      start.hidden = restore.hidden = resume.hidden = true;
    }
    function savedStatus(saved) {
      feedback.textContent = label('sampleRunning', {done:saved.done,total:saved.total});
      paused = saved.state === 'paused' && saved.done < saved.total ? saved : null;
      resume.hidden = !paused;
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
        if (response.saved) {
          savedStatus(response.saved);
          start.hidden = ['paused','running','queued'].includes(response.saved.state);
          restore.textContent = start.hidden ? label('sampleRetry') : uiLabel('regionOptions.apply');
          restore.hidden = false;
        }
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
        // Restore only reads. After a lost resume reply, read the current pause
        // before asking for fresh consent. Never turn a reconnect into a new job.
        const action = operation;
        const fields = action === 'progress' ? {} : {approval:plan.approval};
        if (action === 'start' || action === 'resume') fields.confirm = true;
        if (action === 'resume') {
          fields.pause_seq = paused.pause_seq;
          operation = attached ? 'progress' : 'restore';
        }
        const result = await post(action, fields);
        attached = true;
        operation = 'progress';
        if (!current(request)) return;
        if (result.sample) {
          const line = sampleSummary(result.sample, kind);
          addSummary(line);
          copy.disabled = false;
          status.textContent = result.state === 'succeeded' ? label('sampleAdded') : label('sampleInterrupted');
          stopSampling();
          return;
        }
        savedStatus(result);
        if (paused) return;
        feedback.textContent += ' · ' + label('samplePending');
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
    function begin(action, button, count) {
      if (!current(epoch) || !plan || button.hidden || waiting ||
          (action !== 'restore' && !window.confirm(label('runConfirm', {count})))) return;
      ++sampleRead;
      started = true;
      operation = action;
      start.hidden = review.hidden = restore.hidden = resume.hidden = true;
      profile.disabled = group.disabled = sampleFile.disabled = true;
      refresh.hidden = false;
      feedback.textContent = label('checking');
      return progress();
    }
    start.onclick = () => begin('start', start, plan?.eligible);
    restore.onclick = () => begin('restore', restore);
    resume.onclick = () => begin('resume', resume, paused?.total - paused?.done);
    refresh.onclick = progress;
  }

  function sourceDraft(result, kind, review, url) {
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
    previewCaption = uiLabel('suggestion.theseCountsDescribeListEntriesTheProxies');
    lines.push('', previewCaption);
    placeholder = link;
    proposedURL = '';
    try {
      const parsed = new URL(url);
      if (['http:', 'https:'].includes(parsed.protocol) && !parsed.username && !parsed.password &&
          !parsed.search && !parsed.hash && !/[\s\\?#@]/.test(url)) proposedURL = parsed.href;
    } catch { /* A manual issue remains available. */ }
    ++sequence;
    proposing = true;
    proposalKind = kind;
    sampleFile.disabled = false;
    proposal.append(dialog);
    translate();
    generated = edit.value = lines.join('\n');
    refreshActions();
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
    async function showExisting(id, request, url, kind) {
      const current = () => revision === request && address.value.trim() === url &&
        format.value === kind && !local.checked;
      if (!current()) return;
      feedback.textContent = uiLabel('suggestion.sameSource') + ' · ' + id + ' ';
      const details = element('button', 'button light');
      details.textContent = uiLabel('suggestion.sourceDetails');
      details.onclick = async () => {
        if (!current()) return;
        await loadCatalogDetail(id);
        if (current()) document.getElementById('catalog-detail')?.scrollIntoView({block:'center'});
      };
      feedback.append(details);
      // The local match is useful even if the secondary detail request fails.
      // Never offer activation without a current catalog record.
      let row;
      try {
        row = await api('/api/source-catalog/' + encodeURIComponent(id));
      } catch { return; }
      if (!current() || row?.id !== id) return;
      if (row.selected && !row.download_disabled) {
        feedback.append(' · ' + uiLabel('suggestion.sourceReady'));
      } else if (row.collectable) {
        const enable = element('button', 'button light');
        enable.textContent = uiLabel('suggestion.sourceEnable');
        enable.onclick = async () => {
          if (!current() || enable.disabled || !window.confirm(uiLabel('suggestion.sourceConfirm', {id}))) return;
          enable.disabled = true;
          try {
            const again = await api('/api/source-proposal', {url, kind, action:'lookup'});
            if (!current()) return;
            if (again.duplicate_id !== id) throw new Error();
            if (row.selected) await catalogToggle(id, false);
            else await catalogSelect(id, true);
            if (current()) await showExisting(id, request, url, kind);
          } catch {
            if (current()) feedback.textContent = uiLabel('suggestion.couldNotPrepareTheSuggestionCheckThe');
          } finally {
            enable.disabled = false;
          }
        };
        feedback.append(' ', enable);
      }
    }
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
          await showExisting(reply.duplicate_id, request, url, kind);
        } else if (action === 'lookup') {
          feedback.textContent = uiLabel('suggestion.noMatchingAddressInTheCatalog');
        } else {
          feedback.textContent = '';
          sourceDraft(reply.preview, kind, reply.review, url);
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
