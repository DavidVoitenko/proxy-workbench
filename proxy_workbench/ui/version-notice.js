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
    actions.append(check);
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
