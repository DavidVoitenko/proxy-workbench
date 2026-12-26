// SPDX-License-Identifier: AGPL-3.0-only
(function (root, factory) {
  const mod = factory(
    root.PwbConstants,
    root.PwbList,
    root.PwbPac,
    root.PwbMachine
  );
  root.PwbRuntime = mod;
})(typeof globalThis !== 'undefined' ? globalThis : this, function (
  PwbConstants,
  PwbList,
  PwbPac,
  PwbMachine
) {
  'use strict';

  function isSafeTestUrl(rawUrl) {
    try {
      const parsed = new URL(rawUrl);
      if (parsed.protocol !== 'http:' && parsed.protocol !== 'https:') return false;
      const host = parsed.hostname.toLowerCase();
      return host === '127.0.0.1' || host === 'localhost' || host.endsWith('.test');
    } catch (_) {
      return false;
    }
  }

  function sanitizeTestOverride(raw) {
    if (!raw || typeof raw !== 'object') return null;
    const listUrls = Array.isArray(raw.listUrls) ? raw.listUrls.filter(isSafeTestUrl) : [];
    const metaUrls = Array.isArray(raw.metaUrls) ? raw.metaUrls.filter(isSafeTestUrl) : [];
    const testUrl = typeof raw.testUrl === 'string' && isSafeTestUrl(raw.testUrl) ? raw.testUrl : null;
    if (
      Array.isArray(raw.listUrls) && raw.listUrls.length !== listUrls.length
    ) {
      return null;
    }
    if (
      Array.isArray(raw.metaUrls) && raw.metaUrls.length !== metaUrls.length
    ) {
      return null;
    }
    if (raw.testUrl && !testUrl) return null;
    if (!listUrls.length && !metaUrls.length && !testUrl) return null;
    return {
      listUrls: listUrls.length ? listUrls : null,
      metaUrls: metaUrls.length ? metaUrls : null,
      testUrl: testUrl || PwbConstants.DEFAULT_TEST_URL,
      allowPrivate: Boolean(raw.allowPrivate),
    };
  }

  function sanitizeSettings(raw) {
    const base = PwbConstants.cloneDefaultSettings();
    if (!raw || typeof raw !== 'object') return base;
    if (raw.source === 'free' || raw.source === 'own' || raw.source === 'gateway') {
      base.source = raw.source;
    }
    if (typeof raw.country === 'string') {
      const c = raw.country.trim();
      if (c.toLowerCase() === 'auto' || /^[A-Za-z]{2}$/.test(c)) {
        base.country = c.toLowerCase() === 'auto' ? 'auto' : c.toUpperCase();
      }
    }
    if (raw.mode === 'all' || raw.mode === 'sites') base.mode = raw.mode;
    if (Array.isArray(raw.presets)) {
      const allowed = new Set(PwbConstants.SITE_PRESETS.map((p) => p.id));
      base.presets = Array.from(new Set(raw.presets.filter((id) => allowed.has(id))));
    }
    if (Array.isArray(raw.customSites)) {
      base.customSites = PwbList.parseDomainList(raw.customSites.join('\n'));
    } else if (typeof raw.customSites === 'string') {
      base.customSites = PwbList.parseDomainList(raw.customSites);
    }
    if (Array.isArray(raw.bypass)) {
      base.bypass = PwbList.parseDomainList(raw.bypass.join('\n'));
    } else if (typeof raw.bypass === 'string') {
      base.bypass = PwbList.parseDomainList(raw.bypass);
    }
    if (raw.ownProxy && typeof raw.ownProxy === 'object') {
      const portNum = PwbList.validPort(raw.ownProxy.port) || 8080;
      const scheme = String(raw.ownProxy.scheme || 'http').toLowerCase() === 'socks5' ? 'socks5' : 'http';
      base.ownProxy = {
        scheme,
        host: typeof raw.ownProxy.host === 'string' ? raw.ownProxy.host.trim() : '',
        port: portNum,
        username: typeof raw.ownProxy.username === 'string' ? raw.ownProxy.username : '',
        password: typeof raw.ownProxy.password === 'string' ? raw.ownProxy.password : '',
      };
    }
    if (raw.gateway && typeof raw.gateway === 'object') {
      const portNum = PwbList.validPort(raw.gateway.port) || PwbConstants.LOCAL_GATEWAY_DEFAULT.port;
      const scheme = String(raw.gateway.scheme || 'http').toLowerCase() === 'socks5' ? 'socks5' : 'http';
      const host = typeof raw.gateway.host === 'string' && raw.gateway.host.trim()
        ? raw.gateway.host.trim()
        : PwbConstants.LOCAL_GATEWAY_DEFAULT.host;
      base.gateway = { scheme, host, port: portNum };
    }
    base.protectWebRTC = raw.protectWebRTC !== false;
    base.consentAccepted = raw.consentAccepted === true;
    if (raw.theme === 'auto' || raw.theme === 'dark' || raw.theme === 'light') {
      base.theme = raw.theme;
    }
    base.lang = PwbConstants.normalizeLangPref(raw.lang);
    return base;
  }

  async function fetchTextWithTimeout(url, timeoutMs) {
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), timeoutMs);
    try {
      const response = await fetch(url, {
        method: 'GET',
        cache: 'no-store',
        credentials: 'omit',
        redirect: 'follow',
        signal: controller.signal,
      });
      if (!response.ok) throw new Error(`http_${response.status}`);
      const contentLength = response.headers && typeof response.headers.get === 'function'
        ? response.headers.get('content-length')
        : null;
      if (contentLength !== null && /^\d+$/.test(String(contentLength).trim())) {
        if (Number(contentLength) > PwbConstants.MAX_LIST_BYTES) {
          controller.abort();
          throw new Error('list_too_large');
        }
      }
      if (response.body && typeof response.body.getReader === 'function') {
        const reader = response.body.getReader();
        const decoder = new TextDecoder('utf-8');
        let totalBytes = 0;
        let text = '';
        while (true) {
          const step = await reader.read();
          if (step.done) break;
          const value = step.value;
          if (!value) continue;
          totalBytes += value.byteLength;
          if (totalBytes > PwbConstants.MAX_LIST_BYTES) {
            controller.abort();
            await reader.cancel().catch(() => {});
            throw new Error('list_too_large');
          }
          text += decoder.decode(value, { stream: true });
        }
        text += decoder.decode();
        return text;
      }
      const text = await response.text();
      if (text.length > PwbConstants.MAX_LIST_BYTES) throw new Error('list_too_large');
      return text;
    } finally {
      clearTimeout(timer);
    }
  }

  async function fetchFirstMirror(urls, parseFn) {
    let lastError = null;
    for (const url of urls) {
      try {
        const text = await fetchTextWithTimeout(url, PwbConstants.FETCH_TIMEOUT_MS);
        const parsed = parseFn(text);
        if (parsed !== null) return parsed;
      } catch (err) {
        lastError = err;
      }
    }
    throw lastError || new Error('mirrors_unavailable');
  }

  function start(adapter) {
    let settings = PwbConstants.cloneDefaultSettings();
    let testOverride = null;
    let initPromise = null;

    async function readOverride() {
      const raw = await adapter.storageGet(PwbConstants.STORAGE_KEYS.TEST_OVERRIDE);
      testOverride = sanitizeTestOverride(raw);
      return testOverride;
    }

    async function getTestUrl() {
      const ov = testOverride || await readOverride();
      return ov && ov.testUrl ? ov.testUrl : PwbConstants.DEFAULT_TEST_URL;
    }

    async function loadList(forceRefresh) {
      const ov = await readOverride();
      const cacheKey = PwbConstants.STORAGE_KEYS.LIST_CACHE;
      if (!forceRefresh && !ov) {
        const cached = await adapter.storageGet(cacheKey);
        if (
          cached &&
          Array.isArray(cached.entries) &&
          cached.entries.length > 0 &&
          typeof cached.fetchedAt === 'number' &&
          Date.now() - cached.fetchedAt < PwbConstants.LIST_CACHE_MS
        ) {
          return { entries: cached.entries, metadata: cached.metadata || PwbList.parseMetadata(null) };
        }
      }

      const listUrls = ov && ov.listUrls ? ov.listUrls : PwbConstants.PROXY_LIST_URLS;
      const metaUrls = ov && ov.metaUrls ? ov.metaUrls : PwbConstants.METADATA_URLS;
      const allowPrivate = Boolean(ov && ov.allowPrivate);

      let metadata = PwbList.parseMetadata(null);
      try {
        metadata = await fetchFirstMirror(metaUrls, (text) => {
          const parsed = JSON.parse(text);
          return PwbList.parseMetadata(parsed);
        });
      } catch (_) {
        // Metadata is helpful for country counts, list can still be used without it.
      }

      const entries = await fetchFirstMirror(listUrls, (text) => {
        const rows = PwbList.parseProxyList(text, metadata, { allowPrivate });
        return rows.length > 0 ? rows : null;
      });

      const payload = {
        entries,
        metadata,
        fetchedAt: Date.now(),
      };
      if (!ov) {
        await adapter.storageSet(cacheKey, payload);
      }
      return payload;
    }

    // A late settings read or permission check must not put a proxy back after disconnect.
    let changes = Promise.resolve();
    function changeProxy(operation) {
      const result = changes.then(operation);
      changes = result.catch(() => {});
      return result;
    }

    // Serialize privacy policy updates so a late enable cannot outlive disconnect.
    let rtcChanges = Promise.resolve();
    function changeRtc(operation) {
      const result = rtcChanges.then(operation);
      rtcChanges = result.catch(() => {});
      return result;
    }

    let connectBusy = false;
    let connectSeq = 0;
    let pendingTab = null;
    let healthCheck = null;

    function disconnectNow() {
      connectSeq += 1;
      return machine.disconnect();
    }

    function persistState(nextState) {
      if (nextState.status !== 'connected') healthCheck?.abort();
      adapter.storageSet(PwbConstants.STORAGE_KEYS.STATE, nextState).catch(() => {});
    }

    const machine = PwbMachine.createMachine({
      timeoutMs: PwbConstants.PROBE_TIMEOUT_MS,
      onState: persistState,
      setBadge: (st) => adapter.setBadge(st),
      loadList,
      applyProxy: (cfg) => changeProxy(async () => {
        const testUrl = await getTestUrl();
        await adapter.applyProxy({ ...cfg, testUrl });
      }),
      clearProxy: () => {
        healthCheck?.abort();
        return changeProxy(() => adapter.clearProxy());
      },
      setWebRtcProtected: (enable) => changeRtc(() => adapter.setWebRtcProtected(enable)),
      probe: async (_candidate, signal) => {
        const testUrl = await getTestUrl();
        const response = await fetch(testUrl, {
          method: 'GET',
          cache: 'no-store',
          credentials: 'omit',
          redirect: 'error',
          signal,
        });
        return response.status === 204 || response.ok;
      },
    });

    async function ensureInit() {
      if (!initPromise) {
        initPromise = (async () => {
          await readOverride();
          const savedSettings = await adapter.storageGet(PwbConstants.STORAGE_KEYS.SETTINGS);
          settings = sanitizeSettings(savedSettings);
          // setMetadata emits a state. Restore before it can overwrite a live connection.
          const savedState = await adapter.storageGet(PwbConstants.STORAGE_KEYS.STATE);
          const ownsProxy = await adapter.isControllingProxy();
          if (savedState && savedState.status === 'connected' && ownsProxy) {
            machine.restore(savedState, settings);
            if (savedState.source === 'own') adapter.restoreAuth?.(savedState.currentProxy, savedState.isStranger);
            adapter.setBadge(machine.getState());
          } else {
            await machine.disconnect();
          }
          const cachedList = await adapter.storageGet(PwbConstants.STORAGE_KEYS.LIST_CACHE);
          if (cachedList && cachedList.metadata && Array.isArray(cachedList.entries)) {
            machine.setMetadata(cachedList.metadata, cachedList.entries.length);
          }
        })();
      }
      return initPromise;
    }

    function publicSnapshot() {
      const state = machine.getState();
      if (state.currentProxy) {
        state.currentProxy = { ...state.currentProxy };
        delete state.currentProxy.password;
        delete state.currentProxy.username;
      }
      return {
        state,
        settings: {
          ...settings,
          presets: [...settings.presets],
          customSites: [...settings.customSites],
          bypass: [...settings.bypass],
          ownProxy: { ...settings.ownProxy },
          gateway: { ...settings.gateway },
        },
        supportsAuthPermission: Boolean(adapter.supportsAuthPermission),
      };
    }

    async function handleMessage(msg) {
      await ensureInit();
      const action = msg && typeof msg.action === 'string' ? msg.action : 'getState';
      if (action === 'getState') {
        return publicSnapshot();
      }
      if (action === 'changeWebRTC') {
        if (typeof msg.enable !== 'boolean') throw new Error('invalid_setting');
        const next = { ...settings, protectWebRTC: msg.enable };
        await adapter.storageSet(PwbConstants.STORAGE_KEYS.SETTINGS, next);
        settings = next;
        await machine.changeWebRTC(msg.enable);
        return publicSnapshot();
      }
      if (action === 'saveSettings') {
        const next = sanitizeSettings({ ...settings, ...(msg.settings || {}) });
        await adapter.storageSet(PwbConstants.STORAGE_KEYS.SETTINGS, next);
        settings = next;
        return publicSnapshot();
      }
      if (action === 'acceptConsent') {
        settings = sanitizeSettings({ ...settings, consentAccepted: true });
        await adapter.storageSet(PwbConstants.STORAGE_KEYS.SETTINGS, settings);
        return publicSnapshot();
      }
      if (action === 'refreshList') {
        try {
          const loaded = await loadList(true);
          machine.setMetadata(loaded.metadata, loaded.entries.length);
          return { ...publicSnapshot(), ok: true };
        } catch (err) {
          return {
            ...publicSnapshot(),
            ok: false,
            error: err && err.message ? String(err.message) : 'list_unavailable',
          };
        }
      }
      if (action === 'connect') {
        const current = machine.getState();
        if (connectBusy || current.status === 'connected' || current.status === 'searching') return publicSnapshot();
        connectBusy = true;
        pendingTab = msg.scope?.tabId ?? null;
        const mySeq = connectSeq;
        try {
          const nextSettings = msg.settings ? sanitizeSettings({ ...settings, ...msg.settings }) : settings;
          let live = nextSettings;
          if (msg.scope) {
            const { site, tabId } = msg.scope;
            if (site && PwbList.normalizeDomain(site) === site && !PwbPac.isLocalOrPrivateHost(site) &&
                !nextSettings.bypass.some((d) => PwbPac.hostMatchesDomain(site, d))) {
              live = { ...nextSettings, mode: 'sites', site, presets: [], customSites: [site] };
            } else if (!site && Number.isInteger(tabId) && tabId >= 0 && await adapter.isActiveTab?.(tabId)) {
              if (mySeq !== connectSeq) return publicSnapshot();
              live = { ...nextSettings, mode: 'tab', tabId };
            } else {
              return { ...publicSnapshot(), ok: false, error: 'invalid_scope' };
            }
          }
          if (mySeq !== connectSeq) return publicSnapshot();
          if (live.mode === 'sites' && !live.presets.length && !live.customSites.length) {
            return { ...publicSnapshot(), ok: false, error: 'invalid_scope' };
          }
          if (msg.settings) {
            await adapter.storageSet(PwbConstants.STORAGE_KEYS.SETTINGS, nextSettings);
            settings = nextSettings;
          }
          if (mySeq !== connectSeq) return publicSnapshot();
          await machine.connect(live, { refresh: Boolean(msg.refresh) });
          return publicSnapshot();
        } finally {
          pendingTab = null;
          connectBusy = false;
        }
      }
      if (action === 'disconnect') {
        await disconnectNow();
        return publicSnapshot();
      }
      if (action === 'checkHealth') {
        if (machine.isConnected() && !healthCheck) {
          const checkedProxy = machine.getState().currentProxy;
          const controller = new AbortController();
          healthCheck = controller;
          const timer = setTimeout(() => controller.abort(), PwbConstants.PROBE_TIMEOUT_MS);
          let ok = false;
          try {
            const testUrl = await getTestUrl();
            if (controller.signal.aborted) return publicSnapshot();
            const res = await fetch(testUrl, {
              method: 'GET',
              cache: 'no-store',
              credentials: 'omit',
              redirect: 'error',
              signal: controller.signal,
            });
            ok = res.status === 204 || res.ok;
          } catch (_) {
            ok = false;
          } finally {
            clearTimeout(timer);
            healthCheck = null;
          }
          if (!ok && machine.isConnected() && machine.getState().currentProxy === checkedProxy) {
            await machine.handleProxyFailure();
          }
        }
        return publicSnapshot();
      }
      return publicSnapshot();
    }

    if (typeof adapter.onProxyError === 'function') {
      adapter.onProxyError(() => {
        ensureInit().then(() => {
          const st = machine.getState();
          if (st.status === 'connected') {
            machine.handleProxyFailure();
          }
        });
      });
    }

    if (typeof adapter.onAlarm === 'function') {
      adapter.onAlarm((name) => {
        if (name === PwbConstants.HEALTH_ALARM) {
          handleMessage({ action: 'checkHealth' }).catch(() => {});
        }
      });
    }

    if (typeof adapter.onMessage === 'function') {
      adapter.onMessage((msg, sendResponse) => {
        handleMessage(msg)
          .then((res) => sendResponse(res))
          .catch((err) => sendResponse({
            ...publicSnapshot(),
            ok: false,
            error: err && err.message ? String(err.message) : 'error',
          }));
        return true;
      });
    }

    adapter.onTabRemoved?.((id) => {
      if (pendingTab === id || machine.getState().route?.tabId === id) return disconnectNow();
    });
    const ready = ensureInit();
    adapter.waitForAuth?.(ready);
    return { ensureInit, handleMessage, machine };
  }

  return {
    sanitizeSettings,
    sanitizeTestOverride,
    start,
  };
});
