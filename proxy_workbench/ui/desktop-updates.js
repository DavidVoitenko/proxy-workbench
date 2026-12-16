// Rendered by the existing authenticated version-notice poll. Never open a file or URL.
globalThis.pwbDesktopUpdates = ({data, settings, header, button, node, busy, update}) => {
  if (!data) return;
  const label = (name, values) => uiLabel('signedUpdate.' + name, values);
  const title = node('h4', label('title'));
  const consent = node('label', '', 'check-label');
  const box = node('input');
  box.type = 'checkbox';
  box.checked = data.enabled;
  box.disabled = busy;
  box.addEventListener('change', () => update({action: 'catalog-configure', enabled: box.checked}));
  consent.append(box, node('span', label('daily')));
  const row = node('div', '', 'button-row');
  const check = button(label('check'), () => update({action: 'catalog-check'}));
  check.disabled = busy || data.checking;
  row.append(check);
  const status = node('p', '', 'hint');
  status.setAttribute('role', 'status');
  let message = '';
  if (data.downloading) message = label('downloading');
  else if (data.checking) message = uiLabel('notice.checking');
  else if (data.publisher_verified && data.version) {
    message = label(data.available ? 'available' : 'current', {version: data.version});
    if (data.available) {
      header.hidden = false;
      header.append(button(message, () => {
        showTab('help');
        settings.scrollIntoView({block: 'center'});
      }));
      if (!data.package_verified) {
        const download = button(label('download'), () => {
          const {version, size, artifact, sha256, key_id} = data;
          if (!window.confirm(label('confirmDownload', {version, size}) + '\n' + artifact + '\nSHA-256 ' + sha256)) return;
          update({action: 'catalog-download', confirm: true, version, size, artifact, sha256, key_id});
        });
        download.disabled = busy;
        row.append(download);
      }
      if (data.code === 'downloaded') message += ' · ' + label('downloaded');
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
    message = label('failed') + ' · ' + data.code;
  }
  if (data.checked_at != null) message += ' · ' + new Date(data.checked_at * 1000).toLocaleString();
  if (data.save_failed) message += ' · ' + uiLabel('notice.couldNotCompleteTheRequestTry');
  status.textContent = message;
  settings.append(title, node('p', label('setup'), 'hint'), consent, row, status);
  if (data.publisher_verified && data.available) {
    const details = node('p', data.artifact + ' · ' + label('size', {size: data.size}) +
      ' · SHA-256 ' + data.sha256 + ' · Ed25519 ID ' + data.key_id, 'hint');
    details.style.overflowWrap = 'anywhere';
    settings.append(details, node('p', label(data.package_verified ? 'verified' : 'unverified'), 'hint'));
  }
};
