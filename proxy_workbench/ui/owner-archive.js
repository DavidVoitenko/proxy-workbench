(() => {
  'use strict';
  const root = document.getElementById('owner-archive');
  if (!root) return;
  const label = (key, values) => uiLabel('ownerArchive.' + key, values);
  let revision = 0;

  function node(tag, style, ...children) {
    const element = document.createElement(tag);
    if (style) element.className = style;
    element.append(...children);
    return element;
  }

  function table(title, headers, rows) {
    const element = node('table', 'imp-table');
    element.setAttribute('aria-label', title);
    const head = element.createTHead().insertRow();
    for (const text of headers) {
      const th = node('th', '', text);
      th.scope = 'col';
      head.append(th);
    }
    const body = element.createTBody();
    for (const cells of rows) {
      const row = body.insertRow();
      for (const value of cells) row.insertCell().append(value ?? '');
    }
    const wrap = node('div', 'table-wrap', element);
    wrap.tabIndex = 0;
    return wrap;
  }

  function render(report, output) {
    const {before, after} = report;
    const format = new Intl.NumberFormat(lang, {maximumFractionDigits: 4});
    const number = n => n == null ? '—' : format.format(n);
    const change = n => (n > 0 ? '+' : '') + number(n);
    const pp = n => change(n) + ' ' + label('pp');
    const metric = (title, key, delta, unit = '') => [
      label(title), number(before[key]) + unit, ...(after ? [number(after[key]) + unit, delta] : [])
    ];
    const count = (title, key) => metric(title, key, after && change(after[key] - before[key]));
    const p95 = after && after.p95_ms != null && before.p95_ms != null ? after.p95_ms - before.p95_ms : null;
    const headers = [t('results.compareMetric'), label('before')];
    if (after) headers.push(label('after'), label('delta'));
    output.append(
      table(label('summary'), headers, [
        count('sample', 'samples'), count('successes', 'successes'), count('failures', 'failures'),
        metric('rate', 'success_pct', after && pp(report.success_delta_pp), '%'),
        metric('median', 'median_ms', change(report.median_delta_ms)),
        metric('p95', 'p95_ms', change(p95))
      ]),
      node('p', 'hint', label('timing'))
    );
    const details = entry => [label(entry.source), entry.status || '—', label(entry.result)];
    const columns = [label('source'), 'HTTP', label('result')];
    if (report.failure_types?.length) {
      output.append(node('h3', '', label('sources')), table(label('sources'),
        [...columns, label('beforeRows'), label('afterRows'), label('delta')],
        report.failure_types.map(item => [
          ...details(item), item.before_entries.join(', ') || '—', item.after_entries.join(', ') || '—',
          pp(item.delta_pp)
        ])));
    }
    for (const side of after ? ['before', 'after'] : ['before']) {
      const title = label(side + 'Rows');
      const rows = report[side + '_entries'].map((entry, i) => [i + 1, ...details(entry), number(entry.time_ms)]);
      const entries = node('details', 'advanced-accordion', node('summary', '', title),
        table(title, [label('entry'), ...columns, label('duration')], rows));
      entries.open = !after;
      output.append(entries);
    }
  }

  async function read(files) {
    const decoder = new TextDecoder('utf-8', {fatal: true, ignoreBOM: true});
    return Promise.all(files.map(async file => decoder.decode(await file.arrayBuffer())));
  }

  function reset() {
    revision++;
    const files = {before: [], after: []};
    const controls = node('div', 'button-row');
    const submit = node('button', 'button', label('view'));
    const clear = node('button', 'button light', t('chip.clear'));
    clear.type = submit.type = 'button';
    submit.disabled = true;
    const status = node('p', 'hint');
    status.setAttribute('role', 'status');
    const output = node('div');
    for (const side of ['before', 'after']) {
      const title = label(side === 'before' ? 'chooseBefore' : 'chooseAfter');
      const choose = node('button', 'button light', title);
      choose.type = 'button';
      const picker = node('input');
      picker.type = 'file';
      picker.multiple = picker.hidden = true;
      picker.accept = '.har,.json,application/json';
      picker.setAttribute('aria-label', title);
      const selection = node('span', 'hint');
      choose.addEventListener('click', () => picker.click());
      picker.addEventListener('change', () => {
        revision++;
        output.replaceChildren();
        const selected = Array.from(picker.files);
        picker.value = '';
        const limit = selected.length > 1 ? 4096 : 409600;
        const valid = selected.length <= 100 && selected.every(file => file.size > 0 && file.size <= limit);
        files[side] = valid ? selected : [];
        selection.textContent = files[side].length ? label('selected', {count: selected.length}) : '';
        status.textContent = valid ? '' : label('limit');
        submit.textContent = label(files.after.length ? 'compare' : 'view');
        submit.disabled = !files.before.length || !valid;
      });
      controls.append(node('div', 'button-row', choose, picker, selection));
    }
    clear.addEventListener('click', () => {
      reset();
      root.querySelector('button').focus();
    });
    submit.addEventListener('click', async () => {
      const ticket = ++revision;
      submit.disabled = true;
      output.replaceChildren();
      status.textContent = label('busy');
      try {
        const [before, after] = await Promise.all([read(files.before), read(files.after)]);
        if (ticket !== revision) return;
        const report = await api('/api/owner-archive', after.length ? {before, after} : {before});
        if (ticket !== revision) return;
        render(report, output);
        status.textContent = label(report.mode);
      } catch {
        if (ticket !== revision) return;
        output.replaceChildren();
        status.textContent = label('invalid');
      } finally {
        if (ticket === revision) submit.disabled = false;
      }
    });
    root.replaceChildren(node('p', 'hint', label('intro')), node('p', 'hint', label('hint')),
      controls, node('div', 'button-row', submit, clear), status, output);
  }

  const fields = (key, values) => uiLabel('ownerFields.' + key, values);
  const panel = node('details', 'advanced-accordion');
  panel.id = 'owner-fields-panel';
  root.closest('details').after(panel);

  function showFields(report, output, status) {
    const headers = [label('before'), label('after')];
    if (report.changes.length) {
      status.textContent = fields('different', {count: report.changes.length});
      const value = flag => flag === null ? fields('absent') : String(flag);
      const rows = report.changes.map(({field, before, after}) => [
        field, value(before), value(after),
        fields(before === null ? 'added' : after === null ? 'removed' : 'changed')
      ]);
      output.append(table(fields('title'), [fields('field'), ...headers, label('delta')], rows));
    } else {
      status.textContent = fields(report.bytes_changed ? 'bytes' : 'same');
    }
    const format = new Intl.NumberFormat(lang, {maximumFractionDigits: 4});
    const metric = (title, key) => [label(title), format.format(report.before[key]), format.format(report.after[key])];
    const times = [metric('entry', 'entry'), metric('duration', 'time_ms')];
    if (report.before.samples) {
      times.push(metric('sample', 'samples'), metric('median', 'median_ms'), metric('p95', 'p95_ms'));
    }
    output.append(table(fields('times'), [t('results.compareMetric'), ...headers], times));
  }

  function resetFields() {
    const submit = node('button', 'button', fields('compare'));
    const clear = node('button', 'button light', t('chip.clear'));
    submit.type = clear.type = 'button';
    submit.disabled = true;
    const status = node('p', 'hint');
    status.setAttribute('role', 'status');
    const output = node('div');
    let version = 0;
    const sides = [];
    function update(message = '') {
      version++;
      output.replaceChildren();
      status.textContent = message;
      submit.disabled = !sides.every(side => side.har && /^[a-f0-9]{64}$/.test(side.pin.value));
    }

    for (const side of ['before', 'after']) {
      const title = fields(side === 'before' ? 'chooseBefore' : 'chooseAfter');
      const choose = node('button', 'button light', title);
      choose.type = 'button';
      const picker = node('input');
      picker.type = 'file';
      picker.accept = '.har,.json,application/json';
      picker.hidden = true;
      picker.setAttribute('aria-label', title);
      const pin = node('input');
      pin.type = 'password';
      pin.autocomplete = 'off';
      pin.spellcheck = false;
      const entry = node('select');
      entry.disabled = true;
      const selection = node('span', 'hint');
      const control = {
        pin, entry, har: '', revision: 0,
        row: node('div', 'button-row',
          node('div', '', choose, picker, selection),
          node('label', '', node('span', '', label(side) + ' · SHA-256'), pin),
          node('label', '', node('span', '', label(side) + ' · ' + label('entry')), entry))
      };
      sides.push(control);
      pin.addEventListener('input', () => update());
      entry.addEventListener('change', () => update());
      choose.addEventListener('click', () => picker.click());
      picker.addEventListener('change', async () => {
        const file = picker.files[0];
        picker.value = '';
        const ticket = ++control.revision;
        control.har = '';
        entry.replaceChildren();
        entry.disabled = true;
        selection.textContent = '';
        update();
        try {
          if (!file || !file.size || file.size > 131072) throw new Error();
          const [text] = await read([file]);
          if (!picker.isConnected || ticket !== control.revision) return;
          // Only populate row numbers here. Send the original text on explicit
          // comparison so the shared strict reader can detect duplicate keys.
          const {log} = JSON.parse(text);
          const rows = log.entries;
          if (!Array.isArray(rows) || !rows.length || rows.length > 32 ||
              (log._workbenchOwnerScope && file.size > 4096) ||
              !rows.every(row => row.request.url === 'https://owner.invalid/' &&
                row.response.content.mimeType === 'application/json' &&
                (log._workbenchFixtureScope || row._workbenchFixtureScope))) throw new Error();
          control.har = text;
          rows.forEach((_, index) => entry.add(new Option(String(index + 1))));
          entry.disabled = rows.length === 1;
          selection.textContent = fields('loaded', {count: rows.length});
          update();
        } catch {
          if (picker.isConnected && ticket === control.revision) update(fields('invalidFile'));
        }
      });
    }

    clear.addEventListener('click', () => {
      resetFields();
      panel.querySelector('button').focus();
    });
    submit.addEventListener('click', async () => {
      const ticket = ++version;
      submit.disabled = true;
      output.replaceChildren();
      status.textContent = label('busy');
      try {
        const [before, after] = sides.map(({har, pin, entry}) => ({
          har, sha256: pin.value, entry: Number(entry.value)
        }));
        const report = await api('/api/owner-archive', {mode: 'fixtures', before, after});
        if (ticket === version && submit.isConnected) showFields(report, output, status);
      } catch {
        if (ticket === version && submit.isConnected) update(fields('invalid'));
      } finally {
        if (ticket === version && submit.isConnected) submit.disabled = false;
      }
    });
    panel.replaceChildren(node('summary', '', fields('title')), node('section', 'card',
      node('p', 'hint', fields('intro')), node('p', 'hint', fields('hint')),
      ...sides.map(side => side.row), node('div', 'button-row', submit, clear), status, output));
  }

  const recheck = (key, values) => uiLabel('ownerRecheck.' + key, values);
  const live = node('details', 'advanced-accordion');
  live.id = 'owner-recheck-panel';
  panel.after(live);

  function resetRecheck() {
    const choose = node('button', 'button light', recheck('choose'));
    const picker = node('input');
    picker.type = 'file';
    picker.accept = '.har,.json,application/json';
    picker.hidden = true;
    picker.setAttribute('aria-label', recheck('choose'));
    const entry = node('select');
    const submit = node('button', 'button', recheck('send'));
    const clear = node('button', 'button light', t('chip.clear'));
    clear.type = choose.type = submit.type = 'button';
    submit.disabled = entry.disabled = true;
    const status = node('p', 'hint');
    status.setAttribute('role', 'status');
    const output = node('div');
    let journal = '';
    let version = 0;
    const current = ticket => ticket === version && submit.isConnected;
    choose.addEventListener('click', () => picker.click());
    picker.addEventListener('change', async () => {
      const ticket = ++version;
      const file = picker.files[0];
      picker.value = '';
      journal = '';
      entry.replaceChildren();
      output.replaceChildren();
      status.textContent = '';
      submit.disabled = entry.disabled = true;
      try {
        if (!file?.size || file.size > 131072) throw new Error();
        const [text] = await read([file]);
        if (!current(ticket)) return;
        const rows = JSON.parse(text).log.entries;
        if (!Array.isArray(rows) || !rows.length || rows.length > 32 ||
            !rows.every(row => row.request.url === 'https://owner.invalid/' && row.request.method === 'GET' &&
              row._workbenchFixtureSeal && row.response.content.mimeType === 'application/json')) throw new Error();
        journal = text;
        rows.forEach((_, index) => entry.add(new Option(String(index + 1))));
        entry.disabled = rows.length === 1;
        submit.disabled = false;
        status.textContent = fields('loaded', {count: rows.length});
      } catch {
        if (current(ticket)) status.textContent = recheck('invalid');
      }
    });
    clear.addEventListener('click', () => {
      resetRecheck();
      live.querySelector('button').focus();
    });
    entry.addEventListener('change', () => {
      version++;
      output.replaceChildren();
      status.textContent = '';
      submit.disabled = !journal;
    });
    submit.addEventListener('click', async () => {
      const index = Number(entry.value);
      if (!journal || !window.confirm(recheck('confirm', {entry: index}))) return;
      const ticket = ++version;
      submit.disabled = choose.disabled = entry.disabled = true;
      output.replaceChildren();
      status.textContent = recheck('busy');
      try {
        const ref = await api('/api/owner-archive', {mode: 'journal_reference', har: journal, entry: index});
        if (!current(ticket)) return;
        const response = await api('/api/fetch', {
          recheck_journal: ref.journal, entry: index, confirm_get: true
        }, {download: true});
        const report = await response.json();
        if (!current(ticket)) return;
        const seconds = Number(response.headers.get('Retry-After'));
        const pause = seconds > 0 ? recheck('pause', {seconds}) : '';
        if (!response.ok) {
          status.textContent = pause || recheck(response.status === 502 ? 'failed' : 'refused');
          return;
        }
        const number = new Intl.NumberFormat(lang, {maximumFractionDigits: 3});
        const metric = (title, key, delta) => [
          title, number.format(report.before[key]), number.format(report.after[key]),
          delta == null ? '—' : (delta > 0 ? '+' : '') + number.format(delta)
        ];
        output.append(table(recheck('title'),
          [t('results.compareMetric'), label('before'), label('after'), label('delta')], [
            metric('HTTP', 'status'), metric(recheck('size'), 'received_bytes'),
            metric(label('duration'), 'time_ms', report.delta_ms),
            metric(recheck('wait'), 'wait_ms', report.wait_delta_ms)
          ]));
        status.textContent = [recheck('done', {entry: report.entry}), pause].filter(Boolean).join(' ');
      } catch (error) {
        if (current(ticket)) status.textContent = recheck(error.code === 'invalid_archive' ? 'invalid' : 'failed');
      } finally {
        if (current(ticket)) {
          submit.disabled = choose.disabled = false;
          entry.disabled = entry.options.length === 1;
        }
      }
    });
    live.replaceChildren(node('summary', '', recheck('title')), node('section', 'card',
      node('p', 'hint', recheck('intro')), node('div', 'button-row', choose, picker,
        node('label', '', node('span', '', label('entry')), entry), submit, clear), status, output));
  }

  const exchange = (key, values) => uiLabel('ownerExchange.' + key, values);
  const inspector = node('details', 'advanced-accordion');
  inspector.id = 'owner-exchange-panel';
  panel.after(inspector);

  function showExchange({before, after, same_scope}, output, status) {
    const reports = after ? [before, after] : [before];
    const columns = after ? [label('before'), label('after')] : [exchange('value')];
    const number = new Intl.NumberFormat(lang, {maximumFractionDigits: 3});
    const metric = (title, read) => {
      const values = reports.map(read);
      const row = [title, ...values.map(v => typeof v === 'number' ? number.format(v) : v)];
      if (after) {
        const [a, b] = values;
        if (typeof a === 'number') row.push((b > a ? '+' : '') + number.format(b - a));
        else row.push(a === b ? '—' : fields('changed'));
      }
      return row;
    };
    function section(key, rows) {
      const title = exchange(key);
      output.append(node('h3', '', title), table(title,
        [fields('field'), ...columns, ...(after ? [label('delta')] : [])], rows));
    }
    const text = r => r.response.content.text;
    const changed = after && text(before) !== text(after);
    const headerRows = side => before[side].headers.map(({name}, index) =>
      metric(name, r => r[side].headers[index].value));
    const request = headerRows('request');
    const response = headerRows('response');
    if (after) {
      const count = [...request, ...response].filter(row => row[1] !== row[2]).length;
      status.textContent = exchange(changed ? 'different' : 'same', {count});
      if (!same_scope) output.append(node('p', 'hint', exchange('scope')));
    } else {
      status.textContent = exchange('verified');
    }
    section('summary', [
      metric(exchange('request'), r => [r.request.method, r.request.url, r.request.httpVersion].join(' ')),
      metric(exchange('response'), r => r.response.httpVersion + ' ' + r.status),
      metric(exchange('sent'), r => r.request.headersSize),
      metric(exchange('empty'), r => r.request.bodySize),
      metric(exchange('received'), r => r.response_header_bytes),
      metric(recheck('size'), r => r.received_bytes),
      metric(exchange('total'), r => r.transfer_bytes),
      metric(label('duration'), r => r.time_ms)
    ]);
    section('requestHeaders', request);
    section('responseHeaders', response);
    output.append(node('h3', '', exchange('body')));
    reports.forEach((r, i) => {
      const body = text(r);
      output.append(node('p', 'hint', columns[i] + ' · ' + r.response.content.mimeType + ' · ' +
        exchange(body.endsWith('\n') ? 'newline' : 'noNewline')), node('pre', '', body));
    });
    if (after && changed && before.response.content.mimeType === after.response.content.mimeType) {
      const [a, b] = reports.map(r => r.response.content.mimeType === 'application/json'
        ? JSON.parse(text(r)) : Object.fromEntries(text(r).trim().split('\n').map(line => line.split('='))));
      const names = [...new Set([...Object.keys(a), ...Object.keys(b)])].filter(k => a[k] !== b[k]);
      if (names.length) {
        const rows = names.map(k => [k, a[k] ?? fields('absent'), b[k] ?? fields('absent'),
          fields(a[k] === undefined ? 'added' : b[k] === undefined ? 'removed' : 'changed')]);
        section('bodyChanges', rows);
      } else output.append(node('p', 'hint', fields('bytes')));
    }
    section('timings', ['connect', 'ssl', 'send', 'wait', 'receive'].map(key =>
      metric(exchange(key), r => r.timings[key])));
    output.append(node('p', 'hint', exchange('timingHint')));
    section('route', [
      metric(exchange('source'), r => r.route.group + ' · ' + r.route.source),
      metric(exchange('protocol'), r => r.route.protocol),
      metric(exchange('tag'), r => r.route.tag)
    ]);
    output.append(node('p', 'hint', exchange('routeHint')));
    section('redaction', [
      metric(exchange('omittedRequest'), r => r.redaction.requestHeadersOmitted),
      metric(exchange('omittedResponse'), r => r.redaction.responseHeadersOmitted)
    ]);
    output.append(node('p', 'hint', exchange('excluded')));
  }

  function resetExchange(restored = []) {
    const save = node('button', 'button light', exchange('saveManifest'));
    const open = node('button', 'button light', exchange('openManifest'));
    save.type = open.type = 'button';
    const expected = node('input');
    expected.type = 'password';
    expected.autocomplete = 'off';
    expected.spellcheck = false;
    const picker = node('input');
    picker.type = 'file';
    picker.accept = '.json,.har';
    picker.hidden = picker.multiple = true;
    picker.setAttribute('aria-label', open.textContent);
    const load = node('div', '', node('p', 'hint', exchange('manifestHint')),
      node('div', 'button-row', node('label', '', node('span', '', exchange('expected')), expected), open, picker));
    const submit = node('button', 'button', exchange('view'));
    const all = node('button', 'button', exchange('replayAll'));
    all.type = 'button';
    all.hidden = all.disabled = true;
    const clear = node('button', 'button light', t('chip.clear'));
    submit.type = clear.type = 'button';
    submit.disabled = true;
    const status = node('p', 'hint');
    status.setAttribute('role', 'status');
    const output = node('div');
    let revision = 0;
    const current = ticket => ticket === revision && submit.isConnected;
    const diagnostic = side => side.format.value === 'diagnostic';
    const validPin = input => /^[a-f0-9]{64}$/.test(input.value);
    const complete = side => side.file && validPin(side.digest) && (diagnostic(side) || validPin(side.pin));
    function actions(busy) {
      const ready = !busy && series.every(complete);
      all.hidden = series.length < 2;
      all.disabled = all.hidden || !ready;
      save.hidden = all.hidden;
      save.disabled = all.disabled;
      load.hidden = compare.checked || series.length > 1 || Boolean(first.file);
      if (load.hidden) expected.value = '';
      open.disabled = busy || load.hidden || !validPin(expected);
      submit.hidden = series.some(diagnostic);
      submit.disabled = submit.hidden || !ready || (compare.checked && !complete(second));
    }
    function update(message = '') {
      revision++;
      output.replaceChildren();
      status.textContent = message;
      for (const control of series) {
        control.diagnosticOption.disabled = series.length < 2;
        if (series.length < 2 && diagnostic(control)) control.format.selectedIndex = 0;
        control.pin.disabled = diagnostic(control);
        if (control.pin.disabled) control.pin.value = '';
      }
      actions(false);
      submit.textContent = exchange(compare.checked ? 'compare' : series.length > 1 ? 'verifySeries' : 'view');
      add.disabled = compare.checked || series.length >= 32;
      remove.hidden = series.length === 1;
      compare.disabled = series.length > 1;
    }
    function side(name, saved) {
      const choose = node('button', 'button light', typeof name === 'number'
        ? exchange('chooseEntry', {entry: name}) : fields(name === 'before' ? 'chooseBefore' : 'chooseAfter'));
      choose.type = 'button';
      const picker = node('input');
      picker.type = 'file';
      picker.accept = '.har,.json,application/json';
      picker.hidden = true;
      picker.setAttribute('aria-label', choose.textContent);
      const selection = node('span', 'hint');
      const digest = node('input');
      const pin = node('input');
      for (const input of [digest, pin]) {
        input.type = 'password';
        input.autocomplete = 'off';
        input.spellcheck = false;
        input.addEventListener('input', () => update());
      }
      const format = node('select');
      format.add(new Option('JSON', 'fixture_sha256'));
      format.add(new Option('text/plain', 'text_sha256'));
      const diagnosticOption = new Option(exchange('diagnostic'), 'diagnostic');
      diagnosticOption.disabled = true;
      format.add(diagnosticOption);
      format.addEventListener('change', () => update());
      const prefix = typeof name === 'number' ? label('entry') + ' ' + name : label(name);
      const field = (key, control) => node('label', '', node('span', '', prefix + ' · ' + exchange(key)), control);
      const row = node('div', '', node('div', 'button-row', choose, picker, selection),
        node('div', 'button-row', field('fileDigest', digest), field('format', format), field('pin', pin)));
      const control = {row, digest, pin, format, diagnosticOption, file: null};
      if (saved) {
        control.file = saved.file;
        digest.value = saved.digest;
        pin.value = saved.pin;
        format.value = saved.format;
        selection.textContent = label('selected', {count: 1});
      }
      choose.addEventListener('click', () => picker.click());
      picker.addEventListener('change', () => {
        const file = picker.files[0];
        picker.value = '';
        control.file = file?.size && file.size <= 4096 ? file : null;
        selection.textContent = control.file ? label('selected', {count: 1}) : '';
        update(control.file ? '' : exchange('limit'));
      });
      return control;
    }

    async function sha256(bytes) {
      const hash = new Uint8Array(await crypto.subtle.digest('SHA-256', bytes));
      return Array.from(hash, n => n.toString(16).padStart(2, '0')).join('');
    }

    const encode = text => new TextEncoder().encode(text);

    function snapshot({file, digest, pin, format}) {
      return {file, digest: digest.value, pin: pin.value, format: format.value};
    }

    async function selection({file, digest, pin, format}) {
      const bytes = await file.arrayBuffer();
      if (await sha256(bytes) !== digest) throw new Error();
      const har = new TextDecoder('utf-8', {fatal: true, ignoreBOM: true}).decode(bytes);
      // A mistaken file selection must not send arbitrary local content to Desktop.
      // Preserve the original bytes for the strict server-side check, including duplicate keys.
      const entries = JSON.parse(har).log.entries;
      if (!Array.isArray(entries) || entries.length !== 1 ||
          entries[0].request.url !== 'https://owner.invalid/') throw new Error();
      const [row] = entries;
      const {text, mimeType} = row.response.content;
      if (format === 'diagnostic') {
        if (!Number.isInteger(row._observedAt) || text !== undefined || mimeType !== '' ||
            !['GET', 'CONNECT'].includes(row.request.method)) throw new Error();
        return {diagnostic: har, har_sha256: digest};
      }
      if (!row._workbenchRoute || !row._workbenchRedaction) throw new Error();
      const media = format === 'fixture_sha256' ? 'application/json' : 'text/plain';
      if (mimeType !== media || typeof text !== 'string' ||
          await sha256(encode(text)) !== pin) throw new Error();
      return {har, har_sha256: digest, [format]: pin};
    }

    async function binding(items, target) {
      const selection = items.map(item => item.har_sha256).join('') + ':' + target;
      return sha256(encode(selection));
    }

    function offerReplay(before, report, items, entry, target = output) {
      const replay = node('button', 'button', exchange('replay'));
      replay.type = 'button';
      const plain = 'text_sha256' in before;
      const media = plain ? 'text/plain' : 'application/json';
      const pin = plain ? before.text_sha256 : before.fixture_sha256;
      const size = report.received_bytes;
      const position = items ? exchange('position', {entry, count: items.length}) + ' · ' : '';
      replay.addEventListener('click', async () => {
        if (!replay.isConnected || replay.disabled ||
            !window.confirm(position + exchange('replayConfirm', {media, size}))) return;
        const ticket = ++revision;
        actions(true);
        replay.disabled = true;
        status.textContent = label('busy');
        try {
          let source = {before};
          if (items) {
            source = {series: items, entry, selection_sha256: await binding(items, entry)};
            if (!current(ticket)) return;
          }
          const response = await api('/api/owner-archive', {
            mode: 'replay', ...source, confirm_replay: true
          }, {download: true});
          if (!current(ticket)) return;
          if (response.status !== 200 || response.headers.get('Content-Type') !== media ||
              response.headers.get('Content-Length') !== String(size)) throw new Error();
          const bytes = await response.arrayBuffer();
          if (bytes.byteLength !== size || await sha256(bytes) !== pin) throw new Error();
          if (!current(ticket)) return;
          const name = items ? 'response-' + entry : 'response';
          await saveAsFallback(new Blob([bytes], {type: media}), name + (plain ? '.txt' : '.json'));
          if (current(ticket)) status.textContent = position + exchange('replayDone', {media, size});
        } catch {
          if (current(ticket)) update(exchange('replayFailed'));
        } finally {
          if (current(ticket)) {
            actions(false);
            replay.disabled = false;
          }
        }
      });
      target.append(node('p', 'hint', exchange('replayHint')), node('div', 'button-row', replay));
    }

    function showSeries(items, reports) {
      if (reports.length !== items.length) throw new Error();
      const entry = node('select');
      const rows = reports.map((r, index) => {
        const original = JSON.parse(items[index].har).log.entries[0].response.content;
        if (r.response.content.mimeType !== original.mimeType || r.response.content.text !== original.text ||
            r.status !== 200 || r.result !== 'success' || r.received_bytes !== original.text.length) throw new Error();
        entry.add(new Option(String(index + 1)));
        return [index + 1, label(r.result), r.status, original.mimeType, r.received_bytes, r.time_ms];
      });
      const detail = node('div');
      output.append(table(exchange('seriesTitle'),
        [label('entry'), label('result'), 'HTTP', exchange('format'), recheck('size'), label('duration')], rows),
        node('label', '', node('span', '', exchange('replayEntry')), entry), detail);
      function select() {
        revision++;
        actions(false);
        detail.replaceChildren();
        const index = entry.selectedIndex;
        const before = reports[index];
        offerReplay(items[index], before, items, index + 1, detail);
        showExchange({before}, detail, status);
        status.textContent = exchange('position', {entry: index + 1, count: items.length}) + ' · ' +
          label(before.result) + ' · HTTP ' + before.status;
      }
      entry.addEventListener('change', select);
      select();
    }

    function downloadButton(item, entry, content) {
      const name = 'response-' + entry + ('text_sha256' in item ? '.txt' : '.json');
      const save = node('button', 'button light', t('col.download') + ' · ' + name);
      save.type = 'button';
      save.addEventListener('click', async () => {
        if (!save.isConnected || save.disabled) return;
        const ticket = revision;
        save.disabled = true;
        try {
          // Save only the pinned local bytes after the entire mock run matched.
          const bytes = encode(content.text);
          if (await sha256(bytes) !== (item.fixture_sha256 || item.text_sha256)) throw new Error();
          if (!current(ticket)) return;
          await saveAsFallback(new Blob([bytes], {type: content.mimeType}), name);
        } catch {
          if (current(ticket)) update(exchange('allFailed'));
        } finally {
          if (current(ticket)) save.disabled = false;
        }
      });
      return save;
    }

    function showReplay(items, report) {
      if (report.kind !== 'offline_series_replay' || report.schema !== 1 ||
          !Array.isArray(report.entries) || report.entries.length !== items.length) throw new Error();
      const names = {status: 'HTTP', source: label('source'), result: label('result'), body: exchange('body')};
      let previous;
      const rows = items.map((item, index) => {
        const original = JSON.parse(item.har || item.diagnostic).log.entries[0];
        const {status, content} = original.response;
        const source = original.request.method === 'CONNECT' ? 'proxy' : status ? 'service' : 'unknown';
        const result = original._result;
        const delivered = source !== 'proxy' && ['success', 'redirect', 'http_error', 'other_status'].includes(result);
        const snapshot = {source, status, result, body: content.text};
        const changed = Object.keys(snapshot).filter(k => previous && previous[k] !== snapshot[k]);
        let transition = changed.length ? 'changed' : 'unchanged';
        if (!previous) transition = 'initial';
        else if (previous.delivered && !delivered) transition = 'missing';
        else if (previous.result !== 'success' && result === 'success') transition = 'recovered';
        else if (previous.result === 'success' && result !== 'success') transition = 'failed';
        const row = report.entries[index];
        const bytes = item.har ? content.text.length : null;
        if (row.entry !== index + 1 || row.source !== source || row.status !== status ||
            row.result !== result || row.bytes !== bytes || row.delivered !== delivered ||
            JSON.stringify(row.fields) !== JSON.stringify(changed) || row.change !== transition) throw new Error();
        previous = {...snapshot, delivered};
        const change = row.change === 'changed' ? fields('changed') : row.change === 'unchanged'
          ? t('batchMarks.unchanged') : exchange(row.change);
        return [row.entry, label(source), status || '—', label(result), exchange(delivered ? 'delivered' : 'noReply'),
          bytes ?? '—', change, changed.map(k => names[k]).join(', ') || '—',
          item.har ? downloadButton(item, row.entry, content) : '—'];
      });
      output.append(table(exchange('replayAll'), [label('entry'), label('source'), 'HTTP', label('result'),
        exchange('response'), recheck('size'), label('delta'), fields('field'), t('col.download')], rows));
      status.textContent = exchange('allDone', {count: rows.length});
    }

    const first = side('before', restored[0]);
    const series = [first, ...restored.slice(1).map((saved, i) => side(i + 2, saved))];
    const extra = node('div', '', ...series.slice(1).map(item => item.row));
    const add = node('button', 'button light', exchange('add'));
    const remove = node('button', 'button light', exchange('remove'));
    add.type = remove.type = 'button';
    remove.hidden = true;
    add.addEventListener('click', () => {
      const item = side(series.length + 1);
      series.push(item);
      extra.append(item.row);
      update();
      item.row.querySelector('button').focus();
    });
    remove.addEventListener('click', () => {
      if (series.length > 1) series.pop().row.remove();
      update();
      add.focus();
    });
    let second = side('after');
    const compare = node('input');
    compare.type = 'checkbox';
    second.row.hidden = true;
    compare.addEventListener('change', () => {
      if (!compare.checked) {
        const fresh = side('after');
        second.row.replaceWith(fresh.row);
        second = fresh;
      }
      second.row.hidden = !compare.checked;
      update();
    });
    clear.addEventListener('click', () => {
      resetExchange();
      inspector.querySelector('button').focus();
    });
    const manifestKind = 'owner_replay_manifest';
    const formats = new Map([['json', 'fixture_sha256'], ['text', 'text_sha256'], ['diagnostic', 'diagnostic']]);

    async function nameHash(file) {
      if (!/^[A-Za-z0-9][A-Za-z0-9._-]{0,119}\.har$/.test(file.name) || !file.size || file.size > 4096) {
        throw new Error();
      }
      return sha256(encode(file.name));
    }

    async function restore(files, approved) {
      if (files.length < 3 || files.length > 33) throw new Error();
      const json = files.find(file => /^[A-Za-z0-9][A-Za-z0-9._-]{0,119}\.json$/.test(file.name));
      if (!json?.size || json.size > 12288) throw new Error();
      const bytes = await json.arrayBuffer();
      if (await sha256(bytes) !== approved) throw new Error();
      // Keep the exact text. Desktop rejects duplicate keys even if JSON.parse hid them.
      const manifest = new TextDecoder('utf-8', {fatal: true, ignoreBOM: true}).decode(bytes);
      const doc = JSON.parse(manifest);
      if (doc.kind !== manifestKind || doc.schema !== 1 || Object.keys(doc).length !== 3 ||
          !Array.isArray(doc.entries) || doc.entries.length !== files.length - 1) throw new Error();
      const available = new Map();
      for (const file of files) {
        if (file !== json) available.set(await nameHash(file), file);
      }
      const names = [];
      const ordered = doc.entries.map(row => {
        const file = available.get(row.name_sha256);
        const format = formats.get(row.format);
        if (!file || !format || Object.keys(row).length !== 4 || !/^[0-9a-f]{64}$/.test(row.har_sha256) ||
            (format === 'diagnostic' ? row.body_sha256 !== '-' : !/^[0-9a-f]{64}$/.test(row.body_sha256))) {
          throw new Error();
        }
        available.delete(row.name_sha256);
        names.push(row.name_sha256);
        return {file, format, digest: row.har_sha256, pin: format === 'diagnostic' ? '' : row.body_sha256};
      });
      return {ordered, names, manifest, digest: approved};
    }

    async function prepareManifest() {
      const ordered = series.map(snapshot);
      const names = await Promise.all(ordered.map(item => nameHash(item.file)));
      if (new Set(names).size !== ordered.length) throw new Error();
      const entries = ordered.map(({digest, format, pin}, index) => ({
        name_sha256: names[index], har_sha256: digest,
        format: format === 'diagnostic' ? 'diagnostic' : format === 'text_sha256' ? 'text' : 'json',
        body_sha256: pin || '-'
      }));
      // Same field order, compact JSON and final LF as owner-har --save-manifest.
      const manifest = JSON.stringify({schema: 1, kind: manifestKind, entries}) + '\n';
      return {ordered, names, manifest, digest: await sha256(encode(manifest))};
    }

    async function verifyManifest(files) {
      const ticket = ++revision;
      const approved = expected.value;
      actions(true);
      output.replaceChildren();
      status.textContent = label('busy');
      try {
        const {ordered, names, manifest, digest} = files ? await restore(files, approved) : await prepareManifest();
        if (!current(ticket)) return;
        const items = await Promise.all(ordered.map(selection));
        if (!current(ticket)) return;
        const report = await api('/api/owner-archive', {
          mode: 'verify_manifest', manifest, manifest_sha256: digest, names, series: items
        });
        if (!current(ticket)) return;
        if (report.kind !== manifestKind || report.entries !== items.length || report.manifest_sha256 !== digest) {
          throw new Error();
        }
        if (files) {
          resetExchange(ordered);
        } else {
          await saveAsFallback(new Blob([manifest], {type: 'application/json'}), 'scenario.json');
          if (!current(ticket)) return;
          status.textContent = exchange('manifestSaved', {count: items.length});
          output.append(node('pre', '', digest));
        }
      } catch {
        if (current(ticket)) update(exchange('manifestFailed'));
      } finally {
        if (current(ticket)) actions(false);
      }
    }

    expected.addEventListener('input', () => update());
    open.addEventListener('click', () => picker.click());
    picker.addEventListener('change', () => {
      const files = Array.from(picker.files);
      picker.value = '';
      if (!open.disabled && files.length) verifyManifest(files);
    });
    save.addEventListener('click', () => verifyManifest());

    async function inspect(replayAll) {
      if (replayAll && !window.confirm(exchange('allConfirm', {count: series.length}))) return;
      const ticket = ++revision;
      actions(true);
      output.replaceChildren();
      status.textContent = label('busy');
      try {
        const items = await Promise.all((compare.checked ? [first, second] : series).map(snapshot).map(selection));
        if (!current(ticket)) return;
        if (replayAll) {
          const selection_sha256 = await binding(items, 'all');
          if (!current(ticket)) return;
          const report = await api('/api/owner-archive', {
            mode: 'replay_all', series: items, selection_sha256, confirm_replay: true
          });
          if (current(ticket)) showReplay(items, report);
          return;
        }
        const [before, after] = items;
        const multiple = series.length > 1;
        const source = multiple ? {series: items} : {before, after};
        const report = await api('/api/owner-archive', {mode: 'exchange', ...source});
        if (!current(ticket)) return;
        if (multiple) {
          showSeries(items, report.entries);
        } else {
          if (!after) offerReplay(before, report.before);
          showExchange(report, output, status);
        }
      } catch {
        if (current(ticket)) update(exchange(replayAll ? 'allFailed' : 'invalid'));
      } finally {
        if (current(ticket)) actions(false);
      }
    }
    submit.addEventListener('click', () => inspect(false));
    all.addEventListener('click', () => inspect(true));
    inspector.replaceChildren(node('summary', '', exchange('title')), node('section', 'card',
      node('p', 'hint', exchange('intro')), node('p', 'hint', exchange('hint')), first.row,
      extra, node('p', 'hint', exchange('seriesHint')), node('div', 'button-row', add, remove),
      node('label', 'check', compare, exchange('second')), second.row,
      node('div', 'button-row', submit, all, save, clear), load, status, output));
    update(restored.length ? exchange('manifestOpened', {count: restored.length}) : '');
  }

  function resetPanels() {
    reset();
    resetFields();
    resetExchange();
    resetRecheck();
  }
  document.addEventListener('pwb:language', resetPanels);
  document.addEventListener('pwb:tab', () => { if (currentTab !== 'results') resetPanels(); });
  window.addEventListener('pagehide', resetPanels);
  resetPanels();
})();
