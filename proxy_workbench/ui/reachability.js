(() => {
  'use strict';
  const label = (name, values) => uiLabel('reach.' + name, values);
  const post = body => api('/api/personal/vpn-preview', body);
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
    const refresh = button('refresh', () => update('status'));
    const revoke = button('revoke', () => update('revoke'));
    const copy = button('copy', copyLink);
    const feedback = node('span', 'hint');
    feedback.setAttribute('role', 'status');
    controls.append(issue, variants, refresh, revoke, copy, feedback);
    panel.append(node('h3', '', label('name')), node('p', 'hint', label('hint')), status, details, qr, controls);

    let configured = [], entries = [], previous = [], checking = false;
    let phase = 'idle', id = null, link = null, until = 0, interval = null;
    let poll, expiry, writing = false, reading = false, sequence = 0;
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
    function render() {
      const message = checking ? 'checking' : phase;
      status.dataset.state = message;
      const seconds = Math.max(0, Math.ceil((until - Date.now()) / 1000));
      status.textContent = label(message, {seconds}) +
        (['confirmed', 'partial'].includes(phase) && interval !== null ? ' · ' + label('rtt', {ms:interval}) : '');
      details.hidden = !entries.length;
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
      if (prior !== undefined) {
        const valid = list => Array.isArray(list) && list.length === configured.length &&
          list.every((row, i) => row?.port === configured[i] && (row.state === 'confirmed' ||
            (i > 0 && row.state === 'failed' && typeof row.request_received === 'boolean')));
        if (action !== 'status' || !result.id || !configured.length || !valid(rows) || !valid(prior) ||
            result.state !== (rows.some(row => row.state === 'failed') ? 'partial' : 'confirmed')) throw new Error();
      }
      const cancelled = result.state === 'idle' && result.interrupted && pendingPorts;
      if (result.state !== 'pending' || id !== result.id) clear();
      entries = cancelled ? pendingPorts.map(port => ({port, state:'revoked'})) : rows;
      previous = prior ?? [];
      phase = cancelled ? 'interrupted' : result.state;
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
          if (!configured.length || !window.confirm(label('askVariants', {ports:configured.join(', ')}))) return;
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
      try {
        const result = await post(body);
        if (ticket === sequence && open()) accept(result, action, sentAt);
      } catch (error) {
        if (ticket === sequence) {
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
