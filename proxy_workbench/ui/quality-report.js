'use strict';

// The document is standalone, including when opened from disk: it gets words of the
// dictionary and numeric fields, never the DOM or serialized API fragments.
// Only a code of the interface goes into the markup of a document.
const reportLanguage = () => LANGS.some(item => item.code === lang) ? lang : 'en';
// A date or "2 / 3" keeps its order inside a line that is read from right to left.
const reportValue = value => isRtlLang(reportLanguage()) ? `<bdi>${value}</bdi>` : value;

function buildQualityReport(data) {
  const language = reportLanguage();
  const w = name => t('qualityReport.' + name), q = name => t('quality.' + name);
  const title = q('title');
  const current = w('current');
  const previous = w('previous');
  const checks = q('checks');
  const unique = q('unique');
  const passed = w('passed');
  const failed = w('failed');
  const success = w('success');
  const change = t('results.compareDelta');
  const points = q('points');
  const ms = w('ms');
  const missing = '—';
  const number = new Intl.NumberFormat(language, {maximumFractionDigits: 1, numberingSystem: 'latn'});
  const signed = new Intl.NumberFormat(language, {maximumFractionDigits: 1, signDisplay: 'exceptZero', numberingSystem: 'latn'});
  const valid = n => Number.isSafeInteger(n) && n >= 0;
  const count = n => valid(n) ? number.format(n) : missing;
  const percentage = (n, total) => valid(n) && valid(total) && total > 0 && n <= total ? 100 * n / total : null;
  const pct = n => n === null ? missing : number.format(n) + '%';
  const share = (n, total) => pct(percentage(n, total));
  const date = n => Number.isFinite(n) && n > 0 && n < 253402300800 ?
    new Date(n * 1000).toISOString().slice(0, 19).replace('T', ' ') : missing;
  const latency = (row, key) => valid(row?.latency_count) && row.latency_count > 0 &&
    Number.isFinite(row[key]) && row[key] >= 0 && row[key] <= Number.MAX_SAFE_INTEGER ? row[key] : null;
  const delay = n => n === null ? missing : number.format(n);

  const totals = data?.totals || {};
  const pair = data?.comparison;
  const partial = data?.limited === true || pair?.limited === true;
  const difference = (a, b, unit = '') => partial || !Number.isFinite(a) || !Number.isFinite(b) ?
    missing : signed.format(b - a) + unit;
  const measure = row => [count(row?.checks), count(row?.unique), count(row?.passed), count(row?.failed),
    share(row?.passed, row?.checks), delay(latency(row, 'median_ms')), delay(latency(row, 'p95_ms'))];
  const headings = [checks, unique, passed, failed, success, 'P50, ' + ms, 'P95, ' + ms];

  function table(labels, rows) {
    return '<table><thead><tr>' + labels.map(name => `<th scope="col">${name}</th>`).join('') +
      '</tr></thead><tbody>' + rows.map(row => '<tr>' + row.map((cell, index) =>
        index ? `<td>${reportValue(cell)}</td>` : `<th scope="row">${reportValue(cell)}</th>`).join('') + '</tr>').join('') + '</tbody></table>';
  }

  function facts(items) {
    return '<div>' + items.map(([name, value]) => `<span>${name} <b>${reportValue(value)}</b></span>`).join('') + '</div>';
  }

  function overview() {
    const range = (start, end) => date(start) === missing || date(end) === missing || end <= start ?
      missing : reportValue(`${date(start)} – ${date(end)} UTC`);
    const dates = `<p>${current} · ${range(data?.start, data?.end)}` +
      (pair ? `<br>${previous} · ${range(pair.start, data?.start)}` : '') + '</p>';
    const warning = partial ? '<p><strong>' + w('limited') + '</strong></p>' : '';
    const empty = !valid(totals.checks) || !totals.checks ? '<p><strong>' + w('empty') + '</strong></p>' : '';
    return dates + warning + empty +
      table([w('scope'), ...headings], [[t('cat.all'), ...measure(totals)]]) +
      '<p>' + t('qualityReport.note', {count: count(totals.latency_count)}) + ' ' + w('percentiles') + (pair && !partial ? ' ' + w('rates') : '') + '</p>';
  }

  function comparison() {
    if (!pair) return '';
    const {before, after, matched} = pair;
    const context = '<h2>' + w('same') + '</h2>' + facts([
      [w('uniqueBefore'), count(pair.previous_unique)],
      [w('uniqueNow'), count(pair.current_unique)],
      [w('both'), count(matched)]
    ]);
    if (!valid(matched) || !matched || before?.checks !== matched || after?.checks !== matched) {
      return context + '<p>' + w('noPairs') + '</p>';
    }
    const a = percentage(before.passed, matched), b = percentage(after.passed, matched);
    const rows = [
      [passed, count(before.passed), count(after.passed),
        valid(before.passed) && valid(after.passed) ? difference(before.passed, after.passed) : missing],
      [success, pct(a), pct(b), difference(a, b, ' ' + points)]
    ];
    const measured = valid(before.latency_count) && before.latency_count === after.latency_count &&
      before.latency_count <= matched ? before.latency_count : null;
    for (const [label, key] of [['P50', 'median_ms'], ['P95', 'p95_ms']]) {
      const old = measured ? latency(before, key) : null, now = measured ? latency(after, key) : null;
      rows.push([label + ', ' + ms, delay(old), delay(now), difference(old, now)]);
    }
    const transitions = partial ? '' : facts([
      [q('recovered'), count(pair.recovered)],
      [q('regressed'), count(pair.regressed)]
    ]);
    return context + transitions + '<p>' + t('qualityReport.pairedNote', {count: count(measured)}) + '</p>' +
      table([t('results.compareMetric'), previous, current, change], rows);
  }

  // Failure codes can come from imported diagnostics. Iterate over our closed
  // vocabulary, never over the response's keys, values or labels.
  const reasons = {
    timeout: q('timeout'), dns: 'DNS', tcp: 'TCP', tls: 'TLS',
    handshake: w('handshake'),
    auth: q('auth'),
    rate_limit: w('rateLimit'),
    http3: 'HTTP 3xx', http4: 'HTTP 4xx', http5: 'HTTP 5xx',
    assertion: q('mismatch'),
    content: q('content'),
    budget: w('budget'),
    scope: w('scopeRules'),
    device_network: w('device'),
    other: q('other')
  };

  function failures() {
    const categories = data?.failures;
    const broad = categories ? facts([
      [reasons.timeout, count(categories.timeout)],
      [q('connection'), count(categories.connection)],
      ['HTTP', count(categories.http)], [reasons.other, count(categories.other)]
    ]) : '';
    const details = data?.failure_reasons;
    const old = pair?.previous_failures;
    const rows = Object.keys(reasons).map(key => {
      const item = details?.[key];
      const n = details && item === undefined ? 0 : item?.count;
      const prior = old && old[key] === undefined ? 0 : old?.[key];
      const affected = n === 0 ? 0 : item?.unique;
      return {key, n, prior, affected};
    }).filter(row => (valid(row.n) && row.n > 0) || (valid(row.prior) && row.prior > 0))
      .sort((a, b) => (valid(b.n) ? b.n : 0) - (valid(a.n) ? a.n : 0));
    if (!rows.length && !(valid(totals.failed) && totals.failed > 0)) return '';
    const labels = [t('imp.reason'), failed, unique, current];
    if (pair) labels.push(previous, change);
    const body = rows.map(({key, n, prior, affected}) => {
      const a = percentage(prior, pair?.previous_checks), b = percentage(n, totals.checks);
      const values = [reasons[key], count(n), count(affected), pct(b)];
      if (pair) values.push(pct(a), difference(a, b, ' ' + points));
      return values;
    });
    return '<h2>' + w('failures') + '</h2>' + broad +
      (rows.length ? '<p>' + w('failuresNote') + (pair ? ` ${previous} · ${checks} ${count(pair.previous_checks)}.` : '') + '</p>' + table(labels, body) : '');
  }

  function networks() {
    const group = data?.networks;
    if (!group || !valid(totals.unique) || !totals.unique) return '';
    const known = valid(group.unknown) && group.unknown <= totals.unique ? totals.unique - group.unknown : null;
    const items = [
      [w('networks'), count(group.total)],
      [w('known'),
        count(known) + ' / ' + count(totals.unique)],
      [w('unknown'), count(group.unknown)]
    ];
    // The response contains only the largest groups. Pool their latest-check
    // counters and explicitly state how many groups contribute.
    const groups = Array.isArray(group.rows) ? group.rows.slice(0, 50) : [];
    let sample = '';
    if (known && groups.length && valid(group.total) && groups.length <= group.total &&
        groups.every(row => valid(row?.unique) && row.unique > 0 && valid(row.passed) && row.passed <= row.unique)) {
      const covered = groups.reduce((sum, row) => sum + row.unique, 0);
      if (covered <= known) {
        const largest = Math.max(...groups.map(row => row.unique));
        const ok = groups.reduce((sum, row) => sum + row.passed, 0);
        sample = facts([
          [w('largest'),
            share(largest, known)],
          [w('sample'), count(groups.length) + ' / ' + count(group.total)],
          [success, count(ok) + ' / ' + count(covered) + ' (' + share(ok, covered) + ')']
        ]) + '<p>' + w('sampleNote') + '</p>';
      }
    }
    return '<h2>' + w('coverage') + '</h2>' + facts(items) + sample;
  }

  function intervals() {
    if (!Array.isArray(data?.buckets) || !valid(totals.checks) || !totals.checks) return '';
    const hourly = data.interval === 3600;
    const slots = hourly ? 24 : data.interval === 86400 && [7, 30].includes(data.days) ? data.days : 0;
    if (!slots) return '';
    const rows = [];
    let peak = 0, peakStart = null;
    for (const row of data.buckets.slice(0, slots)) {
      if (!valid(row?.checks) || !row.checks) continue;
      rows.push([date(row.start), ...measure(row)]);
      if (valid(row.failed) && row.failed > peak && row.failed <= row.checks) {
        peak = row.failed;
        peakStart = row.start;
      }
    }
    const items = [
      [w('withChecks'),
        count(rows.length) + ' / ' + count(slots)]
    ];
    if (peak > 0) items.push([
      w('peak'),
      count(peak) + ' · ' + date(peakStart) + ' UTC'
    ]);
    const period = new Intl.NumberFormat(language, {style: 'unit', unit: 'hour', unitDisplay: 'long', numberingSystem: 'latn'}).format(hourly ? 1 : 24);
    return '<h2>' + w('intervals') + ' · ' + period + '</h2>' + facts(items) +
      '<p>' + w('intervalsNote') + '</p>' + (rows.length ? table([w('start') + ', UTC', ...headings], rows) : '');
  }

  return `<!doctype html>
<html lang="${language}"${isRtlLang(language) ? ' dir="rtl"' : ''}><head><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'sha256-nlQ+AjSmkHbGA/Y5MRWuqepRXOnaAMy9JlAD9qLX1aU='; base-uri 'none'; form-action 'none'">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>${title}</title>
<style>
body{margin:0 auto;max-width:56rem;padding:clamp(12px,4vw,36px);background:white;color:#182230;font:15px/1.45 system-ui,sans-serif;font-variant-numeric:tabular-nums}
h1,h2,p{margin:0 0 .45rem}h1{font-size:1.55rem}h2{font-size:1.05rem;margin-top:1.2rem;border-top:1px solid #d0d5dd;padding-top:.7rem}
p{color:#475467;font-size:.88em}table{border-collapse:collapse;width:100%;margin:.5rem 0 .6rem;font-size:.9em}
th,td{text-align:end;border-bottom:1px solid #d0d5dd;padding:.4rem .25rem}
th:first-child{text-align:start}thead{color:#475467}
div{display:flex;flex-wrap:wrap;gap:.3rem 1.25rem;margin-bottom:.3rem}
@media screen and (max-width:660px){body{font-size:14px}table{display:block;overflow-x:auto;font-size:12px}th,td{min-width:3rem;padding:.4rem}}
@media print{body{padding:0;font-size:10pt}thead{display:table-header-group}tr,div,p{break-inside:avoid}h1,h2,h2+div,p:has(+table),thead{break-after:avoid}td,th{padding:.26rem .18rem}}
</style></head><body>
<h1>${title}</h1>
${overview()}
${comparison()}
${failures()}
${networks()}
${intervals()}
${globalThis.projectSign?.() || ''}</body></html>`;
}
