'use strict';

const previewQualityHistory = (() => {
  const root = $('share-report');
  const dialog = $('share-report-dialog');
  if (!root || !dialog) return;

  // Words that other tables use too keep one key.
  const shared = {close: 'common.close', metric: 'results.compareMetric', delta: 'results.compareDelta', pp: 'quality.points',
    checked: 'results.compareChecked', passed: 'results.comparePassed', exported: 'results.compareExported', unknown: 'reputation.unknown'};
  const word = key => t(shared[key] || 'shareReport.' + key);
  const count = value => Number.isSafeInteger(value) && value >= 0 ? value : null;
  const time = value => Number.isFinite(value) && value > 0 && value < 253402300800 ? value : null;
  const date = value => value ? reportValue(new Date(value * 1000).toISOString().slice(0, 19).replace('T', ' ') + ' UTC') : '—';
  const generation = value => typeof value === 'string' && /^\.generation-[a-zA-Z0-9-]{8,116}$/.test(value);
  const validKey = key => typeof key === 'string' && /^[a-f0-9]{64}$/.test(key);
  const ratio = (a, b) => a !== null && b > 0 && a <= b ? 100 * a / b : null;

  function published() {
    const s = state?.export;
    if (!s || s.published === false || s.state === 'error' || s.published_state === 'error' ||
        (s.kind && s.kind !== 'published') || s.selection_requested > 0 || count(s.exported) === null) return null;
    return s.published === true || generation(s.generation) || time(s.generated_at) ? s : null;
  }

  // Never serialize the snapshot. Only validated counts, dates and fixed flags
  // cross into the document. The live reader rewrites checked and state.
  function totals(source) {
    const candidates = count(source.scope_candidates);
    const checked = count(source.checked);
    const passed = count(source.passed);
    return {candidates, checked, passed, exported: count(source.exported),
      coverage: ratio(checked, candidates), rate: ratio(passed, checked)};
  }

  function snapshot(s) {
    const counts = s.reputation?.counts;
    const stop = typeof s.stop_reason === 'string' ? s.stop_reason : '';
    const short = /^want_(short|unreachable)_/.test(stop);
    return {
      prepared: Date.now() / 1000, published: time(s.published_at) ?? time(s.generated_at),
      current: totals({
        scope_candidates: s.scope_candidates, exported: s.exported,
        checked: s.published_checked ?? (s.available === undefined ? s.checked : null),
        passed: s.published_passed ?? s.passed
      }),
      finished: stop === 'complete' || short, short,
      limited: ['want_reached', 'stopped', 'recheck_passing'].includes(stop) || count(s.pending) > 0,
      subset: s.published_state === 'partial',
      stale: s.stale === true || s.state === 'stale',
      available: count(s.available), expired: count(s.expired_count),
      reputation: {clean: count(counts?.clean), listed: count(counts?.listed),
        denied: count(counts?.local_denied), unknown: count(counts?.unknown)},
      comparison: 'missing'
    };
  }

  async function compare(active) {
    const {data, id} = active;
    if (!generation(id)) return;
    try {
      const {reports} = await api('/api/exports/reports', undefined, {timeoutMs: 5000});
      if (session !== active || !dialog.open) return;
      const after = reports.find(row => row?.generation === id);
      if (!after || !time(after.published_at)) return;
      data.current = totals(after);
      data.published = after.published_at;
      data.finished = true;
      if (!validKey(after.comparison_key)) return;
      const before = reports.filter(row => generation(row?.generation) && row.generation !== id &&
        row.comparison_key === after.comparison_key && time(row.published_at) &&
        row.published_at < after.published_at).sort((a, b) => b.published_at - a.published_at)[0];
      if (!before) {
        data.comparison = 'none';
        return;
      }
      const query = new URLSearchParams({before: before.generation, after: id});
      const result = await api('/api/exports/compare?' + query, undefined, {timeoutMs: 5000});
      if (result?.comparable !== true) return;
      data.before = totals(before);
      data.earlier = before.published_at;
      data.comparison = 'comparable';
      data.churn = {added: count(result.added), removed: count(result.removed), retained: count(result.retained)};
    } catch {
      // A pruned generation or an unavailable comparison must not hide the report.
    }
  }

  function buildDocument(data) {
    const code = reportLanguage();
    const {before, current} = data;
    const number = new Intl.NumberFormat(code, {maximumFractionDigits: 1, numberingSystem: 'latn'});
    const signed = new Intl.NumberFormat(code, {signDisplay: 'exceptZero', maximumFractionDigits: 1, numberingSystem: 'latn'});
    const show = (value, pct) => value === null ? '—' : number.format(value) + (pct ? '%' : '');
    const headings = before ? [word('metric'), word('before'), word('after'), word('delta')] : [word('metric'), word('after')];
    const rows = ['candidates', 'checked', 'coverage', 'passed', 'rate', 'exported'].map(key => {
      const pct = key === 'coverage' || key === 'rate';
      let row = `<th scope="row">${word(key)}</th>`;
      if (before) row += `<td>${reportValue(show(before[key], pct))}</td>`;
      row += `<td>${reportValue(show(current[key], pct))}</td>`;
      if (before) {
        const delta = current[key] === null || before[key] === null ? '—' :
          signed.format(current[key] - before[key]) + (pct ? ' ' + word('pp') : '');
        row += `<td>${reportValue(delta)}</td>`;
      }
      return `<tr>${row}</tr>`;
    }).join('');

    function group(title, values, note = '') {
      const items = Object.entries(values).filter(([, n]) => n !== null)
        .map(([key, n]) => `<span>${word(key)} <b>${reportValue(show(n))}</b></span>`).join('');
      return items ? `<section><h2>${title}</h2><div>${items}</div>${note ? `<p>${note}</p>` : ''}</section>` : '';
    }

    const known = current.checked !== null && current.candidates !== null;
    const partial = data.limited || (known && current.checked < current.candidates);
    const full = known && current.checked === current.candidates && current.candidates > 0 && data.finished && !partial;
    const summary = [partial ? word('partial') : full ? word('full') : word('uncertain'),
      known && current.checked < current.candidates ? word('limited') : '', data.short ? word('short') : '',
      data.subset && !partial ? word('subset') : '',
      current.exported === 0 ? word('zero') : '', data.stale ? word('stale') : ''].filter(Boolean).join(' · ');
    return `<!doctype html>
<html lang="${code}"${isRtlLang(code) ? ' dir="rtl"' : ''}><head><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'sha256-tIXgp69uhol6kD/WDsLIpfrriyhYjhanjc6iq6Ipua0='; base-uri 'none'; form-action 'none'">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>${word('title')}</title>
<style>
body{margin:0 auto;max-width:52rem;padding:clamp(12px,4vw,36px);background:white;color:#182230;font:15px/1.45 system-ui,sans-serif;font-variant-numeric:tabular-nums}
h1,h2,p{margin:0 0 .45rem}h1{font-size:1.55rem}h2{font-size:1.05rem}
p{color:#475467;font-size:.88em}table{border-collapse:collapse;width:100%;margin:1rem 0 .6rem}
th,td{text-align:end;border-bottom:1px solid #d0d5dd;padding:.45rem .25rem}
th:first-child{text-align:start}td{white-space:nowrap}thead{color:#475467}
section{margin-top:1rem;border-top:1px solid #d0d5dd;padding-top:.7rem;break-inside:avoid}
div{display:flex;flex-wrap:wrap;gap:.3rem 1.25rem;margin-bottom:.3rem}
@media(max-width:500px){body{font-size:13px}table{font-size:clamp(10px,2.9vw,13px)}th{overflow-wrap:anywhere}td{white-space:normal}}
@media print{body{padding:0;font-size:10pt}table,tr{break-inside:avoid}h2{break-after:avoid}}
</style></head><body>
<h1>${word('title')}</h1>
<p>${word('published')} · ${date(data.published)}<br>${word('prepared')} · ${date(data.prepared)}
${before ? `<br>${word('earlier')} · ${date(data.earlier)}` : ''}</p>
<strong>${summary}</strong>
<table><thead><tr>${headings.map(label => `<th scope="col">${label}</th>`).join('')}</tr></thead>
<tbody>${rows}</tbody></table>
<p>${word('scope')}</p><p>${word(data.comparison)}</p>
${data.churn ? group(word('churn'), data.churn) : ''}
${group(word('condition'), {available: data.available, expired: data.expired}, word('note'))}
${group(word('reputation'), data.reputation, word('basis'))}
${globalThis.projectSign?.() || ''}</body></html>`;
  }

  root.innerHTML = `<div class="button-row">
    <button class="button light" id="share-report-preview" type="button" aria-haspopup="dialog"
      aria-controls="share-report-dialog" aria-describedby="share-report-hint"></button>
    <span class="hint" id="share-report-hint"></span>
  </div>`;
  dialog.setAttribute('aria-labelledby', 'share-report-title');
  dialog.innerHTML = `<div class="dialog-heading">
    <h2 id="share-report-title"></h2>
    <button class="button light" type="button" id="share-report-close"></button>
  </div>
  <div class="button-row">
    <button class="button primary" type="button" id="share-report-save" disabled></button>
    <button class="button light" type="button" id="share-report-print" disabled></button>
  </div>
  <p class="hint" id="share-report-status" role="status"></p>
  <iframe id="share-report-frame" sandbox="allow-same-origin allow-modals" referrerpolicy="no-referrer"
    hidden></iframe>`;

  const preview = $('share-report-preview');
  const save = $('share-report-save');
  const print = $('share-report-print');
  const frame = $('share-report-frame');
  const status = $('share-report-status');
  let session = null;

  function update() {
    const source = published();
    preview.disabled = !source;
    $('share-report-hint').textContent = !source ? word('empty') : state.running ? word('busy') : word('hint');
    if (session) {
      const changed = !session.history && (!source || source.generation !== session.id);
      const notice = session.failed ? word('failed') : changed ? word('changed') : session.ready ? word('printing') : word('loading');
      if (status.textContent !== notice) status.textContent = notice;
    }
  }

  function render() {
    preview.textContent = word('preview');
    const title = session?.history ? word('qualityTitle') : word('title');
    $('share-report-title').textContent = title;
    $('share-report-close').textContent = word('close');
    save.textContent = word('save');
    print.textContent = word('print');
    frame.title = title;
    if (session?.ready) {
      print.disabled = true;
      session.html = session.history ? buildQualityReport(session.data) : buildDocument(session.data);
      frame.srcdoc = session.html;
      frame.hidden = false;
      save.disabled = false;
    }
    update();
  }

  preview.addEventListener('click', async () => {
    const source = published();
    if (!source || dialog.open) return;
    const active = {id: source.generation, data: snapshot(source)};
    session = active;
    update();
    dialog.showModal();
    await compare(active);
    if (session !== active || !dialog.open) return;
    active.ready = true;
    render();
  });

  $('share-report-close').addEventListener('click', () => dialog.close());
  dialog.addEventListener('close', () => {
    if (dialog.open) return;
    session = null;
    frame.hidden = save.disabled = print.disabled = true;
    frame.removeAttribute('srcdoc');
  });

  save.addEventListener('click', () => {
    if (!session?.html) return;
    try {
      const url = URL.createObjectURL(new Blob([session.html], {type: 'text/html;charset=utf-8'}));
      const link = document.createElement('a');
      link.download = session.history ? 'quality-history.html' : 'check-report.html';
      link.href = url;
      try {
        document.body.appendChild(link);
        link.click();
      } finally {
        link.remove();
        setTimeout(() => URL.revokeObjectURL(url), 30000);
      }
    } catch {
      session.failed = true;
      update();
    }
  });

  frame.addEventListener('load', () => {
    print.disabled = !session?.ready || !frame.contentDocument?.querySelector('table');
  });
  print.addEventListener('click', () => {
    if (print.disabled || !session?.html) return;
    try {
      frame.contentWindow.print();
    } catch {
      session.failed = true;
      update();
    }
  });

  document.addEventListener('pwb:state', update);
  document.addEventListener('pwb:language', render);
  render();

  // Capture exactly the displayed dataset, even if a different publication
  // becomes active while the user is reviewing the document.
  return data => {
    if (!data || dialog.open || typeof buildQualityReport !== 'function') return;
    session = {history: true, ready: true, data};
    render();
    dialog.showModal();
  };
})();
