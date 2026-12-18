(function (root, factory) {
  const api = factory();
  if (typeof module === "object" && module && module.exports) {
    module.exports = api;
  }
  if (root) {
    root.PWBController = api;
  }
})(typeof globalThis !== "undefined" ? globalThis : self, function () {
  "use strict";

  const STORAGE_KEY = "pwb_local_port_state_v1";
  const SESSION_ALARM = "pwb_session_end_v1";
  const MINUTE = 60000;
  const DURATIONS = [5, 15, 30, 60, 120, 240, 480];

  function createEmptyStoredState() {
    return {
      schema: 1,
      enabled: false,
      activeGroupId: null,
      selectedCountry: "ALL",
      selectedGroupId: null,
      groups: [],
      mode: "all",
      sites: [],
      durationMinutes: 0,
      exportedAt: null,
      lastError: null,
    };
  }

  function createController(adapter, contract) {
    if (!adapter || !contract) {
      throw new Error("adapter and contract are required");
    }

    let queue = Promise.resolve();
    function enqueue(task) {
      const run = queue.then(task, task);
      queue = run.catch(function () {
        return undefined;
      });
      return run;
    }

    function findGroup(groups, groupId) {
      if (!groupId) {
        return null;
      }
      for (let i = 0; i < groups.length; i += 1) {
        if (groups[i].id === groupId) {
          return groups[i];
        }
      }
      return null;
    }

    function sanitizeStoredState(raw) {
      const base = createEmptyStoredState();
      if (!raw || typeof raw !== "object" || Array.isArray(raw)) {
        return base;
      }
      const validGroups = [];
      const seenIds = new Set();
      const seenPorts = new Set();
      if (Array.isArray(raw.groups)) {
        for (let i = 0; i < raw.groups.length && validGroups.length < contract.MAX_GROUPS; i += 1) {
          const check = contract.validateGroup(raw.groups[i]);
          if (!check.ok) {
            continue;
          }
          if (seenIds.has(check.value.id) || seenPorts.has(check.value.port)) {
            continue;
          }
          seenIds.add(check.value.id);
          seenPorts.add(check.value.port);
          validGroups.push(check.value);
        }
      }

      base.groups = validGroups;
      const mode = raw.mode === undefined && raw.sites === undefined ? "all" : raw.mode;
      const sites = raw.sites === undefined ? [] : raw.sites;
      const duration = raw.durationMinutes === undefined ? 0 : raw.durationMinutes;
      if (contract.validSites(validGroups, mode, sites) && contract.DURATIONS.includes(duration)) {
        base.mode = mode;
        base.sites = sites.map(({host, groupId}) => ({host, groupId}));
        base.durationMinutes = duration;
      } else {
        // Never widen an unreadable site policy into all-site access.
        base.mode = "sites";
        base.invalidSettings = true;
      }
      if (typeof raw.undoSettings?.before === "string" &&
          contract.parseSettings(raw.undoSettings.before, true).ok) {
        base.undoSettings = {
          before:raw.undoSettings.before,
          selectedGroupId:typeof raw.undoSettings.selectedGroupId === "string" ? raw.undoSettings.selectedGroupId : null,
          selectedCountry:typeof raw.undoSettings.selectedCountry === "string" ? raw.undoSettings.selectedCountry : "ALL",
        };
      }
      base.exportedAt = typeof raw.exported_at === "string"
        ? raw.exported_at
        : typeof raw.exportedAt === "string"
          ? raw.exportedAt
          : null;
      base.lastError = typeof raw.lastError === "string" ? raw.lastError : null;

      const countries = contract.listCountries(validGroups);
      if (
        typeof raw.selectedCountry === "string" &&
        (raw.selectedCountry === "ALL" || countries.includes(raw.selectedCountry))
      ) {
        base.selectedCountry = raw.selectedCountry;
      } else {
        base.selectedCountry = "ALL";
      }

      const filtered = contract.filterGroupsByCountry(validGroups, base.selectedCountry);
      if (typeof raw.selectedGroupId === "string" && findGroup(filtered, raw.selectedGroupId)) {
        base.selectedGroupId = raw.selectedGroupId;
      } else if (filtered.length > 0) {
        base.selectedGroupId = filtered[0].id;
      } else if (validGroups.length > 0) {
        base.selectedCountry = "ALL";
        base.selectedGroupId = validGroups[0].id;
      }

      if (raw.enabled === true && typeof raw.activeGroupId === "string") {
        const active = findGroup(validGroups, raw.activeGroupId);
        if (active) {
          base.enabled = true;
          base.activeGroupId = active.id;
          base.selectedGroupId = active.id;
          if (raw.session !== undefined || base.durationMinutes > 0) {
            const start = raw.session?.startedAt;
            const end = raw.session?.expiresAt;
            // A damaged timed record must not become an unlimited session.
            base.session = Number.isSafeInteger(start) && start > 0 && Number.isSafeInteger(end) &&
              DURATIONS.includes((end - start) / MINUTE)
              ? { startedAt: start, expiresAt: end }
              : { startedAt: 0, expiresAt: 0 };
          }
        }
      }

      return base;
    }

    async function readState() {
      const raw = await adapter.loadState(STORAGE_KEY);
      return sanitizeStoredState(raw);
    }

    async function writeState(state) {
      const clean = sanitizeStoredState(state);
      await adapter.saveState(STORAGE_KEY, clean);
      return clean;
    }

    // Browser ownership is authoritative. Never reapply a stored port on startup.
    async function readView(stored, error) {
      const control = await adapter.getControlState();
      const enabled = control === "controlled_by_self";
      const blocked = !enabled && control !== "controllable";
      let active = enabled && stored.enabled ? findGroup(stored.groups, stored.activeGroupId) : null;
      if (active && !await matches(stored, active)) {
        active = null;
      }
      const selected = enabled ? active : findGroup(stored.groups, stored.selectedGroupId);
      const lastError = error || (blocked ? control :
        enabled ? (active ? stored.lastError : "proxy_state_mismatch") : null);
      const view = {
        status: blocked ? control : enabled ? (lastError ? "error" : "connected") : "disconnected",
        enabled,
        control,
        selectedCountry: stored.selectedCountry,
        selectedGroupId: stored.selectedGroupId,
        activeGroupId: active?.id || null,
        activeGroup: active,
        selectedGroup: selected,
        exitIp: contract.formatExitIp(selected),
        countries: contract.listCountries(stored.groups),
        groups: stored.groups,
        mode: stored.mode,
        sites: stored.sites,
        durationMinutes: stored.durationMinutes,
        canUndoSettings: Boolean(stored.undoSettings),
        invalidSettings: Boolean(stored.invalidSettings),
        exportedAt: stored.exportedAt,
        session: stored.session || null,
        lastError,
      };
      try {
        await adapter.setBadge(view);
      } catch (_err) {
        // The badge is optional. Its failure must not change routing.
      }
      return view;
    }

    async function failure(error) {
      return { ok: false, error, state: await readView(await readState(), error) };
    }

    async function persist(stored) {
      try {
        await writeState(stored);
      } catch (_err) {
        return failure("storage_error");
      }
      if (!stored.session) await cancelEnd();
      return { ok: true, state: await readView(stored) };
    }

    function resetConnection(stored) {
      stored.enabled = false;
      stored.activeGroupId = null;
      stored.lastError = null;
      delete stored.session;
    }

    async function cancelEnd() {
      try {
        await adapter.cancelEnd(SESSION_ALARM);
      } catch (_err) {
        // A late alarm can only reconcile the current stored session.
      }
    }

    // Clearing the extension's own override lets the browser restore the
    // underlying settings. Never replay a copy of another controller's value.
    async function matches(stored, group) {
      if (!group || stored.invalidSettings) return false;
      return adapter.matchesProxy(group, contract.siteScript(stored)).catch(() => false);
    }

    async function releaseOwned(group, script) {
      const result = await adapter.disableProxy(group, script);
      if (!result.ok) return result.error || "proxy_clear_failed";
      return await adapter.getControlState() === "controlled_by_self" ? "proxy_clear_failed" : null;
    }

    async function release(stored, group) {
      if (!await matches(stored, group)) return "proxy_state_mismatch";
      return releaseOwned(group, contract.siteScript(stored));
    }

    async function disableLocked(stored, control) {
      if (control === "controlled_by_self") {
        // Explicit Off must also work after loss of local storage. Both
        // adapters recheck ownership immediately before clearing.
        const error = await releaseOwned();
        if (error) return failure(error);
      } else if (control !== "controllable") {
        return failure(control);
      }
      resetConnection(stored);
      return persist(stored);
    }

    async function reconcile(stored, restoreAlarm = false) {
      if (!stored.session) {
        if (restoreAlarm) await cancelEnd();
        return readView(stored);
      }
      const control = await adapter.getControlState();
      if (control === "controllable") {
        // The browser dropped this override. Never reapply it on wake.
        resetConnection(stored);
        return (await persist(stored)).state;
      }
      const { startedAt, expiresAt } = stored.session;
      const now = Date.now();
      let due = now >= expiresAt || now < startedAt;
      if (restoreAlarm) {
        try {
          // A recurring alarm retries a refused release without extending
          // the saved deadline. Browser restart can discard scheduled alarms.
          await adapter.scheduleEnd(SESSION_ALARM, due ? now + MINUTE : expiresAt);
        } catch (_err) {
          due = true;
        }
      }
      if (!due && Date.now() < expiresAt) return readView(stored);
      if (due && now < expiresAt) {
        stored.session = { startedAt: 0, expiresAt: 0 };
        await writeState(stored).catch(() => undefined);
      }
      // Another extension or a policy may temporarily have precedence.
      // Keep the expired record until our exact override can be released.
      if (control !== "controlled_by_self") return readView(stored);
      const error = await release(stored, findGroup(stored.groups, stored.activeGroupId));
      if (error) return readView(stored, error);
      resetConnection(stored);
      return (await persist(stored)).state;
    }

    async function enableLocked(stored, control, groupId, minutes = stored.durationMinutes) {
      if (control === "controlled_by_self") return failure("disconnect_first");
      if (control !== "controllable") return failure(control);
      if (stored.invalidSettings) return failure("invalid_settings");
      if (minutes !== 0 && !DURATIONS.includes(minutes)) return failure("invalid_duration");
      const group = findGroup(stored.groups, groupId || stored.selectedGroupId);
      if (!group) return failure("no_group_selected");
      resetConnection(stored);
      if (minutes !== stored.durationMinutes) delete stored.undoSettings;
      stored.durationMinutes = minutes;
      stored.enabled = true;
      stored.activeGroupId = group.id;
      stored.selectedGroupId = group.id;
      if (minutes) {
        const startedAt = Date.now();
        stored.session = { startedAt, expiresAt: startedAt + minutes * MINUTE };
        // Both the wake-up and its binding must survive termination of an
        // MV3 worker between settings.set and its completion callback.
        try {
          await adapter.scheduleEnd(SESSION_ALARM, stored.session.expiresAt);
        } catch (_err) {
          return failure("alarm_unavailable");
        }
        try {
          await writeState(stored);
        } catch (_err) {
          await cancelEnd();
          return failure("storage_error");
        }
        if (Date.now() >= stored.session.expiresAt) {
          resetConnection(stored);
          await persist(stored);
          return failure("session_expired");
        }
      }
      const result = await adapter.enableProxy(group, contract.siteScript(stored));
      if (!result.ok) {
        if (minutes && await adapter.getControlState() === "controllable") {
          resetConnection(stored);
          await persist(stored);
        }
        return failure(result.error);
      }
      const after = await adapter.getControlState();
      if (after !== "controlled_by_self") {
        return failure(after === "controllable" ? "proxy_control_lost" : after);
      }
      if (!await matches(stored, group)) {
        return failure("proxy_state_mismatch");
      }

      if (minutes) {
        const state = await reconcile(stored);
        return state.activeGroupId === group.id && !state.lastError
          ? { ok: true, state }
          : { ok: false, error: state.lastError || "session_expired", state };
      }
      try {
        await writeState(stored);
      } catch (_err) {
        return failure(await release(stored, group) || "storage_error");
      }
      await cancelEnd();
      return { ok: true, state: await readView(stored) };
    }

    function getState() {
      return enqueue(async () => reconcile(await readState()));
    }

    async function editable(stored) {
      const control = await adapter.getControlState();
      if (control !== "controllable") return control === "controlled_by_self" ? "disconnect_first" : control;
      return stored.session ? "disconnect_first" : null;
    }

    function changes(before, after) {
      const oldGroups = new Map(before.groups.map(g => [g.id, g]));
      const oldPorts = new Map(before.groups.map(g => [g.port, g.id]));
      const oldSites = new Map(before.sites.map(s => [s.host, s.groupId]));
      const ports = after.groups.filter(g => {
        const old = oldGroups.get(g.id);
        return (old && (old.port !== g.port || old.scheme !== g.scheme)) ||
          (oldPorts.has(g.port) && oldPorts.get(g.port) !== g.id);
      });
      const reassigned = after.sites.filter(s => oldSites.has(s.host) && oldSites.get(s.host) !== s.groupId);
      const broader = after.groups.length > 0 && (
        before.mode !== after.mode || (!before.groups.length && after.mode === "all") ||
        (after.mode === "all" && JSON.stringify(before.groups) !== JSON.stringify(after.groups)) ||
        after.sites.some(s => !oldSites.has(s.host)) || ports.length > 0 || reassigned.length > 0 ||
        (before.durationMinutes > 0 && (!after.durationMinutes || after.durationMinutes > before.durationMinutes))
      );
      return {broader, ports:ports.map(g => g.port), reassigned:reassigned.map(s => s.host)};
    }

    async function transfer(message, apply) {
      const stored = await readState();
      const blocked = await editable(stored);
      if (blocked) return failure(blocked);
      const { operation, rawText } = message;
      if (!["import", "undo"].includes(operation)) return failure("invalid_settings");
      const undo = operation === "undo";
      if (undo && !stored.undoSettings) return failure("undo_unavailable");
      const input = contract.parseSettings(undo ? stored.undoSettings.before : rawText, undo);
      if (!input.ok) return failure(input.error);
      const before = contract.settingsDocument(stored);
      const original = JSON.stringify(before);
      if (!contract.parseSettings(original, true).ok) return failure("invalid_settings");
      const after = input.value;
      if (!undo && original === JSON.stringify(after)) return failure("same_settings");
      const change = changes(before, after);
      const issued = apply ? message.issued : Date.now();
      if (!Number.isSafeInteger(issued) || issued > Date.now() || Date.now() - issued >= 5 * MINUTE) {
        return failure("stale_settings");
      }
      // Rebuild both sides on confirmation. A worker restart loses neither
      // the binding nor the deadline and never persists a pending file.
      const fingerprint = JSON.stringify([operation, issued, stored, after]);
      const hash = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(fingerprint));
      const digest = Array.from(new Uint8Array(hash), b => b.toString(16).padStart(2, "0")).join("");
      if (!apply) {
        return {ok:true, state:await readView(stored), plan:{before, after, issued, digest, ...change}};
      }
      if (message.digest !== digest) return failure("stale_settings");
      if (message.confirm !== true || (change.broader && message.confirmScope !== true)) {
        return failure("confirmation_required");
      }
      const next = Object.assign(createEmptyStoredState(), {
        groups:after.groups, sites:after.sites, mode:after.mode, durationMinutes:after.durationMinutes,
      });
      if (undo) {
        next.selectedGroupId = stored.undoSettings.selectedGroupId;
        next.selectedCountry = stored.undoSettings.selectedCountry;
      } else {
        next.undoSettings = {before:original, selectedGroupId:stored.selectedGroupId,
          selectedCountry:stored.selectedCountry};
      }
      const changed = await editable(stored);
      if (changed) return failure(changed);
      return persist(sanitizeStoredState(next));
    }

    return {
      init() {
        return enqueue(async () => reconcile(await readState(), true));
      },
      alarm() {
        return enqueue(async () => {
          const stored = await readState();
          if (!stored.session) await cancelEnd();
          return reconcile(stored);
        });
      },
      getState,

      exportSettings() {
        return enqueue(async () => {
          const stored = await readState();
          const blocked = await editable(stored);
          if (blocked) return failure(blocked);
          const text = JSON.stringify(contract.settingsDocument(stored));
          const checked = contract.parseSettings(text);
          if (!checked.ok) return failure(checked.error);
          return {ok:true, text, state:await readView(stored)};
        });
      },

      previewSettings(message) {
        return enqueue(() => transfer(message, false));
      },

      applySettings(message) {
        return enqueue(() => transfer(message, true));
      },

      configure(message) {
        return enqueue(async () => {
          const stored = await readState();
          const blocked = await editable(stored);
          if (blocked) return failure(blocked);
          if (!contract.DURATIONS.includes(message.durationMinutes)) return failure("invalid_duration");
          if (!contract.validSites(stored.groups, message.mode, message.sites)) return failure("invalid_sites");
          if (message.confirm !== true) return failure("confirmation_required");
          resetConnection(stored);
          delete stored.undoSettings;
          delete stored.invalidSettings;
          Object.assign(stored, {mode:message.mode, sites:message.sites, durationMinutes:message.durationMinutes});
          return persist(stored);
        });
      },

      importGroups(rawText) {
        return enqueue(async function () {
          const parsed = contract.parseGroupsImport(rawText);
          if (!parsed.ok) return failure(parsed.error);

          const stored = await readState();
          const control = await adapter.getControlState();
          // A port number is not a stable group identity. Never transfer an
          // existing connection or per-site assignments to a CSV selection.
          if (parsed.localCSV) {
            if (stored.enabled || control === "controlled_by_self") return failure("disconnect_for_csv");
            if (stored.sites.length) return failure("assigned_group_changed");
            stored.selectedGroupId = null;
            stored.selectedCountry = "ALL";
          }
          const previous = findGroup(stored.groups, stored.activeGroupId);
          if (stored.sites.some(site => {
            const old = findGroup(stored.groups, site.groupId);
            const replacement = findGroup(parsed.groups, site.groupId);
            return !replacement || old.port !== replacement.port || old.scheme !== replacement.scheme;
          })) return failure("assigned_group_changed");
          const next = findGroup(parsed.groups, stored.activeGroupId);
          const owned = control === "controlled_by_self";
          // Firefox can save a local group list before private-window
          // access is granted. Never discard an existing connection binding.
          const offlineImport = control === "private_access_required" && !stored.enabled;
          if (!owned && control !== "controllable" && !offlineImport) return failure(control);
          const keep = owned && stored.enabled && previous && next && previous.port === next.port &&
            previous.scheme === next.scheme && await matches(stored, previous);
          if (owned && !keep) {
            const error = await release(stored, previous);
            if (error) return failure(error);
          }
          if (keep) {
            stored.selectedCountry = next.country || "ALL";
            stored.selectedGroupId = next.id;
          } else {
            resetConnection(stored);
          }
          stored.groups = parsed.groups;
          delete stored.undoSettings;
          stored.exportedAt = parsed.exportedAt;
          return persist(sanitizeStoredState(stored));
        });
      },

      clearGroups() {
        return enqueue(async function () {
          const stored = await readState();
          const control = await adapter.getControlState();
          if (control === "controlled_by_self") {
            const error = await release(stored, findGroup(stored.groups, stored.activeGroupId));
            if (error) return failure(error);
          } else if (stored.session && control !== "controllable") return failure(control);
          return persist(createEmptyStoredState());
        });
      },

      selectCountry(country) {
        return enqueue(async function () {
          const stored = await readState();
          const control = await adapter.getControlState();
          if (control === "controlled_by_self") return failure("disconnect_first");
          if (stored.session && control !== "controllable") return failure(control);
          if (country !== "ALL" && !contract.listCountries(stored.groups).includes(country)) {
            return failure("invalid_country");
          }
          resetConnection(stored);
          stored.selectedCountry = country;
          stored.selectedGroupId = contract.filterGroupsByCountry(stored.groups, country)[0]?.id || null;
          return persist(stored);
        });
      },

      selectGroup(groupId) {
        return enqueue(async function () {
          const stored = await readState();
          const control = await adapter.getControlState();
          if (control === "controlled_by_self") return failure("disconnect_first");
          if (stored.session && control !== "controllable") return failure(control);
          const group = findGroup(stored.groups, groupId);
          if (!group) return failure("unknown_group");
          resetConnection(stored);
          stored.selectedGroupId = group.id;
          if (stored.selectedCountry !== "ALL") stored.selectedCountry = group.country || "ALL";
          return persist(stored);
        });
      },

      enable(groupId, minutes) {
        return enqueue(async () => enableLocked(await readState(), await adapter.getControlState(), groupId, minutes));
      },

      disable() {
        return enqueue(async () => disableLocked(await readState(), await adapter.getControlState()));
      },

      toggle(minutes) {
        return enqueue(async function () {
          const stored = await readState();
          const control = await adapter.getControlState();
          return control === "controlled_by_self"
            ? disableLocked(stored, control)
            : enableLocked(stored, control, undefined, minutes);
        });
      },

      handleProxyError(rawError) {
        return enqueue(async function () {
          const stored = await readState();
          if (stored.enabled && await adapter.getControlState() === "controlled_by_self") {
            const message = rawError?.error || rawError?.message || "";
            stored.lastError = /ERR_PROXY_CONNECTION_FAILED|connection/.test(message)
              ? "proxy_connection_failed" : "proxy_error";
            await writeState(stored).catch(() => undefined);
          }
          return readView(stored);
        });
      },
    };
  }

  return Object.freeze({
    STORAGE_KEY: STORAGE_KEY,
    SESSION_ALARM,
    createEmptyStoredState: createEmptyStoredState,
    createController: createController,
  });
});
