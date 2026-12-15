(() => {
  'use strict';
  const root = document.getElementById('personal-providers');
  if (!root) return;
  const t = (en, ru) => lang === 'ru' ? ru : en;
  const errors = {
    provider_key: ['Check your API key and plan permissions.', 'Проверьте ключ API и права тарифного плана.'],
    provider_format: ['The provider sent an incomplete or unexpected list.', 'Список неполный или формат ответа изменился.'],
    provider_limit: ['The list exceeds the time, size or 1,000-row limit.', 'Превышено время, объём ответа или лимит 1000 записей.'],
    provider_rate: ['The provider requested a pause. Try again in an hour.', 'Провайдер запросил паузу. Повторите через час.'],
    provider_empty: ['No valid entries. The previous list is unchanged.', 'Нет действующих записей. Старый список сохранён.'],
    provider_conflict: ['Check existing addresses or disconnect the previous account.', 'Проверьте совпадения с личными записями или отключите прежний аккаунт.'],
    vault_unavailable: ['Unlock the password store.', 'Разблокируйте хранилище паролей.'],
    busy: ['Wait for the current operation to finish.', 'Дождитесь окончания текущей операции.'],
    disconnect_first: ['Stop the private gateway before updating its account.', 'Перед обновлением активной записи остановите личный шлюз.'],
    preview_expired: ['The list changed or the preview expired. Preview again.', 'Список изменился или время вышло. Повторите предпросмотр.'],
  };
  const errorText = code => Object.hasOwn(errors, code) ? t(...errors[code]) :
    t('Could not update Webshare. Check the connection and password store.', 'Не удалось обновить Webshare. Проверьте соединение и хранилище.');
  function el(tag, text) {
    const n = document.createElement(tag);
    if (text !== undefined) n.textContent = text;
    return n;
  }
  function button(text, fn) {
    const b = el('button', text);
    b.type = 'button';
    b.className = 'button light';
    b.addEventListener('click', fn);
    return b;
  }
  function hint(text) {
    const p = el('p', text);
    p.className = 'hint';
    return p;
  }
  function label(title, input) {
    const box = el('label');
    box.className = 'check-label';
    box.append(input, el('span', title));
    return box;
  }
  const post = (name, args) => api('/api/personal/provider-' + name, args, {timeoutMs:120000});
  let turn = 0, pending, storage = 'session';
  function discard() {
    if (pending) post('discard', pending).catch(() => {});
    pending = null;
  }
  function reset() {
    turn++;
    discard();
    root.replaceChildren(button(t('Providers · Webshare', 'Провайдеры · Webshare'), () => open()));
  }
  function open() {
    const current = ++turn;
    discard();
    const area = el('div'), status = hint(''), select = el('select');
    select.append(new Option(t('This session', 'Этот сеанс'), 'session'),
                  new Option(t('Encrypted file', 'Зашифрованный файл'), 'file'),
                  new Option(t('System password store', 'Системное хранилище'), 'system'));
    select.value = storage;
    const bar = el('div');
    bar.className = 'button-row';
    bar.append(el('h2', 'Webshare'), label(t('Storage', 'Хранение'), select),
               button(t('Close', 'Закрыть'), reset));
    status.setAttribute('role', 'status');
    root.replaceChildren(bar, status, area);
    select.addEventListener('change', () => { storage = select.value; open(); });
    const guard = t('Sync replaces or removes provider-managed entries missing from the new list. Manual entries are preserved.',
      'При синхронизации записи провайдера заменяются или удаляются по его списку. Ручные записи сохраняются.');
    function counts(plan) {
      return t('New ', 'Новых ') + plan.added + t(' · changed ', ' · изменено ') + plan.changed +
        t(' · unchanged ', ' · без изменений ') + plan.unchanged + t(' · removed ', ' · удалено ') + plan.removed +
        t(' · manual matches skipped ', ' · совпадений с ручными записями пропущено ') + plan.skipped;
    }
    async function run(action, fields, done) {
      if (current !== turn || area.inert) return;
      const mode = storage;
      select.disabled = area.inert = true;
      status.textContent = t('Loading…', 'Загрузка…');
      try {
        const data = await post(action, {storage:mode, ...fields});
        if (current !== turn) {
          if (data.ticket) post('discard', {ticket:data.ticket, storage:mode}).catch(() => {});
          return;
        }
        status.textContent = '';
        done(data);
      } catch (e) {
        if (current === turn) status.textContent = errorText(e?.code);
      } finally { select.disabled = area.inert = false; }
    }
    function changed(data) {
      pending = null;
      render(data);
      if (data.added !== undefined) status.textContent = counts(data);
      document.dispatchEvent(new CustomEvent('pwb:provider-change'));
    }
    function render(data) {
      area.replaceChildren();
      if (storage === 'file' && !data.file_unlocked) {
        area.append(hint(t('Unlock the encrypted file first.', 'Сначала откройте зашифрованный файл.')));
        return;
      }
      if (data.pending_cleanup) {
        area.append(hint(t('Some credentials still need deletion. Unlock the store and retry.',
          'Не все секреты удалены. Разблокируйте хранилище и повторите удаление.')),
          button(t('Retry cleanup', 'Повторить удаление'), () => run('cleanup', {confirm:true}, render)));
      }
      if (!data.connected && storage === 'system' && !data.system_available) {
        area.append(hint(t('System vault unavailable. Select this session.', 'Хранилище недоступно. Выберите «Этот сеанс».')));
        return;
      }
      const auto = el('input');
      auto.type = 'checkbox';
      auto.checked = !!data.automatic;
      const opt = label(t('Refresh every hour while Workbench runs', 'Обновлять каждый час, пока Workbench запущен'), auto);
      if (data.connected) {
        area.append(hint(t('Managed entries ', 'Записей провайдера ') + data.count +
          t(' · Last successful sync ', ' · Последнее обновление ') + new Date(data.last_sync * 1000).toLocaleString(lang)));
        if (data.error) area.append(hint(errorText(data.error)));
        auto.addEventListener('change', () => {
          if (auto.checked && !confirm(guard)) { auto.checked = false; return; }
          const enabled = auto.checked;
          auto.checked = !enabled;
          run('configure', {automatic:enabled, confirm:true}, render);
        });
        area.append(hint(guard), opt,
          button(t('Refresh Webshare', 'Обновить Webshare'), () => run('refresh', {}, changed)),
          button(t('Disconnect account', 'Отключить аккаунт'), () => {
            if (confirm(t('Remove the API key and keep current proxies as manual entries?',
              'Удалить ключ API и оставить текущие прокси как ручные записи?'))) run('disconnect', {confirm:true}, changed);
          }));
        return;
      }
      const input = el('input'), preview = el('div');
      input.type = 'password';
      input.autocomplete = 'off';
      input.maxLength = 1024;
      input.required = true;
      input.spellcheck = false;
      const title = el('label', t('Webshare API key', 'Ключ API Webshare'));
      title.append(input);
      area.append(hint(t('Read the direct proxy list from proxy.webshare.io. The key stays in the selected store after confirmation.',
        'Получить список прямых прокси с proxy.webshare.io. Ключ сохранится в выбранном хранилище только после подтверждения.')),
        title, button(t('Preview list', 'Посмотреть список'), () => {
          if (!input.reportValidity()) return;
          const key = input.value.trim();
          input.value = '';
          preview.replaceChildren();
          discard();
          run('preview', {key}, result => {
            pending = {ticket:result.ticket, storage};
            preview.append(hint(counts(result)), hint(guard), opt,
              button(t('Connect and import', 'Подключить и добавить'), () => {
                if (auto.checked && !confirm(guard)) return;
                run('connect', {ticket:result.ticket, automatic:auto.checked, confirm:true}, changed);
              }));
          });
        }), preview);
    }
    run('status', {}, render);
  }
  document.addEventListener('pwb:language', reset);
  document.addEventListener('pwb:vault-change', reset);
  document.addEventListener('pwb:tab', () => { if (currentTab !== 'sources') reset(); });
  window.addEventListener('pagehide', reset);
  reset();
})();
