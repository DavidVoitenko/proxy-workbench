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
  const protection = node('input'), protectText = node('span');
  protection.type = 'checkbox';
  protection.id = 'outage-protection';
  const report = node('div'), status = node('p', 'hint');
  status.id = 'outage-status';
  status.setAttribute('role', 'status');
  dialog.append(node('div', 'dialog-heading', title, close), hint,
    node('label', '', protection, protectText),
    node('div', 'button-row', node('label', '', source, select), refresh), report, status, queue);
  anchor.after(open);
  document.body.append(dialog);
  let generation = 0, review = null;
  function labels() {
    open.textContent = title.textContent = label('open');
    hint.textContent = label('scope');
    protectText.textContent = label('protect');
    source.textContent = label('source');
    close.textContent = t('common.close');
    refresh.textContent = t('common.refresh');
    queue.textContent = label('queue');
  }
  function progress(row) {
    return label('progress', {job:row.job_id, state:row.state, done:row.finished, total:row.total});
  }
  function serviceFinding(series, run, index, number) {
    const {finding, event} = series.windows[number];
    const parts = [];
    if (event) parts.push(uiLabel('failures.' + event));
    if (finding === 'pending') parts.push(uiLabel('batchHealth.pending'));
    else if (finding === 'transport') parts.push(label('transport'));
    else if (finding === 'rate_limit') parts.push(uiLabel('failures.pause'));
    else if (!finding.startsWith('http_') && event !== 'recovery') parts.push(uiLabel('failures.' + finding));
    for (const [status, count] of Object.entries(run.refusals?.[index] || {})) {
      parts.push('HTTP ' + status + ' × ' + fmt(count));
    }
    return parts.join(' · ');
  }
  function showSegments(row) {
    report.append(node('p', '', progress(row)));
    const remaining = row.remaining;
    if (Object.keys(remaining).length) {
      const value = n => Number.isFinite(n) ? fmt(n) : '—';
      report.append(node('p', 'hint', label('balance', {requests:value(remaining.requests),
        bytes:value(remaining.bytes), seconds:value(remaining.seconds == null ? null : Math.floor(remaining.seconds))})));
    }
    report.append(node('h4', '', uiLabel('batchHealth.httpsServices')));
    if (row.windows.length > 1 && row.service_history.some(series => series.incidents)) {
      const timeline = node('ul');
      row.service_history.forEach(({incidents, recoveries}, i) => {
        timeline.append(node('li', '', uiLabel('failures.historyTarget', {
          n:i + 1, incidents, recoveries, recurrences:Math.max(0, incidents - 1)
        })));
      });
      report.append(timeline);
    }
    for (let number = row.windows.length - 1; number >= 0; number--) {
      const w = row.windows[number];
      const segment = node('details');
      segment.open = w === row.windows.at(-1);
      segment.dataset.interruption = w.reason;
      const service = number => t('targetHealth.service', {number});
      const finding = w.status ? service(w.target + 1) + ' · HTTP ' + w.status :
        uiLabel(({NETWORK_UNCERTAIN:'attempt.kind.timeout',LOCAL_NETWORK_UNAVAILABLE:'failures.device_network',
          INCONCLUSIVE:'batchHealth.httpsUnclear',complete:'traffic.completed',partial:'family.interrupted'})[w.reason]);
      segment.append(node('summary', '', label('interval', {offset:fmt(w.offset), finding,
        checked:fmt(w.checked), pending:fmt(w.pending)})));
      if (w.reason === 'NETWORK_UNCERTAIN') segment.append(node('p', '', uiLabel('resumeOwn.uncertain')));
      if (w.pending) segment.append(node('p', '', uiLabel('batchHealth.stopScope', {count:w.pending})));
      if (w.reason === 'LOCAL_NETWORK_UNAVAILABLE') segment.append(node('p', '', uiLabel('batchHealth.check_network')));
      if (w.status) segment.append(node('p', '', uiLabel(w.status === 429 ? 'outage.rate' : 'batchHealth.review_service')));
      if (w.failed_item) segment.append(node('p', '', label('isolated', {item:w.failed_item})));
      const services = node('ul');
      w.services.forEach((counts, i) => {
        const outcome = serviceFinding(row.service_history[i], w, i, number);
        services.append(node('li', '', node('strong', '', service(i + 1) + ' · ' + outcome),
          node('div', 'hint', label('attempts', counts))));
      });
      segment.append(services);
      report.append(segment);
    }
    if (row.reason === 'wait') status.textContent = label('wait', {until:stamp(row.until)});
    else if (row.reason === 'spent') status.textContent = uiLabel('failure.E_LIMIT_BUDGET.title');
    else status.textContent = row.reason ? refusal(row.reason) : '';
    if (row.state === 'paused' && Number.isInteger(row.resume_seq)) {
      queue.textContent = uiLabel('resumeOwn.resume');
      queue.hidden = false;
      review = row;
    }
  }
  function render(row) {
    const {counts, limits, retry} = row;
    report.replaceChildren(node('h3', '', label('profileInfo', row)));
    if (row.windows) return showSegments(row);
    queue.textContent = label('queue');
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
    queue.hidden = select.disabled = refresh.disabled = protection.disabled = true;
    status.textContent = uiLabel('personal.working');
    report.replaceChildren();
    try {
      if (list) {
        const data = await post({action:'list'});
        if (ticket !== generation || !dialog.open) return;
        protection.checked = data.enabled === true;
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
        queue.disabled = refresh.disabled = protection.disabled = false;
      }
    }
  }
  protection.onchange = async () => {
    const ticket = generation;
    const enabled = protection.checked;
    protection.disabled = true;
    try {
      const saved = await post({action:'protection', enabled});
      if (saved.enabled !== enabled) throw new Error();
    } catch (error) {
      if (ticket === generation) {
        protection.checked = !enabled;
        status.textContent = refusal(error?.code);
      }
    } finally {
      if (ticket === generation) protection.disabled = false;
    }
  };
  queue.onclick = async () => {
    const accepted = review;
    if (!accepted || queue.disabled || accepted.job_id !== select.value || !dialog.open) return;
    const resume = Number.isInteger(accepted.resume_seq);
    const message = resume ? t('jobs.confirmResume', {id:accepted.job_id, counts:t('jobs.resumeProgress',
      {finished:accepted.finished, total:accepted.total, left:accepted.total-accepted.finished})}) :
      label('confirm', {...accepted, count:accepted.eligible});
    if (!window.confirm(message)) return;
    const ticket = ++generation;
    review = null;
    queue.hidden = select.disabled = refresh.disabled = protection.disabled = true;
    status.textContent = uiLabel('personal.working');
    try {
      const child = resume ? (await api('/api/jobs/action', {action:'resume', id:accepted.job_id,
        expected_seq:accepted.resume_seq})).progress : await post({action:'queue', job_id:accepted.job_id,
        approval:accepted.approval, confirm:true});
      if (ticket === generation && dialog.open) status.textContent = progress(child);
    } catch (error) {
      if (ticket === generation) status.textContent = refusal(error?.code);
    } finally {
      if (ticket === generation) select.disabled = refresh.disabled = protection.disabled = false;
    }
  };
  open.onclick = () => {
    if (dialog.open) return;
    dialog.showModal();
    load(true);
  };
  dialog.addEventListener('close', () => {
    if (dialog.open) return;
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
