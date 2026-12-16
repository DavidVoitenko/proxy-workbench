(() => {
  'use strict';
  const anchor = document.getElementById('open-target-health');
  if (!anchor) return;
  const label = (key, values) => uiLabel('outage.' + key, values);
  const post = payload => api('/api/outage-retry', payload);
  const stamp = time => new Date(time * 1000).toLocaleString(lang);
  const reasons = ['rate', 'cooldown', 'none', 'limit', 'profile', 'worker', 'busy', 'duplicate', 'changed'];
  const refusal = (code, until) => label(reasons.includes(code) && (code !== 'cooldown' || until)
    ? code : 'unavailable', {until:until ? stamp(until) : ''});
  function node(tag, name, ...children) {
    const item = document.createElement(tag);
    if (name) item.className = name;
    item.append(...children);
    return item;
  }
  function button(id) {
    const item = node('button', 'button light chip');
    item.type = 'button';
    item.id = id;
    return item;
  }

  const open = button('open-outage-retry');
  const dialog = node('dialog');
  dialog.id = 'outage-retry-dialog';
  dialog.setAttribute('aria-labelledby', 'outage-title');
  open.setAttribute('aria-haspopup', 'dialog');
  open.setAttribute('aria-controls', dialog.id);
  const title = node('h2'), close = button('outage-close');
  title.id = 'outage-title';
  const hint = node('p', 'hint'), source = node('span'), select = node('select', 'compact-select');
  select.id = 'outage-job';
  const refresh = button('outage-refresh'), queue = button('outage-queue');
  const report = node('div'), status = node('p', 'hint');
  status.id = 'outage-status';
  status.setAttribute('role', 'status');
  dialog.append(node('div', 'dialog-heading', title, close), hint,
    node('div', 'button-row', node('label', '', source, select), refresh), report, status, queue);
  anchor.after(open);
  document.body.append(dialog);
  let generation = 0, review = null;
  function labels() {
    open.textContent = title.textContent = label('open');
    hint.textContent = label('hint');
    source.textContent = label('source');
    close.textContent = t('common.close');
    refresh.textContent = t('common.refresh');
    queue.textContent = label('queue');
  }
  function progress(row) {
    return label('progress', {job:row.job_id, state:row.state, done:row.finished, total:row.total});
  }
  function render(row) {
    const {counts, limits, retry} = row;
    report.replaceChildren(node('h3', '', label('profileInfo', row)));
    if (row.stop_status) report.append(node('p', 'hint', label('interrupted', {status:row.stop_status})));
    const values = node('dl');
    for (const [key, text] of [
      ['http_502','HTTP 502'], ['http_503','HTTP 503'], ['http_504','HTTP 504'], ['rate_limit','HTTP 429'],
      ...['passed','transport','pending','other','excluded'].map(key => [key, label(key)])]) {
      values.append(node('dt', '', text), node('dd', '', fmt(counts[key])));
    }
    report.append(values, node('strong', '', label('eligible') + ' · ' + fmt(row.eligible)));
    if (retry) {
      report.append(node('p', '', progress(retry)));
      if (Number.isInteger(retry.passed)) report.append(node('p', '', label('passed') + ' · ' + fmt(retry.passed)));
      if (retry.stop_status) report.append(node('p', 'hint', label('interrupted', {status:retry.stop_status})));
    }
    if (row.reason) {
      status.textContent = refusal(row.reason, row.until);
      return;
    }
    if (!row.approval || !row.eligible) throw new Error();
    report.append(node('p', 'hint', label('limits', {
      requests:row.requests, seconds:limits.max_seconds, bytes:fmt(limits.max_bytes)
    })));
    status.textContent = '';
    review = row;
    queue.hidden = false;
  }
  async function load(list) {
    const ticket = ++generation;
    const selected = select.value;
    review = null;
    queue.hidden = select.disabled = refresh.disabled = true;
    status.textContent = uiLabel('personal.working');
    report.replaceChildren();
    try {
      if (list) {
        const data = await post({action:'list'});
        if (ticket !== generation || !dialog.open) return;
        select.replaceChildren(...data.jobs.map(row => new Option(
          stamp(row.created_at) + ' · ' + row.job_id, row.job_id)));
        if (data.jobs.some(row => row.job_id === selected)) select.value = selected;
      }
      if (!select.value) {
        status.textContent = label('empty');
        return;
      }
      const row = await post({action:'review', job_id:select.value});
      if (ticket !== generation || !dialog.open || row.job_id !== select.value) return;
      render(row);
    } catch (error) {
      if (ticket === generation) status.textContent = refusal(error?.code);
    } finally {
      if (ticket === generation) {
        select.disabled = !select.value;
        queue.disabled = refresh.disabled = false;
      }
    }
  }
  queue.onclick = async () => {
    const accepted = review;
    if (!accepted || queue.disabled || accepted.job_id !== select.value || !dialog.open) return;
    if (!window.confirm(label('confirm', {...accepted, count:accepted.eligible}))) return;
    const ticket = ++generation;
    review = null;
    queue.hidden = select.disabled = refresh.disabled = true;
    status.textContent = uiLabel('personal.working');
    try {
      const child = await post({action:'queue', job_id:accepted.job_id,
        approval:accepted.approval, confirm:true});
      if (ticket === generation && dialog.open) status.textContent = progress(child);
    } catch (error) {
      if (ticket === generation) status.textContent = refusal(error?.code);
    } finally {
      if (ticket === generation) select.disabled = refresh.disabled = false;
    }
  };
  open.onclick = () => {
    if (dialog.open) return;
    dialog.showModal();
    load(true);
  };
  dialog.addEventListener('close', () => {
    ++generation;
    review = null;
    report.replaceChildren();
    select.replaceChildren();
    status.textContent = '';
  });
  close.onclick = () => dialog.close();
  select.onchange = () => load(false);
  refresh.onclick = () => load(true);
  document.addEventListener('pwb:language', () => {
    dialog.close();
    labels();
  });
  labels();
})();
