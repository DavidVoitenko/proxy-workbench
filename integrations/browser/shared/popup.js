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

  const ERROR_MESSAGES = {
    empty_file: "Выбран пустой файл.",
    file_too_large: "Файл слишком большой (максимум 256 КБ).",
    invalid_json: "Файл не является корректным JSON.",
    invalid_local_csv: "Нужен CSV из Workbench с заголовком, адресом 127.0.0.1 и портами HTTP.",
    disconnect_for_csv: "Сначала отключите текущий порт, затем выберите CSV ещё раз.",
    invalid_schema: "Неподдерживаемая схема импорта групп.",
    unknown_field: "В файле импорта есть неизвестные поля.",
    forbidden_secret: "Импорт отклонён: запрещённые поля секретов или учётных данных.",
    no_groups: "В файле нет ни одной группы.",
    too_many_groups: "Слишком много групп в одном файле (максимум 200).",
    invalid_group: "Некорректное описание группы в файле.",
    duplicate_id: "В файле повторяется идентификатор группы.",
    duplicate_port: "В файле повторяется номер локального порта.",
    non_loopback_host: "Разрешён только локальный адрес 127.0.0.1.",
    invalid_port: "Некорректный номер порта (1..65535).",
    invalid_scheme: "Неподдерживаемый протокол группы (только http или socks5).",
    invalid_duration: "Выберите срок подключения из списка.",
    invalid_settings: "Нужен файл настроек Proxy Workbench без активных подключений и лишних полей.",
    invalid_sites: "Проверьте точные доменные имена и номера портов. Повторы, адреса с путём и маски недопустимы.",
    assigned_group_changed: "Новый список заменит порт назначенного сайта. Сначала измените назначения в настройках.",
    undo_unavailable: "Нет сохранённого состояния для отмены.",
    same_settings: "В файле уже сохранены текущие настройки.",
    stale_settings: "Настройки изменились или прошло пять минут. Откройте сравнение заново.",
    confirmation_required: "Подтвердите изменения после сравнения.",
    alarm_unavailable: "Не удалось установить таймер. Подключение не включено.",
    session_expired: "Срок подключения истёк.",
    invalid_country: "Некорректный код страны (ISO-3166-1 alpha-2).",
    invalid_exit_ip: "Некорректная запись локального IP выхода.",
    policy_blocked: "Управление прокси заблокировано политикой браузера.",
    controlled_by_other: "Прокси управляется другим расширением.",
    disconnect_first: "Сначала отключите текущее подключение.",
    no_group_selected: "Сначала импортируйте и выберите группу.",
    proxy_connection_failed: "Локальный порт Workbench не отвечает.",
    proxy_error: "Ошибка соединения через локальный порт.",
    proxy_apply_failed: "Не удалось применить настройки прокси.",
    proxy_control_lost: "Контроль прокси передан внешним настройкам.",
    private_access_required: "В Firefox откройте «Дополнения и темы» → Proxy Workbench → «Работа в приватных окнах» → «Разрешить», затем заново откройте панель. Настройка действует и в приватных окнах.",
    proxy_clear_failed: "Не удалось отключить прокси. Повторите выключение или отключите расширение в браузере.",
    proxy_state_mismatch: "Настройки прокси изменились. Расширение оставило их без изменений. Проверьте настройки браузера.",
    internal_error: "Не удалось прочитать состояние расширения. Откройте панель заново.",
    storage_error: "Не удалось сохранить состояние расширения.",
  };

  function statusInfo(state) {
    if (state.status === "private_access_required") {
      return { text: "Нужно разрешение", cls: "badge badge-warn" };
    }
    if (state.status === "policy_blocked") {
      return { text: "Политика браузера", cls: "badge badge-warn" };
    }
    if (state.status === "controlled_by_other") {
      return { text: "Другое расширение", cls: "badge badge-warn" };
    }
    if (state.status === "error") {
      return { text: "Ошибка порта", cls: "badge badge-err" };
    }
    if (state.status === "connected") {
      return { text: "Подключено", cls: "badge badge-on" };
    }
    return { text: "Отключено", cls: "badge badge-off" };
  }

  function formatError(code) {
    if (!code) {
      return "";
    }
    return ERROR_MESSAGES[code] || "Операция не выполнена (" + code + ").";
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
        ? "Нужно подтверждённое подключение всего профиля с запасом более 6 секунд."
        : "IP не проверен";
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
      doc.getElementById("echo-notice").textContent =
        "По нажатию ваш сервер увидит адрес запроса. Проверьте адрес сервера — " + echoUrl;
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
        result.textContent = "Проверяем IP…";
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
          result.textContent = "IP в " + new Date().toLocaleTimeString() + " — " + address;
        } catch (_err) {
          if (pending === controller) result.textContent = "IP не подтверждён. Проверьте подключение и свой сервер.";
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
          els.remaining.textContent = "Срок истёк";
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
        setFeedback(formatError(response?.error || "internal_error"), true);
      } catch (_err) {
        setFeedback(formatError("internal_error"), true);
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
      const badge = statusInfo(state);
      els.statusBadge.textContent = badge.text;
      els.statusBadge.className = badge.cls;

      const shownGroup = state.activeGroup || state.selectedGroup;
      if (shownGroup) {
        els.endpointValue.textContent =
          shownGroup.host + ":" + shownGroup.port + " (" + shownGroup.scheme.toUpperCase() + ")";
      } else {
        els.endpointValue.textContent = "Не выбран";
      }
      if (state.mode === "sites") els.endpointValue.textContent = "По назначениям сайтов";

      if (state.mode !== "sites" && state.exitIp && state.exitIp.known && state.exitIp.address) {
        els.exitIpValue.textContent = state.exitIp.address;
        els.exitIpNote.textContent = state.exitIp.measuredAt
          ? "Локальное измерение: " + state.exitIp.measuredAt
          : "Локальное подтверждённое измерение";
      } else {
        els.exitIpValue.textContent = "Неизвестно";
        els.exitIpNote.textContent = "Нет локального подтверждённого измерения";
      }

      const countryItems = [{ value: "ALL", label: "Все страны" }];
      for (let i = 0; i < state.countries.length; i += 1) {
        const code = state.countries[i];
        countryItems.push({
          value: code,
          label: code === "" ? "Без страны" : code,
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
          [{ value: "", label: "Нет импортированных групп" }],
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

      els.toggleBtn.textContent = state.enabled ? "Выключить" : "Включить";
      els.toggleBtn.className = state.enabled ? "primary-btn is-active" : "primary-btn";
      els.toggleBtn.disabled = blocked || (!state.enabled && (!state.selectedGroupId || state.invalidSettings));

      if (blocked && !isErrorNotice) {
        setFeedback(formatError(state.control), true);
      } else if (notice) {
        setFeedback(notice, Boolean(isErrorNotice));
      } else if (state.lastError) {
        setFeedback(formatError(state.lastError), true);
      } else {
        setFeedback("", false);
      }
    }

    async function refresh(notice, isErrorNotice) {
      const res = await sendMessage({ type: "get_state" });
      if (res && res.ok && res.state) {
        render(res.state, notice, isErrorNotice);
      } else {
        setFeedback(formatError(res && res.error), true);
      }
    }

    let plan = null;
    let reviewNumber = 0;
    const modeText = mode => mode === "sites"
      ? "Через шлюз идут только назначенные сайты. Остальные адреса — напрямую."
      : "Весь профиль через выбранную группу, кроме локальных адресов.";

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
      els.scope.textContent = state.invalidSettings ? formatError("invalid_settings") : modeText(state.mode);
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
        g.name + " [" + g.id + "] " + (g.country || "—") + " · " + g.scheme + " · " + g.host + ":" + g.port);
      const duration = settings.durationMinutes ? settings.durationMinutes + " мин" : "до ручного отключения";
      return [modeText(settings.mode), "Срок — " + duration, "Группы (" + groups.length + ")",
        ...groups, "Назначения (" + settings.sites.length + ")", linesFor(settings) || "—"].join("\n");
    }

    function updateConfirmation() {
      els.apply.disabled = !plan || !els.accept.checked || (plan.broader && !els.acceptScope.checked);
    }

    async function review(operation, rawText) {
      discardPlan();
      const requestNumber = reviewNumber;
      if (needsSave(true)) return setFeedback("Сначала сохраните изменения режима, сайтов и срока.", true);
      const res = await sendMessage({type:"preview_settings", operation, rawText});
      if (requestNumber !== reviewNumber) return;
      if (!res.ok || !res.plan) return setFeedback(formatError(res.error), true);
      plan = {...res.plan, operation, rawText};
      els.heading.textContent = operation === "undo" ? "Отмена импорта" : "Замена настроек";
      els.diff.textContent = "Сейчас\n" + describe(plan.before) + "\n\nПосле замены\n" + describe(plan.after);
      els.conflicts.textContent = [
        plan.ports.length ? "Изменённые или занятые порты — " + plan.ports.join(", ") + "." : "",
        plan.reassigned.length ? "Новая группа для сайтов — " + plan.reassigned.join(", ") + "." : "",
        plan.broader ? "Обратите внимание на охват и длительность следующего подключения." : "",
        "Проверьте, что эти порты работают на этом устройстве.",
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
          if (parts.length !== 2 || !byPort.has(parts[1])) return setFeedback(formatError("invalid_sites"), true);
          sites.push({host:parts[0].toLowerCase(), groupId:byPort.get(parts[1])});
        }
        const mode = els.mode.value;
        if (!contract.validSites(currentState.groups, mode, sites)) return setFeedback(formatError("invalid_sites"), true);
        if (!root.confirm(modeText(mode) + "\nПодтверждаю свои сайты и порты. Сохранить настройки?")) return;
        const res = await sendMessage({type:"configure", mode, sites,
          durationMinutes:Number(els.durationSelect.value), confirm:true});
        if (res.ok) render(res.state, "Настройки сохранены. Подключение выключено.");
        else setFeedback(formatError(res.error), true);
      });
      els.export.addEventListener("click", async () => {
        if (needsSave(true)) return setFeedback("Сначала сохраните изменения режима, сайтов и срока.", true);
        const res = await sendMessage({type:"export_settings"});
        if (!res.ok) return setFeedback(formatError(res.error), true);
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
        if (file.size > contract.MAX_FILE_BYTES) return setFeedback(formatError("file_too_large"), true);
        const number = reviewNumber;
        try {
          const text = new TextDecoder("utf-8", {fatal:true}).decode(await file.arrayBuffer());
          if (number === reviewNumber) await review("import", text);
        } catch (_err) {
          setFeedback(formatError("invalid_settings"), true);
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
        if (res.state) render(res.state, res.ok ? (operation === "undo" ? "Импорт отменён." :
          "Настройки перенесены. Подключение выключено.") : formatError(res.error), !res.ok);
      });
    }

    els.toggleBtn.addEventListener("click", async function () {
      if (!currentState) return;
      if (!currentState.enabled && needsSave(false)) {
        setFeedback("Сначала сохраните изменения режима и сайтов.", true);
        return;
      }
      if (!currentState.enabled && currentState.mode === "sites" &&
          !root.confirm(modeText("sites") + "\nПодключить мои сайты через указанные локальные порты?")) return;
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
          res.ok ? "" : formatError(res.error),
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
        render(res.state, res.ok ? "" : formatError(res.error), !res.ok);
      }
    });

    els.groupSelect.addEventListener("change", async function () {
      const res = await sendMessage({
        type: "select_group",
        groupId: els.groupSelect.value,
      });
      if (res && res.state) {
        render(res.state, res.ok ? "" : formatError(res.error), !res.ok);
      }
    });

    els.clearBtn.addEventListener("click", async function () {
      const read = ++groupRead;
      const res = await sendMessage({ type: "clear_groups" });
      if (read === groupRead && res && res.state) {
        render(res.state, res.ok ? "Список групп очищен." : formatError(res.error), !res.ok);
      }
    });

    async function handleImportText(rawText, read = ++groupRead) {
      if (read !== groupRead) return;
      const res = await sendMessage({ type: "import_groups", rawText: rawText });
      if (read === groupRead && res && res.state) {
        render(
          res.state,
          res.ok
            ? "Импортировано групп: " + res.state.groups.length + "."
            : formatError(res.error),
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
        setFeedback(formatError("file_too_large"), true);
        return;
      }
      let rawText;
      try {
        rawText = new TextDecoder("utf-8", {fatal:true}).decode(await file.arrayBuffer());
      } catch (_err) {
        if (read === groupRead) setFeedback("Не удалось прочитать файл групп. Выберите JSON или CSV в кодировке UTF-8.", true);
        return;
      }
      await handleImportText(rawText, read);
    });

    return {
      refresh: refresh,
      render: render,
      handleImportText: handleImportText,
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
    ERROR_MESSAGES: ERROR_MESSAGES,
    formatError: formatError,
    createRuntimeMessenger: createRuntimeMessenger,
    mountPopup: mountPopup,
  });
});
