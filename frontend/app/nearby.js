// Opening the sheet only reads the saved choice. Discovery always needs a separate press.
(() => {
  const panel = $('ob-nearby');
  if (!panel) return;
  const el = id => $('ob-nearby-' + id);
  const label = (key, values) => uiLabel('unblock.nearby.' + key, values);
  const controls = ['check', 'home', 'closed', 'normal'].map(el);
  let busy = false, confirmation = '', currentMode = '', lastResult = null;
  let openingPrinter = false, lastConnKey = '';

  // Mount the single network-printer hint inside #ob-home (hidden until VPN closes a real printer).
  const homeBox = $('ob-home');
  const printerTpl = $('ob-nearby-printer-template');
  if (homeBox && printerTpl) {
    const links = homeBox.querySelector('.ob-home-links');
    const frag = printerTpl.content.cloneNode(true);
    if (links) homeBox.insertBefore(frag, links);
    else homeBox.append(frag);
  }
  const printerHint = $('ob-nearby-printer-hint');
  const printerButton = $('ob-nearby-printer-open');

  function renderPrinterHint(reply) {
    if (!printerHint) return;
    printerHint.hidden = !reply?.printer_hint?.show;
  }

  async function refreshHint() {
    if (!printerHint || busy) return;
    try {
      const reply = await api('/api/unblock', {action: 'nearby.status'}, {timeoutMs: 10000});
      if (reply?.ok) {
        if (reply.mode) mode(reply.mode);
        renderPrinterHint(reply);
      }
    } catch { /* ignore background status error */ }
  }

  async function openPrinter() {
    if (busy || openingPrinter) return;
    openingPrinter = true;
    try {
      if (currentMode === 'closed') {
        await run('normal');
        if (currentMode === 'closed') return;
      }
      await run('check');
      if (confirmation) {
        await run('home');
      }
    } finally {
      openingPrinter = false;
    }
  }

  if (printerButton) {
    printerButton.addEventListener('click', openPrinter);
  }

  async function request(action, fields = {}) {
    const reply = await api('/api/unblock', {action: 'nearby.' + action, ...fields}, {timeoutMs: 60000});
    if (!reply?.ok || reply.job) throw new Error('nearby');
    return reply;
  }

  function renderResult() {
    if (!lastResult) {
      el('result').textContent = '';
      return;
    }
    const kinds = (lastResult.kinds || []).map(kind => label('type.' + kind));
    const parts = [label(lastResult.reason, {count: lastResult.count, kinds: kinds.join(', ')})];
    const blockers = (lastResult.blockers || []).map(item => label('blocker.' + item));
    if (blockers.length) parts.push(...blockers);
    el('result').textContent = parts.join(' ');
  }

  function mode(value) {
    currentMode = value;
    el('mode').textContent = label(value);
    el('check').hidden = value === 'closed';
    el('closed').hidden = value === 'closed';
    el('normal').hidden = value === 'normal';
  }

  async function run(choice) {
    if (busy || (choice === 'normal' && !window.confirm(label('restore')))) return;
    busy = true;
    controls.forEach(button => { button.disabled = true; });
    el('home').hidden = true;
    if (choice) {
      lastResult = null;
      el('result').textContent = label('wait');
    }
    try {
      if (choice === 'check') {
        const reply = await request('check', {agree: true});
        confirmation = reply.confirm || '';
        lastResult = {reason: reply.reason, count: reply.count, kinds: reply.kinds, blockers: reply.blockers};
        renderResult();
        el('home').hidden = !confirmation;
      } else if (choice) {
        const reply = await request('change', {choice, agree: true, confirm: confirmation});
        confirmation = '';
        lastResult = reply.reason === choice ? null : {reason: reply.reason};
        renderResult();
      }
      const next = await request('status');
      mode(next.mode);
      renderPrinterHint(next);
    } catch {
      lastResult = {reason: 'error'};
      renderResult();
    } finally {
      controls.forEach(button => { button.disabled = false; });
      busy = false;
    }
  }

  panel.addEventListener('toggle', () => {
    if (panel.open) {
      if (!openingPrinter) run('');
    } else confirmation = '';
  });
  document.addEventListener('pwb:connection', event => {
    const detail = event?.detail || {};
    const hero = $('ob-hero');
    const phase = hero?.dataset?.phase || '';
    const key = `${phase}:${detail.since || 0}`;
    if (key !== lastConnKey) {
      lastConnKey = key;
      refreshHint();
    }
  });
  document.addEventListener('pwb:language', () => {
    if (currentMode) el('mode').textContent = label(currentMode);
    if (lastResult) renderResult();
  });
  document.addEventListener('visibilitychange', () => {
    if (!document.hidden) refreshHint();
  });
  for (const choice of ['check', 'home', 'closed', 'normal']) {
    el(choice).addEventListener('click', () => run(choice));
  }
  setTimeout(refreshHint, 250);
})();
