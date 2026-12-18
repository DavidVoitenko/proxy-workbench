(() => {
  'use strict';
  const header = document.getElementById('version-notice');
  const settings = document.getElementById('version-settings');
  if (!header || !settings) return;
  const path = '/api/version-notice';
  const node = (tag, text = '', className = '') => {
    const element = document.createElement(tag);
    element.className = className;
    element.textContent = text;
    return element;
  };
  const button = (text, click, kind = 'light') => {
    const element = node('button', text, 'button compact ' + kind);
    element.type = 'button';
    element.addEventListener('click', click);
    return element;
  };
  const dialog = node('dialog');
  dialog.id = 'version-details';
  dialog.setAttribute('aria-labelledby', 'version-title');
  document.body.append(dialog);

  // One tab may follow its own download to the backup dialog. No secrets
  // or installer tokens are retained here, in sessionStorage, or on disk.
  const installFlow = {};
  let data, timer, busy = false, sequence = 0, message = '';
  let fromMenu = location.search === '?notice=version' && location.hash === '#help';
  function revealSettings() {
    if (!fromMenu || !data || currentTab !== 'help') return;
    fromMenu = false;
    history.replaceState(null, '', location.pathname + '#help');
    settings.scrollIntoView({block: 'center'});
    if (data.available && !data.catalog?.available) details();
  }
  const available = () => uiLabel('notice.available', {version:data.version});

  function details() {
    const version = data.version;
    const heading = node('div', '', 'dialog-heading');
    const title = node('h2', available());
    title.id = 'version-title';
    heading.append(title, button(uiLabel('personal.close'), () => dialog.close()));
    // Release notes are untrusted text. Never parse markup or follow links in them.
    const notes = node('p', data.notes || uiLabel('notice.seeTheReleasePageForDetails'));
    notes.style.whiteSpace = 'pre-wrap';
    notes.style.overflowWrap = 'anywhere';
    const actions = node('div', '', 'button-row');
    const link = node('a', uiLabel('notice.downloadOnGithub'),
      'button primary');
    link.href = data.url;
    link.target = '_blank';
    link.rel = 'noopener noreferrer';
    actions.append(link, button(uiLabel('notice.skipThisVersion'),
      () => update({action: 'skip', version})));
    dialog.replaceChildren(heading, notes, actions);
    if (!dialog.open) dialog.showModal();
  }

  // Pin the two shipped lists, not user-supplied checksums. Git checkouts on
  // Windows can use CRLF, so only the list's line endings are normalized.
  const snapshots = new Map([
    ['3.2.0', '3607e6485a8acf75c50d7b0a64529186cbc2bb9e81531c2aa431182479ca34b5'],
    ['3.1.0', 'a9a80f20fec18ef21b005f730f8c2f1507165c882b147deb96ebaaac63f0c79d'],
  ]);
  const downloadLabel = (key, values) => uiLabel('downloadCheck.' + key, values);

  async function digest(bytes) {
    const hash = new Uint8Array(await crypto.subtle.digest('SHA-256', bytes));
    return Array.from(hash, byte => byte.toString(16).padStart(2, '0')).join('');
  }

  async function loadSnapshot(version) {
    if (!snapshots.has(version)) throw new Error();
    const response = await fetch('/checksums-v' + version + '.txt', {
      mode: 'same-origin', redirect: 'error', credentials: 'omit', cache: 'no-store'
    });
    if (!response.ok) throw new Error();
    const text = (await response.text()).replace(/\r\n/g, '\n');
    if (await digest(new TextEncoder().encode(text)) !== snapshots.get(version)) throw new Error();
    return new Map(text.trimEnd().split('\n').map(line => [line.slice(66), line.slice(0, 64)]));
  }

  function compareDownloads(entries, checked, whole) {
    const rows = checked.map(({name, actual, code}) => {
      if (code) return {name, code};
      const original = Array.from(entries.keys()).find(key => entries.get(key) === actual);
      const result = original === name ? 'match' : original ? 'renamed' :
        entries.has(name) ? 'changed' : 'unknown';
      return {name, actual, original, code: result};
    });
    if (whole) {
      const names = new Set(checked.map(row => row.name));
      for (const name of entries.keys()) {
        if (!names.has(name)) rows.push({name, code: 'missing'});
      }
    }
    return {rows, ok: checked.length > 0 && rows.every(row => row.code === 'match')};
  }

  // Keep the dialog independent of the version poll. Closing it discards all
  // selections and prevents a slow read from updating a subsequent check.
  function checkDownloads() {
    const panel = node('dialog');
    panel.id = 'download-check';
    panel.setAttribute('aria-labelledby', 'download-check-title');
    const heading = node('div', '', 'dialog-heading');
    const title = node('h2', downloadLabel('title'));
    title.id = 'download-check-title';
    const close = () => panel.close();
    heading.append(title, button(uiLabel('personal.close'), close));
    const version = node('select');
    for (const key of snapshots.keys()) version.append(node('option', key));
    const versionLabel = node('label');
    versionLabel.append(node('span', t('desk.version')), version);
    const all = node('input');
    all.type = 'checkbox';
    const allLabel = node('label', '', 'check-label');
    const scope = node('span');
    allLabel.append(all, scope);
    const controls = node('div', '', 'field-grid two');
    controls.append(versionLabel, allLabel);
    const files = node('input');
    files.type = 'file';
    files.multiple = true;
    const picker = node('label');
    picker.append(node('span', downloadLabel('choose')), files);
    const status = node('p');
    status.setAttribute('role', 'status');
    const list = node('ul');
    list.style.overflowWrap = 'anywhere';
    panel.append(heading, node('p', downloadLabel('limits'), 'hint'), controls, picker, status, list);
    document.body.append(panel);
    document.addEventListener('pwb:language', close);
    panel.addEventListener('close', () => {
      document.removeEventListener('pwb:language', close);
      panel.remove();
    });
    panel.showModal();

    let entries, checked;
    function report() {
      list.replaceChildren();
      const {rows, ok} = compareDownloads(entries, checked, all.checked);
      for (const {name, code, actual, original} of rows) {
        const item = node('li');
        // A filename may contain markup, bidi overrides or line breaks.
        const safe = name.replace(/[\u0000-\u001f\u007f-\u009f\u202a-\u202e\u2066-\u2069]/g, '�');
        item.append(node('bdi', safe), node('strong', ' · ' + downloadLabel(code, {original})));
        if (actual) {
          const hashes = node('details');
          hashes.append(node('summary', 'SHA-256'), node('div', downloadLabel('actual') + ' ' + actual));
          if (entries.has(name)) hashes.append(node('div', downloadLabel('expected') + ' ' + entries.get(name)));
          item.append(hashes);
        }
        list.append(item);
      }
      status.textContent = ok ? downloadLabel(all.checked ? 'complete' : 'selected', {count: checked.length})
        : checked.length ? downloadLabel('failed') : '';
    }

    async function reset() {
      checked = [];
      files.value = '';
      list.replaceChildren();
      scope.textContent = '';
      files.disabled = all.disabled = version.disabled = true;
      status.textContent = uiLabel('notice.checking');
      try {
        entries = await loadSnapshot(version.value);
        scope.textContent = downloadLabel('whole', {count: entries.size});
        files.disabled = all.disabled = false;
        report();
      } catch {
        status.textContent = downloadLabel('unavailable');
      } finally {
        version.disabled = false;
      }
    }

    // A repeat selection of the same path must read a new File snapshot.
    files.addEventListener('click', () => {
      files.value = '';
      checked = [];
      report();
    });
    files.addEventListener('change', async () => {
      checked = [];
      list.replaceChildren();
      if (files.files.length > 64) {
        status.textContent = downloadLabel('tooMany');
        files.value = '';
        return;
      }
      const batch = Array.from(files.files);
      const names = batch.map(file => file.name);
      files.disabled = all.disabled = version.disabled = true;
      // Web Crypto reads a whole file. Bound memory and hash sequentially.
      for (const [index, file] of batch.entries()) {
        if (!panel.open) return;
        status.textContent = uiLabel('notice.checking') + ' ' + (index + 1) + '/' + batch.length;
        const name = file.name;
        if (names.indexOf(name) !== names.lastIndexOf(name)) {
          checked.push({name, code: 'duplicate'});
          continue;
        }
        try {
          if (file.size > 512 * 1024 * 1024) throw new Error();
          const actual = await digest(await file.arrayBuffer());
          checked.push({name, actual});
        } catch {
          checked.push({name, code: 'unreadable'});
        }
      }
      if (!panel.open) return;
      files.disabled = all.disabled = version.disabled = false;
      report();
    });
    all.addEventListener('change', report);
    version.addEventListener('change', reset);
    reset();
  }

  function render() {
    if (!data) return;
    header.hidden = !data.available;
    header.replaceChildren();
    if (data.available) {
      header.append(button(available(), details));
    } else if (dialog.open) dialog.close();

    const enabled = node('input');
    enabled.type = 'checkbox';
    enabled.checked = data.enabled;
    enabled.disabled = busy;
    enabled.addEventListener('change', () => update({action: 'configure', enabled: enabled.checked}));
    const label = node('label', '', 'check-label');
    label.append(enabled, node('span', uiLabel('notice.checkGithubDaily')));
    const hint = node('p', uiLabel('notice.githubReceivesARequestForThe'), 'hint');
    const check = button(uiLabel('notice.checkNow'),
      () => update({action: 'refresh'}));
    check.disabled = busy || data.checking;
    const actions = node('div', '', 'button-row');
    actions.append(check, button(downloadLabel('title'), checkDownloads));
    if (data.available) actions.append(button(available(), details));
    const status = node('p', message || (data.checking ? uiLabel('notice.checking') : ''), 'hint');
    status.setAttribute('role', 'status');
    const title = uiLabel('notice.versionNotifications');
    settings.replaceChildren(node('h3', title + ' · ' + data.current_version), label, hint, actions, status);
    globalThis.pwbDesktopUpdates?.({data: data.catalog, settings, header, button, node, busy, update, installFlow});
  }

  async function update(payload, guided = false) {
    if (busy) return;
    if (payload && !guided) delete installFlow.waiting;
    const ticket = ++sequence;
    clearTimeout(timer);
    if (payload) {
      busy = true;
      message = payload.action === 'refresh' ? uiLabel('notice.checking') : '';
      render();
    }
    try {
      const result = await api(path, payload);
      if (ticket !== sequence) return;
      if (result.available && (!/^\d+\.\d+\.\d+$/.test(result.version) ||
          result.url !== 'https://github.com/DavidVoitenko/proxy-workbench/releases/tag/v' + result.version)) {
        throw new Error('Invalid release');
      }
      if (dialog.open && result.version !== data?.version) dialog.close();
      if (!payload && data?.checked_at !== result.checked_at) message = '';
      data = result;
      if (payload?.action === 'refresh') {
        message = result.error ? uiLabel('notice.checkFailedTryAgainLater') :
          result.checking || result.available ? '' : result.version === result.skipped_version ?
            uiLabel('notice.versionSkipped') :
            uiLabel('notice.youHaveTheLatestVersion');
      }
    } catch {
      delete installFlow.waiting;
      if (payload) {
        if (dialog.open) dialog.close();
        message = uiLabel('notice.couldNotCompleteTheRequestTry');
        if (payload.action === 'configure' || payload.action.startsWith('catalog-')) {
          try { data = await api(path); } catch { /* retain the last known setting */ }
        }
      }
    } finally {
      if (ticket === sequence) {
        busy = false;
        render();
        revealSettings();
        // These are local status reads. Only the server schedules remote checks.
        const active = data?.checking || data?.catalog?.checking;
        if (data?.enabled || data?.catalog?.enabled || data?.catalog?.available || active || !data) {
          timer = setTimeout(() => update(), active || payload?.enabled ? 1000 : 60000);
        }
      }
    }
  }

  document.addEventListener('pwb:tab', revealSettings);
  document.addEventListener('pwb:language', () => {
    message = '';
    render();
    if (dialog.open) details();
  });
  document.addEventListener('visibilitychange', () => {
    if (document.hidden) delete installFlow.waiting;
    else update();
  });
  update();
})();
