'use strict';

const previewQualityHistory = (() => {
  const root = $('share-report');
  const dialog = $('share-report-dialog');
  if (!root || !dialog) return;

  const copy = {
    en: {
      qualityTitle: 'Quality over time',
      preview: 'Preview anonymous report', title: 'Check report', close: 'Close',
      hint: 'Latest published export · Totals only, without addresses or settings. HTML or PDF.',
      empty: 'A report will be available after the first published check.',
      busy: 'A check is running. The report uses the last published export.',
      loading: 'Checking saved reports…', save: 'Save HTML', print: 'Print / Save PDF',
      printing: 'For a PDF, choose Save as PDF and turn off browser headers and footers.',
      failed: 'The browser could not complete this action. You can also print the saved HTML.',
      changed: 'The publication changed. Close this preview and reopen it to see the latest figures.',
      published: 'Published', prepared: 'Prepared', earlier: 'Previous comparable export',
      full: 'Full coverage', partial: 'Partial check', uncertain: 'Coverage unconfirmed',
      limited: 'The check covered only part of the scope. Its counts cannot describe the entire set.',
      short: 'The requested quantity was not reached.', subset: 'Only part of the set was admitted.',
      metric: 'Metric', before: 'Previous', after: 'Published', delta: 'Change', pp: 'pp',
      candidates: 'Candidates in scope', checked: 'Checked', passed: 'Matched', exported: 'Exported',
      coverage: 'Checked / candidates', rate: 'Matched / checked',
      scope: 'Counts refer to the saved export. Filters or limits can reduce the exported count. A dash means unavailable or undefined.',
      comparable: 'Scope and settings match. Rate changes are in percentage points.',
      none: 'No earlier completed export with matching scope and settings was found.',
      missing: 'The comparison could not be verified. Changes are omitted.',
      churn: 'Export membership', added: 'Added', removed: 'Removed', retained: 'Retained',
      condition: 'At preparation time', available: 'Still eligible', expired: 'Expired',
      stale: 'The saved results are out of date.', zero: 'The export contained no entries.',
      note: 'Eligibility can change. A new check is needed to confirm current availability.',
      reputation: 'Reputation of stored checks', clean: 'No listing reported', listed: 'Listed',
      denied: 'Locally blocked', unknown: 'Unknown',
      basis: 'These counts cover all saved checks for the profile, including entries outside the export. An unknown result is inconclusive.'
    },
    ru: {
      qualityTitle: 'Отчёт о динамике качества',
      preview: 'Открыть обезличенный отчёт', title: 'Отчёт о проверке', close: 'Закрыть',
      hint: 'Последняя публикация · Только итоги, без адресов и настроек. HTML или PDF.',
      empty: 'Отчёт появится после первой публикации результатов проверки.',
      busy: 'Идёт проверка. В отчёте показана последняя публикация.',
      loading: 'Сверяем сохранённые отчёты…', save: 'Сохранить HTML', print: 'Печать / PDF',
      printing: 'Для PDF выберите «Сохранить как PDF» и отключите колонтитулы браузера.',
      failed: 'Браузер не смог выполнить действие. Сохранённый HTML можно распечатать отдельно.',
      changed: 'Публикация изменилась. Чтобы увидеть новые данные, закройте и снова откройте отчёт.',
      published: 'Опубликовано', prepared: 'Отчёт подготовлен', earlier: 'Предыдущая сопоставимая публикация',
      full: 'Полный охват', partial: 'Частичная проверка', uncertain: 'Охват не подтверждён',
      limited: 'Проверили только часть кандидатов. Итоги нельзя распространять на весь список.',
      short: 'Запрошенное количество не набрано.', subset: 'Допуск прошла только часть записей.',
      metric: 'Показатель', before: 'Ранее', after: 'При публикации', delta: 'Изменение', pp: 'п. п.',
      candidates: 'Кандидатов в выборке', checked: 'Проверено', passed: 'Подошло', exported: 'Экспортировано',
      coverage: 'Охват проверки', rate: 'Доля подходящих среди проверенных',
      scope: 'Итоги на момент сохранения. Фильтры и лимиты могут уменьшить экспорт. Прочерк означает, что данных нет или долю нельзя рассчитать.',
      comparable: 'Область проверки и настройки совпадают. Разница долей указана в процентных пунктах.',
      none: 'Более ранней полной проверки с теми же настройками и областью среди сохранённых отчётов нет.',
      missing: 'Сопоставимость не удалось подтвердить. Изменения не показаны.',
      churn: 'Состав экспорта', added: 'Добавилось', removed: 'Выбыло', retained: 'Сохранилось',
      condition: 'На момент подготовки отчёта', available: 'Ещё проходят отбор', expired: 'Истёк срок проверки',
      stale: 'Сохранённые результаты устарели.', zero: 'В экспорте не было записей.',
      note: 'Доступность может измениться. Чтобы её подтвердить, нужна повторная проверка.',
      reputation: 'Репутация по сохранённым проверкам', clean: 'Без отметок в списках', listed: 'В списках блокировки',
      denied: 'Заблокировано локально', unknown: 'Неизвестно',
      basis: 'Учтены все сохранённые проверки профиля, включая записи за пределами экспорта. Неизвестный статус не позволяет судить о репутации.'
    },
    uk: {
      qualityTitle: 'Звіт про динаміку якості',
      preview: 'Відкрити знеособлений звіт', title: 'Звіт про перевірку', close: 'Закрити',
      hint: 'Остання публікація · Лише підсумки без адрес і налаштувань. HTML або PDF.',
      empty: 'Звіт з’явиться після першої публікації результатів перевірки.',
      busy: 'Триває перевірка. У звіті показано останню публікацію.',
      loading: 'Звіряємо збережені звіти…', save: 'Зберегти HTML', print: 'Друк / PDF',
      printing: 'Для PDF виберіть «Зберегти як PDF» і вимкніть колонтитули браузера.',
      failed: 'Браузер не зміг виконати дію. Збережений HTML можна роздрукувати окремо.',
      changed: 'Публікація змінилася. Щоб побачити нові дані, закрийте й знову відкрийте звіт.',
      published: 'Опубліковано', prepared: 'Звіт підготовлено', earlier: 'Попередня зіставна публікація',
      full: 'Повне охоплення', partial: 'Часткова перевірка', uncertain: 'Охоплення не підтверджено',
      limited: 'Перевірено лише частину кандидатів. Підсумки не можна поширювати на весь список.',
      short: 'Запитаної кількості не набрано.', subset: 'Лише частина записів пройшла відбір.',
      metric: 'Показник', before: 'Раніше', after: 'Під час публікації', delta: 'Зміна', pp: 'в. п.',
      candidates: 'Кандидатів у вибірці', checked: 'Перевірено', passed: 'Підійшло', exported: 'Експортовано',
      coverage: 'Охоплення перевірки', rate: 'Частка придатних серед перевірених',
      scope: 'Підсумки на час збереження. Фільтри й ліміти можуть зменшити експорт. Риска означає, що немає даних або частку неможливо розрахувати.',
      comparable: 'Область перевірки й налаштування збігаються. Різницю часток подано у відсоткових пунктах.',
      none: 'Серед збережених звітів немає ранішої повної перевірки з такими ж налаштуваннями та областю.',
      missing: 'Зіставність не вдалося підтвердити. Зміни не показано.',
      churn: 'Склад експорту', added: 'Додано', removed: 'Вибуло', retained: 'Залишилося',
      condition: 'На час підготовки звіту', available: 'Ще проходять відбір', expired: 'Строк перевірки минув',
      stale: 'Збережені результати застаріли.', zero: 'В експорті не було записів.',
      note: 'Доступність може змінитися. Для її підтвердження потрібна повторна перевірка.',
      reputation: 'Репутація за збереженими перевірками', clean: 'Без позначок у списках', listed: 'У списках блокування',
      denied: 'Заблоковано локально', unknown: 'Невідомо',
      basis: 'Враховано всі збережені перевірки профілю, зокрема записи поза експортом. Невідомий статус не дає змоги оцінити репутацію.'
    }
  };

  const locale = () => lang === 'ru' || lang === 'uk' ? lang : 'en';
  const count = value => Number.isSafeInteger(value) && value >= 0 ? value : null;
  const time = value => Number.isFinite(value) && value > 0 && value < 253402300800 ? value : null;
  const date = value => value ? new Date(value * 1000).toISOString().slice(0, 19).replace('T', ' ') + ' UTC' : '—';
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
    const code = locale();
    const c = copy[code];
    const {before, current} = data;
    const number = new Intl.NumberFormat(code, {maximumFractionDigits: 1});
    const signed = new Intl.NumberFormat(code, {signDisplay: 'exceptZero', maximumFractionDigits: 1});
    const show = (value, pct) => value === null ? '—' : number.format(value) + (pct ? '%' : '');
    const headings = before ? [c.metric, c.before, c.after, c.delta] : [c.metric, c.after];
    const rows = ['candidates', 'checked', 'coverage', 'passed', 'rate', 'exported'].map(key => {
      const pct = key === 'coverage' || key === 'rate';
      let row = `<th scope="row">${c[key]}</th>`;
      if (before) row += `<td>${show(before[key], pct)}</td>`;
      row += `<td>${show(current[key], pct)}</td>`;
      if (before) {
        const delta = current[key] === null || before[key] === null ? '—' :
          signed.format(current[key] - before[key]) + (pct ? ' ' + c.pp : '');
        row += `<td>${delta}</td>`;
      }
      return `<tr>${row}</tr>`;
    }).join('');

    function group(title, values, note = '') {
      const items = Object.entries(values).filter(([, n]) => n !== null)
        .map(([key, n]) => `<span>${c[key]} <b>${show(n)}</b></span>`).join('');
      return items ? `<section><h2>${title}</h2><div>${items}</div>${note ? `<p>${note}</p>` : ''}</section>` : '';
    }

    const known = current.checked !== null && current.candidates !== null;
    const partial = data.limited || (known && current.checked < current.candidates);
    const full = known && current.checked === current.candidates && current.candidates > 0 && data.finished && !partial;
    const summary = [partial ? c.partial : full ? c.full : c.uncertain,
      known && current.checked < current.candidates ? c.limited : '', data.short ? c.short : '',
      data.subset && !partial ? c.subset : '',
      current.exported === 0 ? c.zero : '', data.stale ? c.stale : ''].filter(Boolean).join(' · ');
    return `<!doctype html>
<html lang="${code}"><head><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>${c.title}</title>
<style>
body{margin:0 auto;max-width:52rem;padding:clamp(12px,4vw,36px);background:white;color:#182230;font:15px/1.45 system-ui,sans-serif;font-variant-numeric:tabular-nums}
h1,h2,p{margin:0 0 .45rem}h1{font-size:1.55rem}h2{font-size:1.05rem}
p{color:#475467;font-size:.88em}table{border-collapse:collapse;width:100%;margin:1rem 0 .6rem}
th,td{text-align:right;border-bottom:1px solid #d0d5dd;padding:.45rem .25rem}
th:first-child{text-align:left}td{white-space:nowrap}thead{color:#475467}
section{margin-top:1rem;border-top:1px solid #d0d5dd;padding-top:.7rem;break-inside:avoid}
div{display:flex;flex-wrap:wrap;gap:.3rem 1.25rem;margin-bottom:.3rem}
@media(max-width:500px){body{font-size:13px}table{font-size:clamp(10px,2.9vw,13px)}th{overflow-wrap:anywhere}td{white-space:normal}}
@media print{body{padding:0;font-size:10pt}table,tr{break-inside:avoid}h2{break-after:avoid}}
</style></head><body>
<h1>${c.title}</h1>
<p>${c.published} · ${date(data.published)}<br>${c.prepared} · ${date(data.prepared)}
${before ? `<br>${c.earlier} · ${date(data.earlier)}` : ''}</p>
<strong>${summary}</strong>
<table><thead><tr>${headings.map(label => `<th scope="col">${label}</th>`).join('')}</tr></thead>
<tbody>${rows}</tbody></table>
<p>${c.scope}</p><p>${c[data.comparison]}</p>
${data.churn ? group(c.churn, data.churn) : ''}
${group(c.condition, {available: data.available, expired: data.expired}, c.note)}
${group(c.reputation, data.reputation, c.basis)}
</body></html>`;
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
    style="width:100%;height:55vh;flex:none;border:0;border-radius:var(--radius-sm)" hidden></iframe>`;

  const preview = $('share-report-preview');
  const save = $('share-report-save');
  const print = $('share-report-print');
  const frame = $('share-report-frame');
  const status = $('share-report-status');
  let session = null;

  function update() {
    const c = copy[locale()];
    const source = published();
    preview.disabled = !source;
    $('share-report-hint').textContent = !source ? c.empty : state.running ? c.busy : c.hint;
    if (session) {
      const changed = !session.history && (!source || source.generation !== session.id);
      const notice = session.failed ? c.failed : changed ? c.changed : session.ready ? c.printing : c.loading;
      if (status.textContent !== notice) status.textContent = notice;
    }
  }

  function render() {
    const c = copy[locale()];
    preview.textContent = c.preview;
    const title = session?.history ? c.qualityTitle : c.title;
    $('share-report-title').textContent = title;
    $('share-report-close').textContent = c.close;
    save.textContent = c.save;
    print.textContent = c.print;
    frame.title = title;
    if (session?.ready) {
      print.disabled = true;
      session.html = session.history ? buildQualityReport(session.data, locale()) : buildDocument(session.data);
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
