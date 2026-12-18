(function (root, factory) {
  const api = factory();
  if (typeof module === "object" && module && module.exports) {
    module.exports = api;
  }
  if (root) {
    root.PWBChromeAdapter = api;
  }
})(typeof globalThis !== "undefined" ? globalThis : self, function () {
  "use strict";

  function mapLevelOfControl(level) {
    if (level === "not_controllable") {
      return "policy_blocked";
    }
    if (level === "controlled_by_other_extensions") {
      return "controlled_by_other";
    }
    if (level === "controlled_by_this_extension") {
      return "controlled_by_self";
    }
    if (level === "controllable_by_this_extension") {
      return "controllable";
    }
    return "policy_blocked";
  }

  function callChrome(chromeApi, fn, arg) {
    return new Promise(function (resolve, reject) {
      let settled = false;
      function done(err, result) {
        if (settled) {
          return;
        }
        settled = true;
        if (err) {
          reject(err);
        } else {
          resolve(result);
        }
      }
      try {
        const ret =
          arg !== undefined
            ? fn(arg, function (res) {
                const lastErr =
                  chromeApi &&
                  chromeApi.runtime &&
                  chromeApi.runtime.lastError
                    ? chromeApi.runtime.lastError
                    : null;
                if (lastErr) {
                  done(new Error(lastErr.message || "chrome_runtime_error"));
                } else {
                  done(null, res);
                }
              })
            : fn(function (res) {
                const lastErr =
                  chromeApi &&
                  chromeApi.runtime &&
                  chromeApi.runtime.lastError
                    ? chromeApi.runtime.lastError
                    : null;
                if (lastErr) {
                  done(new Error(lastErr.message || "chrome_runtime_error"));
                } else {
                  done(null, res);
                }
              });
        if (ret && typeof ret.then === "function") {
          ret.then(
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
  }

  function createChromeAdapter(chromeApi) {
    if (!chromeApi || !chromeApi.proxy || !chromeApi.proxy.settings || !chromeApi.storage || !chromeApi.storage.local) {
      throw new Error("Chrome proxy and storage.local APIs are required");
    }

    function getProxyDetails() {
      return callChrome(chromeApi, function (arg, cb) {
        return chromeApi.proxy.settings.get(arg, cb);
      }, { incognito: false });
    }

    return {
      async getControlState() {
        try {
          const details = await getProxyDetails();
          return mapLevelOfControl(details && details.levelOfControl);
        } catch (_err) {
          return "policy_blocked";
        }
      },

      async matchesProxy(group, script) {
        const { value, levelOfControl } = await getProxyDetails();
        if (script) {
          return levelOfControl === "controlled_by_this_extension" && value?.mode === "pac_script" &&
            value.pacScript?.data === script && value.pacScript.mandatory !== false;
        }
        const endpoint = value?.rules?.singleProxy;
        return levelOfControl === "controlled_by_this_extension" && value?.mode === "fixed_servers" &&
          endpoint?.host === "127.0.0.1" && endpoint.port === group.port &&
          (endpoint.scheme || "http") === group.scheme;
      },

      enableProxy: async function (group, script) {
        if (
          !group ||
          group.host !== "127.0.0.1" ||
          typeof group.port !== "number" ||
          !Number.isInteger(group.port) ||
          group.port < 1 ||
          group.port > 65535 ||
          (group.scheme !== "http" && group.scheme !== "socks5")
        ) {
          return { ok: false, error: "invalid_group" };
        }

        const current = await this.getControlState();
        if (current !== "controllable") {
          return { ok: false, error: current };
        }

        const config = script ? {mode:"pac_script", pacScript:{data:script, mandatory:true}} : {
          mode: "fixed_servers",
          rules: {
            singleProxy: {
              scheme: group.scheme,
              host: "127.0.0.1",
              port: group.port,
            },
            bypassList: ["127.0.0.1", "localhost", "::1", "<local>"],
          },
        };

        try {
          await callChrome(chromeApi, function (arg, cb) {
            return chromeApi.proxy.settings.set(arg, cb);
          }, { value: config, scope: "regular" });
          return { ok: true };
        } catch (_err) {
          return { ok: false, error: "proxy_apply_failed" };
        }
      },

      disableProxy: async function (expected, script) {
        const current = await this.getControlState();
        if (current !== "controlled_by_self") {
          return { ok: false, error: current };
        }
        try {
          if (expected && !await this.matchesProxy(expected, script)) {
            return { ok: false, error: "proxy_state_mismatch" };
          }
          await callChrome(chromeApi, function (arg, cb) {
            return chromeApi.proxy.settings.clear(arg, cb);
          }, { scope: "regular" });
          return { ok: true };
        } catch (_err) {
          return { ok: false, error: "proxy_clear_failed" };
        }
      },

      async scheduleEnd(name, when) {
        const alarms = chromeApi.alarms;
        // create() returned void on earlier MV3 builds. Read back the
        // registered alarm before making the browser override active.
        await alarms.create(name, { when, periodInMinutes: 1 });
        const alarm = await callChrome(chromeApi, alarms.get.bind(alarms), name);
        if (!alarm || alarm.name !== name || !Number.isFinite(alarm.scheduledTime)) {
          throw new Error("alarm_unavailable");
        }
      },

      async cancelEnd(name) {
        const alarms = chromeApi.alarms;
        await callChrome(chromeApi, alarms.clear.bind(alarms), name);
      },

      loadState: async function (key) {
        const res = await callChrome(chromeApi, function (arg, cb) {
          return chromeApi.storage.local.get(arg, cb);
        }, key);
        return res ? res[key] : undefined;
      },

      saveState: async function (key, value) {
        const payload = {};
        payload[key] = value;
        await callChrome(chromeApi, function (arg, cb) {
          return chromeApi.storage.local.set(arg, cb);
        }, payload);
      },

      setBadge: async function (view) {
        const actionApi = chromeApi.action || chromeApi.browserAction;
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
        await callChrome(chromeApi, function (arg, cb) {
          return actionApi.setBadgeText(arg, cb);
        }, { text: text });
        if (typeof actionApi.setBadgeBackgroundColor === "function") {
          await callChrome(chromeApi, function (arg, cb) {
            return actionApi.setBadgeBackgroundColor(arg, cb);
          }, { color: color });
        }
      },
    };
  }

  return Object.freeze({
    mapLevelOfControl: mapLevelOfControl,
    createChromeAdapter: createChromeAdapter,
  });
});
