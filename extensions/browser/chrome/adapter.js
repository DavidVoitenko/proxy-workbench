// SPDX-License-Identifier: AGPL-3.0-only
(function (root, factory) {
  root.PwbChromeAdapter = factory(root.PwbConstants, root.PwbPac);
})(typeof globalThis !== 'undefined' ? globalThis : this, function (PwbConstants, PwbPac) {
  'use strict';

  function createAdapter() {
    let activeAuth = null;
    let authGen = 0;
    let ready = Promise.resolve();
    const attempts = new Set();
    let pending = Promise.resolve();
    const attemptKey = 'pwb_proxy_attempts';
    let authListenerInstalled = false;

    // The language of the browser. The words are those of the window of the extension.
    function titled(key) {
      try {
        const word = chrome.i18n.getMessage(key);
        return word ? `Proxy Workbench: ${word}` : 'Proxy Workbench';
      } catch (_) {
        return 'Proxy Workbench';
      }
    }

    function badgeAppearance(state) {
      if (state.status === 'connected') {
        return { text: 'ON', color: '#047857', title: titled('status_connected') };
      }
      if (state.status === 'searching') {
        return { text: '...', color: '#b45309', title: titled('searching_short') };
      }
      if (state.status === 'blocked') {
        const lang = PwbConstants.matchBrowserLang(chrome.i18n?.getUILanguage?.() || 'en');
        const text = globalThis.PwbCountryText;
        const title = text?.[lang]?.extplus_blocked || text?.en.extplus_blocked || 'STOP';
        return { text: 'STOP', color: '#b61c43', title };
      }
      if (state.status === 'failed') {
        return { text: 'X', color: '#b61c43', title: titled('status_failed') };
      }
      return { text: '', color: '#49605c', title: titled('status_off') };
    }

    function setBadge(state) {
      const { text, color, title } = badgeAppearance(state);
      try {
        chrome.action.setBadgeText({ text });
        chrome.action.setBadgeBackgroundColor({ color });
        chrome.action.setTitle({ title });
      } catch (_) {
        // Ignore badge errors in restricted contexts.
      }
    }

    function ensureHealthAlarm(enable) {
      try {
        if (enable) {
          chrome.alarms.create(PwbConstants.HEALTH_ALARM, {
            periodInMinutes: PwbConstants.HEALTH_PERIOD_MIN,
          });
        } else {
          chrome.alarms.clear(PwbConstants.HEALTH_ALARM);
        }
      } catch (_) {
        // Ignore alarm errors.
      }
    }

    async function resumeAlarm() {
      if (chrome.alarms?.get && !await chrome.alarms.get(PwbConstants.HEALTH_ALARM)) {
        ensureHealthAlarm(true);
      }
    }

    async function answerChallenge(details) {
      await ready;
      const myGen = authGen;
      const proxy = activeAuth;
      if (!proxy || PwbPac.stripBrackets(details.challenger.host) !== PwbPac.stripBrackets(proxy.host) ||
          Number(details.challenger.port) !== Number(proxy.port) || !await isControllingProxy()) return {};
      if (authGen !== myGen || proxy !== activeAuth) return { cancel: true };
      const id = String(details.requestId);
      // A repeated 407 can wake a different instance of the worker.
      const session = chrome.storage.session;
      if (session) {
        try {
          const saved = (await session.get(attemptKey))[attemptKey];
          if (authGen !== myGen || proxy !== activeAuth) return { cancel: true };
          if (Array.isArray(saved)) saved.slice(-256).forEach((value) => attempts.add(value));
        } catch (_) {
          // Restricted environments may deny session storage.
        }
      }
      if (authGen !== myGen || proxy !== activeAuth) return { cancel: true };
      if (attempts.has(id)) return { cancel: true };
      attempts.add(id);
      while (attempts.size > 256) attempts.delete(attempts.values().next().value);
      if (session) {
        try {
          await session.set({ [attemptKey]: [...attempts] });
        } catch (_) {
          // Ignore session storage write failures.
        }
      }
      if (authGen !== myGen || proxy !== activeAuth) return { cancel: true };
      return { authCredentials: { username: proxy.username, password: proxy.password || '' } };
    }

    function onAuthRequired(details, callback) {
      if (details?.isProxy !== true || !details.challenger) {
        callback({});
        return;
      }
      const result = pending.then(() => answerChallenge(details));
      pending = result.then(() => {}, () => {});
      result.then(
        (response) => { try { callback(response); } catch (_) {} },
        () => { try { callback({ cancel: true }); } catch (_) {} }
      );
    }

    function installListener() {
      const event = chrome.webRequest?.onAuthRequired;
      if (!event) return false;
      if (authListenerInstalled && event.hasListener(onAuthRequired)) return true;
      try {
        chrome.webRequest.onAuthRequired.addListener(
          onAuthRequired, { urls: ['<all_urls>'] }, ['asyncBlocking']
        );
        authListenerInstalled = true;
        return true;
      } catch (_) {
        return false;
      }
    }

    // Register synchronously so Chrome can deliver the first event after sleep.
    installListener();

    function restoreAuth(proxy, isStranger) {
      authGen += 1;
      activeAuth = !isStranger && proxy?.kind === 'http' && proxy.username ? proxy : null;
    }

    async function checkAuth(proxy) {
      if (!proxy.username && !proxy.password) return;
      let granted = false;
      try {
        granted = Boolean(
          proxy.username && proxy.kind === 'http' && installListener() &&
          await chrome.permissions.contains({
            permissions: ['webRequest', 'webRequestAuthProvider'], origins: ['<all_urls>'],
          })
        );
      } catch (_) {
        granted = false;
      }
      if (!granted) throw new Error('auth_required');
    }

    async function applyProxy(config) {
      const script = PwbPac.buildPacScript(config);
      if (!config.isStranger) await checkAuth(config.proxy);
      restoreAuth(config.proxy, config.isStranger);
      try {
        await new Promise((resolve, reject) => {
          chrome.proxy.settings.set(
            {
              value: {
                mode: 'pac_script',
                pacScript: { data: script, mandatory: true },
              },
              scope: 'regular',
            },
            () => {
              if (chrome.runtime.lastError) {
                reject(new Error(chrome.runtime.lastError.message));
              } else {
                resolve();
              }
            }
          );
        });
        if (!await isControllingProxy()) throw new Error('proxy_stopped');
      } catch (err) {
        activeAuth = null;
        authGen += 1;
        throw err;
      }
      ensureHealthAlarm(true);
    }

    async function clearProxy() {
      activeAuth = null;
      authGen += 1;
      attempts.clear();
      try {
        await chrome.storage.session?.remove?.(attemptKey);
      } catch (_) {
        // Ignore session storage errors.
      }
      ensureHealthAlarm(false);
      await new Promise((resolve) => {
        chrome.proxy.settings.clear({ scope: 'regular' }, () => resolve());
      });
    }

    async function isControllingProxy() {
      return new Promise((resolve) => {
        try {
          chrome.proxy.settings.get({ incognito: false }, (details) => {
            if (chrome.runtime.lastError || !details) {
              resolve(false);
              return;
            }
            resolve(details.levelOfControl === 'controlled_by_this_extension');
          });
        } catch (_) {
          resolve(false);
        }
      });
    }

    async function setWebRtcProtected(enable) {
      const policy = chrome.privacy && chrome.privacy.network && chrome.privacy.network.webRTCIPHandlingPolicy;
      if (!policy) return false;
      return new Promise((resolve) => {
        if (enable) {
          policy.set({ value: 'disable_non_proxied_udp', scope: 'regular' }, () => {
            if (chrome.runtime.lastError) return resolve(false);
            policy.get({ incognito: false }, (actual) => {
              resolve(!chrome.runtime.lastError && actual?.value === 'disable_non_proxied_udp');
            });
          });
        } else {
          policy.clear({ scope: 'regular' }, () => resolve(false));
        }
      });
    }

    async function storageGet(key) {
      return new Promise((resolve) => {
        chrome.storage.local.get(key, (items) => {
          if (chrome.runtime.lastError || !items) {
            resolve(null);
            return;
          }
          resolve(Object.prototype.hasOwnProperty.call(items, key) ? items[key] : null);
        });
      });
    }

    async function storageSet(key, value) {
      return new Promise((resolve, reject) => {
        chrome.storage.local.set({ [key]: value }, () => {
          if (chrome.runtime.lastError) {
            reject(new Error(chrome.runtime.lastError.message));
          } else {
            resolve();
          }
        });
      });
    }

    function onMessage(handler) {
      chrome.runtime.onMessage.addListener((message, sender, sendResponse) => {
        // Our own pages only. The popup may stand in a tab as well, a script inside of a web page may not speak.
        const api = chrome.runtime;
        if (!sender || sender.id !== api.id || (sender.tab && !String(sender.url || '').startsWith(api.getURL('')))) return false;
        return handler(message, sendResponse);
      });
    }

    function onProxyError(handler) {
      if (chrome.proxy && chrome.proxy.onProxyError) {
        chrome.proxy.onProxyError.addListener((details) => handler(details));
      }
    }

    function onAlarm(handler) {
      if (chrome.alarms && chrome.alarms.onAlarm) {
        chrome.alarms.onAlarm.addListener((alarm) => {
          if (alarm && alarm.name) handler(alarm.name);
        });
      }
    }

    return {
      supportsAuthPermission: true,
      waitForAuth: (promise) => { ready = promise; },
      restoreAuth,
      applyProxy,
      clearProxy,
      isControllingProxy,
      setWebRtcProtected,
      setBadge,
      resumeAlarm,
      storageGet,
      storageSet,
      onMessage,
      onProxyError,
      onAlarm,
    };
  }

  return { createAdapter };
});
