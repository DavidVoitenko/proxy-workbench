// Loaded after app.js. The queue redraws on paging, polling and language changes.
(() => {
  'use strict';
  const list = document.getElementById('jobs-list');
  if (!list || document.getElementById('desktop-batch')) return;
  const selected = new Map();
  const boxes = new Map();
  let busy = false, review = null, uncertain = null, report = null;

  function node(tag, className = '', text = '') {
    const element = document.createElement(tag);
    if (className) element.className = className;
    element.textContent = text;
    return element;
  }

  function button(onClick, primary = false) {
    const element = node('button', primary ? 'button primary' : 'button light chip');
    element.type = 'button';
    element.addEventListener('click', onClick);
    return element;
  }

  const panel = node('section');
  panel.id = 'desktop-batch';
  const bar = node('div', 'button-row');
  const choose = node('label', 'check-label');
  const all = node('input');
  all.type = 'checkbox';
  const allText = node('span');
  choose.append(all, allText);
  const count = node('span', 'badge subtle');
  const actions = {
    pause: button(() => ask('pause')),
    resume: button(() => ask('resume')),
    cancel: button(() => ask('cancel')),
  };
  const resend = button(() => ask(uncertain.action, uncertain));
  const notice = node('p', 'hint');
  notice.setAttribute('role', 'status');
  const outcome = node('details', 'advanced-accordion');
  const summary = node('summary');
  const results = node('ul');
  outcome.append(summary, results);
  bar.append(choose, count, ...Object.values(actions), resend);
  panel.append(bar, notice, outcome);
  list.before(panel);

  const dialog = node('dialog');
  const heading = node('h2');
  heading.id = 'desktop-batch-title';
  dialog.setAttribute('aria-labelledby', heading.id);
  const explain = node('p', 'hint');
  const preview = node('ul');
  const controls = node('div', 'button-row');
  const back = button(() => dialog.close());
  const confirm = button(submit, true);
  controls.append(back, confirm);
  dialog.append(heading, explain, preview, controls);
  document.body.append(dialog);
  dialog.addEventListener('close', () => { review = null; });

  function actionText(action) {
    if (action === 'pause') return uiLabel('batchDesk.pause');
    if (action === 'resume') return uiLabel('batchDesk.resume');
    return uiLabel('batchDesk.cancel');
  }

  function stateText(state) {
    if (state === 'created') return uiLabel('batchDesk.created');
    if (state === 'queued') return uiLabel('batchDesk.queued');
    if (state === 'running') return uiLabel('batchDesk.running');
    if (state === 'paused') return uiLabel('batchDesk.paused');
    if (state === 'cancelled') return uiLabel('batchDesk.cancelled');
    return uiLabel('batchDesk.unchanged');
  }

  function current(row) {
    return row && !row.cli_owned && ['created', 'queued', 'running', 'paused'].includes(row.state)
      && Number.isSafeInteger(row.progress?.last_seq) && row.progress.last_seq > 0
      && Number.isFinite(row.created_at);
  }

  function snapshot(row) {
    return {id: row.id, state: row.state, last_seq: row.progress.last_seq, created_at: row.created_at};
  }

  function same(item, row) {
    return current(row) && item.state === row.state && item.last_seq === row.progress.last_seq
      && item.created_at === row.created_at;
  }

  function update() {
    const n = selected.size;
    all.disabled = busy || !boxes.size;
    all.checked = n > 0 && n === boxes.size;
    all.indeterminate = n > 0 && n < boxes.size;
    count.textContent = uiLabel('batchDesk.selected', {count: n});
    for (const [id, box] of boxes) {
      box.disabled = busy;
      box.checked = selected.has(id);
    }
    for (const [action, control] of Object.entries(actions)) {
      control.disabled = busy || !n || ![...selected.values()].every(item =>
        JOB_ACTIONS[action].from.includes(item.state));
    }
    resend.hidden = !uncertain;
    resend.disabled = busy || !uncertain;
  }

  function mount() {
    const rows = new Map((jobsState.view?.jobs || []).map(row => [row.id, row]));
    boxes.clear();
    for (const card of list.querySelectorAll('.job-row[data-job-id]')) {
      const row = rows.get(card.dataset.jobId);
      if (!current(row)) continue;
      const cell = card.querySelector('.catalog-cell-source');
      if (!cell) continue;
      const box = node('input');
      box.type = 'checkbox';
      box.setAttribute('aria-label', uiLabel('batchDesk.choose', {id: row.id}));
      box.addEventListener('change', () => {
        if (box.checked) selected.set(row.id, snapshot(row));
        else selected.delete(row.id);
        update();
      });
      cell.prepend(box);
      boxes.set(row.id, box);
    }
    let dropped = false;
    for (const [id, item] of selected) {
      if (!boxes.has(id) || !same(item, rows.get(id))) {
        selected.delete(id);
        dropped = true;
      }
    }
    if (dropped && !busy) {
      if (dialog.open) dialog.close();
      notice.textContent = uiLabel('batchDesk.changed');
    }
    update();
  }

  all.addEventListener('change', () => {
    selected.clear();
    if (all.checked) {
      for (const row of jobsState.view?.jobs || []) {
        if (boxes.has(row.id) && current(row)) selected.set(row.id, snapshot(row));
      }
    }
    update();
  });

  function ask(action, previous) {
    if (busy || dialog.open || (!previous && actions[action].disabled)) return;
    const jobs = previous ? previous.jobs : [...selected.values()];
    if (!jobs.length) return;
    const requestId = previous?.request_id || Array.from(crypto.getRandomValues(new Uint8Array(16)),
      byte => byte.toString(16).padStart(2, '0')).join('');
    review = {action, jobs, request_id: requestId, confirm: true};
    heading.textContent = uiLabel('batchDesk.review', {action: actionText(action), count: jobs.length});
    explain.textContent = previous ? uiLabel('batchDesk.repeatNotice') :
      action === 'cancel' ? uiLabel('batchDesk.cancelNotice') : uiLabel('batchDesk.reviewNotice');
    preview.replaceChildren(...jobs.map(item => node('li', 'mono', item.id + ' · ' + stateText(item.state))));
    confirm.textContent = actionText(action);
    confirm.disabled = false;
    dialog.showModal();
    back.focus();
  }

  function resultText(item) {
    if (item.status === 200) return item.changed
      ? uiLabel('batchDesk.done', {state: stateText(item.state)}) : uiLabel('batchDesk.unchanged');
    if (item.status === 404) return uiLabel('batchDesk.missing');
    if (item.code === 'E_STALE_SELECTION') return uiLabel('batchDesk.stale');
    if (item.code === 'E_CONFLICT_REVISION') return uiLabel('batchDesk.owner');
    return uiLabel('batchDesk.conflict');
  }

  function showReport() {
    outcome.hidden = !report;
    if (!report) return;
    const changed = report.items.filter(item => item.status === 200 && item.changed).length;
    const refused = report.items.filter(item => item.status !== 200).length;
    summary.textContent = uiLabel('batchDesk.summary', {
      action: actionText(report.action), count: report.items.length, changed, refused,
    });
    results.replaceChildren(...report.items.map(item => node('li', '', item.job_id + ' · ' + resultText(item))));
  }

  async function submit() {
    if (busy || !review || !dialog.open) return;
    const command = review;
    review = null;
    busy = true;
    confirm.disabled = true;
    dialog.close();
    selected.clear();
    report = null;
    showReport();
    update();
    notice.textContent = uiLabel('batchDesk.working');
    try {
      const reply = await api('/api/desktop-batch', command);
      if (reply?.error === 'invalid_request' || reply?.error === 'request_conflict') {
        uncertain = null;
        notice.textContent = uiLabel('batchDesk.changed');
      } else {
        if (reply?.action !== command.action || !Array.isArray(reply.items)
            || reply.items.length !== command.jobs.length
            || reply.items.some((item, i) => item?.job_id !== command.jobs[i].id
              || ![200, 404, 409].includes(item.status))) throw new Error();
        report = reply;
        uncertain = null;
        showReport();
        outcome.open = true;
        notice.textContent = summary.textContent;
      }
    } catch {
      // Only a second explicit confirmation may send the same request again.
      uncertain = command;
      notice.textContent = uiLabel('batchDesk.unknown');
    } finally {
      try { await loadJobs(); } finally {
        busy = false;
        update();
      }
    }
  }

  function labels() {
    allText.textContent = uiLabel('batchDesk.page');
    for (const [action, control] of Object.entries(actions)) control.textContent = actionText(action);
    back.textContent = uiLabel('batchDesk.back');
    resend.textContent = uiLabel('batchDesk.repeat');
    showReport();
    update();
  }

  new MutationObserver(mount).observe(list, {childList: true});
  document.addEventListener('pwb:language', () => {
    if (dialog.open) dialog.close();
    labels();
    notice.textContent = uncertain ? uiLabel('batchDesk.unknown') : report ? summary.textContent : '';
  });
  labels();
  mount();
})();
