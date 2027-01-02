/* Compare only the saved measurements selected in Results. */
(() => {
  'use strict';
  const button = $('compare-selected');
  const dialog = $('compare-dialog');
  if (!button || !dialog) return;

  const word = key => t('proxyCompare.' + key);
  const measured = n => Number.isFinite(n) && n >= 0;
  const missing = '—';

  function elapsed(n) {
    return measured(n) ? {text: ms(fmt(n)), value: n, unit: 'ms'} : null;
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
    return {text: fmt(value) + '%', value, rate, unit: 'points'};
  }

  function ratio(passed, total) {
    if (!Number.isSafeInteger(total) || total < 1 ||
        !Number.isSafeInteger(passed) || passed < 0 || passed > total) return null;
    const result = percentage(passed / total);
    result.text = `${fmt(passed)}/${fmt(total)} · ${result.text}`;
    result.passed = passed;
    result.total = total;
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

  function age(row, exact) {
    const value = measured(row.age_seconds) ? Math.floor(row.age_seconds) : null;
    const cell = {value, text: missing, unit: 'seconds'};
    if (value !== null) {
      if (exact || value < 60) cell.text = `${fmt(value)} ${t('unit.sec')}`;
      else if (value < 3600) cell.text = t('duration.minutes', {count: fmt(Math.floor(value / 60))});
      else cell.text = t('duration.hours', {count: fmt(Math.round(value / 360) / 10)});
    }
    if (row.time_state === 'time_expired') cell.extra = {text: t('view.stale')};
    return cell;
  }

  function service(row, index) {
    if (!Array.isArray(row.samples)) return null;
    const samples = row.samples.filter((sample, i) => {
      if (sample?.target !== index || typeof sample.ok !== 'boolean') return false;
      if (!Object.hasOwn(row, 'attempt_outcomes')) return true; // Legacy measurement.
      // The server leaves invalid attempts and both copies of a duplicate empty.
      const outcome = row.attempt_outcomes?.[i];
      return sample.ok ? outcome === 'passed' : healthReasons.includes(outcome);
    });
    const successes = samples.filter(s => s.ok);
    const result = ratio(successes.length, samples.length);
    if (result) {
      result.extra = median(successes.map(s => s.ms ?? s.elapsed_ms ?? s.latency_ms)) || {text: missing};
    }
    return result;
  }

  function signed(n) {
    const rounded = Math.round(Math.abs(n) * 1000) / 1000;
    return rounded ? (n < 0 ? '−' : '+') + fmt(rounded) : fmt(0);
  }

  function delta(cell, reference) {
    if (!measured(cell?.value) || !measured(reference?.value)) return '';
    const change = signed(cell.value - reference.value);
    if (cell.unit === 'ms') return ms(change);
    if (cell.unit === 'seconds') return change + ' ' + t('unit.sec');
    if (cell.unit === 'points') {
      const points = Math.round(Math.abs(cell.rate - reference.rate) * 1000) / 10;
      return signed(cell.rate < reference.rate ? -points : points) + ' ' + word('points');
    }
  }

  function countDelta(cell, reference) {
    if (!measured(cell?.total) || !measured(reference?.total)) return '';
    const counts = [];
    if (cell.passed !== reference.passed) counts.push(word('passed') + ' ' + signed(cell.passed - reference.passed));
    if (cell.total !== reference.total) counts.push(word('total') + ' ' + signed(cell.total - reference.total));
    return counts.length ? `<small>${esc(counts.join(' · '))}</small>` : '';
  }

  function metricRow(label, cells, best, base, onlyDifferences) {
    const first = cells[0];
    if (onlyDifferences && cells.every(c => c?.text === first?.text && c?.value === first?.value &&
        c?.extra?.text === first?.extra?.text)) return '';
    const values = cells.map(cell => cell?.value).filter(measured);
    const winner = best && new Set(values).size > 1 ? best(...values) : null;
    const html = cells.map((cell, i) => {
      const text = esc(cell?.text ?? missing);
      const main = winner !== null && cell?.value === winner
        ? `<strong title="${esc(word('best'))}">${text}</strong>` : text;
      const reference = base >= 0 && i !== base ? cells[base] : null;
      const diff = delta(cell, reference);
      const extraDiff = delta(cell?.extra, reference?.extra);
      const extra = cell?.extra ? `<small>${esc(cell.extra.text)}${extraDiff ? ' (' + esc(extraDiff) + ')' : ''}</small>` : '';
      return `<td>${main}${diff ? `<small>${esc(diff)}</small>` : ''}${countDelta(cell, reference)}${extra}</td>`;
    }).join('');
    return `<tr><th scope="row">${esc(label)}</th>${html}</tr>`;
  }

  function table(rows, targets, base, onlyDifferences) {
    const metric = (label, cells, best) => metricRow(label, cells, best, base, onlyDifferences);
    const recent = rows.map(row => Array.isArray(row.recent_checks)
      ? row.recent_checks.slice(0, 20).filter(check => typeof check?.passed === 'boolean') : []);
    const headers = rows.map((row, i) => `<th scope="col"><bdi>${esc(row.proxy)}</bdi>${
      i === base ? `<small>${esc(word('baseline'))}</small>` : ''}${
      row.aborted ? `<small>${esc(word('stopped'))}</small>` : ''}</th>`).join('');
    const lines = [
      metric(word('latest'), rows.map((row, i) => latest(row, recent[i]))),
      metric(word('requests'), rows.map(row => row.requests == null ? percentage(row.reliability)
        : ratio(row.successes, row.requests)), Math.max),
      metric(word('weakest'), rows.map(row => {
        // Early stops can leave a zero in the summary for an untried target.
        if (row.aborted && targets.some((_, i) => !service(row, i))) return null;
        return percentage(row.min_target_reliability);
      }), Math.max),
      metric(t('col.latency'), rows.map(row => elapsed(row.latency_ms)), Math.min),
      metric(t('col.jitter'), rows.map(row => elapsed(row.jitter_ms)), Math.min),
      metric(t('col.age'), rows.map(row => age(row, onlyDifferences || base >= 0))),
      metric(word('history'), rows.map(row => ratio(row.history?.passes, row.history?.checks)), Math.max),
      metric(t('details.recent'), recent.map(list => ratio(list.filter(c => c.passed).length, list.length)), Math.max),
      metric(word('median'), recent.map(list => median(list.filter(c => c.passed).map(c => c.latency_ms))), Math.min)
    ];
    const services = targets.map((target, i) => {
      const name = target.name || target.url || t('details.targetService', {number: i + 1});
      return metric(`${i + 1}. ${name}`, rows.map(row => service(row, i)), Math.max);
    }).join('');
    if (services) lines.push(`<tr><th colspan="${rows.length + 1}" scope="colgroup">${esc(word('services'))}</th></tr>`, services);
    if (!lines.some(Boolean)) return '';
    return `<table aria-labelledby="compare-title"><thead><tr>
      <th scope="col">${esc(t('results.compareMetric'))}</th>${headers}</tr></thead>
      <tbody>${lines.join('')}</tbody></table>`;
  }

  dialog.setAttribute('aria-labelledby', 'compare-title');
  dialog.setAttribute('aria-describedby', 'compare-status');
  dialog.innerHTML = `<div class="dialog-heading"><h2 id="compare-title"></h2>
    <button type="button" class="button light chip" id="compare-close" autofocus></button></div>
    <div class="dialog-tools" id="compare-controls" hidden>
      <label for="compare-baseline"><span id="compare-baseline-label"></span>
        <select id="compare-baseline" class="compact-select" aria-controls="compare-scroll"></select>
      </label>
      <label class="check-label" for="compare-differences">
        <input id="compare-differences" type="checkbox" aria-controls="compare-scroll">
        <span id="compare-differences-label"></span>
      </label>
    </div>
    <p class="hint" id="compare-status" role="status"></p>
    <div id="compare-scroll" role="region" aria-labelledby="compare-title" tabindex="0" hidden></div>`;
  button.setAttribute('aria-haspopup', 'dialog');
  button.setAttribute('aria-controls', dialog.id);
  $('compare-close').onclick = () => dialog.close();
  const scroll = $('compare-scroll');
  const baseline = $('compare-baseline');
  const differences = $('compare-differences');
  let active = null;
  dialog.addEventListener('close', () => {
    // A previous close event can be queued when the dialog is reopened.
    if (dialog.open) return;
    active = null;
    baseline.innerHTML = '';
    scroll.innerHTML = '';
  });

  function render() {
    $('compare-title').textContent = word('title');
    $('compare-close').textContent = t('common.close');
    $('compare-controls').hidden = !active.rows;
    const status = $('compare-status');
    status.textContent = word(active.status);
    scroll.hidden = true;
    if (!active.rows) {
      scroll.innerHTML = '';
      baseline.innerHTML = '';
      return;
    }
    $('compare-baseline-label').textContent = word('baseline');
    $('compare-differences-label').textContent = word('differences');
    $('compare-no-baseline').textContent = word('none');
    const base = active.proxies.indexOf(baseline.value);
    const html = table(active.rows, active.targets, base, differences.checked);
    scroll.innerHTML = html;
    scroll.hidden = !html;
    if (!html) status.textContent = word('equal');
    else if (base >= 0) status.textContent = word('hint') + ' ' + word('direction');
  }

  // Only the selection owns these identities. Another page may show a different
  // access revision for the very same proxy.
  const fields = ['profile_id', 'profile_revision', 'collection_id', 'network_id', 'access_id', 'access_revision'];
  const stamp = row => row && JSON.stringify([row.proxy, row.detail_token, row.checked_at, ...fields.map(key => row[key])]);
  function detailQuery() {
    const {offset: _offset, ...query} = resultQuery();
    return query;
  }
  const scope = query => JSON.stringify([resultState.digest, resultState.selectionScope,
    resultData?.generation, resultData?.profile, resultTargets, query]);
  const validCount = () => selectedProxies.size >= 2 && selectedProxies.size <= 5;

  function unchanged(request) {
    return scope(detailQuery()) === request.scope && selectedProxies.size === request.proxies.length &&
      [...selectedProxies].every((proxy, i) => proxy === request.proxies[i] &&
        stamp(selectedMeasurement(proxy)) === request.stamps[i]);
  }

  function selection() {
    button.hidden = !selectedProxies.size;
    button.disabled = !validCount();
    button.textContent = button.disabled ? word('compare') + ' (2–5)' : word('compare');
    button.title = button.disabled ? word('range') : word('title');
    if (dialog.open && active && !unchanged(active)) {
      active.status = 'changed';
      active.rows = null;
      render();
    }
  }

  button.onclick = async () => {
    if (!validCount() || dialog.open) return;
    const proxies = [...selectedProxies];
    const selected = proxies.map(selectedMeasurement);
    const query = detailQuery();
    const request = active = {proxies, stamps: selected.map(stamp), scope: scope(query),
      targets: resultTargets.slice(), status: 'loading'};
    render();
    dialog.showModal();
    if (!resultData || !resultState.digest || resultState.digest !== resultState.selectionScope ||
        selected.some((row, i) => row?.proxy !== proxies[i] ||
          typeof row.detail_token !== 'string' || !row.detail_token.trim())) {
      request.status = 'changed';
      render();
      return;
    }
    let rows, changed = false;
    try {
      rows = await Promise.all(selected.map(row => readMeasurement(row, {query})));
    } catch (error) {
      changed = error?.status === 409 || error?.code === 'measurement_changed';
    }
    if (active !== request || !dialog.open || request.status !== 'loading') return;
    if (changed || !unchanged(request)) request.status = 'changed';
    else if (!rows) request.status = 'failed';
    else if (rows.some((row, i) => row.generation !== resultData.generation ||
      stamp(row) !== request.stamps[i])) request.status = 'changed';
    else if (rows.some(row => row.profile_id !== resultData.profile ||
      fields.some(key => !row[key] || row[key] !== rows[0][key]))) request.status = 'scope';
    else {
      request.rows = rows;
      request.status = 'hint';
      baseline.innerHTML = '<option id="compare-no-baseline" value=""></option>' +
        proxies.map(proxy => `<option value="${esc(proxy)}">${esc(proxy)}</option>`).join('');
      baseline.value = '';
      differences.checked = false;
    }
    render();
  };

  document.addEventListener('pwb:selection', selection);
  function refreshView() {
    selection();
    if (dialog.open && active) render();
  }
  baseline.onchange = refreshView;
  differences.onchange = refreshView;
  document.addEventListener('pwb:language', refreshView);
  selection();
})();
