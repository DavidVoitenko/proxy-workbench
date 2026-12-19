'use strict';

// Deleting local data used to be one click: the server removed the database,
// every generation and the logs, and only then printed what had gone.  The
// preview comes first, it says how many bytes are involved, and it can be
// cancelled without a single file being touched.
async function clearLocalData() {
  const box = $('cleanup-preview-box');
  try {
    const preview = await api('/api/maintenance/cleanup-preview');
    if (box) box.hidden = false;
    renderCleanupPreview(preview);
    await poll();
  } catch (error) {
    toast(error.message, true);
  }
}

function renderCleanupPreview(preview) {
  const list = $('cleanup-preview-list');
  const total = $('cleanup-preview-total');
  const remove = (preview && preview.remove) || [];
  const protectedFiles = (preview && preview.protected) || [];
  if (list) {
    const rows = remove.map(item => `<div class="maint-row">
        <span class="maint-name">${esc(item.name)}</span>
        <span class="maint-size">${esc(humanBytes(item.bytes))}</span>
      </div>`);
    const kept = protectedFiles.map(item => `<div class="maint-row is-kept">
        <span class="maint-name">${esc(item.name)}</span>
        <span class="maint-size">${esc(humanBytes(item.bytes))} — ${esc(item.reason)}</span>
      </div>`);
    list.innerHTML = rows.join('') + (kept.length
      ? `<h4 class="maint-subhead">${esc(t('maint.protected'))}</h4>${kept.join('')}`
      : '');
  }
  if (total) total.textContent = t('maint.total', {size: humanBytes(preview && preview.total_bytes)});
  toast(t('maint.cleanupAsked'));
}

const applyLocalCleanup = async () => {
  const button = $('cleanup-apply');
  button.disabled = true;
  try {
    const result = await api('/api/maintenance/cleanup', {});
    toast(t('maint.cleanupDone', {count: (result.removed || []).length}));
    const box = $('cleanup-preview-box');
    if (box) box.hidden = true;
    await poll();
  } catch (error) {
    toast(error.message, true);
  } finally {
    button.disabled = false;
  }
};

let localBackups = [];
let backupNotice = null;
let backupSkipped = null;
let backupsBusy = false;
let selectedRestoreBackup = null;
let restoreInputRevision = 0;
let restorePreviewRequest = null;
let restoreCheck = null;
let restoreBusy = false;

function listedRestoreBackup() {
  return selectedRestoreBackup && localBackups.find(backup =>
    backup.path === selectedRestoreBackup.path && backup.sha256 === selectedRestoreBackup.sha256);
}

function renderBackupComparison() {
  const panel = $('backup-comparison');
  panel.hidden = !backupSkipped || !(localBackups.length || backupSkipped.length);
  $('backup-rows').replaceChildren();
  $('backup-skipped').replaceChildren();
  if (panel.hidden) return;
  $('backup-verified').hidden = !localBackups.length;
  const rows = localBackups.map((backup, index) => {
    const row = document.createElement('tr');
    const radio = document.createElement('input');
    const date = new Date(backup.created_at * 1000).toLocaleString(lang);
    radio.type = 'radio';
    radio.name = 'compared-backup';
    radio.checked = backup.path === selectedRestoreBackup?.path;
    const filename = backup.path.split(/[/\\]/).pop();
    radio.setAttribute('aria-label', t('results.select') + ' ' + date + ' · ' + filename);
    row.title = filename;
    radio.onchange = () => {
      $('restore-backup').selectedIndex = index + 1;
      selectRestoreBackup();
    };
    row.insertCell().append(radio);
    row.insertCell().textContent = date;
    row.insertCell().textContent = backup.schema_version;
    for (const key of ['private_lists', 'private_entries', 'profiles', 'schedules']) {
      const value = backup.counts[key];
      row.insertCell().textContent = value == null ? '—' : fmt(value);
    }
    const hash = row.insertCell();
    hash.title = backup.sha256;
    hash.textContent = backup.sha256.slice(0, 12) + '…';
    return row;
  });
  $('backup-rows').replaceChildren(...rows);
  const reasons = {
    checksum_mismatch: 'maint.compareChanged', size_mismatch: 'maint.compareChanged',
    pending_changes: 'maint.compareChanged', invalid_manifest: 'maint.compareInvalid',
    invalid_database: 'maint.compareInvalid', incompatible_database: 'maint.compareInvalid',
    missing_file: 'maint.compareMissing', unreadable_file: 'maint.compareMissing',
  };
  $('backup-skipped').replaceChildren(...backupSkipped.map(item => {
    const line = document.createElement('p');
    line.className = 'hint';
    line.textContent = (item.name ? item.name + ' · ' : '') +
      t(reasons[item.reason] || 'maint.backupVerificationFailed') + ' (' + item.reason + ')';
    return line;
  }));
}

function renderLocalBackups() {
  const selector = $('restore-backup');
  if (!selector) return;
  const options = localBackups.map(backup => {
    const date = new Date(backup.created_at * 1000).toLocaleString(lang);
    const filename = backup.path.split(/[/\\]/).pop();
    return new Option(`${date} · ${humanBytes(backup.bytes)} · ${filename}`, backup.path);
  });
  selector.replaceChildren(selector.options[0], ...options);
  selector.value = listedRestoreBackup()?.path || '';
  selector.disabled = backupsBusy || !options.length;
  renderBackupComparison();
  renderRestoreCheck();
  $('backup-status').textContent = backupNotice?.message
    ?? (backupNotice ? t(backupNotice.key, backupNotice.values) : '');
}

async function loadBackups(create = false, compare = false) {
  if (backupsBusy || !$('restore-backup')) return;
  const createButton = $('backup-create');
  const refreshButton = $('backup-refresh');
  const compareButton = $('backup-compare');
  backupsBusy = createButton.disabled = refreshButton.disabled = compareButton.disabled = true;
  backupSkipped = null;
  if (compare || selectedRestoreBackup?.pair_id) {
    invalidateRestorePreview();
    if (selectedRestoreBackup) $('restore-source').value = '';
    selectedRestoreBackup = null;
  }
  if (compare) localBackups = [];
  backupNotice = {key: create ? 'maint.backupBusy' : compare ? 'maint.comparing' : 'maint.backupLoading'};
  renderLocalBackups();
  try {
    if (create) {
      const backup = await api('/api/maintenance/backup', {}, {timeoutMs: 120000});
      localBackups = [backup, ...localBackups.filter(item => item.path !== backup.path)];
      backupNotice = {key: 'maint.backupDone', values: {path: backup.path}};
    } else {
      const result = await api('/api/maintenance/backups', compare ? {compare: true} : {}, {timeoutMs: 120000});
      localBackups = result.backups;
      backupSkipped = compare ? result.skipped : null;
      backupNotice = localBackups.length ? null : {key: 'maint.backupEmpty'};
      if (compare && (localBackups.length || backupSkipped.length)) {
        backupNotice = {key: 'maint.compared', values: {verified: localBackups.length, skipped: backupSkipped.length}};
      }
      if (selectedRestoreBackup && !listedRestoreBackup()) {
        invalidateRestorePreview();
        backupNotice = {key: 'maint.backupSelectionChanged'};
      }
    }
  } catch (error) {
    backupNotice = {message: error.message};
  } finally {
    backupsBusy = createButton.disabled = refreshButton.disabled = compareButton.disabled = false;
    renderLocalBackups();
  }
}

function invalidateRestorePreview() {
  restoreInputRevision += 1;
  restorePreviewRequest = null;
  $('restore-apply').disabled = true;
  $('restore-preview-box').hidden = true;
  restoreCheck = null;
  renderRestoreCheck();
}

function restoreSourceChanged() {
  if (backupNotice?.key === 'maint.backupSelectionChanged') {
    backupNotice = localBackups.length ? null : {key: 'maint.backupEmpty'};
    renderLocalBackups();
  }
  if (backupSkipped) {
    $('backup-rows').querySelectorAll('input').forEach((radio, index) => {
      radio.checked = localBackups[index].path === selectedRestoreBackup?.path;
    });
  }
  invalidateRestorePreview();
}

function currentRestoreRequest() {
  const source = $('restore-source').value;
  const target = $('restore-target').value.trim();
  if (selectedRestoreBackup?.path === source) {
    const request = {source, target, backup_sha256: selectedRestoreBackup.sha256};
    if (selectedRestoreBackup.pair_id) request.pair_id = selectedRestoreBackup.pair_id;
    return request;
  }
  return {source: source.trim(), target};
}

const selectRestoreBackup = () => {
  const backup = localBackups.find(item => item.path === $('restore-backup').value);
  if (!backup) return;
  selectedRestoreBackup = backup;
  $('restore-source').value = backup.path;
  restoreSourceChanged();
};

const editRestoreSource = () => {
  selectedRestoreBackup = null;
  $('restore-backup').value = '';
  restoreSourceChanged();
};

function renderRestoreCheck() {
  const button = $('restore-verify');
  const box = $('restore-check');
  const output = $('restore-check-result');
  const request = currentRestoreRequest();
  box.hidden = !backupSkipped || !localBackups.length;
  button.disabled = restoreBusy || backupsBusy || !request.pair_id || !request.target;
  output.replaceChildren();
  if (!restoreCheck) return;
  output.textContent = t(restoreCheck.key);
  if (!restoreCheck.backup) return;
  for (const [label, value] of [['maint.sourceHash', restoreCheck.backup],
                                ['maint.restoredHash', restoreCheck.restored]]) {
    const line = document.createElement('span');
    line.className = 'maint-name';
    line.textContent = t(label) + ' · ' + (value || '—');
    output.append(document.createElement('br'), line);
  }
}

async function verifyRestore() {
  const request = currentRestoreRequest();
  if ($('restore-verify').disabled || !request.pair_id || !request.target) return;
  restoreBusy = $('restore-preview').disabled = true;
  invalidateRestorePreview();
  const revision = restoreInputRevision;
  restoreCheck = {key: 'maint.comparing'};
  renderRestoreCheck();
  try {
    const result = await api('/api/maintenance/backups', {compare:'restore', ...request}, {timeoutMs:120000});
    if (revision !== restoreInputRevision) return;
    const complete = result?.applied === false && result.backup_sha256 === request.backup_sha256 &&
      /^[a-f0-9]{64}$/.test(result.restored_sha256);
    const key = complete && result.ok === true && result.status === 'match' ? 'maint.restoreMatch'
      : complete && result.ok === false && result.status === 'different' ? 'maint.restoreDifferent'
      : 'maint.restoreUnknown';
    restoreCheck = {key, backup:request.backup_sha256, restored:complete ? result.restored_sha256 : null};
  } catch {
    if (revision === restoreInputRevision) restoreCheck = {key:'maint.restoreUnknown', backup:request.backup_sha256};
  } finally {
    restoreBusy = $('restore-preview').disabled = false;
    renderRestoreCheck();
  }
}

const previewRestore = async () => {
  const button = $('restore-preview');
  if (button.disabled) return;
  restoreBusy = button.disabled = true;
  invalidateRestorePreview();
  const revision = restoreInputRevision;
  const request = currentRestoreRequest();
  try {
    const preview = await api('/api/maintenance/restore-preview', request, {timeoutMs: 120000});
    if (restoreInputRevision !== revision) return;
    const box = $('restore-preview-box');
    if (box) box.hidden = false;
    const list = $('restore-preview-list');
    if (list) {
      list.innerHTML = (preview.files || []).map(item =>
        `<div class="maint-row"><span class="maint-name">${esc(item[0])}</span>
          <span class="maint-size">${esc(humanBytes(item[1]))}</span></div>`).join('');
    }
    const note = $('restore-preview-note');
    if (note) {
      note.textContent = (preview.conflicts || []).length
        ? t('maint.restoreConflicts', {names: (preview.conflicts || []).join(', ')})
        : t('maint.restoreNote', {size: humanBytes(preview.total_bytes), target: preview.target_path});
    }
    if (request.pair_id) {
      if (!preview.restore_sha256) throw new Error(t('maint.backupVerificationFailed'));
      request.restore_sha256 = preview.restore_sha256;
      const digest = document.createElement('span');
      digest.className = 'maint-name';
      digest.textContent = 'SHA-256 · ' + request.backup_sha256;
      note.append(document.createElement('br'), digest);
    }
    restorePreviewRequest = preview.ok && preview.total_bytes ? request : null;
    $('restore-apply').disabled = !restorePreviewRequest;
  } catch (error) {
    if (restoreInputRevision === revision) toast(error.message, true);
  } finally {
    restoreBusy = button.disabled = false;
    renderRestoreCheck();
  }
};

const applyRestore = async () => {
  const button = $('restore-apply');
  const request = restorePreviewRequest;
  if (button.disabled || !request) return;
  const current = currentRestoreRequest();
  if (request.source !== current.source || request.target !== current.target ||
      request.backup_sha256 !== current.backup_sha256 || request.pair_id !== current.pair_id) {
    invalidateRestorePreview();
    return;
  }
  restoreBusy = true;
  invalidateRestorePreview();
  const revision = restoreInputRevision;
  const previewButton = $('restore-preview');
  previewButton.disabled = true;
  try {
    const result = await api('/api/maintenance/restore', request, {timeoutMs: 120000});
    if (!result.verified || (request.pair_id && !/^[a-f0-9]{64}$/.test(result.restored_sha256))) {
      throw new Error(t('maint.backupVerificationFailed'));
    }
    if (revision === restoreInputRevision && request.pair_id) {
      restoreCheck = {key:'maint.restoreMatch', backup:request.backup_sha256, restored:result.restored_sha256};
    }
    const target = (result.preview && result.preview.target_path) || '';
    toast(t('maint.restoreDone', {target}));
  } catch (error) {
    if (revision === restoreInputRevision && request.pair_id) {
      restoreCheck = {key:'maint.restoreUnknown', backup:request.backup_sha256};
    }
    toast(error.message, true);
  } finally {
    restoreBusy = previewButton.disabled = false;
    renderRestoreCheck();
  }
};

let movePreviewRequest = null;
let moveInputRevision = 0;

function invalidateMovePreview() {
  moveInputRevision += 1;
  movePreviewRequest = null;
  $('move-apply').disabled = true;
  $('move-preview-box').hidden = true;
}

const previewDataMove = async () => {
  const button = $('move-preview');
  if (button.disabled) return;
  button.disabled = true;
  invalidateMovePreview();
  const revision = moveInputRevision;
  const target = $('move-target').value.trim();
  try {
    const preview = await api('/api/maintenance/data-path', {target, apply: false});
    if (revision !== moveInputRevision || target !== $('move-target').value.trim()) return;
    if (preview.ok && preview.review_sha256 && preview.total_bytes) {
      movePreviewRequest = {target, review_sha256: preview.review_sha256, apply: true};
    }
    const note = preview.conflicts.length
      ? t('maint.restoreConflicts', {names: preview.conflicts.join(', ')})
      : t('maint.moveNote', {size: humanBytes(preview.total_bytes), target: preview.target_path}) +
        ' · TXT × ' + fmt(preview.staged_inputs);
    $('move-preview-note').textContent = note;
    $('move-preview-box').hidden = false;
    $('move-apply').disabled = !movePreviewRequest;
  } catch (error) {
    if (revision === moveInputRevision) toast(error.message, true);
  } finally {
    button.disabled = false;
  }
};

const applyDataMove = async () => {
  const request = movePreviewRequest;
  if ($('move-apply').disabled || !request) return;
  invalidateMovePreview();
  const target = $('move-target');
  if (target.value.trim() !== request.target) return;
  $('move-preview').disabled = true;
  target.disabled = true;
  try {
    const result = await api('/api/maintenance/data-path', request);
    if (!result.applied || !result.verified || !result.backup_path || !result.target_path) {
      throw new Error(t('maint.backupVerificationFailed'));
    }
    const note = t('maint.moveDone', {
      target: result.target_path, note: t('maint.backupDone', {path: result.backup_path})
    });
    $('move-preview-note').textContent = note + ' · SHA-256 ' + result.backup_sha256;
    $('move-preview-box').hidden = false;
    toast(note);
  } catch (error) {
    toast(error.message, true);
  } finally {
    target.disabled = false;
    $('move-preview').disabled = false;
  }
};
