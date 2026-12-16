"""Offline tests for the Chrome MV3 and Firefox WebExtension local-port extensions."""
from __future__ import annotations

import io
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
import zipfile

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(ROOT / 'packaging') not in sys.path:
    sys.path.insert(0, str(ROOT / 'packaging'))

import build_browser_extension as builder
from proxy_workbench import branding


NODE_SUITE = r"""
"use strict";
const assert = require("assert");
const fs = require("fs");
const path = require("path");
const vm = require("vm");

// Guard against any accidental network API usage inside extension code.
globalThis.fetch = function () {
  throw new Error("Network fetch is forbidden in extension tests");
};
globalThis.XMLHttpRequest = function () {
  throw new Error("XMLHttpRequest is forbidden in extension tests");
};
globalThis.WebSocket = function () {
  throw new Error("WebSocket is forbidden in extension tests");
};

const root = process.env.PWB_EXT_ROOT;
const contract = require(path.join(root, "shared", "contract.js"));
const controllerMod = require(path.join(root, "shared", "controller.js"));
const chromeAdapterMod = require(path.join(root, "chrome", "adapter.js"));
const firefoxAdapterMod = require(path.join(root, "firefox", "adapter.js"));
const popupMod = require(path.join(root, "shared", "popup.js"));

function makeEvent() {
  const listeners = [];
  return {
    addListener(fn) {
      listeners.push(fn);
    },
    removeListener(fn) {
      const idx = listeners.indexOf(fn);
      if (idx >= 0) listeners.splice(idx, 1);
    },
    hasListener(fn) {
      return listeners.includes(fn);
    },
    emit(...args) {
      return listeners.slice().map((fn) => fn(...args));
    },
    count() {
      return listeners.length;
    },
  };
}

function createChromeMock(opts = {}) {
  let levelOfControl = opts.initialControl || "controllable_by_this_extension";
  let proxyValue = opts.initialValue || { mode: "system" };
  let storageData = opts.initialStorage ? { ...opts.initialStorage } : {};
  let failStorageSet = Boolean(opts.failStorageSet);
  let failProxySet = Boolean(opts.failProxySet);
  let slowSetHook = opts.slowSetHook || null;
  let badgeText = "";
  let badgeColor = "";
  const setCalls = [];
  const clearCalls = [];
  const onChange = makeEvent();
  const onProxyError = makeEvent();
  const onMessage = makeEvent();
  const onInstalled = makeEvent();
  const onStartup = makeEvent();

  const chrome = {
    runtime: {
      id: "test-chrome-ext-id",
      lastError: null,
      onMessage,
      onInstalled,
      onStartup,
    },
    storage: {
      local: {
        get(key, cb) {
          const out = {};
          if (typeof key === "string" && Object.prototype.hasOwnProperty.call(storageData, key)) {
            out[key] = JSON.parse(JSON.stringify(storageData[key]));
          }
          if (cb) cb(out);
          return Promise.resolve(out);
        },
        set(payload, cb) {
          if (failStorageSet) {
            const err = new Error("disk_full");
            if (cb) {
              chrome.runtime.lastError = { message: "disk_full" };
              cb();
              chrome.runtime.lastError = null;
              return undefined;
            }
            return Promise.reject(err);
          }
          for (const [k, v] of Object.entries(payload)) {
            storageData[k] = JSON.parse(JSON.stringify(v));
          }
          if (cb) cb();
          return Promise.resolve();
        },
      },
    },
    proxy: {
      settings: {
        get(details, cb) {
          const res = {
            value: JSON.parse(JSON.stringify(proxyValue)),
            levelOfControl,
          };
          if (cb) cb(res);
          return Promise.resolve(res);
        },
        async set(details, cb) {
          setCalls.push(JSON.parse(JSON.stringify(details)));
          if (slowSetHook) {
            await slowSetHook();
          }
          if (failProxySet) {
            if (cb) {
              chrome.runtime.lastError = { message: "proxy_set_denied" };
              cb();
              chrome.runtime.lastError = null;
              return undefined;
            }
            throw new Error("proxy_set_denied");
          }
          if (levelOfControl !== "not_controllable" && levelOfControl !== "controlled_by_other_extensions") {
            proxyValue = JSON.parse(JSON.stringify(details.value));
            levelOfControl = "controlled_by_this_extension";
          }
          if (cb) cb();
          return undefined;
        },
        clear(details, cb) {
          clearCalls.push(JSON.parse(JSON.stringify(details)));
          if (levelOfControl === "controlled_by_this_extension") {
            proxyValue = { mode: "system" };
            levelOfControl = "controllable_by_this_extension";
          }
          if (cb) cb();
          return Promise.resolve();
        },
        onChange,
      },
      onProxyError,
    },
    action: {
      setBadgeText(details, cb) {
        badgeText = details.text;
        if (cb) cb();
        return Promise.resolve();
      },
      setBadgeBackgroundColor(details, cb) {
        badgeColor = details.color;
        if (cb) cb();
        return Promise.resolve();
      },
    },
  };

  return {
    chrome,
    setControl(nextLevel, nextVal) {
      levelOfControl = nextLevel;
      if (nextVal !== undefined) proxyValue = nextVal;
    },
    setFailStorage(v) {
      failStorageSet = v;
    },
    setFailProxy(v) {
      failProxySet = v;
    },
    setSlowHook(fn) {
      slowSetHook = fn;
    },
    getControl: () => levelOfControl,
    getProxyValue: () => proxyValue,
    getStorage: () => storageData,
    getBadge: () => ({ text: badgeText, color: badgeColor }),
    getSetCalls: () => setCalls,
    getClearCalls: () => clearCalls,
    emitChange(level) {
      levelOfControl = level;
      return onChange.emit({ levelOfControl: level, value: proxyValue });
    },
    emitProxyError(errObj) {
      return onProxyError.emit(errObj);
    },
  };
}

function createFirefoxMock(opts = {}) {
  let levelOfControl = opts.initialControl || "controllable_by_this_extension";
  let storageData = opts.initialStorage ? { ...opts.initialStorage } : {};
  let failStorageSet = Boolean(opts.failStorageSet);
  let badgeText = "";
  let badgeColor = "";
  let value = { proxyType: "system" };
  let granted = true;
  let settingsWriteCount = 0;
  const onChange = makeEvent();
  const onError = makeEvent();
  const onMessage = makeEvent();
  const onInstalled = makeEvent();
  const onStartup = makeEvent();

  const browser = {
    extension: { async isAllowedIncognitoAccess() { return granted; } },
    runtime: {
      id: "local-port@proxy-workbench.local",
      onMessage,
      onInstalled,
      onStartup,
    },
    storage: {
      local: {
        async get(key) {
          const out = {};
          if (typeof key === "string" && Object.prototype.hasOwnProperty.call(storageData, key)) {
            out[key] = JSON.parse(JSON.stringify(storageData[key]));
          }
          return out;
        },
        async set(payload) {
          if (failStorageSet) {
            throw new Error("storage_quota");
          }
          for (const [k, v] of Object.entries(payload)) {
            storageData[k] = JSON.parse(JSON.stringify(v));
          }
        },
      },
    },
    proxy: {
      settings: {
        async get() {
          return { levelOfControl, value };
        },
        async set(details) {
          settingsWriteCount += 1;
          assert.strictEqual(levelOfControl, "controllable_by_this_extension");
          value = details.value;
          levelOfControl = "controlled_by_this_extension";
          return true;
        },
        async clear() {
          settingsWriteCount += 1;
          assert.strictEqual(levelOfControl, "controlled_by_this_extension");
          value = { proxyType: "system" };
          levelOfControl = "controllable_by_this_extension";
          return true;
        },
        onChange,
      },
      onError,
    },
    browserAction: {
      async setBadgeText(details) {
        badgeText = details.text;
      },
      async setBadgeBackgroundColor(details) {
        badgeColor = details.color;
      },
    },
  };

  return {
    browser,
    setControl(next) {
      levelOfControl = next;
    },
    setFailStorage(v) {
      failStorageSet = v;
    },
    getProxyValue: () => value,
    grantAccess: (allowed) => { granted = allowed; },
    getSettingsWriteCount: () => settingsWriteCount,
    getStorage: () => storageData,
    getBadge: () => ({ text: badgeText, color: badgeColor }),
    emitChange(level) {
      levelOfControl = level;
      return onChange.emit({ levelOfControl: level });
    },
    emitProxyError(errObj) {
      return onError.emit(errObj);
    },
  };
}

function sampleImport(overrides = {}) {
  return JSON.stringify({
    schema: "proxy-workbench-browser-groups/1",
    exported_at: "2026-12-16T04:00:00Z",
    groups: [
      {
        id: "0a1b2c3d4e5f6789",
        name: "Berlin Port",
        country: "DE",
        host: "127.0.0.1",
        port: 8901,
        scheme: "http",
        exit_ip: {
          address: "198.51.100.42",
          confirmed: true,
          source: "local_measurement",
          measured_at: "2026-12-16T03:59:10Z",
        },
      },
      {
        id: "1122334455667788",
        name: "New York SOCKS",
        country: "US",
        host: "127.0.0.1",
        port: 8902,
        scheme: "socks5",
        exit_ip: null,
      },
    ],
    ...overrides,
  });
}

function makeFakeDocument() {
  const byId = new Map();
  function makeElement(tag, id) {
    const el = {
      tagName: tag.toUpperCase(),
      id: id || "",
      textContent: "",
      className: "",
      hidden: false,
      disabled: false,
      value: "",
      selected: false,
      files: [],
      children: [],
      listeners: {},
      get firstChild() {
        return this.children[0] || null;
      },
      appendChild(child) {
        this.children.push(child);
        if (this.tagName === "SELECT" && (child.selected || this.children.length === 1)) {
          this.value = child.value;
        }
        return child;
      },
      removeChild(child) {
        const idx = this.children.indexOf(child);
        if (idx >= 0) this.children.splice(idx, 1);
        return child;
      },
      addEventListener(evt, fn) {
        if (!this.listeners[evt]) this.listeners[evt] = [];
        this.listeners[evt].push(fn);
      },
      async trigger(evt) {
        const fns = this.listeners[evt] || [];
        for (const fn of fns) {
          await fn({ target: this });
        }
      },
    };
    if (id) byId.set(id, el);
    return el;
  }

  for (const [id, tag] of [
    ["status-badge", "span"],
    ["endpoint-value", "strong"],
    ["exit-ip-value", "strong"],
    ["exit-ip-note", "p"],
    ["country-select", "select"],
    ["group-select", "select"],
    ["toggle-btn", "button"],
    ["lock-hint", "p"],
    ["import-input", "input"],
    ["clear-btn", "button"],
    ["feedback", "p"],
  ]) {
    makeElement(tag, id);
  }

  return {
    getElementById(id) {
      return byId.get(id) || null;
    },
    createElement(tag) {
      return makeElement(tag, "");
    },
  };
}

async function runTests() {
  // 1. Contract validation tests
  assert.strictEqual(contract.isValidIpv4("198.51.100.42"), true);
  assert.strictEqual(contract.isValidIpv4("01.2.3.4"), false);
  assert.strictEqual(contract.isValidIpv6("2001:db8::1"), true);
  assert.strictEqual(contract.isValidIpv6("2001:db8:::1"), false);

  const validParsed = contract.parseGroupsImport(sampleImport());
  assert.strictEqual(validParsed.ok, true);
  assert.strictEqual(validParsed.groups.length, 2);
  assert.deepStrictEqual(contract.formatExitIp(validParsed.groups[0]), {
    known: true,
    address: "198.51.100.42",
    measuredAt: "2026-12-16T03:59:10Z",
  });
  assert.deepStrictEqual(contract.formatExitIp(validParsed.groups[1]), {
    known: false,
    address: null,
    measuredAt: null,
  });

  // Unconfirmed exit IP must still show known: false
  assert.strictEqual(
    contract.formatExitIp({
      exit_ip: {
        address: "198.51.100.99",
        confirmed: false,
        source: "local_measurement",
        measured_at: null,
      },
    }).known,
    false
  );

  // Reject invalid / unsafe import payloads
  for (const [badPayload, expectedErr] of [
    ["", "empty_file"],
    ["{bad", "invalid_json"],
    [JSON.stringify({ schema: "wrong/1", groups: [] }), "invalid_schema"],
    [JSON.stringify({ schema: "proxy-workbench-browser-groups/1", groups: [], extra: 1 }), "unknown_field"],
    [JSON.stringify({ schema: "proxy-workbench-browser-groups/1", groups: [] }), "no_groups"],
    [sampleImport({ exported_at: "2026-02-31T12:00:00Z" }), "invalid_schema"],
    [sampleImport().replace("Berlin Port", "user:pass"), "invalid_group"],
    [sampleImport().replace("2026-12-16T03:59:10Z", "invalid"), "invalid_exit_ip"],
    [sampleImport({ token: "secret" }), "forbidden_secret"],
    [
      sampleImport({
        groups: [{ id: "g1", name: "Bad", country: "DE", host: "localhost", port: 8901 }],
      }),
      "non_loopback_host",
    ],
    [
      sampleImport({
        groups: [{ id: "g1", name: "Bad", country: "DE", host: "192.0.2.10", port: 8901 }],
      }),
      "non_loopback_host",
    ],
    [
      sampleImport({
        groups: [{ id: "g1", name: "Bad", country: "DE", host: "127.0.0.1", port: 70000 }],
      }),
      "invalid_port",
    ],
    [
      sampleImport({
        groups: [{ id: "g1", name: "Bad", country: "DE", host: "127.0.0.1", port: 8901, scheme: "socks4" }],
      }),
      "invalid_scheme",
    ],
    [
      sampleImport({
        groups: [{ id: "g1", name: "Bad", country: "de", host: "127.0.0.1", port: 8901 }],
      }),
      "invalid_country",
    ],
    [
      sampleImport({
        groups: [{ id: "g1", name: "user@host", country: "DE", host: "127.0.0.1", port: 8901 }],
      }),
      "invalid_group",
    ],
    [
      sampleImport({
        groups: [
          { id: "g1", name: "A", country: "DE", host: "127.0.0.1", port: 8901 },
          { id: "g1", name: "B", country: "US", host: "127.0.0.1", port: 8902 },
        ],
      }),
      "duplicate_id",
    ],
    [
      sampleImport({
        groups: [
          { id: "g1", name: "A", country: "DE", host: "127.0.0.1", port: 8901 },
          { id: "g2", name: "B", country: "US", host: "127.0.0.1", port: 8901 },
        ],
      }),
      "duplicate_port",
    ],
  ]) {
    const res = contract.parseGroupsImport(badPayload);
    assert.strictEqual(res.ok, false, `Expected failure for ${expectedErr}`);
    assert.strictEqual(res.error, expectedErr);
  }

  // 2. Chrome MV3 lifecycle, policy isolation, races, rollback
  {
    const mock = createChromeMock();
    const adapter = chromeAdapterMod.createChromeAdapter(mock.chrome);
    const ctrl = controllerMod.createController(adapter, contract);

    let res = await ctrl.importGroups(sampleImport());
    assert.strictEqual(res.ok, true);
    assert.deepStrictEqual(res.state.countries, ["DE", "US"]);

    res = await ctrl.selectCountry("US");
    assert.strictEqual(res.ok, true);
    assert.strictEqual(res.state.selectedGroupId, "1122334455667788");
    assert.strictEqual(res.state.exitIp.known, false);

    res = await ctrl.toggle();
    assert.strictEqual(res.ok, true);
    assert.strictEqual(res.state.enabled, true);
    assert.strictEqual(res.state.status, "connected");
    assert.deepStrictEqual(mock.getProxyValue(), {
      mode: "fixed_servers",
      rules: {
        singleProxy: { scheme: "socks5", host: "127.0.0.1", port: 8902 },
        bypassList: ["127.0.0.1", "localhost", "::1", "<local>"],
      },
    });
    assert.strictEqual(mock.getBadge().text, "US");

    // Cannot switch country/group while connected
    res = await ctrl.selectCountry("DE");
    assert.strictEqual(res.ok, false);
    assert.strictEqual(res.error, "disconnect_first");

    // Proxy error does NOT auto-switch port or disable TLS
    const errView = await ctrl.handleProxyError({ error: "net::ERR_PROXY_CONNECTION_FAILED" });
    assert.strictEqual(errView.status, "error");
    assert.strictEqual(errView.lastError, "proxy_connection_failed");
    assert.strictEqual(errView.activeGroup.port, 8902);
    assert.strictEqual(mock.getBadge().text, "ERR");

    // Re-import with changed port explicitly disconnects first
    res = await ctrl.importGroups(
      JSON.stringify({
        schema: "proxy-workbench-browser-groups/1",
        groups: [
          { id: "1122334455667788", name: "New York SOCKS", country: "US", host: "127.0.0.1", port: 8999, scheme: "socks5" },
        ],
      })
    );
    assert.strictEqual(res.ok, true);
    assert.strictEqual(res.state.enabled, false);
    assert.strictEqual(mock.getClearCalls().length, 1);

    // Concurrent toggle race serializes cleanly (enable then disable)
    const [r1, r2] = await Promise.all([ctrl.toggle(), ctrl.toggle()]);
    assert.strictEqual(r1.ok, true);
    assert.strictEqual(r2.ok, true);
    assert.strictEqual(r2.state.enabled, false);
    assert.strictEqual(mock.getControl(), "controllable_by_this_extension");
  }

  // Chrome policy & other extension protection (never overwrite/clear foreign settings)
  {
    const foreignVal = { mode: "pac_script", pacScript: { url: "http://127.0.0.1:9999/p.pac" } };
    const mock = createChromeMock({
      initialControl: "controlled_by_other_extensions",
      initialValue: foreignVal,
    });
    const adapter = chromeAdapterMod.createChromeAdapter(mock.chrome);
    const ctrl = controllerMod.createController(adapter, contract);
    await ctrl.importGroups(sampleImport());

    const resEnable = await ctrl.enable();
    assert.strictEqual(resEnable.ok, false);
    assert.strictEqual(resEnable.error, "controlled_by_other");
    assert.strictEqual(mock.getSetCalls().length, 0);
    assert.strictEqual(mock.getClearCalls().length, 0);
    assert.deepStrictEqual(mock.getProxyValue(), foreignVal);

    const resDisable = await ctrl.disable();
    assert.strictEqual(resDisable.ok, false);
    assert.strictEqual(mock.getClearCalls().length, 0);
  }

  // Chrome slow set + external takeover race & storage rollback
  {
    const mock = createChromeMock();
    const adapter = chromeAdapterMod.createChromeAdapter(mock.chrome);
    const ctrl = controllerMod.createController(adapter, contract);
    await ctrl.importGroups(sampleImport());

    // Simulate corporate policy taking over during proxy.settings.set
    mock.setSlowHook(async () => {
      mock.setControl("not_controllable");
    });
    const takeoverRes = await ctrl.enable();
    assert.strictEqual(takeoverRes.ok, false);
    assert.strictEqual(takeoverRes.error, "policy_blocked");
    assert.strictEqual(takeoverRes.state.enabled, false);

    // Reset to controllable and test storage failure rollback
    mock.setSlowHook(null);
    mock.setControl("controllable_by_this_extension", { mode: "system" });
    mock.setFailStorage(true);
    const rollbackRes = await ctrl.enable();
    assert.strictEqual(rollbackRes.ok, false);
    assert.strictEqual(rollbackRes.error, "storage_error");
    assert.strictEqual(rollbackRes.state.enabled, false);
    assert.strictEqual(mock.getControl(), "controllable_by_this_extension");
  }

  // Corrupted storage with non-loopback host is sanitized out
  {
    const mock = createChromeMock({
      initialStorage: {
        [controllerMod.STORAGE_KEY]: {
          schema: 1,
          enabled: true,
          activeGroupId: "evil",
          groups: [
            { id: "evil", name: "Evil", country: "DE", host: "203.0.113.5", port: 3128, scheme: "http" },
          ],
        },
      },
    });
    const adapter = chromeAdapterMod.createChromeAdapter(mock.chrome);
    const ctrl = controllerMod.createController(adapter, contract);
    const st = await ctrl.init();
    assert.strictEqual(st.enabled, false);
    assert.strictEqual(st.groups.length, 0);
  }

  // The actual browser control always wins over a stale storage record.
  {
    const mock = createChromeMock();
    const create = () => controllerMod.createController(chromeAdapterMod.createChromeAdapter(mock.chrome), contract);
    let ctrl = create();
    await ctrl.importGroups(sampleImport());
    await ctrl.enable();
    ctrl = create();
    assert.strictEqual((await ctrl.init()).status, "connected");
    assert.strictEqual(mock.getSetCalls().length, 1);
    const clear = mock.chrome.proxy.settings.clear;
    mock.chrome.proxy.settings.clear = (details, cb) => {
      mock.chrome.runtime.lastError = { message: "clear_failed" };
      cb();
      mock.chrome.runtime.lastError = null;
    };
    for (const action of [() => ctrl.disable(), () => ctrl.clearGroups(),
        () => ctrl.importGroups(sampleImport().replace("8901", "8999"))]) {
      const result = await action();
      assert.strictEqual(result.error, "proxy_clear_failed");
      assert.strictEqual(result.state.enabled, true);
      assert.strictEqual(result.state.activeGroup.port, 8901);
      assert.strictEqual(result.state.groups.length, 2);
    }
    mock.chrome.proxy.settings.clear = (details, cb) => cb();
    assert.strictEqual((await ctrl.disable()).error, "proxy_clear_failed");
    mock.chrome.proxy.settings.clear = clear;
    mock.setControl("controlled_by_this_extension", { mode: "direct" });
    assert.strictEqual((await ctrl.init()).lastError, "proxy_state_mismatch");
    assert.strictEqual((await ctrl.disable()).state.enabled, false);
    await ctrl.enable();
    mock.setControl("controlled_by_other_extensions");
    assert.strictEqual((await ctrl.getState()).status, "controlled_by_other");
    mock.setControl("controllable_by_this_extension");
    assert.strictEqual((await ctrl.init()).enabled, false);
    assert.strictEqual(mock.getSetCalls().length, 2);
    mock.setControl("controlled_by_this_extension");
    delete mock.getStorage()[controllerMod.STORAGE_KEY];
    const missing = await ctrl.init();
    assert.strictEqual(missing.enabled, true);
    assert.strictEqual(missing.lastError, "proxy_state_mismatch");
    assert.strictEqual((await ctrl.disable()).state.enabled, false);
  }

  // Firefox uses only settings (no page access), with a permission preflight.
  {
    const mock = createFirefoxMock();
    const adapter = firefoxAdapterMod.createFirefoxAdapter(mock.browser);
    const ctrl = controllerMod.createController(adapter, contract);
    mock.grantAccess(false);
    assert.strictEqual((await ctrl.init()).status, "private_access_required");
    await ctrl.importGroups(sampleImport());
    assert.strictEqual((await ctrl.enable()).error, "private_access_required");
    assert.strictEqual(mock.getSettingsWriteCount(), 0);
    mock.grantAccess(true);
    assert.strictEqual((await ctrl.toggle()).state.enabled, true);
    assert.deepStrictEqual(mock.getProxyValue(), {
      proxyType: "manual", passthrough: "localhost, 127.0.0.1, [::1]",
      http: "127.0.0.1:8901", ssl: "127.0.0.1:8901"
    });
    mock.setControl("not_controllable");
    assert.strictEqual((await ctrl.disable()).error, "policy_blocked");
    assert.strictEqual(mock.getSettingsWriteCount(), 1);
    mock.setControl("controllable_by_this_extension");
    await ctrl.selectCountry("US");
    assert.strictEqual((await ctrl.enable()).ok, true);
    assert.deepStrictEqual(mock.getProxyValue(), {
      proxyType: "manual", passthrough: "localhost, 127.0.0.1, [::1]",
      socks: "127.0.0.1:8902", socksVersion: 5, proxyDNS: true
    });
    assert.strictEqual((await ctrl.disable()).ok, true);
    mock.setFailStorage(true);
    const failure = await ctrl.enable();
    assert.strictEqual(failure.error, "storage_error");
    assert.strictEqual(mock.getProxyValue().proxyType, "system");
  }

  // 4. Popup DOM controller test
  {
    const mock = createChromeMock();
    const adapter = chromeAdapterMod.createChromeAdapter(mock.chrome);
    const ctrl = controllerMod.createController(adapter, contract);
    const doc = makeFakeDocument();
    const sendMessage = async (msg) => {
      if (msg.type === "get_state") return { ok: true, state: await ctrl.getState() };
      if (msg.type === "enable") return ctrl.enable(msg.groupId);
      if (msg.type === "disable") return ctrl.disable();
      if (msg.type === "select_country") return ctrl.selectCountry(msg.country);
      if (msg.type === "select_group") return ctrl.selectGroup(msg.groupId);
      if (msg.type === "import_groups") return ctrl.importGroups(msg.rawText);
      if (msg.type === "clear_groups") return ctrl.clearGroups();
      return { ok: false, error: "unknown" };
    };
    const ui = popupMod.mountPopup(doc, sendMessage, contract);
    await ui.refresh();
    assert.strictEqual(doc.getElementById("toggle-btn").disabled, true);
    assert.strictEqual(doc.getElementById("exit-ip-value").textContent, "Неизвестно");

    await ui.handleImportText(sampleImport());
    assert.strictEqual(doc.getElementById("toggle-btn").disabled, false);
    assert.strictEqual(doc.getElementById("exit-ip-value").textContent, "198.51.100.42");

    await doc.getElementById("toggle-btn").trigger("click");
    assert.strictEqual(doc.getElementById("toggle-btn").textContent, "Выключить");
    assert.strictEqual(doc.getElementById("country-select").disabled, true);
    assert.strictEqual(doc.getElementById("group-select").disabled, true);
  }

  // 5. VM smoke test on unpacked packaged bundles (if provided)
  if (process.env.PWB_CHROME_UNPACKED && process.env.PWB_FIREFOX_UNPACKED) {
    // Chrome MV3 service worker bundle
    const chromeDir = process.env.PWB_CHROME_UNPACKED;
    const cMock = createChromeMock();
    const cCtx = vm.createContext({
      chrome: cMock.chrome,
      URL,
      TextEncoder,
      console,
      importScripts: (...files) => {
        for (const f of files) {
          const code = fs.readFileSync(path.join(chromeDir, f), "utf8");
          vm.runInContext(code, cCtx, { filename: f });
        }
      },
    });
    cCtx.globalThis = cCtx;
    cCtx.self = cCtx;
    vm.runInContext(fs.readFileSync(path.join(chromeDir, "background.js"), "utf8"), cCtx, {
      filename: "background.js",
    });
    const chromeResp = await new Promise((resolve) => {
      cMock.chrome.runtime.onMessage.emit(
        { type: "import_groups", rawText: sampleImport() },
        { id: cMock.chrome.runtime.id },
        resolve
      );
    });
    assert.strictEqual(chromeResp.ok, true);
    assert.strictEqual(chromeResp.state.groups.length, 2);
    const chromeToggle = await new Promise((resolve) => {
      cMock.chrome.runtime.onMessage.emit(
        { type: "toggle" },
        { id: cMock.chrome.runtime.id },
        resolve
      );
    });
    assert.strictEqual(chromeToggle.ok, true);
    assert.strictEqual(chromeToggle.state.enabled, true);

    // Firefox MV2 persistent background bundle
    const ffDir = process.env.PWB_FIREFOX_UNPACKED;
    const fMock = createFirefoxMock();
    const fCtx = vm.createContext({
      browser: fMock.browser,
      URL,
      TextEncoder,
      console,
    });
    fCtx.globalThis = fCtx;
    fCtx.self = fCtx;
    for (const f of ["contract.js", "controller.js", "adapter.js", "background.js"]) {
      vm.runInContext(fs.readFileSync(path.join(ffDir, f), "utf8"), fCtx, { filename: f });
    }
    const [ffImportPromise] = fMock.browser.runtime.onMessage.emit(
      { type: "import_groups", rawText: sampleImport() },
      { id: fMock.browser.runtime.id }
    );
    const ffImport = await ffImportPromise;
    assert.strictEqual(ffImport.ok, true);
    const [ffTogglePromise] = fMock.browser.runtime.onMessage.emit(
      { type: "toggle" },
      { id: fMock.browser.runtime.id }
    );
    const ffToggle = await ffTogglePromise;
    assert.strictEqual(ffToggle.ok, true);
    assert.strictEqual(ffToggle.state.enabled, true);
    assert.strictEqual(fMock.getProxyValue().http, "127.0.0.1:8901");

    // Exercise the real popup entry point, including callback vs Promise APIs.
    for (const [dir, key, initial] of [[chromeDir, "chrome", chromeToggle], [ffDir, "browser", ffToggle]]) {
      const document = makeFakeDocument();
      let loaded;
      document.addEventListener = (event, fn) => { if (event === "DOMContentLoaded") loaded = fn; };
      const runtime = {
        sendMessage(...args) {
          assert.strictEqual(args.length, key === "chrome" ? 2 : 1);
          assert.strictEqual(args[0].type, "get_state");
          if (key === "chrome") return args[1](initial);
          return Promise.resolve(initial);
        }
      };
      const popup = vm.createContext({ [key]: {runtime}, document, TextEncoder });
      for (const file of ["contract.js", "popup.js"]) {
        vm.runInContext(fs.readFileSync(path.join(dir, file), "utf8"), popup, {filename: file});
      }
      loaded();
      await new Promise(resolve => setImmediate(resolve));
      assert.strictEqual(document.getElementById("status-badge").textContent, "Подключено");
    }
  }
}

runTests().catch((err) => {
  console.error(err);
  process.exit(1);
});
"""


def _copy_sources(dst: Path) -> Path:
    target = dst / 'browser'
    shutil.copytree(builder.DEFAULT_SOURCE_DIR, target)
    return target


class BrowserExtensionPackagingTests(unittest.TestCase):
    def test_sources_verify_cleanly(self):
        bundles = builder.verify_sources()
        self.assertEqual(set(bundles), {'chrome', 'firefox'})
        self.assertEqual(set(bundles['chrome']), set(builder.TARGET_FILES['chrome']))
        self.assertEqual(set(bundles['firefox']), set(builder.TARGET_FILES['firefox']))

    def test_deterministic_build_and_verify_roundtrip(self):
        with tempfile.TemporaryDirectory(prefix='pwb-ext-a-') as dir_a, \
                tempfile.TemporaryDirectory(prefix='pwb-ext-b-') as dir_b:
            res_a = builder.build_extension('all', out_dir=Path(dir_a), unpack=True)
            res_b = builder.build_extension('all', out_dir=Path(dir_b))
            self.assertTrue(res_a['ok'])
            self.assertEqual(res_a['version'], branding.PRODUCT_VERSION)
            self.assertEqual(len(res_a['artifacts']), 2)
            for art_a, art_b in zip(res_a['artifacts'], res_b['artifacts']):
                self.assertEqual(art_a['sha256'], art_b['sha256'])
                self.assertEqual(Path(art_a['zip']).read_bytes(), Path(art_b['zip']).read_bytes())
                sha_line = Path(art_a['sha256_file']).read_text(encoding='utf-8').strip()
                self.assertEqual(sha_line, f"{art_a['sha256']}  {Path(art_a['zip']).name}")
                check = builder.verify_archive(
                    Path(art_a['zip']),
                    target=art_a['target'],
                    expected_sha256=art_a['sha256'],
                )
                self.assertTrue(check['ok'], check)
                self.assertEqual(check['version'], branding.PRODUCT_VERSION)
                self.assertTrue(Path(art_a['unpacked_dir']).is_dir())

    def test_cli_parser_and_main(self):
        parser = builder._parser()
        args = parser.parse_args(['build', '--target', 'chrome', '--out', 'dist'])
        self.assertEqual(args.command, 'build')
        self.assertEqual(args.target, 'chrome')

        with tempfile.TemporaryDirectory(prefix='pwb-ext-cli-') as tmp:
            out_dir = Path(tmp) / 'out'
            stdout = io.StringIO()
            stderr = io.StringIO()
            rc = builder.main(['build', '--target', 'all', '--out', str(out_dir)], stdout=stdout, stderr=stderr)
            self.assertEqual(rc, 0, stderr.getvalue())
            payload = json.loads(stdout.getvalue())
            chrome_zip = payload['artifacts'][0]['zip']
            chrome_sha = payload['artifacts'][0]['sha256']

            v_out = io.StringIO()
            v_err = io.StringIO()
            rc_ok = builder.main(['verify', chrome_zip, '--sha256', chrome_sha], stdout=v_out, stderr=v_err)
            self.assertEqual(rc_ok, 0, v_err.getvalue())

            bad_out = io.StringIO()
            rc_bad = builder.main(['verify', chrome_zip, '--sha256', '0' * 64], stdout=bad_out, stderr=v_err)
            self.assertEqual(rc_bad, 1)

            err_out = io.StringIO()
            rc_arg = builder.main(['--unknown-flag'], stdout=stdout, stderr=err_out)
            self.assertEqual(rc_arg, 2)

    def test_rejects_excess_permissions_images_and_forbidden_patterns(self):
        with tempfile.TemporaryDirectory(prefix='pwb-ext-sec-') as tmp:
            root = Path(tmp)

            # Excess manifest permission
            src_perm = _copy_sources(root / 'perm')
            manifest_path = src_perm / 'chrome' / 'manifest.json'
            manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
            manifest['permissions'] = ['proxy', 'storage', 'cookies']
            manifest_path.write_text(json.dumps(manifest), encoding='utf-8')
            with self.assertRaises(builder.ExtensionBuildError) as ctx:
                builder.verify_sources(src_perm, target='chrome')
            self.assertEqual(ctx.exception.code, 'invalid_permissions')

            # Forbidden host_permissions
            src_host = _copy_sources(root / 'host')
            m_ff = src_host / 'firefox' / 'manifest.json'
            ff_data = json.loads(m_ff.read_text(encoding='utf-8'))
            ff_data['host_permissions'] = ['<all_urls>']
            m_ff.write_text(json.dumps(ff_data), encoding='utf-8')
            with self.assertRaises(builder.ExtensionBuildError) as ctx:
                builder.verify_sources(src_host, target='firefox')
            self.assertEqual(ctx.exception.code, 'forbidden_manifest_key')

            # Image file in source tree
            src_img = _copy_sources(root / 'img')
            (src_img / 'shared' / 'icon.png').write_bytes(b'\x89PNG\r\n\x1a\n')
            with self.assertRaises(builder.ExtensionBuildError) as ctx:
                builder.verify_sources(src_img)
            self.assertEqual(ctx.exception.code, 'image_file_refused')

            # Forbidden external URL or fetch in JS
            src_js = _copy_sources(root / 'js')
            c_js = src_js / 'shared' / 'contract.js'
            c_js.write_text(c_js.read_text(encoding='utf-8') + '\n// https://example.invalid\n', encoding='utf-8')
            with self.assertRaises(builder.ExtensionBuildError) as ctx:
                builder.verify_sources(src_js)
            self.assertEqual(ctx.exception.code, 'forbidden_pattern')

    def test_rejects_tampered_and_unsafe_zip_archives(self):
        with tempfile.TemporaryDirectory(prefix='pwb-ext-zip-') as tmp:
            root = Path(tmp)
            evil_zip = root / 'traversal.zip'
            with zipfile.ZipFile(evil_zip, 'w') as zf:
                zf.writestr('../evil.js', 'console.log(1);')
            res = builder.verify_archive(evil_zip)
            self.assertFalse(res['ok'])

            sym_zip = root / 'symlink.zip'
            with zipfile.ZipFile(sym_zip, 'w') as zf:
                info = zipfile.ZipInfo('manifest.json')
                info.external_attr = (stat.S_IFLNK | 0o777) << 16
                zf.writestr(info, '{}')
            res_sym = builder.verify_archive(sym_zip)
            self.assertFalse(res_sym['ok'])

            built = builder.build_extension('chrome', out_dir=root / 'dist')
            valid_zip = Path(built['artifacts'][0]['zip'])
            extra_zip = root / 'extra.zip'
            with zipfile.ZipFile(valid_zip, 'r') as src_zf, zipfile.ZipFile(extra_zip, 'w') as dst_zf:
                for item in src_zf.infolist():
                    dst_zf.writestr(item, src_zf.read(item.filename))
                dst_zf.writestr('extra.txt', 'surprise')
            self.assertFalse(builder.verify_archive(extra_zip, target='chrome')['ok'])

            # Refuses overwriting existing ZIP unless --overwrite
            with self.assertRaises(builder.ExtensionBuildError) as ctx:
                builder.build_extension('chrome', out_dir=root / 'dist', overwrite=False)
            self.assertEqual(ctx.exception.code, 'output_exists')

            # Refuses symlink output dir
            sym_out = root / 'sym-out'
            sym_out.symlink_to(root / 'dist')
            with self.assertRaises(builder.ExtensionBuildError) as ctx:
                builder.build_extension('chrome', out_dir=sym_out)
            self.assertEqual(ctx.exception.code, 'symlink_refused')

    def test_rejects_non_object_firefox_settings_and_page_listeners(self):
        with tempfile.TemporaryDirectory(prefix='pwb-ext-manifest-') as tmp:
            src = _copy_sources(Path(tmp))
            manifest = src / 'firefox' / 'manifest.json'
            original = json.loads(manifest.read_text())
            manifest.write_text(json.dumps({**original, 'browser_specific_settings': ['unexpected']}))
            with self.assertRaises(builder.ExtensionBuildError) as exc:
                builder.verify_sources(src)
            self.assertEqual(exc.exception.code, 'invalid_manifest')
            manifest.write_text(json.dumps(original))
            adapter = src / 'firefox' / 'adapter.js'
            adapter.write_text(adapter.read_text() + '\nbrowser.proxy.onRequest.addListener(fn);')
            with self.assertRaises(builder.ExtensionBuildError) as exc:
                builder.verify_sources(src)
            self.assertEqual(exc.exception.code, 'forbidden_pattern')

    def test_node_mock_browser_apis_and_packaged_vm_smoke(self):
        node = shutil.which('node')
        if node is None:
            self.skipTest('node runtime is unavailable')

        with tempfile.TemporaryDirectory(prefix='pwb-ext-node-') as tmp:
            out_dir = Path(tmp) / 'dist'
            built = builder.build_extension('all', out_dir=out_dir, unpack=True)
            unpacked = {item['target']: item['unpacked_dir'] for item in built['artifacts']}
            env = os.environ.copy()
            env['PWB_EXT_ROOT'] = str(builder.DEFAULT_SOURCE_DIR)
            env['PWB_CHROME_UNPACKED'] = unpacked['chrome']
            env['PWB_FIREFOX_UNPACKED'] = unpacked['firefox']
            proc = subprocess.run(
                [node, '-e', NODE_SUITE],
                env=env,
                capture_output=True,
                text=True,
                timeout=30,
                check=False,
            )
            self.assertEqual(proc.returncode, 0, f'STDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}')

    def test_owner_documentation_present_and_clean(self):
        doc_path = ROOT / 'docs' / 'browser-extension.md'
        self.assertTrue(doc_path.is_file())
        text = doc_path.read_text(encoding='utf-8')
        self.assertIn('127.0.0.1', text)
        self.assertIn('proxy-workbench-browser-groups/1', text)
        self.assertNotIn('/Users/', text)
        self.assertNotIn('cycle121', text)


if __name__ == '__main__':
    unittest.main()
