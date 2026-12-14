(() => {
  'use strict';
  const root = $('local-alerts');
  if (!root) return;

  const copy = {
    en: {
      title: 'Local alerts', enable: 'Enable alerts', done: 'Check completed', failed: 'Check failed',
      limits: 'Below minimum and recovery', minimum: 'Minimum matching results',
      help: 'Alerts work only while Workbench is open. The minimum applies to matches in a full check, before the export limit. Partial checks never trigger a threshold alert.',
      system: 'Enable system notifications', disable: 'Turn off system notifications',
      denied: 'System notifications are blocked in browser settings. In-app alerts still work.',
      unsupported: 'System notifications are unavailable here. You can use in-app alerts.',
      memory: 'Browser storage is unavailable. Changes last only in this tab.',
      invalid: 'Enter a whole number from 1 to 999,999.', send: 'Test alert', test: 'Test alert received.',
      history: 'Recent alerts', clear: 'Clear history', empty: 'No alerts yet.',
      match: 'Check complete. Matching results: {n}.', unknown: 'Check ended. No confirmed total.',
      low: 'Below minimum. {n} matches, minimum {min}.', recovered: 'Minimum reached again. {n} matches, minimum {min}.',
    },
    ru: {
      title: 'Локальные оповещения', enable: 'Включить оповещения', done: 'Проверка завершена', failed: 'Ошибка проверки',
      limits: 'Снижение ниже порога и восстановление', minimum: 'Минимум подходящих результатов',
      help: 'Оповещения работают, пока открыт Workbench. Порог учитывает все подходящие результаты полной проверки до ограничения экспорта. Частичная проверка не меняет статус порога.',
      system: 'Включить системные уведомления', disable: 'Отключить системные уведомления',
      denied: 'Браузер блокирует системные уведомления. Оповещения в приложении доступны.',
      unsupported: 'Системные уведомления недоступны. Можно получать оповещения в приложении.',
      memory: 'Хранилище браузера недоступно. Изменения сохранятся только в этой вкладке.',
      invalid: 'Введите целое число от 1 до 999 999.', send: 'Проверить оповещение', test: 'Тестовое оповещение получено.',
      history: 'Последние оповещения', clear: 'Очистить историю', empty: 'Оповещений пока нет.',
      match: 'Проверка завершена. Подходят {n}.', unknown: 'Проверка завершилась. Итоговое количество не подтверждено.',
      low: 'Результатов меньше порога. Подходят {n} при минимуме {min}.',
      recovered: 'Порог снова достигнут. Подходят {n} при минимуме {min}.',
    },
    uk: {
      title: 'Локальні сповіщення', enable: 'Увімкнути сповіщення', done: 'Перевірку завершено', failed: 'Помилка перевірки',
      limits: 'Зниження нижче порога й відновлення', minimum: 'Мінімум відповідних результатів',
      help: 'Сповіщення працюють, поки відкрито Workbench. Поріг враховує всі відповідні результати повної перевірки до обмеження експорту. Часткова перевірка не змінює стан порога.',
      system: 'Увімкнути системні сповіщення', disable: 'Вимкнути системні сповіщення',
      denied: 'Браузер блокує системні сповіщення. Сповіщення в застосунку доступні.',
      unsupported: 'Системні сповіщення недоступні. Можна отримувати сповіщення в застосунку.',
      memory: 'Сховище браузера недоступне. Зміни збережуться лише в цій вкладці.',
      invalid: 'Введіть ціле число від 1 до 999 999.', send: 'Перевірити сповіщення', test: 'Тестове сповіщення отримано.',
      history: 'Останні сповіщення', clear: 'Очистити історію', empty: 'Сповіщень ще немає.',
      match: 'Перевірку завершено. Підходять {n}.', unknown: 'Перевірка закінчилася. Підсумкову кількість не підтверджено.',
      low: 'Результатів менше за поріг. Підходять {n} за мінімуму {min}.',
      recovered: 'Порога знову досягнуто. Підходять {n} за мінімуму {min}.',
    },
  };
  const msg = key => (copy[lang] || copy.en)[key];
  const key = 'proxy-workbench-alerts-v1';
  const limit = 20;
  const count = n => Number.isSafeInteger(n) && n >= 0;
  const minimum = n => count(n) && n > 0 && n <= 999999;
  const timestamp = n => Number.isFinite(n) && n > 0 && n < 8.64e12;
  let memoryOnly = false;
  let pending = false;
  let unavailable = false;
  let cursor = 0;
  let ready = false;
  let previous = null;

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
        const {kind, at, n, min} = item;
        if (['unknown', 'failed', 'test'].includes(kind)) entries.push({kind, at});
        else if (kind === 'match' && count(n)) entries.push({kind, at, n});
        else if (['low', 'recovered'].includes(kind) && count(n) && minimum(min)) entries.push({kind, at, n, min});
      }
    }
    return {
      enabled: obj.enabled === true, system: obj.enabled === true && obj.system === true,
      done: obj.done !== false, failed: obj.failed !== false, limits: obj.limits !== false,
      min: minimum(obj.min) ? obj.min : 5, seen: timestamp(obj.seen) ? obj.seen : 0,
      entries, unread: count(obj.unread) ? Math.min(entries.length, obj.unread) : 0,
    };
  }
  let prefs = read();

  function save() {
    try { localStorage.setItem(key, JSON.stringify(prefs)); } catch { memoryOnly = true; }
    refresh();
  }

  function line(item) {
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
    root.dataset.enabled = String(prefs.enabled);
    for (const name of ['enabled', 'done', 'failed', 'limits']) {
      const field = $('alerts-' + name);
      field.checked = prefs[name];
      field.disabled = name !== 'enabled' && !prefs.enabled;
    }
    const min = $('alerts-min');
    if (document.activeElement !== min) min.value = prefs.min;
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

  function notify(kind, n, stamp) {
    const item = {kind, at: Date.now() / 1000};
    if (count(n)) item.n = n;
    if (kind === 'low' || kind === 'recovered') item.min = prefs.min;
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

  // The reader recalculates state and checked for the exported, possibly
  // truncated list. Only the original publication describes scan coverage.
  function confirmed(report) {
    if (!report || report.published !== true || report.kind !== 'published' || report.stale ||
        !['complete', 'partial', 'empty'].includes(report.published_state) ||
        !['complete', 'partial', 'empty'].includes(report.state) ||
        !/^(complete|want_(short|unreachable)_\w+)$/.test(report.stop_reason) ||
        !count(report.scope_candidates) || !report.scope_candidates ||
        !count(report.published_checked) || report.published_checked < report.scope_candidates ||
        report.pending !== 0 || !count(report.published_passed) ||
        report.published_passed > report.published_checked) return null;
    return {n: report.published_passed, scope: report.comparison_key || report.scope_digest};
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
      report.generated_at <= stamp && report.generation && report.generation === progress.generation;
    const result = !failed && sameRun ? confirmed(report) : null;
    const prior = previous;
    if (result) previous = result;
    // Loading the page establishes a baseline. No old alerts on reload, on a
    // repeated poll, on another tab's event, or when enabling a rule.
    if (initial || !prefs.enabled) return;
    if (!memoryOnly) prefs = read(prefs);
    if (!prefs.enabled || stamp <= prefs.seen) return;
    prefs.seen = stamp;
    if (failed) {
      if (prefs.failed) notify('failed', null, stamp);
      return;
    }
    if (result && prefs.limits) {
      const wasLow = prior && prior.scope === result.scope && prior.n < prefs.min;
      if (result.n < prefs.min && !wasLow) return notify('low', result.n, stamp);
      if (result.n >= prefs.min && wasLow) return notify('recovered', result.n, stamp);
    }
    if (prefs.done) notify(result ? 'match' : 'unknown', result?.n, stamp);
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
        <label><span>${esc(msg('minimum'))}</span>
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
    const min = $('alerts-min');
    min.onchange = () => {
      const value = Number(min.value);
      if (!minimum(value)) {
        min.value = prefs.min;
        toast(msg('invalid'), true);
        return;
      }
      prefs.min = value;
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
