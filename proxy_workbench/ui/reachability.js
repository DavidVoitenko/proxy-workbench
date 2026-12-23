(() => {
  'use strict';
  const label = (name, values) => uiLabel('reach.' + name, values);
  const post = body => api('/api/personal/vpn-preview', body,
    body.action === 'reach-status' ? {timeoutMs:4000} : undefined);
  const states = ['idle', 'pending', 'confirmed', 'expired', 'revoked', 'partial'];
  // VPN setup remounts this panel on a delivery revision change. Retain
  // only the port numbers long enough to show which checks were cancelled.
  let dispose, pendingPorts = null;

  function validLink(link) {
    if (typeof link !== 'string') return false;
    const match = /^https:\/\/(\d{1,3}(?:\.\d{1,3}){3}):([1-9]\d{0,4})\/check#[A-Za-z0-9_-]{43}$/.exec(link);
    if (!match || match[0] !== link || Number(match[2]) > 65535) return false;
    const parts = match[1].split('.');
    if (parts.some(value => Number(value) > 255 || String(Number(value)) !== value)) return false;
    const [a, b] = parts.map(Number);
    return a === 10 || (a === 172 && b >= 16 && b <= 31) || (a === 192 && b === 168) || match[1] === '127.0.0.1';
  }

  // One link per port, all with the same ticket and the order to try them.
  function portLinks({url, links, entries}) {
    if (!validLink(url)) throw new Error();
    if (links === undefined) return [{url}];
    const order = entries.map(row => row.port);
    const [page, ticket] = url.split('#');
    const host = page.slice(0, page.lastIndexOf(':') + 1);
    const expected = order.map(port => ({port, url:host + port + '/check#' + [ticket, ...order].join('.')}));
    if (page !== host + order[0] + '/check' || !matches(links, expected)) throw new Error();
    return expected;
  }

  function node(tag, name = '', text = '') {
    const element = document.createElement(tag);
    element.className = name;
    element.textContent = text;
    return element;
  }
  function outcome(row) {
    if (row.state !== 'failed' || typeof row.request_received !== 'boolean') return row.state;
    return row.request_received ? 'noReturn' : 'noRequest';
  }
  function transition(now, before) {
    if (before === now) return 'unchanged';
    if (before === 'confirmed') return 'lost';
    return now === 'confirmed' ? 'restored' : 'changed';
  }
  function change(now, before) {
    const key = transition(now, before);
    return label(key === 'changed' ? 'previous' : key, {result:label(before)});
  }
  const outcomes = {confirmed:'confirmed', no_return:'noReturn', no_request:'noRequest'};
  function buildHistory({family, attempts}, state, rows) {
    // Project onto a closed schema. Never export the owner response, check ID
    // or link, even if the server adds new fields.
    if (![null, 4, 6].includes(family) || rows.length < 2 ||
        !Array.isArray(attempts) || attempts.length > 3 ||
        (!attempts.length && !['expired','revoked'].includes(state))) throw new Error();
    const ports = rows.map(({port}) => ({port, confirmed:0, no_return:0, no_request:0}));
    let reports = 0;
    const history = attempts.map(({rtt_ms, results}, i) => {
      if (results === null && rtt_ms === null && i === attempts.length - 1 &&
          ['pending','expired','revoked'].includes(state)) {
        return {rtt_ms:null, results:null};
      }
      if (!Number.isSafeInteger(rtt_ms) || rtt_ms < 0 || rtt_ms > 20000 ||
          !Array.isArray(results) || results.length !== ports.length || !results.includes('confirmed') ||
          results.some(key => typeof key !== 'string' || !Object.hasOwn(outcomes, key))) throw new Error();
      results.forEach((key, index) => ports[index][key]++);
      reports++;
      return {rtt_ms, results:[...results]};
    });
    return {family, state, started:attempts.length, reports,
      missing:attempts.length - reports, ports, attempts:history};
  }
  function sessionReport(result, rows) {
    const report = buildHistory(result.session, result.state, rows);
    if (['confirmed', 'partial'].includes(result.state)) {
      const last = report.attempts.at(-1);
      if (last.rtt_ms !== result.rtt_ms ||
          last.results.some((key, i) => outcomes[key] !== outcome(rows[i]))) throw new Error();
    }
    return report;
  }

  function downloadJSON(value, name) {
    const file = new Blob([JSON.stringify(value, null, 2)], {type:'application/json'});
    const download = node('a');
    download.download = name;
    download.href = URL.createObjectURL(file);
    setTimeout(() => URL.revokeObjectURL(download.href), 1000);
    download.click();
  }

  function validPorts(ports) {
    return Array.isArray(ports) && [2, 3].includes(ports.length) &&
      ports.every(p => Number.isInteger(p) && p >= 1024 && p <= 65535) &&
      new Set(ports).size === ports.length;
  }

  // Compare to the bounded projection, never traverse arbitrary extra subtrees.
  function matches(value, expected) {
    if (expected === null || typeof expected !== 'object') return value === expected;
    return value !== null && typeof value === 'object' && Array.isArray(value) === Array.isArray(expected) &&
      Object.keys(value).length === Object.keys(expected).length &&
      Object.keys(expected).every(key => Object.hasOwn(value, key) && matches(value[key], expected[key]));
  }

  function projectReceipt(value) {
    const hex = key => typeof key === 'string' && key.length === 64 && /^[a-f0-9]+$/.test(key);
    const {v, number, stamp, tag} = value;
    if (v !== 1 || !Number.isSafeInteger(number) || number < 1 || !hex(stamp) || !hex(tag) ||
        !matches(value, {v, number, stamp, tag})) throw new Error();
    return {v, number, stamp, tag};
  }

  async function digestHistory({receipt, ...report}) {
    const bytes = new TextEncoder().encode(JSON.stringify(report));
    const hash = await crypto.subtle.digest('SHA-256', bytes);
    return Array.from(new Uint8Array(hash), value => value.toString(16).padStart(2, '0')).join('');
  }

  function parseHistory(source) {
    const input = JSON.parse(source);
    if (!['confirmed', 'partial', 'expired', 'revoked'].includes(input.state) ||
        !Array.isArray(input.ports) || !validPorts(input.ports.map(row => row.port))) throw new Error();
    const report = buildHistory(input, input.state, input.ports);
    if (Object.hasOwn(input, 'receipt')) report.receipt = projectReceipt(input.receipt);
    const final = report.attempts.at(-1)?.results;
    if (report.state === 'confirmed' || report.state === 'partial') {
      if (!final || (report.state === 'confirmed') !== final.every(key => key === 'confirmed')) throw new Error();
    } else if (report.state === 'expired' && final) throw new Error();
    // The entire exchange shares 20 s. Three separately rounded intervals
    // can add one millisecond. An unused link has no observed IP family.
    if ((!report.started && report.family !== null) ||
        report.attempts.reduce((sum, row) => sum + (row.rtt_ms ?? 0), 0) > (report.reports === 3 ? 20001 : 20000) ||
        !matches(input, report)) throw new Error();
    // Exported keys and values have no whitespace or escapes. A round trip
    // catches duplicate keys and numbers silently rounded by JSON.parse.
    if (source.replace(/[ \t\r\n]/g, '') !== JSON.stringify(input)) throw new Error();
    return report;
  }

  function compareHistory(files, latest) {
    const ports = files[0].ports.map(({port}) => ({
      port, confirmed:0, no_return:0, no_request:0, lost:0, restored:0
    }));
    const summary = {format:'https-check-comparison-v1', order:'user_supplied', same_device_verified:false,
      family:files.find(file => file.started)?.family ?? null, started:0, reports:0, missing:0, ports, sessions:[]};
    if (files[0].receipt) {
      summary.format = 'https-check-comparison-v2';
      summary.order = 'receipt_issuance';
      summary.latest_at_verification = latest;
      summary.same_server_verified = true;
    }
    let previous = null, number = null;
    for (const file of files) {
      const gap = file.receipt && number !== null ? file.receipt.number - number - 1 : 0;
      if (gap) previous = null;
      summary.started += file.started;
      summary.reports += file.reports;
      summary.missing += file.missing;
      const attempts = [];
      for (const {rtt_ms, results} of file.attempts) {
        const changes = results?.map((key, i) => {
          const port = ports[i];
          port[key]++;
          if (!previous) return null;
          const delta = transition(key, previous[i]);
          if (delta === 'lost' || delta === 'restored') port[delta]++;
          return delta;
        }) ?? null;
        attempts.push({rtt_ms, results, changes});
        previous = results;
      }
      const session = {state:file.state, family:file.family, attempts};
      if (file.receipt) {
        number = file.receipt.number;
        session.receipt_number = number;
        session.skipped_receipts = gap;
      }
      summary.sessions.push(session);
      if (['expired', 'revoked'].includes(file.state) || file.family === null) previous = null;
    }
    return summary;
  }

  window.pwbReachHistory = () => {
    const panel = node('details', 'advanced-accordion');
    panel.id = 'reach-compare';
    const picker = node('input');
    Object.assign(picker, {type:'file', accept:'.json,application/json', autocomplete:'off'});
    picker.setAttribute('aria-label', label('addFile'));
    const output = node('div', 'hint');
    const status = node('p', 'hint');
    status.setAttribute('role', 'status');
    const save = node('button', 'button light', label('saveSummary'));
    const clear = node('button', 'button light', uiLabel('exitTrust.clear'));
    save.type = clear.type = 'button';
    save.disabled = true;
    const actions = node('div', 'button-row');
    actions.append(save, clear);
    const field = node('label', '', label('addFile'));
    field.append(picker);
    panel.append(node('summary', '', label('compareFiles')), node('p', 'hint', label('compareHint')),
      field, actions, status, output);

    const files = [];
    const limit = 12;
    let generation = 0, latest = null;
    async function verify(batch, ticket) {
      const receipts = await Promise.all(batch.map(async file =>
        ({...file.receipt, digest:await digestHistory(file)})));
      if (ticket !== generation || !active()) throw new Error();
      const result = await post({action:'reach-verify', receipts});
      if (ticket !== generation || !active()) throw new Error();
      if (result?.verdict === 'verified' && Number.isSafeInteger(result.latest) &&
          receipts.every(row => row.number <= result.latest)) {
        latest = result.latest;
        return;
      }
      const reason = {changed:'changedReceipt', stale:'staleReceipt', different:'differentReceipt', reverse:'reverse'};
      throw new Error(Object.hasOwn(reason, result?.verdict) ? reason[result.verdict] : 'unknownReceipt');
    }
    const active = () => panel.open && panel.isConnected && !document.hidden;
    function reset() {
      generation++;
      files.length = 0;
      latest = null;
      picker.value = status.textContent = '';
      picker.disabled = false;
      save.disabled = true;
      output.replaceChildren();
    }
    function render() {
      const summary = compareHistory(files, latest);
      const family = summary.family ? 'IPv' + summary.family : label('unknownFamily');
      status.textContent = files.length + '/' + limit + ' · ' + family + ' · ' + label('counts', summary);
      status.textContent += ' · ' + (latest ? label('verifiedReceipt', {latest}) : label('unverified'));
      output.replaceChildren();
      for (const {port, confirmed, no_return, no_request, lost, restored} of summary.ports) {
        output.append(node('p', '', 'HTTPS ' + port + ' · ' +
          label('portCounts', {confirmed, noReturn:no_return, noRequest:no_request}) +
          ' · ' + label('transitions', {lost, restored})));
      }
      summary.sessions.forEach(({state, attempts}, index) => {
        const {receipt_number, skipped_receipts} = summary.sessions[index];
        const number = receipt_number ?? index + 1;
        output.append(node('h4', '', '#' + number + ' · ' + label(state) + ' · ' + label('counts', files[index])));
        if (receipt_number && receipt_number < latest) output.append(node('p', '', label('older')));
        if (skipped_receipts) output.append(node('strong', '', label('gap', {count:skipped_receipts})));
        const list = node('ol');
        let prior = summary.sessions[index - 1]?.attempts.at(-1)?.results;
        attempts.forEach(({rtt_ms, results, changes}) => {
          const row = node('li', '', results ? label('rtt', {ms:rtt_ms}) : label('noReport'));
          results?.forEach((key, i) => {
            const line = node('div', '', 'HTTPS ' + summary.ports[i].port + ' · ' + label(outcomes[key]));
            if (changes[i]) {
              line.append(node(changes[i] === 'unchanged' ? 'span' : 'strong', '',
                ' · ' + change(outcomes[key], outcomes[prior[i]])));
            }
            row.append(line);
          });
          list.append(row);
          prior = results;
        });
        output.append(list);
      });
      picker.disabled = files.length >= limit;
      save.disabled = false;
    }
    picker.addEventListener('change', async () => {
      const [file] = picker.files;
      picker.value = '';
      if (!file || picker.disabled || !active()) return;
      const ticket = ++generation;
      picker.disabled = save.disabled = true;
      status.textContent = uiLabel('personal.working');
      let error = 'badFile';
      try {
        if (!file.size || file.size > 8192) throw new Error();
        const bytes = await file.arrayBuffer();
        if (ticket !== generation) return;
        if (!active()) return reset();
        const next = parseHistory(new TextDecoder('utf-8', {fatal:true}).decode(bytes));
        if (files.length && !!files[0].receipt !== !!next.receipt) {
          error = 'mixed';
          throw new Error();
        }
        const duplicate = files.some(item => matches(item, next));
        if (next.receipt) {
          error = 'unknownReceipt';
          await verify(duplicate ? files : [...files, next], ticket);
          if (!duplicate && files.length && next.receipt.number <= files.at(-1).receipt.number) {
            error = 'reverse';
            throw new Error();
          }
        }
        if (duplicate) {
          render();
          status.textContent += ' · ' + uiLabel('personal.duplicate');
          return;
        }
        const baseline = files.find(item => item.started);
        if ((files.length && (files[0].ports.length !== next.ports.length ||
            next.ports.some(({port}, i) => files[0].ports[i].port !== port))) ||
            (baseline && next.started && (!next.family || next.family !== baseline.family))) {
          error = 'scopeMismatch';
          throw new Error();
        }
        files.push(next);
        render();
      } catch (failure) {
        if (ticket !== generation) return;
        reset();
        if (active()) status.textContent = label(receiptError(failure, error));
      }
    });
    function receiptError(failure, fallback) {
      return ['changedReceipt','staleReceipt','differentReceipt','reverse'].includes(failure?.message) ?
        failure.message : fallback;
    }
    save.addEventListener('click', async () => {
      if (save.disabled || !files.length || !active()) return;
      if (files[0].receipt) {
        const ticket = ++generation;
        picker.disabled = save.disabled = true;
        try {
          await verify(files, ticket);
          render();
        } catch (failure) {
          if (ticket !== generation) return;
          reset();
          if (active()) status.textContent = label(receiptError(failure, 'unknownReceipt'));
          return;
        }
      }
      try {
        downloadJSON(compareHistory(files, latest), 'https-comparison.json');
      } catch {
        status.textContent = label('saveFailed');
      }
    });
    clear.addEventListener('click', reset);
    panel.addEventListener('toggle', () => { if (!panel.open) reset(); });
    return panel;
  };

  window.pwbReachability = (deliveryRevision = null) => {
    dispose?.();
    const events = new AbortController();
    const options = {signal:events.signal};
    function button(action, click) {
      const control = node('button', 'button light', label(action));
      control.type = 'button';
      control.id = 'reach-' + action;
      control.addEventListener('click', click, options);
      return control;
    }
    const panel = node('section');
    panel.id = 'reachability';
    const status = node('p', 'hint');
    status.id = 'reach-status';
    status.setAttribute('role', 'status');
    const qr = node('div');
    qr.id = 'reach-qr';
    const controls = node('div', 'button-row');
    const issue = button('issue', () => update('issue'));
    const variants = button('variants', () => update('issue', true));
    const allow = node('input');
    allow.type = 'checkbox';
    allow.autocomplete = 'off';
    const allowText = node('span');
    const allowRow = node('label', 'hint');
    allowRow.id = 'reach-networks';
    allowRow.append(allow, allowText);
    const details = node('ul', 'hint');
    details.id = 'reach-entries';
    const history = node('section', 'hint');
    history.id = 'reach-history';
    const save = button('export', saveHistory);
    const saveReceipt = button('saveReceipt', issueReceipt);
    const refresh = button('refresh', () => update('status'));
    const revoke = button('revoke', () => update('revoke'));
    const copy = button('copy', copyLink);
    const feedback = node('span', 'hint');
    feedback.setAttribute('role', 'status');
    controls.append(issue, variants, refresh, revoke, copy, feedback);
    panel.append(node('h3', '', label('name')), node('p', 'hint', label('hint')), status, details, qr, allowRow, controls, history);

    let report = null, reportId = null;
    let configured = [], networks = [], entries = [], previous = [], checking = false;
    let phase = 'idle', id = null, link = null, until = 0, interval = null;
    let poll, expiry, writing = false, reading = false, sequence = 0, missed = 0;
    const open = () => !events.signal.aborted && panel.isConnected && !document.hidden;
    function forgetLink() {
      link = null;
      feedback.textContent = '';
      qr.replaceChildren();
    }
    function clear() {
      clearTimeout(poll);
      clearTimeout(expiry);
      id = interval = null;
      until = 0;
      missed = 0;
      report = reportId = null;
      entries = [];
      previous = [];
      checking = false;
      forgetLink();
    }
    function renderHistory() {
      history.hidden = !report;
      history.replaceChildren();
      if (!report) return;
      const family = report.family ? 'IPv' + report.family : label('unknownFamily');
      history.append(node('h4', '', label('session', {family})), node('p', '', label('counts', report)));
      const list = node('ol');
      for (const {rtt_ms, results} of report.attempts) {
        const item = node('li', '', results ? label('rtt', {ms:rtt_ms}) :
          label(phase === 'pending' ? 'awaiting' : 'noReport'));
        results?.forEach((key, i) => item.append(node('div', '', 'HTTPS ' + report.ports[i].port +
          ' · ' + label(outcomes[key]))));
        list.append(item);
      }
      history.append(list);
      if (!report.started) history.append(node('p', '', label('noReport')));
      for (const {port, confirmed, no_return, no_request} of report.ports) {
        history.append(node('div', '', 'HTTPS ' + port + ' · ' +
          label('portCounts', {confirmed, noReturn:no_return, noRequest:no_request})));
      }
      if (phase !== 'pending') {
        save.disabled = writing || reading;
        saveReceipt.disabled = save.disabled || !reportId;
        history.append(node('p', '', label('savedHint')), save, saveReceipt);
      }
    }
    async function issueReceipt() {
      if (!report || !reportId || phase === 'pending' || !open() || writing || reading ||
          !window.confirm(label('receiptConsent'))) return;
      const ticket = ++sequence;
      writing = true;
      feedback.textContent = '';
      render();
      try {
        const digest = await digestHistory(report);
        if (!open() || ticket !== sequence) return;
        const result = await post({action:'reach-receipt', id:reportId, digest, confirm:true});
        if (!open() || ticket !== sequence) return;
        const receipt = projectReceipt(result.receipt);
        downloadJSON({...report, receipt}, 'https-checks.json');
      } catch {
        if (ticket === sequence && open()) feedback.textContent = label('saveFailed');
      } finally {
        if (ticket === sequence) {
          writing = false;
          render();
        }
      }
    }
    function saveHistory() {
      if (!report || phase === 'pending' || !open() || writing || reading) return;
      try {
        downloadJSON(report, 'https-checks.json');
      } catch {
        feedback.textContent = label('saveFailed');
      }
    }
    function render() {
      renderHistory();
      const message = missed ? 'retryStatus' : checking ? 'checking' : phase;
      status.dataset.state = message;
      const seconds = Math.max(0, Math.ceil((until - Date.now()) / 1000));
      const spare = message === 'partial' && entries[0]?.state === 'failed';
      const summary = [label(spare ? 'partialSpare' : message, {seconds})];
      if (['confirmed', 'partial'].includes(phase)) {
        if (entries.length) summary.push(label('lastReport', {
          confirmed:entries.filter(row => row.state === 'confirmed').length, total:entries.length
        }));
        if (interval !== null) summary.push(label('rtt', {ms:interval}));
      }
      status.textContent = summary.join(' · ');
      details.hidden = !entries.length || missed > 0;
      details.replaceChildren(...entries.map((row, index) => {
        const key = outcome(row);
        const item = node('li', '', 'HTTPS ' + row.port + (checking ? '' : ' · ' + label(key, {seconds})));
        if (previous.length) {
          const before = outcome(previous[index]);
          item.append(node(before === key ? 'span' : 'strong', '', ' · ' + change(key, before)));
        }
        return item;
      }));
      issue.disabled = variants.disabled = allow.disabled = writing;
      allowRow.hidden = !networks.length;
      allowText.textContent = label('allowNetworks', {networks:networks.join(', ')});
      variants.hidden = !configured.length;
      variants.textContent = label('variants') + (configured.length ? ' (' + configured.join(', ') + ')' : '');
      refresh.disabled = writing || reading;
      revoke.hidden = phase !== 'pending' || !id;
      revoke.disabled = writing || revoke.hidden;
      copy.hidden = qr.hidden = !link;
      copy.disabled = writing || copy.hidden;
    }
    function expire() {
      ++sequence;
      writing = reading = false;
      const expired = entries.map(({port}) => ({port, state:'expired'}));
      clear();
      entries = expired;
      phase = 'expired';
      render();
      if (expired.length && open()) update('status');
    }
    async function copyLink() {
      if (!open() || !link || writing) return;
      if (Date.now() >= until) return expire();
      const owner = id;
      try {
        await navigator.clipboard.writeText(link);
        if (open() && owner === id && link) feedback.textContent = uiLabel('personal.copied');
      } catch {
        if (open() && owner === id && link) feedback.textContent = label('copyFailed');
      }
    }
    function showQR(links, index = 0) {
      const value = links[index].url;
      const template = document.createElement('template');
      template.innerHTML = makeQR(value);
      const svg = template.content.firstElementChild;
      if (svg?.localName !== 'svg') throw new Error();
      svg.setAttribute('width', '352');
      svg.setAttribute('height', '352');
      svg.setAttribute('role', 'img');
      svg.setAttribute('aria-label', label('scan'));
      const choices = node('div', 'button-row');
      if (links.length > 1) {
        links.forEach(({port}, i) => {
          const choice = node('button', 'button light', 'HTTPS ' + port);
          choice.type = 'button';
          choice.setAttribute('aria-pressed', String(i === index));
          choice.addEventListener('click', () => {
            if (!open() || writing || link !== value) return;
            feedback.textContent = '';
            showQR(links, i);
          }, options);
          choices.append(choice);
        });
        choices.append(node('span', 'hint', label('trySpare')));
      }
      qr.replaceChildren(node('p', 'hint', label('scan')), choices, svg);
      link = value;
    }
    function accept(result, action, sentAt) {
      if (!states.includes(result?.state) || !Number.isInteger(result.seconds) ||
          result.seconds < 0 || result.seconds > 300 ||
          (result.id !== null && (typeof result.id !== 'string' || !/^[a-f0-9]{32}$/.test(result.id))) ||
          (result.rtt_ms != null && (!Number.isSafeInteger(result.rtt_ms) || result.rtt_ms < 0)) ||
          (action === 'issue' && result.state !== 'pending')) throw new Error();
      if (action === 'status') {
        const ports = result.configured_ports ?? [];
        if (!Array.isArray(ports) || (ports.length && !validPorts(ports))) throw new Error();
        configured = ports;
        const ranges = result.configured_networks ?? [];
        if (!Array.isArray(ranges) || ranges.length > 8 ||
            ranges.some(range => typeof range !== 'string' || !/^\d{1,3}(\.\d{1,3}){3}\/\d{1,2}$/.test(range))) throw new Error();
        networks = ranges;
      }
      const rows = result.entries ?? [];
      if (!Array.isArray(rows) || (rows.length && rows.length !== configured.length) ||
          rows.some((row, i) => row?.port !== configured[i] ||
            !['pending','confirmed','failed','expired','revoked'].includes(row.state))) throw new Error();
      const prior = result.previous_entries;
      if (prior !== undefined || result.state === 'partial' || (result.state === 'confirmed' && rows.length)) {
        const valid = list => Array.isArray(list) && list.length === configured.length &&
          list.every((row, i) => row?.port === configured[i] && (row.state === 'confirmed' ||
            (row.state === 'failed' && typeof row.request_received === 'boolean'))) &&
          list.some(row => row.state === 'confirmed');
        if (action !== 'status' || !result.id || !configured.length || !result.session ||
            !valid(rows) || (prior !== undefined && !valid(prior)) ||
            result.state !== (rows.some(row => row.state === 'failed') ? 'partial' : 'confirmed')) throw new Error();
      }
      const cancelled = result.state === 'idle' && result.interrupted && pendingPorts;
      if (result.state !== 'pending' || id !== result.id) clear();
      report = result.session ? sessionReport(result, rows) : null;
      reportId = report ? result.id : null;
      entries = cancelled ? pendingPorts.map(port => ({port, state:'revoked'})) : rows;
      previous = prior ?? [];
      phase = cancelled ? 'interrupted' : result.state;
      missed = 0;
      if (!cancelled) pendingPorts = phase === 'pending' ? rows.map(row => row.port) : null;
      if (['confirmed', 'partial'].includes(phase)) interval = result.rtt_ms ?? null;
      if (phase !== 'pending') return;
      if (!result.id) throw new Error();
      id = result.id;
      if (result.checking === true) {
        checking = true;
        forgetLink();
      }
      // The phone's first request shortens the deadline. A stale poll cannot extend it.
      const deadline = sentAt + result.seconds * 1000;
      until = until ? Math.min(until, deadline) : deadline;
      clearTimeout(expiry);
      if (until <= Date.now()) return expire();
      if (action === 'issue') showQR(portLinks(result));
      expiry = setTimeout(expire, until - Date.now());
      poll = setTimeout(() => update('status'), 2000);
    }
    async function update(action, allPorts = false) {
      if (!open() || writing || (action === 'status' && reading)) return;
      const body = {action:'reach-' + action};
      // Another network is approved for one link, together with its list.
      const extra = action === 'issue' && allow.checked && networks.length ? networks : null;
      const notice = extra ? ' ' + label('allowNetworks', {networks:extra.join(', ')}) : '';
      if (action !== 'status') {
        if (action === 'revoke' && (!id || phase !== 'pending')) return;
        if (allPorts) {
          if (!configured.length || !window.confirm(label('askVariants', {ports:configured.join(', ')}) +
              ' ' + label('seriesNotice') + notice)) return;
          body.confirm_variants = true;
        } else if (!window.confirm(label(action === 'issue' ? 'confirm' : 'askRevoke') + notice)) return;
        if (extra) body.confirm_networks = extra;
        allow.checked = false;
        if (action === 'revoke') body.id = id;
        if (action === 'issue' && deliveryRevision) body.delivery_revision = deliveryRevision;
        body.confirm = true;
        writing = true;
        clear();
        phase = 'idle';
      }
      const ticket = ++sequence;
      reading = action === 'status';
      clearTimeout(poll);
      render();
      const sentAt = Date.now();
      let replied = false;
      try {
        const result = await post(body);
        replied = true;
        if (ticket === sequence && open()) accept(result, action, sentAt);
      } catch (error) {
        if (ticket === sequence) {
          // A lost local poll says nothing about the phone's report. Keep
          // cancellation and the deadline, but never redisplay a spent QR.
          if (!replied && action === 'status' && phase === 'pending' && entries.length &&
              open() && missed < 2 && !error?.code &&
              (!error?.status || [408, 500, 502, 503, 504].includes(error.status))) {
            forgetLink();
            missed++;
            poll = setTimeout(() => update('status'), 2000);
            return;
          }
          clear();
          phase = error?.code === 'preview_expired' ? 'interrupted' :
            ['invalid_share_settings','share_unavailable'].includes(error?.code) ? 'portsUnavailable' : 'unavailable';
        }
      } finally {
        if (ticket === sequence) {
          writing = reading = false;
          render();
        }
      }
    }
    function hide() {
      ++sequence;
      writing = reading = false;
      clear();
      phase = 'idle';
      render();
    }
    const observer = new MutationObserver(() => {
      if (!panel.isConnected) close();
    });
    function close() {
      if (events.signal.aborted) return;
      hide();
      events.abort();
      observer.disconnect();
      panel.remove();
      if (dispose === close) dispose = null;
    }
    dispose = close;
    window.addEventListener('pagehide', close, options);
    document.addEventListener('pwb:tab', hide, options);
    document.addEventListener('pwb:language', close, options);
    document.addEventListener('visibilitychange', () => document.hidden ? hide() : update('status'), options);
    render();
    queueMicrotask(() => {
      if (!panel.isConnected) return close();
      for (let node = panel.parentElement; node; node = node.parentElement) {
        observer.observe(node, {childList:true});
      }
      update('status');
    });
    return panel;
  };
})();
