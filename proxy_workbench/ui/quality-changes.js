(() => {
  'use strict';
  const groups = ['regressed', 'recovered', 'steady_fail', 'steady_pass', 'only_current', 'only_previous'];
  const measured = n => Number.isFinite(n) && n >= 0;

  function delta({previous, current}) {
    if (previous?.passed !== true || current?.passed !== true ||
        !measured(previous.latency_ms) || !measured(current.latency_ms)) return null;
    return current.latency_ms - previous.latency_ms;
  }

  function lastFailure({previous, current}) {
    if (current?.passed === false) return current.reason;
    return previous?.passed === false ? previous.reason : null;
  }

  function select(rows, {q = '', group = 'all', order = 'change', threshold = 100, reason = ''} = {}) {
    const query = q.toLowerCase();
    const input = typeof threshold === 'string' && threshold.trim() ? Number(threshold) : threshold;
    const limit = measured(input) ? input : 100;
    const matches = rows.filter(row => {
      if (query && !row.proxy.toLowerCase().includes(query)) return false;
      if (reason && lastFailure(row) !== reason) return false;
      if (group === 'slower' || group === 'faster') {
        const diff = delta(row);
        if (diff === null || diff === 0) return false;
        return group === 'slower' ? diff >= limit : diff <= -limit;
      }
      return group === 'all' || group === row.group;
    });

    const latest = row => row.current?.at ?? row.previous.at;
    return matches.sort((a, b) => {
      let diff = 0;
      if (order === 'change') diff = groups.indexOf(a.group) - groups.indexOf(b.group);
      if (order === 'recent') diff = latest(b) - latest(a);
      if (order === 'latency') diff = (delta(b) ?? -Infinity) - (delta(a) ?? -Infinity);
      return diff || (a.proxy < b.proxy ? -1 : a.proxy > b.proxy ? 1 : 0);
    });
  }

  function csv(rows) {
    // Export only fixed labels and counts. Count every measured change regardless of the UI threshold.
    const totals = new Map(groups.map(group => [group, {addresses: 0, slower: 0, faster: 0, unchanged: 0}]));
    for (const row of rows) {
      const counts = totals.get(row.group);
      if (!counts) continue;
      counts.addresses++;
      const diff = delta(row);
      if (diff === null) continue;
      if (diff > 0) counts.slower++;
      else if (diff < 0) counts.faster++;
      else counts.unchanged++;
    }
    const lines = ['group,addresses,paired_latency,slower,faster,unchanged'];
    for (const [group, {addresses, slower, faster, unchanged}] of totals) {
      lines.push([group, addresses, slower + faster + unchanged, slower, faster, unchanged].join(','));
    }
    return new Blob([lines.join('\r\n') + '\r\n'], {type: 'text/csv;charset=utf-8'});
  }

  window.PWBQualityChanges = {select, delta, csv};
})();
