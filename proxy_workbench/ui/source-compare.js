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
    const measured = data.rows.filter((r) => r.status === 'measured').length;
    badge.textContent = measured ? ('измерено источников: ' + measured + ' из ' + data.rows.length)
                                 : ('измерений в окне нет');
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
        (r.sample_sufficient ? '' : ' · выборка мала') + '</td>' +
      '<td>' + n(r.unique_offered) + ' (' + n(r.unique_admitted) + ' пригодных)</td>' +
      '<td>' + esc(r.family_id || '—') + '</td>' +
      '</tr>').join('') ||
      '<tr><td colspan="11" class="empty">Сравнивать нечего.</td></tr>';

    let html = '';
    const notes = (data.warnings || []).map(line);
    (data.rows || []).forEach((r) => (r.notes || []).forEach((t) => notes.push(line(r.source_id + ': ' + t))));
    if (notes.length) html += head('Что нужно знать до чтения числа') + '<ul class="hint">' + notes.join('') + '</ul>';

    const pairs = (data.overlaps || []).filter((p) => p.shared > 0);
    html += head('Пересечение наборов');
    html += pairs.length ? table(['A', 'B', 'Общих', 'Jaccard', 'Только в A', 'Только в B', 'Вердикт'],
      pairs.map((p) => '<tr><td>' + esc(p.left) + '</td><td>' + esc(p.right) + '</td><td>' +
        n(p.shared) + '</td><td>' + pct(p.jaccard) + '</td><td>' + n(p.left_only) + '</td><td>' +
        n(p.right_only) + '</td><td>' +
        (p.identical ? 'одинаковые наборы — уникальный вклад второго равен нулю' : 'частичное совпадение') +
        '</td></tr>'))
      : '<p class="hint">Общих адресов в этом сравнении нет.</p>';

    const groups = (data.families || []).filter((f) => (f.members || []).length > 1);
    html += head('Семейства и уникальный вклад');
    html += groups.length ? table(['Семейство', 'Участники', 'Адресов', 'Своих', 'Наборы идентичны'],
      groups.map((f) => '<tr><td>' + esc(f.family_id) + '</td><td>' + esc((f.members || []).join(', ')) +
        '</td><td>' + n(f.endpoints) + '</td><td>' + n(f.unique_endpoints) + '</td><td>' +
        (f.identical_group ? 'да' : 'нет') + '</td></tr>'))
      : '<p class="hint">Ни один источник не делит набор адресов с другим.</p>';

    html += head('Цена одного пригодного адреса');
    html += table(['Источник', 'Пригодных', 'Секунд', 'Байт', 'Попыток', 'Почему нет цены'],
      (data.cost || []).map((c, i) => '<tr><td>' + esc((data.rows[i] || {}).source_id) + '</td><td>' +
        n(c.admitted) + '</td><td>' + n(c.seconds) + '</td><td>' + n(c.bytes) + '</td><td>' +
        n(c.attempts) + '</td><td>' + esc(c.reason || '') + '</td></tr>'));

    if ((data.survival || []).length) {
      html += head('Выживание по окнам');
      html += table(['Окно', 'Начало', 'Конец', 'Вошло', 'Выжило', 'Умерло', 'Не проверено', 'Доля'],
        data.survival.map((s) => '<tr><td>' + n(s.index + 1) + '</td><td>' + n(s.start) + '</td><td>' +
          n(s.end) + '</td><td>' + n(s.entered) + '</td><td>' + n(s.alive) + '</td><td>' +
          n(s.dead) + '</td><td>' + n(s.censored) + '</td><td>' + pct(s.rate) + '</td></tr>'));
    }

    if (data.biases && data.biases.length) {
      html += head('Смещения, из-за которых число не вся правда');
      html += table(['Код', 'Что это значит', 'Источники'],
        data.biases.map((b) => '<tr><td>' + esc(b.code) + '</td><td>' + esc(b.detail) + '</td><td>' +
          esc((b.sources || []).join(', ')) + '</td></tr>'));
    }

    if (data.suppliers) {
      html += head('Два поставщика на одинаковых условиях');
      html += '<p class="hint">Одинаковые условия: ' +
        (data.suppliers.equal_terms ? 'да' : 'нет') + '</p>';
      (data.suppliers.warnings || []).forEach((w) => { html += '<p class="hint">' + esc(w) + '</p>'; });
    }
    detail.innerHTML = html;
  }

  document.getElementById('source-compare-run').addEventListener('click', () => {
    const sources = document.getElementById('source-compare-input').value.trim();
    if (!sources) { show('Укажите хотя бы один источник.', 'Нет измерений'); return; }
    const query = new URLSearchParams({sources});
    const min = document.getElementById('source-compare-min').value.trim();
    if (min) query.set('min_success', min);
    const windows = document.getElementById('source-compare-windows').value;
    if (windows && Number(windows) > 0) query.set('survival_windows', windows);
    show('Считаю…', 'Считаю…');
    api('/api/sources/compare?' + query.toString())
      .then(render)
      .catch((err) => show('Сравнение не выполнено: ' + err, 'Отказ'));
  });
})();
