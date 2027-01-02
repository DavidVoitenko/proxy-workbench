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
  // New versions are told in the Telegram channel. Its address comes from project-links.js in app.js; a page
  // without it shows no link. The browser opens it only on a press.
  const channel = () => {
    const address = typeof PROJECT_LINKS === 'object' ? PROJECT_LINKS?.channel : '';
    if (typeof address !== 'string' || !address.startsWith('https://t.me/')) return [];
    const link = node('a', uiLabel('links.channel'), 'button light compact');
    link.href = address;
    link.target = '_blank';
    link.rel = 'noopener noreferrer';
    return [link];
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
    if (data.available && !data.own && !data.catalog?.available) details();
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
      () => update({action: 'skip', version})), ...channel());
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

  // The installed application updates itself. One switch, one sentence, one button.
  const own = (key, values) => uiLabel('selfUpdate.' + key, values);
  const ownReasons = {offline: 'offline', not_ready: 'notReady', cut: 'cut', no_space: 'space',
    wrong_checksum: 'wrong', bad_release: 'untrusted', unsafe_address: 'untrusted', not_signed: 'untrusted', in_use: 'inUse'};
  let restarting = null;

  function ownSentence(state) {
    const {phase, version, code} = state;
    if (phase === 'looking') return uiLabel('notice.checking');
    if (phase === 'downloading') return own('downloading', {version: version || '', share: state.progress || 0});
    if (phase === 'installing') return own('restarting', {version});
    const reason = code ? own(ownReasons[code] || 'failed') + ' ' : '';
    if (phase === 'by_hand') return own(state.kind === 'macos-app' ? 'byHandMac' : 'byHand', {version});
    if (phase === 'ready') return reason + own(state.auto && !code ? 'ready' : 'readyOff', {version});
    if (phase === 'available') return reason + uiLabel('notice.available', {version}) + '.';
    if (reason) return reason;
    if (state.updated) return own('done', {version: state.current});
    return phase === 'current' ? uiLabel('notice.youHaveTheLatestVersion') : '';
  }

  // Whether the update has worked is said once, wherever the person is: the page opens again on its own.
  function tellOnce({code, failed, updated, current}) {
    const back = code === 'does_not_start' && failed, news = back ? 'back ' + failed : updated ? 'new ' + current : '';
    if (!news || typeof toast !== 'function') return;
    try {
      if (localStorage.getItem('proxy-workbench-update-told-v1') === news) return;
      localStorage.setItem('proxy-workbench-update-told-v1', news);
    } catch { return; }
    toast(back ? own('failed') : own('done', {version: current}), Boolean(back));
  }

  // The old program ends, so its last answer may never come. A new instance on the same address is the end of it.
  async function instance() {
    const reply = await fetch('/', {method: 'HEAD', cache: 'no-store', credentials: 'omit'});
    return reply.headers.get('X-Workbench-Instance');
  }

  async function installNow() {
    const {version, phase} = data.own;
    if (phase !== 'by_hand') {
      try { restarting = {before: await instance(), version, until: Date.now() + 900000}; } catch { return; }
    }
    return update({action: 'self-install'});      // True when this program is leaving now.
  }

  // A new version out of a file without internet, see open-kit.js. The service has saved and checked it, here it is installed
  // like every other one. The portable folder of Windows needs another file than such a kit has.
  globalThis.pwbKitUpdate = {
    can: () => Boolean(data?.own?.can_install) && ['windows-setup', 'macos-app', 'appimage'].includes(data.own.kind),
    async run(version) {
      await update({action: 'self-kit', version});
      const phase = data?.own?.version === version ? data.own.phase : '';
      if (!['ready', 'by_hand'].includes(phase)) return '';
      const leaving = await installNow();
      // `by_hand`: the file is open now, and the person does the rest. Otherwise nothing may look as if it went on.
      return phase === 'by_hand' ? data?.own?.phase === phase ? phase : '' : leaving ? phase : '';
    }
  };

  function waitForNewVersion() {
    if (typeof programClosed === 'object') programClosed.expected();          // This window says it better: a new version is coming.
    clearTimeout(timer);
    sequence++;
    const text = node('p', own('restarting', {version: restarting.version}));
    text.setAttribute('role', 'status');
    dialog.replaceChildren(text);
    dialog.oncancel = event => event.preventDefault();
    if (!dialog.open) dialog.showModal();
    const slow = Date.now() + 180000;
    let same = 0;
    const look = async () => {
      try {
        const now = await instance();
        // The old program still answers after a minute, so it did not leave. The page says what is the matter.
        same = now === restarting.before ? same + 1 : 0;
        if (now && now !== restarting.before || same > 60) return location.reload();
      } catch { same = 0; /* It is on its way. */ }
      if (Date.now() > slow) text.textContent = own('slow');
      setTimeout(look, 1000);
    };
    look();
    return true;
  }

  function showSettings() {
    showTab('help');
    settings.scrollIntoView({block: 'center'});
  }

  function ownSourceName(code) {
    if (code === 'github') return 'GitHub';
    if (code === 'github_raw') return 'GitHub raw';
    if (code === 'jsdelivr') return 'jsDelivr';
    if (code === 'proxyworkbench') return 'proxyworkbench.com';
    if (code === 'custom') return t('diag.sourceCustom');
    if (code === 'mirror') return t('diag.sourceMirror');
    return '';
  }

  function validFallbackMirror(mirror) {
    if (!mirror) return true;
    if (/\s/.test(mirror) || mirror.length > 512) return false;
    if (!/^https:\/\/[a-z0-9.-]+(?:\/[A-Za-z0-9._~/-]*)?$/i.test(mirror)) return false;
    const afterScheme = mirror.slice('https://'.length);
    const slashAt = afterScheme.indexOf('/');
    const host = slashAt === -1 ? afterScheme : afterScheme.slice(0, slashAt);
    const rest = slashAt === -1 ? '' : afterScheme.slice(slashAt);
    if (!host.includes('.') || /^\d+(?:\.\d+)*$/.test(host) || host.startsWith('.') || host.endsWith('.')) return false;
    if (rest) {
      const trimmed = rest.replace(/\/+$/, '');
      if (trimmed && trimmed.slice(1).split('/').some(seg => !seg || seg === '.' || seg === '..')) return false;
    }
    return true;
  }

  function buildFallbackBox(fbState) {
    const enabledVal = fallbackDraft ? fallbackDraft.enabled : Boolean(fbState.enabled);
    const mirrorVal = fallbackDraft ? fallbackDraft.mirror : (fbState.custom_mirror || '');
    const fallbackBox = node('details');
    fallbackBox.id = 'self-fallback-box';
    fallbackBox.open = fallbackOpen;
    fallbackBox.style.marginTop = '10px';
    fallbackBox.addEventListener('toggle', () => { fallbackOpen = fallbackBox.open; });
    fallbackBox.append(node('summary', own('fallbackTitle')));
    const hint = node('p', own('fallbackHint'), 'hint');
    hint.style.marginTop = '6px';
    const fbToggle = node('input');
    fbToggle.type = 'checkbox';
    fbToggle.id = 'self-fallback-enabled';
    fbToggle.checked = enabledVal;
    fbToggle.disabled = busy;
    const fbLabel = node('label', '', 'check-label');
    fbLabel.style.marginTop = '8px';
    fbLabel.append(fbToggle, node('span', own('fallbackToggle')));
    const mirrorLabel = node('label');
    mirrorLabel.style.display = 'block';
    mirrorLabel.style.marginTop = '8px';
    mirrorLabel.append(node('span', own('customMirror')));
    const mirrorInput = node('input');
    mirrorInput.type = 'url';
    mirrorInput.id = 'self-fallback-mirror';
    mirrorInput.maxLength = 512;
    mirrorInput.placeholder = 'https://…';
    mirrorInput.spellcheck = false;
    mirrorInput.dir = 'ltr';
    mirrorInput.style.width = '100%';
    mirrorInput.style.boxSizing = 'border-box';
    mirrorInput.style.marginTop = '4px';
    mirrorInput.value = mirrorVal;
    mirrorInput.disabled = busy;
    mirrorInput.addEventListener('input', () => {
      fallbackDraft = {enabled: fbToggle.checked, mirror: mirrorInput.value};
    });
    mirrorLabel.append(mirrorInput);
    const fbNote = node('p', fallbackMessage, 'hint');
    fbNote.id = 'self-fallback-status';
    fbNote.setAttribute('role', 'status');
    fbNote.style.marginTop = '6px';
    if (fallbackError && fallbackMessage) fbNote.style.color = 'var(--danger, var(--bad, #b42318))';
    fbToggle.addEventListener('change', () => {
      const mirror = mirrorInput.value.trim();
      const nextEnabled = fbToggle.checked;
      if (nextEnabled && !validFallbackMirror(mirror)) {
        fallbackDraft = {enabled: Boolean(fbState.enabled), mirror: mirrorInput.value};
        fallbackMessage = own('mirrorBad');
        fallbackError = true;
        fbToggle.checked = Boolean(fbState.enabled);
        fbNote.textContent = fallbackMessage;
        fbNote.style.color = 'var(--danger, var(--bad, #b42318))';
        return;
      }
      const sendMirror = validFallbackMirror(mirror) ? mirror : (fbState.custom_mirror || '');
      fallbackDraft = {enabled: nextEnabled, mirror: mirrorInput.value};
      fallbackMessage = '';
      fallbackError = false;
      update({action: 'self-fallback', enabled: nextEnabled, mirror: sendMirror});
    });
    const fbActions = node('div', '', 'button-row');
    fbActions.style.marginTop = '8px';
    const fbSave = button(own('saveMirror'), () => {
      const mirror = mirrorInput.value.trim();
      if (!validFallbackMirror(mirror)) {
        fallbackDraft = {enabled: fbToggle.checked, mirror: mirrorInput.value};
        fallbackMessage = own('mirrorBad');
        fallbackError = true;
        fbNote.textContent = fallbackMessage;
        fbNote.style.color = 'var(--danger, var(--bad, #b42318))';
        return;
      }
      fallbackDraft = {enabled: fbToggle.checked, mirror};
      fallbackMessage = '';
      fallbackError = false;
      update({action: 'self-fallback', enabled: fbToggle.checked, mirror});
    });
    fbSave.id = 'self-fallback-save';
    fbSave.disabled = busy;
    fbActions.append(fbSave);
    fallbackBox.append(hint);
    if (fbState.spare_configured === false) {
      const ghOnly = node('p', own('fallbackGithubOnly'), 'hint');
      ghOnly.id = 'self-fallback-github-only';
      ghOnly.style.marginTop = '6px';
      fallbackBox.append(ghOnly);
    }
    fallbackBox.append(fbLabel, mirrorLabel, fbActions, fbNote);
    return fallbackBox;
  }

  function renderOwn() {
    const state = data.own;
    const {phase, version} = state;
    const waiting = ['looking', 'downloading', 'installing'].includes(phase);
    header.hidden = !version || phase === 'installing';
    header.replaceChildren();
    if (version) {
      header.append(phase === 'ready' ? button(own('nowTo', {version}), installNow, 'primary') :
        button(uiLabel('notice.available', {version}), showSettings));
    }
    const enabled = node('input');
    enabled.type = 'checkbox';
    enabled.checked = state.auto;
    enabled.disabled = busy;
    enabled.addEventListener('change', () => update({action: 'self-configure', enabled: enabled.checked}));
    // The package manager of Linux asks for a password, so there the person opens the checked file.
    const byItself = state.can_install && !['deb', 'rpm'].includes(state.kind);
    const label = node('label', '', 'check-label');
    label.append(enabled, node('span', own(byItself ? 'auto' : 'news')));
    const status = node('p', message || ownSentence(state));
    status.id = 'self-update-status';
    status.setAttribute('role', 'status');
    const sourceName = ownSourceName(state.source);
    const sourceLine = sourceName ? node('p', own('source', {source: sourceName}), 'hint') : null;
    if (sourceLine) sourceLine.id = 'self-update-source';
    const actions = node('div', '', 'button-row');
    actions.style.margin = '12px 0';
    if (state.can_install && version && !waiting) {
      const go = button(own(phase === 'by_hand' ? 'open' : 'now'), installNow, 'primary');
      go.disabled = busy;
      actions.append(go);
    }
    if (!version) {
      const check = button(uiLabel('notice.checkNow'), () => update({action: 'self-check'}));
      check.disabled = busy || waiting;
      actions.append(check);
    } else {
      const link = node('a', own('notes'), 'button light compact');
      link.href = state.url;
      link.target = '_blank';
      link.rel = 'noopener noreferrer';
      actions.append(link);
    }
    actions.append(...channel());
    settings.replaceChildren(node('h3', own('title') + ' · ' + state.current), label,
      node('p', own(byItself && phase !== 'by_hand' ? 'hint' : 'newsHint'), 'hint'));
    // Only where the system lets a running core pass from one program to the other.
    if (byItself && state.handover_supported) {
      const keep = node('input');
      keep.type = 'checkbox';
      keep.checked = state.keep_connection;
      keep.disabled = busy;
      keep.addEventListener('change', () => update({action: 'self-keep-connection', enabled: keep.checked}));
      const keepLabel = node('label', '', 'check-label');
      keepLabel.append(keep, node('span', own('keep')));
      settings.append(keepLabel, node('p', own('keepHint'), 'hint'));
    }
    settings.append(status);
    if (sourceLine) settings.append(sourceLine);
    if (state.command) {
      const line = node('pre');
      line.append(node('code', state.command));
      line.style.whiteSpace = 'pre-wrap';
      line.style.overflowWrap = 'anywhere';
      settings.append(node('p', own('command')), line);
    }
    const fallbackBox = buildFallbackBox({
      enabled: state.fallback_enabled,
      custom_mirror: state.custom_mirror,
      spare_configured: state.spare_configured,
      source: state.source,
      source_verified: state.source_verified,
    });
    const more = node('details');
    more.open = moreOpen;
    more.addEventListener('toggle', () => { moreOpen = more.open; });
    const tools = node('div', '', 'button-row');
    tools.append(button(downloadLabel('title'), checkDownloads));
    more.append(node('summary', own('more')), tools);
    settings.append(actions, fallbackBox, more);
    const catalog = data.catalog?.available ? header : node('span');
    globalThis.pwbDesktopUpdates?.({data: data.catalog, settings: more, header: catalog, button, node, busy, update, installFlow});
    document.dispatchEvent(new CustomEvent('pwb:self-update'));
  }
  let moreOpen = false, fallbackOpen = false, fallbackMessage = '', fallbackError = false, fallbackDraft = null;

  // For the settings behind the gear.
  globalThis.pwbSelfUpdate = () => data?.own && {
    auto: data.own.auto, label: own(data.own.can_install ? 'short' : 'news'), value: own(data.own.auto ? 'on' : 'off'),
    toggle: () => update({action: 'self-configure', enabled: !data.own.auto})
  };

  function render() {
    if (!data) return;
    if (data.own) return renderOwn();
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
    actions.append(...channel());
    const status = node('p', message || (data.checking ? uiLabel('notice.checking') : ''), 'hint');
    status.setAttribute('role', 'status');
    const title = uiLabel('notice.versionNotifications');
    settings.replaceChildren(node('h3', title + ' · ' + data.current_version), label, hint, actions, status);
    if (data.fallback) settings.append(buildFallbackBox(data.fallback));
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
      // It copies and checks a file of a hundred megabytes, and an old disk needs longer than a question may take.
      const result = await api(path, payload, payload?.action === 'self-kit' ? {timeoutMs: 600000} : undefined);
      if (ticket !== sequence) return;
      if (result.available && (!/^\d+\.\d+\.\d+$/.test(result.version) ||
          result.url !== 'https://github.com/DavidVoitenko/proxy-workbench/releases/tag/v' + result.version)) {
        throw new Error('Invalid release');
      }
      if (dialog.open && result.version !== data?.version) dialog.close();
      if (!payload && data?.checked_at !== result.checked_at) message = '';
      data = result;
      if (data.own) { message = ''; tellOnce(data.own); }
      if (payload?.action === 'self-fallback') {
        fallbackDraft = null;
        fallbackMessage = own('mirrorSaved');
        fallbackError = false;
      }
      if (restarting && data.own?.phase === 'installing') return waitForNewVersion();
      if (payload?.action === 'refresh') {
        message = result.error ? uiLabel('notice.checkFailedTryAgainLater') :
          result.checking || result.available ? '' : result.version === result.skipped_version ?
            uiLabel('notice.versionSkipped') :
            uiLabel('notice.youHaveTheLatestVersion');
      }
    } catch (error) {
      delete installFlow.waiting;
      // `looking` as well: a file that is there already or comes fast is installed before the next question.
      if (restarting && ['looking', 'downloading', 'installing', 'ready'].includes(data?.own?.phase)) return waitForNewVersion();
      if (payload) {
        if (dialog.open) dialog.close();
        if (payload.action === 'self-fallback') {
          fallbackError = true;
          fallbackMessage = error && error.status === 400
            ? own('mirrorBad')
            : uiLabel('notice.couldNotCompleteTheRequestTry');
        } else {
          message = uiLabel('notice.couldNotCompleteTheRequestTry');
        }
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
        const active = data?.checking || data?.catalog?.checking ||
          ['looking', 'downloading', 'installing'].includes(data?.own?.phase);
        if (!active && data?.own && restarting && data.own.phase !== 'ready') restarting = null;
        if (!document.hidden && (data?.own || data?.enabled || data?.catalog?.enabled || data?.catalog?.available || active || !data)) {
          timer = setTimeout(() => update(), active || payload?.enabled ? 1000 : 60000);
        }
      }
    }
  }

  document.addEventListener('pwb:tab', revealSettings);
  document.addEventListener('pwb:language', () => {
    message = '';
    if (restarting && dialog.open) return;
    render();
    if (dialog.open) details();
  });
  document.addEventListener('visibilitychange', () => {
    if (document.hidden) {
      clearTimeout(timer);
      delete installFlow.waiting;
    } else update();
  });
  update();
})();
