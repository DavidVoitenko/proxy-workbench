/* global importScripts, chrome, PWBContract, PWBController, PWBChromeAdapter */
"use strict";

importScripts("contract.js", "controller.js", "adapter.js");

const adapter = PWBChromeAdapter.createChromeAdapter(chrome);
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

if (chrome.alarms?.onAlarm) {
  chrome.alarms.onAlarm.addListener(function (alarm) {
    if (alarm.name === PWBController.SESSION_ALARM) {
      controller.alarm().catch(() => undefined);
    }
  });
}

chrome.runtime.onMessage.addListener(function (message, sender, sendResponse) {
  if (!sender || sender.id !== chrome.runtime.id) {
    sendResponse({ ok: false, error: "unauthorized_sender" });
    return false;
  }
  dispatchMessage(message).then(
    function (result) {
      sendResponse(result);
    },
    function () {
      sendResponse({ ok: false, error: "internal_error" });
    }
  );
  return true;
});

if (chrome.proxy && chrome.proxy.settings && chrome.proxy.settings.onChange) {
  chrome.proxy.settings.onChange.addListener(function () {
    controller.getState().catch(function () {
      return undefined;
    });
  });
}

if (chrome.proxy && chrome.proxy.onProxyError) {
  chrome.proxy.onProxyError.addListener(function (details) {
    controller.handleProxyError(details).catch(function () {
      return undefined;
    });
  });
}

if (chrome.runtime.onInstalled) {
  chrome.runtime.onInstalled.addListener(function () {
    controller.init().catch(function () {
      return undefined;
    });
  });
}

if (chrome.runtime.onStartup) {
  chrome.runtime.onStartup.addListener(function () {
    controller.init().catch(function () {
      return undefined;
    });
  });
}

controller.init().catch(function () {
  return undefined;
});
