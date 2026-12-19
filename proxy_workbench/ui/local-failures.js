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
  function directRead(read, selected = false) {
    const body = read.direct_body;
    const parts = [read.direct_status == null ? controlLabel('noStatus') : 'HTTP ' + read.direct_status,
      controlLabel('bodyCount', {count:fmt(body.bytes), limit:fmt(body.limit_bytes)}),
      controlLabel('body.' + body.state)];
    if (selected) parts.unshift(controlLabel('selectedBody'));
    if (selected && read.direct_comparison) {
      const range = read.min_bytes === read.max_bytes ? fmt(read.min_bytes)
        : fmt(read.min_bytes) + '–' + fmt(read.max_bytes);
      parts.push(controlLabel('proxyRange', {range}));
    }
    parts.push(controlLabel(read.direct_comparison || 'direct_unconfirmed'));
    return node('p', '', parts.join(' · '));
  }
  function directCheck(selection, current, refresh, targets, recoveryUntil = 0) {
    const route = '/api/results/direct-control';
    const recover = recoveryUntil > 0;
    const panel = node('section');
    const status = node('div');
    status.setAttribute('role', 'status');
    const service = node('select');
    for (const target of targets) {
      service.add(new Option(t('targetHealth.service', {number:fmt(target.target)}), String(target.target)));
    }
    const number = () => Number(service.value || 1);
    let timer;
    function busy(value) {
      service.disabled = preview.disabled = value;
      bodyPreview.disabled = value || number() !== 1;
    }
    service.addEventListener('change', () => {
      clearTimeout(timer);
      status.replaceChildren();
      busy(false);
    });
    function failed(error) {
      if (!current()) return;
      const code = error?.code;
      const known = ['control_preview','control_changed','control_unavailable','control_busy','control_exists',
        'control_first','control_recovery','control_expired','control_target','control_dns','control_address','control_unsaved'];
      status.replaceChildren(controlLabel(known.includes(code) ? code : 'unknown'));
      busy(false);
      if (recover && (performance.now() >= recoveryUntil ||
          ['control_recovery','control_expired','control_exists','control_changed'].includes(code))) preview.disabled = true;
      if (recover && !preview.disabled) armExpiry();
    }
    function armExpiry() {
      clearTimeout(timer);
      timer = setTimeout(() => failed({code:'control_expired'}), recoveryUntil - performance.now());
    }
    async function openPreview(measure) {
      if (!current() || preview.disabled || (measure && number() !== 1)) return;
      const chosen = number();
      const request = chosen === 1 && !recover ? selection : {...selection, service:chosen};
      if (recover && performance.now() >= recoveryUntil) return failed({code:'control_expired'});
      clearTimeout(timer);
      busy(true);
      status.textContent = uiLabel('provider.loading');
      try {
        const start = performance.now();
        const action = recover ? 'preview_recovery' : measure ? 'preview_body' : 'preview';
        const data = await api(route, {...request, action});
        if (!current()) return;
        if (chosen !== number() || (recover ? data.service : data.service ?? 1) !== chosen)
          return failed({code:'control_changed'});
        const deadline = Math.min(start + data.expires_ms, recoveryUntil || Infinity);
        const remaining = deadline - performance.now();
        if (!(remaining > 0 && remaining <= 30000)) return failed({code:'control_preview'});
        if (measure && !(Number.isSafeInteger(data.limit_bytes) && data.limit_bytes > 0))
          return failed({code:'control_preview'});
        const owner = node('input'), consent = node('input');
        const approved = () => owner.checked && (!(measure || recover) || consent.checked);
        const run = button(controlLabel(recover ? 'runRecovery' : measure ? 'runBody' : 'run'), async () => {
          if (!current() || !approved() || run.disabled || !status.contains(run) || chosen !== number()) return;
          if (recover && performance.now() >= recoveryUntil) return failed({code:'control_expired'});
          if (performance.now() >= deadline) return failed({code:'control_preview'});
          run.disabled = true;
          busy(true);
          clearTimeout(timer);
          status.textContent = controlLabel('wait');
          try {
            const action = recover ? {action:'run_recovery', confirm_recovery:consent.checked} : measure
              ? {action:'run_body', confirm_body:consent.checked, limit_bytes:data.limit_bytes}
              : {action:'run'};
            const result = await api(route, {...request, ...action, preview_token:data.preview_token,
              owner:owner.checked, confirm:true});
            if (!current()) return;
            if (result.saved !== true || (recover ? result.service : result.service ?? 1) !== chosen) throw new Error();
            await refresh(result);
          } catch (error) { failed(error); }
        });
        run.disabled = true;
        for (const input of [owner, consent]) {
          input.type = 'checkbox';
          input.autocomplete = 'off';
          input.addEventListener('change', () => { run.disabled = !approved(); });
        }
        if (deadline === recoveryUntil) armExpiry();
        else timer = setTimeout(() => failed({code:'control_preview'}), remaining);
        const info = controlLabel(chosen === 1 && !recover ? 'target' : 'serviceReview',
          {number:fmt(chosen), revision:fmt(data.revision), seconds:fmt(Math.ceil(remaining / 1000))});
        const actions = node('div', 'button-row', node('label', '', owner, controlLabel('owner')));
        if (recover) actions.append(node('label', '', consent, controlLabel('recoveryConsent', {number:fmt(chosen)})));
        if (measure) actions.append(node('label', '', consent, controlLabel('bodyConsent', {limit:fmt(data.limit_bytes)})));
        actions.append(run);
        status.replaceChildren(node('p', '', info), node('code', '', data.target),
          node('p', '', controlLabel('warning')), actions);
        busy(false);
      } catch (error) { failed(error); }
    }
    const preview = button(controlLabel(recover ? 'previewRecovery' : 'preview'), () => openPreview(false));
    const bodyPreview = button(controlLabel('previewBody'), () => openPreview(true));
    if (targets.length > 1) {
      panel.append(node('label', '', controlLabel('serviceChoice'), service),
        node('p', 'hint', controlLabel('oneOnly')));
    }
    panel.append(node('div', 'button-row', preview, ...(recover ? [] : [bodyPreview])), status);
    if (recover) armExpiry();
    return panel;
  }
  const batchLabel = (key, values) => uiLabel('batchHealth.' + key, values);
  function batchSignal(key) {
    if (/^http_[1-5]\d\d$/.test(key)) return 'HTTP ' + key.slice(5);
    if (['unknown', 'passed', 'unstable', 'connection', 'unavailable', 'device_network'].includes(key)) return text(key);
    if (key === 'rate_limit') return t('targetHealth.rate_limit');
    if (key === 'repeated_interruption') return text('interruption');
    if (key === 'conflict' || key === 'inconsistent_observations') return text('unstable');
    if (key === 'missing' || key === 'control_missing') return text('pairedMissing');
    if (key.startsWith('control_')) return batchLabel('unusable');
    return batchLabel(key);
  }
  function diagnosisReason(code) {
    if (code === 'first_control_missing') return text('pairedMissing');
    if (code === 'no_observations') return text('unknown');
    if (code === 'control_conflict') return text('unstable');
    const label = batchSignal(code);
    return label.startsWith('workspace.') ? batchLabel('unsupported') : label;
  }
  function gatewayResponse(data) {
    if (!Number.isSafeInteger(data.target) || data.target <= 0 || ![502, 503, 504].includes(data.status))
      return text('pairedUnknown');
    return [t('targetHealth.service', {number:fmt(data.target + 1)}), 'HTTP ' + data.status,
      batchLabel('gateway_response'), batchLabel('target_control_missing')].join(' · ');
  }
  function verdict(data, total, recovery, history) {
    const fields = [];
    let action;
    // failed_item is an original queue number, even inside a partial interval.
    if (data.finding === 'path' && Number.isSafeInteger(data.failed_item) &&
        data.failed_item > 0 && data.failed_item <= total) {
      fields.push(text('item') + ' ' + fmt(data.failed_item), text('pairedConnection'));
      if (recovery) action = recovery(data.failed_item);
    } else if (data.finding === 'target') {
      fields.push(t('targetHealth.service', {number:fmt(data.target + 1)}),
        'HTTP ' + data.status, text('pairedTarget'));
    } else if (data.finding === 'gateway_response') {
      fields.push(gatewayResponse(data));
    } else if (data.finding === 'dns_failure') {
      fields.push(batchLabel('dns_failure'));
    } else if (data.finding === 'internet_connection') {
      fields.push(batchLabel('connectionLoss'));
    } else if (data.finding === 'possible_internet_connection') {
      fields.push(batchLabel('shared_connection'), text('pairedDevice'), batchLabel('insufficient_control_times'));
    } else if (data.finding === 'passed') {
      fields.push(text('pairedPass'));
    } else if (data.finding === 'unstable') {
      fields.push(text('unstable'));
    } else {
      fields.push(text('pairedUnknown'));
      if (data.reason) fields.push(diagnosisReason(data.reason));
    }
    const headline = node('p', '', node('strong', '', fields.join(' · ')));
    if (data.latest_window_fresh === false)
      headline.append(node('span', 'hint', ' ' + batchLabel('historyOnly')));
    if (action) headline.append(' ', action);
    if (history) {
      const checks = history.windows.reduce((n, win) => n + win.control_times, 0);
      const scope = batchLabel('priorScope', {jobs:fmt(history.jobs), checks:fmt(checks)});
      const delay = history.episodes.at(-1)?.time_to_recovery_s;
      if (data.event === 'recovery' && Number.isFinite(delay))
        headline.append(' ', batchLabel('connectionBack', {seconds:fmt(delay)}));
      headline.append(node('span', 'hint', ' ' + scope));
    }
    return headline;
  }
  const numbers = items => items.map(n => fmt(n)).join(', ');
  function timeline(history) {
    const totals = batchLabel('events', {incidents:fmt(history.incidents),
      recoveries:fmt(history.recoveries), recurrences:fmt(history.recurrences)});
    const list = node('ol');
    let episode = 0;
    for (const win of history.windows) {
      // These indices refer to jobs in this history, never queue positions.
      const fields = [batchLabel('observed', {jobs:numbers(win.rows), start:fmt(win.start_offset_s),
        end:fmt(win.end_offset_s), checks:fmt(win.control_times)})];
      if (win.selected) fields.push(text('anchor'));
      if (win.event === 'recovery') {
        const delay = history.episodes[episode++]?.time_to_recovery_s;
        fields.push(delay == null ? text('recovery') : uiLabel('failures.recoveredAfter', {seconds:fmt(delay)}));
      } else if (win.finding === 'gateway_response') {
        fields.push(gatewayResponse(win));
      } else if (win.event) {
        fields.push(text(win.event));
      } else {
        fields.push(win.finding === 'path' ? text('pairedConnection') : batchSignal(win.finding));
      }
      const line = node('li', '', fields.join(' · '));
      if (win.gap_before) line.prepend(node('div', 'hint', batchLabel('gap')));
      if (win.finding === 'unknown') line.append(node('div', 'hint', win.reasons.map(diagnosisReason).join(' · ')));
      list.append(line);
    }
    const block = node('details', 'advanced-accordion', node('summary', '', totals), list);
    block.open = !!history.partial_jobs;
    if (history.stopped_at) block.append(node('p', 'hint', diagnosisReason(history.stopped_at)));
    return block;
  }
  function familySummary(data) {
    const split = data.finding === 'asymmetry';
    const family = split ? data.failed_family : data.recovered_family;
    const message = split
      ? batchLabel('familySplit', {failed:family, passed:data.passed_family})
      : batchLabel('familyBack', {family});
    const section = node('section', '',
      node('h4', '', batchLabel('familySummary', {v4:fmt(data.ipv4_hosts), v6:fmt(data.ipv6_hosts)})),
      node('p', '', node('strong', '', message)));
    section.dataset.endpointFamilies = data.finding;
    if (split) section.append(node('p', '', batchLabel('familyAdvice', {family})));
    section.append(node('p', 'hint', batchLabel('familyScope')));
    return section;
  }
  const httpsLabels = {path:'httpsPath', proxy_paths:'httpsProxies', direct_only:'httpsDirect',
    shared:'httpsShared', passed:'httpsPassed'};
  function httpsSummary(info) {
    if (!info || !Object.hasOwn(httpsLabels, info.finding)) return null;
    const title = info.target ? batchLabel('httpsSelected', {number:fmt(info.target + 1)}) : batchLabel('httpsTitle');
    const section = node('section', '', node('h4', '', title),
      node('p', '', batchLabel(httpsLabels[info.finding], {item:info.failed_item})));
    section.dataset.httpsComparison = info.finding;
    addHttpsStage(section, info);
    return section;
  }
  function addHttpsStage(section, info) {
    if (info.stage === 'http') section.append(node('p', '', batchLabel('httpsHttp', {status:info.http_status})));
    if (info.stage === 'tls_negotiation') section.append(node('p', '', batchLabel('httpsHandshake')));
    if (info.stage === 'certificate_verification') section.append(node('p', '', batchLabel('httpsCertificate')));
    if (info.latest_window_fresh === false) section.append(node('p', 'hint', batchLabel('historyOnly')));
  }
  const evidenceLabel = (key, values) => uiLabel('serviceEvidence.' + key, values);
  function evidenceGap(code) {
    const record = /^(AAAA|A)_(.+)$/.exec(code);
    if (record) {
      const label = evidenceLabel(record[2]);
      return record[1] + ' · ' + (label.startsWith('workspace.') ? evidenceLabel('response_error') : label);
    }
    if (code === 'first_target_only') return evidenceLabel('control_missing');
    if (['control_conflict', 'conflicting_paths'].includes(code)) return evidenceLabel('conflict');
    if (code === 'incomplete_or_failed_sibling') return evidenceLabel('sibling');
    if (['later_observation', 'inconsistent_times', 'extended_window'].includes(code))
      return evidenceLabel('outside_event');
    if (code === 'inconsistent_observations') return text('unstable');
    const label = evidenceLabel(code);
    return label.startsWith('workspace.') ? evidenceLabel('coverage') : label;
  }
  function readRange(read) {
    return batchLabel('readRange', {count:fmt(read.attempts), low:fmt(read.min_bytes),
      high:fmt(read.max_bytes), limit:fmt(read.limit_bytes)});
  }
  function evidenceSummary({combined_diagnosis:result, network_finding, connection_failed_item}) {
    const area = node('section');
    area.dataset.combinedDiagnosis = result.finding;
    if (result.finding === 'unknown') {
      const gaps = new Set(result.reasons.map(evidenceGap));
      area.append(node('strong', '', evidenceLabel('unknown')),
        node('ul', '', ...Array.from(gaps, gap => node('li', '', gap))));
      if (['internet_connection', 'dns_failure'].includes(network_finding))
        area.append(node('p', 'hint', evidenceLabel(network_finding)));
      if (connection_failed_item)
        area.append(node('p', 'hint', text('item') + ' ' + fmt(connection_failed_item) + ' · ' + text('pairedConnection')));
    } else {
      if (result.reasons.length || !Object.hasOwn(httpsLabels, result.finding)) throw new Error();
      area.append(node('strong', '', evidenceLabel('matched', {number:fmt(result.target + 1)})),
        node('p', '', batchLabel(httpsLabels[result.finding], {item:result.failed_item})));
      if (result.finding === 'path') area.append(node('p', '', batchLabel('inspect_path')));
      if (result.finding === 'shared' && result.http_status >= 500)
        area.append(node('p', '', 'HTTP ' + result.http_status + ' · ' + batchLabel('reviewGateway')));
      else if (result.finding === 'passed')
        area.append(node('p', '', 'HTTP ' + result.http_status + ' · ' + evidenceLabel('passed')));
      else addHttpsStage(area, result);
    }
    const read = result.transfer;
    if (read) {
      area.append(node('p', '', readRange(read)),
        node('p', 'hint', evidenceLabel('transferCounts', {jobs:fmt(read.jobs), paths:fmt(read.paths),
          controls:fmt(read.control_times), tolerance:fmt(read.tolerance_bytes)})));
      if (read.min_direct_bytes != null)
        area.append(node('p', '', evidenceLabel('directMinimum', {bytes:fmt(read.min_direct_bytes)})));
      if (result.stage === 'transfer') {
        if (read.min_completed_bytes != null)
          area.append(node('p', '', evidenceLabel('peerMinimum', {bytes:fmt(read.min_completed_bytes)})));
        area.append(node('p', '', evidenceLabel('transferRepeat')));
      }
    }
    if (result.dns_rows.length)
      area.append(node('p', 'hint', evidenceLabel('rows', {rows:numbers(result.dns_rows)})));
    return area;
  }
  function evidenceForm(job_id, current) {
    const limit = 2 * 1024 * 1024;
    const output = node('div');
    output.setAttribute('role', 'status');
    let generation = 0;
    function picker(kind) {
      const field = node('input');
      field.type = 'file';
      field.accept = '.json,application/json';
      field.hidden = true;
      field.id = 'local-dns-' + kind;
      const choose = button(evidenceLabel(kind), () => field.click());
      field.addEventListener('change', () => {
        ++generation;
        output.replaceChildren();
        const file = field.files[0];
        if (file && (!file.size || file.size > limit)) {
          field.value = '';
          output.textContent = evidenceLabel('invalid');
        }
        choose.textContent = evidenceLabel(kind) + (field.files.length ? ' · ' + evidenceLabel('ready') : '');
        run.disabled = !fields.every(input => input.files.length === 1);
      });
      return node('div', '', choose, field);
    }
    const choices = node('div', 'button-row', picker('history'), picker('approved'));
    const fields = [...choices.querySelectorAll('input')];
    async function read(input) {
      const bytes = await input.files[0].arrayBuffer();
      if (!bytes.byteLength || bytes.byteLength > limit) throw new Error();
      return new TextDecoder('utf-8', {fatal:true, ignoreBOM:true}).decode(bytes);
    }
    const run = button(evidenceLabel('run'), async () => {
      if (!current() || run.disabled) return;
      const ticket = ++generation;
      const active = () => ticket === generation && current();
      run.disabled = true;
      output.textContent = uiLabel('provider.loading');
      let sent = false;
      try {
        const [dns_history, dns_approved] = await Promise.all(fields.map(read));
        if (!active()) return;
        sent = true;
        const reply = await api('/api/results/service-evidence',
          {job_id, dns_history, dns_approved}, {timeoutMs:60000});
        if (active()) output.replaceChildren(evidenceSummary(reply));
      } catch (error) {
        if (active()) output.textContent = evidenceLabel(!sent || error?.code === 'invalid_evidence'
          ? 'invalid' : 'unavailable');
      } finally {
        if (active()) run.disabled = false;
      }
    });
    run.disabled = true;
    choices.append(run);
    return node('section', '', node('p', 'hint', evidenceLabel('scope')), choices, output);
  }
  function serviceReview(info, offer) {
    const review = info.review;
    const area = node('section');
    area.dataset.serviceReview = review.finding;
    if (review.event) area.dataset.serviceEvent = review.event;
    if (review.finding === 'unknown') {
      area.append(node('p', 'hint', batchLabel('reviewUnknown')));
      return area;
    }
    const fields = [batchLabel('reviewJobs', {count:fmt(review.jobs)})];
    if (review.stage === 'none') fields.push('HTTP ' + review.http_status);
    const recovered = review.event === 'paths_recovered' || review.event === 'recovery';
    if (!recovered) fields.push(batchLabel(review.finding === 'paths_passed' ? 'reviewPaths' : httpsLabels[review.finding],
      {item:review.failed_item}));
    area.append(node('p', '', fields.join(' · ')));
    if (recovered) {
      const message = batchLabel(review.event === 'recovery' ? 'reviewRecovered' : 'reviewPathsBack',
        {status:review.previous_status, seconds:fmt(review.elapsed_s)});
      area.append(node('strong', '', message));
    } else if (review.event === 'unconfirmed') {
      area.append(node('p', '', batchLabel('reviewDifferent')));
    }
    if (review.finding === 'shared' && review.http_status >= 500)
      area.append(node('p', '', batchLabel('reviewGateway')));
    // Keep the selected queue's proxy counts separate from the reviewed interval.
    if (review.stage !== info.stage || review.http_status !== info.http_status)
      addHttpsStage(area, review);
    else if (!review.latest_window_fresh && info.latest_window_fresh)
      area.append(node('p', 'hint', batchLabel('historyOnly')));
    if (review.event === 'paths_recovered' && review.finding === 'paths_passed' &&
        review.latest_window_fresh === true && info.recovery_ms > 0)
      area.append(offer(info));
    return area;
  }
  function httpsByService(rows, offer) {
    const comparable = rows.some(info => info.finding !== 'unknown');
    const block = node(comparable ? 'details' : 'section', comparable ? 'advanced-accordion' : '',
      node(comparable ? 'summary' : 'h4', '', batchLabel('reviewServices')),
      node('p', 'hint', batchLabel('httpsScope')));
    const list = node('ul', '');
    for (const info of rows) {
      const label = t('targetHealth.service', {number:fmt(info.target + 1)});
      const item = node('li', '', node('strong', '', label), ' · ');
      item.dataset.proxyService = String(info.target + 1);
      if (info.finding === 'unknown') {
        item.append(batchLabel('httpsUnclear'));
      } else {
        item.append(batchLabel('httpsTotals', {passed:fmt(info.passed_paths), failed:fmt(info.failed_paths)}));
        if (info.failed_item) item.append(' · ', batchLabel('httpsPosition', {item:fmt(info.failed_item)}));
        addHttpsStage(item, info);
      }
      if (info.review) item.append(serviceReview(info, offer));
      list.append(item);
    }
    block.append(list);
    if (comparable)
      block.open = rows.some(info => info.failed_paths > 0 || info.review?.event || info.review?.finding === 'direct_only');
    return block;
  }
  function followUpSection(review) {
    const steps = ['wait_for_pause', 'confirm_before_retry', 'check_network', 'inspect_path', 'review_service'];
    const step = steps.includes(review.next_step) ? review.next_step : 'review_gaps';
    const block = node('details', 'advanced-accordion',
      node('summary', '', batchLabel('attention', {items:fmt(review.items), checks:fmt(review.checks)})),
      node('p', '', batchLabel(step)));
    block.dataset.followUp = step;
    block.open = true;
    const list = node('ul', '');
    for (const [reason, group] of Object.entries(review.reasons)) {
      const counts = [];
      group.by_target.forEach((count, index) => {
        if (count) counts.push(t('targetHealth.service', {number:fmt(index + 1)}) + ' × ' + fmt(count));
      });
      list.append(node('li', '', node('strong', '', diagnosisReason(reason)), ' · ', counts.join(' · ')));
    }
    block.append(list);
    return block;
  }
  function recheckPlan(plan) {
    const block = node('details', 'advanced-accordion',
      node('summary', '', batchLabel('planTitle', {count:fmt(plan.checks)})),
      node('p', '', batchLabel('plan_' + plan.recovery)),
      node('p', 'hint', batchLabel('planScope')));
    block.dataset.recheckPlan = plan.recovery;
    block.open = plan.checks > 0;
    const positions = items => {
      const ranges = [];
      for (let i = 0; i < items.length; i++) {
        const start = items[i];
        while (items[i + 1] === items[i] + 1) i++;
        ranges.push(start === items[i] ? fmt(start) : fmt(start) + '–' + fmt(items[i]));
      }
      return ranges.join(', ');
    };
    const appendGroups = (groups, earlier) => {
      const list = node('ul', '');
      for (const group of groups) {
        const row = node('li', '');
        if (earlier) {
          const cause = {internet_connection:'plan_network', dns_failure:'plan_dns', target:'plan_target'};
          row.append(node('strong', '', batchLabel('planSource', {job:fmt(group.job), recent:fmt(group.recent)})),
            ' · ', batchLabel(cause[group.reason]));
        } else {
          row.append(node('strong', '', diagnosisReason(group.reason)));
        }
        row.append(node('div', '', batchLabel('planPositions', {
          items:positions(group.items), services:numbers(group.targets.map(index => index + 1))})));
        list.append(row);
      }
      block.append(list);
    };
    if (plan.checks) appendGroups(plan.recheck, true);
    block.append(node('h4', '', batchLabel('planSelected')));
    appendGroups(plan.selected, false);
    if (plan.omitted_items)
      block.append(node('p', '', batchLabel('planOmitted', {count:fmt(plan.omitted_items)})));
    return block;
  }
  function pauseSection(pause) {
    const cause = pause.http_status === 429 ? 'stopRate' :
      pause.delay === 'unspecified' ? 'stopRepeated' : 'stopGateway';
    const message = batchLabel(cause, {number:fmt(pause.target + 1), status:pause.http_status});
    const delay = pause.delay === 'active' ? batchLabel('stopWait', {seconds:fmt(pause.remaining_s)}) :
      batchLabel(pause.delay === 'expired' ? 'stopExpired' : 'stopUnspecified');
    const section = node('section', '', node('p', '', node('strong', '', message), ' ', delay),
      node('p', 'hint', batchLabel('stopScope', {count:fmt(pause.pending)})));
    section.dataset.servicePause = pause.delay;
    return section;
  }
  function batchSummary(report, recovery, offer) {
    const counts = (values, paired = false) => Object.entries(values).map(([key, n]) => {
      const match = paired && {connection:'pairedConnection', passed:'pairedPass'}[key];
      return (match ? text(match) : batchSignal(key)) + ' × ' + fmt(n);
    }).join(' · ');
    const summary = node('div', '', node('p', 'hint', batchLabel('scope')),
      node('p', '', batchLabel('total', {total:fmt(report.total), missing:fmt(report.unavailable),
        untimed:fmt(report.untimed), hosts:fmt(report.target_hosts)})));
    const families = report.endpoint_families;
    if (families && ['asymmetry', 'recovery'].includes(families.finding))
      summary.prepend(familySummary(families));
    const overall = report.diagnosis;
    if (overall) {
      const headline = verdict(overall, report.total, recovery, report.connectivity);
      headline.dataset.diagnosis = overall.finding;
      summary.prepend(node('h4', '', batchLabel('whole')), headline);
    }
    const pause = report.service_pause;
    if (pause) summary.prepend(pauseSection(pause));
    if (report.follow_up?.items) summary.append(followUpSection(report.follow_up));
    if (report.recheck_plan) summary.append(recheckPlan(report.recheck_plan));
    const https = httpsSummary(report.https_comparison);
    if (https) summary.append(https);
    for (const row of report.https_comparisons || []) {
      if (!row.target) continue;
      const selected = httpsSummary(row.direct_comparison);
      if (selected) summary.append(selected);
    }
    if (report.https_comparisons?.length)
      summary.append(httpsByService(report.https_comparisons, offer));
    if (report.connectivity) summary.append(timeline(report.connectivity));
    const win = report.control_window;
    if (win) {
      const partial = node('section', '', node('h4', '', batchLabel('partial')),
        node('p', '', batchLabel('coverage', {rows:fmt(win.rows), total:fmt(report.total),
          before:fmt(win.before), after:fmt(win.after), seconds:fmt(win.control_offset_s)})),
        node('p', 'hint', batchLabel('range', {start:fmt(win.start_offset_s), end:fmt(win.end_offset_s),
          rows:fmt(win.rows), hosts:fmt(win.endpoint_hosts) + (win.hosts_capped ? '+' : '')})),
        verdict(win.diagnosis, report.total, recovery));
      partial.dataset.controlWindow = win.diagnosis.finding;
      summary.append(partial);
    }
    const history = report.control_history;
    if (history) {
      const observed = node('section', '', node('h4', '', batchLabel('intervals')));
      observed.dataset.controlHistory = history.diagnosis.finding;
      if (history.partial_jobs.length)
        observed.append(node('p', 'hint', batchLabel('intervalScope', {jobs:numbers(history.partial_jobs)})));
      observed.append(verdict(history.diagnosis, report.total, null, history), timeline(history));
      summary.append(observed);
    }
    if (!report.windows.length) {
      summary.append(node('p', '', text('unknown') + ' · ' + batchLabel('untimed_items')));
      return summary;
    }
    summary.append(node('h4', '', batchLabel('windows', {seconds:fmt(report.window_seconds)})),
      node('p', '', counts(report.findings)));
    if (report.omitted_windows) summary.append(node('p', 'hint', batchLabel('omitted', {count:fmt(report.omitted_windows)})));
    const service = target => t('targetHealth.service', {number:fmt(target + 1)});
    for (const win of report.windows.slice().reverse()) {
      const title = [batchSignal(win.finding)];
      if (win.failed_item) title.push(text('item') + ' ' + fmt(win.failed_item));
      if (win.failed_targets) title.push(win.failed_targets.map(service).join(', '));
      const range = batchLabel('range', {start:fmt(win.start_offset_s), end:fmt(win.end_offset_s),
        rows:fmt(win.rows), hosts:fmt(win.endpoint_hosts) + (win.hosts_capped ? '+' : '')});
      const block = node('details', 'advanced-accordion', node('summary', '', title.join(' · '), node('br'), range));
      block.dataset.batchWindow = win.finding;
      block.open = win === report.windows.at(-1);
      if (win.finding !== 'passed') {
        const cause = {target:'pairedTarget', path:'pairedConnection', device_network:'pairedDevice'}[win.cause];
        block.append(node('p', '', text(cause || 'pairedUnknown')));
        if (!cause && win.corroborated_target === 0) block.append(node('p', '', service(0) + ' · ' + text('pairedTarget')));
      }
      if (win.reasons.length) block.append(node('p', 'hint', win.reasons.map(batchSignal).join(' · ')));
      block.append(node('ul', '', ...win.targets.map(row => {
        const item = node('li', '', service(row.target) + ' · ' + counts(row.counts));
        const read = row.interruption;
        if (read) {
          if (read.finding !== win.finding) item.append(node('div', '', batchSignal(read.finding)));
          item.append(node('div', '', readRange(read)));
          if (read.direct_body) item.append(directRead(read));
          else if (read.direct_status) item.append(node('div', 'hint', batchLabel('directStatus', {status:read.direct_status})));
        }
        return item;
      })));
      if (Object.keys(win.first_target_pairs).length) {
        block.append(node('p', 'hint', batchLabel('pairs') + ' · ' + counts(win.first_target_pairs, true)));
      }
      summary.append(block);
    }
    return summary;
  }
  const periodLabel = (key, values) => uiLabel('diagnosisPeriod.' + key, values);
  function periodGap(code) {
    if (['different_path', 'insufficient_failure_times'].includes(code)) return periodLabel(code);
    if (['paths_not_comparable', 'insufficient_control_times', 'peer_progress_unconfirmed',
         'first_target_only', 'incomplete_or_failed_sibling', 'conflicting_paths'].includes(code))
      return evidenceGap(code);
    if (code === 'read_progress_unconfirmed') return controlLabel('direct_unconfirmed');
    if (['direct_read_further','direct_shorter','direct_same_threshold','direct_also_interrupted',
         'direct_unconfirmed'].includes(code)) return controlLabel(code);
    return diagnosisReason(code);
  }
  function periodPaths(row) {
    const parts = [batchLabel('httpsTotals', {passed:fmt(row.passed), failed:fmt(row.failed)})];
    if (row.item) parts.push(batchLabel('httpsPosition', {item:fmt(row.item)}));
    if (row.status) parts.push('HTTP ' + row.status);
    return parts.join(' · ');
  }
  function periodFinding(win, https) {
    const parts = [];
    if (https) {
      if (win.event === 'recovery' || win.event === 'paths_recovered') {
        parts.push(batchLabel(win.event === 'recovery' ? 'reviewRecovered' : 'reviewPathsBack',
          {seconds:fmt(win.elapsed_s), status:win.previous_status}));
      } else if (win.finding === 'path') {
        const item = win.failed_item ?? win.failed_items.find(row => row.job === Math.max(...win.rows)).item;
        parts.push(batchLabel('httpsPath', {item:fmt(item)}));
      } else if (win.finding === 'paths_passed') {
        parts.push(batchLabel('reviewPaths'));
      } else if (Object.hasOwn(httpsLabels, win.finding)) {
        parts.push(batchLabel(httpsLabels[win.finding]));
      } else {
        parts.push(text('unknown'), periodGap(win.reason));
      }
      if (win.http_status != null) parts.push('HTTP ' + win.http_status);
      if (win.stage === 'certificate_verification') parts.push(batchLabel('httpsCertificate'));
      if (win.stage === 'tls_negotiation') parts.push(batchLabel('httpsHandshake'));
    } else {
      const cause = win.finding;
      if (cause === 'path') parts.push(batchLabel('single_address'), text('pairedConnection'));
      else if (cause === 'target') parts.push(t('targetHealth.service', {number:fmt(win.target + 1)}),
        'HTTP ' + win.status, batchLabel('target'), text('pairedTarget'));
      else if (cause === 'gateway_response') parts.push(gatewayResponse(win));
      else if (cause === 'internet_connection') parts.push(batchLabel('connectionLoss'));
      else if (cause === 'dns_failure') parts.push(batchLabel('dns_failure'));
      else if (cause === 'passed') parts.push(batchLabel('httpsPassed'));
      else if (cause === 'client_limit') parts.push(batchLabel('client_limit'));
      else if (['interrupted_transfer', 'path_interruption'].includes(cause)) {
        parts.push(text('interruption'), readRange(win));
        if (win.failed_item) parts.push(batchLabel('httpsPosition', {item:fmt(win.failed_item)}));
        if (win.direct_comparison) parts.push(controlLabel(win.direct_comparison));
      } else {
        parts.push(text('unknown'), ...win.reasons.map(periodGap));
      }
      if (win.event === 'recovery') parts.push(periodLabel('recovered', {seconds:fmt(win.elapsed_s)}));
      if (['incident', 'repeated', 'recurrence'].includes(win.event)) parts.push(text(win.event));
      const series = win.sequence;
      if (series?.finding === 'repeated_path') {
        parts.unshift(periodLabel('repeat', {count:fmt(series.jobs)}));
      } else if (series?.finding === 'repeated_threshold') {
        parts.push(evidenceLabel('transferRepeat'));
      } else if (series) parts.push(periodGap(series.finding));
    }
    if (win.event === 'unconfirmed') {
      parts.push(periodGap(https ? win.reason : win.reasons[0]), batchLabel('plan_unconfirmed'));
    }
    return parts.join(' · ');
  }
  function periodTimeline(windows, selected, title, https) {
    // A gap can truncate one series before the other. Map each local job
    // number to its own suffix, never to a queue position or the other series.
    const count = windows.reduce((n, win) => n + win.rows.length, 0);
    const jobs = selected.slice(0, count).reverse();
    const list = node('ol');
    const section = node('details', 'advanced-accordion', node('summary', '', title),
      node('p', 'hint', uiLabel('failures.historyCount', {used:fmt(count), total:fmt(selected.length)})), list);
    section.open = !https || windows.some(win => win.event || !['passed','unknown','paths_passed'].includes(win.finding));
    for (const win of windows) {
      if (!win.rows.length) continue;
      const interval = {jobs:numbers(win.rows), start:fmt(win.start_offset_s), end:fmt(win.end_offset_s)};
      const label = https ? periodLabel('interval', interval) :
        batchLabel('observed', {...interval, checks:fmt(win.control_times)});
      const line = node('li', '', node('strong', '', label), node('div', '', periodFinding(win, https)));
      line.dataset.periodFinding = win.finding;
      if (win.event) line.dataset.periodEvent = win.event;
      if (win.sequence) line.dataset.sequence = win.sequence.finding;
      if (win.failed_items)
        line.append(node('div', '', win.failed_items.map(row =>
          periodLabel('position', {job:fmt(row.job), item:fmt(row.item)})).join(' · ')));
      const source = node('details', '', node('summary', '', text('job')));
      for (const n of win.rows) {
        source.append(node('div', '', fmt(n) + ' · ' + jobs[n - 1].text));
        const row = win.paths?.find(r => r.job === n);
        if (row) source.append(node('div', 'hint', periodPaths(row)));
        const control = win.controls?.find(c => c.job === n);
        if (!control) continue;
        const status = control.http_status == null ? controlLabel('noStatus') : 'HTTP ' + control.http_status;
        source.append(node('div', 'hint', uiLabel('failures.atOffset', {seconds:fmt(control.offset_s)}) +
          ' · DNS ' + (control.dns_passed ? '✓' : '×') + ' · TCP ' + (control.tcp_passed ? '✓' : '×') + ' · ' + status));
      }
      line.append(source);
      list.append(line);
    }
    return section;
  }
  function periodSummary(report, selected) {
    const review = report.service_review;
    const all = review.windows.at(-1), service = report.service_windows.at(-1);
    const title = batchLabel('httpsSelected', {number:fmt(report.service)});
    const area = node('section');
    area.dataset.periodService = String(report.service);
    if (report.service_pause) area.append(pauseSection(report.service_pause));
    if (!all) {
      area.append(node('p', '', text('unknown') + ' · ' + diagnosisReason(review.reason)),
        node('p', '', batchLabel('review_gaps')));
      return area;
    }
    const overall = node('section', '', node('h4', '', periodLabel('overall')),
      node('p', '', periodFinding(all, false)));
    const specific = node('section', '', node('h4', '', title), node('p', '', periodFinding(service, true)));
    const selectedPaths = service.paths?.find(row => row.job === Math.max(...service.rows));
    if (service.finding === 'unknown' && selectedPaths)
      specific.append(node('p', 'hint', [text('anchor'), batchLabel('httpsServices'),
        periodPaths(selectedPaths)].join(' · ')));
    if (service.finding === 'unknown' && all.finding !== 'unknown') area.append(overall, specific);
    else area.append(specific, overall);
    const scope = all.sequence?.finding;
    let advice = batchLabel('review_gaps');
    if (['different_path','paths_not_comparable'].includes(scope) || all.event === 'unconfirmed' ||
        service.event === 'unconfirmed' || all.reasons.some(r => ['different_path','paths_not_comparable'].includes(r)))
      advice = periodLabel('match');
    else if (['internet_connection','dns_failure'].includes(all.finding) ||
             review.finding === 'possible_internet_connection') advice = batchLabel('check_network');
    else if (all.finding === 'path' || service.finding === 'path') advice = batchLabel('inspect_path');
    else if (service.finding === 'shared' && service.http_status >= 500 || all.finding === 'target')
      advice = batchLabel('reviewGateway');
    else if (service.stage === 'http' || ['gateway_response','path_interruption','interrupted_transfer'].includes(all.finding))
      advice = batchLabel('review_service');
    else if (service.finding === 'passed' && all.finding === 'passed' && !review.stopped_at)
      advice = evidenceLabel('passed');
    area.append(node('p', '', node('strong', '', advice)));
    if (review.stopped_at) area.append(node('p', 'hint', diagnosisReason(review.stopped_at)));
    if ([all, service].some(w => w.finding !== 'unknown' && w.latest_window_fresh === false))
      area.append(node('p', 'hint', periodLabel('stale')));
    area.append(node('p', 'hint', periodLabel('offsets')),
      periodTimeline(review.windows, selected, periodLabel('overall'), false),
      periodTimeline(report.service_windows, selected, title, true));
    return area;
  }
  async function periodForm(content, jobs, current) {
    const options = [...jobs.options].slice(jobs.selectedIndex);
    const request = {job_id:jobs.value, batch:true};
    const keys = rows => rows.map(job => job.value);
    const failed = error => {
      if (current()) content.textContent = error?.code === 'batch_unavailable' ? batchLabel('profile') : text('failed');
    };
    try {
      const data = await api(path, {...request, period:'choices', jobs:keys(options)});
      if (!current()) return;
      const eligible = data.positions.map(i => options[i]);
      if (eligible.length < 2) {
        content.textContent = periodLabel('empty');
        return;
      }
      const first = node('select'), service = node('select'), output = node('section');
      first.id = 'period-first-job';
      service.id = 'period-service';
      output.setAttribute('role', 'status');
      for (const job of eligible.slice(1).reverse()) first.add(new Option(job.text, job.value));
      for (let n = 1; n <= data.services; n++)
        service.add(new Option(t('targetHealth.service', {number:fmt(n)}), String(n)));
      const run = button(evidenceLabel('run'), async () => {
        if (run.disabled || !current()) return;
        const selected = eligible.slice(0, eligible.length - first.selectedIndex);
        const number = Number(service.value);
        first.disabled = service.disabled = run.disabled = true;
        output.textContent = uiLabel('provider.loading');
        try {
          const report = await api(path, {...request, period:'review', jobs:keys(selected), service:number},
            {timeoutMs:60000});
          if (!current()) return;
          if (report.service !== number) throw new Error();
          output.replaceChildren(periodSummary(report, selected));
        } catch (error) { failed(error); }
        finally { first.disabled = service.disabled = run.disabled = false; }
      });
      for (const input of [first, service]) input.addEventListener('change', () => output.replaceChildren());
      content.replaceChildren(node('p', 'hint', periodLabel('scope')),
        node('div', 'dialog-tools', node('label', '', periodLabel('from'), first),
          node('label', '', uiLabel('ownerArchive.service'), service), run), output);
    } catch (error) { failed(error); }
  }
  const digestLabel = (key, values) => uiLabel('digest.' + key, values);
  const serviceName = n => t('targetHealth.service', {number:fmt(n)});
  const privateLabel = (key, values) => uiLabel('privateDirect.' + key, values);
  function directOutcome(info, label) {
    if (!['timeout', 'no_response'].includes(info.direct_result)) return label;
    const stages = {dns:'stageDns', tcp:'stageTcp', tls:'stageTls', send:'stageSend', headers:'stageHeaders'};
    const key = Object.hasOwn(stages, info.direct_stage) ? stages[info.direct_stage] : 'stageUnknown';
    return privateLabel(key) + ' · ' + label;
  }
  function privateComparison(info, selection, started, current, refresh) {
    const section = node('section');
    section.dataset.privateComparison = info.state;
    if (info.state === 'unavailable') {
      section.append(batchLabel('unusable'));
      return section;
    }
    const {service, paths, failed_paths} = info;
    const outcome = (result, status) => {
      if (result === 'certificate_verification') return batchLabel('httpsCertificate');
      if (result === 'timeout') return t('targetHealth.timeout');
      return status == null ? controlLabel('noStatus') : 'HTTP ' + status;
    };
    const until = started + info.fresh_ms;
    section.append(node('h3', '', batchLabel('httpsSelected', {number:fmt(service)})),
      node('p', '', privateLabel('paths', {failed:fmt(failed_paths), total:fmt(paths)}) +
        ' · ' + (info.path_stage ? t('diag.stage.' + info.path_stage) + ' · ' : '') +
        outcome(info.path_result, info.path_status)));
    if (info.state === 'recorded') {
      if (info.finding === 'unconfirmed') {
        section.append(node('strong', '', privateLabel('unconfirmed')));
        return section;
      }
      const direct = directOutcome(info, outcome(info.direct_result, info.direct_status));
      section.append(node('strong', '', privateLabel('saved') + ' · ' + direct));
      const advice = {
        direct_passed:privateLabel('passed'), same_response:privateLabel('same'),
        same_certificate_failure:privateLabel('both'), direct_limited:t('targetHealth.tip.rate_limit'),
        different_response:batchLabel('reviewGateway')
      };
      section.append(node('p', '', advice[info.finding] || text('pairedUnknown')));
      const stale = () => { if (current()) section.append(node('p', 'hint', periodLabel('stale'))); };
      if (info.fresh && until > performance.now()) setTimeout(stale, until - performance.now());
      else section.append(node('p', 'hint', periodLabel('stale')));
      return section;
    }
    if (info.state !== 'available' || !(until > performance.now())) {
      section.append(controlLabel('control_expired'));
      return section;
    }
    return privateConsent(section, info, selection, until, current, refresh);
  }
  function privateConsent(section, info, selection, until, current, refresh) {
    const {service} = info;
    const route = '/api/results/direct-control';
    const field = node('input'), status = node('div');
    field.autocomplete = 'off';
    field.spellcheck = false;
    field.autocapitalize = 'off';
    field.maxLength = 512;
    status.setAttribute('role', 'status');
    let timer, revision = 0;
    function expire() {
      if (!current()) return;
      ++revision;
      field.value = '';
      section.replaceChildren(controlLabel('control_expired'));
    }
    function reset() {
      ++revision;
      clearTimeout(timer);
      status.replaceChildren();
      preview.disabled = !field.value;
      timer = setTimeout(expire, until - performance.now());
    }
    const preview = button(controlLabel('preview'), async () => {
      if (!current() || !field.value || preview.disabled) return;
      const start = performance.now();
      if (start >= until) return expire();
      const ticket = ++revision;
      const request = {job_id:selection.job_id, collection_id:selection.collection_id,
        service, direct_service:field.value};
      const valid = () => current() && revision === ticket && field.value === request.direct_service;
      preview.disabled = true;
      status.textContent = uiLabel('provider.loading');
      try {
        const data = await api(route, {...request, action:'preview_private'});
        if (!valid()) return;
        const deadline = Math.min(until, start + data.expires_ms);
        const left = deadline - performance.now();
        if (!(left > 0 && left <= 30000) || !/^[0-9a-f]{64}$/.test(data.preview_token) ||
            ['service','paths','failed_paths','path_result','path_status'].some(k => info[k] !== data[k]))
          throw new Error();
        const owner = node('input'), consent = node('input');
        const run = button(controlLabel('run'), async () => {
          if (!valid() || !status.contains(run) || run.disabled || !owner.checked || !consent.checked) return;
          if (performance.now() >= deadline) return expire();
          clearTimeout(timer);
          run.disabled = true;
          field.value = '';
          section.replaceChildren(controlLabel('wait'));
          try {
            const result = await api(route, {...request, action:'run_private', preview_token:data.preview_token,
              owner:true, confirm_direct:true}, {timeoutMs:60000});
            if (result.saved !== true || result.service !== service) throw new Error();
            if (current()) refresh();
          } catch (error) {
            if (!current()) return;
            const code = error?.code;
            const reason = ['control_dns','control_address','control_changed','control_expired','control_busy',
              'control_preview'].includes(code) ? controlLabel(code) + ' ' : '';
            section.replaceChildren(reason + privateLabel('reread'));
          }
        });
        run.disabled = true;
        for (const box of [owner, consent]) {
          box.type = 'checkbox';
          box.autocomplete = 'off';
          box.addEventListener('change', () => { run.disabled = !owner.checked || !consent.checked; });
        }
        clearTimeout(timer);
        timer = setTimeout(() => {
          if (!valid()) return;
          reset();
          status.textContent = controlLabel('control_preview');
        }, left);
        status.replaceChildren(node('p', '', controlLabel('serviceReview', {
          number:fmt(service), revision:fmt(data.revision), seconds:fmt(Math.ceil(left / 1000))})),
          node('strong', '', privateLabel('warning')),
          node('div', 'button-row', node('label', '', owner, controlLabel('owner')),
            node('label', '', consent, privateLabel('consent')), run));
      } catch (error) {
        if (!valid()) return;
        const code = error?.code;
        const known = ['control_preview','control_changed','control_expired','control_exists','control_busy'];
        status.textContent = code === 'control_url' ? privateLabel('wrong') :
          controlLabel(known.includes(code) ? code : 'control_unavailable');
        if (code === 'control_busy' || code === 'control_preview') preview.disabled = false;
      }
    });
    section.append(node('div', 'dialog-tools', node('label', '', privateLabel('url'), field), preview), status);
    field.addEventListener('input', reset);
    reset();
    return section;
  }
  function digestConclusion(data) {
    const {finding, service, failed_item, http_status, stage} = data;
    const parts = service ? [serviceName(service)] : [];
    let advice = batchLabel('review_gaps');
    if (stage) {
      parts.push(periodFinding(data, true));
    } else {
      if (http_status && !['service_pause','rate_limit'].includes(finding)) parts.push('HTTP ' + http_status);
      if (failed_item) parts.push(batchLabel('httpsPosition', {item:fmt(failed_item)}));
      switch (finding) {
        case 'device_offline': parts.push(explainLabel('kind.device_network')); break;
        case 'timeout':
          parts.push(t('targetHealth.timeout'));
          if (service && data.history?.jobs) parts.push(digestLabel('episodes.peers'));
          parts.push(text('pairedUnknown'));
          break;
        case 'service_pause':
          if (!data.pause) parts.push(uiLabel('outage.interrupted', {status:http_status}));
          break;
        case 'rate_limit': parts.push(t('targetHealth.rate_limit')); break;
        case 'goal_reached': parts.push(digestLabel('stopped')); advice = ''; break;
        case 'incomplete': parts.push(evidenceLabel('incomplete_queue')); break;
        case 'isolated_observation': parts.push(batchLabel('single_address'), text('pairedUnknown')); break;
        case 'gateway_observed':
        case 'gateway_response':
          parts.push(batchLabel('gateway_response'));
          if (!data.private_comparison) parts.push(batchLabel('target_control_missing'));
          break;
        case 'target': parts.push(batchLabel('target'), text('pairedTarget')); break;
        case 'path': parts.push(batchLabel('single_address'), text('pairedConnection')); break;
        case 'dns_failure': parts.push(batchLabel('dns_failure')); break;
        case 'internet_connection': parts.push(batchLabel('connectionLoss')); break;
        case 'possible_internet_connection':
          parts.push(batchLabel('shared_connection'), text('pairedDevice'), batchLabel('insufficient_control_times'));
          break;
        case 'passed': parts.push(text('pairedPass')); break;
        case 'paths_passed': parts.push(batchLabel('reviewPaths')); break;
        case 'unstable': parts.push(text('unstable')); break;
        case 'client_limit': parts.push(batchLabel('client_limit')); break;
        case 'mixed_transfers': parts.push(batchLabel('client_limit'), text('interruption')); break;
        case 'partial_transfer':
        case 'path_interruption':
        case 'interrupted_transfer': parts.push(text('interruption'), text('pairedUnknown')); break;
        default:
          parts.push(data.queue.confirmed === data.queue.total ? batchLabel('reviewPaths') : text('pairedUnknown'));
          if (data.reason) parts.push(data.reason === 'incomplete' && data.attempts_per_service === 1
            ? batchLabel('insufficient_attempts') : periodGap(data.reason));
      }
      if (data.event === 'recovery') parts.push(periodLabel('recovered', {seconds:fmt(data.elapsed_s)}));
      if (data.event === 'unconfirmed') parts.push(batchLabel('plan_unconfirmed'));
      if (data.sequence?.finding === 'repeated_path') parts.push(periodLabel('repeat', {count:fmt(data.sequence.jobs)}));
      else if (data.sequence?.finding === 'repeated_threshold') parts.push(evidenceLabel('transferRepeat'));
      else if (data.sequence) parts.push(periodGap(data.sequence.finding));
    }
    if (finding === 'rate_limit') advice = uiLabel('outage.rate') + ' ' + t('targetHealth.tip.rate_limit');
    else if (finding === 'timeout' && service && data.history?.jobs) advice = batchLabel('reviewGateway');
    else if (['timeout','device_offline','internet_connection','possible_internet_connection','dns_failure'].includes(finding))
      advice = batchLabel('check_network');
    else if (['service_pause','gateway_response','gateway_observed','target'].includes(finding) ||
             finding === 'shared' && http_status >= 500) advice = batchLabel('reviewGateway');
    else if (['isolated_observation','path'].includes(finding)) advice = batchLabel('inspect_path');
    else if (finding === 'client_limit') advice = t('targetHealth.tip.response_limit');
    else if (['mixed_transfers','partial_transfer','path_interruption','interrupted_transfer'].includes(finding))
      advice = t('targetHealth.tip.response_limit') + ' ' + batchLabel('review_service');
    else if (data.event === 'unconfirmed') advice = periodLabel('match');
    else if (['passed','paths_passed'].includes(finding) ||
             finding === 'unknown' && data.queue.confirmed === data.queue.total) advice = evidenceLabel('passed');
    else if (stage === 'http') advice = batchLabel('review_service');
    else if (stage) advice = ''; // The localized TLS message already gives the next step.
    const block = node('section');
    block.dataset.digestFinding = finding;
    if (parts.length) block.append(node('strong', '', parts.join(' · ')));
    if (data.pause) block.append(pauseSection({...data.pause, target:data.pause.service - 1, pending:data.queue.pending}));
    else if (data.wait_s) block.append(node('p', '', batchLabel('stopWait', {seconds:fmt(data.wait_s)})));
    if (advice) block.append(node('p', '', advice));
    return block;
  }
  const pathGroups = ['recovered', 'still_failing', 'unconfirmed'];
  const pathCount = (key, count) => digestLabel('paths.' + key) + ' · ' + fmt(count);
  function pathSummary(paths) {
    const area = node('section', 'digest-paths', node('h3', '', digestLabel('paths.title')));
    if (paths.unavailable_runs.length) {
      area.append(node('p', '', digestLabel('paths.gaps', {
        runs:paths.unavailable_runs.map(n => fmt(n)).join(', ')})));
    }
    if (pathGroups.some(key => paths[key].length)) {
      area.append(node('strong', '', pathGroups.map(key => pathCount(key, paths[key].length)).join(' · ')),
        node('p', 'hint', digestLabel('paths.scope')));
    } else area.append(node('p', '', digestLabel('paths.empty')));
    return area;
  }
  function pathRow(row) {
    const run = (number, code) => {
      const result = code === 'connection' ? uiLabel('ownerExchange.noReply') :
        code === 'inconclusive' ? uiLabel('comparison.inconclusive') : batchSignal(code);
      return digestLabel('paths.run', {number:fmt(number)}) + ' · ' + result;
    };
    const sequence = [run(row.first_run, row.first_failure)];
    if (row.last_pass_run && row.last_pass_run < row.last_run) sequence.push(run(row.last_pass_run, 'passed'));
    sequence.push(row.last_run ? run(row.last_run, row.last_result) : digestLabel('paths.noFollowUp'));
    return node('li', '', node('strong', '', text('item') + ' ' + fmt(row.item)), ' · ', sequence.join(' → '));
  }
  function pathDetails(key, rows) {
    // At most one page per open group, even for 500 entries across 20 services.
    const details = node('details', '', node('summary', '', pathCount(key, rows.length)));
    details.dataset.digestPaths = key;
    const list = node('ul');
    let offset = 0;
    const previous = button(uiLabel('traffic.previous'), () => show(offset - limit));
    const next = button(uiLabel('traffic.next'), () => show(offset + limit));
    const range = node('span');
    function show(start) {
      offset = start;
      const end = Math.min(start + limit, rows.length);
      previous.disabled = !start;
      next.disabled = end === rows.length;
      range.textContent = fmt(start + 1) + '–' + fmt(end) + ' / ' + fmt(rows.length);
      list.replaceChildren(...rows.slice(start, end).map(pathRow));
    }
    if (rows.length > limit) details.append(node('div', 'dialog-tools', previous, range, next));
    details.append(list);
    details.addEventListener('toggle', () => {
      if (details.open) show(offset);
      else list.replaceChildren();
    });
    return details;
  }
  const episodeLabel = (key, values) => digestLabel('episodes.' + key, values);
  function episodeRow(row) {
    const {first_job, last_job, scope, stage, failed_item, failed_paths, returned_from, recovered_job} = row;
    const jobs = first_job === last_job ? fmt(first_job) : fmt(first_job) + '–' + fmt(last_job);
    const line = node('li', '', node('strong', '', episodeLabel('jobs', {jobs})), ' · ');
    if (scope === 'mixed') {
      line.append(episodeLabel('mixed'));
      return line;
    }
    const parts = [scope === 'path' ? batchLabel('httpsPosition', {item:fmt(failed_item)}) :
      episodeLabel(scope, {count:fmt(failed_paths)})];
    if (stage === 'http') parts.push('HTTP ' + row.http_status);
    else if (stage === 'connection') parts.push(row.timeout ? t('targetHealth.timeout') : text('connection'));
    else if (stage === 'certificate_verification') parts.push(batchLabel('httpsCertificate'));
    else if (stage === 'tls_negotiation') parts.push(batchLabel('httpsHandshake'));
    if (returned_from) parts.push(episodeLabel('returned', {job:fmt(returned_from)}));
    for (const change of row.changes || []) parts.push(episodeLabel('changed_' + change));
    if (recovered_job) parts.push(episodeLabel('pass', {job:fmt(recovered_job)}));
    line.append(parts.join(' · '));
    return line;
  }
  function episodeReport(report, jobs) {
    const {finding, evidence, episodes, recoveries, recurrences} = report;
    const block = node('div');
    block.dataset.digestRecurrence = finding;
    if (evidence === 'insufficient_jobs') {
      block.append(episodeLabel('insufficient'));
      return block;
    }
    const title = finding === 'passed' ? digestLabel('trend.passed', {count:fmt(jobs)}) :
      episodeLabel(finding === 'unknown' ? 'mixed' : finding);
    block.append(node('strong', '', title));
    if (episodes.length) block.append(' ', episodeLabel('counts', {
      recoveries:fmt(recoveries), recurrences:fmt(recurrences)}), node('ul', '', ...episodes.map(episodeRow)));
    return block;
  }
  function savedChecks(groups, total, started, current) {
    const block = node('div', '', node('strong', '', privateLabel('checks')),
      node('div', 'hint', privateLabel('order')));
    block.dataset.directChecks = '';
    function outcome(code, status) {
      if (code === 'certificate_verification') return privateLabel('cert');
      if (code === 'timeout') return t('targetHealth.timeout');
      if (code === 'unconfirmed') return privateLabel('noCheck');
      return status == null ? controlLabel('noStatus') : 'HTTP ' + status;
    }
    const numbers = items => items.map(n => fmt(n)).join(', ');
    for (const group of groups) {
      const {stage, path_result, path_status, failed_items, outcomes} = group;
      const failure = (path_result === 'timeout' ? t('diag.stage.' + stage) + ' · ' : '') +
        outcome(path_result, path_status);
      const heading = node('div', '', privateLabel('paths', {failed:fmt(failed_items.length), total:fmt(total)}),
        ' · ', node('strong', '', failure));
      block.append(heading);
      if (failed_items.length === 1)
        heading.append(' · ', batchLabel('httpsPosition', {item:fmt(failed_items[0])}));
      else if (failed_items.length < total)
        block.append(node('details', '', node('summary', '', batchLabel('planSelected')), numbers(failed_items)));
      const list = node('ul');
      for (const row of outcomes) {
        const label = directOutcome(row, outcome(row.direct_result, row.direct_status));
        const item = node('li', '', node('strong', '', label + ' × ' + fmt(row.count)), ' · ',
          privateLabel('jobList', {jobs:numbers(row.jobs)}));
        if (row.finding === 'direct_limited') item.append(' · ', t('targetHealth.tip.rate_limit'));
        list.append(item);
      }
      block.append(list);
      const stale = () => { if (current()) heading.append(' ', node('strong', '', episodeLabel('historical'))); };
      const remaining = group.fresh_ms - (performance.now() - started);
      if (!group.historical && remaining > 0) setTimeout(stale, remaining);
      else stale();
    }
    return block;
  }
  function digestService(service, total, paths, compared, started, current) {
    const {comparison, runs, observations, attempts} = service;
    const area = node('section', '', node('h4', '', serviceName(service.service) + ' · ' +
      digestLabel('passes', {count:fmt(service.confirmed), total:fmt(total)})));
    area.dataset.digestService = service.service;
    const recurrence = service.history?.recurrence;
    if (recurrence) area.append(episodeReport(recurrence, service.history.failed_paths?.length));
    if (service.history?.failed_paths) {
      const {finding, failed_item, failed_paths, http_status, consecutive} = service.history;
      const reading = [digestLabel('trend.' + finding, {count:fmt(consecutive || 0)})];
      if (failed_item) reading.push(batchLabel('httpsPosition', {item:fmt(failed_item)}));
      if (http_status) reading.push('HTTP ' + http_status);
      const trend = node('div');
      if (!recurrence || !['unknown', 'passed'].includes(finding)) trend.append(node('strong', '', reading.join(' · ')));
      trend.append(node('div', 'hint', digestLabel('trend.failed', {series:failed_paths.map(n => fmt(n)).join(' → ')})));
      trend.dataset.digestHistory = finding;
      area.append(trend);
    }
    if (service.history?.direct_checks) area.append(savedChecks(service.history.direct_checks, total, started, current));
    if (comparison) {
      const reading = comparison.failed_paths == null ? periodFinding(comparison, true) :
        [batchLabel('httpsTotals', {passed:fmt(comparison.passed_paths), failed:fmt(comparison.failed_paths)}),
         comparison.http_status ? 'HTTP ' + comparison.http_status : '',
         compared ? '' : periodGap(comparison.reason)].filter(Boolean).join(' · ');
      area.append(node('p', '', reading));
    }
    const counts = (entries, label) => Object.entries(entries).map(([code, count]) =>
      label(code) + ' × ' + fmt(count)).join(' · ');
    const outcomes = counts(attempts, code => {
      const label = t('targetHealth.' + code);
      return label.startsWith('targetHealth.') ? diagnosisReason(code) : label;
    });
    area.append(node('div', '', digestLabel('attempts', {complete:fmt(service.complete), repeats:fmt(service.repeats)}) +
      ' · ' + (outcomes || t('targetHealth.unmeasured'))));
    if (Object.keys(observations).length)
      area.append(node('div', 'hint', text('item') + ' · ' + counts(observations, diagnosisReason)));
    if (service.read_examples) {
      const range = service.min_bytes == null ? '—' : fmt(service.min_bytes) + '–' + fmt(service.max_bytes);
      area.append(node('div', '', digestLabel('bytes', {range, limit:fmt(service.limit_bytes)})),
        node('div', 'hint', service.read_examples.map(row => text('item') + ' ' + fmt(row.item) +
          ' · ' + diagnosisReason(row.reason)).join(' · ')));
    }
    if (runs) {
      const latest = runs.latest === 'transport' ? uiLabel('outage.transport') : diagnosisReason(runs.latest);
      const current = [runs.event && text(runs.event), latest].filter(Boolean);
      if (runs.latest === 'unstable' && runs.last_refusals)
        current.push(counts(runs.last_refusals, status => 'HTTP ' + status));
      area.append(node('strong', '', current.join(' · ')), node('div', '', uiLabel('outage.attempts', runs.last_attempts)));
      if (runs.incidents) area.append(node('div', 'hint', uiLabel('failures.historyTarget', {
        n:service.service, incidents:runs.incidents, recoveries:runs.recoveries,
        recurrences:Math.max(0, runs.incidents - 1)})));
    }
    if (paths) {
      for (const key of pathGroups) {
        const rows = paths[key].filter(row => row.service === service.service);
        if (rows.length) area.append(pathDetails(key, rows));
      }
    }
    return area;
  }
  async function loadDigest(content, selection, current, compare, refresh) {
    const started = performance.now();
    try {
      const data = await api(path, {digest:true, ...selection}, {timeoutMs:60000});
      if (!current()) return;
      const q = data.queue;
      const direct = data.scope === 'private' && refresh && data.private_comparison;
      if (data.version !== 1 || data.scope !== (selection.collection_id === 'public-base' ? 'public' : 'private') ||
          !q.total || q.total !== q.pending + q.unavailable + q.incomplete + q.complete || !data.services.length)
        throw new Error();
      const scope = node('p', 'hint', digestLabel('scope'));
      const time = node('p', 'hint');
      if (q.oldest_age_s != null)
        time.append(digestLabel('ages', {old:fmt(q.oldest_age_s), recent:fmt(q.newest_age_s), fresh:fmt(q.fresh)}));
      if (data.runs) time.append(' ', digestLabel('run', {count:fmt(data.runs), age:fmt(data.last_run_age_s)}),
        ' ', explainLabel('elapsed') + ' · ' + fmt(data.last_run_offset_s) + ' ' + t('unit.sec'));
      const coverage = node('p', '', node('strong', '', digestLabel('passes', {
        count:fmt(q.confirmed), total:fmt(q.total)}) + ' (' + fmt(q.confirmed_percent) + '%)'),
        node('br'), digestLabel('gaps', {complete:fmt(q.complete), incomplete:fmt(q.incomplete),
          unavailable:fmt(q.unavailable), pending:fmt(q.pending)}));
      if (data.search) {
        const {found, goal, reused, reused_confirmed} = data.search;
        coverage.append(node('br'), digestLabel('search', {
          found:fmt(found), goal:goal == null ? '—' : fmt(goal)}));
        if (reused) coverage.append(node('br'), digestLabel('reused', {
          count:fmt(reused), confirmed:fmt(reused_confirmed)}));
      }
      if (data.history) {
        const {jobs, paths, oldest_age_s, newest_age_s, fresh_jobs} = data.history;
        const counts = {jobs:fmt(jobs), paths:fmt(paths)};
        const hasComparisons = direct || data.services.some(s => s.history?.direct_checks);
        if (jobs < 2) time.append(node('br'), batchLabel('plan_not_compared'));
        else time.append(node('br'), node('strong', '', hasComparisons ? privateLabel('history', counts) :
          digestLabel('trend.coverage', counts)), ' ', digestLabel('trend.ages', {
          old:fmt(oldest_age_s), recent:fmt(newest_age_s), fresh:fmt(fresh_jobs)}));
      }
      if (selection.recurrence) {
        if (data.history?.direct_confirmed !== false || data.services.some(s => !s.history?.recurrence))
          throw new Error();
        time.append(node('br'), node('strong', '', episodeLabel('open')));
        if (data.history.jobs >= 2) {
          time.append(' ', episodeLabel('guide', {jobs:fmt(data.history.jobs)}));
          const expire = () => { if (current()) time.append(' ', node('strong', '', episodeLabel('historical'))); };
          const remaining = data.history.fresh_ms - (performance.now() - started);
          if (remaining > 0) setTimeout(expire, remaining);
          else expire();
        }
      } else if (data.scope === 'private' && compare) {
        time.append(node('br'), button(episodeLabel('open'), compare));
      }
      const paths = data.scope === 'private' && data.path_recovery;
      content.replaceChildren(scope, digestConclusion(data), coverage, time,
        ...(direct ? [privateComparison(direct, selection, started, current, refresh)] : []),
        ...(paths ? [pathSummary(paths)] : []),
        node('h3', '', batchLabel(data.scope === 'private' ? 'httpsServices' : 'reviewServices')),
        ...data.services.map(service => digestService(
          service, q.total, paths, direct?.service === service.service, started, current)));
      const stale = () => { if (current()) scope.append(' ', node('strong', '', periodLabel('stale'))); };
      if (data.fresh) setTimeout(stale, data.fresh_ms - (performance.now() - started));
      else stale();
    } catch {
      if (current()) content.textContent = digestLabel('unavailable');
    }
  }

  const digestDialog = document.getElementById('https-digest-dialog');
  function clearDigest() {
    if (digestDialog.open) digestDialog.close();
    digestDialog.removeAttribute('aria-labelledby');
    digestDialog.replaceChildren();
  }
  digestDialog.addEventListener('close', () => { if (!digestDialog.open) clearDigest(); });
  document.addEventListener('pwb:language', clearDigest);
  document.addEventListener('pwb:tab', clearDigest);
  window.addEventListener('pagehide', clearDigest);
  document.getElementById('jobs-list').addEventListener('click', event => {
    const trigger = event.target.closest('[data-job-digest]');
    if (!trigger) return;
    const row = jobsState.view?.jobs.find(job => job.id === trigger.dataset.jobDigest);
    if (!row) return;
    const title = node('h2', '', digestLabel('open'));
    title.id = 'https-digest-title';
    const close = button(t('common.close'), clearDigest);
    const refresh = button(t('common.refresh'), read);
    const selection = {job_id:row.id, collection_id:row.collection_id};
    function read() {
      const content = node('div', '', uiLabel('provider.loading'));
      content.setAttribute('role', 'status');
      digestDialog.replaceChildren(node('div', 'dialog-heading', title, refresh, close), content);
      digestDialog.setAttribute('aria-labelledby', title.id);
      if (!digestDialog.open) digestDialog.showModal();
      const current = () => digestDialog.open && digestDialog.contains(content);
      loadDigest(content, selection, current, () => {
        if (!current()) return;
        selection.recurrence = true;
        read();
        refresh.focus();
      }, read);
    }
    read();
  });
  async function show(initial = '') {
    const id = ++revision;
    const title = node('h2', '', text('title'));
    title.id = 'local-failures-title';
    const close = button(t('common.close'), () => dialog.close());
    const jobs = node('select', ''), controls = node('div', 'dialog-tools');
    const status = node('p', 'hint'), results = node('div', 'table-wrap'), pager = node('div', 'button-row');
    status.setAttribute('role', 'status');
    status.textContent = uiLabel('provider.loading');
    jobs.disabled = true;
    const jobActions = node('div', 'dialog-tools', node('label', '', text('job'), jobs),
      button(t('common.refresh'), () => show(initial)));
    dialog.replaceChildren(node('div', 'dialog-heading', title, close), node('p', 'hint', controlLabel('hint')),
      jobActions, controls, status, results, pager);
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
    function openDetail(trigger, title, ticket, job_id) {
      const serial = ++request;
      const current = () => serial === request && ticket === revision && dialog.open && jobs.value === job_id;
      compare.disabled = trigger === compare;
      const dismiss = button(t('common.close'), () => { hideAttempt(); trigger.focus(); });
      const content = node('div', '', uiLabel('provider.loading'));
      content.setAttribute('role', 'status');
      detail.replaceChildren(node('div', 'dialog-heading', node('h3', '', title), dismiss), content);
      detail.hidden = false;
      detail.focus();
      return {current, content};
    }
    async function compareJob(earlier, direct = null) {
      if (compare.disabled || !dialog.open) return;
      const job_id = jobs.value;
      const title = batchLabel(earlier ? 'priorJobs' : 'open');
      const {current, content} = openDetail(compare, title, revision, job_id);
      if (direct) {
        const status = direct.status == null ? controlLabel('noStatus') : 'HTTP ' + direct.status;
        content.before(node('p', '', controlLabel('recoverySaved', {number:fmt(direct.service), status})));
      }
      try {
        const body = {job_id, batch:true};
        if (earlier) body.connectivity = true;
        const start = performance.now();
        const report = await api(path, body, {timeoutMs:60000});
        if (!current()) return;
        content.replaceChildren(batchSummary(report,
          item => historyButton({item}, revision, job_id, compare),
          info => directCheck({job_id, item:1}, current, result => compareJob(true, result),
            [{target:info.target + 1}], start + info.recovery_ms)));
        if (direct) {
          const block = content.querySelector(`[data-proxy-service="${direct.service}"]`)?.closest('details');
          if (block) block.open = true;
        }
        if (!earlier && jobs.options.length > 1)
          content.prepend(button(batchLabel('priorJobs'), () => compareJob(true)));
        if (earlier && !report.connectivity) content.prepend(node('p', 'hint', text('unknown')));
      } catch (error) {
        if (current()) content.textContent = error?.code === 'batch_unavailable' ? batchLabel('profile') : text('failed');
      } finally {
        if (current()) compare.disabled = false;
      }
    }
    const compare = button(batchLabel('open'), () => compareJob(false));
    compare.id = 'compare-local-job';
    const evidence = button(evidenceLabel('open'), () => {
      const job_id = jobs.value;
      const {current, content} = openDetail(evidence, evidenceLabel('open'), revision, job_id);
      content.replaceChildren(evidenceForm(job_id, current));
    });
    evidence.id = 'compare-local-dns';
    evidence.setAttribute('aria-controls', detail.id);
    const period = button(periodLabel('open'), () => {
      const {current, content} = openDetail(period, periodLabel('open'), revision, jobs.value);
      periodForm(content, jobs, current);
    });
    period.id = 'compare-local-period';
    period.setAttribute('aria-controls', detail.id);
    const digest = button(digestLabel('open'), () => {
      const job_id = jobs.value;
      const {current, content} = openDetail(digest, digestLabel('open'), revision, job_id);
      loadDigest(content, {job_id, collection_id:'public-base'}, current);
    });
    digest.id = 'compare-local-digest';
    digest.setAttribute('aria-controls', detail.id);
    jobActions.append(digest, compare, period, evidence);
    function hideAttempt() {
      ++request;
      compare.disabled = false;
      detail.hidden = true;
      detail.replaceChildren();
    }
    function historyButton(row, ticket, job_id, returnFocus) {
      const label = (name, args) => uiLabel('failures.' + name, args);
      const show = button(text('history'), async () => {
        const title = label('historyTitle', {item:fmt(row.item)});
        // Preserve the actual comparison, including the state of every disclosure.
        const previous = detail.querySelector('[data-diagnosis]') ? [...detail.children] : null;
        const {current, content} = openDetail(returnFocus || show, title, ticket, job_id);
        if (previous) {
          const back = button(batchLabel('back'), () => {
            if (!current()) return;
            ++request;
            compare.disabled = false;
            detail.replaceChildren(...previous);
            show.focus();
          });
          detail.querySelector('.dialog-heading').append(back);
        }
        async function refresh(direct) {
          try {
            const report = await api(path, {job_id, item:row.item, recovery:true});
            if (!current()) return;
            content.replaceChildren(node('p', 'hint', text('scope')),
              node('p', '', label('historyCount', {used:fmt(report.used), total:fmt(report.total)})));
            if (direct) {
              const result = direct.status == null ? controlLabel('noStatus') : 'HTTP ' + direct.status;
              content.append(node('p', '', result + ' · ' + controlLabel('saved')));
            } else if (!returnFocus && !report.selected_read) {
              content.append(directCheck({job_id, item:row.item}, current, refresh, report.targets));
            }
            if (report.selected_read) content.append(directRead(report.selected_read, true));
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
        const attempt = Number(numbers.value);
        const title = explainLabel('title', {row:fmt(row.item), attempt:fmt(attempt)});
        const {current, content} = openDetail(open, title, ticket, job_id);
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
