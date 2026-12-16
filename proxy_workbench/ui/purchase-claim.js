(() => {
  'use strict';
  const anchor = document.getElementById('provider-comparison');
  if (!anchor || document.getElementById('purchase-claim')) return;
  const root = document.createElement('section');
  root.id = 'purchase-claim';
  root.className = 'card';
  anchor.after(root);

  const text = (key, values) => uiLabel('claim.' + key, values);
  const post = body => api('/api/purchase-claim', body, {timeoutMs:30000});
  const visible = () => currentTab === 'sources' && !document.hidden;
  const stores = ['session', 'system', 'file'];
  const reasons = ['authentication','refused','proxy_timeout','proxy_error','multiple'];
  const states = ['sufficient','order_mismatch','disputed','stale','missing'];
  const refunds = ['open','at_deadline','passed','no_deadline'];
  const trafficStates = ['not_set','exceeded','exhausted','uncertain_lower_bound','within_limit'];
  const floors = ['met','below','unknown','size_differs'];
  const number = value => {
    if (!Number.isSafeInteger(value) || value < 0) throw new Error();
    return String(value);
  };
  function fixed(key, value, allowed) {
    if (!allowed.includes(value)) throw new Error();
    return text(key + value);
  }
  function stamp(seconds) {
    if (!Number.isFinite(seconds)) throw new Error();
    return new Date(seconds * 1000).toISOString().slice(0, 19).replace('T', ' ') + ' UTC';
  }
  function node(tag, name = '', ...children) {
    const element = document.createElement(tag);
    if (name) element.className = name;
    element.append(...children);
    return element;
  }
  function button(key, action) {
    const control = node('button', 'button light');
    control.type = 'button';
    control.textContent = text(key);
    control.addEventListener('click', action);
    return control;
  }
  function field(key, control) {
    return node('label', '', node('span', '', text(key)), control);
  }
  function input(type, key) {
    const item = node('input');
    item.type = type;
    item.autocomplete = 'off';
    item.name = key;
    return item;
  }
  function numeric(key, max, initial = '') {
    const item = input('number', key);
    item.min = '1';
    item.max = String(max);
    item.step = '1';
    item.value = String(initial);
    item.required = key !== 'traffic_limit_mb';
    return item;
  }
  function safeNote(raw, provider) {
    const note = raw.trim();
    if (!note) return '';
    // This local editor never sends its contents to the desktop server.
    // Reject common account, network and credential formats before preview.
    if (note.length > 700 || !/^[\p{L}\p{M} \n,.!?()’'–-]+$/u.test(note) ||
        /\.[\p{L}\p{M}]|[\p{L}\p{M}-]{32,}/u.test(note) ||
        /password|passwd|secret|token|bearer|authorization|api[ -]?key|парол|секрет|токен|ключ/i.test(note) ||
        (provider.length > 2 && note.toLowerCase().includes(provider.toLowerCase()))) return null;
    return note;
  }

  function documentText(data, note, remedy) {
    const facts = data.report, terms = facts.conditions;
    if (facts.schema !== 'purchase-claim/1' || !Array.isArray(facts.findings) ||
        facts.findings.length > facts.items || facts.items > 500) throw new Error();
    const lines = [text('subject'), '', text('greeting'), text('intro')];
    if (note) lines.push('', text('description'), note);
    const add = (key, value) => lines.push(text(key) + ' · ' + value);
    lines.push('', text('terms'));
    add('prepared', stamp(data.generated_at));
    add('imports', stamp(terms.purchased_from) + ' – ' + stamp(terms.purchased_until));
    add('checks', stamp(terms.checks_from) + ' – ' + stamp(terms.checks_until));
    add('quantity', number(facts.quantity));
    add('recorded', number(facts.items));
    add('minimum', number(facts.percent) + '%');
    add('required', number(facts.required));
    add('freshness', number(terms.acceptance_stale_hours));
    if (terms.country !== null) {
      if (!/^[A-Z]{2}$/.test(terms.country)) throw new Error();
      add('country', terms.country);
    }
    if (terms.refund_until !== null) add('deadline', stamp(terms.refund_until));
    add('refundState', fixed('window_', facts.refund, refunds));
    if (facts.traffic.limit_bytes !== null) add('limit', number(facts.traffic.limit_bytes / 1000000));
    add('usage', (facts.traffic.lower_bound ? '≥ ' : '') + number(facts.traffic.total_bytes));
    add('trafficState', fixed('traffic_', facts.traffic.state, trafficStates));
    lines.push('', text('availability'));
    for (const kind of states) add('status_' + kind, number(facts.availability[kind]));
    lines.push(fixed('floor_', facts.floor, floors));
    add('recheck', number(facts.recheck));
    add('truncated', number(facts.truncated));
    add('rotated', number(facts.rotated));
    if (terms.country) add('countryMismatch', number(facts.country_mismatch));
    lines.push('', text('reasonHeading'));
    for (const reason of reasons) add('reason_' + reason, number(facts.reasons[reason]));
    lines.push('', text('observations'));
    for (const kind of ['passed','access','service','network','other']) {
      add('obs_' + kind, number(facts.observations[kind]));
    }
    lines.push(text('excluded'), '', text('cases'));
    if (!facts.findings.length) lines.push(text('noCases'));
    for (const row of facts.findings) {
      if (row.failures.length !== 0 && row.failures.length !== 2) throw new Error();
      const parts = ['#' + number(row.number)];
      for (const event of row.failures) {
        parts.push(stamp(event.at) + ' · ' + fixed('reason_', event.reason, reasons));
      }
      if (row.country_mismatch) parts.push(text(row.mixed_country ? 'mixed' : 'differentCountry'));
      lines.push(parts.join(' / '));
    }
    lines.push('', text('limits'), text('numbering'), '',
      fixed('ask_', remedy, ['review','replacement','refund']), text('closing'));
    return lines.join('\n') + '\n';
  }

  let version = 0;
  function reset() {
    ++version;
    root.replaceChildren(node('div', 'card-title', node('h2', '', text('title')), button('begin', open)),
      node('p', 'hint', text('hint')));
  }
  async function open() {
    if (!visible()) return;
    const seq = ++version;
    const info = node('p', 'hint', text('loading'));
    info.setAttribute('role', 'status');
    const form = node('form');
    form.autocomplete = 'off';
    const result = node('div');
    root.replaceChildren(node('div', 'card-title', node('h2', '', text('title')), button('close', reset)),
      node('p', 'hint', text('hint')), form, info, result);
    const alive = () => seq === version && visible();
    const provider = node('select'), batches = node('select');
    provider.required = batches.required = true;
    provider.append(new Option(text('chooseProvider'), ''));
    try {
      const current = await api('/api/personal/purchase-providers', {});
      if (!alive()) return;
      if (!Array.isArray(current?.providers)) throw new Error();
      if (!current.providers.length) {
        info.textContent = text('noProviders');
        return;
      }
      for (const name of current.providers) {
        if (typeof name !== 'string' || name.length > 80 || /[@\r\n]|:\/\//.test(name)) throw new Error();
        provider.append(new Option(name, name));
      }
    } catch {
      if (alive()) info.textContent = text('unavailable');
      return;
    }

    const grid = node('div', 'field-grid two', field('provider', provider), field('batch', batches));
    const dates = new Map();
    for (const key of ['purchased_from','purchased_until','checks_from','checks_until','refund_until']) {
      const item = input('datetime-local', key);
      item.step = '1';
      item.required = key !== 'refund_until';
      grid.append(field(key, item));
      dates.set(key, item);
    }
    const quantity = numeric('quantity', 500);
    const percent = numeric('percent', 100, 100);
    const freshness = numeric('acceptance_stale_hours', 8784, 24);
    const limit = numeric('traffic_limit_mb', 1000000000000);
    const country = input('text', 'country');
    country.maxLength = 2;
    country.pattern = '[A-Za-z]{2}';
    grid.append(field('quantity', quantity), field('minimum', percent), field('freshness', freshness),
      field('limit', limit), field('country', country));
    const build = button('build', () => form.requestSubmit());
    build.disabled = batches.disabled = true;
    form.append(grid, node('p', 'hint', text('batchHint')), build);
    info.textContent = '';
    let revision = 0, choices = [], now = 0;
    function invalidate() {
      ++revision;
      info.textContent = '';
      result.replaceChildren();
      build.disabled = !batches.value;
    }
    function failure(code) {
      info.textContent = text(['invalid_request','empty_batch','too_many_items','stale_review'].includes(code)
        ? code : 'unavailable');
    }
    form.addEventListener('input', invalidate);
    provider.addEventListener('change', async () => {
      batches.replaceChildren(new Option(text('chooseBatch'), ''));
      invalidate();
      choices = [];
      batches.disabled = true;
      for (const item of dates.values()) item.value = '';
      quantity.value = '';
      if (!provider.value) return;
      const chosen = provider.value, current = revision;
      info.textContent = text('loading');
      try {
        const response = await post({action:'batches', provider:chosen});
        if (!alive() || current !== revision || chosen !== provider.value) return;
        if (!response?.ok || !Array.isArray(response.batches)) return failure(response?.code);
        choices = response.batches;
        now = response.now;
        choices.forEach((batch, index) => {
          if (!stores.includes(batch.storage) || !/^\d{4}-\d{2}-\d{2}$/.test(batch.date)) throw new Error();
          batches.append(new Option(batch.date + ' UTC · ' + text(batch.storage) + ' · ' + number(batch.count),
            String(index + 1)));
        });
        info.textContent = choices.length ? '' : text('empty_batch');
        batches.disabled = !choices.length;
      } catch {
        if (alive() && current === revision) failure();
      }
    });
    batches.addEventListener('change', () => {
      invalidate();
      const batch = choices[Number(batches.value) - 1];
      if (!batch) return;
      const format = seconds => new Date(seconds * 1000).toISOString().slice(0, 19);
      dates.get('purchased_from').value = format(batch.first);
      dates.get('purchased_until').value = format(batch.last);
      dates.get('checks_from').value = format(Math.max(batch.first, now - 86400));
      dates.get('checks_until').value = format(now);
      dates.get('refund_until').value = '';
      quantity.value = String(batch.count);
    });
    form.onsubmit = async event => {
      event.preventDefault();
      const batch = choices[Number(batches.value) - 1];
      if (!alive() || !batch || build.disabled || !form.reportValidity()) return;
      invalidate();
      const current = revision;
      const valid = () => alive() && current === revision;
      const request = {provider:provider.value, acceptance_stale_hours:freshness.valueAsNumber};
      for (const [key, item] of dates) if (item.value) request[key] = item.value + 'Z';
      if (country.value) request.country = country.value.toUpperCase();
      if (limit.value) request.traffic_limit_mb = limit.valueAsNumber;
      const args = {storage:batch.storage, request, quantity:quantity.valueAsNumber, percent:percent.valueAsNumber};
      build.disabled = true;
      info.textContent = text('loading');
      try {
        const data = await post({action:'preview', ...args});
        if (!valid()) return;
        if (!data?.ok) return failure(data?.code);
        if (!/^[a-f0-9]{64}$/.test(data.review)) throw new Error();
        const remedy = node('select');
        remedy.append(new Option(text('review'), 'review'));
        if (data.report.findings.length) {
          remedy.append(new Option(text('replacement'), 'replacement'));
          if (data.report.refund === 'open' && ['not_set','within_limit'].includes(data.report.traffic.state)) {
            remedy.append(new Option(text('refund'), 'refund'));
          }
        }
        const note = node('textarea', 'mono-textarea');
        note.rows = 3;
        note.maxLength = 700;
        note.spellcheck = false;
        note.autocomplete = 'off';
        const draft = node('textarea', 'mono-textarea');
        draft.rows = 16;
        draft.readOnly = true;
        draft.spellcheck = false;
        const reviewed = input('checkbox', 'reviewed');
        let snapshot = '';
        const download = button('download', async () => {
          if (!valid() || !snapshot || !reviewed.checked || download.disabled) return;
          const original = snapshot;
          const selected = remedy.value;
          const contents = note.value;
          download.disabled = true;
          info.textContent = text('loading');
          try {
            const answer = await post({action:'confirm', ...args, review:data.review});
            if (!valid() || note.value !== contents || remedy.value !== selected ||
                original !== snapshot || !reviewed.checked) return;
            if (answer?.ok !== true) {
              result.replaceChildren();
              return failure(answer?.code);
            }
            await saveAsFallback(new Blob([original], {type:'text/plain;charset=utf-8'}), 'purchase-claim.txt');
            if (valid()) info.textContent = text('saved');
          } catch {
            if (valid()) failure();
          } finally {
            if (valid()) {
              reviewed.checked = false;
              download.disabled = true;
            }
          }
        });
        function compose() {
          reviewed.checked = false;
          download.disabled = true;
          const description = safeNote(note.value, request.provider);
          info.textContent = description === null ? text('unsafe') : '';
          snapshot = description === null ? '' : documentText(data, description, remedy.value);
          draft.value = snapshot;
          reviewed.disabled = !snapshot;
        }
        note.addEventListener('input', compose);
        remedy.addEventListener('change', compose);
        reviewed.addEventListener('change', () => { download.disabled = !snapshot || !reviewed.checked; });
        compose();
        result.append(field('remedy', remedy), field('description', note), node('p', 'hint', text('privacy')),
          field('preview', draft), node('label', 'check-label', reviewed, text('confirm')), download);
        draft.focus();
      } catch {
        if (valid()) failure();
      } finally {
        if (valid()) build.disabled = false;
      }
    };
  }
  for (const event of ['pwb:language','pwb:personal-change','pwb:vault-change','pwb:provider-change',
    'pwb:check-settled','pwb:tab','visibilitychange']) document.addEventListener(event, reset);
  window.addEventListener('pagehide', reset);
  reset();
})();
