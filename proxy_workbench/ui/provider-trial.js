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
    const extra = node('div', 'field-grid two'), seriesHint = hint(label('seriesHint'));
    const controls = [profile];
    const preview = button(label('preview'), prepare);
    const form = node('div', '', node('div', 'field-grid two',
      field('storage', storage), field('profile', profile)), seriesHint, extra, selected,
      node('div', 'matrix-wrap', choices),
      node('div', 'field-grid two', field('sample', sample), field('cap', cap)), node('div', 'button-row', preview));
    profile.required = sample.required = true;
    storage.autocomplete = profile.autocomplete = sample.autocomplete = cap.autocomplete = 'off';
    sample.type = cap.type = 'number';
    sample.min = sample.step = cap.min = cap.step = sample.value = '1';
    for (const name of stores.keys()) storage.append(new Option(storageName(name), name));
    let boxes, providers, profileIds;
    function change() {
      invalidate();
      result.replaceChildren();
      status.textContent = '';
      providers = boxes.filter(box => box.checked).map(box => box.value);
      for (const box of boxes) box.disabled = providers.length >= 5 && !box.checked;
      for (let i = 1; i < controls.length; i++) {
        controls[i].disabled = !controls[i - 1].value;
        if (controls[i].disabled) controls[i].value = '';
      }
      profileIds = controls.map(control => control.value).filter(Boolean);
      for (const control of controls) {
        for (const option of control.options) {
          option.disabled = !option.selected && profileIds.includes(option.value);
        }
      }
      const limits = stores.get(storage.value).limits;
      const maximum = Math.min(limits.max_sample_per_provider,
        Math.floor(limits.max_total_requests / Math.max(1, profileIds.length * providers.length)));
      sample.max = String(maximum);
      selected.textContent = uiLabel('personal.provider') + ' · ' + count(providers.length) + ' / 5';
      if (profileIds.length > 1) selected.textContent += ' · ' + label('maxSample') + ' ≤ ' + count(maximum);
      preview.disabled = !profile.value || providers.length < 2 || providers.length > 5 ||
        new Set(profileIds).size !== profileIds.length;
    }
    function selectStore() {
      const current = stores.get(storage.value);
      sample.max = String(current.limits.max_sample_per_provider);
      cap.max = String(current.limits.max_total_bytes);
      profile.replaceChildren(new Option(label('choose'), ''));
      for (const {name, profile_id} of current.profiles) {
        profile.append(new Option(name ? name + ' · ' + profile_id : profile_id, profile_id));
      }
      extra.replaceChildren();
      controls.splice(1);
      seriesHint.hidden = current.profiles.length < 2;
      for (let i = 2; i <= Math.min(4, current.profiles.length); i++) {
        const control = profile.cloneNode(true);
        control.required = false;
        control.addEventListener('change', change);
        controls.push(control);
        extra.append(node('label', '', node('span', '', label('profile') + ' · ' + count(i)), control));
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
      const series = profileIds.length > 1;
      const selection = {storage:storage.value, providers, sample:sample.valueAsNumber,
        ...(series ? {profile_ids:profileIds} : {profile_id:profile.value})};
      if (cap.value) selection.max_bytes = cap.valueAsNumber;
      const active = invalidate();
      result.replaceChildren();
      preview.disabled = true;
      status.textContent = uiLabel('provider.loading');
      try {
        const plan = await trial({action:series ? 'series-preview' : 'preview', ...selection});
        if (!active()) return;
        if (!sameSelection(plan, selection) || plan.per_provider.length !== providers.length ||
            !plan.per_provider.every((row, i) => row.provider === providers[i])) throw new Error();
        result.append(hint(label('maxSample') + ' · ' + count(plan.max_equal_sample)), availability(plan.per_provider));
        if (plan.ready !== true) {
          status.textContent = plan.reason === 'budget_exhausted' ? uiLabel('personal.budgetExceeded') : label('insufficient');
          return;
        }
        if (!plan.per_provider.every(row => row.selected === selection.sample)) throw new Error();
        confirmPlan(plan, selection, result, status, active, change, form);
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
    const profiles = selection.profile_ids || selection.series?.profile_ids;
    const ids = data.series?.profile_ids || data.profile_ids;
    if (profiles) {
      const expected = selection.series?.stage || 1;
      if (!Array.isArray(ids) || profiles.length !== ids.length || profiles.length < 2 || profiles.length > 4 ||
          new Set(ids).size !== ids.length || !profiles.every((id, i) => ids[i] === id && /^[0-9a-f]{24}$/.test(id)) ||
          data.profile_id !== ids[expected - 1] || (data.ready !== false && (data.series?.stage !== expected ||
            !/^[0-9a-f]{16}$/.test(data.series.sample_digest) ||
            (selection.series && data.series.sample_digest !== selection.series.sample_digest)))) return false;
    } else if (ids || data.profile_id !== selection.profile_id) return false;
    return data.storage === selection.storage && data.sample === selection.sample &&
      data.providers.length === selection.providers.length &&
      selection.providers.every((provider, i) => data.providers[i] === provider);
  }

  function stageName(series) {
    return label('stage') + ' · ' + count(series.stage) + ' / ' + count(series.profile_ids.length);
  }

  function confirmPlan(plan, selection, result, status, active, cancel, form) {
    const {series, estimates, providers, sample} = plan;
    const total = series?.estimates || estimates;
    if (!sameSelection(plan, selection) || plan.ready !== true || typeof plan.ticket !== 'string' || !plan.ticket ||
        typeof plan.selection_digest !== 'string' || !plan.selection_digest || !Number.isFinite(plan.expires_at) ||
        estimates.total_requests !== providers.length * sample || estimates.max_bytes_per_request !== 262144 ||
        estimates.max_total_bytes !== estimates.total_requests * estimates.max_bytes_per_request ||
        total.total_requests !== estimates.total_requests * (series?.profile_ids.length || 1) ||
        total.total_requests > 200 || total.max_total_bytes !== total.total_requests * 262144 ||
        total.max_total_bytes <= 0 || total.max_total_bytes > (selection.max_bytes || 52428800)) throw new Error();
    const summary = [
      storageName(plan.storage) + ' · ' + providers.join(' · '),
      label('sample') + ' · ' + count(sample),
      ...(series ? [
        comparison('totals') + ' · ' + series.profile_ids.join(' → '),
        label('requests') + ' · ' + count(total.total_requests),
        label('bytes') + ' · ' + count(total.max_total_bytes),
        label('sampleCode') + ' · ' + series.sample_digest,
        stageName(series)
      ] : []),
      label('profile') + ' · ' + plan.profile_id,
      label('requests') + ' · ' + count(estimates.total_requests),
      label('bytes') + ' · ' + count(estimates.max_total_bytes)
    ];
    const expiry = plan.expires_at * 1000;
    function expire() {
      if (!active()) return;
      cancel();
      status.textContent = label('expired');
    }
    if (expiry <= Date.now()) return expire();
    timer = setTimeout(expire, expiry - Date.now());
    status.textContent = '';
    result.append(...summary.map(hint), hint(label('expires') + ' ' + new Date(expiry).toLocaleTimeString(lang)),
      hint(uiLabel('personal.useOnlyTrustedProxiesTheOperator')),
      node('div', 'button-row', button(label(series ? 'startStage' : 'start'), start),
        button(label('cancel'), cancel)));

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
        if (!sameSelection(run, plan)) throw new Error();
        show(run);
      } catch (error) {
        if (!current()) return;
        if (series && (series.stage > 1 || ['vault_locked','stale_trial'].includes(error?.code))) {
          const panelState = panel();
          panelState.area.append(button(label('latest'), latest));
          panelState.status.textContent = error?.code ? message(error) : label('unknown');
          return;
        }
        form.inert = false;
        status.textContent = error?.code ? message(error) : label('unknown');
      }
    }
  }

  function message(error) {
    switch (error?.code) {
      case 'preview_expired':
      case 'invalid_selection':
      case 'profile_changed':
      case 'revision_changed':
      case 'selection_changed': return label('expired');
      case 'invalid_rates': return comparison('badRate');
      case 'stale_trial': return label('stale');
      case 'busy': return uiLabel('personal.waitForTheCurrentCheckTo');
      case 'budget_exhausted': return uiLabel('personal.budgetExceeded');
      case 'check_cooldown':
      case 'interval_active': return uiLabel('personal.waitForCheck');
      case 'vault_unavailable':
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
  const exitFields = ['observations', 'unique_exits', 'repeated_assignments'];
  function validDiversity(stats, passed) {
    return stats && typeof stats === 'object' && !Array.isArray(stats) &&
      Object.keys(stats).length === exitFields.length &&
      exitFields.every(key => Number.isSafeInteger(stats[key]) && stats[key] >= 0) &&
      stats.observations <= passed && stats.unique_exits + stats.repeated_assignments === stats.observations &&
      Boolean(stats.observations) === Boolean(stats.unique_exits);
  }
  const qualityFields = {
    network:['mobile', 'hosting', 'residential', 'isp', 'unknown'],
    denylist:['listed', 'not_listed', 'unknown']
  };

  function validQuality(row) {
    const quality = row.exit_quality;
    if (!quality || typeof quality !== 'object' || Array.isArray(quality) ||
        Object.keys(quality).length !== 2 || !validDiversity(row.exit_diversity, row.passed)) return false;
    return Object.entries(qualityFields).every(([name, keys]) => {
      const counts = quality[name];
      return counts && typeof counts === 'object' && !Array.isArray(counts) &&
        Object.keys(counts).length === keys.length &&
        keys.every(key => Number.isSafeInteger(counts[key]) && counts[key] >= 0) &&
        keys.reduce((total, key) => total + counts[key], 0) === row.exit_diversity.unique_exits;
    });
  }

  function sameDiversity(row, base) {
    if (Object.hasOwn(base, 'exit_quality') !== Object.hasOwn(row, 'exit_quality')) return false;
    if (Object.hasOwn(row, 'exit_quality') && (!validQuality(row) ||
        !Object.entries(qualityFields).every(([name, keys]) =>
          keys.every(key => row.exit_quality[name][key] === base.exit_quality[name][key])))) return false;
    if (!Object.hasOwn(base, 'exit_diversity')) return !Object.hasOwn(row, 'exit_diversity');
    return validDiversity(row.exit_diversity, base.passed) &&
      exitFields.every(key => row.exit_diversity[key] === base.exit_diversity[key]);
  }

  function appendQuality(area, rows) {
    if (!rows.some(row => Object.hasOwn(row, 'exit_quality'))) return;
    if (!rows.every(validQuality)) throw new Error();
    const counts = (row, group) => qualityFields[group].map(key => count(row.exit_quality[group][key]));
    const header = uiLabel('personal.provider'), unknown = comparison('unspecified');
    area.append(node('h3', '', label('exitQuality')), hint(label('exitScope')),
      table([header, ...qualityFields.network.slice(0, -1).map(comparison), unknown],
        rows.map(row => [row.provider, ...counts(row, 'network')])),
      table([header, label('exitListed'), uiLabel('purchase.notListed'), unknown],
        rows.map(row => [row.provider, ...counts(row, 'denylist')])));
  }

  function outcomeTable(rows, withCost = false, firstColumn = uiLabel('personal.provider')) {
    const percent = new Intl.NumberFormat(lang, {style:'percent', maximumFractionDigits:2});
    const headings = ['passed', 'rate', 'inconclusive', 'median', 'p95', 'traffic'].map(comparison);
    const exits = rows.some(row => Object.hasOwn(row, 'exit_diversity'));
    if (exits) headings.push(label('exitObservations'), label('uniqueExits'), label('repeatExits'));
    if (withCost) headings.push(comparison('tariff'), comparison('totalCost'), comparison('cost'));
    const latency = n => Number.isFinite(n) && n >= 0 ? n.toLocaleString(lang) : '—';
    const money = n => Number.isFinite(n) && n >= 0 ? n.toLocaleString(lang, {maximumFractionDigits:10}) : '—';
    const planned = rows.every(row => Object.hasOwn(row, 'planned'));
    if (planned) headings.unshift(comparison('observations'), comparison('shortfall'));
    return table([firstColumn, ...headings], rows.map(row => {
      const cells = [
        row.provider ?? row.service,
        ...(planned ? [count(row.observations) + ' / ' + count(row.planned), count(row.shortfall)] : []),
        count(row.passed) + ' / ' + count(row.checks),
        row.checks ? percent.format(row.passed / row.checks) : '—', count(row.unknown),
        latency(row.latency_ms.median), latency(row.latency_ms.p95), count(row.traffic_bytes)
      ];
      if (exits) {
        const stats = row.exit_diversity;
        if (!validDiversity(stats, row.passed)) throw new Error();
        cells.push(count(stats.observations), stats.observations ? count(stats.unique_exits) : '—',
          stats.observations ? count(stats.repeated_assignments) : '—');
      }
      if (withCost) cells.push(money(row.rate_usd_per_gb), money(row.cost_usd), money(row.cost_per_success_usd));
      return cells;
    }));
  }

  const isOptNonNeg = value => value === null || (typeof value === 'number' && Number.isFinite(value) && value >= 0);
  const exportKeys = new Set([
    'schema', 'state', 'sample', 'provider_count', 'comparable', 'incomplete',
    'insufficient_cells', 'cost_basis', 'has_rates', 'progress', 'providers', 'reliability'
  ]);
  const providerExportKeys = new Set([
    'exit_diversity', 'exit_quality', 'alias', 'order', 'accesses', 'observations', 'shortfall', 'insufficient', 'truncated',
    'checks', 'passed', 'unknown', 'success_rate', 'errors', 'latency_ms', 'traffic_bytes',
    'rate_usd_per_gb', 'cost_usd', 'cost_per_success_usd'
  ]);

  function validCostResponse(res, data, report) {
    if (!res || res.action !== 'cost' || res.trial_id !== data.trial_id || !sameSelection(res, data) ||
        res.cost_basis !== 'response_bodies_only' || typeof res.incomplete !== 'boolean' ||
        !Array.isArray(res.rows) || res.rows.length !== report.rows.length) return false;
    return res.rows.every((row, i) => {
      const base = report.rows[i];
      if (!row || typeof row !== 'object' || row.provider !== base.provider || row.profile_id !== base.profile_id ||
          row.checks !== base.checks || row.passed !== base.passed || row.traffic_bytes !== base.traffic_bytes ||
          !sameDiversity(row, base))
        return false;
      if (!isOptNonNeg(row.rate_usd_per_gb) || !isOptNonNeg(row.cost_usd) || !isOptNonNeg(row.cost_per_success_usd))
        return false;
      if (row.rate_usd_per_gb === null && (row.cost_usd !== null || row.cost_per_success_usd !== null)) return false;
      if (row.passed === 0 && row.cost_per_success_usd !== null) return false;
      return true;
    });
  }

  function validExportResponse(res, data, report, timed) {
    const filename = timed ? 'provider-trial-timed.json' : 'provider-trial-anonymized.json';
    if (!res || res.action !== 'export' || res.trial_id !== data.trial_id ||
        res.filename !== filename) return false;
    const exp = res.export;
    if (timed) {
      const start = Math.floor(data.started_at * 1000), end = Math.floor(data.finished_at * 1000);
      const period = exp?.trial_period;
      if (!Number.isFinite(data.started_at) || !Number.isFinite(data.finished_at) || start < 0 || start >= end ||
          !period || Object.keys(period).length !== 2 || period.start !== new Date(start).toISOString() ||
          period.end !== new Date(end).toISOString() || exp.duration_ms !== end - start) return false;
    }
    if (!exp || typeof exp !== 'object' || Array.isArray(exp) ||
        Object.keys(exp).some(key => !exportKeys.has(key) && !(timed && ['trial_period','duration_ms'].includes(key))) ||
        exp.schema !== (timed ? 'provider-trial-export/2' : 'provider-trial-export/1') || exp.sample !== data.sample ||
        exp.provider_count !== data.providers.length || typeof exp.comparable !== 'boolean' ||
        typeof exp.incomplete !== 'boolean' || typeof exp.has_rates !== 'boolean' ||
        exp.cost_basis !== 'response_bodies_only' || !Array.isArray(exp.providers) ||
        exp.providers.length !== report.rows.length) return false;
    return exp.providers.every((entry, i) => {
      const base = report.rows[i];
      if (!entry || typeof entry !== 'object' || Array.isArray(entry) ||
          Object.keys(entry).some(key => !providerExportKeys.has(key)) ||
          entry.alias !== 'provider-' + (i + 1) || entry.order !== i + 1 ||
          entry.checks !== base.checks || entry.passed !== base.passed || entry.traffic_bytes !== base.traffic_bytes ||
          entry.unknown !== base.unknown || !entry.latency_ms || Object.keys(entry.latency_ms).length !== 3 ||
          !['samples','median','p95'].every(key => entry.latency_ms[key] === base.latency_ms[key]) ||
          !sameDiversity(entry, base))
        return false;
      if (!isOptNonNeg(entry.rate_usd_per_gb) || !isOptNonNeg(entry.cost_usd) ||
          !isOptNonNeg(entry.cost_per_success_usd)) return false;
      if (entry.passed === 0 && entry.cost_per_success_usd !== null) return false;
      return true;
    });
  }

  // Compose from known fields of the anonymized response. Never serialize
  // the live panel, form controls, provider labels or the original profile.
  function trialHtml(exp) {
    const doc = document.implementation.createHTMLDocument(label('title'));
    doc.documentElement.lang = lang;
    const charset = node('meta'), policy = node('meta');
    charset.setAttribute('charset', 'utf-8');
    policy.httpEquiv = 'Content-Security-Policy';
    policy.content = "default-src 'none'; base-uri 'none'; form-action 'none'; style-src 'sha256-tBwfZObinMUifwGhXF7OgaA0htEkxzLWobIEVGvHurk='";
    doc.head.prepend(charset, policy);
    doc.head.append(node('style', '', "body{font:15px/1.5 system-ui,sans-serif;max-width:84rem;margin:3vw auto;padding:0 2rem}table{width:100%;border-collapse:collapse;font-variant-numeric:tabular-nums}th,td{text-align:right;padding:.55rem;border-bottom:1px solid #bbb}th:first-child{text-align:left}.table-wrap{overflow:auto;margin:1.2rem 0}tr{break-inside:avoid}@media print{@page{size:landscape}body{font-size:10pt;padding:0}.table-wrap{overflow:visible}}"));
    const rows = exp.providers.map(({alias, ...numbers}) => ({...numbers, provider:alias}));
    doc.body.append(node('h1', '', label('title')),
      hint(label('sample') + ' · ' + count(exp.sample)), hint(comparison('sampleHelp')));
    if (exp.incomplete || !exp.comparable) doc.body.append(hint(comparison('partial')));
    doc.body.append(outcomeTable(rows, exp.has_rates));
    appendQuality(doc.body, rows);
    doc.body.append(hint(label('costBasis')), hint(label('exportNote')));
    return new Blob(['<!doctype html>\n', doc.documentElement.outerHTML], {type:'text/html;charset=utf-8'});
  }

  function costPanel(data, report, tableSlot, active, showError) {
    const grid = node('div', 'field-grid two');
    const costStatus = hint('');
    costStatus.setAttribute('role', 'status');
    let costSeq = 0;
    const inputs = data.providers.map(provider => {
      const input = node('input');
      input.type = 'number';
      input.min = '0';
      input.max = '100000';
      input.step = 'any';
      input.autocomplete = 'off';
      input.addEventListener('input', onRateChange);
      input.addEventListener('change', onRateChange);
      grid.append(node('label', '', node('span', '', provider + ' · ' + comparison('tariff')), input));
      return {provider, input};
    });
    const calcBtn = button(label('costAction'), calculate);
    const exportBtn = button(label('exportJson'), () => downloadExport(false));
    const timedBtn = button(label('exportTimedJson'), () => downloadExport(true));
    const htmlBtn = button(label('exportHtml'), () => downloadExport(false, true));
    function onRateChange() {
      costSeq++;
      tableSlot.replaceChildren(outcomeTable(report.rows));
      costStatus.textContent = '';
      calcBtn.disabled = false;
      exportBtn.disabled = htmlBtn.disabled = timedBtn.disabled = false;
    }
    function collectRates() {
      const rates = Object.create(null);
      for (const {provider, input} of inputs) {
        const raw = input.value.trim();
        if (!input.reportValidity()) {
          costStatus.textContent = comparison('badRate');
          return null;
        }
        if (!raw) continue;
        const val = input.valueAsNumber;
        if (!Number.isFinite(val) || (val !== 0 && (val < 0.0000005 || val > 100000))) {
          costStatus.textContent = comparison('badRate');
          return null;
        }
        rates[provider] = /^[0-9]{1,6}(?:\.[0-9]{1,12})?$/.test(raw) ? raw : val;
      }
      return rates;
    }
    async function calculate() {
      if (!active() || calcBtn.disabled) return;
      const rates = collectRates();
      if (!rates) return;
      const seq = ++costSeq;
      calcBtn.disabled = exportBtn.disabled = htmlBtn.disabled = timedBtn.disabled = true;
      costStatus.textContent = uiLabel('provider.loading');
      try {
        const res = await trial({action:'cost', trial_id:data.trial_id, storage:data.storage, rates});
        if (!active() || seq !== costSeq) return;
        if (!validCostResponse(res, data, report)) throw new Error();
        tableSlot.replaceChildren(outcomeTable(res.rows, true));
        costStatus.textContent = '';
      } catch (error) {
        if (!active() || seq !== costSeq) return;
        if (error?.code === 'vault_locked' || error?.code === 'stale_trial') return showError(error);
        costStatus.textContent = message(error);
      } finally {
        if (active() && seq === costSeq) calcBtn.disabled = exportBtn.disabled = htmlBtn.disabled = timedBtn.disabled = false;
      }
    }
    async function downloadExport(timed, html = false) {
      if (!active() || exportBtn.disabled) return;
      const rates = collectRates();
      if (!rates) return;
      const seq = ++costSeq;
      calcBtn.disabled = exportBtn.disabled = htmlBtn.disabled = timedBtn.disabled = true;
      costStatus.textContent = uiLabel('provider.loading');
      try {
        const request = {action:'export', trial_id:data.trial_id, storage:data.storage, rates};
        if (timed) request.include_period = true;
        const res = await trial(request);
        if (!active() || seq !== costSeq) return;
        if (!validExportResponse(res, data, report, timed)) throw new Error();
        if (html) await saveAsFallback(trialHtml(res.export), 'provider-trial.html');
        else await saveAsFallback(new Blob([JSON.stringify(res.export, null, 2) + '\n'],
          {type:'application/json'}), res.filename);
        if (active() && seq === costSeq) costStatus.textContent = '';
      } catch (error) {
        if (!active() || seq !== costSeq) return;
        if (error?.code === 'vault_locked' || error?.code === 'stale_trial') return showError(error);
        costStatus.textContent = message(error);
      } finally {
        if (active() && seq === costSeq) calcBtn.disabled = exportBtn.disabled = htmlBtn.disabled = timedBtn.disabled = false;
      }
    }
    return node('div', '', hint(label('costBasis')), hint(comparison('formula')), grid,
      node('div', 'button-row', calcBtn, exportBtn, timedBtn, htmlBtn), costStatus, hint(label('exportNote')));
  }

  function validSeriesExport(response, run) {
    const {series, providers} = run, exp = response.export;
    const exact = (obj, keys) => obj && !Array.isArray(obj) && typeof obj === 'object' &&
      Object.keys(obj).length === keys.length && keys.every(key => Object.hasOwn(obj, key));
    if (response.action !== 'series-export' || response.filename !== 'provider-series-anonymized.json' ||
        response.trial_id !== run.trial_id || !exact(exp, ['schema','state','sample','incomplete','insufficient_cells',
          'rows','totals','services']) || exp.schema !== 'provider-series-export/1' ||
        exp.state !== series.state || exp.incomplete !== series.incomplete || exp.sample !== run.sample ||
        exp.insufficient_cells !== series.insufficient_cells) return false;
    const counters = ['observations','planned','shortfall','checks','passed','unknown','traffic_bytes'];
    return ['rows','totals','services'].every(group => {
      const byProvider = group !== 'services', byService = group !== 'totals';
      const keys = [...counters,'success_rate','latency_ms', ...(byProvider ? ['provider'] : []),
        ...(byService ? ['service'] : [])];
      return Array.isArray(exp[group]) && exp[group].length === series[group].length && exp[group].every((row, i) => {
        const base = series[group][i], latency = ['samples','median','p95'];
        return exact(row, keys) && exact(row.latency_ms, latency) &&
          (!byProvider || row.provider === 'provider-' + (i % providers.length + 1)) &&
          (!byService || row.service === 'service-' + ((byProvider ? Math.floor(i / providers.length) : i) + 1)) &&
          counters.every(key => Number.isSafeInteger(row[key]) && row[key] >= 0 && row[key] === base[key]) &&
          isOptNonNeg(row.success_rate) && row.success_rate === base.success_rate &&
          latency.every(key => isOptNonNeg(row.latency_ms[key]) && row.latency_ms[key] === base.latency_ms[key]);
      });
    });
  }

  function showSeries(data, area, status, active, showError, stop) {
    const {series, providers, trial_id} = data;
    const {profile_ids:ids, stage, rows, services, totals} = series;
    const waiting = series.state === 'awaiting_confirmation';
    if (!['completed','stopped','failed','partial','awaiting_confirmation'].includes(series.state) ||
        series.incomplete !== (series.state !== 'completed') || series.sample !== data.sample ||
        (waiting && stage >= ids.length) || rows.length !== ids.length * providers.length ||
        services.length !== ids.length || totals.length !== providers.length ||
        !totals.every((row, i) => row.provider === providers[i]) ||
        !services.every((row, i) => row.service === ids[i]) ||
        !rows.every((row, i) => row.provider === providers[i % providers.length] &&
          row.service === ids[Math.floor(i / providers.length)] && row.planned === data.sample &&
          row.shortfall + row.observations === data.sample && row.checks + row.unknown === row.observations))
      throw new Error();
    const actions = node('div', 'button-row'), preview = node('div');
    const save = button(label('exportJson'), download);
    if (waiting) {
      actions.append(button(label('previewNext'), prepareNext), button(label('endSeries'), () => {
        if (actions.inert) return;
        actions.inert = true;
        stop();
      }));
    } else if (series.incomplete) {
      status.textContent = label(series.state === 'stopped' ? 'stopped' : 'partial');
      if (data.progress.retry_at) {
        status.textContent += ' · ' + uiLabel('personal.waitForCheck') + ' ' +
          new Date(data.progress.retry_at * 1000).toLocaleString(lang);
      }
    }
    actions.append(save);
    area.replaceChildren(node('h3', '', stageName(series)),
      hint(storageName(data.storage) + ' · ' + label('sampleCode') + ' · ' + series.sample_digest),
      hint(series.incomplete ? comparison('incomplete') + ' · ' + count(series.insufficient_cells)
        : comparison('complete')), actions, preview,
      node('h3', '', comparison('totals')), hint(comparison('sampleHelp')), outcomeTable(totals),
      outcomeTable(services, false, comparison('profile')));
    for (const [i, id] of ids.entries()) {
      area.append(node('h3', '', comparison('profile') + ' ' + count(i + 1) + ' · ' + id),
        outcomeTable(rows.filter(row => row.service === id)));
    }
    async function prepareNext() {
      if (!active() || actions.inert) return;
      actions.inert = true;
      status.textContent = uiLabel('provider.loading');
      try {
        const plan = await trial({action:'series-next', trial_id});
        if (!active()) return;
        const expected = {...data, series:{...series, stage:stage + 1}, max_bytes:series.estimates.applied_max_bytes};
        confirmPlan(plan, expected, preview, status, active, () => {
          clearTimeout(timer);
          preview.replaceChildren();
          actions.inert = false;
        }, actions);
      } catch (error) {
        if (active()) showError(error);
      }
    }
    async function download() {
      if (!active() || actions.inert) return;
      actions.inert = true;
      const previousStatus = status.textContent;
      status.textContent = uiLabel('provider.loading');
      try {
        const response = await trial({action:'series-export', trial_id});
        if (!active()) return;
        if (!validSeriesExport(response, data)) throw new Error();
        await saveAsFallback(new Blob([JSON.stringify(response.export, null, 2) + '\n'],
          {type:'application/json'}), response.filename);
        if (active()) status.textContent = previousStatus;
      } catch (error) {
        if (active()) showError(error);
      } finally {
        if (active()) actions.inert = false;
      }
    }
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
      const missingCountry = data.state === 'partial' && data.progress.error === 'geo_unavailable' &&
        data.progress.checked === data.progress.total;
      status.textContent = label(missingCountry ? 'finished' : states[data.state]) + ' · ' + progress;
      if (missingCountry) status.textContent += ' · ' + uiLabel('personal.localCountryDatabaseUnavailableExitCountry');
      if (data.running) {
        stop.disabled = data.state === 'stopping';
        timer = setTimeout(() => update(false), 900);
        return;
      }
      if (data.series) return showSeries(data, area, status, active, showError, () => update(true));
      area.replaceChildren(hint(storageName(data.storage) + ' · ' + data.providers.join(' · ') + ' · ' + data.profile_id));
      if (data.results) {
        const report = data.results;
        if (report.schema !== 'provider-trial-result/1' || !sameSelection(report, run) ||
            report.rows.length !== run.providers.length || !report.rows.every((row, i) =>
              row.provider === run.providers[i] && row.profile_id === run.profile_id)) throw new Error();
        const tableSlot = node('div', '', outcomeTable(report.rows));
        area.append(node('h3', '', label('result')), tableSlot);
        appendQuality(area, report.rows);
        if (!report.comparable) area.append(hint(label('partial')));
        area.append(costPanel(data, report, tableSlot, active, showError));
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
      if (run.running && run.series) area.append(node('h3', '', stageName(run.series)));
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
