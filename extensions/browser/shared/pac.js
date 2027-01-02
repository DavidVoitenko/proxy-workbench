// SPDX-License-Identifier: AGPL-3.0-only
(function (root, factory) {
  const listMod = typeof module === 'object' && module.exports
    ? require('./list.js')
    : root.PwbList;
  const mod = factory(listMod);
  if (typeof module === 'object' && module.exports) {
    module.exports = mod;
  }
  root.PwbPac = mod;
})(typeof globalThis !== 'undefined' ? globalThis : this, function (PwbList) {
  'use strict';

  const LOCAL_SUFFIXES = Object.freeze([
    '.localhost',
    '.local',
    '.localdomain',
    '.lan',
    '.home',
    '.home.arpa',
    '.internal',
    '.corp',
  ]);

  // An invalid PAC port can be discarded by the browser.
  const BLOCK_DIRECTIVE = 'PROXY 127.0.0.1:1';

  function stripBrackets(host) {
    let clean = String(host || '').trim().toLowerCase();
    if (clean.startsWith('[') && clean.endsWith(']')) {
      clean = clean.slice(1, -1);
    }
    const zoneIdx = clean.indexOf('%');
    if (zoneIdx !== -1) clean = clean.slice(0, zoneIdx);
    if (clean.endsWith('.')) clean = clean.slice(0, -1);
    return clean;
  }

  function sameHost(a, b) {
    const [left, right] = [a, b].map((host) => {
      const clean = stripBrackets(host);
      return PwbList.normalizeProxyHost(clean) || clean;
    });
    return left === right;
  }

  function expandIPv6(raw) {
    let h = String(raw || '').trim().toLowerCase();
    if (!h || !h.includes(':')) return null;
    let v4 = null;
    if (h.includes('.')) {
      const lastColon = h.lastIndexOf(':');
      const octets = PwbList.parseIPv4Octets(h.slice(lastColon + 1));
      if (!octets) return null;
      v4 = [(octets[0] << 8) | octets[1], (octets[2] << 8) | octets[3]];
      h = h.slice(0, lastColon);
      if (h.endsWith(':')) h += ':';
    }
    const halves = h.split('::');
    if (halves.length > 2) return null;
    const left = halves[0] ? halves[0].split(':') : [];
    const right = halves.length === 2 && halves[1] ? halves[1].split(':') : [];
    const target = v4 ? 6 : 8;
    const out = [];
    for (const part of left) {
      if (!/^[0-9a-f]{1,4}$/.test(part)) return null;
      out.push(parseInt(part, 16));
    }
    if (halves.length === 2) {
      const missing = target - left.length - right.length;
      if (missing < 1) return null;
      for (let i = 0; i < missing; i += 1) out.push(0);
    } else if (left.length + right.length !== target) {
      return null;
    }
    for (const part of right) {
      if (!/^[0-9a-f]{1,4}$/.test(part)) return null;
      out.push(parseInt(part, 16));
    }
    if (v4) out.push(v4[0], v4[1]);
    return out.length === 8 ? out : null;
  }

  function embeddedV4(hi, lo) {
    return `${(hi >> 8) & 255}.${hi & 255}.${(lo >> 8) & 255}.${lo & 255}`;
  }

  function isLocalOrPrivateIPv6(host) {
    const h = stripBrackets(host);
    if (!h.includes(':')) return false;
    const g = expandIPv6(h);
    if (!g) {
      const first = h.split(':')[0] || '';
      if (/^[0-9a-f]{1,4}$/.test(first)) {
        const value = parseInt(first, 16);
        if (value >= 0xfe80 && value <= 0xfebf) return true;
        if (value >= 0xfc00 && value <= 0xfdff) return true;
        if (value >= 0xff00 && value <= 0xffff) return true;
      }
      return false;
    }
    const zeroPrefix5 = g[0] === 0 && g[1] === 0 && g[2] === 0 && g[3] === 0 && g[4] === 0;
    if (zeroPrefix5 && g[5] === 0 && g[6] === 0 && (g[7] === 0 || g[7] === 1)) return true; // :: and ::1
    if (zeroPrefix5 && g[5] === 0xffff) return PwbList.isPrivateOrReservedIPv4(embeddedV4(g[6], g[7])); // ::ffff:0:0/96
    if (g[0] === 0x0064 && g[1] === 0xff9b) {
      if (g[2] === 0 && g[3] === 0 && g[4] === 0 && g[5] === 0) {
        return PwbList.isPrivateOrReservedIPv4(embeddedV4(g[6], g[7])); // 64:ff9b::/96 NAT64
      }
      if (g[2] === 0x0001) return true; // 64:ff9b:1::/48 local-use NAT64
    }
    if (g[0] === 0x2002) return PwbList.isPrivateOrReservedIPv4(embeddedV4(g[1], g[2])); // 2002::/16 6to4
    if ((g[0] & 0xffc0) === 0xfe80) return true; // fe80::/10 link-local
    if ((g[0] & 0xfe00) === 0xfc00) return true; // fc00::/7 ULA
    if ((g[0] & 0xff00) === 0xff00) return true; // ff00::/8 multicast
    if (g[0] === 0x0100 && g[1] === 0 && g[2] === 0 && g[3] === 0) return true; // 100::/64 discard
    if (g[0] === 0x2001 && g[1] === 0x0db8) return true; // 2001:db8::/32 documentation
    return false;
  }

  function isLocalOrPrivateHost(rawHost) {
    const host = stripBrackets(rawHost);
    if (!host) return true;
    if (host === 'localhost') return true;
    for (const suffix of LOCAL_SUFFIXES) {
      if (host.endsWith(suffix)) return true;
    }
    if (host.includes(':')) {
      return isLocalOrPrivateIPv6(host);
    }
    if (PwbList.parseIPv4Octets(host)) {
      return PwbList.isPrivateOrReservedIPv4(host);
    }
    if (!host.includes('.')) return true;
    return false;
  }

  function hostMatchesDomain(rawHost, rawDomain) {
    const host = stripBrackets(rawHost);
    const domain = stripBrackets(rawDomain);
    if (!host || !domain) return false;
    return host === domain || host.endsWith('.' + domain);
  }

  function isEncryptedUrl(url) {
    const lower = String(url || '').trim().toLowerCase();
    return lower.startsWith('https://') || lower.startsWith('wss://');
  }

  function safeProxyDirective(proxy) {
    if (!proxy || typeof proxy !== 'object') {
      throw new Error('Invalid proxy configuration');
    }
    const kind = String(proxy.kind || proxy.scheme || 'http').toLowerCase();
    if (kind !== 'http' && kind !== 'socks5') {
      throw new Error('Unsupported proxy kind');
    }
    const host = PwbList.normalizeProxyHost(proxy.host);
    const port = PwbList.validPort(proxy.port);
    if (!host || !port) {
      throw new Error('Invalid proxy host or port');
    }
    const formattedHost = host.includes(':') ? `[${host}]` : host;
    return kind === 'socks5' ? `SOCKS5 ${formattedHost}:${port}` : `PROXY ${formattedHost}:${port}`;
  }

  function normalizeDomainArray(items) {
    const seen = new Set();
    const out = [];
    if (!Array.isArray(items)) return out;
    for (const item of items) {
      const normalized = PwbList.normalizeDomain(String(item || ''));
      if (normalized && !seen.has(normalized)) {
        seen.add(normalized);
        out.push(normalized);
      }
    }
    return out;
  }

  function normalizeTestUrl(testUrl) {
    if (typeof testUrl !== 'string') return '';
    const trimmed = testUrl.trim();
    if (!trimmed.toLowerCase().startsWith('https://')) return '';
    try {
      const parsed = new URL(trimmed);
      return parsed.protocol === 'https:' ? trimmed : '';
    } catch (_) {
      return '';
    }
  }

  function decideRoute(params) {
    const {
      url,
      host,
      proxy,
      isStranger = true,
      mode = 'all',
      sites = [],
      bypass = [],
      testUrl = '',
    } = params || {};

    const directive = params.blocked ? BLOCK_DIRECTIVE : safeProxyDirective(proxy);
    const cleanUrl = String(url || '');
    const lowerUrl = cleanUrl.toLowerCase();
    const cleanHost = stripBrackets(host);
    const cleanTestUrl = normalizeTestUrl(testUrl);

    if (!params.blocked && cleanTestUrl && isEncryptedUrl(cleanUrl)) {
      const lowerTest = cleanTestUrl.toLowerCase();
      if (lowerUrl === lowerTest || lowerUrl.startsWith(lowerTest + '?')) {
        return { action: 'proxy', directive, reason: 'probe' };
      }
    }

    if (isLocalOrPrivateHost(cleanHost)) {
      return { action: 'direct', directive: 'DIRECT', reason: 'local' };
    }

    const bypassList = normalizeDomainArray(bypass);
    for (const domain of bypassList) {
      if (hostMatchesDomain(cleanHost, domain)) {
        return { action: 'direct', directive: 'DIRECT', reason: 'bypass' };
      }
    }

    if (mode === 'tab' && (!Number.isInteger(params.tabId) || params.tabId < 0 || params.requestTabId !== params.tabId)) {
      return { action: 'direct', directive: 'DIRECT', reason: 'other_tab' };
    }
    const rule = isStranger && (params.tabRoute ||
      params.countryRoutes?.find((row) => hostMatchesDomain(cleanHost, row.site)));
    if (!rule && mode === 'sites') {
      const siteList = normalizeDomainArray(sites);
      let matched = false;
      for (const domain of siteList) {
        if (hostMatchesDomain(cleanHost, domain)) {
          matched = true;
          break;
        }
      }
      if (!matched) {
        return { action: 'direct', directive: 'DIRECT', reason: 'not_listed' };
      }
    }

    if (isStranger && !isEncryptedUrl(cleanUrl)) {
      return { action: 'block_http', directive: BLOCK_DIRECTIVE, reason: 'plain_http_blocked' };
    }

    if (rule) {
      if (!rule.proxies.length) return { action: 'block', directive: BLOCK_DIRECTIVE, reason: 'no_country' };
      return { action: 'proxy', directive: rule.proxies.map(safeProxyDirective).join('; '),
        proxies: rule.proxies, reason: 'country' };
    }
    if (params.blocked || params.probeOnly) {
      return { action: 'block', directive: BLOCK_DIRECTIVE, reason: 'failover' };
    }
    return { action: 'proxy', directive, reason: 'proxied' };
  }

  function buildPacScript(config) {
    if (config?.mode === 'tab') throw new Error('unsupported_scope');
    const directive = config?.blocked ? BLOCK_DIRECTIVE : safeProxyDirective(config && config.proxy);
    const isStranger = config && config.isStranger !== false;
    const mode = config && config.mode === 'sites' ? 'sites' : 'all';
    const sites = normalizeDomainArray(config && config.sites);
    const bypass = normalizeDomainArray(config && config.bypass);
    const testUrl = normalizeTestUrl(config && config.testUrl);

    const payload = {
      proxy: directive,
      probeOnly: Boolean(config.probeOnly),
      countries: isStranger ? (config.countryRoutes || []).map(({ site, proxies }) => ({
        site, directive: proxies.map(safeProxyDirective).join('; ') || BLOCK_DIRECTIVE,
      })) : [],
      block: BLOCK_DIRECTIVE,
      isStranger,
      mode,
      sites,
      bypass,
      localSuffixes: LOCAL_SUFFIXES,
      testUrl: testUrl.toLowerCase(),
      testOrigin: testUrl ? new URL(testUrl).origin.toLowerCase() + '/' : '',
    };

    const json = JSON.stringify(payload);
    return [
      '(function () {',
      '  var CFG = ' + json + ';',
      '  function stripHost(h) {',
      '    var s = String(h || "").toLowerCase();',
      '    if (s.charAt(0) === "[" && s.charAt(s.length - 1) === "]") s = s.slice(1, -1);',
      '    var z = s.indexOf("%");',
      '    if (z !== -1) s = s.slice(0, z);',
      '    if (s.charAt(s.length - 1) === ".") s = s.slice(0, -1);',
      '    return s;',
      '  }',
      '  function parseV4(h) {',
      '    var p = h.split(".");',
      '    if (p.length !== 4) return null;',
      '    var out = [];',
      '    for (var i = 0; i < 4; i++) {',
      '      if (!/^\\d{1,3}$/.test(p[i])) return null;',
      '      if (p[i].length > 1 && p[i].charAt(0) === "0") return null;',
      '      var n = parseInt(p[i], 10);',
      '      if (n < 0 || n > 255) return null;',
      '      out.push(n);',
      '    }',
      '    return out;',
      '  }',
      '  function isPrivateV4(ip) {',
      '    var o = parseV4(ip);',
      '    if (!o) return false;',
      '    var a = o[0], b = o[1], c = o[2];',
      '    if (a === 0 || a === 10 || a === 127 || a >= 224) return true;',
      '    if (a === 100 && b >= 64 && b <= 127) return true;',
      '    if (a === 169 && b === 254) return true;',
      '    if (a === 172 && b >= 16 && b <= 31) return true;',
      '    if (a === 192 && b === 168) return true;',
      '    if (a === 192 && b === 0 && (c === 0 || c === 2)) return true;',
      '    if (a === 198 && (b === 18 || b === 19)) return true;',
      '    if (a === 198 && b === 51 && c === 100) return true;',
      '    if (a === 203 && b === 0 && c === 113) return true;',
      '    return false;',
      '  }',
      '  function expandV6(raw) {',
      '    var h = String(raw || "").toLowerCase();',
      '    if (!h || h.indexOf(":") === -1) return null;',
      '    var v4 = null;',
      '    if (h.indexOf(".") !== -1) {',
      '      var lastColon = h.lastIndexOf(":");',
      '      var oct = parseV4(h.slice(lastColon + 1));',
      '      if (!oct) return null;',
      '      v4 = [(oct[0] << 8) | oct[1], (oct[2] << 8) | oct[3]];',
      '      h = h.slice(0, lastColon);',
      '      if (h.charAt(h.length - 1) === ":") h += ":";',
      '    }',
      '    var halves = h.split("::");',
      '    if (halves.length > 2) return null;',
      '    var left = halves[0] ? halves[0].split(":") : [];',
      '    var right = halves.length === 2 && halves[1] ? halves[1].split(":") : [];',
      '    var target = v4 ? 6 : 8;',
      '    var out = [], i, part;',
      '    for (i = 0; i < left.length; i++) {',
      '      part = left[i];',
      '      if (!/^[0-9a-f]{1,4}$/.test(part)) return null;',
      '      out.push(parseInt(part, 16));',
      '    }',
      '    if (halves.length === 2) {',
      '      var missing = target - left.length - right.length;',
      '      if (missing < 1) return null;',
      '      for (i = 0; i < missing; i++) out.push(0);',
      '    } else if (left.length + right.length !== target) {',
      '      return null;',
      '    }',
      '    for (i = 0; i < right.length; i++) {',
      '      part = right[i];',
      '      if (!/^[0-9a-f]{1,4}$/.test(part)) return null;',
      '      out.push(parseInt(part, 16));',
      '    }',
      '    if (v4) { out.push(v4[0]); out.push(v4[1]); }',
      '    return out.length === 8 ? out : null;',
      '  }',
      '  function v4From(hi, lo) {',
      '    return ((hi >> 8) & 255) + "." + (hi & 255) + "." + ((lo >> 8) & 255) + "." + (lo & 255);',
      '  }',
      '  function isPrivateV6(h) {',
      '    var g = expandV6(h);',
      '    if (!g) {',
      '      var first = h.split(":")[0];',
      '      if (/^[0-9a-f]{1,4}$/.test(first)) {',
      '        var v = parseInt(first, 16);',
      '        if ((v >= 0xfe80 && v <= 0xfebf) || (v >= 0xfc00 && v <= 0xfdff) || (v >= 0xff00 && v <= 0xffff)) return true;',
      '      }',
      '      return false;',
      '    }',
      '    var z5 = g[0] === 0 && g[1] === 0 && g[2] === 0 && g[3] === 0 && g[4] === 0;',
      '    if (z5 && g[5] === 0 && g[6] === 0 && (g[7] === 0 || g[7] === 1)) return true;',
      '    if (z5 && g[5] === 0xffff) return isPrivateV4(v4From(g[6], g[7]));',
      '    if (g[0] === 0x0064 && g[1] === 0xff9b) {',
      '      if (g[2] === 0 && g[3] === 0 && g[4] === 0 && g[5] === 0) return isPrivateV4(v4From(g[6], g[7]));',
      '      if (g[2] === 0x0001) return true;',
      '    }',
      '    if (g[0] === 0x2002) return isPrivateV4(v4From(g[1], g[2]));',
      '    if ((g[0] & 0xffc0) === 0xfe80) return true;',
      '    if ((g[0] & 0xfe00) === 0xfc00) return true;',
      '    if ((g[0] & 0xff00) === 0xff00) return true;',
      '    if (g[0] === 0x0100 && g[1] === 0 && g[2] === 0 && g[3] === 0) return true;',
      '    if (g[0] === 0x2001 && g[1] === 0x0db8) return true;',
      '    return false;',
      '  }',
      '  function isLocalHost(h) {',
      '    if (!h || h === "localhost") return true;',
      '    for (var i = 0; i < CFG.localSuffixes.length; i++) {',
      '      var suf = CFG.localSuffixes[i];',
      '      if (h.length >= suf.length && h.slice(h.length - suf.length) === suf) return true;',
      '    }',
      '    if (h.indexOf(":") !== -1) return isPrivateV6(h);',
      '    if (parseV4(h)) return isPrivateV4(h);',
      '    if (h.indexOf(".") === -1) return true;',
      '    return false;',
      '  }',
      '  function matchesDomain(h, d) {',
      '    if (!h || !d) return false;',
      '    return h === d || (h.length > d.length && h.slice(h.length - d.length - 1) === "." + d);',
      '  }',
      '  function matchesAny(h, list) {',
      '    for (var i = 0; i < list.length; i++) {',
      '      if (matchesDomain(h, list[i])) return true;',
      '    }',
      '    return false;',
      '  }',
      '  function isEncrypted(u) {',
      '    return u.indexOf("https://") === 0 || u.indexOf("wss://") === 0;',
      '  }',
      '  globalThis.FindProxyForURL = function FindProxyForURL(url, host) {',
      '    var u = String(url || "").toLowerCase();',
      '    var h = stripHost(host);',
      '    if (CFG.testUrl && isEncrypted(u) && (u === CFG.testOrigin || u === CFG.testUrl || u.indexOf(CFG.testUrl + "?") === 0)) {',
      '      return CFG.proxy;',
      '    }',
      '    if (isLocalHost(h)) return "DIRECT";',
      '    if (matchesAny(h, CFG.bypass)) return "DIRECT";',
      '    for (var i = 0; i < CFG.countries.length; i++) {',
      '      var rule = CFG.countries[i];',
      '      if (matchesDomain(h, rule.site)) return isEncrypted(u) ? rule.directive : CFG.block;',
      '    }',
      '    if (CFG.mode === "sites" && !matchesAny(h, CFG.sites)) return "DIRECT";',
      '    if (CFG.probeOnly) return CFG.block;',
      '    if (CFG.isStranger && !isEncrypted(u)) return CFG.block;',
      '    return CFG.proxy;',
      '  };',
      '})();',
      'function FindProxyForURL(url, host) {',
      '  return globalThis.FindProxyForURL(url, host);',
      '}',
    ].join('\n');
  }

  return {
    BLOCK_DIRECTIVE,
    stripBrackets,
    sameHost,
    isLocalOrPrivateIPv6,
    isLocalOrPrivateHost,
    hostMatchesDomain,
    isEncryptedUrl,
    safeProxyDirective,
    decideRoute,
    buildPacScript,
  };
});
