// Rendered by the existing authenticated version-notice poll. Never open a file or URL.
globalThis.pwbDesktopUpdates = ({data, settings, header, button, node, busy, update, installFlow = {}}) => {
  const waiting = installFlow.waiting;
  const settled = !busy && !data?.checking && !data?.downloading;
  if (!data || settled || data.closing) delete installFlow.waiting;
  if (!data) return;
  const selection = () => JSON.stringify([data.checked_at, data.version, data.artifact,
    data.size, data.sha256, data.key_id]);
  const label = (name, values) => uiLabel('signedUpdate.' + name, values);
  const title = node('h4', label('title'));
  if (data.closing) {
    settings.append(title, node('p', label(data.closing_mirror ? 'mirrorClosing' : data.closing_mac ? 'closingMac' : 'closing'), 'hint'));
    return;
  }
  const daily = (key, action, checked) => {
    const consent = node('label', '', 'check-label');
    const box = node('input');
    box.type = 'checkbox';
    box.checked = checked;
    box.disabled = busy;
    box.addEventListener('change', () => update({action, enabled: box.checked}));
    consent.append(box, node('span', label(key)));
    return consent;
  };
  const row = node('div', '', 'button-row');
  if (!data.remote || data.cached) {
    const check = button(label('check'), () => update({action: 'catalog-check'}));
    check.disabled = busy || data.checking;
    row.append(check);
  }
  const status = node('p', '', 'hint');
  status.setAttribute('role', 'status');
  let message = '';
  if (data.mirror_fetching) message = label('mirrorFetching');
  else if (data.downloading) message = label('downloading');
  else if (data.checking) message = uiLabel('notice.checking');
  else if (data.publisher_verified && data.version) {
    message = label(data.available ? 'available' : 'current', {version: data.version});
    if (data.available) {
      header.hidden = false;
      header.append(button(message, () => {
        showTab('help');
        settings.scrollIntoView({block: 'center'});
      }));
      const confirmedAction = (title, prompt, action, combined = false) => {
        const caption = combined ? label('download') + ' + ' + label(title) : label(title);
        const control = button(caption, () => {
          const {version, size, artifact, sha256, key_id} = data;
          const confirm = key => window.confirm(label(key, {version, size}) +
            '\n' + artifact + '\nSHA-256 ' + sha256 + '\nEd25519 ID ' + key_id);
          if (combined && !confirm('confirmDownload')) return;
          if (!confirm(prompt)) return;
          const request = {action, confirm: true, version, size, artifact, sha256, key_id};
          if (combined) request.confirm_signature = true;
          update(request);
        });
        control.disabled = busy;
        row.append(control);
      };
      if (data.guided_update && data.signature_download && data.remote && !data.package_verified) {
        const upgrade = button(label('updateNow', {version:data.version}), () => {
          const {version, size, artifact, sha256, key_id} = data;
          const macOS = artifact.endsWith('.dmg');
          const consent = [label('confirmDownload', {version, size}),
            label(macOS ? 'confirmMac' : 'confirmWindows', {version, size}),
            label('reviewNext'), artifact, 'SHA-256 ' + sha256, 'Ed25519 ID ' + key_id];
          if (!window.confirm(consent.join('\n\n'))) return;
          installFlow.waiting = {selection:selection(), started:Date.now()};
          update({action: macOS ? 'catalog-download-macos' : 'catalog-download-windows',
            version, size, artifact, sha256, key_id, confirm:true, confirm_signature:true}, true);
        }, 'primary');
        upgrade.disabled = busy || data.installation?.restore_state === 'working';
        row.append(upgrade);
      }
      const combined = !data.package_verified;
      if (combined) confirmedAction('download', 'confirmDownload', 'catalog-download');
      if (!combined || data.signature_download) {
        if (data.artifact.endsWith('.dmg')) {
          confirmedAction('verifyMac', 'confirmMac', combined ? 'catalog-download-macos' : 'catalog-verify-macos', combined);
        } else if (data.artifact.endsWith('-windows-x64-setup.exe')) {
          confirmedAction('verifyWindows', 'confirmWindows', combined ? 'catalog-download-windows' : 'catalog-verify-windows', combined);
        }
      }
      const mac = data.macos_verified && data.artifact.endsWith('.dmg');
      if ((mac || data.windows_verified) && data.install_token) {
        const prepare = label(mac ? 'prepareMac' : 'prepareWindows');
        const backupDialog = () => {
          const {version, size, artifact, sha256, key_id, install_token} = data;
          const dialog = node('dialog');
          dialog.setAttribute('aria-label', prepare);
          const details = node('p', artifact + ' · SHA-256 ' + sha256, 'hint');
          details.style.overflowWrap = 'anywhere';
          const signer = mac ? 'Apple Team ID ' + data.developer_team : 'Windows SHA-256 ' + data.certificate_sha256;
          const publisher = node('p', signer, 'hint');
          publisher.style.overflowWrap = 'anywhere';
          dialog.append(node('h3', prepare), details, publisher,
            node('p', label(mac ? 'prepareMacHint' : 'prepareHint', {version})));
          const secret = (key) => {
            const field = node('label', label(key));
            const input = node('input');
            input.type = 'password';
            input.autocomplete = 'new-password';
            input.maxLength = 1024;
            field.append(input);
            dialog.append(field);
            return input;
          };
          const first = secret('passphrase');
          const second = secret('repeatPassphrase');
          const error = node('p', '', 'hint');
          error.setAttribute('role', 'alert');
          const actions = node('div', '', 'button-row');
          actions.append(button(label('cancelInstall'), () => dialog.close()),
            button(label('closeAndBackup'), () => {
              const passphrase = first.value;
              if (!passphrase.trim() || Array.from(passphrase).length < 12 || passphrase !== second.value) {
                error.textContent = label('invalidPassphrase');
                return;
              }
              dialog.close();
              const selection = mac ? {action: 'catalog-open-macos', developer_team: data.developer_team} :
                {action: 'catalog-install-windows', certificate_sha256: data.certificate_sha256};
              update({...selection, confirm: true, version, size, artifact, sha256, key_id, install_token, passphrase});
            }));
          dialog.append(error, actions);
          dialog.addEventListener('close', () => {
            first.value = second.value = '';
            dialog.remove();
          }, {once: true});
          document.body.append(dialog);
          dialog.showModal();
        };
        const install = button(prepare, backupDialog);
        install.disabled = busy || data.installation?.restore_state === 'working';
        row.append(install);
        if (waiting && settled && !install.disabled && data.remote && data.downloaded &&
            data.package_verified && !data.download_failed && waiting.selection === selection() &&
            !document.hidden && !document.querySelector('dialog[open]')) {
          const elapsed = Date.now() - waiting.started;
          if (elapsed >= 0 && elapsed < 600000) backupDialog();
        }
      }
      if (data.code === 'downloaded' || data.downloaded) message += ' · ' + label('downloaded');
      if (data.download_failed) {
        message += ' · ' + (data.code === 'output_exists' ? label('exists') : label('downloadFailed') + ' · ' + data.code);
      }
      const preview = button(label('verify'), () => update({
        action: 'catalog-preview', version: data.version, sha256: data.sha256
      }));
      preview.disabled = busy;
      row.append(preview);
    }
  } else if (data.code && data.code !== 'unchecked') {
    message = data.remote && data.code === 'check_required' ? label('wait') :
      label(data.remote && !data.cached ? 'remoteFailed' : 'failed') + ' · ' + data.code;
  }
  if (data.checked_at != null) message += ' · ' + new Date(data.checked_at * 1000).toLocaleString();
  if (data.save_failed) message += ' · ' + uiLabel('notice.couldNotCompleteTheRequestTry');
  status.textContent = message;
  settings.append(title);
  const installation = data.installation;
  if (installation) {
    const keys = {
      checking: 'installChecking', installed: 'installSuccess', previous: 'installPrevious',
      version_mismatch: 'installVersionMismatch', publisher_mismatch: 'installPublisherMismatch',
      unverified: 'installUnverified', invalid_receipt: 'installInvalid'
    };
    const outcome = node('p', label(keys[installation.code] || 'installInvalid', installation));
    outcome.setAttribute('role', 'status');
    settings.append(outcome);
    if (installation.code === 'installed') {
      const results = {
        ready: 'installDataReady', changed: 'installDataChanged', missing: 'installDataMissing',
        legacy: 'installDataLegacy', unavailable: 'installDataUnavailable'
      };
      const database = node('p', label(results[installation.database] || 'installDataUnavailable'));
      database.setAttribute('role', 'status');
      settings.append(database);
    }
    if (installation.code !== 'checking' && (installation.code !== 'installed' || installation.database !== 'ready')) {
      header.hidden = false;
      header.append(button(label('installAttention'), () => {
        showTab('help');
        outcome.scrollIntoView({block: 'center'});
      }));
    }
    if (installation.code !== 'checking') {
      const recovery = node('details');
      recovery.append(node('summary', label('installRecovery')));
      if (installation.recovery_sha256) {
        const point = node('p', label('installPoint', installation) + ' · SHA-256 ' + installation.recovery_sha256);
        point.style.overflowWrap = 'anywhere';
        recovery.append(point);
      }
      if (installation.restore_token) {
        const restore = button(label('restore'), () => {
          const dialog = node('dialog');
          dialog.setAttribute('aria-label', label('restore'));
          dialog.append(node('h3', label('restore')), node('p', label('restoreHint')));
          const field = (key, type = 'text') => {
            const caption = node('label', label(key, installation));
            const input = node('input');
            input.type = type;
            input.autocomplete = 'off';
            input.spellcheck = false;
            caption.append(input);
            dialog.append(caption);
            return input;
          };
          const code = field('restoreId');
          const digest = field('restoreDigest');
          const password = field('restorePassword', 'password');
          const error = node('p', '', 'hint');
          error.setAttribute('role', 'alert');
          const actions = node('div', '', 'button-row');
          actions.append(button(label('cancelInstall'), () => dialog.close()),
            button(label('restoreConfirm'), () => {
              const point_id = code.value.trim().toLowerCase();
              const sha256 = digest.value.trim().toLowerCase();
              const passphrase = password.value;
              const length = Array.from(passphrase).length;
              if (!/^[a-f0-9]{16}$/.test(point_id) || sha256 !== installation.recovery_sha256 ||
                  !passphrase.trim() || length < 12 || length > 1024) {
                error.textContent = label('restoreInvalid');
                return;
              }
              password.value = '';
              dialog.close();
              update({action: 'catalog-restore', confirm: true, point_id, sha256, passphrase,
                restore_token: installation.restore_token});
            }));
          dialog.append(error, actions);
          dialog.addEventListener('close', () => {
            password.value = '';
            dialog.remove();
          }, {once: true});
          document.body.append(dialog);
          dialog.showModal();
        });
        restore.disabled = busy;
        recovery.append(restore);
      }
      if (installation.restore_state) {
        const messages = {working: 'restoreWorking', done: 'restoreDone', failed: 'restoreFailed'};
        const report = node('p', label(messages[installation.restore_state], installation));
        report.setAttribute('role', 'status');
        recovery.open = true;
        recovery.append(report);
      }
      if (!['working', 'done'].includes(installation.restore_state)) {
        recovery.append(node('p', label('installRecoveryHint'), 'hint'));
      }
      settings.append(recovery);
    }
  }
  settings.append(node('p', label('setup'), 'hint'),
    daily('daily', 'catalog-configure', data.enabled && !data.remote),
    daily('remote', 'catalog-remote', data.remote), row, status);
  if (data.available && data.publisher_verified && data.remote && data.release_notes) {
    const notes = node('details');
    const text = node('p', data.release_notes, 'hint');
    text.style.whiteSpace = 'pre-wrap';
    text.style.overflowWrap = 'anywhere';
    notes.append(node('summary', label('releaseText')), text);
    settings.append(notes);
  }
  if (data.mirror_supported) {
    settings.append(node('p', label('mirrorHint'), 'hint'));
    const controls = node('div', '', 'button-row');
    const plan = button(label('mirrorPlan'), () => update({action: 'catalog-mirror-plan'}));
    const inspect = button(label('mirrorCheck'), () => update({action: 'catalog-mirror-check'}));
    plan.disabled = inspect.disabled = busy || data.checking || data.remote;
    controls.append(plan, inspect);
    const mirror = data.mirror;
    if (mirror && !data.remote && !data.checking) {
      const report = node('p', '', 'hint');
      report.setAttribute('role', 'status');
      report.style.overflowWrap = 'anywhere';
      if (mirror.fetch_token) {
        const {version, artifact, catalog_sha256, key_id, mirrors, fetch_token} = mirror;
        const details = ['v' + version, artifact, 'updates.json SHA-256 ' + catalog_sha256,
          'Ed25519 ID ' + key_id, ...mirrors];
        report.textContent = details.join(' · ');
        const fetch = button(label('mirrorFetch'), () => {
          if (window.confirm(details.join('\n') + '\n\n' + label('mirrorFetchConfirm'))) {
            update({action: 'catalog-mirror-fetch', confirm: true, fetch_token});
          }
        });
        fetch.disabled = busy;
        controls.append(fetch);
      } else if (mirror.publisher_verified && mirror.package_verified && mirror.stage_token) {
        const {version, artifact, sha256, catalog_sha256, key_id, size, stage_token} = mirror;
        const platform = artifact.endsWith('.exe') ? 'Windows x64' :
          artifact.endsWith('arm64.dmg') ? 'macOS ARM64' : 'macOS x86_64';
        const details = [label('mirrorReady', {version, platform}), artifact + ' · ' + label('size', {size}),
          'SHA-256 ' + sha256, 'updates.json SHA-256 ' + catalog_sha256, 'Ed25519 ID ' + key_id];
        report.textContent = details.join(' · ');
        const stage = button(label('mirrorStage'), () => {
          if (window.confirm(details.join('\n') + '\n\n' + label('mirrorConfirm'))) {
            update({action: 'catalog-mirror-stage', confirm: true, stage_token});
          }
        });
        stage.disabled = busy;
        controls.append(stage);
      } else {
        report.textContent = label('mirrorFailed') + ' · ' + mirror.code;
      }
      settings.append(report);
    }
    settings.append(controls);
  }
  if (data.publisher_verified && data.available) {
    const details = node('p', data.artifact + ' · ' + label('size', {size: data.size}) +
      ' · SHA-256 ' + data.sha256 + ' · Ed25519 ID ' + data.key_id, 'hint');
    details.style.overflowWrap = 'anywhere';
    let hint = label(data.package_verified ? 'verified' : 'unverified');
    if (data.macos_verified === true) hint = label(data.install_token ? 'macReady' : 'macVerified', {team: data.developer_team});
    if (data.macos_verified === false) {
      hint = label(data.code === 'macos_signed_app_required' ? 'macAppRequired' : 'macFailed') + ' · ' + data.code;
    }
    if (data.windows_verified === true) hint = label(data.install_token ? 'windowsReady' : 'windowsVerified', {certificate: data.certificate_sha256});
    if (data.windows_verified === false) {
      const reason = data.code === 'windows_signed_app_required' ? 'windowsAppRequired' :
        data.code === 'windows_tool_unavailable' ? 'windowsToolRequired' : 'windowsFailed';
      hint = label(reason) + ' · ' + data.code;
    }
    const note = node('p', hint, 'hint');
    note.style.overflowWrap = 'anywhere';
    settings.append(details, note);
  }
};
