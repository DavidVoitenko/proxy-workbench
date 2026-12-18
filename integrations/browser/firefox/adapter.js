(function (root, factory) {
  const api = factory();
  if (typeof module === "object" && module && module.exports) {
    module.exports = api;
  }
  if (root) {
    root.PWBFirefoxAdapter = api;
  }
})(typeof globalThis !== "undefined" ? globalThis : self, function () {
  "use strict";

  function createFirefoxAdapter(browserApi) {
    const settings = browserApi.proxy.settings;
    const inlinePolicy = script => "data:application/x-ns-proxy-autoconfig," + encodeURIComponent(script);

    async function getControlState() {
      try {
        if (!await browserApi.extension.isAllowedIncognitoAccess()) {
          return "private_access_required";
        }
        const { levelOfControl } = await settings.get({});
        switch (levelOfControl) {
          case "controlled_by_other_extensions": return "controlled_by_other";
          case "controllable_by_this_extension": return "controllable";
          case "controlled_by_this_extension": return "controlled_by_self";
          default: return "policy_blocked";
        }
      } catch (_err) {
        return "policy_blocked";
      }
    }

    return {
      getControlState,

      async matchesProxy(group, script) {
        const { value, levelOfControl } = await settings.get({});
        if (script) {
          return levelOfControl === "controlled_by_this_extension" && value?.proxyType === "autoConfig" &&
            value.autoConfigUrl === inlinePolicy(script);
        }
        const endpoint = "127.0.0.1:" + group.port;
        if (levelOfControl !== "controlled_by_this_extension" || value?.proxyType !== "manual") {
          return false;
        }
        if (group.scheme === "socks5") {
          return value.socks === endpoint && value.socksVersion === 5 && !value.http && !value.ssl;
        }
        return value.http === endpoint && value.ssl === endpoint;
      },

      async enableProxy(group, script) {
        if (group?.host !== "127.0.0.1" || !Number.isInteger(group.port) ||
            group.port < 1 || group.port > 65535 || !["http", "socks5"].includes(group.scheme)) {
          return { ok: false, error: "invalid_group" };
        }
        const control = await getControlState();
        if (control !== "controllable") {
          return { ok: false, error: control };
        }
        const endpoint = "127.0.0.1:" + group.port;
        const value = { proxyType: "manual", passthrough: "localhost, 127.0.0.1, [::1]" };
        if (group.scheme === "socks5") {
          Object.assign(value, { socks: endpoint, socksVersion: 5, proxyDNS: true });
        } else {
          Object.assign(value, { http: endpoint, ssl: endpoint });
        }
        try {
          const config = script ? {proxyType:"autoConfig", autoConfigUrl:inlinePolicy(script)} : value;
          if (await settings.set({ value:config }) !== false) return { ok: true };
        } catch (_err) {
          // Browser errors may include configuration details. Only return a stable code.
        }
        return { ok: false, error: "proxy_apply_failed" };
      },

      async disableProxy(expected, script) {
        const control = await getControlState();
        if (control !== "controlled_by_self") {
          return { ok: false, error: control };
        }
        try {
          if (expected && !await this.matchesProxy(expected, script)) {
            return { ok: false, error: "proxy_state_mismatch" };
          }
          if (await settings.clear({}) !== false) return { ok: true };
        } catch (_err) {
          // Keep the connection visible until the user can release it.
        }
        return { ok: false, error: "proxy_clear_failed" };
      },

      async scheduleEnd(name, when) {
        await browserApi.alarms.create(name, { when, periodInMinutes: 1 });
        const alarm = await browserApi.alarms.get(name);
        if (!alarm || alarm.name !== name || !Number.isFinite(alarm.scheduledTime)) {
          throw new Error("alarm_unavailable");
        }
      },

      async cancelEnd(name) {
        await browserApi.alarms.clear(name);
      },

      loadState: async function (key) {
        const res = await browserApi.storage.local.get(key);
        return res ? res[key] : undefined;
      },

      saveState: async function (key, value) {
        const payload = {};
        payload[key] = value;
        await browserApi.storage.local.set(payload);
      },

      setBadge: async function (view) {
        const actionApi = browserApi.browserAction || browserApi.action;
        if (!actionApi || typeof actionApi.setBadgeText !== "function") {
          return;
        }
        let text = "";
        let color = "#475569";
        if (view.status === "connected") {
          text = view.activeGroup && view.activeGroup.country ? view.activeGroup.country : "ON";
          color = "#15803d";
        } else if (view.status === "error") {
          text = "ERR";
          color = "#b91c1c";
        } else if (view.status === "policy_blocked" || view.status === "controlled_by_other") {
          text = "LOCK";
          color = "#b45309";
        }
        await actionApi.setBadgeText({ text: text });
        if (typeof actionApi.setBadgeBackgroundColor === "function") {
          await actionApi.setBadgeBackgroundColor({ color: color });
        }
      },
    };
  }

  return Object.freeze({
    createFirefoxAdapter: createFirefoxAdapter,
  });
});
