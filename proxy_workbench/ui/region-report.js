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
    const starts = new Set();
    const aliases = new Map();
    const outcomes = new Set([
      'ok', 'port_closed', 'proxy_failed', 'tunnel_failed', 'proxy_auth_required', 'tls_failed',
      'dns_failed', 'connection_refused', 'connection_reset', 'network_error', 'navigation_timeout',
      'dom_timeout', 'third_party_redirect', 'unapproved_redirect', 'redirect_limit', 'download_blocked', 'request_limit',
      'navigation_blocked', 'no_response', 'http_error', 'unexpected_redirect', 'rate_limited',
      'service_refused', 'ownership_unverified', 'dom_check_failed', 'invalid_selector'
    ]);
    function ownedSteps(browser, safe) {
      const {redirects:hops, chain_start:start, chain_final:final, code, http_status:http} = browser;
      require(safe(start) && browser.tls_verified === true && browser.isolated_context === true);
      if (browser.status === 'skipped') {
        require(!hops.length && final === null);
        return uiLabel('ownChain.skipped');
      }
      require(outcomes.has(code) && ['ok','failed','refused'].includes(browser.status));
      require(http === null || bounded(http, 100, 599));
      const resource = (id, path) => {
        require(typeof id === 'string' && /^h[1-6]\.p(?:[1-9]|1[0-9]|2[01])$/.test(id) && safe(path));
        if (aliases.has(id)) require(aliases.get(id) === path);
        aliases.set(id, path);
        return id + ' ' + path;
      };
      let id = 'h1.p1', path = start, stopped = false;
      const parts = [resource(id, path)];
      for (const [index, hop] of hops.entries()) {
        require(!stopped && [301,302,303,307,308].includes(hop?.status));
        require(hop.page === id && hop.path === path && (hop.next_page === null) === (hop.location === null));
        parts.push(String(hop.status));
        stopped = hop.next_page === null ||
          (index === hops.length - 1 && ['request_limit','redirect_limit'].includes(code));
        if (stopped) {
          require(http === hop.status && code !== 'ok');
          if (hop.next_page !== null) resource(hop.next_page, hop.location);
          parts.push(uiLabel('ownChain.blocked'));
        } else {
          id = hop.next_page;
          path = hop.location;
          parts.push(resource(id, path));
        }
      }
      const step = code === 'ok' ? null : hops.length + (stopped ? 0 : 1);
      require((browser.status === 'ok') === (code === 'ok') && final.page === id &&
        final.path === path && final.code === code && final.http_status === http && final.break_step === step);
      require(hops.length < 6 || stopped);
      if (!stopped) parts.push(http === null ? uiLabel('ownChain.noResponse') : 'HTTP ' + http);
      return parts.join(' → ') + ' · ' + (step === null ? uiLabel('ownChain.ready') :
        uiLabel('ownChain.stopped', {step, code}));
    }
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
        if (browser) {
          starts.add(browser.chain_start);
          require(starts.size === 1 && Object.hasOwn(browser, 'chain_start') === Object.hasOwn(browser, 'chain_final'));
          if (Object.hasOwn(browser, 'chain_start')) require(Array.isArray(browser.redirects));
        }
        if (browser && Object.hasOwn(browser, 'redirects')) {
          const hops = browser.redirects;
          const safe = path => typeof path === 'string' && path.length <= 160 &&
            (path === '/[redacted]' || /^\/(?:[A-Za-z0-9._~-]{1,32}\/)*[A-Za-z0-9._~-]{0,32}$/.test(path));
          require(Array.isArray(hops) && hops.length <= 6);
          if (Object.hasOwn(browser, 'chain_start')) {
            traces.push(ownedSteps(browser, safe));
          } else {
            const parts = [];
            for (const hop of hops) {
              require([301,302,303,307,308].includes(hop?.status) && safe(hop.path));
              require(hop.location === null || safe(hop.location));
              require(!Object.hasOwn(hop, 'page') && !Object.hasOwn(hop, 'next_page'));
              if (parts.length) require(parts.at(-1) === hop.path);
              else parts.push(hop.path);
              parts.push(String(hop.status), hop.location);
            }
            if (parts.length) {
              if (parts.at(-1) == null) parts[parts.length-1] = '—';
              traces.push(parts.join(' → '));
            } else traces.push(browser.http_reached ? uiLabel('redirectReview.directResponse') : '—');
          }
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
    return {rows, owned:aliases.size > 0, at:new Date(report.generated_at * 1000), slow:thresholds.slow_ms,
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
      (report.mobile ? ' · 390 × 844 · mobile · DPR 3' : report.phone ? ' · 390 × 844' : '') +
      (report.owned ? ' · ' + uiLabel('ownChain.legend') : '');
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
