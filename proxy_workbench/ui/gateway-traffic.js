(() => {
  'use strict';
  const root = document.getElementById('gateway-traffic');
  if (!root) return;

  const tr = (en, ru) => lang === 'ru' ? ru : en;
  const requests = () => tr('Requests', 'Запросы');
  const errors = () => tr('Errors', 'Ошибки');
  const sent = () => tr('Sent', 'Отправлено');
  const received = () => tr('Received', 'Получено');
  const hour = () => tr('Last hour', 'За час');
  const day = () => tr('Last 24 hours', 'За сутки');
  const count = value => Number.isSafeInteger(value) && value >= 0 ? value : 0;
  const traffic = row => count(row.bytes_up) + count(row.bytes_down);

  function node(tag, className, ...children) {
    const element = document.createElement(tag);
    if (className) element.className = className;
    element.append(...children);
    return element;
  }
  function button(title, action) {
    const control = node('button', 'button light chip', title);
    control.type = 'button';
    control.addEventListener('click', action);
    return control;
  }
  function bytes(value) {
    const number = node('span', '', humanBytes(count(value)));
    number.title = fmt(count(value)) + tr(' bytes', ' байт');
    return number;
  }
  function totals(series) {
    const result = {requests:0, errors:0, bytes_up:0, bytes_down:0};
    for (const row of series) {
      result.requests += count(row.requests);
      result.errors += count(row.errors);
      result.bytes_up += count(row.bytes_up);
      result.bytes_down += count(row.bytes_down);
    }
    return result;
  }
  function summary(title, row) {
    const counter = (name, value) => node('span', 'imp-counter', name, node('b', '', value));
    return node('div', 'imp-counters', node('strong', '', title),
      counter(requests(), fmt(count(row.requests))), counter(errors(), fmt(count(row.errors))),
      counter(sent(), bytes(row.bytes_up)), counter(received(), bytes(row.bytes_down)),
      counter(tr('Total traffic', 'Всего трафика'), bytes(traffic(row))));
  }
  function table(titles, rows) {
    const line = (tag, cells) => node('tr', '', ...cells.map(value => node(tag, '', value)));
    return node('div', 'table-wrap', node('table', 'imp-table',
      node('thead', '', line('th', titles)), node('tbody', '', ...rows.map(row => line('td', row)))));
  }

  // At most one page of endpoints or completed requests is mounted at a time.
  function paged(titles, rows, cells) {
    if (!rows.length) return node('p', 'hint', tr('No entries yet.', 'Записей пока нет.'));
    const pageSize = 20;
    let offset = 0;
    const body = node('div', ''), range = node('span', 'page-badge');
    const previous = button(tr('Previous', 'Назад'), () => show(offset - pageSize));
    const next = button(tr('Next', 'Далее'), () => show(offset + pageSize));
    function show(start) {
      offset = start;
      const end = Math.min(rows.length, start + pageSize);
      body.replaceChildren(table(titles, rows.slice(start, end).map(cells)));
      range.textContent = fmt(start + 1) + '–' + fmt(end) + ' / ' + fmt(rows.length);
      previous.disabled = !start;
      next.disabled = end === rows.length;
    }
    show(0);
    return node('div', '', node('div', 'imp-counters', previous, range, next), body);
  }

  function chooser(title, choices, build) {
    const select = node('select', ''), content = node('div', '');
    for (const [value, text] of choices) select.append(new Option(text, value));
    const update = () => content.replaceChildren(build(select.value));
    select.addEventListener('change', update);
    update();
    return node('div', '', node('label', '', node('span', '', title), select), content);
  }

  function intervals(snapshot) {
    return chooser(tr('Period', 'Период'), [['hour', hour() + tr(' · minutes', ' · по минутам')],
      ['day', day() + tr(' · hours', ' · по часам')]], period => {
      const series = snapshot[period];
      // A long tunnel can start in one bucket and fail in a later bucket.
      const peak = Math.max(1, ...series.map(row => Math.max(count(row.requests), count(row.errors))));
      const time = new Intl.DateTimeFormat(lang, {hour:'2-digit', minute:'2-digit'});
      function bar(value, title) {
        const meter = node('progress', '');
        meter.max = peak;
        meter.value = count(value);
        meter.setAttribute('aria-label', title);
        return node('span', '', meter, ' ', fmt(count(value)));
      }
      return table([tr('Local time', 'Местное время'), requests(), errors(), sent(), received()],
        series.slice().reverse().map(row => {
          const stamp = time.format(row.at * 1000);
          return [stamp, bar(row.requests, requests() + ' · ' + stamp), bar(row.errors, errors() + ' · ' + stamp),
            bytes(row.bytes_up), bytes(row.bytes_down)];
        }));
    });
  }

  function ranked(rows) {
    const attempts = tr('Attempts', 'Попытки');
    const volume = tr('Traffic', 'Трафик');
    const address = value => {
      if (value === 'other') return tr('Other proxies', 'Остальные прокси');
      return typeof value === 'string' && value.length <= 320 &&
        /^(?:https?|socks4a?|socks5h?):\/\/(?:[a-z0-9._-]+|\[[a-f0-9:.]+\]):\d{1,5}$/i.test(value) ? value : '—';
    };
    return node('div', '', node('p', 'hint', tr(
      'Since startup. Each connection attempt counts separately. One client request may use several attempts.',
      'С запуска шлюза. Каждая попытка соединения учитывается отдельно. На один запрос может приходиться несколько попыток.')),
    chooser(tr('Highest first', 'Сначала наибольшие значения'),
      [['errors', errors()], ['requests', attempts], ['traffic', volume]], field => {
        const score = row => field === 'traffic' ? traffic(row) : count(row[field]);
        const sorted = rows.slice().sort((a, b) => score(b) - score(a) || count(b.requests) - count(a.requests));
        return paged([tr('Proxy', 'Прокси'), attempts, errors(), sent(), received(), volume], sorted,
          row => [address(row.proxy), fmt(count(row.requests)), fmt(count(row.errors)),
            bytes(row.bytes_up), bytes(row.bytes_down), bytes(traffic(row))]);
      }));
  }

  function history(rows) {
    const time = new Intl.DateTimeFormat(lang, {month:'short', day:'numeric', hour:'2-digit', minute:'2-digit', second:'2-digit'});
    const kinds = {forward:'HTTP', tunnel:tr('Tunnel', 'Туннель')};
    const outcomes = {ok:tr('Completed', 'Завершён'), stopped:tr('Stopped', 'Остановлен'),
      empty:tr('Empty', 'Нет данных'), error:tr('Error', 'Ошибка')};
    const known = (labels, key) => Object.hasOwn(labels, key) ? labels[key] : '—';
    return paged([tr('Completed at', 'Время завершения'), tr('Type', 'Тип'), tr('Outcome', 'Итог'), sent(), received()],
      rows.slice(0, 200), row => [time.format(row.at * 1000), known(kinds, row.kind), known(outcomes, row.outcome),
        bytes(row.bytes_up), bytes(row.bytes_down)]);
  }

  function section(snapshot, personal) {
    const title = personal ? tr('Private gateway', 'Личный шлюз') : tr('Pool gateway', 'Шлюз общего пула');
    const actions = node('div', 'imp-counters'), detail = node('div', '');
    let expanded;
    function option(title, build) {
      const toggle = button(title, () => {
        detail.replaceChildren();
        const close = expanded === toggle;
        expanded?.setAttribute('aria-expanded', 'false');
        expanded = close ? null : toggle;
        if (expanded) {
          toggle.setAttribute('aria-expanded', 'true');
          detail.append(build());
        }
      });
      toggle.setAttribute('aria-expanded', 'false');
      actions.append(toggle);
    }
    option(tr('Requests and errors', 'Запросы и ошибки'), () => intervals(snapshot));
    if (!personal) option(tr('Top proxies', 'Топ прокси'), () => ranked(snapshot.proxies));
    option(tr('Recent requests', 'Последние запросы'), () => history(snapshot.recent));
    return node('section', 'imp-summary', node('h3', '', title),
      summary(hour(), totals(snapshot.hour)), summary(day(), totals(snapshot.day)),
      summary(tr('Since startup', 'С запуска'), snapshot.total), actions, detail);
  }

  let sequence = 0, pending = false, snapshot = null, failed = false, updated;
  const visible = () => currentTab === 'gateway' && !document.hidden;
  function render() {
    if (!visible()) return;
    const refresh = button(tr('Refresh', 'Обновить'), load);
    refresh.disabled = pending;
    const status = node('p', 'hint');
    status.setAttribute('role', 'status');
    root.replaceChildren(node('div', 'card-title', node('h2', '', tr('Gateway traffic', 'Трафик шлюза')), refresh), status);
    if (pending) status.textContent = tr('Loading…', 'Загрузка…');
    else if (failed) status.textContent = tr('Could not load gateway statistics.', 'Не удалось получить статистику шлюза.');
    else if (!snapshot?.pool && !snapshot?.private) status.textContent = tr('Both gateways are off.', 'Оба шлюза выключены.');
    else {
      status.textContent = tr('Updated ', 'Обновлено ') + updated.toLocaleTimeString(lang) + tr(
        ' · Up to 200 recent requests without destination addresses. Counters reset on restart.',
        ' · До 200 последних запросов без адресов назначения. При перезапуске шлюза счётчики обнуляются.');
      if (snapshot.pool) root.append(section(snapshot.pool, false));
      if (snapshot.private) root.append(section(snapshot.private, true));
    }
  }

  // Read once per visit or explicit refresh. An inactive tab retains no data.
  async function load() {
    if (!visible() || pending) return;
    const id = ++sequence;
    pending = true;
    failed = false;
    snapshot = null;
    render();
    try {
      const data = await api('/api/gateway/traffic');
      if (sequence !== id || !visible()) return;
      snapshot = data;
      updated = new Date();
    } catch {
      if (sequence === id) failed = true;
    } finally {
      if (sequence === id) {
        pending = false;
        render();
      }
    }
  }
  function clear() {
    ++sequence;
    snapshot = null;
    pending = false;
    root.replaceChildren();
  }
  const follow = () => visible() ? load() : clear();
  document.addEventListener('pwb:tab', follow);
  document.addEventListener('visibilitychange', follow);
  document.addEventListener('pwb:language', render);
  window.addEventListener('pagehide', clear);
  follow();
})();
