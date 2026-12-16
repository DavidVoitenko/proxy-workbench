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
      sessionRow: doc.getElementById("session-row"),
      remaining: doc.getElementById("session-remaining"),
      toggleBtn: doc.getElementById("toggle-btn"),
      lockHint: doc.getElementById("lock-hint"),
      importInput: doc.getElementById("import-input"),
      clearBtn: doc.getElementById("clear-btn"),
      feedback: doc.getElementById("feedback"),
    };

    let currentState = null;
    let countdown = null;
    let expiredAt = null;

    function showDuration(state) {
      if (!els.durationSelect || !els.sessionRow || !els.remaining) return;
      if (countdown !== null) root.clearInterval(countdown);
      countdown = null;
      els.durationSelect.disabled = state.enabled || Boolean(state.session);
      els.sessionRow.hidden = !state.session;
      if (!state.session) {
        expiredAt = null;
        if (state.enabled) els.durationSelect.value = "0";
        return;
      }
      const { startedAt, expiresAt } = state.session;
      els.durationSelect.value = String((expiresAt - startedAt) / 60000);
      function tick() {
        const now = Date.now();
        const seconds = Math.ceil((expiresAt - now) / 1000);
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
      showDuration(state);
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

      if (state.exitIp && state.exitIp.known && state.exitIp.address) {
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
      els.countrySelect.disabled = state.enabled || !hasGroups;
      els.groupSelect.disabled = state.enabled || filteredGroups.length === 0;
      els.lockHint.hidden = !state.enabled;
      els.clearBtn.disabled = !hasGroups;

      els.toggleBtn.textContent = state.enabled ? "Выключить" : "Включить";
      els.toggleBtn.className = state.enabled ? "primary-btn is-active" : "primary-btn";
      els.toggleBtn.disabled = blocked || (!state.enabled && !state.selectedGroupId);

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

    els.toggleBtn.addEventListener("click", async function () {
      if (!currentState) return;
      const action = currentState.enabled
        ? { type: "disable" }
        : { type: "enable", groupId: currentState.selectedGroupId };
      if (!currentState.enabled && els.durationSelect && els.durationSelect.value !== "0") {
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
      const res = await sendMessage({ type: "clear_groups" });
      if (res && res.state) {
        render(res.state, res.ok ? "Список групп очищен." : formatError(res.error), !res.ok);
      }
    });

    async function handleImportText(rawText) {
      const res = await sendMessage({ type: "import_groups", rawText: rawText });
      if (res && res.state) {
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
      if (typeof file.size === "number" && file.size > contract.MAX_FILE_BYTES) {
        setFeedback(formatError("file_too_large"), true);
        return;
      }
      const rawText = await file.text();
      await handleImportText(rawText);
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
