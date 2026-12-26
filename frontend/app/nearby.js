// Opening the sheet only reads the saved choice. Discovery always needs a separate press.
(() => {
  const panel = $('ob-nearby');
  if (!panel) return;
  const el = id => $('ob-nearby-' + id);
  const label = (key, values) => uiLabel('unblock.nearby.' + key, values);
  const controls = ['check', 'home', 'closed', 'normal'].map(el);
  let busy = false, confirmation = '', currentMode = '', lastResult = null;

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
      mode((await request('status')).mode);
    } catch {
      lastResult = {reason: 'error'};
      renderResult();
    } finally {
      controls.forEach(button => { button.disabled = false; });
      busy = false;
    }
  }

  panel.addEventListener('toggle', () => {
    if (panel.open) run('');
    else confirmation = '';
  });
  document.addEventListener('pwb:language', () => {
    if (currentMode) el('mode').textContent = label(currentMode);
    if (lastResult) renderResult();
  });
  for (const choice of ['check', 'home', 'closed', 'normal']) {
    el(choice).addEventListener('click', () => run(choice));
  }
})();
