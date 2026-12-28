// The dashboard is local and opt-in. Language changes reuse the last response.
(() => {
  'use strict';
  const root = $('quality-dashboard');
  if (!root) return;
  const word = name => t('quality.' + name);

  root.innerHTML = `<details class="advanced-accordion">
    <summary></summary>
    <div class="accordion-content">
      <div class="button-row">
        <label class="tb-mini-field"><span></span><select></select></label>
        <button type="button" class="button light chip"></button>
        <button type="button" id="quality-report-preview" class="button light chip" disabled
                aria-haspopup="dialog" aria-controls="share-report-dialog"></button>
        <button type="button" id="quality-changes-open" class="button light chip"
                aria-haspopup="dialog" aria-controls="quality-changes"></button>
        <label class="check-label"><input type="checkbox" id="quality-compare"><span></span></label>
        <label class="check-label"><input type="checkbox" id="quality-networks"><span id="quality-networks-label"></span></label>
        <label class="check-label"><input type="checkbox" id="quality-live" checked><span id="quality-live-label"></span></label>
      </div>
      <p class="hint" id="quality-stamp"></p>
      <p class="hint" role="status"></p>
      <div class="quality-content"></div>
    </div>
  </details>`;
  const panel = root.querySelector('details');
  const period = root.querySelector('select');
  const refresh = root.querySelector('button');
  const preview = root.querySelector('#quality-report-preview');
  const changes = root.querySelector('#quality-changes-open');
  const compare = root.querySelector('#quality-compare');
  const networks = root.querySelector('#quality-networks');
  const status = root.querySelector('[role="status"]');
  const output = root.querySelector('.quality-content');
  const collection = $('result-collection');
  let result = null, loading = false, failed = false, sequence = 0;

  // Codes can come from imported diagnostics. Only these have a name and an advice.
  const reasonCodes = new Set(['timeout', 'dns', 'tcp', 'handshake', 'tls', 'auth', 'rate_limit', 'http3', 'http4', 'http5',
    'assertion', 'content', 'budget', 'scope', 'device_network', 'other']);

  function renderFailures(time, percent) {
    const {failure_reasons: reasons = {}, comparison, totals, buckets, interval} = result;
    const past = comparison?.previous_failures || {};
    const keys = [...new Set([...Object.keys(reasons), ...Object.keys(past)])]
      .filter(key => reasonCodes.has(key))
      .sort((a, b) => (reasons[b]?.count || 0) - (reasons[a]?.count || 0)
          || (past[b] || 0) - (past[a] || 0) || a.localeCompare(b));
    if (!keys.length) return '';
    const names = {http3: 'HTTP 3xx', http4: 'HTTP 4xx', http5: 'HTTP 5xx',
      timeout: word('timeout'), auth: word('auth'), assertion: word('mismatch'), content: word('content'), other: word('other')};
    const signed = new Intl.NumberFormat(lang, {maximumFractionDigits: 1, signDisplay: 'exceptZero'});
    const share = (n, count) => count ? percent.format(n / count) : '—';
    const items = keys.map(key => {
      const row = reasons[key];
      const name = names[key] || t('diag.stage.' + key);
      const n = row?.count || 0;
      const prior = past[key] || 0;
      const before = comparison?.previous_checks;
      const change = before && totals.checks && !comparison.limited && !result.limited
        ? signed.format(100 * (n / totals.checks - prior / before)) + ' ' + word('points') : '—';
      const trend = comparison
        ? `${share(prior, before)} → ${share(n, totals.checks)} · ${change}`
        : share(n, totals.checks);
      const slots = (row?.buckets || []).map((count, i) => {
        if (!count) return '';
        const slot = buckets[i];
        return `<tr><td>${esc(time(slot.start))} – ${esc(time(slot.start + interval))}</td>
          <td>${fmt(count)} / ${fmt(slot.checks)}</td><td>${esc(share(count, slot.checks))}</td></tr>`;
      }).reverse().join('');
      return `<details class="diag-loss" data-reason="${esc(key)}">
        <summary><strong>${esc(name)}</strong> · ${totals.checks ? fmt(n) : '—'} · ${esc(trend)}</summary>
        <p class="hint">${esc(word('unique'))} · ${totals.checks ? fmt(row?.unique || 0) : '—'}${comparison
          ? ' · ' + esc(t('results.compareBefore')) + ' ' + (before ? fmt(prior) + ' / ' + fmt(before) : '—')
          + ' · ' + esc(t('results.compareAfter')) + ' ' + (totals.checks ? fmt(n) + ' / ' + fmt(totals.checks) : '—') : ''}</p>
        <p class="diag-action">${esc(word('advice.' + key))}</p>
        ${slots ? `<div class="table-wrap" tabindex="0" data-scroll="failure-${esc(key)}"><table class="matrix-table" aria-label="${esc(name)}">
          <thead><tr><th scope="col">${esc(t('col.time'))}</th><th scope="col">${esc(t('view.failed'))} / ${esc(word('checks'))}</th>
            <th scope="col">%</th></tr></thead><tbody>${slots}</tbody>
        </table></div>` : ''}
      </details>`;
    });
    return `<details class="advanced-accordion" id="quality-failures">
      <summary>${esc(word('failures'))}${totals.checks ? ' · ' + fmt(totals.failed) + ' / ' + fmt(totals.checks) : ''}</summary>
      <p class="hint">${esc(word('failureHint'))}</p>
      <div class="maint-list">${items.join('')}</div>
    </details>`;
  }

  function renderNetworks(ratio, latency) {
    const data = result.networks;
    if (!data) return '';
    const headings = ['ASN', word('unique'), t('col.success'), t('view.failed'), 'P50', 'P95'];
    if (result.comparison) headings.push(word('matched'), word('recovered'), word('regressed'));
    const rows = data.rows.map(row => {
      const cells = [fmt(row.unique), ratio(row), fmt(row.failed), latency(row.median_ms), latency(row.p95_ms)];
      if (result.comparison) {
        cells.push(fmt(row.matched), row.matched ? fmt(row.recovered) : '—', row.matched ? fmt(row.regressed) : '—');
      }
      return `<tr><th scope="row">AS${esc(row.asn)}</th>${cells.map(value => `<td>${esc(value)}</td>`).join('')}</tr>`;
    });
    const size = data.rows.length < data.total ? `${fmt(data.rows.length)}/${fmt(data.total)}` : fmt(data.total);
    return `<section aria-label="${esc(word('networks'))}">
      <h3>${esc(word('networks'))} · ${esc(size)}</h3>
      <p class="hint">${esc(word('networksHint'))} ${result.comparison ? esc(word('sameNetwork')) : ''}</p>
      ${data.unknown ? `<p class="hint">${esc(word('missingAsn'))} · ${fmt(data.unknown)}. ${esc(word('needAsn'))}</p>` : ''}
      ${rows.length ? `<div class="table-wrap" tabindex="0" data-scroll="networks"><table class="matrix-table" aria-label="${esc(word('networks'))}">
        <thead><tr>${headings.map(label => `<th scope="col">${esc(label)}</th>`).join('')}</tr></thead>
        <tbody>${rows.join('')}</tbody>
      </table></div>` : ''}
    </section>`;
  }

  function renderComparison(time, ratio, latency, stat) {
    const c = result.comparison;
    if (!c) return '';
    const {before, after, matched} = c;
    const dates = [c.start, result.start, result.end].map(time);
    const headings = [t('results.compareMetric'), dates[0] + ' – ' + dates[1],
                      dates[1] + ' – ' + dates[2], t('results.compareDelta')];
    const signed = new Intl.NumberFormat(lang, {maximumFractionDigits: 1, signDisplay: 'exceptZero'});
    const metric = (name, old, current, delta) =>
      `<tr><th scope="row">${esc(name)}</th><td>${esc(old)}</td><td>${esc(current)}</td><td>${esc(delta)}</td></tr>`;
    const rows = [metric(word('unique'), fmt(c.previous_unique), fmt(c.current_unique),
                         c.previous_unique && c.current_unique ? signed.format(c.current_unique - c.previous_unique) : '—')];
    if (matched) {
      const diff = after.passed - before.passed;
      rows.push(metric(t('details.success'), fmt(before.passed), fmt(after.passed), signed.format(diff)));
      rows.push(metric(t('col.success'), ratio(before), ratio(after),
                       signed.format(100 * diff / matched) + ' ' + word('points')));
      for (const [key, name] of [['median_ms', 'P50'], ['p95_ms', 'P95']]) {
        const change = before.latency_count ? ms(signed.format(after[key] - before[key])) : '—';
        rows.push(metric(t('col.latency') + ' ' + name, latency(before[key]), latency(after[key]), change));
      }
    }
    return `<section aria-label="${esc(word('compare'))}">
      <div class="reputation-card-grid">
        ${stat(word('matched'), fmt(matched))}
        ${matched ? stat(word('recovered'), fmt(c.recovered)) + stat(word('regressed'), fmt(c.regressed)) : ''}
      </div>
      <p class="hint">${esc(matched ? word('lastCheck') : word('unmatched'))}</p>
      <div class="table-wrap" tabindex="0" data-scroll="comparison"><table class="matrix-table" aria-label="${esc(word('compare'))}">
        <thead><tr>${headings.map(label => `<th scope="col">${esc(label)}</th>`).join('')}</tr></thead>
        <tbody>${rows.join('')}</tbody>
      </table></div>
      ${matched ? `<p class="hint">${esc(word('paired'))} (n=${fmt(before.latency_count)})</p>` : ''}
    </section>`;
  }

  function render() {
    updateStamp();
    preview.textContent = word('report');
    changes.textContent = t('movement.title');
    preview.disabled = loading || failed || typeof previewQualityHistory !== 'function'
      || !(result?.totals.checks || result?.comparison?.previous_checks);
    refresh.disabled = loading;
    refresh.textContent = t(failed ? 'results.retry' : 'common.refresh');
    status.textContent = failed ? word('error') : loading ? '…' : word('scope');
    if (!result) {
      output.innerHTML = '';
      return;
    }
    const expanded = new Set(Array.from(output.querySelectorAll?.('details[open]') || [],
      node => node.id || node.dataset.reason));
    const scroll = new Map(Array.from(output.querySelectorAll?.('[data-scroll]') || [],
      node => [node.dataset.scroll, [node.scrollTop, node.scrollLeft]]));
    const focused = document.activeElement?.closest?.('details');
    const focusedKey = focused && output.contains?.(focused) ? focused.id || focused.dataset.reason : null;
    const restore = () => {
      for (const node of output.querySelectorAll?.('details') || []) {
        const key = node.id || node.dataset.reason;
        if (expanded.has(key)) node.open = true;
        if (focusedKey === key) node.querySelector('summary')?.focus({preventScroll: true});
      }
      for (const node of output.querySelectorAll?.('[data-scroll]') || []) {
        const position = scroll.get(node.dataset.scroll);
        if (position) [node.scrollTop, node.scrollLeft] = position;
      }
    };

    const {totals, failures, buckets, limited, interval} = result;
    if (limited || result.comparison?.limited) status.textContent += ' ' + word('limited');
    const percent = new Intl.NumberFormat(lang, {style: 'percent', maximumFractionDigits: 1});
    const stamp = new Intl.DateTimeFormat(lang, {day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit'});
    const time = at => stamp.format(at * 1000);
    const latency = n => Number.isFinite(n) ? ms(fmt(n)) : '—';
    const ratio = row => row.checks ? percent.format(row.passed / row.checks) : '—';
    const stat = (name, value) => `<div class="rep-stat-col">
      <span class="rep-stat-label">${esc(name)}</span><strong>${esc(value)}</strong></div>`;
    const comparison = renderComparison(time, ratio, latency, stat);
    const breakdown = renderFailures(time, percent);
    if (!totals.checks) {
      status.textContent += ' ' + word('empty');
      output.innerHTML = breakdown + comparison;
      restore();
      return;
    }
    const errors = ['timeout', 'connection', 'http', 'other'].filter(key => failures[key])
      .map(key => esc(key === 'http' ? 'HTTP' : word(key)) + ' ' + esc(fmt(failures[key]))).join(' · ');
    const rows = buckets.slice().reverse().map(row => `<tr>
      <td>${esc(time(row.start))} – ${esc(time(row.start + interval))}</td>
      <td>${row.checks ? `<progress aria-hidden="true" max="${row.checks}" value="${row.passed}"></progress> ` : ''}${esc(ratio(row))}</td>
      <td>${row.checks ? esc(t('details.passedRatio', {passed: fmt(row.passed), total: fmt(row.checks)})) : '—'}</td>
      <td>${esc(fmt(row.failed))}</td><td>${esc(fmt(row.unique))}</td>
      <td>${esc(latency(row.median_ms))}</td><td>${esc(latency(row.p95_ms))}</td>
    </tr>`).join('');
    output.innerHTML = `<div class="reputation-card-grid">
      ${stat(t('details.passedRatio', {passed: fmt(totals.passed), total: fmt(totals.checks)}), ratio(totals))}
      ${stat(word('unique'), fmt(totals.unique))}
      ${stat(t('view.failed'), fmt(totals.failed))}
      ${stat(t('col.latency') + ' P50 / P95 (n=' + fmt(totals.latency_count) + ')',
            latency(totals.median_ms) + ' / ' + latency(totals.p95_ms))}
    </div>
    ${errors ? `<p class="hint">${errors}</p>` : ''}
    ${breakdown}
    ${comparison}
    ${renderNetworks(ratio, latency)}
    <div class="table-wrap" tabindex="0" data-scroll="history"><table class="matrix-table" aria-label="${esc(word('title'))}">
      <thead><tr>${[t('col.time'), t('col.success'), t('col.result'),
        t('view.failed'), word('unique'), 'P50', 'P95'].map(title => `<th scope="col">${esc(title)}</th>`).join('')}</tr></thead>
      <tbody>${rows}</tbody>
    </table></div>`;
    restore();
  }

  function translate() {
    root.querySelector('summary').textContent = word('title');
    root.querySelector('label span').textContent = word('period');
    root.querySelector('.check-label span').textContent = word('compare');
    root.querySelector('#quality-networks-label').textContent = word('networks');
    root.querySelector('#quality-live-label').textContent = word('live');
    const days = period.value || '7';
    period.innerHTML = [1, 7, 30].map(n => {
      const unit = n === 1 ? 'hour' : 'day';
      const text = new Intl.NumberFormat(lang, {style: 'unit', unit, unitDisplay: 'long'}).format(n === 1 ? 24 : n);
      return `<option value="${n}">${esc(text)}</option>`;
    }).join('');
    period.value = days;
    render();
  }

  // Follow the workbench's existing state notifications. No second poller.
  // An active scan can change every two seconds, while the history read may
  // span many thousands of observations. Coalesce only intermediate updates.
  const live = root.querySelector('#quality-live');
  const stamp = root.querySelector('#quality-stamp');
  const periodQuery = () => {
    const query = new URLSearchParams({days: period.value});
    if (collection?.value) query.set('collection', collection.value);
    if (compare.checked) query.set('compare', 'previous');
    if (networks.checked) query.set('networks', '1');
    return query.toString();
  };
  const publication = () => {
    const report = typeof state === 'undefined' ? null : state?.export;
    return JSON.stringify([report?.generation, report?.generated_at, report?.profile,
      report?.profile_revision, report?.collection_id, report?.network_id, report?.published]);
  };
  const signal = () => {
    if (typeof state === 'undefined') return '';
    const job = state?.job, progress = state?.progress;
    return JSON.stringify([job?.id, job?.finished_at, progress?.generation, progress?.checked,
      progress?.phase, state?.running]);
  };
  let loadedQuery = '', loadedPublication = '', loadedSignal = '';
  let lastRead = 0, pendingTimer = null;

  function updateStamp() {
    const date = result?.end;
    const parts = [];
    if (Number.isFinite(date) && date > 0) parts.push(word('updated') + ' ' + new Date(date * 1000).toLocaleString(lang));
    if (result && (loadedPublication !== publication() || loadedSignal !== signal())) parts.push(word('changed'));
    stamp.textContent = parts.join(' · ');
  }

  function cancelTimer() {
    if (pendingTimer !== null) clearTimeout(pendingTimer);
    pendingTimer = null;
  }

  function follow() {
    cancelTimer();
    if (!panel.open || document.hidden || (typeof currentTab !== 'undefined' && currentTab !== 'results')) return;
    if (periodQuery() !== loadedQuery) return load();
    updateStamp();
    if (!live.checked || loading) return;
    const published = loadedPublication !== publication();
    if (!published && (failed || loadedSignal === signal())) return;
    const scanning = typeof state !== 'undefined' && state?.running && state?.progress?.phase === 'scanning';
    const wait = 15000 - (Date.now() - lastRead);
    if (!published && scanning && wait > 0) {
      pendingTimer = setTimeout(follow, wait);
      return;
    }
    return load(true);
  }

  async function load(automatic = false) {
    cancelTimer();
    if (!panel.open) return;
    const request = ++sequence;
    const query = periodQuery();
    const refreshing = automatic === true && loadedQuery === query && result;
    const samePublication = loadedPublication === publication();
    if (!refreshing) result = null;
    loadedQuery = query;
    loadedPublication = publication();
    loadedSignal = signal();
    lastRead = Date.now();
    failed = false;
    loading = true;
    if (refreshing) {
      refresh.disabled = preview.disabled = true;
      status.textContent = '…';
    } else render();
    try {
      const data = await api('/api/quality?' + query);
      if (request === sequence) result = data;
    } catch {
      if (request === sequence) {
        failed = true;
        if (!samePublication) result = null;
      }
    } finally {
      if (request === sequence) {
        loading = false;
        render();
        follow();
      }
    }
  }

  panel.addEventListener('toggle', load);
  refresh.addEventListener('click', load);
  changes.addEventListener('click', () => openQualityChanges(Number(period.value)));
  preview.addEventListener('click', () => {
    if (preview.disabled || !result) return;
    if (loadedQuery !== periodQuery()) return load();
    previewQualityHistory(result);
  });
  period.addEventListener('change', load);
  compare.addEventListener('change', load);
  networks.addEventListener('change', load);
  collection?.addEventListener('change', load);
  live.addEventListener('change', follow);
  document.addEventListener('pwb:language', translate);
  document.addEventListener('pwb:state', follow);
  document.addEventListener('pwb:tab', follow);
  document.addEventListener('pwb:collection', follow);
  document.addEventListener('visibilitychange', follow);
  translate();
})();
