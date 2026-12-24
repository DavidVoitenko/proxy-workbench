(function (root, factory) {
  const api = factory(root);
  if (typeof module === "object" && module && module.exports) {
    module.exports = api;
  }
  if (root) {
    root.PWBPopup = api;
  }
})(typeof globalThis !== "undefined" ? globalThis : self, function (root) {
  "use strict";

  const MESSAGES = Object.freeze({
    en: Object.freeze({
      pageTitle: "Proxy Workbench Local Port",
      subtitle: "Local group port",
      ariaStatus: "Current status",
      labelLocalPort: "Local port",
      endpointNone: "Not selected",
      endpointSites: "By site assignments",
      labelExitIp: "IP from file",
      exitIpUnknown: "Unknown",
      exitIpNoteNone: "No confirmed local measurement",
      exitIpNoteConfirmed: "Confirmed local measurement",
      exitIpNoteMeasuredAt: "Local measurement: {time}",
      echoCheckBtn: "Check IP now",
      echoNotice: "When you click, your server sees the request address. Check the server address: {url}",
      echoDisabled: "Connect the whole profile with more than 6 seconds left.",
      echoReady: "IP not checked",
      echoChecking: "Checking IP...",
      echoResult: "IP at {time}: {address}",
      echoUnconfirmed: "IP not confirmed. Check the connection and your server.",
      labelTimeLeft: "Time left",
      sessionExpired: "Time expired",
      ariaGroupSelection: "Group selection",
      labelCountry: "Country",
      labelGroup: "Group",
      labelDuration: "Connection duration",
      durationManual: "Until disconnected manually",
      duration5m: "5 minutes",
      duration15m: "15 minutes",
      duration30m: "30 minutes",
      duration1h: "1 hour",
      duration2h: "2 hours",
      duration4h: "4 hours",
      duration8h: "8 hours",
      actionConnect: "Connect",
      actionDisconnect: "Disconnect",
      lockHint: "Disconnect before changing the group.",
      ariaImportGroups: "Import groups",
      importBtn: "Import JSON or CSV",
      clearBtn: "Clear",
      sitesSummary: "Sites and connection mode",
      labelMode: "Through personal gateway",
      modeAllOption: "Whole profile through the selected group",
      modeSitesOption: "Assigned sites only",
      labelSiteList: "Your sites and port numbers",
      siteListPlaceholder: "shop.example 8901\nnews.example 8902",
      sitesHint: "One line per site. Enter an exact domain name without a path and a port from your group list. In Assigned sites only mode, other addresses connect directly.",
      saveSettingsBtn: "Save mode, sites, and duration",
      transferSummary: "Transfer settings",
      transferHint: "Disconnect before transferring. The file contains your group and site names. Keep it private.",
      exportSettingsBtn: "Save settings to JSON",
      openSettingsBtn: "Open settings file",
      undoSettingsBtn: "Undo last import",
      ariaSettingsPlan: "Compare settings",
      planHeadingCompare: "Compare settings",
      planHeadingUndo: "Undo import",
      planHeadingReplace: "Replace settings",
      confirmScopeLabel: "I allow the shown changes to scope, duration, or port bindings.",
      confirmSettingsLabel: "I own these sites and local ports. Replace settings without connecting.",
      applySettingsBtn: "Apply changes",
      cancelBtn: "Cancel",
      footerPrefix: "Group proxy · 127.0.0.1",
      footerLink: "Proxy Workbench: free VPN and free proxies, open source",
      statusPrivateAccess: "Permission needed",
      statusPolicyBlocked: "Browser policy",
      statusControlledByOther: "Other extension",
      statusError: "Port error",
      statusConnected: "Connected",
      statusDisconnected: "Disconnected",
      countryAll: "All countries",
      countryNone: "No country",
      groupsEmpty: "No imported groups",
      modeTextSites: "Only assigned sites go through the gateway. Other addresses connect directly.",
      modeTextAll: "Whole profile through the selected group, except local addresses.",
      emptyDash: "-",
      durationMinutesShort: "{minutes} min",
      durationManualLower: "until disconnected manually",
      diffDuration: "Duration: {duration}",
      diffGroups: "Groups ({count})",
      diffAssignments: "Assignments ({count})",
      diffBefore: "Current",
      diffAfter: "After replacement",
      conflictPorts: "Changed or reused ports: {ports}.",
      conflictReassigned: "New group for sites: {sites}.",
      conflictBroader: "Review the scope and duration for the next connection.",
      conflictVerifyLocal: "Check that these ports are running on this device.",
      saveFirstAll: "Save mode, site, and duration changes first.",
      saveFirstModeSites: "Save mode and site changes first.",
      confirmSaveSettings: "{modeText}\nI confirm these are my sites and ports. Save settings?",
      settingsSaved: "Settings saved. Disconnected.",
      confirmConnectSites: "{modeText}\nConnect my sites through the listed local ports?",
      importUndone: "Import undone.",
      settingsTransferred: "Settings transferred. Disconnected.",
      groupsCleared: "Group list cleared.",
      groupsImported: "Imported groups: {count}.",
      groupFileReadError: "Could not read the group file. Choose a UTF-8 JSON or CSV file.",
      err_empty_file: "The selected file is empty.",
      err_file_too_large: "The file is too large (max 256 KB).",
      err_invalid_json: "The file is not valid JSON.",
      err_invalid_local_csv: "Choose a Workbench CSV with a header, address 127.0.0.1, and HTTP ports.",
      err_disconnect_for_csv: "Disconnect the current port first, then choose the CSV again.",
      err_invalid_schema: "Unsupported group import schema.",
      err_unknown_field: "The import file contains unknown fields.",
      err_forbidden_secret: "Import rejected: secret or credential fields are not allowed.",
      err_no_groups: "The file contains no groups.",
      err_too_many_groups: "Too many groups in one file (max 200).",
      err_invalid_group: "Invalid group entry in the file.",
      err_duplicate_id: "Duplicate group ID in the file.",
      err_duplicate_port: "Duplicate local port number in the file.",
      err_non_loopback_host: "Only the local address 127.0.0.1 is allowed.",
      err_invalid_port: "Invalid port number (1 to 65535).",
      err_invalid_scheme: "Unsupported group protocol (only http or socks5).",
      err_invalid_duration: "Choose a connection duration from the list.",
      err_invalid_settings: "Choose a Proxy Workbench settings file without active connections or extra fields.",
      err_invalid_sites: "Check exact domain names and port numbers. Duplicates, paths, and wildcards are not allowed.",
      err_assigned_group_changed: "This list changes the port of an assigned site. Edit site assignments first.",
      err_undo_unavailable: "There is no saved state to undo.",
      err_same_settings: "The file matches your current settings.",
      err_stale_settings: "Settings changed or five minutes passed. Open the comparison again.",
      err_confirmation_required: "Confirm the changes after reviewing them.",
      err_alarm_unavailable: "Could not set the timer. Not connected.",
      err_session_expired: "The connection time expired.",
      err_invalid_country: "Invalid country code (ISO-3166-1 alpha-2).",
      err_invalid_exit_ip: "Invalid local exit IP entry.",
      err_policy_blocked: "Proxy settings are blocked by browser policy.",
      err_controlled_by_other: "Proxy settings are controlled by another extension.",
      err_disconnect_first: "Disconnect first.",
      err_no_group_selected: "Import and select a group first.",
      err_proxy_connection_failed: "The local Workbench port is not responding.",
      err_proxy_error: "Connection error through the local port.",
      err_proxy_apply_failed: "Could not apply proxy settings.",
      err_proxy_control_lost: "Proxy control moved to external settings.",
      err_private_access_required: "In Firefox, open Add-ons and themes > Proxy Workbench > Run in Private Windows > Allow, then reopen this popup. The setting applies to private windows too.",
      err_proxy_clear_failed: "Could not disconnect the proxy. Try again or disable the extension in the browser.",
      err_proxy_state_mismatch: "Proxy settings changed. The extension left them as they are. Check browser settings.",
      err_internal_error: "Could not read extension state. Reopen this popup.",
      err_storage_error: "Could not save extension state.",
      err_fallback: "Action failed ({code}).",
    }),
    ru: Object.freeze({
      pageTitle: "Proxy Workbench Local Port",
      subtitle: "Локальный порт группы",
      ariaStatus: "Текущее состояние",
      labelLocalPort: "Локальный порт",
      endpointNone: "Не выбран",
      endpointSites: "По назначениям сайтов",
      labelExitIp: "IP из файла",
      exitIpUnknown: "Неизвестно",
      exitIpNoteNone: "Нет локального подтверждённого измерения",
      exitIpNoteConfirmed: "Локальное подтверждённое измерение",
      exitIpNoteMeasuredAt: "Локальное измерение: {time}",
      echoCheckBtn: "Проверить IP сейчас",
      echoNotice: "По нажатию ваш сервер увидит адрес запроса. Проверьте адрес сервера — {url}",
      echoDisabled: "Нужно подтверждённое подключение всего профиля с запасом более 6 секунд.",
      echoReady: "IP не проверен",
      echoChecking: "Проверяем IP…",
      echoResult: "IP в {time} — {address}",
      echoUnconfirmed: "IP не подтверждён. Проверьте подключение и свой сервер.",
      labelTimeLeft: "До отключения",
      sessionExpired: "Срок истёк",
      ariaGroupSelection: "Выбор группы",
      labelCountry: "Страна",
      labelGroup: "Группа",
      labelDuration: "Срок подключения",
      durationManual: "До ручного отключения",
      duration5m: "5 минут",
      duration15m: "15 минут",
      duration30m: "30 минут",
      duration1h: "1 час",
      duration2h: "2 часа",
      duration4h: "4 часа",
      duration8h: "8 часов",
      actionConnect: "Включить",
      actionDisconnect: "Выключить",
      lockHint: "Для смены группы сначала выключите подключение.",
      ariaImportGroups: "Импорт групп",
      importBtn: "Импорт JSON или CSV",
      clearBtn: "Очистить",
      sitesSummary: "Сайты и режим подключения",
      labelMode: "Через личный шлюз",
      modeAllOption: "Весь профиль через выбранную группу",
      modeSitesOption: "Только назначенные сайты",
      labelSiteList: "Свои сайты и номера портов",
      siteListPlaceholder: "shop.example 8901\nnews.example 8902",
      sitesHint: "Одна строка на сайт. Укажите точное имя без пути и порт из списка групп. В режиме «Только назначенные сайты» остальные адреса открываются напрямую.",
      saveSettingsBtn: "Сохранить режим, сайты и срок",
      transferSummary: "Перенос настроек",
      transferHint: "Отключите прокси перед переносом. Файл содержит имена ваших групп и сайтов. Храните его приватно.",
      exportSettingsBtn: "Сохранить настройки в JSON",
      openSettingsBtn: "Открыть файл настроек",
      undoSettingsBtn: "Отменить последний импорт",
      ariaSettingsPlan: "Сравнение настроек",
      planHeadingCompare: "Сравнение настроек",
      planHeadingUndo: "Отмена импорта",
      planHeadingReplace: "Замена настроек",
      confirmScopeLabel: "Разрешаю показанные изменения охвата, срока или привязки портов.",
      confirmSettingsLabel: "Эти сайты и локальные порты принадлежат мне. Заменить настройки без подключения.",
      applySettingsBtn: "Применить изменения",
      cancelBtn: "Отмена",
      footerPrefix: "Прокси группы · 127.0.0.1",
      footerLink: "Proxy Workbench: бесплатный VPN и бесплатные прокси с открытым кодом",
      statusPrivateAccess: "Нужно разрешение",
      statusPolicyBlocked: "Политика браузера",
      statusControlledByOther: "Другое расширение",
      statusError: "Ошибка порта",
      statusConnected: "Подключено",
      statusDisconnected: "Отключено",
      countryAll: "Все страны",
      countryNone: "Без страны",
      groupsEmpty: "Нет импортированных групп",
      modeTextSites: "Через шлюз идут только назначенные сайты. Остальные адреса — напрямую.",
      modeTextAll: "Весь профиль через выбранную группу, кроме локальных адресов.",
      emptyDash: "—",
      durationMinutesShort: "{minutes} мин",
      durationManualLower: "до ручного отключения",
      diffDuration: "Срок — {duration}",
      diffGroups: "Группы ({count})",
      diffAssignments: "Назначения ({count})",
      diffBefore: "Сейчас",
      diffAfter: "После замены",
      conflictPorts: "Изменённые или занятые порты — {ports}.",
      conflictReassigned: "Новая группа для сайтов — {sites}.",
      conflictBroader: "Обратите внимание на охват и длительность следующего подключения.",
      conflictVerifyLocal: "Проверьте, что эти порты работают на этом устройстве.",
      saveFirstAll: "Сначала сохраните изменения режима, сайтов и срока.",
      saveFirstModeSites: "Сначала сохраните изменения режима и сайтов.",
      confirmSaveSettings: "{modeText}\nПодтверждаю свои сайты и порты. Сохранить настройки?",
      settingsSaved: "Настройки сохранены. Подключение выключено.",
      confirmConnectSites: "{modeText}\nПодключить мои сайты через указанные локальные порты?",
      importUndone: "Импорт отменён.",
      settingsTransferred: "Настройки перенесены. Подключение выключено.",
      groupsCleared: "Список групп очищен.",
      groupsImported: "Импортировано групп: {count}.",
      groupFileReadError: "Не удалось прочитать файл групп. Выберите JSON или CSV в кодировке UTF-8.",
      err_empty_file: "Выбран пустой файл.",
      err_file_too_large: "Файл слишком большой (максимум 256 КБ).",
      err_invalid_json: "Файл не является корректным JSON.",
      err_invalid_local_csv: "Нужен CSV из Workbench с заголовком, адресом 127.0.0.1 и портами HTTP.",
      err_disconnect_for_csv: "Сначала отключите текущий порт, затем выберите CSV ещё раз.",
      err_invalid_schema: "Неподдерживаемая схема импорта групп.",
      err_unknown_field: "В файле импорта есть неизвестные поля.",
      err_forbidden_secret: "Импорт отклонён: запрещённые поля секретов или учётных данных.",
      err_no_groups: "В файле нет ни одной группы.",
      err_too_many_groups: "Слишком много групп в одном файле (максимум 200).",
      err_invalid_group: "Некорректное описание группы в файле.",
      err_duplicate_id: "В файле повторяется идентификатор группы.",
      err_duplicate_port: "В файле повторяется номер локального порта.",
      err_non_loopback_host: "Разрешён только локальный адрес 127.0.0.1.",
      err_invalid_port: "Некорректный номер порта (1..65535).",
      err_invalid_scheme: "Неподдерживаемый протокол группы (только http или socks5).",
      err_invalid_duration: "Выберите срок подключения из списка.",
      err_invalid_settings: "Нужен файл настроек Proxy Workbench без активных подключений и лишних полей.",
      err_invalid_sites: "Проверьте точные доменные имена и номера портов. Повторы, адреса с путём и маски недопустимы.",
      err_assigned_group_changed: "Новый список заменит порт назначенного сайта. Сначала измените назначения в настройках.",
      err_undo_unavailable: "Нет сохранённого состояния для отмены.",
      err_same_settings: "В файле уже сохранены текущие настройки.",
      err_stale_settings: "Настройки изменились или прошло пять минут. Откройте сравнение заново.",
      err_confirmation_required: "Подтвердите изменения после сравнения.",
      err_alarm_unavailable: "Не удалось установить таймер. Подключение не включено.",
      err_session_expired: "Срок подключения истёк.",
      err_invalid_country: "Некорректный код страны (ISO-3166-1 alpha-2).",
      err_invalid_exit_ip: "Некорректная запись локального IP выхода.",
      err_policy_blocked: "Управление прокси заблокировано политикой браузера.",
      err_controlled_by_other: "Прокси управляется другим расширением.",
      err_disconnect_first: "Сначала отключите текущее подключение.",
      err_no_group_selected: "Сначала импортируйте и выберите группу.",
      err_proxy_connection_failed: "Локальный порт Workbench не отвечает.",
      err_proxy_error: "Ошибка соединения через локальный порт.",
      err_proxy_apply_failed: "Не удалось применить настройки прокси.",
      err_proxy_control_lost: "Контроль прокси передан внешним настройкам.",
      err_private_access_required: "В Firefox откройте «Дополнения и темы» → Proxy Workbench → «Работа в приватных окнах» → «Разрешить», затем заново откройте панель. Настройка действует и в приватных окнах.",
      err_proxy_clear_failed: "Не удалось отключить прокси. Повторите выключение или отключите расширение в браузере.",
      err_proxy_state_mismatch: "Настройки прокси изменились. Расширение оставило их без изменений. Проверьте настройки браузера.",
      err_internal_error: "Не удалось прочитать состояние расширения. Откройте панель заново.",
      err_storage_error: "Не удалось сохранить состояние расширения.",
      err_fallback: "Операция не выполнена ({code}).",
    }),
  });

  const ERROR_MESSAGES = Object.freeze(
    Object.fromEntries(
      Object.entries(MESSAGES.en)
        .filter(([key]) => key.startsWith("err_") && key !== "err_fallback")
        .map(([key, value]) => [key.slice(4), value])
    )
  );

  function detectLanguage(nav) {
    const raw = typeof nav?.language === "string" ? nav.language.trim().toLowerCase() : "";
    return raw === "ru" || raw.startsWith("ru-") ? "ru" : "en";
  }

  function formatMessage(lang, key, vars) {
    const dict = MESSAGES[lang] || MESSAGES.en;
    const template = Object.hasOwn(dict, key) ? dict[key] : MESSAGES.en[key] || "";
    if (!vars) {
      return template;
    }
    return template.replace(/\{([a-zA-Z0-9_]+)\}/g, function (_, name) {
      return Object.hasOwn(vars, name) ? String(vars[name]) : "";
    });
  }

  function applyStaticTexts(doc, lang) {
    if (doc.documentElement && typeof doc.documentElement.setAttribute === "function") {
      doc.documentElement.setAttribute("lang", lang);
    }
    const dict = MESSAGES[lang] || MESSAGES.en;
    if (typeof doc.querySelectorAll !== "function") {
      return;
    }
    for (const el of doc.querySelectorAll("[data-i18n]")) {
      const key = el.getAttribute("data-i18n");
      if (key && Object.hasOwn(dict, key)) {
        el.textContent = dict[key];
      }
    }
    for (const el of doc.querySelectorAll("[data-i18n-aria-label]")) {
      const key = el.getAttribute("data-i18n-aria-label");
      if (key && Object.hasOwn(dict, key)) {
        el.setAttribute("aria-label", dict[key]);
      }
    }
    for (const el of doc.querySelectorAll("[data-i18n-placeholder]")) {
      const key = el.getAttribute("data-i18n-placeholder");
      if (key && Object.hasOwn(dict, key)) {
        el.setAttribute("placeholder", dict[key]);
      }
    }
  }

  function statusInfo(state, t) {
    if (state.status === "private_access_required") {
      return { text: t("statusPrivateAccess"), cls: "badge badge-warn" };
    }
    if (state.status === "policy_blocked") {
      return { text: t("statusPolicyBlocked"), cls: "badge badge-warn" };
    }
    if (state.status === "controlled_by_other") {
      return { text: t("statusControlledByOther"), cls: "badge badge-warn" };
    }
    if (state.status === "error") {
      return { text: t("statusError"), cls: "badge badge-err" };
    }
    if (state.status === "connected") {
      return { text: t("statusConnected"), cls: "badge badge-on" };
    }
    return { text: t("statusDisconnected"), cls: "badge badge-off" };
  }

  function formatError(code, lang) {
    if (!code) {
      return "";
    }
    const chosen = lang === "ru" ? "ru" : "en";
    const key = "err_" + code;
    if (Object.hasOwn(MESSAGES[chosen], key)) {
      return MESSAGES[chosen][key];
    }
    return formatMessage(chosen, "err_fallback", { code: code });
  }

  function createRuntimeMessenger(runtimeApi) {
    if (!runtimeApi || typeof runtimeApi.sendMessage !== "function") {
      throw new Error("runtime.sendMessage is required");
    }
    return function sendMessage(payload) {
      return new Promise(function (resolve, reject) {
        let settled = false;
        function done(err, res) {
          if (settled) {
            return;
          }
          settled = true;
          if (err) {
            reject(err);
          } else {
            resolve(res);
          }
        }
        try {
          const maybePromise = runtimeApi.sendMessage(payload, function (response) {
            const lastErr = runtimeApi.lastError
              ? runtimeApi.lastError
              : typeof chrome !== "undefined" &&
                  chrome.runtime &&
                  chrome.runtime.lastError
                ? chrome.runtime.lastError
                : null;
            if (lastErr) {
              done(new Error(lastErr.message || "runtime_error"));
            } else {
              done(null, response);
            }
          });
          if (maybePromise && typeof maybePromise.then === "function") {
            maybePromise.then(
              function (res) {
                done(null, res);
              },
              function (err) {
                done(err);
              }
            );
          }
        } catch (err) {
          done(err);
        }
      });
    };
  }

  function mountPopup(doc, request, contract) {
    const nav =
      (doc && doc.defaultView && doc.defaultView.navigator) ||
      (root && root.navigator) ||
      (typeof navigator !== "undefined" ? navigator : null);
    const lang = detectLanguage(nav);
    const t = function (key, vars) {
      return formatMessage(lang, key, vars);
    };
    const formatErr = function (code) {
      return formatError(code, lang);
    };
    applyStaticTexts(doc, lang);

    const els = {
      statusBadge: doc.getElementById("status-badge"),
      endpointValue: doc.getElementById("endpoint-value"),
      exitIpValue: doc.getElementById("exit-ip-value"),
      exitIpNote: doc.getElementById("exit-ip-note"),
      countrySelect: doc.getElementById("country-select"),
      groupSelect: doc.getElementById("group-select"),
      durationSelect: doc.getElementById("duration-select"),
      mode: doc.getElementById("mode-select"),
      scope: doc.getElementById("active-scope"),
      sites: doc.getElementById("site-list"),
      save: doc.getElementById("save-settings"),
      export: doc.getElementById("export-settings"),
      open: doc.getElementById("choose-settings"),
      file: doc.getElementById("settings-file"),
      undo: doc.getElementById("undo-settings"),
      plan: doc.getElementById("settings-plan"),
      heading: doc.getElementById("plan-heading"),
      diff: doc.getElementById("settings-diff"),
      conflicts: doc.getElementById("settings-conflicts"),
      warning: doc.getElementById("scope-warning"),
      acceptScope: doc.getElementById("confirm-scope"),
      accept: doc.getElementById("confirm-settings"),
      apply: doc.getElementById("apply-settings"),
      cancel: doc.getElementById("cancel-settings"),
      sessionRow: doc.getElementById("session-row"),
      remaining: doc.getElementById("session-remaining"),
      toggleBtn: doc.getElementById("toggle-btn"),
      lockHint: doc.getElementById("lock-hint"),
      importInput: doc.getElementById("import-input"),
      clearBtn: doc.getElementById("clear-btn"),
      feedback: doc.getElementById("feedback"),
    };

    let currentState = null;
    let groupRead = 0;
    let countdown = null;
    let expiredAt = null;
    const browserApi = root.browser || root.chrome;
    const policy = browserApi?.runtime?.getManifest?.()?.content_security_policy;
    const csp = typeof policy === "string" ? policy : policy?.extension_pages;
    const echoUrl = csp?.match(/(?:^|;)\s*connect-src (https:\/\/[a-z0-9.-]+\/ip)\s*(?:;|$)/)?.[1];
    const check = doc.getElementById("echo-check");
    const result = doc.getElementById("echo-result");
    let pending = null;

    function route(state) {
      const group = state?.activeGroup;
      if (!group || state.status !== "connected" || state.control !== "controlled_by_self" ||
          !state.enabled || state.mode !== "all" || state.lastError || state.invalidSettings ||
          state.activeGroupId !== group.id || group.host !== "127.0.0.1" ||
          (state.session && !(state.session.startedAt <= Date.now() &&
            state.session.expiresAt > Date.now() + 6000))) return null;
      return JSON.stringify([group.id, group.port, group.scheme, state.session]);
    }

    function resetEcho() {
      if (!echoUrl || !check) return;
      pending?.abort();
      pending = null;
      check.disabled = !route(currentState);
      result.textContent = check.disabled
        ? t("echoDisabled")
        : t("echoReady");
    }

    async function readAddress(response) {
      if (response.status !== 200 || !response.body ||
          !/^text\/plain(?:;|$)/i.test(response.headers.get("content-type") || "")) throw new Error();
      const reader = response.body.getReader();
      const decoder = new TextDecoder("utf-8", {fatal:true});
      let text = "", size = 0;
      while (true) {
        const {value, done} = await reader.read();
        if (done) break;
        size += value.byteLength;
        if (size > 64) throw new Error();
        text += decoder.decode(value, {stream:true});
      }
      const address = (text + decoder.decode()).trim();
      if (!contract.isValidIpLiteral(address)) throw new Error();
      return address;
    }

    if (echoUrl && check) {
      doc.getElementById("echo-panel").hidden = false;
      doc.getElementById("echo-notice").textContent = t("echoNotice", { url: echoUrl });
      browserApi.proxy?.settings?.onChange?.addListener(() => {
        // Another panel or controller may have switched routes. Re-read the
        // effective setting before allowing a new check on this open panel.
        if (pending || !check.disabled) refresh().catch(() => undefined);
      });
      root.addEventListener("pagehide", resetEcho);
      check.addEventListener("click", async () => {
        const expected = route(currentState);
        if (!expected || pending || check.disabled) return;
        const controller = new AbortController();
        pending = controller;
        check.disabled = true;
        result.textContent = t("echoChecking");
        const timer = root.setTimeout(() => controller.abort(), 5000);
        function confirmRoute(res) {
          if (pending !== controller || controller.signal.aborted || !res?.ok ||
              route(res.state) !== expected || route(currentState) !== expected) throw new Error();
        }
        try {
          confirmRoute(await request({type:"get_state"}));
          const response = await root.fetch(echoUrl, {
            mode:"cors", credentials:"omit", cache:"no-store", redirect:"error",
            referrerPolicy:"no-referrer", signal:controller.signal,
          });
          const address = await readAddress(response);
          confirmRoute(await request({type:"get_state"}));
          result.textContent = t("echoResult", {
            time: new Date().toLocaleTimeString(),
            address: address,
          });
        } catch (_err) {
          if (pending === controller) result.textContent = t("echoUnconfirmed");
        } finally {
          root.clearTimeout(timer);
          controller.abort();
          if (pending === controller) {
            pending = null;
            check.disabled = !route(currentState);
          }
        }
      });
    }

    function showDuration(state) {
      if (!els.durationSelect || !els.sessionRow || !els.remaining) return;
      if (countdown !== null) root.clearInterval(countdown);
      countdown = null;
      els.durationSelect.disabled = state.enabled || Boolean(state.session);
      els.sessionRow.hidden = !state.session;
      if (!state.session) {
        expiredAt = null;
        els.durationSelect.value = String(state.durationMinutes || 0);
        return;
      }
      const { startedAt, expiresAt } = state.session;
      els.durationSelect.value = String((expiresAt - startedAt) / 60000);
      function tick() {
        const now = Date.now();
        const seconds = Math.ceil((expiresAt - now) / 1000);
        // An open panel can outlive the window in which a check is allowed.
        if (echoUrl && check && (pending || !check.disabled) && !route(state)) resetEcho();
        if (seconds <= 0 || now < startedAt) {
          els.remaining.textContent = t("sessionExpired");
          if (countdown !== null) root.clearInterval(countdown);
          countdown = null;
          if (expiredAt !== expiresAt) {
            expiredAt = expiresAt;
            refresh().catch(() => undefined);
          }
          return;
        }
        els.remaining.textContent = [Math.floor(seconds / 3600), Math.floor(seconds / 60) % 60, seconds % 60]
          .map(value => String(value).padStart(2, "0")).join(":");
      }
      countdown = root.setInterval(tick, 1000);
      tick();
    }

    function setFeedback(message, isError) {
      if (!message) {
        els.feedback.textContent = "";
        els.feedback.hidden = true;
        els.feedback.className = "feedback";
        return;
      }
      els.feedback.textContent = message;
      els.feedback.hidden = false;
      els.feedback.className = isError ? "feedback is-error" : "feedback";
    }

    async function sendMessage(message) {
      resetEcho();
      if (echoUrl && check) check.disabled = true;
      try {
        const response = await request(message);
        if (response?.state) return response;
        setFeedback(formatErr(response?.error || "internal_error"), true);
      } catch (_err) {
        setFeedback(formatErr("internal_error"), true);
      }
      return { ok: false, error: "internal_error" };
    }

    function replaceOptions(selectEl, items, selectedValue) {
      while (selectEl.firstChild) {
        selectEl.removeChild(selectEl.firstChild);
      }
      for (let i = 0; i < items.length; i += 1) {
        const option = doc.createElement("option");
        option.value = items[i].value;
        option.textContent = items[i].label;
        if (items[i].value === selectedValue) {
          option.selected = true;
        }
        selectEl.appendChild(option);
      }
    }

    function render(state, notice, isErrorNotice) {
      currentState = state;
      resetEcho();
      showDuration(state);
      if (els.mode) showSettings(state);
      const badge = statusInfo(state, t);
      els.statusBadge.textContent = badge.text;
      els.statusBadge.className = badge.cls;

      const shownGroup = state.activeGroup || state.selectedGroup;
      if (shownGroup) {
        els.endpointValue.textContent =
          shownGroup.host + ":" + shownGroup.port + " (" + shownGroup.scheme.toUpperCase() + ")";
      } else {
        els.endpointValue.textContent = t("endpointNone");
      }
      if (state.mode === "sites") els.endpointValue.textContent = t("endpointSites");

      if (state.mode !== "sites" && state.exitIp && state.exitIp.known && state.exitIp.address) {
        els.exitIpValue.textContent = state.exitIp.address;
        els.exitIpNote.textContent = state.exitIp.measuredAt
          ? t("exitIpNoteMeasuredAt", { time: state.exitIp.measuredAt })
          : t("exitIpNoteConfirmed");
      } else {
        els.exitIpValue.textContent = t("exitIpUnknown");
        els.exitIpNote.textContent = t("exitIpNoteNone");
      }

      const countryItems = [{ value: "ALL", label: t("countryAll") }];
      for (let i = 0; i < state.countries.length; i += 1) {
        const code = state.countries[i];
        countryItems.push({
          value: code,
          label: code === "" ? t("countryNone") : code,
        });
      }
      replaceOptions(els.countrySelect, countryItems, state.selectedCountry);

      const filteredGroups = contract.filterGroupsByCountry(
        state.groups,
        state.selectedCountry
      );
      if (filteredGroups.length === 0) {
        replaceOptions(
          els.groupSelect,
          [{ value: "", label: t("groupsEmpty") }],
          ""
        );
      } else {
        const groupItems = filteredGroups.map(function (g) {
          const tag = g.country ? "[" + g.country + "] " : "";
          return {
            value: g.id,
            label: tag + g.name + " (" + g.port + ")",
          };
        });
        replaceOptions(els.groupSelect, groupItems, state.selectedGroupId || "");
      }

      const blocked =
        state.control !== "controllable" && state.control !== "controlled_by_self";
      const hasGroups = state.groups.length > 0;
      els.countrySelect.disabled = state.enabled || !hasGroups || state.mode === "sites";
      els.groupSelect.disabled = state.enabled || filteredGroups.length === 0 || state.mode === "sites";
      els.lockHint.hidden = !state.enabled;
      els.clearBtn.disabled = !hasGroups;

      els.toggleBtn.textContent = state.enabled ? t("actionDisconnect") : t("actionConnect");
      els.toggleBtn.className = state.enabled ? "primary-btn is-active" : "primary-btn";
      els.toggleBtn.disabled = blocked || (!state.enabled && (!state.selectedGroupId || state.invalidSettings));

      if (blocked && !isErrorNotice) {
        setFeedback(formatErr(state.control), true);
      } else if (notice) {
        setFeedback(notice, Boolean(isErrorNotice));
      } else if (state.lastError) {
        setFeedback(formatErr(state.lastError), true);
      } else {
        setFeedback("", false);
      }
    }

    async function refresh(notice, isErrorNotice) {
      const res = await sendMessage({ type: "get_state" });
      if (res && res.ok && res.state) {
        render(res.state, notice, isErrorNotice);
      } else {
        setFeedback(formatErr(res && res.error), true);
      }
    }

    let plan = null;
    let reviewNumber = 0;
    const modeText = mode => mode === "sites" ? t("modeTextSites") : t("modeTextAll");

    function linesFor(state) {
      const groups = new Map(state.groups.map(g => [g.id, g.port]));
      return state.sites.map(s => s.host + " " + groups.get(s.groupId)).join("\n");
    }

    function discardPlan() {
      reviewNumber++;
      plan = null;
      els.plan.hidden = true;
      els.apply.disabled = true;
      els.diff.textContent = els.conflicts.textContent = "";
      els.accept.checked = els.acceptScope.checked = false;
    }

    function showSettings(state) {
      discardPlan();
      const blocked = state.control !== "controllable" || state.enabled || Boolean(state.session);
      els.mode.value = state.mode;
      els.sites.value = linesFor(state);
      els.scope.textContent = state.invalidSettings ? formatErr("invalid_settings") : modeText(state.mode);
      els.mode.disabled = els.sites.disabled = els.save.disabled = blocked || !state.groups.length;
      els.export.disabled = blocked || !state.groups.length || state.invalidSettings;
      els.open.disabled = blocked;
      els.undo.disabled = blocked || !state.canUndoSettings;
      els.durationSelect.disabled = blocked;
    }

    function needsSave(includeTime) {
      return els.mode && (els.mode.value !== currentState.mode || els.sites.value !== linesFor(currentState) ||
        (includeTime && Number(els.durationSelect.value) !== currentState.durationMinutes));
    }

    function describe(settings) {
      const groups = settings.groups.map(g =>
        g.name + " [" + g.id + "] " + (g.country || t("emptyDash")) + " · " + g.scheme + " · " + g.host + ":" + g.port);
      const duration = settings.durationMinutes
        ? t("durationMinutesShort", { minutes: settings.durationMinutes })
        : t("durationManualLower");
      return [
        modeText(settings.mode),
        t("diffDuration", { duration: duration }),
        t("diffGroups", { count: groups.length }),
        ...groups,
        t("diffAssignments", { count: settings.sites.length }),
        linesFor(settings) || t("emptyDash"),
      ].join("\n");
    }

    function updateConfirmation() {
      els.apply.disabled = !plan || !els.accept.checked || (plan.broader && !els.acceptScope.checked);
    }

    async function review(operation, rawText) {
      discardPlan();
      const requestNumber = reviewNumber;
      if (needsSave(true)) return setFeedback(t("saveFirstAll"), true);
      const res = await sendMessage({type:"preview_settings", operation, rawText});
      if (requestNumber !== reviewNumber) return;
      if (!res.ok || !res.plan) return setFeedback(formatErr(res.error), true);
      plan = {...res.plan, operation, rawText};
      els.heading.textContent = operation === "undo" ? t("planHeadingUndo") : t("planHeadingReplace");
      els.diff.textContent =
        t("diffBefore") + "\n" + describe(plan.before) + "\n\n" +
        t("diffAfter") + "\n" + describe(plan.after);
      els.conflicts.textContent = [
        plan.ports.length ? t("conflictPorts", { ports: plan.ports.join(", ") }) : "",
        plan.reassigned.length ? t("conflictReassigned", { sites: plan.reassigned.join(", ") }) : "",
        plan.broader ? t("conflictBroader") : "",
        t("conflictVerifyLocal"),
      ].filter(Boolean).join(" ");
      els.warning.hidden = !plan.broader;
      els.plan.hidden = false;
      els.heading.focus();
      setFeedback("", false);
    }

    if (els.mode) {
      for (const control of [els.mode, els.sites, els.durationSelect]) {
        control.addEventListener("input", discardPlan);
      }
      els.save.addEventListener("click", async () => {
        if (!currentState) return;
        const byPort = new Map(currentState.groups.map(g => [String(g.port), g.id]));
        const sites = [];
        for (const line of els.sites.value.split(/\r?\n/)) {
          if (!line.trim()) continue;
          const parts = line.trim().split(/\s+/);
          if (parts.length !== 2 || !byPort.has(parts[1])) return setFeedback(formatErr("invalid_sites"), true);
          sites.push({host:parts[0].toLowerCase(), groupId:byPort.get(parts[1])});
        }
        const mode = els.mode.value;
        if (!contract.validSites(currentState.groups, mode, sites)) return setFeedback(formatErr("invalid_sites"), true);
        if (!root.confirm(t("confirmSaveSettings", { modeText: modeText(mode) }))) return;
        const res = await sendMessage({type:"configure", mode, sites,
          durationMinutes:Number(els.durationSelect.value), confirm:true});
        if (res.ok) render(res.state, t("settingsSaved"));
        else setFeedback(formatErr(res.error), true);
      });
      els.export.addEventListener("click", async () => {
        if (needsSave(true)) return setFeedback(t("saveFirstAll"), true);
        const res = await sendMessage({type:"export_settings"});
        if (!res.ok) return setFeedback(formatErr(res.error), true);
        const url = URL.createObjectURL(new Blob([res.text], {type:"application/json"}));
        const link = doc.createElement("a");
        link.download = "workbench-settings.json";
        link.href = url;
        doc.body.appendChild(link);
        link.click();
        link.remove();
        root.setTimeout(() => URL.revokeObjectURL(url), 1000);
      });
      els.open.addEventListener("click", () => { discardPlan(); els.file.click(); });
      els.file.addEventListener("change", async () => {
        const file = els.file.files?.[0];
        els.file.value = "";
        if (!file) return;
        if (file.size > contract.MAX_FILE_BYTES) return setFeedback(formatErr("file_too_large"), true);
        const number = reviewNumber;
        try {
          const text = new TextDecoder("utf-8", {fatal:true}).decode(await file.arrayBuffer());
          if (number === reviewNumber) await review("import", text);
        } catch (_err) {
          setFeedback(formatErr("invalid_settings"), true);
        }
      });
      els.undo.addEventListener("click", () => review("undo"));
      els.cancel.addEventListener("click", discardPlan);
      els.acceptScope.addEventListener("change", updateConfirmation);
      els.accept.addEventListener("change", updateConfirmation);
      els.apply.addEventListener("click", async () => {
        if (!plan || els.apply.disabled) return;
        groupRead += 1;
        const {operation, rawText, digest, issued} = plan;
        const confirmScope = els.acceptScope.checked;
        discardPlan();
        const res = await sendMessage({type:"apply_settings", operation, rawText, digest, issued,
          confirm:true, confirmScope});
        if (res.state) render(res.state, res.ok ? (operation === "undo" ? t("importUndone") :
          t("settingsTransferred")) : formatErr(res.error), !res.ok);
      });
    }

    els.toggleBtn.addEventListener("click", async function () {
      if (!currentState) return;
      if (!currentState.enabled && needsSave(false)) {
        setFeedback(t("saveFirstModeSites"), true);
        return;
      }
      if (!currentState.enabled && currentState.mode === "sites" &&
          !root.confirm(t("confirmConnectSites", { modeText: modeText("sites") }))) return;
      const action = currentState.enabled
        ? { type: "disable" }
        : { type: "enable", groupId: currentState.selectedGroupId };
      if (!currentState.enabled && els.durationSelect) {
        action.durationMinutes = Number(els.durationSelect.value);
      }
      const res = await sendMessage(action);
      if (res && res.state) {
        render(
          res.state,
          res.ok ? "" : formatErr(res.error),
          !res.ok
        );
      }
    });

    els.countrySelect.addEventListener("change", async function () {
      const res = await sendMessage({
        type: "select_country",
        country: els.countrySelect.value,
      });
      if (res && res.state) {
        render(res.state, res.ok ? "" : formatErr(res.error), !res.ok);
      }
    });

    els.groupSelect.addEventListener("change", async function () {
      const res = await sendMessage({
        type: "select_group",
        groupId: els.groupSelect.value,
      });
      if (res && res.state) {
        render(res.state, res.ok ? "" : formatErr(res.error), !res.ok);
      }
    });

    els.clearBtn.addEventListener("click", async function () {
      const read = ++groupRead;
      const res = await sendMessage({ type: "clear_groups" });
      if (read === groupRead && res && res.state) {
        render(res.state, res.ok ? t("groupsCleared") : formatErr(res.error), !res.ok);
      }
    });

    async function handleImportText(rawText, read = ++groupRead) {
      if (read !== groupRead) return;
      const res = await sendMessage({ type: "import_groups", rawText: rawText });
      if (read === groupRead && res && res.state) {
        render(
          res.state,
          res.ok
            ? t("groupsImported", { count: res.state.groups.length })
            : formatErr(res.error),
          !res.ok
        );
      }
    }

    els.importInput.addEventListener("change", async function () {
      const file = els.importInput.files && els.importInput.files[0];
      els.importInput.value = "";
      if (!file) {
        return;
      }
      const read = ++groupRead;
      if (typeof file.size === "number" && file.size > contract.MAX_FILE_BYTES) {
        setFeedback(formatErr("file_too_large"), true);
        return;
      }
      let rawText;
      try {
        rawText = new TextDecoder("utf-8", {fatal:true}).decode(await file.arrayBuffer());
      } catch (_err) {
        if (read === groupRead) setFeedback(t("groupFileReadError"), true);
        return;
      }
      await handleImportText(rawText, read);
    });

    return {
      refresh: refresh,
      render: render,
      handleImportText: handleImportText,
      getLanguage: function () {
        return lang;
      },
      getState: function () {
        return currentState;
      },
    };
  }

  if (typeof document !== "undefined" && typeof globalThis !== "undefined") {
    const runtimeApi =
      (typeof browser !== "undefined" && browser.runtime && browser.runtime.sendMessage && browser.runtime) ||
      (typeof chrome !== "undefined" && chrome.runtime && chrome.runtime.sendMessage && chrome.runtime) ||
      null;
    if (runtimeApi && root && root.PWBContract) {
      document.addEventListener("DOMContentLoaded", function () {
        const messenger = root.browser && runtimeApi === root.browser.runtime
          ? function (payload) { return runtimeApi.sendMessage(payload); }
          : createRuntimeMessenger(runtimeApi);
        const ui = mountPopup(document, messenger, root.PWBContract);
        ui.refresh().catch(function () {
          return undefined;
        });
      });
    }
  }

  return Object.freeze({
    MESSAGES: MESSAGES,
    ERROR_MESSAGES: ERROR_MESSAGES,
    detectLanguage: detectLanguage,
    formatMessage: formatMessage,
    formatError: formatError,
    createRuntimeMessenger: createRuntimeMessenger,
    mountPopup: mountPopup,
  });
});
