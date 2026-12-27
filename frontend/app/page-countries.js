// Keep page content as plain text, including titles and the saved address.
(() => {
  const panel = $('page-countries');
  if (!panel) return;
  const label = (key, values) => t('pageCountries.' + key, values);
  const run = $('page-run'), places = $('page-places'), watch = $('page-watch');
  const status = $('page-status'), address = $('page-address');
  const selected = node => [...node.querySelectorAll('input:checked')].map(input => input.value);
  const stamp = (at, options) => new Date(at * 1000).toLocaleString(lang, options);
  const country = code => getCountryName(code) || code;
  const channel = name => name === 'desktop' ? label('desktop') : name === 'webhook' ? 'Webhook' : 'Telegram';
  const messages = ['busy', 'watch_limit', 'invalid_page', 'lookup'];
  let busy = false, known = {};

  function language(code) {
    try { return new Intl.DisplayNames([lang], {type: 'language'}).of(code); } catch { return code; }
  }

  // A cell is a word and, if there is more to say, a small line below it.
  const place = row => {
    const name = document.createElement('span'), flag = document.createElement('span');
    name.className = 'page-place-name';
    flag.innerHTML = getCountryFlag(row.country);
    name.append(flag.firstChild, country(row.country));
    return [name];
  };
  const outcome = row => {
    const word = document.createElement('span');
    word.className = 'page-outcome' + (row.opened ? ' is-open' : '');
    word.textContent = label(row.reason) + (row.status >= 400 ? ' (' + row.status + ')' : '');
    return [word, row.attempts ? t('unit.ms', {value: row.ms}) : ''];
  };
  const cost = row => {
    if (!row.opened) return [''];
    if (!row.price) return ['', label(row.price_note === 'several' ? 'several' : 'noPrice')];
    const price = document.createElement('b');
    price.textContent = row.price;
    return [price, row.price_note === 'text' ? label('fromText') : ''];
  };

  function table(id, columns, rows) {
    const grid = document.createElement('table');
    const head = grid.createTHead().insertRow();
    for (const column of columns) {
      const cell = document.createElement('th');
      cell.scope = 'col';
      cell.textContent = label(column);
      head.append(cell);
    }
    const body = grid.createTBody();
    for (const line of rows) {
      const tr = body.insertRow();
      line.forEach(([word, more], index) => {
        const cell = tr.insertCell();
        cell.dataset.column = columns[index];
        cell.append(word);
        if (more) {
          const small = document.createElement('small');
          small.textContent = more;
          cell.append(small);
        }
      });
    }
    $(id).replaceChildren(grid);
  }

  function show(report, url) {
    const {rows, history = []} = report;
    status.textContent = url + (report.id ? ' · ' + label('saved', {id: report.id}) : '');
    table('page-rows', ['country', 'result', 'price', 'title', 'time'], rows.map(row =>
      [place(row), outcome(row), cost(row), [row.title, row.language && language(row.language)],
        [stamp(row.checked_at, {hour: '2-digit', minute: '2-digit'})]]));
    $('page-save').hidden = false;
    $('page-csv').onclick = () => saveAsFallback(new Blob(['\uFEFF', report.csv], {type: 'text/csv;charset=utf-8'}), 'countries.csv');
    $('page-json').onclick = () => saveAsFallback(new Blob([JSON.stringify(rows, null, 2)], {type: 'application/json'}), 'countries.json');
    $('page-past').hidden = !history.length;
    if (history.length) {
      table('page-history', ['time', 'country', 'result', 'price', 'change'], history.flatMap(sample => sample.rows.map(row => {
        const changed = sample.changes.includes(row.country);
        return [[stamp(row.checked_at, {dateStyle: 'short', timeStyle: 'short'})], place(row), outcome(row), cost(row),
          [changed ? label('changed') : '', changed && sample.failed.length ? label('delivery', {channels: sample.failed.map(channel).join(', ')}) : '']];
      })));
    }
  }

  function watches(items) {
    $('page-watched').hidden = !items.length;
    $('page-watches').replaceChildren(...items.map(item => {
      const line = document.createElement('div'), words = document.createElement('div');
      const name = document.createElement('b'), next = document.createElement('small');
      line.className = 'page-watch-line';
      name.textContent = '#' + item.id + ' ' + item.url;
      next.textContent = item.waiting ? label('waiting') : label('next', {time: stamp(item.due, {dateStyle: 'short', timeStyle: 'short'})});
      next.classList.toggle('is-waiting', item.waiting);
      words.append(name, next);
      line.append(words);
      for (const action of ['history', 'stop']) {
        const button = document.createElement('button');
        button.type = 'button';
        button.className = 'button light';
        button.textContent = label(action);
        button.onclick = () => {
          if (action === 'stop' && !confirm(label('remove'))) return;
          request({action, id: item.id}, item.url);
        };
        line.append(button);
      }
      return line;
    }));
  }

  function available(data) {
    // What the person has chosen stays when the list is read again.
    const chosen = selected(places), marked = data.countries.some(code => chosen.includes(code)) ? chosen : data.defaults;
    places.replaceChildren(...data.countries.map(code => {
      const choice = document.createElement('label'), input = document.createElement('input');
      input.type = 'checkbox';
      input.value = code;
      input.checked = marked.includes(code);
      choice.append(input, ...place({country: code}));
      return choice;
    }));
    if (!data.countries.length) status.textContent = label('none');
  }

  function draw(result, url) {
    if (result.countries) available(result);
    if (result.watches) watches(result.watches);
    if (result.rows) show(result, url);
  }

  async function request(body, url) {
    if (busy) return;
    busy = true;
    run.disabled = $('page-refresh').disabled = true;
    for (const id of ['page-save', 'page-past']) $(id).hidden = true;
    $('page-rows').replaceChildren();
    $('page-history').replaceChildren();
    status.textContent = label(['check', 'watch'].includes(body.action) ? 'opening' : 'working');
    try {
      const result = await api('/api/page-from-countries', body, {timeoutMs: 75000});
      status.textContent = '';
      const {countries, defaults} = known;
      known = {countries, defaults, watches: known.watches, ...result, url};
      draw(result, url);
      if (result.id) watch.checked = false;
      $('page-channels').hidden = !watch.checked;
    } catch (error) {
      status.textContent = label(messages.includes(error.code) ? error.code : 'unavailable');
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
    const body = {action: watch.checked ? 'watch' : 'check', url, countries};
    if (watch.checked) body.channels = selected($('page-channels'));
    request(body, url);
  };
  address.onkeydown = event => { if (event.key === 'Enter' && !run.disabled) run.click(); };
  $('page-refresh').onclick = () => request({action: 'list'});
  panel.addEventListener('toggle', () => { if (panel.open) request({action: 'list'}); });
  // Names of countries, times and answers are written here, so another language needs them once more.
  document.addEventListener('pwb:language', () => { if (!busy) draw(known, known.url); });
})();
