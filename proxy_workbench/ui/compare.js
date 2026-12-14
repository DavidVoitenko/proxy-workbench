/* Compare only the saved measurements selected in Results. */
(() => {
  'use strict';
  const button = $('compare-selected');
  const dialog = $('compare-dialog');
  if (!button || !dialog) return;

  const labels = {
    en: {
      compare: 'Compare', title: 'Compare proxies', range: 'Select 2–5 proxies to compare.',
      loading: 'Reading saved results…',
      failed: 'Could not load all saved results. Refresh the table and try again.',
      changed: 'The selection or measurements changed. Refresh the table and select the proxies again.',
      scope: 'These results do not share a verified profile, collection, network and access configuration.',
      hint: 'Saved results only. Bold marks the highest success rate or lowest time in each row. A dash means no data.',
      latest: 'Last check', requests: 'Successful requests', weakest: 'Lowest service success rate',
      history: 'Successful checks · all', median: 'Recent median latency on success',
      services: 'Services · successful requests and median latency on success', stopped: 'Stopped early',
      best: 'Best measured value'
    },
    ru: {
      compare: 'Сравнить', title: 'Сравнение прокси', range: 'Выберите от 2 до 5 прокси для сравнения.',
      loading: 'Читаем сохранённые результаты…',
      failed: 'Не удалось загрузить все результаты. Обновите таблицу и повторите попытку.',
      changed: 'Выбор или измерения изменились. Обновите таблицу и выберите прокси заново.',
      scope: 'Не удалось подтвердить, что профиль, коллекция, сеть и параметры доступа совпадают.',
      hint: 'Только сохранённые результаты. Жирным выделены наибольшая доля успехов или наименьшее время в строке. Прочерк означает, что данных нет.',
      latest: 'Последняя проверка', requests: 'Успешные запросы', weakest: 'Худшая доля успехов по сервисам',
      history: 'Успешные проверки за всё время', median: 'Медиана задержки при успехе за последние проверки',
      services: 'Сервисы · успешные запросы и медиана задержки при успехе', stopped: 'Остановлено досрочно',
      best: 'Лучшее измеренное значение'
    },
    uk: {
      compare: 'Порівняти', title: 'Порівняння проксі', range: 'Виберіть від 2 до 5 проксі для порівняння.',
      loading: 'Читаємо збережені результати…',
      failed: 'Не вдалося завантажити всі результати. Оновіть таблицю та повторіть спробу.',
      changed: 'Вибір або вимірювання змінилися. Оновіть таблицю та виберіть проксі знову.',
      scope: 'Не вдалося підтвердити, що профіль, колекція, мережа й параметри доступу збігаються.',
      hint: 'Лише збережені результати. Жирним виділено найбільшу частку успіхів або найменший час у рядку. Риска означає відсутність даних.',
      latest: 'Остання перевірка', requests: 'Успішні запити', weakest: 'Найменша частка успіхів серед сервісів',
      history: 'Успішні перевірки за весь час', median: 'Медіана затримки успішних запитів за останні перевірки',
      services: 'Сервіси · успішні запити й медіана затримки в разі успіху', stopped: 'Зупинено достроково',
      best: 'Найкраще виміряне значення'
    }
  };
  const words = () => labels[lang] || labels.en;
  const measured = n => Number.isFinite(n) && n >= 0;
  const missing = '—';

  function elapsed(n) {
    return measured(n) ? {text: ms(fmt(n)), value: n} : null;
  }

  function median(times) {
    const valid = times.filter(measured).sort((a, b) => a - b);
    if (!valid.length) return null;
    const mid = Math.floor(valid.length / 2);
    return elapsed(valid.length % 2 ? valid[mid] : (valid[mid - 1] + valid[mid]) / 2);
  }

  function percentage(rate) {
    if (!measured(rate) || rate > 1) return null;
    const value = Math.round(rate * 1000) / 10;
    return {text: fmt(value) + '%', value};
  }

  function ratio(passed, total) {
    if (!Number.isSafeInteger(total) || total < 1 ||
        !Number.isSafeInteger(passed) || passed < 0 || passed > total) return null;
    const result = percentage(passed / total);
    result.text = `${fmt(passed)}/${fmt(total)} · ${result.text}`;
    return result;
  }

  function latest(row, checks) {
    // Use the recorded verdict, independent of today's success threshold.
    if (!measured(row.checked_at) || !row.checked_at) return null;
    let passed = checks.find(c => c.checked_at === row.checked_at)?.passed;
    if (passed == null && row.history && Object.hasOwn(row.history, 'last_ok')) {
      const last = row.history.last_ok;
      if (last === null || (measured(last) && last <= row.checked_at)) passed = last === row.checked_at;
    }
    if (passed == null && row.observation_state === 'observation_failed') passed = false;
    return passed == null ? null : {text: t(passed ? 'details.success' : 'view.failed')};
  }

  function age(seconds) {
    if (!measured(seconds)) return null;
    if (seconds < 60) return {text: `${fmt(Math.floor(seconds))} ${t('unit.sec')}`};
    if (seconds < 3600) return {text: t('duration.minutes', {count: fmt(Math.floor(seconds / 60))})};
    return {text: t('duration.hours', {count: fmt(Math.round(seconds / 360) / 10)})};
  }

  function service(row, index) {
    const samples = Array.isArray(row.samples)
      ? row.samples.filter(s => s?.target === index && typeof s.ok === 'boolean') : [];
    const successes = samples.filter(s => s.ok);
    const result = ratio(successes.length, samples.length);
    if (result) {
      result.extra = median(successes.map(s => s.ms ?? s.elapsed_ms ?? s.latency_ms))?.text || missing;
    }
    return result;
  }

  function metric(label, cells, best) {
    const values = cells.map(cell => cell?.value).filter(measured);
    const winner = best && new Set(values).size > 1 ? best(...values) : null;
    const html = cells.map(cell => {
      const text = esc(cell?.text ?? missing);
      const main = winner !== null && cell?.value === winner
        ? `<strong title="${esc(words().best)}">${text}</strong>` : text;
      return `<td>${main}${cell?.extra ? `<small>${esc(cell.extra)}</small>` : ''}</td>`;
    }).join('');
    return `<tr><th scope="row">${esc(label)}</th>${html}</tr>`;
  }

  function table(rows, targets) {
    const w = words();
    const recent = rows.map(row => Array.isArray(row.recent_checks)
      ? row.recent_checks.slice(0, 20).filter(check => typeof check?.passed === 'boolean') : []);
    const headers = rows.map(row => `<th scope="col"><bdi>${esc(row.proxy)}</bdi>${
      row.aborted ? `<small>${esc(w.stopped)}</small>` : ''}</th>`).join('');
    const lines = [
      metric(w.latest, rows.map((row, i) => latest(row, recent[i]))),
      metric(w.requests, rows.map(row => row.requests == null ? percentage(row.reliability)
        : ratio(row.successes, row.requests)), Math.max),
      metric(w.weakest, rows.map(row => {
        // Early stops can leave a zero in the summary for an untried target.
        if (row.aborted && targets.some((_, i) => !service(row, i))) return null;
        return percentage(row.min_target_reliability);
      }), Math.max),
      metric(t('col.latency'), rows.map(row => elapsed(row.latency_ms)), Math.min),
      metric(t('col.jitter'), rows.map(row => elapsed(row.jitter_ms)), Math.min),
      metric(t('col.age'), rows.map(row => {
        const cell = age(row.age_seconds);
        if (row.time_state === 'time_expired') return {text: cell?.text || missing, extra: t('view.stale')};
        return cell;
      })),
      metric(w.history, rows.map(row => ratio(row.history?.passes, row.history?.checks)), Math.max),
      metric(t('details.recent'), recent.map(list => ratio(list.filter(c => c.passed).length, list.length)), Math.max),
      metric(w.median, recent.map(list => median(list.filter(c => c.passed).map(c => c.latency_ms))), Math.min)
    ];
    if (targets.length) {
      lines.push(`<tr><th colspan="${rows.length + 1}" scope="colgroup">${esc(w.services)}</th></tr>`);
      targets.forEach((target, i) => {
        const name = target.name || target.url || t('details.targetService', {number: i + 1});
        lines.push(metric(`${i + 1}. ${name}`, rows.map(row => service(row, i)), Math.max));
      });
    }
    return `<table aria-labelledby="compare-title"><thead><tr>
      <th scope="col">${esc(t('results.compareMetric'))}</th>${headers}</tr></thead>
      <tbody>${lines.join('')}</tbody></table>`;
  }

  dialog.setAttribute('aria-labelledby', 'compare-title');
  dialog.setAttribute('aria-describedby', 'compare-status');
  dialog.innerHTML = `<div class="dialog-heading"><h2 id="compare-title"></h2>
    <button type="button" class="button light chip" id="compare-close" autofocus></button></div>
    <p class="hint" id="compare-status" role="status"></p>
    <div id="compare-scroll" role="region" aria-labelledby="compare-title" tabindex="0" hidden></div>`;
  button.setAttribute('aria-haspopup', 'dialog');
  button.setAttribute('aria-controls', dialog.id);
  $('compare-close').onclick = () => dialog.close();
  const scroll = $('compare-scroll');
  let active = null;
  dialog.addEventListener('close', () => {
    // A previous close event can be queued when the dialog is reopened.
    if (dialog.open) return;
    active = null;
    scroll.innerHTML = '';
  });

  function render() {
    const w = words();
    $('compare-title').textContent = w.title;
    $('compare-close').textContent = t('common.close');
    $('compare-status').textContent = w[active.status];
    scroll.hidden = !active.rows;
    scroll.innerHTML = active.rows ? table(active.rows, active.targets) : '';
  }

  // Retain just the selected measurement identities across page changes.
  const stamps = new Map();
  const fields = ['profile_id', 'profile_revision', 'collection_id', 'network_id', 'access_id', 'access_revision'];
  const stamp = row => JSON.stringify([row.checked_at, ...fields.map(key => row[key])]);
  const scope = () => JSON.stringify([resultState.digest, resultState.selectionScope,
    resultData?.generation, resultData?.profile, resultTargets]);
  const validCount = () => selectedProxies.size >= 2 && selectedProxies.size <= 5;

  function unchanged(request) {
    return scope() === request.scope && selectedProxies.size === request.proxies.length &&
      request.proxies.every((proxy, i) => selectedProxies.has(proxy) && stamps.get(proxy) === request.stamps[i]);
  }

  function selection() {
    const w = words();
    button.hidden = !selectedProxies.size;
    button.disabled = !validCount();
    button.textContent = button.disabled ? w.compare + ' (2–5)' : w.compare;
    button.title = button.disabled ? w.range : w.title;
    for (const proxy of stamps.keys()) if (!selectedProxies.has(proxy)) stamps.delete(proxy);
    for (const row of resultData?.rows || []) {
      if (selectedProxies.has(row.proxy)) stamps.set(row.proxy, stamp(row));
    }
    if (dialog.open && active && !unchanged(active)) {
      active.status = 'changed';
      active.rows = null;
      render();
    }
  }

  button.onclick = async () => {
    if (!validCount() || dialog.open) return;
    const proxies = [...selectedProxies];
    const request = active = {proxies, stamps: proxies.map(p => stamps.get(p)), scope: scope(),
      targets: resultTargets.slice(), status: 'loading'};
    render();
    dialog.showModal();
    if (!resultState.digest || resultState.digest !== resultState.selectionScope || request.stamps.includes(undefined)) {
      request.status = 'changed';
      render();
      return;
    }
    let rows;
    try {
      rows = await Promise.all(proxies.map(proxy => api('/api/result-detail?proxy=' + encodeURIComponent(proxy))));
    } catch {
      // No partial table and no raw server errors in the dialog.
    }
    if (active !== request || !dialog.open || request.status !== 'loading') return;
    if (!unchanged(request)) request.status = 'changed';
    else if (!rows) request.status = 'failed';
    else if (rows.some((row, i) => row?.proxy !== proxies[i] || row.generation !== resultData.generation ||
      stamp(row) !== request.stamps[i])) request.status = 'changed';
    else if (rows.some(row => row.profile_id !== resultData.profile ||
      fields.some(key => !row[key] || row[key] !== rows[0][key]))) request.status = 'scope';
    else {
      request.rows = rows;
      request.status = 'hint';
    }
    render();
  };

  document.addEventListener('pwb:selection', selection);
  document.addEventListener('pwb:language', () => {
    selection();
    if (dialog.open && active) render();
  });
  selection();
})();
