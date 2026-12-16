(() => {
  'use strict';
  const anchor = document.getElementById('check-advanced-accordion');
  const fields = ['timeout', 'rate', 'workers', 'max_bytes', 'request_profile'];
  const inputs = fields.map(key => document.getElementById(key === 'request_profile' ? 'request-profile' : key));
  if (!anchor || inputs.some(input => !input)) return;
  const label = (key, values) => uiLabel('regionOptions.' + key, values);
  const read = () => inputs.map(input => input.value);
  const same = (a, b) => a.every((value, i) => value === b[i]);

  function node(tag, name, ...children) {
    const item = document.createElement(tag);
    if (name) item.className = name;
    item.append(...children);
    return item;
  }
  function control(tag, id, type, name) {
    const item = node(tag, name);
    item.id = 'region-options-' + id;
    item.type = type;
    return item;
  }
  const panel = node('details', 'advanced-accordion');
  panel.id = 'region-options';
  const title = node('summary', 'advanced-accordion-summary');
  const hint = node('p', 'hint');
  const country = control('input', 'country', 'text');
  const key = control('input', 'key', 'text');
  for (const input of [country, key]) {
    input.autocomplete = 'off';
    input.spellcheck = false;
  }
  country.placeholder = 'DE';
  country.maxLength = 3;
  key.maxLength = 65; // Never silently truncate a longer pasted value to a valid key.
  const countryLabel = node('span'), keyLabel = node('span');
  const form = node('div', 'field-grid', node('label', '', countryLabel, country), node('label', '', keyLabel, key));
  const show = control('button', 'show', 'button', 'button light');
  const apply = control('button', 'apply', 'button', 'button primary');
  const undo = control('button', 'undo', 'button', 'button light');
  const preview = node('div'), message = node('p', 'hint');
  preview.id = 'region-options-preview';
  message.setAttribute('role', 'status');
  panel.append(title, node('div', 'accordion-content', hint, form, preview,
    node('div', 'button-row', show, apply, undo), message));
  anchor.after(panel);

  let review, previous, busy = false, writing = false, sequence = 0, notice = '';
  function display(field, value) {
    if (value === '') return '—';
    return settingsImportValue(field, 'value', field === 'request_profile' ? value : Number(value));
  }
  function render() {
    title.textContent = label('title');
    hint.textContent = label('hint');
    countryLabel.textContent = label('country');
    keyLabel.textContent = label('key');
    show.textContent = label('show');
    apply.textContent = label('apply');
    undo.textContent = label('undo');
    show.disabled = apply.disabled = undo.disabled = busy;
    apply.hidden = !review;
    undo.hidden = !previous;
    message.textContent = busy ? uiLabel('personal.working') : notice ? label(notice) : '';
    preview.replaceChildren();
    if (!review) return;
    const {release, before} = review;
    const expires = new Date(release.expires_at * 1000).toLocaleString(lang);
    const heading = label('release', {country:release.country, revision:release.revision, expires});
    const body = node('tbody');
    fields.forEach((field, i) => {
      body.append(node('tr', '', node('th', '', settingsImportField(field)),
        node('td', '', display(field, before[i])), node('td', '', display(field, release.options[field]))));
    });
    const header = node('tr', '', node('th'), node('th', '', label('current')), node('th', '', label('proposed')));
    // Signed messages are still text. Never interpret markup or follow a link.
    preview.append(node('h3', '', heading), node('p', 'text-muted-warn', release.warning[lang === 'ru' ? 'ru' : 'en']),
      node('div', 'table-wrap', node('table', '', node('thead', '', header), body)));
  }

  function invalidate(reason = '') {
    ++sequence;
    busy = false;
    review = null;
    notice = reason;
    render();
  }
  function write(values) {
    // Update all five controls before notifying the existing form listeners.
    writing = true;
    try {
      inputs.forEach((input, i) => { input.value = values[i]; });
      for (const input of inputs) {
        input.dispatchEvent(new Event('input', {bubbles:true}));
        input.dispatchEvent(new Event('change', {bubbles:true}));
      }
    } finally {
      writing = false;
    }
  }
  async function submit(action) {
    if (busy) return;
    const selected = country.value.trim().toUpperCase();
    const publicKey = key.value.trim();
    if (!/^[A-Z]{2}$/.test(selected) || !/^[a-fA-F0-9]{64}$/.test(publicKey)) return invalidate('invalid');
    const payload = {action, country:selected, public_key:publicKey};
    const before = read();
    const approved = action === 'apply' ? review : null;
    if (action === 'apply') {
      if (!approved || !same(before, approved.before) || approved.release.country !== selected ||
          approved.key !== publicKey) return invalidate('changed');
      if (!window.confirm(label('confirm', approved.release))) return;
      payload.revision = approved.release.revision;
      payload.confirm = true;
    }
    const ticket = ++sequence;
    busy = true;
    notice = '';
    if (!approved) review = null;
    render();
    try {
      const release = await api('/api/region-options', payload);
      if (ticket !== sequence) return;
      if (!same(before, read()) || selected !== country.value.trim().toUpperCase() ||
          publicKey !== key.value.trim()) return invalidate('changed');
      const options = release?.options;
      if (!options || release.country !== selected || !Number.isSafeInteger(release.revision) ||
          release.revision < 1 || !Number.isSafeInteger(release.expires_at) ||
          typeof release.warning?.en !== 'string' || typeof release.warning?.ru !== 'string' ||
          !fields.slice(0, 4).every(field => Number.isSafeInteger(options[field])) ||
          ![...inputs[4].options].some(option => option.value === options.request_profile)) {
        return invalidate('invalid');
      }
      if (!approved) {
        review = {release, before, key:publicKey};
        return;
      }
      const shown = approved.release;
      if (release.revision !== shown.revision || release.expires_at !== shown.expires_at ||
          release.warning.en !== shown.warning.en || release.warning.ru !== shown.warning.ru ||
          fields.some(field => options[field] !== shown.options[field])) return invalidate('changed');
      const applied = fields.map(field => String(options[field]));
      write(applied);
      previous = {before, applied};
      review = null;
      key.value = '';
      notice = 'applied';
    } catch (error) {
      if (ticket !== sequence) return;
      review = null;
      notice = error?.code === 'revision_changed' ? 'changed' :
        ['not_installed', 'country_unavailable', 'expired', 'not_yet_valid'].includes(error?.code) ? 'missing' : 'invalid';
    } finally {
      if (ticket === sequence) {
        busy = false;
        render();
      }
    }
  }
  show.addEventListener('click', () => submit('show'));
  apply.addEventListener('click', () => submit('apply'));
  undo.addEventListener('click', () => {
    if (busy || !previous) return;
    const {before, applied} = previous;
    previous = null;
    if (!same(read(), applied)) return invalidate('changed');
    write(before);
    invalidate('undone');
  });
  for (const input of [country, key]) input.addEventListener('input', () => invalidate());
  for (const input of inputs) {
    const edited = () => {
      if (writing || (!review && !busy && !previous)) return;
      if (previous && !same(read(), previous.applied)) previous = null;
      invalidate('changed');
    };
    input.addEventListener('input', edited);
    input.addEventListener('change', edited);
  }
  function closePreview() {
    key.value = '';
    invalidate();
  }
  panel.addEventListener('toggle', () => { if (!panel.open) closePreview(); });
  document.addEventListener('pwb:language', render);
  document.addEventListener('pwb:tab', () => { if (currentTab !== 'scan') closePreview(); });
  window.addEventListener('pagehide', closePreview);
  render();
})();
