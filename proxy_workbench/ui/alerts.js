(() => {
  'use strict';
  const root = $('local-alerts');
  if (!root) return;

  const copy = {
    en: {
      title: 'Local alerts', enable: 'Enable alerts', done: 'Check completed', failed: 'Check failed',
      limits: 'Below minimum and recovery', minimum: 'Minimum matching results', minRate: 'Minimum match rate (%)',
      metric: 'Measure', count: 'Match count', rate: 'Match rate (%)', invalidRate: 'Enter a whole number from 1 to 100.',
      help: 'Alerts work only while Workbench is open. The threshold uses matches before the export limit. The percentage is the share of all checked candidates that matched. Only full checks qualify. Recovery requires comparable checks with the same threshold.',
      system: 'Enable system notifications', disable: 'Turn off system notifications',
      denied: 'System notifications are blocked in browser settings. In-app alerts still work.',
      unsupported: 'System notifications are unavailable here. You can use in-app alerts.',
      memory: 'Browser storage is unavailable. Changes last only in this tab.',
      invalid: 'Enter a whole number from 1 to 999,999.', send: 'Test alert', test: 'Test alert received.',
      history: 'Recent alerts', clear: 'Clear history', empty: 'No alerts yet.',
      match: 'Check complete. Matching results: {n}.', unknown: 'Check ended. No confirmed total.',
      low: 'Below minimum. {n} matches, minimum {min}.', recovered: 'Minimum reached again. {n} matches, minimum {min}.',
      matchRate: 'Check complete. {n} of {checked} matched ({rate}%).',
      lowRate: 'Below minimum. {n} of {checked} matched ({rate}%), minimum {min}%.',
      recoveredRate: 'Minimum reached again. {n} of {checked} matched ({rate}%), minimum {min}%.',
    },
    ru: {
      title: 'Локальные оповещения', enable: 'Включить оповещения', done: 'Проверка завершена', failed: 'Ошибка проверки',
      limits: 'Снижение ниже порога и восстановление', minimum: 'Минимум подходящих результатов', minRate: 'Минимальная доля (%)',
      metric: 'Показатель', count: 'Количество подходящих', rate: 'Доля подходящих (%)', invalidRate: 'Введите целое число от 1 до 100.',
      help: 'Оповещения работают, пока открыт Workbench. Порог действует только для полной проверки до ограничения экспорта. Доля показывает, сколько процентов всех проверенных кандидатов подошло. Для восстановления нужны сопоставимые проверки с одним и тем же порогом.',
      system: 'Включить системные уведомления', disable: 'Отключить системные уведомления',
      denied: 'Браузер блокирует системные уведомления. Оповещения в приложении доступны.',
      unsupported: 'Системные уведомления недоступны. Можно получать оповещения в приложении.',
      memory: 'Хранилище браузера недоступно. Изменения сохранятся только в этой вкладке.',
      invalid: 'Введите целое число от 1 до 999 999.', send: 'Проверить оповещение', test: 'Тестовое оповещение получено.',
      history: 'Последние оповещения', clear: 'Очистить историю', empty: 'Оповещений пока нет.',
      match: 'Проверка завершена. Подходят {n}.', unknown: 'Проверка завершилась. Итоговое количество не подтверждено.',
      low: 'Результатов меньше порога. Подходят {n} при минимуме {min}.',
      recovered: 'Порог снова достигнут. Подходят {n} при минимуме {min}.',
      matchRate: 'Проверка завершена. Подходят {n} из {checked} ({rate}%).',
      lowRate: 'Доля ниже порога. Подходят {n} из {checked} ({rate}%) при минимуме {min}%.',
      recoveredRate: 'Порог снова достигнут. Подходят {n} из {checked} ({rate}%) при минимуме {min}%.',
    },
    uk: {
      title: 'Локальні сповіщення', enable: 'Увімкнути сповіщення', done: 'Перевірку завершено', failed: 'Помилка перевірки',
      limits: 'Зниження нижче порога й відновлення', minimum: 'Мінімум відповідних результатів', minRate: 'Мінімальна частка (%)',
      metric: 'Показник', count: 'Кількість відповідних', rate: 'Частка відповідних (%)', invalidRate: 'Введіть ціле число від 1 до 100.',
      help: 'Сповіщення працюють, поки відкрито Workbench. Поріг діє лише для повної перевірки до обмеження експорту. Частка показує, скільки відсотків усіх перевірених кандидатів підійшло. Для відновлення потрібні зіставні перевірки з однаковим порогом.',
      system: 'Увімкнути системні сповіщення', disable: 'Вимкнути системні сповіщення',
      denied: 'Браузер блокує системні сповіщення. Сповіщення в застосунку доступні.',
      unsupported: 'Системні сповіщення недоступні. Можна отримувати сповіщення в застосунку.',
      memory: 'Сховище браузера недоступне. Зміни збережуться лише в цій вкладці.',
      invalid: 'Введіть ціле число від 1 до 999 999.', send: 'Перевірити сповіщення', test: 'Тестове сповіщення отримано.',
      history: 'Останні сповіщення', clear: 'Очистити історію', empty: 'Сповіщень ще немає.',
      match: 'Перевірку завершено. Підходять {n}.', unknown: 'Перевірка закінчилася. Підсумкову кількість не підтверджено.',
      low: 'Результатів менше за поріг. Підходять {n} за мінімуму {min}.',
      recovered: 'Порога знову досягнуто. Підходять {n} за мінімуму {min}.',
      matchRate: 'Перевірку завершено. Підходять {n} із {checked} ({rate}%).',
      lowRate: 'Частка нижча за поріг. Підходять {n} із {checked} ({rate}%) за мінімуму {min}%.',
      recoveredRate: 'Порога знову досягнуто. Підходять {n} із {checked} ({rate}%) за мінімуму {min}%.',
    },
  };
  const msg = key => (copy[lang] || copy.en)[key];
  const key = 'proxy-workbench-alerts-v1';
  const limit = 20;
  const count = n => Number.isSafeInteger(n) && n >= 0;
  const minimum = n => count(n) && n > 0 && n <= 999999;
  const percentage = n => minimum(n) && n <= 100;
  const timestamp = n => Number.isFinite(n) && n > 0 && n < 8.64e12;
  let memoryOnly = false;
  let pending = false;
  let unavailable = false;
  let cursor = 0;
  let ready = false;
  let lowScope = null;
  let rule;

  // Persist only small, typed fields. Job ids, logs, error text and addresses
  // never enter storage, the rendered messages or browser notifications.
  function read(fallback) {
    let raw;
    try { raw = localStorage.getItem(key); } catch {
      memoryOnly = true;
      if (fallback) return fallback;
    }
    let obj;
    try { obj = JSON.parse(raw || '{}') || {}; } catch { obj = {}; }
    const entries = [];
    if (Array.isArray(obj.entries)) {
      for (const item of obj.entries.slice(0, limit)) {
        if (!item || !timestamp(item.at)) continue;
        const {kind, at, n, min, checked} = item;
        if (['unknown', 'failed', 'test'].includes(kind)) entries.push({kind, at});
        else if (count(n) && ['match', 'low', 'recovered'].includes(kind)) {
          const entry = {kind, at, n};
          if (checked !== undefined) {
            if (!count(checked) || !checked || n > checked) continue;
            entry.checked = checked;
          }
          if (kind !== 'match') {
            if (!(checked ? percentage(min) : minimum(min))) continue;
            entry.min = min;
          }
          entries.push(entry);
        }
      }
    }
    return {
      enabled: obj.enabled === true, system: obj.enabled === true && obj.system === true,
      done: obj.done !== false, failed: obj.failed !== false, limits: obj.limits !== false,
      min: minimum(obj.min) ? obj.min : 5, seen: timestamp(obj.seen) ? obj.seen : 0,
      metric: obj.metric === 'rate' ? 'rate' : 'count',
      minRate: percentage(obj.minRate) ? obj.minRate : 50,
      entries, unread: count(obj.unread) ? Math.min(entries.length, obj.unread) : 0,
    };
  }
  let prefs = read();
  const threshold = () => prefs.metric === 'rate' ? prefs.minRate : prefs.min;

  function syncRule() {
    const active = prefs.enabled && prefs.limits ? prefs.metric + '-' + threshold() : null;
    if (active !== rule) lowScope = null;
    rule = active;
  }

  function save() {
    try { localStorage.setItem(key, JSON.stringify(prefs)); } catch { memoryOnly = true; }
    refresh();
  }

  function line(item) {
    if (item.checked) {
      // Round down for display so a near miss never reads as meeting the minimum.
      const rate = Number(10000n * BigInt(item.n) / BigInt(item.checked)) / 100;
      const shown = item.n && !rate ? '<' + (0.01).toLocaleString(lang) : rate.toLocaleString(lang);
      return msg(item.kind + 'Rate').replace('{n}', fmt(item.n)).replace('{checked}', fmt(item.checked))
        .replace('{rate}', shown).replace('{min}', fmt(item.min));
    }
    return msg(item.kind).replace('{n}', fmt(item.n)).replace('{min}', fmt(item.min));
  }

  function permission() {
    try {
      if (unavailable || !window.isSecureContext || typeof window.Notification !== 'function' ||
          typeof window.Notification.requestPermission !== 'function') return 'unsupported';
      return window.Notification.permission;
    } catch { return 'unsupported'; }
  }

  function refresh() {
    syncRule();
    root.dataset.enabled = String(prefs.enabled);
    for (const name of ['enabled', 'done', 'failed', 'limits']) {
      const field = $('alerts-' + name);
      field.checked = prefs[name];
      field.disabled = name !== 'enabled' && !prefs.enabled;
    }
    const min = $('alerts-min');
    const rate = prefs.metric === 'rate';
    const metric = $('alerts-metric');
    if (document.activeElement !== min || metric.value !== prefs.metric) min.value = threshold();
    metric.value = prefs.metric;
    metric.disabled = !prefs.enabled || !prefs.limits;
    $('alerts-min-label').textContent = msg(rate ? 'minRate' : 'minimum');
    min.max = rate ? '100' : '999999';
    min.disabled = !prefs.enabled || !prefs.limits;
    $('alerts-test').disabled = !prefs.enabled;
    const mode = permission();
    const blocked = mode === 'unsupported' || mode === 'denied';
    $('alerts-system').disabled = pending || !prefs.enabled || blocked;
    $('alerts-system').textContent = msg(prefs.system && mode === 'granted' ? 'disable' : 'system');
    $('alerts-note').textContent = [blocked && msg(mode), memoryOnly && msg('memory')].filter(Boolean).join(' ');
    $('alerts-note').hidden = !$('alerts-note').textContent;
    $('alerts-clear').disabled = !prefs.entries.length;
    $('alerts-summary').textContent = msg('history') + ' (' + prefs.entries.length + ')';
    $('alerts-list').innerHTML = prefs.entries.map(item => {
      const date = new Date(item.at * 1000).toLocaleString(lang);
      return `<div class="maint-row"><time>${esc(date)}</time><span>${esc(line(item))}</span></div>`;
    }).join('') || `<p class="hint">${esc(msg('empty'))}</p>`;
    const open = $('open-local-alerts');
    if (open) {
      open.textContent = '🔔' + (prefs.unread ? ' ' + prefs.unread : '');
      open.title = msg('title') + (prefs.unread ? ' (' + prefs.unread + ')' : '');
      open.setAttribute('aria-label', open.title);
    }
  }

  function systemFailed() {
    unavailable = true;
    prefs.system = false;
    save();
  }

  function notify(kind, result, stamp) {
    const item = {kind, at: Date.now() / 1000};
    if (result) {
      item.n = result.n;
      if (prefs.metric === 'rate') item.checked = result.checked;
    }
    if (kind === 'low' || kind === 'recovered') item.min = threshold();
    prefs.entries = [item, ...prefs.entries].slice(0, limit);
    if (document.hidden || !$('alerts-history').open || currentTab !== 'pools') {
      prefs.unread = Math.min(limit, prefs.unread + 1);
    }
    save();
    const body = line(item);
    toast(body, kind === 'low' || kind === 'failed');
    if (!prefs.system || permission() !== 'granted') return;
    try {
      const popup = new window.Notification('Proxy Workbench', {body, tag: 'pwb-alert-' + (stamp || item.at)});
      popup.onerror = systemFailed;
    } catch { systemFailed(); }
  }

  // Only comparison_key covers the full admission policy. scope_digest alone
  // omits rules such as the deny list. Also reject contradictory labels on
  // otherwise identical keys. This identity never leaves the tab.
  function comparison(report) {
    if (typeof report.comparison_key !== 'string' || !/^[a-f0-9]{64}$/.test(report.comparison_key)) return null;
    return JSON.stringify([
      report.comparison_key, report.scope_digest, report.collection_id, report.profile,
      report.profile_id, report.profile_revision, report.network_id, report.request_profile, report.request_profile_digest,
      report.min_success, report.min_anonymity, report.max_latency, report.max_age_seconds,
      report.reputation?.strict, report.protocol, report.countries, report.exclude_hosting,
    ]);
  }

  // The reader recalculates state and checked for the exported, possibly
  // truncated list. Only the original publication describes scan coverage.
  function confirmed(report) {
    if (!report || report.published !== true || report.kind !== 'published' || report.stale ||
        !['complete', 'partial', 'empty'].includes(report.published_state) ||
        !['complete', 'partial', 'empty'].includes(report.state) ||
        !/^(complete|want_(short|unreachable)_\w+)$/.test(report.stop_reason) ||
        (report.selection_requested !== undefined && report.selection_requested !== 0) ||
        (report.selection_truncated !== undefined && report.selection_truncated !== 0) ||
        !count(report.scope_candidates) || !report.scope_candidates ||
        !count(report.published_checked) || report.published_checked < report.scope_candidates ||
        report.pending !== 0 || !count(report.published_passed) ||
        report.published_passed > report.published_checked) return null;
    return {n: report.published_passed, checked: report.published_checked, scope: comparison(report)};
  }

  function observe() {
    if (!state || typeof state.running !== 'boolean') return;
    const job = state.job || {};
    const progress = state.progress || {};
    const report = state.export || {};
    const waiting = state.running && progress.phase === 'waiting';
    const stamp = waiting ? progress.generated_at : job.finished_at;
    const initial = !ready;
    ready = true;
    if ((state.running && !waiting) || !timestamp(stamp) || stamp <= cursor) return;
    cursor = stamp;
    if (!['run', 'scan', 'recheck', 'recheck_passing'].includes(job.action) ||
        !timestamp(job.started_at) || stamp < job.started_at || job.exit_code === 130 ||
        job.stopping || ['stopped', 'interrupted'].includes(progress.phase)) return;
    if (!waiting && !Number.isInteger(job.exit_code)) return;
    const failed = !waiting && (job.exit_code !== 0 || progress.phase === 'error');
    const sameRun = timestamp(report.generated_at) && report.generated_at >= job.started_at &&
      report.generated_at <= stamp && typeof report.generation === 'string' &&
      report.generation.trim() && report.generation === progress.generation;
    const result = !failed && sameRun ? confirmed(report) : null;
    if (!initial && prefs.enabled && !memoryOnly) prefs = read(prefs);
    syncRule();
    let crossing;
    if (result && rule) {
      const below = prefs.metric === 'rate'
        ? BigInt(result.n) * 100n < BigInt(result.checked) * BigInt(prefs.minRate)
        : result.n < prefs.min;
      const wasLow = lowScope !== null && lowScope === result.scope;
      // A low total stands on its own. Recovery needs two comparable sweeps.
      if (below && !wasLow) crossing = 'low';
      if (!below && wasLow) crossing = 'recovered';
      lowScope = below ? result.scope : null;
    }
    // Loading the page establishes a baseline. No old alerts on reload, on a
    // repeated poll, on another tab's event, or when enabling a rule.
    if (initial || !prefs.enabled || stamp <= prefs.seen) return;
    prefs.seen = stamp;
    if (failed) {
      if (prefs.failed) notify('failed', null, stamp);
      return;
    }
    if (crossing) return notify(crossing, result, stamp);
    if (prefs.done) notify(result ? 'match' : 'unknown', result, stamp);
  }

  async function toggleSystem() {
    if (!prefs.enabled || pending) return;
    if (prefs.system && permission() === 'granted') {
      prefs.system = false;
      save();
      return;
    }
    if (!['default', 'granted'].includes(permission())) return;
    pending = true;
    refresh();
    try {
      const answer = permission() === 'granted' ? 'granted' : await window.Notification.requestPermission();
      prefs.system = prefs.enabled && answer === 'granted';
    } catch {
      prefs.system = false;
      unavailable = true;
    }
    pending = false;
    save();
  }

  function markRead() {
    if (!prefs.unread) return;
    prefs.unread = 0;
    save();
  }

  function render() {
    const opened = $('alerts-history')?.open;
    const check = (name, label = name) =>
      `<label class="check-label"><input id="alerts-${name}" type="checkbox">${esc(msg(label))}</label>`;
    root.innerHTML = `<section class="card catalog-card" aria-labelledby="alerts-title">
      <div class="card-title"><h2 id="alerts-title" tabindex="-1">${esc(msg('title'))}</h2></div>
      <p class="hint">${esc(msg('help'))}</p>
      ${check('enabled', 'enable')}
      <div class="catalog-head-meta">${check('done')}${check('failed')}${check('limits')}</div>
      <div class="catalog-head-meta">
        <label><span>${esc(msg('metric'))}</span>
          <select id="alerts-metric">
            <option value="count">${esc(msg('count'))}</option>
            <option value="rate">${esc(msg('rate'))}</option>
          </select>
        </label>
        <label><span id="alerts-min-label"></span>
          <input id="alerts-min" type="number" step="1" min="1" max="999999" required>
        </label>
        <button type="button" class="button light" id="alerts-system"></button>
        <button type="button" class="button light" id="alerts-test">${esc(msg('send'))}</button>
      </div>
      <p class="hint" role="status" id="alerts-note" hidden></p>
      <details class="advanced-accordion" id="alerts-history">
        <summary id="alerts-summary"></summary>
        <div class="maint-list" id="alerts-list"></div>
        <button type="button" class="button light compact" id="alerts-clear">${esc(msg('clear'))}</button>
      </details>
    </section>`;
    for (const name of ['enabled', 'done', 'failed', 'limits']) {
      const field = $('alerts-' + name);
      field.onchange = () => {
        prefs[name] = field.checked;
        if (!prefs.enabled) prefs.system = false;
        save();
      };
    }
    const metric = $('alerts-metric');
    metric.onchange = () => {
      prefs.metric = metric.value === 'rate' ? 'rate' : 'count';
      save();
    };
    const min = $('alerts-min');
    min.onchange = () => {
      const value = Number(min.value);
      const rate = prefs.metric === 'rate';
      if (!(rate ? percentage(value) : minimum(value))) {
        min.value = threshold();
        toast(msg(rate ? 'invalidRate' : 'invalid'), true);
        return;
      }
      if (rate) prefs.minRate = value;
      else prefs.min = value;
      save();
    };
    $('alerts-system').onclick = toggleSystem;
    $('alerts-test').onclick = () => { if (prefs.enabled) notify('test'); };
    $('alerts-clear').onclick = () => {
      prefs.entries = [];
      prefs.unread = 0;
      save();
    };
    const history = $('alerts-history');
    history.open = !!opened;
    history.ontoggle = () => { if (history.open) markRead(); };
    refresh();
  }

  const indicator = $('alerts-indicator');
  if (indicator) {
    indicator.innerHTML = '<button type="button" class="button light compact" id="open-local-alerts" aria-controls="local-alerts"></button>';
    $('open-local-alerts').onclick = () => {
      showTab('pools');
      $('alerts-history').open = true;
      markRead();
      $('alerts-title').focus({preventScroll: true});
      root.scrollIntoView({block: 'center'});
    };
  }
  document.addEventListener('pwb:language', render);
  document.addEventListener('pwb:state', observe);
  document.addEventListener('pwb:tab', () => {
    if (currentTab === 'pools' && $('alerts-history').open) markRead();
  });
  window.addEventListener('storage', event => {
    if (!memoryOnly && (event.key === key || event.key === null)) {
      prefs = read(prefs);
      refresh();
    }
  });
  render();
  observe();
})();
