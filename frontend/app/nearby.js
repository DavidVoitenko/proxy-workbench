// Opening the sheet only reads the saved choice. Discovery always needs a separate press.
(() => {
  const panel = $('ob-nearby');
  if (!panel) return;
  const el = id => $('ob-nearby-' + id);
  const label = (key, values) => uiLabel('unblock.nearby.' + key, values);
  const controls = ['check', 'home', 'closed', 'normal'].map(el);
  let busy = false, confirmation = '';

  async function request(action, fields = {}) {
    const reply = await api('/api/unblock', {action: 'nearby.' + action, ...fields}, {timeoutMs: 60000});
    if (!reply?.ok || reply.job) throw new Error('nearby');
    return reply;
  }

  function mode(value) {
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
    el('result').textContent = choice ? label('wait') : '';
    try {
      if (choice === 'check') {
        const reply = await request('check', {agree: true});
        confirmation = reply.confirm || '';
        const kinds = (reply.kinds || []).map(kind => label('type.' + kind));
        el('result').textContent = label(reply.reason, {count: reply.count, kinds: kinds.join(', ')});
        el('home').hidden = !confirmation;
      } else if (choice) {
        const reply = await request('change', {choice, agree: true, confirm: confirmation});
        confirmation = '';
        el('result').textContent = reply.reason === choice ? '' : label(reply.reason);
      }
      mode((await request('status')).mode);
    } catch {
      el('result').textContent = label('error');
    } finally {
      controls.forEach(button => { button.disabled = false; });
      busy = false;
    }
  }

  panel.addEventListener('toggle', () => {
    if (panel.open) run('');
    else confirmation = '';
  });
  for (const choice of ['check', 'home', 'closed', 'normal']) {
    el(choice).addEventListener('click', () => run(choice));
  }
})();
