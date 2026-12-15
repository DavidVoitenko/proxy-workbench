(() => {
  'use strict';
  const header = document.getElementById('version-notice');
  const settings = document.getElementById('version-settings');
  if (!header || !settings) return;
  const path = '/api/version-notice';
  const tr = (en, ru, uk) => lang === 'ru' ? ru : lang === 'uk' ? uk : en;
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

  let data, timer, busy = false, sequence = 0, message = '';
  let fromMenu = location.search === '?notice=version' && location.hash === '#help';
  function revealSettings() {
    if (!fromMenu || !data || currentTab !== 'help') return;
    fromMenu = false;
    history.replaceState(null, '', location.pathname + '#help');
    settings.scrollIntoView({block: 'center'});
    if (data.available) details();
  }
  const available = () => tr(`Version ${data.version} available`, `Доступна версия ${data.version}`,
    `Доступна версія ${data.version}`);

  function details() {
    const version = data.version;
    const heading = node('div', '', 'dialog-heading');
    const title = node('h2', available());
    title.id = 'version-title';
    heading.append(title, button(tr('Close', 'Закрыть', 'Закрити'), () => dialog.close()));
    // Release notes are untrusted text. Never parse markup or follow links in them.
    const notes = node('p', data.notes || tr('See the release page for details.',
      'Подробности на странице релиза.', 'Подробиці на сторінці релізу.'));
    notes.style.whiteSpace = 'pre-wrap';
    notes.style.overflowWrap = 'anywhere';
    const actions = node('div', '', 'button-row');
    const link = node('a', tr('Download on GitHub ↗', 'Скачать на GitHub ↗', 'Завантажити на GitHub ↗'),
      'button primary');
    link.href = data.url;
    link.target = '_blank';
    link.rel = 'noopener noreferrer';
    actions.append(link, button(tr('Skip this version', 'Пропустить эту версию', 'Пропустити цю версію'),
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
    label.append(enabled, node('span', tr('Check GitHub daily', 'Проверять GitHub раз в сутки',
      'Перевіряти GitHub раз на добу')));
    const hint = node('p', tr('GitHub receives a request for the latest release. No files are installed.',
      'GitHub получит запрос о последнем релизе. Установка только вручную.',
      'GitHub отримає запит про останній реліз. Встановлення лише вручну.'), 'hint');
    const check = button(tr('Check now', 'Проверить сейчас', 'Перевірити зараз'),
      () => update({action: 'refresh'}));
    check.disabled = busy || data.checking;
    const actions = node('div', '', 'button-row');
    actions.append(check);
    if (data.available) actions.append(button(available(), details));
    const status = node('p', message || (data.checking ? tr('Checking…', 'Проверяем…', 'Перевіряємо…') : ''), 'hint');
    status.setAttribute('role', 'status');
    const title = tr('Version notifications', 'Уведомления о версиях', 'Сповіщення про версії');
    settings.replaceChildren(node('h3', title + ' · ' + data.current_version), label, hint, actions, status);
  }

  async function update(payload) {
    if (busy) return;
    const ticket = ++sequence;
    clearTimeout(timer);
    if (payload) {
      busy = true;
      message = payload.action === 'refresh' ? tr('Checking…', 'Проверяем…', 'Перевіряємо…') : '';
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
        message = result.error ? tr('Check failed. Try again later.', 'Проверка не удалась. Попробуйте позже.',
          'Не вдалося перевірити. Спробуйте пізніше.') :
          result.checking || result.available ? '' : result.version === result.skipped_version ?
            tr('Version skipped.', 'Версия пропущена.', 'Версію пропущено.') :
            tr('You have the latest version.', 'У вас последняя версия.', 'У вас остання версія.');
      }
    } catch {
      if (payload) {
        if (dialog.open) dialog.close();
        message = tr('Could not complete the request. Try again.', 'Запрос не выполнен. Повторите попытку.',
          'Запит не виконано. Спробуйте ще раз.');
        if (payload.action === 'configure') {
          try { data = await api(path); } catch { /* retain the last known setting */ }
        }
      }
    } finally {
      if (ticket === sequence) {
        busy = false;
        render();
        revealSettings();
        // These are local status reads. Only the server schedules remote checks.
        if (data?.enabled || data?.checking || !data) {
          timer = setTimeout(() => update(), data?.checking || payload?.enabled ? 1000 : 60000);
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
  document.addEventListener('visibilitychange', () => { if (!document.hidden) update(); });
  update();
})();
