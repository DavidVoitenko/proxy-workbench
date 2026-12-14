'use strict';

// Documentation networks (RFC 5737). A number is a successful latency in ms.
const times = ['09:00', '09:15', '09:30', '09:45', '10:00'];
const samples = [
  ['office', '192.0.2.11:8080', 'HTTP', [98, 91, 94, 88, 85]],
  ['office', '192.0.2.24:1080', 'SOCKS5', [151, 'timeout', 146, 132, 170]],
  ['office', '192.0.2.83:3128', 'HTTP', [182, 191, 320, 458, 'timeout']],
  ['office', '192.0.2.95:1080', 'SOCKS4', ['refused', 'refused', 231, 210, 205]],
  ['lab', '198.51.100.14:1080', 'SOCKS5', [83, 91, 75, 'timeout', 64]],
  ['lab', '198.51.100.17:8080', 'HTTP', [114, 'refused', 133, 201, 'refused']],
  ['lab', '198.51.100.53:3128', 'HTTP', [248, 255, 242, 240, 240]],
  ['lab', '198.51.100.77:1080', 'SOCKS5', ['timeout', 405, 'timeout', 'timeout', 'timeout']],
  ['backup', '203.0.113.8:8080', 'HTTP', [176, 154, 140, 136, 122]],
  ['backup', '203.0.113.26:1080', 'SOCKS4', ['refused', 460, 412, 'refused', 375]],
  ['backup', '203.0.113.39:3128', 'HTTP', [304, 343, 415, 'status', 'status']],
  ['backup', '203.0.113.49:1080', 'SOCKS5', [132, 140, 138, 155, 149]]
];

const passed = value => typeof value === 'number';
const results = samples.map(([collection, address, protocol, history]) => ({
  collection, address, protocol, history,
  latest: history[history.length - 1],
  passes: history.filter(passed).length
}));

function change(row, baseline) {
  const before = row.history[baseline];
  if (!passed(row.latest)) return passed(before) ? 'lost' : 'stillFailed';
  return passed(before) ? row.latest - before : 'recovered';
}

function selectResults(collection, status, search, sort, baseline) {
  const query = search.trim().toLowerCase();
  const matches = results.filter(row => {
    if (collection !== 'all' && row.collection !== collection) return false;
    if (!row.address.includes(query) && !row.protocol.toLowerCase().includes(query)) return false;
    if (status === 'all') return true;
    if (status === 'passed') return passed(row.latest);
    if (status === 'failed') return !passed(row.latest);
    return change(row, baseline) === status;
  });
  return matches.sort((a, b) => {
    if (sort === 'address') return a.address.localeCompare(b.address, 'en', {numeric: true});
    if (sort === 'reliable' && a.passes !== b.passes) return b.passes - a.passes;
    if (!passed(a.latest) || !passed(b.latest)) return Number(passed(b.latest)) - Number(passed(a.latest));
    return sort === 'slow' ? b.latest - a.latest : a.latest - b.latest;
  });
}

function summarize(rows, baseline) {
  const latencies = rows.map(row => row.latest).filter(passed).sort((a, b) => a - b);
  const mid = Math.floor(latencies.length / 2);
  const median = latencies.length % 2 ? latencies[mid] :
    latencies.length ? (latencies[mid - 1] + latencies[mid]) / 2 : null;
  return {
    total: rows.length, passed: latencies.length, failed: rows.length - latencies.length, median,
    recovered: rows.filter(row => change(row, baseline) === 'recovered').length,
    lost: rows.filter(row => change(row, baseline) === 'lost').length
  };
}

const labels = {
  title: ['Results demo', 'Демо результатов'],
  ms: ['ms', 'мс'],
  since: ['Since', 'С'],
  lost: ['New failures', 'Перестали работать'],
  recovered: ['Recovered', 'Восстановились'],
  stillFailed: ['Failed both times', 'Два сбоя'],
  timeout: ['Timeout', 'Тайм-аут'],
  refused: ['Connection refused', 'Отказ в соединении'],
  status: ['HTTP 503', 'HTTP 503'],
  history: ['Check history', 'История проверок'],
  down: ['New failure', 'Перестал работать'],
  back: ['Recovered', 'Восстановился']
};

const byId = id => document.getElementById(id);
const language = byId('language');
const filters = ['collection', 'status', 'search', 'sort', 'baseline'].map(byId);
const staticText = Array.from(document.querySelectorAll('[data-ru]'), node => [node, node.textContent]);
const t = key => labels[key][language.value === 'ru' ? 1 : 0];
const latency = value => value.toLocaleString(language.value) + ' ' + t('ms');

function element(tag, text, className) {
  const node = document.createElement(tag);
  node.textContent = text;
  if (className) node.className = className;
  return node;
}

function historyRow(row) {
  const detail = document.createElement('tr');
  detail.hidden = true;
  detail.id = 'history-' + results.indexOf(row);
  const cell = detail.insertCell();
  cell.colSpan = 4;
  const list = document.createElement('ol');
  list.className = 'history';
  list.setAttribute('aria-label', t('history') + ' · ' + row.address);
  row.history.forEach((value, i) => {
    const item = document.createElement('li');
    item.append(element('strong', times[i]), element('span', passed(value) ? latency(value) : t(value),
      passed(value) ? 'pass' : 'failure'));
    list.append(item);
  });
  cell.append(list);
  return detail;
}

function renderRow(row, baseline) {
  const line = document.createElement('tr');
  const details = historyRow(row);
  const button = element('button', row.address, 'address');
  button.setAttribute('aria-expanded', 'false');
  button.setAttribute('aria-controls', details.id);
  button.setAttribute('aria-label', row.address + ' · ' + t('history'));
  button.addEventListener('click', () => {
    details.hidden = !details.hidden;
    button.setAttribute('aria-expanded', String(!details.hidden));
  });
  const collection = byId('collection').querySelector('[value="' + row.collection + '"]').textContent;
  const heading = document.createElement('th');
  heading.scope = 'row';
  heading.append(button, element('small', row.protocol + ' · ' + collection));
  line.append(heading);
  const ok = passed(row.latest);
  line.append(element('td', ok ? latency(row.latest) : t(row.latest), ok ? 'pass' : 'failure'));
  const delta = change(row, baseline);
  const difference = typeof delta === 'number' ? (delta > 0 ? '+' : '') + latency(delta)
    : t(delta === 'lost' ? 'down' : delta === 'recovered' ? 'back' : delta);
  line.append(element('td', difference), element('td', row.passes + ' / ' + times.length));
  const headers = byId('results').tHead.rows[0].cells;
  for (let i = 1; i < line.cells.length; i++) line.cells[i].dataset.label = headers[i].textContent;
  byId('rows').append(line, details);
}

function render() {
  const [collection, status, search, sort, time] = filters.map(field => field.value);
  const baseline = times.indexOf(time);
  const rows = selectResults(collection, status, search, sort, baseline);
  const summary = summarize(rows, baseline);
  for (const id of ['total', 'passed', 'failed']) byId(id).textContent = summary[id];
  byId('median').textContent = summary.median === null ? '—' : latency(summary.median);
  byId('changes').textContent = t('recovered') + ' ' + summary.recovered + ' · ' + t('lost') + ' ' + summary.lost;
  byId('difference').textContent = t('since') + ' ' + time;
  byId('empty').hidden = rows.length > 0;
  byId('results').hidden = rows.length === 0;
  byId('rows').replaceChildren();
  rows.forEach(row => renderRow(row, baseline));
}

function translate() {
  document.documentElement.lang = language.value;
  document.title = t('title') + ' · Proxy Workbench';
  for (const [node, english] of staticText) {
    node.textContent = language.value === 'ru' ? node.dataset.ru : english;
  }
  render();
}

for (const field of filters) field.addEventListener(field.id === 'search' ? 'input' : 'change', render);
byId('reset').addEventListener('click', () => {
  for (const field of filters) {
    if (field.id === 'search') field.value = '';
    else field.selectedIndex = 0;
  }
  render();
});
language.addEventListener('change', translate);
const requested = new URLSearchParams(location.search).get('lang');
language.value = (requested || navigator.language).toLowerCase().startsWith('ru') ? 'ru' : 'en';
translate();
