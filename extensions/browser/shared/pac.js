// SPDX-License-Identifier: GPL-3.0-only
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

  const BLOCK_DIRECTIVE = 'PROXY 127.0.0.1:0';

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

  function isLocalOrPrivateIPv6(host) {
    const h = stripBrackets(host);
    if (!h.includes(':')) return false;
    if (h === '::1' || h === '::' || h === '0:0:0:0:0:0:0:1' || h === '0:0:0:0:0:0:0:0') return true;
    const mapped = h.match(/^::ffff:(\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3})$/);
    if (mapped) {
      return PwbList.isPrivateOrReservedIPv4(mapped[1]);
    }
    const first = h.split(':')[0] || '';
    if (/^[0-9a-f]{1,4}$/.test(first)) {
      const value = parseInt(first, 16);
      if (value >= 0xfe80 && value <= 0xfebf) return true; // fe80::/10 link-local
      if (value >= 0xfc00 && value <= 0xfdff) return true; // fc00::/7 ULA
      if (value >= 0xff00 && value <= 0xffff) return true; // ff00::/8 multicast
    }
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
    return trimmed;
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

    const directive = safeProxyDirective(proxy);
    const cleanUrl = String(url || '');
    const lowerUrl = cleanUrl.toLowerCase();
    const cleanHost = stripBrackets(host);
    const cleanTestUrl = normalizeTestUrl(testUrl);

    if (cleanTestUrl && isEncryptedUrl(cleanUrl)) {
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

    if (mode === 'sites') {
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

    return { action: 'proxy', directive, reason: 'proxied' };
  }

  function buildPacScript(config) {
    const directive = safeProxyDirective(config && config.proxy);
    const isStranger = config && config.isStranger !== false;
    const mode = config && config.mode === 'sites' ? 'sites' : 'all';
    const sites = normalizeDomainArray(config && config.sites);
    const bypass = normalizeDomainArray(config && config.bypass);
    const testUrl = normalizeTestUrl(config && config.testUrl);

    const payload = {
      proxy: directive,
      block: BLOCK_DIRECTIVE,
      isStranger,
      mode,
      sites,
      bypass,
      localSuffixes: LOCAL_SUFFIXES,
      testUrl: testUrl.toLowerCase(),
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
      '  function isLocalHost(h) {',
      '    if (!h || h === "localhost") return true;',
      '    for (var i = 0; i < CFG.localSuffixes.length; i++) {',
      '      var suf = CFG.localSuffixes[i];',
      '      if (h.length >= suf.length && h.slice(h.length - suf.length) === suf) return true;',
      '    }',
      '    if (h.indexOf(":") !== -1) {',
      '      if (h === "::1" || h === "::" || h === "0:0:0:0:0:0:0:1" || h === "0:0:0:0:0:0:0:0") return true;',
      '      var m = h.match(/^::ffff:(\\d{1,3}\\.\\d{1,3}\\.\\d{1,3}\\.\\d{1,3})$/);',
      '      if (m) return isPrivateV4(m[1]);',
      '      var first = h.split(":")[0];',
      '      if (/^[0-9a-f]{1,4}$/.test(first)) {',
      '        var v = parseInt(first, 16);',
      '        if ((v >= 0xfe80 && v <= 0xfebf) || (v >= 0xfc00 && v <= 0xfdff) || (v >= 0xff00 && v <= 0xffff)) return true;',
      '      }',
      '      return false;',
      '    }',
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
      '    if (CFG.testUrl && isEncrypted(u) && (u === CFG.testUrl || u.indexOf(CFG.testUrl + "?") === 0)) {',
      '      return CFG.proxy;',
      '    }',
      '    if (isLocalHost(h)) return "DIRECT";',
      '    if (matchesAny(h, CFG.bypass)) return "DIRECT";',
      '    if (CFG.mode === "sites" && !matchesAny(h, CFG.sites)) return "DIRECT";',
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
    isLocalOrPrivateIPv6,
    isLocalOrPrivateHost,
    hostMatchesDomain,
    isEncryptedUrl,
    safeProxyDirective,
    decideRoute,
    buildPacScript,
  };
});
