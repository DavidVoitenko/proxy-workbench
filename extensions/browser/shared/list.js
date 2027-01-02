// SPDX-License-Identifier: AGPL-3.0-only
(function (root, factory) {
  const mod = factory();
  if (typeof module === 'object' && module.exports) {
    module.exports = mod;
  }
  root.PwbList = mod;
})(typeof globalThis !== 'undefined' ? globalThis : this, function () {
  'use strict';

  const SCHEME_MAP = Object.freeze({
    http: 'http',
    https: 'http',
    socks5: 'socks5',
    socks5h: 'socks5',
    socks5a: 'socks5',
  });

  const COUNTRY_RE = /^[A-Z]{2}$/;
  const DOMAIN_RE = /^(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$/;
  const HOST_LABEL_RE = /^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?(?:\.[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?)*$/;

  function parseIPv4Octets(host) {
    if (typeof host !== 'string') return null;
    const parts = host.split('.');
    if (parts.length !== 4) return null;
    const octets = [];
    for (const part of parts) {
      if (!/^\d{1,3}$/.test(part)) return null;
      if (part.length > 1 && part.startsWith('0')) return null;
      const n = Number(part);
      if (n < 0 || n > 255) return null;
      octets.push(n);
    }
    return octets;
  }

  function isPrivateOrReservedIPv4(ip) {
    const o = parseIPv4Octets(ip);
    if (!o) return true;
    const [a, b, c] = o;
    if (a === 0) return true; // 0.0.0.0/8
    if (a === 10) return true; // 10.0.0.0/8
    if (a === 100 && b >= 64 && b <= 127) return true; // 100.64.0.0/10 CGNAT
    if (a === 127) return true; // 127.0.0.0/8 loopback
    if (a === 169 && b === 254) return true; // 169.254.0.0/16 link-local
    if (a === 172 && b >= 16 && b <= 31) return true; // 172.16.0.0/12
    if (a === 192 && b === 0 && c === 0) return true; // 192.0.0.0/24
    if (a === 192 && b === 0 && c === 2) return true; // 192.0.2.0/24 TEST-NET-1
    if (a === 192 && b === 168) return true; // 192.168.0.0/16
    if (a === 198 && (b === 18 || b === 19)) return true; // 198.18.0.0/15 benchmark
    if (a === 198 && b === 51 && c === 100) return true; // 198.51.100.0/24 TEST-NET-2
    if (a === 203 && b === 0 && c === 113) return true; // 203.0.113.0/24 TEST-NET-3
    if (a >= 224) return true; // 224.0.0.0/4 multicast + 240.0.0.0/4 reserved
    return false;
  }

  function hasControlChars(text) {
    for (let i = 0; i < text.length; i++) {
      if (text.charCodeAt(i) < 0x20 || text.charCodeAt(i) === 0x7f) return true;
    }
    return false;
  }

  function validPort(portValue) {
    const str = String(portValue).trim();
    if (!/^\d{1,5}$/.test(str)) return null;
    const n = Number(str);
    if (!Number.isInteger(n) || n < 1 || n > 65535) return null;
    return n;
  }

  function validCountry(code) {
    if (typeof code !== 'string') return null;
    const upper = code.trim().toUpperCase();
    return COUNTRY_RE.test(upper) ? upper : null;
  }

  function parseProxyLine(line, options = {}) {
    const allowPrivate = Boolean(options.allowPrivate);
    if (typeof line !== 'string') return null;
    let raw = line.trim();
    if (!raw || raw.startsWith('#') || raw.startsWith('//')) return null;

    let country = null;
    const hashIdx = raw.indexOf('#');
    if (hashIdx !== -1) {
      const tag = raw.slice(hashIdx + 1).trim();
      const firstToken = tag.split(/\s+/)[0] || '';
      country = validCountry(firstToken);
      raw = raw.slice(0, hashIdx).trim();
    }
    if (!raw || raw.includes('@') || /\s/.test(raw) || hasControlChars(raw)) return null;

    let kind = 'http';
    let hostPort = raw;
    const schemeSep = raw.indexOf('://');
    if (schemeSep !== -1) {
      const scheme = raw.slice(0, schemeSep).toLowerCase();
      if (!Object.prototype.hasOwnProperty.call(SCHEME_MAP, scheme)) return null;
      kind = SCHEME_MAP[scheme];
      hostPort = raw.slice(schemeSep + 3);
      if (hostPort.endsWith('/')) hostPort = hostPort.slice(0, -1);
      if (hostPort.includes('/') || hostPort.includes('?') || hostPort.includes('#')) return null;
    } else if (raw.includes('/') || raw.includes('?') || raw.includes('#')) {
      return null;
    }

    const colonIdx = hostPort.indexOf(':');
    if (colonIdx === -1 || hostPort.indexOf(':', colonIdx + 1) !== -1) return null;
    const host = hostPort.slice(0, colonIdx);
    const portText = hostPort.slice(colonIdx + 1);
    const port = validPort(portText);
    if (!port) return null;

    const octets = parseIPv4Octets(host);
    if (!octets) return null;
    const canonicalIp = octets.join('.');
    if (!allowPrivate && isPrivateOrReservedIPv4(canonicalIp)) return null;

    return {
      kind,
      host: canonicalIp,
      port,
      address: `${canonicalIp}:${port}`,
      url: `${kind}://${canonicalIp}:${port}`,
      country,
      delay: null,
    };
  }

  function parseMetadata(doc) {
    if (!doc || typeof doc !== 'object') {
      return { checkedAt: null, published: 0, kinds: {}, countries: {}, entries: {} };
    }
    const section = doc.proxies && typeof doc.proxies === 'object' && !Array.isArray(doc.proxies)
      ? doc.proxies
      : doc;

    const countries = {};
    if (section.countries && typeof section.countries === 'object' && !Array.isArray(section.countries)) {
      for (const [key, value] of Object.entries(section.countries)) {
        const cc = validCountry(key);
        const count = Number(value);
        if (cc && Number.isFinite(count) && count > 0) {
          countries[cc] = Math.floor(count);
        }
      }
    }

    const kinds = {};
    if (section.kinds && typeof section.kinds === 'object' && !Array.isArray(section.kinds)) {
      for (const [key, value] of Object.entries(section.kinds)) {
        const count = Number(value);
        if (Number.isFinite(count) && count >= 0) {
          kinds[String(key).toLowerCase()] = Math.floor(count);
        }
      }
    }

    const entries = {};
    const listField = Array.isArray(section.entries)
      ? section.entries
      : (Array.isArray(section.items) ? section.items : []);
    for (const row of listField) {
      if (!row || typeof row !== 'object') continue;
      const addr = typeof row.address === 'string'
        ? row.address.trim()
        : (typeof row.ip === 'string' && row.port ? `${row.ip.trim()}:${row.port}` : '');
      if (!addr) continue;
      const cc = validCountry(row.country);
      const delayNum = Number(row.delay);
      entries[addr] = {
        country: cc,
        delay: Number.isFinite(delayNum) && delayNum > 0 ? Math.floor(delayNum) : null,
      };
    }

    const checkedAt = typeof section.checked_at === 'string' ? section.checked_at : null;
    const published = Number.isFinite(Number(section.published)) ? Math.floor(Number(section.published)) : 0;

    return { checkedAt, published, kinds, countries, entries };
  }

  function parseProxyList(text, metadata = null, options = {}) {
    if (typeof text !== 'string') return [];
    const metaEntries = metadata && metadata.entries && typeof metadata.entries === 'object'
      ? metadata.entries
      : {};
    const seen = new Set();
    const out = [];
    const lines = text.split(/\r?\n/);
    for (const line of lines) {
      const parsed = parseProxyLine(line, options);
      if (!parsed) continue;
      if (seen.has(parsed.address)) continue;
      seen.add(parsed.address);
      const meta = metaEntries[parsed.address];
      if (meta) {
        if (!parsed.country && meta.country) parsed.country = meta.country;
        if (meta.delay) parsed.delay = meta.delay;
      }
      out.push(parsed);
    }
    return out;
  }

  function chooseCandidates(entries, options = {}) {
    const list = Array.isArray(entries) ? entries : [];
    const limit = Number.isInteger(options.limit) && options.limit > 0 ? options.limit : 12;
    const exclude = new Set(Array.isArray(options.exclude) ? options.exclude : []);
    const metadata = options.metadata || null;
    const rawCountry = String(options.country || 'auto').trim();
    const wanted = rawCountry.toLowerCase() === 'auto' || rawCountry === ''
      ? null
      : validCountry(rawCountry);

    const available = list.filter((item) => item && !exclude.has(item.address));
    if (!wanted) {
      return {
        candidates: available.slice(0, limit),
        countryUnverified: false,
      };
    }

    const hasPerEntryCountry = list.some((item) => item && validCountry(item.country) !== null);
    if (hasPerEntryCountry) {
      const matching = available
        .filter((item) => item.country === wanted)
        .sort((a, b) => {
          const da = typeof a.delay === 'number' && a.delay > 0 ? a.delay : Number.POSITIVE_INFINITY;
          const db = typeof b.delay === 'number' && b.delay > 0 ? b.delay : Number.POSITIVE_INFINITY;
          return da - db;
        });
      return {
        candidates: matching.slice(0, limit),
        countryUnverified: false,
      };
    }

    const metaCountries = metadata && metadata.countries && typeof metadata.countries === 'object'
      ? metadata.countries
      : {};
    if (Object.keys(metaCountries).length > 0 && !metaCountries[wanted]) {
      return {
        candidates: [],
        countryUnverified: false,
      };
    }

    return {
      candidates: available.slice(0, limit),
      countryUnverified: available.length > 0,
    };
  }

  function normalizeDomain(raw) {
    if (typeof raw !== 'string') return null;
    let value = raw.trim().toLowerCase();
    if (!value || value.startsWith('#')) return null;
    if (value.includes('://')) {
      const idx = value.indexOf('://');
      value = value.slice(idx + 3);
    }
    const slashIdx = value.search(/[/?#]/);
    if (slashIdx !== -1) value = value.slice(0, slashIdx);
    const colonIdx = value.lastIndexOf(':');
    if (colonIdx !== -1 && value.indexOf(']') === -1) {
      const maybePort = value.slice(colonIdx + 1);
      if (/^\d+$/.test(maybePort)) value = value.slice(0, colonIdx);
    }
    if (value.startsWith('*.')) value = value.slice(2);
    if (value.startsWith('.')) value = value.slice(1);
    if (value.endsWith('.')) value = value.slice(0, -1);
    // Names in other letters reach the browser as xn--...
    if (/[^\x00-\x7f]/.test(value) && !/[@\\%]/.test(value)) {
      try {
        value = new URL('http://' + value).hostname;
      } catch (_) {
        return null;
      }
    }
    if (!value || value.length > 253) return null;
    if (parseIPv4Octets(value)) return value;
    if (!DOMAIN_RE.test(value)) return null;
    return value;
  }

  function parseDomainList(text) {
    if (typeof text !== 'string') return [];
    const tokens = text.split(/[\s,;]+/);
    const seen = new Set();
    const out = [];
    for (const token of tokens) {
      const d = normalizeDomain(token);
      if (d && !seen.has(d)) {
        seen.add(d);
        out.push(d);
      }
    }
    return out;
  }

  // The browser names a proxy in the short form when it asks for the login.
  function normalizeIPv6(raw) {
    if (!/^[0-9a-f:.]+$/.test(raw)) return null;
    try {
      return new URL(`http://[${raw}]/`).hostname.slice(1, -1);
    } catch (_) {
      return null;
    }
  }

  function normalizeProxyHost(host) {
    if (typeof host !== 'string') return null;
    let clean = host.trim().toLowerCase();
    if (!clean || hasControlChars(clean) || /\s/.test(clean)) return null;
    if (clean.startsWith('[') && clean.endsWith(']')) {
      return normalizeIPv6(clean.slice(1, -1));
    }
    if (clean.includes(':')) return normalizeIPv6(clean);
    if (parseIPv4Octets(clean)) return parseIPv4Octets(clean).join('.');
    if (HOST_LABEL_RE.test(clean) && clean.length <= 253) return clean;
    return null;
  }

  function parseOwnProxyInput(input) {
    if (!input || typeof input !== 'object') return null;
    const rawScheme = String(input.scheme || 'http').trim().toLowerCase();
    if (!Object.prototype.hasOwnProperty.call(SCHEME_MAP, rawScheme)) return null;
    const kind = SCHEME_MAP[rawScheme];
    const host = normalizeProxyHost(input.host);
    const port = validPort(input.port);
    if (!host || !port) return null;
    const username = typeof input.username === 'string' ? input.username : '';
    const password = typeof input.password === 'string' ? input.password : '';
    if (hasControlChars(username) || hasControlChars(password)) return null;
    const displayHost = host.includes(':') ? `[${host}]` : host;
    return {
      kind,
      scheme: kind,
      host,
      port,
      address: `${displayHost}:${port}`,
      url: `${kind}://${displayHost}:${port}`,
      username,
      password,
      country: null,
      delay: null,
    };
  }

  function parseOwnProxyLine(raw) {
    if (typeof raw !== 'string') return null;
    let line = raw.trim();
    if (!line || hasControlChars(line)) return null;
    let scheme = 'http';
    const sep = line.indexOf('://');
    if (sep !== -1) {
      scheme = line.slice(0, sep).toLowerCase();
      line = line.slice(sep + 3);
    }
    if (line.endsWith('/')) line = line.slice(0, -1);
    let username = '';
    let password = '';
    const atIdx = line.lastIndexOf('@');
    if (atIdx !== -1) {
      const creds = line.slice(0, atIdx);
      line = line.slice(atIdx + 1);
      const cIdx = creds.indexOf(':');
      if (cIdx !== -1) {
        username = creds.slice(0, cIdx);
        password = creds.slice(cIdx + 1);
      } else {
        username = creds;
      }
    }
    let host = '';
    let portText = '';
    if (line.startsWith('[')) {
      const end = line.indexOf(']:');
      if (end === -1) return null;
      host = line.slice(1, end);
      portText = line.slice(end + 2);
    } else {
      const cIdx = line.lastIndexOf(':');
      if (cIdx === -1) return null;
      host = line.slice(0, cIdx);
      portText = line.slice(cIdx + 1);
    }
    return parseOwnProxyInput({ scheme, host, port: portText, username, password });
  }

  return {
    parseIPv4Octets,
    isPrivateOrReservedIPv4,
    validPort,
    validCountry,
    parseProxyLine,
    parseMetadata,
    parseProxyList,
    chooseCandidates,
    normalizeDomain,
    parseDomainList,
    normalizeProxyHost,
    parseOwnProxyInput,
    parseOwnProxyLine,
  };
});
