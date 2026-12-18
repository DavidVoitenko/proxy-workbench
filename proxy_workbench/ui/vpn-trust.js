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
  const needsRepeat = row => row.classes.own.reasons.some(reason =>
    ['stale_canary', 'measurements_required', 'latest_canary_failed'].includes(reason));
  function batch(report) {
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
    if (report.review) {
      const save = node('button', 'button light', text('saveReview'));
      save.type = 'button';
      const record = report.review;
      save.addEventListener('click', () => {
        if (!panel.open || !save.isConnected) return;
        const link = node('a');
        link.download = 'exit-review.json';
        link.href = URL.createObjectURL(new Blob([JSON.stringify(record)], {type:'application/json'}));
        try { link.click(); } finally { setTimeout(() => URL.revokeObjectURL(link.href), 5000); }
      });
      box.append(hint(text('saveInfo', {at:new Date(record.checked_at_ms).toISOString()})), save);
    }
    return box;
  }

  function show(report, area) {
    const exits = report.exits;
    const choose = node('select');
    const detail = node('div');
    const excluded = exits.filter(row => row.excluded).length;
    area.append(node('h3', '', text('total', {count: exits.length, excluded})),
      hint(text(report.reference_pinned ? 'pinned' : 'unpinned')),
      hint(text(report.sensitive === null ? 'unknown' : report.sensitive ? 'sensitive' : 'ordinary')),
      hint([text(report.rule ? 'rule' : 'noRule', {number: report.rule}),
        text(report.screening_fresh ? 'screening' : 'expired', {age: report.screening_age_seconds})].join(' · ')),
      batch(report), node('label', '', text('position'), choose), detail);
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
    const remove = node('button', 'button light', text('forgetReview'));
    remove.type = 'button';
    remove.addEventListener('click', () => {
      review.value = '';
      invalidate();
      review.focus();
    });
    const run = node('button', 'button primary', text('check'));
    const clear = node('button', 'button light', text('clear'));
    run.type = clear.type = 'button';
    const status = node('p', 'hint');
    status.setAttribute('role', 'status');
    const result = node('div');
    panel.replaceChildren(title, hint(text('scope')), hint(text('private')), hint(text('files')),
      fields, hint(text('reviewHelp')), node('div', 'button-row', run, remove, clear), status, result);
    const limit = 32 * 1024 * 1024;
    function invalidate() {
      ++epoch;
      result.replaceChildren();
      remove.hidden = !review.files.length;
      const files = [policy, reference, measurements, history, blocklist, review].flatMap(input => [...input.files]);
      const error = history.files.length > 8 ? 'tooMany' :
        policy.files[0]?.size > 131072 ? 'invalid_policy' :
        reference.files[0]?.size > 4194304 ? 'invalid_reference' :
        digest.value && !/^[0-9a-f]{64}$/.test(digest.value) ? 'badDigest' :
        review.files[0]?.size > 65536 ? 'invalid_review' :
        review.files.length && !digest.value ? 'review_pin_required' :
        files.reduce((size, file) => size + file.size, 0) > limit ? 'tooLarge' :
        app.value && !/^[a-z][a-z0-9_-]{0,62}$/.test(app.value) ? 'badApp' :
        /[?#@\s]/.test(target.value) ? 'invalid_target' : '';
      status.textContent = error ? text(error) : '';
      run.disabled = !!error || !app.value || !target.value || !policy.files.length ||
        !reference.files.length || !measurements.files.length;
    }
    fields.addEventListener('input', invalidate);
    fields.addEventListener('change', invalidate);
    invalidate();
    clear.addEventListener('click', () => {
      open();
      panel.querySelector('input').focus();
    });
    async function read(file) {
      const bytes = await file.arrayBuffer();
      return new TextDecoder('utf-8', {fatal:true, ignoreBOM:true}).decode(bytes);
    }
    run.addEventListener('click', async () => {
      const view = ++epoch;
      result.replaceChildren();
      run.disabled = true;
      status.textContent = text('checking');
      try {
        const [rules, baseline, current, list, earlier, saved] = await Promise.all([
          read(policy.files[0]), read(reference.files[0]), read(measurements.files[0]),
          blocklist.files.length ? read(blocklist.files[0]) : null, Promise.all([...history.files].map(read)),
          review.files.length ? read(review.files[0]) : null
        ]);
        if (view !== epoch || !panel.open) return;
        const payload = {target:target.value, app:app.value, transport:transport.value, policy:rules,
          reference:baseline, measurements:current, blocklist:list, history:earlier};
        if (digest.value) {
          payload.reference_sha256 = digest.value;
          payload.review = saved;
        }
        if (new Blob([JSON.stringify(payload)]).size > limit) {
          status.textContent = text('tooLarge');
          return;
        }
        const report = await api('/api/vpn-trust', payload);
        if (view !== epoch || !panel.open) return;
        show(report, result);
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
        status.textContent = text(known.includes(code) ? code : 'failed');
      } finally {
        if (view === epoch) run.disabled = false;
      }
    });
  }

  function reset() {
    ++epoch;
    title.textContent = text('title');
    panel.replaceChildren(title);
  }
  function close() {
    panel.open = false;
    reset();
  }
  panel.addEventListener('toggle', () => panel.open ? open() : reset());
  for (const event of ['pwb:language', 'pwb:tab', 'pwb:vault-change']) document.addEventListener(event, close);
  window.addEventListener('pagehide', close);
  reset();
})();
