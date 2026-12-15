(() => {
  'use strict';
  const root = document.getElementById('personal-proxies');
  if (!root) return;

  const tr = (en, ru) => lang === 'ru' ? ru : en;
  const post = (action, body) => api('/api/personal/' + action, body, {timeoutMs:120000});
  const statuses = {
    unchecked: ['Unchecked', 'Не проверен'], passed: ['Working', 'Работает'],
    failed: ['Check failed', 'Ошибка проверки'], auth_failed: ['Wrong login or password', 'Неверный логин или пароль'],
    auth_required: ['Login required', 'Нужны логин и пароль'], dns_error: ['Domain not resolved', 'Домен не разрешается'],
    unavailable: ['Unavailable', 'Недоступен'], blocked: ['Blocked', 'Заблокирован'],
    expired: ['Expired', 'Срок истёк'], timeout: ['Timed out', 'Время ожидания истекло'],
    target_unavailable: ['Target unavailable', 'Сайт недоступен'], network_down: ['Network down', 'Нет сети'],
    vault_locked: ['Password store locked', 'Хранилище паролей заблокировано'],
    delete_pending: ['Password deletion pending', 'Пароль ещё не удалён'],
    geo_unavailable: ['Local country database unavailable. Exit country was not measured.',
      'Локальная база стран недоступна. Страна выхода не определена.'],
  };
  const reasons = {
    invalid_address: ['Invalid address', 'Некорректный адрес'],
    invalid_credentials: ['Invalid login or password format', 'Некорректный формат логина или пароля'],
    unsupported_scheme: ['Unsupported protocol', 'Неподдерживаемый протокол'],
    duplicate: ['Duplicate', 'Дубликат'], conflicting_password: ['Different passwords for one login', 'У одного логина разные пароли'],
    too_long: ['Line too long', 'Слишком длинная строка'],
  };
  const errors = {
    preview_expired: ['Preview expired. Paste the list or choose the file again.', 'Срок предпросмотра истёк. Вставьте список или выберите файл заново.'],
    invalid_size: ['Choose a file up to 2 MB.', 'Выберите файл до 2 МБ.'],
    too_many_rows: ['Import up to 1,000 lines at a time.', 'Импортируйте до 1000 строк за раз.'],
    invalid_metadata: ['Check the provider and note. Do not enter addresses or credentials.', 'Проверьте провайдера и заметку. Не вводите адреса и пароли.'],
    invalid_credentials: reasons.invalid_credentials,
    invalid_target: ['Enter an HTTP or HTTPS address without login details or a fragment.', 'Укажите адрес HTTP или HTTPS без логина, пароля и фрагмента.'],
    vault_unavailable: ['Password store unavailable.', 'Хранилище паролей недоступно.'],
    busy: ['Wait for the current check to finish.', 'Дождитесь окончания текущей проверки.'],
    check_first: ['Check this proxy first.', 'Сначала проверьте этот прокси.'],
    disconnect_first: ['Stop the private gateway first.', 'Сначала остановите личный шлюз.'],
    provider_conflict: ['Disconnect the provider before changing managed passwords.', 'Для смены пароля управляемой записи сначала отключите провайдера.'],
    vault_password: ['Use 12 to 1,024 characters.', 'Используйте от 12 до 1024 символов.'],
    vault_unauthorized: ['Wrong passphrase or damaged file.', 'Неверная парольная фраза или файл повреждён.'],
    vault_changed: ['The file changed on disk. Reopen it before making changes.', 'Файл изменился на диске. Откройте его заново.'],
    vault_write: ['Unable to save. Check disk space and reopen the encrypted file.', 'Не удалось сохранить. Проверьте место на диске и откройте файл заново.'],
    vault_size: ['The encrypted file exceeds 64 MB. Reopen it to restore the previous list.', 'Файл превышает 64 МБ. Откройте его заново, чтобы вернуть предыдущий список.'],
    mixed_storage: ['Edit encrypted entries separately.', 'Изменяйте записи из зашифрованного файла отдельно.'],
  };

  function node(tag, className = '', ...children) {
    const element = document.createElement(tag);
    if (className) element.className = className;
    element.append(...children);
    return element;
  }
  function button(label, action, kind = 'light') {
    const b = node('button', 'button ' + kind, label);
    b.type = 'button';
    b.addEventListener('click', action);
    return b;
  }
  function input(type) {
    const field = node('input');
    field.type = type;
    field.autocomplete = type === 'password' ? 'new-password' : 'off';
    return field;
  }
  const label = (title, field) => field.type === 'checkbox'
    ? node('label', 'check-label', field, node('span', '', title))
    : node('label', '', node('span', '', title), field);
  const hint = text => node('p', 'hint', text);
  const counter = (name, count) => node('span', 'imp-counter', name, node('b', '', String(count)));
  const providerTitle = () => tr('Provider', 'Провайдер');
  const noteTitle = () => tr('Note', 'Заметка');
  const expiryTitle = () => tr('Paid until', 'Оплачено до');
  const limitTitle = () => tr('Traffic limit (MB)', 'Лимит трафика (МБ)');
  const sessionTitle = () => tr('This session only', 'Только на время сеанса');
  const systemTitle = () => tr('System password store', 'Системное хранилище паролей');
  const fileTitle = () => tr('Encrypted file', 'Зашифрованный файл');
  const warning = () => tr(
    'Use only trusted proxies. The operator and anyone monitoring an unencrypted HTTP or SOCKS5 connection can see your login and password.',
    'Используйте только доверенные прокси. Оператор и наблюдатели в сети могут видеть логин и пароль при подключении по HTTP или SOCKS5 без шифрования.'
  );

  function metadata(initial = {}) {
    const provider = input('text'), note = input('text'), expires = input('date'), limit = input('number');
    provider.value = initial.provider || '';
    provider.maxLength = 80;
    note.value = initial.note || '';
    note.maxLength = 500;
    expires.value = initial.expires || '';
    limit.min = '0';
    limit.max = '1000000000000';
    limit.step = '1';
    limit.value = initial.limit_mb || '';
    const fields = node('div', 'field-grid two', label(providerTitle(), provider), label(noteTitle(), note),
      label(expiryTitle(), expires), label(limitTitle(), limit));
    return {fields, values() {
      if (!expires.reportValidity() || !limit.reportValidity()) return null;
      return {provider:provider.value.trim(), note:note.value.trim(), expires:expires.value, limit_mb:Number(limit.value)};
    }};
  }

  // A new panel owns each visit. Late responses cannot repopulate a closed view.
  let panel, timer, ticket;
  function discard(token) {
    if (token) post('discard', {ticket:token}).catch(() => {});
  }
  function reset() {
    clearTimeout(timer);
    discard(ticket);
    ticket = null;
    panel = null;
    root.replaceChildren(node('div', 'button-row',
      button(tr('Add my proxies', 'Добавить свои прокси'), () => openPanel(add), 'primary'),
      button(tr('My proxies', 'Мои прокси'), () => openPanel(list)),
      button(fileTitle(), () => openPanel(vault))));
  }
  function openPanel(build) {
    reset();
    const area = node('div'), status = node('p', 'hint');
    status.setAttribute('role', 'status');
    panel = area;
    root.append(node('div', 'card-title',
      node('h2', '', build === vault ? fileTitle() :
        build === add ? tr('Add my proxies', 'Добавить свои прокси') : tr('My proxies', 'Мои прокси')),
      button(tr('Close', 'Закрыть'), reset)), status, area);
    const active = () => panel === area;
    async function run(task, done) {
      if (!active() || area.inert) return;
      area.inert = true;
      status.textContent = tr('Working…', 'Выполняется…');
      try {
        const data = await task();
        if (!active()) {
          if (build === add) discard(data?.ticket);
          return;
        }
        status.textContent = '';
        done(data);
      } catch (error) {
        if (active()) status.textContent = Object.hasOwn(errors, error?.code) ? tr(...errors[error.code]) : tr(
          'Action failed. Check the input and password store, then reopen this panel to refresh.',
          'Не удалось выполнить действие. Проверьте ввод и хранилище паролей, затем откройте панель заново.'
        );
      } finally {
        area.inert = false;
      }
    }
    build(area, status, run, active);
  }

  function vault(area, status, run) {
    function render(data) {
      area.replaceChildren();
      if (!data.supported) {
        area.append(hint(tr('Encrypted storage requires the packaged cryptography and SQLite support.',
          'Для шифрования нужны библиотека cryptography и поддержка сериализации в SQLite.')));
        return;
      }
      if (data.unlocked) {
        area.append(hint(tr('Unlocked for this app until locked or closed. Select Encrypted file when importing.',
          'Открыт для приложения до блокировки или выхода. При импорте выберите «Зашифрованный файл».')),
          button(tr('Lock file', 'Заблокировать файл'), () => run(() => post('vault-lock', {}), done)));
        return;
      }
      const password = input('password'), repeat = input('password');
      password.required = true;
      password.minLength = 12;
      password.maxLength = repeat.maxLength = 1024;
      area.append(hint(tr('personal.pwv holds the addresses, notes and credentials. Use 12 or more characters. A lost passphrase cannot be recovered.',
        'В personal.pwv хранятся адреса, заметки и пароли. Используйте фразу от 12 символов. Восстановить забытую фразу нельзя.')),
        label(tr('Passphrase', 'Парольная фраза'), password));
      if (!data.exists) area.append(label(tr('Repeat passphrase', 'Повторите фразу'), repeat));
      area.append(button(data.exists ? tr('Unlock file', 'Открыть файл') : tr('Create encrypted file', 'Создать зашифрованный файл'), () => {
        if (!password.reportValidity()) return;
        if (!data.exists && password.value !== repeat.value) {
          status.textContent = tr('Passphrases differ.', 'Фразы не совпадают.');
          repeat.value = '';
          return;
        }
        const value = password.value;
        password.value = repeat.value = '';
        run(() => post(data.exists ? 'vault-unlock' : 'vault-create', {password:value, confirm:true}), done);
      }, 'primary'));
      password.focus();
    }
    function done(data) {
      document.dispatchEvent(new CustomEvent('pwb:vault-change'));
      render(data);
    }
    run(() => post('vault-status', {}), render);
  }

  function add(area, status, run, active) {
    const file = input('file'), preview = node('div'), paste = node('textarea', 'mono-textarea');
    file.accept = '.txt,.list,text/plain';
    paste.rows = 2;
    paste.autocomplete = 'off';
    paste.spellcheck = false;
    paste.addEventListener('beforeinput', event => event.preventDefault());
    paste.addEventListener('drop', event => event.preventDefault());
    paste.addEventListener('input', () => { paste.value = ''; });
    paste.placeholder = tr('Paste here. The original lines stay hidden.', 'Вставьте сюда список. Исходные строки не отображаются.');
    const details = metadata();
    area.append(hint(warning()), label(tr('Paste a list', 'Вставить список'), paste),
      label(tr('Or choose a text file', 'Или выбрать текстовый файл'), file), preview);
    function inspect(read) {
      if (area.inert) return;
      preview.replaceChildren();
      discard(ticket);
      ticket = null;
      run(async () => {
        const text = await read();
        if (active() && text.trim()) return post('preview', {text});
        throw new Error();
      }, showPreview);
    }
    paste.addEventListener('paste', event => {
      event.preventDefault();
      const text = event.clipboardData.getData('text/plain');
      inspect(() => text);
    });
    file.addEventListener('change', () => {
      const chosen = file.files[0];
      file.value = '';
      if (!chosen) return;
      if (chosen.size > 2 * 1024 * 1024) {
        preview.replaceChildren();
        discard(ticket);
        ticket = null;
        status.textContent = tr(...errors.invalid_size);
      } else inspect(() => chosen.text());
    });
    function showPreview(plan) {
      ticket = plan.ticket;
      preview.append(node('div', 'imp-counters',
        counter(tr('Valid', 'Распознано'), plan.valid), counter(tr('With password', 'С паролем'), plan.authenticated),
        counter(tr('Duplicates', 'Дубликаты'), plan.duplicates), counter(tr('Rejected', 'Отклонено'), plan.rejected)));
      if (plan.issues.length) {
        const problems = node('ul');
        for (const {line, code} of plan.issues) {
          const message = Object.hasOwn(reasons, code) ? tr(...reasons[code]) : tr('Invalid line', 'Некорректная строка');
          problems.append(node('li', '', tr('Line ', 'Строка ') + Number(line) + ' — ' + message));
        }
        preview.append(node('details', 'advanced-accordion',
          node('summary', '', tr('Review lines', 'Разбор строк') + ' (' + plan.issues.length + ')'), problems));
      }
      if (!plan.valid || !plan.ticket) return;
      const storage = node('select');
      if (plan.system_available) storage.append(new Option(systemTitle(), 'system'));
      else {
        storage.append(new Option(tr('Choose storage', 'Выберите режим хранения'), ''));
        preview.append(hint(tr('System password store unavailable.', 'Системное хранилище недоступно.')));
      }
      storage.append(new Option(sessionTitle(), 'session'));
      if (plan.file_unlocked) storage.append(new Option(fileTitle(), 'file'));
      else preview.append(hint(tr('To save in an encrypted file, unlock it before pasting your list.',
        'Для сохранения в зашифрованный файл откройте его до вставки списка.')));
      const save = button(tr('Import valid lines', 'Добавить распознанные строки'), () => {
        const fields = details.values();
        if (!fields || !storage.value) return;
        run(() => post('import', {ticket:plan.ticket, storage:storage.value, ...fields}), result => {
          ticket = null;
          preview.replaceChildren();
          status.textContent = tr('Added ', 'Добавлено ') + result.added + tr(' · skipped ', ' · пропущено ') + result.skipped;
        });
      }, 'primary');
      save.disabled = !storage.value;
      storage.addEventListener('change', () => { save.disabled = !storage.value; });
      preview.append(label(tr('Password storage', 'Хранение паролей'), storage),
        hint(tr('Session entries and passwords are lost on exit.', 'После выхода записи и пароли сеанса будут потеряны.')),
        details.fields, save);
    }
    paste.focus();
  }

  function list(area, status, run) {
    const selected = new Set(), target = input('url'), echo = input('checkbox');
    target.required = true;
    target.placeholder = 'https://example.org/';
    const refresh = () => run(() => post('list', {}), render);
    const stop = button(tr('Stop check', 'Остановить проверку'), () => {
      clearTimeout(timer);
      run(() => post('stop', {}), () => { timer = setTimeout(refresh, 500); });
    });
    function render(data) {
      const {items, summary, running, progress} = data;
      const ids = items.map(item => item.id);
      const activeId = data.listener?.id;
      const checkable = items.filter(item => item.id !== activeId && !['expired', 'delete_pending'].includes(item.status)).map(item => item.id);
      for (const id of selected) if (!ids.includes(id)) selected.delete(id);
      area.replaceChildren(node('div', 'imp-counters',
        counter(tr('Total', 'Всего'), summary.total), counter(tr('Working', 'Работают'), summary.passed),
        counter(tr('Errors', 'Ошибки'), summary.errors),
        counter(tr('Expiring in 3 days', 'Истекают в ближайшие 3 дня'), summary.expiring)));
      if (running) {
        status.textContent = tr('Checking proxies…', 'Идёт проверка прокси…');
        timer = setTimeout(refresh, 1500);
      }
      if (progress?.total) {
        area.append(counter(tr('Last check', 'Последняя проверка'), progress.checked + ' / ' + progress.total));
        if (Object.hasOwn(statuses, progress.error)) area.append(hint(tr(...statuses[progress.error])));
      }
      if (data.listener && /^http:\/\/127\.0\.0\.1:\d{1,5}$/.test(data.listener.url)) {
        const url = data.listener.url;
        const copy = (title, text) => button(title, async () => {
          try {
            await navigator.clipboard.writeText(text);
            status.textContent = tr('Copied', 'Скопировано');
          } catch { status.textContent = text; }
        });
        area.append(hint(tr('Private gateway running until stopped or the app exits. Any local app can use it.',
          'Личный шлюз работает до остановки или выхода из приложения. Он доступен всем местным программам.')),
          node('div', 'button-row', node('code', '', url),
            copy('Chrome', '--proxy-server=' + url),
            copy('Playwright', 'proxy={"server": "' + url + '"}'),
            copy('PAC', 'function FindProxyForURL(url, host) { return "PROXY ' + url.slice(7) + '"; }'),
            button(tr('Stop private gateway', 'Остановить личный шлюз'),
              () => run(() => post('disconnect', {}), render), 'danger')));
      }
      if (data.failed?.length) {
        selected.clear();
        for (const id of data.failed) selected.add(id);
        status.textContent = tr('Could not apply changes to ', 'Не удалось изменить записей — ') + data.failed.length;
      } else if (data.changed) {
        status.textContent = tr('Passwords changed ', 'Паролей изменено ') + data.changed.length;
      }
      if (!items.length) {
        area.append(hint(tr('Your list is empty.', 'В списке пока нет прокси.')));
        return;
      }
      const all = input('checkbox'), rows = node('tbody'), boxes = [];
      const head = node('tr', '', node('th', '', label(tr('All', 'Все'), all)));
      for (const title of [tr('Address', 'Адрес'), providerTitle(), tr('Exit country', 'Страна выхода'), tr('Status', 'Статус'),
        tr('Latency', 'Задержка'), tr('Checked', 'Проверен'), expiryTitle(),
        tr('Gateway usage / limit (MB)', 'Через шлюз / лимит (МБ)'), noteTitle()]) {
        head.append(node('th', '', title));
      }
      items.forEach((item, index) => {
        const box = input('checkbox');
        boxes.push(box);
        box.checked = selected.has(item.id);
        box.addEventListener('change', () => {
          if (box.checked) selected.add(item.id);
          else selected.delete(item.id);
          sync();
        });
        const row = node('tr', '', node('td', '', label(String(index + 1), box)));
        const canonical = /^(?:https?|socks5h?):\/\/(?:[a-z0-9.-]+|\[[a-f0-9:]+\]):\d+$/i.test(item.proxy);
        const address = node('td', 'mono', canonical ? item.proxy : '—', ' ', node('span', 'badge subtle', tr('Mine', 'Свой')));
        if (item.auth) address.append(node('div', 'hint', '•••• · ',
          item.storage === 'file' ? fileTitle() : item.storage === 'session' ? sessionTitle() : systemTitle()));
        if (item.managed) address.append(node('div', 'hint', 'Webshare · ', tr('Endpoint', 'Адрес'), ' ', item.provider_country || '—'));
        if (item.id === activeId) address.append(node('span', 'badge pass', tr('Gateway', 'Шлюз')));
        const state = Object.hasOwn(statuses, item.status) ? item.status : 'unavailable';
        const badge = state === 'passed' ? 'pass' : state === 'unchecked' ? 'subtle' : 'fail';
        const date = item.checked_at ? new Date(item.checked_at * 1000).toLocaleString(lang) : '—';
        const delay = Number.isFinite(item.latency_ms) ? Math.round(item.latency_ms) + tr(' ms', ' мс') : '—';
        const expiry = node('td', '', item.expires || '—');
        if (item.expiring) expiry.append(node('span', 'badge warn', tr('Due soon', 'Скоро истекает')));
        const usage = node('td', '', ((item.traffic_bytes || 0) / 1000000).toLocaleString(lang,
          {maximumFractionDigits:3}) + ' / ' + String(item.limit_mb || '—'));
        if (item.over_limit) usage.append(node('span', 'badge warn', tr('Limit reached', 'Лимит достигнут')));
        row.append(address, node('td', '', item.provider || '—'), node('td', '', item.country || '—'),
          node('td', '', node('span', 'badge ' + badge, tr(...statuses[state]))), node('td', '', delay),
          node('td', '', date), expiry, usage, node('td', '', item.note || '—'));
        rows.append(row);
      });
      all.addEventListener('change', () => {
        selected.clear();
        if (all.checked) for (const id of ids) selected.add(id);
        for (const box of boxes) box.checked = all.checked;
        sync();
      });
      const edit = node('div'), count = node('p', 'hint');
      const check = chosen => {
        if (!target.reportValidity()) return;
        const url = new URL(target.value);
        if (!['http:', 'https:'].includes(url.protocol) || url.username || url.password || url.hash) {
          status.textContent = tr(...errors.invalid_target);
          target.value = '';
          return;
        }
        if (echo.checked && url.protocol !== 'https:') {
          status.textContent = tr('Exit lookup requires an HTTPS echo service.', 'Для страны выхода нужен HTTPS-сервис, возвращающий IP.');
          return;
        }
        run(() => post('check', {ids:chosen, target:target.value, ...(echo.checked ? {exit_lookup:true} : {})}), result => {
          if (!result.started) throw new Error();
          status.textContent = tr('Checking proxies…', 'Идёт проверка прокси…');
          timer = setTimeout(refresh, 500);
          renderBusy();
        });
      };
      const checkAll = button(tr('Check all now', 'Проверить все сейчас'), () => check(checkable));
      const checkChosen = button(tr('Check selected', 'Проверить выбранные'),
        () => check(checkable.filter(id => selected.has(id))), 'primary');
      checkAll.disabled = !checkable.length;
      const save = (action, fields) => run(() => post(action, {ids:[...selected], ...fields}), render);
      const connect = button(tr('Start private gateway', 'Запустить личный шлюз'), () => {
        if (confirm(tr('Allow every app on this computer to use this proxy until you stop the private gateway or quit Workbench?',
          'Разрешить всем программам на этом компьютере пользоваться прокси до остановки личного шлюза или выхода из Workbench?'))) {
          save('connect', {confirm:true});
        }
      });
      const change = button(tr('Edit details', 'Изменить данные'), () => {
        const details = metadata(selected.size === 1 ? items.find(row => selected.has(row.id)) : {});
        edit.replaceChildren(details.fields, button(tr('Save changes', 'Сохранить изменения'), () => {
          const fields = details.values();
          if (!fields || (selected.size > 1 && !confirm(tr('Replace all four fields for every selected proxy, including blank values?',
            'Заменить все четыре поля у выбранных прокси, включая пустые значения?')))) return;
          save('update', fields);
        }, 'primary'));
      });
      const rotate = button(tr('Change password', 'Изменить пароль'), () => {
        const password = input('password');
        password.required = true;
        edit.replaceChildren(label(tr('New password for selected proxies', 'Новый пароль для выбранных прокси'), password),
          button(tr('Save password', 'Сохранить пароль'), () => {
            if (!password.reportValidity()) return;
            const value = password.value;
            password.value = '';
            save('rotate', {password:value});
          }, 'primary'));
        password.focus();
      });
      const remove = button(tr('Delete', 'Удалить'), () => {
        if (confirm(tr('Delete selected proxies and their stored passwords?', 'Удалить выбранные прокси и их пароли из хранилища?'))) {
          save('delete', {});
        }
      }, 'danger');
      const download = button(tr('Export', 'Экспорт'), () => {
        const format = node('select'), include = input('checkbox');
        for (const [title, value] of [['TXT', 'txt'], ['Clash', 'clash'], ['sing-box', 'sing-box']]) {
          format.append(new Option(title, value));
        }
        const warn = tr('Anyone with this file can read the passwords.', 'Любой получатель файла сможет прочитать пароли.');
        edit.replaceChildren(label(tr('File format', 'Формат файла'), format),
          label(tr('Include passwords', 'Включить пароли'), include), hint(warn),
          button(tr('Download file', 'Скачать файл'), () => {
            const secrets = include.checked;
            include.checked = false;
            if (secrets && !confirm(warn + tr(' Download anyway?', ' Всё равно скачать?'))) return;
            run(() => post('export', {ids:[...selected], format:format.value, include_credentials:secrets, confirm:secrets}), result => {
              const link = node('a');
              link.href = URL.createObjectURL(new Blob([result.content], {type:'application/octet-stream'}));
              link.download = result.filename;
              try { link.click(); } finally { setTimeout(() => URL.revokeObjectURL(link.href), 1000); }
              status.textContent = tr('Skipped ', 'Пропущено ') + result.skipped;
            });
          }, 'primary'));
      });
      function sync() {
        edit.replaceChildren();
        count.textContent = tr('Selected ', 'Выбрано ') + selected.size;
        all.checked = selected.size === items.length;
        all.indeterminate = !!selected.size && !all.checked;
        for (const b of [change, checkChosen, remove, download, rotate]) b.disabled = !selected.size;
        checkChosen.disabled = !checkable.some(id => selected.has(id));
        rotate.disabled ||= items.some(item => selected.has(item.id) && (!item.auth || item.managed || item.status === 'delete_pending'));
        const one = selected.size === 1 && items.find(item => selected.has(item.id));
        connect.disabled = !!activeId || !one || !one.auth || one.status !== 'passed';
        if (activeId && selected.has(activeId)) change.disabled = remove.disabled = rotate.disabled = true;
      }
      function renderBusy() {
        edit.replaceChildren(stop);
        for (const control of [all, ...boxes, target, echo, checkAll, checkChosen, change, rotate, download, remove, connect]) control.disabled = true;
      }
      if (ids.length !== checkable.length) area.append(hint(tr('Checks skip the active gateway, expired proxies and pending deletions.',
        'Проверка пропускает активный шлюз, просроченные прокси и ожидающие удаления.')));
      if (!data.listener) area.append(hint(tr('For Chrome, Playwright or PAC select one working proxy with a password.',
        'Для Chrome, Playwright или PAC выберите один проверенный рабочий прокси с паролем.')), connect);
      area.append(hint(warning()), label(tr('Site to check', 'Сайт для проверки'), target),
        node('div', 'button-row', checkAll, checkChosen), count, node('div', 'imp-counters', change, rotate, download, remove),
        edit, node('div', 'table-wrap', node('table', 'imp-table', node('thead', '', head), rows)),
        label(tr('Use this HTTPS target as an IP echo for local exit-country lookup',
          'Определять страну выхода локально по IP из ответа этого HTTPS-сервиса'), echo),
        hint(tr('Accepts a single public address or an ip or origin JSON field. No extra request. Traffic totals cover this gateway only and do not enforce a cap.',
          'Нужен один публичный IP или поле ip либо origin в JSON. Дополнительных запросов нет. Счётчик учитывает только личный шлюз и не останавливает трафик.')));
      sync();
      if (running) renderBusy();
    }
    refresh();
  }

  document.addEventListener('pwb:language', reset);
  document.addEventListener('pwb:provider-change', () => { if (panel) openPanel(list); });
  document.addEventListener('pwb:tab', () => { if (currentTab !== 'sources') reset(); });
  window.addEventListener('pagehide', reset);
  reset();
})();
