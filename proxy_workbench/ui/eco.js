(() => {
  'use strict';
  const root = document.getElementById('eco-mode');
  if (!root) return;

  const label = document.createElement('label');
  label.className = 'check-label';
  const toggle = document.createElement('input');
  toggle.type = 'checkbox';
  toggle.id = 'eco-enabled';
  toggle.setAttribute('aria-describedby', 'eco-advice');
  const title = document.createElement('span');
  label.append(toggle, title);
  const hint = document.createElement('p');
  hint.id = 'eco-advice';
  hint.className = 'hint';
  hint.setAttribute('role', 'status');
  const retry = document.createElement('button');
  retry.type = 'button';
  retry.className = 'button light chip';
  root.append(label, hint, retry);

  let data, busy = false, failed = false;
  function render() {
    title.textContent = t('eco.title');
    retry.textContent = t('results.retry');
    retry.hidden = !failed;
    retry.disabled = busy;
    // Keep the user's choice visible while the server acknowledges it.
    // A failed request restores the last confirmed state in finally.
    if (!busy) toggle.checked = data?.enabled === true;
    toggle.disabled = busy || !data || failed;
    const parts = [];
    if (failed) parts.push(t('error.app'));
    if (data) {
      if (Number.isFinite(data.recommended_workers)) {
        parts.push(t('eco.advice', {n: data.recommended_workers}));
      }
      if (typeof data.on_battery === 'boolean') parts.push(t(data.on_battery ? 'desk.onBattery' : 'desk.onMains'));
    }
    const current = state.running && state.job?.eco;
    if (current) {
      parts.push(t('phase.scanning'), t('check.workers') + ' ≤ ' + current.workers,
        t('check.rate') + ' ≤ ' + current.rate, t('check.prefilter') + ' ≤ ' + current.prefilter);
    }
    const text = parts.join(' · ');
    if (text !== hint.textContent) hint.textContent = text;
    drawOffer();
  }

  // The simple page has no field for it. On a small or old computer, or on battery, one line offers it; nobody is switched over.
  const offer = document.getElementById('eco-offer');
  function drawOffer() {
    if (!offer) return;
    const [words, press] = offer.children, on = data?.enabled === true;
    offer.hidden = !data || failed || !on && !(data.recommended_workers <= 16);
    if (offer.hidden) return;
    words.textContent = t(on ? 'eco.on' : 'eco.offer', {n: data.recommended_workers});
    press.textContent = t(on ? 'eco.turnOff' : 'eco.turnOn');
    press.disabled = busy;
    press.onclick = () => update({enabled: !on});
  }

  async function update(payload = {}) {
    if (busy) return;
    busy = true;
    render();
    try {
      data = await api('/api/eco', payload);
      failed = false;
    } catch {
      failed = true;
    } finally {
      busy = false;
      render();
    }
  }

  toggle.addEventListener('change', () => update({enabled: toggle.checked}));
  retry.addEventListener('click', () => update());
  document.addEventListener('pwb:language', render);
  document.addEventListener('pwb:state', render);
  document.addEventListener('pwb:tab', () => { if (currentTab === 'scan') update(); });
  update();
})();
