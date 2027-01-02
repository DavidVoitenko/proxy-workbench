// SPDX-License-Identifier: AGPL-3.0-only
(function (root, factory) {
  const constantsMod = typeof module === 'object' && module.exports
    ? require('./constants.js')
    : root.PwbConstants;
  const listMod = typeof module === 'object' && module.exports
    ? require('./list.js')
    : root.PwbList;
  const mod = factory(constantsMod, listMod, typeof module === 'object' && module.exports
    ? require('./countries.js') : root.PwbCountries);
  if (typeof module === 'object' && module.exports) {
    module.exports = mod;
  }
  root.PwbMachine = mod;
})(typeof globalThis !== 'undefined' ? globalThis : this, function (PwbConstants, PwbList, countries) {
  'use strict';

  function initialState() {
    return {
      status: 'off',
      route: null,
      source: 'free',
      isStranger: false,
      attempt: 0,
      total: 0,
      currentProxy: null,
      latencyMs: null,
      countryUnverified: false,
      webrtcProtected: false,
      webrtcDisabled: false,
      errorCode: null,
      errorDetail: '',
      listUpdatedAt: null,
      listCount: 0,
      countries: {},
      deadCount: 0,
      failover: false,
      countryRoutes: [],
    };
  }

  function createMachine(deps) {
    let state = initialState();
    let generation = 0;
    let activeAbort = null;
    let deadSet = new Set();
    let handlingFailure = false;
    let stopping = false;
    let lastSettings = null;
    let lastList = null;

    function emit(patch) {
      state = { ...state, ...patch };
      if (typeof deps.onState === 'function') {
        deps.onState({ ...state, failedAddresses: state.route ? [...deadSet] : [] });
      }
      if (typeof deps.setBadge === 'function') {
        deps.setBadge({ ...state });
      }
      return { ...state };
    }

    function cancelPending() {
      generation += 1;
      if (activeAbort) {
        try {
          activeAbort.abort();
        } catch (_) {
          // Ignore abort errors.
        }
        activeAbort = null;
      }
    }

    function getState() {
      return { ...state };
    }

    function setMetadata(meta, count) {
      emit({
        listUpdatedAt: meta && meta.checkedAt ? meta.checkedAt : state.listUpdatedAt,
        listCount: typeof count === 'number' ? count : state.listCount,
        countries: meta && meta.countries ? { ...meta.countries } : state.countries,
      });
    }

    function countryCandidates(country) {
      return countries.candidates(lastList?.entries || [], country, [...deadSet]);
    }

    function updateList(loaded) {
      if (state.source === 'free' && ['connected', 'blocked'].includes(state.status)) {
        lastList = loaded;
        deadSet.clear();
      }
      setMetadata(loaded.metadata, loaded.entries.length);
    }

    async function turnOff(errorCode = null, errorDetail = '', status = 'off') {
      cancelPending();
      const myGen = generation;
      stopping = true;
      handlingFailure = false;
      try {
        await deps.clearProxy();
      } catch (_) {
        // Keep moving to off state so UI reflects user intent.
      }
      try {
        await deps.setWebRtcProtected(false);
      } catch (_) {
        // Optional permission may not be granted.
      }
      if (myGen !== generation) return getState();
      stopping = false;
      lastList = null;
      return emit({
        status,
        route: null,
        isStranger: false,
        attempt: 0,
        total: 0,
        currentProxy: null,
        latencyMs: null,
        countryUnverified: false,
        webrtcProtected: false,
        webrtcDisabled: false,
        errorCode,
        errorDetail,
        deadCount: deadSet.size,
        failover: false,
        countryRoutes: [],
      });
    }

    function install(candidate, settings, isStranger, flags = {}) {
      const sites = PwbConstants.expandSiteDomains(settings.presets, settings.customSites);
      const bypass = Array.isArray(settings.bypass) ? settings.bypass : [];
      return deps.applyProxy({
        proxy: candidate,
        isStranger,
        mode: settings.mode,
        tabId: settings.tabId,
        sites,
        bypass,
        countryRoutes: isStranger ? state.countryRoutes : [],
        ...flags,
      });
    }

    // Never clear the current route between a live proxy failing and explicit disconnect.
    async function holdRoute(errorCode) {
      const myGen = generation;
      try {
        await install(null, lastSettings, true, { blocked: true });
      } catch (_) {
        // The browser may have revoked control. Leave the last mandatory PAC in place.
        errorCode = 'proxy_stopped';
      }
      if (myGen !== generation) return getState();
      return emit({ status: 'blocked', currentProxy: null, latencyMs: null, errorCode,
        failover: false, deadCount: deadSet.size });
    }

    async function probeCandidate(candidate, settings, isStranger, myGen, probeOnly = false) {
      await install(candidate, settings, isStranger, { probeOnly });
      if (myGen !== generation) return { ok: false, aborted: true };

      const controller = new AbortController();
      activeAbort = controller;
      const timeoutMs = Number.isInteger(deps.timeoutMs) && deps.timeoutMs > 0
        ? deps.timeoutMs
        : PwbConstants.PROBE_TIMEOUT_MS;
      const startedAt = typeof deps.now === 'function' ? deps.now() : Date.now();
      let timer = null;
      try {
        const timeoutPromise = new Promise((_, reject) => {
          timer = setTimeout(() => {
            controller.abort();
            reject(new Error('timeout'));
          }, timeoutMs);
        });
        const ok = await Promise.race([
          Promise.resolve(deps.probe(candidate, controller.signal, timeoutMs)),
          timeoutPromise,
        ]);
        if (myGen !== generation) return { ok: false, aborted: true };
        if (ok) {
          const endedAt = typeof deps.now === 'function' ? deps.now() : Date.now();
          return { ok: true, latencyMs: Math.max(1, Math.round(endedAt - startedAt)) };
        }
        return { ok: false, reason: 'probe_failed' };
      } catch (err) {
        if (myGen !== generation) return { ok: false, aborted: true };
        const msg = err && err.message ? String(err.message) : 'probe_failed';
        return { ok: false, reason: msg === 'timeout' ? 'timeout' : 'probe_failed' };
      } finally {
        if (timer !== null) clearTimeout(timer);
        if (activeAbort === controller) activeAbort = null;
      }
    }

    async function runSearch(candidates, settings, isStranger, countryUnverified, isFailover) {
      cancelPending();
      const myGen = generation;
      const max = Math.min(candidates.length, PwbConstants.MAX_CANDIDATES);
      if (max === 0) {
        return turnOff('no_candidates', '', 'failed');
      }

      for (let i = 0; i < max; i++) {
        if (myGen !== generation) return getState();
        const candidate = candidates[i];
        emit({
          status: 'searching',
          source: settings.source,
          isStranger,
          attempt: i + 1,
          total: max,
          currentProxy: { ...candidate },
          latencyMs: null,
          countryUnverified,
          errorCode: null,
          errorDetail: '',
          deadCount: deadSet.size,
          failover: Boolean(isFailover),
        });

        // The first candidate already routes browser traffic during the probe.
        if (i === 0) {
          const policy = await applyWebRTC(lastSettings.protectWebRTC !== false, lastSettings.disableWebRTC);
          if (myGen !== generation) return getState();
          Object.assign(state, policy);
        }
        let result;
        try {
          result = await probeCandidate(candidate, settings, isStranger, myGen, isFailover);
          if (isFailover && result.ok && myGen === generation) await install(candidate, settings, true);
        } catch (error) {
          if (myGen !== generation) return getState();
          if (isFailover) return holdRoute('proxy_stopped');
          const code = ['auth_required', 'host_permission'].includes(error.message) ? error.message : 'proxy_control';
          return turnOff(code, '', 'failed');
        }
        if (result.aborted || myGen !== generation) return getState();

        if (result.ok) {
          return emit({
            status: 'connected',
            source: settings.source,
            isStranger,
            attempt: i + 1,
            total: max,
            currentProxy: { ...candidate },
            latencyMs: result.latencyMs,
            countryUnverified,
            errorCode: null,
            errorDetail: '',
            deadCount: deadSet.size,
            failover: false,
          });
        }

        if (isStranger && candidate.address) {
          deadSet.add(candidate.address);
        }
      }

      return isFailover || state.countryRoutes.length
        ? holdRoute('no_working_proxy') : turnOff('no_working_proxy', '', 'failed');
    }

    async function connect(settings, options = {}) {
      if (stopping) return getState();
      const cfg = settings || PwbConstants.cloneDefaultSettings();
      lastSettings = cfg;
      if (!options.keepDead) deadSet = new Set();

      if (cfg.source === 'free' && cfg.consentAccepted !== true) {
        return emit({
          status: 'off',
          route: null,
          source: 'free',
          isStranger: false,
          errorCode: 'consent_required',
          errorDetail: '',
        });
      }

      // Keep the live route separate from edits for the next connection.
      state.route = {
        source: cfg.source,
        country: cfg.country,
        mode: cfg.mode,
        tabId: cfg.tabId,
        site: cfg.site,
        presets: Array.isArray(cfg.presets) ? [...cfg.presets] : [],
        customSites: Array.isArray(cfg.customSites) ? [...cfg.customSites] : [],
        bypass: Array.isArray(cfg.bypass) ? [...cfg.bypass] : [],
        siteCountries: cfg.source === 'free' && !cfg.site && cfg.mode !== 'tab' ? cfg.siteCountries || [] : [],
        protectWebRTC: cfg.protectWebRTC,
        disableWebRTC: cfg.disableWebRTC,
      };

      if (cfg.source === 'free') {
        cancelPending();
        const myGen = generation;
        emit({
          status: 'searching',
          source: 'free',
          isStranger: true,
          attempt: 0,
          total: 0,
          currentProxy: null,
          errorCode: null,
          errorDetail: '',
          failover: Boolean(options.failover),
        });
        let loaded = options.listData || lastList;
        if (!loaded || options.refresh) {
          try {
            const needCountries = cfg.country !== 'auto' || state.route.siteCountries.length > 0;
            loaded = await deps.loadList(Boolean(options.refresh), needCountries);
            if (myGen !== generation) return getState();
            lastList = loaded;
          } catch (err) {
            if (myGen !== generation) return getState();
            if (options.failover) return holdRoute('list_unavailable');
            return turnOff('list_unavailable', err && err.message ? String(err.message) : '', 'failed');
          }
        }
        if (myGen !== generation) return getState();
        const entries = loaded && Array.isArray(loaded.entries) ? loaded.entries : [];
        const metadata = loaded && loaded.metadata ? loaded.metadata : null;
        emit({
          countryRoutes: countries.routes(state.route.siteCountries, entries, [...deadSet]),
          listUpdatedAt: metadata && metadata.checkedAt ? metadata.checkedAt : null,
          listCount: entries.length,
          countries: metadata && metadata.countries ? { ...metadata.countries } : {},
        });
        const chosen = PwbList.chooseCandidates(entries, {
          country: cfg.country,
          limit: PwbConstants.MAX_CANDIDATES,
          exclude: Array.from(deadSet),
          metadata,
        });
        if (!chosen.candidates.length || chosen.countryUnverified) {
          if (options.failover) return holdRoute('no_candidates');
          return turnOff(cfg.country && cfg.country !== 'auto' ? 'no_country_candidates' : 'no_candidates', '', 'failed');
        }
        return runSearch(chosen.candidates, cfg, true, chosen.countryUnverified, options.failover);
      }

      if (cfg.source === 'own') {
        const own = PwbList.parseOwnProxyInput(cfg.ownProxy);
        if (!own) {
          return turnOff('invalid_own_proxy', '', 'failed');
        }
        return runSearch([own], cfg, false, false, false);
      }

      if (cfg.source === 'gateway') {
        const gwInput = cfg.gateway || PwbConstants.LOCAL_GATEWAY_DEFAULT;
        const gw = PwbList.parseOwnProxyInput({
          scheme: gwInput.scheme || 'http',
          host: gwInput.host || '127.0.0.1',
          port: gwInput.port || PwbConstants.LOCAL_GATEWAY_DEFAULT.port,
          // The program asks for a password and shows this login next to it.
          username: gwInput.username || (gwInput.password ? 'workbench' : ''),
          password: gwInput.password,
        });
        if (!gw) {
          return turnOff('invalid_gateway', '', 'failed');
        }
        return runSearch([gw], cfg, false, false, false);
      }

      return turnOff('invalid_source', '', 'failed');
    }

    async function disconnect() {
      return turnOff(null, '', 'off');
    }

    async function handleProxyFailure() {
      if (stopping || handlingFailure) return getState();
      if (state.status !== 'connected' || !state.currentProxy) return getState();
      handlingFailure = true;
      try {
        const activeProxy = state.currentProxy;
        const cfg = lastSettings || PwbConstants.cloneDefaultSettings();
        if (state.source === 'free' && state.isStranger) {
          if (activeProxy.address) deadSet.add(activeProxy.address);
          return await connect(cfg, { keepDead: true, failover: true });
        }
        // Own proxy or local gateway: verify once, never fall back to a stranger's proxy.
        const myGen = generation;
        const check = await probeCandidate(activeProxy, cfg, false, myGen).catch(() => ({ ok: false }));
        if (myGen !== generation) return getState();
        if (check.ok) {
          return emit({ latencyMs: check.latencyMs });
        }
        return await turnOff('proxy_stopped', '', 'failed');
      } finally {
        handlingFailure = false;
      }
    }

    async function retryBlocked() {
      if (stopping || handlingFailure || state.status !== 'blocked' || !lastSettings) return getState();
      const { candidates } = PwbList.chooseCandidates(lastList?.entries, {
        country: lastSettings.country, exclude: Array.from(deadSet),
      });
      return connect(lastSettings, { failover: true, keepDead: candidates.length > 0 });
    }

    async function applyWebRTC(enable, disable) {
      try {
        const result = await deps.setWebRtcProtected(enable, disable);
        return { webrtcProtected: Boolean(result?.limited ?? result), webrtcDisabled: result?.disabled === true };
      } catch (_) {
        return { webrtcProtected: false, webrtcDisabled: false };
      }
    }

    async function changeWebRTC(enable, disable = false) {
      const change = { protectWebRTC: enable, disableWebRTC: disable };
      if (lastSettings) lastSettings = { ...lastSettings, ...change };
      if (state.route) state.route = { ...state.route, ...change };
      if (stopping || !['connected', 'searching', 'blocked'].includes(state.status)) return;
      const myGen = generation;
      const policy = await applyWebRTC(enable, disable);
      if (myGen === generation) emit(policy);
    }

    function restore(savedState, savedSettings, cachedList) {
      lastList = cachedList || null;
      if (savedSettings) lastSettings = { ...savedSettings, ...savedState?.route };
      if (savedState && typeof savedState === 'object') {
        const { failedAddresses, ...saved } = savedState;
        const failed = new Set(Array.isArray(failedAddresses) ? failedAddresses.slice(0, 1000) : []);
        deadSet = new Set((lastList?.entries || []).map((p) => p.address).filter((addr) => failed.has(addr)));
        state = { ...initialState(), ...saved, deadCount: deadSet.size };
      }
      return getState();
    }

    return {
      getState,
      isConnected: () => !stopping && state.status === 'connected',
      setMetadata,
      updateList,
      countryCandidates,
      holdRoute,
      reinstall: () => install(state.currentProxy, lastSettings, state.isStranger,
        { blocked: state.status === 'blocked' }),
      connect,
      disconnect,
      handleProxyFailure,
      retryBlocked,
      changeWebRTC,
      restore,
    };
  }

  return {
    initialState,
    createMachine,
  };
});
