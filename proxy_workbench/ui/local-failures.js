(() => {
  'use strict';
  const launch = document.getElementById('open-local-failures');
  const dialog = document.getElementById('local-failures-dialog');
  if (!launch || !dialog) return;
  const path = '/api/results/local-failures';
  const text = key => uiLabel('failures.' + key);
  const comparisons = ['reference_changed', 'reference_unverified'];
  const filters = [...comparisons, 'blocked', 'proxy_auth', 'rate_limit', 'transport_error', 'http_5xx',
    'hash_mismatch', 'other', 'unavailable'];
  const reason = key => comparisons.includes(key) ? quickFilterLabel(key) :
    key === 'unavailable' ? text(key) :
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
  const explainLabel = (key, values) => uiLabel('attempt.' + key, values);
  const ms = value => t('unit.ms', {value:fmt(value)});
  function describe(data) {
    const verdict = [explainLabel('verdict.' + data.verdict)];
    if (data.kind !== 'passed') verdict.push(explainLabel('kind.' + data.kind));
    if (data.owner) verdict.push(explainLabel('origin') + ' · ' + explainLabel('owner.' + data.owner));
    if (data.status != null) verdict.push('HTTP ' + data.status);
    if (data.proxy_status != null) verdict.push(explainLabel('owner.proxy') + ' HTTP ' + data.proxy_status);
    if (data.total_ms != null) verdict.push(ms(data.total_ms));
    if (data.integrity) verdict.push(explainLabel('integrity.' + data.integrity));
    const steps = data.stages.map(step => {
      const fields = [explainLabel('stage.' + step.stage), explainLabel('state.' + step.status)];
      if (step.duration_ms != null) fields.push(explainLabel('duration') + ' ' + ms(step.duration_ms));
      if (step.elapsed_ms != null) fields.push(explainLabel('elapsed') + ' ' + ms(step.elapsed_ms));
      return node('li', '', fields.join(' · '));
    });
    return [node('p', '', verdict.join(' · ')), node('ol', '', ...steps), node('p', 'hint', explainLabel('capped'))];
  }
  function localExplanation(selection, current) {
    const label = key => explainLabel('ai.' + key);
    const local = key => uiLabel('localReason.' + key);
    const output = node('div', '');
    output.setAttribute('role', 'status');
    const language = lang === 'ru' ? 'ru' : 'en';
    const backend = node('select', '');
    backend.append(new Option(local('apple'), 'apple_foundation_models'), new Option(local('ollama'), 'ollama'));
    const model = node('input', '');
    model.type = 'text';
    model.autocomplete = 'off';
    model.spellcheck = false;
    model.autocapitalize = 'none';
    model.placeholder = local('example');
    model.maxLength = 96;
    const modelField = node('label', '', local('model'), model);
    const note = node('p', 'hint');
    const resetChoice = () => {
      const ollama = backend.value === 'ollama';
      modelField.hidden = !ollama;
      model.disabled = !ollama;
      note.textContent = (ollama ? local('scope') : label('scope')) +
        (lang === language ? '' : ' ' + label('language'));
      output.replaceChildren();
      ask.textContent = ollama ? local('ask') : label('ask');
    };
    const ask = button(label('ask'), async () => {
      if (!current() || ask.disabled) return;
      const engine = backend.value;
      const ollama = engine === 'ollama';
      const payload = {...selection, lang:language};
      if (ollama) {
        const tag = model.value.trim();
        if (!/^[a-z0-9][a-z0-9._-]{0,62}:[a-z0-9][a-z0-9._-]{0,31}$/.test(tag) ||
            /cloud|remote|\.\./.test(tag)) {
          output.textContent = local('invalid');
          model.focus();
          return;
        }
        Object.assign(payload, {backend:engine, model:tag});
      }
      backend.disabled = model.disabled = true;
      ask.disabled = true;
      output.textContent = label('wait');
      try {
        const data = await api('/api/results/local-explanation', payload, {timeoutMs:22000});
        if (!current()) return;
        if (data.schema !== 'proxy-workbench/local-explanation' || data.version !== 1 ||
            data.action !== 'explain' || data.lang !== language || data.backend !== engine ||
            (ollama ? data.transport !== 'loopback' || data.external_network_used !== false :
              data.network_used !== false)) throw new Error();
        const fallback = data.ok === false && (!ollama || data.available === false) &&
          data.explanation === null && !!data.fallback;
        if (!fallback && data.ok === false && data.available === false) {
          output.textContent = label('unavailable');
          return;
        }
        const {probable_cause, safe_hint} = (fallback ? data.fallback : data.explanation) || {};
        if ((!fallback && (data.ok !== true || data.available !== true)) ||
            ![probable_cause, safe_hint].every(value => typeof value === 'string' && value.trim() && value.length <= 800))
          throw new Error();
        const localizedFallback = fallback && language !== lang;
        if (fallback && !ollama) {
          const message = language === lang && typeof data.message === 'string' ? data.message : label('unavailable');
          output.replaceChildren(node('p', '', message), node('strong', '', local('fallback')),
            node('p', '', localizedFallback ? failureDescription(data.code, true) : safe_hint));
          return;
        }
        output.replaceChildren(...(fallback ? [node('p', '', label('unavailable')), node('strong', '', local('fallback'))] :
          ollama ? [node('p', 'hint', local('selected'))] : []),
          node('h4', '', label('cause')), node('p', '', localizedFallback ? failureDescription(data.code) : probable_cause),
          node('h4', '', label('hint')), node('p', '', localizedFallback ? failureDescription(data.code, true) : safe_hint),
          node('p', 'hint', label('warning')));
      } catch (error) {
        if (current()) output.textContent = error?.code === 'explanation_busy' ? label('busy') :
          ollama ? local('failed') : label('unavailable');
      } finally {
        if (current()) {
          backend.disabled = false;
          model.disabled = !ollama;
          ask.textContent = label('retry');
          ask.disabled = false;
        }
      }
    });
    backend.addEventListener('change', resetChoice);
    model.addEventListener('input', resetChoice);
    resetChoice();
    return node('section', '', node('div', 'button-row', node('label', '', local('engine'), backend), modelField),
      note, ask, output);
  }
  const controlLabel = (key, values) => uiLabel('directControl.' + key, values);
  function directCheck(selection, current, refresh) {
    const route = '/api/results/direct-control';
    const panel = node('section');
    const status = node('div');
    status.setAttribute('role', 'status');
    function failed(error) {
      if (!current()) return;
      const code = error?.code;
      const known = ['control_preview','control_changed','control_unavailable','control_busy','control_exists',
        'control_first','control_expired','control_target','control_dns','control_address','control_unsaved'];
      status.replaceChildren(controlLabel(known.includes(code) ? code : 'unknown'));
      preview.disabled = false;
    }
    const preview = button(controlLabel('preview'), async () => {
      if (!current() || preview.disabled) return;
      preview.disabled = true;
      status.textContent = uiLabel('provider.loading');
      try {
        const start = performance.now();
        const data = await api(route, {...selection, action:'preview'});
        if (!current()) return;
        const remaining = data.expires_ms - (performance.now() - start);
        if (!(remaining > 0 && remaining <= 30000)) return failed({code:'control_preview'});
        const owner = node('input');
        owner.type = 'checkbox';
        owner.autocomplete = 'off';
        const run = button(controlLabel('run'), async () => {
          if (!current() || !owner.checked || run.disabled) return;
          run.disabled = true;
          clearTimeout(timer);
          status.textContent = controlLabel('wait');
          try {
            const result = await api(route, {...selection, action:'run', preview_token:data.preview_token,
              owner:owner.checked, confirm:true});
            if (!current()) return;
            if (result.saved !== true) throw new Error();
            await refresh(result);
          } catch (error) { failed(error); }
        });
        run.disabled = true;
        owner.addEventListener('change', () => { run.disabled = !owner.checked; });
        const timer = setTimeout(() => failed({code:'control_preview'}), remaining);
        const info = controlLabel('target', {revision:fmt(data.revision), seconds:fmt(Math.ceil(remaining / 1000))});
        status.replaceChildren(node('p', '', info), node('code', '', data.target),
          node('p', '', controlLabel('warning')),
          node('div', 'button-row', node('label', '', owner, controlLabel('owner')), run));
      } catch (error) { failed(error); }
    });
    panel.append(preview, status);
    return panel;
  }
  async function show(initial = '') {
    const id = ++revision;
    const title = node('h2', '', text('title'));
    title.id = 'local-failures-title';
    const close = button(t('common.close'), () => dialog.close());
    const jobs = node('select', ''), controls = node('div', 'button-row');
    const status = node('p', 'hint'), results = node('div', 'table-wrap'), pager = node('div', 'button-row');
    status.setAttribute('role', 'status');
    status.textContent = uiLabel('provider.loading');
    jobs.disabled = true;
    dialog.replaceChildren(node('div', 'dialog-heading', title, close), node('p', 'hint', controlLabel('hint')),
      node('div', 'button-row', node('label', '', text('job'), jobs), button(t('common.refresh'), () => show(initial))),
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
    const detail = node('section', '');
    detail.id = 'local-attempt-detail';
    detail.tabIndex = -1;
    detail.hidden = true;
    results.before(detail);
    let request = 0;
    function hideAttempt() {
      ++request;
      detail.hidden = true;
      detail.replaceChildren();
    }
    function historyButton(row, ticket, job_id) {
      const label = (name, args) => uiLabel('failures.' + name, args);
      const show = button(text('history'), async () => {
        const serial = ++request;
        const current = () => serial === request && ticket === revision && dialog.open && jobs.value === job_id;
        const title = node('h3', '', label('historyTitle', {item:fmt(row.item)}));
        const dismiss = button(t('common.close'), () => { hideAttempt(); show.focus(); });
        const content = node('div', '', uiLabel('provider.loading'));
        content.setAttribute('role', 'status');
        detail.replaceChildren(node('div', 'dialog-heading', title, dismiss), content);
        detail.hidden = false;
        detail.focus();
        async function refresh(direct) {
          try {
            const report = await api(path, {job_id, item:row.item, recovery:true});
            if (!current()) return;
            content.replaceChildren(node('p', 'hint', text('scope')),
              node('p', '', label('historyCount', {used:fmt(report.used), total:fmt(report.total)})));
            if (direct) {
              const result = direct.status == null ? controlLabel('noStatus') : 'HTTP ' + direct.status;
              content.append(node('p', '', result + ' · ' + controlLabel('saved')));
            } else {
              content.append(directCheck({job_id, item:row.item}, current, refresh));
            }
            for (const target of report.targets) {
              const heading = label('historyTarget', {n:fmt(target.target), incidents:fmt(target.incidents),
                recoveries:fmt(target.recoveries), recurrences:fmt(target.recurrences)});
              const list = node('ol');
              let episode = 0;
              for (const win of target.windows) {
                const fields = [label('atOffset', {seconds:fmt(win.offset)})];
                if (win.selected) fields.push(text('anchor'));
                if (win.event === 'recovery') {
                  const delay = target.episodes[episode++]?.time_to_recovery_s;
                  fields.push(delay == null ? text('recovery') : label('recoveredAfter', {seconds:fmt(delay)}));
                } else {
                  if (win.event) fields.push(text(win.event));
                  const name = {repeated_interruption:'interruption', rate_limit:'pause'}[win.finding] || win.finding;
                  fields.push(/^http_50[234]$/.test(name) ? 'HTTP ' + name.slice(5) : text(name));
                }
                const cause = {target:'pairedTarget', path:'pairedConnection', device_network:'pairedDevice'}[win.cause];
                if (win.direct === 'passed') {
                  fields.push(text(win.service_event === 'recovery' ? 'pairedRecovery' : 'pairedPass'));
                } else if (cause) {
                  fields.push(text(cause));
                } else if (win.finding !== 'passed') {
                  fields.push(text(win.missing ? 'pairedMissing' : 'pairedUnknown'));
                }
                list.append(node('li', '', fields.join(' · ')));
              }
              content.append(node('h4', '', heading), list);
            }
          } catch {
            if (current()) content.textContent = text('historyGone');
          }
        }
        await refresh();
      });
      show.setAttribute('aria-controls', detail.id);
      show.dataset.recovery = String(row.item);
      return show;
    }
    function picker(row, ticket, job_id) {
      if (!row.attempt_numbers?.length) return '—';
      const numbers = node('select', '');
      for (const n of row.attempt_numbers) numbers.append(new Option(fmt(n), String(n)));
      numbers.setAttribute('aria-label', explainLabel('pick') + ' · ' + text('item') + ' ' + fmt(row.item));
      numbers.addEventListener('change', hideAttempt);
      const open = button(explainLabel('open'), async () => {
        const serial = ++request;
        const attempt = Number(numbers.value);
        const heading = node('h3', '', explainLabel('title', {row:fmt(row.item), attempt:fmt(attempt)}));
        const dismiss = button(t('common.close'), () => { hideAttempt(); open.focus(); });
        const content = node('div', '', uiLabel('provider.loading'));
        content.setAttribute('role', 'status');
        detail.replaceChildren(node('div', 'dialog-heading', heading, dismiss), content);
        detail.hidden = false;
        detail.focus();
        const current = () => serial === request && ticket === revision && dialog.open && jobs.value === job_id;
        try {
          const data = await api(path, {job_id, item:row.item, attempt});
          if (!current()) return;
          content.replaceChildren(...describe(data));
          if (data.kind !== 'passed' && data.verdict !== 'positive') {
            content.append(localExplanation({job_id, item:row.item, attempt}, current));
          }
        } catch {
          if (current()) content.textContent = explainLabel('gone');
        }
      });
      open.setAttribute('aria-controls', detail.id);
      return node('div', 'button-row', numbers, open, historyButton(row, ticket, job_id));
    }
    for (const key of ['', ...filters]) {
      const b = button(key ? reason(key) : text('all'), () => load(key));
      b.dataset.reason = key;
      b.hidden = comparisons.includes(key);
      controls.append(b);
      choices.set(key, b);
    }
    async function load(quick = '', offset = 0) {
      const ticket = ++revision, job_id = jobs.value;
      hideAttempt();
      results.replaceChildren();
      pager.replaceChildren();
      for (const [k,b] of choices) {
        b.textContent = k ? reason(k) : text('all');
        b.setAttribute('aria-pressed', String(k === quick));
      }
      status.textContent = uiLabel('provider.loading');
      try {
        const data = await api(path, {job_id, quick, offset, limit, include_attempts:true}, {timeoutMs:60000});
        if (!dialog.open || ticket !== revision) return;
        if (data.job_id !== job_id || data.quick !== quick || data.offset !== offset) throw new Error();
        for (const key of filters) {
          const choice = choices.get(key);
          choice.hidden = comparisons.includes(key) && key !== quick && !data.counts[key];
          choice.textContent = reason(key) + ' · ' + fmt(data.counts[key] || 0);
        }
        const end = offset + data.rows.length;
        const range = data.total ? fmt(offset + 1) + '–' + fmt(end) + ' / ' + fmt(data.total)
          : uiLabel('traffic.noEntriesYet');
        status.textContent = (data.rate_limited ? text('limited') + ' ' : '') + range;
        if (!data.rows.length) return;
        if (data.rows.some(row => row.reference_state)) {
          results.append(node('p', 'hint', uiLabel('verify.info')));
        }
        const line = (tag, cells) => node('tr', '', ...cells.map(value => node(tag, '', value)));
        const headers = [text('item'), uiLabel('traffic.localTime'), uiLabel('traffic.attempts'), t('targetHealth.reasons'), explainLabel('pick')];
        function reasons(row) {
          const summary = node('div', '', row.reasons.map(reason).join(' · '));
          const label = referenceLabel(row.reference_state);
          if (label) {
            const style = row.reference_state === 'changed' ? 'badge warn' : 'badge subtle';
            const badge = node('span', 'reference-state ' + style, label);
            summary.prepend(badge, node('br', ''));
          }
          return summary;
        }
        results.append(node('table', 'imp-table', node('thead', '', line('th', headers)),
          node('tbody', '', ...data.rows.map(r => line('td', [fmt(r.item), r.checked_at ? stamp(r.checked_at) : '—',
            fmt(r.attempts), reasons(r), picker(r, ticket, job_id)])))));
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
    jobs.addEventListener('change', () => load(initial));
    await load(initial);
  }
  function reset() {
    ++revision;
    if (dialog.open) dialog.close();
    dialog.replaceChildren();
    launch.textContent = text('title');
    launch.hidden = false;
  }
  dialog.addEventListener('close', () => { if (!dialog.open) reset(); });
  launch.addEventListener('click', () => show());
  launch.addEventListener('pwb:reference-issues', event => {
    if (comparisons.includes(event.detail)) show(event.detail);
  });
  document.addEventListener('pwb:language', reset);
  document.addEventListener('pwb:tab', () => { if (currentTab !== 'results') reset(); });
  window.addEventListener('pagehide', reset);
  reset();
})();
