(function (root, factory) {
  const api = factory();
  if (typeof module === "object" && module && module.exports) {
    module.exports = api;
  }
  if (root) {
    root.PWBContract = api;
  }
})(typeof globalThis !== "undefined" ? globalThis : self, function () {
  "use strict";

  const SCHEMA_VERSION = "proxy-workbench-browser-groups/1";
  const SETTINGS_SCHEMA = "proxy-workbench-browser-settings/1";
  const DURATIONS = Object.freeze([0, 5, 15, 30, 60, 120, 240, 480]);
  const MAX_SITES = 200;
  const LOOPBACK_HOST = "127.0.0.1";
  const MAX_GROUPS = 200;
  const MAX_FILE_BYTES = 262144;
  const ALLOWED_SCHEMES = Object.freeze(["http", "socks5"]);
  const TOP_KEYS = Object.freeze(["schema", "exported_at", "groups"]);
  const GROUP_KEYS = Object.freeze([
    "id",
    "name",
    "country",
    "host",
    "port",
    "scheme",
    "exit_ip",
  ]);
  const EXIT_IP_KEYS = Object.freeze([
    "address",
    "confirmed",
    "source",
    "measured_at",
  ]);
  const FORBIDDEN_KEYS = new Set([
    "password",
    "passwd",
    "pwd",
    "token",
    "secret",
    "auth",
    "authorization",
    "cookie",
    "cookies",
    "key",
    "api_key",
    "apikey",
    "username",
    "user",
    "credentials",
    "credential",
    "upstream",
    "remote",
    "pac_url",
  ]);

  const GROUP_ID_RE = /^[A-Za-z0-9._-]{1,64}$/;
  const COUNTRY_RE = /^[A-Z]{2}$/;
  const CONTROL_CHAR_RE = /[\x00-\x1f\x7f]/;
  const CREDENTIAL_TEXT_RE =
    /(:\/\/|@|\bBearer\s+[A-Za-z0-9_+./=-]+|\bBasic\s+[A-Za-z0-9+/]{8,}={0,2}|\bpw[gk]_[A-Za-z0-9_-]{8,}|\b(?:password|passwd|token|secret|api_key)\s*[:=])/i;

  function isPlainObject(value) {
    if (!value || typeof value !== "object" || Array.isArray(value)) {
      return false;
    }
    if (Object.prototype.toString.call(value) !== "[object Object]") {
      return false;
    }
    const proto = Object.getPrototypeOf(value);
    return proto === null || Object.getPrototypeOf(proto) === null;
  }

  function hasOnlyKeys(obj, allowed) {
    const allowedSet = new Set(allowed);
    for (const k of Object.keys(obj)) {
      if (!allowedSet.has(k)) {
        return false;
      }
    }
    return true;
  }

  function hasForbiddenKey(value, depth) {
    const level = typeof depth === "number" ? depth : 0;
    if (level > 16 || value === null || typeof value !== "object") {
      return false;
    }
    if (Array.isArray(value)) {
      for (let i = 0; i < value.length; i += 1) {
        if (hasForbiddenKey(value[i], level + 1)) {
          return true;
        }
      }
      return false;
    }
    for (const k of Object.keys(value)) {
      if (FORBIDDEN_KEYS.has(String(k).toLowerCase())) {
        return true;
      }
      if (hasForbiddenKey(value[k], level + 1)) {
        return true;
      }
    }
    return false;
  }

  function containsCredentialLikeText(value) {
    if (typeof value !== "string") {
      return false;
    }
    return CONTROL_CHAR_RE.test(value) || CREDENTIAL_TEXT_RE.test(value);
  }

  function isValidIpv4(value) {
    if (typeof value !== "string" || value.length < 7 || value.length > 15) {
      return false;
    }
    const parts = value.split(".");
    if (parts.length !== 4) {
      return false;
    }
    for (let i = 0; i < 4; i += 1) {
      const part = parts[i];
      if (!/^(?:0|[1-9]\d{0,2})$/.test(part)) {
        return false;
      }
      const n = Number(part);
      if (n < 0 || n > 255) {
        return false;
      }
    }
    return true;
  }

  function isValidIpv6(value) {
    if (typeof value !== "string" || value.length < 2 || value.length > 45) {
      return false;
    }
    if (value.includes("%") || /[^0-9a-fA-F:.]/.test(value)) {
      return false;
    }
    const doubleColonParts = value.split("::");
    if (doubleColonParts.length > 2) {
      return false;
    }
    const hasCompression = doubleColonParts.length === 2;
    const leftRaw = doubleColonParts[0];
    const rightRaw = hasCompression ? doubleColonParts[1] : "";
    const leftParts = leftRaw === "" ? [] : leftRaw.split(":");
    const rightParts = rightRaw === "" ? [] : rightRaw.split(":");

    if (!hasCompression && leftParts.length < 2) {
      return false;
    }

    function countAndValidate(parts, allowIpv4Tail) {
      let groups = 0;
      for (let i = 0; i < parts.length; i += 1) {
        const part = parts[i];
        if (part === "") {
          return -1;
        }
        if (part.includes(".")) {
          if (!allowIpv4Tail || i !== parts.length - 1 || !isValidIpv4(part)) {
            return -1;
          }
          groups += 2;
        } else {
          if (!/^[0-9a-fA-F]{1,4}$/.test(part)) {
            return -1;
          }
          groups += 1;
        }
      }
      return groups;
    }

    const leftCount = countAndValidate(leftParts, !hasCompression);
    const rightCount = countAndValidate(rightParts, hasCompression);
    if (leftCount < 0 || rightCount < 0) {
      return false;
    }
    const total = leftCount + rightCount;
    return hasCompression ? total < 8 : total === 8;
  }

  function isValidIpLiteral(value) {
    return isValidIpv4(value) || isValidIpv6(value);
  }

  function utf8ByteLength(text) {
    if (typeof TextEncoder !== "undefined") {
      return new TextEncoder().encode(text).length;
    }
    if (typeof Buffer !== "undefined") {
      return Buffer.byteLength(text, "utf8");
    }
    return text.length * 3;
  }

  function validTimestamp(value) {
    if (typeof value !== "string" ||
        !/^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d{1,9})?(?:Z|\+00:00)$/.test(value)) {
      return false;
    }
    const date = new Date(value);
    return Number.isFinite(date.getTime()) && date.toISOString().slice(0, 19) === value.slice(0, 19);
  }

  function normalizeExitIp(raw) {
    if (raw === undefined || raw === null) {
      return { ok: true, value: null };
    }
    if (!isPlainObject(raw)) {
      return { ok: false, error: "invalid_exit_ip" };
    }
    if (!hasOnlyKeys(raw, EXIT_IP_KEYS)) {
      return { ok: false, error: "unknown_field" };
    }
    if (typeof raw.confirmed !== "boolean") {
      return { ok: false, error: "invalid_exit_ip" };
    }
    if (raw.source !== "local_measurement" && raw.source !== "none") {
      return { ok: false, error: "invalid_exit_ip" };
    }
    if (raw.confirmed && raw.source !== "local_measurement") {
      return { ok: false, error: "invalid_exit_ip" };
    }
    if (raw.address !== null && typeof raw.address !== "string") {
      return { ok: false, error: "invalid_exit_ip" };
    }
    let address = null;
    if (raw.address !== null) {
      const trimmed = raw.address.trim();
      if (!isValidIpLiteral(trimmed)) {
        return { ok: false, error: "invalid_exit_ip" };
      }
      address = trimmed;
    }
    if (raw.confirmed && address === null) {
      return { ok: false, error: "invalid_exit_ip" };
    }
    let measuredAt = null;
    if (raw.measured_at !== undefined && raw.measured_at !== null) {
      if (!validTimestamp(raw.measured_at)) {
        return { ok: false, error: "invalid_exit_ip" };
      }
      measuredAt = raw.measured_at.trim();
    }
    return {
      ok: true,
      value: {
        address: address,
        confirmed: raw.confirmed,
        source: raw.source,
        measured_at: measuredAt,
      },
    };
  }

  function validateGroup(raw) {
    if (!isPlainObject(raw)) {
      return { ok: false, error: "invalid_group" };
    }
    if (hasForbiddenKey(raw)) {
      return { ok: false, error: "forbidden_secret" };
    }
    if (!hasOnlyKeys(raw, GROUP_KEYS)) {
      return { ok: false, error: "unknown_field" };
    }
    if (typeof raw.id !== "string" || !GROUP_ID_RE.test(raw.id)) {
      return { ok: false, error: "invalid_group" };
    }
    if (
      typeof raw.name !== "string" ||
      raw.name.trim() !== raw.name ||
      raw.name.length < 1 ||
      raw.name.length > 80 ||
      containsCredentialLikeText(raw.name) ||
      /\S:\S/.test(raw.name)
    ) {
      return { ok: false, error: "invalid_group" };
    }
    if (
      typeof raw.country !== "string" ||
      (raw.country !== "" && !COUNTRY_RE.test(raw.country))
    ) {
      return { ok: false, error: "invalid_country" };
    }
    if (raw.host !== LOOPBACK_HOST) {
      return { ok: false, error: "non_loopback_host" };
    }
    if (
      typeof raw.port !== "number" ||
      !Number.isInteger(raw.port) ||
      raw.port < 1 ||
      raw.port > 65535
    ) {
      return { ok: false, error: "invalid_port" };
    }
    const scheme = raw.scheme === undefined ? "http" : raw.scheme;
    if (!ALLOWED_SCHEMES.includes(scheme)) {
      return { ok: false, error: "invalid_scheme" };
    }
    const exitIp = normalizeExitIp(raw.exit_ip);
    if (!exitIp.ok) {
      return exitIp;
    }
    return {
      ok: true,
      value: {
        id: raw.id,
        name: raw.name,
        country: raw.country,
        host: LOOPBACK_HOST,
        port: raw.port,
        scheme: scheme,
        exit_ip: exitIp.value,
      },
    };
  }

  // Only accept the Desktop writer's fixed local HTTP fields. CSV carries
  // no trusted group identities, upstream addresses or exit observations.
  function parseLocalPorts(text) {
    const invalid = {ok: false, error: "invalid_local_csv"};
    const lines = text.replace(/^\uFEFF/, "").replace(/\r?\n$/, "").split(/\r?\n/);
    if (lines.length < 2) return invalid;
    if (lines.length > MAX_GROUPS + 1) return {ok:false, error:"too_many_groups"};
    const separators = [",", ";", "|", "\t"].filter(value => lines[0].includes(value));
    if (separators.length !== 1) return invalid;
    const sep = separators[0];
    const columns = lines[0].split(sep).map(label => {
      if (!/^[A-Za-z]+$/.test(label)) return "";
      const key = label.toLowerCase();
      return key === "ip" ? "host" : key === "protocol" ? "scheme" : key;
    });
    const allowed = ["host", "port", "scheme", "country", "name"];
    if (!columns.includes("host") || !columns.includes("port") ||
        new Set(columns).size !== columns.length || columns.some(key => !allowed.includes(key))) return invalid;
    const groups = [];
    for (const line of lines.slice(1)) {
      const cells = line.split(sep);
      if (cells.length !== columns.length || /[\r\n]/.test(line)) return invalid;
      const get = key => cells[columns.indexOf(key)];
      const port = get("port"), name = "Local " + port;
      if (get("host") !== LOOPBACK_HOST || !/^[1-9][0-9]{0,4}$/.test(port) ||
          (columns.includes("scheme") && get("scheme") !== "http") ||
          (columns.includes("country") && !COUNTRY_RE.test(get("country"))) ||
          (columns.includes("name") && get("name") !== name)) return invalid;
      groups.push({id:"csv-" + port, port:Number(port), name, country:get("country") || "",
                   host:LOOPBACK_HOST, scheme:"http", exit_ip:null});
    }
    return {ok:true, value:{schema:SCHEMA_VERSION, groups}};
  }

  function parseGroupsImport(rawText) {
    if (typeof rawText !== "string" || rawText.trim() === "") {
      return { ok: false, error: "empty_file" };
    }
    if (utf8ByteLength(rawText) > MAX_FILE_BYTES) {
      return { ok: false, error: "file_too_large" };
    }
    const csv = /^\uFEFF?[a-zA-Z]+[,;|\t]/.test(rawText);
    let parsed;
    if (csv) {
      const local = parseLocalPorts(rawText);
      if (!local.ok) return local;
      parsed = local.value;
    } else {
      try {
        parsed = JSON.parse(rawText);
      } catch (_err) {
        return { ok: false, error: "invalid_json" };
      }
    }
    if (!isPlainObject(parsed)) {
      return { ok: false, error: "invalid_schema" };
    }
    if (hasForbiddenKey(parsed)) {
      return { ok: false, error: "forbidden_secret" };
    }
    if (!hasOnlyKeys(parsed, TOP_KEYS)) {
      return { ok: false, error: "unknown_field" };
    }
    if (parsed.schema !== SCHEMA_VERSION) {
      return { ok: false, error: "invalid_schema" };
    }
    let exportedAt = null;
    if (parsed.exported_at !== undefined && parsed.exported_at !== null) {
      if (!validTimestamp(parsed.exported_at)) {
        return { ok: false, error: "invalid_schema" };
      }
      exportedAt = parsed.exported_at.trim();
    }
    if (!Array.isArray(parsed.groups)) {
      return { ok: false, error: "invalid_schema" };
    }
    if (parsed.groups.length === 0) {
      return { ok: false, error: "no_groups" };
    }
    if (parsed.groups.length > MAX_GROUPS) {
      return { ok: false, error: "too_many_groups" };
    }

    const groups = [];
    const seenIds = new Set();
    const seenPorts = new Set();
    for (let i = 0; i < parsed.groups.length; i += 1) {
      const check = validateGroup(parsed.groups[i]);
      if (!check.ok) {
        return check;
      }
      if (seenIds.has(check.value.id)) {
        return { ok: false, error: "duplicate_id" };
      }
      if (seenPorts.has(check.value.port)) {
        return { ok: false, error: "duplicate_port" };
      }
      seenIds.add(check.value.id);
      seenPorts.add(check.value.port);
      groups.push(check.value);
    }

    return {
      ok: true,
      exportedAt: exportedAt,
      groups: groups,
      ...(csv ? {localCSV:true} : {}),
    };
  }

  function formatExitIp(group) {
    if (
      group &&
      group.exit_ip &&
      group.exit_ip.confirmed === true &&
      group.exit_ip.source === "local_measurement" &&
      typeof group.exit_ip.address === "string" &&
      isValidIpLiteral(group.exit_ip.address)
    ) {
      return {
        known: true,
        address: group.exit_ip.address,
        measuredAt: group.exit_ip.measured_at || null,
      };
    }
    return {
      known: false,
      address: null,
      measuredAt: null,
    };
  }

  function listCountries(groups) {
    const codes = new Set();
    let hasEmpty = false;
    for (let i = 0; i < groups.length; i += 1) {
      const code = groups[i].country;
      if (code === "") {
        hasEmpty = true;
      } else if (COUNTRY_RE.test(code)) {
        codes.add(code);
      }
    }
    const sorted = Array.from(codes).sort();
    if (hasEmpty) {
      sorted.push("");
    }
    return sorted;
  }

  function filterGroupsByCountry(groups, country) {
    if (country === undefined || country === null || country === "ALL") {
      return groups.slice();
    }
    return groups.filter(function (g) {
      return g.country === country;
    });
  }

  // There is no field for an active session, measured exit, PAC source,
  // credential, browser configuration or history in the interchange format.
  function settingsDocument(state) {
    return {
      schema: SETTINGS_SCHEMA,
      groups: state.groups.map(({id, name, country, host, port, scheme}) =>
        ({id, name, country, host, port, scheme})),
      sites: state.sites.map(({host, groupId}) => ({host, groupId})),
      mode: state.mode,
      durationMinutes: state.durationMinutes,
    };
  }

  function validHost(name) {
    if (typeof name !== "string" || name.length > 253 || containsCredentialLikeText(name)) return false;
    const labels = name.split(".");
    return labels.length >= 2 && /^[a-z]/.test(labels[labels.length - 1]) &&
      !/(?:^|\.)(?:localhost|local|lan|home\.arpa)$/.test(name) &&
      labels.every(part => /^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$/.test(part));
  }

  function validSites(groups, mode, sites) {
    if (!["all", "sites"].includes(mode) || !Array.isArray(sites) ||
        sites.length > MAX_SITES || (mode === "sites" && !sites.length)) return false;
    const ids = new Set(groups.map(group => group.id));
    const hosts = new Set();
    for (const site of sites) {
      if (!isPlainObject(site) || !hasOnlyKeys(site, ["host", "groupId"]) ||
          !validHost(site.host) || hosts.has(site.host) || !ids.has(site.groupId)) return false;
      hosts.add(site.host);
    }
    return true;
  }

  function parseSettings(text, allowEmpty = false) {
    if (typeof text !== "string" || !text.trim()) return {ok:false, error:"empty_file"};
    if (utf8ByteLength(text) > MAX_FILE_BYTES) return {ok:false, error:"file_too_large"};
    let doc;
    try {
      doc = JSON.parse(text);
      // Round-trip the export grammar. Ignore formatting whitespace, but
      // reject ambiguous duplicate fields, including escaped duplicates.
      const compact = text.replace(/"(?:\\.|[^"\\])*"|\s+/g, token => token[0] === '"' ? token : "");
      if (JSON.stringify(doc) !== compact) return {ok:false, error:"invalid_json"};
    } catch (_err) {
      return {ok:false, error:"invalid_json"};
    }
    if (!isPlainObject(doc) || doc.schema !== SETTINGS_SCHEMA) return {ok:false, error:"invalid_settings"};
    if (hasForbiddenKey(doc)) return {ok:false, error:"forbidden_secret"};
    if (!hasOnlyKeys(doc, ["schema", "groups", "sites", "mode", "durationMinutes"]) ||
        !DURATIONS.includes(doc.durationMinutes) || !Array.isArray(doc.groups) ||
        doc.groups.length > MAX_GROUPS || (!allowEmpty && !doc.groups.length)) {
      return {ok:false, error:"invalid_settings"};
    }
    const ids = new Set(), ports = new Set();
    for (const group of doc.groups) {
      const checked = validateGroup(group);
      if (!checked.ok) return checked;
      if (Object.hasOwn(group, "exit_ip") || !Object.hasOwn(group, "scheme") ||
          containsCredentialLikeText(group.id)) return {ok:false, error:"invalid_settings"};
      if (ids.has(group.id)) return {ok:false, error:"duplicate_id"};
      if (ports.has(group.port)) return {ok:false, error:"duplicate_port"};
      ids.add(group.id);
      ports.add(group.port);
    }
    if (!validSites(doc.groups, doc.mode, doc.sites)) return {ok:false, error:"invalid_sites"};
    return {ok:true, value:settingsDocument(doc)};
  }

  function siteScript(state) {
    if (state.mode !== "sites") return null;
    if (!validSites(state.groups, state.mode, state.sites)) throw new Error("invalid_sites");
    const groups = new Map(state.groups.map(group => [group.id, group]));
    const rules = state.sites.map(site => {
      const group = groups.get(site.groupId);
      if (!validateGroup(group).ok) throw new Error("invalid_group");
      const proxy = (group.scheme === "socks5" ? "SOCKS5 " : "PROXY ") + LOOPBACK_HOST + ":" + group.port;
      return "case " + JSON.stringify(site.host) + ":return " + JSON.stringify(proxy) + ";";
    });
    // Only the browser sees requests. No DNS helper, remote PAC or direct
    // fallback is supplied for a matched destination.
    return 'function FindProxyForURL(url,host){switch(host.toLowerCase().replace(/\\.$/,"")){' +
      rules.join("") + 'default:return "DIRECT";}}';
  }

  return Object.freeze({
    SCHEMA_VERSION: SCHEMA_VERSION,
    SETTINGS_SCHEMA,
    DURATIONS,
    settingsDocument,
    parseSettings,
    validSites,
    siteScript,
    LOOPBACK_HOST: LOOPBACK_HOST,
    MAX_GROUPS: MAX_GROUPS,
    MAX_FILE_BYTES: MAX_FILE_BYTES,
    ALLOWED_SCHEMES: ALLOWED_SCHEMES,
    isValidIpv4: isValidIpv4,
    isValidIpv6: isValidIpv6,
    isValidIpLiteral: isValidIpLiteral,
    containsCredentialLikeText: containsCredentialLikeText,
    hasForbiddenKey: hasForbiddenKey,
    validateGroup: validateGroup,
    parseGroupsImport: parseGroupsImport,
    formatExitIp: formatExitIp,
    listCountries: listCountries,
    filterGroupsByCountry: filterGroupsByCountry,
  });
});
