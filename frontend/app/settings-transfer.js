function setupMarkTransfer() {
  const panel = $('marks-preview');
  if (!panel) return;
  const save = $('marks-export'), include = $('marks-with-notes'), message = $('marks-message');
  const open = $('marks-open'), picker = $('marks-file'), choices = $('marks-fields');
  const status = $('marks-status'), counts = $('marks-counts'), replace = $('marks-replace');
  const apply = $('marks-apply'), retry = $('marks-retry'), cancel = $('marks-cancel');
  const keys = ['favorite', 'tags', 'note'];
  let draft = null;
  const active = request => panel.open && draft === request;

  save.onclick = async () => {
    if (save.disabled) return;
    save.disabled = include.disabled = true;
    message.textContent = t('marksFile.saving');
    try {
      const file = await api('/api/annotations/export', {include_notes:include.checked});
      if (!file.entries.length) {
        message.textContent = t('marksFile.empty');
        return;
      }
      const blob = new Blob([JSON.stringify(file)], {type:'application/json;charset=utf-8'});
      await saveAsFallback(blob, 'proxy-workbench-marks.json');
      message.textContent = t('marksFile.saved', {n:fmt(file.entries.length)});
      include.checked = false;
    } catch (error) {
      message.textContent = error.message || t('marksFile.invalid', {export:t('marksFile.export')});
    } finally {
      save.disabled = include.disabled = false;
    }
  };

  function show(phase, text, stats) {
    draft.phase = phase;
    const pending = phase === 'saving';
    cancel.disabled = pending;
    choices.disabled = pending || phase === 'reading' || phase === 'invalid';
    apply.disabled = phase !== 'ready';
    retry.hidden = phase !== 'retry';
    status.textContent = text;
    counts.hidden = !stats;
    const rows = ['total', 'added', 'updated', 'unchanged', 'favorites_added', 'tags_added',
                  'notes_added', 'notes_kept', 'notes_replaced'];
    counts.innerHTML = stats ? rows.map(key =>
      `<div class="maint-row"><span>${esc(t('marksFile.' + (key === 'unchanged' ? 'unchangedCount' : key)))}</span><strong>${fmt(stats[key])}</strong></div>`
    ).join('') : '';
    apply.textContent = stats?.notes_replaced
      ? t('marksFile.confirmReplace', {n:fmt(stats.notes_replaced)}) : t('marksFile.apply');
  }

  async function preview() {
    if (!draft?.document || draft.phase === 'saving') return;
    const current = draft;
    const seq = ++current.sequence;
    const fields = keys.filter(key => $('marks-' + key).checked);
    replace.disabled = !fields.includes('note');
    if (replace.disabled) replace.checked = false;
    current.confirmed = null;
    if (!fields.length) { show('select', t('marksFile.select')); return; }
    const request = {document:current.document, fields, note_mode:replace.checked ? 'replace' : 'keep'};
    show('checking', t('settings.importPreviewLoading'));
    try {
      const report = await api('/api/annotations/import-preview', request);
      if (!active(current) || seq !== current.sequence) return;
      const stats = report.counts;
      if (!stats.changed) { show('unchanged', t('marksFile.unchanged'), stats); return; }
      current.confirmed = {...request, preview_token:report.preview_token};
      show('ready', t('marksFile.change', {n:fmt(stats.changed)}), stats);
    } catch (error) {
      if (active(current) && seq === current.sequence) show('retry', error.message || t('marksFile.invalid', {export:t('marksFile.export')}));
    }
  }

  open.onclick = () => picker.click();
  picker.onchange = async () => {
    const file = picker.files[0];
    picker.value = '';
    if (!file || document.querySelector('dialog[open]')) return;
    const current = draft = {sequence:0};
    for (const key of keys) $('marks-' + key).checked = key !== 'note';
    $('marks-note').disabled = false;
    $('marks-note-count').textContent = t('marksFile.notes', {n:'…'});
    replace.checked = false;
    replace.disabled = true;
    show('reading', t('settings.importPreviewLoading'));
    panel.showModal();
    try {
      if (file.size > 32 * 1024 * 1024 - 1024) { show('invalid', t('marksFile.large')); return; }
      const data = JSON.parse(await file.text());
      if (!active(current)) return;
      if (data?.kind !== 'proxy-workbench-annotations' || !Array.isArray(data.entries)) {
        show('invalid', t('marksFile.invalid', {export:t('marksFile.export')}));
        return;
      }
      const n = data.entries.filter(row => typeof row?.note === 'string' && row.note).length;
      $('marks-note-count').textContent = t('marksFile.notes', {n:fmt(n)});
      $('marks-note').disabled = !n;
      current.document = data;
      await preview();
    } catch {
      if (active(current)) show('invalid', t('marksFile.invalid', {export:t('marksFile.export')}));
    }
  };
  choices.onchange = preview;
  retry.onclick = preview;
  cancel.onclick = () => { if (draft?.phase !== 'saving') panel.close(); };
  panel.addEventListener('cancel', event => {
    if (draft?.phase === 'saving') event.preventDefault();
  });
  panel.addEventListener('close', () => {
    if (panel.open) return;
    draft = null;
    counts.innerHTML = '';
    open.focus({preventScroll:true});
  });
  apply.onclick = async () => {
    const current = draft;
    if (!current?.confirmed || current.phase !== 'ready' || !active(current)) return;
    show('saving', t('marksFile.importing'));
    try {
      const result = await api('/api/annotations/import', current.confirmed);
      if (active(current)) panel.close();
      message.textContent = t('marksFile.done', {n:fmt(result.counts.changed)});
      if (result.history) pushHistory(result.history);
      if (currentTab === 'results') loadResults();
      poll();
    } catch (error) {
      if (!active(current)) return;
      current.confirmed = null;
      show('retry', error.status === 409 ? t('marksFile.stale') : error.message || t('marksFile.invalid', {export:t('marksFile.export')}));
    }
  };
}
setupMarkTransfer();

async function exportTransferFile(event) {
  const button = event.currentTarget;
  const views = button.dataset.action === 'export-views';
  button.disabled = true;
  try {
    // Let the server validate the document before creating the download.
    const data = views ? await api('/api/views/export', {}) : await api('/api/settings/export', getSettings());
    const link = document.createElement('a');
    link.href = URL.createObjectURL(new Blob([JSON.stringify(data, null, 2)], {type:'application/json'}));
    link.download = views ? 'proxy-workbench-saved-views.json' : 'proxy-workbench-settings.json';
    link.click();
    setTimeout(() => URL.revokeObjectURL(link.href), 1000);
  } catch (error) {
    toast(error.message, true);
  } finally {
    button.disabled = false;
  }
}
document.querySelectorAll('[data-action="export-settings"], [data-action="export-views"]').forEach(button => {
  button.onclick = exportTransferFile;
});

let savedSettingsForm = null;

function settingsFormSnapshot(submitted) {
  try {
    const form = {...(submitted || getSettings())};
    delete form.sources_edited;
    delete form.source_selection;
    delete form.settings_version;
    return form;
  } catch {
    return null;
  }
}

function sameSettingsFormValue(left, right) {
  if (Object.is(left, right)) return true;
  if (!left || !right || typeof left !== 'object' || typeof right !== 'object' ||
      Array.isArray(left) !== Array.isArray(right)) return false;
  const keys = Object.keys(left);
  return keys.length === Object.keys(right).length &&
    keys.every(key => Object.hasOwn(right, key) && sameSettingsFormValue(left[key], right[key]));
}

function settingsFormIsDirty() {
  const current = settingsFormSnapshot();
  return !current || (savedSettingsForm !== null && !sameSettingsFormValue(current, savedSettingsForm));
}

const SETTINGS_IMPORT_FIELDS = {
  targets: 'targets.title',
  sources: 'nav.sources',
  source_selection: 'settings.importFieldSourceSelection',
  use_sources: 'sources.use',
  proxies: 'settings.importFieldProxies',
  attempts: 'check.attempts',
  timeout: 'check.timeout',
  connect_timeout: 'check.connectTimeout',
  workers: 'check.workers',
  prefilter: 'check.prefilter',
  rate: 'check.rate',
  max_bytes: 'check.maxBytes',
  source_timeout: 'sources.timeout',
  min_success: 'check.threshold',
  top: 'results.top',
  sort: 'output.ranking',
  protocol: 'filter.protocol',
  request_profile: 'identity.profile',
  min_anonymity: 'anon.min',
  max_latency: 'filter.maxLatency',
  fail_fast: 'check.failFast',
  check_certificates: 'check.checkCertificates',
  want: 'want.label',
  watch: 'watch.label',
  countries: 'geo.countries',
  collection: 'col.scope',
  exclude_hosting: 'provider.exclude',
  detect_protocols: 'own.detect',
  denylist: 'identity.denylist',
  'reputation.local_enabled': 'identity.applyDenylist',
  'reputation.dnsbl_enabled': 'identity.dnsbl',
  'reputation.dnsbl_zones': 'identity.zones',
  'reputation.timeout': 'identity.dnsblTimeout',
  'reputation.strict': 'identity.strict',
  'anonymity.judge_url': 'anon.judge',
  'speedtest.url': 'speed.url',
  'speedtest.max_bytes': 'settings.importFieldSpeedBytes',
  'speedtest.timeout_s': 'speed.timeCap',
};

function settingsImportField(field) {
  const target = /^targets\.([1-9]\d*)\.(name|url|method|statuses|contains|sha256|headers)$/.exec(field);
  if (target) {
    return t('settings.importFieldTargetProperty', {
      index: Number(target[1]).toLocaleString(lang), field: t('target.' + target[2])
    });
  }
  return t(Object.hasOwn(SETTINGS_IMPORT_FIELDS, field) ? SETTINGS_IMPORT_FIELDS[field] : 'settings.importPreviewField');
}

function settingsImportValue(field, kind, value) {
  const redacted = () => t('settings.importPreviewRedacted');
  if (field === 'speedtest.timeout_s' && value === null) return t('settings.importPreviewUnset');
  if (kind === 'count') {
    return Number.isInteger(value) ? t('settings.importPreviewCount', {count: value.toLocaleString(lang)}) : redacted();
  }
  if (kind === 'presence') return t(value === true ? 'settings.importPreviewSet' : 'settings.importPreviewUnset');
  if (kind !== 'value') return redacted();
  if (typeof value === 'boolean') return t(value ? 'settings.importPreviewOn' : 'settings.importPreviewOff');
  if (typeof value === 'number') {
    const options = {maximumFractionDigits: 12};
    if (field === 'min_success') options.style = 'percent';
    const label = value.toLocaleString(lang, options);
    if (['timeout', 'connect_timeout', 'speedtest.timeout_s'].includes(field)) return `${label} ${t('unit.sec')}`;
    if (field === 'watch') return `${label} ${t('unit.min')}`;
    return label;
  }
  if (typeof value !== 'string') return redacted();
  if (field === 'protocol') {
    if (value === 'all') return t('filter.allProtocols');
    if (['http', 'https', 'socks4', 'socks5'].includes(value)) return value.toUpperCase();
  }
  if (field === 'min_anonymity') {
    const keys = {any: 'anon.any', anonymous: 'anon.minAnonymous', elite: 'anon.minElite'};
    if (Object.hasOwn(keys, value)) return t(keys[value]);
  }
  if (field === 'request_profile' || field === 'sort') {
    const key = (field === 'request_profile' ? 'profile.' : 'sort.') + value;
    if (Object.hasOwn(messages.en, key)) return t(key);
  }
  if (field === 'countries' && /^(?:[A-Z]{2}(?:,[A-Z]{2})*)?$/.test(value)) {
    return value ? value.split(',').join(', ') : t('settings.importPreviewUnset');
  }
  if (field === 'collection' && /^(?:[A-Za-z0-9][A-Za-z0-9._:-]{0,127})?$/.test(value)) {
    return value || t('settings.importPreviewUnset');
  }
  if (/^targets\.\d+\.method$/.test(field) && ['GET', 'HEAD'].includes(value)) return value;
  return redacted();
}

function settingsImportRows(changes) {
  return changes.map(({field, kind, before, after}) => {
    const label = `<th scope="row">${esc(settingsImportField(field))}</th>`;
    if (kind === 'redacted') {
      return `<tr>${label}<td colspan="2">${esc(t('settings.importPreviewRedacted'))}</td></tr>`;
    }
    const oldValue = settingsImportValue(field, kind, before);
    const newValue = settingsImportValue(field, kind, after);
    const changed = oldValue === newValue ? ` · ${t('settings.importPreviewRedacted')}` : '';
    return `<tr>${label}<td>${esc(oldValue)}</td><td>${esc(newValue + changed)}</td></tr>`;
  }).join('');
}

function viewsImportRows(entries) {
  return entries.map(({name, final_name, action}) => {
    const actionLabel = t(action === 'skip' ? 'views.importPreviewSkip' : 'views.importPreviewAdd');
    return `<tr><th scope="row"><bdi>${esc(name)}</bdi></th><td><bdi>${esc(final_name)}</bdi></td>` +
      `<td>${esc(actionLabel)}</td></tr>`;
  }).join('');
}

function setupSettingsImport() {
  const opener = $('open-settings-import');
  const input = $('import-settings');
  const dialog = $('settings-import-dialog');
  if (!opener || !input || !dialog) return;
  const title = $('settings-import-title');
  const status = $('settings-import-status');
  const table = $('settings-import-diff');
  const rows = $('settings-import-changes');
  const warning = $('settings-import-warning');
  const cancel = $('settings-import-cancel');
  const retry = $('settings-import-retry');
  const apply = $('settings-import-apply');
  const labels = [title, apply, ...table.querySelectorAll('thead th')];
  let draft = null;
  const isCurrent = current => dialog.open && draft === current;

  function setImportLabels(views) {
    const keys = views ? ['views.importPreviewTitle', 'views.importPreviewApply', 'views.importPreviewIncoming',
      'views.importPreviewFinal', 'views.importPreviewAction'] : ['settings.importPreviewTitle',
      'settings.importPreviewApply', 'settings.importPreviewField', 'settings.importPreviewCurrent',
      'settings.importPreviewIncoming'];
    labels.forEach((node, index) => {
      node.dataset.i18n = keys[index];
      node.textContent = t(keys[index]);
    });
  }

  function showState(current, phase, message = '') {
    current.phase = phase;
    const entries = (current.views ? current.preview?.entries : current.preview?.changes) || [];
    table.hidden = !entries.length;
    rows.innerHTML = current.views ? viewsImportRows(entries) : settingsImportRows(entries);
    status.textContent = message;
    warning.hidden = !current.preview || !current.dirty;
    cancel.disabled = phase === 'saving';
    apply.hidden = !['ready', 'saving'].includes(phase);
    apply.disabled = phase !== 'ready';
    retry.hidden = phase !== 'retry';
    if (phase === 'retry') retry.focus();
    else if (phase === 'saving') status.focus();
  }

  async function preview(current) {
    if (!isCurrent(current) || ['checking', 'saving'].includes(current.phase)) return;
    current.preview = null;
    showState(current, 'checking', t('settings.importPreviewLoading'));
    if (!current.payload) {
      try {
        const parsed = JSON.parse(await current.file.text());
        if (!parsed || typeof parsed !== 'object' || Array.isArray(parsed)) throw new Error();
        if (!isCurrent(current)) return;
        if (parsed.kind === 'proxy-workbench-annotations') {
          showState(current, 'invalid', t('marksFile.wrongPicker'));
          return;
        }
        current.views = parsed.kind === 'proxy-workbench-saved-views';
        current.path = current.views ? '/api/views' : '/api/settings';
        current.payload = current.views ? {document: parsed} : {settings: parsed};
        current.file = null;
        setImportLabels(current.views);
      } catch {
        if (isCurrent(current)) showState(current, 'invalid', t('settings.importFileInvalid'));
        return;
      }
    }
    if (!current.views && settingsWritesInFlight) {
      showState(current, 'retry', t('settings.importPreviewBusy'));
      return;
    }
    try {
      const report = await api(current.path + '/import-preview', current.payload);
      if (!isCurrent(current)) return;
      current.dirty = !current.views && settingsFormIsDirty();
      const changed = (current.views ? report.added : report.changes).length > 0;
      current.preview = report;
      showState(current, changed || current.dirty ? 'ready' : 'unchanged',
        changed ? '' : t(current.views ? 'views.importPreviewUnchanged' : 'settings.importPreviewUnchanged'));
    } catch (error) {
      current.preview = null;
      if (isCurrent(current)) showState(current, 'retry', error.message);
    }
  }

  opener.onclick = () => input.click();
  document.querySelectorAll('[data-action="import-settings"]').forEach(field => {
    field.onchange = event => {
      const file = event.target.files[0];
      event.target.value = '';
      if (!file || document.querySelector('dialog[open]')) return;
      draft = {file};
      title.dataset.i18n = 'settings.importFileTitle';
      title.textContent = t(title.dataset.i18n);
      dialog.showModal();
      return preview(draft);
    };
  });
  cancel.onclick = () => dialog.close();
  dialog.addEventListener('cancel', event => {
    if (draft?.phase === 'saving') event.preventDefault();
  });
  dialog.addEventListener('close', () => {
    if (dialog.open) return;
    draft = null;
    opener.focus({preventScroll: true});
  });
  retry.onclick = () => draft && preview(draft);
  apply.onclick = async () => {
    const current = draft;
    if (!isCurrent(current) || current?.phase !== 'ready') return;
    if (!current.views && settingsWritesInFlight) {
      current.preview = null;
      showState(current, 'retry', t('settings.importPreviewBusy'));
      return;
    }
    if (!current.views && settingsFormIsDirty() && !current.dirty) {
      current.dirty = true;
      showState(current, 'ready', status.textContent);
      return;
    }
    showState(current, 'saving', t(current.views ? 'views.importPreviewSaving' : 'settings.importPreviewSaving'));
    try {
      const {preview_token, changes} = current.preview;
      const value = await api(current.path + '/import', {...current.payload, preview_token});
      if (current.views) {
        if (isCurrent(current)) dialog.close();
        toast(t('views.imported'));
        const {views} = await api('/api/views');
        renderSavedViews(views);
        return;
      }
      fill(value);
      if (isCurrent(current)) dialog.close();
      toast(t(changes.length ? 'toast.settingsImported' : 'settings.importPreviewUnchanged'));
      if (changes.some(({field}) => ['sources', 'source_selection', 'use_sources'].includes(field))) reloadCatalog();
    } catch (error) {
      current.preview = null;
      if (isCurrent(current)) showState(current, 'retry', error.message);
      else toast(error.message, true);
    }
  };
}
setupSettingsImport();
