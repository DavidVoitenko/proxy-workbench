// Built-in languages live in `messages`; the rest are lazy-loaded packs in
// ui/i18n/<code>.js that register themselves into window.__PW_LANGS.
const LANGS = [
  {code: 'en', name: 'English'},
  {code: 'ru', name: 'Русский'},
  {code: 'uk', name: 'Українська'},
  {code: 'de', name: 'Deutsch'},
  {code: 'es', name: 'Español'},
  {code: 'fr', name: 'Français'},
  {code: 'pt', name: 'Português'},
  {code: 'it', name: 'Italiano'},
  {code: 'pl', name: 'Polski'},
  {code: 'tr', name: 'Türkçe'},
  {code: 'zh', name: '中文'},
  {code: 'ja', name: '日本語'},
  {code: 'fa', name: 'فارسی', dir: 'rtl'},
  {code: 'ar', name: 'العربية', dir: 'rtl'},
  {code: 'hi', name: 'हिन्दी'},
  {code: 'id', name: 'Bahasa Indonesia'},
  {code: 'vi', name: 'Tiếng Việt'},
  {code: 'ko', name: '한국어'},
  {code: 'ur', name: 'اردو', dir: 'rtl'},
  {code: 'bn', name: 'বাংলা'},
  {code: 'uz', name: 'Oʻzbekcha'},
  {code: 'kk', name: 'Қазақша'},
  {code: 'az', name: 'Azərbaycanca'},
  {code: 'my', name: 'မြန်မာ'},
];

function langDict(code) {
  return messages[code] || (window.__PW_LANGS && window.__PW_LANGS[code]) || null;
}

/** For a signature of something drawn: a pack of words comes later than the name of its language. What was drawn before that is drawn again. */
function wordsNow() {
  return lang + (langDict(lang) ? '' : ' waits');
}

function initialLang() {
  let saved = null;
  try { saved = localStorage.getItem(LANG_KEY); } catch {}
  const resolvedSaved = resolveLangCode(saved);
  if (resolvedSaved) return resolvedSaved;
  const prefs = navigator.languages || [navigator.language || 'en'];
  for (const pref of prefs) {
    const code = resolveLangCode(pref);
    if (code) return code;
  }
  return 'en';
}

let lang = initialLang();

function repaintLanguage() {
  renderLang();
  if ($('report-comparison')?.open) {
    renderReportChoices();
    renderReportComparison();
  }
  // Re-render the dynamic areas that cache translated strings.
  try { renderState(state); } catch (e) { console.error(e); }
  // The ticker paints its lines once and skips repaints on unchanged polls,
  // so a language switch has to repaint the existing items here.
  try { renderLiveFeedItems(); } catch (e) { console.error(e); }
  if (resultData && !resultState.loading) { try { renderResults(resultData); } catch (e) { console.error(e); } }
  if (detailRow) {
    try {
      renderDetails(detailRow);
      if (markEditor) { renderMarkTags(); markStatus(); }
    } catch (e) { console.error(e); }
  }
  if (resultData?.matrix && !resultBusy && !$('matrix-panel')?.classList.contains('hidden')) renderMatrix(resultData);
  document.dispatchEvent?.(new Event('pwb:language'));
}

// A saved or system language outside `messages` lives in a lazy pack.  It has
// to be loaded at start too, or after a restart the page claims that language
// while every string falls back to English.
function loadStartLanguage() {
  if (langDict(lang)) return;
  ensureLangPack(lang).then(ok => {
    if (!ok) lang = 'en';
    repaintLanguage();
  });
}

function bindLangMenu() {
  const top = $('lang-toggle');
  const side = $('sidebar-lang-toggle');
  for (const btn of [top, side]) {
    if (!btn) continue;
    btn.onclick = event => {
      event.stopPropagation();
      const menu = $('lang-menu');
      if (!menu || menu.classList.contains('hidden')) openLangMenu(btn);
      else closeLangMenu();
    };
  }
  document.addEventListener('click', event => {
    const menu = $('lang-menu');
    if (!menu || menu.classList.contains('hidden')) return;
    if (event.target instanceof Node && (menu.contains(event.target) ||
        event.target === top || (top && top.contains(event.target)) ||
        event.target === side || (side && side.contains(event.target)))) return;
    closeLangMenu();
  });
  $('lang-menu')?.addEventListener('keydown', handleLanguageMenuKey);
}

function t(key, values={}) {
  if (!key) return '';
  if ((key === 'unit.ms' || key === 'unit.ms_badge') && (!values || values.value === undefined)) {
    return lang === 'ru' ? 'мс' : 'ms';
  }
  const dict = messages[lang] || (window.__PW_LANGS && window.__PW_LANGS[lang]) || messages.en || {};
  const fallback = messages.en || {};
  const raw = Object.hasOwn(dict, key) ? dict[key] : undefined;
  const text = (typeof raw === 'string' && raw.trim() ? raw : fallback[key]) ?? String(key);
  if (typeof text !== 'string') return String(text ?? key ?? '');
  return text.replace(/\{(\w+)\}/g, (match, name) => name in values ? String(values[name]) : match);
}

function uiLabel(key, values) {
  return t('workspace.' + key, values);
}

const maintenanceErrorKeys = {
  'Количество строк для удаления изменилось. Повторите предпросмотр.': 'maint.retentionChanged',
  'Недоступна локальная папка резервных копий.': 'maint.backupDirectoryUnavailable',
  'Локальная база ещё не создана.': 'maint.backupDatabaseMissing',
  'Выбранная резервная копия не прошла проверку.': 'maint.backupVerificationFailed',
  'Выбранная копия изменилась или недоступна. Выберите резервную копию заново.': 'maint.backupSelectionChanged',
  'Укажите новую папку вне рабочего каталога.': 'maint.compareTarget',
  'Не удалось восстановить копию. Проверьте свободное место и повторите предпросмотр.': 'maint.compareFailed',
  'Укажите, откуда восстанавливать и в какую папку.': 'maint.restorePathsRequired',
  'Некорректный файл настроек.': 'toast.settingsBad',
  'Настройки изменились. Повторите предпросмотр.': 'settings.importPreviewStale',
  'Некорректный файл представлений.': 'views.fileInvalid',
  'Представления изменились. Повторите предпросмотр.': 'views.importPreviewStale',
  'Не удалось записать представления. Проверьте доступ к папке data.': 'views.fileUnavailable',
  'Проверьте названия и фильтры представлений на наличие учётных данных.': 'views.checkCredentials',
};

// Server validation messages and CLI log lines are written in Russian by the
// Python side. Most have an English translation here.
const serverMessagesEn = {
  'Ожидаются настройки проверки.': 'Scan settings are expected.',
  'Неизвестная версия настроек.': 'Unknown settings version.',
  'Неизвестный request-профиль.': 'Unknown request profile.',
  'Список denylist слишком большой: максимум 2 МБ.': 'The denylist is too large: 2 MB maximum.',
  'Настройки чистоты должны быть объектом.': 'Cleanliness settings must be an object.',
  'Настройки чистоты должны быть логическими.': 'Cleanliness settings must be booleans.',
  'Настройки проверки чистоты должны быть логическими.': 'Cleanliness settings must be booleans.',
  'DNSBL-зоны должны быть списком.': 'DNSBL zones must be a list.',
  'DNSBL-зона должна быть строкой.': 'A DNSBL zone must be a string.',
  'Некорректная DNSBL-зона.': 'Invalid DNSBL zone.',
  'Таймаут DNSBL должен быть числом.': 'The DNSBL timeout must be a number.',
  'Таймаут DNSBL должен быть от 0.1 до 30 секунд.': 'The DNSBL timeout must be between 0.1 and 30 seconds.',
  'Неверный режим сортировки или источников.': 'Invalid sort or sources mode.',
  'Список прокси слишком большой: максимум 20 МБ.': 'The proxy list is too large: 20 MB maximum.',
  'Источники должны быть списком URL (до 5000).': 'Sources must be a list of URLs (up to 5000).',
  'Добавьте от 1 до 20 сервисов.': 'Add between 1 and 20 services.',
  'Название сервиса: максимум 160 символов.': 'Service name: 160 characters maximum.',
  'Файл gui-settings.json повреждён или недоступен; исправьте его перед продолжением.': 'gui-settings.json is damaged or unreadable; fix it before continuing.',
  'Не удалось прочитать data/denylist.txt. Исправьте файл перед сохранением.': 'Could not read data/denylist.txt. Fix the file before saving.',
  'Файл gui-settings.json должен содержать объект настроек.': 'gui-settings.json must contain a settings object.',
  'Проверка уже идёт. Сначала остановите её.': 'A scan is already running. Stop it first.',
  'Неизвестное действие.': 'Unknown action.',
  'Сначала запустите проверку.': 'Run a scan first.',
  'Не удалось прочитать активный профиль. Перезапустите проверку.': 'Could not read the active profile. Run the scan again.',
  'Активный профиль не найден. Сначала запустите проверку.': 'Active profile not found. Run a scan first.',
  'Выберите от 1 до 1000 прокси для экспорта.': 'Select between 1 and 1000 proxies to export.',
  'Выберите от 1 до 1000 прокси для локального denylist.': 'Select between 1 and 1000 proxies for the local denylist.',
  'Выбран список содержит некорректный адрес прокси.': 'The selection contains an invalid proxy address.',
  'Нужен публичный IP-адрес, порт и протокол без логина или пароля.': 'A public IP address, port and protocol without credentials are required.',
  'Выбранные адреса можно экспортировать только действием export.': 'Selected addresses can only be used with the export action.',
  'Поиск экспорта слишком длинный: максимум 100 символов.': 'The export search is too long: 100 characters maximum.',
  'Неверный фильтр провайдера для экспорта.': 'Invalid provider filter for export.',
  'Включите источники или добавьте свой список прокси.': 'Enable sources or add your own proxy list.',
  'Не удалось запустить проверку.': 'Could not start the scan.',
  'Сначала остановите текущую операцию.': 'Stop the current operation first.',
  'Неверные параметры рейтинга.': 'Invalid ranking parameters.',
  'Не удалось прочитать локальный denylist; обновите список.': 'Could not read the local denylist; update the list.',
  'Некорректный адрес прокси.': 'Invalid proxy address.',
  'Результаты не найдены.': 'No results found.',
  'Детали прокси не найдены.': 'Proxy details not found.',
  'Неверный адрес приложения.': 'Wrong application address.',
  'Запрос с другого сайта отклонён.': 'Cross-site request rejected.',
  'Обновите страницу приложения.': 'Reload the application page.',
  'Файл не найден.': 'File not found.',
  'Не найдено.': 'Not found.',
  'Не удалось прочитать данные. Повторите после завершения операции.': 'Could not read data. Try again after the current operation finishes.',
  'Слишком большой запрос.': 'Request too large.',
  'Проверьте поля настроек.': 'Check the settings fields.',
  'Не удалось записать настройки. Проверьте доступ к папке data.': 'Could not write settings. Check access to the data folder.',
  'Данные уже используются другим процессом.': 'The data folder is used by another process.',
  'Страны: используйте двухбуквенные ISO-коды, например DE,NL.': 'Countries: use two-letter ISO codes, for example DE,NL.',
  'Страны: ожидается список ISO-кодов, например DE,NL.': 'Countries: a list of ISO codes is expected, for example DE,NL.',
  'Не удалось скачать базу стран.': 'Could not download the country database.',
  'База стран повреждена; выполните update-geoip.': 'The country database is damaged; run update-geoip.',
  'База стран не найдена: страна известна только для адресов из Geonode. Скачайте базу командой update-geoip.': 'Country database not found: countries are known only for Geonode addresses. Download it with update-geoip.',
  'Настройки анонимности должны быть объектом.': 'Anonymity settings must be an object.',
  'anonymity.judge_url: ожидается http(s) URL': 'anonymity.judge_url: an http(s) URL is expected',
  'anonymity.judge_url: нужен http(s) URL без userinfo': 'anonymity.judge_url: an http(s) URL without userinfo is required',
  'anonymity.judge_url: некорректный порт': 'anonymity.judge_url: invalid port',
  'speedtest.url: ожидается http(s) URL': 'speedtest.url: an http(s) URL is expected',
  'speedtest.url: нужен http(s) URL без userinfo': 'speedtest.url: an http(s) URL without userinfo is required',
  'speedtest.max_bytes: от 10000 до 200000000': 'speedtest.max_bytes: from 10000 to 200000000',
  'E_VALIDATION_FIELD: speedtest.timeout_s: от 0.1 до 600': 'Speed test timeout must be between 0.1 and 600 seconds.',
  'Уровень анонимности: any, anonymous или elite.': 'Anonymity level: any, anonymous or elite.',
  'Остановлено. Завершённые проверки сохранены; scan продолжит проход.': 'Stopped. Finished checks are saved; scan will resume the pass.',
  'Эта папка data уже используется другим запуском.': 'This data folder is already used by another run.',
  'Удалено: ничего': 'Deleted: nothing',
  'нужен HTTP/HTTPS URL': 'an HTTP/HTTPS URL is required',
  'некорректный URL': 'invalid URL',
  'некорректный URL или порт': 'invalid URL or port',
  'нужен HTTP/HTTPS URL без логина и пароля': 'an HTTP/HTTPS URL without login and password is required',
  'fragment в URL источника запрещен': 'fragments are not allowed in source URLs',
  'некорректный порт': 'invalid port',
  'некорректный hostname': 'invalid hostname',
  'слишком длинный hostname': 'hostname is too long',
  'Не удалось получить список источников с GitHub.': 'Could not get the source list from GitHub.',
  'В этой области нет строк.': 'There are no rows here. Loosen the filters.',
  'В этой выборке нет строк для экспорта.': 'This selection has no rows to export. Loosen the filters.',
  'Выбранные адреса не распознаны.': 'The selected addresses were not recognized. Select them again.',
  'Для экспорта всей выборки сначала сохраните настройки.': 'Save the settings first, then export the whole selection.',
  'Укажите тег.': 'Enter a tag.',
  'Укажите изменения избранного, тегов или заметки.': 'Say what to change: favorites, tags or the note.',
  'Файл пометок слишком велик для переноса.': 'The file with marks is too large to move.',
  'Запись об отмене пометок повреждена.': 'The record for undoing the marks is damaged.',
  'Запись об отмене повреждена.': 'The record for undoing this is damaged.',
  'Не удалось прочитать файл пометок. Проверьте gui-annotations.json.': 'Could not read the marks. Check gui-annotations.json in the data folder.',
  'Заметка должна быть строкой длиной до 2000 символов.': 'A note holds at most 2000 characters.',
  'Теги должны быть непустыми строками до 40 символов без переносов.': 'A tag holds 1 to 40 characters in one line.',
  'Не удалось прочитать историю. Проверьте gui-history.json.': 'Could not read the history. Check gui-history.json in the data folder.',
  'Нет операции, которую можно отменить.': 'There is nothing to undo.',
  'Эту операцию нельзя отменить автоматически.': 'This cannot be undone by itself.',
  'Выберите две разные коллекции.': 'Choose two different collections.',
  'Поиск по адресам ограничен 128 символами.': 'A search for addresses holds at most 128 characters.',
  'Название коллекции: от 1 до 160 символов.': 'The name of a collection holds 1 to 160 characters.',
  'Укажите адрес прокси.': 'Enter the address of a proxy.',
  'Нужен адрес прокси в виде host:port или protocol://host:port.': 'Enter the proxy as host:port or protocol://host:port.',
  'Вставьте список адресов или выберите файл.': 'Paste a list of addresses or choose a file.',
  'Неизвестный формат импорта.': 'This format cannot be imported.',
  'Выберите отклонённые строки или дубликаты и укажите причину строкой.': 'Choose the rejected lines or the duplicates.',
  'Подтвердите точное количество удаляемых адресов.': 'Confirm the exact number of addresses to delete.',
  'Не удалось прочитать историю импорта или отчёт повреждён.': 'Could not read the history of imports, or the report is damaged.',
  'Фоновый слой на этой платформе недоступен.': 'This system has no background part of the app.',
  'Имя файла пакета: латиница, цифры, «-», «_» или «.», оканчивается на .json.': 'The file name may hold Latin letters, digits, “-”, “_” and “.”, and it ends in .json.',
  'Пустой диагностический пакет. Обновите предпросмотр.': 'The report is empty. Refresh the preview.',
  'Пакет содержит секрет и не сохранён.': 'The report holds a password or key, so it was not saved.',
  'Проверьте JSON в предпросмотре пакета.': 'Check the JSON in the preview of the report.',
  'Задание не найдено.': 'This job does not exist any more. Refresh the list.',
  'Для продолжения повторите исходную команду run в терминале.': 'This job was started in the terminal. Repeat its run command there.',
  'Административного ключа ещё нет. Выпустите его на этой странице — управление ключами откроется сразу после этого.': 'There is no administrator key yet. Make one on this page, and the keys can be managed.',
  'Срок действия должен быть числом дней.': 'Enter the lifetime as a number of days.',
  'Срок действия: от 1 до 3650 дней.': 'The lifetime is 1 to 3650 days.',
  'Укажите название ключа.': 'Enter a name for the key.',
  'Укажите ключ.': 'Choose a key.',
  'Локальная база недоступна; ключи создать нельзя.': 'The database is not available, so no keys can be made. Close other copies of the app and try again.',
  'Окно ротации: от 0 до 86400 секунд.': 'The old key may work on for 0 to 86400 seconds.',
  'Нечего менять: укажите название, описание или срок.': 'Nothing to change: enter a name, a description or a lifetime.',
  'Ротирующий прокси отключён при запуске приложения (--no-gateway).': 'The rotating proxy is off: the app was started with --no-gateway.',
  'Не удалось запустить наблюдение за сетью.': 'Could not start watching the network. Turn the rotating proxy on again.',
  'Ротирующий прокси не запущен.': 'The rotating proxy is not running. Turn it on first.',
  'Не удалось остановить ротирующий прокси.': 'Could not stop the rotating proxy. Close the app and open it again.',
  'Ревизия профиля должна быть числом.': 'The revision of a profile is a number.',
  'Проверьте режим сохранения истории.': 'Check how the history is kept.',
  'Выберите, что чистить: измерения, результаты или оба.': 'Choose what to clean: measurements, results or both.',
  'В этом режиме можно удалять только архивные измерения.': 'Only archived measurements can be deleted in this mode.',
  'Сначала проверьте список архивных измерений.': 'Look at the list of archived measurements first.',
  'Проверьте параметры очистки ещё раз.': 'Check the cleaning settings once more.',
  'Проверьте параметры переноса.': 'Check the settings of the move.',
  'Срок хранения должен быть конечным неотрицательным числом.': 'The time to keep is a number from zero up.',
  'Срок хранения должен быть числом секунд.': 'Enter the time to keep as a number of seconds.',
  'Выберите TXT, CSV или JSON.': 'Choose TXT, CSV or JSON.',
  'Скачивание доступно на вкладке свежих результатов.': 'Downloads are on the tab with fresh results.',
  'Укажите публичный IP-адрес и порт прокси без credentials.': 'Enter a public IP address and the port of the proxy, without a login.',
  'Некорректный порог успешности.': 'The share of successful answers is a number from 0 to 100.',
  'Детали прокси не найдены в текущем снимке.': 'This proxy is not in the current results any more. Refresh the table.',
  'Не удалось прочитать результаты.': 'Could not read the results. Refresh the table.',
  'Не удалось прочитать выбранные результаты.': 'Could not read the selected results. Refresh the table.',
  'Укажите имя пула.': 'Enter a name for the pool.',
  'Укажите пул.': 'Choose a pool.',
  'Пул привязан к профилю проверки: сначала выполните проверку или укажите профиль.': 'This pool belongs to a check. Run a check first or choose its profile.',
  'Укажите имя расписания.': 'Enter a name for the schedule.',
  'Укажите набор сервисов.': 'Choose a set of services.',
  'Идентификатор набора: строчные латинские буквы, цифры, точка и дефис.': 'The short name of a set holds small Latin letters, digits, dots and hyphens.',
  'Название набора: от 1 до 120 символов.': 'The name of a set holds 1 to 120 characters.',
  'Сначала примените набор: обновлять нечего.': 'Apply the set first: there is nothing to update.',
  'Нет сохранённого набора для обновления.': 'There is no saved set to update.',
  'Denylist не должен содержать логин или пароль.': 'The denylist must not hold a login or password.',
  'Выберите набор источников.': 'Choose a set of sources.',
  'Неизвестный набор источников.': 'This set of sources does not exist. Refresh the page.',
  'Дайте представлению название.': 'Give the view a name.',
  'Поиск по тексту заметки действует только в этом окне.': 'The search in notes works only in this window and cannot be saved.',
  'Представление не найдено.': 'This view does not exist any more. Refresh the page.',
  'Проверьте правила отбора по стране.': 'Check the rules for countries.',
  'Некорректные условия выборки.': 'Check the filters and try again.'
};
// Only known codes and typed counters may contribute text to an error.
// A code with a sentence of its own in workspace.failure.* does not stand here, or this wide one would hide it.
// The original code stays available to dialogs that handle their own recovery.
const serverErrorKeys = {
  clash_unsupported: 'error.clashUnsupported',
  session_required: 'error.session', invalid_request: 'error.input', invalid_plan: 'plan.incomplete',
  invalid_source: 'error.sourceRead', invalid_address: 'workspace.personal.invalidAddress',
  invalid_target: 'workspace.personal.enterAnHttpOrHttpsAddress', invalid_selection: 'error.input',
  selection_changed: 'pickedList.stale', collection_changed: 'pickedList.changed',
  measurement_changed: 'measure.changed', marks_changed: 'batchMarks.conflict',
  view_changed: 'viewEdit.changed', unsafe_view: 'views.checkCredentials',
  scope_changed: 'toast.scopeChanged', snapshot_unavailable: 'viewPair.noSnapshot',
  collection_missing: 'viewPair.noCollection', name_conflict: 'restoreList.nameConflict',
  preview_expired: 'fix.expired', no_transfer: 'targetHealth.noTransfer',
  busy: 'results.exportRunning', E_CONFLICT_BUSY: 'results.exportRunning',
  E_CONFLICT_REVISION: 'toast.scopeChanged', E_CONFLICT_ACCESS_REVISION: 'measure.revisionMismatch',
  E_VALIDATION_FIELD: 'error.input', E_IMPORT_REVISION: 'fix.expired',
  E_IMPORT_SIZE: 'error.limit', E_IMPORT_NO_COLLECTION: 'pickedList.changed',
  E_IMPORT_ENCODING: 'error.input', E_IMPORT_EMPTY: 'imp.needFile',
  E_STATE_SNAPSHOT_STALE: 'results.exportStale',
  E_STATE_NO_SNAPSHOT: 'results.noneYet', E_STATE_NO_OBSERVATION: 'measure.unavailable',
  E_STATE_POOL_EMPTY: 'workspace.clients.ifThePoolIsEmptyRun',
  E_SECRET_VAULT_LOCKED: 'workspace.provider.unlockThePasswordStore',
  vault_locked: 'workspace.provider.unlockThePasswordStore', vault_unavailable: 'workspace.personal.passwordStoreUnavailable',
  E_DATA_WRITE: 'error.storage', E_DATA_READ: 'error.storage', E_AUTH_FORBIDDEN: 'error.accessDenied',
  E_DATA_BACKUP_FAILED: 'error.storage', E_STATE_JOB_RUNNING: 'results.exportRunning',
  E_AUTH_MISSING: 'error.accessDenied', E_AUTH_INVALID: 'error.accessDenied',
  E_AUTH_EXPIRED: 'error.accessDenied', E_AUTH_REVOKED: 'error.accessDenied',
  E_AUTH_PERMISSION: 'error.accessDenied', E_AUTH_SCOPE: 'error.accessDenied',
  E_AUTH_REQUIRED: 'error.accessDenied',
  E_VALIDATION_SCHEMA: 'error.input', E_VALIDATION_UNKNOWN_FIELD: 'error.input',
  E_LIMIT_BODY: 'error.limit', E_LIMIT_QUEUE: 'error.limit', E_GATEWAY_SLOT_UNAVAILABLE: 'error.limit',
  E_GATEWAY_NO_UPSTREAM: 'workspace.clients.ifThePoolIsEmptyRun',
  E_STATE_NO_PROXIES: 'workspace.clients.ifThePoolIsEmptyRun',
  LOCAL_NETWORK_UNAVAILABLE: 'error.connection',
  TARGET_UNAVAILABLE: 'targetHealth.tip.http_5xx',
  SOURCE_URL_INVALID: 'error.sourceRead',
  SOURCE_HTTP_ERROR: 'error.sourceRead',
  SOURCE_RECORD_LIMIT: 'error.limit',
  SOURCE_PAGE_LIMIT: 'error.limit', SOURCE_TRUNCATED: 'error.limit',
  SOURCE_RATE_LIMITED: 'targetHealth.tip.rate_limit',
  NO_PROXIES: 'workspace.clients.ifThePoolIsEmptyRun',
};

function failureText(code, part='title') {
  if (typeof code !== 'string' || !/^[A-Z][A-Z0-9_]{0,63}$/.test(code)) return '';
  const key = 'workspace.failure.' + code + '.' + part;
  if (!Object.hasOwn(messages.en, key)) return '';
  const dict = messages[lang] || window.__PW_LANGS?.[lang];
  const raw = dict && Object.hasOwn(dict, key) ? dict[key] : undefined;
  return typeof raw === 'string' && raw.trim() ? raw : messages.en[key];
}

function failureDescription(code, action=false) {
  return failureText(code, action ? 'action' : 'title') || serverCodeText(code) ||
    uiLabel(action ? 'helpErrors.report' : 'helpErrors.unknown');
}

// What an adapter of a list says is long and exact. For a person these are a few cases, and each has its next step.
const sourceKeys = [
  [/^SOURCE_ROBOTS_DISALLOWED$/, 'error.sourceRules'], [/^SOURCE_(?:QUARANTINED|BACKOFF)$/, 'error.sourcePause'], [/^SOURCE_REDIRECT_/, 'error.sourceMoved'],
  [/^SOURCE_(?:\w+_BUDGET|\w+_LIMIT|\w+_DEPTH|STRING_TOO_LARGE)$/, 'error.limit'], [/^SOURCE_(?:DEADLINE|TIMEOUT)$/, 'error.sourceSlow'],
  [/^SOURCE_(?:UNAVAILABLE|HTTP_ERROR|DNS_ERROR|TLS_ERROR|RATE_LIMITED|URL_INVALID|TRUNCATED|NEVER_FETCHED)$/, ''], [/^SOURCE_/, 'error.sourceFormat']
];

function serverCodeText(code) {
  if (typeof code !== 'string' || code.length > 64) return '';
  if (code === 'E_SCOPE_DENYLIST') code = 'SCOPE_DENYLIST';
  if (code === 'SOURCE_ROBOTS_UNAVAILABLE') code = 'SOURCE_UNAVAILABLE';
  if (Object.hasOwn(serverErrorKeys, code)) return t(serverErrorKeys[code]);
  const advice = (reason, tip = reason) => t('targetHealth.' + reason) + ' · ' + t('targetHealth.tip.' + tip);
  if (/^HTTP_[345]\d\d$/.test(code)) {
    if (code === 'HTTP_429') return advice('rate_limit');
    if (code === 'HTTP_407') return advice('proxy_auth');
    const tip = code === 'HTTP_403' || code === 'HTTP_401' ? 'error.siteRefuses'
      : code[5] === '5' ? 'targetHealth.tip.http_5xx' : 'targetHealth.tip.status';
    return 'HTTP ' + code.slice(5) + ' · ' + t(tip);
  }
  switch (code) {
    case 'HTTP_3XX': return advice('http_3xx', 'status');
    case 'HTTP_4XX': return advice('http_4xx', 'status');
    case 'HTTP_5XX': return advice('http_5xx');
    case 'DNS_ERROR': case 'DNS_TIMEOUT': case 'SOURCE_DNS_ERROR': case 'DEVICE_DNS_FAILURE':
      return advice('dns');
    case 'TLS_ERROR': case 'TLS_CERT_INVALID': case 'SOURCE_TLS_ERROR':
      return advice('tls');
    case 'ReadTimeout': case 'ConnectTimeout':
    case 'TimeoutError': case 'E_GATEWAY_DEADLINE':
      return t('targetHealth.timeout') + ' · ' + t('error.connection');
    case 'UNREACHABLE': case 'ConnectError':
      return t('error.connection');
    case 'AUTH_FAILED': case 'E_SECRET_UPSTREAM_AUTH_FAILED': case 'E_SECRET_UPSTREAM_AUTH_REQUIRED':
      return t('diag.stage.auth') + ' · ' + t('targetHealth.tip.proxy_auth');
    case 'PermissionError': case 'FileNotFoundError': case 'OperationalError':
      return t('error.storage');
    case 'BODY_TOO_LARGE': return advice('response_limit');
    case 'HASH_MISMATCH': case 'CONTENT_MISMATCH': case 'JSON_ASSERT': case 'CONTENT_TYPE':
      return advice('assertion');
    default: {
      const known = failureText(code), source = sourceKeys.find(([shape]) => shape.test(code))?.[1];
      return known ? [known, failureText(code, 'action')].filter(Boolean).join(' · ') : source ? t(source) : '';
    }
  }
}

// Old endpoints report fixed sentences rather than codes. Match them exactly
// and translate only trusted constants, never interpolated exception details.
const legacyServerKeys = {
  'job changed since preview': 'jobs.changed',
  'Проверка уже идёт. Сначала остановите её.': 'results.exportRunning',
  'Сначала остановите текущую операцию.': 'results.exportRunning',
  'Данные уже используются другим процессом.': 'results.exportRunning',
  'Эта папка data уже используется другим запуском.': 'results.exportRunning',
  'Сначала запустите проверку.': 'results.noneYet',
  'Активный профиль не найден. Сначала запустите проверку.': 'results.noneYet',
  'Нет опубликованного снимка экспорта.': 'results.noneYet',
  'Снимок экспорта устарел; выполните перепроверку.': 'results.exportStale',
  'Файл снимка недоступен; выполните проверку заново.': 'freshFile.failed',
  'Снимок экспорта завершился ошибкой.': 'freshFile.failed',
  'Обновите страницу приложения.': 'error.session',
  'Запрос с другого сайта отклонён.': 'error.accessDenied',
  'Неверный адрес приложения.': 'error.accessDenied',
  'Проверьте поля настроек.': 'error.input',
  'Не удалось записать настройки. Проверьте доступ к папке data.': 'error.storage',
  'Не удалось прочитать данные. Повторите после завершения операции.': 'results.exportRunning',
  'Слишком большой запрос.': 'error.limit',
  'Проверьте формат файла и сопоставление колонок.': 'imp.mappingHint',
  'Некорректный адрес прокси.': 'workspace.personal.invalidAddress',
  'Не удалось прочитать локальный denylist; обновите список.': 'report.denylistError',
  'Не удалось получить список источников с GitHub.': 'error.sourceRead',
  'Сначала выполните проверку: быстрый тест использует её targets.': 'results.noneYet',
  'В активном профиле нет targets для быстрого теста.': 'error.needTarget',
  'Не удалось прочитать локальный denylist.': 'report.denylistError',
  'Область изменилась: обновите таблицу и повторите действие.': 'toast.scopeChanged',
  'Обновите таблицу и выберите свежие результаты.': 'toast.scopeChanged',
  'Обновите таблицу перед скачиванием.': 'toast.scopeChanged',
  'Обновите таблицу перед экспортом выборки.': 'toast.scopeChanged',
  'Локальная база ещё не создана. Сначала соберите адреса.': 'results.noneYet',
  'Повторите предпросмотр.': 'fix.expired',
  'Не удалось проверить резервную копию.': 'maint.backupVerificationFailed',
  'Укажите новую папку данных.': 'maint.compareTarget',
  'Коллекция не найдена. Проверьте выбранный список.': 'pickedList.changed',
  stale_selection: 'toast.scopeChanged', geoip_changed: 'toast.scopeChanged',
  'Проверка идёт и держит базу. Дождитесь окончания или остановите её.': 'results.exportRunning',
  'Сохранённый результат повреждён.': 'measure.unavailable',
  'Каталог источников недоступен.': 'error.sourceRead',
  'Укажите источник.': 'error.sourceWhich',
  'Укажите источники.': 'error.sourceWhich',
  'Выберите хотя бы один источник для сравнения.': 'error.sourceWhich',
  'Укажите адрес списка.': 'error.sourceWhich',
  'Укажите источник или адрес списка.': 'error.sourceWhich',
  'Такого источника нет в каталоге.': 'error.sourceWhich',
  'Это не список прокси-адресов: формат источника не поддерживается сборщиком.': 'error.sourceFormat',
  'Система сообщает об отключении сети. Незавершённые проверки отложены.': 'error.connection',
  'The operating system reports the network is down. Unfinished checks were deferred.': 'error.connection',
  'Start at login is off.': 'desk.autostartStateOff',
  'Запуск при входе выключен.': 'desk.autostartStateOff',
  'Start at login is on.': 'desk.autostartStateOn',
  'Запуск при входе включён.': 'desk.autostartStateOn',
  'source checkout: data/ next to the project': 'desk.modeSourceCheckout',
  'исходники проекта: data/ рядом с проектом': 'desk.modeSourceCheckout',
};

const legacyRussian = new Map(Object.entries(serverMessagesEn).map(([ru, en]) => [en, ru]));

function diagnosticPrefix(line) {
  const code = line.match(/^(?:(?:Ошибка(?: экспорта)?|Error|Export error|Warning|Предупреждение):\s*)?([a-zA-Z0-9_]{1,64})(?:[ :].*)?$/)?.[1];
  const advice = serverCodeText(code);
  return advice ? code + ' · ' + advice : '';
}

function serverText(text, context = {}) {
  const coded = serverCodeText(context.code);
  if (coded) return coded;
  const raw = typeof text === 'string' ? text.trim() : '';
  const trimmed = legacyRussian.get(raw) || raw;
  const direct = serverCodeText(trimmed);
  if (direct) return direct;
  const prefix = diagnosticPrefix(trimmed);
  if (prefix) return prefix;
  if (Object.hasOwn(maintenanceErrorKeys, trimmed)) return t(maintenanceErrorKeys[trimmed]);
  if (Object.hasOwn(legacyServerKeys, trimmed)) return t(legacyServerKeys[trimmed]);
  // What follows the colon can hold a path, so only its kind is told: somebody else holds the file, or it cannot be read.
  if (/^Не удалось (?:создать резервную копию|удалить данные|посчитать объём очистки|прочитать папку data|прочитать источник|восстановить|перенести папку данных):/.test(trimmed)) {
    const why = t(/\b(?:locked|busy)\b|занят/i.test(trimmed) ? 'results.exportRunning' : 'error.storage');
    return trimmed.startsWith('Не удалось создать') ? t('maint.backupCreateFailed', {error:why}) : trimmed.startsWith('Не удалось восстановить') ? t('maint.compareFailed') : why;
  }
  if (/^(?:База данных занята другой операцией|Данные уже используются другим процессом)/.test(trimmed)) {
    return t('results.exportRunning');
  }
  if (/^(?:Источник:|Source:|Не удалось скачать базу|Could not download the)/.test(trimmed)) return t('error.sourceRead');
  if (trimmed.startsWith('no measurement exists for ')) return t('sourceCompare.warnNothingMeasured');
  if (Object.hasOwn(serverMessagesEn, trimmed)) {
    if (lang === 'en') return serverMessagesEn[trimmed];
    if (lang === 'ru') return trimmed;
    if (/^(?:Список|Превышен)/.test(trimmed)) return t('error.limit');
    if (/^Страны:/.test(trimmed)) return t('geo.countriesHint');
    if (/^База стран/.test(trimmed)) return t('geo.missing') + ' · ' + t('geo.hint');
    if (/^Включите источники/.test(trimmed)) return t('error.sourceRead');
    return t('error.input');
  }
  if (context.api) {
    if (context.status === 401 || context.status === 403) return t('error.accessDenied');
    if (context.status === 413) return t('error.limit');
    if (context.status === 429) return t('targetHealth.tip.rate_limit');
    if (context.status === 408 || context.status === 504) return t('error.timeout');
    return t('error.unexpected');
  }
  // Existing local guidance (for example a diagnostic action or a desktop
  // layout description) also uses serverText. Do not erase such guidance.
  if (/^(?:Ошибка(?: экспорта)?|Error|Export error|Warning|Предупреждение):/i.test(trimmed)) {
    return t('error.unexpected');
  }
  if (typeof text !== 'string' || /(?:[a-z][\w+.-]*:\/\/|\b(?:token|secret|password|authorization|api[_-]?key)\s*[:=]|(?:^|\s)(?:\/Users\/|\/home\/|[a-z]:[\\/])|^E_[A-Z_]+)/i.test(trimmed)) {
    return t('error.unexpected');
  }
  return text;
}

function serverLogLine(raw) {
  const line = raw.trim();
  if (!line) return '';
  const source = line.match(/^(?:Источник (\d+): строк (\d+), заблокировано (\d+), страниц (\d+), ошибка |Source (\d+): rows (\d+), blocked (\d+), pages (\d+), error )(.+)$/);
  if (source) {
    const [number, rows, blocked, pages] = source.slice(source[1] ? 1 : 5);
    const code = source[9];
    const reason = serverCodeText(code);
    const outcome = code === 'нет' || code === 'none' ? t('report.statusDone')
      : reason ? code + ' · ' + reason : t('error.sourceRead');
    return [t('report.source', {number}), rows + ' ' + t('sources.lines'), t('col.blocked') + ' ' + blocked,
      t('cat.pages') + ' ' + pages, outcome].join(' · ');
  }
  const pause = line.match(/^(?:Цель|Target) (\d+|\?) (?:вернула|returned) HTTP ([45]\d\d)\. (?:Незавершённые проверки отложены|Unfinished checks were deferred)\.(?: (?:Повторите не раньше чем через |Wait at least )(\d+)(?: с\.| seconds before retrying\.))?$/);
  if (pause) {
    const result = t('details.targetService', {number:pause[1]}) + ' · ' + serverCodeText('HTTP_' + pause[2]);
    return pause[3] ? result + ' ' + t('error.retryAfter', {seconds:pause[3]}) : result;
  }
  const checked = line.match(/^(?:Проверено|Checked) (\d+)\/(\d+); (?:подходят|matching) (\d+); (?:сохранено|saved) (\d+)$/);
  if (checked) return t('results.compareChecked') + ' ' + checked[1] + '/' + checked[2] + ' · '
    + t('results.comparePassed') + ' ' + checked[3] + ' · ' + t('results.compareExported') + ' ' + checked[4];
  const progress = line.match(/^(?:Проверено|Checked) (\d+)\/(\d+); (\d+(?:\.\d+)?) (?:прокси|proxies)\/(?:с|s); (?:осталось )?~(\d+(?:\.\d+)?) (?:мин|min left)$/);
  if (progress) return t('results.compareChecked') + ' ' + progress[1] + '/' + progress[2] + ' · '
    + t('monitor.speed') + ' ' + progress[3] + ' · ' + t('monitor.eta') + ' ' + t('duration.minutes', {count:progress[4]});
  const collection = line.match(/^(?:В выбранной коллекции|Selected collection has) (\d+) (?:адресов, добавлено |addresses, )(\d+)(?: added)?\.$/);
  if (collection) return t('pool.unit.endpoint') + ' ' + collection[1] + ' · ' + t('svc.state.added') + ' ' + collection[2];
  const job = line.match(/^(?:Задание|job): (job-[a-f0-9]{16})$/);
  if (job) return t('monitor.job') + ' · ' + job[1];
  const workers = line.match(/^(?:Воркеров|Workers): (\d+); (?:полный обход; профиль|full pass; profile) ([0-9a-f]{20})$/);
  if (workers) return t('check.workers') + ' ' + workers[1] + t('job.profile', {profile:workers[2]});
  const waiting = line.match(/^(?:Сохранено|Saved) (\d+)\. (?:Следующая перепроверка рабочих прокси через|Next re-check of working proxies in) (\d+(?:\.\d+)?) (?:мин|min)\.$/);
  if (waiting) return t('results.compareExported') + ' ' + waiting[1] + ' · ' + t('watch.label') + ' ' + t('duration.minutes', {count:waiting[2]});
  if (/^(?:Проверка анонимности: judge|Anonymity check: judge) /.test(line)) return t('plan.judge');
  if (/^(?:Не удалось определить внешний IP|Could not detect the external IP)/.test(line)) return t('plan.judge') + ' · ' + t('error.connection');
  if (/^(?:Остановлено\. Завершённые проверки сохранены|Stopped\. Finished checks are saved)/.test(line)) return t('phase.stopped') + ' · ' + t('monitor.callout');
  const prefix = diagnosticPrefix(line);
  if (prefix) return prefix;
  if (/^(?:Ошибка|Error|Export error|Предупреждение|Warning|Не удалось|Could not|E_)/.test(line)
      || Object.hasOwn(serverMessagesEn, line) || legacyRussian.has(line) || Object.hasOwn(legacyServerKeys, line)
      || Object.hasOwn(maintenanceErrorKeys, line)) return serverText(line, {api:true});
  return t('error.logHidden');
}

const serverLog = text => String(text).split('\n').slice(-600).map(serverLogLine).join('\n');

function applyI18n(root=document) {
  root.querySelectorAll('[data-i18n]').forEach(node => {
    if (node.classList.contains('gateway-status-badge')) {
      const isOnline = Boolean(typeof state !== 'undefined' && state && state.gateway && state.gateway.address);
      node.textContent = isOnline ? t('gateway.online') : t('gateway.offline');
      return;
    }
    const key = node.dataset.i18n;
    if (key === 'unit.ms') {
      node.textContent = lang === 'ru' ? 'мс' : 'ms';
    } else {
      node.textContent = t(key);
    }
  });
  // Only static dictionary markup is inserted here; user data never reaches this path.
  root.querySelectorAll('[data-i18n-html]').forEach(node => { node.innerHTML = t(node.dataset.i18nHtml); });
  for (const attribute of ['placeholder', 'title', 'aria-label']) {
    root.querySelectorAll(`[data-i18n-${attribute}]`).forEach(node => node.setAttribute(attribute, t(node.getAttribute(`data-i18n-${attribute}`))));
  }
}

const numeric = ['attempts', 'timeout', 'connect_timeout', 'workers', 'prefilter', 'rate', 'max_bytes', 'source_timeout', 'top', 'min_success', 'max_latency', 'want', 'watch', 'reputation-timeout'];
const profileLabel = profile => messages.en['profile.' + profile] ? t('profile.' + profile) : profile;
const fmt = n => Number(n || 0).toLocaleString(lang === 'ru' ? 'ru-RU' : 'en-US');

const ms = value => t('unit.ms', {value});
const esc = value => String(value ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;', '<':'&lt;', '>':'&gt;', '"':'&quot;', "'":'&#39;'}[c]));

const animatedNumbersMap = new WeakMap();

function animateNumber(element, targetValue, format = fmt) {
  if (!element) return;
  const target = Math.max(0, Math.round(Number(targetValue) || 0));

  if (!animatedNumbersMap.has(element)) {
    animatedNumbersMap.set(element, target);
    element.textContent = format(target);
    return;
  }

  const current = animatedNumbersMap.get(element);
  if (current === target) return;

  animatedNumbersMap.set(element, target);

  if (document.hidden || !element.getClientRects?.().length || window.matchMedia?.('(prefers-reduced-motion: reduce)').matches) {
    element.textContent = format(target);
    return;
  }

  const start = current;
  const diff = target - start;
  const duration = 400;
  const startTime = performance.now();

  function step(now) {
    if (target !== animatedNumbersMap.get(element)) return;
    if (document.hidden) { element.textContent = format(target); return; }
    const elapsed = now - startTime;
    const progress = Math.min(1, elapsed / duration);
    const factor = 1 - Math.pow(1 - progress, 3);
    const val = Math.round(start + diff * factor);
    element.textContent = format(val);
    if (progress < 1) {
      requestAnimationFrame(step);
    } else {
      element.textContent = format(target);
    }
  }

  requestAnimationFrame(step);
}

let toastHideTimer;
let pwToasterInstance = null;

function toast(message, error=false) {
  if (message === null || message === undefined) return;
  const text = String(message).trim();
  if (!text) return; // NEVER show with empty text

  const kitHost = $('pw-toaster');
  if (kitHost && globalThis.PWKit?.createToaster) {
    if (!pwToasterInstance) {
      pwToasterInstance = PWKit.createToaster(kitHost, {maxVisible: 2, duration: 3600});
    }
    pwToasterInstance.show({message: text, tone: error ? 'trouble' : 'success', duration: error ? 7000 : 3600});
    return;
  }

  clearTimeout(toastTimer);
  clearTimeout(toastHideTimer);
  const node = $('toast');
  if (!node) return;

  node.classList.remove('toast-hiding');
  node.className = error ? 'error' : '';
  node.style.pointerEvents = 'none'; // Never block clicks
  const ico = typeof pwIcon === 'function' ? pwIcon(error ? 'alert' : 'check', 14) : (error ? '!' : '✓');
  node.innerHTML = `<span class="toast-icon">${ico}</span><span class="toast-msg">${esc(text)}</span><span class="toast-progress"></span>`;
  node.hidden = false;

  // Restart CSS animation for smooth slide down + fade
  node.style.animation = 'none';
  void node.offsetWidth;
  node.style.animation = '';

  // Errors stay longer: a user who tabbed away must still see what failed.
  toastTimer = setTimeout(() => {
    node.classList.add('toast-hiding');
    toastHideTimer = setTimeout(() => {
      node.hidden = true;
      node.classList.remove('toast-hiding');
      node.textContent = '';
    }, 240);
  }, error ? 8000 : 3500);
}

const UNCHANGED = Symbol('unchanged'); // a 304 from a conditional request: the answer is the one already on screen

// AbortController + timer works in older embedded browsers without timed signals.
function abortAfter(ms) {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), ms);
  return {signal: controller.signal, clear: () => clearTimeout(timer)};
}

// The browser supplies Origin and Fetch Metadata. Keep the grant in this
// closure only, never on a URL, in the DOM, in storage or in a cookie.
const guiFetch = (() => {
  const local = {mode: 'same-origin', credentials: 'omit', redirect: 'error'};
  const marker = {'X-Workbench-Request': 'gui'};
  let session;

  // No answer at all, neither a refusal nor a limit of time: perhaps the program is closed.
  const ask = (path, options) => fetch(path, options).catch(error => {
    if (error instanceof TypeError && typeof programClosed === 'object') programClosed.suspect();
    throw error;
  });

  async function openSession() {
    const timeout = abortAfter(10000);
    try {
      const response = await ask('/api/session', {
        ...local, method: 'POST', headers: marker, signal: timeout.signal
      });
      const data = response.ok && await response.json();
      if (!data.session) throw Object.assign(new Error(t('error.session')), {code: 'session_required'});
      return data.session;
    } finally {
      timeout.clear();
    }
  }

  return async (path, options = {}) => {
    session ??= openSession().catch(error => {
      session = null;
      throw error;
    });
    const pass = await session;
    // The menu of the computer speaks the language of the page.
    const language = globalThis.document?.documentElement?.lang;
    const headers = {...options.headers, ...marker, 'X-Workbench-Session': pass, ...(language && {'X-Workbench-Language': language})};
    return ask(path, {...options, ...local, headers});
  };
})();

const SETTINGS_FORM_WRITES = {
  '/api/settings': 'form',
  '/api/settings/import': 'import',
  '/api/sources/prune': 'form',
  '/api/sources/update': 'form',
  '/api/sources/set': 'sources',
  '/api/sources/toggle': 'sources',
  '/api/sources/select': 'sources',
  '/api/sources/remove': 'sources',
};
let settingsWritesInFlight = 0;

async function api(path, body, opts) {
  const startsScan = path === '/api/start' && body && body.action !== 'export' && body.quick_start !== true;
  const write = body === undefined ? null : startsScan ? 'form' : SETTINGS_FORM_WRITES[path];
  if (!write) return requestApi(path, body, opts);
  settingsWritesInFlight += 1;
  try {
    const result = await requestApi(path, body, opts);
    if (write === 'form') savedSettingsForm = settingsFormSnapshot(startsScan ? body.settings : body);
    if (savedSettingsForm && Array.isArray(result?.settings?.sources)) {
      savedSettingsForm.sources = result.settings.sources;
    }
    return result;
  } finally {
    settingsWritesInFlight -= 1;
  }
}

async function requestApi(path, body, opts) {
  const timeoutMs = opts && opts.timeoutMs ? opts.timeoutMs : 30000;
  const wantsEtag = Boolean(opts && 'etag' in opts); // first poll has no tag yet: null means "capture it"
  const headers = {'Content-Type': 'application/json'};
  if (wantsEtag && opts.etag) headers['If-None-Match'] = opts.etag;
  let response;
  const timeout = abortAfter(timeoutMs);
  try {
    response = await guiFetch(path, {
      method: body === undefined ? 'GET' : 'POST',
      headers,
      body: body === undefined ? undefined : JSON.stringify(body),
      signal: timeout.signal
    });
  } catch (error) {
    const reason = error?.name === 'TimeoutError' || error?.name === 'AbortError' ? 'LOCAL_TIMEOUT'
      : error?.code === 'session_required' ? 'session_required'
      : error instanceof TypeError ? 'LOCAL_DISCONNECTED' : 'LOCAL_ERROR';
    globalThis.pwbErrorHelp?.record(path, reason);
    if (reason === 'LOCAL_TIMEOUT') throw new Error(t('error.timeout'));
    if (error instanceof TypeError) throw new Error(t('error.network'));
    if (error?.code === 'session_required') throw Object.assign(new Error(t('error.session')), {code:'session_required'});
    throw new Error(t('error.unexpected'));
  } finally {
    timeout.clear();
  }
  if (opts?.download) {
    if (!response.ok) globalThis.pwbErrorHelp?.record(path, '', response.status);
    return response;
  }
  if (wantsEtag && response.status === 304) return UNCHANGED;
  let value = null;
  try { value = await response.json(); } catch {
    if (response.ok && response.status !== 204) {
      globalThis.pwbErrorHelp?.record(path, 'LOCAL_INVALID_REPLY', response.status);
      throw new Error(uiLabel('helpErrors.invalidReply'));
    }
  }
  if (!response.ok) {
    const rawCode = value?.code ?? value?.error?.code;
    const code = typeof rawCode === 'string' && /^[A-Za-z][A-Za-z0-9_]{0,63}$/.test(rawCode) ? rawCode : '';
    const message = code === 'session_required' ? t('error.session')
      : serverText(value?.error, {api:true, code, status:response.status});
    const line = path === '/api/import/preview' && Number.isSafeInteger(value?.line) && value.line > 0 && value.line <= 1000000
      ? t('fix.first', {line:value.line}) + ' · ' : '';
    const error = new Error(line + message);
    error.status = response.status;
    if (code) error.code = code;
    if (code === 'provider_rate' && Number.isFinite(value?.retry_at) && value.retry_at > 0 && value.retry_at <= 253402300799) {
      error.retryAt = value.retry_at;
    }
    if (error.code === 'invalid_plan') {
      const fields = ['targets','attempts','timeout','connect_timeout','max_bytes','min_success','fail_fast',
        'min_anonymity','anonymity','request_profile','url','method','statuses','headers','contains','sha256','name'];
      error.target = Number.isInteger(value.target) && value.target >= 0 && value.target < 20 ? value.target : null;
      error.field = fields.includes(value.field) ? value.field : null;
    }
    globalThis.pwbErrorHelp?.record(path, code, response.status, error.retryAt, line ? value.line : 0);
    throw error;
  }
  if (value?.ok === false) {
    globalThis.pwbErrorHelp?.record(path, value.code || value.error?.code || value.error, 0, value.retry_at);
  }
  return wantsEtag ? {value, etag: response.headers.get('ETag') || ''} : value;
}
