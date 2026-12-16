/* global browser, PWBContract, PWBController, PWBFirefoxAdapter */
"use strict";

const adapter = PWBFirefoxAdapter.createFirefoxAdapter(browser);
const controller = PWBController.createController(adapter, PWBContract);

function dispatchMessage(message) {
  if (!message || typeof message !== "object") {
    return Promise.resolve({ ok: false, error: "invalid_message" });
  }
  switch (message.type) {
    case "get_state":
      return controller.getState().then(function (state) {
        return { ok: true, state: state };
      });
    case "toggle":
      return controller.toggle(message.durationMinutes);
    case "enable":
      return controller.enable(message.groupId, message.durationMinutes);
    case "disable":
      return controller.disable();
    case "select_country":
      return controller.selectCountry(message.country);
    case "select_group":
      return controller.selectGroup(message.groupId);
    case "import_groups":
      return controller.importGroups(message.rawText);
    case "clear_groups":
      return controller.clearGroups();
    case "configure":
      return controller.configure(message);
    case "export_settings":
      return controller.exportSettings();
    case "preview_settings":
      return controller.previewSettings(message);
    case "apply_settings":
      return controller.applySettings(message);
    default:
      return Promise.resolve({ ok: false, error: "unknown_action" });
  }
}

if (browser.alarms?.onAlarm) {
  browser.alarms.onAlarm.addListener(function (alarm) {
    if (alarm.name === PWBController.SESSION_ALARM) {
      controller.alarm().catch(() => undefined);
    }
  });
}

browser.runtime.onMessage.addListener(function (message, sender) {
  if (!sender || sender.id !== browser.runtime.id) {
    return Promise.resolve({ ok: false, error: "unauthorized_sender" });
  }
  return dispatchMessage(message).catch(function () {
    return { ok: false, error: "internal_error" };
  });
});

if (browser.proxy && browser.proxy.settings && browser.proxy.settings.onChange) {
  browser.proxy.settings.onChange.addListener(function () {
    controller.getState().catch(function () {
      return undefined;
    });
  });
}

if (browser.proxy && browser.proxy.onError) {
  browser.proxy.onError.addListener(function (details) {
    controller.handleProxyError(details).catch(function () {
      return undefined;
    });
  });
}

if (browser.runtime.onInstalled) {
  browser.runtime.onInstalled.addListener(function () {
    controller.init().catch(function () {
      return undefined;
    });
  });
}

if (browser.runtime.onStartup) {
  browser.runtime.onStartup.addListener(function () {
    controller.init().catch(function () {
      return undefined;
    });
  });
}

controller.init().catch(function () {
  return undefined;
});
