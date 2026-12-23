// SPDX-License-Identifier: AGPL-3.0-only
(function (root, factory) {
  root.PwbChromeAdapter = factory(root.PwbConstants, root.PwbPac);
})(typeof globalThis !== 'undefined' ? globalThis : this, function (PwbConstants, PwbPac) {
  'use strict';

  function createAdapter() {
    let activeAuth = null;
    let authAttempts = new Map();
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

    function onAuthRequired(details, callback) {
      if (!activeAuth || !details || !details.isProxy || !details.challenger) {
        callback({});
        return;
      }
      const chHost = String(details.challenger.host || '').toLowerCase();
      const chPort = Number(details.challenger.port || 0);
      if (chHost !== activeAuth.host.toLowerCase() || chPort !== Number(activeAuth.port)) {
        callback({});
        return;
      }
      const reqId = String(details.requestId || '');
      const count = authAttempts.get(reqId) || 0;
      if (count >= 2) {
        authAttempts.delete(reqId);
        callback({ cancel: true });
        return;
      }
      authAttempts.set(reqId, count + 1);
      callback({
        authCredentials: {
          username: activeAuth.username,
          password: activeAuth.password,
        },
      });
    }

    function syncAuthListener(proxy, isStranger) {
      const needsAuth = Boolean(
        !isStranger &&
        proxy &&
        proxy.username &&
        typeof chrome.webRequest === 'object' &&
        chrome.webRequest &&
        chrome.webRequest.onAuthRequired
      );

      if (needsAuth) {
        activeAuth = {
          host: proxy.host,
          port: proxy.port,
          username: proxy.username,
          password: proxy.password || '',
        };
        authAttempts = new Map();
        if (!authListenerInstalled) {
          try {
            chrome.webRequest.onAuthRequired.addListener(
              onAuthRequired,
              { urls: ['<all_urls>'] },
              ['asyncBlocking']
            );
            authListenerInstalled = true;
          } catch (_) {
            // Optional permission may not be granted yet.
          }
        }
      } else {
        activeAuth = null;
        authAttempts = new Map();
        if (authListenerInstalled && chrome.webRequest && chrome.webRequest.onAuthRequired) {
          try {
            chrome.webRequest.onAuthRequired.removeListener(onAuthRequired);
          } catch (_) {
            // Ignore remove errors.
          }
          authListenerInstalled = false;
        }
      }
    }

    async function applyProxy(config) {
      const script = PwbPac.buildPacScript(config);
      syncAuthListener(config.proxy, config.isStranger);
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
      ensureHealthAlarm(true);
    }

    async function clearProxy() {
      syncAuthListener(null, false);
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
            resolve(!chrome.runtime.lastError);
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

    async function requestAuthPermission() {
      if (!chrome.permissions || typeof chrome.permissions.request !== 'function') {
        return false;
      }
      return new Promise((resolve) => {
        chrome.permissions.request(
          {
            permissions: ['webRequest', 'webRequestAuthProvider'],
            origins: ['<all_urls>'],
          },
          (granted) => resolve(Boolean(granted))
        );
      });
    }

    return {
      supportsAuthPermission: true,
      applyProxy,
      clearProxy,
      isControllingProxy,
      setWebRtcProtected,
      setBadge,
      storageGet,
      storageSet,
      onMessage,
      onProxyError,
      onAlarm,
      requestAuthPermission,
    };
  }

  return { createAdapter };
});
