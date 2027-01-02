// SPDX-License-Identifier: AGPL-3.0-only
(function (root, factory) {
  root.PwbFirefoxAdapter = factory(root.PwbConstants, root.PwbPac, root.PwbCountries);
})(typeof globalThis !== 'undefined' ? globalThis : this, function (PwbConstants, PwbPac, countries) {
  'use strict';

  function createAdapter() {
    let activeConfig = null;
    let proxyListenerInstalled = false;
    let restoring = null;
    const sessionKey = 'pwb_ext_route_v1';
    const tabs = new Map();
    const session = browser.storage?.session;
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
      if (state.status === 'blocked') {
        const lang = PwbConstants.matchBrowserLang(browser.i18n?.getUILanguage?.() || 'en');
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
        browser.browserAction.setBadgeText({ text });
        browser.browserAction.setBadgeBackgroundColor({ color });
        browser.browserAction.setTitle({ title });
      } catch (_) {
        // Ignore badge errors.
      }
    }

    async function ensureHealthAlarm(enable) {
      try {
        if (enable) {
          if (await browser.alarms.get(PwbConstants.HEALTH_ALARM)) return;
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

    function proxyInfo(proxy) {
      return proxy.kind === 'socks5'
        ? { type: 'socks', host: proxy.host, port: proxy.port, proxyDNS: true }
        : { type: 'http', host: proxy.host, port: proxy.port };
    }

    const blocked = { type: 'http', host: '127.0.0.1', port: 1 };

    function onProxyRequest(requestInfo) {
      if (restoring) return restoring.then(() => route(requestInfo), () => [blocked, null]);
      return route(requestInfo);
    }

    function route({ url, tabId }) {
      if (!activeConfig) return undefined;
      try {
        const decision = PwbPac.decideRoute({
          ...activeConfig, url, host: new URL(url).hostname, requestTabId: tabId,
          tabRoute: tabs.get(tabId),
          testUrl: tabId >= 0 ? '' : activeConfig.testUrl,
        });
        if (decision.action === 'direct') return { type: 'direct' };
        // A trailing null ends Firefox's chain before the prior browser proxy.
        if (decision.action !== 'proxy') return [blocked, null];
        if (decision.proxies) return [...decision.proxies.map(proxyInfo), null];
        if (activeConfig.isStranger) return [proxyInfo(activeConfig.proxy), null];
        return proxyInfo(activeConfig.proxy);
      } catch (_) {
        return [blocked, null];
      }
    }

    function installListener() {
      if (proxyListenerInstalled) return;
      browser.proxy.onRequest.addListener(onProxyRequest, { urls: ['<all_urls>'] });
      proxyListenerInstalled = true;
    }

    // A persistent background keeps tab rules in memory even before storage.session existed.
    function waitForRoute(ready) {
      if (!session) return;
      installListener();
      restoring = ready.catch(async (error) => {
        // Nothing was connected: a storage that cannot be read must not stop every page.
        if (Array.isArray((await session.get(sessionKey))[sessionKey])) throw error;
      });
      restoring.then(() => { restoring = null; }, () => {});
    }

    function tabCountries() {
      return Array.from(tabs, ([tabId, rule]) => ({ tabId, country: rule.country }));
    }

    async function saveSession(next) {
      if (session) await session.set({ [sessionKey]: Array.from(next) });
    }

    function tabBadge(tabId, text) {
      browser.browserAction?.setBadgeText?.({ tabId, text }).catch(() => {});
    }

    async function setTabCountry(tabId, rule) {
      if (!rule && !tabs.has(tabId)) return true;
      if (rule && !tabs.has(tabId) && tabs.size >= countries.MAX_TABS) return false;
      const next = new Map(tabs);
      if (rule) next.set(tabId, rule);
      else next.delete(tabId);
      await saveSession(next);
      if (rule) tabs.set(tabId, rule);
      else tabs.delete(tabId);
      tabBadge(tabId, rule?.country || null);
      return true;
    }

    function onAuthRequired(details) {
      if (!activeAuth || !details || !details.isProxy || !details.challenger) {
        return {};
      }
      const chPort = Number(details.challenger.port || 0);
      if (!PwbPac.sameHost(details.challenger.host, activeAuth.host) || chPort !== Number(activeAuth.port)) {
        return {};
      }
      const reqId = String(details.requestId || '');
      if (authAttempts.has(reqId)) {
        return { cancel: true };
      }
      authAttempts.set(reqId, 1);
      while (authAttempts.size > 512) authAttempts.delete(authAttempts.keys().next().value);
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
      if (!config.blocked && browser.permissions?.contains &&
          !await browser.permissions.contains({ origins: ['<all_urls>'] })) {
        throw new Error('host_permission');
      }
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
      try {
        installListener();
        await saveSession(tabs);
        activeConfig = { ...config, testUrl: config.testUrl || PwbConstants.DEFAULT_TEST_URL };
        restoring = null;
        await ensureHealthAlarm(true);
      } catch (err) {
        syncAuthListener(null, false);
        throw err;
      }
    }

    async function clearProxy() {
      activeConfig = null;
      restoring = null;
      syncAuthListener(null, false);
      await ensureHealthAlarm(false);
      if (proxyListenerInstalled) {
        browser.proxy.onRequest.removeListener(onProxyRequest);
        proxyListenerInstalled = false;
      }
      for (const id of tabs.keys()) tabBadge(id, null);
      tabs.clear();
      if (session) await session.remove(sessionKey);
    }

    async function isControllingProxy() {
      if (activeConfig) return proxyListenerInstalled;
      if (!session) return false;
      const saved = (await session.get(sessionKey))[sessionKey];
      if (!Array.isArray(saved) || saved.length > countries.MAX_TABS) return false;
      for (const row of saved) {
        if (!Array.isArray(row)) continue;
        const [tabId, rule] = row;
        if (!Number.isInteger(tabId) || tabId < 0 || !/^[A-Z]{2}$/.test(rule?.country)) continue;
        const valid = countries.readCache({ entries: rule.proxies, fetchedAt: 0 });
        const proxies = countries.candidates(valid?.entries || [], rule.country);
        tabs.set(tabId, { country: rule.country, proxies });
        tabBadge(tabId, rule.country);
      }
      return true;
    }

    async function setWebRtcProtected(enable) {
      const policy = browser.privacy && browser.privacy.network && browser.privacy.network.webRTCIPHandlingPolicy;
      if (!policy) return false;
      try {
        if (enable) {
          if ((await policy.get({})).value === 'proxy_only') return true;
          await policy.set({ value: 'disable_non_proxied_udp' });
          return (await policy.get({})).value === 'disable_non_proxied_udp';
        }
        await policy.clear({});
        return false;
      } catch (_) {
        return false;
      }
    }

    async function disableWebRtc(disable) {
      const peer = browser.privacy?.network?.peerConnectionEnabled;
      if (!peer) return false;
      if (!disable) {
        await peer.clear({});
        return false;
      }
      await peer.set({ value: false });
      return (await peer.get({})).value === false;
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
      waitForRoute,
      tabCountries,
      setTabCountry,
      isActiveTab: async (id) => {
        const [tab] = await browser.tabs.query({ active: true, currentWindow: true });
        return tab?.id === id && /^https?:\/\//i.test(tab.url || '');
      },
      onTabRemoved: (handler) => browser.tabs.onRemoved.addListener(handler),
      applyProxy,
      clearProxy,
      isControllingProxy,
      setWebRtcProtected,
      disableWebRtc,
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
