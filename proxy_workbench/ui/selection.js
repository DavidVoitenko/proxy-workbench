(() => {
  'use strict';

  function capture(row, position) {
    return {
      proxy: row.proxy, position, detail_token: row.detail_token, checked_at: row.checked_at,
      profile_id: row.profile_id, profile_revision: row.profile_revision,
      collection_id: row.collection_id, network_id: row.network_id,
      access_id: row.access_id, access_revision: row.access_revision,
      freshness: row.freshness, country: row.country, latency_ms: row.latency_ms
    };
  }

  function select(chosen, records, rows, offset, checked, limit = 1000) {
    if (!checked) {
      for (const {proxy} of rows) {
        chosen.delete(proxy);
        records.delete(proxy);
      }
      return true;
    }

    // Stage the first measurement per new address so an oversized page changes nothing.
    const additions = new Map();
    for (const [index, row] of rows.entries()) {
      if (chosen.has(row.proxy) || additions.has(row.proxy)) continue;
      if (chosen.size + additions.size >= limit) return false;
      additions.set(row.proxy, capture(row, offset + index + 1));
    }
    for (const [proxy, record] of additions) {
      chosen.add(proxy);
      records.set(proxy, record);
    }
    return true;
  }

  const latency = ({latency_ms}) => Number.isFinite(latency_ms) && latency_ms >= 0 ? latency_ms : Infinity;

  function filter(records, visible, {q = '', where = 'all', order = 'selected'} = {}) {
    const query = q.toLowerCase();
    const matches = Array.from(records.values()).filter(({proxy}) => {
      if (where === 'here' && !visible.has(proxy)) return false;
      if (where === 'elsewhere' && visible.has(proxy)) return false;
      return !query || proxy.toLowerCase().includes(query);
    });
    if (order === 'selected') return matches;
    return matches.sort((a, b) => {
      let diff = 0;
      if (order === 'position') diff = a.position - b.position;
      if (order === 'latency') diff = latency(a) - latency(b);
      return diff || (a.proxy < b.proxy ? -1 : a.proxy > b.proxy ? 1 : 0);
    });
  }

  window.PWBSelection = {capture, select, filter};
})();
