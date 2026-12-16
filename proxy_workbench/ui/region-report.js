(() => {
  'use strict';
  const panel = document.getElementById('region-report-panel');
  if (!panel) return;
  const file = panel.querySelector('input');
  const status = panel.querySelector('[role=status]');
  const area = panel.querySelector('.table-wrap');
  const clear = panel.querySelector('button');
  const text = (key, values) => uiLabel('regionFile.' + key, values);
  let generation = 0;

  // Present saved measurements only. No raw target, operator label, error
  // string, run identifier or filename is copied into the report table.
  function readReport(report) {
    const verdicts = ['open', 'slow', 'marker_failed', 'unavailable', 'country_unverified', 'indeterminate'];
    function require(valid) { if (!valid) throw new Error(); }
    const bounded = (n, min, max) => Number.isInteger(n) && n >= min && n <= max;
    require(report?.schema === 'region-report/1' && bounded(report.generated_at, 0, 4102444800));
    const {countries, ports, totals, comparison, sources, freshness, thresholds} = report;
    require(Array.isArray(countries) && bounded(countries.length, 2, 20) && totals.countries === countries.length);
    require(Array.isArray(ports) && bounded(ports.length, countries.length, 50) && totals.ports === ports.length);
    require(bounded(thresholds.slow_ms, 100, 60000) && typeof freshness.fresh === 'boolean');
    const seen = new Set();
    const names = new Set();
    const rows = countries.map(row => {
      const code = row.country;
      require(typeof code === 'string' && /^[A-Z]{2}$/.test(code) && !seen.has(code));
      seen.add(code);
      const samples = ports.filter(port => port.country === code);
      require(samples.length && samples.length === row.ports);
      const states = new Set(), statuses = new Set(), traces = [];
      let measured = 0, latest = 0;
      for (const sample of samples) {
        const {verdict, browser, geo, name} = sample;
        require(verdicts.includes(verdict) && typeof name === 'string' && !names.has(name));
        names.add(name);
        states.add(verdict);
        if (geo.status === 'verified') measured++;
        if (browser && Object.hasOwn(browser, 'redirects')) {
          const hops = browser.redirects;
          const safe = path => typeof path === 'string' && path.length <= 160 &&
            (path === '/[redacted]' || /^\/(?:[A-Za-z0-9._~-]{1,32}\/)*[A-Za-z0-9._~-]{0,32}$/.test(path));
          require(Array.isArray(hops) && hops.length <= 6);
          const parts = [];
          for (const hop of hops) {
            require([301,302,303,307,308].includes(hop?.status) && safe(hop.path));
            require(hop.location === null || safe(hop.location));
            if (parts.length) require(parts.at(-1) === hop.path);
            else parts.push(hop.path);
            parts.push(String(hop.status), hop.location);
          }
          if (parts.length) {
            if (parts.at(-1) == null) parts[parts.length-1] = '—';
            traces.push(parts.join(' → '));
          } else traces.push(browser.http_reached ? uiLabel('redirectReview.directResponse') : '—');
        }
        if (browser?.http_status != null) {
          require(bounded(browser.http_status, 100, 599));
          statuses.add(browser.http_status);
        }
        if (verdict === 'open' || verdict === 'slow') {
          require(sources.linked === true && freshness.fresh && geo.status === 'verified');
          require(browser?.status === 'ok' && browser.http_ok === true && browser.dom_ready === true &&
            browser.tls_verified === true && browser.isolated_context === true);
          require(bounded(sample.latency_ms, 0, 600000) && sample.latency_ms === browser.latency_ms);
          require((sample.latency_ms >= thresholds.slow_ms) === (verdict === 'slow'));
          latest = Math.max(latest, sample.latency_ms);
        }
      }
      const verdict = states.size === 1 ? samples[0].verdict :
        states.size === 2 && states.has('open') && states.has('slow') ? 'slow' : 'indeterminate';
      const latency = ['open', 'slow'].includes(verdict) ? latest : null;
      const codes = [...statuses].sort((a, b) => a - b);
      require(row.verdict === verdict && row.latency_ms === latency && row.verified_ports === measured);
      require(JSON.stringify(codes) === JSON.stringify(row.http_statuses));
      return {code, verdict, latency, statuses:codes.join(', '), measured, count:samples.length, traces};
    });
    require(names.size === ports.length);
    for (const verdict of verdicts) {
      const group = rows.filter(r => r.verdict === verdict).map(r => r.code);
      require(totals[verdict] === group.length &&
        JSON.stringify(comparison.by_verdict[verdict]) === JSON.stringify(group));
    }
    require(sources.viewport === undefined || ['desktop','phone','mobile'].includes(sources.viewport));
    return {rows, at:new Date(report.generated_at * 1000), slow:thresholds.slow_ms,
      phone:sources.viewport === 'phone', mobile:sources.viewport === 'mobile'};
  }

  function show(report) {
    const table = document.createElement('table');
    table.className = 'imp-table';
    table.setAttribute('aria-label', text('title'));
    function row(parent, tag, cells) {
      const tr = parent.insertRow();
      for (const value of cells) {
        const cell = document.createElement(tag);
        if (tag === 'th') cell.scope = 'col';
        cell.textContent = value;
        tr.append(cell);
      }
    }
    const showSteps = report.rows.some(result => result.traces.length);
    row(table.createTHead(), 'th', [t('col.country'), uiLabel('personal.status'), uiLabel('vpn.verified'),
      'HTTP', t('col.latency') + ' · ' + uiLabel('personal.ms'),
      ...(showSteps ? [uiLabel('redirectReview.colChains')] : [])]);
    const body = table.createTBody();
    for (const result of report.rows) {
      const verdict = {
        open:text('open'), slow:uiLabel('group.labSlow'), marker_failed:text('marker'),
        unavailable:uiLabel('personal.unavailable'), country_unverified:text('country'),
        indeterminate:uiLabel('failures.unavailable')
      }[result.verdict];
      row(body, 'td', [result.code, verdict, result.measured + '/' + result.count,
        result.statuses || '—', result.latency == null ? '—' : String(result.latency),
        ...(showSteps ? [result.traces.join(' · ') || '—'] : [])]);
    }
    status.textContent = text('recorded', {date:report.at.toLocaleString(lang), ms:report.slow}) +
      (report.mobile ? ' · 390 × 844 · mobile · DPR 3' : report.phone ? ' · 390 × 844' : '');
    area.replaceChildren(table);
  }

  function reset() {
    generation++;
    file.value = '';
    status.textContent = '';
    area.replaceChildren();
    clear.disabled = true;
  }
  file.addEventListener('change', async () => {
    const upload = file.files?.[0];
    reset();
    if (!upload) return;
    const token = generation;
    clear.disabled = false;
    try {
      if (!upload.size || upload.size > 256 * 1024) throw new Error();
      const raw = await upload.arrayBuffer();
      if (token !== generation || !panel.open || document.hidden || currentTab !== 'results') return;
      show(readReport(JSON.parse(new TextDecoder('utf-8', {fatal:true}).decode(raw))));
    } catch {
      if (token === generation) status.textContent = text('invalid');
    }
  });
  clear.addEventListener('click', () => { reset(); file.focus(); });
  panel.addEventListener('toggle', () => { if (!panel.open) reset(); });
  document.addEventListener('pwb:tab', () => { if (currentTab !== 'results') reset(); });
  document.addEventListener('visibilitychange', () => { if (document.hidden) reset(); });
  document.addEventListener('pwb:language', reset);
  window.addEventListener('pagehide', reset);
  reset();
})();
