(() => {
  'use strict';
  const anchor = document.getElementById('vpn-preview');
  if (!anchor) return;
  const text = (key, values) => uiLabel('exitTrust.' + key, values);
  function node(tag, name, ...children) {
    const element = document.createElement(tag);
    if (name) element.className = name;
    element.append(...children);
    return element;
  }
  const hint = value => node('p', 'hint', value);
  const title = node('summary');
  const panel = node('details', 'advanced-accordion', title);
  const root = node('section', 'card', panel);
  root.id = 'vpn-trust';
  anchor.after(root);
  let epoch = 0;
  let profileTimer;

  function quarantine(row, evidence) {
    const q = row.quarantine;
    const box = node('fieldset', '', node('legend', '', text('quarantine', row)),
      node('p', '', text('lastMismatch', {mismatched_attempts:q.mismatched_attempts,
        reasons:q.last_reasons.map(code => text(code)).join(' ')})));
    if (evidence?.next_step) {
      const step = {wait:'waiting', repeat_page_and_file:'rowRepeat', investigate_mismatch:'investigation'};
      box.append(hint(text(step[evidence.next_step.before]) + ' → ' + text(step[q.next_step])));
    }
    if (q.next_step === 'wait') {
      const seconds = q.remaining_seconds;
      const time = [Math.floor(seconds / 3600), Math.floor(seconds / 60) % 60, seconds % 60]
        .map(n => String(n).padStart(2, '0')).join(':');
      const deadline = new Date(q.until * 1000).toISOString().slice(0, 19).replace('T', ' ');
      box.append(node('strong', '', text('wait', {time, deadline})));
    } else {
      const matches = evidence?.recheck_matches_24h;
      box.append(node('p', '', text('rechecks', matches ?
        {...q, recheck_matches_24h:matches.before + ' → ' + matches.after} : q)),
        node('strong', '', q.next_step === 'investigate_mismatch' ? text('investigate') :
          text('repeat', {minutes:q.max_age_seconds_exclusive / 60})));
    }
    box.append(hint(text('exclusion')));
    return box;
  }

  const classes = ['own', 'verified', 'untrusted'];
  const vpn = key => uiLabel('vpn.' + key);
  const preview = body => api('/api/personal/vpn-preview', body, {timeoutMs:30000});
  function button(label) {
    const control = node('button', 'button light', label);
    control.type = 'button';
    return control;
  }
  function download(name, content) {
    const link = node('a');
    link.download = name;
    link.href = URL.createObjectURL(new Blob([content], {type:'application/json'}));
    try { link.click(); } finally { setTimeout(() => URL.revokeObjectURL(link.href), 5000); }
  }
  function outage(report) {
    const missing = report.when_unavailable;
    if (missing.action !== 'block' || missing.direct !== false || missing.downgrade !== false) throw new Error();
    return node('p', '', node('strong', '', text('noExit')));
  }
  function explain(report, area) {
    area.append(outage(report), hint(text(report.sensitive === null ? 'unknown' :
      report.sensitive ? 'sensitive' : 'ordinary')), hint(text(report.rule ? 'rule' : 'noRule',
      {number:report.rule})));
    for (const name of classes) {
      const entry = report.classes[name];
      area.append(node('strong', '', text(name) + ' · ' + text(entry.traffic_candidate ? 'candidate' : 'blocked')),
        hint(entry.reasons.map(code => text(code)).join(' ')));
    }
    if (report.profile_restriction === 'profile_scope') area.append(hint(text('profile_scope')));
  }
  const reject = reason => [text('reject'), reason].join(' · ');
  function compareProfile(file, request, select, options, choose, message) {
    const compare = button(text('checkProfile'));
    function reset() {
      clearTimeout(profileTimer);
      message.textContent = '';
      compare.disabled = !select.value;
    }
    reset();
    select.addEventListener('change', reset);
    options.append(compare);
    const current = () => panel.open && compare.isConnected;
    compare.addEventListener('click', async () => {
      if (!current() || compare.disabled || !select.value) return;
      clearTimeout(profileTimer);
      compare.disabled = select.disabled = choose.disabled = true;
      message.textContent = text('checking');
      try {
        const body = {...request(), action:'check-profile', profile:await read(file)};
        if (!current()) return;
        if (new Blob([JSON.stringify(body)]).size > 32 * 1024 * 1024) {
          message.textContent = reject(text('tooLarge'));
          return;
        }
        const result = await api('/api/vpn-trust', body);
        if (!current()) return;
        if (result.action !== 'block' || result.simulation !== true) throw new Error();
        outage(result);
        if (result.verdict === 'keep' && result.reason === 'exact_match') {
          const until = result.expires_at_ms;
          const delay = until - Date.now();
          if (!Number.isSafeInteger(until) || delay <= 0 || delay > 180000) throw new Error();
          message.textContent = text('keep', {time:new Date(until).toISOString()});
          profileTimer = setTimeout(() => {
            if (current()) message.textContent = reject(text('review_expired'));
          }, delay);
        } else if (result.verdict === 'replace') {
          message.textContent = text('replace');
        } else {
          const reason = result.reason;
          message.textContent = reject(reason === 'preview_expired' ? vpn('interrupted') :
            reason === 'approval_expired' ? vpn('noEntries') :
            text(reason === 'profile_check' ? 'review_expired' : reason));
        }
      } catch {
        if (current()) message.textContent = reject(text('failed'));
      } finally {
        if (current()) compare.disabled = select.disabled = choose.disabled = false;
      }
    });
  }
  function profile(report, row, payload, file) {
    const choose = button(text('loadProfile'));
    const message = hint('');
    message.setAttribute('role', 'status');
    const options = node('div');
    const box = node('section');
    if (!file) box.append(hint(text('profile_check')));
    box.append(choose, options, message);
    const current = () => panel.open && box.isConnected;
    choose.addEventListener('click', async () => {
      if (!current() || choose.disabled) return;
      clearTimeout(profileTimer);
      choose.disabled = true;
      options.replaceChildren();
      message.textContent = text('checking');
      try {
        const status = await preview({action:'status'});
        if (!current()) return;
        const choices = status.candidates.filter(item => item.scheme === 'https');
        if (!choices.length) {
          message.textContent = file ? reject(vpn('noEntries')) : vpn('noEntries');
          return;
        }
        const select = node('select');
        select.autocomplete = 'off';
        select.setAttribute('aria-label', text('own'));
        select.add(new Option('—', ''));
        for (const item of choices) {
          const label = [item.provider, item.storage, item.id.slice(-10)].filter(Boolean).join(' · ');
          select.add(new Option(label, item.id));
        }
        const scope = [payload.app, new URL(payload.target).hostname, 'TCP 443', '#' + row.number].join(' · ');
        const request = () => {
          const {id, revision, storage} = choices[select.selectedIndex - 1];
          return {selection:[{id, revision, storage}], delivery_revision:status.delivery.revision,
            number:row.number, batch:{...payload, review:file && payload.review || JSON.stringify(report.review)}};
        };
        options.append(node('p', '', scope), node('label', '', text('own'), select));
        if (file) {
          compareProfile(file, request, select, options, choose, message);
          return;
        }
        const trust = node('input');
        trust.type = 'checkbox';
        trust.autocomplete = 'off';
        const remember = node('input');
        remember.type = 'checkbox';
        remember.autocomplete = 'off';
        const retention = node('label', 'check-label', remember, text('rememberProfile'));
        retention.hidden = true;
        const save = button(vpn('download'));
        save.disabled = true;
        select.addEventListener('change', () => {
          trust.checked = remember.checked = false;
          retention.hidden = !select.value || choices[select.selectedIndex - 1].storage === 'session';
          save.disabled = true;
        });
        trust.addEventListener('change', () => save.disabled = !trust.checked || !select.value);
        options.append(hint(text('profile_note')), hint(vpn('note')),
          node('label', 'check-label', trust, vpn('allow')), retention, save);
        message.textContent = '';
        save.addEventListener('click', async () => {
          if (!current() || !save.isConnected || save.disabled || !trust.checked || !select.value) return;
          const label = select.selectedOptions[0].textContent;
          const body = {...request(), action:'policy-export', confirm:true};
          if (!retention.hidden && remember.checked) body.remember = true;
          choose.disabled = select.disabled = save.disabled = trust.disabled = remember.disabled = true;
          trust.checked = false;
          message.textContent = text('checking');
          try {
            if (new Blob([JSON.stringify(body)]).size + 256 > 32 * 1024 * 1024) {
              message.textContent = text('tooLarge');
              return;
            }
            const review = await preview({...body, step:'review'});
            if (!current()) return;
            if (!/^[a-f0-9]{64}$/.test(review.token) || 'content' in review) throw new Error();
            message.textContent = '';
            const lines = [text('profile_confirm'), scope, label, text('noExit')];
            if (body.remember) lines.push(text('rememberProfile'));
            if (!confirm(lines.join('\n')) || !current()) return;
            const result = await preview({...body, step:'save', token:review.token, confirm_file:true});
            if (!current()) return;
            if (result.filename !== 'personal-destination.yaml' || typeof result.content !== 'string') throw new Error();
            download(result.filename, result.content);
          } catch (error) {
            if (current()) message.textContent = error?.code === 'preview_expired' ? vpn('interrupted') :
              text(['profile_check', 'profile_storage'].includes(error?.code) ? error.code : 'profile_denied');
          } finally {
            if (current()) {
              options.replaceChildren();
              choose.disabled = false;
            }
          }
        });
      } catch {
        if (current()) message.textContent = file ? reject(text('failed')) : text('profile_denied');
      } finally {
        if (current()) choose.disabled = false;
      }
    });
    return box;
  }
  const needsRepeat = row => row.classes.own.reasons.some(reason =>
    ['stale_canary', 'measurements_required', 'latest_canary_failed'].includes(reason));
  function batch(report, file) {
    const box = node('section');
    const numbers = rows => rows.slice(0, 20).map(n => '#' + n).join(', ') + (rows.length > 20 ? ' …' : '');
    if (report.comparison) {
      const previous = report.comparison;
      box.append(node('strong', '', text(previous.expired ? 'reviewExpired' : 'reproduced', previous)));
      if (previous.expiry_reasons.includes('review_age')) box.append(hint(text('reviewLimit')));
      if (previous.expiry_reasons.includes('screening_expired')) box.append(hint(text('screeningExpired')));
      if (previous.changed_exits.length) {
        box.append(hint(text('changedRows', {rows:numbers(previous.changed_exits)})));
      }
    }
    for (const name of classes) {
      const count = report.exits.filter(row => row.classes[name].next_check === 'review').length;
      box.append(node('p', '', text('classTotal', {name:text(name), count, blocked:report.exits.length - count})));
    }
    const repeat = report.exits.filter(needsRepeat).map(row => row.number);
    if (repeat.length) box.append(hint(text('repeatRows', {rows:numbers(repeat)})));
    if (!report.screening_fresh) box.append(hint(text('renewScreening')));
    if (report.review && !file) {
      const save = node('button', 'button light', text('saveReview'));
      save.type = 'button';
      const record = report.review;
      save.addEventListener('click', () => {
        if (!panel.open || !save.isConnected) return;
        download('exit-review.json', JSON.stringify(record));
      });
      box.append(hint(text('saveInfo', {at:new Date(record.checked_at_ms).toISOString()})), save);
    }
    return box;
  }

  function show(report, area, payload, file) {
    const exits = report.exits;
    const choose = node('select');
    const detail = node('div');
    const excluded = exits.filter(row => row.excluded).length;
    area.append(node('h3', '', text('total', {count: exits.length, excluded})), outage(report),
      hint(text(report.reference_pinned ? 'pinned' : 'unpinned')),
      hint(text(report.sensitive === null ? 'unknown' : report.sensitive ? 'sensitive' : 'ordinary')),
      hint([text(report.rule ? 'rule' : 'noRule', {number: report.rule}),
        text(report.screening_fresh ? 'screening' : 'expired', {age: report.screening_age_seconds})].join(' · ')),
      batch(report, file), node('label', '', text('position'), choose), detail);
    const changed = new Set(report.comparison?.changed_exits);
    for (const row of exits) {
      const state = row.excluded ? 'excluded' :
        Object.values(row.classes).some(item => item.next_check === 'review') ? 'review' : 'blocked';
      const labels = ['#' + row.number, text(state)];
      if (changed.has(row.number)) labels.push(text('rowChanged'));
      if (needsRepeat(row)) labels.push(text('rowRepeat'));
      choose.add(new Option(labels.join(' · '), String(row.number)));
    }
    function render() {
      const row = exits[choose.selectedIndex];
      const change = report.comparison?.changes.find(item => item.number === row.number);
      const evidence = change?.evidence;
      clearTimeout(profileTimer);
      detail.replaceChildren();
      if (change) detail.append(node('strong', '', text('savedToCurrent')));
      if (evidence?.checks_24h) {
        const old = {...row, checks_24h:evidence.checks_24h.before,
          matches_24h:evidence.matches_24h?.before ?? row.matches_24h};
        detail.append(hint(text('counts', old) + ' → ' + text('counts', row)));
      } else {
        detail.append(hint(text('counts', row)));
      }
      detail.append(hint(text(row.latest_age_seconds === null ? 'missing' : 'latest', row)));
      if (row.history_excluded) detail.append(node('strong', '', text('historyExcluded')));
      if (row.quarantine) detail.append(quarantine(row, evidence));
      if (report.profile_restriction === 'profile_scope') detail.append(hint(text('profile_scope')));
      if (report.review && !report.comparison?.expired && report.profile_restriction === null &&
          row.classes.own.next_check === 'review') {
        detail.append(profile(report, row, payload, file));
      } else if (file) {
        const reason = report.comparison?.expired ? 'review_expired' :
          report.profile_restriction || row.classes.own.reasons[0];
        detail.append(node('strong', '', reject(text(reason))));
      }
      for (const name of classes) {
        const entry = row.classes[name];
        const delta = change?.classes[name];
        const more = entry.route_reasons.filter(code => !entry.reasons.includes(code));
        const status = delta && delta.before !== delta.after ?
          text(delta.before) + ' → ' + text(delta.after) : text(entry.next_check);
        const group = node('section', '', node('h4', '', text(name) + ' · ' + status));
        if (entry.reasons.length) group.append(node('ul', '',
          ...entry.reasons.map(code => node('li', '', delta?.added_reasons.includes(code) ?
            text('newReason') + ' · ' + text(code) : text(code)))));
        if (delta?.removed_reasons.length) {
          group.append(hint(text('previousReasons') + ' · ' + delta.removed_reasons.map(code => text(code)).join(' ')));
        }
        if (more.length) group.append(hint(text('restrictions') + ' ' + more.map(code => text(code)).join(' ')));
        detail.append(group);
      }
    }
    choose.addEventListener('change', render);
    render();
  }

  async function read(file) {
    const bytes = await file.arrayBuffer();
    return new TextDecoder('utf-8', {fatal:true, ignoreBOM:true}).decode(bytes);
  }

  function open() {
    const fields = node('div', 'field-grid two');
    function field(key, type = 'file') {
      const input = node(type === 'select' ? 'select' : 'input');
      if (type !== 'select') input.type = type;
      input.autocomplete = 'off';
      input.spellcheck = false;
      if (type === 'file') input.accept = '.json,application/json';
      fields.append(node('label', '', node('span', '', text(key)), input));
      return input;
    }
    const app = field('app', 'text');
    app.maxLength = 63;
    app.placeholder = 'ci-build';
    const target = field('target', 'text');
    target.maxLength = 4096;
    target.placeholder = 'https://api.example.test';
    const policy = field('policy');
    const reference = field('reference');
    const measurements = field('measurements');
    const history = field('history');
    history.multiple = true;
    const blocklist = field('blocklist');
    const transport = field('transport', 'select');
    for (const value of ['tcp', 'udp', 'quic']) transport.add(new Option(value.toUpperCase(), value));
    const digest = field('digest', 'text');
    const review = field('savedReview');
    const existing = field('existingProfile');
    existing.accept = '.yaml,.yml,application/json';
    fields.append(hint(text('compareOnly')));
    const remove = node('button', 'button light', text('forgetReview'));
    remove.type = 'button';
    remove.addEventListener('click', () => {
      review.value = '';
      invalidate();
      review.focus();
    });
    const forget = button(text('forgetProfiles'));
    forget.addEventListener('click', async () => {
      if (!confirm(text('forgetConfirm'))) return;
      invalidate();
      const view = epoch;
      forget.disabled = true;
      status.textContent = text('checking');
      try {
        const reply = await api('/api/vpn-trust', {action:'forget-profiles', confirm:true});
        if (reply.forgotten !== true) throw new Error();
        if (view === epoch) status.textContent = text('profilesForgotten');
      } catch {
        if (view === epoch) status.textContent = text('profile_storage');
      } finally {
        forget.disabled = false;
      }
    });
    const test = button(text('test'));
    const run = node('button', 'button primary', text('check'));
    const clear = node('button', 'button light', text('clear'));
    run.type = clear.type = 'button';
    const status = node('p', 'hint');
    status.setAttribute('role', 'status');
    const result = node('div');
    panel.replaceChildren(title, hint(text('scope')), hint(text('private')), hint(text('files')),
      fields, hint(text('reviewHelp')), node('div', 'button-row', test, run, remove, clear, forget), status, result);
    const limit = 32 * 1024 * 1024;
    function invalidate() {
      ++epoch;
      clearTimeout(profileTimer);
      result.replaceChildren();
      remove.hidden = !review.files.length;
      status.textContent = updateButtons();
    }
    function updateButtons() {
      const files = [policy, reference, measurements, history, blocklist, review, existing].flatMap(input => [...input.files]);
      const ruleError = policy.files[0]?.size > 131072 ? 'invalid_policy' :
        (policy.files[0]?.size || 0) + (blocklist.files[0]?.size || 0) > limit ? 'tooLarge' :
        app.value && !/^[a-z][a-z0-9_-]{0,62}$/.test(app.value) ? 'badApp' :
        /[?#@\s]/.test(target.value) ? 'invalid_target' : '';
      const error = ruleError || (history.files.length > 8 ? 'tooMany' :
        reference.files[0]?.size > 4194304 ? 'invalid_reference' :
        digest.value && !/^[0-9a-f]{64}$/.test(digest.value) ? 'badDigest' :
        review.files[0]?.size > 65536 ? 'invalid_review' :
        existing.files.length && (!existing.files[0].size || existing.files[0].size > 16384) ?
          'invalid_profile' : (review.files.length || existing.files.length) && !digest.value ? 'review_pin_required' :
        files.reduce((size, file) => size + file.size, 0) > limit ? 'tooLarge' : '');
      test.disabled = !!ruleError || !app.value || !target.value || !policy.files.length;
      run.disabled = test.disabled || !!error || !reference.files.length || !measurements.files.length;
      return error ? text(error) : '';
    }
    fields.addEventListener('input', invalidate);
    fields.addEventListener('change', invalidate);
    invalidate();
    clear.addEventListener('click', () => {
      clearTimeout(profileTimer);
      open();
      panel.querySelector('input').focus();
    });
    async function check(onlyRules) {
      const view = ++epoch;
      clearTimeout(profileTimer);
      result.replaceChildren();
      test.disabled = run.disabled = true;
      status.textContent = text('checking');
      try {
        const [rules, baseline, current, list, earlier, saved] = await Promise.all([
          read(policy.files[0]), onlyRules ? null : read(reference.files[0]), onlyRules ? null : read(measurements.files[0]),
          blocklist.files.length ? read(blocklist.files[0]) : null, onlyRules ? [] : Promise.all([...history.files].map(read)),
          !onlyRules && review.files.length ? read(review.files[0]) : null
        ]);
        if (view !== epoch || !panel.open) return;
        const payload = {target:target.value, app:app.value, transport:transport.value, policy:rules,
          blocklist:list};
        if (onlyRules) payload.action = 'explain';
        else Object.assign(payload, {reference:baseline, measurements:current, history:earlier});
        if (!onlyRules && digest.value) {
          payload.reference_sha256 = digest.value;
          payload.review = saved;
        }
        if (new Blob([JSON.stringify(payload)]).size > limit) {
          status.textContent = text('tooLarge');
          return;
        }
        const report = await api('/api/vpn-trust', payload);
        if (view !== epoch || !panel.open) return;
        if (onlyRules) explain(report, result);
        else show(report, result, payload, existing.files[0]);
        status.textContent = text('done');
      } catch (error) {
        if (view !== epoch) return;
        result.replaceChildren();
        const code = error?.code;
        const known = ['invalid_policy', 'ambiguous_rules', 'unsafe_rule', 'invalid_blocklist',
          'history_exit_missing', 'history_newer_than_current', 'invalid_reference',
          'invalid_measurements', 'network_mismatch', 'reference_digest_mismatch',
          'invalid_target', 'invalid_review', 'review_pin_required', 'review_scope_changed',
          'review_reference_changed', 'review_policy_changed', 'review_history_changed',
          'review_measurements_changed', 'review_rules_changed', 'review_blocklist_changed'];
        const reason = text(known.includes(code) ? code : 'failed');
        status.textContent = !onlyRules && existing.files.length ? reject(reason) : reason;
      } finally {
        if (view === epoch) updateButtons();
      }
    }
    test.addEventListener('click', () => check(true));
    run.addEventListener('click', () => check(false));
  }

  function reset() {
    ++epoch;
    clearTimeout(profileTimer);
    title.textContent = text('title');
    panel.replaceChildren(title);
  }
  function close() {
    panel.open = false;
    reset();
  }
  panel.addEventListener('toggle', () => panel.open ? open() : reset());
  for (const event of ['pwb:language', 'pwb:tab', 'pwb:vault-change', 'pwb:personal-change', 'pwb:provider-change']) document.addEventListener(event, close);
  window.addEventListener('pagehide', close);
  reset();
})();
