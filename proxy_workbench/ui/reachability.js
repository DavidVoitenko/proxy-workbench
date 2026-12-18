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

  window.pwbReachability = (deliveryRevision = null) => {
    dispose?.();
    const events = new AbortController();
    const options = {signal:events.signal};
    function node(tag, name = '', text = '') {
      const element = document.createElement(tag);
      element.className = name;
      element.textContent = text;
      return element;
    }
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
    const details = node('ul', 'hint');
    details.id = 'reach-entries';
    const history = node('section', 'hint');
    history.id = 'reach-history';
    const save = button('export', saveHistory);
    const refresh = button('refresh', () => update('status'));
    const revoke = button('revoke', () => update('revoke'));
    const copy = button('copy', copyLink);
    const feedback = node('span', 'hint');
    feedback.setAttribute('role', 'status');
    controls.append(issue, variants, refresh, revoke, copy, feedback);
    panel.append(node('h3', '', label('name')), node('p', 'hint', label('hint')), status, details, qr, controls, history);

    let report = null;
    let configured = [], entries = [], previous = [], checking = false;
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
      report = null;
      entries = [];
      previous = [];
      checking = false;
      forgetLink();
    }
    function outcome(row) {
      if (row.state !== 'failed' || typeof row.request_received !== 'boolean') return row.state;
      return row.request_received ? 'noReturn' : 'noRequest';
    }
    function change(now, before) {
      if (before === now) return label('unchanged');
      if (before === 'confirmed') return label('lost');
      return label(now === 'confirmed' ? 'restored' : 'previous', {result:label(before)});
    }
    const outcomes = {confirmed:'confirmed', no_return:'noReturn', no_request:'noRequest'};
    function sessionReport(result, rows) {
      // Project onto a closed schema. Never export the owner response, check ID
      // or link, even if the server adds new fields.
      const {family, attempts} = result.session;
      if (![null, 4, 6].includes(family) || rows.length < 2 ||
          !Array.isArray(attempts) || attempts.length > 3 ||
          (!attempts.length && !['expired','revoked'].includes(result.state))) throw new Error();
      const ports = rows.map(({port}) => ({port, confirmed:0, no_return:0, no_request:0}));
      let reports = 0;
      const history = attempts.map(({rtt_ms, results}, i) => {
        if (results === null && rtt_ms === null && i === attempts.length - 1 &&
            ['pending','expired','revoked'].includes(result.state)) {
          return {rtt_ms:null, results:null};
        }
        if (!Number.isSafeInteger(rtt_ms) || rtt_ms < 0 || rtt_ms > 20000 ||
            !Array.isArray(results) || results.length !== ports.length || results[0] !== 'confirmed' ||
            results.some(key => typeof key !== 'string' || !Object.hasOwn(outcomes, key))) throw new Error();
        results.forEach((key, index) => ports[index][key]++);
        reports++;
        return {rtt_ms, results:[...results]};
      });
      if (['confirmed', 'partial'].includes(result.state)) {
        const last = history.at(-1);
        if (last.rtt_ms !== result.rtt_ms ||
            last.results.some((key, i) => outcomes[key] !== outcome(rows[i]))) throw new Error();
      }
      return {family, state:result.state, started:attempts.length, reports,
        missing:attempts.length - reports, ports, attempts:history};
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
        history.append(node('p', '', label('savedHint')), save);
      }
    }
    function saveHistory() {
      if (!report || phase === 'pending' || !open() || writing || reading) return;
      try {
        const file = new Blob([JSON.stringify(report, null, 2)], {type:'application/json'});
        const download = node('a');
        download.download = 'https-checks.json';
        download.href = URL.createObjectURL(file);
        setTimeout(() => URL.revokeObjectURL(download.href), 1000);
        download.click();
      } catch {
        feedback.textContent = label('saveFailed');
      }
    }
    function render() {
      renderHistory();
      const message = missed ? 'retryStatus' : checking ? 'checking' : phase;
      status.dataset.state = message;
      const seconds = Math.max(0, Math.ceil((until - Date.now()) / 1000));
      const summary = [label(message, {seconds})];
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
      issue.disabled = variants.disabled = writing;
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
    function showQR(value) {
      if (!validLink(value)) throw new Error();
      const template = document.createElement('template');
      template.innerHTML = makeQR(value);
      const svg = template.content.firstElementChild;
      if (svg?.localName !== 'svg') throw new Error();
      svg.setAttribute('width', '352');
      svg.setAttribute('height', '352');
      svg.setAttribute('role', 'img');
      svg.setAttribute('aria-label', label('scan'));
      qr.replaceChildren(node('p', 'hint', label('scan')), svg);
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
        if (!Array.isArray(ports) || ports.length === 1 || ports.length > 3 ||
            ports.some(p => !Number.isInteger(p) || p < 1024 || p > 65535) ||
            new Set(ports).size !== ports.length) throw new Error();
        configured = ports;
      }
      const rows = result.entries ?? [];
      if (!Array.isArray(rows) || (rows.length && rows.length !== configured.length) ||
          rows.some((row, i) => row?.port !== configured[i] ||
            !['pending','confirmed','failed','expired','revoked'].includes(row.state))) throw new Error();
      const prior = result.previous_entries;
      if (prior !== undefined || result.state === 'partial' || (result.state === 'confirmed' && rows.length)) {
        const valid = list => Array.isArray(list) && list.length === configured.length &&
          list.every((row, i) => row?.port === configured[i] && (row.state === 'confirmed' ||
            (i > 0 && row.state === 'failed' && typeof row.request_received === 'boolean')));
        if (action !== 'status' || !result.id || !configured.length || !result.session ||
            !valid(rows) || (prior !== undefined && !valid(prior)) ||
            result.state !== (rows.some(row => row.state === 'failed') ? 'partial' : 'confirmed')) throw new Error();
      }
      const cancelled = result.state === 'idle' && result.interrupted && pendingPorts;
      if (result.state !== 'pending' || id !== result.id) clear();
      report = result.session ? sessionReport(result, rows) : null;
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
      if (action === 'issue') showQR(result.url);
      expiry = setTimeout(expire, until - Date.now());
      poll = setTimeout(() => update('status'), 2000);
    }
    async function update(action, allPorts = false) {
      if (!open() || writing || (action === 'status' && reading)) return;
      const body = {action:'reach-' + action};
      if (action !== 'status') {
        if (action === 'revoke' && (!id || phase !== 'pending')) return;
        if (allPorts) {
          if (!configured.length || !window.confirm(label('askVariants', {ports:configured.join(', ')}) +
              ' ' + label('seriesNotice'))) return;
          body.confirm_variants = true;
        } else if (!window.confirm(label(action === 'issue' ? 'confirm' : 'askRevoke'))) return;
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
