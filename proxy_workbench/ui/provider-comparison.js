(() => {
  'use strict';
  const root = document.getElementById('provider-comparison');
  if (!root) return;

  const label = key => uiLabel('comparison.' + key);
  const hint = text => node('p', 'hint', text);
  const isCount = value => Number.isSafeInteger(value) && value >= 0;
  const count = value => isCount(value) ? fmt(value) : '—';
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

  function validProfile(row) {
    return typeof row.profile_id === 'string' && /^[a-f0-9]{24}$/.test(row.profile_id) &&
      typeof row.origin === 'string' && /^https?:\/\/(?:[a-z0-9._-]+|\[[a-f0-9:.]+\])(?::[0-9]{1,5})?$/.test(row.origin);
  }

  // A site may have several sets of check conditions. Never merge by host alone.
  function profiles(rows) {
    const groups = new Map();
    for (const row of rows) {
      if (!row || typeof row.provider !== 'string' || !row.provider.trim() ||
          /[@:/\\\x00-\x1f]/.test(row.provider) || !validProfile(row)) continue;
      const key = row.origin + ' · ' + row.profile_id;
      if (!groups.has(key)) groups.set(key, new Map());
      groups.get(key).set(row.provider, row);
    }
    for (const [profile, providers] of groups) {
      if (providers.size < 2) groups.delete(profile);
    }
    return groups;
  }

  function comparisonTable(rows) {
    const heading = node('tr', '', node('th', '', uiLabel('personal.provider')),
      ...rows.map(row => node('th', '', row.provider + (row.truncated ? ' *' : ''))));
    const body = node('tbody');
    function metric(key, get) {
      const field = node('th', '', label(key));
      field.setAttribute('scope', 'row');
      body.append(node('tr', '', field, ...rows.map((row, i) => node('td', '', get(row, i)))));
    }
    function outcomes() {
      metric('accesses', row => count(row.accesses));
      metric('passed', row => count(row.passed) + ' / ' + count(row.checks));
      metric('inconclusive', row => count(row.unknown));
      const rate = new Intl.NumberFormat(lang, {style:'percent', maximumFractionDigits:2});
      metric('rate', row => row.checks > 0 && Number.isFinite(row.success_rate) &&
        row.success_rate >= 0 && row.success_rate <= 1 ? rate.format(row.success_rate) : '—');
    }
    return {table:node('table', 'imp-table', node('thead', '', heading), body), metric, outcomes};
  }

  function report(profile, updated, selected) {
    const rows = selected.map(item => item.row);
    const {table, metric, outcomes} = comparisonTable(rows);
    outcomes();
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
    const result = node('section', '', node('h3', '', profile),
      hint(uiLabel('traffic.updated') + ' ' + updated.toLocaleString(lang)),
      node('div', 'matrix-wrap', table), hint(label('unknown')), hint(label('metrics')));
    if (rows.some(row => row.truncated)) result.append(hint('* ' + label('partial')));
    if (estimate) result.append(hint(label('formula')));
    return result;
  }

  // Serialize a fresh, text-only report. Never copy controls or the source page.
  function downloadReport(title, content, filename) {
    const language = /^[a-zA-Z0-9-]+$/.test(lang) ? lang : 'en';
    const html = `<!doctype html><html lang="${language}"><head><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; base-uri 'none'; form-action 'none'">
<meta name="viewport" content="width=device-width, initial-scale=1">
${node('title', '', title).outerHTML}</head><body>
${node('h1', '', title).outerHTML}${hint(label('scope')).outerHTML}${content.outerHTML}${globalThis.projectSign?.() || ''}</body></html>`;
    return saveAsFallback(new Blob([html], {type:'text/html;charset=utf-8'}), filename);
  }

  async function save(profile, updated, selected, status) {
    if (!selected.every(({input}) => input.reportValidity()) || !confirm(label('confirm'))) return;
    try {
      const content = report(profile, updated, selected);
      content.querySelector('table').setAttribute('border', '1');
      await downloadReport(label('title'), content, 'provider-comparison.html');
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

  function networkTable(title, columns, rows) {
    const header = node('tr', '', ...columns.map(text => node('th', '', text)));
    const table = node('table', 'imp-table', node('thead', '', header), rows);
    table.setAttribute('aria-label', title);
    const region = node('div', 'table-wrap', table);
    region.tabIndex = 0;
    region.setAttribute('role', 'region');
    region.setAttribute('aria-label', title);
    return region;
  }

  // Only the existing local inventory labels can name a row. Do not copy
  // text from per-check evidence or an unrecognised overlap partner.
  function networkLabel(value, limit) {
    if (typeof value !== 'string' || value.length > 2 * limit || [...value].length > limit ||
        /[@:/\\?#%=<>\p{C}\p{Zl}\p{Zp}]|\d+(?:\.\d+){3}|\bsec_[0-9a-f]{32}\b|[\p{L}\d_]\.[a-z]{2,}/iu.test(value))
      return '';
    return value.trim();
  }

  function networkOutcomes(title, rows) {
    const body = node('tbody');
    const columns = [title, uiLabel('suggestion.uniqueAddresses'), label('networkObservations'),
      label('passed'), label('networkFailed'), label('networkExcluded'), label('rate')];
    const percent = new Intl.NumberFormat(lang, {style:'percent', maximumFractionDigits:2});
    for (const [name, row] of rows) {
      const {unique_addresses:addresses, passed, checks, failed, excluded_neutral:excluded} = row;
      if (![passed, checks, failed, excluded, checks + excluded].every(isCount) || passed + failed !== checks ||
          row.success_rate !== (checks ? passed / checks : null) ||
          row.error_rate !== (checks ? failed / checks : null)) throw new Error();
      const heading = node('th', '', name);
      heading.setAttribute('scope', 'row');
      body.append(node('tr', '', heading, node('td', '', count(addresses)), node('td', '', count(checks + excluded)),
        node('td', '', count(passed) + ' / ' + count(checks)), node('td', '', count(failed)),
        node('td', '', count(excluded)), node('td', '', checks ? percent.format(passed / checks) : '—')));
    }
    return networkTable(label('networkOutcomes') + ' · ' + title, columns, body);
  }

  function networkPairs(pairs, providers) {
    const select = node('select'), result = node('div');
    const diff = new Intl.NumberFormat(lang, {maximumFractionDigits:2, signDisplay:'exceptZero'});
    pairs.forEach(({left, right}, i) => {
      if (!providers.has(left) || !providers.has(right) || left === right) throw new Error();
      select.append(new Option(left + ' ↔ ' + right, String(i)));
    });
    function render() {
      result.replaceChildren();
      const pair = pairs[select.selectedIndex];
      if (!pair) return;
      try {
        const {left, right, on_shared_networks:nets, on_shared_asns:asns} = pair;
        if (pair.partial) result.append(hint(label('partial')));
        for (const [title, scope, a, b] of [
          [uiLabel('personal.total'), pair, providers.get(left), providers.get(right)],
          [label('shared') + ' · ' + count(pair.shared_networks), nets, nets.left, nets.right],
          [label('networkSharedAsns') + ' · ' + count(pair.shared_asns), asns, asns.left, asns.right]
        ]) {
          const valid = scope.comparable === true && a.checks > 0 && b.checks > 0 &&
            scope.success_rate_diff === a.success_rate - b.success_rate;
          const difference = valid ? diff.format(100 * scope.success_rate_diff) : '—';
          result.append(networkOutcomes(title, [[left, a], [right, b]]),
            hint(label('networkDifference') + ' · ' + difference));
        }
      } catch {
        result.textContent = label('failed');
      }
    }
    select.addEventListener('change', render);
    render();
    return node('details', '', node('summary', '', label('networkPair')),
      node('label', '', node('span', '', label('networkPair')), select), result);
  }

  function outcomeReport(data, providers) {
    if (data.schema !== 'network-outcomes/1' || !Array.isArray(data.providers) ||
        !Array.isArray(data.asns) || !Array.isArray(data.provider_comparisons)) throw new Error();
    const section = node('section', '', node('h3', '', label('networkOutcomes')), hint(label('networkOutcomeHint')));
    const overall = data.overall;
    const split = [overall.all_passed_networks, overall.mixed_networks, overall.all_failed_networks];
    if (!split.every(isCount) || split.reduce((a, b) => a + b) !== overall.measured_networks) throw new Error();
    section.append(hint(label('networkSubnets') + ' · ' + split.map(count).join(' / ')));
    const families = [[uiLabel('personal.total'), overall], ['IPv4 /24', data.families.ipv4_24],
      ['IPv6 /64', data.families.ipv6_64]];
    if (data.unknown_family.items) families.push([label('unspecified'), data.unknown_family]);
    section.append(networkOutcomes(label('networkFamily'), families));
    const named = new Map(), rows = [];
    for (const row of data.providers) {
      if (row.provider !== '') {
        if (!providers.has(row.provider) || named.has(row.provider)) throw new Error();
        named.set(row.provider, row);
      }
      rows.push([row.provider || '—', row]);
    }
    if (rows.length) section.append(networkOutcomes(uiLabel('personal.provider'), rows));
    const asns = data.asns.map(row => {
      if (!isCount(row.asn) || !row.asn || row.asn >= 2 ** 32) throw new Error();
      return ['AS' + row.asn, row];
    });
    asns.push([label('networkMissingAsn'), data.missing_asn]);
    section.append(networkOutcomes('ASN', asns));
    if (data.provider_comparisons.length) section.append(networkPairs(data.provider_comparisons, named));
    const e = data.excluded;
    const gaps = [['networkStale', e.stale_items + e.stale_history], ['networkRevision', e.revision_mismatch],
      ['networkDuplicates', e.duplicate_histories], ['networkInvalid', e.invalid_history + e.conflicting_histories]];
    const notes = gaps.filter(([, n]) => isCount(n) && n > 0).map(([key, n]) => label(key) + ' × ' + count(n));
    if (notes.length) section.append(hint(label('networkGaps') + ' · ' + notes.join(' · ')));
    if (data.truncated || data.asns_truncated || data.provider_comparisons_truncated || overall.history_truncated)
      section.append(hint(label('partial')));
    return section;
  }

  let panel;
  async function networks() {
    const area = node('div');
    panel = area;
    area.setAttribute('role', 'status');
    area.textContent = uiLabel('provider.loading');
    const refresh = button(uiLabel('traffic.refresh'), networks);
    refresh.disabled = true;
    root.replaceChildren(node('div', 'card-title', node('h2', '', label('networks')),
      node('div', 'button-row', refresh, button(uiLabel('personal.close'), reset))), area);
    try {
      const data = await api('/api/personal/networks', {outcomes:true});
      if (panel !== area) return;
      const rows = node('tbody');
      const providers = new Set();
      const columns = [uiLabel('personal.provider'), 'IPv4 /24', 'IPv6 /64', 'ASN', label('networkMissingAsn'), label('networkType'),
        label('shared'), uiLabel('personal.weekScore') + ' · ' + label('rate')];
      const percent = new Intl.NumberFormat(lang, {style:'percent', maximumFractionDigits:1});
      for (const p of data.providers) {
        const provider = networkLabel(p.provider, 80);
        if (provider) providers.add(provider);
        const organizations = node('details', '', node('summary', '', data.asn_available ? count(p.asns) : '—'));
        for (const a of p.organizations) {
          if (isCount(a.asn) && a.asn > 0 && a.asn < 2 ** 32)
            organizations.append(hint('AS' + a.asn + ' · ' + (networkLabel(a.org, 200) || '—') + ' · ' + count(a.networks)));
        }
        const share = isCount(p.measured_7d) && p.measured_7d && isCount(p.successful_7d) &&
          p.successful_7d <= p.measured_7d && p.success_rate_7d === p.successful_7d / p.measured_7d
          ? percent.format(p.success_rate_7d) + ' (' + count(p.successful_7d) + '/' + count(p.measured_7d) + ')' : '—';
        const types = ['mobile', 'hosting', 'residential', 'isp', 'unknown'].filter(key => p.network_types?.[key] > 0)
          .map(key => label(key === 'unknown' ? 'unspecified' : key) + ' × ' + count(p.network_types[key]));
        rows.append(node('tr', '', node('th', '', provider || '—'), node('td', '', count(p.ipv4_24)),
          node('td', '', count(p.ipv6_64)), node('td', '', organizations), node('td', '', count(p.unknown_asn)),
          node('td', '', types.join(' · ') || '—'),
          node('td', '', provider ? count(p.shared_networks) : '—'), node('td', '', share)));
      }
      area.replaceChildren(hint(label('networkHint')), networkTable(label('networks'), columns, rows));
      if (data.incomplete || data.outcomes?.incomplete) area.append(hint(label('networkPartial')));
      if (data.network_facts?.state !== 'ready') area.append(hint(label('noFacts')));
      if (data.overlaps.length) {
        const pairs = node('details', '', node('summary', '', label('shared') + ' · ' + count(data.overlap_count)));
        for (const p of data.overlaps) {
          if (!providers.has(p.left) || !providers.has(p.right) || p.left === p.right) continue;
          pairs.append(hint(p.left + ' ↔ ' + p.right + ' · IPv4 /24 × ' + count(p.ipv4_24) +
            ' · IPv6 /64 × ' + count(p.ipv6_64) + ' · ASN × ' + count(p.shared_asns)));
        }
        area.append(pairs);
      }
      if (data.outcomes !== undefined) area.append(outcomeReport(data.outcomes, providers));
    } catch {
      if (panel === area) area.textContent = label('failed');
    } finally {
      if (panel === area) refresh.disabled = false;
    }
  }

  const matchReasons = {
    insufficient_sample:'matchedShort', no_checks:'matchedNoChecks', periods_disjoint:'matchedDisjoint',
    empty_overlap:'matchedEmptyOverlap', profile_conflict:'matchedConflict'
  };

  function matchesSelection(data, request) {
    if (data.schema !== 'provider-report/1' || data.sample !== request.sample ||
        data.profiles.length !== request.profiles.length || data.providers.length !== request.providers.length ||
        data.rows.length !== request.providers.length * request.profiles.length ||
        data.providers.some((name, i) => name !== request.providers[i])) return false;
    // Both the availability counters and the reliability estimates use request order.
    return data.profiles.every(({profile_id, matching}, index) => {
      if (profile_id !== request.profiles[index]) return false;
      if (!request.matched) return matching === undefined;
      if (!matching) return false;
      const {state, reason, actual, available, conclusive, excluded_unknown, since, until} = matching;
      if (![available, conclusive, excluded_unknown].every(values => Array.isArray(values) &&
          values.length === data.providers.length && values.every(n => Number.isSafeInteger(n) && n >= 0)) ||
          actual !== Math.min(data.sample, ...available)) return false;
      if (actual === data.sample) {
        if (state !== 'full' || reason !== null) return false;
      } else if (actual) {
        if (state !== 'short' || reason !== 'insufficient_sample') return false;
      } else if (state !== 'unavailable' || !Object.hasOwn(matchReasons, reason) ||
                 reason === 'insufficient_sample') return false;
      if (actual || reason === 'empty_overlap') {
        if (!Number.isFinite(since) || !Number.isFinite(until) || since > until) return false;
      } else if (since !== null || until !== null) return false;
      return data.providers.every((provider, i) => {
        const row = data.rows[index * data.providers.length + i];
        return available[i] <= conclusive[i] && row?.profile_id === profile_id && row.provider === provider &&
          row.observations === actual && row.checks === actual && row.unknown === 0;
      });
    });
  }

  const publicWarnings = new Set(['no_checks', 'few_checks', 'many_unknown', 'single_access',
    'dominant_access', 'short_span', 'pooled_profiles']);

  function sampleReport(data, exporting = false, anonymous = false) {
    const updated = new Date(data.generated_at * 1000).toLocaleString(lang);
    const matched = data.profiles[0].matching;
    let summary = label('complete');
    if (matched && data.profiles.every(p => !p.matching.actual)) {
      summary = label('matchedUnavailable');
    } else if (matched && !data.comparable) {
      const below = data.profiles.filter(p => p.matching.actual < data.sample).length;
      summary = label('matchedBelow') + ' · ' + count(below) + ' / ' + count(data.profiles.length);
    } else if (!data.comparable) {
      summary = label('incomplete') + ' · ' + count(data.insufficient_cells) + ' / ' + count(data.rows.length);
    }
    const when = anonymous ? '' : uiLabel('traffic.updated') + ' ' + updated + ' · ';
    const content = node('section', '', hint(when + 'N = ' + count(data.sample)),
      node('p', '', node('strong', '', summary)), hint(label('sampleHelp')));
    if (matched && exporting) content.append(hint(label('matchedHelp')));
    if (data.rows.some(row => row.truncated)) content.append(hint('* ' + label('partial')));
    const estimate = data.totals.some(row => Number.isFinite(row.rate_usd_per_gb));
    if (estimate) content.append(hint(label('formula')));
    const number = value => Number.isFinite(value) && value >= 0 ?
      value.toLocaleString(lang, {maximumFractionDigits:10}) : '—';

    const reliability = data.reliability;
    if (reliability) content.append(hint(label('precision')));
    function table(title, rows, target, assessments, matching) {
      if (anonymous) {
        if (rows.length !== data.providers.length || rows.some((row, i) => row.provider !== data.providers[i]))
          throw new Error();
        rows = rows.map((row, i) => ({...row, provider:'provider-' + (i + 1)}));
      }
      const {table:grid, metric, outcomes} = comparisonTable(rows);
      content.append(node('h3', '', title));
      if (matching) {
        const {actual, state, reason, since, until} = matching;
        const utc = stamp => new Date(stamp * 1000).toISOString().replace('T', ' ').replace(/(\.000)?Z$/, '');
        const size = label('matchedSize') + ' · ' + count(actual) + ' / ' + count(target);
        content.append(node('p', '', node('strong', '', size)));
        if (reason) {
          const missing = state === 'unavailable' && data.profiles.length > 1;
          content.append(hint((missing ? label('matchedUnavailable') + ' ' : '') + label(matchReasons[reason])));
        }
        if (!anonymous && since !== null) content.append(hint(label('matchedPeriod') + ' · ' + utc(since) + ' – ' + utc(until)));
        metric('matchedConclusive', (_, i) => count(matching.conclusive[i]));
        metric('matchedExcluded', (_, i) => count(matching.excluded_unknown[i]));
        metric('matchedAvailable', (_, i) => count(matching.available[i]));
      }
      metric('observations', row => count(row.observations) + ' / ' + count(target));
      if (rows.some(row => row.insufficient)) metric('shortfall', row => count(row.shortfall));
      outcomes();
      if (assessments && assessments.length === rows.length) {
        const percent = new Intl.NumberFormat(lang, {style:'percent', maximumFractionDigits:2});
        metric('wilson', (_, i) => {
          const interval = assessments[i].interval;
          return interval ? percent.format(interval.low) + ' – ' + percent.format(interval.high) : '—';
        });
        metric('cautions', (_, i) => assessments[i].warnings.filter(key => publicWarnings.has(key))
          .map(label).join(' · ') || '—');
      }
      metric('median', row => number(row.latency_ms.median));
      metric('p95', row => number(row.latency_ms.p95));
      for (const kind of ['proxy', 'site', 'network', 'other']) {
        metric(kind + 'Errors', row => count(row.errors[kind]));
      }
      metric('traffic', row => count(row.traffic_bytes));
      if (estimate) {
        metric('tariff', row => number(row.rate_usd_per_gb));
        metric('totalCost', row => number(row.cost_usd));
        metric('cost', row => number(row.cost_per_success_usd));
      }
      if (exporting) grid.setAttribute('border', '1');
      content.append(node('div', 'table-wrap', grid));
    }
    if (data.profiles.length > 1) table(label('totals'), data.totals, data.sample * data.profiles.length,
      reliability?.totals);
    for (const [index, {profile_id, site, matching}] of data.profiles.entries()) {
      // Only the report carries masked hosts. Never substitute /compare origins.
      const title = anonymous ? 'profile-' + (index + 1) : (site || '—') + ' · ' + profile_id;
      table(title, data.rows.filter(row => row.profile_id === profile_id), data.sample,
        reliability?.rows.slice(index * data.totals.length, (index + 1) * data.totals.length), matching);
    }
    return content;
  }

  function sampleChooser(area, rows) {
    // Keep profiles seen for only one provider, so missing pairs stay visible.
    const names = new Map(), ids = new Map();
    for (const row of rows) {
      const name = row?.provider;
      if (typeof name !== 'string' || !name.trim() || name.length > 80 ||
          /[@\x00-\x1f\x7f]|:\/\/|:\d+:[^:]+:|(?:\d{1,3}\.){3}\d{1,3}|::|(?:[\da-f]{1,4}:){7}/i.test(name) ||
          !validProfile(row)) continue;
      names.set(name.trim(), name.trim());
      ids.set(row.profile_id, row.origin + ' · ' + row.profile_id);
    }
    if (names.size < 2) return area.append(hint(label('matrixEmpty')));

    const tariffs = node('div', 'field-grid two'), rates = new Map();
    const status = hint(''), result = node('div'), build = button(label('build'), submit);
    status.setAttribute('role', 'status');
    const sample = node('input');
    sample.type = 'number';
    sample.autocomplete = 'off';
    sample.required = true;
    sample.min = sample.step = '1';
    sample.max = '500';
    sample.value = '100';
    sample.addEventListener('input', invalidate);

    function choices(title, options, max) {
      const list = node('div', 'imp-counters'), heading = node('h3');
      const items = [...options].map(([value, text]) => {
        const box = node('input');
        box.type = 'checkbox';
        box.autocomplete = 'off';
        box.addEventListener('change', change);
        list.append(node('label', 'check-label', box, node('span', '', text)));
        return {box, value};
      });
      area.append(heading, node('div', 'matrix-wrap', list));
      return () => {
        const selected = items.filter(item => item.box.checked).map(item => item.value);
        for (const {box} of items) box.disabled = !box.checked && selected.length >= max;
        heading.textContent = title + ' · ' + selected.length + ' / ' + max;
        return selected;
      };
    }
    const help = hint(label('matrixHint')), mode = node('select');
    mode.autocomplete = 'off';
    mode.append(new Option(label('latest'), 'latest'), new Option(label('matched'), 'matched'));
    mode.addEventListener('change', () => {
      help.textContent = label(mode.value === 'matched' ? 'matchedHelp' : 'matrixHint');
      invalidate();
    });
    area.append(help);
    const providers = choices(uiLabel('personal.provider'), names, 5);
    const profiles = choices(label('profile'), ids, 10);
    area.append(node('div', 'field-grid two', node('label', '', node('span', '', label('sample')), sample),
      node('label', '', node('span', '', label('sampleMode')), mode)),
      tariffs, node('div', 'button-row', build), status, result);
    let selected, picked, revision = 0;
    function change() {
      selected = providers();
      picked = profiles();
      for (const name of rates.keys()) if (!selected.includes(name)) rates.delete(name);
      tariffs.replaceChildren(...selected.map(name => {
        if (!rates.has(name)) {
          const input = node('input');
          input.type = 'number';
          input.autocomplete = 'off';
          input.min = '0';
          input.max = '100000';
          input.step = 'any';
          input.addEventListener('input', invalidate);
          rates.set(name, input);
        }
        return node('label', '', node('span', '', name + ' · ' + label('tariff')), rates.get(name));
      }));
      invalidate();
    }
    function invalidate() {
      revision++;
      result.replaceChildren();
      status.textContent = '';
      build.disabled = selected.length < 2 || selected.length > 5 || !picked.length || picked.length > 10;
    }
    async function submit() {
      const n = sample.valueAsNumber;
      if (!sample.reportValidity() || !Number.isInteger(n) || n < 1 || n > 500) return;
      const prices = Object.create(null);
      for (const [name, input] of rates) {
        const value = input.valueAsNumber;
        if (!input.reportValidity() || (input.value && value !== 0 && !(value >= 0.0000005 && value <= 100000))) {
          status.textContent = label('badRate');
          return;
        }
        if (input.value) prices[name] = value;
      }
      const request = {providers:selected, profiles:picked, sample:n, rates:prices};
      if (mode.value === 'matched') request.matched = true;
      const current = ++revision;
      const active = () => panel === area && revision === current;
      result.replaceChildren();
      build.disabled = true;
      status.textContent = uiLabel('provider.loading');
      try {
        const data = await api('/api/personal/provider-report', request);
        if (!active()) return;
        if (!matchesSelection(data, request)) throw new Error();
        const save = button(label('save'), async () => {
          if (!active() || !confirm(label('matrixConfirm'))) return;
          try {
            await downloadReport(label('matrix'), sampleReport(data, true), 'provider-report.html');
          } catch {
            if (active()) status.textContent = label('saveFailed');
          }
        });
        const saveData = button(label('saveJson'), async () => {
          if (!active() || !confirm(label('jsonConfirm'))) return;
          try {
            const file = new Blob([JSON.stringify(data, null, 2) + '\n'], {type:'application/json'});
            await saveAsFallback(file, 'provider-report.json');
          } catch {
            if (active()) status.textContent = label('saveFailed');
          }
        });
        const anonymous = button(uiLabel('trial.exportHtml'), async () => {
          if (!active()) return;
          try {
            await downloadReport(label('matrix'), sampleReport(data, true, true), 'provider-report-anonymous.html');
          } catch {
            if (active()) status.textContent = label('saveFailed');
          }
        });
        result.append(node('div', 'button-row', save, saveData),
          node('div', 'button-row', anonymous, hint(uiLabel('trial.exportNote'))), sampleReport(data));
        status.textContent = '';
      } catch (error) {
        if (active()) status.textContent =
          label(error?.code === 'invalid_rates' ? 'badRate' : 'failed');
      } finally {
        if (active()) build.disabled = false;
      }
    }
    change();
  }

  async function matrix() {
    const area = node('div'), refresh = button(uiLabel('traffic.refresh'), matrix);
    panel = area;
    refresh.disabled = true;
    area.append(hint(uiLabel('provider.loading')));
    root.replaceChildren(node('div', 'card-title', node('h2', '', label('matrix')),
      node('div', 'button-row', refresh, button(uiLabel('personal.close'), reset))), area);
    try {
      const data = await api('/api/personal/compare', {});
      if (panel !== area) return;
      area.replaceChildren();
      sampleChooser(area, data.providers);
    } catch {
      if (panel === area) area.replaceChildren(hint(label('failed')));
    } finally {
      refresh.disabled = false;
    }
  }

  async function usage() {
    const text = key => uiLabel('meter.' + key);
    const area = node('div'), status = hint(''), result = node('div');
    status.setAttribute('role', 'status');
    panel = area;
    root.replaceChildren(node('div', 'card-title', node('h2', '', text('title')),
      node('div', 'button-row', button(uiLabel('traffic.refresh'), usage),
        button(uiLabel('personal.close'), reset))), area, status, result);
    const form = node('form'), rows = node('div', 'field-grid two');
    const field = (name, control) => rows.append(node('label', '', node('span', '', name), control));
    const storage = node('select'), provider = node('input'), choices = node('datalist');
    provider.type = 'text';
    provider.maxLength = 80;
    provider.required = true;
    provider.autocomplete = 'off';
    choices.id = 'usage-providers';
    provider.setAttribute('list', choices.id);
    for (const [k,v] of [['session','thisSessionOnly'], ['file','encryptedFile'], ['system','systemPasswordStore']]) {
      storage.append(new Option(uiLabel('personal.' + v), k));
    }
    const names = new Map();
    function populate() {
      choices.replaceChildren(...Array.from(names.get(storage.value) || [], name => new Option(name, name)));
    }
    storage.addEventListener('change', () => { provider.value = ''; populate(); });
    field(uiLabel('personal.passwordStorage'), storage);
    field(text('provider'), provider);
    const now = new Date();
    const dateField = (key, stamp) => {
      const input = node('input');
      input.type = 'datetime-local';
      input.step = '1';
      input.required = true;
      input.value = new Date(stamp).toISOString().slice(0,19);
      field(text(key), input);
      return input;
    };
    const from = dateField('from', now.getTime() - 86400000), until = dateField('until', now);
    const invoice = node('input');
    invoice.type = 'text';
    invoice.inputMode = 'numeric';
    invoice.pattern = '[0-9]+';
    invoice.maxLength = 16;
    invoice.autocomplete = 'off';
    field(text('billed'), invoice);
    const build = node('button', 'button primary', text('build'));
    build.type = 'submit';
    form.append(rows, choices, build);
    area.append(hint(text('note')), form);
    let revision = 0;
    function changed() {
      ++revision;
      status.textContent = '';
      result.replaceChildren();
    }
    form.addEventListener('input', changed);
    form.addEventListener('change', changed);
    const utc = el => Math.floor(Date.parse(el.value + 'Z') / 1000);
    form.onsubmit = async event => {
      event.preventDefault();
      if (panel !== area || build.disabled || !form.reportValidity()) return;
      changed();
      const request = {storage:storage.value, provider:provider.value.trim(), start:utc(from), end:utc(until)};
      const billed = invoice.value ? Number(invoice.value) : null;
      if (!request.provider || !Number.isSafeInteger(request.start) || !Number.isSafeInteger(request.end) ||
          request.start < 0 || request.end <= request.start || request.end > Date.now()/1000 ||
          (billed !== null && (!Number.isSafeInteger(billed) || billed < 0))) {
        status.textContent = text('invalid');
        return;
      }
      const seq = revision;
      const active = () => panel === area && revision === seq;
      status.textContent = uiLabel('provider.loading');
      build.disabled = true;
      try {
        const data = await api('/api/personal/provider-usage', request);
        if (!active()) return;
        const metrics = ['sessions','requests','errors','uploaded_bytes','downloaded_bytes','gateway_bytes','failed_bytes'];
        const reasons = ['no_sessions','history_start','session_overlap','unfinished_session','unverified_session'];
        if (data.schema !== 'provider-usage/1' || data.storage !== request.storage ||
            data.start !== request.start || data.end !== request.end ||
            !['complete','partial','no_data'].includes(data.state) || !Array.isArray(data.reasons) ||
            data.reasons.some(r => !reasons.includes(r)) ||
            metrics.some(k => !Number.isSafeInteger(data[k]) || data[k] < 0) ||
            data.uploaded_bytes + data.downloaded_bytes !== data.gateway_bytes ||
            data.failed_bytes > data.gateway_bytes || data.errors > data.requests ||
            (data.state === 'complete' && (!data.sessions || data.reasons.length))) throw new Error();
        status.textContent = [text(data.state), ...data.reasons.map(text)].join(' ');
        if (Number.isSafeInteger(data.observed_from) && data.observed_from >= 0 && data.observed_from <= Date.now()/1000) {
          const stamp = new Date(data.observed_from * 1000).toISOString().slice(0,19);
          const since = button(text('since') + ' · ' + stamp.replace('T',' '), () => {
            if (active()) { from.value = stamp; changed(); from.focus(); }
          });
          result.append(since);
        }
        if (data.state === 'no_data') return;
        const body = node('tbody');
        function row(name, value) {
          body.append(node('tr', '', node('th', '', name), node('td', '', fmt(value))));
        }
        row(text('sessions'), data.sessions);
        row(uiLabel('traffic.requests'), data.requests);
        row(uiLabel('personal.errors'), data.errors);
        const byteRow = (name, n) => row(name + ' · ' + uiLabel('traffic.bytes'), n);
        byteRow(uiLabel('traffic.sent'), data.uploaded_bytes);
        byteRow(uiLabel('traffic.received'), data.downloaded_bytes);
        byteRow(uiLabel('traffic.totalTraffic'), data.gateway_bytes);
        row(text('failedBytes'), data.failed_bytes);
        // Keep the provider name and all user-supplied strings out of the report.
        const report = {schema:data.schema, storage:data.storage, start:data.start, end:data.end,
          state:data.state, reasons:data.reasons};
        for (const key of metrics) report[key] = data[key];
        if (billed !== null && data.state === 'complete') {
          report.billed_bytes = billed;
          report.billed_minus_gateway_bytes = billed - data.gateway_bytes;
          row(text('delta'), report.billed_minus_gateway_bytes);
        }
        result.append(node('table', 'imp-table', body), button(label('saveJson'), async () => {
          if (!active()) return;
          try {
            await saveAsFallback(new Blob([JSON.stringify(report, null, 2) + '\n'],
              {type:'application/json'}), 'provider-usage.json');
          } catch { if (active()) status.textContent = text('saveError'); }
        }));
      } catch (error) {
        if (active()) status.textContent = text(error?.code?.startsWith('invalid_') ? 'invalid' : 'failed');
      } finally { build.disabled = false; }
    };
    // Old provider labels remain usable even after deleting the last access.
    try {
      const {items} = await api('/api/personal/list', {});
      if (panel !== area) return;
      for (const item of items) {
        if (!item.provider) continue;
        if (!names.has(item.storage)) names.set(item.storage, new Set());
        names.get(item.storage).add(item.provider);
      }
      populate();
    } catch { /* A manually entered label still works when suggestions are unavailable. */ }
  }

  // Compare counts with the numbered rows before displaying or exporting a verdict.
  function batchAssessment(report, request, text) {
    const data = report.acceptance_summary;
    if (!request.acceptance_summary) {
      if (data !== undefined) throw new Error();
      return null;
    }
    const states = {sufficient:'acceptSufficient', disputed:'acceptDisputed', stale:'acceptStale',
      missing:'acceptMissing', order_mismatch:'acceptMismatch'};
    const recommendations = {not_needed:'acceptNone', blocked:'acceptBlocked',
      needed_with_caution:'acceptCaution', recommended:'acceptReady'};
    const size = report.summary.items;
    if (data?.schema !== 'purchase-acceptance/1' || data.generated_at !== report.generated_at ||
        report.conditions.acceptance_summary !== true ||
        report.conditions.acceptance_stale_hours !== request.acceptance_stale_hours ||
        data.freshness?.stale_after_seconds !== request.acceptance_stale_hours * 3600 ||
        !Array.isArray(data.items) || !Array.isArray(report.items) || data.items.length !== size ||
        report.items.length !== size || data.summary?.items !== size || !Array.isArray(data.recheck?.items))
      throw new Error();
    if (!size) return null;
    const checks = [['availability', 'acceptAvailability']];
    if (request.country) checks.push(['country', 'country']);
    if (request.network_type) checks.push(['network_type', 'networkExpected']);
    if (request.public_overlap) checks.push(['public_overlap', 'checkPublic']);
    if (request.blacklist_overlap) checks.push(['blacklist_overlap', 'checkDeny']);
    const totals = Object.fromEntries(Object.keys(states).map(key => [key, 0]));
    const needed = [];
    const show = key => {
      if (typeof key !== 'string' || !Object.hasOwn(states, key)) throw new Error();
      return text(states[key]);
    };
    const rows = node('tbody');
    for (const [index, item] of data.items.entries()) {
      if (item.item !== index + 1 || item.item !== report.items[index].item ||
          typeof item.recheck?.needed !== 'boolean') throw new Error();
      const cells = [count(item.item), show(item.status), ...checks.map(([key]) => show(item.checks[key].status))];
      totals[item.status]++;
      if (item.recheck.needed) needed.push(item.item);
      cells.push(item.recheck.needed ? text('acceptRequested') : '—');
      rows.append(node('tr', '', ...cells.map(value => node('td', '', value))));
    }
    const review = data.recheck;
    if (Object.keys(totals).some(key => totals[key] !== data.summary[key]) ||
        needed.length !== data.summary.recheck_needed || needed.length !== review.items.length ||
        needed.some((id, i) => review.items[i] !== id) || review.needed !== (needed.length > 0) ||
        typeof review.status !== 'string' || !Object.hasOwn(recommendations, review.status) ||
        (review.status === 'not_needed') !== !needed.length) throw new Error();
    const columns = ['itemNumber', 'acceptReason', ...checks.map(([, title]) => title), 'acceptRecheck'];
    const table = node('table', '', node('thead', '', node('tr', '',
      ...columns.map(key => node('th', '', text(key))))), rows);
    const region = node('div', 'table-wrap', table);
    region.tabIndex = 0;
    region.setAttribute('role', 'region');
    region.setAttribute('aria-label', text('acceptTitle'));
    const recommendation = hint(text(recommendations[review.status]));
    const section = node('section', '', node('h3', '', text('acceptTitle')),
      hint(text('acceptScope')), node('p', '', text('acceptRecheck') + ' · ' + count(needed.length)),
      recommendation, region);
    return {section, expire() {
      if (review.needed) recommendation.textContent = text('acceptBlocked');
    }};
  }

  function refundClock(refund, text, assessment) {
    // Count down locally. Keep the report's timestamps and export intact.
    const clock = node('span', 'mono');
    clock.setAttribute('role', 'timer');
    clock.setAttribute('aria-label', text('deadline'));
    const end = Math.min(1000 * refund.deadline_at, Date.now() + 1000 * refund.remaining_seconds);
    const two = n => String(n).padStart(2, '0');
    function update() {
      if (!clock.isConnected) return;
      const seconds = Math.max(0, Math.ceil((end - Date.now()) / 1000));
      if (!seconds) {
        clock.textContent = text('expired');
        clock.className = 'badge warn';
        assessment?.expire();
        return;
      }
      clock.textContent = [Math.floor(seconds / 3600), Math.floor(seconds / 60) % 60, seconds % 60]
        .map(two).join(':');
      setTimeout(update, 1000);
    }
    queueMicrotask(update);
    return clock;
  }

  async function purchase() {
    const text = key => uiLabel('purchase.' + key);
    const area = node('div'), status = hint(uiLabel('provider.loading')), result = node('div');
    status.setAttribute('role', 'status');
    panel = area;
    root.replaceChildren(node('div', 'card-title', node('h2', '', text('title')),
      node('div', 'button-row', button(uiLabel('traffic.refresh'), purchase),
        button(uiLabel('personal.close'), reset))), area, status, result);
    const provider = node('select');
    try {
      const state = await api('/api/personal/purchase-providers', {});
      if (panel !== area) return;
      if (!state.providers.length) {
        status.textContent = uiLabel('provider.limitEmpty');
        return;
      }
      for (const name of state.providers) provider.append(new Option(name, name));
    } catch {
      if (panel === area) status.textContent = label('failed');
      return;
    }
    status.textContent = '';
    const form = node('form'), rows = node('div', 'field-grid two');
    const field = (name, control) => rows.append(node('label', '', node('span', '', name), control));
    field(uiLabel('personal.provider'), provider);
    const dates = new Map(), now = Date.now();
    for (const [key, name, offset] of [['purchased_from','from',-1], ['purchased_until','until',0],
        ['checks_from','checksFrom',-1], ['checks_until','checksUntil',0], ['refund_until','deadline',null]]) {
      const input = node('input');
      input.type = 'datetime-local';
      input.required = key !== 'refund_until';
      input.step = '1';
      if (offset !== null) input.value = new Date(now + offset * 86400000).toISOString().slice(0,19);
      dates.set(key, input);
      field(text(name), input);
    }
    const country = node('input'), limit = node('input');
    country.maxLength = 2;
    country.pattern = '[A-Za-z]{2}';
    country.autocomplete = 'off';
    limit.type = 'number';
    limit.min = '1';
    limit.max = '1000000000000';
    field(text('country'), country);
    const network = node('select'), overlap = node('input');
    network.name = 'network_type';
    network.append(new Option(text('notRequested'), ''));
    const kinds = ['mobile', 'hosting', 'residential', 'isp'];
    for (const kind of kinds) network.append(new Option(label(kind), kind));
    field(text('networkExpected'), network);
    overlap.name = 'public_overlap';
    overlap.type = 'checkbox';
    field(text('checkPublic'), overlap);
    const deny = node('input');
    deny.type = 'checkbox';
    deny.name = 'blacklist_overlap';
    field(text('checkDeny'), deny);
    const timeline = node('input');
    timeline.type = 'checkbox';
    timeline.name = 'include_timeline';
    field(text('includeTimeline'), timeline);
    field(uiLabel('personal.trafficLimitMb'), limit);
    const days = node('input');
    days.type = 'number';
    days.min = '1';
    days.max = '366';
    days.value = '7';
    days.required = true;
    field(text('renewalDays'), days);
    const assess = node('input'), age = node('input');
    assess.type = 'checkbox';
    assess.name = 'acceptance_summary';
    field(text('acceptReview'), assess);
    age.type = 'number';
    age.name = 'acceptance_stale_hours';
    age.min = '1';
    age.max = '8784';
    age.value = '24';
    age.required = true;
    age.disabled = true;
    field(text('acceptFresh'), age);
    assess.addEventListener('change', () => { age.disabled = !assess.checked; });
    const build = button(label('build'), () => form.requestSubmit());
    form.append(rows, hint(text('addressHint')), hint(text('denyScope')), hint(text('renewalHint')), build);
    area.append(hint(text('hint')), form);
    let revision = 0;
    form.addEventListener('input', () => {
      revision++;
      status.textContent = '';
      result.replaceChildren();
    });
    form.onsubmit = async event => {
      event.preventDefault();
      if (build.disabled || panel !== area || !form.reportValidity()) return;
      const request = {provider:provider.value, renewal_days:days.valueAsNumber};
      for (const [key, input] of dates) {
        if (input.value || input.required) request[key] = input.value + 'Z';
      }
      if (country.value) request.country = country.value;
      if (network.value) request.network_type = network.value;
      if (overlap.checked) request.public_overlap = true;
      if (assess.checked) {
        request.acceptance_summary = true;
        request.acceptance_stale_hours = age.valueAsNumber;
      }
      if (deny.checked) request.blacklist_overlap = true;
      if (timeline.checked) request.include_timeline = true;
      if (limit.value) request.traffic_limit_mb = limit.valueAsNumber;
      const current = ++revision;
      const active = () => panel === area && revision === current;
      build.disabled = true;
      result.replaceChildren();
      status.textContent = uiLabel('provider.loading');
      try {
        const report = await api('/api/personal/purchase-history', request);
        if (!active()) return;
        if (report.schema !== 'purchase-history/1' || !report.renewal ||
            report.conditions?.renewal_days !== request.renewal_days ||
            report.conditions.network_type !== request.network_type ||
            report.conditions.public_overlap !== request.public_overlap ||
            report.conditions.blacklist_overlap !== request.blacklist_overlap ||
            report.conditions.include_timeline !== request.include_timeline ||
            Boolean(report.blacklist_overlap) !== Boolean(request.blacklist_overlap) ||
            Boolean(report.network) !== Boolean(request.network_type) ||
            Boolean(report.public_overlap) !== Boolean(request.public_overlap)) throw new Error();
        // Detailed timing is opt-in. Reject unrequested history or extra fields
        // before offering an anonymous file for a support request.
        if (request.include_timeline) {
          if (!Array.isArray(report.items) || report.items.length !== report.summary.items) throw new Error();
          for (const item of report.items) {
            if (!Array.isArray(item.timeline) || item.timeline.length !== item.observations) throw new Error();
            let previous = Math.max(report.conditions.checks_from, item.added_at);
            for (const event of item.timeline) {
              if (!event || Object.keys(event).length !== 2 || !Number.isFinite(event.at) ||
                  event.at < previous || event.at > report.conditions.checks_until ||
                  typeof event.status !== 'string' || !Object.hasOwn(item.statuses, event.status)) throw new Error();
              previous = event.at;
            }
          }
        } else if (report.items?.some(item => Object.hasOwn(item, 'timeline'))) throw new Error();
        const assessment = batchAssessment(report, request, text);
        const rules = report.blacklist_overlap;
        const denyLabels = {matched:'denyMatch', not_listed:'notListed', unknown_ip:'denyUnknown',
          incomplete:'denyIncomplete', no_data:'denyEmpty'};
        if (rules) {
          if (rules.scope !== 'local_entry_ip_cidr' || !['ready','missing','empty','corrupt'].includes(rules.state) ||
              !Array.isArray(report.items) || report.items.length !== report.summary.items) throw new Error();
          const totals = {matched:0, not_listed:0, unknown_ip:0, incomplete:0, no_data:0};
          for (const item of report.items) {
            const state = item.blacklist_overlap;
            if (typeof state !== 'string' || !Object.hasOwn(totals, state)) throw new Error();
            totals[state]++;
          }
          if (Object.keys(totals).some(key => totals[key] !== rules[key])) throw new Error();
          for (const key of ['matched','not_listed']) {
            const v4 = rules.families.ipv4[key], v6 = rules.families.ipv6[key], unique = rules.unique_ips[key];
            if (![v4,v6,unique].every(n => Number.isSafeInteger(n) && n >= 0) ||
                v4 + v6 !== totals[key] || unique > totals[key] || Boolean(unique) !== Boolean(totals[key]))
              throw new Error();
          }
        }
        const cross = report.network?.crosscheck;
        const crossLabels = {agreed:'agreed', disputed:'disputed', unknown:'noConsensus'};
        if (cross !== undefined) {
          if (!cross || !['ready','duplicate','unavailable'].includes(cross.state) || !Array.isArray(report.items))
            throw new Error();
          const totals = {agreed:0, disputed:0, unknown:0};
          for (const item of report.items) {
            const state = item.network_crosscheck;
            if (typeof state !== 'string' || !Object.hasOwn(totals, state) ||
                (state !== 'unknown' && (cross.state !== 'ready' || item.network_match === 'unknown')))
              throw new Error();
            totals[state]++;
          }
          if (Object.keys(totals).some(key => totals[key] !== cross[key])) throw new Error();
        }
        const summary = report.summary;
        if (!summary.items) {
          status.textContent = text('empty');
          return;
        }
        status.textContent = '';
        const body = node('tbody'), renewal = report.renewal;
        function row(title, value, tableBody = body) {
          tableBody.append(node('tr', '', node('th', '', title), node('td', '', value)));
        }
        if (renewal) {
          const review = node('tbody');
          row(text('due'), count(renewal.due), review);
          row(text('dueFailed'), count(renewal.fault_confirmed), review);
          row(text('dueWorking'), count(renewal.working), review);
          row(text('dueStale'), count(renewal.stale), review);
          row(text('dueUnchecked'), count(renewal.unchecked), review);
          row(text('dueInconclusive'), count(renewal.inconclusive), review);
          row(text('dueIncomplete'), count(renewal.incomplete), review);
          row(text('unknownExpiry'), count(renewal.unknown_expiry), review);
          result.append(node('h3', '', text('renewalTitle') + ' · ' + renewal.from_date + ' – ' + renewal.through_date),
            node('table', '', review), node('h3', '', text('acceptance')));
        }
        row(label('accesses'), count(summary.items));
        for (const key of ['working', 'fault_confirmed', 'intermittent', 'unconfirmed',
            'not_attributable', 'unchecked']) row(text(key), count(summary[key]));
        if (report.conditions.country) row(text('mismatch'), count(summary.country_mismatch));
        row(text('traffic'), count(report.traffic.total_bytes));
        if (report.refund) {
          if (!Number.isFinite(report.refund.deadline_at) || !Number.isFinite(report.refund.remaining_seconds)
              || report.refund.remaining_seconds < 0)
            throw new Error();
          row(text('deadline'), node('div', '', report.refund.deadline, ' · ',
            refundClock(report.refund, text, assessment)));
        }
        result.append(node('table', '', body));
        if (assessment) result.append(assessment.section);
        const hasExitComparison = report.items?.some(entry =>
          entry.country_evidence && (entry.country_evidence.status !== 'single' ||
            entry.country_evidence.counts?.conflict > 0));
        const hasExitQuality = report.items?.some(entry => Object.hasOwn(entry, 'exit_quality'));
        if (report.network || report.public_overlap || rules || hasExitComparison || hasExitQuality) {
          const claims = report.network, listing = report.public_overlap;
          if (!Array.isArray(report.items) || report.items.length !== summary.items) throw new Error();
          const fields = [text('itemNumber')];
          const details = node('tbody');
          if (hasExitComparison) fields.push(uiLabel('personal.exitCountry'));
          if (hasExitQuality) fields.push(uiLabel('trial.exitQuality'));
          if (claims) {
            fields.push(label('endpointType'), text('networkExpected'));
            row(text('match'), count(claims.matched));
            row(text('mismatchType'), count(claims.mismatched));
            row(label('endpointType') + ' · ' + label('unspecified'), count(claims.unknown));
            if (claims.state !== 'ready') result.append(hint(text('noNetwork')));
          }
          if (cross) {
            fields.push(text('crosscheck'));
            const audit = node('tbody');
            for (const key of Object.keys(crossLabels)) row(text(crossLabels[key]), count(cross[key]), audit);
            result.append(node('h3', '', text('crosscheck')), node('table', '', audit), hint(text('crosscheckScope')));
            if (cross.state !== 'ready')
              result.append(hint(text(cross.state === 'duplicate' ? 'duplicateSource' : 'crosscheckUnavailable')));
          }
          if (listing) {
            fields.push(text('publicTitle'));
            row(text('publicTitle'), count(listing.matched));
            row(text('notListed'), count(listing.not_listed));
            row(text('publicTitle') + ' · ' + label('unspecified'), count(listing.unknown));
            if (listing.state !== 'ready') result.append(hint(text('noPublic')));
          }
          if (rules) {
            fields.push(text('denyTitle'));
            const local = node('tbody');
            if (rules.state === 'ready') {
              for (const key of ['matched','not_listed']) {
                const title = text(denyLabels[key]);
                row(title, count(rules[key]), local);
                row(title + ' · ' + text('uniqueIps'), count(rules.unique_ips[key]), local);
                for (const family of ['ipv4','ipv6'])
                  row(title + ' · ' + (family === 'ipv4' ? 'IPv4' : 'IPv6'), count(rules.families[family][key]), local);
              }
              for (const key of ['unknown_ip','incomplete']) {
                if (rules[key]) row(text(denyLabels[key]), count(rules[key]), local);
              }
            }
            result.append(node('h3', '', text('denyTitle')));
            if (rules.state === 'ready') result.append(node('table', '', local));
            else result.append(hint(text(rules.state === 'corrupt' ? 'denyInvalid' : 'denyEmpty')));
          }
          function exitQualityCell(entry) {
            if (!Object.hasOwn(entry, 'exit_quality')) return '—';
            const q = entry.exit_quality;
            const cutoff = report.generated_at - (request.acceptance_stale_hours ?? 24) * 3600;
            if (!q || Object.keys(q).length !== 3 || ![...kinds, 'unknown'].includes(q.network) ||
                !['listed', 'not_listed', 'unknown'].includes(q.denylist) || !Number.isFinite(q.at) ||
                !Number.isFinite(cutoff) || q.at < Math.max(cutoff, report.conditions.checks_from, entry.added_at) ||
                q.at > report.conditions.checks_until || q.at !== entry.last_check_at || q.at !== entry.last_passed_at ||
                !entry.country_evidence || entry.timeline?.at(-2)?.at === q.at) throw new Error();
            const kind = q.network === 'unknown' ? 'unspecified' : q.network;
            const listed = q.denylist === 'listed';
            const match = listed ? uiLabel('trial.exitListed') : q.denylist === 'not_listed'
              ? text('notListed') : text('denyTitle') + ' · ' + label('unspecified');
            const stamp = new Date(q.at * 1000).toISOString();
            const time = node('time', 'hint', uiLabel('personal.lastCheck') + ' · ' +
              stamp.replace('T', ' ').replace(/(?:\.000)?Z$/, ' UTC'));
            time.dateTime = stamp;
            return node('div', '', node('div', '', label('networkType') + ' · ' + label(kind)),
              node('div', listed ? 'badge warn' : 'hint', match), time);
          }
          for (const entry of report.items) {
            const cells = [count(entry.item)];
            if (hasExitComparison) {
              const geo = entry.country_evidence;
              if (!geo) cells.push('—');
              else {
                const code = v => typeof v === 'string' && /^[A-Z]{2}$/.test(v) ? v : '—';
                const pair = code(geo.primary) + ' / ' + code(geo.secondary);
                const state = geo.status === 'confirmed' ? 'agreed' : geo.status === 'conflict' ? 'disputed' :
                  geo.status === 'error' ? 'crosscheckUnavailable' : 'noConsensus';
                const prior = geo.status !== 'conflict' && isCount(geo.counts?.conflict) && geo.counts.conflict ?
                  ' · ' + text('disputed') + ' × ' + count(geo.counts.conflict) : '';
                cells.push(text(state) + ' · ' + pair + prior);
              }
            }
            if (hasExitQuality) cells.push(exitQualityCell(entry));
            if (claims) {
              cells.push(kinds.includes(entry.network_type) ? label(entry.network_type) : label('unspecified'));
              cells.push(entry.network_match === 'matched' ? text('match') :
                entry.network_match === 'mismatched' ? text('mismatchType') : label('unspecified'));
            }
            if (cross) cells.push(text(crossLabels[entry.network_crosscheck]));
            if (listing) cells.push(entry.public_overlap === 'matched' ? text('publicTitle') :
              entry.public_overlap === 'not_listed' ? text('notListed') : label('unspecified'));
            if (rules) cells.push(text(denyLabels[entry.blacklist_overlap]));
            details.append(node('tr', '', ...cells.map(value => node('td', '', value))));
          }
          const table = node('table', '', node('thead', '', node('tr', '',
            ...fields.map(value => node('th', '', value)))), details);
          const region = node('div', 'table-wrap', table);
          region.tabIndex = 0;
          region.setAttribute('role','region');
          region.setAttribute('aria-label', text('acceptance'));
          if (hasExitQuality) result.append(hint(uiLabel('vpn.exitQualityScope')));
          result.append(region);
        }
        if (!report.coverage.complete || report.traffic.lower_bound) result.append(hint(text('partial')));
        if (report.traffic.exceeded) result.append(hint(text('limit')));
        result.append(hint(text('note')), button(label('saveJson'), async () => {
          if (!active()) return;
          try {
            const file = new Blob([JSON.stringify(report, null, 2) + '\n'], {type:'application/json'});
            await saveAsFallback(file, 'purchase-history.json');
          } catch {
            if (active()) status.textContent = label('saveFailed');
          }
        }));
      } catch (error) {
        if (active()) result.replaceChildren();
        if (active()) status.textContent = error?.code === 'too_many_items' ? text('tooMany') :
          error?.code?.startsWith('invalid_') ? text('invalid') : label('failed');
      } finally {
        if (panel === area) build.disabled = false;
      }
    };
  }

  function reset() {
    panel = null;
    const check = button(uiLabel('purchase.title'), purchase);
    check.dataset.tool = 'purchase';      // The page with all tools leads here.
    root.replaceChildren(node('div', 'card-title', node('h2', '', label('title')),
      node('div', 'button-row', button(label('load'), load), button(label('matrix'), matrix),
        button(label('networks'), networks), check,
        ...(showRenewal ? [button(uiLabel('purchase.renewalTitle'), showRenewal)] : []),
        button(uiLabel('meter.title'), usage))), hint(label('scope')));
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
  // The advisory is independent of the detailed provider report. It reads
  // only aggregate counts, never asks for a password, and never starts a job.
  function renewalNotice(box) {
    const text = key => uiLabel('purchase.' + key);
    const groups = {working:'dueWorking', fault_confirmed:'dueFailed', stale:'dueStale',
      unchecked:'dueUnchecked', inconclusive:'dueInconclusive', incomplete:'dueIncomplete'};
    let revision = 0, timer, days = 7, expanded = false;
    const visible = () => currentTab === 'sources' && !document.hidden;
    function clear() {
      ++revision;
      clearTimeout(timer);
      box.hidden = true;
      box.replaceChildren();
    }
    function draw(data) {
      const period = node('input');
      period.type = 'number';
      period.min = '1';
      period.max = '366';
      period.required = true;
      period.value = String(days);
      const review = button(text('renewalTitle') + ' · ' + text('title'), () => {
        purchase();
        root.scrollIntoView({block:'start'});
      });
      const heading = node('div', 'card-title', node('h2', '', text('renewalTitle')), review);
      const info = node('div', 'imp-counters');
      info.setAttribute('role', 'status');
      function add(target, title, value) {
        target.append(node('span', 'imp-counter', title, node('b', '', count(value))));
      }
      add(info, text('due'), data.due);
      add(info, text('dueFailed'), data.fault_confirmed);
      const details = node('details', '', node('summary', '', text('renewalDays') + ' · ' + days));
      const counters = node('div', 'imp-counters');
      for (const [field, key] of Object.entries(groups)) {
        if (field !== 'fault_confirmed') add(counters, text(key), data[field]);
      }
      add(counters, text('unknownExpiry'), data.unknown_expiry);
      add(counters, uiLabel('personal.expired'), data.expired);
      const apply = button(t('viewEdit.apply'), () => {
        if (!period.reportValidity() || !Number.isInteger(period.valueAsNumber)) return;
        days = period.valueAsNumber;
        expanded = true;
        load(true);
      });
      period.addEventListener('keydown', e => {
        if (e.key === 'Enter') { e.preventDefault(); apply.click(); }
      });
      details.append(hint(text('renewalHint')), counters,
        node('div', 'button-row', node('label', '', text('renewalDays'), period), apply));
      details.open = expanded;
      details.addEventListener('toggle', () => { if (box.contains(details)) expanded = details.open; });
      box.replaceChildren(heading, info, details);
      box.hidden = false;
    }
    async function load(manual = false) {
      clearTimeout(timer);
      if (!visible()) return clear();
      const seq = ++revision;
      const valid = () => visible() && seq === revision;
      try {
        if (!manual && box.contains(document.activeElement)) return;
        const data = await api('/api/personal/renewal-alerts', {days}, {timeoutMs:8000});
        if (!valid()) return;
        const fields = Object.keys(groups);
        if (!data || data.days !== days || ![...fields,'due','unknown_expiry','expired'].every(k => isCount(data[k])) ||
            fields.reduce((sum,k) => sum + data[k],0) !== data.due) throw new Error();
        if (data.due || expanded || manual) draw(data);
        else { box.hidden = true; box.replaceChildren(); }
      } catch {
        if (valid()) {
          box.hidden = false;
          box.replaceChildren(hint(text('renewalTitle') + ' · ' + label('failed')),
            button(uiLabel('traffic.refresh'), () => load(true)));
        }
      } finally {
        if (valid()) timer = setTimeout(() => load(), 15 * 60 * 1000);
      }
    }
    function changed() {
      clear();
      if (visible()) timer = setTimeout(() => load(), 100);
    }
    for (const event of ['pwb:tab', 'pwb:language', 'pwb:provider-change', 'pwb:personal-change',
      'pwb:vault-change', 'pwb:check-settled', 'visibilitychange']) document.addEventListener(event, changed);
    window.addEventListener('pagehide', clear);
    changed();
    return async () => {
      expanded = true;
      await load(true);
      if (visible() && !box.hidden) {
        box.scrollIntoView({block:'nearest'});
        box.querySelector('input')?.focus();
      }
    };
  }
  const renewalBox = document.getElementById('renewal-alerts');
  const showRenewal = renewalBox ? renewalNotice(renewalBox) : null;

  document.addEventListener('pwb:tab', () => { if (currentTab !== 'sources') reset(); });
  document.addEventListener('pwb:language', reset);
  document.addEventListener('pwb:provider-change', reset);
  document.addEventListener('pwb:personal-change', reset);
  document.addEventListener('pwb:vault-change', reset);
  window.addEventListener('pagehide', reset);
  reset();
})();
