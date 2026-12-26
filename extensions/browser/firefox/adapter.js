// SPDX-License-Identifier: AGPL-3.0-only
(function (root, factory) {
  root.PwbFirefoxAdapter = factory(root.PwbConstants, root.PwbPac);
})(typeof globalThis !== 'undefined' ? globalThis : this, function (PwbConstants, PwbPac) {
  'use strict';

  function createAdapter() {
    let activeConfig = null;
    let proxyListenerInstalled = false;
    let activeAuth = null;
    let authAttempts = new Map();
    let authListenerInstalled = false;

    // The language of the browser. The words are those of the window of the extension.
    function titled(key) {
      try {
        const word = browser.i18n.getMessage(key);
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
        browser.browserAction.setBadgeText({ text });
        browser.browserAction.setBadgeBackgroundColor({ color });
        browser.browserAction.setTitle({ title });
      } catch (_) {
        // Ignore badge errors.
      }
    }

    function ensureHealthAlarm(enable) {
      try {
        if (enable) {
          browser.alarms.create(PwbConstants.HEALTH_ALARM, {
            periodInMinutes: PwbConstants.HEALTH_PERIOD_MIN,
          });
        } else {
          browser.alarms.clear(PwbConstants.HEALTH_ALARM);
        }
      } catch (_) {
        // Ignore alarm errors.
      }
    }

    function onProxyRequest(requestInfo) {
      if (!activeConfig || !activeConfig.proxy) {
        return { type: 'direct' };
      }
      let host = '';
      try {
        host = new URL(requestInfo.url).hostname;
      } catch (_) {
        return { type: 'direct' };
      }
      const decision = PwbPac.decideRoute({
        url: requestInfo.url,
        host,
        proxy: activeConfig.proxy,
        isStranger: activeConfig.isStranger,
        mode: activeConfig.mode,
        tabId: activeConfig.tabId,
        requestTabId: requestInfo.tabId,
        sites: activeConfig.sites,
        bypass: activeConfig.bypass,
        testUrl: requestInfo.tabId >= 0 ? '' : activeConfig.testUrl,
      });
      if (decision.action === 'direct') {
        return { type: 'direct' };
      }
      if (decision.action === 'block_http') {
        // proxy.onRequest takes ProxyInfo, not a blocking webRequest response.
        return { type: 'http', host: '127.0.0.1', port: 1 };
      }
      if (activeConfig.proxy.kind === 'socks5') {
        return {
          type: 'socks',
          host: activeConfig.proxy.host,
          port: Number(activeConfig.proxy.port),
          proxyDNS: true,
        };
      }
      return {
        type: 'http',
        host: activeConfig.proxy.host,
        port: Number(activeConfig.proxy.port),
      };
    }

    function onAuthRequired(details) {
      if (!activeAuth || !details || !details.isProxy || !details.challenger) {
        return {};
      }
      const chHost = PwbPac.stripBrackets(details.challenger.host);
      const chPort = Number(details.challenger.port || 0);
      if (chHost !== PwbPac.stripBrackets(activeAuth.host) || chPort !== Number(activeAuth.port)) {
        return {};
      }
      const reqId = String(details.requestId || '');
      const count = authAttempts.get(reqId) || 0;
      if (count || authAttempts.size >= 512) {
        return { cancel: true };
      }
      authAttempts.set(reqId, 1);
      return {
        authCredentials: {
          username: activeAuth.username,
          password: activeAuth.password,
        },
      };
    }

    function forgetRequest(details) {
      if (!details || details.requestId == null) return;
      authAttempts.delete(String(details.requestId));
    }

    function removeAuthListeners() {
      if (!browser.webRequest || !browser.webRequest.onAuthRequired) return;
      try { browser.webRequest.onAuthRequired.removeListener(onAuthRequired); } catch (_) {}
      try { browser.webRequest.onCompleted?.removeListener?.(forgetRequest); } catch (_) {}
      try { browser.webRequest.onErrorOccurred?.removeListener?.(forgetRequest); } catch (_) {}
      authListenerInstalled = false;
    }

    function syncAuthListener(proxy, isStranger) {
      const needsAuth = Boolean(
        !isStranger &&
        proxy &&
        proxy.username &&
        typeof browser.webRequest === 'object' &&
        browser.webRequest &&
        browser.webRequest.onAuthRequired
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
            browser.webRequest.onAuthRequired.addListener(
              onAuthRequired,
              { urls: ['<all_urls>'] },
              ['blocking']
            );
            browser.webRequest.onCompleted.addListener(forgetRequest, { urls: ['<all_urls>'] });
            browser.webRequest.onErrorOccurred.addListener(forgetRequest, { urls: ['<all_urls>'] });
            authListenerInstalled = true;
          } catch (_) {
            removeAuthListeners();
            activeAuth = null;
            return false;
          }
        }
        return true;
      }
      activeAuth = null;
      authAttempts = new Map();
      if (authListenerInstalled) {
        removeAuthListeners();
      }
      return true;
    }

    async function applyProxy(config) {
      const needsAuth = !config.isStranger && Boolean(config.proxy.username || config.proxy.password);
      if (needsAuth) {
        if (!config.proxy.username || config.proxy.kind !== 'http' || !browser.webRequest?.onAuthRequired) {
          throw new Error('auth_required');
        }
        if (typeof browser.permissions?.contains === 'function') {
          let granted = false;
          try {
            granted = Boolean(await browser.permissions.contains({
              permissions: ['webRequest', 'webRequestBlocking'],
              origins: ['<all_urls>'],
            }));
          } catch (_) {
            granted = false;
          }
          if (!granted) throw new Error('auth_required');
        }
      }
      if (!syncAuthListener(config.proxy, config.isStranger) && needsAuth) {
        throw new Error('auth_required');
      }
      activeConfig = {
        proxy: config.proxy,
        isStranger: Boolean(config.isStranger),
        mode: config.mode,
        tabId: config.tabId,
        sites: Array.isArray(config.sites) ? config.sites : [],
        bypass: Array.isArray(config.bypass) ? config.bypass : [],
        testUrl: config.testUrl || PwbConstants.DEFAULT_TEST_URL,
      };
      if (!proxyListenerInstalled) {
        try {
          browser.proxy.onRequest.addListener(onProxyRequest, { urls: ['<all_urls>'] });
          proxyListenerInstalled = true;
        } catch (err) {
          activeConfig = null;
          syncAuthListener(null, false);
          throw err;
        }
      }
      ensureHealthAlarm(true);
    }

    async function clearProxy() {
      activeConfig = null;
      syncAuthListener(null, false);
      ensureHealthAlarm(false);
      if (proxyListenerInstalled) {
        try {
          browser.proxy.onRequest.removeListener(onProxyRequest);
        } catch (_) {
          // Ignore remove errors.
        }
        proxyListenerInstalled = false;
      }
    }

    async function isControllingProxy() {
      return Boolean(activeConfig && proxyListenerInstalled);
    }

    async function setWebRtcProtected(enable) {
      const policy = browser.privacy && browser.privacy.network && browser.privacy.network.webRTCIPHandlingPolicy;
      if (!policy) return false;
      try {
        if (enable) {
          await policy.set({ value: 'disable_non_proxied_udp' });
          return (await policy.get({})).value === 'disable_non_proxied_udp';
        }
        await policy.clear({});
        return false;
      } catch (_) {
        return false;
      }
    }

    async function storageGet(key) {
      const items = await browser.storage.local.get(key);
      return items && Object.prototype.hasOwnProperty.call(items, key) ? items[key] : null;
    }

    async function storageSet(key, value) {
      await browser.storage.local.set({ [key]: value });
    }

    function onMessage(handler) {
      browser.runtime.onMessage.addListener((message, sender, sendResponse) => {
        // Our own pages only. The popup may stand in a tab as well, a script inside of a web page may not speak.
        const api = browser.runtime;
        if (!sender || sender.id !== api.id || (sender.tab && !String(sender.url || '').startsWith(api.getURL('')))) return false;
        return handler(message, sendResponse);
      });
    }

    function onProxyError(handler) {
      if (browser.proxy && browser.proxy.onError) {
        browser.proxy.onError.addListener((error) => handler(error));
      }
    }

    function onAlarm(handler) {
      if (browser.alarms && browser.alarms.onAlarm) {
        browser.alarms.onAlarm.addListener((alarm) => {
          if (alarm && alarm.name) handler(alarm.name);
        });
      }
    }

    return {
      supportsAuthPermission: true,
      isActiveTab: async (id) => {
        const [tab] = await browser.tabs.query({ active: true, currentWindow: true });
        return tab?.id === id && /^https?:\/\//i.test(tab.url || '');
      },
      onTabRemoved: (handler) => browser.tabs.onRemoved.addListener(handler),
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
    };
  }

  return { createAdapter };
});
