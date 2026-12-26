// Keep page content as plain text, including titles and the saved address.
(() => {
  const panel = $('page-countries');
  if (!panel) return;
  const label = (key, values) => t('pageCountries.' + key, values);
  const ext = (key, values) => t('pageCountries.ext.' + key, values);
  const run = $('page-run'), places = $('page-places'), watch = $('page-watch');
  const status = $('page-status'), address = $('page-address');
  const withViews = $('page-with-views'), withSpeed = $('page-with-speed');
  const searchBox = $('page-search-box'), searchQuery = $('page-search-query');
  const searchEngine = $('page-search-engine'), searchUrl = $('page-search-url');
  const summaryBox = $('page-summary');
  const ownerRun = $('page-owner-run'), ownerDirect = $('page-owner-direct');
  const ownerStatus = $('page-owner-status'), ownerSummary = $('page-owner-summary');
  const blRun = $('page-bl-run'), blIp = $('page-bl-ip'), blStatus = $('page-bl-status'), blResult = $('page-bl-result');
  const selected = node => [...node.querySelectorAll('input:checked')].map(input => input.value);
  const stamp = (at, options) => new Date(at * 1000).toLocaleString(lang, options);
  const country = code => getCountryName(code) || code;
  const channel = name => name === 'desktop' ? label('desktop') : name === 'webhook' ? 'Webhook' : 'Telegram';
  const messages = ['busy', 'watch_limit', 'invalid_page', 'lookup'];
  let busy = false, known = {}, lastOwner = null, lastBlacklist = null;

  function language(code) {
    try { return new Intl.DisplayNames([lang], {type: 'language'}).of(code); } catch { return code; }
  }

  function badge(text, cls) {
    const node = document.createElement('span');
    node.className = 'page-badge ' + cls;
    node.textContent = text;
    return node;
  }

  function reasonText(code) {
    if (code === 'robots') return ext('reasonRobots');
    if (code === 'robots_unavailable') return ext('reasonRobotsUnavailable');
    if (code === 'rate_limited') return ext('reasonRateLimited');
    return label(code);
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
    const wrap = document.createElement('span');
    const word = document.createElement('span');
    word.className = 'page-outcome' + (row.opened ? ' is-open' : '');
    word.textContent = reasonText(row.reason) + (row.status >= 400 ? ' (' + row.status + ')' : '');
    wrap.append(word);
    if (row.human_check) {
      const vendor = row.challenge_vendor ? ' · ' + row.challenge_vendor : '';
      wrap.append(document.createTextNode(' '), badge(ext('humanBadge') + vendor, 'page-badge-human'));
    }
    return [wrap, row.attempts ? t('unit.ms', {value: row.ms}) : ''];
  };
  const cost = row => {
    if (!row.opened) return [''];
    if (!row.price) return ['', label(row.price_note === 'several' ? 'several' : 'noPrice')];
    const price = document.createElement('b');
    price.textContent = row.price;
    return [price, row.price_note === 'text' ? label('fromText') : ''];
  };
  const speedCell = row => {
    if (row.site_ms == null && row.total_ms == null) return [''];
    const main = row.site_ms != null ? t('unit.ms', {value: row.site_ms}) : '—';
    const note = row.proxy_ms != null
      ? ext('speedBreak', {total: row.total_ms ?? '—', proxy: row.proxy_ms})
      : ext('speedNoControl');
    const suffix = row.speed_note === 'proxy_dominated' ? ' · ' + ext('speedProxyDominated') : '';
    return [main, note + suffix];
  };
  const adsCell = row => {
    if (!row.opened) return [''];
    const count = row.ad_count || 0;
    const head = count ? ext('adsCount', {count}) : ext('adsNone');
    const sample = Array.isArray(row.ad_samples) && row.ad_samples.length ? row.ad_samples[0] : '';
    return [head, sample];
  };
  const searchCell = row => {
    const s = row.search;
    if (!s) return [''];
    const wrap = document.createElement('span');
    if (s.human_check) {
      const vendor = s.challenge_vendor ? ' · ' + s.challenge_vendor : '';
      wrap.append(badge(ext('humanBadge') + vendor, 'page-badge-human'));
      return [wrap, ''];
    }
    if (!s.opened) return [reasonText(s.reason), ''];
    const rank = s.target_rank ? ext('searchRank', {rank: s.target_rank}) : ext('searchResults', {count: (s.results || []).length});
    wrap.textContent = rank;
    const extra = [];
    if (s.ads && s.ads.length) extra.push(ext('adsCount', {count: s.ads.length}));
    if (s.results && s.results.length) extra.push(s.results[0].host);
    return [wrap, extra.join(' · ')];
  };

  function table(id, columns, rows, headingFn = label) {
    const grid = document.createElement('table');
    const head = grid.createTHead().insertRow();
    for (const column of columns) {
      const cell = document.createElement('th');
      cell.scope = 'col';
      cell.textContent = headingFn(column);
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

  function colLabel(key) {
    if (key === 'speed') return ext('colSpeed');
    if (key === 'ads') return ext('colAds');
    if (key === 'search') return ext('colSearch');
    if (key === 'verdict') return ext('colVerdict');
    if (key === 'probes') return ext('colProbes');
    return label(key);
  }

  function showSummary(summary) {
    if (!summary) {
      summaryBox.hidden = true;
      summaryBox.replaceChildren();
      return;
    }
    const parts = [];
    if (summary.human_check_countries && summary.human_check_countries.length) {
      parts.push(ext('sumHuman', {countries: summary.human_check_countries.map(country).join(', ')}));
    }
    if (summary.search_human_check_countries && summary.search_human_check_countries.length) {
      parts.push(ext('sumSearchHuman', {countries: summary.search_human_check_countries.map(country).join(', ')}));
    }
    if (summary.ads_differ) parts.push(ext('sumAdsDiffer'));
    if (summary.robots_blocked && summary.robots_blocked.length) {
      parts.push(ext('sumRobots', {countries: summary.robots_blocked.map(country).join(', ')}));
    }
    if (!parts.length) parts.push(ext('sumOk', {opened: summary.opened_count, total: summary.countries_total}));
    summaryBox.replaceChildren(...parts.map(line => {
      const item = document.createElement('div');
      item.textContent = line;
      return item;
    }));
    summaryBox.hidden = false;
  }

  function show(report, url) {
    const {rows, history = []} = report;
    const isExtended = rows.some(row => 'ad_count' in row || 'site_ms' in row || 'search' in row);
    const hasSpeed = rows.some(row => 'site_ms' in row);
    const hasAds = rows.some(row => 'ad_count' in row);
    const hasSearch = rows.some(row => row.search);
    status.textContent = url + (report.id ? ' · ' + label('saved', {id: report.id}) : '');
    showSummary(isExtended ? report.summary : null);
    const columns = ['country', 'result'];
    if (hasSpeed) columns.push('speed');
    if (hasAds) columns.push('ads');
    if (hasSearch) columns.push('search');
    columns.push('price', 'title', 'time');
    table('page-rows', columns, rows.map(row => {
      const line = [place(row), outcome(row)];
      if (hasSpeed) line.push(speedCell(row));
      if (hasAds) line.push(adsCell(row));
      if (hasSearch) line.push(searchCell(row));
      line.push(cost(row), [row.title || row.snippet || '', row.language && language(row.language)],
        [stamp(row.checked_at, {hour: '2-digit', minute: '2-digit'})]);
      return line;
    }), colLabel);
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

  function ownerBadgeClass(verdict) {
    if (verdict === 'open' || verdict === 'ok') return 'page-badge-ok';
    if (verdict === 'challenge_loop' || verdict === 'blocked' || verdict === 'loop') return 'page-badge-bad';
    if (verdict === 'challenge_once' || verdict === 'rate_limited' || verdict === 'partial' || verdict === 'robots') return 'page-badge-warn';
    return 'page-badge-human';
  }

  function drawOwner(report) {
    if (!report) return;
    ownerStatus.textContent = report.url || '';
    const head = document.createElement('div');
    head.append(badge(ext('ownerVerdict.' + report.verdict), ownerBadgeClass(report.verdict)));
    const lines = [head];
    if (report.direct) {
      const d = document.createElement('div');
      d.textContent = ext('ownerDirectRow', {
        result: ext('ownerRow.' + report.direct.verdict),
        ms: report.direct.ms,
      });
      lines.push(d);
    }
    for (const code of report.advice || []) {
      const a = document.createElement('div');
      a.textContent = ext('ownerAdvice.' + code);
      lines.push(a);
    }
    ownerSummary.replaceChildren(...lines);
    ownerSummary.hidden = false;
    table('page-owner-rows', ['country', 'verdict', 'probes', 'title', 'time'], (report.rows || []).map(row => {
      const wrap = document.createElement('span');
      wrap.append(badge(ext('ownerRow.' + row.verdict), ownerBadgeClass(row.verdict)));
      if (row.challenge_vendor) wrap.append(document.createTextNode(' ' + row.challenge_vendor));
      const detail = row.status >= 400 ? String(row.status) : (row.verdict === 'unreachable' ? reasonText(row.reason) : '');
      return [place(row), [wrap, detail], [String(row.probes || 0)], [row.title || ''],
        [stamp(row.checked_at, {hour: '2-digit', minute: '2-digit'})]];
    }), colLabel);
    $('page-owner-save').hidden = false;
    $('page-owner-csv').onclick = () => saveAsFallback(new Blob(['\uFEFF', report.csv], {type: 'text/csv;charset=utf-8'}), 'owner-vpn.csv');
    $('page-owner-json').onclick = () => saveAsFallback(new Blob([JSON.stringify(report, null, 2)], {type: 'application/json'}), 'owner-vpn.json');
  }

  function drawBlacklist(report) {
    if (!report) return;
    if (report.status === 'ip_unavailable') {
      blStatus.textContent = ext('blNoIp');
      blResult.hidden = true;
      return;
    }
    blStatus.textContent = report.ip + (report.network ? ' · ' + report.network : '') + (report.asn ? ' (AS' + report.asn + ')' : '');
    const wrap = document.createElement('div');
    const summaryLine = document.createElement('div');
    summaryLine.className = 'page-summary';
    const cls = report.verdict === 'clean' ? 'page-badge-ok' : report.verdict === 'listed' ? 'page-badge-bad' : 'page-badge-warn';
    summaryLine.append(badge(ext('blVerdict.' + report.verdict), cls));
    if (report.tor_exit) summaryLine.append(document.createTextNode(' '), badge(ext('blTorExit'), 'page-badge-warn'));
    if (report.ipv6_limited) {
      const note = document.createElement('div');
      note.textContent = ext('blIpv6Limited');
      summaryLine.append(note);
    }
    wrap.append(summaryLine);

    const list = document.createElement('div');
    list.className = 'page-bl-zones';
    for (const row of report.zones || []) {
      const item = document.createElement('div');
      item.className = 'page-bl-zone';
      const head = document.createElement('div');
      head.className = 'page-bl-zone-head';
      const name = document.createElement('b');
      name.textContent = row.label + ' (' + row.zone + ')';
      const stCls = row.status === 'clear' ? 'page-badge-ok' : row.status === 'listed' ? 'page-badge-bad' : 'page-badge-warn';
      const stText = row.code === 'pbl' ? ext('blStatus.policy_pbl') : ext('blStatus.' + row.status);
      head.append(name, badge(stText, stCls));
      const meaning = document.createElement('small');
      meaning.textContent = ext('blMeaning.' + row.meaning_key);
      item.append(head, meaning);
      if (row.status === 'listed' || row.status === 'policy') {
        const delist = document.createElement('small');
        delist.className = 'page-bl-delist';
        delist.textContent = ext('blDelist.' + row.delist_key);
        item.append(delist);
      }
      list.append(item);
    }
    wrap.append(list);

    const stepsTitle = document.createElement('h4');
    stepsTitle.textContent = ext('blStepsTitle');
    const steps = document.createElement('ul');
    steps.className = 'page-bl-steps';
    for (const key of report.general_steps || []) {
      const li = document.createElement('li');
      li.textContent = ext('blStep.' + key);
      steps.append(li);
    }
    wrap.append(stepsTitle, steps);
    blResult.replaceChildren(wrap);
    blResult.hidden = false;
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
    if (lastOwner) drawOwner(lastOwner);
    if (lastBlacklist) drawBlacklist(lastBlacklist);
  }

  function syncButtons() {
    $('page-refresh').disabled = busy;
    run.disabled = busy || !places.childElementCount;
    ownerRun.disabled = busy || !places.childElementCount;
    blRun.disabled = busy;
  }

  async function request(body, url) {
    if (busy) return;
    busy = true;
    syncButtons();
    for (const id of ['page-save', 'page-past', 'page-summary']) $(id).hidden = true;
    $('page-rows').replaceChildren();
    $('page-history').replaceChildren();
    status.textContent = label(['check', 'watch', 'compare', 'speed'].includes(body.action) ? 'opening' : 'working');
    try {
      const result = await api('/api/page-from-countries', body, {timeoutMs: 95000});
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
      syncButtons();
    }
  }

  watch.onchange = () => { $('page-channels').hidden = !watch.checked; };
  withViews.onchange = () => { searchBox.hidden = !withViews.checked; };
  run.onclick = () => {
    if (!address.reportValidity()) return;
    const countries = selected(places);
    if (!countries.length || countries.length > 20) {
      status.textContent = label('choose');
      return;
    }
    const url = address.value.trim();
    const useExt = !watch.checked && (withViews.checked || withSpeed.checked);
    const body = useExt
      ? {
          action: 'compare',
          url,
          countries,
          search_query: withViews.checked ? searchQuery.value.trim() : '',
          search_engine: searchEngine.value,
          search_url: withViews.checked ? searchUrl.value.trim() : '',
          measure_speed: withSpeed.checked,
        }
      : {action: watch.checked ? 'watch' : 'check', url, countries};
    if (watch.checked) body.channels = selected($('page-channels'));
    request(body, url);
  };

  ownerRun.onclick = async () => {
    if (busy || !address.reportValidity()) return;
    const countries = selected(places);
    if (!countries.length || countries.length > 20) {
      ownerStatus.textContent = label('choose');
      return;
    }
    busy = true;
    syncButtons();
    ownerSummary.hidden = true;
    $('page-owner-save').hidden = true;
    $('page-owner-rows').replaceChildren();
    ownerStatus.textContent = label('opening');
    try {
      const result = await api('/api/page-from-countries', {
        action: 'owner_vpn',
        url: address.value.trim(),
        countries,
        compare_direct: ownerDirect.checked,
      }, {timeoutMs: 95000});
      lastOwner = result;
      drawOwner(result);
    } catch (error) {
      ownerStatus.textContent = label(messages.includes(error.code) ? error.code : 'unavailable');
    } finally {
      busy = false;
      syncButtons();
    }
  };

  blRun.onclick = async () => {
    if (busy) return;
    busy = true;
    syncButtons();
    blResult.hidden = true;
    blStatus.textContent = ext('blChecking');
    try {
      const result = await api('/api/page-from-countries', {
        action: 'blacklist',
        ip: blIp.value.trim(),
      }, {timeoutMs: 45000});
      lastBlacklist = result;
      drawBlacklist(result);
    } catch (error) {
      blStatus.textContent = error.code === 'invalid_page' ? ext('blInvalidIp') : label('unavailable');
    } finally {
      busy = false;
      syncButtons();
    }
  };

  address.onkeydown = event => { if (event.key === 'Enter' && !run.disabled) run.click(); };
  $('page-refresh').onclick = () => request({action: 'list'});
  panel.addEventListener('toggle', () => { if (panel.open) request({action: 'list'}); });
  // Names of countries, times and answers are written here, so another language needs them once more.
  document.addEventListener('pwb:language', () => { if (!busy) draw(known, known.url); });
})();
