'use strict';

// Standalone, including when opened from disk. No DOM, app translations or
// serialized API fragments. Build markup from local labels and numeric fields.
function buildQualityReport(data, locale) {
  const language = locale === 'ru' || locale === 'uk' ? locale : 'en';
  const text = (en, ru, uk) => language === 'ru' ? ru : language === 'uk' ? uk : en;
  const title = text('Check quality over time', 'Динамика качества проверок', 'Динаміка якості перевірок');
  const current = text('Current period', 'Текущий период', 'Поточний період');
  const previous = text('Previous period', 'Предыдущий период', 'Попередній період');
  const checks = text('Checks', 'Проверки', 'Перевірки');
  const unique = text('Unique addresses', 'Уникальные адреса', 'Унікальні адреси');
  const passed = text('Passed', 'Успешно', 'Успішно');
  const failed = text('Failed', 'Сбои', 'Збої');
  const success = text('Success rate', 'Доля успешных', 'Частка успішних');
  const change = text('Change', 'Изменение', 'Зміна');
  const points = text('pp', 'п. п.', 'в. п.');
  const ms = text('ms', 'мс', 'мс');
  const missing = '—';
  const number = new Intl.NumberFormat(language, {maximumFractionDigits: 1});
  const signed = new Intl.NumberFormat(language, {maximumFractionDigits: 1, signDisplay: 'exceptZero'});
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
        index ? `<td>${cell}</td>` : `<th scope="row">${cell}</th>`).join('') + '</tr>').join('') + '</tbody></table>';
  }

  function facts(items) {
    return '<div>' + items.map(([name, value]) => `<span>${name} <b>${value}</b></span>`).join('') + '</div>';
  }

  function overview() {
    const range = (start, end) => date(start) === missing || date(end) === missing || end <= start ?
      missing : `${date(start)} – ${date(end)} UTC`;
    const dates = `<p>${current} · ${range(data?.start, data?.end)}` +
      (pair ? `<br>${previous} · ${range(pair.start, data?.start)}` : '') + '</p>';
    const warning = partial ? '<p><strong>' + text(
      'Partial history. The read limit was reached in at least one period. Only records read are counted. Changes are omitted.',
      'История неполная. Хотя бы в одном периоде достигнут лимит чтения. Учтены только прочитанные записи. Изменения не показаны.',
      'Історія неповна. Принаймні в одному періоді досягнуто ліміту читання. Враховано лише прочитані записи. Зміни не показано.'
    ) + '</strong></p>' : '';
    const empty = !valid(totals.checks) || !totals.checks ? '<p><strong>' + text(
      'No comparable checks available for the current period.',
      'За текущий период нет доступных сопоставимых проверок.',
      'За поточний період немає доступних зіставних перевірок.'
    ) + '</strong></p>' : '';
    return dates + warning + empty +
      table([text('Scope', 'Выборка', 'Вибірка'), ...headings], [[text('All', 'Все', 'Усі'), ...measure(totals)]]) +
      '<p>' + text(
        'Saved checks in the selected scope, including repeats. A dash means unavailable. Latency uses successful measurements only',
        'Учтены сохранённые проверки в выбранной области, включая повторные. Прочерк означает, что данных нет или показатель нельзя рассчитать. Задержка учитывается только для успешных проверок',
        'Враховано збережені перевірки у вибраній області, зокрема повторні. Риска означає, що немає даних або показник неможливо розрахувати. Затримка лише для успішних перевірок'
      ) + ` (n=${count(totals.latency_count)}). ` + text(
        'P50 is the median. At least 95% of measured delays are at or below P95.',
        'P50 — медиана. Не менее 95% измеренных задержек не превышают P95.',
        'P50 — медіана. Щонайменше 95% виміряних затримок не перевищують P95.'
      ) + (pair && !partial ? ' ' + text('Rate changes are in percentage points.',
        'Изменения долей указаны в процентных пунктах.', 'Зміни часток подано у відсоткових пунктах.') : '') + '</p>';
  }

  function comparison() {
    if (!pair) return '';
    const {before, after, matched} = pair;
    const context = '<h2>' + text('Same addresses in both periods', 'Одни и те же адреса в двух периодах',
      'Ті самі адреси у двох періодах') + '</h2>' + facts([
      [text('Unique before', 'Уникальных ранее', 'Унікальних раніше'), count(pair.previous_unique)],
      [text('Unique now', 'Уникальных сейчас', 'Унікальних зараз'), count(pair.current_unique)],
      [text('In both', 'В обоих периодах', 'В обох періодах'), count(matched)]
    ]);
    if (!valid(matched) || !matched || before?.checks !== matched || after?.checks !== matched) {
      return context + '<p>' + text('No comparable pairs available.', 'Нет доступных пар для сравнения.',
        'Немає доступних пар для порівняння.') + '</p>';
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
      [text('Recovered', 'Восстановились', 'Відновилися'), count(pair.recovered)],
      [text('New failures', 'Перестали работать', 'Перестали працювати'), count(pair.regressed)]
    ]);
    return context + transitions + '<p>' + text(
      'Last check per address in each period. Paired latency requires a successful measurement in both periods',
      'Для каждого адреса взята последняя проверка за период. Задержка сопоставляется только при успешном замере в обоих периодах',
      'Для кожної адреси взято останню перевірку за період. Затримка порівнюється лише за успішного вимірювання в обох періодах'
    ) + ` (n=${count(measured)}).</p>` +
      table([text('Metric', 'Показатель', 'Показник'), previous, current, change], rows);
  }

  // Failure codes can come from imported diagnostics. Iterate over our closed
  // vocabulary, never over the response's keys, values or labels.
  const reasons = {
    timeout: text('Timeout', 'Таймаут', 'Тайм-аут'), dns: 'DNS', tcp: 'TCP', tls: 'TLS',
    handshake: text('Protocol negotiation', 'Согласование протокола', 'Узгодження протоколу'),
    auth: text('Authentication', 'Аутентификация', 'Автентифікація'),
    rate_limit: text('Rate limit', 'Лимит частоты запросов', 'Ліміт частоти запитів'),
    http3: 'HTTP 3xx', http4: 'HTTP 4xx', http5: 'HTTP 5xx',
    assertion: text('Unexpected response', 'Ответ не совпал', 'Невідповідність відповіді'),
    content: text('Response size', 'Размер ответа', 'Розмір відповіді'),
    budget: text('Job limits', 'Лимиты задания', 'Ліміти завдання'),
    scope: text('Scope rules', 'Правила отбора', 'Правила відбору'),
    device_network: text('Device connection', 'Подключение устройства', 'З’єднання пристрою'),
    other: text('Other', 'Прочее', 'Інше')
  };

  function failures() {
    const categories = data?.failures;
    const broad = categories ? facts([
      [reasons.timeout, count(categories.timeout)],
      [text('Connection', 'Соединение', 'З’єднання'), count(categories.connection)],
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
    const labels = [text('Reason', 'Причина', 'Причина'), failed, unique, current];
    if (pair) labels.push(previous, change);
    const body = rows.map(({key, n, prior, affected}) => {
      const a = percentage(prior, pair?.previous_checks), b = percentage(n, totals.checks);
      const values = [reasons[key], count(n), count(affected), pct(b)];
      if (pair) values.push(pct(a), difference(a, b, ' ' + points));
      return values;
    });
    return '<h2>' + text('Failure analysis', 'Причины сбоев', 'Причини збоїв') + '</h2>' + broad +
      (rows.length ? '<p>' + text(
        'One reason per failed check. Counts are for the current period. Shares use all checks in each period, including repeats.',
        'Одна причина на сбой. Числа приведены за текущий период. Доли рассчитаны от всех проверок соответствующего периода, включая повторные.',
        'Одна причина на збій. Кількості наведено за поточний період. Частки обчислено від усіх перевірок відповідного періоду, зокрема повторних.'
      ) + (pair ? ` ${previous} · ${checks} ${count(pair.previous_checks)}.` : '') + '</p>' + table(labels, body) : '');
  }

  function networks() {
    const group = data?.networks;
    if (!group || !valid(totals.unique) || !totals.unique) return '';
    const known = valid(group.unknown) && group.unknown <= totals.unique ? totals.unique - group.unknown : null;
    const items = [
      [text('Networks', 'Сетей', 'Мереж'), count(group.total)],
      [text('Addresses with known network', 'Адресов с известной сетью', 'Адрес із відомою мережею'),
        count(known) + ' / ' + count(totals.unique)],
      [text('Unknown network', 'Без данных о сети', 'Без даних про мережу'), count(group.unknown)]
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
          [text('Largest network share among known', 'Доля крупнейшей сети среди известных', 'Частка найбільшої мережі серед відомих'),
            share(largest, known)],
          [text('Networks in sample', 'Сетей в выборке', 'Мереж у вибірці'), count(groups.length) + ' / ' + count(group.total)],
          [success, count(ok) + ' / ' + count(covered) + ' (' + share(ok, covered) + ')']
        ]) + '<p>' + text(
          'Success uses one latest check per address in the largest recorded networks. Unknown networks are excluded.',
          'Доля успеха рассчитана по последней проверке каждого адреса в выборке крупнейших сетей. Адреса с неизвестной сетью исключены.',
          'Частка успіху за останньою перевіркою кожної адреси у вибірці найбільших мереж. Адреси з невідомою мережею виключено.'
        ) + '</p>';
      }
    }
    return '<h2>' + text('Network coverage', 'Охват сетей', 'Охоплення мереж') + '</h2>' + facts(items) + sample;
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
      [text('Intervals with checks', 'Интервалов с проверками', 'Інтервалів із перевірками'),
        count(rows.length) + ' / ' + count(slots)]
    ];
    if (peak > 0) items.push([
      text('Most failures in one interval', 'Максимум сбоев за интервал', 'Найбільше збоїв за інтервал'),
      count(peak) + ' · ' + date(peakStart) + ' UTC'
    ]);
    const period = hourly ? text('1 hour', '1 час', '1 година') : text('24 hours', '24 часа', '24 години');
    return '<h2>' + text('Intervals', 'Интервалы', 'Інтервали') + ' · ' + period + '</h2>' + facts(items) +
      '<p>' + text(
        'Only intervals with recorded checks are shown. Gaps do not imply failures. The earliest interval is shown for a tied peak.',
        'Показаны интервалы с записями. Пропуск не означает сбой. При равном максимуме указан первый интервал.',
        'Наведено інтервали із записами. Пропуск не означає збій. За однакового максимуму вказано перший інтервал.'
      ) + '</p>' + (rows.length ? table([text('Start', 'Начало', 'Початок') + ', UTC', ...headings], rows) : '');
  }

  return `<!doctype html>
<html lang="${language}"><head><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'sha256-4n4EPS6PpPo+pQjjBkjDcKY2JFCMTXmxk049NKoaGMU='; base-uri 'none'; form-action 'none'">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>${title}</title>
<style>
body{margin:0 auto;max-width:56rem;padding:clamp(12px,4vw,36px);background:white;color:#182230;font:15px/1.45 system-ui,sans-serif;font-variant-numeric:tabular-nums}
h1,h2,p{margin:0 0 .45rem}h1{font-size:1.55rem}h2{font-size:1.05rem;margin-top:1.2rem;border-top:1px solid #d0d5dd;padding-top:.7rem}
p{color:#475467;font-size:.88em}table{border-collapse:collapse;width:100%;margin:.5rem 0 .6rem;font-size:.9em}
th,td{text-align:right;border-bottom:1px solid #d0d5dd;padding:.4rem .25rem}
th:first-child{text-align:left}thead{color:#475467}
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
