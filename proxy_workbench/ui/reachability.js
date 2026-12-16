(() => {
  'use strict';
  const label = (name, values) => uiLabel('reach.' + name, values);
  const post = body => api('/api/personal/vpn-preview', body);
  const states = ['idle', 'pending', 'confirmed', 'expired', 'revoked'];
  let dispose;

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
    const refresh = button('refresh', () => update('status'));
    const revoke = button('revoke', () => update('revoke'));
    const copy = button('copy', copyLink);
    const feedback = node('span', 'hint');
    feedback.setAttribute('role', 'status');
    controls.append(issue, refresh, revoke, copy, feedback);
    panel.append(node('h3', '', label('name')), node('p', 'hint', label('hint')), status, qr, controls);

    let phase = 'idle', id = null, link = null, until = 0, interval = null;
    let poll, expiry, writing = false, reading = false, sequence = 0;
    const open = () => !events.signal.aborted && panel.isConnected && !document.hidden;
    function clear() {
      clearTimeout(poll);
      clearTimeout(expiry);
      id = link = interval = null;
      until = 0;
      feedback.textContent = '';
      qr.replaceChildren();
    }
    function render() {
      status.dataset.state = phase;
      const seconds = Math.max(0, Math.ceil((until - Date.now()) / 1000));
      status.textContent = label(phase, {seconds}) +
        (phase === 'confirmed' && interval !== null ? ' · ' + label('rtt', {ms:interval}) : '');
      issue.disabled = writing;
      refresh.disabled = writing || reading;
      revoke.hidden = phase !== 'pending' || !id;
      revoke.disabled = writing || revoke.hidden;
      copy.hidden = qr.hidden = !link;
      copy.disabled = writing || copy.hidden;
    }
    function expire() {
      ++sequence;
      writing = reading = false;
      clear();
      phase = 'expired';
      render();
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
      if (result.state !== 'pending' || id !== result.id) clear();
      phase = result.state;
      if (phase === 'confirmed') interval = result.rtt_ms ?? null;
      if (phase !== 'pending') return;
      if (!result.id) throw new Error();
      id = result.id;
      // The phone's first request shortens the deadline. A stale poll cannot extend it.
      const deadline = sentAt + result.seconds * 1000;
      until = until ? Math.min(until, deadline) : deadline;
      clearTimeout(expiry);
      if (until <= Date.now()) return expire();
      if (action === 'issue') showQR(result.url);
      expiry = setTimeout(expire, until - Date.now());
      poll = setTimeout(() => update('status'), 2000);
    }
    async function update(action) {
      if (!open() || writing || (action === 'status' && reading)) return;
      const body = {action:'reach-' + action};
      if (action !== 'status') {
        if (action === 'revoke' && (!id || phase !== 'pending')) return;
        if (!window.confirm(label(action === 'issue' ? 'confirm' : 'askRevoke'))) return;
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
      } catch {
        if (ticket === sequence) {
          clear();
          phase = 'unavailable';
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
