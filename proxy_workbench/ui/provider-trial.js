(() => {
  'use strict';
  const root = document.getElementById('provider-trial');
  if (!root) return;

  const label = key => uiLabel('trial.' + key);
  const comparison = key => uiLabel('comparison.' + key);
  const hint = text => node('p', 'hint', text);
  const field = (name, control) => node('label', '', node('span', '', label(name)), control);
  const storageName = storage => uiLabel(storage === 'session' ? 'personal.thisSessionOnly' : 'personal.encryptedFile');
  function node(tag, className, ...children) {
    const element = document.createElement(tag);
    if (className) element.className = className;
    element.append(...children);
    return element;
  }
  function button(text, action) {
    const control = node('button', 'button light', text);
    control.type = 'button';
    control.addEventListener('click', action);
    return control;
  }
  function count(value) {
    if (!Number.isSafeInteger(value) || value < 0) throw new Error();
    return fmt(value);
  }

  // This is a separate, read-only view over seven days in every open store.
  function history(selection, active) {
    const result = node('div');
    result.setAttribute('role', 'status');
    const load = button(label('matched'), async () => {
      if (!active() || load.disabled) return;
      load.disabled = true;
      result.replaceChildren(hint(uiLabel('provider.loading')));
      try {
        const {providers, profile_id, sample} = selection;
        const data = await api('/api/personal/provider-report',
          {providers, profiles:[profile_id], sample, matched:true});
        if (!active()) return;
        const profile = data.profiles[0], match = profile.matching;
        if (data.schema !== 'provider-report/1' || data.profiles.length !== 1 || profile.profile_id !== profile_id ||
            data.sample !== sample || data.rows.length !== providers.length ||
            !providers.every((name, i) => data.providers[i] === name && data.rows[i].provider === name &&
              data.rows[i].profile_id === profile_id && data.rows[i].checks === match.actual)) throw new Error();
        if (match.state === 'unavailable' && match.actual === 0) {
          result.replaceChildren(hint(comparison('matchedUnavailable')));
          return;
        }
        if (!['full','short'].includes(match.state) || !(match.actual > 0 && match.actual <= sample) ||
            !Number.isFinite(match.since) || !Number.isFinite(match.until) || match.since > match.until) throw new Error();
        const utc = n => new Date(n * 1000).toISOString().replace('T', ' ').replace(/(\.000)?Z$/, '');
        result.replaceChildren(hint(comparison('matchedSize') + ' · ' + count(match.actual) + ' / ' + count(sample)),
          hint(comparison('matchedPeriod') + ' · ' + utc(match.since) + ' – ' + utc(match.until)),
          outcomeTable(data.rows));
      } catch {
        if (active()) result.replaceChildren(hint(comparison('failed')));
      } finally {
        if (active()) load.disabled = false;
      }
    });
    return node('div', '', hint(label('history')), load, result);
  }

  let revision = 0, timer;
  function invalidate() {
    clearTimeout(timer);
    const current = ++revision;
    return () => revision === current;
  }
  function heading(...actions) {
    return node('div', 'card-title', node('h2', '', label('title')), node('div', 'button-row', ...actions));
  }
  function reset() {
    invalidate();
    root.replaceChildren(heading(button(label('open'), open), button(label('latest'), latest)), hint(label('help')));
  }

  function chooser(stores, area, status) {
    const storage = node('select'), profile = node('select'), sample = node('input'), cap = node('input');
    const choices = node('div', 'imp-counters'), selected = hint(''), result = node('div');
    const preview = button(label('preview'), prepare);
    const form = node('div', '', node('div', 'field-grid two',
      field('storage', storage), field('profile', profile)), selected, node('div', 'matrix-wrap', choices),
      node('div', 'field-grid two', field('sample', sample), field('cap', cap)), node('div', 'button-row', preview));
    profile.required = sample.required = true;
    storage.autocomplete = profile.autocomplete = sample.autocomplete = cap.autocomplete = 'off';
    sample.type = cap.type = 'number';
    sample.min = sample.step = cap.min = cap.step = sample.value = '1';
    for (const name of stores.keys()) storage.append(new Option(storageName(name), name));
    let boxes, providers;
    function change() {
      invalidate();
      result.replaceChildren();
      status.textContent = '';
      providers = boxes.filter(box => box.checked).map(box => box.value);
      for (const box of boxes) box.disabled = providers.length >= 5 && !box.checked;
      selected.textContent = uiLabel('personal.provider') + ' · ' + count(providers.length) + ' / 5';
      preview.disabled = !profile.value || providers.length < 2 || providers.length > 5;
    }
    function selectStore() {
      const current = stores.get(storage.value);
      sample.max = String(current.limits.max_sample_per_provider);
      cap.max = String(current.limits.max_total_bytes);
      profile.replaceChildren(new Option(label('choose'), ''));
      for (const {name, profile_id} of current.profiles) {
        profile.append(new Option(name ? name + ' · ' + profile_id : profile_id, profile_id));
      }
      choices.replaceChildren();
      boxes = current.providers.map(({provider:name}) => {
        const box = node('input');
        box.type = 'checkbox';
        box.value = name;
        box.autocomplete = 'off';
        box.addEventListener('change', change);
        choices.append(node('label', 'check-label', box, node('span', '', name)));
        return box;
      });
      change();
    }
    storage.addEventListener('change', selectStore);
    profile.addEventListener('change', change);
    sample.addEventListener('input', change);
    cap.addEventListener('input', change);
    area.append(hint(label('help')), hint(label('profileHint')), form, result);
    selectStore();

    async function prepare() {
      if (preview.disabled || !sample.reportValidity() || !cap.reportValidity()) return;
      const selection = {storage:storage.value, profile_id:profile.value, providers, sample:sample.valueAsNumber};
      if (cap.value) selection.max_bytes = cap.valueAsNumber;
      const active = invalidate();
      result.replaceChildren();
      preview.disabled = true;
      status.textContent = uiLabel('provider.loading');
      try {
        const plan = await trial({action:'preview', ...selection});
        if (!active()) return;
        if (!sameSelection(plan, selection) || plan.per_provider.length !== providers.length ||
            !plan.per_provider.every((row, i) => row.provider === providers[i])) throw new Error();
        const estimates = plan.estimates;
        const summary = [
          storageName(selection.storage) + ' · ' + selection.providers.join(' · '),
          label('profile') + ' · ' + profile.selectedOptions[0].text,
          label('sample') + ' · ' + count(selection.sample),
          label('requests') + ' · ' + count(estimates.total_requests),
          label('bytes') + ' · ' + count(estimates.max_total_bytes)
        ];
        result.append(hint(label('maxSample') + ' · ' + count(plan.max_equal_sample)), availability(plan.per_provider));
        if (plan.ready !== true) {
          status.textContent = plan.reason === 'budget_exhausted' ? uiLabel('personal.budgetExceeded') : label('insufficient');
          return;
        }
        if (typeof plan.ticket !== 'string' || !plan.ticket || typeof plan.selection_digest !== 'string' ||
            !plan.selection_digest || !Number.isFinite(plan.expires_at) ||
            estimates.total_requests !== providers.length * selection.sample ||
            !plan.per_provider.every(row => row.selected === selection.sample) ||
            estimates.max_total_bytes !== estimates.total_requests * estimates.max_bytes_per_request ||
            estimates.max_total_bytes <= 0 || estimates.max_total_bytes > (selection.max_bytes || Number(cap.max))) {
          throw new Error();
        }
        const expiry = plan.expires_at * 1000;
        function expire() {
          if (!active()) return;
          change();
          status.textContent = label('expired');
        }
        if (expiry <= Date.now()) return expire();
        timer = setTimeout(expire, expiry - Date.now());
        status.textContent = '';
        result.append(...summary.map(hint), hint(label('expires') + ' ' + new Date(expiry).toLocaleTimeString(lang)),
          hint(uiLabel('personal.useOnlyTrustedProxiesTheOperator')),
          node('div', 'button-row', button(label('start'), start), button(label('cancel'), change)));

        async function start() {
          if (!active()) return;
          if (expiry <= Date.now()) return expire();
          if (!confirm([label('confirm'), ...summary].join('\n'))) return;
          if (expiry <= Date.now()) return expire();
          const current = invalidate();
          form.inert = true;
          result.replaceChildren();
          status.textContent = uiLabel('personal.working');
          try {
            const run = await trial({action:'start', ticket:plan.ticket,
              selection_digest:plan.selection_digest, confirm:true});
            if (!current()) return;
            if (!sameSelection(run, selection)) throw new Error();
            show(run);
          } catch (error) {
            if (current()) {
              form.inert = false;
              preview.disabled = false;
              status.textContent = error?.code ? message(error) : label('unknown');
            }
          }
        }
      } catch (error) {
        if (active()) {
          result.replaceChildren();
          status.textContent = message(error);
        }
      } finally {
        if (active()) preview.disabled = false;
      }
    }
  }

  async function trial(body) {
    const data = await api('/api/personal/provider-trial', body);
    if (data.schema !== 'provider-trial/1') throw new Error();
    return data;
  }
  function sameSelection(data, selection) {
    return data.storage === selection.storage && data.profile_id === selection.profile_id &&
      data.sample === selection.sample && data.providers.length === selection.providers.length &&
      selection.providers.every((provider, i) => data.providers[i] === provider);
  }
  function message(error) {
    switch (error?.code) {
      case 'preview_expired':
      case 'invalid_selection':
      case 'profile_changed':
      case 'revision_changed': return label('expired');
      case 'busy': return uiLabel('personal.waitForTheCurrentCheckTo');
      case 'budget_exhausted': return uiLabel('personal.budgetExceeded');
      case 'interval_active': return uiLabel('personal.waitForCheck');
      case 'vault_locked': return uiLabel('personal.passwordStoreLocked');
      default: return label('failed');
    }
  }

  function table(headings, rows) {
    const header = node('tr', '', ...headings.map(text => node('th', '', text)));
    const body = node('tbody');
    for (const [name, ...values] of rows) {
      body.append(node('tr', '', node('th', '', name), ...values.map(value => node('td', '', value))));
    }
    return node('div', 'table-wrap', node('table', 'imp-table', node('thead', '', header), body));
  }
  function availability(rows) {
    const reasons = ['unusable', 'quarantined', 'busy', 'cooldown', 'budget', 'denied'];
    return table([uiLabel('personal.provider'), label('eligible'), label('skipped')], rows.map(row => [
      row.provider, count(row.eligible) + ' / ' + count(row.total),
      reasons.filter(key => row.skipped[key]).map(key => label(key) + ' × ' + count(row.skipped[key])).join(' · ') || '—'
    ]));
  }
  function outcomeTable(rows) {
    const percent = new Intl.NumberFormat(lang, {style:'percent', maximumFractionDigits:2});
    const headings = ['passed', 'rate', 'inconclusive', 'median', 'p95', 'traffic'].map(comparison);
    const latency = n => Number.isFinite(n) && n >= 0 ? n.toLocaleString(lang) : '—';
    return table([uiLabel('personal.provider'), ...headings], rows.map(row => [
      row.provider, count(row.passed) + ' / ' + count(row.checks),
      row.checks ? percent.format(row.passed / row.checks) : '—', count(row.unknown),
      latency(row.latency_ms.median), latency(row.latency_ms.p95), count(row.traffic_bytes)
    ]));
  }

  function panel() {
    const active = invalidate();
    const area = node('div'), status = hint(uiLabel('provider.loading'));
    status.setAttribute('role', 'status');
    const close = button(uiLabel('personal.close'), reset);
    root.replaceChildren(heading(close), area, status);
    return {active, area, status};
  }
  async function open() {
    const {active, area, status} = panel();
    try {
      const current = await trial({action:'status'});
      if (!active()) return;
      if (current.running) return show(current);
      const vault = await api('/api/personal/vault-status', {});
      if (!active()) return;
      const stores = new Map();
      for (const storage of vault.unlocked ? ['session','file'] : ['session']) {
        const data = await trial({action:'options', storage});
        if (!active()) return;
        if (data.storage !== storage || !data.profiles.every(entry => /^[0-9a-f]{24}$/.test(entry.profile_id)))
          throw new Error();
        if (data.providers.length >= 2 && data.profiles.length) stores.set(storage, data);
      }
      status.textContent = stores.size ? '' : label('empty');
      if (stores.size) chooser(stores, area, status);
    } catch (error) {
      if (active()) status.textContent = message(error);
    }
  }
  async function latest() {
    const {active, status} = panel();
    try {
      const run = await trial({action:'status'});
      if (active()) show(run);
    } catch (error) {
      if (active()) status.textContent = message(error);
    }
  }

  function show(run) {
    const {active, area, status} = panel();
    const states = {running:'running', stopping:'stopping', stopped:'stopped', completed:'finished',
      partial:'partial', failed:'failed'};
    const stop = button(uiLabel('personal.stopCheck'), () => update(true));
    if (run.state === 'idle' || run.state === 'vault_locked') {
      status.textContent = run.state === 'idle' ? label('idle') : uiLabel('personal.passwordStoreLocked');
      return;
    }
    const id = run.trial_id;
    let updateId = 0;
    function draw(data) {
      if (!id || data.trial_id !== id || !Object.hasOwn(states, data.state) || !sameSelection(data, run))
        throw new Error();
      const progress = count(data.progress.checked) + ' / ' + count(data.progress.total);
      status.textContent = label(states[data.state]) + ' · ' + progress;
      if (data.running) {
        stop.disabled = data.state === 'stopping';
        timer = setTimeout(() => update(false), 900);
        return;
      }
      area.replaceChildren(hint(storageName(data.storage) + ' · ' + data.providers.join(' · ') + ' · ' + data.profile_id));
      if (data.results) {
        const report = data.results;
        if (report.schema !== 'provider-trial-result/1' || !sameSelection(report, run) ||
            report.rows.length !== run.providers.length || !report.rows.every((row, i) =>
              row.provider === run.providers[i] && row.profile_id === run.profile_id)) throw new Error();
        area.append(node('h3', '', label('result')), outcomeTable(report.rows));
        if (!report.comparable) area.append(hint(label('partial')));
      }
      area.append(history(run, active));
    }
    async function update(cancel) {
      if (!active()) return;
      // Stop supersedes any status request already in flight.
      const current = ++updateId;
      if (cancel) {
        clearTimeout(timer);
        stop.disabled = true;
        status.textContent = label('stopping');
      }
      try {
        const data = await trial(cancel ? {action:'stop', trial_id:id} : {action:'status'});
        if (active() && current === updateId) draw(data);
      } catch (error) {
        if (active() && current === updateId) showError(error);
      }
    }
    function showError(error) {
      invalidate();
      area.replaceChildren(button(label('latest'), latest));
      status.textContent = message(error);
    }
    try {
      if (run.running) area.append(hint(storageName(run.storage) + ' · ' + run.providers.join(' · ') + ' · ' +
        run.profile_id), hint(label('background')), stop);
      draw(run);
    } catch (error) {
      showError(error);
    }
  }
  document.addEventListener('pwb:tab', () => { if (currentTab !== 'sources') reset(); });
  for (const event of ['pwb:language', 'pwb:personal-change', 'pwb:provider-change', 'pwb:vault-change']) {
    document.addEventListener(event, reset);
  }
  window.addEventListener('pagehide', reset);
  reset();
})();
