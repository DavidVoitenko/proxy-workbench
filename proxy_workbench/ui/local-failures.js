(() => {
  'use strict';
  const launch = document.getElementById('open-local-failures');
  const dialog = document.getElementById('local-failures-dialog');
  if (!launch || !dialog) return;
  const path = '/api/results/local-failures';
  const text = key => uiLabel('failures.' + key);
  const filters = ['blocked', 'proxy_auth', 'rate_limit', 'transport_error', 'http_5xx',
    'hash_mismatch', 'other', 'unavailable'];
  const reason = key => key === 'unavailable' ? text(key) :
    key === 'other' ? t('targetHealth.other') : t('filter.' + key);
  const stamp = at => new Date(at * 1000).toLocaleString(lang);
  const limit = 25;
  let revision = 0;
  function node(tag, name, ...children) {
    const item = document.createElement(tag);
    if (name) item.className = name;
    item.append(...children);
    return item;
  }
  function button(title, fn) {
    const b = node('button', 'button light chip', title);
    b.type = 'button';
    b.addEventListener('click', fn);
    return b;
  }
  async function show() {
    const id = ++revision;
    const title = node('h2', '', text('title'));
    title.id = 'local-failures-title';
    const close = button(t('common.close'), () => dialog.close());
    const jobs = node('select', ''), controls = node('div', 'button-row');
    const status = node('p', 'hint'), results = node('div', 'table-wrap'), pager = node('div', 'button-row');
    status.setAttribute('role', 'status');
    status.textContent = uiLabel('provider.loading');
    jobs.disabled = true;
    dialog.replaceChildren(node('div', 'dialog-heading', title, close), node('p', 'hint', text('hint')),
      node('div', 'button-row', node('label', '', text('job'), jobs), button(t('common.refresh'), show)),
      controls, status, results, pager);
    if (!dialog.open) dialog.showModal();
    try {
      const report = await api(path, {});
      if (!dialog.open || id !== revision) return;
      for (const job of report.jobs) {
        jobs.append(new Option(stamp(job.created_at) + ' · ' + job.kind + ' · ' + job.job_id.slice(-8), job.job_id));
      }
      if (!report.jobs.length) { status.textContent = text('empty'); return; }
      jobs.disabled = false;
    } catch {
      if (id === revision) status.textContent = text('failed');
      return;
    }
    const choices = new Map();
    for (const key of ['', ...filters]) {
      const b = button(key ? reason(key) : text('all'), () => load(key));
      b.dataset.reason = key;
      controls.append(b);
      choices.set(key, b);
    }
    async function load(quick = '', offset = 0) {
      const ticket = ++revision, job_id = jobs.value;
      results.replaceChildren();
      pager.replaceChildren();
      for (const [k,b] of choices) {
        b.textContent = k ? reason(k) : text('all');
        b.setAttribute('aria-pressed', String(k === quick));
      }
      status.textContent = uiLabel('provider.loading');
      try {
        const data = await api(path, {job_id, quick, offset, limit}, {timeoutMs:60000});
        if (!dialog.open || ticket !== revision) return;
        if (data.job_id !== job_id || data.quick !== quick || data.offset !== offset) throw new Error();
        for (const key of filters) choices.get(key).textContent = reason(key) + ' · ' + fmt(data.counts[key]);
        const end = offset + data.rows.length;
        const range = data.total ? fmt(offset + 1) + '–' + fmt(end) + ' / ' + fmt(data.total)
          : uiLabel('traffic.noEntriesYet');
        status.textContent = (data.rate_limited ? text('limited') + ' ' : '') + range;
        if (!data.rows.length) return;
        const line = (tag, cells) => node('tr', '', ...cells.map(value => node(tag, '', value)));
        const headers = [text('item'), uiLabel('traffic.localTime'), uiLabel('traffic.attempts'), t('targetHealth.reasons')];
        results.append(node('table', 'imp-table', node('thead', '', line('th', headers)),
          node('tbody', '', ...data.rows.map(r => line('td', [fmt(r.item), r.checked_at ? stamp(r.checked_at) : '—',
            fmt(r.attempts), r.reasons.map(reason).join(' · ')])))));
        if (data.total > limit) {
          const prev = button(uiLabel('traffic.previous'), () => load(quick, offset - limit));
          const next = button(uiLabel('traffic.next'), () => load(quick, end));
          prev.disabled = !offset;
          next.disabled = end >= data.total;
          pager.append(prev, next);
        }
      } catch {
        if (ticket === revision) {
          status.textContent = text('failed');
          results.replaceChildren();
        }
      }
    }
    jobs.addEventListener('change', () => load());
    await load();
  }
  function reset() {
    ++revision;
    if (dialog.open) dialog.close();
    dialog.replaceChildren();
    launch.textContent = text('title');
    launch.hidden = false;
  }
  dialog.addEventListener('close', () => { if (!dialog.open) reset(); });
  launch.addEventListener('click', show);
  document.addEventListener('pwb:language', reset);
  document.addEventListener('pwb:tab', () => { if (currentTab !== 'results') reset(); });
  window.addEventListener('pagehide', reset);
  reset();
})();
