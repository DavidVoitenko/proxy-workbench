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
      for (const value of cells) row.insertCell().textContent = value;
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

  function resetPanels() {
    reset();
    resetFields();
    resetRecheck();
  }
  document.addEventListener('pwb:language', resetPanels);
  document.addEventListener('pwb:tab', () => { if (currentTab !== 'results') resetPanels(); });
  window.addEventListener('pagehide', resetPanels);
  resetPanels();
})();
