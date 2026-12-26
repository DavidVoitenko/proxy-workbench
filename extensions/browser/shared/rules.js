// SPDX-License-Identifier: AGPL-3.0-only
(function (root) {
  'use strict';

  const MAX_BYTES = 1024 * 1024;
  const MAX_RULES = 4096;
  const L = root.PwbList;
  const P = root.PwbPac;

  function requireValid(ok) {
    if (!ok) throw new Error('invalid_rules');
  }

  function decode(bytes) {
    requireValid(bytes.byteLength <= MAX_BYTES);
    return new TextDecoder('utf-8', { fatal: true }).decode(bytes);
  }

  async function read(file) {
    requireValid(file && Number.isInteger(file.size) && file.size > 0 && file.size <= MAX_BYTES);
    // A mounted or cloud-backed file can stall. Abort its reader when the popup closes.
    if (!root.FileReader) return parse(decode(await file.arrayBuffer()));
    const reader = new FileReader();
    const abort = () => reader.abort();
    const timer = setTimeout(abort, 8000);
    root.addEventListener('pagehide', abort);
    try {
      const bytes = await new Promise((resolve, reject) => {
        reader.onload = () => resolve(reader.result);
        reader.onabort = reader.onerror = () => reject(new Error('invalid_rules'));
        reader.readAsArrayBuffer(file);
      });
      return parse(decode(bytes));
    } finally {
      clearTimeout(timer);
      root.removeEventListener('pagehide', abort);
    }
  }

  function parse(text) {
    requireValid(typeof text === 'string' && text.length <= MAX_BYTES &&
      new TextEncoder().encode(text).length <= MAX_BYTES);
    const sites = new Map();
    const bypass = new Map();
    const skipped = [];
    let count = 0;

    function skip(at) {
      skipped.push(at);
    }

    function add(pattern, direct, at) {
      if (typeof pattern !== 'string' || pattern.length > 255) return skip(at);
      const host = pattern.toLowerCase().replace(/^\*\./, '');
      // Never discard URL paths, ports, regex operators or other restrictions.
      if (L.normalizeDomain(host) !== host || P.isLocalOrPrivateHost(host)) return skip(at);
      (direct ? bypass : sites).set(host, at);
    }

    function autoProxy(value, prefix = '') {
      requireValid(typeof value === 'string');
      let source = value;
      const trimmed = source.trim();
      if (/^[A-Za-z0-9+/\r\n]+=*$/.test(trimmed)) {
        let bytes;
        try {
          bytes = Uint8Array.from(atob(trimmed.replace(/[\r\n]+/g, '')), (ch) => ch.charCodeAt(0));
        } catch (_) {
          throw new Error('invalid_rules');
        }
        source = decode(bytes);
      }
      const lines = source.split(/\r\n?|\n/, 16385);
      requireValid(lines.length <= 16384);
      lines.forEach((raw, index) => {
        let line = raw.trim();
        if (!line || line.startsWith('!') || /^\[AutoProxy(?:\s+[\d.]+)?\]$/i.test(line)) return;
        requireValid(++count <= MAX_RULES);
        const at = prefix ? prefix + (index + 1) : index + 1;
        if (line.length > 512) return skip(at);
        const direct = line.startsWith('@@');
        if (direct) line = line.slice(2);
        if (line.startsWith('||')) line = line.slice(2).replace(/\^$/, '');
        else if (line.startsWith('.')) line = line.slice(1);
        add(line, direct, at);
      });
    }

    function omega(doc) {
      requireValid(doc && typeof doc === 'object' && !Array.isArray(doc) && doc.schemaVersion === 2);
      const keys = Object.keys(doc).filter((key) => key.startsWith('+'));
      requireValid(keys.length > 0 && keys.length <= 256);
      const fixed = (name) => typeof name === 'string' && name.length <= 256 &&
        doc['+' + name]?.profileType === 'FixedProfile';
      keys.forEach((key, index) => {
        const profile = doc[key];
        const at = '#' + (index + 1);
        const kind = profile?.profileType;
        if (kind === 'RuleListProfile') {
          if (profile.format !== 'AutoProxy' || typeof profile.ruleList !== 'string' ||
              !fixed(profile.matchProfileName)) return skip(at);
          if (profile.sourceUrl || profile.defaultProfileName !== 'direct') skip(at);
          autoProxy(profile.ruleList, at + '/');
          return;
        }
        const isFixed = kind === 'FixedProfile';
        if (!isFixed && kind !== 'SwitchProfile') return skip(at);
        // Only domains are portable. An endpoint or a default route cannot be imported.
        if (isFixed || profile.defaultProfileName !== 'direct') skip(at);
        const rules = isFixed ? (profile.bypassList ?? []) : profile.rules;
        if (!Array.isArray(rules)) return skip(at);
        requireValid((count += rules.length) <= MAX_RULES);
        rules.forEach((rule, n) => {
          const pos = at + '/' + (n + 1);
          const condition = isFixed ? rule : rule?.condition;
          const direct = isFixed || rule?.profileName === 'direct';
          if (condition?.conditionType !== (isFixed ? 'BypassCondition' : 'HostWildcardCondition') ||
              (!direct && !fixed(rule?.profileName))) return skip(pos);
          add(condition.pattern, direct, pos);
        });
      });
    }

    const input = text.trim();
    requireValid(input.length);
    if (input.startsWith('{')) {
      let doc;
      try {
        doc = JSON.parse(input);
      } catch (_) {
        throw new Error('invalid_rules');
      }
      omega(doc);
    } else autoProxy(text);
    return { sites, bypass, skipped };
  }

  function preview(parsed, current, exceptions) {
    const skipped = [...parsed.skipped];
    const sites = [];
    const bypass = [];
    const oldSites = new Set(current);
    const oldBypass = new Set(exceptions);
    requireValid(oldSites.size + oldBypass.size <= MAX_RULES);
    function covered(host, domains) {
      for (let h = host; h.includes('.'); h = h.slice(h.indexOf('.') + 1)) {
        if (domains.has(h)) return true;
      }
      return false;
    }
    const protectedNames = new Set();
    for (const host of oldSites) {
      for (let h = host; h.includes('.'); h = h.slice(h.indexOf('.') + 1)) protectedNames.add(h);
    }
    for (const [host, at] of parsed.bypass) {
      if (covered(host, oldBypass)) continue;
      if (covered(host, oldSites) || protectedNames.has(host) || parsed.sites.has(host)) skipped.push(at);
      else bypass.push(host);
    }
    const allBypass = new Set([...oldBypass, ...bypass]);
    for (const [host, at] of parsed.sites) {
      if (covered(host, oldSites)) continue;
      if (covered(host, allBypass)) skipped.push(at);
      else sites.push(host);
    }
    // Leave space for Chrome's PAC wrapper and JSON separators.
    const size = [...sites, ...bypass, ...oldSites, ...oldBypass].reduce((n, d) => n + d.length + 3, 0);
    requireValid(size <= MAX_BYTES - 32768);
    requireValid(sites.length + bypass.length + oldSites.size + oldBypass.size <= MAX_RULES);
    return { sites, bypass, skipped };
  }

  root.PwbRules = { read, parse, preview, MAX_BYTES, MAX_RULES };
})(globalThis);
