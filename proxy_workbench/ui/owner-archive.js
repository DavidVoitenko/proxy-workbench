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

  document.addEventListener('pwb:language', reset);
  document.addEventListener('pwb:tab', () => { if (currentTab !== 'results') reset(); });
  window.addEventListener('pagehide', reset);
  reset();
})();
