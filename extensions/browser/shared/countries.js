// SPDX-License-Identifier: AGPL-3.0-only
(function (root, factory) {
  const common = typeof module === 'object' && module.exports;
  const api = factory(common ? require('./list.js') : root.PwbList,
    common ? require('./pac.js') : root.PwbPac);
  if (common) module.exports = api;
  root.PwbCountries = api;
})(typeof globalThis !== 'undefined' ? globalThis : this, function (list, pac) {
  'use strict';

  const MAX_SITES = 20;
  const MAX_TABS = 20;
  const MAX_BACKUPS = 3;

  // Schema of packaging/fresh_proxy_countries.py. Counts alone never identify an exit.
  function readCatalog(doc, allowPrivate = false) {
    if (doc?.schema !== 1 || typeof doc.checked_at !== 'string' ||
        !/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$/.test(doc.checked_at) ||
        !Number.isFinite(Date.parse(doc.checked_at)) ||
        new Date(doc.checked_at).toISOString() !== doc.checked_at.replace('Z', '.000Z') ||
        !doc.countries || typeof doc.countries !== 'object' || Array.isArray(doc.countries)) return null;
    const entries = [];
    const seen = new Set();
    const countries = {};
    for (const [country, rows] of Object.entries(doc.countries)) {
      if (!/^[A-Z]{2}$/.test(country) || !Array.isArray(rows)) continue;
      for (const row of rows.slice(0, 30)) {
        if (!['http', 'socks5'].includes(row?.kind) || typeof row.address !== 'string' ||
            row.address.length > 21 || !Number.isInteger(row.ms) || row.ms < 1 || row.ms > 60000) continue;
        const proxy = list.parseProxyLine(row.kind + '://' + row.address, { allowPrivate });
        if (!proxy || proxy.address !== row.address || seen.has(proxy.address)) continue;
        if (entries.length >= 1000) return null;
        seen.add(proxy.address);
        entries.push({ ...proxy, country, delay: row.ms });
        countries[country] = (countries[country] || 0) + 1;
      }
    }
    if (!entries.length) return null;
    entries.sort((a, b) => a.delay - b.delay);
    return { entries, metadata: { countries, checkedAt: doc.checked_at, published: entries.length } };
  }

  // Only rebuild endpoints from validated fields, including after an MV3 wake.
  function readCache(raw, allowPrivate = false) {
    if (!Array.isArray(raw?.entries) || !raw.entries.length || raw.entries.length > 1000 ||
        !Number.isSafeInteger(raw.fetchedAt) || raw.fetchedAt > Date.now()) return null;
    const entries = [];
    for (const row of raw.entries) {
      if (!['http', 'socks5'].includes(row?.kind) || typeof row.address !== 'string' ||
          row.address.length > 21) return null;
      const proxy = list.parseProxyLine(row.kind + '://' + row.address, { allowPrivate });
      if (!proxy || proxy.address !== row.address) return null;
      proxy.country = list.validCountry(row.country);
      proxy.delay = Number.isSafeInteger(row.delay) && row.delay > 0 ? row.delay : null;
      entries.push(proxy);
    }
    const metadata = { countries: {}, checkedAt: null };
    if (typeof raw.metadata?.checkedAt === 'string') metadata.checkedAt = raw.metadata.checkedAt.slice(0, 40);
    for (const [code, count] of Object.entries(raw.metadata?.countries || {})) {
      if (/^[A-Z]{2}$/.test(code) && Number.isSafeInteger(count) && count > 0) metadata.countries[code] = count;
    }
    return { entries, metadata, fetchedAt: raw.fetchedAt };
  }

  function parseSites(raw) {
    if (raw === undefined) return [];
    if (!Array.isArray(raw) || raw.length > MAX_SITES) return null;
    const rules = new Map();
    for (const row of raw) {
      if (typeof row?.site !== 'string' || row.site.length > 254 ||
          typeof row.country !== 'string' || !/^[a-zA-Z]{2}$/.test(row.country)) return null;
      const site = list.normalizeDomain(row.site);
      if (!site || site !== row.site.toLowerCase() || pac.isLocalOrPrivateHost(site) ||
          rules.has(site) || pac.hostMatchesDomain('www.gstatic.com', site)) return null;
      rules.set(site, { site, country: row.country.toUpperCase() });
    }
    return [...rules.values()].sort((a, b) => b.site.length - a.site.length);
  }

  function readLines(text) {
    if (typeof text !== 'string' || text.length > 5400) return null;
    const rows = [];
    for (const line of text.split('\n')) {
      if (!line.trim()) continue;
      const [site, country, extra] = line.trim().split(/\s+/);
      if (extra) return null;
      rows.push({ site, country });
    }
    return parseSites(rows);
  }

  function candidates(entries, country, exclude = []) {
    return list.chooseCandidates(entries.filter((row) => row?.country === country),
      { country, exclude, limit: MAX_BACKUPS + 1 }).candidates;
  }

  function routes(rules, entries, exclude) {
    return rules.map(({ site, country }) => ({
      site, country, proxies: candidates(entries, country, exclude),
    }));
  }

  function restoreRoutes(rules, stored, allowPrivate) {
    const saved = Array.isArray(stored) ? stored.slice(0, MAX_SITES) : [];
    return (parseSites(rules) || []).map(({ site, country }) => {
      const row = saved.find((item) => item?.site === site && item.country === country);
      const cache = readCache({ entries: row?.proxies, fetchedAt: 0 }, allowPrivate);
      return { site, country, proxies: candidates(cache?.entries || [], country) };
    });
  }

  return { MAX_TABS, readCatalog, readCache, parseSites, readLines, candidates, routes, restoreRoutes };
});
