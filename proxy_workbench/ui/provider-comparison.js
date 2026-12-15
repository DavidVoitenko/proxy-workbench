(() => {
  'use strict';
  const root = document.getElementById('provider-comparison');
  if (!root) return;

  const label = key => uiLabel('comparison.' + key);
  const hint = text => node('p', 'hint', text);
  const count = value => Number.isSafeInteger(value) && value >= 0 ? fmt(value) : '—';
  function node(tag, className, ...children) {
    const element = document.createElement(tag);
    if (className) element.className = className;
    element.append(...children);
    return element;
  }
  function button(text, action) {
    const control = node('button', 'button light', text);
    control.type = 'button';
    control.addEventListener('click', action);
    return control;
  }

  // A site may have several sets of check conditions. Never merge by host alone.
  function profiles(rows) {
    const groups = new Map();
    for (const row of rows) {
      if (!row || typeof row.provider !== 'string' || !row.provider.trim() ||
          /[@:/\\\x00-\x1f]/.test(row.provider) || typeof row.profile_id !== 'string' ||
          !/^[a-f0-9]{24}$/.test(row.profile_id) || typeof row.origin !== 'string' ||
          !/^https?:\/\/(?:[a-z0-9._-]+|\[[a-f0-9:.]+\])(?::[0-9]{1,5})?$/.test(row.origin)) continue;
      const key = row.origin + ' · ' + row.profile_id;
      if (!groups.has(key)) groups.set(key, new Map());
      groups.get(key).set(row.provider, row);
    }
    for (const [profile, providers] of groups) {
      if (providers.size < 2) groups.delete(profile);
    }
    return groups;
  }

  function report(profile, updated, selected) {
    const rows = selected.map(item => item.row);
    const heading = node('tr', '', node('th', '', uiLabel('personal.provider')),
      ...rows.map(row => node('th', '', row.provider + (row.truncated ? ' *' : ''))));
    const body = node('tbody');
    function metric(key, get) {
      const field = node('th', '', label(key));
      field.setAttribute('scope', 'row');
      body.append(node('tr', '', field, ...rows.map((row, i) => node('td', '', get(row, i)))));
    }
    metric('accesses', row => count(row.accesses));
    metric('passed', row => count(row.passed) + ' / ' + count(row.checks));
    metric('inconclusive', row => count(row.unknown));
    const rate = new Intl.NumberFormat(lang, {style:'percent', maximumFractionDigits:2});
    metric('rate', row => row.checks > 0 && Number.isFinite(row.success_rate) &&
      row.success_rate >= 0 && row.success_rate <= 1 ? rate.format(row.success_rate) : '—');
    metric('latency', row => Number.isFinite(row.avg_latency_ms) && row.avg_latency_ms >= 0 ?
      row.avg_latency_ms.toLocaleString(lang) : '—');
    metric('countries', row => Array.isArray(row.countries) ?
      row.countries.filter(code => typeof code === 'string' && /^[A-Z]{2}$/.test(code)).join(', ') || '—' : '—');
    metric('traffic', row => count(row.traffic_bytes));

    const rates = selected.map(({input}) => input.value && input.validity.valid ? input.valueAsNumber : null);
    const estimate = rates.some(value => value !== null);
    if (estimate) {
      metric('tariff', (_, i) => rates[i] === null ? '—' : rates[i].toLocaleString(lang, {maximumSignificantDigits:15}));
      metric('cost', (row, i) => {
        if (rates[i] === null || !Number.isSafeInteger(row.traffic_bytes) || row.traffic_bytes <= 0 ||
            !Number.isSafeInteger(row.passed) || row.passed <= 0) return '—';
        const cost = row.traffic_bytes / 1e9 * rates[i] / row.passed;
        return Number.isFinite(cost) ? cost.toLocaleString(lang, {maximumSignificantDigits:6}) : '—';
      });
    }
    const table = node('table', 'imp-table', node('thead', '', heading), body);
    const result = node('section', '', node('h3', '', profile),
      hint(uiLabel('traffic.updated') + ' ' + updated.toLocaleString(lang)),
      node('div', 'matrix-wrap', table), hint(label('unknown')), hint(label('metrics')));
    if (rows.some(row => row.truncated)) result.append(hint('* ' + label('partial')));
    if (estimate) result.append(hint(label('formula')));
    return result;
  }

  async function save(profile, updated, selected, status) {
    if (!selected.every(({input}) => input.reportValidity()) || !confirm(label('confirm'))) return;
    try {
      // Serialize a fresh, text-only report. Never copy controls or the source page.
      const content = report(profile, updated, selected);
      content.querySelector('table').setAttribute('border', '1');
      const html = `<!doctype html><html lang="${lang}"><head><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; base-uri 'none'; form-action 'none'">
<meta name="viewport" content="width=device-width, initial-scale=1">
${node('title', '', label('title')).outerHTML}</head><body>
${node('h1', '', label('title')).outerHTML}${hint(label('scope')).outerHTML}${content.outerHTML}</body></html>`;
      await saveAsFallback(new Blob([html], {type:'text/html;charset=utf-8'}), 'provider-comparison.html');
    } catch {
      status.textContent = label('saveFailed');
    }
  }

  function chooser(profile, providers, updated) {
    const choices = node('div', 'imp-counters'), tariffs = node('div', 'field-grid two');
    const result = node('div'), status = hint('');
    status.setAttribute('role', 'status');
    const items = [...providers.values()].map(row => {
      const box = node('input'), input = node('input');
      box.type = 'checkbox';
      box.autocomplete = input.autocomplete = 'off';
      input.type = 'number';
      input.min = '0';
      input.step = 'any';
      box.addEventListener('change', change);
      input.addEventListener('input', update);
      choices.append(node('label', 'check-label', box, node('span', '', row.provider)));
      return {box, row, input};
    });
    let selected = [];
    function change() {
      selected = items.filter(item => item.box.checked);
      for (const item of items) {
        item.box.disabled = !item.box.checked && selected.length >= 5;
        if (!item.box.checked) item.input.value = '';
      }
      tariffs.replaceChildren(...selected.map(({row, input}) => node('label', '',
        node('span', '', row.provider + ' · ' + label('tariff')), input)));
      update();
    }
    function update() {
      status.textContent = uiLabel('personal.selected') + ' ' + selected.length + ' / 5';
      result.replaceChildren();
      if (selected.length >= 2 && selected.length <= 5) {
        result.append(report(profile, updated, selected),
          button(label('save'), () => save(profile, updated, selected, status)));
      }
    }
    return node('div', '', hint(label('choose')), node('div', 'matrix-wrap', choices), status, tariffs, result);
  }

  let panel;
  async function networks() {
    const area = node('div');
    panel = area;
    area.setAttribute('role', 'status');
    area.textContent = uiLabel('provider.loading');
    root.replaceChildren(node('div', 'card-title', node('h2', '', label('networks')),
      button(uiLabel('personal.close'), reset)), area);
    try {
      const data = await api('/api/personal/networks', {});
      if (panel !== area) return;
      const rows = node('tbody');
      const header = node('tr', '', ...[uiLabel('personal.provider'), 'IPv4 /24', 'IPv6 /64', 'ASN', label('networkType'),
        label('shared'), uiLabel('personal.weekScore') + ' · ' + label('rate')].map(text => node('th', '', text)));
      const percent = new Intl.NumberFormat(lang, {style:'percent', maximumFractionDigits:1});
      for (const p of data.providers) {
        const organizations = node('details', '', node('summary', '', data.asn_available ? count(p.asns) : '—'));
        for (const a of p.organizations) {
          organizations.append(hint('AS' + a.asn + ' · ' + (a.org || '—') + ' · ' + count(a.networks)));
        }
        const share = p.measured_7d && Number.isFinite(p.success_rate_7d)
          ? percent.format(p.success_rate_7d) + ' (' + count(p.successful_7d) + '/' + count(p.measured_7d) + ')' : '—';
        const types = ['mobile', 'hosting', 'isp', 'unknown'].filter(key => p.network_types?.[key] > 0)
          .map(key => label(key === 'unknown' ? 'unspecified' : key) + ' × ' + count(p.network_types[key]));
        rows.append(node('tr', '', node('th', '', p.provider || '—'), node('td', '', count(p.ipv4_24)),
          node('td', '', count(p.ipv6_64)), node('td', '', organizations),
          node('td', '', types.join(' · ') || '—'),
          node('td', '', p.provider ? count(p.shared_networks) : '—'), node('td', '', share)));
      }
      area.replaceChildren(hint(label('networkHint')), node('div', 'table-wrap',
        node('table', 'imp-table', node('thead', '', header), rows)));
      if (data.incomplete) area.append(hint(label('networkPartial')));
      if (data.network_facts?.state !== 'ready') area.append(hint(label('noFacts')));
      if (data.overlaps.length) {
        const pairs = node('details', '', node('summary', '', label('shared') + ' · ' + count(data.overlap_count)));
        for (const p of data.overlaps) {
          pairs.append(hint(p.left + ' ↔ ' + p.right + ' · IPv4 /24 × ' + count(p.ipv4_24) +
            ' · IPv6 /64 × ' + count(p.ipv6_64) + ' · ASN × ' + count(p.shared_asns)));
        }
        area.append(pairs);
      }
    } catch {
      if (panel === area) area.textContent = label('failed');
    }
  }

  function reset() {
    panel = null;
    root.replaceChildren(node('div', 'card-title', node('h2', '', label('title')),
      node('div', 'button-row', button(label('load'), load), button(label('networks'), networks))), hint(label('scope')));
  }
  async function load() {
    const area = node('div'), status = hint(uiLabel('provider.loading'));
    panel = area;
    status.setAttribute('role', 'status');
    const refresh = button(uiLabel('traffic.refresh'), load);
    refresh.disabled = true;
    root.replaceChildren(node('div', 'card-title', node('h2', '', label('title')),
      node('div', 'button-row', refresh, button(uiLabel('personal.close'), reset))), status, area);
    try {
      const data = await api('/api/personal/compare', {});
      if (panel !== area) return;
      const groups = profiles(data.providers), updated = new Date();
      status.textContent = groups.size ? label('scope') : label('empty');
      if (!groups.size) return;
      const select = node('select'), content = node('div');
      for (const profile of groups.keys()) select.append(new Option(profile, profile));
      const change = () => content.replaceChildren(chooser(select.value, groups.get(select.value), updated));
      select.addEventListener('change', change);
      area.append(node('label', '', node('span', '', label('profile')), select), content);
      change();
    } catch {
      if (panel === area) status.textContent = label('failed');
    } finally {
      refresh.disabled = false;
    }
  }
  document.addEventListener('pwb:tab', () => { if (currentTab !== 'sources') reset(); });
  document.addEventListener('pwb:language', reset);
  document.addEventListener('pwb:provider-change', reset);
  document.addEventListener('pwb:personal-change', reset);
  document.addEventListener('pwb:vault-change', reset);
  window.addEventListener('pagehide', reset);
  reset();
})();
