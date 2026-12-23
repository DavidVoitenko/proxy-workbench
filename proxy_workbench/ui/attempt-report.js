(() => {
  'use strict';
  const label = key => uiLabel('attemptReport.' + key);
  let dismiss;

  function node(tag, name, ...children) {
    const element = document.createElement(tag);
    if (name) element.className = name;
    element.append(...children);
    return element;
  }
  function button(id, text) {
    const control = node('button', 'button light', text);
    control.id = 'attempt-report-' + id;
    control.type = 'button';
    return control;
  }

  const explain = (key, values) => uiLabel('explainDesk.' + key, values);
  const wireLabel = key => uiLabel('wireReport.' + key);
  const attempt = key => uiLabel('attempt.' + key);
  const join = (...parts) => parts.filter(part => part != null && part !== '').join(' · ');
  const duration = value => value == null ? '—' : t('unit.ms', {value});
  const paragraph = (...parts) => node('p', '', join(...parts));
  const section = title => node('section', '', node('h2', '', title));

  function timeline(stages) {
    const header = node('tr');
    for (const title of [explain('stage'), t('details.status'), explain('basis'),
      attempt('elapsed'), attempt('duration'), explain('time')]) {
      const th = node('th', '', title);
      th.scope = 'col';
      header.append(th);
    }
    const rows = node('tbody');
    stages.forEach((stage, index) => {
      const th = node('th', '', String(index + 1) + '. ' + attempt('stage.' + stage.stage));
      th.scope = 'row';
      const mark = join(explain('source.' + stage.provenance), stage.marks.join(', '));
      const time = stage.timing_source === 'none' ? '—' : explain('time.' + stage.timing_source);
      rows.append(node('tr', '', th, ...[attempt('state.' + stage.status), mark,
        duration(stage.elapsed_ms), duration(stage.duration_ms), time].map(text => node('td', '', text))));
    });
    return node('div', 'table-wrap', node('table', 'imp-table', node('thead', '', header), rows));
  }

  function verdict(item) {
    const reasons = {reputation:'reputation', no_failure:'noFailure', no_observation:'noRecord'};
    const reason = item.kind === 'passed' ? '' : reasons[item.kind] ? explain(reasons[item.kind])
      : item.layer === 'undetermined' ? explain('unverified')
      : attempt('kind.' + item.kind);
    return join(attempt('verdict.' + item.verdict), reason, item.code,
      item.layer !== 'none' ? explain('layer.' + item.layer) : '');
  }

  function negotiation(hs) {
    const protocol = hs.protocol === 'socks5' ? 'SOCKS5' : 'HTTP CONNECT';
    let meaning = explain('hs.' + hs.step);
    if (hs.reply_byte != null) {
      const hex = hs.reply_byte.toString(16).padStart(2, '0').toUpperCase();
      meaning = join('REP = 0x' + hex, hs.reply_byte === 0 ? explain('hs.open') : explain('rep.' + hs.reply_byte));
    } else if (hs.proxy_status != null) {
      meaning = join('HTTP ' + hs.proxy_status, explain(hs.proxy_status < 300 ? 'hs.open' : 'hs.refused'));
    }
    const absent = hs.unrecorded_fields.length ? join(explain('absent'), hs.unrecorded_fields.join(', ')) : '';
    return join(protocol, explain('source.' + hs.provenance), meaning, absent);
  }

  function reference(protocol) {
    const socks = protocol === 'socks5';
    const part = section(join(socks ? 'SOCKS5' : 'HTTP CONNECT', explain('reference')));
    const fields = socks ? [
      ['VER NMETHODS METHODS → VER METHOD', 'hello'],
      ['', 'methods'],
      ['VER STATUS', 'auth'],
      ['VER CMD RSV ATYP → VER REP RSV ATYP', 'socks']
    ] : [
      ['CONNECT = 43 4F 4E 4E 45 43 54 (hex) · SP = 20 · CR LF = 0D 0A', 'connect'],
      ['HTTP/1.1 SP …', 'connectReply']
    ];
    const list = node('ol');
    for (const [prefix, key] of fields) {
      const line = node('li');
      if (prefix) line.append(node('code', '', prefix), ' · ');
      line.append(explain(key));
      list.append(line);
    }
    part.append(list);
    return part;
  }

  function walkthrough(item) {
    const part = section(join(attempt('pick') + ' ' + item.index,
      item.target == null ? '' : explain('target', {number:item.target + 1}),
      item.attempt ? explain('round', {number:item.attempt}) : '',
      item.total_ms == null ? '' : duration(item.total_ms)));
    const steps = node('ol');
    const add = (title, ...facts) => steps.append(node('li', '', node('strong', '', title), ' · ', join(...facts)));
    if (item.conflict) part.append(paragraph(explain('conflict')));
    const wire = item.wire;
    if (wire && !item.conflict && !wire.conflict) {
      const list = node('ul');
      const line = (direction, fields) => list.append(node('li', '', wireLabel(direction), ' · ', node('code', '', fields)));
      if (wire.connect) {
        line('sent', 'CONNECT');
        if (wire.status) line('received', (wire.version || 'HTTP') + ' ' + wire.status);
      }
      for (const [field, direction, names] of [['hello', 'sent', 'VER NMETHODS METHODS'],
        ['selection', 'received', 'VER METHOD'], ['command', 'sent', 'VER CMD'], ['reply', 'received', 'VER REP']]) {
        if (wire[field]) {
          const bytes = wire[field].map(n => '0x' + n.toString(16).padStart(2, '0').toUpperCase());
          line(direction, names + ' = ' + bytes.join(' '));
        }
      }
      steps.append(node('li', '', node('strong', '', wireLabel('fields')), list));
    }
    if (item.handshake) add(attempt('stage.handshake'), negotiation(item.handshake));
    add(explain('request'), item.target_scheme?.toUpperCase(),
      item.method ? join(explain('sentMethod'), item.method) : explain('methodMissing'),
      item.profile_method ? join(explain('configMethod'), item.profile_method) : '',
      item.sent === 'sentHeaders' ? wireLabel('sentHeaders') : explain(item.sent));
    add(attempt('stage.response'), item.status == null ? '' : 'HTTP ' + item.status,
      item.conflict ? explain('unverified') : explain('origin.' + item.origin));
    if (item.proxy_status != null && item.handshake?.proxy_status == null) {
      add(attempt('owner.proxy'), 'HTTP ' + item.proxy_status, explain('unverified'));
    }
    if (item.bytes != null && item.status != null) {
      add(attempt('stage.transfer'), item.bytes + ' ' + t('unit.bytes'), explain('bytes'));
    }
    if (item.integrity) {
      const keys = {length_and_sha256:'privateMatch', length_or_sha256:'privateChanged',
        conflict:'conflict', read_failed:'referenceRead', decode_failed:'referenceDecode',
        no_usable_response:'referenceReply', budget:'referenceBudget'};
      add(attempt('stage.checks'), keys[item.integrity] ? explain(keys[item.integrity])
        : attempt('integrity.' + item.integrity));
    }
    part.append(steps, paragraph(verdict(item)), timeline(item.stages));
    return part;
  }

  function judgeSummary(judge) {
    const part = section(explain('judge'));
    const obs = judge.observation;
    if (obs) {
      part.append(paragraph(wireLabel(obs.baseline ? 'baseline' : 'noBaseline'),
        obs.status ? 'HTTP ' + obs.status : '',
        obs.bytes == null ? '' : join(obs.bytes + ' ' + t('unit.bytes'), explain('bytes'))));
    }
    if (judge.level && judge.basis !== 'corrupted_record') {
      part.append(paragraph(explain('level'), t('anon.' + judge.level)));
      const signals = [];
      if (judge.exit_ip_recorded) signals.push(explain('exit'));
      if (judge.categories.includes('ip_leak') && judge.basis !== 'client_ip_leaked') signals.push(explain('signalLeak'));
      if (judge.categories.includes('proxy_header_marker') && judge.basis !== 'proxy_headers_detected') {
        signals.push(explain('signalHeaders'));
      }
      if (signals.length) part.append(paragraph(...signals));
    }
    part.append(paragraph(explain('anon.' + judge.basis), judge.judge_error || judge.judge_code));
    if (judge.basis !== 'not_measured') {
      part.append(paragraph(explain('judgeScope')), paragraph(uiLabel('glossary.anonymity')));
    }
    return part;
  }

  function view(report) {
    const summary = section(join(explain('overall'), verdict(report)));
    if (report.checked_at || report.proxy_scheme) {
      summary.append(paragraph(report.checked_at, report.proxy_scheme && join(attempt('owner.proxy'), report.proxy_scheme)));
    }
    summary.append(paragraph(explain('counts', {passed:report.attempts_passed,
      total:report.attempts_total, shown:report.attempts_shown})));
    if (report.decisive_attempt) summary.append(paragraph(explain('decided', {index:report.decisive_attempt})));
    summary.append(paragraph(explain('wire')), paragraph(explain('dash')));
    const main = node('main', '', node('h1', '', label('open')), paragraph(label('note')), summary);
    if (report.preflight?.length) {
      const before = section(explain('preflight'));
      before.append(timeline(report.preflight));
      main.append(before);
    }
    const protocols = new Set();
    for (const item of report.attempts) {
      main.append(walkthrough(item));
      if (item.handshake) protocols.add(item.handshake.protocol);
    }
    main.append(judgeSummary(report.judge));
    for (const protocol of protocols) main.append(reference(protocol));
    const warnings = {
      conflicting_attempt_markers:'conflict', no_attempts_recorded:'noRecord', no_network_control:'noControl',
      no_reference_integrity:'noReference', legacy_row_fields_missing:'legacy', unrecognized_error_code:'dropped',
      anonymity_unrecognized_signals:'dropped', proxy_reason_not_stored:'reasonMissing',
      reference_integrity_unverified:'referenceFailure', target_scheme_missing:'unknownScheme',
      proxy_scheme_missing:'unknownScheme', dns_stage_unobservable:'dnsUnknown',
      evidence_level_below_transfer:'limited', plain_http_origin_unverified:'plain',
      no_per_stage_timings:'timeUnknown', no_timings_recorded:'timeUnknown'
    };
    const limits = new Set(report.warnings.map(code => warnings[code]).filter(Boolean));
    if (report.warnings.includes('collapsed_transport_timings')) limits.add('time.collapsed_transport_mark');
    if (report.warnings.includes('shared_target_timings_withheld')) limits.add('time.shared_target_withheld');
    if (limits.size) {
      const part = section(explain('limits'));
      part.append(node('ul', '', ...Array.from(limits, key => node('li', '', explain(key)))));
      main.append(part);
    }
    return main;
  }

  // Serialize the same localized nodes the user sees. All labels and record
  // values enter as text. No input HTML, styles, links or script are accepted.
  function offline(main) {
    const file = document.implementation.createHTMLDocument(label('open'));
    file.documentElement.lang = lang;
    const charset = file.createElement('meta');
    charset.setAttribute('charset', 'utf-8');
    const policy = file.createElement('meta');
    policy.httpEquiv = 'Content-Security-Policy';
    policy.content = "default-src 'none'; style-src 'sha256-0U2ypAFAg/dPV+IwKxdFgZIHkBTpcJ8t8Pq8C2uYUjI='; base-uri 'none'; form-action 'none'";
    file.head.prepend(charset, policy);
    file.head.append(node('style', '', `
      body{max-width:64rem;margin:auto;padding:1rem;font:1rem/1.45 system-ui,sans-serif;overflow-wrap:anywhere}
      section{border-top:1px solid;margin-top:1em}h2{font-size:1.2em;break-after:avoid}
      .table-wrap{overflow:auto}table{border-collapse:collapse;font-size:.9em;width:100%}
      td,th{text-align:left;vertical-align:top;padding:.45em;border-bottom:1px solid #888}
      li,tr{break-inside:avoid}li{margin:.35em 0}
      @media print{body{padding:0;font-size:10pt}.table-wrap{overflow:visible}table{table-layout:fixed}}
    `));
    file.body.append(main.cloneNode(true));
    const sign = globalThis.projectSign?.();
    if (sign) file.body.insertAdjacentHTML('beforeend', sign);
    return '<!doctype html>\n' + file.documentElement.outerHTML;
  }

  function openReport(owner, trigger, identity) {
    if ((owner && !owner.open) || !trigger.isConnected) return;
    dismiss?.();
    const dialog = node('dialog');
    dialog.id = 'attempt-report';
    dialog.setAttribute('aria-label', label('open'));
    const close = button('close', t('common.close'));
    const save = button('save', label('save'));
    const show = button('show', label('open'));
    const number = node('input');
    number.type = 'number';
    number.min = number.step = '1';
    number.id = 'attempt-report-number';
    const choose = node('label', '', node('span', '', label('number')), number);
    choose.hidden = true;
    const status = node('p', 'hint');
    status.setAttribute('role', 'status');
    const body = node('div');
    body.id = 'attempt-report-body';
    dialog.append(node('div', 'dialog-heading', node('h2', '', label('open')), close),
      node('p', 'hint', label('note')));
    dialog.append(node('div', 'button-row', choose, show, save), status, body);
    document.body.append(dialog);
    let content = '', sequence = 0;
    const events = new AbortController();
    const options = {signal:events.signal};
    function reset() {
      ++sequence;
      content = '';
      body.replaceChildren();
      save.disabled = true;
      show.disabled = false;
      status.textContent = '';
    }
    function dispose() {
      if (events.signal.aborted) return;
      events.abort();
      reset();
      if (dialog.open) dialog.close();
      dialog.remove();
      if (dismiss === dispose) dismiss = null;
    }
    dismiss = dispose;
    function current(ticket) {
      return sequence === ticket && dialog.open && (!owner || owner.open) && trigger.isConnected;
    }
    async function read() {
      if (!number.reportValidity()) return;
      reset();
      const ticket = sequence;
      const payload = owner ? {...identity, format:'lesson'} : {...identity};
      if (number.value !== '') payload.attempt = number.valueAsNumber;
      show.disabled = true;
      status.textContent = uiLabel('personal.working');
      try {
        const reply = await api(owner ? '/api/attempt-report' : '/api/personal/attempt-report', payload);
        if (!current(ticket)) return;
        if (!reply?.lesson || !Number.isSafeInteger(reply.attempts) || reply.attempts < 0
            || reply.lesson.attempts_total !== reply.attempts) {
          throw new Error();
        }
        const main = view(reply.lesson);
        content = offline(main);
        // The dialog already owns its title and offline note.
        body.replaceChildren(...Array.from(main.children).slice(2));
        choose.hidden = reply.attempts < 2;
        number.max = String(reply.attempts);
        status.textContent = '';
        save.disabled = false;
      } catch {
        if (current(ticket)) status.textContent = label('unavailable');
      } finally {
        if (current(ticket)) show.disabled = false;
      }
    }
    number.addEventListener('input', reset);
    number.addEventListener('keydown', event => {
      if (event.key === 'Enter' && !show.disabled) read();
    });
    show.addEventListener('click', read);
    close.addEventListener('click', dispose);
    save.addEventListener('click', async () => {
      if (!content || !current(sequence)) return;
      try {
        await saveAsFallback(new Blob([content], {type:'text/html;charset=utf-8'}), 'check-report.html');
      } catch {
        status.textContent = label('unavailable');
      }
    });
    dialog.addEventListener('close', dispose, options);
    owner?.addEventListener('close', dispose, options);
    if (!owner) document.addEventListener('pwb:personal-change', dispose, options);
    document.addEventListener('pwb:language', dispose, options);
    document.addEventListener('pwb:tab', dispose, options);
    window.addEventListener('pagehide', dispose, options);
    dialog.showModal();
    read();
  }

  window.pwbAttemptReport = ({proxy, detail_token}) => {
    dismiss?.();
    const owner = document.getElementById('details-dialog');
    const body = document.getElementById('details-body');
    if (!owner || !body || !proxy || !detail_token) return;
    const trigger = button('open', label('open'));
    trigger.addEventListener('click', () => openReport(owner, trigger, {proxy, detail_token}));
    body.prepend(node('div', 'button-row', trigger));
  };

  window.pwbPrivateAttempt = (cell, item, observed) => {
    if (!observed?.has_lesson || item.status === 'delete_pending') return;
    const trigger = node('button', 'button light', label('open'));
    trigger.type = 'button';
    const identity = {ids:[item.id], expected_accesses:[[item.storage, item.revision]],
      profile_id:observed.profile_id, checked_at:observed.checked_at};
    trigger.addEventListener('click', () => openReport(null, trigger, identity));
    cell.append(trigger);
  };
})();
