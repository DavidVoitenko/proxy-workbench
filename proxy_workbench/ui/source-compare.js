/* PW_SOURCE_COMPARE_DRIVER */
(function () {
  const card = document.getElementById('source-compare-card');
  if (!card) return;
  const rows = document.getElementById('source-compare-rows');
  // Let keyboard users scroll the wide comparison table horizontally.
  const region = rows.closest?.('.table-wrap');
  if (region) {
    const heading = card.querySelector('h2');
    heading.id = 'source-compare-heading';
    region.tabIndex = 0;
    region.setAttribute('role', 'region');
    region.setAttribute('aria-labelledby', heading.id);
  }
  const badge = document.getElementById('source-compare-status');
  const detail = document.getElementById('source-compare-detail');
  const esc = (v) => String(v === null || v === undefined ? '' : v)
    .replace(/[&<>"']/g, (c) => ({'&': '&amp;', '<': '&lt;', '>': '&gt;',
                                  '"': '&quot;', "'": '&#39;'}[c]));
  const pct = (v) => (v === null || v === undefined ? '—' : (v * 100).toFixed(1) + '%');
  const n = (v) => (v === null || v === undefined ? '—' : esc(v));
  const tr = (key, values) => (typeof t === 'function' ? t('sourceCompare.' + key, values) : key);
  let lastData = null;
  let lastState = null;

  function head(text) {
    return '<div class="card-title"><h2>' + esc(text) + '</h2></div>';
  }

  function show(message, badgeText) {
    rows.innerHTML = '<tr><td colspan="11" class="empty">' + esc(message) + '</td></tr>';
    badge.textContent = badgeText;
    detail.innerHTML = '';
  }

  function table(headers, body) {
    if (!body.length) return '';
    return '<div class="table-wrap" tabindex="0"><table><thead><tr>' +
      headers.map((h) => '<th>' + esc(h) + '</th>').join('') +
      '</tr></thead><tbody>' + body.join('') + '</tbody></table></div>';
  }

  function line(text) {
    return '<li>' + esc(text) + '</li>';
  }

  function render(data) {
    lastData = data;
    lastState = null;
    const measured = data.rows.filter((r) => r.status === 'measured').length;
    badge.textContent = measured
      ? tr('statusMeasured', {measured, total: data.rows.length})
      : tr('statusNone');
    rows.innerHTML = data.rows.map((r) => '<tr>' +
      '<td>' + esc(r.source_id) + '</td>' +
      '<td>' + esc(r.status) + '</td>' +
      '<td>' + n(r.offered) + '</td>' +
      '<td>' + n(r.measured) + '</td>' +
      '<td>' + n(r.passed) + '</td>' +
      '<td>' + n(r.unknown) + '</td>' +
      '<td>' + n(r.admitted) + '</td>' +
      '<td>' + pct(r.reliability) + '</td>' +
      '<td>' + pct(r.reliability_low) + ' … ' + pct(r.reliability_high) +
        (r.sample_sufficient ? '' : ' · ' + esc(tr('smallSample'))) + '</td>' +
      '<td>' + n(r.unique_offered) + ' (' + esc(tr('usableCount', {count: r.unique_admitted ?? '—'})) + ')</td>' +
      '<td>' + esc(r.family_id || '—') + '</td>' +
      '</tr>').join('') ||
      '<tr><td colspan="11" class="empty">' + esc(tr('nothingToCompare')) + '</td></tr>';

    let html = '';
    const notes = (data.warnings || []).map(line);
    (data.rows || []).forEach((r) => (r.notes || []).forEach((note) => notes.push(line(r.source_id + ': ' + note))));
    if (notes.length) html += head(tr('notesHeading')) + '<ul class="hint">' + notes.join('') + '</ul>';

    const pairs = (data.overlaps || []).filter((p) => p.shared > 0);
    html += head(tr('overlapHeading'));
    html += pairs.length ? table([
      'A', 'B', tr('colShared'), 'Jaccard', tr('colOnlyA'), tr('colOnlyB'), tr('colVerdict')
    ],
      pairs.map((p) => '<tr><td>' + esc(p.left) + '</td><td>' + esc(p.right) + '</td><td>' +
        n(p.shared) + '</td><td>' + pct(p.jaccard) + '</td><td>' + n(p.left_only) + '</td><td>' +
        n(p.right_only) + '</td><td>' +
        esc(tr(p.identical ? 'overlapIdentical' : 'overlapPartial')) +
        '</td></tr>'))
      : '<p class="hint">' + esc(tr('overlapEmpty')) + '</p>';

    const groups = (data.families || []).filter((f) => (f.members || []).length > 1);
    html += head(tr('familiesHeading'));
    html += groups.length ? table([
      tr('col.family'), tr('colMembers'), tr('colEndpoints'), tr('colOwn'), tr('colIdentical')
    ],
      groups.map((f) => '<tr><td>' + esc(f.family_id) + '</td><td>' + esc((f.members || []).join(', ')) +
        '</td><td>' + n(f.endpoints) + '</td><td>' + n(f.unique_endpoints) + '</td><td>' +
        esc(tr(f.identical_group ? 'yes' : 'no')) + '</td></tr>'))
      : '<p class="hint">' + esc(tr('familiesEmpty')) + '</p>';

    html += head(tr('costHeading'));
    html += table([
      tr('col.source'), tr('col.admitted'), tr('colSeconds'), tr('colBytes'), tr('colAttempts'), tr('colNoCostReason')
    ],
      (data.cost || []).map((c, i) => '<tr><td>' + esc((data.rows[i] || {}).source_id) + '</td><td>' +
        n(c.admitted) + '</td><td>' + n(c.seconds) + '</td><td>' + n(c.bytes) + '</td><td>' +
        n(c.attempts) + '</td><td>' + esc(c.reason || '') + '</td></tr>'));

    if ((data.survival || []).length) {
      html += head(tr('survivalHeading'));
      html += table([
        tr('colWindow'), tr('colStart'), tr('colEnd'), tr('colEntered'), tr('colAlive'),
        tr('colDead'), tr('colCensored'), tr('col.rate')
      ],
        data.survival.map((s) => '<tr><td>' + n(s.index + 1) + '</td><td>' + n(s.start) + '</td><td>' +
          n(s.end) + '</td><td>' + n(s.entered) + '</td><td>' + n(s.alive) + '</td><td>' +
          n(s.dead) + '</td><td>' + n(s.censored) + '</td><td>' + pct(s.rate) + '</td></tr>'));
    }

    if (data.biases && data.biases.length) {
      html += head(tr('biasesHeading'));
      html += table([tr('colCode'), tr('colMeaning'), tr('colSources')],
        data.biases.map((b) => '<tr><td>' + esc(b.code) + '</td><td>' + esc(b.detail) + '</td><td>' +
          esc((b.sources || []).join(', ')) + '</td></tr>'));
    }

    if (data.suppliers) {
      html += head(tr('suppliersHeading'));
      html += '<p class="hint">' + esc(tr('equalTerms')) + ': ' +
        esc(tr(data.suppliers.equal_terms ? 'yes' : 'no')) + '</p>';
      (data.suppliers.warnings || []).forEach((w) => { html += '<p class="hint">' + esc(w) + '</p>'; });
    }
    detail.innerHTML = html;
  }

  document.addEventListener?.('pwb:language', () => {
    if (lastData) render(lastData);
    else if (lastState) show(tr(lastState.key, lastState.values), tr(lastState.badge));
  });

  document.getElementById('source-compare-run').addEventListener('click', () => {
    const sources = document.getElementById('source-compare-input').value.trim();
    if (!sources) {
      lastData = null;
      lastState = {key: 'needSource', badge: 'statusEmpty'};
      show(tr('needSource'), tr('statusEmpty'));
      return;
    }
    const query = new URLSearchParams({sources});
    const min = document.getElementById('source-compare-min').value.trim();
    if (min) query.set('min_success', min);
    const windows = document.getElementById('source-compare-windows').value;
    if (windows && Number(windows) > 0) query.set('survival_windows', windows);
    lastData = null;
    lastState = {key: 'loading', badge: 'loading'};
    show(tr('loading'), tr('loading'));
    api('/api/sources/compare?' + query.toString())
      .then(render)
      .catch((err) => {
        lastData = null;
        lastState = {key: 'failed', values: {error: String(err)}, badge: 'statusFailed'};
        show(tr('failed', {error: String(err)}), tr('statusFailed'));
      });
  });
})();
