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
import zlib

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(ROOT / 'packaging') not in sys.path:
    sys.path.insert(0, str(ROOT / 'packaging'))

import build_browser_extension as builder
from proxy_workbench.base import branding


NODE_SUITE = r"""
"use strict";
const assert = require("assert");
const fs = require("fs");
const path = require("path");
const vm = require("vm");
const {webcrypto} = require("crypto");
const {Blob} = require("buffer");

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

function makeFakeDocument(dir = path.join(root, "shared"), language = undefined) {
  const byId = new Map();
  const allElements = [];
  function decodeEntities(text) {
    return text.replace(/&#10;/g, "\n").replace(/&amp;/g, "&").replace(/&quot;/g, '"').replace(/&lt;/g, "<").replace(/&gt;/g, ">");
  }
  function parseAttrs(openingTag) {
    const attrs = {};
    for (const m of openingTag.matchAll(/\s([a-zA-Z0-9-]+)="([^"]*)"/g)) {
      attrs[m[1]] = decodeEntities(m[2]);
    }
    return attrs;
  }
  function makeElement(tag, id, attrs = {}) {
    const el = {
      tagName: tag.toUpperCase(),
      id: id || "",
      attrs: { ...attrs },
      textContent: "",
      className: "",
      hidden: false,
      disabled: false,
      value: "",
      selected: false,
      files: [],
      children: [],
      listeners: {},
      getAttribute(name) {
        return Object.prototype.hasOwnProperty.call(this.attrs, name) ? this.attrs[name] : null;
      },
      setAttribute(name, val) {
        this.attrs[name] = String(val);
      },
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
    allElements.push(el);
    return el;
  }

  const html = fs.readFileSync(path.join(dir, "popup.html"), "utf8");
  const htmlMatch = html.match(/<html\b[^>]*>/);
  const documentElement = makeElement("html", "", htmlMatch ? parseAttrs(htmlMatch[0]) : {});
  for (const match of html.matchAll(/<(\w+)\b([^>]*)>/g)) {
    const tag = match[1];
    if (tag.toLowerCase() === "html") continue;
    const rawAttrs = match[2];
    const attrs = parseAttrs(" " + rawAttrs);
    if (!attrs.id && !attrs["data-i18n"] && !attrs["data-i18n-aria-label"] && !attrs["data-i18n-placeholder"]) {
      continue;
    }
    const el = makeElement(tag, attrs.id || "", attrs);
    el.hidden = /\shidden\b/.test(match[0]);
    el.disabled = /\sdisabled\b/.test(match[0]);
  }

  const doc = {
    documentElement,
    getElementById(id) {
      return byId.get(id) || null;
    },
    querySelectorAll(selector) {
      const m = selector.match(/^\[([a-zA-Z0-9-]+)\]$/);
      if (!m) return [];
      const attr = m[1];
      return allElements.filter((el) => Object.prototype.hasOwnProperty.call(el.attrs, attr));
    },
    createElement(tag) {
      return makeElement(tag, "");
    },
  };
  if (language !== undefined) {
    doc.defaultView = { navigator: { language } };
  }
  return doc;
}

function makeAlarms() {
  const alarms = new Map();
  return {
    onAlarm: makeEvent(),
    create(name, {when, periodInMinutes}) {
      alarms.set(name, {name, scheduledTime:when, periodInMinutes});
    },
    async get(name, cb) {
      const alarm = alarms.get(name);
      if (cb) cb(alarm);
      return alarm;
    },
    async clear(name, cb) {
      const cleared = alarms.delete(name);
      if (cb) cb(cleared);
      return cleared;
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
    const clearCount = mock.getClearCalls().length;
    assert.strictEqual((await ctrl.clearGroups()).error, "proxy_state_mismatch");
    assert.strictEqual(mock.getClearCalls().length, clearCount);
    assert.strictEqual((await ctrl.disable()).state.enabled, false);
    assert.strictEqual(mock.getClearCalls().length, clearCount + 1);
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

  // A damaged record must not turn a timed session into a permanent one.
  {
    const mock = createChromeMock();
    const adapter = chromeAdapterMod.createChromeAdapter(mock.chrome);
    const ctrl = controllerMod.createController(adapter, contract);
    await ctrl.importGroups(sampleImport());
    assert.strictEqual((await ctrl.enable(undefined, 5)).error, "alarm_unavailable");
    assert.strictEqual(mock.getSetCalls().length, 0);
    mock.chrome.alarms = makeAlarms();
    assert.strictEqual((await ctrl.enable(undefined, 5)).ok, true);
    delete mock.getStorage()[controllerMod.STORAGE_KEY].session;
    assert.strictEqual((await ctrl.init()).enabled, false);
    assert.strictEqual(mock.getClearCalls().length, 1);
  }

  // Firefox uses only settings (no page access), with a permission preflight.
  {
    const mock = createFirefoxMock();
    const adapter = firefoxAdapterMod.createFirefoxAdapter(mock.browser);
    const ctrl = controllerMod.createController(adapter, contract);
    mock.grantAccess(false);
    assert.strictEqual((await ctrl.init()).status, "private_access_required");
    assert.strictEqual((await ctrl.importGroups(sampleImport())).ok, true);
    assert.strictEqual((await ctrl.exportSettings()).error, "private_access_required");
    assert.strictEqual((await ctrl.enable()).error, "private_access_required");
    assert.strictEqual(mock.getSettingsWriteCount(), 0);
    mock.grantAccess(true);
    assert.strictEqual((await ctrl.toggle()).state.enabled, true);
    mock.grantAccess(false);
    assert.strictEqual((await ctrl.importGroups(sampleImport().replace("8901", "8999"))).error,
      "private_access_required");
    mock.grantAccess(true);
    assert.strictEqual((await ctrl.getState()).activeGroup.port, 8901);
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

  // 4. Popup DOM controller test (Russian locale)
  {
    const mock = createChromeMock();
    const adapter = chromeAdapterMod.createChromeAdapter(mock.chrome);
    const ctrl = controllerMod.createController(adapter, contract);
    const doc = makeFakeDocument(path.join(root, "shared"), "ru");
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
    assert.strictEqual(doc.documentElement.getAttribute("lang"), "ru");
    assert.strictEqual(doc.getElementById("toggle-btn").disabled, true);
    assert.strictEqual(doc.getElementById("exit-ip-value").textContent, "Неизвестно");
    assert.strictEqual(doc.querySelectorAll("[data-i18n-aria-label]")[0].getAttribute("aria-label"), "Текущее состояние");

    const input = doc.getElementById("import-input");
    // A delayed file must not overwrite a newer choice or undo Clear.
    for (const clear of [false, true]) {
      let finish;
      input.files = [{size:42, arrayBuffer() { return new Promise(resolve => {finish = resolve;}); }}];
      const pendingRead = input.trigger("change");
      input.files = [new Blob(["host,port,scheme\r\n127.0.0.1,8971,http\r\n"])];
      await input.trigger("change");
      if (clear) await doc.getElementById("clear-btn").trigger("click");
      finish(await new Blob([sampleImport()]).arrayBuffer());
      await pendingRead;
      assert.deepStrictEqual(ui.getState().groups.map(g => g.port), clear ? [] : [8971]);
      assert.deepStrictEqual((await ctrl.getState()).groups.map(g => g.port), clear ? [] : [8971]);
    }
    const broken = Buffer.from(sampleImport().replace("8901", "8999"));
    broken[broken.indexOf("Berlin Port")] = 0xff;
    for (const file of [new Blob([broken]), {size:42, async arrayBuffer() { throw new Error("unreadable"); }}]) {
      input.files = [file];
      await input.trigger("change");
      assert.match(doc.getElementById("feedback").textContent, /UTF-8/);
      assert.strictEqual(ui.getState().groups.length, 0);
    }
    input.files = [new Blob([sampleImport()])];
    await input.trigger("change");
    assert.strictEqual(doc.getElementById("toggle-btn").disabled, false);
    assert.strictEqual(doc.getElementById("exit-ip-value").textContent, "198.51.100.42");

    await doc.getElementById("toggle-btn").trigger("click");
    assert.strictEqual(doc.getElementById("toggle-btn").textContent, "Выключить");
    assert.strictEqual(doc.getElementById("country-select").disabled, true);
    assert.strictEqual(doc.getElementById("group-select").disabled, true);
  }

  // 4b. Language selection and dictionary consistency checks
  {
    const enKeys = Object.keys(popupMod.MESSAGES.en).sort();
    const ruKeys = Object.keys(popupMod.MESSAGES.ru).sort();
    assert.deepStrictEqual(enKeys, ruKeys);
    for (const key of enKeys) {
      assert.strictEqual(typeof popupMod.MESSAGES.en[key], "string");
      assert.ok(popupMod.MESSAGES.en[key].length > 0, `Empty en value for ${key}`);
      assert.strictEqual(typeof popupMod.MESSAGES.ru[key], "string");
      assert.ok(popupMod.MESSAGES.ru[key].length > 0, `Empty ru value for ${key}`);
      assert.ok(!/[!\u2013\u2014]/.test(popupMod.MESSAGES.en[key]), `Forbidden punctuation in en.${key}`);
      assert.ok(!/[\u0400-\u04ff]/.test(popupMod.MESSAGES.en[key]), `Cyrillic in en.${key}`);
    }

    // Verify popup.html has no Cyrillic, carries English defaults, and every key exists.
    const htmlPath = path.join(root, "shared", "popup.html");
    const htmlText = fs.readFileSync(htmlPath, "utf8");
    assert.ok(!/[\u0400-\u04ff]/.test(htmlText), "Cyrillic found in static popup.html");
    assert.match(htmlText, /<html\s+lang="en">/);
    for (const m of htmlText.matchAll(/\bdata-i18n(?:-(?:aria-label|placeholder))?="([^"]+)"/g)) {
      const key = m[1];
      assert.ok(Object.prototype.hasOwnProperty.call(popupMod.MESSAGES.en, key), `Missing en key ${key}`);
      assert.ok(Object.prototype.hasOwnProperty.call(popupMod.MESSAGES.ru, key), `Missing ru key ${key}`);
    }
    const decodeEntities = (text) =>
      text.replace(/&#10;/g, "\n").replace(/&amp;/g, "&").replace(/&quot;/g, '"').replace(/&lt;/g, "<").replace(/&gt;/g, ">");
    for (const m of htmlText.matchAll(/<(\w+)\b[^>]*\bdata-i18n="([^"]+)"[^>]*>([^<]*)<\/\1>/g)) {
      assert.strictEqual(decodeEntities(m[3]), popupMod.MESSAGES.en[m[2]], `Static HTML mismatch for ${m[2]}`);
    }
    for (const m of htmlText.matchAll(/\baria-label="([^"]*)"[^>]*\bdata-i18n-aria-label="([^"]+)"/g)) {
      assert.strictEqual(decodeEntities(m[1]), popupMod.MESSAGES.en[m[2]], `Static aria-label mismatch for ${m[2]}`);
    }
    for (const m of htmlText.matchAll(/\bplaceholder="([^"]*)"[^>]*\bdata-i18n-placeholder="([^"]+)"/g)) {
      assert.strictEqual(decodeEntities(m[1]), popupMod.MESSAGES.en[m[2]], `Static placeholder mismatch for ${m[2]}`);
    }

    // Verify popup.js has no Cyrillic outside the ru dictionary block, and every key used exists.
    const jsText = fs.readFileSync(path.join(root, "shared", "popup.js"), "utf8");
    const ruStart = jsText.indexOf("    ru: Object.freeze({");
    assert.ok(ruStart > 0, "Could not locate ru dictionary block");
    const ruEnd = jsText.indexOf("\n    }),", ruStart);
    assert.ok(ruEnd > ruStart, "Could not locate end of ru dictionary block");
    const jsOutsideRu = jsText.slice(0, ruStart) + jsText.slice(ruEnd);
    assert.ok(!/[\u0400-\u04ff]/.test(jsOutsideRu), "Cyrillic found in popup.js outside ru dictionary");
    for (const m of jsText.matchAll(/\bt\(\s*"([^"]+)"/g)) {
      assert.ok(Object.prototype.hasOwnProperty.call(popupMod.MESSAGES.en, m[1]), `Missing key used by t(): ${m[1]}`);
    }

    // Default (no navigator), de, run -> en; ru and ru-RU -> ru.
    for (const [locale, expectedLang, expectedBadge, expectedToggle, expectedIp] of [
      [undefined, "en", "Disconnected", "Connect", "Unknown"],
      ["de", "en", "Disconnected", "Connect", "Unknown"],
      ["de-DE", "en", "Disconnected", "Connect", "Unknown"],
      ["run", "en", "Disconnected", "Connect", "Unknown"],
      ["ru", "ru", "Отключено", "Включить", "Неизвестно"],
      ["ru-RU", "ru", "Отключено", "Включить", "Неизвестно"],
    ]) {
      const mock = createChromeMock();
      const ctrl = controllerMod.createController(chromeAdapterMod.createChromeAdapter(mock.chrome), contract);
      const doc = makeFakeDocument(path.join(root, "shared"), locale);
      const sendMessage = async (msg) => {
        if (msg.type === "get_state") return { ok: true, state: await ctrl.getState() };
        return { ok: false, error: "unknown" };
      };
      const ui = popupMod.mountPopup(doc, sendMessage, contract);
      await ui.refresh();
      assert.strictEqual(doc.documentElement.getAttribute("lang"), expectedLang, `lang for ${locale}`);
      assert.strictEqual(doc.getElementById("status-badge").textContent, expectedBadge, `badge for ${locale}`);
      assert.strictEqual(doc.getElementById("toggle-btn").textContent, expectedToggle, `toggle for ${locale}`);
      assert.strictEqual(doc.getElementById("exit-ip-value").textContent, expectedIp, `exitIp for ${locale}`);
    }
  }

  // 5. VM smoke test on unpacked packaged bundles (if provided)
  if (process.env.PWB_CHROME_UNPACKED && process.env.PWB_FIREFOX_UNPACKED) {
    // Chrome MV3 service worker bundle
    const chromeDir = process.env.PWB_CHROME_UNPACKED;
    const cMock = createChromeMock();
    cMock.chrome.alarms = makeAlarms();
    class Clock extends Date {
      static now() { return Clock.time; }
    }
    Clock.time = Date.now();
    const cCtx = vm.createContext({
      chrome: cMock.chrome,
      crypto: webcrypto, Date: Clock,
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
    fMock.browser.alarms = makeAlarms();
    const fCtx = vm.createContext({
      browser: fMock.browser,
      crypto: webcrypto, Date: Clock,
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
      // Russian locale
      const document = makeFakeDocument(dir);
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
      const popup = vm.createContext({ [key]: {runtime}, document, TextEncoder, navigator: { language: "ru-RU" } });
      for (const file of ["contract.js", "popup.js"]) {
        vm.runInContext(fs.readFileSync(path.join(dir, file), "utf8"), popup, {filename: file});
      }
      loaded();
      await new Promise(resolve => setImmediate(resolve));
      assert.strictEqual(document.documentElement.getAttribute("lang"), "ru");
      assert.strictEqual(document.getElementById("status-badge").textContent, "Подключено");
      assert.strictEqual(document.getElementById("echo-panel").hidden, true);

      // Default locale (English) when navigator is absent
      const enDoc = makeFakeDocument(dir);
      let enLoaded;
      enDoc.addEventListener = (event, fn) => { if (event === "DOMContentLoaded") enLoaded = fn; };
      const enPopup = vm.createContext({ [key]: {runtime}, document: enDoc, TextEncoder });
      for (const file of ["contract.js", "popup.js"]) {
        vm.runInContext(fs.readFileSync(path.join(dir, file), "utf8"), enPopup, {filename: file});
      }
      enLoaded();
      await new Promise(resolve => setImmediate(resolve));
      assert.strictEqual(enDoc.documentElement.getAttribute("lang"), "en");
      assert.strictEqual(enDoc.getElementById("status-badge").textContent, "Connected");
      assert.strictEqual(enDoc.getElementById("toggle-btn").textContent, "Disconnect");

      // Use the opt-in manifest with a fully synthetic reply. A control
      // change during the read must invalidate the second measurement.
      const echoDir = process.env["PWB_ECHO_" + (key === "chrome" ? "CHROME" : "FIREFOX")];
      const panel = makeFakeDocument(echoDir);
      panel.addEventListener = document.addEventListener;
      const manifest = JSON.parse(fs.readFileSync(path.join(echoDir, "manifest.json"), "utf8"));
      runtime.getManifest = () => manifest;
      let requests = 0, current = initial, finishOld, oldSignal;
      const onChange = makeEvent();
      const echoContext = vm.createContext({
        [key]: {proxy:{settings:{onChange}}, runtime:{...runtime, sendMessage(message, cb) {
          assert.strictEqual(message.type, "get_state");
          return cb ? cb(current) : Promise.resolve(current);
        }}},
        document:panel, addEventListener() {}, TextDecoder, AbortController, setTimeout, clearTimeout,
        navigator: { language: "ru-RU" },
        async fetch(url, opts) {
          requests++;
          assert.strictEqual(url, "https://ip.example.org/ip");
          assert.strictEqual(opts.credentials, "omit");
          assert.strictEqual(opts.redirect, "error");
          assert.strictEqual(opts.referrerPolicy, "no-referrer");
          assert.strictEqual(opts.cache, "no-store");
          if (requests === 2) current = {ok:true, state:{...initial.state, enabled:false}};
          const address = requests === 4 ? "2001:db8::44" : "192.0.2.55";
          if (requests === 3) {
            // Simulate an already buffered reply that ignores abort.
            oldSignal = opts.signal;
            await new Promise(resolve => { finishOld = resolve; });
          }
          const value = new TextEncoder().encode(address + "\n");
          const chunks = [{done:false, value}, {done:true}];
          return {status:200, headers:{get:() => "text/plain"},
            body:{getReader:() => ({read:async () => chunks.shift()})}};
        },
      });
      for (const file of ["contract.js", "popup.js"]) {
        vm.runInContext(fs.readFileSync(path.join(echoDir, file), "utf8"), echoContext, {filename:file});
      }
      loaded();
      await new Promise(resolve => setImmediate(resolve));
      const check = panel.getElementById("echo-check");
      const result = panel.getElementById("echo-result");
      assert.strictEqual(requests, 0);
      assert.strictEqual(check.disabled, false);
      await check.trigger("click");
      assert.ok(result.textContent.endsWith("192.0.2.55"));
      await check.trigger("click");
      assert.strictEqual(requests, 2);
      assert.ok(result.textContent.startsWith("IP не подтверждён"));

      current = initial;
      const old = check.trigger("click");
      await new Promise(resolve => setImmediate(resolve));
      assert.strictEqual(oldSignal.aborted, false);
      const group = initial.state.groups.find(g => g.id !== initial.state.activeGroupId);
      current = {ok:true, state:{...initial.state, activeGroup:group, activeGroupId:group.id}};
      onChange.emit();
      await new Promise(resolve => setImmediate(resolve));
      assert.strictEqual(oldSignal.aborted, true);
      assert.ok(panel.getElementById("endpoint-value").textContent.includes(":" + group.port));
      await check.trigger("click");
      const newest = result.textContent;
      assert.ok(newest.endsWith("2001:db8::44"));
      finishOld();
      await old;
      assert.strictEqual(result.textContent, newest);
      current = {ok:true, state:{...current.state, enabled:false, status:"disconnected"}};
      onChange.emit();
      await new Promise(resolve => setImmediate(resolve));
      assert.strictEqual(check.disabled, true);
      assert.ok(!result.textContent.includes("2001:db8::44"));
      await check.trigger("click");
      assert.strictEqual(requests, 4);
    }

    // Both packaged backgrounds must route settings messages, persist
    // review bindings and release only the matching timed configuration.
    for (const [api, mock] of [[cMock.chrome, cMock], [fMock.browser, fMock]]) {
      const {runtime, alarms} = api;
      function send(type, params = {}) {
        const message = {type, ...params}, sender = {id:runtime.id};
        if (api === cMock.chrome) {
          return new Promise(resolve => runtime.onMessage.emit(message, sender, resolve));
        }
        return runtime.onMessage.emit(message, sender)[0];
      }
      assert.strictEqual((await send("export_settings")).error, "disconnect_first");
      assert.strictEqual((await send("disable")).ok, true);
      const original = JSON.parse((await send("export_settings")).text);
      assert.ok(original.groups.every(g => !("exit_ip" in g)));
      const sites = [
        {host:"shop.example", groupId:original.groups[0].id},
        {host:"news.example", groupId:original.groups[1].id},
      ];
      const settings = {mode:"sites", durationMinutes:5, sites};
      const change = {operation:"import", rawText:JSON.stringify({...original, ...settings})};
      const {plan} = await send("preview_settings", change);
      assert.strictEqual(plan.broader, true);
      const apply = {...change, issued:plan.issued, digest:plan.digest, confirm:true};
      assert.strictEqual((await send("apply_settings", apply)).error, "confirmation_required");
      apply.confirmScope = true;
      const edited = {...apply, rawText:apply.rawText.replace("shop.example", "other.example")};
      assert.strictEqual((await send("apply_settings", edited)).error, "stale_settings");
      const applied = await send("apply_settings", apply);
      assert.strictEqual(applied.ok, true);
      assert.strictEqual(applied.state.enabled, false);
      assert.strictEqual(applied.state.canUndoSettings, true);
      assert.strictEqual((await send("export_settings")).text, change.rawText);
      const undo = await send("preview_settings", {operation:"undo"});
      const undone = await send("apply_settings", {operation:"undo", digest:undo.plan.digest,
        issued:undo.plan.issued, confirm:true, confirmScope:true});
      assert.strictEqual(undone.ok, true);
      assert.strictEqual(undone.state.canUndoSettings, false);
      assert.deepStrictEqual(JSON.parse((await send("export_settings")).text), original);

      assert.strictEqual((await send("configure", {...settings, confirm:true})).ok, true);
      const moved = sampleImport().replace("8901", "8999");
      assert.strictEqual((await send("import_groups", {rawText:moved})).error, "assigned_group_changed");
      const connected = await send("enable");
      assert.strictEqual(connected.ok, true);
      const value = mock.getProxyValue();
      const script = value.pacScript?.data || decodeURIComponent(value.autoConfigUrl.split(",")[1]);
      const route = vm.runInNewContext(script + "; FindProxyForURL");
      assert.strictEqual(route("", "SHOP.EXAMPLE."), "PROXY 127.0.0.1:8901");
      assert.strictEqual(route("", "news.example"), "SOCKS5 127.0.0.1:8902");
      assert.strictEqual(route("", "sub.shop.example"), "DIRECT");

      const expiresAt = Clock.now() + 300000;
      const name = controllerMod.SESSION_ALARM;
      assert.strictEqual(connected.state.session.expiresAt, expiresAt);
      Clock.time += 60000;
      await alarms.clear(name);
      runtime.onStartup.emit();
      await send("get_state");
      assert.strictEqual((await alarms.get(name)).scheduledTime, expiresAt);
      assert.strictEqual((await alarms.get(name)).periodInMinutes, 1);
      Clock.time = expiresAt;
      mock.setControl("controlled_by_other_extensions");
      alarms.onAlarm.emit({name});
      assert.strictEqual((await send("get_state")).state.session.expiresAt, expiresAt);
      mock.setControl("controlled_by_this_extension");
      const field = value.pacScript || value;
      const key = value.pacScript ? "data" : "autoConfigUrl";
      const saved = field[key];
      field[key] += " ";
      alarms.onAlarm.emit({name});
      assert.strictEqual((await send("get_state")).state.lastError, "proxy_state_mismatch");
      field[key] = saved;
      alarms.onAlarm.emit({name});
      await new Promise(resolve => setImmediate(resolve));
      assert.strictEqual(await alarms.get(name), undefined);
      assert.strictEqual((await send("get_state")).state.enabled, false);
    }
  }
}

runTests().then(() => console.log("Browser extension checks completed")).catch((err) => {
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

    def test_only_the_top_readme_is_allowed_and_never_packed(self):
        self.assertTrue((builder.DEFAULT_SOURCE_DIR / 'README.md').is_file())
        for bundle in builder.verify_sources().values():
            self.assertNotIn('README.md', bundle)
        with tempfile.TemporaryDirectory(prefix='pwb-ext-readme-') as folder:
            src = _copy_sources(Path(folder).resolve())
            (src / 'shared' / 'README.md').write_text('notes', encoding='utf-8')
            with self.assertRaises(builder.ExtensionBuildError) as ctx:
                builder.verify_sources(src)
            self.assertEqual(ctx.exception.code, 'unexpected_source_file')

    def test_deterministic_build_and_verify_roundtrip(self):
        with tempfile.TemporaryDirectory(prefix='pwb-ext-a-') as dir_a, \
                tempfile.TemporaryDirectory(prefix='pwb-ext-b-') as dir_b:
            res_a = builder.build_extension('all', out_dir=Path(dir_a).resolve(), unpack=True)
            res_b = builder.build_extension('all', out_dir=Path(dir_b).resolve())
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
            out_dir = Path(tmp).resolve() / 'out'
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
            root = Path(tmp).resolve()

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

            # The four pictures of the application icon are the only ones, and nothing travels inside them
            icon = (src_img / 'shared' / 'icon-16.png')
            (src_img / 'shared' / 'icon.png').unlink()
            plain = icon.read_bytes()
            self.assertEqual(set(builder.verify_sources(src_img)['chrome']) & set(builder.ICONS.values()),
                             set(builder.ICONS.values()))
            note = b'tEXtComment\0hello'
            chunk = (len(note) - 4).to_bytes(4, 'big') + note + zlib.crc32(note).to_bytes(4, 'big')
            for bad in (plain + b'more', plain[:-12] + chunk + plain[-12:], b'<svg/>', b'',
                        (src_img / 'shared' / 'icon-32.png').read_bytes()):
                icon.write_bytes(bad)
                with self.subTest(icon=bad[:8]), self.assertRaises(builder.ExtensionBuildError) as ctx:
                    builder.verify_sources(src_img)
                self.assertEqual(ctx.exception.code, 'invalid_icon')

            # Forbidden external URL or fetch in JS
            src_js = _copy_sources(root / 'js')
            c_js = src_js / 'shared' / 'contract.js'
            c_js.write_text(c_js.read_text(encoding='utf-8') + '\n// https://example.invalid\n', encoding='utf-8')
            with self.assertRaises(builder.ExtensionBuildError) as ctx:
                builder.verify_sources(src_js)
            self.assertEqual(ctx.exception.code, 'forbidden_pattern')

    def test_rejects_tampered_and_unsafe_zip_archives(self):
        with tempfile.TemporaryDirectory(prefix='pwb-ext-zip-') as tmp:
            root = Path(tmp).resolve()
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
            src = _copy_sources(Path(tmp).resolve())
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
            out_dir = Path(tmp).resolve() / 'dist'
            built = builder.build_extension('all', out_dir=out_dir, unpack=True)
            unpacked = {item['target']: item['unpacked_dir'] for item in built['artifacts']}
            env = os.environ.copy()
            env['PWB_EXT_ROOT'] = str(builder.DEFAULT_SOURCE_DIR)
            env['PWB_CHROME_UNPACKED'] = unpacked['chrome']
            env['PWB_FIREFOX_UNPACKED'] = unpacked['firefox']
            echo = builder.build_extension('all', out_dir=Path(tmp).resolve() / 'echo', unpack=True,
                                           echo_host='ip.example.org')
            for item in echo['artifacts']:
                archive = Path(item['zip'])
                self.assertFalse(builder.verify_archive(archive)['ok'])
                self.assertFalse(builder.verify_archive(archive, echo_host='other.example.org')['ok'])
                self.assertTrue(builder.verify_archive(archive, echo_host='ip.example.org')['ok'])
                env['PWB_ECHO_' + item['target'].upper()] = item['unpacked_dir']
            proc = subprocess.run(
                [node, '-'],
                input=NODE_SUITE,
                encoding='utf-8',
                env=env,
                capture_output=True,
                text=True,
                timeout=30,
                check=False,
            )
            self.assertEqual(proc.returncode, 0, f'STDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}')
            self.assertIn('Browser extension checks completed', proc.stdout)

    def test_owner_documentation_present_and_clean(self):
        doc_path = ROOT / 'docs' / 'automation/browser-extension.md'
        self.assertTrue(doc_path.is_file())
        text = doc_path.read_text(encoding='utf-8')
        self.assertIn('127.0.0.1', text)
        self.assertIn('proxy-workbench-browser-groups/1', text)
        self.assertNotIn('/Users/', text)
        self.assertNotIn('cycle121', text)


if __name__ == '__main__':
    unittest.main()
