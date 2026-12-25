// Keep page content as plain text, including titles and the saved address.
(() => {
  const panel = $('page-countries');
  if (!panel) return;
  const label = (key, values) => t('pageCountries.' + key, values);
  const run = $('page-run'), places = $('page-places'), watch = $('page-watch');
  const status = $('page-status'), address = $('page-address');
  const selected = node => [...node.querySelectorAll('input:checked')].map(input => input.value);
  const stamp = at => new Date(at * 1000).toLocaleString(lang);
  const country = code => getCountryName(code) || code;
  const cost = row => row.opened ? row.price || label('noPrice') : '';
  const reason = row => label(row.reason) + (row.status && !row.opened ? ' (' + row.status + ')' : '');
  let busy = false;

  function table(id, columns, rows) {
    const grid = document.createElement('table');
    grid.className = 'matrix-table';
    const head = grid.createTHead().insertRow();
    for (const column of columns) {
      const cell = document.createElement('th');
      cell.textContent = label(column);
      head.append(cell);
    }
    const body = grid.createTBody();
    for (const line of rows) {
      const tr = body.insertRow();
      for (const value of line) tr.insertCell().textContent = value;
    }
    $(id).replaceChildren(grid);
  }

  function show(report, url) {
    const {rows, history = []} = report;
    status.textContent = url + (report.id ? ' · ' + label('saved', {id:report.id}) : '');
    table('page-rows', ['country','result','price','ms','title','language','time'],
      rows.map(row => [country(row.country), reason(row), cost(row), row.ms, row.title, row.language, stamp(row.checked_at)]));
    $('page-csv').hidden = $('page-json').hidden = false;
    $('page-csv').onclick = () => saveAsFallback(new Blob(['\uFEFF', report.csv], {type:'text/csv;charset=utf-8'}), 'countries.csv');
    $('page-json').onclick = () => saveAsFallback(new Blob([JSON.stringify(rows, null, 2)], {type:'application/json'}), 'countries.json');
    if (history.length) {
      table('page-history', ['time','country','result','price','change','delivery'], history.flatMap(sample =>
        sample.rows.map(row => [stamp(row.checked_at), country(row.country), reason(row), cost(row),
          sample.changes.includes(row.country) ? label('changed') : '', sample.failed.join(', ')])));
    }
  }

  function watches(items) {
    const box = $('page-watches');
    box.replaceChildren();
    for (const item of items) {
      const line = document.createElement('div');
      line.className = 'button-row';
      const name = document.createElement('span');
      name.textContent = '#' + item.id + ' ' + item.url + ' · ' + label('next', {time:stamp(item.due)});
      line.append(name);
      for (const action of ['history','stop']) {
        const button = document.createElement('button');
        button.type = 'button';
        button.className = 'button light';
        button.textContent = label(action);
        button.onclick = () => {
          if (action === 'stop' && !confirm(label('remove'))) return;
          request({action, id:item.id}, item.url);
        };
        line.append(button);
      }
      box.append(line);
    }
  }

  function available(data) {
    places.replaceChildren();
    for (const code of data.countries) {
      const choice = document.createElement('label'), input = document.createElement('input');
      choice.className = 'check-label';
      input.type = 'checkbox';
      input.value = code;
      input.checked = data.defaults.includes(code);
      choice.append(input, country(code));
      places.append(choice);
    }
    if (!data.countries.length) status.textContent = label('none');
  }

  async function request(body, url) {
    if (busy) return;
    busy = true;
    run.disabled = $('page-refresh').disabled = true;
    $('page-csv').hidden = $('page-json').hidden = true;
    $('page-rows').replaceChildren();
    $('page-history').replaceChildren();
    status.textContent = label('working');
    try {
      const result = await api('/api/page-from-countries', body, {timeoutMs:75000});
      status.textContent = '';
      if (result.countries) available(result);
      if (result.watches) watches(result.watches);
      if (result.rows) show(result, url);
      if (result.id) watch.checked = false;
      $('page-channels').hidden = !watch.checked;
    } catch (error) {
      status.textContent = label(['busy','watch_limit','invalid_page'].includes(error.code) ? error.code : 'unavailable');
    } finally {
      busy = false;
      $('page-refresh').disabled = false;
      run.disabled = !places.childElementCount;
    }
  }

  watch.onchange = () => { $('page-channels').hidden = !watch.checked; };
  run.onclick = () => {
    if (!address.reportValidity()) return;
    const countries = selected(places);
    if (!countries.length || countries.length > 20) {
      status.textContent = label('choose');
      return;
    }
    const url = address.value.trim();
    const body = {action:watch.checked ? 'watch' : 'check', url, countries};
    if (watch.checked) body.channels = selected($('page-channels'));
    request(body, url);
  };
  address.onkeydown = event => { if (event.key === 'Enter') run.click(); };
  $('page-refresh').onclick = () => request({action:'list'});
  panel.addEventListener('toggle', () => { if (panel.open) request({action:'list'}); });
})();
