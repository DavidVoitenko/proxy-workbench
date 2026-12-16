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

  function createEmptyStoredState() {
    return {
      schema: 1,
      enabled: false,
      activeGroupId: null,
      selectedCountry: "ALL",
      selectedGroupId: null,
      groups: [],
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
      if (active && !await adapter.matchesProxy(active).catch(() => false)) {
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
        exportedAt: stored.exportedAt,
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
      return { ok: true, state: await readView(stored) };
    }

    function resetConnection(stored) {
      stored.enabled = false;
      stored.activeGroupId = null;
      stored.lastError = null;
    }

    // Only release our setting. Keep the saved group and the OFF button on failure.
    async function release() {
      const result = await adapter.disableProxy();
      if (!result.ok) return result.error || "proxy_clear_failed";
      return await adapter.getControlState() === "controlled_by_self" ? "proxy_clear_failed" : null;
    }

    async function disableLocked(stored, control) {
      if (control === "controlled_by_self") {
        const error = await release();
        if (error) return failure(error);
      } else if (control !== "controllable") {
        return failure(control);
      }
      resetConnection(stored);
      return persist(stored);
    }

    async function enableLocked(stored, control, groupId) {
      if (control === "controlled_by_self") return failure("disconnect_first");
      if (control !== "controllable") return failure(control);
      const group = findGroup(stored.groups, groupId || stored.selectedGroupId);
      if (!group) return failure("no_group_selected");
      const result = await adapter.enableProxy(group);
      if (!result.ok) return failure(result.error);
      const after = await adapter.getControlState();
      if (after !== "controlled_by_self") {
        return failure(after === "controllable" ? "proxy_control_lost" : after);
      }
      if (!await adapter.matchesProxy(group).catch(() => false)) {
        return failure(await release() || "proxy_state_mismatch");
      }

      stored.enabled = true;
      stored.activeGroupId = group.id;
      stored.selectedGroupId = group.id;
      stored.lastError = null;
      try {
        await writeState(stored);
      } catch (_err) {
        return failure(await release() || "storage_error");
      }
      return { ok: true, state: await readView(stored) };
    }

    function getState() {
      return enqueue(async () => readView(await readState()));
    }

    return {
      init: getState,
      getState,

      importGroups(rawText) {
        return enqueue(async function () {
          const parsed = contract.parseGroupsImport(rawText);
          if (!parsed.ok) return failure(parsed.error);

          const stored = await readState();
          const control = await adapter.getControlState();
          const next = findGroup(parsed.groups, stored.activeGroupId);
          const owned = control === "controlled_by_self";
          const keep = owned && stored.enabled && next && await adapter.matchesProxy(next).catch(() => false);
          if (owned && !keep) {
            const error = await release();
            if (error) return failure(error);
          }
          if (keep) {
            stored.selectedCountry = next.country || "ALL";
            stored.selectedGroupId = next.id;
          } else {
            resetConnection(stored);
          }
          stored.groups = parsed.groups;
          stored.exportedAt = parsed.exportedAt;
          return persist(sanitizeStoredState(stored));
        });
      },

      clearGroups() {
        return enqueue(async function () {
          if (await adapter.getControlState() === "controlled_by_self") {
            const error = await release();
            if (error) return failure(error);
          }
          return persist(createEmptyStoredState());
        });
      },

      selectCountry(country) {
        return enqueue(async function () {
          const stored = await readState();
          if (await adapter.getControlState() === "controlled_by_self") return failure("disconnect_first");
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
          if (await adapter.getControlState() === "controlled_by_self") return failure("disconnect_first");
          const group = findGroup(stored.groups, groupId);
          if (!group) return failure("unknown_group");
          resetConnection(stored);
          stored.selectedGroupId = group.id;
          if (stored.selectedCountry !== "ALL") stored.selectedCountry = group.country || "ALL";
          return persist(stored);
        });
      },

      enable(groupId) {
        return enqueue(async () => enableLocked(await readState(), await adapter.getControlState(), groupId));
      },

      disable() {
        return enqueue(async () => disableLocked(await readState(), await adapter.getControlState()));
      },

      toggle() {
        return enqueue(async function () {
          const stored = await readState();
          const control = await adapter.getControlState();
          return control === "controlled_by_self"
            ? disableLocked(stored, control)
            : enableLocked(stored, control);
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
    createEmptyStoredState: createEmptyStoredState,
    createController: createController,
  });
});
